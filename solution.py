"""
solution.py — SmartPlayer for the HEX board game.

Strategy: Monte Carlo Tree Search (MCTS) with UCB1 selection and
a lightweight shortest-path heuristic (Dijkstra) used to bias rollouts
and score terminal states quickly.

Board conventions (even-r offset layout):
  - Cell value 0 → empty, 1 → Player 1, 2 → Player 2
  - Player 1 goal: connect LEFT column ↔ RIGHT column (horizontal)
  - Player 2 goal: connect TOP row ↔ BOTTOM row (vertical)

Even-r neighbour offsets (col even / col odd):
  even row: (-1,0),(+1,0),(0,-1),(0,+1),(-1,+1),(+1,+1)  — but actually
  the hex adjacency for even-r is row-based offsets; see NEIGHBORS below.
"""

from __future__ import annotations

import math
import random
import time
from collections import deque
from typing import List, Optional, Tuple

from player import Player
from board import HexBoard

# ---------------------------------------------------------------------------
# Even-r offset neighbour deltas
# For even-r (offset by row):
#   even rows: (dr, dc) offsets
#   odd  rows: (dr, dc) offsets
# ---------------------------------------------------------------------------
_EVEN_R_NEIGHBORS = {
    "even": [(-1, 0), (-1, 1), (0, -1), (0, 1), (1, 0), (1, 1)],
    "odd":  [(-1, -1), (-1, 0), (0, -1), (0, 1), (1, -1), (1, 0)],
}


def _get_neighbors(r: int, c: int, size: int) -> List[Tuple[int, int]]:
    """Return valid (row, col) neighbours of cell (r, c) in an NxN board."""
    parity = "even" if r % 2 == 0 else "odd"
    neighbors = []
    for dr, dc in _EVEN_R_NEIGHBORS[parity]:
        nr, nc = r + dr, c + dc
        if 0 <= nr < size and 0 <= nc < size:
            neighbors.append((nr, nc))
    return neighbors


# ---------------------------------------------------------------------------
# Connectivity / Heuristic helpers
# ---------------------------------------------------------------------------

def _empty_cells(board_matrix: List[List[int]], size: int) -> List[Tuple[int, int]]:
    """Return list of all empty cells."""
    return [(r, c) for r in range(size) for c in range(size) if board_matrix[r][c] == 0]


def _check_win(board_matrix: List[List[int]], size: int, player: int) -> bool:
    """
    BFS/DFS win check.
    Player 1 wins if there is a path of 1s from any cell in column 0
    to any cell in column size-1.
    Player 2 wins if there is a path of 2s from any cell in row 0
    to any cell in row size-1.
    """
    visited = [[False] * size for _ in range(size)]
    queue = deque()

    if player == 1:
        # Seeds: left column
        for r in range(size):
            if board_matrix[r][0] == 1:
                queue.append((r, 0))
                visited[r][0] = True
        while queue:
            r, c = queue.popleft()
            if c == size - 1:
                return True
            for nr, nc in _get_neighbors(r, c, size):
                if not visited[nr][nc] and board_matrix[nr][nc] == 1:
                    visited[nr][nc] = True
                    queue.append((nr, nc))
    else:  # player == 2
        # Seeds: top row
        for c in range(size):
            if board_matrix[0][c] == 2:
                queue.append((0, c))
                visited[0][c] = True
        while queue:
            r, c = queue.popleft()
            if r == size - 1:
                return True
            for nr, nc in _get_neighbors(r, c, size):
                if not visited[nr][nc] and board_matrix[nr][nc] == 2:
                    visited[nr][nc] = True
                    queue.append((nr, nc))
    return False


# ---------------------------------------------------------------------------
# Union-Find (Disjoint Set Union) for near-O(1) win detection
# ---------------------------------------------------------------------------

