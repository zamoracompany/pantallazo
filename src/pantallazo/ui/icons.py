"""Generador de iconos vectoriales nítidos dibujados con QPainter."""

from __future__ import annotations

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import (
    QColor,
    QFont,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
)


def _new_pixmap(size: int = 24) -> tuple[QPixmap, QPainter]:
    dpr = 2
    pix = QPixmap(size * dpr, size * dpr)
    pix.setDevicePixelRatio(dpr)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    return pix, painter


def make_tool_icon(name: str, color: str = "#E4E4E7") -> QIcon:
    """Crea un icono 24x24 para herramientas y acciones de la barra."""
    pix, p = _new_pixmap(24)
    fg = QColor(color)
    pen = QPen(fg, 1.9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)

    try:
        if name == "select":
            poly = QPolygonF([
                QPointF(6.0, 4.5),
                QPointF(6.0, 18.0),
                QPointF(9.8, 14.4),
                QPointF(12.6, 19.5),
                QPointF(14.7, 18.4),
                QPointF(11.9, 13.3),
                QPointF(16.8, 13.3),
            ])
            p.setBrush(fg)
            p.setPen(QPen(fg, 1.1, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            p.drawPolygon(poly)

        elif name == "arrow":
            p.drawLine(QPointF(5.5, 18.5), QPointF(18.0, 6.0))
            p.drawLine(QPointF(11.0, 5.5), QPointF(18.5, 5.5))
            p.drawLine(QPointF(18.5, 5.5), QPointF(18.5, 13.0))

        elif name == "rectangle":
            p.drawRoundedRect(QRectF(4.8, 6.0, 14.4, 12.0), 1.8, 1.8)

        elif name == "ellipse":
            p.drawEllipse(QRectF(4.8, 6.0, 14.4, 12.0))

        elif name == "freehand":
            path = QPainterPath(QPointF(4.8, 16.5))
            path.cubicTo(QPointF(8.5, 5.0), QPointF(13.0, 19.5), QPointF(19.2, 7.5))
            p.drawPath(path)

        elif name == "highlighter":
            p.setPen(QPen(QColor("#FACC15"), 4.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(5.5, 16.5), QPointF(18.5, 16.5))
            p.setPen(pen)
            p.drawLine(QPointF(8.0, 13.5), QPointF(15.5, 5.5))
            p.drawLine(QPointF(10.5, 14.5), QPointF(17.5, 7.5))

        elif name == "text":
            font = QFont("Sans Serif", 14, QFont.Weight.Bold)
            p.setFont(font)
            p.setPen(fg)
            p.drawText(QRectF(0, 0, 24, 24), Qt.AlignmentFlag.AlignCenter, "T")

        elif name == "pixelate":
            p.setPen(Qt.PenStyle.NoPen)
            for r in range(3):
                for c in range(3):
                    alpha = 235 if (r + c) % 2 == 0 else 105
                    c_fg = QColor(fg)
                    c_fg.setAlpha(alpha)
                    p.setBrush(c_fg)
                    p.drawRect(QRectF(5.0 + c * 4.8, 5.0 + r * 4.8, 4.3, 4.3))

        elif name == "blur":
            p.setPen(Qt.PenStyle.NoPen)
            for radius, alpha in ((8.0, 55), (5.5, 105), (3.0, 185)):
                c_fg = QColor(fg)
                c_fg.setAlpha(alpha)
                p.setBrush(c_fg)
                p.drawEllipse(QPointF(12.0, 12.0), radius, radius)

        elif name == "undo":
            p.drawArc(QRectF(6.0, 8.5, 12.0, 10.0), 0, 180 * 16)
            p.drawLine(QPointF(9.5, 8.5), QPointF(6.0, 8.5))
            p.drawLine(QPointF(6.0, 8.5), QPointF(8.5, 5.5))
            p.drawLine(QPointF(6.0, 8.5), QPointF(9.0, 11.2))

        elif name == "redo":
            p.drawArc(QRectF(6.0, 8.5, 12.0, 10.0), 0, 180 * 16)
            p.drawLine(QPointF(14.5, 8.5), QPointF(18.0, 8.5))
            p.drawLine(QPointF(18.0, 8.5), QPointF(15.5, 5.5))
            p.drawLine(QPointF(18.0, 8.5), QPointF(15.0, 11.2))

        elif name == "copy":
            p.drawRoundedRect(QRectF(8.5, 7.5, 10.0, 11.5), 1.5, 1.5)
            p.drawLine(QPointF(6.0, 15.5), QPointF(6.0, 5.5))
            p.drawLine(QPointF(6.0, 5.5), QPointF(14.5, 5.5))

        elif name == "save":
            p.drawRoundedRect(QRectF(5.0, 5.0, 14.0, 14.0), 1.8, 1.8)
            p.drawRect(QRectF(8.0, 5.0, 8.0, 4.8))
            p.drawRect(QRectF(8.0, 13.2, 8.0, 5.8))

        elif name == "quick_save":
            p.drawLine(QPointF(12.0, 5.0), QPointF(12.0, 14.5))
            p.drawLine(QPointF(8.2, 10.8), QPointF(12.0, 14.8))
            p.drawLine(QPointF(15.8, 10.8), QPointF(12.0, 14.8))
            p.drawLine(QPointF(5.5, 18.5), QPointF(18.5, 18.5))

        elif name == "fullscreen":
            # Cuatro esquinas de pantalla completa
            for (x0, y0, dx, dy) in (
                (5.0, 5.0, 4.2, 4.2),
                (19.0, 5.0, -4.2, 4.2),
                (5.0, 19.0, 4.2, -4.2),
                (19.0, 19.0, -4.2, -4.2),
            ):
                p.drawLine(QPointF(x0, y0), QPointF(x0 + dx, y0))
                p.drawLine(QPointF(x0, y0), QPointF(x0, y0 + dy))

        elif name == "close":
            p.setPen(QPen(QColor("#F87171"), 2.1, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(6.5, 6.5), QPointF(17.5, 17.5))
            p.drawLine(QPointF(17.5, 6.5), QPointF(6.5, 17.5))
    finally:
        p.end()

    return QIcon(pix)


def make_app_icon() -> QIcon:
    """Icono principal de Pantallazo para ventana y bandeja del sistema."""
    pix, p = _new_pixmap(32)
    try:
        grad = QLinearGradient(0, 0, 32, 32)
        grad.setColorAt(0.0, QColor("#6366F1"))
        grad.setColorAt(1.0, QColor("#EC4899"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(grad)
        p.drawRoundedRect(QRectF(2, 2, 28, 28), 7, 7)

        pen = QPen(QColor("#FFFFFF"), 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        # Visor de captura + destello
        for (x0, y0, dx, dy) in (
            (8.0, 8.0, 4.5, 4.5),
            (24.0, 8.0, -4.5, 4.5),
            (8.0, 24.0, 4.5, -4.5),
            (24.0, 24.0, -4.5, -4.5),
        ):
            p.drawLine(QPointF(x0, y0), QPointF(x0 + dx, y0))
            p.drawLine(QPointF(x0, y0), QPointF(x0, y0 + dy))
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QPointF(16.0, 16.0), 3.0, 3.0)
    finally:
        p.end()
    return QIcon(pix)
