"""本地 PTCG 对战引擎。

cg API 兼容的游戏模拟器。cg 不可用的环境下可开发和测试智能体。

主要类（cg.api 兼容）:
  - Observation: 传递给智能体的观测信息
  - State: 盘面状态
  - Player: 玩家信息
  - Pokemon: 宝可梦信息
  - SearchNode: 搜索节点（search_step 的返回值）

主要函数（cg.api 兼容）:
  - to_observation_class(obs_dict): dict → Observation
  - search_begin(o, ...): 搜索 root 生成
  - search_step(searchId, action): 子节点生成
  - search_release(searchId): 节点释放
  - search_end(): 全部节点释放
  - all_card_data(): 全部卡牌数据
  - all_attack(): 全部攻击数据

简化说明: 每回合 (抽牌→附着能量→动作选择) 合并为一个选择节点，
不完整信息（牌库/手牌顺序）通过 determinization 近似。
"""
from __future__ import annotations

import copy
import random
from collections import Counter
from dataclasses import dataclass, field
from typing import Optional

from simulator.cards import get_sample_cards, get_sample_attacks, CardData, Attack, COLORLESS, RAINBOW


# ============================================================
# 数据类（cg.api 兼容）
# ============================================================

@dataclass
class Pokemon:
    """场上的宝可梦。"""
    id: int  # cardId
    hp: int
    maxHp: int
    energies: list[int] = field(default_factory=list)
    poisoned: bool = False
    burned: bool = False
    asleep: bool = False
    paralyzed: bool = False
    confused: bool = False


@dataclass
class Player:
    """玩家信息。"""
    active: list[Optional[Pokemon]] = field(default_factory=lambda: [None])
    bench: list[Pokemon] = field(default_factory=list)
    prize: list[int] = field(default_factory=lambda: [1] * 6)  # 奖赏卡（背面）
    handCount: int = 0
    deckCount: int = 0
    discardCount: int = 0


@dataclass
class SelectInfo:
    """选择信息（cg.api 兼容）。"""
    option: list[dict] = field(default_factory=list)
    minCount: int = 1
    maxCount: int = 1


@dataclass
class State:
    """盘面状态（cg.api 兼容）。"""
    players: list[Player] = field(default_factory=lambda: [Player(), Player()])
    yourIndex: int = 0
    turn: int = 0
    result: int = -1  # -1=进行中, 0=player0获胜, 1=player1获胜


@dataclass
class Observation:
    """观测信息（cg.api 兼容）。"""
    select: Optional[SelectInfo] = None
    current: Optional[State] = None


@dataclass
class SearchNode:
    """搜索节点。search_step 的返回值。"""
    searchId: int
    observation: Observation


# ============================================================
# 内部游戏状态
# ============================================================

class _InternalPokemon:
    """内部宝可梦表示。"""
    def __init__(self, card_id: int, card: CardData):
        self.card_id = card_id
        self.card = card
        self.hp = card.maxHp
        self.maxHp = card.maxHp
        self.energies: list[int] = []
        self.damage_counters = 0
        self.poisoned = False
        self.burned = False
        self.asleep = False
        self.paralyzed = False
        self.confused = False
        self.turn_attached_energy = False  # 本回合是否已附着能量

    def to_pokemon(self) -> Pokemon:
        return Pokemon(
            id=self.card_id,
            hp=self.hp,
            maxHp=self.maxHp,
            energies=list(self.energies),
            poisoned=self.poisoned,
            burned=self.burned,
            asleep=self.asleep,
            paralyzed=self.paralyzed,
            confused=self.confused,
        )


