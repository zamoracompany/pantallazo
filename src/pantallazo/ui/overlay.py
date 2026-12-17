"""Lienzo superpuesto de captura y anotación en tiempo real."""

from __future__ import annotations

from PyQt6.QtCore import QEvent, QPointF, QRectF, QSizeF, Qt, pyqtSignal
from PyQt6.QtGui import (
    QColor,
    QFont,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
    QPixmap,
    QScreen,
    QWheelEvent,
)
from PyQt6.QtWidgets import QLineEdit, QMessageBox, QWidget

from pantallazo.annotations import (
    AddItemCommand,
    AnnotationItem,
    ArrowItem,
    BlurItem,
    EllipseItem,
    FreehandItem,
    HighlighterItem,
    HistoryStack,
    MoveItemCommand,
    PixelateItem,
    RectItem,
    RemoveItemCommand,
    TextItem,
    ToolType,
)
from pantallazo.capture.base import CapturedScreen, CaptureMode
from pantallazo.config import DEFAULT_COLOR, DEFAULT_THICKNESS, MAX_THICKNESS, MIN_THICKNESS
from pantallazo.export import (
    copy_to_clipboard,
    quick_save_png,
    render_final_image,
    save_png_with_dialog,
)
from pantallazo.ui.icons import make_app_icon
from pantallazo.ui.selection import HandlePosition, SelectionManager
from pantallazo.ui.toolbar import FloatingToolbar