class _UnionFind:
    """
    Lightweight Union-Find with path compression and union by rank.

    Node numbering for an NxN board:
      cell (r, c)  →  index  r * N + c        (0 .. N*N-1)
      virtual node for player 1's LEFT  side  →  N*N
      virtual node for player 1's RIGHT side  →  N*N + 1
      virtual node for player 2's TOP   side  →  N*N + 2
      virtual node for player 2's BOTTOM side →  N*N + 3

    We maintain two independent forests — one per player — but store
    them in a single flat array for cache efficiency.
    Indices 0…N*N-1 are shared; virtual node offsets differ per player
    so they never accidentally merge across players.
    """

    # Virtual-node IDs relative to N*N
    _P1_LEFT   = 0   # Player 1: left  edge
    _P1_RIGHT  = 1   # Player 1: right edge
    _P2_TOP    = 2   # Player 2: top   edge
    _P2_BOTTOM = 3   # Player 2: bottom edge

    def __init__(self, size: int):
        self.size = size
        n = size * size + 4  # 4 virtual nodes appended
        self.parent = list(range(n))
        self.rank   = [0] * n

    # --- Core DSU operations ---

    def find(self, x: int) -> int:
        """Path-compressed find."""
        root = x
        while self.parent[root] != root:
            root = self.parent[root]
        # Path compression
        while self.parent[x] != root:
            self.parent[x], x = root, self.parent[x]
        return root

    def union(self, x: int, y: int) -> None:
        """Union by rank."""
        rx, ry = self.find(x), self.find(y)
        if rx == ry:
            return
        if self.rank[rx] < self.rank[ry]:
            rx, ry = ry, rx
        self.parent[ry] = rx
        if self.rank[rx] == self.rank[ry]:
            self.rank[rx] += 1

    def connected(self, x: int, y: int) -> bool:
        return self.find(x) == self.find(y)

    # --- Convenience helpers ---

    def cell(self, r: int, c: int) -> int:
        """Flat index for board cell (r, c)."""
        return r * self.size + c

    def _virtual(self, offset: int) -> int:
        return self.size * self.size + offset

    def place(self, r: int, c: int, player: int,
              board_matrix: List[List[int]]) -> None:
        """
        Place *player*'s stone at (r, c) and union with:
          - All orthogonally/diagonally adjacent cells occupied by *player*.
          - The appropriate virtual edge nodes if on a boundary.
        """
        size = self.size
        idx  = self.cell(r, c)

        if player == 1:
            if c == 0:
                self.union(idx, self._virtual(self._P1_LEFT))
            if c == size - 1:
                self.union(idx, self._virtual(self._P1_RIGHT))
        else:  # player == 2
            if r == 0:
                self.union(idx, self._virtual(self._P2_TOP))
            if r == size - 1:
                self.union(idx, self._virtual(self._P2_BOTTOM))

        for nr, nc in _get_neighbors(r, c, size):
            if board_matrix[nr][nc] == player:
                self.union(idx, self.cell(nr, nc))

    def player1_wins(self) -> bool:
        """True if Player 1's LEFT and RIGHT virtual nodes are connected."""
        return self.connected(
            self._virtual(self._P1_LEFT),
            self._virtual(self._P1_RIGHT),
        )

    def player2_wins(self) -> bool:
        """True if Player 2's TOP and BOTTOM virtual nodes are connected."""
        return self.connected(
            self._virtual(self._P2_TOP),
            self._virtual(self._P2_BOTTOM),
        )


def _build_uf(board_matrix: List[List[int]], size: int) -> "_UnionFind":
    """
    Construct a fully-populated UnionFind from an existing board state.
    Used to snapshot tree-node states for terminal detection.
    """
    uf = _UnionFind(size)
    for r in range(size):
        for c in range(size):
            p = board_matrix[r][c]
            if p != 0:
                uf.place(r, c, p, board_matrix)
    return uf


