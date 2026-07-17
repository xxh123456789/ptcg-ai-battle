"""自回合确定搜索（Phase 2）— 滚动时域 beam 搜索。

结构要点（ADR-001/ADR-011）:
  自回合（除自己抽牌外）几乎是确定的 → 探索到回合结束为止的动作序列，
  选择使回合结束时的 evaluate 最大化的第一步动作。

方式:
  - 每次 select 调用时探索"当前位置→自回合结束"，beam 搜索。
  - 引擎每次 select 都调用 agent。每次重新探索 = 更稳健。
  - 自回合结束 = yourIndex != 自己 / result != -1 / select is None。
  - 叶子节点用 evaluate 评估（自回合后的己方视角局面）。对手回合不展开（v1）。

内存管理:
  - 叶子节点和 beam 外的子节点立刻 search_release。
  - 存活节点由 search_end() 统一释放。
  - 祖先节点不中途释放（避免子节点损坏）。

cg 可用/不可用均对应（与 cards.py 相同，通过 try/except 处理 import）。
"""
from __future__ import annotations

import time

from agent.evaluate import evaluate
from agent.search_util import begin_root, default_select
from agent.cards import get_dbs

BEAM = 6              # 各深度保留的序列数
MAX_DEPTH = 18        # 单回合内的最大步数
MAX_OPT = 24          # 单节点展开的选项上限
TIME_BUDGET_S = 1.5   # 单次决策的软时间上限（anytime）

# 对手回合 1-ply 展开（#1 opp_ply）
OPP_MAX_DEPTH = 12
OPP_MAX_OPT = 16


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


def choose(obs_dict: dict, ko: bool = False, pv: bool = False,
           opp_ply: bool = False) -> list[int]:
    """通过自回合 beam 搜索返回最佳第一步动作。

    Args:
        obs_dict: 观测信息 dict
        ko: True 时启用 v2 KO 项（精确弱点伤害）
        pv: True 时启用 v3 prize兑换价值
        opp_ply: True 时叶子节点追加对手回合 1-ply rollout（#1）

    Returns:
        list[int]: 最佳第一步动作
    """
    to_obs, search_step_fn, search_end_fn, search_release_fn = _get_search_funcs()

    o = to_obs(obs_dict)
    sel, st = o.select, o.current

    if sel is None or st is None:
        raise RuntimeError("no selection state")

    n = len(sel.option or [])
    if n == 0:
        return []

    # 强制单选立刻返回
    if n == 1 and sel.maxCount == 1 and sel.minCount >= 1:
        return [0]

    my = st.yourIndex
    card_db, atk_db = get_dbs() if (ko or pv) else (None, None)
    ev = (card_db, atk_db, ko, pv)
    deadline = time.monotonic() + TIME_BUDGET_S

    root = begin_root(o)

    try:
        best_first, _ = beam_search(
            root.searchId, o, my, ev, opp_ply, deadline,
            search_step_fn, search_release_fn,
        )
    finally:
        search_end_fn()

    if best_first is None:
        return [0]
    return best_first


def beam_search(root_sid, o, my, ev, opp_ply, deadline,
                search_step_fn, search_release_fn):
    """对单个 determinization 执行滚动时域 beam 搜索。

    Returns:
        (best_first, fa_scores)
        best_first = 最优序列的第一步动作（list[int]）
        fa_scores   = {tuple(first_action): best_score}
    """
    best_score = float("-inf")
    best_first = None
    fa_scores: dict[tuple, float] = {}

    def record(fa, score):
        k = tuple(fa)
        if score > fa_scores.get(k, float("-inf")):
            fa_scores[k] = score

    # frontier: (searchId, observation, first_action, depth)
    frontier = [(root_sid, o, None, 0)]
    depth = 0

    while frontier and depth < MAX_DEPTH and time.monotonic() < deadline:
        children = []  # (sid, obs, first_action, depth, heuristic)

        for sid, obs_node, first, d in frontier:
            snode = obs_node.select
            if snode is None:
                continue
            if time.monotonic() >= deadline:
                break

            if snode.maxCount == 1:
                branches = [
                    [i] for i in range(min(len(snode.option or []), MAX_OPT))
                ]
                if snode.minCount == 0:
                    branches.append([])
            else:
                branches = [default_select(snode)]

            for b in branches:
                child = search_step_fn(sid, b)
                cobs = child.observation
                cst = cobs.current
                csel = cobs.select
                fa = first if first is not None else b

                ended = (
                    (cst is not None and cst.result != -1)
                    or csel is None
                    or (cst is not None and cst.yourIndex != my)
                )

                if ended:
                    sc = _leaf_score(
                        child.searchId, cobs, my, ev, opp_ply, deadline,
                        search_step_fn, search_release_fn,
                    )
                    record(fa, sc)
                    if sc > best_score:
                        best_score, best_first = sc, fa
                    search_release_fn(child.searchId)
                else:
                    h = evaluate(cst, my, *ev)
                    children.append((child.searchId, cobs, fa, d + 1, h))

        # beam 剪枝
        children.sort(key=lambda x: x[4], reverse=True)
        keep = children[:BEAM]
        for c in children[BEAM:]:
            search_release_fn(c[0])

        # anytime: 中盘局面也更新第一步价值
        for c in keep:
            record(c[2], c[4])
            if c[4] > best_score:
                best_score, best_first = c[4], c[2]

        frontier = [(c[0], c[1], c[2], c[3]) for c in keep]
        depth += 1

    return best_first, fa_scores


