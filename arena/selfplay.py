"""Self-play arena — 两体智能体对战胜率测定。

用法:
  cd ptcg-ai && python arena/selfplay.py                    # greedy vs random (10局)
  cd ptcg-ai && python arena/selfplay.py --games 100        # 100局
  cd ptcg-ai && python arena/selfplay.py --agent1 greedy --agent2 turn_search  # 指定对战
"""
from __future__ import annotations

import argparse
import os
import random
import sys
import time
from collections import Counter

# 将项目根目录加入 sys.path（从任意目录执行均可）
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)


def make_random_agent():
    """随机智能体。baseline 用。"""
    def agent(obs_dict: dict) -> list[int]:
        sel = obs_dict.get("select") if isinstance(obs_dict, dict) else None
        if sel is None:
            return []
        options = sel.get("option") or []
        n = len(options)
        if n == 0:
            return []
        max_c = sel.get("maxCount", 1) or 1
        min_c = sel.get("minCount", 0) or 0
        count = min(max_c, n)
        count = max(count, min_c)
        return random.sample(range(n), count) if count > 0 else []
    return agent


def make_greedy_agent():
    """贪心智能体。"""
    try:
        from agent.greedy import choose
        return lambda obs: choose(obs)
    except ImportError:
        return make_random_agent()


def make_turn_search_agent(ko=False, pv=False, opp_ply=False):
    """Turn search 智能体。"""
    try:
        from agent.turn_search import choose
        return lambda obs: choose(obs, ko=ko, pv=pv, opp_ply=opp_ply)
    except ImportError:
        return make_random_agent()


def make_pimc_agent(k=4):
    """PIMC 智能体。"""
    try:
        from agent.pimc import choose
        return lambda obs: choose(obs, k=k)
    except ImportError:
        return make_random_agent()


AGENT_FACTORY = {
    "random": make_random_agent,
    "greedy": make_greedy_agent,
    "turn_search": make_turn_search_agent,
    "pimc": make_pimc_agent,
}


def run_match(agent0, agent1, deck0, deck1, max_turns=50) -> dict:
    """两体智能体对战。

    Returns:
        {"winner": 0|1|-1, "turns": int, "agent0_time": float, "agent1_time": float}
    """
    from simulator.engine import _GameState
    from simulator.cards import get_sample_cards, get_sample_attacks

    cards_db = get_sample_cards()
    atk_db = get_sample_attacks()

    game = _GameState(deck0, deck1, cards_db, atk_db)
    turn_count = 0
    winner = -1
    times = [0.0, 0.0]

    while turn_count < max_turns and game.result == -1:
        player = game.current_player

        st = game.to_state(player)
        sel = game.to_select_info(player)

        # dict 形式的观测信息
        obs = {
            "select": _select_to_dict(sel),
            "current": _state_to_dict(st),
        }

        agent_fn = agent0 if player == 0 else agent1
        t0 = time.monotonic()
        try:
            action = agent_fn(obs)
        except Exception:
            action = [0]
        times[player] += time.monotonic() - t0

        action_idx = action[0] if action else 0
        game.apply_action(player, action_idx)
        turn_count += 1

        if game.result != -1:
            winner = game.result

    if winner == -1:
        p0p = len(game.prizes[0])
        p1p = len(game.prizes[1])
        winner = 0 if p0p < p1p else (1 if p1p < p0p else -1)

    return {
        "winner": winner,
        "turns": turn_count,
        "agent0_time": times[0],
        "agent1_time": times[1],
    }


def _select_to_dict(sel) -> dict:
    """SelectInfo → dict。"""
    import dataclasses
    if hasattr(sel, '__dataclass_fields__'):
        return {
            "option": sel.option,
            "minCount": sel.minCount,
            "maxCount": sel.maxCount,
        }
    return {"option": [], "minCount": 0, "maxCount": 0}


def _state_to_dict(st) -> dict:
    """State → dict（简化）。"""
    import dataclasses
    if hasattr(st, '__dataclass_fields__'):
        return dataclasses.asdict(st)
    return {"players": [], "yourIndex": 0, "turn": 0, "result": -1}


def sample_deck() -> list[int]:
    """示例牌组（Abomasnow ex 基底）。"""
    return [1] * 2 + [2] * 4 + [3] * 4 + [4] * 4 + [20, 21, 22, 23, 24, 25, 26, 27, 28] + [30] * 27


def main():
    parser = argparse.ArgumentParser(description="PTCG AI Self-Play Arena")
    parser.add_argument("--agent1", default="greedy", choices=list(AGENT_FACTORY))
    parser.add_argument("--agent2", default="random", choices=list(AGENT_FACTORY))
    parser.add_argument("--games", type=int, default=10)
    parser.add_argument("--max-turns", type=int, default=50)
    args = parser.parse_args()

    a1_fn = AGENT_FACTORY[args.agent1]()
    a2_fn = AGENT_FACTORY[args.agent2]()
    deck = sample_deck()

    print(f"=== {args.agent1} vs {args.agent2} ({args.games} games) ===")

    wins = Counter()
    total_turns = 0
    total_time = [0.0, 0.0]

    for g in range(args.games):
        if args.games <= 10 or g % max(1, args.games // 10) == 0:
            print(f"  game {g + 1}/{args.games}...", flush=True)

        result = run_match(a1_fn, a2_fn, deck, deck, args.max_turns)

        if result["winner"] == 0:
            wins["agent1"] += 1
        elif result["winner"] == 1:
            wins["agent2"] += 1
        else:
            wins["draw"] += 1

        total_turns += result["turns"]
        total_time[0] += result["agent0_time"]
        total_time[1] += result["agent1_time"]

    print(f"\n=== 结果 ({args.games} 局) ===")
    print(f"  {args.agent1}: {wins['agent1']} ({wins['agent1']/args.games*100:.1f}%)")
    print(f"  {args.agent2}: {wins['agent2']} ({wins['agent2']/args.games*100:.1f}%)")
    print(f"  平局: {wins['draw']}")
    print(f"  平均回合数: {total_turns/args.games:.1f}")
    print(f"  平均每局时间: {(total_time[0]+total_time[1])/args.games:.3f}s")
    if wins["agent1"] + wins["agent2"] > 0:
        wr = wins["agent1"] / (wins["agent1"] + wins["agent2"]) * 100
        print(f"  胜率 ({args.agent1}): {wr:.1f}%")


if __name__ == "__main__":
    main()
