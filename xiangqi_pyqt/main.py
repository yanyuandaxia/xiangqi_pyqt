#!/usr/bin/env python3
"""
Xiangqi (象棋) GUI Application
Main entry point
"""

import sys
import os
from qtpy import QT5
from qtpy.QtWidgets import QApplication
from qtpy.QtCore import Qt, QTimer, QLibraryInfo, QTranslator
from qtpy.QtGui import QIcon

from .main_window import MainWindow
from .theme import apply_theme
from .resource_path import get_resource_path, get_default_engine_path


def create_app():
    if QT5:
        QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
        QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    QApplication.setAttribute(Qt.AA_DontUseNativeDialogs, True)
    app = QApplication(sys.argv)
    app.setApplicationName("中国象棋")
    app.setStyle("Fusion")
    app.setWindowIcon(QIcon(get_resource_path("xiangqi_pyqt.png")))
    translator = QTranslator(app)
    translations = QLibraryInfo.location if QT5 else QLibraryInfo.path
    if translator.load("qtbase_zh_CN", translations(QLibraryInfo.TranslationsPath)):
        app.installTranslator(translator)
    apply_theme("light")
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
                if sys.stderr is not None:
                    print(window._engine_error, file=sys.stderr)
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
