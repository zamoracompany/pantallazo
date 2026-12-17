"""Pruebas para el historial de comandos Undo/Redo."""

from __future__ import annotations

from PyQt6.QtCore import QPointF
from PyQt6.QtGui import QColor

from pantallazo.annotations import (
    AddItemCommand,
    HistoryStack,
    MoveItemCommand,
    RectItem,
    RemoveItemCommand,
)


def test_history_add_undo_redo() -> None:
    stack = HistoryStack()
    r1 = RectItem(QPointF(10, 10), QPointF(60, 60), QColor("#EF4444"), 3)
    r2 = RectItem(QPointF(20, 20), QPointF(80, 80), QColor("#3B82F6"), 4)

    stack.push(AddItemCommand(r1))
    stack.push(AddItemCommand(r2))
    assert stack.items == [r1, r2]
    assert stack.can_undo()
    assert not stack.can_redo()

    assert stack.undo()
    assert stack.items == [r1]
    assert stack.can_redo()

    assert stack.undo()
    assert stack.items == []
    assert not stack.can_undo()
    assert not stack.undo()

    assert stack.redo()
    assert stack.items == [r1]

    # Una nueva acción debe truncar la pila de rehacer
    r3 = RectItem(QPointF(30, 30), QPointF(90, 90), QColor("#22C55E"), 2)
    stack.push(AddItemCommand(r3))
    assert not stack.can_redo()
    assert stack.items == [r1, r3]


def test_history_remove_and_move() -> None:
    stack = HistoryStack()
    r1 = RectItem(QPointF(10, 10), QPointF(50, 50), QColor("#EF4444"), 2)
    r2 = RectItem(QPointF(100, 100), QPointF(150, 150), QColor("#3B82F6"), 2)
    stack.push(AddItemCommand(r1))
    stack.push(AddItemCommand(r2))

    # Borrar r1 y verificar que undo lo restaura en su índice original (0)
    stack.push(RemoveItemCommand(r1))
    assert stack.items == [r2]
    assert stack.undo()
    assert stack.items == [r1, r2]

    # Mover r2 y revertir
    stack.push(MoveItemCommand(r2, QPointF(25, -15)))
    assert r2.start == QPointF(125, 85)
    assert r2.end == QPointF(175, 135)
    assert stack.undo()
    assert r2.start == QPointF(100, 100)
    assert r2.end == QPointF(150, 150)
