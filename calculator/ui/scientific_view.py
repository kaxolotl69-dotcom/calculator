"""Scientific mode: display, keypad and history."""

from __future__ import annotations

import re

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)

from ..engine import FUNCTIONS, CalcError, evaluate, format_number, uses_trig
from .theme import set_role
from .widgets import SegmentedControl

_CONTINUES_RESULT = tuple("+-−*×/÷%^!")
_TYPED = {"*": "×", "/": "÷", ",": "."}
_FUNCTION_BEFORE_CURSOR = re.compile(rf"(?:{'|'.join(sorted(FUNCTIONS, key=len, reverse=True))})\($", re.I)
_ANS = re.compile(r"ans", re.I)

# (label, style, action, tooltip). Actions starting with ":" are commands,
# anything else is inserted at the cursor. None is covered by a wide key.
_KEYS = [
    [("sin", "function", "sin(", ""), ("cos", "function", "cos(", ""), ("tan", "function", "tan(", ""),
     ("AC", "clear", ":all_clear", "Clear everything, including Ans"), ("C", "clear", ":clear", "Clear entry (Esc)"),
     ("⌫", "clear", ":backspace", "Backspace"), ("%", "operator", "%", "Percent, or modulo between two numbers")],
    [("asin", "function", "asin(", ""), ("acos", "function", "acos(", ""), ("atan", "function", "atan(", ""),
     ("(", "operator", "(", ""), (")", "operator", ")", ""),
     ("Ans", "operator", "Ans", "Last result"), ("÷", "operator", "÷", "")],
    [("ln", "function", "ln(", "Natural logarithm"), ("log", "function", "log(", "Base-10 logarithm"),
     ("√", "function", "sqrt(", "Square root"),
     ("7", "digit", "7", ""), ("8", "digit", "8", ""), ("9", "digit", "9", ""), ("×", "operator", "×", "")],
    [("x²", "function", "^2", "Square"), ("xʸ", "function", "^", "Power"), ("n!", "function", "!", "Factorial"),
     ("4", "digit", "4", ""), ("5", "digit", "5", ""), ("6", "digit", "6", ""), ("−", "operator", "-", "")],
    [("|x|", "function", "abs(", "Absolute value"), ("π", "function", "π", ""), ("e", "function", "e", "Euler's number"),
     ("1", "digit", "1", ""), ("2", "digit", "2", ""), ("3", "digit", "3", ""), ("+", "operator", "+", "")],
    [("eˣ", "function", "exp(", "Exponential"), ("1/x", "function", "^-1", "Reciprocal"),
     ("EXP", "function", "E", "Times ten to the power: 2E5"),
     ("0", "digit", "0", ""), (".", "digit", ".", ""), ("=", "equals", ":evaluate", "Evaluate (Enter)"), None],
]


class ExpressionEntry(QLineEdit):
    """The editable display. Keypad and keyboard input share ``type_text``."""

    submitted = pyqtSignal()
    cleared = pyqtSignal()

    def __init__(self):
        super().__init__(objectName="display")
        self.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.setPlaceholderText("0")
        self.setMaxLength(400)
        self._showing_result = False
        self.textChanged.connect(self._forget_result)

    def _forget_result(self) -> None:
        self._showing_result = False

    def show_result(self, text: str) -> None:
        self.setText(text)
        self._showing_result = True

    def type_text(self, text: str) -> None:
        """Insert text; right after a result, continue from it or start afresh."""
        if self._showing_result and self.cursorPosition() == len(self.text()):
            # "Ans" keeps full precision and the sign: (-5)^2, not -5^2.
            self.setText("Ans" if text.startswith(_CONTINUES_RESULT) else "")
        self.insert(text)

    def smart_backspace(self) -> None:
        """Delete one character, or a whole "sin(" at once."""
        before = self.text()[: self.cursorPosition()]
        match = _FUNCTION_BEFORE_CURSOR.search(before)
        if match and not self.hasSelectedText():
            self.setSelection(match.start(), len(match.group()))
        self.backspace()

    def keyPressEvent(self, event) -> None:
        key, text = event.key(), event.text()
        blocked = event.modifiers() & (
            Qt.KeyboardModifier.ControlModifier
            | Qt.KeyboardModifier.AltModifier
            | Qt.KeyboardModifier.MetaModifier
        )
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) or text == "=":
            self.submitted.emit()
        elif key == Qt.Key.Key_Escape:
            self.cleared.emit()
        elif key == Qt.Key.Key_Backspace and not blocked:
            self.smart_backspace()
        elif text and text.isprintable() and not blocked:
            self.type_text(_TYPED.get(text, text))
        else:
            super().keyPressEvent(event)


