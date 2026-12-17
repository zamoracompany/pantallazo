"""Figuras vectoriales de anotación: flecha, rectángulo, elipse, lápiz y resaltador."""

from __future__ import annotations

import math

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen, QPolygonF

from pantallazo.annotations.base import (
    AnnotationItem,
    constrained_endpoint,
    point_to_segment_distance,
)


class ArrowItem(AnnotationItem):
    """Flecha direccional con cuerpo redondeado y punta triangular rellena."""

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
        if shift_pressed:
            # Snap a múltiplos de 45 grados
            dx = point.x() - self.start.x()
            dy = point.y() - self.start.y()
            length = math.hypot(dx, dy)
            if length > 1e-6:
                angle = math.atan2(dy, dx)
                snapped = round(angle / (math.pi / 4.0)) * (math.pi / 4.0)
                self.end = QPointF(
                    self.start.x() + length * math.cos(snapped),
                    self.start.y() + length * math.sin(snapped),
                )
                return
        self.end = QPointF(point)

    def _head_geometry(self) -> tuple[QPointF, QPolygonF]:
        dx = self.end.x() - self.start.x()
        dy = self.end.y() - self.start.y()
        length = math.hypot(dx, dy)
        if length < 1e-3:
            return self.end, QPolygonF()

        ux = dx / length
        uy = dy / length
        head_len = min(length * 0.55, max(14.0, self.thickness * 3.6))
        head_half_w = head_len * 0.52

        base = QPointF(self.end.x() - ux * head_len, self.end.y() - uy * head_len)
        px = -uy
        py = ux
        left = QPointF(base.x() + px * head_half_w, base.y() + py * head_half_w)
        right = QPointF(base.x() - px * head_half_w, base.y() - py * head_half_w)
        shaft_end = QPointF(
            self.end.x() - ux * (head_len * 0.72),
            self.end.y() - uy * (head_len * 0.72),
        )
        return shaft_end, QPolygonF([self.end, left, right])

    def paint(
        self,
        painter: QPainter,
        source_image: QImage | None = None,
        scale_x: float = 1.0,
        scale_y: float = 1.0,
    ) -> None:
        if not self.is_valid():
            return
        shaft_end, head_poly = self._head_geometry()
        painter.save()
        pen = QPen(
            self.color,
            float(self.thickness),
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
            Qt.PenJoinStyle.RoundJoin,
        )
        painter.setPen(pen)
        painter.drawLine(self.start, shaft_end)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self.color)
        painter.drawPolygon(head_poly)
        painter.restore()
        self.paint_selection_outline(painter)

    def bounding_rect(self) -> QRectF:
        pad = max(10.0, self.thickness * 2.5)
        return QRectF(self.start, self.end).normalized().adjusted(-pad, -pad, pad, pad)

    def hit_test(self, point: QPointF, tolerance: float = 8.0) -> bool:
        dist = point_to_segment_distance(point, self.start, self.end)
        return dist <= max(tolerance, self.thickness * 1.4)

    def move_by(self, delta: QPointF) -> None:
        self.start += delta
        self.end += delta

    def is_valid(self) -> bool:
        return math.hypot(self.end.x() - self.start.x(), self.end.y() - self.start.y()) >= 6.0


class RectItem(AnnotationItem):
    """Rectángulo con contorno configurable (Shift fuerza cuadrado)."""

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
        self.end = constrained_endpoint(self.start, point) if shift_pressed else QPointF(point)

    def _rect(self) -> QRectF:
        return QRectF(self.start, self.end).normalized()

    def paint(
        self,
        painter: QPainter,
        source_image: QImage | None = None,
        scale_x: float = 1.0,
        scale_y: float = 1.0,
    ) -> None:
        rect = self._rect()
        if rect.width() < 1.0 and rect.height() < 1.0:
            return
        painter.save()
        pen = QPen(
            self.color,
            float(self.thickness),
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.SquareCap,
            Qt.PenJoinStyle.MiterJoin,
        )
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(rect)
        painter.restore()
        self.paint_selection_outline(painter)

    def bounding_rect(self) -> QRectF:
        pad = self.thickness * 0.5
        return self._rect().adjusted(-pad, -pad, pad, pad)

    def hit_test(self, point: QPointF, tolerance: float = 8.0) -> bool:
        rect = self._rect()
        tol = max(tolerance, self.thickness)
        outer = rect.adjusted(-tol, -tol, tol, tol)
        if not outer.contains(point):
            return False
        inner = rect.adjusted(tol, tol, -tol, -tol)
        if inner.width() > 0 and inner.height() > 0 and inner.contains(point):
            return False
        return True

    def move_by(self, delta: QPointF) -> None:
        self.start += delta
        self.end += delta


