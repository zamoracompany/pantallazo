"""Modelos y contratos base para los backends de captura de pantalla."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum

from PyQt6.QtCore import QRect
from PyQt6.QtGui import QImage


class CaptureMode(str, Enum):
    """Modos de captura soportados por Pantallazo."""

    REGION = "region"
    FULLSCREEN = "fullscreen"
    MONITOR = "monitor"


class CaptureError(RuntimeError):
    """Error producido al intentar capturar la pantalla."""


class CaptureCancelledError(CaptureError):
    """El usuario o el sistema canceló la solicitud de captura."""


@dataclass(slots=True)
class CapturedScreen:
    """Resultado normalizado de una captura de pantalla."""

    image: QImage
    virtual_geometry: QRect
    screen_geometries: list[QRect]
    backend_name: str


class CaptureBackend(ABC):
    """Interfaz abstracta para implementaciones de captura por plataforma."""

    name: str = "base"

    @abstractmethod
    def is_available(self) -> bool:
        """Indica si el backend puede utilizarse en el entorno actual."""

    @abstractmethod
    def capture(self, screen_index: int | None = None) -> CapturedScreen:
        """Captura todo el escritorio virtual o un monitor específico."""
