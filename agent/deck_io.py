"""deck.csv 加载。

提交时与 main.py 放在同一目录下。
Kaggle exec 环境下 __file__ 可能未定义，已做防护。
"""
from __future__ import annotations

import os

try:
    _HERE = os.path.dirname(os.path.abspath(__file__))
except NameError:  # exec 环境下没有 __file__
    _HERE = os.getcwd()


def read_deck() -> list[int]:
    """从 deck.csv 读取 60 张卡牌 ID 列表。

    搜索顺序: agent 目录 > 当前目录 > Kaggle 标准路径
    """
    for path in (
        os.path.join(_HERE, "deck.csv"),
        "deck.csv",
        "/kaggle_simulations/agent/deck.csv",
    ):
        if os.path.exists(path):
            with open(path) as f:
                return [int(line.strip()) for line in f if line.strip()][:60]
    return []
