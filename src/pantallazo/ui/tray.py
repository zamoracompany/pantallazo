"""Icono de bandeja del sistema para lanzamientos instantáneos y persistencia Wayland."""

from __future__ import annotations

from collections.abc import Callable

from PyQt6.QtCore import QUrl
from PyQt6.QtGui import QAction, QDesktopServices, QGuiApplication
from PyQt6.QtWidgets import QMenu, QSystemTrayIcon

from pantallazo.capture.base import CaptureMode
from pantallazo.config import get_default_save_dir
from pantallazo.ui.icons import make_app_icon


class PantallazoTray(QSystemTrayIcon):
    """Bandeja de sistema con menú rápido de captura y acceso a la carpeta de PNGs."""

    def __init__(
        self,
        on_trigger: Callable[[CaptureMode, int | None], None],
        on_quit: Callable[[], None],
    ) -> None:
        super().__init__(make_app_icon())
        self._on_trigger = on_trigger
        self._on_quit = on_quit
        self.setToolTip("Pantallazo — Captura y anotación")

        self._menu = QMenu()
        self._build_menu()
        self.setContextMenu(self._menu)
        self.activated.connect(self._on_activated)

    def _build_menu(self) -> None:
        region_action = QAction("Capturar región", self._menu)
        region_action.triggered.connect(lambda: self._on_trigger(CaptureMode.REGION, None))
        self._menu.addAction(region_action)

        full_action = QAction("Capturar pantalla completa", self._menu)
        full_action.triggered.connect(lambda: self._on_trigger(CaptureMode.FULLSCREEN, None))
        self._menu.addAction(full_action)

        screens = QGuiApplication.screens()
        if len(screens) > 1:
            mon_menu = self._menu.addMenu("Capturar monitor")
            for idx, screen in enumerate(screens):
                geom = screen.geometry()
                label = f"Monitor {idx + 1} ({screen.name()} — {geom.width()}×{geom.height()})"
                act = QAction(label, mon_menu)
                act.triggered.connect(
                    lambda _checked=False, s_idx=idx: self._on_trigger(CaptureMode.MONITOR, s_idx)
                )
                mon_menu.addAction(act)

        self._menu.addSeparator()

        open_dir_action = QAction("Abrir carpeta de capturas", self._menu)
        open_dir_action.triggered.connect(self._open_save_dir)
        self._menu.addAction(open_dir_action)

        quit_action = QAction("Salir", self._menu)
        quit_action.triggered.connect(self._on_quit)
        self._menu.addAction(quit_action)

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self._on_trigger(CaptureMode.REGION, None)

    def _open_save_dir(self) -> None:
        save_dir = get_default_save_dir()
        save_dir.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(save_dir)))
