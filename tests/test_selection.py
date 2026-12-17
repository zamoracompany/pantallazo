"""Pruebas para SelectionManager (creación, tiradores, inversión y movimiento)."""

from __future__ import annotations

from PyQt6.QtCore import QPointF, QRectF

from pantallazo.ui.selection import HandlePosition, SelectionManager


def test_selection_creation_and_clamping() -> None:
    mgr = SelectionManager(QRectF(0, 0, 800, 600))
    assert not mgr.has_selection

    mgr.begin_new(QPointF(100, 100))
    mgr.update_new(QPointF(950, 700))  # Fuera de límites: debe clampearse
    assert mgr.has_selection
    assert mgr.rect == QRectF(100, 100, 700, 500)


def test_selection_handles_and_inversion() -> None:
    mgr = SelectionManager(QRectF(0, 0, 800, 600))
    mgr.begin_new(QPointF(100, 100))
    mgr.update_new(QPointF(300, 300))

    # Hit-test en los 8 tiradores
    points = mgr.handle_points()
    assert len(points) == 8
    for expected_handle, pt in points.items():
        assert mgr.hit_test_handle(pt) == expected_handle

    # Redimensionar esquina inferior derecha invirtiendo más allá de la superior izquierda
    mgr.begin_adjust(HandlePosition.BOTTOM_RIGHT, QPointF(300, 300))
    mgr.update_adjust(QPointF(40, 50))
    mgr.end_adjust()
    assert mgr.rect == QRectF(40, 50, 60, 50)


def test_selection_move_clamped() -> None:
    mgr = SelectionManager(QRectF(0, 0, 500, 400))
    mgr.begin_new(QPointF(50, 50))
    mgr.update_new(QPointF(150, 150))

    mgr.begin_adjust(HandlePosition.MOVE, QPointF(100, 100))
    mgr.update_adjust(QPointF(600, 500))
    mgr.end_adjust()

    # Debe conservar el tamaño 100x100 pegado al borde inferior derecho
    assert mgr.rect == QRectF(400, 300, 100, 100)
