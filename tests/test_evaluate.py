"""评估函数测试。cg 不需要（仅 State 数据）。"""
from __future__ import annotations

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agent.evaluate import evaluate
from simulator.engine import State, Player, Pokemon


def make_state(result=-1, your_index=0) -> State:
    """创建测试用 State。"""
    return State(
        players=[Player(), Player()],
        yourIndex=your_index,
        turn=0,
        result=result,
    )


def test_terminal_win():
    """终局（己方胜）→ TERMINAL_WIN。"""
    st = make_state(result=0)
    score = evaluate(st, 0)
    assert score > 900000, f"expected ~1e6, got {score}"


def test_terminal_loss():
    """终局（己方败）→ TERMINAL_LOSS。"""
    st = make_state(result=1)
    score = evaluate(st, 0)
    assert score < -900000, f"expected ~-1e6, got {score}"


def test_prize_advantage():
    """奖赏卡有差距时分数更高。

    evaluate 使用 W_PRIZE * (len(op.prize) - len(me.prize))，
    所以自己越少 = 越接近胜利 = 分数越高。
    """
    st = make_state()
    st.players[0].active = [Pokemon(id=1, hp=350, maxHp=350)]
    st.players[1].active = [Pokemon(id=2, hp=100, maxHp=130)]
    st.players[0].deckCount = 20
    st.players[1].deckCount = 20

    # 己方: 5张, 对手: 6张（自己少 = 有利）
    st.players[0].prize = [1] * 5
    st.players[1].prize = [1] * 6
    score_adv = evaluate(st, 0)

    # 己方: 6张, 对手: 5张（自己多 = 不利）
    st.players[0].prize = [1] * 6
    st.players[1].prize = [1] * 5
    score_disadv = evaluate(st, 0)

    assert score_adv > score_disadv, (
        f"advantage {score_adv} should > disadvantage {score_disadv}"
    )


def test_active_missing_penalty():
    """active 缺失 → 大惩罚。"""
    st = make_state()
    st.players[0].deckCount = 20
    st.players[1].deckCount = 20
    st.players[0].active = [None]  # 缺失
    st.players[1].active = [Pokemon(id=2, hp=130, maxHp=130)]

    score = evaluate(st, 0)
    assert score < -200, f"missing active should be penalized heavily, got {score}"


def test_hp_advantage():
    """HP 越高分数越好。"""
    st = make_state()
    st.players[0].deckCount = 20
    st.players[1].deckCount = 20
    st.players[0].active = [Pokemon(id=1, hp=350, maxHp=350)]
    st.players[1].active = [Pokemon(id=2, hp=130, maxHp=130)]

    score_high = evaluate(st, 0)

    st.players[0].active = [Pokemon(id=1, hp=100, maxHp=350)]  # 受伤
    score_low = evaluate(st, 0)

    assert score_high > score_low, (
        f"full HP {score_high} should > damaged {score_low}"
    )


def test_energy_value():
    """附着能量则分数上升。"""
    st = make_state()
    st.players[0].deckCount = 20
    st.players[1].deckCount = 20
    st.players[0].active = [
        Pokemon(id=1, hp=350, maxHp=350, energies=[3, 3, 3])  # 水×3
    ]
    st.players[1].active = [Pokemon(id=2, hp=130, maxHp=130)]

    score_with_energy = evaluate(st, 0)

    st.players[0].active = [Pokemon(id=1, hp=350, maxHp=350, energies=[])]
    score_without = evaluate(st, 0)

    assert score_with_energy > score_without, (
        f"with energy {score_with_energy} should > without {score_without}"
    )


def test_hand_advantage():
    """手牌越多分数越高。"""
    st = make_state()
    st.players[0].deckCount = 20
    st.players[1].deckCount = 20
    st.players[0].active = [Pokemon(id=1, hp=350, maxHp=350)]
    st.players[1].active = [Pokemon(id=2, hp=130, maxHp=130)]
    st.players[0].handCount = 7
    st.players[1].handCount = 3

    score_hand_adv = evaluate(st, 0)

    st.players[0].handCount = 2
    st.players[1].handCount = 7

    score_hand_disadv = evaluate(st, 0)

    assert score_hand_adv > score_hand_disadv, (
        f"hand advantage {score_hand_adv} should > disadvantage {score_hand_disadv}"
    )


