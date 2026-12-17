"""Herramientas de privacidad: pixelado y desenfoque sobre la captura original."""

from __future__ import annotations

from PyQt6.QtCore import QPointF, QRect, QRectF, Qt
from PyQt6.QtGui import QColor, QImage, QPainter, QPen

from pantallazo.annotations.base import AnnotationItem


class _PrivacyRegionItem(AnnotationItem):
    """Base compartida para regiones rectangulares de ocultación de datos."""

    def __init__(
        self,
        start: QPointF,
        end: QPointF,
        color: QColor,
        thickness: int,
    ) -> None:
        super().__init__(color, thickness)
        self.start = QPointF(start)
        self.end = QPointF(end)

    def update_end(self, point: QPointF, shift_pressed: bool = False) -> None:
        self.end = QPointF(point)

    def _rect(self) -> QRectF:
        return QRectF(self.start, self.end).normalized()

    def _extract_source_patch(
        self,
        source_image: QImage,
        scale_x: float,
        scale_y: float,
        pad_px: int = 0,
    ) -> tuple[QRectF, QImage, QRectF] | None:
        logical_rect = self._rect()
        if logical_rect.width() < 2.0 or logical_rect.height() < 2.0:
            return None

        img_rect = source_image.rect()
        phys_x = int(round(logical_rect.x() * scale_x))
        phys_y = int(round(logical_rect.y() * scale_y))
        phys_w = max(1, int(round(logical_rect.width() * scale_x)))
        phys_h = max(1, int(round(logical_rect.height() * scale_y)))

        target_phys = QRect(phys_x, phys_y, phys_w, phys_h).intersected(img_rect)
        if target_phys.isEmpty():
            return None

        padded_phys = target_phys.adjusted(-pad_px, -pad_px, pad_px, pad_px).intersected(
            img_rect
        )
        patch = source_image.copy(padded_phys)
        if patch.isNull():
            return None

        inner_source = QRectF(
            float(target_phys.x() - padded_phys.x()),
            float(target_phys.y() - padded_phys.y()),
            float(target_phys.width()),
            float(target_phys.height()),
        )
        return logical_rect, patch, inner_source

    def bounding_rect(self) -> QRectF:
        return self._rect()

    def hit_test(self, point: QPointF, tolerance: float = 8.0) -> bool:
        return self._rect().adjusted(-tolerance, -tolerance, tolerance, tolerance).contains(point)

    def move_by(self, delta: QPointF) -> None:
        self.start += delta
        self.end += delta

    def is_valid(self) -> bool:
        rect = self._rect()
        return rect.width() >= 4.0 and rect.height() >= 4.0


class PixelateItem(_PrivacyRegionItem):
    """Aplica mosaico/pixelado real tomando los píxeles de la imagen original."""

    @property
    def block_size(self) -> int:
        return max(6, min(36, 4 + self.thickness * 2))

    def paint(
        self,
        painter: QPainter,
        source_image: QImage | None = None,
        scale_x: float = 1.0,
        scale_y: float = 1.0,
    ) -> None:
        rect = self._rect()
        if rect.width() < 2.0 or rect.height() < 2.0:
            return

        painter.save()
        if source_image is not None and not source_image.isNull():
            extracted = self._extract_source_patch(source_image, scale_x, scale_y, pad_px=0)
            if extracted is not None:
                logical_rect, patch, _ = extracted
                block = max(2, round(self.block_size * max(scale_x, scale_y)))
                small_w = max(1, patch.width() // block)
                small_h = max(1, patch.height() // block)
                down = patch.scaled(
                    small_w,
                    small_h,
                    Qt.AspectRatioMode.IgnoreAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                pixelated = down.scaled(
                    patch.width(),
                    patch.height(),
                    Qt.AspectRatioMode.IgnoreAspectRatio,
                    Qt.TransformationMode.FastTransformation,
                )
                painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
                painter.drawImage(logical_rect, pixelated, QRectF(pixelated.rect()))
        else:
            painter.fillRect(rect, QColor(30, 41, 59, 200))

        if self.selected:
            painter.setPen(QPen(QColor("#38BDF8"), 1.5, Qt.PenStyle.DashLine))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(rect)
        painter.restore()


class BlurItem(_PrivacyRegionItem):
    """Aplica desenfoque suave multipaso sobre la región seleccionada."""

    @property
    def radius(self) -> int:
        return max(4, min(32, 4 + self.thickness * 2))

    def paint(
        self,
        painter: QPainter,
        source_image: QImage | None = None,
        scale_x: float = 1.0,
        scale_y: float = 1.0,
    ) -> None:
        rect = self._rect()
        if rect.width() < 2.0 or rect.height() < 2.0:
            return

        painter.save()
        if source_image is not None and not source_image.isNull():
            factor = max(4, round(self.radius * 0.75 * max(scale_x, scale_y)))
            pad_px = min(24, factor)
            extracted = self._extract_source_patch(
                source_image, scale_x, scale_y, pad_px=pad_px
            )
            if extracted is not None:
                logical_rect, patch, inner_source = extracted
                pass1_w = max(1, patch.width() // factor)
                pass1_h = max(1, patch.height() // factor)
                blurred = patch.scaled(
                    pass1_w,
                    pass1_h,
                    Qt.AspectRatioMode.IgnoreAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                # Segundo suavizado intermedio para eliminar bandas de rejilla
                mid_w = max(1, patch.width() // max(2, factor // 2))
                mid_h = max(1, patch.height() // max(2, factor // 2))
                blurred = blurred.scaled(
                    mid_w,
                    mid_h,
                    Qt.AspectRatioMode.IgnoreAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                blurred = blurred.scaled(
                    patch.width(),
                    patch.height(),
                    Qt.AspectRatioMode.IgnoreAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
                painter.drawImage(logical_rect, blurred, inner_source)
        else:
            painter.fillRect(rect, QColor(15, 23, 42, 180))

        if self.selected:
            painter.setPen(QPen(QColor("#38BDF8"), 1.5, Qt.PenStyle.DashLine))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(rect)
        painter.restore()
