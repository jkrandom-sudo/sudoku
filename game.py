"""
game.py - Console-based Sudoku game with curses TUI.

Main entry point for the Sudoku game. Handles UI, game state, and user interaction.
All game messages and prompts are in Chinese.
"""

import curses
import json
import os
import time
import datetime
import copy
from typing import List, Optional, Tuple, Dict, Any

from validator import (
    Board, is_valid, is_complete, find_empty, get_candidates,
    get_row_remaining, get_col_remaining, get_box_remaining, get_errors
)
from generator import generate_puzzle, get_difficulty_multiplier

# ─── Constants ───────────────────────────────────────────────────────────────

SAVE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sudoku_save.json")
SCORES_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "scores.json")

DIFFICULTY_NAMES = {"easy": "简单", "medium": "中等", "hard": "困难"}
DIFFICULTY_KEYS = ["easy", "medium", "hard"]

# Color theme definitions (curses color pairs)
COLOR_TITLE = 1       # Title text
COLOR_BOARD = 2       # Board grid
COLOR_GIVEN = 3       # Given (original) numbers
COLOR_USER = 4        # User-entered numbers
COLOR_CURSOR = 5      # Selected cell
COLOR_HIGHLIGHT = 6   # Highlighted row/col/box
COLOR_SAME_NUM = 7    # Same-number cells
COLOR_ERROR = 8       # Error cells
COLOR_MENU = 9        # Menu text
COLOR_MENU_SEL = 10   # Selected menu item
COLOR_INFO = 11       # Info panel
COLOR_TIMER = 12      # Timer display
COLOR_HINT = 13       # Hint cell
COLOR_HEADER = 14     # Header bar

# ─── Game State ──────────────────────────────────────────────────────────────

