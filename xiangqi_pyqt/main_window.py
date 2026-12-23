#!/usr/bin/env python3
"""
Main Window for Xiangqi GUI
"""

import os
import json
import re
import datetime
from enum import Enum
from qtpy.QtWidgets import (
    QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, 
    QAction, QToolBar, QStatusBar,
    QFileDialog, QMessageBox, QDialog, QLabel, 
    QComboBox, QPushButton, QSpinBox, QGroupBox,
    QFormLayout, QDialogButtonBox, QGridLayout,
    QRadioButton, QFrame, QInputDialog, QSizePolicy
)
from qtpy.QtCore import Qt, QTimer, Signal as pyqtSignal
from qtpy.QtGui import QIcon

from .chess_logic import ChessBoard, Side, STARTING_FEN, Piece, PieceType
from .board_widget import BoardWidget
from .theme import apply_theme
from .move_history import MoveHistoryWidget
from .uci_engine import UCIEngine, EngineInfo
from .win_rate_bar import WinRateBar
from .analysis_chart import AnalysisChart
from .clock_widget import ClockManager
from .resource_path import get_settings_path, get_resource_path, get_user_data_path, get_engine_path, get_default_engine_path


class PlayerType(Enum):
    HUMAN = "玩家"
    ENGINE = "引擎"


class Search(Enum):
    MOVE = "自动走棋"
    HINT = "走法提示"
    LIVE = "实时分析"
    REVIEW = "整局分析"
    STOPPING = "正在停止"


class SettingsDialog(QDialog):
    """Dialog for game settings"""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("游戏设置")
        self.setMinimumWidth(400)
        
        layout = QVBoxLayout(self)
        
        appearance = QFormLayout()
        self.theme_box = QComboBox()
        self.theme_box.addItem("浅色", "light")
        self.theme_box.addItem("深色", "dark")
        appearance.addRow("界面皮肤", self.theme_box)
        layout.addLayout(appearance)

        # Player settings
        player_group = QGroupBox("对弈设置")
        player_layout = QFormLayout()
        
        self.red_player = QComboBox()
        self.red_player.addItems([t.value for t in PlayerType])
        player_layout.addRow("红方:", self.red_player)
        
        self.black_player = QComboBox()
        self.black_player.addItems([t.value for t in PlayerType])
        self.black_player.setCurrentIndex(1)  # Default to engine
        player_layout.addRow("黑方:", self.black_player)
        
        player_group.setLayout(player_layout)
        layout.addWidget(player_group)
        
        # Engine settings
        engine_group = QGroupBox("引擎设置")
        engine_layout = QFormLayout()
        
        self.engine_path_label = QLabel("未选择")
        self.engine_path_label.setWordWrap(True)
        
        path_layout = QHBoxLayout()
        path_layout.addWidget(self.engine_path_label)
        browse_btn = QPushButton("选择...")
        browse_btn.clicked.connect(self._browse_engine)
        path_layout.addWidget(browse_btn)
        
        engine_layout.addRow("引擎路径:", path_layout)
        
        self.think_time = QSpinBox()
        self.think_time.setRange(0, 600000)  # Up to 600 seconds
        self.think_time.setValue(2000)
        self.think_time.setSuffix(" 毫秒")
        self.think_time.setSpecialValueText("不限")
        engine_layout.addRow("思考时间:", self.think_time)
        
        self.depth = QSpinBox()
        self.depth.setRange(0, 100)
        self.depth.setValue(0)
        self.depth.setSpecialValueText("不限")
        engine_layout.addRow("思考深度:", self.depth)
        
        self.threads = QSpinBox()
        self.threads.setRange(1, 32)
        self.threads.setValue(1)
        engine_layout.addRow("线程数:", self.threads)
        
        engine_group.setLayout(engine_layout)
        layout.addWidget(engine_group)


        # Buttons
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        
        self.engine_path = ""
    
    def accept(self):
        if self.think_time.value() == self.depth.value() == 0:
            QMessageBox.warning(self, "请设置搜索限制", "思考时间与深度至少要设置一项。")
            return
        super().accept()

    def _browse_engine(self):
        """Browse for engine executable"""
        path, _ = QFileDialog.getOpenFileName(
            self, "选择引擎", "", "可执行文件 (*)"
        )
        if path:
            self.engine_path = path
            self.engine_path_label.setText(os.path.basename(path))
    
    def get_settings(self) -> dict:
        """Get the current settings"""
        return {
            'red_player': PlayerType.HUMAN if self.red_player.currentIndex() == 0 else PlayerType.ENGINE,
            'black_player': PlayerType.HUMAN if self.black_player.currentIndex() == 0 else PlayerType.ENGINE,
            'theme': self.theme_box.currentData(),
            'engine_path': self.engine_path,
            'think_time': self.think_time.value(),
            'depth': self.depth.value(),
            'threads': self.threads.value(),
        }
    
    def set_settings(self, settings: dict):
        """Set the current settings"""
        self.theme_box.setCurrentIndex(1 if settings.get("theme") == "dark" else 0)
        if 'red_player' in settings:
            self.red_player.setCurrentIndex(0 if settings['red_player'] == PlayerType.HUMAN else 1)
        if 'black_player' in settings:
            self.black_player.setCurrentIndex(0 if settings['black_player'] == PlayerType.HUMAN else 1)
        if 'engine_path' in settings and settings['engine_path']:
            self.engine_path = settings['engine_path']
            self.engine_path_label.setText(os.path.basename(settings['engine_path']))
        if 'think_time' in settings:
            self.think_time.setValue(settings['think_time'])
        if 'depth' in settings:
            self.depth.setValue(settings['depth'])
        if 'threads' in settings:
            self.threads.setValue(settings['threads'])



class AnalysisOptionsDialog(QDialog):
    """Dialog for choosing analysis mode and managing analysis results"""

    load_clicked = pyqtSignal()
    save_clicked = pyqtSignal()

    def __init__(self, realtime_enabled: bool, parent=None):
        super().__init__(parent)
        self.setWindowTitle("分析选项")
        self.setMinimumWidth(320)

        layout = QVBoxLayout(self)

        mode_group = QGroupBox("分析模式")
        mode_layout = QVBoxLayout()
        self.realtime_radio = QRadioButton("实时分析")
        self.record_radio = QRadioButton("分析对局记录")
        mode_layout.addWidget(self.realtime_radio)
        mode_layout.addWidget(self.record_radio)
        mode_group.setLayout(mode_layout)
        layout.addWidget(mode_group)

        if realtime_enabled:
            self.realtime_radio.setChecked(True)
        else:
            self.record_radio.setChecked(True)

        action_group = QGroupBox("分析结果")
        action_layout = QHBoxLayout()
        self.load_btn = QPushButton("读取结果")
        self.save_btn = QPushButton("存储结果")
        action_layout.addWidget(self.load_btn)
        action_layout.addWidget(self.save_btn)
        action_group.setLayout(action_layout)
        layout.addWidget(action_group)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("开始")
        buttons.button(QDialogButtonBox.Cancel).setText("取消")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self.load_btn.clicked.connect(self.load_clicked.emit)
        self.save_btn.clicked.connect(self.save_clicked.emit)

    def is_realtime_selected(self) -> bool:
        return self.realtime_radio.isChecked()