class CaptureOverlay(QWidget):
    """Ventana sin bordes con captura congelada, selección ajustable y anotaciones 2D."""

    copy_completed = pyqtSignal(bool)
    save_completed = pyqtSignal(str)
    capture_cancelled = pyqtSignal()

    _TOOL_SHORTCUTS: dict[int, ToolType] = {
        Qt.Key.Key_V: ToolType.SELECT,
        Qt.Key.Key_A: ToolType.ARROW,
        Qt.Key.Key_R: ToolType.RECTANGLE,
        Qt.Key.Key_E: ToolType.ELLIPSE,
        Qt.Key.Key_P: ToolType.FREEHAND,
        Qt.Key.Key_H: ToolType.HIGHLIGHTER,
        Qt.Key.Key_T: ToolType.TEXT,
        Qt.Key.Key_X: ToolType.PIXELATE,
        Qt.Key.Key_B: ToolType.BLUR,
    }

    def __init__(
        self,
        captured: CapturedScreen,
        initial_mode: CaptureMode = CaptureMode.REGION,
        parent: QWidget | None = None,
        target_screen: QScreen | None = None,
    ) -> None:
        super().__init__(parent)
        self._captured = captured
        self._initial_mode = initial_mode
        self._target_screen = target_screen
        self._source_image = captured.image
        self._bg_pixmap = QPixmap.fromImage(self._source_image)

        self.setWindowTitle("Pantallazo")
        self.setWindowIcon(make_app_icon())
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        if captured.backend_name in ("demo", "file"):
            self.setWindowFlags(Qt.WindowType.Window)
            self.resize(min(1280, self._source_image.width()), min(720, self._source_image.height()))
        else:
            self.setWindowFlags(
                Qt.WindowType.FramelessWindowHint
                | Qt.WindowType.WindowStaysOnTopHint
            )
            geom = target_screen.geometry() if target_screen is not None else captured.virtual_geometry
            self.setGeometry(geom)

        self._selection = SelectionManager(QRectF(self.rect()))
        self._history = HistoryStack()
        self._active_tool = ToolType.ARROW
        self._active_color = QColor(DEFAULT_COLOR)
        self._thickness = DEFAULT_THICKNESS

        self._drawing_selection = False
        self._adjusting_selection = False
        self._drawing_item: AnnotationItem | None = None
        self._selected_item: AnnotationItem | None = None
        self._moving_item = False
        self._move_last_pos = QPointF()
        self._move_total_delta = QPointF()

        self._text_editor: QLineEdit | None = None
        self._text_pos = QPointF()
        self._text_committing = False

        self._toolbar = FloatingToolbar(self)
        self._toolbar.hide()
        self._connect_toolbar()

        if initial_mode in (CaptureMode.FULLSCREEN, CaptureMode.MONITOR):
            self._selection.select_all()
            self._sync_toolbar_visibility()

    def _connect_toolbar(self) -> None:
        self._toolbar.tool_changed.connect(self.set_tool)
        self._toolbar.color_changed.connect(self.set_color)
        self._toolbar.thickness_changed.connect(self.set_thickness)
        self._toolbar.undo_requested.connect(self.undo)
        self._toolbar.redo_requested.connect(self.redo)
        self._toolbar.copy_requested.connect(self.export_to_clipboard)
        self._toolbar.save_requested.connect(self.export_save_dialog)
        self._toolbar.quick_save_requested.connect(self.export_quick_save)
        self._toolbar.fullscreen_requested.connect(self.select_full_screen)
        self._toolbar.cancel_requested.connect(self.cancel)

    @property
    def history(self) -> HistoryStack:
        return self._history

    @property
    def selection_manager(self) -> SelectionManager:
        return self._selection

    @property
    def toolbar(self) -> FloatingToolbar:
        return self._toolbar

    def start(self) -> None:
        """Muestra el overlay adaptado al entorno actual."""
        if self._captured.backend_name in ("demo", "file"):
            self.show()
        elif self._target_screen is not None:
            self.setGeometry(self._target_screen.geometry())
            self.winId()
            if self.windowHandle() is not None:
                self.windowHandle().setScreen(self._target_screen)
            self.showFullScreen()
        elif len(self._captured.screen_geometries) <= 1:
            self.showFullScreen()
        else:
            self.show()
        self.raise_()
        self.activateWindow()
        self._selection.set_bounds(QRectF(self.rect()))
        if self._initial_mode in (CaptureMode.FULLSCREEN, CaptureMode.MONITOR):
            self._selection.select_all()
            self._sync_toolbar_visibility()
        self.update()

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        self._selection.set_bounds(QRectF(self.rect()))
        if self._selection.has_selection:
            self._toolbar.reposition_for_selection(self._selection.rect, QRectF(self.rect()))

    def set_tool(self, tool: ToolType) -> None:
        self._commit_text_editor()
        self._active_tool = tool
        self._toolbar.set_active_tool(tool)
        if tool != ToolType.SELECT:
            self._clear_item_selection()
        self._update_cursor(self.mapFromGlobal(self.cursor().pos()))
        self.update()

    def set_color(self, color: QColor) -> None:
        self._active_color = QColor(color)
        self._toolbar.set_active_color(self._active_color)
        if self._selected_item is not None:
            self._selected_item.color = QColor(self._active_color)
            self.update()
        if self._text_editor is not None:
            self._style_text_editor(self._text_editor)

    def set_thickness(self, value: int) -> None:
        self._thickness = max(MIN_THICKNESS, min(MAX_THICKNESS, int(value)))
        self._toolbar.set_thickness(self._thickness)
        if self._selected_item is not None:
            self._selected_item.thickness = self._thickness
            self.update()

    def select_full_screen(self) -> None:
        self._commit_text_editor()
        self._selection.select_all()
        self._sync_toolbar_visibility()
        self.update()

    def undo(self) -> None:
        self._commit_text_editor()
        if self._history.undo():
            self._clear_item_selection()
            self._refresh_history_buttons()
            self.update()

    def redo(self) -> None:
        self._commit_text_editor()
        if self._history.redo():
            self._clear_item_selection()
            self._refresh_history_buttons()
            self.update()

    def cancel(self) -> None:
        self._discard_text_editor()
        self._toolbar.hide()
        self.hide()
        self.capture_cancelled.emit()

    def build_output_image(self):
        """Renderiza la región seleccionada con todas las anotaciones aplicadas."""
        if not self._selection.has_selection:
            return None
        return render_final_image(
            self._source_image,
            self._selection.rect,
            QSizeF(self.size()),
            self._history.items,
        )

    def export_to_clipboard(self) -> None:
        self._commit_text_editor()
        image = self.build_output_image()
        if image is None or image.isNull():
            return
        ok, needs_holder = copy_to_clipboard(image)
        if not ok:
            QMessageBox.warning(self, "Pantallazo", "No se pudo copiar al portapapeles.")
            return
        self._toolbar.hide()
        self.hide()
        self.copy_completed.emit(needs_holder)

    def export_quick_save(self) -> None:
        self._commit_text_editor()
        image = self.build_output_image()
        if image is None or image.isNull():
            return
        try:
            saved = quick_save_png(image)
        except OSError as exc:
            QMessageBox.critical(self, "Error al guardar", str(exc))
            return
        self._toolbar.hide()
        self.hide()
        self.save_completed.emit(str(saved))

    def export_save_dialog(self) -> None:
        self._commit_text_editor()
        image = self.build_output_image()
        if image is None or image.isNull():
            return
        try:
            saved = save_png_with_dialog(self, image)
        except OSError as exc:
            QMessageBox.critical(self, "Error al guardar", str(exc))
            return
        if saved is None:
            return
        self._toolbar.hide()
        self.hide()
        self.save_completed.emit(str(saved))

    def _refresh_history_buttons(self) -> None:
        self._toolbar.set_history_state(self._history.can_undo(), self._history.can_redo())

    def _clear_item_selection(self) -> None:
        if self._selected_item is not None:
            self._selected_item.selected = False
            self._selected_item = None

    def _sync_toolbar_visibility(self) -> None:
        if self._selection.has_selection:
            self._toolbar.show()
            self._toolbar.reposition_for_selection(self._selection.rect, QRectF(self.rect()))
            self._refresh_history_buttons()
        else:
            self._toolbar.hide()

    def _create_item_for_tool(self, pos: QPointF) -> AnnotationItem | None:
        c = QColor(self._active_color)
        t = self._thickness
        if self._active_tool == ToolType.ARROW:
            return ArrowItem(pos, pos, c, t)
        if self._active_tool == ToolType.RECTANGLE:
            return RectItem(pos, pos, c, t)
        if self._active_tool == ToolType.ELLIPSE:
            return EllipseItem(pos, pos, c, t)
        if self._active_tool == ToolType.FREEHAND:
            return FreehandItem(pos, c, t)
        if self._active_tool == ToolType.HIGHLIGHTER:
            return HighlighterItem(pos, c, t)
        if self._active_tool == ToolType.PIXELATE:
            return PixelateItem(pos, pos, c, t)
        if self._active_tool == ToolType.BLUR:
            return BlurItem(pos, pos, c, t)
        return None

    def _style_text_editor(self, editor: QLineEdit) -> None:
        px = max(13, min(48, 12 + self._thickness * 2))
        editor.setFont(QFont("Sans Serif", px, QFont.Weight.DemiBold))
        f = editor.font()
        f.setPixelSize(px)
        editor.setFont(f)
        editor.setStyleSheet(
            f"""
            QLineEdit {{
                background: rgba(15, 23, 42, 160);
                color: {self._active_color.name()};
                border: 1px dashed #38BDF8;
                border-radius: 4px;
                padding: 2px 6px;
            }}
            """
        )

    def _open_text_editor(self, pos: QPointF) -> None:
        self._commit_text_editor()
        self._text_pos = QPointF(pos)
        editor = QLineEdit(self)
        self._style_text_editor(editor)
        editor.setPlaceholderText("Escribe y pulsa Enter…")
        editor.resize(240, 36)
        x = max(8, min(self.width() - editor.width() - 8, int(pos.x())))
        y = max(8, min(self.height() - editor.height() - 8, int(pos.y())))
        editor.move(x, y)
        editor.installEventFilter(self)
        editor.returnPressed.connect(self._commit_text_editor)
        editor.show()
        editor.setFocus()
        self._text_editor = editor

    def _commit_text_editor(self) -> None:
        if self._text_editor is None or self._text_committing:
            return
        self._text_committing = True
        try:
            editor = self._text_editor
            text = editor.text()
            self._text_editor = None
            editor.removeEventFilter(self)
            editor.deleteLater()
            if text.strip():
                item = TextItem(
                    self._text_pos,
                    text,
                    QColor(self._active_color),
                    self._thickness,
                )
                self._history.push(AddItemCommand(item))
                self._refresh_history_buttons()
                self.update()
        finally:
            self._text_committing = False

    def _discard_text_editor(self) -> None:
        if self._text_editor is None:
            return
        editor = self._text_editor
        self._text_editor = None
        editor.removeEventFilter(self)
        editor.deleteLater()

    def eventFilter(self, watched, event) -> bool:  # type: ignore[override]
        if watched is self._text_editor and event.type() == QEvent.Type.KeyPress:
            if isinstance(event, QKeyEvent) and event.key() == Qt.Key.Key_Escape:
                self._discard_text_editor()
                self.setFocus()
                return True
        if watched is self._text_editor and event.type() == QEvent.Type.FocusOut:
            self._commit_text_editor()
        return super().eventFilter(watched, event)

    def _hit_test_items(self, pos: QPointF) -> AnnotationItem | None:
        for item in reversed(self._history.items):
            if item.hit_test(pos):
                return item
        return None

    def _update_cursor(self, pos: QPointF) -> None:
        if not self._selection.has_selection:
            self.setCursor(Qt.CursorShape.CrossCursor)
            return
        handle = self._selection.hit_test_handle(pos)
        if handle != HandlePosition.NONE:
            self.setCursor(self._selection.cursor_for_handle(handle))
            return
        if self._selection.rect.contains(pos):
            if self._active_tool == ToolType.SELECT:
                hit = self._hit_test_items(pos)
                self.setCursor(
                    Qt.CursorShape.OpenHandCursor if hit else Qt.CursorShape.SizeAllCursor
                )
            elif self._active_tool == ToolType.TEXT:
                self.setCursor(Qt.CursorShape.IBeamCursor)
            else:
                self.setCursor(Qt.CursorShape.CrossCursor)
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            if event.button() == Qt.MouseButton.RightButton:
                self.cancel()
            return

        pos = event.position()

        if self._text_editor is not None:
            if not self._text_editor.geometry().contains(pos.toPoint()):
                self._commit_text_editor()
            else:
                return

        if not self._selection.has_selection:
            self._drawing_selection = True
            self._selection.begin_new(pos)
            self._toolbar.hide()
            self.update()
            return

        handle = self._selection.hit_test_handle(pos)
        if handle != HandlePosition.NONE:
            self._adjusting_selection = True
            self._selection.begin_adjust(handle, pos)
            self._toolbar.hide()
            self.update()
            return

        if not self._selection.rect.contains(pos):
            # Empezar nueva selección si aún no hay anotaciones y se arrastra fuera
            if not self._history.items:
                self._drawing_selection = True
                self._selection.begin_new(pos)
                self._toolbar.hide()
                self.update()
            return

        if self._active_tool == ToolType.SELECT:
            hit = self._hit_test_items(pos)
            self._clear_item_selection()
            if hit is not None:
                hit.selected = True
                self._selected_item = hit
                self._moving_item = True
                self._move_last_pos = QPointF(pos)
                self._move_total_delta = QPointF()
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
            else:
                self._adjusting_selection = True
                self._selection.begin_adjust(HandlePosition.MOVE, pos)
                self._toolbar.hide()
            self.update()
            return

        if self._active_tool == ToolType.TEXT:
            self._open_text_editor(pos)
            return

        self._drawing_item = self._create_item_for_tool(pos)
        self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        pos = event.position()
        shift = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)

        if self._drawing_selection:
            self._selection.update_new(pos)
            self.update()
            return

        if self._adjusting_selection:
            self._selection.update_adjust(pos)
            self.update()
            return

        if self._moving_item and self._selected_item is not None:
            step = pos - self._move_last_pos
            self._selected_item.move_by(step)
            self._move_last_pos = QPointF(pos)
            self._move_total_delta += step
            self.update()
            return

        if self._drawing_item is not None:
            self._drawing_item.update_end(pos, shift_pressed=shift)
            self.update()
            return

        self._update_cursor(pos)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return

        if self._drawing_selection:
            self._drawing_selection = False
            if not self._selection.has_selection:
                self._selection.clear()
            self._sync_toolbar_visibility()
            self.update()
            return

        if self._adjusting_selection:
            self._adjusting_selection = False
            self._selection.end_adjust()
            self._sync_toolbar_visibility()
            self.update()
            return

        if self._moving_item and self._selected_item is not None:
            self._moving_item = False
            if (
                abs(self._move_total_delta.x()) >= 1.0
                or abs(self._move_total_delta.y()) >= 1.0
            ):
                self._history.push(
                    MoveItemCommand(self._selected_item, self._move_total_delta),
                    already_executed=True,
                )
                self._refresh_history_buttons()
            self._update_cursor(event.position())
            self.update()
            return

        if self._drawing_item is not None:
            item = self._drawing_item
            self._drawing_item = None
            if item.is_valid():
                self._history.push(AddItemCommand(item))
                self._refresh_history_buttons()
            self.update()

    def wheelEvent(self, event: QWheelEvent) -> None:
        delta = event.angleDelta().y()
        if delta == 0:
            return
        step = 1 if delta > 0 else -1
        self.set_thickness(self._thickness + step)
        event.accept()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        mods = event.modifiers()
        ctrl = bool(mods & Qt.KeyboardModifier.ControlModifier)
        shift = bool(mods & Qt.KeyboardModifier.ShiftModifier)

        if key == Qt.Key.Key_Escape:
            if self._text_editor is not None:
                self._discard_text_editor()
                return
            self.cancel()
            return

        if ctrl and key == Qt.Key.Key_Z:
            self.redo() if shift else self.undo()
            return
        if ctrl and key == Qt.Key.Key_Y:
            self.redo()
            return
        if ctrl and key == Qt.Key.Key_C:
            self.export_to_clipboard()
            return
        if ctrl and key == Qt.Key.Key_S:
            self.export_quick_save() if shift else self.export_save_dialog()
            return
        if ctrl and key == Qt.Key.Key_A:
            self.select_full_screen()
            return

        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not ctrl:
            self.export_to_clipboard()
            return

        if key in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace) and self._selected_item is not None:
            item = self._selected_item
            self._clear_item_selection()
            self._history.push(RemoveItemCommand(item))
            self._refresh_history_buttons()
            self.update()
            return

        if not ctrl and not mods & Qt.KeyboardModifier.AltModifier:
            tool = self._TOOL_SHORTCUTS.get(key)
            if tool is not None:
                self.set_tool(tool)
                return

        super().keyPressEvent(event)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        canvas_rect = QRectF(self.rect())
        try:
            # 1. Fondo congelado a tamaño completo sin parpadeos
            painter.drawPixmap(self.rect(), self._bg_pixmap)

            # 2. Velo oscuro fuera de la selección (OddEvenFill)
            mask = QPainterPath()
            mask.setFillRule(Qt.FillRule.OddEvenFill)
            mask.addRect(canvas_rect)
            if self._selection.has_selection:
                mask.addRect(self._selection.rect)
            painter.fillPath(mask, QColor(0, 0, 0, 120))

            # 3. Anotaciones dentro de la región seleccionada
            if self._selection.has_selection:
                scale_x = self._source_image.width() / max(1.0, float(self.width()))
                scale_y = self._source_image.height() / max(1.0, float(self.height()))
                painter.save()
                painter.setClipRect(self._selection.rect)
                for item in self._history.items:
                    item.paint(
                        painter,
                        source_image=self._source_image,
                        scale_x=scale_x,
                        scale_y=scale_y,
                    )
                if self._drawing_item is not None:
                    self._drawing_item.paint(
                        painter,
                        source_image=self._source_image,
                        scale_x=scale_x,
                        scale_y=scale_y,
                    )
                painter.restore()

                self._paint_selection_chrome(painter, self._selection.rect)
            else:
                self._paint_empty_hint(painter, canvas_rect)
        finally:
            painter.end()

    def _paint_selection_chrome(self, painter: QPainter, rect: QRectF) -> None:
        # Borde de selección
        painter.save()
        painter.setPen(QPen(QColor("#818CF8"), 2.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(rect)

        # 8 tiradores de ajuste
        painter.setPen(QPen(QColor("#6366F1"), 1.8))
        painter.setBrush(QColor("#FFFFFF"))
        for pt in self._selection.handle_points().values():
            painter.drawEllipse(pt, 4.5, 4.5)

        # Etiqueta de dimensiones (W x H px)
        scale_x = self._source_image.width() / max(1.0, float(self.width()))
        scale_y = self._source_image.height() / max(1.0, float(self.height()))
        pw = int(round(rect.width() * scale_x))
        ph = int(round(rect.height() * scale_y))
        dim_text = f"{pw} × {ph} px"

        font = QFont("Sans Serif", 10, QFont.Weight.DemiBold)
        painter.setFont(font)
        fm = painter.fontMetrics()
        tw = fm.horizontalAdvance(dim_text) + 16
        th = fm.height() + 8
        badge_x = rect.left()
        badge_y = rect.top() - th - 6
        if badge_y < 6:
            badge_y = rect.top() + 6
        badge = QRectF(badge_x, badge_y, tw, th)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(24, 24, 32, 225))
        painter.drawRoundedRect(badge, 6, 6)
        painter.setPen(QColor("#F8FAFC"))
        painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, dim_text)
        painter.restore()

    def _paint_empty_hint(self, painter: QPainter, canvas_rect: QRectF) -> None:
        hint = "Arrastra para seleccionar área  •  Ctrl+A pantalla completa  •  Esc cancelar"
        font = QFont("Sans Serif", 12, QFont.Weight.Medium)
        painter.save()
        painter.setFont(font)
        fm = painter.fontMetrics()
        tw = fm.horizontalAdvance(hint) + 32
        th = fm.height() + 16
        box = QRectF(
            canvas_rect.center().x() - tw * 0.5,
            28.0,
            tw,
            th,
        )
        painter.setPen(QPen(QColor("#3F3F46"), 1.0))
        painter.setBrush(QColor(24, 24, 32, 225))
        painter.drawRoundedRect(box, 10, 10)
        painter.setPen(QColor("#F8FAFC"))
        painter.drawText(box, Qt.AlignmentFlag.AlignCenter, hint)
        painter.restore()
