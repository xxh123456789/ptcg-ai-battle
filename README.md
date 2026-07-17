# PTCG AI Battle Agent

A search-based Pokémon TCG AI agent for the **PTCG AI Battle Challenge** (The Pokémon Company × Kaggle).

Built on classical game-tree search with a handcrafted evaluation function — no neural network, no training required.

## Approach

Instead of RL or value networks, this agent uses **deterministic search** with a multi-level architecture that scales depth to available time:

| Tier | Algorithm | Description | Latency |
|------|-----------|-------------|---------|
| 3 | **PIMC** | Perfect Information Monte Carlo with opponent belief sampling. Samples K determinized worlds, evaluates by world-mean argmax. | ≤8s |
| 2 | **Beam Search** | Receding-horizon search within own turn. Beam width 6, max depth 18. | ~0.15s |
| 1 | **Greedy 1-ply** | Pick the single best action by evaluation score. Guaranteed safe fallback. | ~0.03s |

## Evaluation Function

Scores board states via a weighted linear combination of 10+ features:

| Factor | Weight | Description |
|--------|--------|-------------|
| Prize differential | 100.0 | Fewer remaining prizes = closer to winning |
| Missing Active penalty | 250.0 | Maximum penalty for no Active Pokémon |
| HP total | 0.05 / 0.045 | Self / opponent survivability |
| Energy | 3.0 / 0.5 | Active / Bench energy (prioritize attacking) |
| Hand size | 1.5 / 1.0 | Card advantage |
| Status conditions | 8.0 | Poison, burn, paralysis, confusion, sleep |
| Deck-out risk | 40.0 | Running out of cards |

## Self-Play Results

| Matchup | Win Rate | Notes |
|---------|----------|-------|
| Greedy vs Random | **85%** | Baseline |
| Beam Search vs Greedy | **60%** | +70 ELO |
| PIMC vs Beam | — | In progress |

## Project Structure

```
ptcg-ai/
├── agent/                   # Submission agent module
│   ├── main.py              # Entry point: agent() (Kaggle interface)
│   ├── evaluate.py          # Board state evaluator (no engine dependency)
│   ├── greedy.py            # 1-ply greedy search
│   ├── turn_search.py       # Beam search
│   ├── pimc.py              # PIMC with opponent belief
│   ├── belief.py            # Opponent deck belief sampling
│   ├── search_util.py       # Shared search utilities (determinization)
│   ├── cards.py             # Card database (cg / simulator dual backend)
│   ├── deck_io.py           # Deck loading
│   └── deck.csv             # 60-card deck
├── simulator/               # Local game engine (cg replacement for macOS dev)
│   ├── engine.py            # Game engine + cg API compatibility layer
│   └── cards.py             # Example card data
├── arena/                   # Self-play tools
│   └── selfplay.py          # Head-to-head win rate measurement
├── tests/                   # Tests
│   ├── test_evaluate.py     # Evaluation function (11 tests)
│   └── test_simulator.py    # Simulator engine (5 tests)
├── tools/
│   └── build_submission.sh  # Kaggle submission packager
└── README.md
```

## Design Decisions

- **ADR-000**: Search-first over RL (CPU inference, 2-month dev cycle)
- **ADR-001**: Self-turn deterministic / opponent-turn probabilistic asymmetry
- **ADR-002**: Determinization maps to `search_begin` hidden info parameters
- **ADR-004**: Safety-first — multi-level fallback guarantees zero timeout/exception
- **ADR-007**: Evaluation v1 uses only State info (no card_data dependency)
- **ADR-026**: Kaggle import ordering fix

Architecture inspired by [takepon7/ptcg-ai-battle](https://github.com/takepon7/ptcg-ai-battle).

## Quick Start

```bash
# 1. Run evaluation tests
python tests/test_evaluate.py

# 2. Run simulator tests
python tests/test_simulator.py

# 3. Self-play: greedy vs random (10 games)
python arena/selfplay.py --agent1 greedy --agent2 random --games 10

# 4. Self-play: beam search vs greedy (50 games)
python arena/selfplay.py --agent1 turn_search --agent2 greedy --games 50

# 5. Build Kaggle submission package
bash tools/build_submission.sh
```

## Environment Compatibility

| Scenario | cg engine | Behavior |
|----------|-----------|----------|
| Kaggle (Linux x86-64) | ✅ Available | Full turn_search / PIMC |
| Docker (linux/amd64) | ✅ Available | Same as Kaggle |
| macOS (arm64) dev | ❌ Unavailable | Simulator fallback |

## License

MIT
