"""Anotación de texto editable con contorno de contraste."""

from __future__ import annotations

from PyQt6.QtCore import QPointF, QRectF
from PyQt6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPainter

from pantallazo.annotations.base import AnnotationItem


class TextItem(AnnotationItem):
    """Etiqueta de texto con soporte de sombra sutil para legibilidad."""

    def __init__(
        self,
        position: QPointF,
        text: str,
        color: QColor,
        thickness: int,
        font_family: str = "Sans Serif",
    ) -> None:
        super().__init__(color, thickness)
        self.position = QPointF(position)
        self.text = text
        self.font_family = font_family

    @property
    def font_size(self) -> int:
        return max(13, min(48, 12 + self.thickness * 2))

    def _font(self) -> QFont:
        font = QFont(self.font_family)
        font.setPixelSize(self.font_size)
        font.setWeight(QFont.Weight.DemiBold)
        return font

    def _text_rect(self) -> QRectF:
        metrics = QFontMetricsF(self._font())
        rect = metrics.boundingRect(self.text or " ")
        # Posicionar con esquina superior izquierda en self.position
        return QRectF(
            self.position.x(),
            self.position.y(),
            max(8.0, rect.width() + 4.0),
            max(float(self.font_size), rect.height()),
        )

    def paint(
        self,
        painter: QPainter,
        source_image: QImage | None = None,
        scale_x: float = 1.0,
        scale_y: float = 1.0,
    ) -> None:
        if not self.is_valid():
            return
        font = self._font()
        metrics = QFontMetricsF(font)
        baseline_y = self.position.y() + metrics.ascent()

        painter.save()
        painter.setFont(font)

        # Sombra sutil según luminancia para garantizar contraste
        shadow_color = (
            QColor(0, 0, 0, 175)
            if self.color.lightness() > 80
            else QColor(255, 255, 255, 190)
        )
        painter.setPen(shadow_color)
        painter.drawText(QPointF(self.position.x() + 1.5, baseline_y + 1.5), self.text)

        painter.setPen(self.color)
        painter.drawText(QPointF(self.position.x(), baseline_y), self.text)
        painter.restore()
        self.paint_selection_outline(painter)

    def bounding_rect(self) -> QRectF:
        return self._text_rect()

    def hit_test(self, point: QPointF, tolerance: float = 8.0) -> bool:
        return self._text_rect().adjusted(-tolerance, -tolerance, tolerance, tolerance).contains(
            point
        )

    def move_by(self, delta: QPointF) -> None:
        self.position += delta

    def is_valid(self) -> bool:
        return bool(self.text.strip())
