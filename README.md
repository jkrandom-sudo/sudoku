# 数独 (Sudoku) - 控制台版

一个基于 Python curses 库的控制台数独游戏，支持三种难度、分数系统、自动保存等完整功能。

## 功能特性

- **三种难度**：简单 (Easy, 36 个提示数)、中等 (Medium, 30 个提示数)、困难 (Hard, 24 个提示数)
- **硬核模式**：一失误全盘皆输，适合高手挑战
- **完整 TUI 界面**：基于 curses 库，支持彩色高亮显示
- **键盘操作**：方向键或 WASD 移动光标，数字 1-9 输入
- **提示系统**：H 键显示一个正确数字
- **撤销功能**：U 键撤销上一步操作
- **暂停/继续**：P 键暂停计时
- **删除数字**：E 键清空当前单元格
- **自动保存**：游戏退出时自动保存进度
- **分数系统**：基于难度和完成时间计算分数，保存历史排名
- **高分榜**：显示前 10 名最高分

## 技术栈

- **语言**：Python 3.9+
- **界面**：curses (Unix TUI 标准库)
- **核心逻辑**：纯函数（validator.py, generator.py），无外部依赖
- **测试**：pytest（79 个单元测试）

## 快速开始

```bash
# 克隆仓库
git clone https://github.com/jkrandom-sudo/sudoku.git
cd sudoku

# 直接运行（无需安装）
python3 game.py
```

## 操作指南

| 按键 | 功能 |
|------|------|
| 方向键 / WASD | 移动光标选择单元格 |
| 数字键 1-9 | 在选中的单元格填入数字 |
| H | 提示（显示一个正确数字） |
| U | 撤销上一步操作 |
| E | 清除当前单元格 |
| P | 暂停/继续游戏 |
| N | 新游戏 |
| S | 保存游戏 |
| Q | 退出游戏 |
| Enter | 确认选择 |
| 坐标输入 | 输入如 `A1=5` 直接填入数字 |

## 项目结构

```
sudoku/
├── game.py          # 主程序 / TUI 界面 / 游戏循环
├── validator.py     # 数独验证逻辑（纯函数，可测试）
├── generator.py     # 谜题生成器（纯函数，可测试）
├── tests/
│   └── test_sudoku.py  # 79 个 pytest 测试用例
├── scores.json      # 高分榜（自动生成）
├── sudoku_save.json # 游戏存档（自动生成）
└── README.md
```

## 运行测试

```bash
python3 -m pytest tests/test_sudoku.py -v
```

## 评分规则

```
得分 = 难度系数 × (1000 - 完成用时秒数)
- 简单 (Easy):   系数 × 1
- 中等 (Medium): 系数 × 2
- 困难 (Hard):   系数 × 3
- 硬核模式:      系数额外 × 2
```

---

# Sudoku - Console Edition

A fully-featured console-based Sudoku game built with Python curses library.

## Features

- **3 Difficulty Levels**: Easy (36 clues), Medium (30 clues), Hard (24 clues)
- **Hardcore Mode**: Game over on first mistake
- **Full TUI**: Colored curses-based interface
- **Keyboard Controls**: Arrow keys / WASD to navigate, 1-9 to input
- **Hint System**: Press H to reveal a correct cell
- **Undo**: Press U to undo last move
- **Pause/Resume**: Press P to toggle
- **Auto-save**: Game state saved on exit
- **Score System**: Points based on difficulty and completion time
- **Leaderboard**: Top 10 high scores saved persistently

## Controls

| Key | Action |
|-----|--------|
| Arrow keys / WASD | Move cursor |
| 1-9 | Place number |
| H | Hint |
| U | Undo |
| E | Erase cell |
| P | Pause/Resume |
| N | New game |
| S | Save |
| Q | Quit |
| A1=5 | Coordinate input |

## Tech Stack

- **Language**: Python 3.9+
- **UI**: curses (Unix standard TUI library)
- **Core Logic**: Pure functions, zero dependencies
- **Tests**: pytest (79 unit tests)
