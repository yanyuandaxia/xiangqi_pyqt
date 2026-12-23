"""Offscreen regression tests for the board, controls and UCI search scheduler."""

import json
import os
import unittest
from unittest.mock import mock_open, patch

from qtpy.QtCore import Qt
from qtpy.QtTest import QTest
from qtpy.QtGui import QPalette
from qtpy.QtWidgets import QApplication, QDialog, QMenu

from test_uci_engine import ScriptedProcess
from xiangqi_pyqt.chess_logic import ChessBoard, STARTING_FEN
from xiangqi_pyqt.main_window import MainWindow, PlayerType, Search, SettingsDialog
from xiangqi_pyqt.theme import apply_theme, colors, is_dark


class MainWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        processes = patch("xiangqi_pyqt.uci_engine.QProcess", ScriptedProcess)
        processes.start()
        self.addCleanup(processes.stop)
        self.window = MainWindow(load_settings=False)
        self.addCleanup(self.window.deleteLater)
        self.addCleanup(self.window.close)
        self.window.show()
        self.app.processEvents()
        self.assertTrue(self.window.engine.start("test-engine"))
        self.process = self.window.engine.process
        self.process.feed("uciok", "readyok")

    def play(self, move):
        """Exercise BoardWidget selection and the actual move_made signal."""
        self.app.processEvents()
        widget = self.window.board_widget
        before = list(self.window.board.move_history)
        ff, fr, tf, tr = ChessBoard.parse_move(move)
        for position in ((ff, fr), (tf, tr)):
            QTest.mouseClick(widget, Qt.LeftButton, pos=widget._board_to_screen(*position))
        self.assertEqual(self.window.board.move_history, before + [move])

    def positions(self):
        return [cmd for cmd in self.process.commands if cmd.startswith("position ")]

    def test_hint_while_paused_is_visible_and_never_applied(self):
        w = self.window
        w.hint_btn.click()
        w.hint_btn.click()
        self.assertFalse(w.board_widget.interaction_enabled)
        self.assertEqual(self.positions(), ["position fen " + STARTING_FEN])
        self.process.feed("info depth 5 score cp 0 pv b2e2 b7e7", "bestmove b2e2")
        self.assertEqual(w.board.to_fen(), STARTING_FEN)
        self.assertEqual(w.board_widget.hint_move, ChessBoard.parse_move("b2e2"))
        self.assertTrue(w.engine_info_label.isVisible())
        self.assertIn(w.board.move_to_chinese("b2e2"), w.engine_info_label.text())
        self.assertIn("+0.00", w.pv_label.text())
        self.assertTrue(w.hint_btn.isEnabled())
        self.play("b2e2")
        self.assertIsNone(w.board_widget.hint_move)

    def test_stop_discards_late_hint_and_move_until_manual_resume(self):
        w = self.window
        w.hint_btn.click()
        w.stop_btn.click()
        self.assertFalse(w.hint_btn.isEnabled())
        self.assertTrue(w.board_widget.interaction_enabled)
        self.process.feed("info depth 5 score cp 900", "bestmove b2e2")
        self.assertIsNone(w.board_widget.hint_move)
        self.assertTrue(w.hint_btn.isEnabled())
        self.play("a3a4")
        self.assertEqual(len(self.positions()), 1)
        w.start_btn.click()
        self.assertEqual(w._search, Search.MOVE)
        w.stop_btn.click()
        self.process.feed("bestmove a6a5")
        self.assertEqual(w.board.move_history, ["a3a4"])
        self.assertTrue(w.start_btn.isEnabled())
        self.assertFalse(w.engine.is_thinking)

    def test_new_game_drains_old_reply_even_if_legal_in_new_position(self):
        w = self.window
        self.play("a3a4")
        w.new_action.trigger()
        self.assertEqual(w.board.to_fen(), STARTING_FEN)
        self.play("c3c4")
        self.assertEqual(self.process.commands[-1], "stop")
        self.process.feed("bestmove a6a5")
        self.assertEqual(w.board.move_history, ["c3c4"])
        self.assertEqual(self.process.commands[-2:], ["ucinewgame", "isready"])
        self.process.feed("readyok")
        self.assertEqual(len(self.positions()), 2)
        self.assertEqual(self.positions()[-1], "position fen " + w.board.to_fen())
        self.process.feed("bestmove c6c5")
        self.assertEqual(w.board.move_history, ["c3c4", "c6c5"])

    def test_live_analysis_yields_to_play_and_drops_stale_score(self):
        w = self.window
        w._enable_realtime_analysis()
        self.play("a3a4")
        self.assertEqual(w._search, Search.MOVE)
        self.process.feed("info score cp 28", "bestmove a6a5")
        self.assertEqual(w._analysis_scores, [-28])
        self.assertEqual(w._search, Search.LIVE)
        self.assertEqual(len(self.positions()), 2)
        self.play("c3c4")
        self.assertEqual(self.process.commands[-1], "stop")
        # Black belongs to the engine even as the previous live search drains.
        self.assertFalse(w.board_widget.interaction_enabled)
        # Neither extra line in this batch can belong to the next search.
        self.process.feed("info score cp 999", "bestmove e3e4",
                          "info score cp 888", "bestmove c6c5")
        self.assertEqual(w._search, Search.MOVE)
        self.assertIsNone(w._score)
        self.assertEqual(w.board.move_history, ["a3a4", "a6a5", "c3c4"])
        self.assertEqual(self.positions()[-1], "position fen " + w.board.to_fen())
        self.process.feed("info score cp 17", "bestmove c6c5")
        self.assertEqual(w._analysis_scores, [-28, None, -17])
        self.process.feed("info nodes 15", "bestmove e3e4")
        self.assertEqual(w._analysis_scores, [-28, None, -17, None])
        self.assertEqual(w.board.move_history, ["a3a4", "a6a5", "c3c4", "c6c5"])
        self.assertFalse(w.engine.is_thinking)

    def test_invalid_engine_reply_releases_board_without_playing_a_substitute(self):
        w = self.window
        self.play("a3a4")
        self.process.feed("info depth 3 score cp 18 pv a6a5", "bestmove 0000")
        self.assertEqual(w.board.move_history, ["a3a4"])
        self.assertTrue(w.board_widget.interaction_enabled)
        self.assertTrue(w.prev_btn.isEnabled())
        self.assertTrue(w.start_btn.isEnabled())
        self.assertFalse(w.engine.is_thinking)
        self.assertTrue(w._engine_error)

    def test_chart_hover_restores_current_score_and_skips_gaps(self):
        w = self.window
        w._replace_game(w._parse_pgn("1. A3-A4 A6-A5 2. C3-C4"))
        self.process.feed("readyok")
        w._set_analysis_score(0, -1001)
        w._set_analysis_score(2, 1001)
        canvas = w.analysis_chart.chart_canvas
        canvas._set_hover(0)
        self.assertIn("-10.01", w.analysis_score_label.text())
        canvas.leaveEvent(None)
        self.assertIn("+10.01", w.analysis_score_label.text())
        w.prev_btn.click()
        self.assertNotIn("+10.01", w.analysis_score_label.text())
        self.app.processEvents()
        for index, score in [(0, -1001), (2, 1001)]:
            x, y = canvas._get_point_position(index, score)
            self.assertGreater(min(x, y, canvas.width() - x, canvas.height() - y), 8)
            self.assertEqual(canvas._get_index_at_position(y, x), index)
        x, y = canvas._get_point_position(1, 0)
        self.assertEqual(canvas._get_index_at_position(y, x), -1)

    def test_review_uses_black_first_setup_and_includes_redo(self):
        w = self.window
        # The opening of example3.pgn, with an initial halfmove clock of six.
        w._replace_game(w._parse_pgn(
            '[FEN "4k4/4a4/9/9/9/9/9/6N2/9/4K4 b - - 6 1"]\n1. E9-D9 G2-F4 2. E8-F9'
        ))
        self.process.feed("readyok")
        w.prev_btn.click()
        self.assertIn("黑", w.move_history.move_list.item(0).text())
        w._start_analysis()
        self.assertFalse(w.next_btn.isEnabled())
        for info in ("info score cp 34", "info score cp 18", "info nodes 4"):
            self.process.feed(info, "bestmove (none)")
            self.app.processEvents()  # The review schedules each ply via QTimer.
        self.assertEqual(self.positions(), [
            "position fen 3k5/4a4/9/9/9/9/9/6N2/9/4K4 w - - 7 2",
            "position fen 3k5/4a4/9/9/9/5N3/9/9/9/4K4 b - - 8 2",
            "position fen 3k1a3/9/9/9/9/5N3/9/9/9/4K4 w - - 9 3",
        ])
        self.assertEqual(w._analysis_scores, [34, -18, None])
        self.assertEqual(w.board.move_history, ["e9d9", "g2f4"])
        self.assertTrue(w.next_btn.isEnabled())
        self.assertIn("-0.18", w.analysis_score_label.text())

    def test_stop_between_review_positions_cancels_queued_search(self):
        w = self.window
        w._replace_game(w._parse_pgn("1. A3-A4 A6-A5"))
        self.process.feed("readyok")
        w._start_analysis()
        self.process.feed("info score cp 12", "bestmove a6a5")
        w.stop_btn.click()
        self.app.processEvents()
        self.assertEqual(len(self.positions()), 1)
        self.assertEqual(w._analysis_scores, [-12])
        self.assertTrue(w.prev_btn.isEnabled())
        self.assertFalse(w.engine.is_thinking)

    def test_history_aligns_mixed_numerals_and_bold_rows_with_scrollbar(self):
        history = self.window.move_history
        moves = history.move_list
        moves.setFixedSize(150, 120)
        for number in (1, 12, 123):
            history.add_move(number, "炮二平五", True)
            history.add_move(number, "砲2平5", False)
        history.highlight_move(5)
        self.app.processEvents()
        self.assertTrue(moves.verticalScrollBar().isVisible())
        self.assertEqual(moves.item(5).text(), "123. 黑  砲2平5")
        self.assertTrue(moves.item(5).font().bold())

        delegate = moves.itemDelegate()
        positions = []
        for row in range(6):
            item = moves.item(row)
            rect = moves.visualItemRect(item)
            cells = list(delegate.cells(rect, *item.data(delegate.columns_role)))
            positions.append([cell.center().x() for cell, _ in cells])
            self.assertEqual(len({cell.width() for cell, _ in cells[4:]}), 1)
            self.assertLessEqual(cells[-1][0].right(), moves.viewport().width())
        self.assertTrue(all(columns == positions[0] for columns in positions))

    def test_navigation_preserves_scores_until_branch_or_undo(self):
        w = self.window
        w.settings["black_player"] = PlayerType.HUMAN
        w._replace_game(w._parse_pgn("1. A3-A4 A6-A5 2. C3-C4 C6-C5"))
        self.process.feed("readyok")
        for i, score in enumerate([11, 22, 33, 44]):
            w._set_analysis_score(i, score)
        self.app.processEvents()
        moves = w.move_history.move_list
        QTest.mouseClick(moves.viewport(), Qt.LeftButton, pos=moves.visualItemRect(moves.item(1)).center())
        self.assertEqual(w.board.move_history, ["a3a4", "a6a5"])
        w.next_btn.click()
        self.assertIn("+0.33", w.analysis_score_label.text())
        w.prev_btn.click()
        self.assertEqual(w._analysis_scores, [11, 22, 33, 44])
        self.play("e3e4")
        self.assertFalse(w.next_btn.isEnabled())
        self.assertEqual(w._analysis_scores, [11, 22])
        w.undo_btn.click()
        w.undo_btn.click()
        self.assertEqual(w._analysis_scores, [11])
        self.assertEqual(w.board.move_history, ["a3a4"])

    def test_cancel_editor_preserves_history_and_resumes_clock(self):
        w = self.window
        w.settings["black_player"] = PlayerType.HUMAN
        w.clock_action.trigger()
        self.play("a3a4")
        w._set_analysis_score(0, 35)
        before = w.board.to_fen()
        self.assertTrue(w.clock_widget.is_running)
        w.edit_action.trigger()
        self.assertFalse(w.clock_widget.is_running)
        self.assertFalse(w.new_action.isEnabled())
        self.assertFalse(w.undo_btn.isEnabled())
        w._edit_dialog._reset_board()
        w._edit_dialog.reject()
        self.assertIs(w.board_widget.board, w.board)
        self.assertEqual(w.board.to_fen(), before)
        self.assertEqual(w._analysis_scores, [35])
        self.assertTrue(w.clock_widget.is_running)
        w.prev_btn.click()
        self.assertEqual(w.board.to_fen(), STARTING_FEN)
        w.next_btn.click()
        self.assertEqual(w.board.to_fen(), before)

    def test_analysis_round_trip_while_browsing_black_first_game(self):
        w = self.window
        start = "4k4/4a4/9/9/9/9/9/6N2/9/4K4 b - - 6 1"
        w._replace_game(w._parse_pgn(f'[FEN "{start}"]\n1. E9-D9 G2-F4'))
        self.process.feed("readyok")
        final = w.board.to_fen()
        w.prev_btn.click()
        for notation in ("Chinese", "ICCS"):
            pgn = w._build_pgn_text(notation, include_future=True)
            self.assertEqual(w._parse_pgn(pgn).to_fen(), final)
            restored, scores = w._parse_analysis({
                "pgn": pgn, "moves": w._all_moves(), "scores": [None, -20],
            })
            self.assertEqual(restored.to_fen(), final)
            self.assertEqual(scores, [None, -20])
            self.assertEqual(w.board.move_history, ["e9d9"])

    def test_bad_analysis_is_rejected_before_drawing(self):
        for data in ([], {}, {"moves": [], "scores": [1]},
                     {"moves": ["a3a4"], "scores": ["oops"]},
                     {"moves": [123], "scores": []},
                     {"moves": ["a3a4"], "initial_fen": "9/9", "scores": []}):
            with self.subTest(data=data), self.assertRaises(ValueError):
                self.window._parse_analysis(data)

    def test_theme_switch_preserves_search_clocks_and_history(self):
        w = self.window
        self.addCleanup(apply_theme, "light")
        w.settings["black_player"] = PlayerType.HUMAN
        w.clock_action.trigger()
        self.play("a3a4")
        w.hint_btn.click()
        state = w.board.to_fen(), w.clock_widget.active_side, w.clock_widget.is_running
        commands = list(self.process.commands)
        row = w.move_history.move_list.item(0)
        with patch.object(w, "save_settings") as saved:
            w.theme_action.trigger()
            self.app.processEvents()
            self.assertTrue(is_dark())
            self.assertEqual(row.foreground().color().name(), colors()["red"])
            self.assertEqual(row.background().color().name(), colors()["selection"])
            self.assertTrue(row.font().bold())
            self.assertEqual(w._search, Search.HINT)
            self.assertEqual(self.process.commands, commands)
            self.assertEqual(state, (w.board.to_fen(), w.clock_widget.active_side, w.clock_widget.is_running))
            self.process.feed("bestmove a6a5")
            hint = w.board_widget.hint_move
            self.assertIsNotNone(hint)
            def select_light(dialog):
                dialog.theme_box.setCurrentIndex(0)
                return QDialog.Accepted

            with patch.object(SettingsDialog, "exec_", select_light):
                w._show_settings()
            self.assertFalse(is_dark())
            self.assertEqual(w.board_widget.hint_move, hint)
            self.assertEqual(row.foreground().color().name(), colors()["red"])
            self.assertEqual(saved.call_count, 2)

    def test_theme_settings_and_popup_palettes(self):
        self.addCleanup(apply_theme, "light")
        for stored, expected in (("dark", "dark"), ("light", "light"), ("unknown", "light")):
            with self.subTest(stored=stored), patch("os.path.exists", return_value=True), \
                    patch("xiangqi_pyqt.main_window.get_settings_path", return_value="test.json"), \
                    patch("xiangqi_pyqt.main_window.get_default_engine_path", return_value=""), \
                    patch("builtins.open", mock_open(read_data=json.dumps({"theme": stored}))) as file:
                self.window.load_settings()
                self.window._apply_theme()
                self.assertEqual(self.window.settings["theme"], expected)
                self.window.save_settings()
                written = "".join(call.args[0] for call in file().write.call_args_list)
                self.assertEqual(json.loads(written)["theme"], expected)
            dialog = SettingsDialog(self.window)
            dialog.set_settings(self.window.settings)
            self.assertEqual(dialog.theme_box.currentData(), expected)
            menu = QMenu(dialog)
            menu.addMenu("棋谱").addAction("保存")
            for popup in (menu, dialog.theme_box.view()):
                popup.ensurePolished()
                palette = popup.palette()
                self.assertEqual(palette.color(QPalette.Text).name(), colors()["text"])
                self.assertNotEqual(palette.color(QPalette.Highlight), palette.color(QPalette.HighlightedText))
            dialog.deleteLater()

    def test_invalid_search_settings_do_not_lock_board(self):
        w = self.window
        w.settings.update(depth=0, think_time=0)
        w.hint_btn.click()
        self.assertFalse(self.positions())
        self.assertTrue(w.board_widget.interaction_enabled)
        self.assertTrue(w.settings_action.isEnabled())
        self.assertIn("深度", w.engine_status_label.text())

    def test_invalid_pgn_preserves_the_current_game(self):
        w = self.window
        w.settings["black_player"] = PlayerType.HUMAN
        self.play("c3c4")
        with patch("xiangqi_pyqt.main_window.QFileDialog.getOpenFileName", return_value=("bad.pgn", "")), \
                patch("builtins.open", mock_open(read_data="1. A3-A4 A6-A9")), \
                patch("xiangqi_pyqt.main_window.QMessageBox.warning") as warning:
            w._import_pgn()
        warning.assert_called_once()
        self.assertEqual(w.board.move_history, ["c3c4"])
        self.assertEqual(w.move_history.current_index, 0)


if __name__ == "__main__":
    unittest.main()
