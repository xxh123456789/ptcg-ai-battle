"""搜索公共组件。

determinization / root 生成 / 默认选择。
cg 可用/不可用均可运行，含 fallback。

设计（ADR-002）:
  search_begin 接收隐藏信息参数 → 用己方牌组过量供给 + 对手预测实现 determinization。
"""
from __future__ import annotations

from agent.deck_io import read_deck

# 对手 active 未公开时的安全基本宝可梦 ID
BASIC_POKEMON_FILLER = 22

# 缓存
_DECK: list[int] | None = None


def my_deck() -> list[int]:
    """己方牌组列表（60 张）。首次加载后缓存。"""
    global _DECK
    if _DECK is None:
        deck = read_deck()
        if deck and len(deck) >= 40:
            _DECK = deck
        else:
            # fallback: 虚拟牌组
            _DECK = [BASIC_POKEMON_FILLER] * 60
    return _DECK


def begin_root(o, search_begin_fn=None):
    """从观测信息出发执行 search_begin（搜索 root 生成）。

    自己=已知牌组、对手=己方牌组替代（1-ply 时对手隐藏信息影响较小）。

    Args:
        o: Observation 对象
        search_begin_fn: cg.api.search_begin 或 simulator.engine.search_begin

    Returns:
        SearchNode（含 searchId 属性）
    """
    if search_begin_fn is None:
        # 默认: simulator.engine
        from simulator.engine import search_begin as _sb
        search_begin_fn = _sb

    st = o.current
    my = st.yourIndex
    opp = 1 - my

    deck = my_deck()
    opp_active = st.players[opp].active
    facedown = len(opp_active) > 0 and opp_active[0] is None
    opp_active_pred = [BASIC_POKEMON_FILLER] if facedown else []

    return search_begin_fn(o, deck, deck, deck, deck, deck, opp_active_pred, False)


def default_select(sel) -> list[int]:
    """多选节点的确定性默认选择（从头取 maxCount 个）。"""
    n = len(sel.option or [])
    if n == 0:
        return []
    k = sel.maxCount if sel.maxCount is not None else 1
    k = max(min(k, n), min(sel.minCount or 0, n))
    return list(range(k))
