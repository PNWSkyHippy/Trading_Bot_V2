# Tk card table (console, solitaire engine, blackjack, pyramid)

Last verified: 2026-12-07 against `Ron/Code/TKGameConsole.py`, `Ron/Code/card_game_logic.py`,
`Ron/Code/TKKlondike.py`, `Ron/Code/TKPyramid.py`, `Ron/Code/TKSolitaire.py`,
`Ron/Code/TKBlackjack.py`, `Ron/Code/test_TKBlackjack_insurance.py`,
`Ron/Code/test_TKBlackjack_rebet.py`, `Ron/Code/test_TKSolitaire_drag.py`,
`Ron/Code/test_TKPyramid_deal.py`, and `Ron/Code/test_TKPyramid_rules.py`.

These games are **not** part of the trading engine. They live under `Ron/Code/`.

## Intent

Two stacks share the felt table:

| Stack | Host | What it is |
|---|---|---|
| **Game console** | `TKGameConsole.py` | Marquee menu: in-window Blackjack / legacy Solitaire / new Klondike, plus arcade games launched as subprocesses |
| **Shared solitaire engine** | `card_game_logic.py` | `CardGame` + canvas. New games are a subclass. `TKKlondike.py` is the template. `TKPyramid.py` is the large variant set |

`TKSolitaire.py` is no longer the menu. Running it opens **legacy** Klondike only (its own `Solitaire` class, not `card_game_logic`).

`TKBlackjack.py` can still run standalone. A near-copy exists at
`Ron/Code/quick_tk/examples/11_blackjack_canvas_showcase.py` — treat
`Ron/Code/TKBlackjack.py` as the live game.

`TKPyramidSolitaire.py` is an unfinished prototype (random cards, no real deck,
`check_win` is `pass`). Use `python TKPyramid.py`, not that file.

## Process graph

```
python TKGameConsole.py
    -> GameMenu (Blackjack | Solitaire | Klondike | arcade titles)
         -> Blackjack  -> launch_blackjack() -> BlackjackCanvasTool
         -> Solitaire  -> TKSolitaire.Solitaire   (legacy draw-1/3 table)
         -> Klondike   -> TKKlondike.Klondike     (card_game_logic)
         -> others     -> subprocess in arcade/Tutorial1/<folder>
                          menu window withdraws until the process exits

python TKSolitaire.py     -> legacy Solitaire only (no menu)
python TKBlackjack.py     -> blackjack table only
python TKKlondike.py      -> new Klondike only
python TKPyramid.py       -> Pyramid + variant combobox (not in the console)
```

`End Game` on a card table calls `app.return_to_game_menu` when the console
installed it; otherwise it exits the QuickApp.

## How to run

From the repo root, with `venv312` active. **Working directory must be
`Ron/Code`** so `from quick_tk import …` and `from local_functions import describe`
resolve.

```powershell
cd Ron\Code
python TKGameConsole.py   # preferred launcher
python TKSolitaire.py     # legacy Klondike only
python TKBlackjack.py     # blackjack table only
python TKKlondike.py      # new Klondike (card_game_logic)
python TKPyramid.py       # Pyramid / Cheops / Giza / …
```

Linux/macOS: same commands; `winsound` is optional and is skipped when missing
(`play_sound_fx` is a no-op). A display is required for the GUI (Tk). Arcade
titles that set `venv=` look for `ARCADE_DIR/<venv>/.venv/Scripts/python.exe`
(Windows layout).

Window sizes from source:

| Launcher | Geometry | Notes |
|---|---|---|
| Game console | `900x600` | `CONSOLE_SIZE` |
| Legacy Solitaire | `900x600` | canvas still `1220x770` |
| Blackjack | `1260x840` | canvas `1220x770` |
| New Klondike | `900x780` | `run_game` default |
| Pyramid | `900x780` (varies) | see variant table |

## Tests

Also from `Ron/Code` (the tests import the game modules directly):

```powershell
cd Ron\Code
python -m unittest test_TKBlackjack_insurance test_TKBlackjack_rebet test_TKSolitaire_drag test_TKPyramid_deal test_TKPyramid_rules
```

These construct engines/canvases with `__new__` and mocks; they do not open a
window. They still import Tkinter + Pillow. Legacy solitaire tests also import
`local_functions` (`pyautogui`, `numpy`). On Debian/Ubuntu, install `python3-tk`
if `import tkinter` fails. Windows CPython already ships Tk.

