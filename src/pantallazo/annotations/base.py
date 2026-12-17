"""Tipos base y utilidades geométricas para anotaciones 2D."""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from enum import Enum

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QImage, QPainter, QPen


class ToolType(str, Enum):
    """Herramientas disponibles en el lienzo de anotación."""

    SELECT = "select"
    ARROW = "arrow"
    RECTANGLE = "rectangle"
    ELLIPSE = "ellipse"
    FREEHAND = "freehand"
    HIGHLIGHTER = "highlighter"
    TEXT = "text"
    PIXELATE = "pixelate"
    BLUR = "blur"


def point_to_segment_distance(point: QPointF, a: QPointF, b: QPointF) -> float:
    """Calcula la distancia euclidiana mínima entre un punto y un segmento AB."""
    dx = b.x() - a.x()
    dy = b.y() - a.y()
    len_sq = dx * dx + dy * dy
    if len_sq <= 1e-9:
        return math.hypot(point.x() - a.x(), point.y() - a.y())
    t = ((point.x() - a.x()) * dx + (point.y() - a.y()) * dy) / len_sq
    t = max(0.0, min(1.0, t))
    proj_x = a.x() + t * dx
    proj_y = a.y() + t * dy
    return math.hypot(point.x() - proj_x, point.y() - proj_y)


def constrained_endpoint(start: QPointF, end: QPointF) -> QPointF:
    """Devuelve el punto final ajustado a cuadrado/círculo (1:1) manteniendo el signo."""
    dx = end.x() - start.x()
    dy = end.y() - start.y()
    side = max(abs(dx), abs(dy))
    sx = 1.0 if dx >= 0 else -1.0
    sy = 1.0 if dy >= 0 else -1.0
    return QPointF(start.x() + sx * side, start.y() + sy * side)


class AnnotationItem(ABC):
    """Clase base para todas las anotaciones dibujables sobre la captura."""

    def __init__(self, color: QColor, thickness: int) -> None:
        self.color = QColor(color)
        self.thickness = max(1, int(thickness))
        self.selected = False

    @abstractmethod
    def paint(
        self,
        painter: QPainter,
        source_image: QImage | None = None,
        scale_x: float = 1.0,
        scale_y: float = 1.0,
    ) -> None:
        """Renderiza la anotación sobre el QPainter en coordenadas lógicas del lienzo."""

    def update_end(self, point: QPointF, shift_pressed: bool = False) -> None:
        """Actualiza el punto final mientras el usuario arrastra al crear la figura."""

    @abstractmethod
    def bounding_rect(self) -> QRectF:
        """Devuelve la caja envolvente aproximada en coordenadas lógicas."""

    @abstractmethod
    def hit_test(self, point: QPointF, tolerance: float = 8.0) -> bool:
        """Indica si `point` intercepta esta anotación."""

    @abstractmethod
    def move_by(self, delta: QPointF) -> None:
        """Desplaza la anotación en `delta`."""

    def is_valid(self) -> bool:
        """Indica si la anotación tiene tamaño suficiente para conservarse."""
        rect = self.bounding_rect()
        return rect.width() >= 2.0 or rect.height() >= 2.0

    def paint_selection_outline(self, painter: QPainter) -> None:
        """Dibuja un marco punteado sutil cuando la anotación está seleccionada."""
        if not self.selected:
            return
        rect = self.bounding_rect().adjusted(-5.0, -5.0, 5.0, 5.0)
        painter.save()
        pen = QPen(QColor("#38BDF8"), 1.5, Qt.PenStyle.DashLine)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(rect)
        painter.restore()
