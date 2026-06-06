"""
server.py — Flask backend for the HEX game UI.

Endpoints
---------
POST /api/new_game   { "size": N, "mode": "hvai"|"aivai", "human_player": 1|2 }
POST /api/move       { "row": r, "col": c }   (human move in hvai mode)
POST /api/ai_move    {}                        (trigger one AI move; used by aivai polling)
GET  /api/state      → current game state JSON
GET  /               → serve the frontend
"""

import sys
import types
import threading
import time

from flask import Flask, jsonify, request, send_from_directory

# ---------------------------------------------------------------------------
# Stub Player so solution.py can be imported without player.py
# ---------------------------------------------------------------------------
class Player:
    def __init__(self, player_id: int):
        self.player_id = player_id
    def play(self, board):
        raise NotImplementedError

sys.modules.setdefault("player", types.SimpleNamespace(Player=Player))

from board import HexBoard          # noqa: E402
from solution import SmartPlayer    # noqa: E402

# Import Ruben's player under a distinct name to avoid collision
import importlib.util as _ilu, sys as _sys
_spec = _ilu.spec_from_file_location("ruben_module", "ruben.py")
_ruben_mod = _ilu.module_from_spec(_spec)
_sys.modules["ruben_module"] = _ruben_mod
_spec.loader.exec_module(_ruben_mod)
RubenPlayer = _ruben_mod.SmartPlayer
import random                       # noqa: E402

app = Flask(__name__, static_folder="frontend", static_url_path="")

# ---------------------------------------------------------------------------
# Global game state (single-session; fine for local testing)
# ---------------------------------------------------------------------------
_state_lock = threading.Lock()
_game: dict = {}


def _empty_state() -> dict:
    return {
        "board": [],
        "size": 0,
        "mode": None,          # "hvai" | "aivai"
        "human_player": 1,
        "current_player": 1,
        "winner": None,
        "last_move": None,
        "move_history": [],
        "running": False,
    }


def _board_to_list(hb: HexBoard) -> list:
    return [row[:] for row in hb.board]


def _public_state() -> dict:
    """Return a JSON-safe copy of the game state."""
    with _state_lock:
        s = dict(_game)
        # Don't serialise the HexBoard object itself
        s.pop("_hex_board", None)
        s.pop("_ai1", None)
        s.pop("_ai2", None)
    return s


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    return send_from_directory("frontend", "index.html")


@app.route("/api/new_game", methods=["POST"])
def new_game():
    data = request.json or {}
    size = int(data.get("size", 7))
    mode = data.get("mode", "hvai")          # "hvai" | "aivai" | "svsr"
    human_player = int(data.get("human_player", 1))

    hb = HexBoard(size)

    # Assign AI instances based on mode
    # svsr  → Player 1 = SmartPlayer, Player 2 = RubenPlayer
    if mode == "svsr":
        ai1 = SmartPlayer(1)
        ai2 = RubenPlayer(2)
    else:
        ai1 = SmartPlayer(1)
        ai2 = SmartPlayer(2)

    with _state_lock:
        _game.clear()
        _game.update({
            "_hex_board": hb,
            "board": _board_to_list(hb),
            "size": size,
            "mode": mode,
            "human_player": human_player,
            "current_player": 1,
            "winner": None,
            "last_move": None,
            "move_history": [],
            "running": True,
            "_ai1": ai1,
            "_ai2": ai2,
        })

    return jsonify({"ok": True, "state": _public_state()})


@app.route("/api/state", methods=["GET"])
def get_state():
    return jsonify(_public_state())


def _apply_move(row: int, col: int, player: int) -> dict:
    """
    Apply a move to the current board.  Returns updated public state.
    Thread-safe.  Raises ValueError on illegal move.
    """
    with _state_lock:
        if not _game.get("running"):
            raise ValueError("No active game")
        hb: HexBoard = _game["_hex_board"]
        if not hb.is_valid_move(row, col):
            raise ValueError(f"Illegal move ({row},{col})")
        if _game["winner"]:
            raise ValueError("Game already over")

        hb.place_piece(row, col, player)
        _game["board"] = _board_to_list(hb)
        _game["last_move"] = [row, col]
        _game["move_history"].append({"player": player, "row": row, "col": col})

        if hb.check_connection(player):
            _game["winner"] = player
            _game["running"] = False
        else:
            _game["current_player"] = 3 - player

    return _public_state()


@app.route("/api/move", methods=["POST"])
def human_move():
    """Human makes a move (hvai mode)."""
    data = request.json or {}
    row, col = int(data["row"]), int(data["col"])

    with _state_lock:
        if _game.get("mode") != "hvai":
            return jsonify({"error": "Not in hvai mode"}), 400
        if _game.get("current_player") != _game.get("human_player"):
            return jsonify({"error": "Not your turn"}), 400

    try:
        state = _apply_move(row, col, _game["human_player"])
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    # If the game is still running let the AI respond immediately
    if state["running"] and state["current_player"] != _game.get("human_player"):
        state = _ai_step()

    return jsonify({"ok": True, "state": state})


def _ai_step() -> dict:
    """Run one AI move on the current board and return updated state."""
    with _state_lock:
        if not _game.get("running"):
            return _public_state()
        current = _game["current_player"]
        hb: HexBoard = _game["_hex_board"]
        ai: SmartPlayer = _game["_ai1"] if current == 1 else _game["_ai2"]

    row, col = ai.play(hb)
    return _apply_move(row, col, current)


@app.route("/api/ai_move", methods=["POST"])
def ai_move():
    """Trigger one AI move (used by aivai polling loop in the UI)."""
    if not _game.get("running"):
        return jsonify({"ok": True, "state": _public_state()})
    state = _ai_step()
    return jsonify({"ok": True, "state": state})


@app.route("/api/winning_path", methods=["POST"])
def winning_path():
    """
    BFS-trace the actual winning path for the given player.
    Returns {"path": [[r,c], ...]} of the connected cells that form the win.
    """
    data = request.json or {}
    player = int(data.get("player", 1))

    with _state_lock:
        hb: HexBoard = _game.get("_hex_board")
        if not hb:
            return jsonify({"path": []})
        board = [row[:] for row in hb.board]
        size = hb.size

    from collections import deque

    # BFS to find the shortest winning path
    visited = {}
    queue = deque()

    if player == 1:
        # Source: left column (col 0) → goal: right column (col size-1)
        for r in range(size):
            if board[r][0] == player:
                queue.append((r, 0))
                visited[(r, 0)] = None   # parent
        goal_check = lambda r, c: c == size - 1
    else:
        # Source: top row (row 0) → goal: bottom row (row size-1)
        for c in range(size):
            if board[0][c] == player:
                queue.append((0, c))
                visited[(0, c)] = None
        goal_check = lambda r, c: r == size - 1

    end = None
    while queue and end is None:
        r, c = queue.popleft()
        if goal_check(r, c):
            end = (r, c)
            break
        for nr, nc in hb.get_neighbors(r, c):
            if (nr, nc) not in visited and board[nr][nc] == player:
                visited[(nr, nc)] = (r, c)
                queue.append((nr, nc))

    if end is None:
        return jsonify({"path": []})

    # Reconstruct path
    path = []
    node = end
    while node is not None:
        path.append(list(node))
        node = visited[node]

    return jsonify({"path": path})



# ---------------------------------------------------------------------------
# Dev-server entry point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    print("Open http://127.0.0.1:5000 in your browser")
    app.run(debug=False, port=5000, threaded=True)
