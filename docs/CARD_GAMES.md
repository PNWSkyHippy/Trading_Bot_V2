# Tk card table (Blackjack + Solitaire)

Last verified: 2026-11-30 against `Ron/Code/TKSolitaire.py`, `Ron/Code/TKBlackjack.py`,
`Ron/Code/test_TKBlackjack_insurance.py`, `Ron/Code/test_TKBlackjack_rebet.py`,
`Ron/Code/test_TKSolitaire_drag.py`, and `Ron/Code/quick_tk/__init__.py`.

These games are **not** part of the trading engine. They live under `Ron/Code/`
and were added on 2026-11-29 (`Rons CrdGame Updates`). This page is the
developer/operator runbook.

## Intent

`TKSolitaire.py` is the host: a felt-table `GameMenu` that launches either
Klondike-style Solitaire or multi-station Blackjack. Both are QuickTk
`ToolView`s (`quick_tk` 1.4.0) drawn on a Tk `Canvas`.

`TKBlackjack.py` can also run standalone. A near-copy exists at
`Ron/Code/quick_tk/examples/11_blackjack_canvas_showcase.py` — treat
`Ron/Code/TKBlackjack.py` as the live game.

## Process graph

```
python TKSolitaire.py
    -> GameMenu (Blackjack | Solitaire)
         -> launch_blackjack() -> BlackjackCanvasTool
              -> BlackjackGameEngine (rules / bankroll)
              -> BlackjackCanvas (felt, chips, 60fps deal)
         -> Solitaire
              -> CardDeck + SolitaireCanvas (drag / undo / fireworks)

python TKBlackjack.py
    -> launch_blackjack()  (skips the menu)
```

`End Game` on either table calls `app.return_to_game_menu` when the menu
installed it; otherwise it exits the QuickApp.

## How to run

From the repo root, with `venv312` active. **Working directory must be
`Ron/Code`** so `from quick_tk import …` and `from local_functions import describe`
resolve.

```powershell
cd Ron\Code
python TKSolitaire.py     # menu, then pick Blackjack or Solitaire
python TKBlackjack.py     # blackjack table only
```

Linux/macOS: same commands; `winsound` is optional and is skipped when missing
(`play_sound_fx` is a no-op). A display is required for the GUI (Tk).

Window sizes from source:

| Launcher | Geometry | Canvas |
|---|---|---|
| Game menu / Solitaire | `900x600` | `1220x770` (scroll/clip on the small window) |
| Blackjack | `1260x840` | `1220x770` |

## Tests

Also from `Ron/Code` (the tests `import TKBlackjack` / `import TKSolitaire`):

```powershell
cd Ron\Code
python -m unittest test_TKBlackjack_insurance test_TKBlackjack_rebet test_TKSolitaire_drag
```

These construct engines/canvases with `__new__` and mocks; they do not open a
window. They still import Tkinter + Pillow. Solitaire tests also import
`local_functions` (`pyautogui`, `numpy`). On Debian/Ubuntu, install `python3-tk`
if `import tkinter` fails. Windows CPython already ships Tk.

## Blackjack rules (as coded)

Engine: `BlackjackGameEngine`. Four stations, 6-deck shoe (`Deck(num_decks=6)`),
starting bankroll `$100,000`.

| Rule | Source behavior |
|---|---|
| Dealer | Hits while `score < 17`; stands on **all** 17s (including soft 17) |
| Natural BJ | Two cards totaling 21 and **not** a split hand; pays 3:2 |
| Win / push / loss | 1:1, stake returned, stake collected |
| Late surrender | Two-card, unsplit, undoubled hand; refunds `bet // 2` |
| Split | One split per station. Matching **rank or pip value** (so 10/Jack splits). Split 21 is not a natural |
| Double | Two-card hand; copies the chip list and takes one card, then stands |
| Insurance | Only when dealer **upcard is an Ace**. One action covers **every** active station at `bet // 2`. Pays 2:1 (`add_to_bankroll(insurance_bet * 3)`) |
| Dealer 10-up BJ | Skips player turns and settles immediately (no insurance prompt) |
| Rebet | `clear_settled_bets_if_any()` first so credited win chips are not reused |

