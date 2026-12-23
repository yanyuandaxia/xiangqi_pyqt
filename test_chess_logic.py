"""Regression tests for board validation and reversible game history."""

import re
import unittest
from pathlib import Path

from xiangqi_pyqt.chess_logic import ChessBoard, STARTING_FEN


class ChessBoardTests(unittest.TestCase):
    def setUp(self):
        self.board = ChessBoard()

    def play(self, *moves):
        for move in moves:
            self.assertTrue(self.board.make_move(move), move)

    def test_bad_fen_keeps_position_and_history(self):
        self.play("h2e2")
        original = self.board.to_fen()
        for fen in (
            "", "9/9", STARTING_FEN.replace("rnb", "rx0"),
            STARTING_FEN.replace("/9/", "/8/"),
            STARTING_FEN.replace("/9/", "/9p/"),
            STARTING_FEN.replace(" w ", " z "),
            STARTING_FEN.replace("0 1", "-1 4"),
            STARTING_FEN.replace("0 1", "7 x"),
        ):
            with self.subTest(fen=fen):
                self.assertFalse(self.board.load_fen(fen))
                self.assertEqual(self.board.to_fen(), original)
        self.assertEqual(self.board.undo_move(), "h2e2")
        self.assertEqual(self.board.to_fen(), STARTING_FEN)

    def test_short_fen_resets_unspecified_fields_and_history(self):
        self.play("h2e2", "b9c7", "b0c2")
        self.assertTrue(self.board.load_fen(STARTING_FEN.split()[0]))
        self.assertEqual(self.board.to_fen(), STARTING_FEN)
        self.assertIsNone(self.board.undo_move())

    def test_setup_allows_check_only_against_side_to_move(self):
        placement = "5k3/9/9/9/9/9/4r4/9/9/4K4"
        self.assertTrue(self.board.load_fen(placement + " w - - 0 1"))
        self.assertEqual(self.board.position_error(), "")
        self.assertTrue(self.board.load_fen(placement + " b - - 0 1"))
        self.assertIn("红方", self.board.position_error())

    def test_setup_rejects_invalid_material_squares_and_counters(self):
        for fen, reason in (
            ("9/9/9/9/9/9/9/9/9/4K4", "各有一枚"),
            ("4kk3/9/9/9/9/9/9/9/9/4K4", "各有一枚"),
            ("4k4/9/9/9/9/9/9/9/9/4K4", "照面"),
            ("5k3/9/9/9/9/9/9/9/9/RRR1K4", "不能超过"),
            ("6k2/9/9/9/9/9/9/9/9/4K4", "g9"),
            ("5k3/9/9/9/9/9/9/9/3A5/4K4", "d1"),
            ("5k3/9/2b6/9/9/9/9/9/9/4K4", "c7"),
            ("5k3/9/9/9/9/9/1P7/9/9/4K4", "b3"),
            ("5k3/9/p8/9/9/9/9/9/9/4K4", "a7"),
            (STARTING_FEN.replace("0 1", "0 100001"), "回合数"),
        ):
            with self.subTest(fen=fen):
                self.assertTrue(self.board.load_fen(fen))
                self.assertIn(reason, self.board.position_error())

    def test_completed_draw_is_a_valid_setup(self):
        self.assertTrue(self.board.load_fen(STARTING_FEN.replace("0 1", "120 100000")))
        self.assertEqual(self.board.position_error(), "")
        self.assertTrue(self.board.is_draw())

    def test_malformed_and_out_of_bounds_moves(self):
        for move in ("0000", "a3a4x", "a3a", "i0j0"):
            self.assertFalse(self.board.make_move(move))
        for coords in ((0, 0, -1, 0), (8, 0, 9, 0), (0, 0, 0, -1)):
            self.assertFalse(self.board.is_valid_move(*coords))
        self.assertEqual(len(self.board.get_all_legal_moves()), 44)
        self.assertEqual(self.board.to_fen(), STARTING_FEN)

    def test_threefold_includes_initial_position_and_reverts_on_undo(self):
        cycle = ("b0c2", "b9c7", "c2b0", "c7b9")
        self.play(*cycle)
        self.assertFalse(self.board.is_threefold_repetition())
        self.play(*cycle)
        self.assertTrue(self.board.is_threefold_repetition())
        self.board.undo_move()
        self.assertFalse(self.board.is_threefold_repetition())

    def test_third_check_blocked_in_black_first_game(self):
        self.assertTrue(self.board.load_fen("5k3/9/9/9/9/9/r8/9/9/4K4 b - - 1 5"))
        self.play("a3e3", "e0d0", "e3d3", "d0e0", "d3e3", "e0d0", "e3d3", "d0e0")
        self.assertFalse(self.board.is_draw())
        self.assertFalse(self.board.make_move("d3e3"))
        self.assertNotIn("d3e3", self.board.get_all_legal_moves())

    def test_undo_restores_clock_and_checks_after_capture_or_pawn_move(self):
        self.assertTrue(self.board.load_fen(STARTING_FEN.replace("0 1", "117 35")))
        self.play("b0c2", "b9c7")
        before = self.board.to_fen()
        checks = self.board.check_history.copy()
        for move in ("a3a4", "h2h9"):
            with self.subTest(move=move):
                self.play(move)
                self.assertEqual(self.board.halfmove_clock, 0)
                self.assertEqual(self.board.undo_move(), move)
                self.assertEqual(self.board.check_history, checks)
                self.assertEqual(self.board.to_fen(), before)
        self.play("h2e2")
        self.assertTrue(self.board.is_sixty_move_rule())
        self.board.undo_move()
        self.assertFalse(self.board.is_sixty_move_rule())

    def test_example_games_replay_and_undo_on_independent_copy(self):
        for name in ("example.pgn", "example2.pgn", "example3.pgn"):
            with self.subTest(name=name):
                pgn = Path(__file__).with_name(name).read_text(encoding="utf-8")
                fen = re.search(r'\[FEN "([^"]+)"\]', pgn).group(1)
                self.assertTrue(self.board.load_fen(fen))
                moves = [self.board.iccs_to_move(m) for m in re.findall(r"[A-I]\d-[A-I]\d", pgn)]
                self.assertTrue(moves)
                self.play(*moves)
                last = self.board.to_fen()
                replay = self.board.copy()
                for move in reversed(moves):
                    self.assertEqual(replay.undo_move(), move)
                self.assertEqual(replay.to_fen(), fen)
                self.assertEqual(self.board.to_fen(), last)
                self.assertEqual(self.board.move_history, moves)


if __name__ == "__main__":
    unittest.main()
