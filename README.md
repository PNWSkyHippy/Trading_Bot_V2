# Trading Bot V2

Autonomous day-trading stack: scheduled strategy engine, HTML dashboard, and a
separate breakout scanner that posts signals into the engine.

This root README is the GitHub landing page. Full setup lives in
[`docs/README.md`](docs/README.md). Index of guides:
[`docs/REFERENCE_DOCS.md`](docs/REFERENCE_DOCS.md).

## What runs

| Process | Entry point | Default URL / port |
|---|---|---|
| Trading engine + breakout API | `python bot_engine.py` | Breakout API `http://localhost:8181` |
| HTML dashboard | `python web_dashboard.py` | `http://localhost:8125` |
| Breakout scanner GUI | `python BreakoutScanner.py` | Posts to the engine API |

Windows helpers: `StartBotEngine.ps1`, `StartWebDashboard.ps1`,
`StartBreakoutScanner.ps1`. `start_bot.bat` still hard-codes a machine-local
path; prefer the PowerShell starters from the repo root.

## Quick start

Python **3.12** is required (`requirements.txt` / `.python-version`).

```powershell
python -m venv venv312
venv312\Scripts\activate
pip install -r requirements.txt
copy .env.template .env
# Fill Alpaca (required for stocks) and optional Kraken / Anthropic / email keys
python bot_engine.py
# other terminal:
python web_dashboard.py
```

Constraints verified in source:

- Alpaca paper URL is the default (`ALPACA_BASE_URL` / `.env.template`).
- Kraken crypto execution is enabled with **paper mode on** (`KRAKEN_ENABLED=True`,
  `KRAKEN_PAPER_MODE=True` in `config.py`). Live Kraken is a separate, explicit
  config change.
- Coinbase keys in `.env.template` are legacy; crypto orders route through Kraken.
- Dashboard auth recovery is at `http://localhost:8125/setup` and `/recover`.

## Architecture (live path)

```
scanners/market_scanner.py
  -> strategies/strategy_engine.py     (25 strategy instances; highest score per symbol)
      -> core/risk_manager.py          (sizing, daily loss halt, consecutive-loss halt)
      -> core/trade_executor.py        (Alpaca / IBKR stocks, Kraken crypto)
      -> data/database.py              (SQLite)

BreakoutScanner.py
  -> breakout_sender.py                (scanner_config.json bot_api_url)
  -> api_server.py :8181               (started by bot_engine)
  -> core/breakout_receiver.py
  -> core/trade_executor.py
```

`core/strategy_registry.py` is the canonical name map for backtester / dashboard
dropdowns (more keys than the live engine instantiates). Do not treat
`AGENTS.md` strategy counts as current — check `strategy_engine.py` and the
`strategy_*_enabled` rows in `bot_state`.

## Operator runbooks

| Doc | Use when |
|---|---|
| [docs/README.md](docs/README.md) | First-time install and API keys |
| [docs/KRAKEN_RECONCILIATION.md](docs/KRAKEN_RECONCILIATION.md) | Crypto close holds, halt after a full-fill mismatch |
| [docs/BREAKOUT_PIPELINE.md](docs/BREAKOUT_PIPELINE.md) | Scanner → API → receiver wiring and pitfalls |
| [docs/StuckTradesInstructions.txt](docs/StuckTradesInstructions.txt) | Stuck closes (never clear Kraken reconcile markers) |
| [docs/CHAT_COMMANDS.md](docs/CHAT_COMMANDS.md) | Dashboard chat (`pause trading` / `resume trading`) |
| [docs/WEB_DASHBOARD_TECHNICAL_REFERENCE.md](docs/WEB_DASHBOARD_TECHNICAL_REFERENCE.md) | Dashboard endpoints and panels |
| [docs/ADDING_A_STRATEGY.md](docs/ADDING_A_STRATEGY.md) | Adding a strategy without breaking backtest/live exits |
| [docs/CARD_GAMES.md](docs/CARD_GAMES.md) | Tk game console, solitaire engine, blackjack, pyramid (`Ron/Code/`) |
| [docs/VIEWER3D.md](docs/VIEWER3D.md) | 3D viewer, Turtle Studio, MCP live control (`Ron/Code/3dViewerApp`) |

## Halt / resume

Preferred: dashboard chat `resume trading` (`RiskManager.manual_resume()`).
That clears both the in-memory halt and the SQLite session row.

`python Scripts/UnHaltBot.py` only writes `trading_halted=0` to the session
row. If `bot_engine.py` is still running, `RiskManager._local_halt_reason`
keeps the process halted until `manual_resume()` or a restart.

If a `kraken_full_reconcile_*` marker is set, resume does **not** mean it is
safe to close that symbol again — follow [docs/KRAKEN_RECONCILIATION.md](docs/KRAKEN_RECONCILIATION.md).

## Risk defaults (`config.py`)

| Setting | Current value |
|---|---|
| `MAX_POSITION_PCT` | 2.0 |
| `DEFAULT_STOP_LOSS_PCT` | 1.5 |
| `DEFAULT_TAKE_PROFIT_PCT` | 3.0 |
| `TRAILING_STOP_PCT` | 1.5 |
| `MAX_DAILY_LOSS_PCT` | 15.0 |
| `MAX_CONSECUTIVE_LOSSES` | 10 |
| `MAX_OPEN_POSITIONS` | 30 |
| `MIN_SIGNAL_CONFIDENCE` | 0.65 |
| `SETTLEMENT_DAYS` | 1 (T+1) |

Stock regular-session gate in `bot_engine.py` is 10:00–15:45 **America/New_York**.
`schedule.at()` times are machine-local (Pacific on the development host).

## Security

- Copy `.env.template` → `.env`. Never commit `.env`.
- Do not paste live API keys, Tradovate tokens, or `BOT_API_KEY` values into
  docs, issues, or chat logs.
- Keep `scanner_config.json` `bot_api_key` in sync with the engine's
  `BOT_API_KEY` without checking real secrets into git.