def _leaf_score(sid, cobs, my, ev, opp_ply, deadline,
                search_step_fn, search_release_fn) -> float:
    """结束叶子节点评估。opp_ply=True 时展开对手最优反击后再评估。"""
    cst = cobs.current
    csel = cobs.select

    if cst is None:
        return float("-inf")

    # 终局或自回合 → 直接评估
    if not opp_ply or cst.result != -1 or csel is None or cst.yourIndex == my:
        return evaluate(cst, my, *ev)

    # 对手回合 → 对手最优反击 greedy rollout 后评估
    return _opp_rollout(sid, cobs, my, ev, deadline,
                        search_step_fn, search_release_fn)


def _has_active(state, idx) -> bool:
    """players[idx] 是否有 active 宝可梦。"""
    a = getattr(state.players[idx], "active", None) or []
    return len(a) > 0 and a[0] is not None


def _opp_rollout(sid, cobs, my, ev, deadline,
                 search_step_fn, search_release_fn) -> float:
    """叶子节点（对手回合开始）→ 展开对手最优反击 greedy rollout，
    从己方视角评估最终局面。

    - 对手节点 = 对手视角 evaluate 最大的 greedy 推进。
    - 回到己方回合且 active 健在时停止。
    - 中间节点逐步释放。
    """
    cur_sid = sid
    cur_obs = cobs
    card_db, atk_db, ko, pv = ev
    fallback = evaluate(cobs.current, my, *ev)

    try:
        for _ in range(OPP_MAX_DEPTH + 3):
            cst = cur_obs.current
            csel = cur_obs.select

            if cst is None:
                return fallback
            if cst.result != -1:
                return evaluate(cst, my, *ev)
            if cst.yourIndex == my and _has_active(cst, my):
                return evaluate(cst, my, *ev)
            if csel is None or time.monotonic() >= deadline:
                return evaluate(cst, my, *ev)

            # 当前回合玩家视角 greedy
            actor = cst.yourIndex
            if csel.maxCount == 1:
                branches = [
                    [i] for i in range(min(len(csel.option or []), OPP_MAX_OPT))
                ]
                if csel.minCount == 0:
                    branches.append([])
            else:
                branches = [default_select(csel)]

            best_h = float("-inf")
            best_child = None
            for b in branches:
                ch = search_step_fn(cur_sid, b)
                ch_cst = ch.observation.current
                h = (
                    evaluate(ch_cst, actor, *ev)
                    if ch_cst is not None
                    else float("-inf")
                )
                if h > best_h:
                    if best_child is not None:
                        search_release_fn(best_child.searchId)
                    best_h, best_child = h, ch
                else:
                    search_release_fn(ch.searchId)

            if best_child is None:
                return evaluate(cst, my, *ev)

            if cur_sid != sid:
                search_release_fn(cur_sid)

            cur_sid = best_child.searchId
            cur_obs = best_child.observation

        result = (
            evaluate(cur_obs.current, my, *ev)
            if cur_obs.current is not None
            else fallback
        )
    except Exception:
        result = fallback
    finally:
        if cur_sid != sid:
            search_release_fn(cur_sid)

    return result
