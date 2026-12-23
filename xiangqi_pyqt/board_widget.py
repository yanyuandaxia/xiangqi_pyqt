#!/usr/bin/env python3
"""
Xiangqi Board Widget for PyQt5
Renders the board and handles piece interaction
"""

from __future__ import annotations

import math

from qtpy.QtWidgets import QWidget, QSizePolicy
from qtpy.QtCore import Qt, QRect, QPoint, QPointF, Signal as pyqtSignal
from qtpy.QtGui import QPainter, QColor, QFont, QPen, QBrush, QFontMetrics, QLinearGradient, QPolygonF

from .chess_logic import ChessBoard, Piece, Side
from .theme import is_dark


class BoardWidget(QWidget):
    """Widget for rendering the Xiangqi board"""
    
    # Signals
    move_made = pyqtSignal(str)  # Emitted when a move is made
    piece_placed = pyqtSignal(int, int, object)  # Emitted when piece is placed in edit mode (file, rank, piece)
    
    # Colors
    RED_PIECE_COLOR = QColor("#b32023")
    BLACK_PIECE_COLOR = QColor("#202838")

    def __init__(self, parent=None):
        super().__init__(parent)
        self.board = ChessBoard()
        
        # UI state
        self.selected_pos: tuple[int, int] | None = None
        self.legal_moves: list[tuple[int, int]] = []
        self.last_move: tuple[int, int, int, int] | None = None
        self.flipped = False  # View from black side
        self.hint_move: tuple[int, int, int, int] | None = None  # Hint from engine
        self.interaction_enabled = True  # Control user interaction
        
        # Edit mode
        self.edit_mode = False
        self.edit_piece: Piece | None = None  # Piece to place in edit mode
        
        # Layout
        self.cell_size = 60
        
        self.setMinimumSize(334, 360)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMouseTracking(True)
    
    def set_board(self, board: ChessBoard):
        """Set the chess board"""
        self.board = board
        self.last_move = self.hint_move = None
        self.selected_pos = None
        self.legal_moves = []
        self.update()
    
    def flip_board(self):
        """Flip the board view"""
        self.flipped = not self.flipped
        self.update()
    
    def _calculate_layout(self):
        """Calculate board layout based on widget size"""
        # The frame, outer pieces and coordinates scale together.
        self.cell_size = max(1, int(min(self.width() / 9.55, self.height() / 10.65)))

        # Center the board
        board_width = self.cell_size * 8
        board_height = self.cell_size * 9
        self.offset_x = (self.width() - board_width) // 2
        self.offset_y = (self.height() - board_height) // 2
    
    def _board_to_screen(self, file: int, rank: int) -> QPoint:
        """Convert board coordinates to screen coordinates"""
        if self.flipped:
            file = 8 - file
            rank = 9 - rank
        x = self.offset_x + file * self.cell_size
        y = self.offset_y + (9 - rank) * self.cell_size
        return QPoint(x, y)
    
    def _screen_to_board(self, x: int, y: int) -> tuple[int, int] | None:
        """Convert screen coordinates to board coordinates"""
        file = round((x - self.offset_x) / self.cell_size)
        rank = round(9 - (y - self.offset_y) / self.cell_size)
        
        if self.flipped:
            file = 8 - file
            rank = 9 - rank
        
        if 0 <= file < 9 and 0 <= rank < 10:
            return (file, rank)
        return None
    
    def paintEvent(self, event):
        """Paint the board"""
        self._calculate_layout()
        
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        
        self._draw_board(painter)
        self._draw_highlights(painter)
        self._draw_pieces(painter)
        if self.hint_move:
            self._draw_hint(painter)
        painter.end()
    
    def _draw_board(self, painter: QPainter):
        """Draw the board grid"""
        cell = self.cell_size
        padding = int(cell * .72)
        frame = QRect(self.offset_x - padding, self.offset_y - padding,
                      8 * cell + 2 * padding, 9 * cell + 2 * padding)
        wood = QLinearGradient(QPointF(frame.topLeft()), QPointF(frame.bottomRight()))
        dark = is_dark()
        wood.setColorAt(0, QColor("#493126" if dark else "#f4c88f"))
        wood.setColorAt(.50, QColor("#604132" if dark else "#ffe3b2"))
        wood.setColorAt(1, QColor("#39251f" if dark else "#edba7e"))
        painter.setBrush(QBrush(wood))
        painter.setPen(QPen(QColor("#ba875a" if dark else "#88522c"), 3))
        painter.drawRoundedRect(frame, 9, 9)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor("#966e4c" if dark else "#b47b42"), 1))
        painter.drawRoundedRect(frame.adjusted(5, 5, -5, -5), 5, 5)
        line = QColor("#d6ab76" if dark else "#744823")
        painter.setPen(QPen(line, 1.35))
        painter.drawRect(self.offset_x - 4, self.offset_y - 4, 8 * cell + 8, 9 * cell + 8)

        # Horizontal lines
        for rank in range(10):
            y = self.offset_y + (9 - rank) * self.cell_size
            x1 = self.offset_x
            x2 = self.offset_x + 8 * self.cell_size
            painter.drawLine(x1, y, x2, y)
        
        # Vertical lines (split at river)
        for file in range(9):
            x = self.offset_x + file * self.cell_size
            # Top half (black side)
            y1 = self.offset_y
            y2 = self.offset_y + 4 * self.cell_size
            painter.drawLine(x, y1, x, y2)
            # Bottom half (red side)
            y1 = self.offset_y + 5 * self.cell_size
            y2 = self.offset_y + 9 * self.cell_size
            painter.drawLine(x, y1, x, y2)
        
        # Border left and right at river
        x_left = self.offset_x
        x_right = self.offset_x + 8 * self.cell_size
        y_river_top = self.offset_y + 4 * self.cell_size
        y_river_bottom = self.offset_y + 5 * self.cell_size
        painter.drawLine(x_left, y_river_top, x_left, y_river_bottom)
        painter.drawLine(x_right, y_river_top, x_right, y_river_bottom)
        
        # Palace diagonals
        self._draw_palace_diagonals(painter, 3, 0, 5, 2)  # Red palace
        self._draw_palace_diagonals(painter, 3, 7, 5, 9)  # Black palace
        
        # Traditional pawn and cannon intersection marks.
        gap, arm = max(2, cell // 18), max(3, cell // 9)
        for rank in (2, 3, 6, 7):
            for file in ((1, 7) if rank in (2, 7) else (0, 2, 4, 6, 8)):
                p = self._board_to_screen(file, rank)
                for dx in (-1, 1):
                    if not self.offset_x <= p.x() + dx * arm <= self.offset_x + 8 * cell:
                        continue
                    for dy in (-1, 1):
                        corner = p + QPoint(dx * gap, dy * gap)
                        painter.drawLine(corner, corner + QPoint(dx * arm, 0))
                        painter.drawLine(corner, corner + QPoint(0, dy * arm))

        font = QFont("KaiTi")
        font.setPixelSize(int(cell * .44))
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor("#f1cd9a") if dark else line)
        
        river_y = self.offset_y + 4.5 * self.cell_size
        
        if self.flipped:
            text1, text2 = "汉  界", "楚  河"
        else:
            text1, text2 = "楚  河", "汉  界"
        
        fm = QFontMetrics(font)
        
        text1_rect = QRect(
            self.offset_x + int(self.cell_size * 0.5),
            int(river_y - fm.height() // 2),
            int(self.cell_size * 3),
            fm.height()
        )
        painter.drawText(text1_rect, Qt.AlignCenter, text1)
        
        text2_rect = QRect(
            self.offset_x + int(self.cell_size * 4.5),
            int(river_y - fm.height() // 2),
            int(self.cell_size * 3),
            fm.height()
        )
        painter.drawText(text2_rect, Qt.AlignCenter, text2)
    
    def _draw_palace_diagonals(self, painter: QPainter, f1: int, r1: int, f2: int, r2: int):
        """Draw palace diagonal lines"""
        p1 = self._board_to_screen(f1, r1)
        p2 = self._board_to_screen(f2, r2)
        painter.drawLine(p1, p2)
        
        p1 = self._board_to_screen(f2, r1)
        p2 = self._board_to_screen(f1, r2)
        painter.drawLine(p1, p2)
    
    def _draw_highlights(self, painter: QPainter):
        """Draw selection and legal move highlights"""
        dark = is_dark()
        selected = QColor("#53e5b5" if dark else "#00865c")
        previous = QColor("#ffb444" if dark else "#ed8b12")
        radius = int(self.cell_size * 0.45)
        
        painter.setBrush(Qt.NoBrush)
        if self.last_move:
            ff, fr, tf, tr = self.last_move
            painter.setPen(QPen(previous, max(3, self.cell_size // 14)))
            painter.drawEllipse(self._board_to_screen(ff, fr), radius // 2, radius // 2)
            painter.drawEllipse(self._board_to_screen(tf, tr), radius, radius)
        if self.selected_pos:
            painter.setPen(QPen(selected, max(3, self.cell_size // 14)))
            painter.drawEllipse(self._board_to_screen(*self.selected_pos), radius, radius)
        for f, r in self.legal_moves:
            pos = self._board_to_screen(f, r)
            if self.board.get_piece(f, r):
                painter.setBrush(Qt.NoBrush)
                painter.setPen(QPen(selected, max(3, self.cell_size // 16)))
                painter.drawEllipse(pos, radius, radius)
            else:
                painter.setBrush(selected)
                painter.setPen(QPen(QColor("#17392e" if dark else "#ffffff"), 1.5))
                painter.drawEllipse(pos, self.cell_size // 7, self.cell_size // 7)

    def _draw_hint(self, painter):
        """Draw above the pieces. Leave the glyphs clear, even for adjacent captures."""
        ff, fr, tf, tr = self.hint_move
        source = self._board_to_screen(ff, fr)
        target = self._board_to_screen(tf, tr)
        cell = self.cell_size
        delta = target - source
        length = math.hypot(delta.x(), delta.y())
        if not length:
            return
        dark = is_dark()
        hint = QColor("#65caff" if dark else "#075ed2")
        outline = QColor("#072d50" if dark else "#ffffff")
        capture = self.board.get_piece(tf, tr) is not None
        painter.save()
        for pos, radius in ((source, .46), (target, .46 if capture else .32)):
            r = int(cell * radius)
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(outline, cell * .115))
            painter.drawEllipse(pos, r, r)
            painter.setPen(QPen(hint, cell * .073))
            painter.drawEllipse(pos, r, r)

        painter.translate(source)
        painter.rotate(math.degrees(math.atan2(delta.y(), delta.x())))
        painter.scale(cell, cell)
        tip = length / cell - (.34 if capture else .03)
        head = tip - min(.32, (tip - .33) * .72)
        arrow = QPolygonF([QPointF(.36, -.059), QPointF(head, -.059),
                           QPointF(head, -.18), QPointF(tip, 0), QPointF(head, .18),
                           QPointF(head, .059), QPointF(.36, .059)])
        painter.setPen(QPen(outline, .034, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        painter.setBrush(hint)
        painter.drawPolygon(arrow)
        painter.restore()

    def _draw_pieces(self, painter: QPainter):
        """Draw all pieces on the board"""
        dark = is_dark()
        for rank in range(10):
            for file in range(9):
                piece = self.board.get_piece(file, rank)
                if piece:
                    self._draw_piece(painter, file, rank, piece, dark)
    
    def _draw_piece(self, painter: QPainter, file: int, rank: int, piece: Piece, dark: bool):
        """Draw a single piece"""
        pos = self._board_to_screen(file, rank)
        radius = int(self.cell_size * 0.42)
        
        # Slightly raised ivory pieces with a contrasting engraved rim.
        ink = self.RED_PIECE_COLOR if piece.side == Side.RED else self.BLACK_PIECE_COLOR
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#241712" if dark else "#ae7745"))
        painter.drawEllipse(pos + QPoint(0, max(2, radius // 9)), radius, radius)
        face = QLinearGradient(pos.x(), pos.y() - radius, pos.x(), pos.y() + radius)
        face.setColorAt(0, QColor("#f1e5c9" if dark else "#fffdf2"))
        face.setColorAt(1, QColor("#e0c59d" if dark else "#ffedc5"))
        painter.setBrush(QBrush(face))
        painter.setPen(QPen(ink, max(1.4, self.cell_size * .033)))
        painter.drawEllipse(pos, radius, radius)
        inner_radius = int(radius * .86)
        painter.setPen(QPen(ink, 1))
        painter.drawEllipse(pos, inner_radius, inner_radius)
        text = piece.to_chinese()
        font = QFont("KaiTi")
        font.setPixelSize(int(self.cell_size * .53))
        font.setBold(True)
        painter.setFont(font)
        
        painter.setPen(ink)
        text_rect = QRect(
            pos.x() - radius,
            pos.y() - radius,
            radius * 2,
            radius * 2
        )
        painter.drawText(text_rect, Qt.AlignCenter, text)
    
    def mousePressEvent(self, event):
        """Handle mouse click"""
        # Block interaction if disabled (unless in edit mode)
        if not self.interaction_enabled and not self.edit_mode:
            return
            
        pos = self._screen_to_board(event.pos().x(), event.pos().y())
        if pos is None:
            if not self.edit_mode:
                self.selected_pos = None
                self.legal_moves = []
                self.update()
            return
        
        file, rank = pos
        
        # Edit mode handling
        if self.edit_mode:
            if event.button() == Qt.LeftButton and self.edit_piece is not None:
                # Place piece
                self.board.set_piece(file, rank, self.edit_piece)
                self.piece_placed.emit(file, rank, self.edit_piece)
                self.update()
            elif event.button() == Qt.RightButton:
                # Remove piece
                self.board.set_piece(file, rank, None)
                self.piece_placed.emit(file, rank, None)
                self.update()
            return
        
        # Normal game mode
        if event.button() != Qt.LeftButton:
            return
        
        # If we have a selection and click on a legal move, make the move
        if self.selected_pos and pos in self.legal_moves:
            from_file, from_rank = self.selected_pos
            move = ChessBoard.format_move(from_file, from_rank, file, rank)
            
            if self.board.make_move(move):
                self.last_move = (from_file, from_rank, file, rank)
                self.move_made.emit(move)
            
            self.selected_pos = None
            self.legal_moves = []
            self.update()
            return
        
        # Otherwise, try to select a piece
        piece = self.board.get_piece(file, rank)
        if piece and piece.side == self.board.current_side:
            self.selected_pos = pos
            self.legal_moves = self.board.get_legal_moves(file, rank)
        else:
            self.selected_pos = None
            self.legal_moves = []
        
        self.update()
    
    def clear_selection(self):
        """Clear current selection"""
        self.selected_pos = None
        self.legal_moves = []
        self.update()
    
    def set_last_move(self, move: str):
        """Set the last move for highlighting"""
        coords = ChessBoard.parse_move(move)
        if coords:
            self.last_move = coords
            self.update()
