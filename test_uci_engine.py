"""UCI lifecycle tests using Qt signals, with no external engine required."""

import os
import unittest
from collections import deque
from unittest.mock import patch

from qtpy.QtCore import QProcess
from qtpy.QtWidgets import QApplication

from xiangqi_pyqt.uci_engine import UCIEngine


class ScriptedProcess(QProcess):
    """Drive the same signal handlers as a running QProcess."""

    def start(self, path, args):
        self.commands = []
        self.lines = deque()

    def state(self):
        return self.Running

    def write(self, payload):
        self.commands.append(payload.decode().strip())
        return len(payload)

    def feed(self, *lines):
        self.lines.extend(line.encode() + b"\n" for line in lines)
        self.readyReadStandardOutput.emit()

    def canReadLine(self):
        return bool(self.lines)

    def readLine(self):
        return self.lines.popleft()

    def waitForFinished(self, timeout):
        return True


class UCIEngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        processes = patch("xiangqi_pyqt.uci_engine.QProcess", ScriptedProcess)
        processes.start()
        self.addCleanup(processes.stop)
        self.engine = UCIEngine()
        self.addCleanup(self.engine.stop)
        self.ready = []
        self.results = []
        self.infos = []
        self.errors = []
        self.engine.on_ready = lambda: self.ready.append(self.engine.is_ready)
        self.engine.on_info = self.infos.append
        self.engine.on_bestmove = lambda move: self.results.append(
            (move, self.engine.is_thinking, self.engine.is_ready)
        )
        self.engine.on_error = self.errors.append
        self.assertTrue(self.engine.start("test-engine"))
        self.process = self.engine.process

    def test_handshake_is_ordered_and_ready_is_delivered_once(self):
        self.process.feed("readyok")
        self.assertFalse(self.engine.go(depth=1))
        self.process.feed("uciok", "uciok", "readyok", "readyok")
        self.assertEqual(self.ready, [True])
        self.assertEqual(self.process.commands, [
            "uci", "setoption name UCI_ShowWDL value true", "ucinewgame", "isready",
        ])
        self.assertTrue(self.engine.new_game())
        self.assertFalse(self.engine.set_position())
        self.process.feed("readyok")
        self.assertEqual(self.ready, [True, True])

    def test_cancellation_drains_one_search_before_new_game(self):
        self.process.feed("uciok", "readyok")
        self.assertTrue(self.engine.set_position(moves=["b2e2"]))
        self.assertTrue(self.engine.go(depth=8, movetime=500, searchmoves=["b7e7"]))
        self.assertTrue(self.engine.stop_thinking())
        self.assertTrue(self.engine.new_game())
        self.assertTrue(self.engine.is_thinking)
        self.assertFalse(self.engine.go(depth=1))
        self.assertFalse(self.engine.set_position())
        self.assertFalse(self.engine.set_option("Threads", 2))
        self.assertEqual(self.process.commands[-3:], [
            "position startpos moves b2e2", "go depth 8 movetime 500 searchmoves b7e7", "stop",
        ])
        self.process.feed("info depth 8 score cp 23", "bestmove b7e7", "bestmove b7e7")
        self.assertEqual(self.infos, [])
        self.assertEqual(self.results, [("b7e7", False, False)])
        self.assertEqual(self.process.commands[-2:], ["ucinewgame", "isready"])
        self.assertFalse(self.engine.go(depth=2))
        self.process.feed("readyok")
        self.assertTrue(self.engine.go(depth=2))

    def test_info_validity_and_candidate_lifetime(self):
        self.process.feed("uciok", "readyok", "info score cp 1")
        self.engine.go(depth=2)
        self.process.feed("info string ignore score cp 6", "info nodes 123",
                          "info depth 1 score cp 0 pv b2e2", "info score cp ?",
                          "info depth 2 score mate -1 pv b2b9", "bestmove b2b9")
        self.assertEqual([i.score_valid for i in self.infos], [False, True, False, True])
        self.assertEqual(self.infos[-1].score, -30000)
        self.assertEqual(self.engine.get_candidate_moves(), ["b2b9"])
        self.assertTrue(self.engine.go(depth=1))
        self.assertEqual(self.engine.get_candidate_moves(), [])

    def test_restart_during_callback_discards_old_process_output(self):
        self.process.feed("uciok", "readyok")
        self.engine.go(depth=1)
        self.engine.on_info = lambda info: self.engine.start("replacement")
        self.process.feed("info depth 1", "bestmove b2e2")
        self.engine.process.feed("uciok", "readyok")
        self.assertTrue(self.engine.go(depth=1))
        self.process.feed("bestmove b2b9")
        self.process.errorOccurred.emit(QProcess.Crashed)
        self.engine.process.feed("bestmove a3a4")
        self.assertEqual(self.results, [("a3a4", False, True)])
        self.assertFalse(self.errors)

    def test_handshake_and_stop_timeouts_allow_recovery(self):
        self.engine._watchdog.timeout.emit()
        self.assertIsNone(self.engine.process)
        self.assertTrue(self.engine.start("replacement"))
        self.engine.process.feed("uciok", "readyok")
        self.engine.go(depth=1)
        self.engine.stop_thinking()
        self.engine._watchdog.timeout.emit()
        self.assertIsNone(self.engine.process)
        self.assertFalse(self.engine.is_thinking)
        self.assertEqual(len(self.errors), 2)

    def test_write_failure_and_exit_report_only_once(self):
        self.process.feed("uciok", "readyok")
        with patch.object(self.process, "write", return_value=-1):
            self.assertFalse(self.engine.go(depth=1))
        self.process.finished.emit(1, QProcess.NormalExit)
        self.assertFalse(self.engine.is_thinking)
        self.assertFalse(self.engine.is_ready)
        self.assertEqual(len(self.errors), 1)
        self.engine.start("replacement")
        self.engine.process.finished.emit(1, QProcess.NormalExit)
        self.assertIsNone(self.engine.process)
        self.assertEqual(len(self.errors), 2)


if __name__ == "__main__":
    unittest.main()
