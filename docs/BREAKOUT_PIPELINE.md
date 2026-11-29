# Breakout scanner pipeline

Last verified: 2026-11-23 against `BreakoutScanner.py`, `breakout_sender.py`,
`api_server.py`, `core/breakout_receiver.py`, `core/breakout_decision.py`,
`bot_engine.py`, `scanner_config.json`, and `config.py`.

Design notes and historical sequencing live in `breakout_pipeline_plan.md`.
This page is the operator/developer runbook.

## Intent

`BreakoutScanner.py` is a **separate process**. It detects two-phase breakouts
(watchlist → alert) and POSTs a structured payload to the trading engine.
The engine validates the payload, then may open a trade through
`TradeExecutor` after risk checks.

The scanner does **not** place broker orders itself. `enable_auto_trade` in
`scanner_config.json` is unused in Python; the live switch for POSTing to the
bot is `bot_enabled`.

## Process graph

```
BreakoutScanner.py
    -> breakout_sender.BreakoutSender
         (scanner_config.json: bot_api_url, bot_api_key, bot_enabled,
          bot_min_escalation)
    -> POST /api/breakout_signal
         FastAPI in api_server.py, started by bot_engine on BOT_API_PORT
    -> core.breakout_receiver.breakout_receiver.receive_signal()
    -> core.trade_executor.TradeExecutor  (after checklist + risk_manager)
```

`bot_engine.py` also wires:

- `breakout_receiver.set_executor(...)` / `set_scanner(...)`
- `ScannerEngine` (gap / NR7 / volume / funding) into the same receiver
- a win-close callback that can schedule `market_scanner.schedule_reentry`

## How to run

From the repo root, with `venv312` active:

```powershell
# Terminal 1 — engine (also binds the breakout API)
python bot_engine.py

# Terminal 2 — dashboard (not required for scanner delivery)
python web_dashboard.py

# Terminal 3 — scanner
python BreakoutScanner.py
# or console only:
python BreakoutScanner.py --console
```

PowerShell: `StartBotEngine.ps1`, `StartWebDashboard.ps1`,
`StartBreakoutScanner.ps1`.

Defaults:

| Setting | Value | Source |
|---|---|---|
| Engine API | `http://localhost:8181` | `config.BOT_API_PORT`, `scanner_config.json` `bot_api_url` |
| Dashboard | `http://localhost:8125` | `web_dashboard.WEB_DASHBOARD_PORT` |
| Sender master switch | `bot_enabled: true` | `scanner_config.json` |
| Minimum escalation to send | `1` | `bot_min_escalation` and `config.BREAKOUT_MIN_ESCALATION` |
| Signal TTL | 60 seconds | `core/breakout_receiver.py` `SIGNAL_TTL_SEC` |
| Shared stale-breakout cap | 3 bars | `core/breakout_decision.py` `MAX_BREAKOUT_AGE_BARS` |

Health check: `GET http://localhost:8181/api/health`.

## Auth

`api_server.py` reads `config.BOT_API_KEY` (DB `api_keys` row, else the
config fallback).

- If the key is empty, **all requests are accepted** and a warning is logged
  (`BOT_API_KEY not set — all requests accepted (dev mode)`).
- If set, the scanner must send header `X-Api-Key` matching
  `scanner_config.json` `bot_api_key`.

Keep those two values in sync. Do not commit real keys; `scanner_config.json`
in git currently leaves `bot_api_key` blank.

## Payload contract

`BreakoutSignalPayload` in `api_server.py` (required unless noted):

- `event_id` — stable id per semantic event; reused on retries
- `root_event_id` / `source_event_key` — optional identity grouping
- `symbol`, `broker`, `direction` (`long`\|`short`)
- `asset_class` (`crypto`\|`stock`)
- `entry_price`, `current_price`, `move_pct`
- optional `source_price`, candle OHLC (wick check), `volume_spike`

`breakout_sender.py` and `breakout_receiver.py` share
`core.breakout_decision.escalation_meets_minimum` and `is_breakout_stale`.
Sender also keeps a local liquidity filter and an `escalation > 4` upper bound
that the receiver does not duplicate.

## Receiver checklist (high level)

`core/breakout_receiver.py` rejects or passes on:

- scanner enable flags (`core/scanner_controls.py`)
- TTL / staleness / minimum escalation
- volume spike (advisory floor 1.2; reopen profile can relax to 0.80)
- wick/body ratio, gap trap, price drift vs source tick
- RSI exhaustion bands
- stop distance caps (stock 2.5%, crypto 3.5% of price; reopen profile may
  widen distance-from-level)
- market-crash threshold
- blacklist (structured reject, same response shape as other failures)

`BREAKOUT_REOPEN_PROFILE_ENABLED=True` only relaxes **borderline** BreakoutScanner
entry vetoes. Universal risk checks in `risk_manager.py` still apply.

## Contrarian flags

In `config.py`:

- `BREAKOUT_CONTRARIAN_MODE = True` — master invert-after-checklist switch
- Per-source: `BREAKOUT_SCANNER_CONTRARIAN`, `FUNDING_SCANNER_CONTRARIAN`,
  `GAP_SCANNER_CONTRARIAN` (all default `False`)

Direction is inverted **after** the receiver checklist passes and
**immediately before** execution. Enabling a per-source flag without reading
`BREAKOUT_CONTRARIAN_SOURCE_FLAGS` will not invert that scanner.

## Position management after fill

Breakout crypto trades can take a one-shot scanner partial
(`BREAKOUT_PARTIAL_TP_ENABLED`, trigger 1.5% by default, fraction 0.35)
unless `UNIVERSAL_TP_RUNNER_ENABLED` is on — the runner owns the first
partial instead.

See [KRAKEN_RECONCILIATION.md](KRAKEN_RECONCILIATION.md) before assuming a
scanner partial left a live remainder.

## Troubleshooting

| Symptom | Check |
|---|---|
| Scanner runs, no trades | Engine up? `GET /api/health`. `bot_enabled` true? `bot_api_url` port 8181? API key match? |
| 401/403 on POST | `X-Api-Key` vs `BOT_API_KEY`; blank key on the engine disables auth entirely |
| Rejected as stale | Signal older than TTL or `bars_since > 3`; clock skew (sender stamps UTC) |
| Rejected as low escalation | `bot_min_escalation` / `BREAKOUT_MIN_ESCALATION` |
| Duplicate alerts | Sender outbox + `event_id` reuse; 30-minute per-symbol cooldown in the scanner |
| Logs | `logs/bot.log` and `logs/scanner_signals.log` (engine attaches the latter to `core.breakout_receiver` and `core.trade_executor`) |

## Related files

- `scanner_config.json` — scan cadence, alert toggles, `bot_*` delivery
- `core/event_identity.py` — event ids / Kraken `userref`
- `core/scanner_controls.py` — enable/disable individual scanners
- `docs/WEB_DASHBOARD_TECHNICAL_REFERENCE.md` — dashboard, not the scanner GUI
