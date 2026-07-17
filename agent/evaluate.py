"""盘面评估函数 v1（Phase 1）— 仅用 State 信息。

evaluate(state, my_idx) -> float : my_idx 视角的盘面分数，越大越好。

设计原则（ADR-007）:
- State 信息独立构成（card_data 不需要）= cg 不可用时也能单独测试
- prize 差作为主导项，active 宝可梦缺失给予大惩罚
- 能量偏向攻击手（active）进行评估
- 手牌数、状态异常、牌库耗尽风险也纳入考虑

权重已常量化，后续可调优。

扩展（Phase 2+）:
- ko=True + card_db/attack_db: 精确 KO/弱点伤害评估（v2）
- pv=True + card_db: prize兑换价值（ex=2/Mega ex=3）评估（v3）
"""
from __future__ import annotations

# ============================================================
# 权重常量（调优对象）
# ============================================================

# --- v1: 仅 State ---
W_PRIZE = 100.0          # 剩余 prize 差（越少越接近胜利）主导项
W_ACTIVE_MISSING = 250.0 # active 缺失惩罚（站场事故）
W_POKEMON = 4.0          # 场上宝可梦数（自己）
W_BENCH = 3.0            # 替补席展开数
W_HP_ME = 0.05           # 己方宝可梦总 HP（耐久）
W_HP_OPP = 0.045         # 对手宝可梦总 HP（越低越接近 KO→扣分）
W_ENERGY_ACTIVE = 3.0    # active（攻击手）附着的能量
W_ENERGY_BENCH = 0.5     # 替补席能量（后备准备=价值较小）
W_HAND_ME = 1.5          # 己方手牌数
W_HAND_OPP = 1.0         # 对手手牌数（越多=对手越有利）
W_STATUS = 8.0           # 状态异常（自己=扣分 / 对手=加分）
W_DECKOUT_STEP = 40.0    # 牌库剩余极少惩罚

# --- v2: 招式数据 KO 项（ko=True 且 card_db/atk_db 时有效） ---
W_DMG = 0.15             # 己方 active 可造成的伤害（含弱点）
W_CAN_KO = 60.0          # 可 KO 的好机会
W_THREATENED = 45.0      # 被 KO 威胁

# --- v3: prize兑换价值（pv=True 且 card_db 时有效） ---
W_PV_ACTIVE = 25.0       # active 的超出 prize 价值
W_PV_BENCH = 8.0         # 替补席的超出 prize 价值

# 能量常量
COLORLESS = 0
RAINBOW = 10             # 任意 1 点万能能量（Wildcard）

# 终局分数
TERMINAL_WIN = 1e6
TERMINAL_LOSS = -1e6


# ============================================================
# 辅助函数
# ============================================================

def _active(p):
    """玩家 p 的 active 宝可梦。不存在则返回 None。"""
    a = getattr(p, "active", None) or []
    return a[0] if len(a) > 0 else None


def _mons(p):
    """场上宝可梦一览（active + 替补席）。"""
    out = []
    a = _active(p)
    if a is not None:
        out.append(a)
    out.extend(getattr(p, "bench", None) or [])
    return out


def _status_count(p) -> int:
    """状态异常的数量（中毒、灼伤、睡眠、麻痹、混乱）。"""
    return sum(bool(getattr(p, f, False)) for f in
               ("poisoned", "burned", "asleep", "paralyzed", "confused"))


def _can_pay(attached, cost) -> bool:
    """附着的能量能否支付招式费用。

    COLORLESS 可用任意能量支付, RAINBOW(附着侧)是任意 1 点万能卡。
    """
    from collections import Counter
    att = Counter(attached or [])
    wild = att.pop(RAINBOW, 0)
    need = Counter(cost or [])
    colorless = need.pop(COLORLESS, 0)

    for t, k in need.items():
        use = min(att.get(t, 0), k)
        att[t] -= use
        k -= use
        w = min(wild, k)
        wild -= w
        k -= w
        if k > 0:
            return False

    remaining = sum(v for v in att.values() if v > 0) + wild
    return remaining >= colorless


def _best_damage(attacker, target, card_db, atk_db) -> int:
    """attacker 对 target 能造成的最大伤害（仅可支付的招式，含弱点×2/抗性-30）。"""
    cd = card_db.get(getattr(attacker, "id", None))
    if cd is None:
        return 0

    atype = cd.energyType
    attached = getattr(attacker, "energies", None) or []
    tcd = card_db.get(getattr(target, "id", None))
    weak = getattr(tcd, "weakness", None) if tcd else None
    resist = getattr(tcd, "resistance", None) if tcd else None

    best = 0
    for aid in (cd.attacks or []):
        a = atk_db.get(aid)
        if a is None:
            continue
        d = a.damage or 0
        if d <= 0:
            continue
        if not _can_pay(attached, a.energies):
            continue
        # 弱点
        if weak is not None and weak == atype:
            d *= 2
        # 抗性
        if resist is not None and resist == atype:
            d -= 30
        d = max(0, d)
        if d > best:
            best = d
    return best


def _prize_value(pkmn, card_db) -> int:
    """KO 时对手拿取的奖赏卡张数（Mega ex=3, ex=2, 普通=1）。"""
    c = card_db.get(getattr(pkmn, "id", None))
    if c is None:
        return 1
    if getattr(c, "megaEx", False):
        return 3
    if getattr(c, "ex", False):
        return 2
    return 1