## Shared engine (`card_game_logic.py`)

Everything that is the same in every new solitaire lives here once:
`Card`, `CardDeck`, `Pile`, `CardTableCanvas`, `CardGame`.

A new game subclasses `CardGame` and fills in the hooks (copy `TKKlondike.py`):

1. `layout()` — `self.add_pile(...)`
2. `deal(deck)`
3. `can_drop(cards, source, target)` (required). `can_grab` has a default
4. `stock_clicked()` — call `self.save_undo()` first
5. `move_score` / `is_won` / `after_move` / `add_buttons` — optional

The engine draws, drags, double-clicks, right-click-deals, undoes, scores, and
runs win fireworks. `run_game(Klondike)` opens a standalone window.

`DEBUG_MODE` is **False** in `card_game_logic.py` (no Test Win Game button) and
**True** in `TKSolitaire.py` (legacy table still shows it).

Missing `Ron/Code/CardDeck` PNGs: the shared canvas draws Pillow placeholders
for faces **and** backs. Legacy `TKSolitaire.CardDeck.create_deck` still
`Image.open`s `Card_back_red.png` / `Card_back_blue.png` with no fallback.

## Game console

`TKGameConsole.CARD_GAMES = ("Blackjack", "Solitaire", "Klondike")`.
Arrow keys / Enter / click launch. Arcade rows come from `EXTERNAL_GAMES`
(Platformer, PyMunk Platformer, Dungeon Game, FlapPy Bird, MiniJam160 Light,
PhotoShip, Knife Hit, Stellar Arena, Sweeper, Temporum, Asteroids,
The Great Skeleton War).

External games:

- `cwd` is `Ron/Code/arcade/Tutorial1/<folder>` so each title keeps its own
  `views.py` / assets.
- stdout/stderr go to `%TEMP%/TKGameConsole/<Name>.log` (or `/tmp/...` on Unix).
- A non-zero exit shows the last 1500 characters of that log.
- **Pyramid is not on the console.** Launch `TKPyramid.py` yourself.

To add an arcade title, add one `ExternalGame(...)` line.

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

## Legacy Solitaire (`TKSolitaire.Solitaire`)

Still the console's **Solitaire** row. Klondike layout: 7 tableau piles, 4
foundations, stock + waste. Default deal-3; **Switch to Draw 1 / Draw 3**
restarts the game (`toggle_draw_mode`). Empty stock recycles the waste in
reverse order.

Legal moves (`SolitaireCanvas._can_move_cards`):

- Tableau: descending rank, alternating color. Empty tableau accepts a **King** only.
- **Aces cannot be placed on tableau** (`value == 1` is rejected for tableau targets).
- Foundation: Ace on empty, then same suit +1. Only a **single** card; a tableau sequence cannot drop on a foundation.
- Waste / foundation: only the top card is draggable.
- Double-click: first legal foundation, else first legal tableau (including returning a foundation card to tableau).

Undo (`Solitaire.undo_move`) reverses card moves only — **stock deals are not
recorded**. Score: +10 per foundation placement. Win fireworks run ~30 seconds.
`DEBUG_MODE = True` shows **Test Win Game**.

Card entries are `[ [name], face_up ]` (the deal helper wraps `deal(1)` in an extra list).

## New Klondike (`TKKlondike.Klondike`)

Same rules expressed as `CardGame` hooks. Differences vs legacy:

- Undo **does** include stock deals (`save_undo` in `stock_clicked`).
- Foundation score is +10 on, −10 off.
- `is_won()` is “all 52 cards on foundations”.
- Missing card PNGs use placeholders; missing backs do not crash.
- `DEBUG_MODE` follows `card_game_logic` (off).

Use this file as the template for Spider / FreeCell / more tables.

## Pyramid (`TKPyramid.py`)

Not in the console. Combobox switches variants, then `new_game()`.

Standard pairing (`STD_RULES`: thirteens, king_tut, dark_pyramid, triangle,
apophis, anubis, giza): two **unblocked** cards that sum to 13; **Kings (13)
go straight to the discard foundation**. Pairing a play-stack top with a
pyramid card moves **both** to the foundation (+20 in `move()`, not the +10
`move_score` path).

