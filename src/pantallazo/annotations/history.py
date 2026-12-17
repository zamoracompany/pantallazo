"""Pila de comandos Undo/Redo para las anotaciones del lienzo."""

from __future__ import annotations

from abc import ABC, abstractmethod

from PyQt6.QtCore import QPointF

from pantallazo.annotations.base import AnnotationItem


class Command(ABC):
    """Operación reversible sobre la lista de anotaciones."""

    @abstractmethod
    def execute(self, items: list[AnnotationItem]) -> None:
        """Aplica la operación."""

    @abstractmethod
    def undo(self, items: list[AnnotationItem]) -> None:
        """Revierte la operación."""


class AddItemCommand(Command):
    """Añade una nueva anotación al lienzo."""

    def __init__(self, item: AnnotationItem) -> None:
        self.item = item

    def execute(self, items: list[AnnotationItem]) -> None:
        if self.item not in items:
            items.append(self.item)

    def undo(self, items: list[AnnotationItem]) -> None:
        if self.item in items:
            items.remove(self.item)


class RemoveItemCommand(Command):
    """Elimina una anotación conservando su índice original."""

    def __init__(self, item: AnnotationItem, index: int | None = None) -> None:
        self.item = item
        self.index = index

    def execute(self, items: list[AnnotationItem]) -> None:
        if self.item in items:
            self.index = items.index(self.item)
            items.remove(self.item)

    def undo(self, items: list[AnnotationItem]) -> None:
        if self.item not in items:
            idx = len(items) if self.index is None else max(0, min(self.index, len(items)))
            items.insert(idx, self.item)


class MoveItemCommand(Command):
    """Desplaza una anotación existente."""

    def __init__(self, item: AnnotationItem, delta: QPointF) -> None:
        self.item = item
        self.delta = QPointF(delta)

    def execute(self, items: list[AnnotationItem]) -> None:
        self.item.move_by(self.delta)

    def undo(self, items: list[AnnotationItem]) -> None:
        self.item.move_by(-self.delta)


class HistoryStack:
    """Gestiona la lista activa de anotaciones y las pilas Undo / Redo."""

    def __init__(self) -> None:
        self.items: list[AnnotationItem] = []
        self._undo_stack: list[Command] = []
        self._redo_stack: list[Command] = []

    def push(self, command: Command, *, already_executed: bool = False) -> None:
        """Registra un comando y limpia la pila de rehacer."""
        if not already_executed:
            command.execute(self.items)
        self._undo_stack.append(command)
        self._redo_stack.clear()

    def can_undo(self) -> bool:
        return bool(self._undo_stack)

    def can_redo(self) -> bool:
        return bool(self._redo_stack)

    def undo(self) -> bool:
        if not self._undo_stack:
            return False
        cmd = self._undo_stack.pop()
        cmd.undo(self.items)
        self._redo_stack.append(cmd)
        return True

    def redo(self) -> bool:
        if not self._redo_stack:
            return False
        cmd = self._redo_stack.pop()
        cmd.execute(self.items)
        self._undo_stack.append(cmd)
        return True

    def clear(self) -> None:
        self.items.clear()
        self._undo_stack.clear()
        self._redo_stack.clear()