class _GameState:
    """完全信息的内部游戏状态（含双方手牌、牌库）。

    用于 determinization（不完整信息 → 完全信息近似）的内部状态。
    """

    def __init__(self, deck0: list[int], deck1: list[int],
                 cards_db: dict[int, CardData], atk_db: dict[int, Attack],
                 rng: random.Random | None = None):
        self.cards_db = cards_db
        self.atk_db = atk_db
        self.rng = rng or random.Random()

        # 每位玩家的区域
        self.decks: list[list[int]] = [list(deck0), list(deck1)]
        self.hands: list[list[int]] = [[], []]
        self.discards: list[list[int]] = [[], []]
        self.prizes: list[list[int]] = [[], []]
        self.active: list[Optional[_InternalPokemon]] = [None, None]
        self.benches: list[list[_InternalPokemon]] = [[], []]

        # 洗牌 + 初始设置
        for p in (0, 1):
            self.rng.shuffle(self.decks[p])
            self._setup_player(p)

        self.turn = 0
        self.current_player = 0  # player0 先攻
        self.result = -1  # -1=继续
        self.energy_attached_this_turn = {0: False, 1: False}

    def _setup_player(self, player: int):
        """玩家的初始设置（抽牌→奖赏卡→active 放置）。

        mulligan: 手牌中没有基本宝可梦时，退回牌库重新抽牌。
        """
        max_attempts = 10
        for _ in range(max_attempts):
            # 全部卡牌退回牌库
            self.decks[player].extend(self.hands[player])
            self.hands[player] = []
            self.decks[player].extend(self.prizes[player])
            self.prizes[player] = []
            self.rng.shuffle(self.decks[player])

            # 抽 7 张
            for _ in range(7):
                self._draw(player)
            # 奖赏卡 6 张
            for _ in range(6):
                if self.decks[player]:
                    self.prizes[player].append(self.decks[player].pop())
            # 基本宝可梦放到 active
            self._auto_setup_active(player)
            if self.active[player] is not None:
                return
        # 实在找不到 → 强制使用第一只宝可梦
        for i, cid in enumerate(self.hands[player]):
            card = self.cards_db.get(cid)
            if card and card.cardType == "pokemon":
                self.hands[player].pop(i)
                self.active[player] = _InternalPokemon(cid, card)
                return

    def _draw(self, player: int, count: int = 1) -> list[int]:
        """从牌库抽牌。空则不操作。返回抽到的卡牌 ID 列表。"""
        drawn = []
        for _ in range(count):
            if self.decks[player]:
                c = self.decks[player].pop()
                self.hands[player].append(c)
                drawn.append(c)
        return drawn

    def _auto_setup_active(self, player: int):
        """初始设置：从手牌将基本宝可梦放到 active 位置。"""
        if self.active[player] is not None:
            return
        for i, cid in enumerate(self.hands[player]):
            card = self.cards_db.get(cid)
            if card and card.cardType == "pokemon" and card.stage == 0:
                self.hands[player].pop(i)
                self.active[player] = _InternalPokemon(cid, card)
                return

    def _check_knockout(self, player: int):
        """检查 player 侧的 active 是否昏厥→处理。"""
        act = self.active[player]
        if act is not None and act.hp <= 0:
            # 对手拿取奖赏卡
            opp = 1 - player
            pv = 1
            if act.card.ex or act.card.megaEx:
                pv = 2
            if act.card.megaEx:
                pv = 3
            for _ in range(pv):
                if self.prizes[player]:
                    self.prizes[player].pop()

            # 送进弃牌堆
            self.discards[player].append(act.card_id)
            self.active[player] = None

            # 胜负检查: 奖赏卡 0 = 输 / 场上无宝可梦 = 输
            if not self.prizes[player]:
                self.result = opp
            elif not self.benches[player]:
                self.result = opp

    def _do_attack(self, attacker: _InternalPokemon, attack_idx: int,
                   target: _InternalPokemon):
        """执行攻击。简化版（实际 cg 更复杂）。"""
        if target is None:
            return

        atk = attacker.card.attacks[attack_idx]
        atk_data = self.atk_db.get(atk)
        if atk_data is None:
            return

        base_dmg = atk_data.damage

        # 弱点/抗性（攻击方属性 vs 防御方弱点）
        atk_type = attacker.card.energyType
        weak = target.card.weakness
        resist = target.card.resistance
        if weak is not None and weak == atk_type:
            base_dmg *= 2
        if resist is not None and resist == atk_type:
            base_dmg = max(0, base_dmg - 30)

        # Crustle 特性: 免疫 ex 的伤害
        tc = target.card
        if hasattr(tc, 'ability_name') and tc.ability_name == "Mysterious Rock Inn":
            if attacker.card.ex or attacker.card.megaEx:
                base_dmg = 0

        target.hp -= base_dmg

    def _generate_actions(self, player: int) -> list[dict]:
        """生成玩家当前的合法动作。"""
        actions = []
        pkmn = self.active[player]

        if pkmn is None:
            # 从替补席晋升 active
            for i, bench_pkmn in enumerate(self.benches[player]):
                actions.append({
                    "type": "promote",
                    "benchIndex": i,
                    "cardId": bench_pkmn.card_id,
                })
            if not actions:
                actions.append({"type": "pass"})
            return actions

        # 1. 攻击（对手 active 存在时才可用）
        opp_act = self.active[1 - player]
        if opp_act is not None:
            for ai, atk_id in enumerate(pkmn.card.attacks):
                atk_data = self.atk_db.get(atk_id)
                if atk_data is None:
                    continue
                # 简化检查: 能量类型匹配
                cost_counter = Counter(atk_data.energies)
                colorless_needed = cost_counter.pop(0, 0)
                my_energies = Counter(pkmn.energies)
                wild = my_energies.pop(11, 0)  # RAINBOW

                can_pay = True
                for etype, count in cost_counter.items():
                    if my_energies.get(etype, 0) < count:
                        can_pay = False
                        break
                    my_energies[etype] -= count
                if sum(my_energies.values()) + wild < colorless_needed:
                    can_pay = False

                if can_pay:
                    target_hp = opp_act.hp
                    actions.append({
                        "type": "attack",
                        "attackIndex": ai,
                        "damage": atk_data.damage,
                        "targetHp": target_hp,
                        "description": f"{atk_data.name}: {atk_data.damage}伤害",
                    })

        # 2. 放入替补席（从手牌出基本宝可梦）
        if len(self.benches[player]) < 5:
            for hi, cid in enumerate(self.hands[player]):
                card = self.cards_db.get(cid)
                if card and card.cardType == "pokemon" and card.stage == 0:
                    actions.append({
                        "type": "play_pokemon",
                        "handIndex": hi,
                        "cardId": cid,
                        "cardName": card.name,
                    })

        # 3. 附着能量（从手牌 + 本回合未附着时）
        if not self.energy_attached_this_turn.get(player, False):
            for hi, cid in enumerate(self.hands[player]):
                card = self.cards_db.get(cid)
                if card and card.cardType == "energy":
                    actions.append({
                        "type": "attach_energy",
                        "handIndex": hi,
                        "target": "active",
                    })
                    if self.benches[player]:
                        for bi in range(len(self.benches[player])):
                            actions.append({
                                "type": "attach_energy",
                                "handIndex": hi,
                                "target": "bench",
                                "benchIndex": bi,
                            })

        # 4. 进化（手牌中的进化卡叠放到场上）
        for hi, cid in enumerate(self.hands[player]):
            card = self.cards_db.get(cid)
            if card and card.cardType == "pokemon" and card.stage > 0:
                evolves_from = card.evolves_from
                # active 是否是进化源
                if pkmn.card_id == evolves_from:
                    actions.append({
                        "type": "evolve",
                        "handIndex": hi,
                        "cardId": cid,
                        "target": "active",
                    })
                # 替补席是否是进化源
                for bi, bench_pkmn in enumerate(self.benches[player]):
                    if bench_pkmn.card_id == evolves_from:
                        actions.append({
                            "type": "evolve",
                            "handIndex": hi,
                            "cardId": cid,
                            "target": "bench",
                            "benchIndex": bi,
                        })

        # 5. 跳过（什么都不做→结束回合）
        actions.append({"type": "pass"})

        return actions

    def apply_action(self, player: int, action_index: int) -> list[int]:
        """应用动作，返回被消耗卡牌的 ID 列表。

        返回值是 cg 的 search_step 所需的 action list[int] 兼容格式。
        """
        actions = self._generate_actions(player)
        if action_index < 0 or action_index >= len(actions):
            # 非法索引 → 跳过
            return []

        action = actions[action_index]
        a_type = action["type"]

        if a_type == "pass":
            self._end_turn()

        elif a_type == "promote":
            bi = action["benchIndex"]
            self.active[player] = self.benches[player].pop(bi)

        elif a_type == "attack":
            ai = action["attackIndex"]
            opp_act = self.active[1 - player]
            if opp_act is not None and self.active[player] is not None:
                self._do_attack(self.active[player], ai, opp_act)
            # 昏厥检查
            self._check_knockout(1 - player)
            self._check_knockout(player)
            # 回合结束
            self._end_turn()

        elif a_type == "play_pokemon":
            hi = action["handIndex"]
            cid = self.hands[player].pop(hi)
            card = self.cards_db[cid]
            self.benches[player].append(_InternalPokemon(cid, card))

        elif a_type == "attach_energy":
            hi = action["handIndex"]
            cid = self.hands[player].pop(hi)
            if action["target"] == "active":
                self.active[player].energies.append(
                    self.cards_db[cid].energyType
                )
            else:
                bi = action["benchIndex"]
                self.benches[player][bi].energies.append(
                    self.cards_db[cid].energyType
                )
            self.energy_attached_this_turn[player] = True

        elif a_type == "evolve":
            hi = action["handIndex"]
            cid = self.hands[player].pop(hi)
            card = self.cards_db[cid]
            new_pkmn = _InternalPokemon(cid, card)
            if action["target"] == "active":
                old = self.active[player]
                new_pkmn.energies = list(old.energies) if old else []
                new_pkmn.hp = card.maxHp
                self.active[player] = new_pkmn
            else:
                bi = action["benchIndex"]
                old = self.benches[player][bi]
                new_pkmn.energies = list(old.energies) if old else []
                new_pkmn.hp = card.maxHp
                self.benches[player][bi] = new_pkmn

        return [action_index]

    def _end_turn(self):
        """回合结束处理。"""
        self.current_player = 1 - self.current_player
        self.turn += 1
        self.energy_attached_this_turn = {0: False, 1: False}

        # 抽牌（下一个玩家）
        self._draw(self.current_player)

    def to_state(self, your_index: int) -> State:
        """转换为 cg.api.State。your_index 视角的不完整信息。

        对手的手牌/牌库/奖赏卡仅公开张数，内容隐藏。
        """
        players = []
        for pi in (0, 1):
            p = Player()
            act = self.active[pi]
            if act is not None:
                p.active = [act.to_pokemon()]
            p.bench = [bp.to_pokemon() for bp in self.benches[pi]]

            if pi == your_index:
                p.prize = [1] * len(self.prizes[pi])
                p.handCount = len(self.hands[pi])
                p.deckCount = len(self.decks[pi])
            else:
                p.prize = [1] * len(self.prizes[pi])
                p.handCount = len(self.hands[pi])
                p.deckCount = len(self.decks[pi])

            p.discardCount = len(self.discards[pi])
            players.append(p)

        return State(
            players=players,
            yourIndex=your_index,
            turn=self.turn,
            result=self.result,
        )

    def to_select_info(self, player: int) -> SelectInfo:
        """生成选择信息。"""
        actions = self._generate_actions(player)
        option = []
        for a in actions:
            option.append({
                "type": a["type"],
                "description": a.get("description", a["type"]),
                "cardId": a.get("cardId"),
            })
        return SelectInfo(
            option=option,
            minCount=1 if player == self.current_player else 1,
            maxCount=1,
        )


