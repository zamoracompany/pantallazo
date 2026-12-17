"""Backends de captura para Linux Wayland (XDG Desktop Portal y CLI fallback)."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import uuid
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from PyQt6.QtCore import QEventLoop, QObject, QRect, Qt, QTimer, QUrl, pyqtSlot
from PyQt6.QtDBus import (
    QDBusArgument,
    QDBusConnection,
    QDBusInterface,
    QDBusMessage,
    QDBusObjectPath,
)
from PyQt6.QtGui import QGuiApplication, QImage, QScreen
from PyQt6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from pantallazo.capture.base import (
    CaptureBackend,
    CaptureCancelledError,
    CapturedScreen,
    CaptureError,
)


def _unwrap_dbus_value(value: Any) -> Any:
    """Convierte tipos QDBusArgument anidados en estructuras Python nativas."""
    if isinstance(value, QDBusArgument):
        arg = QDBusArgument(value)
        current_type = arg.currentType()
        if current_type == QDBusArgument.ElementType.MapType:
            result: dict[Any, Any] = {}
            arg.beginMap()
            while not arg.atEnd():
                arg.beginMapEntry()
                key = _unwrap_dbus_value(arg.asVariant())
                val = _unwrap_dbus_value(arg.asVariant())
                arg.endMapEntry()
                result[key] = val
            arg.endMap()
            return result
        if current_type == QDBusArgument.ElementType.ArrayType:
            items: list[Any] = []
            arg.beginArray()
            while not arg.atEnd():
                items.append(_unwrap_dbus_value(arg.asVariant()))
            arg.endArray()
            return items
        if current_type == QDBusArgument.ElementType.StructureType:
            fields: list[Any] = []
            arg.beginStructure()
            while not arg.atEnd():
                fields.append(_unwrap_dbus_value(arg.asVariant()))
            arg.endStructure()
            return fields
        return arg.asVariant()
    if isinstance(value, dict):
        return {k: _unwrap_dbus_value(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_unwrap_dbus_value(v) for v in value]
    return value


def _collect_screen_geometry() -> tuple[QRect, list[QRect]]:
    """Obtiene el rectángulo virtual y la lista de geometrías de los monitores."""
    screens = QGuiApplication.screens()
    if not screens:
        return QRect(), []
    virtual_geom = QRect()
    geoms: list[QRect] = []
    for screen in screens:
        geom = screen.geometry()
        geoms.append(geom)
        virtual_geom = virtual_geom.united(geom)
    return virtual_geom, geoms


def _crop_for_monitor(
    image: QImage,
    screen_index: int | None,
    virtual_geom: QRect,
    screen_geoms: list[QRect],
) -> tuple[QImage, QRect, list[QRect]]:
    """Recorta la imagen al monitor solicitado si la captura cubre todo el escritorio."""
    if screen_index is None or not screen_geoms:
        if virtual_geom.isNull():
            virtual_geom = QRect(0, 0, image.width(), image.height())
        if not screen_geoms:
            screen_geoms = [virtual_geom]
        return image, virtual_geom, screen_geoms

    if screen_index < 0 or screen_index >= len(screen_geoms):
        raise CaptureError(
            f"Índice de monitor inválido: {screen_index} (disponibles: 0..{len(screen_geoms) - 1})."
        )

    target_geom = screen_geoms[screen_index]
    if virtual_geom.width() > 0 and virtual_geom.height() > 0:
        scale_x = image.width() / virtual_geom.width()
        scale_y = image.height() / virtual_geom.height()
        crop_rect = QRect(
            round((target_geom.x() - virtual_geom.x()) * scale_x),
            round((target_geom.y() - virtual_geom.y()) * scale_y),
            round(target_geom.width() * scale_x),
            round(target_geom.height() * scale_y),
        ).intersected(image.rect())
        if not crop_rect.isEmpty():
            return image.copy(crop_rect), target_geom, [target_geom]

    return image, target_geom, [target_geom]


def _safe_cleanup_temp_image(path: Path) -> None:
    """Elimina archivos temporales del portal solo si están en /tmp o /run/user."""
    try:
        resolved = path.resolve()
        tmp_roots = (Path("/tmp").resolve(), Path("/run/user").resolve())
        if any(resolved == root or root in resolved.parents for root in tmp_roots):
            resolved.unlink(missing_ok=True)
    except OSError:
        pass


class _PortalResponseReceiver(QObject):
    """Receptor de la señal `org.freedesktop.portal.Request.Response`."""

    def __init__(self, loop: QEventLoop) -> None:
        super().__init__()
        self._loop = loop
        self.received = False
        self.response_code: int = -1
        self.results: dict[str, Any] = {}

    @pyqtSlot(QDBusMessage)
    def handle_response(self, message: QDBusMessage) -> None:
        args = message.arguments()
        if len(args) >= 1:
            try:
                self.response_code = int(args[0])
            except (TypeError, ValueError):
                self.response_code = -1
        if len(args) >= 2:
            raw = _unwrap_dbus_value(args[1])
            if isinstance(raw, dict):
                self.results = {str(k): v for k, v in raw.items()}
        self.received = True
        if self._loop.isRunning():
            self._loop.quit()


class _PermissionPromptDialog(QDialog):
    """Diálogo explícito y enfocado para solicitar permiso de captura en Ubuntu/GNOME."""

    def __init__(
        self,
        request_fn: Callable[[bool], tuple[int, dict[str, Any]]],
    ) -> None:
        super().__init__()
        self._request_fn = request_fn
        self.result_code: int = 1
        self.results: dict[str, Any] = {}
        self.used_interactive: bool = False

        self.setWindowTitle("Pantallazo — Permiso de captura")
        self.setModal(True)
        self.setFixedWidth(440)
        self.setStyleSheet(
            """
            QDialog {
                background-color: #181820;
                color: #F8FAFC;
            }
            QLabel {
                color: #E2E8F0;
                font-size: 13px;
            }
            QLabel#WarnLabel {
                color: #FBBF24;
                font-size: 12px;
            }
            QPushButton {
                background-color: #27272A;
                color: #F8FAFC;
                border: 1px solid #3F3F46;
                border-radius: 6px;
                padding: 8px 14px;
                font-size: 13px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: #3F3F46;
            }
            QPushButton#PrimaryBtn {
                background-color: #6366F1;
                border-color: #818CF8;
            }
            QPushButton#PrimaryBtn:hover {
                background-color: #4F46E5;
            }
            QPushButton:disabled {
                opacity: 0.5;
            }
            """
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        info = QLabel(
            "Ubuntu requiere autorización la primera vez para que Pantallazo "
            "pueda capturar la pantalla.\n\n"
            "Pulsa el botón para abrir el diálogo oficial de permiso del sistema.",
            self,
        )
        info.setWordWrap(True)
        layout.addWidget(info)

        self._status_label = QLabel("", self)
        self._status_label.setObjectName("WarnLabel")
        self._status_label.setWordWrap(True)
        self._status_label.hide()
        layout.addWidget(self._status_label)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)

        self._cancel_btn = QPushButton("Cancelar", self)
        self._cancel_btn.clicked.connect(self._on_cancel)
        btn_row.addWidget(self._cancel_btn)

        self._interactive_btn = QPushButton("Usar capturador del sistema", self)
        self._interactive_btn.clicked.connect(self._on_interactive_clicked)
        self._interactive_btn.hide()
        btn_row.addWidget(self._interactive_btn)

        btn_row.addStretch(1)

        self._request_btn = QPushButton("Solicitar permiso y capturar", self)
        self._request_btn.setObjectName("PrimaryBtn")
        self._request_btn.setDefault(True)
        self._request_btn.clicked.connect(self._on_request_clicked)
        btn_row.addWidget(self._request_btn)

        layout.addLayout(btn_row)

        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            geom = screen.availableGeometry()
            self.adjustSize()
            self.move(
                geom.center().x() - self.width() // 2,
                geom.center().y() - self.height() // 2,
            )

    def _set_busy(self, busy: bool) -> None:
        self._request_btn.setEnabled(not busy)
        self._interactive_btn.setEnabled(not busy)
        self._cancel_btn.setEnabled(not busy)
        QApplication.processEvents()

    def _on_cancel(self) -> None:
        self.result_code = 1
        self.results = {}
        self.reject()

    def _on_request_clicked(self) -> None:
        self._set_busy(True)
        try:
            code, results = self._request_fn(False)
        except CaptureError as exc:
            self._status_label.setText(str(exc))
            self._status_label.show()
            self._interactive_btn.show()
            self.adjustSize()
            self._set_busy(False)
            return

        if code == 0:
            self.result_code = 0
            self.results = results
            self.used_interactive = False
            self.accept()
            return
        if code == 1:
            self.result_code = 1
            self.results = {}
            self.reject()
            return

        self.result_code = code
        self._status_label.setText(
            "Ubuntu no permitió el diálogo silencioso. Puedes reintentar o usar "
            "el capturador del sistema."
        )
        self._status_label.show()
        self._interactive_btn.show()
        self.adjustSize()
        self._set_busy(False)

    def _on_interactive_clicked(self) -> None:
        self._set_busy(True)
        self.hide()
        QApplication.processEvents()
        try:
            code, results = self._request_fn(True)
        except CaptureError as exc:
            self.show()
            self._status_label.setText(str(exc))
            self._status_label.show()
            self._set_busy(False)
            return

        self.result_code = code
        self.results = results
        self.used_interactive = True
        if code == 0:
            self.accept()
        else:
            self.reject()


class WaylandPortalCaptureBackend(CaptureBackend):
    """Captura silenciosa en Wayland mediante `org.freedesktop.portal.Screenshot`."""

    name = "wayland-portal"
    _SERVICE = "org.freedesktop.portal.Desktop"
    _PATH = "/org/freedesktop/portal/desktop"
    _SCREENSHOT_IFACE = "org.freedesktop.portal.Screenshot"
    _REQUEST_IFACE = "org.freedesktop.portal.Request"

    def is_available(self) -> bool:
        if os.environ.get("XDG_SESSION_TYPE", "").lower() != "wayland":
            return False
        bus = QDBusConnection.sessionBus()
        if not bus.isConnected():
            return False
        iface = QDBusInterface(self._SERVICE, self._PATH, self._SCREENSHOT_IFACE, bus)
        return iface.isValid()

    def _request_screenshot(
        self,
        bus: QDBusConnection,
        *,
        interactive: bool,
        timeout_ms: int = 15_000,
    ) -> tuple[int, dict[str, Any]]:
        token = f"pantallazo_{uuid.uuid4().hex}"
        sender = bus.baseService().lstrip(":").replace(".", "_")
        expected_path = f"/org/freedesktop/portal/desktop/request/{sender}/{token}"

        loop = QEventLoop()
        receiver = _PortalResponseReceiver(loop)

        connected_paths: set[str] = set()
        try:
            if sender:
                bus.connect(
                    self._SERVICE,
                    expected_path,
                    self._REQUEST_IFACE,
                    "Response",
                    receiver.handle_response,
                )
                connected_paths.add(expected_path)

            options = {
                "handle_token": token,
                "interactive": interactive,
            }
            call_msg = QDBusMessage.createMethodCall(
                self._SERVICE,
                self._PATH,
                self._SCREENSHOT_IFACE,
                "Screenshot",
            )
            call_msg.setArguments(["", options])
            reply = bus.call(call_msg)
            if reply.type() == QDBusMessage.MessageType.ErrorMessage:
                raise CaptureError(
                    f"Error al invocar portal Screenshot: {reply.errorMessage()}"
                )

            reply_args = reply.arguments()
            if reply_args:
                handle = reply_args[0]
                actual_path = (
                    handle.path() if isinstance(handle, QDBusObjectPath) else str(handle)
                )
                if actual_path and actual_path not in connected_paths:
                    bus.connect(
                        self._SERVICE,
                        actual_path,
                        self._REQUEST_IFACE,
                        "Response",
                        receiver.handle_response,
                    )
                    connected_paths.add(actual_path)

            if not receiver.received:
                timer = QTimer()
                timer.setSingleShot(True)
                timer.timeout.connect(loop.quit)
                timer.start(timeout_ms)
                loop.exec()
                timer.stop()
        finally:
            for path in connected_paths:
                bus.disconnect(
                    self._SERVICE,
                    path,
                    self._REQUEST_IFACE,
                    "Response",
                    receiver.handle_response,
                )

        if not receiver.received:
            raise CaptureError("Tiempo de espera agotado esperando respuesta del portal.")

        return receiver.response_code, receiver.results

    def capture(self, screen_index: int | None = None) -> CapturedScreen:
        bus = QDBusConnection.sessionBus()
        if not bus.isConnected():
            raise CaptureError("No hay conexión al bus D-Bus de sesión.")

        iface = QDBusInterface(self._SERVICE, self._PATH, self._SCREENSHOT_IFACE, bus)
        if not iface.isValid():
            raise CaptureError(
                "La interfaz org.freedesktop.portal.Screenshot no está disponible."
            )

        code, results = self._request_screenshot(bus, interactive=False, timeout_ms=15_000)

        if code == 1:
            raise CaptureCancelledError("Captura cancelada por el usuario.")

        if code != 0:
            # GNOME 50 exige que la app tenga foco e interacción real para mostrar
            # el diálogo oficial de permiso sin lanzar el capturador interactivo.
            dialog = _PermissionPromptDialog(
                lambda interactive: self._request_screenshot(
                    bus, interactive=interactive, timeout_ms=30_000
                )
            )
            used_interactive = False
            try:
                dialog.exec()
                code = dialog.result_code
                results = dialog.results
                used_interactive = dialog.used_interactive
            finally:
                dialog.close()
                dialog.deleteLater()
                QApplication.processEvents()

            if code == 0 and not used_interactive:
                # Esperar a que desaparezca el diálogo antes de tomar la captura limpia
                wait_loop = QEventLoop()
                QTimer.singleShot(150, wait_loop.quit)
                wait_loop.exec()
                try:
                    clean_code, clean_results = self._request_screenshot(
                        bus, interactive=False, timeout_ms=10_000
                    )
                    if clean_code == 0 and clean_results.get("uri"):
                        old_uri = str(results.get("uri", "")).strip()
                        new_uri = str(clean_results.get("uri", "")).strip()
                        if old_uri and old_uri != new_uri:
                            _safe_cleanup_temp_image(Path(QUrl(old_uri).toLocalFile()))
                        results = clean_results
                except CaptureError:
                    pass

        if code == 1:
            raise CaptureCancelledError("Captura cancelada por el usuario.")
        if code != 0:
            raise CaptureError(
                "El portal de captura de Ubuntu denegó la solicitud. "
                "Comprueba los permisos de captura para Pantallazo o vuelve a intentarlo."
            )

        uri = str(results.get("uri", "")).strip()
        if not uri:
            raise CaptureError("El portal no devolvió la URI de la captura.")

        local_path = Path(QUrl(uri).toLocalFile())
        if not local_path.exists():
            raise CaptureError(f"El archivo devuelto por el portal no existe: {local_path}")

        image = QImage(str(local_path))
        _safe_cleanup_temp_image(local_path)

        if image.isNull():
            raise CaptureError("No se pudo decodificar la imagen capturada por el portal.")

        virtual_geom, screen_geoms = _collect_screen_geometry()
        cropped, out_virtual, out_geoms = _crop_for_monitor(
            image, screen_index, virtual_geom, screen_geoms
        )
        return CapturedScreen(
            image=cropped,
            virtual_geometry=out_virtual,
            screen_geometries=out_geoms,
            backend_name=self.name,
        )


class GrimCaptureBackend(CaptureBackend):
    """Fallback para compositores Wayland basados en wlroots mediante `grim`."""

    name = "grim"

    def is_available(self) -> bool:
        return (
            os.environ.get("XDG_SESSION_TYPE", "").lower() == "wayland"
            and shutil.which("grim") is not None
        )

    def capture(self, screen_index: int | None = None) -> CapturedScreen:
        proc = subprocess.run(
            ["grim", "-"],
            capture_output=True,
            check=False,
            timeout=10,
        )
        if proc.returncode != 0 or not proc.stdout:
            err = proc.stderr.decode("utf-8", errors="replace").strip()
            raise CaptureError(f"grim falló al capturar la pantalla: {err or proc.returncode}")

        image = QImage.fromData(proc.stdout, "PNG")
        if image.isNull():
            raise CaptureError("grim devolvió datos PNG inválidos.")

        virtual_geom, screen_geoms = _collect_screen_geometry()
        cropped, out_virtual, out_geoms = _crop_for_monitor(
            image, screen_index, virtual_geom, screen_geoms
        )
        return CapturedScreen(
            image=cropped,
            virtual_geometry=out_virtual,
            screen_geometries=out_geoms,
            backend_name=self.name,
        )


class GnomeScreenshotCliBackend(CaptureBackend):
    """Fallback CLI mediante `gnome-screenshot` si está disponible en PATH."""

    name = "gnome-screenshot"

    def is_available(self) -> bool:
        return shutil.which("gnome-screenshot") is not None

    def capture(self, screen_index: int | None = None) -> CapturedScreen:
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
            tmp_path = Path(tmp.name)
        try:
            proc = subprocess.run(
                ["gnome-screenshot", "-f", str(tmp_path)],
                capture_output=True,
                check=False,
                timeout=10,
            )
            if proc.returncode != 0 or not tmp_path.exists():
                err = proc.stderr.decode("utf-8", errors="replace").strip()
                raise CaptureError(
                    f"gnome-screenshot falló al capturar: {err or proc.returncode}"
                )
            image = QImage(str(tmp_path))
            if image.isNull():
                raise CaptureError("gnome-screenshot generó una imagen inválida.")
        finally:
            tmp_path.unlink(missing_ok=True)

        virtual_geom, screen_geoms = _collect_screen_geometry()
        cropped, out_virtual, out_geoms = _crop_for_monitor(
            image, screen_index, virtual_geom, screen_geoms
        )
        return CapturedScreen(
            image=cropped,
            virtual_geometry=out_virtual,
            screen_geometries=out_geoms,
            backend_name=self.name,
        )


def slice_captured_per_screen(
    captured: CapturedScreen,
    screens: Sequence[QScreen],
) -> list[tuple[QScreen, CapturedScreen]]:
    """Recorta una captura virtual completa en una subcaptura por cada monitor."""
    if not screens:
        return []

    virtual_geom = captured.virtual_geometry
    if virtual_geom.isNull() or virtual_geom.width() <= 0 or virtual_geom.height() <= 0:
        virtual_geom = QRect()
        for screen in screens:
            virtual_geom = virtual_geom.united(screen.geometry())

    if virtual_geom.width() <= 0 or virtual_geom.height() <= 0:
        return []

    scale_x = captured.image.width() / virtual_geom.width()
    scale_y = captured.image.height() / virtual_geom.height()

    slices: list[tuple[QScreen, CapturedScreen]] = []
    for screen in screens:
        geom = screen.geometry()
        crop_rect = QRect(
            round((geom.x() - virtual_geom.x()) * scale_x),
            round((geom.y() - virtual_geom.y()) * scale_y),
            round(geom.width() * scale_x),
            round(geom.height() * scale_y),
        ).intersected(captured.image.rect())
        sub_image = (
            captured.image.copy(crop_rect)
            if not crop_rect.isEmpty()
            else captured.image.copy()
        )
        slices.append(
            (
                screen,
                CapturedScreen(
                    image=sub_image,
                    virtual_geometry=geom,
                    screen_geometries=[geom],
                    backend_name=captured.backend_name,
                ),
            )
        )
    return slices
