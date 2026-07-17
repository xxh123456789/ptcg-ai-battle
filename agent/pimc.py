"""PIMC（Perfect-Information Monte-Carlo / determinized search）— Phase 3 本体。

将不完整信息分解为 K 个"对手 world（=archetype determinization）"，
在每个 world 中执行完全信息搜索（beam_search + opp_ply rollout），
**跨 world 平均第一步动作的价值**，选 argmax。

设计（ADR-025）:
  - belief 采样对手 archetype
  - 每个 world 执行 full-depth beam 搜索（opp_ply=True 固定）
  - 跨 world 平均第一步价值，取 argmax
  - 信念收敛时只有 1 world → 接近 base 速度

时间管理:
  - TIME_BUDGET 在 world 之间均分（anytime）
  - 超预算的 world 被跳过（仅减少样本数）
  - 总上限 MAX_TOTAL_S（≪ 600s/game bank）
"""
from __future__ import annotations

import time
from collections import defaultdict

from agent.cards import get_dbs
from agent.turn_search import beam_search
import agent.belief as belief

K_DEFAULT = 4          # 采样的 distinct 对手 archetype 上限
PER_WORLD_S = 1.5      # 每个 world 的搜索预算（与 turn_search 相同）
MAX_TOTAL_S = 8.0      # 单次决策的总上限


def _get_search_funcs():
    """从 cg 或 simulator 获取搜索函数。"""
    try:
        from cg.api import to_observation_class, search_end
        return to_observation_class, search_end
    except (ImportError, ModuleNotFoundError):
        from simulator.engine import to_observation_class, search_end
        return to_observation_class, search_end


def choose(obs_dict: dict, k: int = K_DEFAULT, ko: bool = False,
           pv: bool = False, rng=None) -> list[int]:
    """通过 PIMC 返回最佳第一步动作。

    Args:
        obs_dict: 观测信息 dict
        k: 最大 world 数
        ko: v2 KO 项
        pv: v3 prize 价值
        rng: 随机数生成器

    Returns:
        list[int]: 最佳第一步动作
    """
    to_obs, search_end_fn = _get_search_funcs()

    # beam_search 中使用的 search_step / search_release
    try:
        from cg.api import search_step, search_release
    except ImportError:
        from simulator.engine import search_step, search_release

    o = to_obs(obs_dict)
    sel, st = o.select, o.current

    if sel is None or st is None:
        raise RuntimeError("no selection state")

    n = len(sel.option or [])
    if n == 0:
        return []
    if n == 1 and sel.maxCount == 1 and sel.minCount >= 1:
        return [0]

    my = st.yourIndex
    card_db, atk_db = get_dbs() if (ko or pv) else (None, None)
    ev = (card_db, atk_db, ko, pv)
    total_deadline = time.monotonic() + MAX_TOTAL_S

    worlds = belief.sample_worlds(o, k, rng)

    # fa(tuple) -> [score合计, 出现world数]
    agg: dict[tuple, list] = defaultdict(lambda: [0.0, 0])
    nrun = 0

    try:
        for _name, deck in worlds:
            now = time.monotonic()
            if now >= total_deadline:
                break

            wd = min(now + PER_WORLD_S, total_deadline)
            try:
                root = belief.begin_world(o, deck)
                _, fa_scores = beam_search(
                    root.searchId, o, my, ev, True, wd,
                    search_step, search_release,
                )
            except Exception:
                continue

            nrun += 1
            for fa, sc in fa_scores.items():
                agg[fa][0] += sc
                agg[fa][1] += 1
    finally:
        search_end_fn()

    if not agg:
        return [0]

    # 跨 world 平均价值选 argmax
    # 优先选出现在过半数 world 中的动作（排除仅 1 world 的侥幸高分）
    thr = max(1, nrun // 2)
    robust = {fa: v for fa, v in agg.items() if v[1] >= thr}
    pool = robust or agg
    best_fa = max(pool, key=lambda fa: pool[fa][0] / pool[fa][1])
    return list(best_fa)
