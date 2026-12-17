"""Fábrica de backends y utilidades de captura."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from PyQt6.QtCore import QPointF, QRect, QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QImage, QLinearGradient, QPainter, QPen

from pantallazo.capture.base import (
    CaptureBackend,
    CaptureCancelledError,
    CapturedScreen,
    CaptureError,
    CaptureMode,
)
from pantallazo.capture.qt_backend import QtScreenCaptureBackend
from pantallazo.capture.wayland_portal import (
    GnomeScreenshotCliBackend,
    GrimCaptureBackend,
    WaylandPortalCaptureBackend,
    slice_captured_per_screen,
)


def create_capture_backend() -> CaptureBackend:
    """Selecciona el backend óptimo según sistema operativo y servidor gráfico."""
    if sys.platform.startswith("linux"):
        session_type = os.environ.get("XDG_SESSION_TYPE", "").lower()
        if session_type == "wayland":
            candidates: list[CaptureBackend] = [
                WaylandPortalCaptureBackend(),
                GrimCaptureBackend(),
                GnomeScreenshotCliBackend(),
            ]
            for backend in candidates:
                if backend.is_available():
                    return backend
            return candidates[0]
    return QtScreenCaptureBackend()


def capture_screen_with_fallback(screen_index: int | None = None) -> CapturedScreen:
    """Ejecuta la captura probando backends alternativos si el principal falla."""
    primary = create_capture_backend()
    try:
        return primary.capture(screen_index=screen_index)
    except CaptureCancelledError:
        raise
    except CaptureError as primary_err:
        if sys.platform.startswith("linux") and os.environ.get("XDG_SESSION_TYPE", "").lower() == "wayland":
            fallbacks: list[CaptureBackend] = [
                GrimCaptureBackend(),
                GnomeScreenshotCliBackend(),
            ]
            for fb in fallbacks:
                if fb.name == primary.name or not fb.is_available():
                    continue
                try:
                    return fb.capture(screen_index=screen_index)
                except CaptureCancelledError:
                    raise
                except CaptureError:
                    continue
        raise primary_err


def capture_from_file(path: Path) -> CapturedScreen:
    """Carga una imagen existente desde disco para probar anotaciones y exportación."""
    image = QImage(str(path))
    if image.isNull():
        raise CaptureError(f"No se pudo abrir la imagen: {path}")
    rect = QRect(0, 0, image.width(), image.height())
    return CapturedScreen(
        image=image,
        virtual_geometry=rect,
        screen_geometries=[rect],
        backend_name="file",
    )


def create_demo_capture(width: int = 1280, height: int = 720) -> CapturedScreen:
    """Genera un lienzo sintético de demostración sin requerir permisos de captura."""
    image = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    try:
        grad = QLinearGradient(0, 0, width, height)
        grad.setColorAt(0.0, QColor("#0F172A"))
        grad.setColorAt(0.5, QColor("#1E293B"))
        grad.setColorAt(1.0, QColor("#312E81"))
        painter.fillRect(0, 0, width, height, grad)

        # Ventana simulada para probar recortes, texto y desenfoque
        card = QRectF(width * 0.14, height * 0.15, width * 0.72, height * 0.68)
        painter.setPen(QPen(QColor("#475569"), 2))
        painter.setBrush(QColor("#F8FAFC"))
        painter.drawRoundedRect(card, 14, 14)

        header = QRectF(card.left(), card.top(), card.width(), 44)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#E2E8F0"))
        painter.drawRoundedRect(header, 14, 14)

        for idx, dot_color in enumerate(("#EF4444", "#F59E0B", "#10B981")):
            painter.setBrush(QColor(dot_color))
            painter.drawEllipse(QPointF(card.left() + 24 + idx * 20, card.top() + 22), 6, 6)

        painter.setPen(QColor("#0F172A"))
        painter.setFont(QFont("Sans Serif", 20, QFont.Weight.Bold))
        painter.drawText(
            QRectF(card.left() + 36, card.top() + 72, card.width() - 72, 40),
            "Pantallazo — Modo Demostración",
        )

        painter.setPen(QColor("#334155"))
        painter.setFont(QFont("Sans Serif", 13))
        painter.drawText(
            QRectF(card.left() + 36, card.top() + 124, card.width() - 72, 60),
            "Arrastra con el ratón para seleccionar una región y probar flechas, rectángulos, texto y pixelado.",
        )

        # Bloque con datos simulados ideales para probar pixelado/desenfoque
        secret_box = QRectF(card.left() + 36, card.top() + 210, 380, 90)
        painter.setBrush(QColor("#DBEAFE"))
        painter.setPen(QPen(QColor("#3B82F6"), 1.5))
        painter.drawRoundedRect(secret_box, 10, 10)
        painter.setPen(QColor("#1E3A8A"))
        painter.setFont(QFont("Monospace", 13, QFont.Weight.Bold))
        painter.drawText(
            secret_box.adjusted(16, 16, -16, -16),
            "API_KEY=demo-9941-secret-token\nIP: 192.168.1.42",
        )
    finally:
        painter.end()

    rect = QRect(0, 0, width, height)
    return CapturedScreen(
        image=image,
        virtual_geometry=rect,
        screen_geometries=[rect],
        backend_name="demo",
    )


__all__ = [
    "CaptureBackend",
    "CaptureCancelledError",
    "CapturedScreen",
    "CaptureError",
    "CaptureMode",
    "GnomeScreenshotCliBackend",
    "GrimCaptureBackend",
    "QtScreenCaptureBackend",
    "WaylandPortalCaptureBackend",
    "capture_from_file",
    "capture_screen_with_fallback",
    "create_capture_backend",
    "create_demo_capture",
    "slice_captured_per_screen",
]
