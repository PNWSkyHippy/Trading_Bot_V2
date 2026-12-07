# Reference Documents Index
Last updated: 2026-12-07

This file lists every reference and guide document in the repo.
Read these when you need to understand how something works,
add a new strategy, or troubleshoot a component.

Start at the **repo-root** `README.md` (GitHub landing page), then this folder's
`README.md` for install details.

---

## 📖 Docs folder (Read First)

| File | Purpose |
|---|---|
| `../README.md` | GitHub landing page, ports, architecture sketch |
| `README.md` | Installation guide, first-time setup, requirements |
| `KRAKEN_RECONCILIATION.md` | Kraken fail-closed full/partial holds and halt recovery |
| `BREAKOUT_PIPELINE.md` | BreakoutScanner → API :8181 → receiver → executor |
| `CARD_GAMES.md` | Tk game console, shared solitaire engine, blackjack, pyramid |
| `VIEWER3D.md` | 3D viewer, Turtle Studio, MCP live control (`Ron/Code/3dViewerApp`) |
| `CHAT_COMMANDS.md` | Every dashboard chat command with examples |
| `WEB_DASHBOARD_TECHNICAL_REFERENCE.md` | Live HTML dashboard architecture and JSON endpoints |
| `ADDING_A_STRATEGY.md` | Touchpoint checklist when adding a strategy |
| `StuckTradesInstructions.txt` | Stuck-close order; never clear Kraken reconcile markers |
| `REFERENCE_DOCS.md` | This file — index of all reference documents |
| `project_summary.md` | Architecture overview (lowercase filename) |
| `AGENTS.md` (repo root) | Codex/agent working notes — verify counts against source |
| `.env.template` | Template for your API keys — copy to `.env` and fill in |
| `config.py` | All configurable settings — position sizes, stop loss %, watchlists |
| `requirements.txt` | Python package dependencies |
| `FileMap.txt` | Older file-structure sketch; prefer `core/strategy_registry.py` |

---

## 📊 Strategies (`strategies/`)

| File | Purpose |
|---|---|
| `strategies/INTEGRATION_GUIDE.py` | **How to add a new strategy** — read this before writing any new strategy |
| `docs/ADDING_A_STRATEGY.md` | Integration checklist (backtester, monitor, chat) |
| `strategies/base_strategy.py` | Abstract base class all strategies inherit from |
| `strategies/strategy_engine.py` | Live orchestrator — **25 instances**, dedupe, auto-disable |
| `core/strategy_registry.py` | Canonical name map for backtester / dashboard / optimizer |

Enabled/disabled state is **not** this table. It is `bot_state.strategy_{name}_enabled`
overriding each class default. Use startup logs or chat `list strategies`.

---

## 🏦 Brokers & Data (`core/`, `data/`)

| File | Purpose |
|---|---|
| `data/BROKER_INTEGRATION_GUIDE.py` | **How to add a new broker** — step by step |
| `core/trade_executor.py` | Routes orders to correct broker, bracket order handling |
| `core/broker_manager.py` | Multi-broker management, balance tracking |
| `core/ibkr_executor.py` | Interactive Brokers integration (needs TWS running) |
| `core/kraken_executor.py` | Kraken crypto trading via CCXT |

---

## 🛡️ Risk & Position Management

| File | Purpose |
|---|---|
| `core/risk_manager.py` | ALL risk rules — position sizing, stop loss, daily limits |
| `core/position_monitor.py` | Watches open trades — trailing stops, stale check, VWAP exit |
| `core/settlement_tracker.py` | T+1 settlement tracking (`SETTLEMENT_DAYS=1` in config.py) |
| `core/startup_reconciler.py` | Startup DB-vs-broker ghost-trade cleanup |

---

## 🤖 Intelligence & AI

| File | Purpose |
|---|---|
| `intelligence/chat_interface.py` | Haiku chat bot — pre-parse commands, morning scan |
| `intelligence/condition_detector.py` | Market condition classifier (trending/ranging/volatile) |
| `intelligence/ml_scorer.py` | Random Forest ML model, learns from trade history |
| `intelligence/backtester.py` | Historical backtesting engine |