class GameState:
    """Holds all state for a single game session."""

    def __init__(self, difficulty: str = "medium"):
        self.difficulty = difficulty
        self.puzzle: Board = generate_puzzle(difficulty)
        # board holds the current state (original clues + player input)
        self.board: Board = [row[:] for row in self.puzzle]
        # solution is the complete solved board
        self.solution: Optional[Board] = None
        self._compute_solution()

        self.cursor_row = 0
        self.cursor_col = 0
        self.start_time = time.time()
        self.paused_time = 0.0
        self.paused = False
        self.pause_start = 0.0
        self.completed = False
        self.game_over = False  # For hardcore mode

        # Undo stack: list of (row, col, previous_value)
        self.undo_stack: List[Tuple[int, int, int]] = []

        # Track which cells are given (original clues)
        self.given_cells: List[List[bool]] = [
            [self.puzzle[r][c] != 0 for c in range(9)]
            for r in range(9)
        ]

        # Hint tracking
        self.hint_cells: List[Tuple[int, int]] = []

        # Error cells found during validation
        self.error_cells: List[Tuple[int, int]] = []

        # Input mode: "cursor" or "coordinate"
        self.input_mode = "cursor"

        # Coordinate input buffer
        self.coord_buffer = ""

        # Hardcore mode
        self.hardcore = False

        # Player name for scoring
        self.player_name = ""

    def _compute_solution(self):
        """Compute and store the solution for the puzzle."""
        from generator import solve
        board_copy = [row[:] for row in self.puzzle]
        result = solve(board_copy)
        self.solution = result

    def get_elapsed(self) -> float:
        """Get elapsed time in seconds (excluding paused time)."""
        if self.paused:
            return self.pause_start - self.start_time - self.paused_time
        return time.time() - self.start_time - self.paused_time

    def get_elapsed_str(self) -> str:
        """Get elapsed time as MM:SS string."""
        elapsed = int(self.get_elapsed())
        minutes = elapsed // 60
        seconds = elapsed % 60
        return f"{minutes:02d}:{seconds:02d}"

    def toggle_pause(self):
        """Toggle pause/resume."""
        if self.paused:
            self.paused_time += time.time() - self.pause_start
            self.paused = False
        else:
            self.pause_start = time.time()
            self.paused = True

    def place_number(self, row: int, col: int, num: int) -> bool:
        """
        Place a number on the board. Returns True if successful.
        In hardcore mode, if the move is wrong, game_over is set.
        """
        if self.completed or self.game_over:
            return False
        if row < 0 or row > 8 or col < 0 or col > 8:
            return False
        if num < 1 or num > 9:
            return False  # Invalid number
        if self.given_cells[row][col]:
            return False  # Cannot change given cells

        old_val = self.board[row][col]
        if old_val == num:
            return False  # Same value, no change

        # Check if this is a valid move
        if self.hardcore:
            if self.solution and self.solution[row][col] != num:
                # Wrong move in hardcore mode - game over
                self.board[row][col] = num
                self.game_over = True
                return True

        # Save to undo stack
        self.undo_stack.append((row, col, old_val))

        self.board[row][col] = num

        # Clear error state for this cell
        self.error_cells = [(r, c) for r, c in self.error_cells if not (r == row and c == col)]

        # Check for errors
        self._update_errors()

        # Check completion
        if self._check_completion():
            self.completed = True

        return True

    def undo(self) -> bool:
        """Undo the last move. Returns True if successful."""
        if not self.undo_stack:
            return False
        row, col, old_val = self.undo_stack.pop()
        if not self.given_cells[row][col]:
            self.board[row][col] = old_val
        self._update_errors()
        self.completed = False
        self.game_over = False
        return True

    def hint(self) -> Optional[Tuple[int, int]]:
        """
        Reveal one correct cell. Finds an empty or wrong cell and fills it.
        Returns (row, col) of the hinted cell, or None if board is complete.
        """
        if self.completed or self.game_over:
            return None
        if self.solution is None:
            return None

        # Find a cell that is either empty or wrong
        for row in range(9):
            for col in range(9):
                if self.given_cells[row][col]:
                    continue
                if self.board[row][col] != self.solution[row][col]:
                    # Save to undo stack before changing
                    old_val = self.board[row][col]
                    self.undo_stack.append((row, col, old_val))
                    self.board[row][col] = self.solution[row][col]
                    self.hint_cells.append((row, col))
                    self._update_errors()
                    if self._check_completion():
                        self.completed = True
                    return (row, col)
        return None

    def erase(self, row: int, col: int) -> bool:
        """Erase a cell (set to 0). Returns True if successful."""
        if self.completed or self.game_over:
            return False
        if self.given_cells[row][col]:
            return False
        old_val = self.board[row][col]
        if old_val == 0:
            return False
        self.undo_stack.append((row, col, old_val))
        self.board[row][col] = 0
        self._update_errors()
        return True

    def _update_errors(self):
        """Update the list of error cells."""
        self.error_cells = []
        for row in range(9):
            for col in range(9):
                num = self.board[row][col]
                if num == 0:
                    continue
                # Temporarily clear and check
                self.board[row][col] = 0
                if not is_valid(self.board, row, col, num):
                    self.error_cells.append((row, col))
                self.board[row][col] = num

    def _check_completion(self) -> bool:
        """Check if the board is fully and correctly filled."""
        board_copy = [row[:] for row in self.board]
        return is_complete(board_copy)

    def get_score(self) -> int:
        """Calculate the score for the completed game."""
        if not self.completed:
            return 0
        multiplier = get_difficulty_multiplier(self.difficulty)
        elapsed = int(self.get_elapsed())
        points = multiplier * max(0, 1000 - elapsed)
        return points

    def to_dict(self) -> Dict[str, Any]:
        """Serialize game state to a dictionary for saving."""
        return {
            "difficulty": self.difficulty,
            "puzzle": self.puzzle,
            "board": self.board,
            "cursor_row": self.cursor_row,
            "cursor_col": self.cursor_col,
            "start_time": self.start_time,
            "paused_time": self.paused_time,
            "paused": self.paused,
            "undo_stack": self.undo_stack,
            "given_cells": self.given_cells,
            "hint_cells": self.hint_cells,
            "hardcore": self.hardcore,
            "player_name": self.player_name,
            "input_mode": self.input_mode,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "GameState":
        """Restore game state from a dictionary."""
        state = cls.__new__(cls)
        state.difficulty = data["difficulty"]
        state.puzzle = data["puzzle"]
        state.board = data["board"]
        state.solution = None
        state.cursor_row = data.get("cursor_row", 0)
        state.cursor_col = data.get("cursor_col", 0)
        state.start_time = data.get("start_time", time.time())
        state.paused_time = data.get("paused_time", 0.0)
        state.paused = data.get("paused", False)
        state.pause_start = 0.0
        state.completed = False
        state.game_over = False
        state.undo_stack = [(t[0], t[1], t[2]) for t in data.get("undo_stack", [])]
        state.given_cells = data.get("given_cells", [[False]*9 for _ in range(9)])
        state.hint_cells = [(t[0], t[1]) for t in data.get("hint_cells", [])]
        state.error_cells = []
        state.input_mode = data.get("input_mode", "cursor")
        state.coord_buffer = ""
        state.hardcore = data.get("hardcore", False)
        state.player_name = data.get("player_name", "")
        state._compute_solution()
        state._update_errors()
        if state._check_completion():
            state.completed = True
        return state


# ─── Score Management ────────────────────────────────────────────────────────

def load_scores() -> List[Dict[str, Any]]:
    """Load high scores from scores.json."""
    if not os.path.exists(SCORES_FILE):
        return []
    try:
        with open(SCORES_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, IOError):
        return []


def save_scores(scores: List[Dict[str, Any]]):
    """Save high scores to scores.json, sorted by score descending."""
    scores.sort(key=lambda s: s["score"], reverse=True)
    with open(SCORES_FILE, "w", encoding="utf-8") as f:
        json.dump(scores, f, ensure_ascii=False, indent=2)


def add_score(name: str, difficulty: str, score: int, elapsed: int):
    """Add a score entry and save."""
    scores = load_scores()
    scores.append({
        "name": name,
        "difficulty": difficulty,
        "difficulty_cn": DIFFICULTY_NAMES.get(difficulty, difficulty),
        "score": score,
        "time": elapsed,
        "time_str": f"{elapsed // 60:02d}:{elapsed % 60:02d}",
        "date": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
    })
    save_scores(scores)


# ─── Save/Load Game ──────────────────────────────────────────────────────────

def save_game(state: GameState) -> bool:
    """Save game state to file. Returns True on success."""
    try:
        data = state.to_dict()
        with open(SAVE_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return True
    except (IOError, TypeError):
        return False


def load_game() -> Optional[GameState]:
    """Load game state from file. Returns None if no save exists."""
    if not os.path.exists(SAVE_FILE):
        return None
    try:
        with open(SAVE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return GameState.from_dict(data)
    except (json.JSONDecodeError, IOError, KeyError):
        return None


def delete_save():
    """Delete the save file."""
    if os.path.exists(SAVE_FILE):
        os.remove(SAVE_FILE)


# ─── Curses UI ───────────────────────────────────────────────────────────────

def init_colors():
    """Initialize curses color pairs."""
    curses.init_pair(COLOR_TITLE, curses.COLOR_CYAN, curses.COLOR_BLACK)
    curses.init_pair(COLOR_BOARD, curses.COLOR_WHITE, curses.COLOR_BLACK)
    curses.init_pair(COLOR_GIVEN, curses.COLOR_YELLOW, curses.COLOR_BLACK)
    curses.init_pair(COLOR_USER, curses.COLOR_GREEN, curses.COLOR_BLACK)
    curses.init_pair(COLOR_CURSOR, curses.COLOR_BLACK, curses.COLOR_WHITE)
    curses.init_pair(COLOR_HIGHLIGHT, curses.COLOR_WHITE, curses.COLOR_BLUE)
    curses.init_pair(COLOR_SAME_NUM, curses.COLOR_WHITE, curses.COLOR_CYAN)
    curses.init_pair(COLOR_ERROR, curses.COLOR_RED, curses.COLOR_BLACK)
    curses.init_pair(COLOR_MENU, curses.COLOR_WHITE, curses.COLOR_BLACK)
    curses.init_pair(COLOR_MENU_SEL, curses.COLOR_BLACK, curses.COLOR_GREEN)
    curses.init_pair(COLOR_INFO, curses.COLOR_MAGENTA, curses.COLOR_BLACK)
    curses.init_pair(COLOR_TIMER, curses.COLOR_RED, curses.COLOR_BLACK)
    curses.init_pair(COLOR_HINT, curses.COLOR_BLACK, curses.COLOR_YELLOW)
    curses.init_pair(COLOR_HEADER, curses.COLOR_BLACK, curses.COLOR_CYAN)


def draw_title_bar(stdscr, state: GameState):
    """Draw the top title bar with game name and timer."""
    h, w = stdscr.getmaxyx()
    title = " 数独 Sudoku "
    diff_str = DIFFICULTY_NAMES.get(state.difficulty, state.difficulty)
    if state.hardcore:
        diff_str += " [硬核模式]"

    timer_str = state.get_elapsed_str()
    if state.paused:
        timer_str += " [暂停]"

    status = ""
    if state.completed:
        status = " [完成!]"
    elif state.game_over:
        status = " [游戏结束!]"

    bar_text = f" {title} | 难度: {diff_str}{status} "
    right_text = f" 计时: {timer_str} "

    # Clear the line
    try:
        stdscr.addstr(0, 0, " " * (w - 1), curses.color_pair(COLOR_HEADER))
        stdscr.addstr(0, 0, bar_text, curses.color_pair(COLOR_HEADER) | curses.A_BOLD)
        stdscr.addstr(0, max(0, w - len(right_text) - 1), right_text, curses.color_pair(COLOR_HEADER) | curses.A_BOLD)
    except curses.error:
        pass


def draw_board(stdscr, state: GameState, offset_y: int, offset_x: int):
    """Draw the Sudoku board with grid lines and cell values."""
    board = state.board
    cursor_r, cursor_c = state.cursor_row, state.cursor_col

    # Determine which cells to highlight
    highlight_rows = {cursor_r}
    highlight_cols = {cursor_c}
    highlight_box = {((cursor_r // 3) * 3 + r, (cursor_c // 3) * 3 + c)
                     for r in range(3) for c in range(3)}

    # Get the number at cursor for same-number highlighting
    cursor_num = board[cursor_r][cursor_c]

    for row in range(9):
        for col in range(9):
            # Calculate screen position
            # Each cell is 3 characters wide: " X " with borders
            screen_y = offset_y + row * 2
            screen_x = offset_x + col * 4

            num = board[row][col]
            is_cursor = (row == cursor_r and col == cursor_c)
            is_given = state.given_cells[row][col]
            is_error = (row, col) in state.error_cells
            is_hint = (row, col) in state.hint_cells
            is_same_num = (cursor_num != 0 and num == cursor_num and not is_cursor)
            is_highlight = (row in highlight_rows or col in highlight_cols or
                           (row // 3 == cursor_r // 3 and col // 3 == cursor_c // 3))

            # Determine color pair
            if is_cursor:
                color = COLOR_CURSOR
            elif is_error:
                color = COLOR_ERROR
            elif is_hint:
                color = COLOR_HINT
            elif is_same_num:
                color = COLOR_SAME_NUM
            elif is_highlight and not is_given and num != 0:
                color = COLOR_SAME_NUM
            elif is_given:
                color = COLOR_GIVEN
            else:
                color = COLOR_BOARD

            # Draw the cell
            cell_str = f" {num} " if num != 0 else " . "
            attr = curses.color_pair(color)
            if is_given:
                attr |= curses.A_BOLD

            try:
                stdscr.addstr(screen_y, screen_x, cell_str, attr)
            except curses.error:
                pass

    # Draw grid lines (horizontal)
    for row in range(10):
        screen_y = offset_y + row * 2 - 1
        if screen_y < 0:
            continue
        line = ""
        for col in range(9):
            screen_x = offset_x + col * 4
            if row % 3 == 0:
                line += "+---"
            else:
                line += "|   "
        line += "+" if row % 3 == 0 else "|"
        try:
            stdscr.addstr(screen_y, offset_x, line, curses.color_pair(COLOR_BOARD))
        except curses.error:
            pass

    # Draw bottom border
    bottom_y = offset_y + 17
    bottom_line = "+" + "---+" * 9
    try:
        stdscr.addstr(bottom_y, offset_x, bottom_line, curses.color_pair(COLOR_BOARD))
    except curses.error:
        pass


def draw_side_panel(stdscr, state: GameState, offset_y: int, offset_x: int):
    """Draw the side panel with remaining numbers info."""
    board = state.board
    r, c = state.cursor_row, state.cursor_col

    # Row remaining
    row_remaining = get_row_remaining(board, r)
    # Col remaining
    col_remaining = get_col_remaining(board, c)
    # Box remaining
    box_remaining = get_box_remaining(board, r, c)

    try:
        y = offset_y
        x = offset_x

        stdscr.addstr(y, x, "─" * 20, curses.color_pair(COLOR_INFO))
        y += 1
        stdscr.addstr(y, x, f" 选中: 行{r+1} 列{c+1}", curses.color_pair(COLOR_INFO))
        y += 1
        stdscr.addstr(y, x, f" 宫: {r//3+1},{c//3+1}", curses.color_pair(COLOR_INFO))
        y += 1
        stdscr.addstr(y, x, "─" * 20, curses.color_pair(COLOR_INFO))
        y += 1

        stdscr.addstr(y, x, " 行剩余:", curses.color_pair(COLOR_INFO))
        y += 1
        rem_str = " ".join(str(n) for n in row_remaining)
        stdscr.addstr(y, x, f"  {rem_str}", curses.color_pair(COLOR_BOARD))
        y += 1

        stdscr.addstr(y, x, " 列剩余:", curses.color_pair(COLOR_INFO))
        y += 1
        rem_str = " ".join(str(n) for n in col_remaining)
        stdscr.addstr(y, x, f"  {rem_str}", curses.color_pair(COLOR_BOARD))
        y += 1

        stdscr.addstr(y, x, " 宫剩余:", curses.color_pair(COLOR_INFO))
        y += 1
        rem_str = " ".join(str(n) for n in box_remaining)
        stdscr.addstr(y, x, f"  {rem_str}", curses.color_pair(COLOR_BOARD))
        y += 1

        stdscr.addstr(y, x, "─" * 20, curses.color_pair(COLOR_INFO))
        y += 1

        # Input mode indicator
        mode_str = "坐标模式" if state.input_mode == "coordinate" else "光标模式"
        stdscr.addstr(y, x, f" 模式: {mode_str}", curses.color_pair(COLOR_INFO))
        y += 1

        if state.input_mode == "coordinate" and state.coord_buffer:
            stdscr.addstr(y, x, f" 输入: {state.coord_buffer}", curses.color_pair(COLOR_USER))
            y += 1

        y += 1
        stdscr.addstr(y, x, "─" * 20, curses.color_pair(COLOR_INFO))
        y += 1

        # Undo count
        stdscr.addstr(y, x, f" 可撤销: {len(state.undo_stack)}", curses.color_pair(COLOR_INFO))
        y += 1

        # Error count
        err_count = len(state.error_cells)
        if err_count > 0:
            stdscr.addstr(y, x, f" 错误: {err_count}", curses.color_pair(COLOR_ERROR) | curses.A_BOLD)
        else:
            stdscr.addstr(y, x, " 错误: 0", curses.color_pair(COLOR_INFO))

    except curses.error:
        pass


def draw_controls_legend(stdscr, h: int, w: int):
    """Draw the bottom controls legend."""
    legend = (
        " [方向键/WASD]移动  [Enter]确认  [1-9]输入  [N]新游戏  [S]保存  [L]加载  "
        "[P]暂停  [U]撤销  [H]提示  [E]擦除  [Q]退出  [Tab]切换模式 "
    )
    try:
        stdscr.addstr(h - 1, 0, " " * (w - 1), curses.color_pair(COLOR_HEADER))
        stdscr.addstr(h - 1, 0, legend[:w-1], curses.color_pair(COLOR_HEADER))
    except curses.error:
        pass


def draw_game_screen(stdscr, state: GameState):
    """Draw the complete game screen."""
    stdscr.clear()
    h, w = stdscr.getmaxyx()

    # Title bar
    draw_title_bar(stdscr, state)

    # Board position
    board_offset_y = 2
    board_offset_x = 2

    # Draw board
    draw_board(stdscr, state, board_offset_y, board_offset_x)

    # Side panel
    side_x = board_offset_x + 9 * 4 + 4
    draw_side_panel(stdscr, state, board_offset_y, side_x)

    # Controls legend
    draw_controls_legend(stdscr, h, w)

    # Pause overlay
    if state.paused:
        pause_text = " [ 游戏暂停 ] "
        px = max(0, (w - len(pause_text)) // 2)
        py = h // 2
        try:
            stdscr.addstr(py, px, pause_text, curses.color_pair(COLOR_TITLE) | curses.A_BOLD)
        except curses.error:
            pass

    # Game over overlay
    if state.game_over:
        go_text = " [ 游戏结束！按任意键返回菜单 ] "
        px = max(0, (w - len(go_text)) // 2)
        py = h // 2
        try:
            stdscr.addstr(py, px, go_text, curses.color_pair(COLOR_ERROR) | curses.A_BOLD)
        except curses.error:
            pass

    stdscr.refresh()


def draw_menu(stdscr, items: List[str], selected: int, title: str) -> int:
    """
    Draw a menu and return the selected index.
    Returns -1 if user wants to go back.
    """
    h, w = stdscr.getmaxyx()
    stdscr.clear()

    # Title
    title_y = 2
    title_x = max(0, (w - len(title)) // 2)
    try:
        stdscr.addstr(title_y, title_x, title, curses.color_pair(COLOR_TITLE) | curses.A_BOLD)
    except curses.error:
        pass

    # Menu items
    start_y = 5
    for i, item in enumerate(items):
        y = start_y + i * 2
        x = max(0, (w - len(item)) // 2)
        if i == selected:
            try:
                stdscr.addstr(y, x, f" ▸ {item} ", curses.color_pair(COLOR_MENU_SEL) | curses.A_BOLD)
            except curses.error:
                pass
        else:
            try:
                stdscr.addstr(y, x, f"   {item}  ", curses.color_pair(COLOR_MENU))
            except curses.error:
                pass

    # Footer
    footer = " ↑↓ 选择  Enter 确认  Q 返回 "
    try:
        stdscr.addstr(h - 2, max(0, (w - len(footer)) // 2), footer, curses.color_pair(COLOR_INFO))
    except curses.error:
        pass

    stdscr.refresh()

    # Handle input
    key = stdscr.getch()
    if key == curses.KEY_UP or key == ord('w') or key == ord('W'):
        return (selected - 1) % len(items)
    elif key == curses.KEY_DOWN or key == ord('s') or key == ord('S'):
        return (selected + 1) % len(items)
    elif key == ord('\n') or key == ord('\r') or key == ord(' '):
        return selected  # Confirm selection
    elif key == ord('q') or key == ord('Q') or key == 27:  # ESC
        return -1  # Go back
    else:
        return selected  # No change


def show_high_scores(stdscr):
    """Display the high scores screen."""
    scores = load_scores()

    while True:
        stdscr.clear()
        h, w = stdscr.getmaxyx()

        title = " 🏆 高分榜 TOP 10 🏆 "
        try:
            stdscr.addstr(2, max(0, (w - len(title)) // 2), title, curses.color_pair(COLOR_TITLE) | curses.A_BOLD)
        except curses.error:
            pass

        if not scores:
            try:
                stdscr.addstr(5, max(0, (w - 20) // 2), "暂无记录", curses.color_pair(COLOR_INFO))
            except curses.error:
                pass
        else:
            # Header
            header = f"{'排名':<6}{'姓名':<12}{'难度':<10}{'分数':<8}{'用时':<8}{'日期':<16}"
            try:
                stdscr.addstr(4, max(0, (w - len(header)) // 2), header, curses.color_pair(COLOR_INFO) | curses.A_BOLD)
            except curses.error:
                pass

            # Draw separator
            try:
                stdscr.addstr(5, 0, "─" * w, curses.color_pair(COLOR_BOARD))
            except curses.error:
                pass

            # Top 10 scores
            for i, s in enumerate(scores[:10]):
                y = 6 + i
                rank = i + 1
                name = s.get("name", "未知")[:10]
                diff = s.get("difficulty_cn", s.get("difficulty", "未知"))
                score = s.get("score", 0)
                time_str = s.get("time_str", "00:00")
                date = s.get("date", "未知")

                line = f" #{rank:<2}   {name:<12} {diff:<10} {score:<8} {time_str:<8} {date:<16} "
                color = COLOR_TITLE if rank == 1 else COLOR_BOARD
                try:
                    stdscr.addstr(y, max(0, (w - len(line)) // 2), line, curses.color_pair(color))
                except curses.error:
                    pass

        # Footer
        footer = " 按 Q 或 ESC 返回菜单 "
        try:
            stdscr.addstr(h - 2, max(0, (w - len(footer)) // 2), footer, curses.color_pair(COLOR_INFO))
        except curses.error:
            pass

        stdscr.refresh()
        key = stdscr.getch()
        if key == ord('q') or key == ord('Q') or key == 27:
            break


def show_help(stdscr):
    """Display the help/instructions screen."""
    while True:
        stdscr.clear()
        h, w = stdscr.getmaxyx()

        help_lines = [
            "📖 数独游戏帮助",
            "",
            "基本规则:",
            "  在 9×9 的格子中填入数字 1-9，使得每行、每列和每个 3×3 宫格内",
            "  数字不重复。",
            "",
            "操作方式:",
            "  【光标模式】方向键/WASD 移动光标，数字键 1-9 填入数字",
            "  【坐标模式】按 Tab 切换，输入格式如 A1=5 (列行=数字)",
            "  Enter 键确认选择",
            "",
            "快捷键:",
            "  N - 新游戏          S - 保存游戏",
            "  L - 加载游戏        Q - 退出游戏",
            "  P - 暂停/继续       U - 撤销上一步",
            "  H - 提示(显示一个正确答案)",
            "  E - 擦除当前格      Tab - 切换输入模式",
            "",
            "难度说明:",
            "  简单 - 36 个提示数字    中等 - 30 个提示数字",
            "  困难 - 24 个提示数字",
            "",
            "硬核模式:",
            "  在硬核模式下，填错数字游戏立即结束！",
            "",
            "计分规则:",
            "  分数 = 难度系数 × (1000 - 用时秒数)",
            "  简单 ×1  中等 ×2  困难 ×3",
            "",
            "按 Q 或 ESC 返回菜单",
        ]

        for i, line in enumerate(help_lines):
            try:
                x = max(0, (w - len(line)) // 2)
                if line.startswith("📖"):
                    stdscr.addstr(i, x, line, curses.color_pair(COLOR_TITLE) | curses.A_BOLD)
                elif line.startswith("  【"):
                    stdscr.addstr(i, x, line, curses.color_pair(COLOR_USER))
                elif line.startswith("  N") or line.startswith("  P") or line.startswith("  H"):
                    stdscr.addstr(i, x, line, curses.color_pair(COLOR_SAME_NUM))
                else:
                    stdscr.addstr(i, x, line, curses.color_pair(COLOR_BOARD))
            except curses.error:
                pass

        stdscr.refresh()
        key = stdscr.getch()
        if key == ord('q') or key == ord('Q') or key == 27:
            break


def show_congratulations(stdscr, state: GameState):
    """Display the congratulations screen and handle score entry."""
    score = state.get_score()
    elapsed = int(state.get_elapsed())
    diff_cn = DIFFICULTY_NAMES.get(state.difficulty, state.difficulty)

    name = ""
    name_entered = False

    while True:
        stdscr.clear()
        h, w = stdscr.getmaxyx()

        # Title
        congrats_lines = [
            "🎉🎉🎉 恭喜完成！ 🎉🎉🎉",
            "",
            f"难度: {diff_cn}",
            f"用时: {elapsed // 60:02d}:{elapsed % 60:02d}",
            f"得分: {score}",
        ]

        for i, line in enumerate(congrats_lines):
            try:
                x = max(0, (w - len(line)) // 2)
                if "恭喜" in line:
                    stdscr.addstr(2 + i, x, line, curses.color_pair(COLOR_TITLE) | curses.A_BOLD)
                else:
                    stdscr.addstr(2 + i, x, line, curses.color_pair(COLOR_BOARD))
            except curses.error:
                pass

        if not name_entered:
            prompt = "请输入你的名字 (按 Enter 确认): "
            try:
                stdscr.addstr(10, max(0, (w - len(prompt)) // 2), prompt, curses.color_pair(COLOR_INFO))
            except curses.error:
                pass

            # Name input
            curses.echo()
            try:
                name = stdscr.getstr(11, max(0, (w - 20) // 2), 15).decode("utf-8")
            except Exception:
                name = ""
            curses.noecho()

            if not name:
                name = "玩家"

            add_score(name, state.difficulty, score, elapsed)
            name_entered = True
            delete_save()
        else:
            saved_msg = f"成绩已保存！{name} - {score}分"
            try:
                stdscr.addstr(12, max(0, (w - len(saved_msg)) // 2), saved_msg, curses.color_pair(COLOR_USER))
            except curses.error:
                pass

            footer = " 按 Q 返回菜单  按 H 查看高分榜 "
            try:
                stdscr.addstr(h - 2, max(0, (w - len(footer)) // 2), footer, curses.color_pair(COLOR_INFO))
            except curses.error:
                pass

            stdscr.refresh()
            key = stdscr.getch()
            if key == ord('q') or key == ord('Q') or key == 27:
                break
            elif key == ord('h') or key == ord('H'):
                show_high_scores(stdscr)


def show_game_over_screen(stdscr, state: GameState):
    """Display the game over screen for hardcore mode."""
    while True:
        stdscr.clear()
        h, w = stdscr.getmaxyx()

        lines = [
            "💀 游戏结束！ 💀",
            "",
            "硬核模式下填错了数字！",
            f"难度: {DIFFICULTY_NAMES.get(state.difficulty, state.difficulty)}",
            f"用时: {state.get_elapsed_str()}",
        ]

        for i, line in enumerate(lines):
            try:
                x = max(0, (w - len(line)) // 2)
                if "游戏结束" in line:
                    stdscr.addstr(2 + i, x, line, curses.color_pair(COLOR_ERROR) | curses.A_BOLD)
                else:
                    stdscr.addstr(2 + i, x, line, curses.color_pair(COLOR_BOARD))
            except curses.error:
                pass

        footer = " 按 Q 返回菜单 "
        try:
            stdscr.addstr(h - 2, max(0, (w - len(footer)) // 2), footer, curses.color_pair(COLOR_INFO))
        except curses.error:
            pass

        stdscr.refresh()
        key = stdscr.getch()
        if key == ord('q') or key == ord('Q') or key == 27:
            break


def handle_game_input(stdscr, state: GameState) -> Optional[str]:
    """
    Handle keyboard input during gameplay.
    Returns an action string if a global action is triggered, None otherwise.
    """
    key = stdscr.getch()

    if state.game_over:
        return "game_over"

    if state.paused:
        if key == ord('p') or key == ord('P'):
            state.toggle_pause()
        return None

    if state.completed:
        return "completed"

    # ─── Global shortcuts ────────────────────────────────────────────────
    if key == ord('n') or key == ord('N'):
        return "new_game"
    elif key == ord('s') or key == ord('S'):
        save_game(state)
        return "saved"
    elif key == ord('l') or key == ord('L'):
        return "load_game"
    elif key == ord('q') or key == ord('Q'):
        return "quit"
    elif key == ord('p') or key == ord('P'):
        state.toggle_pause()
        return None
    elif key == ord('u') or key == ord('U'):
        state.undo()
        return None
    elif key == ord('h') or key == ord('H'):
        state.hint()
        return None
    elif key == ord('e') or key == ord('E'):
        state.erase(state.cursor_row, state.cursor_col)
        return None
    elif key == ord('\t'):  # Tab
        state.input_mode = "coordinate" if state.input_mode == "cursor" else "cursor"
        state.coord_buffer = ""
        return None

    # ─── Cursor mode ────────────────────────────────────────────────────
    if state.input_mode == "cursor":
        # Arrow keys / WASD navigation
        if key == curses.KEY_UP or key == ord('w') or key == ord('W'):
            state.cursor_row = max(0, state.cursor_row - 1)
        elif key == curses.KEY_DOWN or key == ord('s') or key == ord('S'):
            state.cursor_row = min(8, state.cursor_row + 1)
        elif key == curses.KEY_LEFT or key == ord('a') or key == ord('A'):
            state.cursor_col = max(0, state.cursor_col - 1)
        elif key == curses.KEY_RIGHT or key == ord('d') or key == ord('D'):
            state.cursor_col = min(8, state.cursor_col + 1)
        elif ord('1') <= key <= ord('9'):
            num = key - ord('0')
            state.place_number(state.cursor_row, state.cursor_col, num)
        elif key == ord('0') or key == ord('.'):
            state.erase(state.cursor_row, state.cursor_col)
        elif key == ord('\n') or key == ord('\r'):
            # Enter - select cell (already selected by cursor)
            pass

    # ─── Coordinate input mode ──────────────────────────────────────────
    elif state.input_mode == "coordinate":
        if key == ord('\n') or key == ord('\r'):
            # Parse coordinate input like "A1=5" or "a1=5"
            buf = state.coord_buffer.strip().upper()
            state.coord_buffer = ""
            if '=' in buf:
                coord_part, num_part = buf.split('=', 1)
                coord_part = coord_part.strip()
                num_part = num_part.strip()
                # Validate: coord must be 2-3 chars (e.g., "A1" or "A10"), num must be single digit 1-9
                if len(coord_part) >= 2 and len(num_part) == 1 and num_part.isdigit():
                    col_char = coord_part[0]
                    row_part = coord_part[1:]
                    # Row must be 1-9 (single or double digit, no leading zeros)
                    if 'A' <= col_char <= 'I' and row_part.isdigit() and len(row_part) <= 2:
                        col = ord(col_char) - ord('A')
                        row = int(row_part) - 1
                        num = int(num_part)
                        if 0 <= row <= 8 and 0 <= col <= 8 and 1 <= num <= 9:
                            state.place_number(row, col, num)
                            state.cursor_row = row
                            state.cursor_col = col
        elif key == 27:  # ESC
            state.coord_buffer = ""
        elif key == ord('\t'):
            state.input_mode = "cursor"
            state.coord_buffer = ""
        elif key == ord('\b') or key == 127 or key == curses.KEY_BACKSPACE:
            state.coord_buffer = state.coord_buffer[:-1]
        elif 32 <= key <= 126:  # Printable characters
            char = chr(key)
            if char.isalnum() or char in '=-':
                state.coord_buffer += char

    return None


# ─── Main Game Loop ──────────────────────────────────────────────────────────

def run_game(stdscr, state: GameState):
    """Run the main game loop."""
    curses.curs_set(0)  # Hide cursor
    stdscr.nodelay(1)   # Non-blocking getch for timer updates
    stdscr.timeout(200) # 200ms refresh rate

    while True:
        # Check for completion
        if state.completed:
            show_congratulations(stdscr, state)
            return "menu"

        if state.game_over:
            show_game_over_screen(stdscr, state)
            return "menu"

        # Draw the game screen
        draw_game_screen(stdscr, state)

        # Handle input
        action = handle_game_input(stdscr, state)

        if action == "new_game":
            return "new_game"
        elif action == "load_game":
            return "load_game"
        elif action == "quit":
            # Auto-save on exit
            if not state.completed and not state.game_over:
                save_game(state)
            return "quit"
        elif action == "saved":
            # Show save confirmation briefly
            h, w = stdscr.getmaxyx()
            try:
                msg = " 游戏已保存！ "
                stdscr.addstr(h // 2, max(0, (w - len(msg)) // 2), msg,
                              curses.color_pair(COLOR_USER) | curses.A_BOLD)
                stdscr.refresh()
            except curses.error:
                pass
            curses.napms(1000)
        elif action == "completed":
            show_congratulations(stdscr, state)
            return "menu"
        elif action == "game_over":
            show_game_over_screen(stdscr, state)
            return "menu"


def run_menu(stdscr) -> Optional[Tuple[str, Optional[GameState]]]:
    """
    Run the main menu.
    Returns (action, game_state) where action is one of:
      "new_game", "resume", "quit"
    """
    menu_items = ["开始新游戏", "继续游戏", "高分榜", "帮助", "退出"]
    selected = 0
    has_save = os.path.exists(SAVE_FILE)

    while True:
        h, w = stdscr.getmaxyx()
        stdscr.clear()

        # Title
        title_lines = [
            "╔══════════════════════╗",
            "║      S U D O K U     ║",
            "║      数  独  游  戏    ║",
            "╚══════════════════════╝",
        ]
        for i, line in enumerate(title_lines):
            try:
                x = max(0, (w - len(line)) // 2)
                stdscr.addstr(1 + i, x, line, curses.color_pair(COLOR_TITLE) | curses.A_BOLD)
            except curses.error:
                pass

        # Menu items
        display_items = []
        for item in menu_items:
            if item == "继续游戏" and not has_save:
                display_items.append(f"{item} (无存档)")
            else:
                display_items.append(item)

        start_y = 7
        for i, item in enumerate(display_items):
            y = start_y + i * 2
            x = max(0, (w - len(item)) // 2)
            if i == selected:
                try:
                    stdscr.addstr(y, x - 2, "▸", curses.color_pair(COLOR_MENU_SEL) | curses.A_BOLD)
                    stdscr.addstr(y, x, item, curses.color_pair(COLOR_MENU_SEL) | curses.A_BOLD)
                except curses.error:
                    pass
            else:
                try:
                    stdscr.addstr(y, x, item, curses.color_pair(COLOR_MENU))
                except curses.error:
                    pass

        # Footer
        footer = " ↑↓ 选择  Enter 确认 "
        try:
            stdscr.addstr(h - 2, max(0, (w - len(footer)) // 2), footer, curses.color_pair(COLOR_INFO))
        except curses.error:
            pass

        stdscr.refresh()

        key = stdscr.getch()
        if key == curses.KEY_UP or key == ord('w') or key == ord('W'):
            selected = (selected - 1) % len(menu_items)
        elif key == curses.KEY_DOWN or key == ord('s') or key == ord('S'):
            selected = (selected + 1) % len(menu_items)
        elif key == ord('\n') or key == ord('\r') or key == ord(' '):
            if selected == 0:  # New Game
                return ("new_game", None)
            elif selected == 1:  # Resume
                if has_save:
                    loaded = load_game()
                    if loaded:
                        return ("resume", loaded)
                # If no save, treat as new game
                return ("new_game", None)
            elif selected == 2:  # High Scores
                show_high_scores(stdscr)
            elif selected == 3:  # Help
                show_help(stdscr)
            elif selected == 4:  # Quit
                return ("quit", None)
        elif key == ord('q') or key == ord('Q') or key == 27:
            return ("quit", None)


def run_difficulty_select(stdscr) -> Optional[str]:
    """Show difficulty selection screen. Returns difficulty key or None."""
    items = ["简单 (36个提示)", "中等 (30个提示)", "困难 (24个提示)"]
    selected = 0

    while True:
        h, w = stdscr.getmaxyx()
        stdscr.clear()

        title = " 选择难度 "
        try:
            stdscr.addstr(3, max(0, (w - len(title)) // 2), title,
                          curses.color_pair(COLOR_TITLE) | curses.A_BOLD)
        except curses.error:
            pass

        for i, item in enumerate(items):
            y = 6 + i * 2
            x = max(0, (w - len(item)) // 2)
            if i == selected:
                try:
                    stdscr.addstr(y, x - 2, "▸", curses.color_pair(COLOR_MENU_SEL) | curses.A_BOLD)
                    stdscr.addstr(y, x, item, curses.color_pair(COLOR_MENU_SEL) | curses.A_BOLD)
                except curses.error:
                    pass
            else:
                try:
                    stdscr.addstr(y, x, item, curses.color_pair(COLOR_MENU))
                except curses.error:
                    pass

        # Hardcore mode option
        footer = " ↑↓ 选择  Enter 确认  H 硬核模式 "
        try:
            stdscr.addstr(h - 2, max(0, (w - len(footer)) // 2), footer, curses.color_pair(COLOR_INFO))
        except curses.error:
            pass

        stdscr.refresh()

        key = stdscr.getch()
        if key == curses.KEY_UP or key == ord('w') or key == ord('W'):
            selected = (selected - 1) % len(items)
        elif key == curses.KEY_DOWN or key == ord('s') or key == ord('S'):
            selected = (selected + 1) % len(items)
        elif key == ord('\n') or key == ord('\r') or key == ord(' '):
            return DIFFICULTY_KEYS[selected]
        elif key == ord('h') or key == ord('H'):
            return f"hardcore_{DIFFICULTY_KEYS[selected]}"
        elif key == ord('q') or key == ord('Q') or key == 27:
            return None


def main(stdscr):
    """Main entry point for the curses application."""
    init_colors()
    curses.curs_set(0)

    state = None

    while True:
        result = run_menu(stdscr)
        if result is None:
            break

        action, loaded_state = result

        if action == "quit":
            break
        elif action == "new_game":
            diff_result = run_difficulty_select(stdscr)
            if diff_result is None:
                continue

            hardcore = False
            difficulty = diff_result
            if diff_result.startswith("hardcore_"):
                hardcore = True
                difficulty = diff_result[9:]

            state = GameState(difficulty)
            state.hardcore = hardcore
            delete_save()

            game_result = run_game(stdscr, state)
            if game_result == "quit":
                break
        elif action == "resume":
            state = loaded_state
            if state is None:
                continue
            game_result = run_game(stdscr, state)
            if game_result == "quit":
                break


def entry_point():
    """Entry point that wraps the curses main loop."""
    curses.wrapper(main)


if __name__ == "__main__":
    entry_point()
