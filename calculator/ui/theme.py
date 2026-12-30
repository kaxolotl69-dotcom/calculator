"""Colours, fonts and the application stylesheet."""

from PyQt6.QtGui import QColor, QFont, QPalette
from PyQt6.QtWidgets import QApplication, QWidget

BACKGROUND = "#101113"
SURFACE = "#191919"
BORDER = "#34363b"
TEXT = "#efefef"
MUTED = "#a3a5aa"
GRID = "#2e3035"
ACCENT = "#2370cd"
ERROR = "#ff8a8a"

# Ordered so that neighbouring curves stay distinct with colour blindness.
SERIES = (
    "#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263",
)

FONT_FAMILIES = ["Inter", "Segoe UI", "SF Pro Text", "Noto Sans", "DejaVu Sans"]

_STYLESHEET = f"""
QWidget {{ color: {TEXT}; font-size: 14px; }}
QMainWindow, QWidget#root {{ background: {BACKGROUND}; }}
QFrame#card {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 14px; }}
QFrame#legend {{ background: rgba(35, 37, 41, 235); border: 1px solid {BORDER}; border-radius: 8px; }}
QLabel {{ background: transparent; }}
QLabel#heading {{ font-size: 15px; font-weight: 600; }}
QLabel#muted {{ color: {MUTED}; font-size: 13px; }}
QLabel#error {{ color: {ERROR}; font-size: 13px; }}
QLabel#previous {{ color: {MUTED}; font-size: 16px; }}

QLineEdit {{
    background: #232529; border: 1px solid {BORDER}; border-radius: 8px;
    padding: 7px 10px; selection-background-color: {ACCENT};
}}
QLineEdit:focus {{ border-color: #519ced; }}
QLineEdit#display {{
    background: transparent; border: none; padding: 0; font-size: 38px; font-weight: 500;
}}

QPushButton {{
    background: #2d3036; border: 1px solid transparent; border-radius: 10px;
    padding: 7px 14px; font-weight: 500;
}}
QPushButton:hover {{ background: #3a3e46; }}
QPushButton:pressed {{ background: #4a4f59; }}
QPushButton:focus {{ border-color: #519ced; }}
QPushButton:disabled {{ color: #6d7076; background: #222428; }}

QPushButton[role="digit"] {{ background: #383c44; font-size: 20px; font-weight: 600; }}
QPushButton[role="digit"]:hover {{ background: #474c56; }}
QPushButton[role="function"] {{ background: #22252a; font-size: 16px; }}
QPushButton[role="function"]:hover {{ background: #31353c; }}
QPushButton[role="operator"] {{ background: #1d3a5f; color: #cce3fd; font-size: 20px; }}
QPushButton[role="operator"]:hover {{ background: #274d7d; }}
QPushButton[role="clear"] {{ background: #532a2c; color: #ffd6d6; font-size: 17px; }}
QPushButton[role="clear"]:hover {{ background: #6b3639; }}
QPushButton[role="primary"] {{ background: {ACCENT}; color: white; font-weight: 600; }}
QPushButton[role="primary"]:hover {{ background: #2b7bdd; }}
QPushButton[role="primary"]:pressed, QPushButton[role="operator"]:pressed {{ background: #1757ac; }}
QPushButton[role="digit"]:pressed, QPushButton[role="function"]:pressed {{ background: #555b67; }}
QPushButton[role="equals"] {{ background: {ACCENT}; color: white; font-size: 24px; font-weight: 600; }}
QPushButton[role="equals"]:hover {{ background: #2b7bdd; }}
QPushButton[role="flat"] {{ background: transparent; color: {MUTED}; padding: 4px 8px; }}
QPushButton[role="flat"]:hover {{ background: #2d3036; color: {TEXT}; }}

QFrame#segments {{ background: #1f2125; border: 1px solid {BORDER}; border-radius: 12px; }}
QFrame#segments QPushButton {{
    background: transparent; color: {MUTED}; border-radius: 8px; font-weight: 600;
}}
QFrame#segments QPushButton:hover {{ color: {TEXT}; }}
QFrame#segments QPushButton:checked {{ background: {ACCENT}; color: white; }}

QListWidget {{ background: transparent; border: none; outline: none; }}
QListWidget::item {{ padding: 10px; border-radius: 8px; }}
QListWidget::item:hover, QListWidget::item:selected {{ background: #2a2d33; color: {TEXT}; }}
QScrollArea, QWidget#scroll {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 8px; }}
QScrollBar::handle:vertical {{ background: #4a4e57; border-radius: 4px; min-height: 28px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QToolTip {{ background: #2d3036; color: {TEXT}; border: 1px solid {BORDER}; padding: 4px; }}
"""


def apply_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    font = QFont()
    font.setFamilies(FONT_FAMILIES)
    app.setFont(font)
    palette = app.palette()
    for role, color in {
        QPalette.ColorRole.Window: BACKGROUND,
        QPalette.ColorRole.Base: SURFACE,
        QPalette.ColorRole.Text: TEXT,
        QPalette.ColorRole.WindowText: TEXT,
        QPalette.ColorRole.PlaceholderText: "#85888f",
    }.items():
        palette.setColor(role, QColor(color))
    app.setPalette(palette)
    app.setStyleSheet(_STYLESHEET)


def set_role(widget: QWidget, role: str) -> None:
    """Select one of the ``[role="..."]`` styles above."""
    widget.setProperty("role", role)