class ScientificView(QWidget):
    def __init__(self):
        super().__init__()
        self._ans: int | float = 0

        self.entry = ExpressionEntry()
        self.previous = QLabel(objectName="previous")
        self.previous.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        # Long expressions must not widen the window.
        self.previous.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.error = QLabel(objectName="error")
        self.error.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.angle = SegmentedControl(["DEG", "RAD"], 58, 26)
        self.history = QListWidget()

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        left = QVBoxLayout()
        left.setSpacing(12)
        left.addWidget(self._build_display())
        left.addLayout(self._build_keypad(), 1)
        layout.addLayout(left, 1)
        layout.addWidget(self._build_history())

        self.entry.submitted.connect(self.evaluate)
        self.entry.cleared.connect(self.clear)
        self.entry.textChanged.connect(lambda: self.error.setText(""))
        self.angle.changed.connect(lambda: self.error.setText(""))
        self.history.itemClicked.connect(self._reuse)

    # -- layout ------------------------------------------------------------

    def _build_display(self) -> QFrame:
        card = QFrame(objectName="card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 12, 18, 12)
        top = QHBoxLayout()
        top.setSpacing(16)
        top.addWidget(self.angle)
        top.addWidget(self.previous, 1)
        layout.addLayout(top)
        layout.addWidget(self.entry)
        layout.addWidget(self.error)
        return card

    def _build_keypad(self) -> QGridLayout:
        grid = QGridLayout()
        grid.setSpacing(8)
        for row, keys in enumerate(_KEYS):
            grid.setRowStretch(row, 1)
            for column, key in enumerate(keys):
                if key is None:
                    continue
                label, role, action, tooltip = key
                button = QPushButton(label)
                set_role(button, role)
                button.setToolTip(tooltip)
                button.setMinimumSize(52, 44)
                button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
                # Keys never take focus, so the keyboard always types here.
                button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                button.clicked.connect(lambda _, a=action: self.press(a))
                grid.addWidget(button, row, column, 1, 2 if role == "equals" else 1)
        for column in range(len(_KEYS[0])):
            grid.setColumnStretch(column, 1)
        return grid

    def _build_history(self) -> QFrame:
        card = QFrame(objectName="card")
        card.setFixedWidth(280)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 12, 12, 12)
        header = QHBoxLayout()
        header.addWidget(QLabel("History", objectName="heading"))
        header.addStretch()
        clear = QPushButton("Clear")
        set_role(clear, "flat")
        clear.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        clear.clicked.connect(self.history.clear)
        header.addWidget(clear)
        layout.addLayout(header)
        self.history.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.history.setWordWrap(True)
        self.history.setSpacing(1)
        self.history.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.history.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        layout.addWidget(self.history)
        return card

    # -- behaviour ---------------------------------------------------------

    def focus_input(self) -> None:
        self.entry.setFocus()

    def press(self, action: str) -> None:
        if action.startswith(":"):
            {
                ":all_clear": self.all_clear,
                ":clear": self.clear,
                ":backspace": self.entry.smart_backspace,
                ":evaluate": self.evaluate,
            }[action]()
        else:
            self.entry.type_text(action)
        self.focus_input()

    def clear(self) -> None:
        self.entry.clear()
        self.previous.clear()
        self.error.clear()

    def all_clear(self) -> None:
        self.clear()
        self._ans = 0

    def evaluate(self) -> None:
        expression = self.entry.text().strip()
        if not expression:
            return
        degrees = self.angle.index() == 0
        try:
            value = evaluate(expression, degrees=degrees, ans=self._ans)
        except CalcError as error:
            self.error.setText(str(error))
            return
        result = format_number(value)
        self._add_history(expression, result, degrees)
        self._ans = value
        self.entry.show_result(result)
        self.previous.setText(f"{expression} =")

    def _add_history(self, expression: str, result: str, degrees: bool) -> None:
        # Ans will have moved on by the time this is reused: store its value.
        reusable = _ANS.sub(f"({format_number(self._ans, 17)})", expression)
        trig = uses_trig(expression)
        tag = f"   {'DEG' if degrees else 'RAD'}" if trig else ""
        item = QListWidgetItem(f"{expression}{tag}\n= {result}")
        item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        item.setToolTip("Click to reuse")
        item.setData(Qt.ItemDataRole.UserRole, (reusable, degrees if trig else None))
        self.history.insertItem(0, item)
        self.history.scrollToTop()

    def _reuse(self, item: QListWidgetItem) -> None:
        expression, degrees = item.data(Qt.ItemDataRole.UserRole)
        if degrees is not None:
            self.angle.set_index(0 if degrees else 1)
        self.previous.clear()
        self.entry.setText(expression)
        self.focus_input()
