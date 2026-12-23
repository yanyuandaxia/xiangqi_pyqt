"""Shared Qt palette and widget styles for the two board themes."""

from string import Template

from qtpy.QtGui import QColor, QPalette
from qtpy.QtWidgets import QApplication, QToolTip


LIGHT = dict(
    window="#f3f5f8", surface="#ffffff", subtle="#edf1f6", border="#d5dee9",
    text="#20334b", muted="#53667d", disabled="#68778b", red="#b52832",
    hover="#eaf3ff", selection="#dcecff", accent="#135eb4", graph="#729ad4",
    dot="#667c95", input_border="#becddd", primary="#1763c2", primary_hover="#0d54a9",
)
DARK = dict(
    window="#101822", surface="#1a2635", subtle="#202f42", border="#34465c",
    text="#edf3fb", muted="#bbcbe0", disabled="#93a5bc", red="#ff9693",
    hover="#243a52", selection="#264569", accent="#91c6ff", graph="#79ace8",
    dot="#b5cadd", input_border="#465c75", primary="#195fb6", primary_hover="#176bd1",
)


def is_dark():
    app = QApplication.instance()
    return app is not None and app.property("xiangqiTheme") == "dark"


def colors():
    return DARK if is_dark() else LIGHT


def apply_theme(name):
    """Keep Qt's native painting, popup windows and custom controls in sync."""
    app = QApplication.instance()
    name = "dark" if name == "dark" else "light"
    if app.property("xiangqiTheme") == name:
        return
    app.setProperty("xiangqiTheme", name)
    c = colors()
    palette = QPalette()
    for role, key in (
        (QPalette.Window, "window"), (QPalette.Base, "surface"),
        (QPalette.Button, "surface"), (QPalette.AlternateBase, "subtle"),
        (QPalette.WindowText, "text"), (QPalette.Text, "text"),
        (QPalette.ButtonText, "text"), (QPalette.ToolTipText, "text"),
        (QPalette.ToolTipBase, "surface"), (QPalette.Highlight, "primary"),
        (QPalette.Link, "accent"), (QPalette.LinkVisited, "accent"),
        (QPalette.Light, "input_border"), (QPalette.Mid, "border"),
        (QPalette.Dark, "border"), (QPalette.Midlight, "subtle"),
        (QPalette.Shadow, "window"), (QPalette.PlaceholderText, "muted"),
    ):
        palette.setColor(role, QColor(c[key]))
    palette.setColor(QPalette.HighlightedText, QColor("#ffffff"))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        palette.setColor(QPalette.Disabled, role, QColor(c["disabled"]))
    # Clear the old stylesheet before changing the application palette. Otherwise
    # Qt can restore old palette roles when it unpolishes child widgets.
    app.setStyleSheet("")
    app.setPalette(palette)
    QToolTip.setPalette(palette)
    app.setStyleSheet(_STYLE.substitute(c))


_STYLE = Template("""
    QWidget {
        font-family: "Microsoft YaHei UI", "PingFang SC", "Noto Sans CJK SC", sans-serif;
        font-size: 14px;
        selection-color: white;
        selection-background-color: $primary;
    }
    QMainWindow, QDialog, QMessageBox { background: $window; color: $text; }
    QLabel#secondary { font-size: 13px; color: $muted; }
    QToolBar {
        background: $surface; border: none; border-bottom: 1px solid $border;
        spacing: 4px; padding: 7px 12px;
    }
    QToolBar::separator { background: $border; width: 1px; margin: 5px 6px; }
    QToolButton { color: $text; padding: 6px 10px; border-radius: 5px; }
    QToolButton:hover, QToolButton:focus, QToolButton:checked {
        background: $hover; color: $accent;
    }
    QStatusBar { background: $surface; border-top: 1px solid $border; padding: 3px 10px; }
    QStatusBar::item { border: none; }
    QStatusBar QLabel { color: $muted; font-size: 13px; }
    QPushButton, QLineEdit, QTextEdit, QPlainTextEdit {
        color: $text; background: $surface; padding: 5px 9px;
        border: 1px solid $input_border; border-radius: 5px;
    }
    /* Keep Fusion's native arrows and use the palette for their contrast. */
    QSpinBox, QComboBox { min-height: 32px; }
    QRadioButton::indicator {
        width: 13px; height: 13px; border: 1px solid $muted;
        border-radius: 7px; background: $surface;
    }
    QRadioButton::indicator:checked {
        width: 7px; height: 7px; border: 4px solid $accent;
    }
    QSpinBox QLineEdit, QComboBox QLineEdit { border: none; padding: 0; }
    QPushButton:hover, QPushButton:checked, QPushButton:focus {
        background: $hover; color: $accent; border-color: $accent;
    }
    QPushButton:default, QLineEdit:focus {
        border-color: $accent;
    }
    QPushButton:pressed, QToolButton:pressed, QPushButton:checked { background: $selection; }
    QPushButton#redPiece { color: $red; font-weight: bold; }
    QPushButton#blackPiece { color: $text; font-weight: bold; }
    QPushButton#hint { background: $primary; border: none; color: white; font-weight: bold; }
    QPushButton#hint:hover { background: $primary_hover; }
    QPushButton#hint:pressed { background: #084492; }
    QPushButton#stop:enabled { color: $red; }
    QPushButton:disabled, QPushButton#hint:disabled, QToolButton:disabled,
    QSpinBox:disabled, QComboBox:disabled, QLineEdit:disabled {
        background: $subtle; color: $disabled; border-color: $border;
    }
    QGroupBox {
        font-weight: bold; color: $text; border: 1px solid $border;
        border-radius: 6px; margin-top: 12px; padding-top: 12px;
    }
    QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 5px; }
    QSplitter::handle { background: transparent; width: 12px; }
    QMenuBar, QMenu, QComboBox QAbstractItemView, QHeaderView::section {
        background: $surface; color: $text;
    }
    QMenu, QComboBox QAbstractItemView { border: 1px solid $input_border; padding: 3px; }
    QMenu::item { padding: 6px 26px; border-radius: 4px; }
    QMenu::item:disabled { color: $disabled; }
    QMenu::separator { height: 1px; background: $border; margin: 4px 7px; }
    QMenuBar::item:selected, QMenu::item:selected, QComboBox QAbstractItemView::item:selected {
        color: white; background: $primary;
    }
    QToolTip { color: $text; background: $surface; border: 1px solid $input_border; padding: 4px; }
""")
