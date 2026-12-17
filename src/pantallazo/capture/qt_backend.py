"""Backend de captura nativo de Qt para X11, Windows y fallback."""

from __future__ import annotations

from PyQt6.QtCore import QRect, Qt
from PyQt6.QtGui import QGuiApplication, QImage, QPainter

from pantallazo.capture.base import CaptureBackend, CapturedScreen, CaptureError


class QtScreenCaptureBackend(CaptureBackend):
    """Captura pantallas mediante `QScreen.grabWindow(0)`."""

    name = "qt"

    def is_available(self) -> bool:
        return QGuiApplication.instance() is not None and bool(QGuiApplication.screens())

    def capture(self, screen_index: int | None = None) -> CapturedScreen:
        screens = QGuiApplication.screens()
        if not screens:
            raise CaptureError("No se detectaron pantallas disponibles en Qt.")

        if screen_index is not None:
            if screen_index < 0 or screen_index >= len(screens):
                raise CaptureError(
                    f"Índice de monitor inválido: {screen_index} (disponibles: 0..{len(screens) - 1})."
                )
            target = screens[screen_index]
            pixmap = target.grabWindow(0)
            image = pixmap.toImage()
            if image.isNull():
                raise CaptureError("QScreen.grabWindow devolvió una imagen vacía.")
            geom = target.geometry()
            return CapturedScreen(
                image=image,
                virtual_geometry=geom,
                screen_geometries=[geom],
                backend_name=self.name,
            )

        virtual_geom = QRect()
        screen_geoms: list[QRect] = []
        max_dpr = 1.0
        for screen in screens:
            geom = screen.geometry()
            screen_geoms.append(geom)
            virtual_geom = virtual_geom.united(geom)
            max_dpr = max(max_dpr, float(screen.devicePixelRatio() or 1.0))

        if len(screens) == 1:
            pixmap = screens[0].grabWindow(0)
            image = pixmap.toImage()
            if image.isNull():
                raise CaptureError("QScreen.grabWindow devolvió una imagen vacía.")
            return CapturedScreen(
                image=image,
                virtual_geometry=virtual_geom,
                screen_geometries=screen_geoms,
                backend_name=self.name,
            )

        canvas_w = max(1, round(virtual_geom.width() * max_dpr))
        canvas_h = max(1, round(virtual_geom.height() * max_dpr))
        composite = QImage(canvas_w, canvas_h, QImage.Format.Format_ARGB32_Premultiplied)
        composite.fill(Qt.GlobalColor.black)

        painter = QPainter(composite)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        try:
            for screen in screens:
                pix = screen.grabWindow(0)
                if pix.isNull():
                    continue
                geom = screen.geometry()
                dest = QRect(
                    round((geom.x() - virtual_geom.x()) * max_dpr),
                    round((geom.y() - virtual_geom.y()) * max_dpr),
                    round(geom.width() * max_dpr),
                    round(geom.height() * max_dpr),
                )
                painter.drawPixmap(dest, pix)
        finally:
            painter.end()

        composite.setDevicePixelRatio(max_dpr)
        return CapturedScreen(
            image=composite,
            virtual_geometry=virtual_geom,
            screen_geometries=screen_geoms,
            backend_name=self.name,
        )
