"""Graphing mode: function list, range controls and the plot."""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea,
    QVBoxLayout, QWidget,
)

from ..engine import CalcError, compile_function, evaluate, format_number
from .plot_canvas import Curve, PlotCanvas
from .theme import SERIES, set_role

_EXAMPLES = ("sin(x)", "x^2 - 3")


class FunctionRow(QWidget):
    """One function: colour swatch, input, remove button and message."""

    submitted = pyqtSignal()
    removed = pyqtSignal(object)

    def __init__(self, color: str, text: str = ""):
        super().__init__()
        self.color = color
        swatch = QLabel()
        swatch.setFixedSize(14, 14)
        swatch.setStyleSheet(f"background: {color}; border-radius: 7px;")
        self.input = QLineEdit(text)
        self.input.setPlaceholderText("e.g. cos(x) / 2")
        self.input.setMaxLength(400)
        self.input.returnPressed.connect(self.submitted)
        remove = QPushButton("✕")
        set_role(remove, "flat")
        remove.setFixedWidth(32)
        remove.setToolTip("Remove this function")
        remove.setAccessibleName("Remove function")
        remove.clicked.connect(lambda: self.removed.emit(self))
        self.message = QLabel(objectName="error")
        self.message.setWordWrap(True)
        self.message.hide()

        layout = QGridLayout(self)
        layout.setContentsMargins(0, 0, 4, 0)
        layout.setHorizontalSpacing(8)
        layout.setVerticalSpacing(4)
        layout.addWidget(swatch, 0, 0)
        layout.addWidget(self.input, 0, 1)
        layout.addWidget(remove, 0, 2)
        layout.addWidget(self.message, 1, 1, 1, 2)

    def set_message(self, text: str) -> None:
        if text == self.message.text():
            return
        self.message.setText(text)
        self.message.setVisible(bool(text))

    def curve(self) -> Curve | None:
        """The curve to plot, or None if blank or invalid (which is explained)."""
        self.set_message("")
        text = self.input.text().strip()
        if not text:
            return None
        try:
            function = compile_function(text)
        except CalcError as error:
            self.set_message(str(error))
            return None
        label = text if len(text) <= 30 else text[:29] + "…"
        return Curve(label, self.color, function)


