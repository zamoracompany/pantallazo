"""Pruebas unitarias para el backend Wayland D-Bus Portal y recorte multi-monitor."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from PyQt6.QtCore import QEventLoop, QRect, QTimer, QUrl
from PyQt6.QtDBus import QDBusConnection, QDBusMessage, QDBusObjectPath
from PyQt6.QtGui import QColor, QGuiApplication, QImage
from PyQt6.QtWidgets import QApplication

from pantallazo.capture.base import CapturedScreen
from pantallazo.capture.wayland_portal import (
    WaylandPortalCaptureBackend,
    _crop_for_monitor,
    _PortalResponseReceiver,
    slice_captured_per_screen,
)


def _make_tri_monitor_image() -> tuple[QImage, QRect, list[QRect]]:
    geoms = [
        QRect(0, 120, 1920, 1080),
        QRect(1920, 120, 1920, 1080),
        QRect(3840, 0, 1920, 1200),
    ]
    virtual = QRect()
    for g in geoms:
        virtual = virtual.united(g)

    img = QImage(5760, 1200, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(QColor("#000000"))
    # Pintar un color distinto en cada región de monitor
    colors = (QColor("#EF4444"), QColor("#22C55E"), QColor("#3B82F6"))
    for g, col in zip(geoms, colors):
        for y in range(g.y(), g.y() + 10):
            for x in range(g.x(), g.x() + 10):
                img.setPixelColor(x, y, col)
    return img, virtual, geoms


def test_dbus_connect_and_disconnect_five_arg_signature() -> None:
    bus = QDBusConnection.sessionBus()
    loop = QEventLoop()
    receiver = _PortalResponseReceiver(loop)

    path = "/org/freedesktop/portal/desktop/request/test_sender/test_token"
    ok_connect = bus.connect(
        "org.freedesktop.portal.Desktop",
        path,
        "org.freedesktop.portal.Request",
        "Response",
        receiver.handle_response,
    )
    ok_disconnect = bus.disconnect(
        "org.freedesktop.portal.Desktop",
        path,
        "org.freedesktop.portal.Request",
        "Response",
        receiver.handle_response,
    )
    assert isinstance(ok_connect, bool)
    assert isinstance(ok_disconnect, bool)


def test_crop_and_slice_per_screen_three_monitors() -> None:
    img, virtual, geoms = _make_tri_monitor_image()

    cropped_2, out_virt, out_geoms = _crop_for_monitor(img, 2, virtual, geoms)
    assert cropped_2.size() == geoms[2].size()
    assert out_virt == geoms[2]
    assert out_geoms == [geoms[2]]
    assert cropped_2.pixelColor(2, 2) == QColor("#3B82F6")

    captured = CapturedScreen(
        image=img,
        virtual_geometry=virtual,
        screen_geometries=geoms,
        backend_name="wayland-portal",
    )
    fake_screens = [SimpleNamespace(geometry=lambda g=g: g) for g in geoms]
    slices = slice_captured_per_screen(captured, fake_screens)  # type: ignore[arg-type]

    assert len(slices) == 3
    expected_colors = (QColor("#EF4444"), QColor("#22C55E"), QColor("#3B82F6"))
    for idx, (_scr, sub) in enumerate(slices):
        assert sub.virtual_geometry == geoms[idx]
        assert sub.image.size() == geoms[idx].size()
        assert sub.image.pixelColor(2, 2) == expected_colors[idx]


def test_wayland_portal_capture_with_mocked_bus(monkeypatch, tmp_path: Path) -> None:
    png_path = tmp_path / "portal_shot.png"
    sample = QImage(320, 200, QImage.Format.Format_ARGB32_Premultiplied)
    sample.fill(QColor("#6366F1"))
    assert sample.save(str(png_path), "PNG")

    connect_calls: list[tuple] = []
    disconnect_calls: list[tuple] = []
    captured_slot = []

    class FakeReply:
        def type(self):
            return QDBusMessage.MessageType.ReplyMessage

        def arguments(self):
            return [QDBusObjectPath("/org/freedesktop/portal/desktop/request/1_42/tok")]

    class FakeMsg:
        def __init__(self, code: int, uri: str) -> None:
            self._args = [code, {"uri": uri}]

        def arguments(self):
            return self._args

    class FakeBus:
        def isConnected(self) -> bool:
            return True

        def baseService(self) -> str:
            return ":1.42"

        def connect(self, *args) -> bool:
            assert len(args) == 5
            assert callable(args[4])
            connect_calls.append(args)
            captured_slot.append(args[4])
            return True

        def disconnect(self, *args) -> bool:
            assert len(args) == 5
            disconnect_calls.append(args)
            return True

        def call(self, msg: QDBusMessage) -> FakeReply:
            assert msg.member() == "Screenshot"
            # Simular llegada inmediata de la señal Response antes del QEventLoop
            captured_slot[-1](FakeMsg(0, QUrl.fromLocalFile(str(png_path)).toString()))
            return FakeReply()

    class FakeIface:
        def __init__(self, *args) -> None:
            pass

        def isValid(self) -> bool:
            return True

    fake_bus = FakeBus()
    monkeypatch.setattr(
        "pantallazo.capture.wayland_portal.QDBusConnection.sessionBus",
        lambda: fake_bus,
    )
    monkeypatch.setattr(
        "pantallazo.capture.wayland_portal.QDBusInterface",
        FakeIface,
    )
    monkeypatch.setattr(
        "pantallazo.capture.wayland_portal._collect_screen_geometry",
        lambda: (QRect(0, 0, 320, 200), [QRect(0, 0, 320, 200)]),
    )

    backend = WaylandPortalCaptureBackend()
    result = backend.capture()

    assert result.backend_name == "wayland-portal"
    assert result.image.size() == sample.size()
    assert result.image.pixelColor(10, 10) == QColor("#6366F1")
    assert len(connect_calls) >= 1
    assert len(disconnect_calls) == len(connect_calls)


def test_wayland_portal_focused_permission_retry(monkeypatch, tmp_path: Path) -> None:
    png_path = tmp_path / "retry_shot.png"
    sample = QImage(320, 200, QImage.Format.Format_ARGB32_Premultiplied)
    sample.fill(QColor("#22C55E"))
    assert sample.save(str(png_path), "PNG")

    captured_slot = []
    call_count = 0
    interactive_flags: list[bool] = []
    clicked_dialog = False

    class FakeReply:
        def type(self):
            return QDBusMessage.MessageType.ReplyMessage

        def arguments(self):
            return [QDBusObjectPath("/org/freedesktop/portal/desktop/request/1_43/tok")]

    class FakeMsg:
        def __init__(self, code: int, results: dict) -> None:
            self._args = [code, results]

        def arguments(self):
            return self._args

    class FakeBus:
        def isConnected(self) -> bool:
            return True

        def baseService(self) -> str:
            return ":1.43"

        def connect(self, *args) -> bool:
            captured_slot.append(args[4])
            return True

        def disconnect(self, *args) -> bool:
            return True

        def call(self, msg: QDBusMessage) -> FakeReply:
            nonlocal call_count
            call_count += 1
            opts = msg.arguments()[1]
            interactive_flags.append(bool(opts.get("interactive", False)))
            if call_count == 1:
                # Primer intento rechazado por foco/permiso (código 2)
                captured_slot[-1](FakeMsg(2, {}))
            else:
                # Segundo intento tras pulsar botón + captura limpia final (código 0)
                captured_slot[-1](
                    FakeMsg(0, {"uri": QUrl.fromLocalFile(str(png_path)).toString()})
                )
            return FakeReply()

    class FakeIface:
        def __init__(self, *args) -> None:
            pass

        def isValid(self) -> bool:
            return True

    fake_bus = FakeBus()
    monkeypatch.setattr(
        "pantallazo.capture.wayland_portal.QDBusConnection.sessionBus",
        lambda: fake_bus,
    )
    monkeypatch.setattr(
        "pantallazo.capture.wayland_portal.QDBusInterface",
        FakeIface,
    )
    monkeypatch.setattr(
        "pantallazo.capture.wayland_portal._collect_screen_geometry",
        lambda: (QRect(0, 0, 320, 200), [QRect(0, 0, 320, 200)]),
    )

    def _click_permission_button() -> None:
        nonlocal clicked_dialog
        modal = QApplication.activeModalWidget()
        if modal is not None and hasattr(modal, "_request_btn"):
            assert modal._interactive_btn.isHidden()
            clicked_dialog = True
            modal._request_btn.click()
        else:
            QTimer.singleShot(20, _click_permission_button)

    QTimer.singleShot(20, _click_permission_button)

    backend = WaylandPortalCaptureBackend()
    result = backend.capture()

    assert clicked_dialog
    assert call_count == 3
    assert interactive_flags == [False, False, False]
    assert result.image.pixelColor(10, 10) == QColor("#22C55E")


def test_app_sets_desktop_file_name(monkeypatch) -> None:
    import pantallazo.app as app_mod

    monkeypatch.setattr(app_mod, "_try_trigger_tray_via_ipc", lambda *a, **kw: True)
    rc = app_mod.main(["capture", "--mode", "region"])
    assert rc == 0
    assert QGuiApplication.desktopFileName() == "pantallazo"
