#!/usr/bin/env python3
"""
UCI Engine Interface for Xiangqi (Xiangqi)
Handles communication with UCI-compatible engines like Pikafish
"""

from __future__ import annotations

from typing import Optional, Callable
from dataclasses import dataclass

from qtpy.QtCore import QObject, QProcess, QTimer, Signal as pyqtSignal
from .resource_path import get_engine_working_directory


@dataclass
class EngineInfo:
    """Engine search information"""
    depth: int = 0
    score: int = 0
    pv: str = ""
    nodes: int = 0
    nps: int = 0
    time: int = 0
    # WDL (Win/Draw/Loss) in per mille (0-1000 each)
    wdl: tuple = (0, 1000, 0)  # Default to draw (0% win, 100% draw, 0% loss)
    wdl_valid: bool = False  # True if WDL was actually parsed from engine output
    score_valid: bool = False


class UCIEngine(QObject):
    """Serialize UCI commands and events on the Qt event loop."""

    READY_TIMEOUT_MS = 15000
    STOP_TIMEOUT_MS = 3000

    bestmove_signal = pyqtSignal(str)
    info_signal = pyqtSignal(object)
    ready_signal = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.process: Optional[QProcess] = None
        self.engine_path: str = ""
        self.is_ready = False
        self.is_thinking = False
        self._awaiting_uciok = False
        self._stopping = False
        self._new_game_pending = False
        self._watchdog = QTimer(self)
        self._watchdog.setSingleShot(True)
        self._watchdog.timeout.connect(self._on_timeout)

        self.on_bestmove: Optional[Callable[[str], None]] = None
        self.on_info: Optional[Callable[[EngineInfo], None]] = None
        self.on_ready: Optional[Callable[[], None]] = None
        self.on_error: Optional[Callable[[str], None]] = None

        self._candidate_moves: list[str] = []
        self._current_depth = 0

        self.bestmove_signal.connect(self._dispatch_bestmove)
        self.info_signal.connect(self._dispatch_info)
        self.ready_signal.connect(self._dispatch_ready)

    def _dispatch_bestmove(self, move: str):
        if self.on_bestmove:
            self.on_bestmove(move)

    def _dispatch_info(self, info: EngineInfo):
        if self.on_info:
            self.on_info(info)

    def _dispatch_ready(self):
        if self.on_ready:
            self.on_ready()

    def start(self, engine_path: str) -> bool:
        self.stop()
        self.engine_path = engine_path
        if not engine_path:
            return False

        process = QProcess(self)
        process.setWorkingDirectory(get_engine_working_directory(engine_path))
        process.setStandardErrorFile(QProcess.nullDevice())
        process.start(engine_path, [])
        if process.state() == QProcess.NotRunning:
            process.deleteLater()
            return False

        self.process = process
        process.readyReadStandardOutput.connect(self._read_output)
        process.errorOccurred.connect(self._on_process_error)
        process.finished.connect(self._on_process_finished)
        self._awaiting_uciok = True
        self._watchdog.start(self.READY_TIMEOUT_MS)
        return self._send_command("uci")

    def stop(self):
        # Detach first: waiting for exit can itself emit output/error/finished.
        process, self.process = self.process, None
        self._watchdog.stop()
        self.is_ready = self.is_thinking = False
        self._awaiting_uciok = self._stopping = self._new_game_pending = False
        self._candidate_moves.clear()
        if process is not None:
            if process.state() != QProcess.NotRunning:
                process.write(b"quit\n")
                if not process.waitForFinished(250):
                    process.kill()
                    process.waitForFinished(500)
            process.deleteLater()

    def _fail(self, message: str):
        self.stop()
        if self.on_error:
            self.on_error(message)

    def _on_timeout(self):
        if self._stopping:
            self._fail("引擎停止超时，请重新启动引擎")
        elif self.process is not None and not self.is_ready:
            self._fail("引擎初始化超时，请检查引擎与权重文件")

    def _on_process_error(self, error):
        if self.sender() is self.process:
            self._fail(f"引擎运行错误：{self.process.errorString()}")

    def _on_process_finished(self, code: int):
        if self.sender() is self.process:
            self._fail(f"引擎意外退出，退出码 {code}")

    def _send_command(self, command: str) -> bool:
        process = self.process
        if process is None:
            return False
        data = (command + "\n").encode("utf-8")
        written = process.write(data)
        if self.process is not process:  # A synchronous error already detached it.
            return False
        if written != len(data):
            self._fail("无法向引擎发送指令")
            return False
        return True

    def _read_output(self):
        process = self.sender()
        # Snapshot the batch before callbacks can issue another go. Any late
        # search lines already buffered after bestmove belong to the old go.
        lines = []
        while process is self.process and process.canReadLine():
            lines.append(bytes(process.readLine()).decode("utf-8", errors="replace"))
        complete = False
        for line in lines:
            if process is not self.process:
                break
            tokens = line.split(maxsplit=1)
            if not tokens or (complete and tokens[0] in ("info", "bestmove")):
                continue
            if tokens[0] == "bestmove":
                complete = True
            self._parse_output(line)

    def _parse_output(self, line: str):
        tokens = line.split()
        if not tokens:
            return

        if tokens[0] == "uciok" and self._awaiting_uciok:
            self._awaiting_uciok = False
            if self._send_command("setoption name UCI_ShowWDL value true"):
                self._prepare_game()
        elif tokens[0] == "readyok" and not self._awaiting_uciok and not self.is_ready:
            self._watchdog.stop()
            self.is_ready = True
            self.ready_signal.emit()
        elif tokens[0] == "bestmove" and self.is_thinking:
            self._watchdog.stop()
            self.is_thinking = self._stopping = False
            if self._new_game_pending and not self._prepare_game():
                return
            # The controller needs this completion even after cancellation.
            self.bestmove_signal.emit(tokens[1] if len(tokens) >= 2 else "(none)")
        elif tokens[0] == "info" and self.is_thinking and not self._stopping:
            if len(tokens) == 1 or tokens[1] == "string":
                return
            info = self._parse_info(tokens[1:])
            if info.pv and info.depth > 0:
                first_move = info.pv.split()[0]
                if info.depth > self._current_depth:
                    self._current_depth = info.depth
                    self._candidate_moves = [first_move]
                elif info.depth == self._current_depth and first_move not in self._candidate_moves:
                    self._candidate_moves.append(first_move)
            self.info_signal.emit(info)

    def _parse_info(self, tokens: list) -> EngineInfo:
        """Parse info line from engine"""
        info = EngineInfo()
        i = 0
        while i < len(tokens):
            if tokens[i] == "depth" and i + 1 < len(tokens):
                try:
                    info.depth = int(tokens[i + 1])
                except ValueError:
                    pass
                i += 2
            elif tokens[i] == "score" and i + 2 < len(tokens):
                if tokens[i + 1] == "cp":
                    try:
                        info.score = max(-29999, min(29999, int(tokens[i + 2])))
                        info.score_valid = True
                    except ValueError:
                        pass
                elif tokens[i + 1] == "mate":
                    try:
                        mate_in = int(tokens[i + 2])
                        info.score = 30000 if mate_in > 0 else -30000
                        info.score_valid = True
                    except ValueError:
                        pass
                i += 3
            elif tokens[i] == "wdl" and i + 3 < len(tokens):
                # Parse WDL (Win/Draw/Loss) in per mille
                try:
                    win = int(tokens[i + 1])
                    draw = int(tokens[i + 2])
                    loss = int(tokens[i + 3])
                    if min(win, draw, loss) >= 0 and win + draw + loss == 1000:
                        info.wdl = (win, draw, loss)
                        info.wdl_valid = True
                except ValueError:
                    pass
                i += 4
            elif tokens[i] == "nodes" and i + 1 < len(tokens):
                try:
                    info.nodes = int(tokens[i + 1])
                except ValueError:
                    pass
                i += 2
            elif tokens[i] == "nps" and i + 1 < len(tokens):
                try:
                    info.nps = int(tokens[i + 1])
                except ValueError:
                    pass
                i += 2
            elif tokens[i] == "time" and i + 1 < len(tokens):
                try:
                    info.time = int(tokens[i + 1])
                except ValueError:
                    pass
                i += 2
            elif tokens[i] == "pv":
                info.pv = " ".join(tokens[i + 1:])
                break
            else:
                i += 1
        return info

    def _prepare_game(self) -> bool:
        self.is_ready = False
        self._new_game_pending = False
        self._watchdog.start(self.READY_TIMEOUT_MS)
        return self._send_command("ucinewgame") and self._send_command("isready")

    def new_game(self) -> bool:
        """Start a new game, waiting for the previous search to drain first."""
        if not self.is_ready:
            return False
        if self.is_thinking:
            self._new_game_pending = True
            return self.stop_thinking()
        return self._prepare_game()

    def set_position(self, fen: str = "", moves: list[str] = None) -> bool:
        if not self.is_ready or self.is_thinking:
            return False
        cmd = f"position fen {fen}" if fen else "position startpos"
        if moves:
            cmd += " moves " + " ".join(moves)
        return self._send_command(cmd)

    def go(self, depth: int = None, movetime: int = None,
           infinite: bool = False, searchmoves: list = None) -> bool:
        """Start exactly one search. Its bestmove releases the engine."""
        if not self.is_ready or self.is_thinking:
            return False

        cmd = "go"
        if infinite:
            cmd += " infinite"
        else:
            if depth:
                cmd += f" depth {depth}"
            if movetime:
                cmd += f" movetime {movetime}"
            if not depth and not movetime:
                cmd += " movetime 2000"
        if searchmoves:
            # Some engines treat all remaining tokens as move names.
            cmd += " searchmoves " + " ".join(searchmoves)

        self._candidate_moves.clear()
        self._current_depth = 0
        self.is_thinking = True
        return self._send_command(cmd)

    def stop_thinking(self) -> bool:
        """Ignore further info, but remain busy until bestmove arrives."""
        if not self.is_thinking:
            return False
        if self._stopping:
            return True
        self._stopping = True
        self._watchdog.start(self.STOP_TIMEOUT_MS)
        return self._send_command("stop")

    def set_option(self, name: str, value: str) -> bool:
        if not self.is_ready or self.is_thinking:
            return False
        return self._send_command(f"setoption name {name} value {value}")

    def get_candidate_moves(self) -> list[str]:
        """Get the list of candidate moves from the last search
        
        Returns a list of candidate moves collected during the search,
        ordered by when they were first seen at the maximum depth.
        """
        return self._candidate_moves.copy()
