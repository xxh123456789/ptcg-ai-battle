"""本地模拟器用卡牌定义。

提供与 cg API 兼容的数据类。
实际卡池的子集（用于测试的代表性卡牌）。
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional


# ============================================================
# 能量种类
# ============================================================
ENERGY_TYPES = {
    0: "无色",
    1: "草",
    2: "炎",
    3: "水",
    4: "雷",
    5: "超",
    6: "斗",
    7: "恶",
    8: "钢",
    9: "龙",
    10: "妖精",
    11: "彩虹",  # 任意 1 点万能能量
}

# 能量常量（与 evaluate.py 共用）
COLORLESS = 0
RAINBOW = 11


# ============================================================
# 攻击数据
# ============================================================
@dataclass
class Attack:
    attackId: int
    name: str
    damage: int
    energies: list[int] = field(default_factory=list)  # 费用 [WATER, WATER, COLORLESS] 等
    effect: Optional[str] = None


# ============================================================
# 卡牌数据
# ============================================================
@dataclass
class CardData:
    cardId: int
    name: str
    cardType: str  # "pokemon", "trainer", "energy"
    energyType: int  # 宝可梦的属性（ENERGY_TYPES）
    hp: int = 0
    maxHp: int = 0
    ex: bool = False
    megaEx: bool = False
    stage: int = 0  # 0=基本, 1=1阶进化, 2=2阶进化
    evolves_from: Optional[int] = None
    attacks: list[int] = field(default_factory=list)  # attackId
    weakness: Optional[int] = None  # 弱点属性
    resistance: Optional[int] = None  # 抗性属性
    ability_name: Optional[str] = None
    ability_effect: Optional[str] = None


# ============================================================
# 示例卡牌定义（测试用）
# ============================================================

def _make_sample_cards() -> dict[int, CardData]:
    """定义测试用的代表性卡牌。"""
    cards = {}

    # --- 基本能量宝可梦（bot 向=无需进化） ---

    # Abomasnow ex (Mega) - HP350 墙壁
    cards[1] = CardData(
        cardId=1, name="Mega Abomasnow ex", cardType="pokemon",
        energyType=3, hp=350, maxHp=350,
        ex=True, megaEx=True, stage=1,
        attacks=[101, 102],
        weakness=2, resistance=None,
    )

    # Kyogre（非ex 副打手）
    cards[2] = CardData(
        cardId=2, name="Kyogre", cardType="pokemon",
        energyType=3, hp=130, maxHp=130,
        ex=False, stage=0,
        attacks=[201],
        weakness=4, resistance=None,
    )

    # Dunsparce → Dudunsparce（抽牌引擎）
    cards[3] = CardData(
        cardId=3, name="Dunsparce", cardType="pokemon",
        energyType=0, hp=60, maxHp=60,
        ex=False, stage=0,
        attacks=[301],
        weakness=6, resistance=None,
    )

    cards[4] = CardData(
        cardId=4, name="Dudunsparce", cardType="pokemon",
        energyType=0, hp=100, maxHp=100,
        ex=False, stage=1, evolves_from=3,
        attacks=[401],
        weakness=6, resistance=None,
        ability_name="Run Away Draw",
        ability_effect="每回合抽 3 张牌",
    )

    # Crustle（ex 无效特性）
    cards[5] = CardData(
        cardId=5, name="Crustle", cardType="pokemon",
        energyType=1, hp=140, maxHp=140,
        ex=False, stage=1, evolves_from=6,
        attacks=[501],
        weakness=2, resistance=None,
        ability_name="Mysterious Rock Inn",
        ability_effect="免疫对手 ex 宝可梦造成的伤害",
    )

    cards[6] = CardData(
        cardId=6, name="Dwebble", cardType="pokemon",
        energyType=1, hp=70, maxHp=70,
        ex=False, stage=0,
        attacks=[601, 602],
        weakness=2, resistance=None,
    )

    # Mega Lucario ex
    cards[7] = CardData(
        cardId=7, name="Mega Lucario ex", cardType="pokemon",
        energyType=6, hp=270, maxHp=270,
        ex=True, megaEx=True, stage=1,
        attacks=[701],
        weakness=5, resistance=None,
    )

    cards[8] = CardData(
        cardId=8, name="Riolu", cardType="pokemon",
        energyType=6, hp=60, maxHp=60,
        ex=False, stage=0,
        attacks=[801],
        weakness=5, resistance=None,
    )

    # Alakazam（非ex 组合技）
    cards[9] = CardData(
        cardId=9, name="Alakazam", cardType="pokemon",
        energyType=5, hp=150, maxHp=150,
        ex=False, stage=2,
        attacks=[901],
        weakness=7, resistance=None,
        ability_name="Psychic Draw",
        ability_effect="进化时抽牌",
    )

    cards[10] = CardData(
        cardId=10, name="Abra", cardType="pokemon",
        energyType=5, hp=50, maxHp=50,
        ex=False, stage=0,
        attacks=[],
        weakness=7, resistance=None,
    )

    # --- 训练家卡 ---
    cards[20] = CardData(
        cardId=20, name="Lillie's Determination", cardType="trainer",
        energyType=0,
    )
    cards[21] = CardData(
        cardId=21, name="Cyrano", cardType="trainer",
        energyType=0,
    )
    cards[22] = CardData(
        cardId=22, name="Waitress", cardType="trainer",
        energyType=0,
    )
    cards[23] = CardData(
        cardId=23, name="Boss's Orders", cardType="trainer",
        energyType=0,
    )
    cards[24] = CardData(
        cardId=24, name="Master Ball", cardType="trainer",
        energyType=0,  # ACE SPEC
    )
    cards[25] = CardData(
        cardId=25, name="Poke Pad", cardType="trainer",
        energyType=0,
    )
    cards[26] = CardData(
        cardId=26, name="Mega Signal", cardType="trainer",
        energyType=0,
    )
    cards[27] = CardData(
        cardId=27, name="Maximum Belt", cardType="trainer",
        energyType=0,  # ACE SPEC: 对 ex +50 伤害
    )
    cards[28] = CardData(
        cardId=28, name="Switch", cardType="trainer",
        energyType=0,
    )

    # --- 能量 ---
    cards[30] = CardData(
        cardId=30, name="Water Energy", cardType="energy",
        energyType=3,
    )
    cards[31] = CardData(
        cardId=31, name="Fighting Energy", cardType="energy",
        energyType=6,
    )
    cards[32] = CardData(
        cardId=32, name="Grass Energy", cardType="energy",
        energyType=1,
    )
    cards[33] = CardData(
        cardId=33, name="Psychic Energy", cardType="energy",
        energyType=5,
    )
    cards[34] = CardData(
        cardId=34, name="Fire Energy", cardType="energy",
        energyType=2,
    )

    return cards


def _make_sample_attacks() -> dict[int, Attack]:
    """测试用攻击数据。"""
    attacks = {}

    # Mega Abomasnow ex: Avalanche（水水无）
    attacks[101] = Attack(
        attackId=101, name="Avalanche",
        damage=130, energies=[3, 3, 0],
    )
    # Mega Abomasnow ex: Ice Hammer（水水水无）
    attacks[102] = Attack(
        attackId=102, name="Ice Hammer",
        damage=180, energies=[3, 3, 3, 0],
    )

    # Kyogre: Hydro Splash（水无）
    attacks[201] = Attack(
        attackId=201, name="Hydro Splash",
        damage=50, energies=[3, 0],
    )

    # Dunsparce: Find a Friend（无）
    attacks[301] = Attack(
        attackId=301, name="Find a Friend",
        damage=0, energies=[0],
    )

    # Dudunsparce: Hyper Voice（无无无）
    attacks[401] = Attack(
        attackId=401, name="Hyper Voice",
        damage=80, energies=[0, 0, 0],
    )

    # Crustle: Superb Scissors（草无无）
    attacks[501] = Attack(
        attackId=501, name="Superb Scissors",
        damage=120, energies=[1, 0, 0],
    )

    # Dwebble: Ascension（无）
    attacks[601] = Attack(
        attackId=601, name="Ascension",
        damage=0, energies=[0],
    )
    # Dwebble: Gnaw（草无）
    attacks[602] = Attack(
        attackId=602, name="Gnaw",
        damage=20, energies=[1, 0],
    )

    # Mega Lucario ex: Aura Strike（斗斗无）
    attacks[701] = Attack(
        attackId=701, name="Aura Strike",
        damage=200, energies=[6, 6, 0],
    )

    # Riolu: Punch（斗无）
    attacks[801] = Attack(
        attackId=801, name="Punch",
        damage=30, energies=[6, 0],
    )

    # Alakazam: Powerful Hand（超超）
    attacks[901] = Attack(
        attackId=901, name="Powerful Hand",
        damage=0, energies=[5, 5],  # 伤害 = 手牌数×2（效果类）
    )

    return attacks


# 全局单例
_SAMPLE_CARDS: dict[int, CardData] | None = None
_SAMPLE_ATTACKS: dict[int, Attack] | None = None


def get_sample_cards() -> dict[int, CardData]:
    global _SAMPLE_CARDS
    if _SAMPLE_CARDS is None:
        _SAMPLE_CARDS = _make_sample_cards()
    return _SAMPLE_CARDS


def get_sample_attacks() -> dict[int, Attack]:
    global _SAMPLE_ATTACKS
    if _SAMPLE_ATTACKS is None:
        _SAMPLE_ATTACKS = _make_sample_attacks()
    return _SAMPLE_ATTACKS
