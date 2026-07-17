"""对手隐藏状态的信念采样（Phase 3 / PIMC）。

不完整信息的核心（ADR-025）:
  对手的牌库/手牌/奖赏卡不可见。search_begin 的 determinization 钩子
  将对手牌组(=archetype)采样 K 个，在每个 world 中进行完全信息搜索。

信念更新来源（公开信息）:
  - 对手场上的宝可梦（active + 替补席 card id）= archetype 的"指纹"
  - meta 先验分布 = priors/*.csv（天梯观测 archetype）

设计:
  - prior = priors/ 中所有 archetype 牌组
  - 与场上宝可梦一致的 archetype 进入候选（一致性缩小）
  - 从候选中最多采样 K 个 distinct archetype
  - 每个 world: 自己=已知牌组 / 对手=采样 archetype
"""
from __future__ import annotations

import os
import random
from collections import Counter

from agent.search_util import my_deck, BASIC_POKEMON_FILLER


def _priors_dir() -> str | None:
    """搜索 priors 目录。"""
    try:
        here = os.path.dirname(os.path.abspath(__file__))
    except NameError:
        here = os.getcwd()

    for d in (
        os.path.join(here, "priors"),
        "priors",
        "/kaggle_simulations/agent/priors",
    ):
        if os.path.isdir(d):
            return d
    return None


_PRIORS: list[tuple[str, list[int]]] | None = None


def priors() -> list[tuple[str, list[int]]]:
    """[(名称, 牌组60)] archetype 先验分布（首次加载、缓存）。"""
    global _PRIORS
    if _PRIORS is None:
        out = []
        d = _priors_dir()
        if d:
            for fn in sorted(os.listdir(d)):
                if not fn.endswith(".csv"):
                    continue
                try:
                    with open(os.path.join(d, fn)) as f:
                        deck = [int(x.strip()) for x in f if x.strip()]
                except Exception:
                    continue
                if len(deck) >= 40:
                    out.append((fn[:-4], deck))
        if not out:
            # fallback: 仅己方牌组
            out = [("self", my_deck())]
        _PRIORS = out
    return _PRIORS


def _observed_opp_pokemon(st, opp) -> Counter:
    """对手场上宝可梦 card id 的 Counter。archetype 的指纹。"""
    c: Counter = Counter()
    p = st.players[opp]
    a = getattr(p, "active", None) or []
    if len(a) > 0 and a[0] is not None:
        i = getattr(a[0], "id", None)
        if i is not None:
            c[i] += 1
    for m in (getattr(p, "bench", None) or []):
        i = getattr(m, "id", None)
        if i is not None:
            c[i] += 1
    return c


def _consistent(observed: Counter) -> list[tuple[str, list[int]]]:
    """返回能包含（按数量）观测宝可梦的 archetype。

    无观测 → 全部 prior。全部不匹配 → 全部 prior（fallback）。
    """
    if not observed:
        return priors()
    out = []
    for name, deck in priors():
        dc = Counter(deck)
        if all(dc.get(i, 0) >= n for i, n in observed.items()):
            out.append((name, deck))
    return out or priors()


def sample_worlds(o, K: int, rng: random.Random | None = None
                  ) -> list[tuple[str, list[int]]]:
    """返回与公开信息一致的最多 K 个 distinct 对手 archetype。

    重要设计判断: 不返回重复项。信念收敛到 1 个 archetype 时
    world 只有 1 个 = full-depth 搜索只跑一次（无浪费的重复搜索）。
    只在不确定的序盘返回最多 K 个取平均。

    Args:
        o: Observation
        K: 最大采样数
        rng: 随机数生成器（用于复现）

    Returns:
        [(名称, 牌组60), ...] — 1~K 个
    """
    st = o.current
    my = st.yourIndex
    opp = 1 - my
    cands = _consistent(_observed_opp_pokemon(st, opp))
    if len(cands) <= K:
        return list(cands)
    r = rng or random
    return r.sample(cands, K)


def begin_world(o, opp_deck: list[int], search_begin_fn=None):
    """单个 world 的 determinization。

    自己=已知牌组过量供给 / 对手=采样 archetype。
    """
    if search_begin_fn is None:
        try:
            from cg.api import search_begin as _sb
            search_begin_fn = _sb
        except ImportError:
            from simulator.engine import search_begin as _sb
            search_begin_fn = _sb

    st = o.current
    my = st.yourIndex
    opp = 1 - my
    mine = my_deck()
    opp_active = st.players[opp].active
    facedown = len(opp_active) > 0 and opp_active[0] is None
    opp_active_pred = [BASIC_POKEMON_FILLER] if facedown else []

    return search_begin_fn(o, mine, mine, opp_deck, opp_deck, opp_deck,
                           opp_active_pred, False)
