"""Constantes de configuración global de Pantallazo."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QStandardPaths

PALETTE: list[str] = [
    "#EF4444",  # Rojo
    "#F97316",  # Naranja
    "#EAB308",  # Amarillo
    "#22C55E",  # Verde
    "#3B82F6",  # Azul
    "#A855F7",  # Púrpura
    "#FFFFFF",  # Blanco
    "#111827",  # Negro / Gris muy oscuro
]

DEFAULT_COLOR = "#EF4444"
DEFAULT_THICKNESS = 4
MIN_THICKNESS = 1
MAX_THICKNESS = 24

IPC_SERVER_NAME = "pantallazo-ipc-v1"


def get_default_save_dir() -> Path:
    """Devuelve el directorio por defecto donde guardar capturas PNG."""
    pictures_loc = QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.PicturesLocation
    )
    if pictures_loc:
        return Path(pictures_loc) / "Pantallazo"
    return Path.home() / "Pictures" / "Pantallazo"


DEFAULT_SAVE_DIR: Path = Path.home() / "Pictures" / "Pantallazo"