class GraphingView(QWidget):
    def __init__(self):
        super().__init__()
        self.rows: list[FunctionRow] = []
        self._plotted: list[FunctionRow] = []

        self.canvas = PlotCanvas()
        self.coordinates = QLabel(objectName="muted")
        self.add_button = QPushButton("+ Add function")
        self.range_error = QLabel(objectName="error")
        self.range_error.setWordWrap(True)
        self.ranges = {name: QLineEdit() for name in ("x min", "x max", "y min", "y max")}

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        layout.addWidget(self._build_sidebar())
        layout.addWidget(self._build_plot(), 1)

        self.add_button.clicked.connect(lambda: self.add_row().input.setFocus())
        self.canvas.view_changed.connect(self._show_ranges)
        self.canvas.redrawn.connect(self._flag_invisible)
        self.canvas.pointer_moved.connect(self._show_pointer)
        for text in _EXAMPLES:
            self.add_row(text)
        self._show_ranges()
        self.plot()

    # -- layout ------------------------------------------------------------

    def _build_sidebar(self) -> QFrame:
        card = QFrame(objectName="card")
        card.setFixedWidth(300)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        layout.addWidget(QLabel("Functions of x", objectName="heading"))
        content = QWidget(objectName="scroll")
        self._row_layout = QVBoxLayout(content)
        self._row_layout.setContentsMargins(0, 0, 0, 0)
        self._row_layout.setSpacing(8)
        self._row_layout.addStretch()
        scroll = QScrollArea(widgetResizable=True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(content)
        layout.addWidget(scroll, 1)

        buttons = QHBoxLayout()
        plot = QPushButton("Plot")
        set_role(plot, "primary")
        plot.setToolTip("Plot all functions (Enter)")
        plot.clicked.connect(self.plot)
        buttons.addWidget(self.add_button, 1)
        buttons.addWidget(plot, 1)
        layout.addLayout(buttons)

        layout.addSpacing(6)
        layout.addWidget(QLabel("Visible range", objectName="heading"))
        grid = QGridLayout()
        grid.setSpacing(8)
        for index, (name, field) in enumerate(self.ranges.items()):
            row, column = divmod(index, 2)
            grid.addWidget(QLabel(name, objectName="muted"), row, column * 2)
            grid.addWidget(field, row, column * 2 + 1)
            field.setAccessibleName(name)
            field.editingFinished.connect(self._apply_ranges)
        layout.addLayout(grid)
        layout.addWidget(self.range_error)
        layout.addWidget(QLabel("Angles are in radians", objectName="muted"))
        return card

    def _build_plot(self) -> QFrame:
        card = QFrame(objectName="card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(8, 10, 8, 8)
        toolbar = QHBoxLayout()
        toolbar.setContentsMargins(8, 0, 8, 0)
        toolbar.addWidget(self.coordinates, 1)
        for label, tooltip, action in (
            ("−", "Zoom out", lambda: self.canvas.zoom(1.4)),
            ("+", "Zoom in", lambda: self.canvas.zoom(1 / 1.4)),
            ("Reset view", "Back to −10…10", self.canvas.reset_view),
        ):
            button = QPushButton(label)
            button.setToolTip(tooltip)
            button.setAccessibleName(tooltip)
            button.clicked.connect(lambda _, run=action: run())
            toolbar.addWidget(button)
        layout.addLayout(toolbar)
        layout.addWidget(self.canvas, 1)
        self._show_pointer(None)
        return card

    # -- functions ---------------------------------------------------------

    def focus_input(self) -> None:
        self.rows[0].input.setFocus()

    def add_row(self, text: str = "") -> FunctionRow:
        used = {row.color for row in self.rows}
        row = FunctionRow(next(c for c in SERIES if c not in used), text)
        row.submitted.connect(self.plot)
        row.removed.connect(self.remove_row)
        self.rows.append(row)
        self._row_layout.insertWidget(self._row_layout.count() - 1, row)
        self.add_button.setEnabled(len(self.rows) < len(SERIES))
        return row

    def remove_row(self, row: FunctionRow) -> None:
        self.rows.remove(row)
        self._row_layout.removeWidget(row)
        row.hide()
        row.deleteLater()
        if not self.rows:
            self.add_row()
        self.add_button.setEnabled(True)
        self.focus_input()
        self.plot()

    def plot(self) -> None:
        curves = [(row, row.curve()) for row in self.rows]
        self._plotted = [row for row, curve in curves if curve]
        self.canvas.set_curves([curve for _, curve in curves if curve])

    def _flag_invisible(self, visible: list[bool]) -> None:
        for row, ok in zip(self._plotted, visible):
            row.set_message("" if ok else "Not defined anywhere in this x range")

    # -- view --------------------------------------------------------------

    def _view_values(self) -> list[float]:
        return [*self.canvas.x_range, *self.canvas.y_range]

    def _show_ranges(self) -> None:
        for field, value in zip(self.ranges.values(), self._view_values()):
            field.setText(format_number(value, 6))  # also marks it unmodified
            field.setCursorPosition(0)
        self.range_error.clear()

    def _apply_ranges(self) -> None:
        fields = list(self.ranges.items())
        if not any(field.isModified() for _, field in fields):
            return
        values = self._view_values()
        for index, (name, field) in enumerate(fields):
            if field.isModified():  # untouched fields keep their full precision
                try:
                    values[index] = float(evaluate(field.text()))
                except CalcError as error:
                    self.range_error.setText(f"{name}: {error}")
                    return
        x_low, x_high, y_low, y_high = values
        if x_low >= x_high or y_low >= y_high:
            axis = "x" if x_low >= x_high else "y"
            self.range_error.setText(f"{axis} min must be less than {axis} max")
        elif self.canvas.set_view((x_low, x_high), (y_low, y_high)):
            self.range_error.clear()
        else:
            self.range_error.setText("That range is too large or too narrow to draw")

    def _show_pointer(self, point: tuple[float, float] | None) -> None:
        if point is None:
            self.coordinates.setText("Drag to pan, scroll to zoom")
        else:
            self.coordinates.setText("x = {:.5g}   y = {:.5g}".format(*point))
