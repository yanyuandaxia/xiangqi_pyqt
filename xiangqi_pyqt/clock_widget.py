from qtpy.QtWidgets import QLabel
from qtpy.QtCore import QObject, QTimer, Qt
from .chess_logic import Side
from .theme import is_dark


class ClockLabel(QLabel):
    """
    Component widget to display a single clock.
    """
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAlignment(Qt.AlignCenter)
        self.setFixedSize(140, 50)

    def refresh_theme(self, side: Side, active: bool):
        if side == Side.RED:
            colors = ("#432933", "#ffb2af", "#f47876") if is_dark() else ("#f8dede", "#c00", "#e00")
        else:
            colors = ("#1b2b40", "#edf5ff", "#91b5e1") if is_dark() else ("#dedede", "#000", "#333")
        background, ink, border = colors
        style = f"""
            QLabel {{
                background-color: {background};
                color: {ink};
                border: {4 if active else 2}px solid {border};
                border-radius: 5px;
                font-family: monospace;
                font-size: 24px;
                font-weight: bold;
                padding: 2px;
            }}
        """
        if self.styleSheet() != style:
            self.setStyleSheet(style)


class ClockManager(QObject):
    """
    Manages two separate clock widgets (top and bottom) and the timing logic.
    """
    def __init__(self, parent=None):
        super().__init__(parent)
        
        # Create the two display widgets
        self.top_label = ClockLabel()
        self.bottom_label = ClockLabel()
        
        # Hide initially
        self.top_label.hide()
        self.bottom_label.hide()
        
        self.red_time = 0  # Seconds
        self.black_time = 0 # Seconds
        self.active_side = None
        self.is_running = False
        self.flipped = False
        
        # Timer
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._update_time)
        self.timer.setInterval(1000) # 1 second
        
        self.reset()
        
    def show(self):
        self.top_label.show()
        self.bottom_label.show()
        
    def hide(self):
        self.top_label.hide()
        self.bottom_label.hide()
        
    def isVisible(self):
        return self.top_label.isVisible()

    def set_flipped(self, flipped: bool):
        """Set board orientation (flipped=True means Red is at top)"""
        self.flipped = flipped
        self._update_display()
        self.refresh_theme()

    def reset(self):
        """Reset clocks to 0"""
        self.red_time = 0
        self.black_time = 0
        self.active_side = None
        self.is_running = False
        self.timer.stop()
        self._update_display()
        self.refresh_theme()

    def start_timing(self, side: Side):
        """Start timing for the specified side"""
        self.active_side = side
        self.is_running = True
        if not self.timer.isActive():
            self.timer.start()
        self.refresh_theme()

    def stop_timing(self):
        """Stop temporary (e.g. game paused or over)"""
        self.is_running = False
        self.timer.stop()
        self.refresh_theme()

    def _update_time(self):
        if not self.is_running:
            return
            
        if self.active_side == Side.RED:
            self.red_time += 1
        elif self.active_side == Side.BLACK:
            self.black_time += 1
            
        self._update_display()

    def _labels_by_side(self):
        if self.flipped:
            return self.top_label, self.bottom_label
        return self.bottom_label, self.top_label

    def refresh_theme(self):
        """Apply side and active-state colors without changing the timers."""
        red, black = self._labels_by_side()
        red.refresh_theme(Side.RED, self.is_running and self.active_side == Side.RED)
        black.refresh_theme(Side.BLACK, self.is_running and self.active_side == Side.BLACK)

    def _update_display(self):
        red, black = self._labels_by_side()
        red.setText(self._format_time(self.red_time))
        black.setText(self._format_time(self.black_time))

    def _format_time(self, seconds):
        h = seconds // 3600
        m = (seconds % 3600) // 60
        s = seconds % 60
        if h > 0:
            return f"{h:02}:{m:02}:{s:02}"
        else:
            return f"{m:02}:{s:02}"