def _exposure(pkmn) -> float:
    """KO 暴露度（受到伤害的比例 0=满血→1=濒死）。"""
    mx = getattr(pkmn, "maxHp", 0) or 0
    hp = getattr(pkmn, "hp", 0) or 0
    if mx <= 0:
        return 0.0
    return max(0.0, min(1.0, 1.0 - hp / mx))


# ============================================================
# 评估项（v1 / v2 / v3）
# ============================================================

def _ko_terms(state, my_idx, card_db, atk_db) -> float:
    """v2: 基于招式数据的 KO 项（精确弱点伤害 + KO/被KO）。"""
    me = state.players[my_idx]
    op = state.players[1 - my_idx]
    my_a = _active(me)
    op_a = _active(op)
    if my_a is None or op_a is None:
        return 0.0

    s = 0.0
    my_dmg = _best_damage(my_a, op_a, card_db, atk_db)
    s += W_DMG * min(my_dmg, getattr(op_a, "hp", 0))
    if my_dmg >= getattr(op_a, "hp", 1):
        s += W_CAN_KO

    op_dmg = _best_damage(op_a, my_a, card_db, atk_db)
    if op_dmg >= getattr(my_a, "hp", 1):
        s -= W_THREATENED

    return s


def _prize_terms(state, my_idx, card_db) -> float:
    """v3: prize兑换价值（ex/mega ex KO 时的奖赏卡张数 × 暴露度加权）。"""
    me = state.players[my_idx]
    op = state.players[1 - my_idx]
    s = 0.0

    my_a = _active(me)
    op_a = _active(op)

    # active 的超出 prize 价值 × KO 暴露度
    if my_a is not None:
        s -= W_PV_ACTIVE * (_prize_value(my_a, card_db) - 1) * _exposure(my_a)
    if op_a is not None:
        s += W_PV_ACTIVE * (_prize_value(op_a, card_db) - 1) * _exposure(op_a)

    # 替补席暴露
    s -= W_PV_BENCH * sum(
        (_prize_value(m, card_db) - 1) * _exposure(m)
        for m in (getattr(me, "bench", []) or [])
    )
    s += W_PV_BENCH * sum(
        (_prize_value(m, card_db) - 1) * _exposure(m)
        for m in (getattr(op, "bench", []) or [])
    )
    return s


# ============================================================
# 主评估函数
# ============================================================

def evaluate(state, my_idx: int, card_db=None, atk_db=None,
             ko: bool = False, pv: bool = False) -> float:
    """my_idx 视角的盘面分数。越大越好。

    Args:
        state: 对战状态（cg.api.State 或兼容对象）
        my_idx: 评估视角的玩家索引（0 or 1）
        card_db: {cardId: CardData} — ko/pv 有效时需要
        atk_db: {attackId: Attack} — ko 有效时需要
        ko: True 时启用 v2 KO 项（精确弱点伤害）
        pv: True 时启用 v3 prize兑换价值

    Returns:
        float: 盘面分数。终局时返回 TERMINAL_WIN / TERMINAL_LOSS
    """
    opp = 1 - my_idx
    result = getattr(state, "result", -1)

    # 终局判定
    if result == my_idx:
        return TERMINAL_WIN
    if result == opp:
        return TERMINAL_LOSS

    me = state.players[my_idx]
    op = state.players[opp]

    s = 0.0

    # ---- 1. prize 差（主导项） ----
    s += W_PRIZE * (len(op.prize) - len(me.prize))

    # ---- 2. active 缺失惩罚 ----
    if _active(me) is None:
        s -= W_ACTIVE_MISSING

    # ---- 3. 场面展开 ----
    my_mons = _mons(me)
    op_mons = _mons(op)
    my_a = _active(me)
    bench = getattr(me, "bench", []) or []

    s += W_POKEMON * len(my_mons)
    s += W_BENCH * len(bench)
    s += W_HP_ME * sum(getattr(m, "hp", 0) for m in my_mons)
    s -= W_HP_OPP * sum(getattr(m, "hp", 0) for m in op_mons)

    # ---- 4. 能量（active 优先） ----
    if my_a is not None:
        s += W_ENERGY_ACTIVE * len(getattr(my_a, "energies", []) or [])
    s += W_ENERGY_BENCH * sum(
        len(getattr(m, "energies", []) or []) for m in bench
    )

    # ---- 5. 手牌优势 ----
    s += W_HAND_ME * getattr(me, "handCount", 0)
    s -= W_HAND_OPP * getattr(op, "handCount", 0)

    # ---- 6. 状态异常 ----
    s -= W_STATUS * _status_count(me)
    s += W_STATUS * _status_count(op)

    # ---- 7. 牌库耗尽风险 ----
    dc = getattr(me, "deckCount", 99)
    if dc <= 3:
        s -= (4 - dc) * W_DECKOUT_STEP

    # ---- 扩展: v2 KO 项（需 ko=True） ----
    if ko and card_db is not None and atk_db is not None:
        s += _ko_terms(state, my_idx, card_db, atk_db)

    # ---- 扩展: v3 prize兑换价值（需 pv=True） ----
    if pv and card_db is not None:
        s += _prize_terms(state, my_idx, card_db)

    return s
