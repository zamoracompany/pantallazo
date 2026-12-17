"""Pruebas de renderizado HiDPI, exportación PNG e instanciación de UI."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QPointF, QRect, QRectF, QSizeF
from PyQt6.QtGui import QColor, QGuiApplication, QImage

from pantallazo.annotations import ArrowItem, PixelateItem, RectItem, TextItem
from pantallazo.capture import CapturedScreen, create_demo_capture
from pantallazo.export import quick_save_png, render_final_image
from pantallazo.ui import CaptureOverlay


def test_render_final_image_hidpi_and_quick_save(tmp_path: Path) -> None:
    # Lienzo lógico 400x300 respaldado por imagen física 800x600 (2x HiDPI)
    src = QImage(800, 600, QImage.Format.Format_ARGB32_Premultiplied)
    src.fill(QColor("#F8FAFC"))

    items = [
        RectItem(QPointF(60, 60), QPointF(220, 180), QColor("#EF4444"), 4),
        ArrowItem(QPointF(50, 200), QPointF(180, 120), QColor("#3B82F6"), 4),
        TextItem(QPointF(70, 70), "Prueba", QColor("#111827"), 4),
        PixelateItem(QPointF(80, 110), QPointF(150, 150), QColor("#000000"), 4),
    ]

    selection = QRectF(50, 50, 200, 180)
    rendered = render_final_image(src, selection, QSizeF(400, 300), items)

    assert not rendered.isNull()
    assert rendered.width() == 400
    assert rendered.height() == 360

    # El rectángulo rojo debe haberse dibujado en la copia recortada (coordenada relativa ~20,20 física)
    assert rendered.pixelColor(20, 20) != QColor("#F8FAFC")

    out_path = quick_save_png(rendered, directory=tmp_path)
    assert out_path.exists()
    assert out_path.suffix == ".png"

    reloaded = QImage(str(out_path))
    assert not reloaded.isNull()
    assert reloaded.size() == rendered.size()


def test_overlay_instantiation_and_export_offscreen() -> None:
    captured = create_demo_capture(800, 600)
    overlay = CaptureOverlay(captured)
    overlay.start()

    overlay.select_full_screen()
    assert overlay.selection_manager.has_selection
    assert overlay.toolbar.isVisible()

    overlay.history.push(
        __import__("pantallazo.annotations", fromlist=["AddItemCommand"]).AddItemCommand(
            RectItem(QPointF(40, 40), QPointF(200, 140), QColor("#22C55E"), 4)
        )
    )
    out = overlay.build_output_image()
    assert out is not None
    assert not out.isNull()
    assert out.width() == 800
    assert out.height() == 600

    overlay.cancel()
    overlay.close()


def test_overlay_target_screen_winid_offscreen() -> None:
    screen = QGuiApplication.primaryScreen()
    assert screen is not None
    geom = screen.geometry()
    img = QImage(
        max(1, geom.width()),
        max(1, geom.height()),
        QImage.Format.Format_ARGB32_Premultiplied,
    )
    img.fill(QColor("#0F172A"))
    captured = CapturedScreen(
        image=img,
        virtual_geometry=QRect(geom),
        screen_geometries=[QRect(geom)],
        backend_name="wayland-portal",
    )
    overlay = CaptureOverlay(captured, target_screen=screen)
    overlay.start()
    assert overlay.windowHandle() is not None
    overlay.cancel()
    overlay.close()