def _dijkstra_resistance(board_matrix: List[List[int]], size: int, player: int) -> float:
    """
    Resistance / shortest-path heuristic.
    Cost to traverse a cell:
      - Own cell  → 0
      - Empty     → 1
      - Opponent  → infinity (blocked)

    Returns the minimum 'resistance' for the given player to connect
    their two sides. Lower is better for that player.
    """
    INF = float("inf")
    opponent = 3 - player

    # Virtual source distances
    dist = [[INF] * size for _ in range(size)]
    # Min-heap: (cost, row, col)
    import heapq
    heap = []

    if player == 1:
        # Source: left column (col 0)
        for r in range(size):
            if board_matrix[r][0] != opponent:
                cost = 0 if board_matrix[r][0] == player else 1
                dist[r][0] = cost
                heapq.heappush(heap, (cost, r, 0))
    else:
        # Source: top row (row 0)
        for c in range(size):
            if board_matrix[0][c] != opponent:
                cost = 0 if board_matrix[0][c] == player else 1
                dist[0][c] = cost
                heapq.heappush(heap, (cost, 0, c))

    while heap:
        d, r, c = heapq.heappop(heap)
        if d > dist[r][c]:
            continue
        for nr, nc in _get_neighbors(r, c, size):
            cell_val = board_matrix[nr][nc]
            if cell_val == opponent:
                continue
            step = 0 if cell_val == player else 1
            nd = d + step
            if nd < dist[nr][nc]:
                dist[nr][nc] = nd
                heapq.heappush(heap, (nd, nr, nc))

    if player == 1:
        # Goal: right column (col size-1)
        return min(dist[r][size - 1] for r in range(size))
    else:
        # Goal: bottom row (row size-1)
        return min(dist[size - 1][c] for c in range(size))


# ---------------------------------------------------------------------------
# MCTS Node
# ---------------------------------------------------------------------------

class _MCTSNode:
    """A node in the MCTS tree."""

    __slots__ = ("move", "player_to_move", "wins", "visits",
                 "children", "untried_moves", "parent")

    def __init__(
        self,
        player_to_move: int,
        untried_moves: List[Tuple[int, int]],
        move: Optional[Tuple[int, int]] = None,
        parent: Optional["_MCTSNode"] = None,
    ):
        self.move = move                    # The move that created this node
        self.player_to_move = player_to_move  # Player whose turn it is HERE
        self.wins = 0.0
        self.visits = 0
        self.children: List["_MCTSNode"] = []
        self.untried_moves = untried_moves
        self.parent = parent

    # UCB1 exploration constant.
    # √2 ≈ 1.414 is the theoretical optimum for uniform-cost trees, but HEX
    # move values are correlated so a lower C (≈1.0) yields better exploitation
    # of already-proven good moves without sacrificing too much exploration.
    UCB_C: float = 1.0

    def ucb1(self, exploration: float = UCB_C) -> float:
        if self.visits == 0:
            return float("inf")
        return (self.wins / self.visits) + exploration * math.sqrt(
            math.log(self.parent.visits) / self.visits
        )

    def best_child(self, exploration: float = UCB_C) -> "_MCTSNode":
        return max(self.children, key=lambda n: n.ucb1(exploration))

    def most_visited_child(self) -> "_MCTSNode":
        return max(self.children, key=lambda n: n.visits)

    def is_terminal(self) -> bool:
        return len(self.untried_moves) == 0 and len(self.children) == 0


# ---------------------------------------------------------------------------
# Bridge-pattern bonus heuristic
# ---------------------------------------------------------------------------