# ============================================================
# 搜索引擎（cg.api 兼容）
# ============================================================

# 全局搜索仓库
_search_store: dict[int, "_GameState"] = {}
_next_search_id = 1


def _new_search_id() -> int:
    global _next_search_id
    sid = _next_search_id
    _next_search_id += 1
    return sid


def to_observation_class(obs_dict: dict) -> Observation:
    """dict → Observation 转换（cg.api 兼容）。"""
    if isinstance(obs_dict, Observation):
        return obs_dict
    if "select" in obs_dict and "current" in obs_dict:
        return Observation(
            select=obs_dict["select"] if isinstance(obs_dict["select"], SelectInfo) else None,
            current=obs_dict["current"] if isinstance(obs_dict["current"], State) else None,
        )
    return Observation()


def search_begin(o: Observation,
                 my_deck: list[int],
                 my_hand: list[int],
                 opp_deck: list[int],
                 opp_hand: list[int],
                 opp_prize: list[int],
                 opp_active_pred: list[int],
                 is_search: bool = False) -> SearchNode:
    """生成搜索 root 节点（cg.api 兼容）。

    用给定的 determinization（各区域的预测卡牌）构建游戏状态。
    """
    cards_db = get_sample_cards()
    atk_db = get_sample_attacks()

    # 牌组调整为 60 张（不足则复制）
    my_deck = (list(my_deck) + list(my_deck))[:60]
    opp_deck = (list(opp_deck) + list(opp_deck))[:60]

    game = _GameState(my_deck, opp_deck, cards_db, atk_db)

    if o.current is not None:
        # 从已有局面恢复（简化版：作为新游戏处理）
        pass

    sid = _new_search_id()
    _search_store[sid] = game

    your_idx = o.current.yourIndex if o.current else 0
    st = game.to_state(your_idx)
    sel = game.to_select_info(game.current_player)

    obs = Observation(select=sel, current=st)
    return SearchNode(searchId=sid, observation=obs)


