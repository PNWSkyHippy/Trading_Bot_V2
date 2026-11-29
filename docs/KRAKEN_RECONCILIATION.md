# Kraken close reconciliation

Last verified: 2026-11-23 against `core/trade_executor.py`,
`core/position_monitor.py`, `core/risk_manager.py`, and `config.py`
(commit family including `3213873` “Harden Kraken reconciliation containment”).

Kraken has no public sandbox. Paper mode is a **local simulation**
(`KRAKEN_PAPER_MODE=True` in `config.py`). Fail-closed holds exist so a
confirmed live fill cannot be double-closed or silently left unprotected.

## Intent

Crypto full and partial closes must not book P&L, tax, or capital until Kraken
confirms an exact fill. Ambiguous, partial, zero, overfill, or “too good to be
true” fills persist a durable `bot_state` marker and block another broker
close.

## Config gates

| Flag | Current source default | Effect |
|---|---|---|
| `KRAKEN_ENABLED` | `True` | Crypto orders go through `KrakenExecutor` |
| `KRAKEN_PAPER_MODE` | `True` | Local simulated fills; P&L-sanity hold below is skipped |
| `KRAKEN_SHORT_LEVERAGE` | `2` | Short closes reuse this leverage so Kraken reduces the margin position instead of opening opposing spot |

Do not set `KRAKEN_PAPER_MODE=False` as part of a docs or recovery exercise.

## Full close path

`TradeExecutor.close_trade()` for `asset_class == "crypto"`:

1. If `bot_state["kraken_full_reconcile_{trade_id}"]` is already truthy, log
   `[KRAKEN FULL HOLD]` and **return without submitting** another close.
2. In-memory `_kraken_reconcile_write_failures` also blocks a retry after a
   failed marker write.
3. `kraken.close_position(...)` runs, then `_validate_kraken_full_close()`.
4. Validator requires a finite filled qty equal to the requested qty (tiny
   relative tolerance) and a positive confirmed average price.
5. Failures persist `kraken_full_reconcile_{trade_id}` JSON:
   `symbol`, `requested_qty`, `filled_qty`, `filled_avg_price`, `status`,
   `broker_order_id`, `reason`, `updated_at`.
6. Confirmed residuals get a replacement stop; if that fails, the trade is
   marked `kraken_stop_unprotected_{trade_id}` for manual work.
7. After a validated full fill, a crypto P&L move above the sanity cap
   (`max(60%, 3 × DEFAULT_STOP_LOSS_PCT)`) in **non-paper** mode:
   - persists the full-reconcile marker with reason
     `confirmed full fill exceeds P&L sanity cap`
   - calls `RiskManager.manual_halt(...)`
   - returns `False` with **no** `db.close_trade()`, tax, or capital update

`PositionMonitor._maybe_restore_missing_kraken_stop()` returns immediately
while the full-reconcile marker is set, so it will not guess a stop size.

## Partial close path

`close_partial_trade()` always returns `PartialCloseOutcome`.
`PartialCloseOutcome.__bool__` is `self.success`.

| Outcome | What the executor does |
|---|---|
| Cancellation / resolution ambiguous | `kraken_partial_reconcile_{trade_id}` hold, `success=False` |
| Zero fill | Retryable; no accounting |
| Overfill vs tracked qty | Partial hold, no accounting |
| Confirmed qty ≈ full remaining position | `success=True`, `full_fill=True`, **no local close accounting** |
| Confirmed partial qty | Records partial exit, shrinks remaining qty |

Callers:

- Universal TP runner (`_start_universal_tp_runner`) treats
  `not outcome or outcome.full_fill` as a stop — it will not place a runner
  trail on a full fill.
- Scanner partial (`_maybe_take_scanner_partial`) currently checks `if not
  success` only. Because `__bool__` is `success`, a `full_fill=True` outcome
  is truthy and the monitor can still attempt a **replacement stop** on a
  position Kraken already fully closed. Treat that as a live pitfall: if a
  scanner partial is followed by a new stop on a flat Kraken book, halt and
  reconcile; do not send a second market close.

## Marker keys (`bot_state`)

| Key | Meaning | Operator rule |
|---|---|---|
| `kraken_full_reconcile_{trade_id}` | Full-close hold | Never clear until live fill + local books match |
| `kraken_partial_reconcile_{trade_id}` | Ambiguous scanner/runner partial | Same |
| `kraken_unresolved_symbol_{symbol}` | Symbol-level unresolved order | Same |
| `kraken_stop_unprotected_{trade_id}` | Stop cancelled/missing; software SL only | Restore stop after fill is known |
| `scanner_partial_taken_{trade_id}` | One-shot scanner 35% harvest done | Do not reset to force another partial |

`docs/StuckTradesInstructions.txt` is authoritative: stuck-trade scripts must
skip rows that still have these markers. Do not invent a “clear the marker”
shortcut.

## Halt and resume

`RiskManager.manual_halt(reason)` sets an in-memory `_local_halt_reason` and
session `trading_halted=1`. Approve-trade checks re-apply that in-memory flag.

Resume (clears halt + consecutive-loss counter only):

- **Preferred while the engine is running:** dashboard chat `resume trading`
  (`RiskManager.manual_resume()` in `web_dashboard.py` /
  `intelligence/chat_interface.py`)
- `python Scripts/UnHaltBot.py` — SQLite session row only. Does **not** clear
  `_local_halt_reason` in a live process.

Resume does **not** clear Kraken markers and does **not** make a second
`close_trade()` safe.

## Recovery checklist

1. Confirm paper vs live: `KRAKEN_PAPER_MODE` in `config.py`.
2. Read `logs/bot.log` for `[KRAKEN FULL HOLD]`, `[PNL SANITY]`,
   `[PARTIAL ZERO FILL]`.
3. Query `bot_state` for the marker keys above (schema: `key`, `value`,
   `updated`). Inspect JSON `reason`, `filled_qty`, `broker_order_id`.
4. On Kraken (live only): match order id / filled qty / average price.
5. Only after the broker and DB agree, book the local close through a
   deliberate operator process. Do not call `close_trade()` again while the
   full-reconcile marker is set — that path is designed to no-op the broker
   submit.
6. If trading is halted, resume via chat **after** the hold is understood.
7. Regression entry points (no network): `Scripts/test_kraken_full_exit.py`
   and `Scripts/test_kraken_fill_quantity.py`.

## Related code

- `core/trade_executor.py` — `close_trade`, `_validate_kraken_full_close`,
  `_persist_kraken_full_reconcile`, `close_partial_trade`
- `core/kraken_executor.py` — `close_position`, `close_scanner_partial`
- `core/position_monitor.py` — scanner partial, TP runner, stop restore
- `core/risk_manager.py` — `manual_halt` / `manual_resume`