State machine: `BETTING → DEALING → (INSURANCE) → PLAYER_TURN → DEALER_TURN → SETTLING → BETTING`.

Chip tray denominations: `$500, $1K, $5K, $10K, $25K, $100K`. Center felt
`(420–800, 175–330)` color-down / color-up; top bank `(440–780, 20–80)` color-up
only. Right-click a tray chip to break one; Shift+right-click to color up.

The module docstring mentions “Even Money”; there is **no** separate even-money
control — Ace-upcard insurance is the implemented path.

`Deck.needs_shuffle` exists but is unused. `deal_card()` only rebuilds the shoe
when it is empty. A cut-card index is stored at ~70–80% and is not enforced.

## Solitaire rules (as coded)

Klondike layout: 7 tableau piles (1..7 cards, top face-up), 4 foundations,
stock + waste. Deal-3 from stock (`deal_playcards`). Empty stock recycles the
waste in reverse order.

Legal moves (`SolitaireCanvas._can_move_cards`):

- Tableau: descending rank, alternating color. Empty tableau accepts a **King** only.
- **Aces cannot be placed on tableau** (`value == 1` is rejected for tableau targets).
- Foundation: Ace on empty, then same suit +1. Only a **single** card; a tableau sequence cannot drop on a foundation.
- Waste / foundation: only the top card is draggable.
- Double-click: first legal foundation, else first legal tableau (including returning a foundation card to tableau).

Undo (`Solitaire.undo_move`) reverses card moves only — **stock deals are not
recorded**. Score: +10 per foundation placement. Win fireworks run ~30 seconds
(`_animate_fireworks`). `DEBUG_MODE = True` shows a **Test Win Game** button.

Card entries are `[ [name], face_up ]` (the deal helper wraps `deal(1)` in an extra list).

## Architecture

```
Ron/Code/
  TKSolitaire.py          GameMenu + Solitaire + CardDeck
  TKBlackjack.py          BlackjackGameEngine + canvas + tool
  local_functions.py      describe() used by CardDeck
  quick_tk/               QuickApp, ToolView, themes
  CardDeck/               optional PNGs (Rank_of_Suit.png, Card_back_*.png)
  test_TKBlackjack_*.py
  test_TKSolitaire_drag.py
```

`TKBlackjack.AssetManager` loads `Ron/Code/CardDeck`. Missing PNGs get a
Pillow fallback face/back, so the table still runs without the asset folder.
`TKSolitaire.CardDeck.create_deck` uses the same `Ron/Code/CardDeck` path
(`Path(__file__).with_name("CardDeck")`); the unused `DECK_DIR` constant
points at repo-root `CardDeck` and is not read.

## Pitfalls

- Run from `Ron/Code`, not the repo root. Root `python Ron/Code/TKSolitaire.py`
  will fail to import `quick_tk` / `local_functions`.
- `Ron/Code/CardDeck` is not in git. Blackjack falls back to generated cards;
  Solitaire also synthesizes faces but still `Image.open`s the two card-back
  files (`Card_back_red.png`, `Card_back_blue.png`) — copy those into
  `Ron/Code/CardDeck` or expect `FileNotFoundError` on Solitaire startup.
- `local_functions.py` imports `pyautogui` and `numpy` at module load. Solitaire
  (and `test_TKSolitaire_drag`) therefore need those packages even though the
  game does not call the magnifier.
- Double-click betting in blackjack targets the **first occupied** station
  (or station 0 if none). It does not pick the next empty circle.
- Insurance is all-or-nothing across active seats, not per station.
- Duplicate showcase (`quick_tk/examples/11_blackjack_canvas_showcase.py`)
  can drift; change `TKBlackjack.py` and the tests together.
- `on_deal` previously had a stray indent on `st.insurance_profit = 0` that
  made `import TKBlackjack` raise `IndentationError`. Fixed 2026-11-30.

## Related

- `Ron/Docs/TKinterReference.txt` — generic Tk widget notes, not game rules.
- `docs/game_concept_zero_gravity_astral_shooter.md` — unrelated 3D game notes.
- Trading bot setup: `docs/README.md`.