class PgnDialog(QDialog):
    """Dialog for PGN actions"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("棋谱")
        self.setMinimumWidth(240)

        layout = QVBoxLayout(self)

        action_group = QGroupBox("棋谱操作")
        action_layout = QHBoxLayout()
        self.open_btn = QPushButton("打开")
        self.save_btn = QPushButton("保存")
        action_layout.addWidget(self.open_btn)
        action_layout.addWidget(self.save_btn)
        action_group.setLayout(action_layout)
        layout.addWidget(action_group)
        
        # Format settings
        format_group = QGroupBox("格式设置")
        format_layout = QFormLayout()
        
        self.pgn_format = QComboBox()
        self.pgn_format.addItems(["中文纵线格式 (炮二平五)", "ICCS 坐标格式 (C2-E2)"])
        format_layout.addRow("棋谱格式:", self.pgn_format)
        
        format_group.setLayout(format_layout)
        layout.addWidget(format_group)

        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)

    def set_format(self, format_str: str):
        """Set current PGN format"""
        self.pgn_format.setCurrentIndex(1 if format_str == 'ICCS' else 0)

    def get_format(self) -> str:
        """Get selected PGN format"""
        return 'ICCS' if self.pgn_format.currentIndex() == 1 else 'Chinese'


class BoardEditorDialog(QDialog):
    """Dialog for editing board position"""
    
    def __init__(self, board_widget, parent=None):
        super().__init__(parent)
        self.board_widget = board_widget
        self.setWindowTitle("编辑棋盘")
        self.setMinimumWidth(300)
        
        layout = QVBoxLayout(self)
        
        # Instructions
        instructions = QLabel("左键放置棋子，右键删除棋子")
        instructions.setObjectName("secondary")
        layout.addWidget(instructions)
        
        # Red pieces
        red_group = QGroupBox("红方棋子")
        red_layout = QGridLayout()
        self.red_buttons = []
        red_pieces = [
            (PieceType.KING, "帅"), (PieceType.ADVISOR, "仕"), (PieceType.BISHOP, "相"),
            (PieceType.ROOK, "车"), (PieceType.KNIGHT, "马"), (PieceType.CANNON, "炮"),
            (PieceType.PAWN, "兵")
        ]
        for i, (ptype, name) in enumerate(red_pieces):
            btn = QPushButton(name)
            btn.setCheckable(True)
            btn.setObjectName("redPiece")
            btn.setMinimumSize(40, 40)
            btn.clicked.connect(lambda checked, pt=ptype, s=Side.RED: self._select_piece(pt, s))
            red_layout.addWidget(btn, 0, i)
            self.red_buttons.append(btn)
        red_group.setLayout(red_layout)
        layout.addWidget(red_group)
        
        # Black pieces
        black_group = QGroupBox("黑方棋子")
        black_layout = QGridLayout()
        self.black_buttons = []
        black_pieces = [
            (PieceType.KING, "将"), (PieceType.ADVISOR, "士"), (PieceType.BISHOP, "象"),
            (PieceType.ROOK, "車"), (PieceType.KNIGHT, "馬"), (PieceType.CANNON, "砲"),
            (PieceType.PAWN, "卒")
        ]
        for i, (ptype, name) in enumerate(black_pieces):
            btn = QPushButton(name)
            btn.setCheckable(True)
            btn.setObjectName("blackPiece")
            btn.setMinimumSize(40, 40)
            btn.clicked.connect(lambda checked, pt=ptype, s=Side.BLACK: self._select_piece(pt, s))
            black_layout.addWidget(btn, 0, i)
            self.black_buttons.append(btn)
        black_group.setLayout(black_layout)
        layout.addWidget(black_group)
        
        # Side to move
        side_group = QGroupBox("先行方")
        side_layout = QHBoxLayout()
        self.red_first = QRadioButton("红先")
        self.black_first = QRadioButton("黑先")
        self.red_first.setChecked(True)
        side_layout.addWidget(self.red_first)
        side_layout.addWidget(self.black_first)
        side_group.setLayout(side_layout)
        layout.addWidget(side_group)
        
        # Action buttons
        action_layout = QHBoxLayout()
        
        import_btn = QPushButton("导入局面")
        import_btn.clicked.connect(self._import_fen)
        action_layout.addWidget(import_btn)
        
        export_btn = QPushButton("导出局面")
        export_btn.clicked.connect(self._export_fen)
        action_layout.addWidget(export_btn)
        
        clear_btn = QPushButton("清空棋盘")
        clear_btn.clicked.connect(self._clear_board)
        action_layout.addWidget(clear_btn)
        
        reset_btn = QPushButton("初始局面")
        reset_btn.clicked.connect(self._reset_board)
        action_layout.addWidget(reset_btn)
        
        layout.addLayout(action_layout)
        
        # Dialog buttons
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._confirm)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        
        self.selected_piece = None
        self.all_buttons = self.red_buttons + self.black_buttons
    
    def _select_piece(self, piece_type: PieceType, side: Side):
        """Select a piece type to place"""
        # Uncheck all other buttons
        for btn in self.all_buttons:
            if btn.isChecked() and btn != self.sender():
                btn.setChecked(False)
        
        if self.sender().isChecked():
            self.selected_piece = Piece(piece_type, side)
            self.board_widget.edit_piece = self.selected_piece
        else:
            self.selected_piece = None
            self.board_widget.edit_piece = None
    
    def _clear_board(self):
        """Clear all pieces from the board"""
        for rank in range(10):
            for file in range(9):
                self.board_widget.board.set_piece(file, rank, None)
        self.board_widget.update()
    
    def _reset_board(self):
        """Reset to starting position"""
        self.board_widget.board.load_fen(STARTING_FEN)
        self.red_first.setChecked(True)
        self.board_widget.update()
    
    def _import_fen(self):
        """Import position from FEN string via dialog"""
        text, ok = QInputDialog.getText(
            self, "导入局面", "请输入FEN字符串:",
            text="rnbakabnr/9/1c5c1/p1p1p1p1p/9/9/P1P1P1P1P/1C5C1/9/RNBAKABNR w - - 0 1"
        )
        
        if ok and text.strip():
            fen = text.strip()
            # Load FEN
            if self.board_widget.board.load_fen(fen):
                # Update side to move radio buttons
                if self.board_widget.board.current_side == Side.RED:
                    self.red_first.setChecked(True)
                else:
                    self.black_first.setChecked(True)
                self.board_widget.update()
            else:
                QMessageBox.warning(self, "错误", "无效的FEN字符串")

    def _export_fen(self):
        """Export current position to FEN string via dialog"""
        # Set current side based on radio buttons first
        orig_side = self.board_widget.board.current_side
        if self.red_first.isChecked():
            self.board_widget.board.current_side = Side.RED
        else:
            self.board_widget.board.current_side = Side.BLACK
            
        fen = self.board_widget.board.to_fen()
        
        # Restore side
        self.board_widget.board.current_side = orig_side
        
        # Show dialog with FEN string that can be copied
        dialog = QDialog(self)
        dialog.setWindowTitle("导出局面")
        dialog.setMinimumWidth(500)
        
        layout = QVBoxLayout(dialog)
        
        label = QLabel("当前局面的FEN字符串（可复制）:")
        layout.addWidget(label)
        
        from qtpy.QtWidgets import QLineEdit
        fen_edit = QLineEdit()
        fen_edit.setText(fen)
        fen_edit.setReadOnly(True)
        fen_edit.selectAll()
        layout.addWidget(fen_edit)
        
        # Copy button
        copy_btn = QPushButton("复制到剪贴板")
        def copy_fen():
            from qtpy.QtWidgets import QApplication
            QApplication.clipboard().setText(fen)
            QMessageBox.information(dialog, "成功", "FEN已复制到剪贴板")
        copy_btn.clicked.connect(copy_fen)
        layout.addWidget(copy_btn)
        
        # Close button
        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(dialog.accept)
        layout.addWidget(close_btn)
        
        dialog.exec_()
    
    def _confirm(self):
        """Confirm the edited position"""
        # Set side to move
        if self.red_first.isChecked():
            self.board_widget.board.current_side = Side.RED
        else:
            self.board_widget.board.current_side = Side.BLACK
        
        # Check if red is on top (non-standard position)
        # If so, flip the board to normalize it
        red_king = self.board_widget.board._find_king(Side.RED)
        if red_king and red_king[1] >= 5:
            # Red king is in upper half - flip the board to normalize
            self._flip_board_position()
        
        board = self.board_widget.board
        error = board.position_error()
        if error:
            QMessageBox.warning(self, "请检查局面", error)
            return
        board.load_fen(board.to_fen())
        self.accept()
    
    def _flip_board_position(self):
        """Flip the board position vertically to normalize red to bottom"""
        board = self.board_widget.board
        new_board = [[None] * 9 for _ in range(10)]
        
        for rank in range(10):
            for file in range(9):
                piece = board.board[rank][file]
                if piece:
                    # Flip rank: 0->9, 1->8, ..., 9->0
                    new_rank = 9 - rank
                    new_board[new_rank][file] = piece
        
        board.board = new_board


class MainWindow(QMainWindow):
    """Main application window"""
    
    def __init__(self, load_settings=True):
        super().__init__()
        
        self.setWindowTitle("中国象棋")
        self.setMinimumSize(820, 580)
        self.resize(1100, 810)
        
        # Game state
        self.board = ChessBoard()
        self.settings = {
            'red_player': PlayerType.HUMAN,
            'black_player': PlayerType.ENGINE,
            'engine_path': '',
            'think_time': 2000,
            'depth': 0,
            'threads': 1,
            'theme': 'light',
            'pgn_format': 'Chinese'
        }
        
        # Engine
        self.engine = UCIEngine()
        self.engine.on_bestmove = self._on_engine_move
        self.engine.on_info = self._on_engine_info
        self.engine.on_ready = self._on_engine_ready
        
        self.engine.on_error = self._on_engine_error
        self._search = None
        self._search_fen = ""
        self._score = None
        self._depth = 0
        self._last_pv_text = ""
        self._engine_error = ""
        self._hint = ""
        self._paused = True
        self._manual_stop = False
        self._browsing = False
        self._initial_fen = STARTING_FEN
        self.redo_stack = []
        self._analysis_scores = []
        self._review = []
        self._realtime_analysis_enabled = False
        self._live_pending = None
        self._next_search = QTimer(self)
        self._next_search.setSingleShot(True)
        self._next_search.timeout.connect(self._schedule_search)

        self._setup_ui()
        self._setup_toolbar()
        self._setup_statusbar()
        
        # Load settings (this will also start the engine if path is set)
        if load_settings:
            self.load_settings()
        self._apply_theme()
        
        self._update_status()
    
    def _get_engine_go_params(self):
        """Get parameters for engine.go based on settings"""
        think_time = self.settings['think_time']
        depth = self.settings.get('depth', 0)
        
        if think_time == 0 and depth == 0:
            return None  # Invalid configuration
            
        kwargs = {}
        if think_time > 0:
            kwargs['movetime'] = think_time
        
        if depth > 0:
            kwargs['depth'] = depth
            
        return kwargs

    def _setup_ui(self):
        """Setup the main UI layout"""
        central = QWidget()
        self.setCentralWidget(central)
        
        layout = QHBoxLayout(central)
        layout.setContentsMargins(10, 10, 10, 10)
        
        # Clock Manager (Create logic and widgets)
        self.clock_widget = ClockManager()
        
        # Container for game area (WinRate, Board, Clocks)
        game_area_layout = QGridLayout()
        game_area_layout.setSpacing(5)
        # Vertical spacing for clocks
        game_area_layout.setVerticalSpacing(10)
        
        # Win rate bar (row 0-2, col 0) - Spans all 3 rows
        self.win_rate_bar = WinRateBar()
        game_area_layout.addWidget(self.win_rate_bar, 0, 0, 3, 1)
        
        # Top Clock (row 0, col 1)
        game_area_layout.addWidget(self.clock_widget.top_label, 0, 1, Qt.AlignCenter)
        
        # Board (row 1, col 1)
        self.board_widget = BoardWidget()
        self.board_widget.set_board(self.board)
        self.board_widget.move_made.connect(self._on_player_move)
        game_area_layout.addWidget(self.board_widget, 1, 1)
        
        # Bottom Clock (row 2, col 1)
        game_area_layout.addWidget(self.clock_widget.bottom_label, 2, 1, Qt.AlignCenter)
        
        # Set column stretch
        game_area_layout.setColumnStretch(1, 1) # Board takes extra space
        
        layout.addLayout(game_area_layout, stretch=1)
        
        # Side panel
        panel = QWidget()
        panel.setMinimumWidth(334)
        panel.setMaximumWidth(480)
        side_panel = QVBoxLayout(panel)
        side_panel.setContentsMargins(4, 4, 4, 4)
        side_panel.setSpacing(12)

        # Always reserve the same space, including during fast engine updates.
        self.banner = QFrame()
        self.banner.setObjectName("banner")
        info_layout = QVBoxLayout(self.banner)
        info_layout.setContentsMargins(17, 13, 17, 14)
        info_layout.setSpacing(5)
        title_row = QHBoxLayout()
        self.turn_label = QLabel()
        self.turn_label.setObjectName("turn")
        title_row.addWidget(self.turn_label)
        title_row.addStretch()
        self.mode_label = QLabel()
        title_row.addWidget(self.mode_label)
        info_layout.addLayout(title_row)
        self.engine_info_label = QLabel()
        self.engine_info_label.setTextFormat(Qt.PlainText)
        self.engine_info_label.setStyleSheet("font-size: 23px; font-weight: bold; color: white;")
        self.engine_info_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        info_layout.addWidget(self.engine_info_label)
        self.pv_label = QLabel()
        self.pv_label.setTextFormat(Qt.PlainText)
        self.pv_label.setWordWrap(True)
        self.pv_label.setMinimumHeight(21)
        self.pv_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.pv_label.setStyleSheet("font-size: 13px; color: #dceafa;")
        info_layout.addWidget(self.pv_label)
        side_panel.addWidget(self.banner)

        from qtpy.QtWidgets import QSplitter
        history_chart_splitter = QSplitter(Qt.Horizontal)
        history_chart_splitter.setHandleWidth(12)
        history_chart_splitter.setChildrenCollapsible(False)
        self.move_history = MoveHistoryWidget()
        self.move_history.move_selected.connect(self._goto_move)
        self.analysis_chart = AnalysisChart()
        self.analysis_chart.point_clicked.connect(self._goto_move)
        self.analysis_chart.score_updated.connect(self._on_analysis_score_update)
        history_chart_splitter.addWidget(self.move_history)
        history_chart_splitter.addWidget(self.analysis_chart)
        history_chart_splitter.setSizes([190, 190])
        side_panel.addWidget(history_chart_splitter, stretch=1)

        self.analysis_score_label = QLabel("暂无局面评分")
        self.analysis_score_label.setAlignment(Qt.AlignCenter)
        self.analysis_score_label.setObjectName("secondary")
        side_panel.addWidget(self.analysis_score_label)

        controls = QGridLayout()
        controls.setSpacing(8)

        def button(row, col, name, slot, shortcut=None, style=""):
            btn = QPushButton(name)
            btn.setObjectName(style)
            btn.setMinimumHeight(39)
            btn.clicked.connect(slot)
            if shortcut:
                btn.setShortcut(shortcut)
                btn.setToolTip(f"{name}  ({shortcut})")
            controls.addWidget(btn, row, col)
            return btn

        self.prev_btn = button(0, 0, "上一步", self._step_back, "Left")
        self.next_btn = button(0, 1, "下一步", self._step_forward, "Right")
        self.undo_btn = button(1, 0, "悔棋", self._undo_move, "Ctrl+Z")
        self.hint_btn = button(1, 1, "走法提示", self._request_hint, "H", "hint")
        self.start_btn = button(2, 0, "自动思考", self._resume_engine)
        self.stop_btn = button(2, 1, "停止思考", self._stop_engine, "Esc", "stop")
        side_panel.addLayout(controls)
        layout.addWidget(panel, stretch=7)
        layout.setStretch(0, 11)

    def _setup_toolbar(self):
        toolbar = QToolBar("工具栏")
        toolbar.setMovable(False)
        self.addToolBar(toolbar)
        logo = QLabel()
        logo.setPixmap(QIcon(get_resource_path("xiangqi_pyqt.png")).pixmap(27, 27))
        toolbar.addWidget(logo)
        title = QLabel("中国象棋")
        title.setStyleSheet("font-size: 17px; font-weight: bold; padding: 0 14px 0 3px;")
        toolbar.addWidget(title)
        toolbar.addSeparator()

        def action(text, slot, shortcut=None):
            item = QAction(text, self)
            item.triggered.connect(slot)
            if shortcut:
                item.setShortcut(shortcut)
            toolbar.addAction(item)
            return item

        self.new_action = action("新游戏", self._new_game, "Ctrl+N")
        action("翻转", self._flip_board, "F")
        self.edit_action = action("编辑", self._edit_board)
        self.pgn_action = action("棋谱", self._show_pgn_dialog)
        self.analysis_action = action("分析", self._show_analysis_dialog)
        self.clock_action = action("计时", self._toggle_clock)
        self.clock_action.setCheckable(True)
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        toolbar.addWidget(spacer)
        self.theme_action = action("深色", self._toggle_theme, "Ctrl+Shift+L")
        self.settings_action = action("设置", self._show_settings)
        action("关于", self._show_about)

    def _apply_theme(self):
        name = self.settings["theme"]
        apply_theme(name)
        other = "浅色" if name == "dark" else "深色"
        self.theme_action.setText(other)
        self.theme_action.setToolTip(f"切换到{other}皮肤  (Ctrl+Shift+L)")
        self.move_history.refresh_theme()
        self.analysis_chart.refresh_theme()
        self.clock_widget.refresh_theme()
        self.board_widget.update()

    def _toggle_theme(self):
        self.settings["theme"] = "light" if self.settings["theme"] == "dark" else "dark"
        self._apply_theme()
        self.save_settings()

    def _setup_statusbar(self):
        self.statusbar = QStatusBar()
        self.setStatusBar(self.statusbar)
        self.status_label = QLabel()
        self.statusbar.addWidget(self.status_label)
        self.engine_status_label = QLabel()
        self.engine_status_label.setTextFormat(Qt.PlainText)
        self.engine_status_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.engine_status_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.statusbar.addWidget(self.engine_status_label, stretch=1)

    def _set_engine_status(self, text):
        self.engine_status_label.setText(text)
        self.engine_status_label.setToolTip(text)

    def _update_status(self):
        """Derive the enabled actions and the visible notice from the same state."""
        editing = self.board_widget.edit_mode
        reviewing = bool(self._review)
        busy = self._search is not None
        blocked = editing or reviewing or self._search in (Search.MOVE, Search.HINT)
        over = self._is_game_over()
        ready = self.engine.is_ready and not self._engine_error
        # A cancelled live search can still be draining when the turn changes.
        awaiting_move = (not self._paused and self._current_player() == PlayerType.ENGINE
                         and self.engine.process is not None and not self._engine_error)
        self.board_widget.interaction_enabled = not (blocked or over or awaiting_move)
        self.prev_btn.setEnabled(not blocked and bool(self.board.move_history))
        self.next_btn.setEnabled(not blocked and bool(self.redo_stack))
        self.undo_btn.setEnabled(self.prev_btn.isEnabled())
        self.hint_btn.setEnabled(ready and not (busy or blocked or over))
        self.hint_btn.setText("计算提示中…" if self._search == Search.HINT else "走法提示")
        self.hint_btn.setShortcut("H")
        self.start_btn.setEnabled(not (editing or reviewing or busy or over)
                                  and (self._paused or not ready))
        self.stop_btn.setEnabled(not editing and self._search != Search.STOPPING and
                                 (busy or reviewing or not self._paused or self._realtime_analysis_enabled))
        self.new_action.setEnabled(not editing)
        self.edit_action.setEnabled(not editing)
        self.clock_action.setEnabled(not editing)
        for action in (self.pgn_action, self.settings_action, self.analysis_action):
            action.setEnabled(not (editing or reviewing or busy))
        self.move_history.setEnabled(not blocked)
        self.analysis_chart.setEnabled(not blocked)

        red = self.board.current_side == Side.RED
        side = "红方" if red else "黑方"
        player = self._current_player().value
        self.status_label.setText(f"第 {self.board.fullmove_number} 回合    ·    共 {len(self.board.move_history)} 着")
        self.turn_label.setText(f"{side}  ·  {player}")
        self.turn_label.setStyleSheet("color: white; font-weight: bold; font-size: 13px;"
                                      "padding: 3px 9px; border-radius: 4px; background: " +
                                      ("#bb3535" if red else "#101925"))
        color = "#1b334d"
        mode = "自动思考已暂停" if self._paused else "对弈中"
        title = f"轮到{side}走棋"
        detail = "选择己方棋子，绿色标记为可走位置"
        if editing:
            mode, title, detail = "编辑中", "正在编辑局面", "左键放置棋子，右键移除棋子"
        elif reviewing:
            mode, title, detail = "整局分析", f"正在分析第 {len(self._analysis_scores)+1} 着", f"共 {len(self._review)} 着，可随时停止"
        elif over:
            winner = "黑方" if red else "红方"
            mode = "对局结束"
            if self.board.is_checkmate() or self.board.is_stalemate():
                title = winner + ("胜 · 将死" if self.board.is_checkmate() else "胜 · 困毙")
            else:
                title = "和棋 · " + self.board.can_claim_draw()[1]
            detail = "可回看棋谱或开始新游戏"
        elif self._search in (Search.MOVE, Search.HINT):
            mode = self._search.value
            title = "正在计算建议走法…" if self._search == Search.HINT else f"{side}引擎思考中…"
            detail = "可按 Esc 停止思考"
        elif self._search == Search.STOPPING:
            mode, detail = "正在停止", "等待引擎结束本次搜索"
        elif self._engine_error:
            mode, color, detail = "引擎已暂停", "#844326", "可手动走棋，或在设置中检查引擎"
        elif self._hint:
            color, mode = "#124e9a", "建议走法"
            title = self._hint
            detail = self._hint_detail()
        elif self._search == Search.LIVE or self._realtime_analysis_enabled:
            mode = "实时分析"
        elif self._browsing:
            mode = "回看棋谱"
        elif self._paused and self._current_player() == PlayerType.ENGINE:
            detail = "点击「自动思考」让引擎走棋，也可手动走棋"
        if not editing and not reviewing and not over and self.board._is_king_in_check(self.board.current_side):
            mode = "将军！  " + mode
            if not busy and not self._hint:
                title = f"{side}被将军，请应将"
                color = "#903c33"
        self.banner.setStyleSheet(f"QFrame#banner {{ background: {color}; border-radius: 10px; }}"
                                  "QFrame#banner QLabel { color: #e3ecfa; font-size: 13px; }")
        self.mode_label.setText(mode)
        self.engine_info_label.setText(title)
        self.pv_label.setText(detail)
        self.pv_label.setToolTip(detail)
        if not busy:
            self._set_engine_status(self._engine_error or (
                "引擎已就绪" if ready else "正在连接引擎…" if self.engine.process else "引擎未连接，请在设置中选择引擎"
            ))

    def _new_game(self):
        if self.board_widget.edit_mode:
            return
        both_engines = self.settings["red_player"] == self.settings["black_player"] == PlayerType.ENGINE
        self._replace_game(ChessBoard(), paused=both_engines)

    def _replace_game(self, board, paused=True):
        """Commit a fully validated game, invalidating every previous engine request."""
        self._cancel_search()
        self._paused = paused
        self._manual_stop = False
        self._browsing = bool(board.move_history)
        self.board = board
        start = board.copy()
        while start.move_history:
            start.undo_move()
        self._initial_fen = start.to_fen()
        self.redo_stack.clear()
        self._analysis_scores = []
        self.analysis_chart.clear()
        self.clock_widget.reset()
        if self.engine.is_ready:
            self.engine.new_game()
        self._position_changed()
        self._schedule_search()

    def _toggle_clock(self):
        if self.clock_widget.isVisible():
            self.clock_widget.hide()
            self.clock_widget.reset()
        else:
            self.clock_widget.show()
            self._update_clock()

    def _update_clock(self):
        if not self.clock_widget.isVisible():
            return
        if (self._review or self._browsing or self.board_widget.edit_mode
                or self._is_game_over() or not self.board.move_history):
            self.clock_widget.stop_timing()
        else:
            self.clock_widget.start_timing(self.board.current_side)

    def _all_moves(self):
        return self.board.move_history + list(reversed(self.redo_stack))

    def _red_moved(self, index):
        return (index % 2 == 0) == (self._initial_fen.split()[1] == "w")

    def _position_changed(self):
        self._clear_hint()
        self.board_widget.set_board(self.board)
        self.win_rate_bar.reset()
        self.move_history.clear()
        temp = ChessBoard()
        for i, move in enumerate(self.board.move_history):
            temp.board = self.board.position_history[i]
            self.move_history.add_move(i // 2 + 1, temp.move_to_chinese(move), self._red_moved(i))
        if self.redo_stack:
            future = self.board.copy()
            for i, move in enumerate(reversed(self.redo_stack), len(self.board.move_history)):
                self.move_history.add_move(i // 2 + 1, future.move_to_chinese(move), self._red_moved(i))
                future.make_move(move)

        index = len(self.board.move_history) - 1
        self.move_history.highlight_move(index)
        if index >= 0:
            self.board_widget.set_last_move(self.board.move_history[index])
        if self.board.is_checkmate() or self.board.is_stalemate():
            red_won = self.board.current_side == Side.BLACK
            result = "红方胜" if red_won else "黑方胜"
            if self.board.is_stalemate():
                result += "（困毙）"
            self.move_history.set_result(result, "red" if red_won else "black")
        elif self.board.is_draw():
            self.move_history.set_result(f"和棋（{self.board.can_claim_draw()[1]}）")
        self.analysis_chart.set_scores(self._analysis_scores)
        self.analysis_chart.highlight_move(index)
        self._update_status()
        self._update_clock()

    def _goto_move(self, move_index, discard=False):
        """Navigation is reversible. Only undo and a new branch discard future scores."""
        if self.board_widget.edit_mode or self._review or self._search in (Search.MOVE, Search.HINT):
            return
        target = move_index + 1
        current = len(self.board.move_history)
        if target == current or not 0 <= target <= current + len(self.redo_stack):
            return
        self._cancel_search()
        self._paused = self._browsing = True
        while len(self.board.move_history) > target:
            self.redo_stack.append(self.board.undo_move())
        while len(self.board.move_history) < target:
            if not self.board.make_move(self.redo_stack[-1]):
                break
            self.redo_stack.pop()
        if discard:
            self.redo_stack.clear()
            del self._analysis_scores[target:]
        self._position_changed()

    def _on_analysis_score_update(self, move_index, score_cp):
        if score_cp is None:
            self.analysis_score_label.setText("暂无局面评分")
            return
        if abs(score_cp) >= 30000:
            text = "红方必胜" if score_cp > 0 else "黑方必胜"
        else:
            text = f"红方评分 {score_cp / 100:+.2f}"
        side = "红" if self._red_moved(move_index) else "黑"
        self.analysis_score_label.setText(f"第 {move_index // 2 + 1} 回合（{side}）    {text}")

    def _step_back(self):
        self._goto_move(len(self.board.move_history) - 2)

    def _step_forward(self):
        self._goto_move(len(self.board.move_history))

    def _undo_move(self):
        count = len(self.board.move_history)
        # Undo the reply as well only in human vs engine games.
        pair = self._current_player() == PlayerType.HUMAN and self._other_player() == PlayerType.ENGINE
        self._goto_move(max(0, count - (2 if pair else 1)) - 1, discard=True)

    def _flip_board(self):
        """Flip the board view"""
        self.board_widget.flip_board()
        # Sync win rate bar with board orientation
        self.win_rate_bar.set_flipped(self.board_widget.flipped)
        # Sync clock positions
        self.clock_widget.set_flipped(self.board_widget.flipped)
    
    def _edit_board(self):
        if self.board_widget.edit_mode:
            return
        self._cancel_search()
        self._paused = True
        self._clear_hint()
        self.clock_widget.stop_timing()
        self.board_widget.edit_mode = True
        self.board_widget.set_board(self.board.copy())
        self._edit_dialog = BoardEditorDialog(self.board_widget, self)
        self._edit_dialog.black_first.setChecked(self.board.current_side == Side.BLACK)
        self._edit_dialog.finished.connect(self._on_edit_finished)
        self._update_status()
        self._edit_dialog.show()

    def _on_edit_finished(self, result):
        self.board_widget.edit_mode = False
        self.board_widget.edit_piece = None
        self._edit_dialog.deleteLater()
        if result == QDialog.Accepted:
            if self.board_widget.flipped:
                self._flip_board()
            self._replace_game(self.board_widget.board)
        else:
            self._position_changed()

    def _export_pgn(self):
        """Export game to PGN file"""
        file_path, _ = QFileDialog.getSaveFileName(self, "保存对局", "", "PGN Files (*.pgn);;All Files (*)")
        if not file_path:
            return
            
        try:
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(self._build_pgn_text())
                    
            QMessageBox.information(self, "成功", "对局保存成功")
        except Exception as e:
            QMessageBox.critical(self, "错误", f"保存失败: {str(e)}")

    def _build_pgn_text(self, pgn_format=None, include_future=False):
        """Analysis exports include the continuation even when viewing a past move."""
        board = self.board
        if include_future and self.redo_stack:
            board = board.copy()
            for move in reversed(self.redo_stack):
                if not board.make_move(move):
                    raise ValueError(f"无法回放走法 {move}")
        if pgn_format is None:
            pgn_format = self.settings.get('pgn_format')

        lines = []
        lines.append('[Game "Xiangqi"]')
        lines.append(f'[Date "{datetime.date.today().strftime("%Y.%m.%d")}"]')
        lines.append(f'[Red "{self.settings["red_player"].value}"]')
        lines.append(f'[Black "{self.settings["black_player"].value}"]')
        if pgn_format == 'ICCS':
            lines.append('[Format "ICCS"]')

        initial_fen = self._initial_fen
        if initial_fen != STARTING_FEN:
            lines.append('[Setup "1"]')
            lines.append(f'[FEN "{initial_fen}"]')

        result = "*"
        if board.is_checkmate() or board.is_stalemate():
            result = "0-1" if board.current_side == Side.RED else "1-0"
        elif board.is_draw():
            result = "1/2-1/2"
        lines.append(f'[Result "{result}"]')
        lines.append("")

        temp_board = ChessBoard()
        line = ""
        use_iccs = pgn_format == 'ICCS'

        for i, move in enumerate(board.move_history):
            move_num = i // 2 + 1

            if use_iccs:
                move_str = board.move_to_iccs(move)
            else:
                if i < len(board.position_history):
                    temp_board.board = board.position_history[i]
                    move_str = board.move_to_chinese(move, temp_board)
                else:
                    move_str = move

            if i % 2 == 0:
                line += f"{move_num}. {move_str} "
            else:
                line += f"{move_str} "

            if len(line) > 80:
                lines.append(line.rstrip())
                line = ""

        if line:
            lines.append(line.rstrip())

        return "\n".join(lines) + "\n"

    def _import_pgn(self):
        """Import game from PGN file"""
        file_path, _ = QFileDialog.getOpenFileName(self, "打开对局", "", "PGN Files (*.pgn);;All Files (*)")
        if not file_path:
            return
            
        try:
            with open(file_path, encoding="utf-8-sig") as f:
                board = self._parse_pgn(f.read())
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "导入失败", str(error))
            return
        self._replace_game(board)

    @staticmethod
    def _parse_pgn(text):
        board = ChessBoard()
        match = re.search(r'\[FEN\s+"([^"]*)"\]', text)
        if match and (not board.load_fen(match.group(1)) or board.position_error()):
            raise ValueError("无效的初始局面")
        content = re.sub(r'\[.*?\]|\{[^}]*\}|;[^\n]*', '', text)
        content = re.sub(r'\d+\.(?:\.\.)?', '', content)
        for token in content.split():
            if token in ("*", "1-0", "0-1", "1/2-1/2"):
                continue
            move = board.iccs_to_move(token) or board.chinese_to_move(token)
            if not move or not board.make_move(move):
                raise ValueError(f"第 {len(board.move_history)+1} 着无法识别或不合法：{token}")
        if not match and not board.move_history:
            raise ValueError("棋谱中没有走法或初始局面")
        return board

    def _show_settings(self):
        dialog = SettingsDialog(self)
        dialog.set_settings(self.settings)
        if dialog.exec_() != QDialog.Accepted:
            return
        new_settings = dialog.get_settings()
        if self.settings["theme"] != new_settings["theme"]:
            self.settings["theme"] = new_settings["theme"]
            self._apply_theme()
            if all(self.settings[key] == value for key, value in new_settings.items()):
                self.save_settings()
                return
        restart = (new_settings["engine_path"] != self.settings["engine_path"]
                   or not self.engine.is_ready or bool(self._engine_error))
        self.settings.update(new_settings)
        self.save_settings()
        self._clear_hint()
        if restart:
            self._start_engine(self.settings["engine_path"])
        else:
            self.engine.set_option("Threads", self.settings["threads"])
            self._schedule_search()
        self._update_status()

    def _show_about(self):
        """Show about dialog"""
        QMessageBox.about(self, "关于", 
            "软件名称：xiangqi_pyqt\n"
            "软件仓库：https://github.com/yanyuandaxia/xiangqi_pyqt\n"
            "作者：yanyuandaxia"
        )

    def _show_analysis_dialog(self):
        """Show analysis options dialog"""
        dialog = AnalysisOptionsDialog(self._realtime_analysis_enabled, self)
        dialog.load_clicked.connect(self._load_analysis_results)
        dialog.save_clicked.connect(self._save_analysis_results)

        if dialog.exec_() == QDialog.Accepted:
            if dialog.is_realtime_selected():
                self._enable_realtime_analysis()
            else:
                self._start_analysis()

    def _show_pgn_dialog(self):
        """Show PGN dialog"""
        dialog = PgnDialog(self)
        
        # Set current format
        current_format = self.settings.get('pgn_format', 'Chinese')
        dialog.set_format(current_format)
        
        # Connect signals
        def update_format():
            self.settings['pgn_format'] = dialog.get_format()
            
        dialog.pgn_format.currentIndexChanged.connect(update_format)
        dialog.open_btn.clicked.connect(self._import_pgn)
        dialog.save_btn.clicked.connect(self._export_pgn)
        
        dialog.exec_()

    def _enable_realtime_analysis(self):
        if not self.engine.is_ready:
            QMessageBox.information(self, "提示", "请先在设置中连接引擎")
            return
        self._realtime_analysis_enabled = True
        self._queue_live()
        self._schedule_search()

    def _queue_live(self):
        if self._realtime_analysis_enabled and self.board.move_history:
            self._live_pending = (self.board.to_fen(), len(self.board.move_history) - 1)

    def _set_analysis_score(self, index, score):
        if index >= len(self._analysis_scores):
            self._analysis_scores.extend([None] * (index + 1 - len(self._analysis_scores)))
        self._analysis_scores[index] = score
        self.analysis_chart.set_scores(self._analysis_scores)
        self.analysis_chart.highlight_move(len(self.board.move_history) - 1)

    def _save_analysis_results(self):
        """Save analysis results to a JSON file"""
        if not self._analysis_scores:
            QMessageBox.information(self, "提示", "没有可存储的分析结果")
            return

        default_name = f"analysis_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.analysis.json"
        default_path = os.path.join(get_user_data_path(), default_name)
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "保存分析结果",
            default_path,
            "分析结果 (*.analysis.json);;JSON (*.json);;所有文件 (*)"
        )
        if not file_path:
            return

        try:
            pgn = self._build_pgn_text(include_future=True)
        except ValueError as error:
            QMessageBox.warning(self, "存储失败", str(error))
            return
        data = {
            "version": 2,
            "initial_fen": self._initial_fen,
            "created_at": datetime.datetime.now().isoformat(),
            "moves": self._all_moves(),
            "scores": list(self._analysis_scores),
            "pgn_format": self.settings.get('pgn_format'),
            "pgn": pgn
        }

        try:
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=4)
        except Exception as e:
            QMessageBox.warning(self, "错误", f"存储分析结果失败: {str(e)}")

    def _load_analysis_results(self):
        """Load analysis results from a JSON file"""
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "读取分析结果",
            get_user_data_path(),
            "分析结果 (*.analysis.json);;JSON (*.json);;所有文件 (*)"
        )
        if not file_path:
            return

        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except Exception as e:
            QMessageBox.warning(self, "错误", f"读取分析结果失败: {str(e)}")
            return

        try:
            board, scores = self._parse_analysis(data)
        except ValueError as exc:
            QMessageBox.warning(self, "读取失败", str(exc))
            return
        initial = board.copy()
        while initial.move_history:
            initial.undo_move()
        if board.move_history != self._all_moves() or initial.to_fen() != self._initial_fen:
            if QMessageBox.question(self, "加载棋谱", "分析结果来自其他局面，是否同时载入棋谱？") != QMessageBox.Yes:
                return
            self._replace_game(board)
        self._analysis_scores = scores
        self.analysis_chart.set_scores(scores)
        self.analysis_chart.highlight_move(len(self.board.move_history) - 1)

    @staticmethod
    def _parse_analysis(data):
        if not isinstance(data, dict):
            raise ValueError("分析文件格式不正确")
        moves, scores = data.get("moves"), data.get("scores")
        if (not isinstance(moves, list) or not isinstance(scores, list)
                or len(scores) > len(moves)
                or any(s is not None and (type(s) is not int or abs(s) > 1000000) for s in scores)):
            raise ValueError("分析结果与棋谱不匹配")
        match = re.search(r'\[FEN\s+"([^"]*)"\]', str(data.get("pgn", "")))
        fen = data.get("initial_fen", match.group(1) if match else STARTING_FEN)
        board = ChessBoard()
        if not board.load_fen(fen) or board.position_error():
            raise ValueError("无效的初始局面")
        for move in moves:
            if not isinstance(move, str) or not board.make_move(move):
                raise ValueError("分析记录中存在非法走法")
        return board, scores

    def load_settings(self):
        """Load settings from JSON file"""
        try:
            settings_path = get_settings_path(for_read=True)
            if os.path.exists(settings_path):
                with open(settings_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                
                if not isinstance(data, dict):
                    raise ValueError("settings")
                # Convert string back to Enum (value is the Chinese string)
                if 'red_player' in data:
                    data['red_player'] = PlayerType(data['red_player'])
                if 'black_player' in data:
                    data['black_player'] = PlayerType(data['black_player'])
                
                for key, low, high in (("threads", 1, 32), ("depth", 0, 100), ("think_time", 0, 600000)):
                    value = data.get(key, self.settings[key])
                    if type(value) is not int or not low <= value <= high:
                        raise ValueError(key)
                if not isinstance(data.get("engine_path", ""), str):
                    raise ValueError("engine_path")
                if data.get("theme") not in ("light", "dark"):
                    data["theme"] = "light"
                self.settings.update({k: data[k] for k in self.settings if k in data})
        except (OSError, ValueError, TypeError, AttributeError):
            self.statusbar.showMessage("设置文件无效，已使用默认值", 5000)

        self.settings['engine_path'] = self.settings['engine_path'] or get_default_engine_path()
        if self.settings['engine_path']:
            self._start_engine(self.settings['engine_path'])

    def save_settings(self):
        """Save settings to JSON file"""
        try:
            # Convert Enum to string (value) for JSON serialization
            data = self.settings.copy()
            if data['engine_path'] == get_default_engine_path():
                data['engine_path'] = ''
            data['red_player'] = data['red_player'].value
            data['black_player'] = data['black_player'].value
            
            settings_path = get_settings_path()
            with open(settings_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=4)
        except Exception as e:
            QMessageBox.warning(self, "错误", f"保存设置失败: {str(e)}")
    
    def _start_engine(self, path):
        self._engine_error = ""
        if not self.engine.start(get_engine_path(path)):
            self._on_engine_error("无法启动引擎，请检查设置中的路径和 CPU 架构")

    def _on_engine_ready(self):
        self._engine_error = ""
        self.engine.set_option("Threads", self.settings["threads"])
        self._schedule_search()

    def _on_engine_error(self, message):
        self._next_search.stop()
        self._search = self._live_pending = None
        self._review.clear()
        self._paused = self._manual_stop = True
        self._realtime_analysis_enabled = False
        self._engine_error = message
        self._clear_hint()
        self._update_status()
        self._update_clock()

    def _current_player(self):
        return self.settings["red_player" if self.board.current_side == Side.RED else "black_player"]

    def _other_player(self):
        return self.settings["black_player" if self.board.current_side == Side.RED else "red_player"]

    def _is_game_over(self):
        return self.board.is_draw() or self.board.is_checkmate() or self.board.is_stalemate()

    def _clear_hint(self):
        self._hint = ""
        self.board_widget.hint_move = None
        self.board_widget.update()

    def _hint_detail(self):
        parts = []
        if self._score is not None:
            if abs(self._score) >= 30000:
                parts.append("有杀棋" if self._score > 0 else "面临杀棋")
            else:
                parts.append(f"走棋方评分 {self._score/100:+.2f}")
        if self._depth:
            parts.append(f"深度 {self._depth}")
        if self._last_pv_text:
            parts.append(self._last_pv_text)
        return "    ".join(parts) or "按棋盘上的蓝色箭头走棋"

    def _on_player_move(self, move):
        # BoardWidget has already validated and applied this move.
        if self._search == Search.LIVE:
            self._cancel_search()
        self._paused = self._manual_stop
        self._after_move()

    def _after_move(self):
        self.redo_stack.clear()
        del self._analysis_scores[len(self.board.move_history) - 1:]
        self._browsing = False
        self._position_changed()
        self._queue_live()
        self._schedule_search()

    def _schedule_search(self):
        """One UCI process, one outstanding go. Review and play take priority."""
        self._update_status()
        if self._search or self.board_widget.edit_mode:
            return
        if self._review:
            index = len(self._analysis_scores)
            if index == len(self._review):
                self._review.clear()
                self._update_status()
                self._update_clock()
                self._set_engine_status(f"分析完成，共 {index} 着")
                return
            fen, terminal_score = self._review[index]
            if terminal_score is not None:
                self._set_analysis_score(index, terminal_score)
                self._next_search.start(0)
            else:
                self._begin_search(Search.REVIEW, fen)
            return
        if self._is_game_over():
            self._live_pending = None
            return
        if self._engine_error:
            return
        if not self.engine.is_ready:
            if not self.engine.process and not self._paused and self._current_player() == PlayerType.ENGINE:
                self._on_engine_error("引擎未连接，可手动走棋或在设置中选择引擎")
            return
        if not self._paused and self._current_player() == PlayerType.ENGINE:
            self._begin_search(Search.MOVE, self.board.to_fen())
        elif self._live_pending:
            self._begin_search(Search.LIVE, self._live_pending[0])

    def _begin_search(self, kind, fen):
        if self._search or self.engine.is_thinking:
            return
        if kind != Search.REVIEW and self.board.position_error():
            self._on_engine_error(self.board.position_error())
            return
        params = self._get_engine_go_params()
        if not params:
            self._on_engine_error("思考时间与深度不能同时为零，请修改设置")
            return
        self._clear_hint()
        self._search, self._search_fen = kind, fen
        self._score, self._depth, self._last_pv_text = None, 0, ""
        if not self.engine.set_position(fen=fen) or not self.engine.go(**params):
            if not self._engine_error:
                self._on_engine_error("无法开始搜索，请检查引擎设置")
            return
        self._set_engine_status(kind.value + "…")
        self._update_status()

    def _request_hint(self):
        if self.hint_btn.isEnabled() and not self._search and not self._review:
            self.board_widget.clear_selection()
            self._begin_search(Search.HINT, self.board.to_fen())

    def _on_engine_info(self, info: EngineInfo):
        if self._search in (None, Search.STOPPING):
            return
        if info.score_valid:
            self._score = info.score
        if info.depth:
            self._depth = info.depth
        if self._search == Search.REVIEW:
            return
        if info.wdl_valid:
            win, draw, loss = info.wdl
            if self.board.current_side == Side.BLACK:
                win, loss = loss, win
            self.win_rate_bar.set_wdl(win, draw, loss)
        if info.pv:
            temp = self.board.copy()
            line = []
            for move in info.pv.split()[:3]:
                notation = temp.move_to_chinese(move)
                if not temp.make_move(move):
                    break
                line.append(notation)
            self._last_pv_text = "  ".join(line)
        if self._depth:
            self.pv_label.setText(self._hint_detail())
            self.pv_label.setToolTip(self._hint_detail())
            self._set_engine_status(f"{self._search.value}    深度 {self._depth}    {info.nps // 1000}k 节点/秒")

    def _on_engine_move(self, move):
        kind, self._search = self._search, None
        if kind is None:
            return
        if kind == Search.STOPPING:
            self._schedule_search()
            return
        score = self._score
        if score is not None and self._search_fen.split()[1] == "b":
            score = -score
        if kind == Search.REVIEW:
            if self._review:
                self._set_analysis_score(len(self._analysis_scores), score)
                self._next_search.start(0)
            return
        if self._search_fen != self.board.to_fen():
            self._schedule_search()
            return

        # A normal engine reply already evaluates the position after the
        # previous move. Do not run a duplicate live search for that position.
        if self._live_pending and self._live_pending[0] == self._search_fen:
            self._set_analysis_score(self._live_pending[1], score)
            self._live_pending = None
        if kind == Search.LIVE:
            self._schedule_search()
            return

        coords = ChessBoard.parse_move(move)
        if not coords or not self.board.is_valid_move(*coords):
            self._on_engine_error("引擎未返回合法走法，已暂停自动走棋")
            return
        if kind == Search.HINT:
            self.board_widget.hint_move = coords
            self.board_widget.update()
            notation = self.board.move_to_chinese(move)
            self._hint = f"{notation}    {move[:2].upper()} → {move[2:].upper()}"
            self._update_status()
            return
        if self.board.make_move(move):
            self._after_move()

    def _cancel_search(self):
        self._next_search.stop()
        self._review.clear()
        self._live_pending = None
        if self._search and self._search != Search.STOPPING:
            # Consume the old bestmove before starting another position.
            self._search = Search.STOPPING
            self._set_engine_status("正在停止引擎…")
            self.engine.stop_thinking()

    def _resume_engine(self):
        if self._search or self._review or self.board_widget.edit_mode or self._is_game_over():
            return
        self._manual_stop = self._paused = self._browsing = False
        self._clear_hint()
        if self._engine_error or not self.engine.process:
            self._start_engine(self.settings["engine_path"])
        self._schedule_search()
        self._update_clock()

    def _stop_engine(self):
        self._manual_stop = self._paused = True
        self._realtime_analysis_enabled = False
        self._cancel_search()
        self._clear_hint()
        self._update_status()
        self._update_clock()

    def _start_analysis(self):
        if self._search or self._review or self.board_widget.edit_mode:
            return
        if not self.engine.is_ready or not self._all_moves():
            QMessageBox.information(self, "整局分析", "请连接引擎并载入有走法的棋谱")
            return
        temp = ChessBoard()
        temp.load_fen(self._initial_fen)
        positions = []
        for move in self._all_moves():
            if not temp.make_move(move):
                QMessageBox.warning(self, "分析失败", f"无法回放走法 {move}")
                return
            if temp.position_error():
                QMessageBox.warning(self, "分析失败", temp.position_error())
                return
            terminal_score = None
            if temp.is_checkmate() or temp.is_stalemate():
                terminal_score = -30000 if temp.current_side == Side.RED else 30000
            elif temp.is_draw():
                terminal_score = 0
            positions.append((temp.to_fen(), terminal_score))
        self._clear_hint()
        self._realtime_analysis_enabled = False
        self._live_pending = None
        self._review = positions
        self._analysis_scores = []
        self.analysis_chart.clear()
        self._update_clock()
        self._schedule_search()

    def closeEvent(self, event):
        self._next_search.stop()
        self.clock_widget.stop_timing()
        self.engine.stop()
        event.accept()
