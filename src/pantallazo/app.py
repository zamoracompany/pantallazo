"""Punto de entrada CLI, gestor de bandeja e IPC local para Pantallazo."""

from __future__ import annotations

import argparse
import json
import sys
import traceback
from pathlib import Path

from PyQt6.QtCore import QTimer
from PyQt6.QtGui import QClipboard, QCursor, QGuiApplication, QScreen
from PyQt6.QtNetwork import QLocalServer, QLocalSocket
from PyQt6.QtWidgets import QApplication, QMessageBox

from pantallazo import __app_name__, __version__
from pantallazo.capture import (
    CaptureCancelledError,
    CaptureError,
    CaptureMode,
    CapturedScreen,
    capture_from_file,
    capture_screen_with_fallback,
    create_demo_capture,
    slice_captured_per_screen,
)
from pantallazo.config import IPC_SERVER_NAME
from pantallazo.ui import CaptureOverlay, PantallazoTray, make_app_icon


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pantallazo",
        description="Captura de pantalla rápida con anotación en tiempo real.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"{__app_name__} {__version__}",
    )

    subparsers = parser.add_subparsers(dest="command")

    cap = subparsers.add_parser(
        "capture",
        help="Lanza una captura inmediata (modo por defecto).",
    )
    cap.add_argument(
        "--mode",
        choices=[m.value for m in CaptureMode],
        default=CaptureMode.REGION.value,
        help="Modo inicial de selección (region, fullscreen, monitor).",
    )
    cap.add_argument(
        "--screen",
        type=int,
        default=None,
        help="Índice del monitor a capturar (0, 1, ...).",
    )
    cap.add_argument(
        "--image",
        type=Path,
        default=None,
        help="Abre una imagen local en lugar de capturar la pantalla.",
    )
    cap.add_argument(
        "--demo",
        action="store_true",
        help="Abre una captura sintética de demostración para probar herramientas.",
    )
    cap.add_argument(
        "--delay",
        type=int,
        default=0,
        help="Retardo en milisegundos antes de capturar (útil al abrir desde el menú).",
    )

    subparsers.add_parser(
        "tray",
        help="Ejecuta Pantallazo en segundo plano en la bandeja del sistema.",
    )
    return parser


def _try_trigger_tray_via_ipc(
    mode: CaptureMode,
    screen_index: int | None,
    delay_ms: int = 0,
) -> bool:
    socket = QLocalSocket()
    socket.connectToServer(IPC_SERVER_NAME)
    if not socket.waitForConnected(250):
        return False
    payload = json.dumps(
        {"mode": mode.value, "screen": screen_index, "delay": max(0, int(delay_ms))}
    ).encode("utf-8")
    socket.write(payload)
    socket.flush()
    socket.waitForBytesWritten(300)
    socket.disconnectFromServer()
    return True