| Combobox title | Key | Decks | Rows | Play stacks | Stock passes | Pairing |
|---|---|---|---|---|---|---|
| Pyramid | `pyramid` | 1 | 7 | 1 | 3 | thirteens |
| Dbl Pyramid | `dbl_pyramid` | 2 | 9 | 1 | 1 | thirteens |
| Cheops | `cheops` | 1 | 7 | 1 | 1 | same rank or ±1 |
| Giza | `giza` | 1 | 7 | 8 | 3 | thirteens; **no stock**; Deal button is **Check Moves** |
| Apophis | `apophis` | 1 | 7 | 3 | 2 | thirteens |
| Anubis | `anubis` | 2 | 9 | 3 | 2 | thirteens |
| Triangle | `triangle` | 1 | 7 | 2 | 1 | thirteens |
| King Tut | `king_tut` | 1 | 7 | 1 | 0 | thirteens; default draw 3 |
| Dark Pyramid | `dark_pyramid` | 1 | 7 | 1 | 3 | thirteens; upper rows dealt face-down until unblocked |
| Eleven Triangle | `eleven_triangle` | 1 | 7 | 3 | 1 | face cards pair equal ranks, else sum to 11 |

A tableau card is playable only when it is the pile's top, face-up, and
`unblocked` (both covering cards in the next row are gone). Giza waste piles
deal 3 face-up cards with only the bottom card unblocked. Win: pyramid
tableau empty (Giza also requires empty play stacks). Exhausting allowed
stock passes with no moves calls `is_lost`.

`toggle_game` sets draw-3 for King Tut and Giza, otherwise draw-1. Single
play-stack games can still toggle draw 1/3; multi-stack games disable that
button.

## Architecture

```
Ron/Code/
  TKGameConsole.py        Marquee launcher (in-window cards + arcade subprocesses)
  card_game_logic.py      Shared CardGame engine (new Klondike / Pyramid)
  TKKlondike.py           Template + Klondike rules
  TKPyramid.py            Pyramid variant set
  TKSolitaire.py          Legacy Solitaire only (no GameMenu)
  TKBlackjack.py          BlackjackGameEngine + canvas + tool
  TKPyramidSolitaire.py   Stub — do not use
  local_functions.py      describe() used by legacy CardDeck
  quick_tk/               QuickApp, ToolView, themes
  CardDeck/               optional PNGs (Rank_of_Suit.png, Card_back_*.png)
  arcade/Tutorial1/       External arcade games
  test_TKBlackjack_*.py
  test_TKSolitaire_drag.py
  test_TKPyramid_*.py
```

`TKBlackjack.AssetManager` loads `Ron/Code/CardDeck`. Missing PNGs get a
Pillow fallback face/back, so blackjack still runs without the asset folder.

## Pitfalls

- Run from `Ron/Code`, not the repo root. Root `python Ron/Code/TKSolitaire.py`
  will fail to import `quick_tk` / `local_functions`.
- Console **Solitaire** is the legacy table. Console **Klondike** is the new
  engine. They look similar and do not share undo behavior.
- Pyramid is a separate process; it is not a console row.
- `TKPyramidSolitaire.py` looks like a game and is not wired to `card_game_logic`.
- `Ron/Code/CardDeck` is not in git. Legacy Solitaire still needs the two
  card-back files or it raises `FileNotFoundError` at startup. Blackjack and
  `card_game_logic` synthesize missing art.
- `local_functions.py` imports `pyautogui` and `numpy` at module load. Legacy
  Solitaire (and `test_TKSolitaire_drag`) therefore need those packages even
  though the game does not call the magnifier.
- Double-click betting in blackjack targets the **first occupied** station
  (or station 0 if none). It does not pick the next empty circle.
- Insurance is all-or-nothing across active seats, not per station.
- Duplicate showcase (`quick_tk/examples/11_blackjack_canvas_showcase.py`)
  can drift; change `TKBlackjack.py` and the tests together.
- MiniJam160 Light needs its own `.venv` under `arcade/Tutorial1/MiniJam160-Light`.
- Arcade `game_python()` rewrites `pythonw.exe` → `python.exe` (Windows).

## Related

- `docs/VIEWER3D.md` — 3D viewer / Turtle Studio (also under `Ron/Code/`, not the bot).
- `Ron/Docs/TKinterReference.txt` — generic Tk widget notes, not game rules.
- `docs/game_concept_zero_gravity_astral_shooter.md` — unrelated 3D game notes.
- Trading bot setup: `docs/README.md`.
