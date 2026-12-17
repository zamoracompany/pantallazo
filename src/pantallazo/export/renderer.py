"""Renderizado compuesto de la región recortada con todas sus anotaciones."""

from __future__ import annotations

from collections.abc import Sequence

from PyQt6.QtCore import QRect, QRectF, QSizeF
from PyQt6.QtGui import QImage, QPainter

from pantallazo.annotations.base import AnnotationItem


def render_final_image(
    source_image: QImage,
    selection_logical: QRectF,
    canvas_size: QSizeF,
    items: Sequence[AnnotationItem],
) -> QImage:
    """Genera la imagen PNG final recortada a `selection_logical` con resolución nativa."""
    if source_image.isNull():
        return QImage()

    norm_sel = selection_logical.normalized()
    canvas_w = max(1.0, float(canvas_size.width()))
    canvas_h = max(1.0, float(canvas_size.height()))

    scale_x = source_image.width() / canvas_w
    scale_y = source_image.height() / canvas_h

    phys_x = int(round(norm_sel.x() * scale_x))
    phys_y = int(round(norm_sel.y() * scale_y))
    phys_w = max(1, int(round(norm_sel.width() * scale_x)))
    phys_h = max(1, int(round(norm_sel.height() * scale_y)))

    phys_rect = QRect(phys_x, phys_y, phys_w, phys_h).intersected(source_image.rect())
    if phys_rect.isEmpty():
        return QImage()

    cropped = source_image.copy(phys_rect)
    if cropped.format() != QImage.Format.Format_ARGB32_Premultiplied:
        cropped = cropped.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    cropped.setDevicePixelRatio(source_image.devicePixelRatio())

    painter = QPainter(cropped)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

    try:
        painter.translate(-float(phys_rect.x()), -float(phys_rect.y()))
        painter.scale(scale_x, scale_y)

        for item in items:
            was_selected = item.selected
            item.selected = False
            try:
                item.paint(painter, source_image=source_image, scale_x=scale_x, scale_y=scale_y)
            finally:
                item.selected = was_selected
    finally:
        painter.end()

    return cropped