class _SessionRunner:
    """Coordina la ejecución del overlay tanto en modo one-shot como en bandeja."""

    def __init__(self, app: QApplication, *, tray_mode: bool) -> None:
        self._app = app
        self._tray_mode = tray_mode
        self._active_overlays: list[CaptureOverlay] = []
        self._tray: PantallazoTray | None = None
        self._server: QLocalServer | None = None
        self._exit_code = 0

    @property
    def exit_code(self) -> int:
        return self._exit_code

    def run_tray(self) -> int:
        self._app.setQuitOnLastWindowClosed(False)
        self._tray = PantallazoTray(on_trigger=self.launch_capture, on_quit=self._app.quit)
        self._tray.show()

        QLocalServer.removeServer(IPC_SERVER_NAME)
        self._server = QLocalServer(self._app)
        if self._server.listen(IPC_SERVER_NAME):
            self._server.newConnection.connect(self._handle_ipc_connection)

        return self._app.exec()

    def _handle_ipc_connection(self) -> None:
        if self._server is None:
            return
        while self._server.hasPendingConnections():
            conn = self._server.nextPendingConnection()
            if conn is None:
                continue
            conn.waitForReadyRead(200)
            raw = bytes(conn.readAll()).decode("utf-8", errors="replace").strip()
            conn.close()
            mode = CaptureMode.REGION
            screen_idx: int | None = None
            delay_ms = 80
            if raw:
                try:
                    data = json.loads(raw)
                    mode = CaptureMode(data.get("mode", CaptureMode.REGION.value))
                    screen_idx = data.get("screen")
                    delay_ms = max(80, int(data.get("delay", 0) or 0))
                except (ValueError, TypeError, json.JSONDecodeError):
                    pass
            # Pequeño respiro por si se disparó desde un menú
            QTimer.singleShot(
                delay_ms, lambda m=mode, s=screen_idx: self.launch_capture(m, s)
            )

    def _spawn_overlay(
        self,
        captured: CapturedScreen,
        mode: CaptureMode,
        target_screen: QScreen | None = None,
    ) -> CaptureOverlay:
        overlay = CaptureOverlay(captured, initial_mode=mode, target_screen=target_screen)
        overlay.copy_completed.connect(self._on_copy_completed)
        overlay.save_completed.connect(self._on_save_completed)
        overlay.capture_cancelled.connect(self._on_cancelled)
        self._active_overlays.append(overlay)
        return overlay

    def launch_capture(
        self,
        mode: CaptureMode,
        screen_index: int | None = None,
        *,
        image_path: Path | None = None,
        demo: bool = False,
    ) -> bool:
        visible_overlays = [ov for ov in self._active_overlays if ov.isVisible()]
        if visible_overlays:
            visible_overlays[0].raise_()
            visible_overlays[0].activateWindow()
            return True

        target_screen_idx = screen_index
        try:
            if image_path is not None:
                captured = capture_from_file(image_path)
            elif demo:
                captured = create_demo_capture()
            else:
                if mode == CaptureMode.MONITOR and target_screen_idx is None:
                    target_screen_idx = 0
                captured = capture_screen_with_fallback(screen_index=target_screen_idx)

            screens = QGuiApplication.screens()
            is_wayland = QGuiApplication.platformName().startswith("wayland")
            if (
                is_wayland
                and mode == CaptureMode.REGION
                and target_screen_idx is None
                and image_path is None
                and not demo
                and len(screens) > 1
            ):
                slices = slice_captured_per_screen(captured, screens)
                if slices:
                    overlays = [
                        self._spawn_overlay(sub_captured, mode, target_screen=scr)
                        for scr, sub_captured in slices
                    ]
                    for ov in overlays:
                        ov.start()

                    cursor_pos = QCursor.pos()
                    active_ov = next(
                        (
                            ov
                            for ov, (scr, _) in zip(overlays, slices)
                            if scr.geometry().contains(cursor_pos)
                        ),
                        overlays[0],
                    )
                    active_ov.raise_()
                    active_ov.activateWindow()
                    return True

            pinned_screen: QScreen | None = None
            if (
                target_screen_idx is not None
                and image_path is None
                and not demo
                and 0 <= target_screen_idx < len(screens)
            ):
                pinned_screen = screens[target_screen_idx]

            overlay = self._spawn_overlay(captured, mode, target_screen=pinned_screen)
            overlay.start()
            return True
        except CaptureCancelledError:
            return False
        except CaptureError as exc:
            self._cleanup_overlays()
            self._exit_code = 1
            QMessageBox.critical(None, "Error de captura — Pantallazo", str(exc))
            if not self._tray_mode:
                self._app.quit()
            return False
        except Exception as exc:
            self._cleanup_overlays()
            self._exit_code = 1
            traceback.print_exc(file=sys.stderr)
            QMessageBox.critical(
                None,
                "Error inesperado — Pantallazo",
                f"No se pudo iniciar la captura:\n{exc}",
            )
            if not self._tray_mode:
                self._app.quit()
            return False

    def _cleanup_overlays(self) -> None:
        for overlay in self._active_overlays:
            overlay.hide()
            overlay.deleteLater()
        self._active_overlays.clear()

    def _on_copy_completed(self, needs_persistence_holder: bool) -> None:
        self._cleanup_overlays()
        if self._tray is not None:
            self._tray.showMessage(
                __app_name__,
                "Captura copiada al portapapeles.",
                self._tray.icon(),
                2500,
            )
            return

        if not needs_persistence_holder:
            self._app.quit()
            return

        # En Wayland sin wl-copy, mantenemos el proceso oculto hasta que el
        # portapapeles cambie (otra aplicación reclame o sobrescriba el dato).
        clipboard = QGuiApplication.clipboard()
        if clipboard is None:
            self._app.quit()
            return

        def _on_clipboard_changed(cb_mode: QClipboard.Mode) -> None:
            if cb_mode == QClipboard.Mode.Clipboard and not clipboard.ownsClipboard():
                self._app.quit()

        clipboard.changed.connect(_on_clipboard_changed)
        # Respaldo de seguridad: evitar proceso huérfano infinito (máx 10 min)
        QTimer.singleShot(600_000, self._app.quit)

    def _on_save_completed(self, path: str) -> None:
        self._cleanup_overlays()
        if self._tray is not None:
            self._tray.showMessage(
                __app_name__,
                f"Captura guardada en:\n{path}",
                self._tray.icon(),
                3000,
            )
        else:
            print(path)
            self._app.quit()

    def _on_cancelled(self) -> None:
        self._cleanup_overlays()
        if not self._tray_mode:
            self._app.quit()


def main(argv: list[str] | None = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    # Si no se pasa subcomando (o solo flags de capture), asumir `capture`
    known_cmds = {"capture", "tray", "-h", "--help", "--version"}
    if not raw_argv or (raw_argv[0] not in known_cmds):
        raw_argv = ["capture", *raw_argv]

    parser = _build_parser()
    args = parser.parse_args(raw_argv)

    existing_app = QApplication.instance()
    app = (
        existing_app
        if isinstance(existing_app, QApplication)
        else QApplication([sys.argv[0], *raw_argv])
    )
    app.setApplicationName(__app_name__)
    app.setApplicationVersion(__version__)
    app.setDesktopFileName("pantallazo")
    app.setWindowIcon(make_app_icon())

    if args.command == "tray":
        runner = _SessionRunner(app, tray_mode=True)
        return runner.run_tray()

    mode = CaptureMode(args.mode)
    delay_ms = max(0, int(args.delay or 0))
    if args.image is None and not args.demo:
        if _try_trigger_tray_via_ipc(mode, args.screen, delay_ms=delay_ms):
            return 0

    app.setQuitOnLastWindowClosed(False)
    runner = _SessionRunner(app, tray_mode=False)

    if delay_ms > 0 and args.image is None and not args.demo:
        def _start_delayed() -> None:
            ok = runner.launch_capture(
                mode,
                args.screen,
                image_path=args.image,
                demo=bool(args.demo),
            )
            if not ok:
                app.quit()

        QTimer.singleShot(delay_ms, _start_delayed)
    else:
        started = runner.launch_capture(
            mode,
            args.screen,
            image_path=args.image,
            demo=bool(args.demo),
        )
        if not started:
            return runner.exit_code

    rc = app.exec()
    return runner.exit_code or rc
