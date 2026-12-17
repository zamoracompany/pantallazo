"""Acciones de exportación: portapapeles (X11/Wayland/Windows) y guardado en disco."""

from __future__ import annotations

import os
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import QBuffer, QIODevice
from PyQt6.QtGui import QGuiApplication, QImage
from PyQt6.QtWidgets import QFileDialog, QWidget

from pantallazo.config import get_default_save_dir


def default_filename() -> str:
    """Genera un nombre automático con fecha y hora."""
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    return f"pantallazo_{stamp}.png"


def quick_save_png(image: QImage, directory: Path | None = None) -> Path:
    """Guarda la imagen directamente como PNG con marca de tiempo."""
    target_dir = directory or get_default_save_dir()
    target_dir.mkdir(parents=True, exist_ok=True)

    candidate = target_dir / default_filename()
    if candidate.exists():
        stem = candidate.stem
        idx = 1
        while (target_dir / f"{stem}_{idx}.png").exists():
            idx += 1
        candidate = target_dir / f"{stem}_{idx}.png"

    if not image.save(str(candidate), "PNG"):
        raise OSError(f"No se pudo guardar la imagen PNG en {candidate}")
    return candidate


def save_png_with_dialog(
    parent: QWidget | None,
    image: QImage,
    directory: Path | None = None,
) -> Path | None:
    """Abre un diálogo nativo para elegir dónde guardar la captura."""
    target_dir = directory or get_default_save_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    initial_path = str(target_dir / default_filename())

    selected, _ = QFileDialog.getSaveFileName(
        parent,
        "Guardar captura",
        initial_path,
        "Imagen PNG (*.png);;Todos los archivos (*)",
    )
    if not selected:
        return None

    out_path = Path(selected)
    if out_path.suffix.lower() != ".png":
        out_path = out_path.with_suffix(".png")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    if not image.save(str(out_path), "PNG"):
        raise OSError(f"No se pudo guardar la imagen PNG en {out_path}")
    return out_path


def _image_to_png_bytes(image: QImage) -> bytes:
    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    try:
        image.save(buf, "PNG")
        return bytes(buf.data())
    finally:
        buf.close()


def copy_to_clipboard(image: QImage) -> tuple[bool, bool]:
    """Copia `image` al portapapeles.

    Devuelve `(exito, requiere_mantener_proceso)`:
    - En Wayland, si `wl-copy` está instalado, delega la persistencia al subproceso
      de `wl-copy` y devuelve `(True, False)`.
    - En otro caso usa `QClipboard` y marca `requiere_mantener_proceso=True` en Wayland
      para que la app no cierre antes de entregar la imagen a la app destino.
    """
    if image.isNull():
        return False, False

    is_wayland = os.environ.get("XDG_SESSION_TYPE", "").lower() == "wayland"
    if is_wayland and shutil.which("wl-copy") is not None:
        png_bytes = _image_to_png_bytes(image)
        if png_bytes:
            try:
                proc = subprocess.Popen(
                    ["wl-copy", "--type", "image/png"],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                assert proc.stdin is not None
                proc.stdin.write(png_bytes)
                proc.stdin.close()
                return True, False
            except OSError:
                pass

    clipboard = QGuiApplication.clipboard()
    if clipboard is None:
        return False, False
    clipboard.setImage(image)
    return True, is_wayland