def test_bench_value():
    """替补席展开则分数上升。"""
    st = make_state()
    st.players[0].deckCount = 20
    st.players[1].deckCount = 20
    st.players[0].active = [Pokemon(id=1, hp=350, maxHp=350)]
    st.players[1].active = [Pokemon(id=2, hp=130, maxHp=130)]
    st.players[0].bench = [Pokemon(id=2, hp=130, maxHp=130)]

    score_with_bench = evaluate(st, 0)

    st.players[0].bench = []
    score_without = evaluate(st, 0)

    assert score_with_bench > score_without, (
        f"with bench {score_with_bench} should > without {score_without}"
    )


def test_status_penalty():
    """状态异常 → 分数减少。

    evaluate 的 _status_count 检查 Player（或 active Pokemon）的
    poisoned/burned/asleep/paralyzed/confused。
    此处向 Player 对象设置状态异常进行测试。
    """
    st = make_state()
    st.players[0].active = [Pokemon(id=1, hp=350, maxHp=350)]
    st.players[1].active = [Pokemon(id=2, hp=130, maxHp=130)]
    st.players[0].deckCount = 20
    st.players[1].deckCount = 20

    score_normal = evaluate(st, 0)

    # 给 Player 对象设置状态异常（匹配 cg 的实际行为）
    st.players[0].poisoned = True
    st.players[0].paralyzed = True
    score_status = evaluate(st, 0)

    assert score_normal > score_status, (
        f"normal {score_normal} should > status penalty {score_status}"
    )


def test_deckout_risk():
    """牌库耗尽风险 → 大惩罚。"""
    st = make_state()
    st.players[0].active = [Pokemon(id=1, hp=350, maxHp=350)]
    st.players[1].active = [Pokemon(id=2, hp=130, maxHp=130)]
    st.players[1].deckCount = 20

    st.players[0].deckCount = 0  # 牌库 0 = 下回合败北
    score_deckout = evaluate(st, 0)

    st.players[0].deckCount = 20
    score_safe = evaluate(st, 0)

    assert score_safe > score_deckout, (
        f"safe {score_safe} should > deckout risk {score_deckout}"
    )


def test_symmetry():
    """对称盘面下双方分数相等。

    evaluate 并非完全零和（自HP权重 0.05 > 敌HP权重 0.045，
    自手牌 1.5 > 敌手牌 1.0），所以完全对称盘面下双方均可能获得正分数。
    这是"双方视角均觉有利"的错觉，只是各视角评价值的绝对尺度不同，
    在 argmax 动作选择中不产生差异 = 中立。
    """
    st = make_state()
    st.players[0].active = [Pokemon(id=1, hp=350, maxHp=350, energies=[3])]
    st.players[1].active = [Pokemon(id=1, hp=350, maxHp=350, energies=[3])]
    st.players[0].handCount = 5
    st.players[1].handCount = 5
    st.players[0].prize = [1] * 6
    st.players[1].prize = [1] * 6
    st.players[0].deckCount = 20
    st.players[1].deckCount = 20

    s0 = evaluate(st, 0)
    s1 = evaluate(st, 1)

    # 对称盘面下双方视角分数相等
    assert abs(s0 - s1) < 1.0, (
        f"asymmetric: s0={s0}, s1={s1}"
    )
    # 双方均为正分数（自己的评估值偏高的结构）
    assert s0 > 0, f"s0 should be positive, got {s0}"


if __name__ == "__main__":
    # 执行全部测试
    tests = [
        test_terminal_win,
        test_terminal_loss,
        test_prize_advantage,
        test_active_missing_penalty,
        test_hp_advantage,
        test_energy_value,
        test_hand_advantage,
        test_bench_value,
        test_status_penalty,
        test_deckout_risk,
        test_symmetry,
    ]

    passed = 0
    for t in tests:
        try:
            t()
            print(f"  ✓ {t.__name__}")
            passed += 1
        except AssertionError as e:
            print(f"  ✗ {t.__name__}: {e}")
    print(f"\n{passed}/{len(tests)} passed")
