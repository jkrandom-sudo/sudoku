"""
validator.py - Pure functions for Sudoku board validation.

This module has zero dependencies - no curses, no game state imports.
It is fully testable with plain pytest.
"""

from typing import List, Optional, Tuple

# Type alias: board is a 9x9 list of lists, 0 represents empty cell
Board = List[List[int]]


def is_valid(board: Board, row: int, col: int, num: int) -> bool:
    """
    Check if placing `num` at (row, col) is valid per Sudoku rules.

    Args:
        board: 9x9 Sudoku board (0 = empty).
        row: Row index (0-8).
        col: Column index (0-8).
        num: Number to place (1-9).

    Returns:
        True if the placement is valid, False otherwise.
    """
    # Check row
    for c in range(9):
        if board[row][c] == num:
            return False

    # Check column
    for r in range(9):
        if board[r][col] == num:
            return False

    # Check 3x3 box
    box_row_start = (row // 3) * 3
    box_col_start = (col // 3) * 3
    for r in range(box_row_start, box_row_start + 3):
        for c in range(box_col_start, box_col_start + 3):
            if board[r][c] == num:
                return False

    return True


def is_complete(board: Board) -> bool:
    """
    Check if the board is fully and correctly filled.

    Args:
        board: 9x9 Sudoku board.

    Returns:
        True if every cell is filled (no zeros) and all placements are valid.
    """
    for row in range(9):
        for col in range(9):
            num = board[row][col]
            if num == 0:
                return False
            # Temporarily clear cell to check validity of the placed number
            board[row][col] = 0
            valid = is_valid(board, row, col, num)
            board[row][col] = num
            if not valid:
                return False
    return True


def find_empty(board: Board) -> Optional[Tuple[int, int]]:
    """
    Find the first empty cell (value 0) on the board.

    Args:
        board: 9x9 Sudoku board.

    Returns:
        (row, col) tuple of the first empty cell, or None if board is full.
    """
    for row in range(9):
        for col in range(9):
            if board[row][col] == 0:
                return (row, col)
    return None


def get_candidates(board: Board, row: int, col: int) -> List[int]:
    """
    Get all valid numbers that can be placed at (row, col).

    Args:
        board: 9x9 Sudoku board.
        row: Row index (0-8).
        col: Column index (0-8).

    Returns:
        List of valid numbers (1-9) that can be placed at the given cell.
    """
    candidates = []
    for num in range(1, 10):
        if is_valid(board, row, col, num):
            candidates.append(num)
    return candidates


def get_row_remaining(board: Board, row: int) -> List[int]:
    """Get numbers not yet placed in the given row."""
    placed = {board[row][c] for c in range(9) if board[row][c] != 0}
    return [n for n in range(1, 10) if n not in placed]


def get_col_remaining(board: Board, col: int) -> List[int]:
    """Get numbers not yet placed in the given column."""
    placed = {board[r][col] for r in range(9) if board[r][col] != 0}
    return [n for n in range(1, 10) if n not in placed]


def get_box_remaining(board: Board, row: int, col: int) -> List[int]:
    """Get numbers not yet placed in the 3x3 box containing (row, col)."""
    box_row_start = (row // 3) * 3
    box_col_start = (col // 3) * 3
    placed = set()
    for r in range(box_row_start, box_row_start + 3):
        for c in range(box_col_start, box_col_start + 3):
            if board[r][c] != 0:
                placed.add(board[r][c])
    return [n for n in range(1, 10) if n not in placed]


def get_errors(board: Board) -> List[Tuple[int, int, int]]:
    """
    Find all cells that contain duplicate numbers.

    Returns:
        List of (row, col, num) tuples where the number violates Sudoku rules.
    """
    errors = []
    for row in range(9):
        for col in range(9):
            num = board[row][col]
            if num == 0:
                continue
            # Temporarily clear and check
            board[row][col] = 0
            if not is_valid(board, row, col, num):
                errors.append((row, col, num))
            board[row][col] = num
    return errors