class EllipseItem(AnnotationItem):
    """Elipse o círculo con contorno configurable (Shift fuerza círculo)."""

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
        self.end = constrained_endpoint(self.start, point) if shift_pressed else QPointF(point)

    def _rect(self) -> QRectF:
        return QRectF(self.start, self.end).normalized()

    def paint(
        self,
        painter: QPainter,
        source_image: QImage | None = None,
        scale_x: float = 1.0,
        scale_y: float = 1.0,
    ) -> None:
        rect = self._rect()
        if rect.width() < 1.0 and rect.height() < 1.0:
            return
        painter.save()
        pen = QPen(self.color, float(self.thickness), Qt.PenStyle.SolidLine)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(rect)
        painter.restore()
        self.paint_selection_outline(painter)

    def bounding_rect(self) -> QRectF:
        pad = self.thickness * 0.5
        return self._rect().adjusted(-pad, -pad, pad, pad)

    def hit_test(self, point: QPointF, tolerance: float = 8.0) -> bool:
        rect = self._rect()
        rx = rect.width() / 2.0
        ry = rect.height() / 2.0
        if rx < 1.0 or ry < 1.0:
            return False
        cx = rect.center().x()
        cy = rect.center().y()
        tol = max(tolerance, self.thickness)
        # Distancia normalizada al perímetro de la elipse
        nx = (point.x() - cx) / rx
        ny = (point.y() - cy) / ry
        norm = math.hypot(nx, ny)
        if norm < 1e-6:
            return min(rx, ry) <= tol
        approx_dist = abs(norm - 1.0) * min(rx, ry)
        return approx_dist <= tol

    def move_by(self, delta: QPointF) -> None:
        self.start += delta
        self.end += delta


class FreehandItem(AnnotationItem):
    """Trazo libre suavizado con curvas cuadráticas."""

    def __init__(
        self,
        start: QPointF,
        color: QColor,
        thickness: int,
    ) -> None:
        super().__init__(color, thickness)
        self.points: list[QPointF] = [QPointF(start)]

    def append_point(self, point: QPointF) -> None:
        if not self.points:
            self.points.append(QPointF(point))
            return
        last = self.points[-1]
        if math.hypot(point.x() - last.x(), point.y() - last.y()) >= 2.0:
            self.points.append(QPointF(point))

    def update_end(self, point: QPointF, shift_pressed: bool = False) -> None:
        self.append_point(point)

    def _build_path(self) -> QPainterPath:
        path = QPainterPath()
        if not self.points:
            return path
        path.moveTo(self.points[0])
        if len(self.points) == 1:
            path.lineTo(self.points[0] + QPointF(0.1, 0.1))
            return path
        if len(self.points) == 2:
            path.lineTo(self.points[1])
            return path
        for idx in range(1, len(self.points) - 1):
            curr = self.points[idx]
            nxt = self.points[idx + 1]
            mid = QPointF((curr.x() + nxt.x()) * 0.5, (curr.y() + nxt.y()) * 0.5)
            path.quadTo(curr, mid)
        path.lineTo(self.points[-1])
        return path

    def _stroke_width(self) -> float:
        return float(self.thickness)

    def _stroke_alpha(self) -> int:
        return self.color.alpha()

    def paint(
        self,
        painter: QPainter,
        source_image: QImage | None = None,
        scale_x: float = 1.0,
        scale_y: float = 1.0,
    ) -> None:
        if not self.points:
            return
        painter.save()
        draw_color = QColor(self.color)
        draw_color.setAlpha(self._stroke_alpha())
        pen = QPen(
            draw_color,
            self._stroke_width(),
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
            Qt.PenJoinStyle.RoundJoin,
        )
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(self._build_path())
        painter.restore()
        self.paint_selection_outline(painter)

    def bounding_rect(self) -> QRectF:
        if not self.points:
            return QRectF()
        xs = [p.x() for p in self.points]
        ys = [p.y() for p in self.points]
        pad = self._stroke_width() * 0.5
        return QRectF(
            min(xs) - pad,
            min(ys) - pad,
            (max(xs) - min(xs)) + pad * 2.0,
            (max(ys) - min(ys)) + pad * 2.0,
        )

    def hit_test(self, point: QPointF, tolerance: float = 8.0) -> bool:
        if not self.points:
            return False
        tol = max(tolerance, self._stroke_width() * 0.75)
        if len(self.points) == 1:
            return math.hypot(point.x() - self.points[0].x(), point.y() - self.points[0].y()) <= tol
        for a, b in zip(self.points, self.points[1:]):
            if point_to_segment_distance(point, a, b) <= tol:
                return True
        return False

    def move_by(self, delta: QPointF) -> None:
        self.points = [p + delta for p in self.points]

    def is_valid(self) -> bool:
        return len(self.points) >= 2


class HighlighterItem(FreehandItem):
    """Resaltador semitransparente ancho para subrayar texto o zonas clave."""

    def _stroke_width(self) -> float:
        return float(max(14, self.thickness * 4))

    def _stroke_alpha(self) -> int:
        return 95
