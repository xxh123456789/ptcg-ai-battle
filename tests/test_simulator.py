"""模拟器引擎测试。"""
from __future__ import annotations

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from simulator.engine import (
    _GameState, State, Player, Pokemon, Observation, SelectInfo,
    to_observation_class, search_begin, search_step, search_release, search_end,
)
from simulator.cards import get_sample_cards, get_sample_attacks


def _make_deck(main_pokemon_ids: list[int], energy_id=30, trainer_ids=None) -> list[int]:
    """生成测试用牌组。"""
    if trainer_ids is None:
        trainer_ids = [20, 21, 22, 23]
    deck = list(main_pokemon_ids)
    deck += trainer_ids * 2
    while len(deck) < 60:
        deck.append(energy_id)
    return deck[:60]


def test_game_initialization():
    """游戏状态正确初始化。"""
    deck0 = _make_deck([1, 1, 2, 3, 3, 4])
    deck1 = _make_deck([5, 5, 6, 6, 6, 6])

    cards_db = get_sample_cards()
    atk_db = get_sample_attacks()

    game = _GameState(deck0, deck1, cards_db, atk_db)

    # 双方有初始手牌
    assert len(game.hands[0]) > 0, "player0 should have cards"
    assert len(game.hands[1]) > 0, "player1 should have cards"
    # 奖赏卡各 6 张
    assert len(game.prizes[0]) == 6
    assert len(game.prizes[1]) == 6


def test_state_conversion():
    """内部状态 → State 转换正确。"""
    deck0 = _make_deck([3, 3, 3, 3, 4, 4, 4])
    deck1 = _make_deck([6, 6, 6, 6, 5, 5, 5])

    cards_db = get_sample_cards()
    atk_db = get_sample_attacks()

    game = _GameState(deck0, deck1, cards_db, atk_db)

    st0 = game.to_state(0)
    st1 = game.to_state(1)

    assert st0.yourIndex == 0
    assert st1.yourIndex == 1
    assert len(st0.players) == 2
    assert len(st1.players) == 2
    assert st0.result in (-1, 0, 1)


def test_actions_generated():
    """合法动作被正确生成。"""
    deck0 = _make_deck([3, 3, 3, 3, 4, 4, 4, 2, 2])
    deck1 = _make_deck([6, 6, 6, 6, 5, 5, 5])

    cards_db = get_sample_cards()
    atk_db = get_sample_attacks()

    game = _GameState(deck0, deck1, cards_db, atk_db)

    actions = game._generate_actions(0)
    assert len(actions) > 0, "should have legal actions"


def test_search_api():
    """search_begin / search_step / search_release 正常工作。"""
    deck0 = _make_deck([3, 3, 4, 4, 2])
    deck1 = _make_deck([6, 6, 5, 5])

    obs = Observation(
        select=SelectInfo(option=[{"type": "test"}], minCount=1, maxCount=1),
        current=State(players=[Player(), Player()], yourIndex=0, result=-1),
    )

    root = search_begin(obs, deck0, deck0, deck1, deck1, deck1, [], False)
    assert root.searchId > 0

    child = search_step(root.searchId, [0])
    assert child.searchId > 0
    assert child.searchId != root.searchId

    search_release(child.searchId)
    search_release(root.searchId)
    search_end()


def test_to_observation_class():
    """dict → Observation 转换。"""
    obs = to_observation_class({"select": None})
    assert obs.select is None

    sel = SelectInfo(option=[{"type": "attack"}], minCount=1, maxCount=1)
    obs2 = to_observation_class({"select": sel, "current": None})


if __name__ == "__main__":
    tests = [
        test_game_initialization,
        test_state_conversion,
        test_actions_generated,
        test_search_api,
        test_to_observation_class,
    ]

    passed = 0
    for t in tests:
        try:
            t()
            print(f"  ✓ {t.__name__}")
            passed += 1
        except AssertionError as e:
            print(f"  ✗ {t.__name__}: {e}")
        except Exception as e:
            print(f"  ✗ {t.__name__}: {type(e).__name__}: {e}")
    print(f"\n{passed}/{len(tests)} passed")
