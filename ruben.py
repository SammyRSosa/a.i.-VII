from player import Player
from board import HexBoard
import heapq

class SmartPlayer(Player):

    def __init__(self, player_id: int):
        super().__init__(player_id)
        self.opponent = 3 - player_id
        self.cache = {}

        
    def play(self, board: HexBoard) -> tuple:
        
        self.cache = {}  # reset por partida
        
        num_empty = len(self.get_empty_cells(board))

        if num_empty >= board.size * board.size - 2:
            center = board.size // 2

            opening_moves = [
                (center, center),
                (center-1, center),
                (center, center-1),
                (center+1, center),
                (center, center+1)
            ]

            for r, c in opening_moves:
                if 0 <= r < board.size and 0 <= c < board.size:
                    if board.board[r][c] == 0:
                        return (r, c)


        all_moves = self.get_candidate_moves(board)

        for move in all_moves:
            sim_board = self.simulate_move(board, move, self.player_id)
            if sim_board.check_connection(self.player_id):
                return move

        for move in all_moves:
            #simulamos la jugada del oponente en esa posición, si el oponente se conecta, entonces es la peor jugada posible, así que se devuelve esa jugada
            sim_board = self.simulate_move(board, move, self.opponent)
            if sim_board.check_connection(self.opponent):
                return move

        empty_cells = all_moves
        empty_cells.sort(
                            key=lambda move: self.move_priority(board, move),
                            reverse=True
                        )
        MAX_MOVES = 10
        empty_cells = empty_cells[:MAX_MOVES]
        best_move = None
        best_score = float("-inf")

        if num_empty > 40:
            depth = 2
        elif num_empty > 15:
            depth = 3
        else:
            depth = 4

        for move in empty_cells:

            sim_board = self.simulate_move(board, move, self.player_id)

            # ganar inmediato
            if sim_board.check_connection(self.player_id): 
                return move


            score = self.minimax(
                sim_board,
                depth=depth,
                maximizing=False,
                alpha=float("-inf"),
                beta=float("inf")
            )

            if score > best_score:
                best_score = score
                best_move = move

        if best_move:
            return best_move

        return best_move if best_move else empty_cells[0]
    """
    Nunca va asuceder que empty_cells este vacio pues empty_cells=self.get_candidate_moves(board) 
    y get_candidate_moves devuelve las posiciones vacias del tablero, 
    y el juego termina cuando el tablero esta lleno, entonces siempre habra al menos una 
    posicion vacia mientras el juego no termine
    """
    


    def get_empty_cells(self, board: HexBoard):
        #devuelve las posiciones vacías del tablero
        empty = []

        for r in range(board.size):
            for c in range(board.size):

                if board.board[r][c] == 0:
                    empty.append((r, c))

        return empty

    def get_candidate_moves(self, board: HexBoard):
        
        """
            de esta manera so lo se evalúan las posiciones vacías que están cerca de las fichas ya colocadas, 
            lo que reduce el espacio de búsqueda y hace que el algoritmo sea más eficiente
        """

        candidates = set()
        #como se utiliza un set, aquí no hay riesgo de agregar posiciones repetidas, 
        #lo que puede pasar si se evalúan las posiciones adyacentes a varias fichas diferentes
        
        size = board.size

        for r in range(size):
            for c in range(size):

                if board.board[r][c] != 0:

                    if r % 2 == 0:
                        directions = [(-1,-1),(-1,0),(0,-1),(0,1),(1,-1),(1,0)]
                    else:
                        directions = [(-1,0),(-1,1),(0,-1),(0,1),(1,0),(1,1)]

                    for dr, dc in directions:
                        nr = r + dr
                        nc = c + dc

                        if 0 <= nr < size and 0 <= nc < size:
                            if board.board[nr][nc] == 0:
                                candidates.add((nr, nc))

        # fallback si está vacío
        if not candidates:
            center = board.size // 2

            # vecinos hex + centro primero
            directions = [
                (0, 0),      # centro
                (-1, 0), (-1, 1),
                (0, -1), (0, 1),
                (1, -1), (1, 0)
            ]

            for dr, dc in directions:
                r, c = center + dr, center + dc

                if 0 <= r < board.size and 0 <= c < board.size:
                    if board.board[r][c] == 0:  # 🔴 check directo
                        return [(r, c)]

            # fallback SOLO si todo está ocupado
            return self.get_empty_cells(board)

        return list(candidates)

    def move_priority(self, board: HexBoard, move):
        """
            esta función asigna una puntuación a cada movimiento basado en:
                1️⃣ Cercanía al centro del tablero (más cerca = mejor)
                2️⃣ Cercanía a otras fichas (propias o del rival) (más cerca = mejor)
        """
        r, c = move
        center = board.size // 2

        score = 0

        # 1️⃣ Cercanía al centro
        dist = abs(r - center) + abs(c - center)
        score += (board.size - dist) * 2

        # 2️⃣ Cercanía a fichas (propias o del rival)
        for dr in [-1, 0, 1]:
            for dc in [-1, 0, 1]:

                nr = r + dr
                nc = c + dc

                if 0 <= nr < board.size and 0 <= nc < board.size:
                    if board.board[nr][nc] == self.player_id:
                        score += 3
                    elif board.board[nr][nc] == self.opponent:
                        score += 1  # menos incentivo

        return score

    def simulate_move(self, board: HexBoard, move, player_id):

        new_board = board.clone()

        r, c = move

        new_board.place_piece(r, c, player_id)

        return new_board

    def evaluate_board(self, board: HexBoard, player_id):
            #esto hace que centro = mas puntos, bordes = menos puntos
            #pues una posicion en el centro del tablero tiene 6 casillas colindantes
            #las del borde tienen menos

        opponent = 3 - player_id
        score = 0
        center = board.size // 2

        for r in range(board.size):
            for c in range(board.size):

                cell = board.board[r][c]

                if cell == 0:
                    continue

                # distancia al centro
                distance = abs(r - center) + abs(c - center)
                #esto mide la distancia de cada casilla al centro del tablero
                center_bonus = board.size - distance

                # vecinos según even-r layout
                if r % 2 == 0:
                    directions = [(-1,-1),(-1,0),(0,-1),(0,1),(1,-1),(1,0)]
                else:
                    directions = [(-1,0),(-1,1),(0,-1),(0,1),(1,0),(1,1)]

                # --- MIS FICHAS ---
                if cell == player_id:
                    
                    # avanzar hacia objetivo
                    if player_id == 1:
                        score += c * 0.5
                    else:
                        score += r * 0.5
                    
                    score += 3                      # valor base
                    score += center_bonus * 0.3     # centro (suave)

                    # conexiones con vecinos
                    for dr, dc in directions:
                        nr = r + dr
                        nc = c + dc

                        if 0 <= nr < board.size and 0 <= nc < board.size:
                            if board.board[nr][nc] == player_id:
                                score += 2

                # --- FICHAS DEL RIVAL ---
                elif cell == opponent:

                    if opponent == 1:
                        score -= c * 0.5
                    else:
                        score -= r * 0.5

                    score -= 3
                    score -= center_bonus * 0.3

                    for dr, dc in directions:
                        nr = r + dr
                        nc = c + dc

                        if 0 <= nr < board.size and 0 <= nc < board.size:
                            if board.board[nr][nc] == opponent:
                                score -= 2

        # --- HEURÍSTICA GLOBAL (CAMINO A LA VICTORIA) ---
        my_dist = self.shortest_path_estimate(board, player_id)
        opp_dist = self.shortest_path_estimate(board, opponent)

        score += (opp_dist - my_dist) * 10

        return score
  

    def shortest_path_estimate(self, board: HexBoard, player_id):

        size = board.size
        INF = float("inf")

        dist = [[INF for _ in range(size)] for _ in range(size)]
        heap = []

        # Inicialización
        if player_id == 1:  # izquierda → derecha
            for r in range(size):
                if board.board[r][0] == player_id:
                    cost = 0
                elif board.board[r][0] == 0:
                    cost = 1
                else:
                    cost = INF

                dist[r][0] = cost
                heapq.heappush(heap, (cost, r, 0))
        else:  # arriba → abajo
            for c in range(size):
                if board.board[0][c] == player_id:
                    cost = 0
                elif board.board[0][c] == 0:
                    cost = 1
                else:
                    cost = INF

                dist[0][c] = cost
                heapq.heappush(heap, (cost, 0, c))

        while heap:
            cost, r, c = heapq.heappop(heap)

            if cost > dist[r][c]:
                continue

            # condición de llegada
            if player_id == 1 and c == size - 1:
                return cost

            if player_id == 2 and r == size - 1:
                return cost

            # vecinos even-r
            if r % 2 == 0:
                directions = [(-1,-1),(-1,0),(0,-1),(0,1),(1,-1),(1,0)]
            else:
                directions = [(-1,0),(-1,1),(0,-1),(0,1),(1,0),(1,1)]

            for dr, dc in directions:
                nr = r + dr
                nc = c + dc

                if 0 <= nr < size and 0 <= nc < size:

                    if board.board[nr][nc] == player_id:
                        new_cost = cost
                    elif board.board[nr][nc] == 0:
                        new_cost = cost + 1
                    else:
                        continue  # bloqueado

                    if new_cost < dist[nr][nc]:
                        dist[nr][nc] = new_cost
                        heapq.heappush(heap, (new_cost, nr, nc))

        return INF



    def minimax(self, board, depth, maximizing, alpha, beta):

        key = (str(board.board), depth, maximizing)

        if key in self.cache:
            return self.cache[key]

        # 🛑 CORTE POR VICTORIA
        if board.check_connection(self.player_id):
            self.cache[key] = 100000
            return 100000

        if board.check_connection(self.opponent):
            self.cache[key] = -100000
            return -100000

        # 🛑 CORTE POR PROFUNDIDAD
        if depth == 0:
            value = self.evaluate_board(board, self.player_id)
            self.cache[key] = value
            return value

        moves = self.get_candidate_moves(board)

        # ordenar jugadas (MUY IMPORTANTE)
        moves.sort(
            key=lambda m: self.move_priority(board, m),
            reverse=True
        )

        moves = moves[:10]  # limitar a las mejores 10 jugadas

        if maximizing:
            max_eval = float("-inf")

            for move in moves:
                sim = self.simulate_move(board, move, self.player_id)

                eval = self.minimax(sim, depth - 1, False, alpha, beta)

                max_eval = max(max_eval, eval)
                alpha = max(alpha, eval)

                if beta <= alpha:
                    break  # poda
            self.cache[key] = max_eval
            return max_eval


        else:
            min_eval = float("inf")

            for move in moves:
                sim = self.simulate_move(board, move, self.opponent)

                eval = self.minimax(sim, depth - 1, True, alpha, beta)

                min_eval = min(min_eval, eval)
                beta = min(beta, eval)

                if beta <= alpha:
                    break  # poda
            self.cache[key] = min_eval
            return min_eval
        


