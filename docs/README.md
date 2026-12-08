# Autonomous Day Trading Bot v2

A fully autonomous AI-powered day trading bot with:
- **25 live strategy instances** in `strategies/strategy_engine.py` (plus extra backtester names in `core/strategy_registry.py`)
- **HTML dashboard** (`web_dashboard.py` on port 8125) with live P&L, positions, backtester
- **Claude AI chat interface** (Haiku) for natural language control
- **Multi-broker support**: Alpaca (stocks), Kraken (crypto), optional IBKR
- **IRS Form 8949** compatible tax records
- **Risk management**: position limits, trailing stops, daily loss ceiling

---

## ⚠️ Disclaimer

This bot trades real money. Paper trading mode is enabled by default.
**Test thoroughly in paper mode before switching to live trading.**
Past backtest performance does not guarantee future results.

---

## ⚙️ Requirements

- **Python 3.12** (required — tested on 3.12 only)
- **Windows 10/11** (developed on Windows, Linux/Mac may work)
- **Git** for version control
- **4GB+ RAM** recommended

---

## 🚀 Installation

### Step 1 — Clone the repo
```powershell
git clone https://github.com/PNWSkyHippy/Trading_Bot_V2.git
cd Trading_Bot_V2
```

### Step 2 — Create Python virtual environment
```powershell
python -m venv venv312
venv312\Scripts\activate
```

### Step 3 — Install dependencies
```powershell
pip install -r requirements.txt
```

### Step 4 — Set up API keys
Copy the template and fill in your keys:
```powershell
copy .env.template .env
notepad .env
```

See **API Keys** section below for where to get each key.

### Step 5 — Configure settings
Open `config.py` and review/adjust:
- `STARTING_CAPITAL` — your starting capital amount
- `MAX_POSITION_PCT` — max % of capital per trade (default 2%)
- `DEFAULT_STOP_LOSS_PCT` — stop loss % (default 1.5%)
- `DEFAULT_TAKE_PROFIT_PCT` — take profit % (default 3%)
- `STOCK_WATCHLIST` — stocks to scan
- `CRYPTO_WATCHLIST` — crypto pairs to scan

### Step 6 — Start the bot
```powershell
# Terminal 1: Start the trading engine
python bot_engine.py

# Terminal 2: Start the dashboard
python web_dashboard.py
```

Dashboard opens at http://localhost:8125. First-run setup is
`http://localhost:8125/setup`; lockout recovery is `/recover`.
The trading engine also binds the breakout API on http://localhost:8181
(see `BREAKOUT_PIPELINE.md`).

---

## 🔑 API Keys

All keys go in your `.env` file. Never commit `.env` to git.

