"""Small widgets shared by both modes."""

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QButtonGroup, QFrame, QHBoxLayout, QPushButton


class SegmentedControl(QFrame):
    """A row of mutually exclusive buttons."""

    changed = pyqtSignal(int)

    def __init__(self, labels: list[str], button_width: int, button_height: int = 34):
        super().__init__(objectName="segments")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(3, 3, 3, 3)
        layout.setSpacing(3)
        self._group = QButtonGroup(self)
        for index, label in enumerate(labels):
            button = QPushButton(label, checkable=True)
            button.setFixedSize(button_width, button_height)
            button.setStyleSheet("padding: 0;")
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self._group.addButton(button, index)
            layout.addWidget(button)
        self._group.button(0).setChecked(True)
        self._group.idToggled.connect(lambda i, on: on and self.changed.emit(i))

    def index(self) -> int:
        return self._group.checkedId()

    def set_index(self, index: int) -> None:
        self._group.button(index).setChecked(True)