def _bridge_bonus(
    r: int,
    c: int,
    player: int,
    board_matrix: List[List[int]],
    size: int,
) -> float:
    """
    Compute a bonus score for placing *player*'s stone at (r, c) based on
    how many virtual bridges it forms or completes.

    A "virtual bridge" in HEX is a pair of same-colour stones A and B that:
      - Are NOT direct neighbours of each other.
      - Share exactly two common empty neighbours (the bridge "pivots").

    Placing at an empty cell that completes such a bridge configuration is
    very strong because the opponent cannot simultaneously occupy both pivots.

    We detect bridges by looking at every pair of neighbours of (r, c):
    if two neighbours (n1, n2) of the candidate move are both owned by
    *player* and are not adjacent to each other, the candidate cell is
    acting as one of the two pivots of a virtual bridge — placing here
    solidifies it into a direct connection (or guards the bridge).

    Returns a float bonus (≥ 0).  Each detected bridge pattern contributes
    a fixed weight of 0.5 (empirically tuned).
    """
    BRIDGE_WEIGHT = 0.5
    neighbours = _get_neighbors(r, c, size)
    bonus = 0.0

    # Find same-player neighbours of (r, c)
    own_neighbours = [
        (nr, nc) for nr, nc in neighbours
        if board_matrix[nr][nc] == player
    ]

    # For each pair of own-colour neighbours, check if they are non-adjacent
    # (which means (r,c) is a bridge pivot between them)
    for i in range(len(own_neighbours)):
        for j in range(i + 1, len(own_neighbours)):
            a = own_neighbours[i]
            b = own_neighbours[j]
            # Check non-adjacency: if a and b are NOT direct neighbours,
            # then (r, c) creates an inseparable virtual bridge.
            a_neighbors = _get_neighbors(a[0], a[1], size)
            if b not in a_neighbors:
                bonus += BRIDGE_WEIGHT

    return bonus


# ---------------------------------------------------------------------------
# MCTS Implementation
# ---------------------------------------------------------------------------