def search_step(search_id: int, action: list[int]) -> SearchNode:
    """前进一步生成子节点（cg.api 兼容）。"""
    game = _search_store.get(search_id)
    if game is None:
        raise RuntimeError(f"search {search_id} not found")

    # 复制游戏状态
    new_game = copy.deepcopy(game)
    new_game.rng = random.Random()

    player = new_game.current_player
    action_idx = action[0] if action else 0

    try:
        new_game.apply_action(player, action_idx)
    except (IndexError, KeyError):
        # 非法动作 → 跳过
        pass

    sid = _new_search_id()
    _search_store[sid] = new_game

    your_idx = 0  # 默认
    st = new_game.to_state(your_idx)
    sel = new_game.to_select_info(new_game.current_player)

    obs = Observation(select=sel, current=st)
    return SearchNode(searchId=sid, observation=obs)


def search_release(search_id: int):
    """释放搜索节点（cg.api 兼容）。"""
    _search_store.pop(search_id, None)


def search_end():
    """释放全部搜索节点（cg.api 兼容）。"""
    _search_store.clear()


def all_card_data() -> list[CardData]:
    """全部卡牌数据（cg.api 兼容）。"""
    return list(get_sample_cards().values())


def all_attack() -> list[Attack]:
    """全部攻击数据（cg.api 兼容）。"""
    return list(get_sample_attacks().values())


