#!/usr/bin/env python3
"""
Xiangqi (象棋) GUI Application
Main entry point
"""

import sys
import os
from qtpy import QT5
from qtpy.QtWidgets import QApplication
from qtpy.QtCore import Qt, QTimer
from qtpy.QtGui import QIcon

from .main_window import MainWindow
from .resource_path import get_resource_path, get_default_engine_path


def create_app():
    if QT5:
        QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
        QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(sys.argv)
    app.setApplicationName("中国象棋")
    app.setStyle("Fusion")
    app.setWindowIcon(QIcon(get_resource_path("xiangqi_pyqt.png")))
    app.setStyleSheet("""
        QWidget {
            font-family: "Microsoft YaHei UI", "PingFang SC", "Noto Sans CJK SC", sans-serif;
            font-size: 14px; color: #20334b;
        }
        QMainWindow, QDialog { background: #f3f5f8; }
        QToolBar {
            background: white; border: none; border-bottom: 1px solid #dce3ec;
            spacing: 5px; padding: 7px 13px;
        }
        QToolBar::separator { background: #dce3ec; width: 1px; margin: 5px 6px; }
        QToolButton { padding: 6px 11px; border-radius: 5px; }
        QToolButton:hover, QToolButton:checked { background: #e3efff; color: #0d56b4; }
        QStatusBar { background: white; border-top: 1px solid #dce3ec; padding: 3px 10px; }
        QStatusBar::item { border: none; }
        QStatusBar QLabel { color: #465a72; font-size: 13px; }
        QPushButton, QSpinBox, QComboBox {
            background: white; padding: 5px 10px; border: 1px solid #c7d2df; border-radius: 6px;
        }
        QPushButton:hover, QPushButton:focus, QPushButton:checked {
            background: #e8f2ff; color: #175cad; border-color: #97b8e3;
        }
        QPushButton:pressed { background: #cddff4; }
        QPushButton#hint { background: #1766cc; border: none; color: white; font-weight: bold; }
        QPushButton#hint:hover { background: #0a57b8; }
        QPushButton#hint:pressed { background: #084492; }
        QPushButton#stop:enabled { color: #b82b32; }
        QPushButton:disabled, QPushButton#hint:disabled, QToolButton:disabled {
            background: #edf0f4; color: #8592a4; border-color: #dde3eb;
        }
        QGroupBox { font-weight: bold; border: 1px solid #ced8e3;
                    border-radius: 6px; margin-top: 12px; padding-top: 12px; }
        QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 5px; }
        QSplitter::handle { background: transparent; width: 12px; }
    """)
    return app


def main():
    smoke = "--smoke-test" in sys.argv
    if smoke:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = create_app()
    window = MainWindow(load_settings=not smoke)
    screen = app.primaryScreen().availableGeometry()
    window.resize(min(1100, screen.width() - 24), min(810, screen.height() - 60))
    window.show()
    if smoke:
        # Exercise the packaged Qt plugins, NNUE, UCI and renderer together.
        def check_hint():
            if window._engine_error:
                app.exit(2)
            elif window.board_widget.hint_move:
                ok = not window.board.move_history and not window.grab().isNull()
                app.exit(0 if ok else 3)
            elif window.hint_btn.isEnabled():
                window.hint_btn.click()

        window.settings.update(think_time=0, depth=2)
        window._start_engine(get_default_engine_path())
        timer = QTimer(window)
        timer.timeout.connect(check_hint)
        timer.start(50)
        QTimer.singleShot(30000, lambda: app.exit(4))

    result = app.exec_()
    window.engine.stop()
    return result
