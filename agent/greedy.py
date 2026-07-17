"""贪心 1-ply 智能体（Phase 1）。

对每个合法动作执行 search_step 前进一步，选择 evaluate 分数最大的动作。

cg 可用（生产/Docker）: cg.api 的 search_step 精确状态转移。
cg 不可用（mac/开发）: simulator.engine 的 search_step 近似。

设计:
  - 逐个评估每步，选择 evaluate 分数最大的动作（1-ply）。
  - 仅支持 maxCount==1（最常见情况）。多选时 fallback 到 default_select。
  - 含时间限制的 anytime 模式（超预算则返回 best-so-far）。
  - 异常时 raise，由调用方（main.py）执行 random fallback。
"""
from __future__ import annotations

import time
from agent.evaluate import evaluate
from agent.search_util import begin_root, default_select

# 单次决策的软时间上限（秒）
DECISION_BUDGET_S = 2.0
# 评估选项数上限（大分支时的保险）
MAX_OPTIONS = 40


def _get_search_funcs():
    """从 cg 或 simulator 获取搜索函数。"""
    try:
        from cg.api import (
            to_observation_class, search_step,
            search_end, search_release,
        )
        return to_observation_class, search_step, search_end, search_release
    except (ImportError, ModuleNotFoundError):
        from simulator.engine import (
            to_observation_class, search_step,
            search_end, search_release,
        )
        return to_observation_class, search_step, search_end, search_release


def choose(obs_dict: dict) -> list[int]:
    """贪心选择一步并返回。

    Args:
        obs_dict: 观测信息 dict（cg API 格式）

    Returns:
        list[int]: 所选动作的索引列表

    Raises:
        RuntimeError: 状态非法时（main.py 执行 fallback）
    """
    to_obs, search_step_fn, search_end_fn, search_release_fn = _get_search_funcs()

    o = to_obs(obs_dict)
    sel = o.select
    st = o.current

    if sel is None or st is None:
        raise RuntimeError("no selection state")

    options = sel.option or []
    n = len(options)
    if n == 0:
        return []

    # 强制单选立刻返回
    if n == 1 and sel.minCount >= 1 and sel.maxCount >= 1:
        return [0]

    # 多选不处理 → fallback
    if sel.maxCount != 1:
        raise RuntimeError("multi-select not handled in greedy")

    my = st.yourIndex
    deadline = time.monotonic() + DECISION_BUDGET_S

    # 候选: 各 option 单独 +（可选时）空选择
    cand: list[list[int]] = [[i] for i in range(min(n, MAX_OPTIONS))]
    if sel.minCount == 0:
        cand.append([])

    root = begin_root(o)
    best_sel: list[int] = cand[0]
    best_score = float("-inf")

    try:
        for c in cand:
            if time.monotonic() > deadline:
                break  # anytime: 返回 best-so-far

            child = search_step_fn(root.searchId, c)
            try:
                score = evaluate(child.observation.current, my)
            finally:
                search_release_fn(child.searchId)

            if score > best_score:
                best_score, best_sel = score, c
    finally:
        search_release_fn(root.searchId)
        search_end_fn()

    return best_sel
