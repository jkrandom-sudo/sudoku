"""
generator.py - Pure functions for Sudoku puzzle generation and solving.

This module has zero dependencies - no curses, no game state imports.
It is fully testable with plain pytest.
"""

import random
from typing import List, Optional, Tuple

from validator import Board, is_valid, find_empty

# Difficulty levels: number of clues (given cells)
DIFFICULTY_CLUES = {
    "easy": 36,
    "medium": 30,
    "hard": 24,
}


def solve(board: Board) -> Optional[Board]:
    """
    Solve the Sudoku board in-place using backtracking.

    Args:
        board: 9x9 Sudoku board (0 = empty). Will be modified in-place.

    Returns:
        The solved board if a solution exists, None otherwise.
    """
    # Early validation: check if the initial board has any conflicts
    for row in range(9):
        for col in range(9):
            num = board[row][col]
            if num != 0:
                # Temporarily clear the cell and check validity
                board[row][col] = 0
                if not is_valid(board, row, col, num):
                    board[row][col] = num
                    return None  # Invalid board from the start
                board[row][col] = num

    empty = find_empty(board)
    if empty is None:
        return board  # Board is full, solution found

    row, col = empty

    for num in range(1, 10):
        if is_valid(board, row, col, num):
            board[row][col] = num
            if solve(board) is not None:
                return board
            board[row][col] = 0  # Backtrack

    return None  # No solution


def count_solutions(board: Board, limit: int = 2) -> int:
    """
    Count the number of solutions for a Sudoku board (up to `limit`).

    Args:
        board: 9x9 Sudoku board (0 = empty).
        limit: Maximum number of solutions to count (default 2).

    Returns:
        Number of solutions found (up to limit).
    """
    empty = find_empty(board)
    if empty is None:
        return 1  # Found a solution

    row, col = empty
    count = 0

    for num in range(1, 10):
        if is_valid(board, row, col, num):
            board[row][col] = num
            count += count_solutions(board, limit - count)
            board[row][col] = 0
            if count >= limit:
                break

    return count


def generate_complete_board() -> Board:
    """
    Generate a fully solved Sudoku board using randomized backtracking.

    Returns:
        A 9x9 board with all cells filled (1-9) following Sudoku rules.
    """
    board = [[0] * 9 for _ in range(9)]

    def _solve_random(b: Board) -> Optional[Board]:
        empty = find_empty(b)
        if empty is None:
            return b
        row, col = empty
        nums = list(range(1, 10))
        random.shuffle(nums)
        for num in nums:
            if is_valid(b, row, col, num):
                b[row][col] = num
                if _solve_random(b) is not None:
                    return b
                b[row][col] = 0
        return None

    result = _solve_random(board)
    if result is None:
        # Fallback: should not happen with correct algorithm
        return generate_complete_board()
    return result


def generate_puzzle(difficulty: str = "medium") -> Board:
    """
    Generate a Sudoku puzzle with the given difficulty.

    The generated puzzle has a unique solution.

    Args:
        difficulty: One of "easy", "medium", "hard".

    Returns:
        A 9x9 board with some cells filled (0 = empty cell to be solved).
    """
    if difficulty not in DIFFICULTY_CLUES:
        difficulty = "medium"

    target_clues = DIFFICULTY_CLUES[difficulty]

    # Start with a complete valid board
    solution = generate_complete_board()
    puzzle = [row[:] for row in solution]

    # Get all cell positions and shuffle them
    cells = [(r, c) for r in range(9) for c in range(9)]
    random.shuffle(cells)

    removed = 0
    total_cells = 81
    target_empty = total_cells - target_clues

    for row, col in cells:
        if removed >= target_empty:
            break

        backup = puzzle[row][col]
        puzzle[row][col] = 0

        # Check if the puzzle still has a unique solution
        test_board = [row[:] for row in puzzle]
        sol_count = count_solutions(test_board, limit=2)

        if sol_count == 1:
            # Unique solution maintained, keep it empty
            removed += 1
        else:
            # Removing this cell creates multiple solutions, restore it
            puzzle[row][col] = backup

    return puzzle


def get_difficulty_multiplier(difficulty: str) -> int:
    """Get the score multiplier for a given difficulty."""
    multipliers = {"easy": 1, "medium": 2, "hard": 3}
    return multipliers.get(difficulty, 1)
