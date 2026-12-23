#!/usr/bin/env python3
"""
Move History Widget for Xiangqi
Displays and allows navigation through move history
"""

from __future__ import annotations

from qtpy.QtWidgets import (
    QWidget, QVBoxLayout, QStackedLayout, QListWidget, QListWidgetItem, QLabel,
    QStyledItemDelegate, QStyleOptionViewItem, QStyle,
)
from qtpy.QtCore import Qt, QRectF, Signal as pyqtSignal
from qtpy.QtGui import QColor, QPalette

from .theme import colors


class _MoveDelegate(QStyledItemDelegate):
    """Lay out notation by column, independently of glyph widths and bold text."""

    columns_role = Qt.UserRole + 1

    def sizeHint(self, option, index):
        size = super().sizeHint(option, index)
        # Use the viewport width even when a scrollbar is present.
        size.setWidth(1)
        return size

    @staticmethod
    def cells(rect, number, side, move):
        # Reserve space for three digits, a period and two gaps. One move
        # occupies four equal cells, including Arabic numerals on black rows.
        width = max(1, min(20, (rect.width() - 52) // 5))
        left = rect.x() + (rect.width() - 45 - 5 * width) // 2
        digits = str(number).rjust(3)
        step = 30 / len(digits)
        for i, char in enumerate(digits):
            yield QRectF(left + i * step, rect.y(), step, rect.height()), char
        yield QRectF(left + 30, rect.y(), 5, rect.height()), "."
        yield QRectF(left + 40, rect.y(), width, rect.height()), side
        for i, char in enumerate(move):
            yield QRectF(left + 45 + (i + 1) * width, rect.y(), width, rect.height()), char

    def paint(self, painter, option, index):
        columns = index.data(self.columns_role)
        if not columns:  # Game results use the normal centered list style.
            return super().paint(painter, option, index)

        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        opt.text = ""
        painter.save()
        opt.widget.style().drawControl(QStyle.CE_ItemViewItem, opt, painter, opt.widget)
        painter.setFont(opt.font)
        painter.setPen(opt.palette.color(QPalette.Text))
        for cell, char in self.cells(opt.rect, *columns):
            painter.drawText(cell, Qt.AlignCenter, char)
        painter.restore()


class MoveHistoryWidget(QWidget):
    """Widget for displaying move history"""
    
    move_selected = pyqtSignal(int)  # Emitted when a move is clicked
    _red_role = Qt.UserRole + 2
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.current_index = -1
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self.setMinimumWidth(150)

        self.title_label = QLabel("对局记录")
        self.title_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.title_label)

        self.pages = QStackedLayout()
        layout.addLayout(self.pages, 1)
        self.empty_label = QLabel("暂无走子记录")
        self.empty_label.setAlignment(Qt.AlignCenter)
        self.pages.addWidget(self.empty_label)

        self.move_list = QListWidget()
        self.move_list.setItemDelegate(_MoveDelegate(self.move_list))
        # The actual board position is the sole source of selection.
        self.move_list.setSelectionMode(QListWidget.NoSelection)
        self.move_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.move_list.viewport().setCursor(Qt.PointingHandCursor)
        self.move_list.itemClicked.connect(self._on_item_clicked)
        self.pages.addWidget(self.move_list)
        self.refresh_theme()

    def refresh_theme(self):
        c = colors()
        self.title_label.setStyleSheet(f"font-size: 14px; font-weight: bold; color: {c['text']};")
        self.empty_label.setStyleSheet(f"""
            color: {c['muted']}; background: {c['surface']}; font-size: 13px;
            border: 1px solid {c['border']}; border-radius: 5px;
        """)
        self.move_list.setStyleSheet(f"""
            QListWidget {{
                font-family: "Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", sans-serif;
                font-size: 14px;
                background: {c['surface']};
                border: 1px solid {c['border']};
                border-radius: 5px;
                outline: none;
            }}
            QListWidget::item {{ padding: 5px 4px; }}
            QListWidget::item:hover {{ background: {c['hover']}; }}
        """)
        for index in range(self.move_list.count()):
            self._color_item(self.move_list.item(index))

    def _color_item(self, item):
        c = colors()
        item.setForeground(QColor(c["red"] if item.data(self._red_role) else c["text"]))
        index = item.data(Qt.UserRole)
        if index is None:
            item.setBackground(QColor(c["subtle"]))
        elif index == self.current_index:
            item.setBackground(QColor(c["selection"]))

    def clear(self):
        """Clear the move history"""
        self.move_list.clear()
        self.current_index = -1
        self.pages.setCurrentIndex(0)

    def add_move(self, move_number: int, move: str, is_red: bool):
        """Add a move to the history"""
        side = "红" if is_red else "黑"
        item = QListWidgetItem(f"{move_number}. {side}  {move}")
        item.setData(self._red_role, is_red)
        item.setData(Qt.UserRole, self.move_list.count())
        item.setData(_MoveDelegate.columns_role, (move_number, side, move))
        self._color_item(item)
        item.setToolTip(f"跳转至第 {move_number} 回合 · {side}方{move}")
        self.move_list.addItem(item)
        self.pages.setCurrentWidget(self.move_list)

    def set_moves(self, moves: list[str]):
        """Set all moves at once"""
        self.clear()
        for i, move in enumerate(moves):
            move_number = i // 2 + 1
            is_red = i % 2 == 0
            self.add_move(move_number, move, is_red)
    
    def _on_item_clicked(self, item: QListWidgetItem):
        """Navigate without changing the highlight if navigation is blocked."""
        move_index = item.data(Qt.UserRole)
        if move_index is not None and move_index != self.current_index:
            self.move_selected.emit(move_index)

    def highlight_move(self, index: int):
        """Highlight the current move, or clear the highlight at the start."""
        previous = self.move_list.item(self.current_index)
        if previous is not None:
            previous.setData(Qt.BackgroundRole, None)
            previous.setData(Qt.FontRole, None)

        item = self.move_list.item(index)
        if item is None or item.data(Qt.UserRole) is None:
            self.current_index = -1
            self.move_list.scrollToTop()
            return

        self.current_index = index
        self._color_item(item)
        font = self.move_list.font()
        font.setBold(True)
        item.setFont(font)
        self.move_list.scrollToItem(item)

    def set_result(self, result: str, winner: str = ""):
        """Display one non-navigable result at the end of the record."""
        item = self.move_list.item(self.move_list.count() - 1)
        if item is None or item.data(Qt.UserRole) is not None:
            item = QListWidgetItem()
            item.setFlags(Qt.ItemIsEnabled)
            item.setTextAlignment(Qt.AlignCenter)
            self.move_list.addItem(item)
        item.setText(result)
        item.setToolTip(result)
        item.setData(self._red_role, winner == "red")
        self._color_item(item)
        self.pages.setCurrentWidget(self.move_list)
        self.move_list.scrollToBottom()
