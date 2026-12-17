"""Gestor geométrico de la región de selección y sus 8 tiradores de redimensionado."""

from __future__ import annotations

from enum import Enum

from PyQt6.QtCore import QPointF, QRectF, Qt


class HandlePosition(str, Enum):
    """Identifica los tiradores de redimensionamiento o desplazamiento."""

    NONE = "none"
    TOP_LEFT = "top_left"
    TOP = "top"
    TOP_RIGHT = "top_right"
    RIGHT = "right"
    BOTTOM_RIGHT = "bottom_right"
    BOTTOM = "bottom"
    BOTTOM_LEFT = "bottom_left"
    LEFT = "left"
    MOVE = "move"


class SelectionManager:
    """Administra creación, redimensionado y movimiento de una selección rectangular."""

    HANDLE_RADIUS = 8.0

    def __init__(self, bounds: QRectF) -> None:
        self.bounds = QRectF(bounds)
        self.rect = QRectF()
        self._active_handle = HandlePosition.NONE
        self._drag_origin = QPointF()
        self._initial_rect = QRectF()

    @property
    def has_selection(self) -> bool:
        return self.rect.width() >= 4.0 and self.rect.height() >= 4.0

    def set_bounds(self, bounds: QRectF) -> None:
        self.bounds = QRectF(bounds)
        if self.has_selection:
            self.rect = self._clamp_rect(self.rect)

    def select_all(self) -> None:
        self.rect = QRectF(self.bounds)

    def clear(self) -> None:
        self.rect = QRectF()
        self._active_handle = HandlePosition.NONE

    def begin_new(self, pos: QPointF) -> None:
        clamped = self._clamp_point(pos)
        self._drag_origin = clamped
        self.rect = QRectF(clamped, clamped)

    def update_new(self, pos: QPointF) -> None:
        clamped = self._clamp_point(pos)
        self.rect = QRectF(self._drag_origin, clamped).normalized()

    def handle_points(self) -> dict[HandlePosition, QPointF]:
        if not self.has_selection:
            return {}
        r = self.rect
        cx = r.center().x()
        cy = r.center().y()
        return {
            HandlePosition.TOP_LEFT: QPointF(r.left(), r.top()),
            HandlePosition.TOP: QPointF(cx, r.top()),
            HandlePosition.TOP_RIGHT: QPointF(r.right(), r.top()),
            HandlePosition.RIGHT: QPointF(r.right(), cy),
            HandlePosition.BOTTOM_RIGHT: QPointF(r.right(), r.bottom()),
            HandlePosition.BOTTOM: QPointF(cx, r.bottom()),
            HandlePosition.BOTTOM_LEFT: QPointF(r.left(), r.bottom()),
            HandlePosition.LEFT: QPointF(r.left(), cy),
        }

    def hit_test_handle(self, pos: QPointF) -> HandlePosition:
        if not self.has_selection:
            return HandlePosition.NONE
        for handle, pt in self.handle_points().items():
            if (
                abs(pos.x() - pt.x()) <= self.HANDLE_RADIUS
                and abs(pos.y() - pt.y()) <= self.HANDLE_RADIUS
            ):
                return handle
        # También permitir agarrar los bordes sin estar exactamente sobre el punto medio
        r = self.rect
        edge_tol = 5.0
        on_left = abs(pos.x() - r.left()) <= edge_tol and r.top() <= pos.y() <= r.bottom()
        on_right = abs(pos.x() - r.right()) <= edge_tol and r.top() <= pos.y() <= r.bottom()
        on_top = abs(pos.y() - r.top()) <= edge_tol and r.left() <= pos.x() <= r.right()
        on_bottom = abs(pos.y() - r.bottom()) <= edge_tol and r.left() <= pos.x() <= r.right()

        if on_left and on_top:
            return HandlePosition.TOP_LEFT
        if on_right and on_top:
            return HandlePosition.TOP_RIGHT
        if on_left and on_bottom:
            return HandlePosition.BOTTOM_LEFT
        if on_right and on_bottom:
            return HandlePosition.BOTTOM_RIGHT
        if on_top:
            return HandlePosition.TOP
        if on_bottom:
            return HandlePosition.BOTTOM
        if on_left:
            return HandlePosition.LEFT
        if on_right:
            return HandlePosition.RIGHT
        return HandlePosition.NONE

    def begin_adjust(self, handle: HandlePosition, pos: QPointF) -> None:
        self._active_handle = handle
        self._drag_origin = QPointF(pos)
        self._initial_rect = QRectF(self.rect)

    def update_adjust(self, pos: QPointF) -> None:
        if self._active_handle == HandlePosition.NONE:
            return

        if self._active_handle == HandlePosition.MOVE:
            delta = pos - self._drag_origin
            moved = QRectF(self._initial_rect)
            moved.translate(delta)
            self.rect = self._clamp_moved_rect(moved)
            return

        clamped = self._clamp_point(pos)
        left = self._initial_rect.left()
        top = self._initial_rect.top()
        right = self._initial_rect.right()
        bottom = self._initial_rect.bottom()

        if self._active_handle in (
            HandlePosition.TOP_LEFT,
            HandlePosition.LEFT,
            HandlePosition.BOTTOM_LEFT,
        ):
            left = clamped.x()
        if self._active_handle in (
            HandlePosition.TOP_RIGHT,
            HandlePosition.RIGHT,
            HandlePosition.BOTTOM_RIGHT,
        ):
            right = clamped.x()
        if self._active_handle in (
            HandlePosition.TOP_LEFT,
            HandlePosition.TOP,
            HandlePosition.TOP_RIGHT,
        ):
            top = clamped.y()
        if self._active_handle in (
            HandlePosition.BOTTOM_LEFT,
            HandlePosition.BOTTOM,
            HandlePosition.BOTTOM_RIGHT,
        ):
            bottom = clamped.y()

        self.rect = QRectF(QPointF(left, top), QPointF(right, bottom)).normalized()

    def end_adjust(self) -> None:
        self._active_handle = HandlePosition.NONE

    def cursor_for_handle(self, handle: HandlePosition) -> Qt.CursorShape:
        mapping = {
            HandlePosition.TOP_LEFT: Qt.CursorShape.SizeFDiagCursor,
            HandlePosition.BOTTOM_RIGHT: Qt.CursorShape.SizeFDiagCursor,
            HandlePosition.TOP_RIGHT: Qt.CursorShape.SizeBDiagCursor,
            HandlePosition.BOTTOM_LEFT: Qt.CursorShape.SizeBDiagCursor,
            HandlePosition.TOP: Qt.CursorShape.SizeVerCursor,
            HandlePosition.BOTTOM: Qt.CursorShape.SizeVerCursor,
            HandlePosition.LEFT: Qt.CursorShape.SizeHorCursor,
            HandlePosition.RIGHT: Qt.CursorShape.SizeHorCursor,
            HandlePosition.MOVE: Qt.CursorShape.SizeAllCursor,
        }
        return mapping.get(handle, Qt.CursorShape.ArrowCursor)

    def _clamp_point(self, pt: QPointF) -> QPointF:
        x = max(self.bounds.left(), min(self.bounds.right(), pt.x()))
        y = max(self.bounds.top(), min(self.bounds.bottom(), pt.y()))
        return QPointF(x, y)

    def _clamp_rect(self, rect: QRectF) -> QRectF:
        norm = rect.normalized()
        left = max(self.bounds.left(), norm.left())
        top = max(self.bounds.top(), norm.top())
        right = min(self.bounds.right(), norm.right())
        bottom = min(self.bounds.bottom(), norm.bottom())
        return QRectF(QPointF(left, top), QPointF(right, bottom)).normalized()

    def _clamp_moved_rect(self, rect: QRectF) -> QRectF:
        w = min(rect.width(), self.bounds.width())
        h = min(rect.height(), self.bounds.height())
        x = max(self.bounds.left(), min(self.bounds.right() - w, rect.left()))
        y = max(self.bounds.top(), min(self.bounds.bottom() - h, rect.top()))
        return QRectF(x, y, w, h)
