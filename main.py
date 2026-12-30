"""Run the calculator: ``python main.py``."""

import sys

from PyQt6.QtWidgets import QApplication

from calculator.ui.main_window import MainWindow
from calculator.ui.theme import apply_theme


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Calculator")
    apply_theme(app)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
