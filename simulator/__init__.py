"""本地 PTCG 对战模拟器。

cg 引擎仅在 Kaggle x86-64 Linux 环境中可用。
本模拟器提供与 cg API 兼容的本地对战环境，用于开发和测试。

核心组件:
  - engine.py : 游戏引擎（Game, Player, BattleState）
  - cards.py  : 卡牌数据（基于标准赛制卡池）

接口兼容 cg.api:
  - Observation / State / Player / Pokemon
  - search_begin / search_step / search_release / search_end
"""
