"""The interactive Matplotlib canvas."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import numpy as np
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from PyQt6.QtCore import QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import QFrame, QGridLayout, QLabel

from ..sampling import sample
from .theme import GRID, MUTED, SURFACE

Range = tuple[float, float]
DEFAULT_VIEW: tuple[Range, Range] = ((-10.0, 10.0), (-10.0, 10.0))
MAX_COORDINATE = 1e12
LEFT, RIGHT, TOP, BOTTOM = 62, 18, 18, 34  # plot margins in pixels


@dataclass(frozen=True)
class Curve:
    label: str
    color: str
    function: Callable[[np.ndarray], np.ndarray]


def valid_range(low: float, high: float) -> bool:
    """Whether a range is ordered, bounded and wide enough to draw precisely."""
    size = max(abs(low), abs(high))
    return size <= MAX_COORDINATE and high - low > max(size, 1e-3) * 1e-9


class Legend(QFrame):
    """Curve names, floating over the plot without catching the mouse."""

    def __init__(self, parent):
        super().__init__(parent, objectName="legend")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._layout = QGridLayout(self)
        self._layout.setContentsMargins(10, 7, 12, 7)
        self._layout.setHorizontalSpacing(9)
        self._layout.setVerticalSpacing(3)
        self.labels: list[str] = []
        self.hide()

    def set_curves(self, curves: list[Curve]) -> None:
        while item := self._layout.takeAt(0):
            item.widget().hide()
            item.widget().deleteLater()
        self.labels = [curve.label for curve in curves]
        for row, curve in enumerate(curves):
            swatch = QLabel()
            swatch.setFixedSize(20, 3)
            swatch.setStyleSheet(f"background: {curve.color}; border-radius: 1px;")
            name = QLabel(curve.label)
            name.setTextFormat(Qt.TextFormat.PlainText)
            self._layout.addWidget(swatch, row, 0)
            self._layout.addWidget(name, row, 1)
            # Until shown, widgets count as empty when the legend is sized.
            swatch.show()
            name.show()
        self.setVisible(bool(curves))
        self.place()

    def place(self) -> None:
        self._layout.activate()
        self.adjustSize()
        self.move(self.parentWidget().width() - RIGHT - 8 - self.width(), TOP + 8)


class PlotCanvas(FigureCanvasQTAgg):
    """Draws curves; drag pans, the wheel zooms around the pointer.

    Curves are resampled for every new view, so they stay sharp at any zoom.
    Matplotlib draws the grid, axes and curves. Qt draws the text on top,
    because laying out text took Matplotlib longer than everything else.
    """

    view_changed = pyqtSignal()
    redrawn = pyqtSignal(list)  # for each curve, whether any of it is visible
    pointer_moved = pyqtSignal(object)  # (x, y), or None outside the axes

    def __init__(self):
        super().__init__(Figure(facecolor=SURFACE))
        self.setMinimumSize(320, 300)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.x_range, self.y_range = DEFAULT_VIEW
        self._curves: list[Curve] = []
        self._lines = []
        self._drag = None
        self._view_dirty = False
        self._tick_text: list[tuple[QRectF, Qt.AlignmentFlag, str]] = []
        self.legend = Legend(self)

        self.axes = self.figure.add_subplot()
        self._style_axes()

        # Runs once the waiting mouse events are handled, merging them into one
        # redraw. See _request_redraw: a pending redraw is never pushed back.
        self._timer = QTimer(self, singleShot=True, interval=0)
        self._timer.timeout.connect(self._redraw)

        self.mpl_connect("scroll_event", self._on_scroll)
        self.mpl_connect("button_press_event", self._on_press)
        self.mpl_connect("button_release_event", self._on_release)
        self.mpl_connect("motion_notify_event", self._on_motion)
        self.mpl_connect("axes_leave_event", lambda _: self.pointer_moved.emit(None))
        self._redraw()

    def _style_axes(self) -> None:
        axes = self.axes
        axes.set_facecolor(SURFACE)
        axes.grid(True, color=GRID, linewidth=0.8)
        axes.set_axisbelow(True)
        axes.axhline(0, color="#c9cbd0", linewidth=1.8, zorder=1.5)
        axes.axvline(0, color="#c9cbd0", linewidth=1.8, zorder=1.5)
        axes.tick_params(length=0, labelbottom=False, labelleft=False)
        for spine in axes.spines.values():
            spine.set_color(GRID)

    # -- public API --------------------------------------------------------

    def set_curves(self, curves: list[Curve]) -> None:
        self._curves = curves
        for line in self._lines:
            line.remove()
        self._lines = [
            self.axes.plot([], [], color=c.color, linewidth=2, label=c.label, zorder=3,
                           solid_joinstyle="round")[0]
            for c in curves
        ]
        self.legend.set_curves(curves)
        self._request_redraw()

    def set_view(self, x_range: Range, y_range: Range) -> bool:
        if not (valid_range(*x_range) and valid_range(*y_range)):
            return False
        self.x_range, self.y_range = x_range, y_range
        self._view_dirty = True
        self._request_redraw()
        return True

    def reset_view(self) -> None:
        self.set_view(*DEFAULT_VIEW)

    def zoom(self, factor: float, center: tuple[float, float] | None = None) -> None:
        """Scale the visible ranges by ``factor``, keeping ``center`` in place."""
        cx, cy = center or (sum(self.x_range) / 2, sum(self.y_range) / 2)
        self.set_view(
            tuple(cx + (x - cx) * factor for x in self.x_range),
            tuple(cy + (y - cy) * factor for y in self.y_range),
        )

    # -- drawing -----------------------------------------------------------

    def _request_redraw(self) -> None:
        # start() on a running timer would restart it, so a steady stream of
        # mouse events could postpone the redraw for as long as it lasted.
        if not self._timer.isActive():
            self._timer.start()

    def _redraw(self) -> None:
        if self._view_dirty:
            self._view_dirty = False
            self.view_changed.emit()
        self.axes.set_xlim(self.x_range)
        self.axes.set_ylim(self.y_range)
        points = max(800, self.width() * 2)
        visible = []
        for curve, line in zip(self._curves, self._lines):
            x, y = sample(curve.function, self.x_range, self.y_range, points)
            line.set_data(x, y)
            visible.append(bool(np.isfinite(y).any()))
        self.draw()
        self.redrawn.emit(visible)

    def draw(self) -> None:
        super().draw()
        self._tick_text = self._layout_ticks()

    def _layout_ticks(self) -> list[tuple[QRectF, Qt.AlignmentFlag, str]]:
        """Tick labels and where to paint them, matching the frame just drawn."""
        width = self.width() - LEFT - RIGHT
        height = self.height() - TOP - BOTTOM
        center, right = Qt.AlignmentFlag.AlignHCenter, Qt.AlignmentFlag.AlignRight
        middle = Qt.AlignmentFlag.AlignVCenter
        items = []
        for axis, (low, high) in (
            (self.axes.xaxis, self.axes.get_xlim()),
            (self.axes.yaxis, self.axes.get_ylim()),
        ):
            slack = (high - low) * 1e-9
            ticks = [t for t in axis.get_majorticklocs() if low - slack <= t <= high + slack]
            formatter = axis.get_major_formatter()
            for tick, text in zip(ticks, formatter.format_ticks(ticks)):
                part = (tick - low) / (high - low)
                if axis is self.axes.xaxis:
                    box = QRectF(LEFT + part * width - 60, TOP + height + 5, 120, 20)
                    items.append((box, center | middle, text))
                else:
                    box = QRectF(0, TOP + (1 - part) * height - 10, LEFT - 8, 20)
                    items.append((box, right | middle, text))
            # Shared factor or offset, such as 1e6, for very large or deep views.
            if offset := formatter.get_offset().replace("\N{MINUS SIGN}", "-"):
                if axis is self.axes.xaxis:
                    box = QRectF(LEFT, TOP + height - 22, width - 6, 20)
                    items.append((box, right | middle, f"x: {offset}"))
                else:
                    box = QRectF(LEFT + 6, TOP + 2, width, 20)
                    items.append((box, Qt.AlignmentFlag.AlignLeft | middle, f"y: {offset}"))
        return items

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        font = self.font()
        font.setPixelSize(12)
        painter.setFont(font)
        painter.setPen(QColor(MUTED))
        for box, alignment, text in self._tick_text:
            painter.drawText(box, alignment, text)
        painter.end()

    def resizeEvent(self, event) -> None:
        # Fixed pixel margins keep the plot still while tick labels change.
        width, height = max(self.width(), 1), max(self.height(), 1)
        self.figure.subplots_adjust(
            left=LEFT / width, right=1 - RIGHT / width,
            bottom=BOTTOM / height, top=1 - TOP / height,
        )
        super().resizeEvent(event)
        self.legend.place()
        self._request_redraw()

    # -- mouse -------------------------------------------------------------

    def _on_scroll(self, event) -> None:
        if event.inaxes and self._drag is None:
            self.zoom(1.2 ** -event.step, (event.xdata, event.ydata))

    def _on_press(self, event) -> None:
        if event.inaxes and event.button == 1:
            self._drag = (event.x, event.y, self.x_range, self.y_range)
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def _on_release(self, event) -> None:
        if event.button == 1:
            self._drag = None
            self.setCursor(Qt.CursorShape.CrossCursor)

    def _on_motion(self, event) -> None:
        if self._drag is not None:
            start_x, start_y, x_range, y_range = self._drag
            box = self.axes.bbox
            dx = (event.x - start_x) / box.width * (x_range[1] - x_range[0])
            dy = (event.y - start_y) / box.height * (y_range[1] - y_range[0])
            self.set_view(
                (x_range[0] - dx, x_range[1] - dx), (y_range[0] - dy, y_range[1] - dy)
            )
        elif event.inaxes:
            self.pointer_moved.emit((event.xdata, event.ydata))
