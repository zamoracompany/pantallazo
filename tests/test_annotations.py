"""Pruebas para las herramientas de anotación 2D y privacidad."""

from __future__ import annotations

from PyQt6.QtCore import QPointF, QRect, QRectF
from PyQt6.QtGui import QColor, QImage, QPainter

from pantallazo.annotations import (
    ArrowItem,
    BlurItem,
    EllipseItem,
    FreehandItem,
    HighlighterItem,
    PixelateItem,
    RectItem,
    TextItem,
)


def _sample_striped_image(width: int = 200, height: int = 200) -> QImage:
    img = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(QColor("#FFFFFF"))
    painter = QPainter(img)
    try:
        for x in range(0, width, 4):
            painter.fillRect(
                QRect(x, 0, 2, height),
                QColor("#111827") if (x // 4) % 2 == 0 else QColor("#EF4444"),
            )
    finally:
        painter.end()
    return img


def test_vector_items_hit_test_and_move() -> None:
    arrow = ArrowItem(QPointF(10, 10), QPointF(110, 10), QColor("#EF4444"), 4)
    assert arrow.is_valid()
    assert arrow.hit_test(QPointF(60, 12))
    assert not arrow.hit_test(QPointF(60, 50))
    arrow.move_by(QPointF(0, 40))
    assert arrow.hit_test(QPointF(60, 50))

    rect = RectItem(QPointF(20, 20), QPointF(120, 120), QColor("#3B82F6"), 3)
    assert rect.hit_test(QPointF(20, 70))
    assert not rect.hit_test(QPointF(70, 70))  # Interior hueco
    rect.update_end(QPointF(80, 40), shift_pressed=True)
    assert rect.bounding_rect().width() == rect.bounding_rect().height()

    ellipse = EllipseItem(QPointF(50, 50), QPointF(150, 110), QColor("#22C55E"), 3)
    assert ellipse.hit_test(QPointF(100, 50))
    assert not ellipse.hit_test(QPointF(100, 80))

    free = FreehandItem(QPointF(0, 0), QColor("#F97316"), 4)
    free.update_end(QPointF(20, 0))
    free.update_end(QPointF(40, 10))
    assert free.is_valid()
    assert free.hit_test(QPointF(10, 1))

    hi = HighlighterItem(QPointF(10, 100), QColor("#EAB308"), 4)
    hi.update_end(QPointF(90, 100))
    assert hi.is_valid()
    assert hi.hit_test(QPointF(50, 105))


def test_text_item_paint_and_bounds() -> None:
    txt = TextItem(QPointF(20, 30), "Hola Pantallazo", QColor("#FFFFFF"), 4)
    assert txt.is_valid()
    bounds = txt.bounding_rect()
    assert bounds.width() > 20
    assert bounds.height() > 10
    assert txt.hit_test(bounds.center())
    txt.move_by(QPointF(15, 10))
    assert txt.position == QPointF(35, 40)


def test_pixelate_and_blur_alter_only_target_region() -> None:
    src = _sample_striped_image(200, 200)

    # Pixelado en [40..120, 40..120]
    pix_out = src.copy()
    pix_item = PixelateItem(QPointF(40, 40), QPointF(120, 120), QColor("#000000"), 6)
    p1 = QPainter(pix_out)
    try:
        pix_item.paint(p1, source_image=src, scale_x=1.0, scale_y=1.0)
    finally:
        p1.end()

    # Fuera de la región debe permanecer idéntico
    assert pix_out.pixelColor(10, 10) == src.pixelColor(10, 10)
    # Dentro de la región deben existir cambios por promediado de bloques
    changed_pix = sum(
        1
        for y in range(45, 115, 3)
        for x in range(45, 115, 2)
        if pix_out.pixelColor(x, y) != src.pixelColor(x, y)
    )
    assert changed_pix > 10

    # Desenfoque en [40..120, 40..120]
    blur_out = src.copy()
    blur_item = BlurItem(QPointF(40, 40), QPointF(120, 120), QColor("#000000"), 6)
    p2 = QPainter(blur_out)
    try:
        blur_item.paint(p2, source_image=src, scale_x=1.0, scale_y=1.0)
    finally:
        p2.end()

    assert blur_out.pixelColor(15, 15) == src.pixelColor(15, 15)
    changed_blur = sum(
        1
        for y in range(45, 115, 3)
        for x in range(45, 115, 2)
        if blur_out.pixelColor(x, y) != src.pixelColor(x, y)
    )
    assert changed_blur > 10