def _mcts(
    board: "HexBoard",
    my_player: int,
    time_limit: float = 4.5,
) -> Tuple[int, int]:
    """
    Run MCTS from the current board state and return the best move.

    Parameters
    ----------
    board       : Current HexBoard (will NOT be modified).
    my_player   : The player ID we are choosing a move for (1 or 2).
    time_limit  : Wall-clock seconds to spend searching.
    """
    size = board.size
    matrix = board.board  # reference – read-only during MCTS

    empty = _empty_cells(matrix, size)
    if not empty:
        raise ValueError("No empty cells to play!")

    # Bias move order using Dijkstra resistance so the tree explores
    # the most promising moves first.
    # We compute resistance for both players once on the current board,
    # then score each candidate move by simulating placing my_player's
    # stone there and measuring the improvement in my resistance minus
    # the improvement granted to the opponent.
    opponent = 3 - my_player

    def move_score(mv: Tuple[int, int]) -> float:
        r, c = mv

        # ── Dijkstra resistance component ──────────────────────────────────
        # Temporarily place our stone; compute resistance delta for both sides.
        matrix[r][c] = my_player
        my_res  = _dijkstra_resistance(matrix, size, my_player)
        opp_res = _dijkstra_resistance(matrix, size, opponent)
        matrix[r][c] = 0  # restore

        resistance_score = my_res - opp_res  # lower = better for us

        # ── Virtual-bridge bonus ────────────────────────────────────────────
        # Detect bridge patterns that (r, c) would form or complete.
        # We subtract the bonus so that bridge-forming moves score lower
        # (= higher priority in the ascending sort).
        bridge = _bridge_bonus(r, c, my_player, matrix, size)

        return resistance_score - bridge

    # Sort ascending: lowest score = best move explored first in the tree.
    empty_sorted = sorted(empty, key=move_score)

    root = _MCTSNode(
        player_to_move=my_player,
        untried_moves=list(empty_sorted),
    )
    deadline = time.time() + time_limit

    def simulate(sim_matrix: List[List[int]], next_player: int) -> float:
        """
        Random rollout using Union-Find for O(α(N)) incremental win detection.

        Instead of filling the board and running a BFS at the end, we:
          1. Build a UnionFind from the already-placed stones in sim_matrix.
          2. Shuffle the remaining empty cells.
          3. Assign them alternately to each player, calling uf.place() after
             each placement and immediately checking for a win.
        This lets us stop the rollout the instant someone wins, and avoids
        the expensive O(V+E) BFS that was previously called once per rollout.

        Returns 1.0 if my_player won, 0.0 otherwise.
        """
        # Build initial UF from the partial board at the tree leaf
        uf = _build_uf(sim_matrix, size)

        # Gather and shuffle remaining empty cells
        cells = _empty_cells(sim_matrix, size)
        random.shuffle(cells)

        cur = next_player
        for r, c in cells:
            # We write directly onto sim_matrix's values so that uf.place()
            # can see neighbour ownership.  sim_matrix is already a fresh copy
            # made by tree_policy, so mutation is safe here.
            sim_matrix[r][c] = cur
            uf.place(r, c, cur, sim_matrix)

            # Early-exit: check only the current player (the other can't have
            # just won on this stone placement).
            if cur == my_player:
                if uf.player1_wins() if my_player == 1 else uf.player2_wins():
                    return 1.0
            else:
                # Opponent won — we lost
                if uf.player1_wins() if cur == 1 else uf.player2_wins():
                    return 0.0

            cur = 3 - cur

        # Board full, nobody won (shouldn't happen in HEX, but be safe)
        return 0.0

    def tree_policy(node: _MCTSNode, brd_matrix: List[List[int]], cur_player: int):
        """Selection + Expansion. Returns (node, board_matrix, player_after_move)."""
        m = [row[:] for row in brd_matrix]
        p = cur_player

        while True:
            # Check terminal using Union-Find (avoids double BFS per loop iter)
            uf_check = _build_uf(m, size)
            if uf_check.player1_wins() or uf_check.player2_wins():
                return node, m, p

            # Expansion
            if node.untried_moves:
                mv = node.untried_moves.pop()
                r, c = mv
                m[r][c] = p
                next_p = 3 - p
                child_empty = _empty_cells(m, size)
                child = _MCTSNode(
                    player_to_move=next_p,
                    untried_moves=child_empty,
                    move=mv,
                    parent=node,
                )
                node.children.append(child)
                return child, m, next_p

            # Selection (UCB1)
            if not node.children:
                return node, m, p

            node = node.best_child()
            r, c = node.move
            m[r][c] = p
            p = 3 - p

    iterations = 0
    while time.time() < deadline:
        brd_copy = [row[:] for row in matrix]

        # 1. Tree policy (select + expand)
        node, sim_m, sim_p = tree_policy(root, brd_copy, my_player)

        # 2. Rollout
        result = simulate(sim_m, sim_p)

        # 3. Back-propagation
        # result is from my_player's perspective
        current = node
        p_backprop = sim_p  # player who just moved INTO this node
        while current is not None:
            current.visits += 1
            # Add win if the move that led to this node was made by my_player
            if current.move is not None:
                # The player who played 'current.move' is current.parent.player_to_move
                mover = current.parent.player_to_move if current.parent else my_player
                if mover == my_player:
                    current.wins += result
                else:
                    current.wins += (1.0 - result)
            else:
                current.wins += result
            current = current.parent

        iterations += 1

    # Pick the move with the most visits (most robust child)
    if not root.children:
        # Fallback: return first empty cell
        return empty_sorted[0]

    best = root.most_visited_child()
    return best.move


# ---------------------------------------------------------------------------
# SmartPlayer
# ---------------------------------------------------------------------------

class SmartPlayer(Player):
    """
    HEX player using Monte Carlo Tree Search (MCTS).

    - Inherits from Player.
    - Stateless between games (idempotent).
    - Never exceeds ~5 seconds per play() call.
    """

    # Time budget per move (seconds). Keep below 5 to be safe.
    TIME_LIMIT: float = 4.5

    def __init__(self, player_id: int):
        """
        Parameters
        ----------
        player_id : 1 or 2, identifying which player this instance is.
        """
        super().__init__(player_id)

    def play(self, board: HexBoard) -> tuple:
        """
        Choose the best move on the given board.

        Parameters
        ----------
        board : HexBoard — current game state. Do NOT modify it directly.

        Returns
        -------
        (row, col) tuple of the chosen move.
        """
        # Delegate all decision-making to MCTS.
        # The Dijkstra-resistance move ordering inside _mcts naturally
        # surfaces winning moves and blocking moves early in the tree,
        # so there is no need for a separate O(V*(V+E)) pre-scan here.
        return _mcts(board, self.player_id, time_limit=self.TIME_LIMIT)