---

## 🛠️ Utility Scripts (Root)

| File | Purpose | When to use |
|---|---|---|
| Dashboard chat `resume trading` | `RiskManager.manual_resume()` | Bot halted while the engine is running |
| `Scripts/UnHaltBot.py` | Clears SQLite `trading_halted` only | Offline / after crash; does not clear in-memory halt |
| `Scripts/clear_stuck_trades.py` | Resets close-stuck flags; skips Kraken holds | Ghost retries after reading `StuckTradesInstructions.txt` |
| `Scripts/Enable_Strat.py` / `Disable_Strat.py` | Toggle `strategy_{name}_enabled` | Chat `enable` / `disable` also works |
| `StartBotEngine.ps1` | Launch `bot_engine.py` from repo root | Preferred over `start_bot.bat` (hard-coded path) |
| `StartWebDashboard.ps1` | Launch dashboard on port 8125 | Day-to-day UI |

---

## 📊 Watchlists (`watchlists/`)

| File | Purpose |
|---|---|
| `watchlists/crypto.txt` | Crypto pairs scanned 24/7 |
| `watchlists/stocks.txt` | Stock symbols scanned Mon-Fri 10-3:45 ET (if separate from config.py) |

---

## ⬇️ Reading Order for New Installers

1. Repo-root `README.md` — ports, process map, risk defaults
2. `docs/README.md` — install Python, clone repo, set up `.env`
3. `.env.template` — understand what API keys are needed
4. `config.py` — review all settings, adjust position sizes, watchlists
5. `docs/BREAKOUT_PIPELINE.md` and `docs/KRAKEN_RECONCILIATION.md` — live ops
6. `CHAT_COMMANDS.md` — how to talk to the bot
7. `docs/ADDING_A_STRATEGY.md` / `strategies/INTEGRATION_GUIDE.py` — add strategies

---

## 🃏 Card table (`Ron/Code/`, not live trading)

| File | Purpose |
|---|---|
| `docs/CARD_GAMES.md` | Console, engine, rules, tests, asset pitfalls |
| `Ron/Code/TKGameConsole.py` | Marquee launcher (Blackjack / Solitaire / Klondike + arcade) |
| `Ron/Code/card_game_logic.py` | Shared `CardGame` engine — copy `TKKlondike.py` to add a table |
| `Ron/Code/TKKlondike.py` | New Klondike (template) |
| `Ron/Code/TKPyramid.py` | Pyramid variant set (not on the console) |
| `Ron/Code/TKSolitaire.py` | Legacy Klondike only (console “Solitaire” row) |
| `Ron/Code/TKBlackjack.py` | Four-station blackjack engine + canvas |
| `Ron/Code/test_TKBlackjack_insurance.py` | Insurance peek / push payouts |
| `Ron/Code/test_TKBlackjack_rebet.py` | Rebet must not reuse credited win chips |
| `Ron/Code/test_TKSolitaire_drag.py` | Drag, undo, foundation, fireworks |
| `Ron/Code/test_TKPyramid_*.py` | Pyramid deal / pairing / Giza |

## 🎨 3D viewer (`Ron/Code/3dViewerApp/`, not live trading)

| File | Purpose |
|---|---|
| `docs/VIEWER3D.md` | Which copy is live, launch, Turtle Studio, MCP, pitfalls |
| `Ron/Code/3dViewerApp/viewer3d.py` | Scene editor (`--classic` = Tk viewport) |
| `Ron/Code/3dViewerApp/turtle_gui.py` | Turtle Studio window |
| `Ron/Code/3dViewerApp/mcp3d_server.py` | stdio MCP server |
| `Ron/Code/3dViewerApp/MCP_REFERENCE.md` | Full MCP / verb / LOGO catalog |
| `Ron/Code/RayStudio/README.md` | Copied viewer + TkRay_Tracer handoff |