# ============================================================
# 对战执行
# ============================================================

def run_battle(agent0, agent1,
               deck0: list[int],
               deck1: list[int],
               max_turns: int = 50) -> dict:
    """执行两体智能体对战。

    Args:
        agent0: player0 的 agent(obs_dict) -> list[int]
        agent1: player1 的 agent(obs_dict) -> list[int]
        deck0: player0 的 60 张牌组 (cardId list)
        deck1: player1 的 60 张牌组
        max_turns: 最大回合数

    Returns:
        dict: {"winner": 0|1|-1(平局), "turns": int, "result": str}
    """
    cards_db = get_sample_cards()
    atk_db = get_sample_attacks()

    game = _GameState(deck0, deck1, cards_db, atk_db)
    turn_count = 0
    winner = -1

    while turn_count < max_turns and game.result == -1:
        player = game.current_player

        # 构建观测信息
        st = game.to_state(player)
        sel = game.to_select_info(player)
        obs = {"select": sel, "current": st}

        # 让智能体选择
        agent_fn = agent0 if player == 0 else agent1
        try:
            action = agent_fn(obs)
        except Exception:
            action = [0]  # fallback

        action_idx = action[0] if action else 0
        game.apply_action(player, action_idx)

        turn_count += 1

        # 胜负检查
        if game.result != -1:
            winner = game.result

    if winner == -1:
        # 未结束时按剩余奖赏卡判定
        p0_prizes = len(game.prizes[0])
        p1_prizes = len(game.prizes[1])
        if p0_prizes < p1_prizes:
            winner = 0
        elif p1_prizes < p0_prizes:
            winner = 1

    return {
        "winner": winner,
        "turns": turn_count,
        "result": f"player {winner} wins",
    }
