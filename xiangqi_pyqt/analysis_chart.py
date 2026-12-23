#!/usr/bin/env python3
"""
Analysis Chart Widget for Xiangqi GUI
Displays a vertical line chart showing the evaluation score for each move
"""

from __future__ import annotations

from qtpy.QtWidgets import QWidget, QVBoxLayout, QLabel, QSizePolicy
from qtpy.QtCore import Qt, QPointF, QRectF, Signal as pyqtSignal
from qtpy.QtGui import QPainter, QColor, QPen, QPainterPath

from .theme import colors


class AnalysisChart(QWidget):
    """A vertical chart showing evaluation scores for each move in the game"""
    
    # Signal emitted when a point is clicked, with move index
    point_clicked = pyqtSignal(int)
    
    # The score is None when a position has not been analyzed yet.
    score_updated = pyqtSignal(int, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._scores = []
        self._highlighted_index = -1
        self.setMinimumWidth(150)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self.title_label = QLabel("局势分析")
        self.title_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.title_label)

        self.chart_canvas = _AnalysisChartCanvas(self)
        self.chart_canvas.point_clicked.connect(self.point_clicked)
        self.chart_canvas.hovered.connect(self._show_score)
        layout.addWidget(self.chart_canvas, stretch=1)
        self.refresh_theme()

    def refresh_theme(self):
        self.title_label.setStyleSheet(f"font-size: 14px; font-weight: bold; color: {colors()['text']};")
        self.chart_canvas.update()

    def set_scores(self, scores: list):
        """Store a snapshot indexed by ply. Positive values favor red."""
        if not scores or len(scores) <= self._highlighted_index:
            self._highlighted_index = -1
        self._scores = list(scores)
        self.chart_canvas.set_scores(self._scores)
        self.highlight_move(self._highlighted_index)

    def add_score(self, score_cp: int):
        """Add a single score to the analysis"""
        self.set_scores(self._scores + [score_cp])

    def clear(self):
        """Clear all scores and selection."""
        self.set_scores([])

    def highlight_move(self, index: int):
        """Show the current position and discard any previous hover."""
        self._highlighted_index = index
        self.chart_canvas.set_highlighted_index(index)
        self._show_score(index)

    def _show_score(self, index: int):
        if index < 0:
            index = self._highlighted_index
        score = self._scores[index] if 0 <= index < len(self._scores) else None
        self.score_updated.emit(index, score)


class _AnalysisChartCanvas(QWidget):
    """Internal canvas widget for drawing the analysis chart"""

    hovered = pyqtSignal(int)
    point_clicked = pyqtSignal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._scores = []
        self._highlighted_index = -1
        self._hovered_index = -1
        self._max_score = 1000
        # Reserve room for the legend and the full selected-point outline.
        self._margin_top = 34
        self._margin_bottom = 12
        self._margin_left = 12
        self._margin_right = 12
        self.setMinimumHeight(100)
        self.setMouseTracking(True)

    def set_scores(self, scores: list):
        self._scores = scores
        self.update()

    def set_highlighted_index(self, index: int):
        self._highlighted_index = index
        self._hovered_index = -1
        self.unsetCursor()
        self.update()

    def _get_point_position(self, index: int, score: int) -> tuple:
        """Calculate the pixel position for a score point"""
        w = self.width() - self._margin_left - self._margin_right
        h = self.height() - self._margin_top - self._margin_bottom
        
        if len(self._scores) <= 1:
            y = self._margin_top + h / 2
        else:
            # Y position based on move index (top to bottom)
            y = self._margin_top + (index / (len(self._scores) - 1)) * h
        
        # X position based on score (center is 0, left is negative, right is positive)
        # Clamp score to max range
        clamped_score = max(-self._max_score, min(self._max_score, score))
        x_ratio = (clamped_score + self._max_score) / (2 * self._max_score)
        x = self._margin_left + x_ratio * w
        
        return (x, y)
    
    def _get_index_at_position(self, y: int, x=None) -> int:
        """Choose the nearest visible point, including densely packed moves."""
        nearest, distance = -1, 10 ** 2
        for index, score in enumerate(self._scores):
            if score is None:
                continue
            px, py = self._get_point_position(index, score)
            d = (py - y) ** 2 + ((px - x) ** 2 if x is not None else 0)
            if d <= distance:
                nearest, distance = index, d
        return nearest

    def _set_hover(self, index: int):
        if index != self._hovered_index:
            self._hovered_index = index
            self.setCursor(Qt.PointingHandCursor if index >= 0 else Qt.ArrowCursor)
            self.update()
            self.hovered.emit(index)

    def mouseMoveEvent(self, event):
        self._set_hover(self._get_index_at_position(event.y(), event.x()))

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            index = self._get_index_at_position(event.y(), event.x())
            if index >= 0:
                self.point_clicked.emit(index)

    def leaveEvent(self, event):
        self._set_hover(-1)

    def paintEvent(self, event):
        """Draw separated runs of scores, leaving gaps for missing analysis."""
        c = colors()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QColor(c["border"]))
        painter.setBrush(QColor(c["surface"]))
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 5, 5)

        font = self.font()
        font.setPixelSize(13)
        painter.setFont(font)
        if not any(score is not None for score in self._scores):
            painter.setPen(QColor(c["muted"]))
            painter.drawText(self.rect(), Qt.AlignCenter, "暂无分析结果")
            painter.end()
            return

        left = self._margin_left
        right = self.width() - self._margin_right
        bottom = self.height() - self._margin_bottom
        painter.setPen(QColor(c["text"]))
        painter.drawText(left, 5, right - left, 20, Qt.AlignLeft | Qt.AlignVCenter, "黑优")
        painter.setPen(QColor(c["red"]))
        painter.drawText(left, 5, right - left, 20, Qt.AlignRight | Qt.AlignVCenter, "红优")
        painter.setPen(QPen(QColor(c["border"]), 1, Qt.DashLine))
        center = (left + right) // 2
        painter.drawLine(center, self._margin_top, center, bottom)

        path = QPainterPath()
        points = {}
        for index, score in enumerate(self._scores):
            if score is None:
                continue
            point = QPointF(*self._get_point_position(index, score))
            points[index] = point
            if index - 1 in points:
                path.lineTo(point)
            else:
                path.moveTo(point)

        current = points.get(self._highlighted_index)
        if current is not None:
            painter.fillRect(1, round(current.y()) - 8, self.width() - 2, 16, QColor(c["selection"]))
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(c["graph"]), 2))
        painter.drawPath(path)

        radius = max(2, min(4, (bottom - self._margin_top) // (2 * len(self._scores))))
        painter.setPen(Qt.NoPen)
        for index, point in points.items():
            score = self._scores[index]
            color = c["red"] if score > 100 else c["text"] if score < -100 else c["dot"]
            painter.setBrush(QColor(color))
            painter.drawEllipse(point, radius, radius)

        # Keep both indicators visible even when adjoining points overlap.
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(c["accent"]), 2))
        if current is not None:
            painter.drawEllipse(current, 7, 7)
        hovered = points.get(self._hovered_index)
        if hovered is not None and self._hovered_index != self._highlighted_index:
            painter.drawEllipse(hovered, 5, 5)
        painter.end()
