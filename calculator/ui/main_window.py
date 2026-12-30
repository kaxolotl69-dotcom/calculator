"""The window: a mode switch above two stacked views."""

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import QMainWindow, QStackedWidget, QVBoxLayout, QWidget

from .graphing_view import GraphingView
from .scientific_view import ScientificView
from .widgets import SegmentedControl


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Calculator")

        self.modes = SegmentedControl(["Scientific", "Graphing"], 150, 38)
        self.scientific = ScientificView()
        self.graphing = GraphingView()
        # Both views always share the same area, so switching never resizes.
        self.stack = QStackedWidget()
        self.stack.addWidget(self.scientific)
        self.stack.addWidget(self.graphing)

        root = QWidget(objectName="root")
        layout = QVBoxLayout(root)
        layout.setContentsMargins(18, 14, 18, 18)
        layout.setSpacing(14)
        layout.addWidget(self.modes, alignment=Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(self.stack, 1)
        self.setCentralWidget(root)
        self.setMinimumSize(900, 640)
        self.resize(1100, 740)

        self.modes.changed.connect(self._show_mode)
        for index in range(2):
            shortcut = QShortcut(QKeySequence(f"Ctrl+{index + 1}"), self)
            shortcut.activated.connect(lambda i=index: self.modes.set_index(i))
        self.scientific.focus_input()

    def _show_mode(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        self.stack.currentWidget().focus_input()
