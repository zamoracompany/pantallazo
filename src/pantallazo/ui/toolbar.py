"""Barra de herramientas flotante para seleccionar herramientas, color, grosor y salida."""

from __future__ import annotations

from PyQt6.QtCore import QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QButtonGroup,
    QColorDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QSlider,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from pantallazo.annotations.base import ToolType
from pantallazo.config import (
    DEFAULT_COLOR,
    DEFAULT_THICKNESS,
    MAX_THICKNESS,
    MIN_THICKNESS,
    PALETTE,
)
from pantallazo.ui.icons import make_tool_icon


class FloatingToolbar(QFrame):
    """Barra flotante moderna posicionada dinámicamente junto a la selección."""

    tool_changed = pyqtSignal(object)
    color_changed = pyqtSignal(QColor)
    thickness_changed = pyqtSignal(int)
    undo_requested = pyqtSignal()
    redo_requested = pyqtSignal()
    copy_requested = pyqtSignal()
    save_requested = pyqtSignal()
    quick_save_requested = pyqtSignal()
    fullscreen_requested = pyqtSignal()
    cancel_requested = pyqtSignal()

    _TOOL_DEFS: list[tuple[ToolType, str, str]] = [
        (ToolType.SELECT, "select", "Seleccionar / Mover (V)"),
        (ToolType.ARROW, "arrow", "Flecha (A)"),
        (ToolType.RECTANGLE, "rectangle", "Rectángulo (R)"),
        (ToolType.ELLIPSE, "ellipse", "Elipse / Círculo (E)"),
        (ToolType.FREEHAND, "freehand", "Lápiz libre (P)"),
        (ToolType.HIGHLIGHTER, "highlighter", "Resaltador (H)"),
        (ToolType.TEXT, "text", "Texto (T)"),
        (ToolType.PIXELATE, "pixelate", "Pixelar zona (X)"),
        (ToolType.BLUR, "blur", "Desenfocar zona (B)"),
    ]

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("FloatingToolbar")
        self._current_color = QColor(DEFAULT_COLOR)
        self._tool_buttons: dict[ToolType, QToolButton] = {}
        self._color_buttons: list[tuple[QToolButton, QColor]] = []

        self._build_ui()
        self._apply_styles()
        self.set_active_tool(ToolType.ARROW)
        self.set_active_color(self._current_color)
        self.set_thickness(DEFAULT_THICKNESS)
        self.adjustSize()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 8)
        root.setSpacing(6)

        # Fila 1: Herramientas de anotación + historial + acciones de salida
        top_row = QHBoxLayout()
        top_row.setSpacing(4)

        self._tool_group = QButtonGroup(self)
        self._tool_group.setExclusive(True)

        for tool, icon_name, tooltip in self._TOOL_DEFS:
            btn = QToolButton(self)
            btn.setCheckable(True)
            btn.setIcon(make_tool_icon(icon_name))
            btn.setIconSize(QSize(20, 20))
            btn.setFixedSize(32, 32)
            btn.setToolTip(tooltip)
            btn.clicked.connect(lambda _checked, t=tool: self._emit_tool(t))
            self._tool_group.addButton(btn)
            self._tool_buttons[tool] = btn
            top_row.addWidget(btn)

        top_row.addWidget(self._make_separator())

        self._undo_btn = self._make_action_btn("undo", "Deshacer (Ctrl+Z)")
        self._undo_btn.clicked.connect(self.undo_requested.emit)
        top_row.addWidget(self._undo_btn)

        self._redo_btn = self._make_action_btn("redo", "Rehacer (Ctrl+Y / Ctrl+Shift+Z)")
        self._redo_btn.clicked.connect(self.redo_requested.emit)
        top_row.addWidget(self._redo_btn)

        top_row.addWidget(self._make_separator())

        copy_btn = self._make_action_btn("copy", "Copiar al portapapeles (Ctrl+C / Enter)")
        copy_btn.clicked.connect(self.copy_requested.emit)
        top_row.addWidget(copy_btn)

        save_btn = self._make_action_btn("save", "Guardar como PNG (Ctrl+S)")
        save_btn.clicked.connect(self.save_requested.emit)
        top_row.addWidget(save_btn)

        qsave_btn = self._make_action_btn("quick_save", "Guardado rápido PNG (Ctrl+Shift+S)")
        qsave_btn.clicked.connect(self.quick_save_requested.emit)
        top_row.addWidget(qsave_btn)

        fs_btn = self._make_action_btn("fullscreen", "Seleccionar toda la pantalla (Ctrl+A)")
        fs_btn.clicked.connect(self.fullscreen_requested.emit)
        top_row.addWidget(fs_btn)

        close_btn = self._make_action_btn("close", "Cancelar (Esc)")
        close_btn.clicked.connect(self.cancel_requested.emit)
        top_row.addWidget(close_btn)

        root.addLayout(top_row)

        # Fila 2: Selector de color + slider de grosor
        bottom_row = QHBoxLayout()
        bottom_row.setSpacing(6)

        color_lbl = QLabel("Color:", self)
        color_lbl.setObjectName("MetaLabel")
        bottom_row.addWidget(color_lbl)

        for hex_color in PALETTE:
            qcol = QColor(hex_color)
            swatch = QToolButton(self)
            swatch.setFixedSize(20, 20)
            swatch.setToolTip(f"Color {hex_color}")
            swatch.clicked.connect(lambda _c, c=qcol: self._select_color(c))
            self._color_buttons.append((swatch, qcol))
            bottom_row.addWidget(swatch)

        self._custom_color_btn = QToolButton(self)
        self._custom_color_btn.setFixedSize(24, 20)
        self._custom_color_btn.setText("…")
        self._custom_color_btn.setToolTip("Elegir color personalizado")
        self._custom_color_btn.clicked.connect(self._open_color_dialog)
        bottom_row.addWidget(self._custom_color_btn)

        bottom_row.addSpacing(8)
        bottom_row.addWidget(self._make_separator())
        bottom_row.addSpacing(8)

        size_lbl = QLabel("Grosor:", self)
        size_lbl.setObjectName("MetaLabel")
        bottom_row.addWidget(size_lbl)

        self._thickness_slider = QSlider(Qt.Orientation.Horizontal, self)
        self._thickness_slider.setRange(MIN_THICKNESS, MAX_THICKNESS)
        self._thickness_slider.setFixedWidth(110)
        self._thickness_slider.setToolTip("Grosor de trazo / tamaño (rueda del ratón)")
        self._thickness_slider.valueChanged.connect(self._on_slider_changed)
        bottom_row.addWidget(self._thickness_slider)

        self._thickness_value_lbl = QLabel(f"{DEFAULT_THICKNESS} px", self)
        self._thickness_value_lbl.setObjectName("MetaLabel")
        self._thickness_value_lbl.setMinimumWidth(38)
        bottom_row.addWidget(self._thickness_value_lbl)

        bottom_row.addStretch(1)
        root.addLayout(bottom_row)

    def _make_action_btn(self, icon_name: str, tooltip: str) -> QToolButton:
        btn = QToolButton(self)
        btn.setIcon(make_tool_icon(icon_name))
        btn.setIconSize(QSize(20, 20))
        btn.setFixedSize(32, 32)
        btn.setToolTip(tooltip)
        return btn

    def _make_separator(self) -> QFrame:
        sep = QFrame(self)
        sep.setFrameShape(QFrame.Shape.VLine)
        sep.setFixedWidth(1)
        sep.setFixedHeight(20)
        sep.setObjectName("ToolbarSeparator")
        return sep

    def _apply_styles(self) -> None:
        self.setStyleSheet(
            """
            #FloatingToolbar {
                background-color: rgba(24, 24, 32, 240);
                border: 1px solid #3F3F46;
                border-radius: 10px;
            }
            #FloatingToolbar QToolButton {
                background-color: transparent;
                border: 1px solid transparent;
                border-radius: 6px;
                color: #E4E4E7;
            }
            #FloatingToolbar QToolButton:hover {
                background-color: rgba(255, 255, 255, 24);
            }
            #FloatingToolbar QToolButton:checked {
                background-color: #6366F1;
                border-color: #818CF8;
            }
            #FloatingToolbar QToolButton:disabled {
                opacity: 0.35;
            }
            #ToolbarSeparator {
                background-color: #3F3F46;
            }
            #MetaLabel {
                color: #CBD5E1;
                font-size: 11px;
                font-weight: 600;
            }
            QSlider::groove:horizontal {
                height: 4px;
                background: #3F3F46;
                border-radius: 2px;
            }
            QSlider::handle:horizontal {
                background: #818CF8;
                width: 12px;
                height: 12px;
                margin: -4px 0;
                border-radius: 6px;
            }
            """
        )

    def _emit_tool(self, tool: ToolType) -> None:
        self.tool_changed.emit(tool)

    def _select_color(self, color: QColor) -> None:
        self.set_active_color(color)
        self.color_changed.emit(QColor(color))

    def _open_color_dialog(self) -> None:
        chosen = QColorDialog.getColor(self._current_color, self, "Seleccionar color")
        if chosen.isValid():
            self._select_color(chosen)

    def _on_slider_changed(self, value: int) -> None:
        self._thickness_value_lbl.setText(f"{value} px")
        self.thickness_changed.emit(value)

    def set_active_tool(self, tool: ToolType) -> None:
        btn = self._tool_buttons.get(tool)
        if btn is not None:
            btn.setChecked(True)

    def set_active_color(self, color: QColor) -> None:
        self._current_color = QColor(color)
        target_name = self._current_color.name().lower()
        for btn, swatch_col in self._color_buttons:
            is_active = swatch_col.name().lower() == target_name
            border = "2px solid #F8FAFC" if is_active else "1px solid #52525B"
            btn.setStyleSheet(
                f"background-color: {swatch_col.name()}; border: {border}; border-radius: 10px;"
            )

    def set_thickness(self, value: int) -> None:
        clamped = max(MIN_THICKNESS, min(MAX_THICKNESS, int(value)))
        self._thickness_slider.blockSignals(True)
        self._thickness_slider.setValue(clamped)
        self._thickness_slider.blockSignals(False)
        self._thickness_value_lbl.setText(f"{clamped} px")

    def set_history_state(self, can_undo: bool, can_redo: bool) -> None:
        self._undo_btn.setEnabled(can_undo)
        self._redo_btn.setEnabled(can_redo)

    def reposition_for_selection(self, selection: QRectF, canvas_rect: QRectF) -> None:
        """Coloca la barra debajo, encima o dentro de la selección sin salir del lienzo."""
        self.adjustSize()
        tb_w = float(self.width())
        tb_h = float(self.height())
        margin = 10.0

        # Intentar alinear al borde derecho de la selección, debajo de ella
        x = selection.right() - tb_w
        if x < canvas_rect.left() + margin:
            x = selection.left()
        x = max(canvas_rect.left() + margin, min(canvas_rect.right() - tb_w - margin, x))

        below_y = selection.bottom() + margin
        above_y = selection.top() - tb_h - margin

        if below_y + tb_h <= canvas_rect.bottom() - margin:
            y = below_y
        elif above_y >= canvas_rect.top() + margin:
            y = above_y
        else:
            # Selección ocupa casi toda la pantalla: anclar dentro abajo centrado
            x = max(
                canvas_rect.left() + margin,
                min(canvas_rect.right() - tb_w - margin, canvas_rect.center().x() - tb_w * 0.5),
            )
            y = canvas_rect.bottom() - tb_h - 14.0

        self.move(int(round(x)), int(round(y)))
