"""PTCG AI Battle — 提交入口点。

兼容 Kaggle 的 exec(code, env) 加载方式。

ADR-026 修复:
  Kaggle 在决策时从 sys.path 移除智能体目录。
  加载时绑定 choose，之后 sys.path 变化不影响搜索执行。

select=None → 牌组提交（返回 60 张）。
其他 → turn_search.choose 搜索。cg 不可用/greedy 失败时 safe random fallback。
"""
from __future__ import annotations

import os
import random
import sys
import traceback

# ---- 本地 / Kaggle 两种 import 均兼容 ----
try:
    from agent.deck_io import read_deck
except ImportError:
    from deck_io import read_deck  # type: ignore

# ---- ADR-026 fix: 固定智能体目录，加载时绑定 choose ----
try:
    _AGENT_DIR = os.path.dirname(
        os.path.abspath(
            sys.modules.get("agent.deck_io") or sys.modules.get("deck_io")
        ).__file__
    )
    if _AGENT_DIR and _AGENT_DIR not in sys.path:
        sys.path.insert(0, _AGENT_DIR)
except Exception:
    _AGENT_DIR = None

# 加载时绑定 choose 函数（cg 不可用→None→random fallback）
_CHOOSE = None
_CHOOSE_SOURCE = "none"
_IMPORT_EXC: BaseException | None = None

# 优先级: pimc > turn_search > greedy
for _src, _mod in [
    ("pimc", "agent.pimc"),
    ("turn_search", "agent.turn_search"),
    ("greedy", "agent.greedy"),
    ("pimc_flat", "pimc"),
    ("turn_search_flat", "turn_search"),
    ("greedy_flat", "greedy"),
]:
    try:
        _m = __import__(_mod, fromlist=["choose"])
        _CHOOSE = _m.choose
        _CHOOSE_SOURCE = _src
        break
    except Exception as _exc:
        if _IMPORT_EXC is None:
            _IMPORT_EXC = _exc
        continue

_diag_done = False


def _diag(stage: str, exc: BaseException | None) -> None:
    """仅首次 fallback 时向 stderr 输出根本原因。"""
    global _diag_done
    if _diag_done:
        return
    _diag_done = True
    try:
        print(
            f"[AGENT-FALLBACK] stage={stage} exc={exc!r}",
            file=sys.stderr, flush=True,
        )
        traceback.print_exc()
        print(
            f"[AGENT-DIAG] python={sys.version.split()[0]} "
            f"choose_source={_CHOOSE_SOURCE} agent_dir={_AGENT_DIR}",
            file=sys.stderr, flush=True,
        )
    except Exception:
        pass


def _safe_select(select: dict) -> list[int]:
    """从 select dict 返回合法的索引列表（无重复、无异常）。"""
    options = select.get("option") or []
    n = len(options)
    if n == 0:
        return []
    max_count = select.get("maxCount", 1)
    min_count = select.get("minCount", 0)
    if max_count is None:
        max_count = 1
    if min_count is None:
        min_count = 0
    count = max(0, min(max_count, n))
    if count < min_count:
        count = min(min_count, n)
    if count <= 0:
        return []
    return random.sample(range(n), count)


def agent(obs_dict: dict) -> list[int]:
    """PTCG AI Battle 的入口点。

    Args:
        obs_dict: 观测信息 dict
            - {"select": None} → 牌组选择
            - {"select": {...}, "current": {...}} → 动作选择

    Returns:
        list[int]: 选择结果。牌组选择时返回 60 张卡牌 ID 列表。
    """
    try:
        select = obs_dict.get("select") if isinstance(obs_dict, dict) else None

        # 牌组选择
        if select is None:
            return read_deck()

        # 动作选择
        if _CHOOSE is not None:
            try:
                return _CHOOSE(obs_dict)
            except Exception as e:
                _diag("choose", e)
                return _safe_select(select)

        # fallback
        _diag(
            "import",
            _IMPORT_EXC or RuntimeError("choose unavailable"),
        )
        return _safe_select(select)

    except Exception as e:
        _diag("outer", e)
        try:
            sel = obs_dict.get("select") if isinstance(obs_dict, dict) else None
            if sel is None:
                return read_deck()
            return [0] if sel.get("option") else []
        except Exception:
            return []


# ---- 自诊断 ----
if __name__ == "__main__":
    deck = agent({"select": None})
    assert len(deck) == 60, f"deck must be 60, got {len(deck)}"
    one = agent({
        "select": {"option": ["a", "b", "c"], "minCount": 1, "maxCount": 1}
    })
    assert len(one) == 1 and one[0] in (0, 1, 2), f"unexpected: {one}"
    assert agent({
        "select": {"option": [], "minCount": 0, "maxCount": 0}
    }) == []
    print(f"main.py smoke test passed. choose_source={_CHOOSE_SOURCE}")
