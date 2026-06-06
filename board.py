from collections import deque
import copy


class HexBoard:
    def __init__(self, size: int):
        self.size = size
        self.board = [[0 for _ in range(size)] for _ in range(size)]

    def clone(self):
        new_board = HexBoard(self.size)
        new_board.board = copy.deepcopy(self.board)
        return new_board

    def is_valid_move(self, row: int, col: int) -> bool:
        return 0 <= row < self.size and 0 <= col < self.size and self.board[row][col] == 0

    def place_piece(self, row: int, col: int, player_id: int) -> bool:
        if not self.is_valid_move(row, col):
            return False
        self.board[row][col] = player_id
        return True

    def get_neighbors(self, row: int, col: int):
        """
        Vecindad correcta para even-r layout:
        - filas pares: originadas con offset a la derecha
        - filas impares: sin offset
        """
        if row % 2 == 0:
            directions = [
                (0, -1),   # izquierda
                (0, 1),    # derecha
                (-1, 0),   # arriba-izquierda
                (-1, 1),   # arriba-derecha
                (1, 0),    # abajo-izquierda
                (1, 1),    # abajo-derecha
            ]
        else:
            directions = [
                (0, -1),   # izquierda
                (0, 1),    # derecha
                (-1, -1),  # arriba-izquierda
                (-1, 0),   # arriba-derecha
                (1, -1),   # abajo-izquierda
                (1, 0),    # abajo-derecha
            ]

        neighbors = []
        for dr, dc in directions:
            nr, nc = row + dr, col + dc
            if 0 <= nr < self.size and 0 <= nc < self.size:
                neighbors.append((nr, nc))
        return neighbors

    def check_connection(self, player_id: int) -> bool:
        visited = set()
        queue = deque()

        if player_id == 1:
            # X conecta izquierda -> derecha
            for r in range(self.size):
                if self.board[r][0] == player_id:
                    queue.append((r, 0))
                    visited.add((r, 0))

            while queue:
                r, c = queue.popleft()

                if c == self.size - 1:
                    return True

                for nr, nc in self.get_neighbors(r, c):
                    if (nr, nc) not in visited and self.board[nr][nc] == player_id:
                        visited.add((nr, nc))
                        queue.append((nr, nc))

        else:
            # O conecta arriba -> abajo
            for c in range(self.size):
                if self.board[0][c] == player_id:
                    queue.append((0, c))
                    visited.add((0, c))

            while queue:
                r, c = queue.popleft()

                if r == self.size - 1:
                    return True

                for nr, nc in self.get_neighbors(r, c):
                    if (nr, nc) not in visited and self.board[nr][nc] == player_id:
                        visited.add((nr, nc))
                        queue.append((nr, nc))

        return False

    def legal_moves(self):
        moves = []
        for r in range(self.size):
            for c in range(self.size):
                if self.board[r][c] == 0:
                    moves.append((r, c))
        return moves

    def print_board(self):
        symbols = {0: "·", 1: "X", 2: "O"}

        print()
        print("          X conecta IZQUIERDA ↔ DERECHA")
        print("          O conecta ARRIBA    ↕    ABAJO")
        print()

        header = "      " + "   ".join(chr(ord("A") + i) for i in range(self.size))
        print(header)

        print("    " + " " * 4 + "O " + " _  " * self.size)

        for r in range(self.size):
            if r % 2 == 0:
                indent = "  "
                connectors = " / \\" * self.size
            else:
                indent = ""
                connectors = " \\ /" * self.size

            left_edge = "X" if r == 0 else " "
            right_edge = "X" if r == self.size - 1 else " "

            row_cells = " - ".join(symbols[self.board[r][c]] for c in range(self.size))
            print(f"{indent}{r+1:>2} {left_edge}   {row_cells}   {right_edge}")

            if r < self.size - 1:
                print(f"       {connectors}")

        print("  " * self.size + "    O")
        print()