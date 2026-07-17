"""卡牌/招式数据库（评估函数 v2 的 KO 判定用）。

从 cg.api 加载并缓存。cg 不可用时使用 simulator 的示例数据。
"""
from __future__ import annotations

_CARDS: dict | None = None
_ATKS: dict | None = None


def _load_from_cg() -> tuple[dict, dict] | None:
    """从 cg 引擎加载卡牌/攻击数据。失败时返回 None。"""
    try:
        from cg.api import all_card_data, all_attack  # type: ignore
        cards = {c.cardId: c for c in all_card_data()}
        atks = {a.attackId: a for a in all_attack()}
        return cards, atks
    except (ImportError, ModuleNotFoundError):
        return None


def _load_from_simulator() -> tuple[dict, dict]:
    """从 simulator 加载示例数据。"""
    from simulator.cards import get_sample_cards, get_sample_attacks
    return get_sample_cards(), get_sample_attacks()


def get_dbs() -> tuple[dict, dict]:
    """返回 ({cardId: CardData}, {attackId: Attack})（首次调用时构建并缓存）。

    cg 可导入时从 cg 获取，不可用时返回 simulator 的示例数据。
    """
    global _CARDS, _ATKS
    if _CARDS is None:
        # 先尝试 cg
        result = _load_from_cg()
        if result is not None:
            _CARDS, _ATKS = result
        else:
            _CARDS, _ATKS = _load_from_simulator()
    return _CARDS, _ATKS
