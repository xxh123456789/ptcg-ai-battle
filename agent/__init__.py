"""PTCG AI Battle Challenge — 智能体模块。

本模块包含 PTCG AI 对战智能体的全部组件：

Phase 1 — 基础:
  - evaluate.py : 盘面评估函数（State 信息，无外部依赖）
  - deck_io.py  : 卡组加载
  - greedy.py   : 1-ply 贪心搜索

Phase 2 — 自回合探索:
  - turn_search.py : 滚动时域 beam 搜索
  - search_util.py : 搜索公共组件（determinization / root 生成）
  - cards.py       : 卡牌/招式数据库（需要 cg 引擎）

Phase 3 — 对手建模:
  - belief.py : 对手牌组信念采样
  - pimc.py   : PIMC (Perfect-Information Monte Carlo) 搜索

入口: main.py — Kaggle 提交用 agent() 函数
"""
