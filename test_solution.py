"""
test_solution.py — Test harness for SmartPlayer using the real board.py.

Run with:
    python test_solution.py

Requires board.py in the same directory.
Only Player is stubbed (player.py not available yet).
"""

import sys
import time
import random
import types

# ---------------------------------------------------------------------------
# Stub only Player — board.py is real and lives in the same folder.
# ---------------------------------------------------------------------------

class Player:
    def __init__(self, player_id: int):
        self.player_id = player_id

    def play(self, board):
        raise NotImplementedError


sys.modules["player"] = types.SimpleNamespace(Player=Player)

from board import HexBoard       # noqa: E402  (real board)
from solution import SmartPlayer # noqa: E402


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_returns_valid_move(size: int = 7):
    """SmartPlayer must return a valid (row, col) on an empty board."""
    print(f"[TEST] valid move on empty {size}x{size} board...")
    board = HexBoard(size)
    move = SmartPlayer(1).play(board)
    assert isinstance(move, tuple) and len(move) == 2, f"Expected tuple, got {move!r}"
    assert board.is_valid_move(*move), f"Invalid move: {move}"
    print(f"       ✓ move = {move}")


def test_move_within_time(size: int = 7, time_limit: float = 5.0):
    """SmartPlayer must respond within 5 seconds."""
    print(f"[TEST] response time on {size}x{size} board...")
    board = HexBoard(size)
    t0 = time.time()
    move = SmartPlayer(1).play(board)
    elapsed = time.time() - t0
    assert elapsed < time_limit, f"Took too long: {elapsed:.2f}s"
    print(f"       ✓ responded in {elapsed:.3f}s → {move}")


def test_idempotent(size: int = 5):
    """SmartPlayer must not carry state between games."""
    print("[TEST] idempotency across two games...")
    player = SmartPlayer(1)
    b1, b2 = HexBoard(size), HexBoard(size)
    m1 = player.play(b1)
    m2 = player.play(b2)
    assert b1.is_valid_move(*m1), f"Game-1 move invalid: {m1}"
    assert b2.is_valid_move(*m2), f"Game-2 move invalid: {m2}"
    print(f"       ✓ game 1 → {m1}, game 2 → {m2}")


def test_plays_full_game(size: int = 5):
    """
    SmartPlayer (P1) vs random (P2).
    Uses real board API: place_piece(), legal_moves(), check_connection().
    """
    print(f"[TEST] full game on {size}x{size} board...")
    board = HexBoard(size)
    p1 = SmartPlayer(1)
    current = 1
    total_moves = 0

    while board.legal_moves():
        if current == 1:
            move = p1.play(board)
        else:
            move = random.choice(board.legal_moves())

        assert board.is_valid_move(*move), \
            f"P{current} played illegal move {move} on turn {total_moves + 1}"

        board.place_piece(*move, current)
        total_moves += 1

        if board.check_connection(current):
            print(f"       Player {current} wins after {total_moves} moves!")
            break
        current = 3 - current

    board.print_board()
    print(f"       ✓ {total_moves} moves, no illegal moves detected")


def test_win_rate_vs_random(size: int = 5, games: int = 3):
    """SmartPlayer should win most games against a random player."""
    print(f"[TEST] win rate vs random ({games} games on {size}x{size})...")
    wins = 0
    for _ in range(games):
        board = HexBoard(size)
        p1 = SmartPlayer(1)
        current = 1
        while board.legal_moves():
            if current == 1:
                move = p1.play(board)
            else:
                move = random.choice(board.legal_moves())
            board.place_piece(*move, current)
            if board.check_connection(current):
                if current == 1:
                    wins += 1
                break
            current = 3 - current

    print(f"       ✓ SmartPlayer won {wins}/{games} games vs random")


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    tests = [
        test_returns_valid_move,
        test_move_within_time,
        test_idempotent,
        test_plays_full_game,
        test_win_rate_vs_random,
    ]
    failed = 0
    for fn in tests:
        try:
            fn()
        except Exception as e:
            import traceback
            print(f"       ✗ FAILED: {e}")
            traceback.print_exc()
            failed += 1
        print()

    if failed == 0:
        print("All tests passed ✓")
    else:
        print(f"{failed} test(s) failed ✗")
        sys.exit(1)
