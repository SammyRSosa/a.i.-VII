"""
matchup.py — Run N games of SmartPlayer (you) vs RubenPlayer and print results.

Usage:
    python matchup.py [games] [size]

Defaults: 10 games on a 7x7 board.
"""

import sys
import time
import types
import importlib.util
import random

# ── Stubs ─────────────────────────────────────────────────────────────────────
class Player:
    def __init__(self, player_id: int):
        self.player_id = player_id
    def play(self, board):
        raise NotImplementedError

sys.modules.setdefault("player", types.SimpleNamespace(Player=Player))

from board import HexBoard

# Load SmartPlayer (yours)
from solution import SmartPlayer as MyPlayer

# Load RubenPlayer (avoid name collision)
spec = importlib.util.spec_from_file_location("ruben_module", "ruben.py")
ruben_mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ruben_mod)
RubenPlayer = ruben_mod.SmartPlayer

# ── Game runner ────────────────────────────────────────────────────────────────

def run_game(p1, p2, size: int, verbose: bool = False) -> int:
    """Play one full game. Returns winner (1 or 2)."""
    board = HexBoard(size)
    current = 1
    players = {1: p1, 2: p2}

    while True:
        move = players[current].play(board)
        r, c = move
        if not board.is_valid_move(r, c):
            raise RuntimeError(f"P{current} played illegal move {move}")
        board.place_piece(r, c, current)
        if verbose:
            print(f"  P{current} → {move}")
        if board.check_connection(current):
            return current
        current = 3 - current

# ── Main ───────────────────────────────────────────────────────────────────────

def main():
    total_games = int(sys.argv[1]) if len(sys.argv) > 1 else 10
    size        = int(sys.argv[2]) if len(sys.argv) > 2 else 7

    print(f"\n{'='*54}")
    print(f"  HEX Matchup: SmartPlayer (you) vs RubenPlayer")
    print(f"  Board: {size}x{size}   Games: {total_games}")
    print(f"{'='*54}\n")

    results = {1: 0, 2: 0}   # 1 = you, 2 = Ruben (when you are P1)
    times   = {1: [], 2: []}  # move times per player

    for game_i in range(1, total_games + 1):
        # Alternate who starts so both play P1 and P2
        if game_i % 2 == 1:
            p1 = MyPlayer(1)
            p2 = RubenPlayer(2)
            you_are = 1
        else:
            p1 = RubenPlayer(1)
            p2 = MyPlayer(2)
            you_are = 2

        label_p1 = "You  " if you_are == 1 else "Ruben"
        label_p2 = "Ruben" if you_are == 1 else "You  "
        print(f"  Game {game_i:>2}/{total_games}  P1={label_p1}  P2={label_p2}  ...", end="", flush=True)

        t0 = time.time()
        try:
            winner = run_game(p1, p2, size)
        except Exception as e:
            print(f"  ERROR: {e}")
            continue
        elapsed = time.time() - t0

        # Translate winner → "you" or "Ruben"
        if winner == you_are:
            results[1] += 1   # you won
            who = "You won  ✓"
        else:
            results[2] += 1   # Ruben won
            who = "Ruben won ✗"

        print(f"  {who}  ({elapsed:.1f}s)")

    you_wins   = results[1]
    ruben_wins = results[2]

    print(f"\n{'='*54}")
    print(f"  RESULTS after {total_games} games on {size}x{size} board")
    print(f"{'='*54}")
    print(f"  You (SmartPlayer) : {you_wins:>3} wins  ({100*you_wins//total_games}%)")
    print(f"  Ruben             : {ruben_wins:>3} wins  ({100*ruben_wins//total_games}%)")
    print()
    if you_wins > ruben_wins:
        print("  🏆 Your solution wins the matchup!")
    elif ruben_wins > you_wins:
        print("  Ruben's solution won this matchup.")
    else:
        print("  It's a tie!")
    print(f"{'='*54}\n")

if __name__ == "__main__":
    main()