| Key | Where to get it | Required? |
|---|---|---|
| `ALPACA_API_KEY` | [alpaca.markets](https://alpaca.markets) → Paper Trading | Yes |
| `ALPACA_SECRET_KEY` | Same as above | Yes |
| `KRAKEN_API_KEY` | [Kraken API](https://www.kraken.com/u/security/api) | Optional (crypto; paper-simulated until `KRAKEN_PAPER_MODE=False`) |
| `KRAKEN_SECRET_KEY` | Same as above | Optional |
| `ANTHROPIC_API_KEY` | [console.anthropic.com](https://console.anthropic.com) | For chat / advisory review |
| `EMAIL_SENDER` | Your Gmail address | For daily reports |
| `EMAIL_PASSWORD` | Gmail App Password (not regular password) | For daily reports |
| `EMAIL_RECIPIENT` | Where to send reports | For daily reports |

Coinbase keys in `.env.template` are unused. Crypto execution routes through Kraken.

### Alpaca Setup
- Sign up at alpaca.markets
- Go to **Paper Trading** → Generate API keys
- Use paper URL: `https://paper-api.alpaca.markets`
- For live trading change to: `https://api.alpaca.markets`

### Gmail App Password
- Google Account → Security → 2-Step Verification → App Passwords
- Generate a password for "Mail"
- Use that 16-character password as `EMAIL_PASSWORD`

---

## 📦 Key Configurable Settings (`config.py`)

```python
# Position sizing (config.py — verify before changing)
MAX_POSITION_PCT = 2.0          # Max % of capital per trade
DEFAULT_STOP_LOSS_PCT = 1.5     # Stop loss %
DEFAULT_TAKE_PROFIT_PCT = 3.0   # Take profit %
TRAILING_STOP_PCT = 1.5         # Trailing stop gap %

# Daily limits
MAX_DAILY_LOSS_PCT = 15.0       # Halt trading if down this % in a day
MAX_CONSECUTIVE_LOSSES = 10     # Halt after this many losses in a row
MAX_OPEN_POSITIONS = 30         # Max simultaneous trades
SETTLEMENT_DAYS = 1             # T+1 cash-account settlement

# Scan intervals
STOCK_SCAN_INTERVAL_SEC = 60    # Stock scan every 60 seconds
CRYPTO_SCAN_INTERVAL_SEC = 300  # Crypto scan every 5 minutes

# Broker mode
ALPACA_BASE_URL = "https://paper-api.alpaca.markets"  # Change for live
KRAKEN_PAPER_MODE = True        # Local crypto simulation; no Kraken sandbox
```

---

## 💻 Dashboard

Open the dashboard URL after running `python web_dashboard.py`.

The current live dashboard is the HTML dashboard served by `web_dashboard.py` on
`http://localhost:8125`. It uses the files in `Html-Files/` for the browser UI
and JSON endpoints in `web_dashboard.py` for bot/database/watchlist/backtester
actions. For implementation details, see `WEB_DASHBOARD_TECHNICAL_REFERENCE.md`.

**Sections:**
- **Top metrics** — capital, daily P&L, open positions, win rate
- **Capital growth chart** — 30-day equity curve
- **Open positions** — live P&L, trailing stops, close button
- **Manual trade entry** — open a trade you spotted yourself
- **Today's trade log** — all closed trades with exit reason
- **Backtester** — test any strategy on historical data
- **Chat interface** — talk to the bot in plain English
- **Sidebar** — risk controls, bot restart, tax export, withdrawals

---

## 🤖 Chat Interface

Type commands in the dashboard chat box. See `CHAT_COMMANDS.md` for the full list.

Quick reference:
```
morning scan          → Top trading candidates for the day
enable orb_breakout   → Enable a strategy
disable grid_bot      → Disable a strategy
list strategies       → Show live strategy ON/OFF status
pause trading         → Halt new trades
resume trading        → Resume trading
withdraw $500 for rent → Record a withdrawal
show my stats         → Full performance summary
```

---

## ⭐ Strategies

`strategies/strategy_engine.py` currently instantiates **25** strategy objects
and keeps the highest score per symbol. `core/strategy_registry.py` lists
additional names for the backtester and dashboard dropdowns — those extras are
not all live-wired. Enabled/disabled state is stored as
`strategy_{name}_enabled` in `bot_state` (overrides class defaults).

See `strategies/INTEGRATION_GUIDE.py` and `docs/ADDING_A_STRATEGY.md` to add
one. Check startup logs or chat `list strategies` for the live ON/OFF map
instead of this table.

| Strategy | Style | Default |
|---|---|---|
| RSI Momentum | Momentum | Disabled |
| Bollinger Breakout | Breakout + OBV | **Enabled** |
| EMA Crossover | Trend | Disabled |
| Mean Reversion | Mean reversion | **Enabled** |
| Scalp Master | Scalping | **Enabled** |
| Swing Trader | Swing | Disabled |
| Grid Bot | Range | Disabled |
| DCA Accumulator | Accumulation | **Enabled** |
| VWAP Momentum | VWAP trend | **Enabled** |
| Hammer Reversal | Reversal (SOL only) | **Enabled** |
| ORB Breakout | Opening range | **Enabled** |

---

## 📧 Daily Reports

At 5 PM ET the bot emails an HTML report with:
- P&L summary, win rate, trade log
- Strategy performance breakdown
- Claude AI activity log (what Haiku did)
- Capital growth chart

Set `EMAIL_SENDER`, `EMAIL_PASSWORD`, `EMAIL_RECIPIENT` in `.env` to enable.

---

## 🛠️ Troubleshooting

| Problem | Fix |
|---|---|
| Bot halted, won't resume | Dashboard chat `resume trading` (in-process). `python Scripts/UnHaltBot.py` only clears the DB session row. If a Kraken hold is set, see `KRAKEN_RECONCILIATION.md` first. |
| Ghost positions in dashboard | Use dashboard **Close Now** button |
| P&L % wrong after restart | Fixed in latest version — git pull |
| Haiku won't enable a strategy | Dashboard chat `enable <strategy_name>` / `disable <strategy_name>` |
| Strategy not firing | Check `bot_state` table in DB Browser for `strategy_X_enabled` |
| No trades executing | Check `logs/bot.log` for signal details |
| Dashboard won't load | Ensure `python web_dashboard.py` is running |

---

## 📖 Documentation

| File | Purpose |
|---|---|
| `REFERENCE_DOCS.md` | Index of all reference documents |
| `KRAKEN_RECONCILIATION.md` | Crypto full/partial close holds and halt recovery |
| `BREAKOUT_PIPELINE.md` | Scanner → API :8181 → receiver → executor |
| `CARD_GAMES.md` | Tk game console, solitaire engine, blackjack, pyramid (`Ron/Code/`) |
| `VIEWER3D.md` | 3D viewer / Turtle Studio / MCP (`Ron/Code/3dViewerApp`) |
| `CHAT_COMMANDS.md` | All chat commands with examples |
| `WEB_DASHBOARD_TECHNICAL_REFERENCE.md` | Live HTML dashboard architecture, API endpoints, panel data flow |
| `project_summary.md` | Architecture overview (filename is lowercase) |
| `config.py` | All settings with comments |
| `strategies/INTEGRATION_GUIDE.py` | How to add a new strategy |
| `ADDING_A_STRATEGY.md` | Touchpoint checklist when adding a strategy |

---

## 🔒 Security Notes

- `.env` is in `.gitignore` — your API keys are never committed
- Paper trading mode is default — no real money until you change the URL
- All withdrawals require explicit confirmation from the chat bot
- Halt commands require exact wording to prevent accidental triggers

---

## 📜 License

Personal use only. Not for redistribution without permission.
