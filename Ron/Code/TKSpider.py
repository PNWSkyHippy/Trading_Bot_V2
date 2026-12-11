"""
TKSpider.py - Spider solitaire and its variants on card_game_logic.

A game is only its rules: drawing, dragging, double-click, undo, scoring
display and the win fireworks all come from card_game_logic.CardGame.
Variants (pick one from the drop-down):
    Spider, Spider 1 Suit, Spider 2 Suits, Beetle, 3 Blind Mice, Chinese,
    Spiderette, Will o'the Wisp, Simple Simon, Mrs. Mop
Relaxed mode allows dealing onto empty columns; Dragon mode deals 5 cards
(not 4) into columns 5-10.
"""
from tkinter import StringVar, ttk

from card_game_logic import CARD_WIDTH, RANKS, Card, CardDeck, CardGame, run_game

CANVAS_SIZE = (1000, 780)

SUITS_LIST = [
    ("Spades",),
    ("Spades", "Hearts"),
    ("Spades", "Hearts", "Diamonds"),
    ("Spades", "Hearts", "Clubs", "Diamonds"),
]

GAME_RULES = (
    "spider",
    "spider_1st",
    "spider_2st",
    "beetle",
    "3blindmice",
    "chinese",
    "spiderette",
    "willo_wisp",
    "smp_simon",
    "mrs_mop",
)

GAME_VARIANTS = {
    "spider": {
        "title": "Spider", "size": "1000x780", "decks": 2, "rows": 10, "rules": 0, "dstacks": 8, "suits": 4
    },
    "spider_1st": {
        "title": "Spider 1 Suit", "size": "1000x780", "decks": 2, "rows": 10, "rules": 1, "dstacks": 8, "suits": 1
    },
    "spider_2st": {
        "title": "Spider 2 Suits", "size": "1000x780", "decks": 2, "rows": 10, "rules": 2, "dstacks": 8, "suits": 2
    },
    "beetle": {
        "title": "Beetle", "size": "1000x780", "decks": 2, "rows": 10, "rules": 3, "dstacks": 8, "suits": 4
    },
    "3blindmice": {
        "title": "3 Blind Mice", "size": "1000x780", "decks": 1, "rows": 10, "rules": 4, "dstacks": 4, "suits": 4
    },
    "chinese": {
        "title": "Chinese", "size": "1200x780", "decks": 4, "rows": 12, "rules": 5, "dstacks": 12, "suits": 3
    },
    "spiderette": {
        "title": "Spiderette", "size": "1000x780", "decks": 1, "rows": 7, "rules": 6, "dstacks": 4, "suits": 4
    },
    "willo_wisp": {
        "title": "Will o'the Wisp", "size": "1000x880", "decks": 1, "rows": 8, "rules": 7, "dstacks": 4, "suits": 4
    },
    "smp_simon": {
        "title": "Simple Simon", "size": "1000x780", "decks": 1, "rows": 10, "rules": 8, "dstacks": 4, "suits": 4
    },
    "mrs_mop": {
        "title": "Mrs. Mop", "size": "1300x770", "decks": 2, "rows": 13, "rules": 9, "dstacks": 8, "suits": 4
    },
}

# (cards in columns 1-4, cards in columns 5+) for variants that differ from
# Spider's 6 / 4 (5 in Dragon mode)
FIRST_REST = {"3blindmice": (5, 5), "chinese": (6, 6),
              "willo_wisp": (3, 3), "mrs_mop": (8, 8)}
ALL_FACE_UP = ("beetle", "mrs_mop", "smp_simon")
NO_STOCK = ("smp_simon", "mrs_mop")

_GOAL = ("Build complete King-to-Ace runs of one suit inside the columns. A finished "
         "run moves to a Completed pile by itself. Fill every Completed pile to win.")
_BUILD = ("Any card goes on a card one rank higher, whatever the suit, but only a "
          "run of the SAME suit can be moved as a unit.")
_EMPTY_ANY = "Any card or same-suit run can go into an empty column."
_ROW = ("\"Deal Row\" deals one face-up card onto every column. You can't deal "
        "while a column is empty unless Relaxed mode is on.")
_MODES = ("Relaxed button: allows dealing onto empty columns (applies right away). "
          "Dragon button: deals 5 cards instead of 4 into columns 5-10 (starts a new game).")

HELP_RULES = {
    "Spider": f"""
GOAL: {_GOAL}

DEAL: 2 decks, 4 suits. 10 columns: 6 cards in columns 1-4, 4 in columns 5-10,
only the top card face up. The other 50 cards are the Deck (5 deals).

PLAY:
- {_BUILD}
- {_EMPTY_ANY}
- {_ROW}
- {_MODES}

SCORE: +100 for each completed run.""",

    "Spider 1 Suit": f"""
The easiest Spider: all 104 cards are Spades.

GOAL: {_GOAL}

DEAL: 10 columns: 6 cards in columns 1-4, 4 in columns 5-10, top card face up.
The rest is the Deck.

PLAY:
- Any card goes on a card one rank higher; runs move together.
- {_EMPTY_ANY}
- {_ROW}
- {_MODES}""",

    "Spider 2 Suits": f"""
Spider with only Spades and Hearts (4 copies of each).

GOAL: {_GOAL}

DEAL: 10 columns: 6 cards in columns 1-4, 4 in columns 5-10, top card face up.
The rest is the Deck.

PLAY:
- {_BUILD}
- {_EMPTY_ANY}
- {_ROW}
- {_MODES}""",

    "Beetle": f"""
Spider with every card dealt FACE UP, so you can plan from the start.

GOAL: {_GOAL}

DEAL: 2 decks. 10 columns: 6 cards in columns 1-4, 4 in columns 5-10, all face up.
The rest is the Deck.

PLAY:
- {_BUILD}
- {_EMPTY_ANY}
- {_ROW}
- {_MODES}""",

    "3 Blind Mice": """
GOAL: Build complete King-to-Ace runs of one suit. Fill all 4 Completed piles to win.

DEAL: 1 deck. 10 columns of 5 cards. In columns 1-4 only the top card is face
up; columns 5-10 are all face up. The last 2 cards sit face up in
the Deck; only the top one is playable.

PLAY:
- A card goes only on the next HIGHER card of the SAME suit.
- ANY face-up card can be moved, taking every card on top of it along.
- Only a King (with whatever is on it) can go into an empty column.
- Drag the open Deck card to a column, or click "Deal Card" to play it to the
  first column where it fits. Then the second Deck card opens.""",

    "Chinese": f"""
GOAL: {_GOAL}

DEAL: 4 decks with 3 suits only (Spades, Hearts, Diamonds), 156 cards.
12 columns of 6 cards, top card face up. The rest is the Deck.

PLAY:
- {_BUILD}
- {_EMPTY_ANY}
- {_ROW}
- Relaxed button: allows dealing onto empty columns.""",

    "Spiderette": f"""
One-deck Spider in the Klondike shape.

GOAL: {_GOAL}

DEAL: 1 deck. 7 columns of 1 to 7 cards, only the top card face up.
The other 24 cards are the Deck.

PLAY:
- {_BUILD}
- {_EMPTY_ANY}
- {_ROW}
- Relaxed button: allows dealing onto empty columns.""",

    "Will o'the Wisp": f"""
GOAL: {_GOAL}

DEAL: 1 deck. 8 columns of 3 cards (2 face down, 1 face up).
The other 28 cards are the Deck.

PLAY:
- {_BUILD}
- {_EMPTY_ANY}
- {_ROW}
- Relaxed button: allows dealing onto empty columns.""",

    "Simple Simon": f"""
GOAL: {_GOAL}

DEAL: 1 deck, ALL cards face up: 10 columns of 8, 8, 8, 7, 6, 5, 4, 3, 2, 1.
There is no Deck.

PLAY:
- {_BUILD}
- {_EMPTY_ANY}""",

    "Mrs. Mop": f"""
GOAL: {_GOAL}

DEAL: 2 decks, ALL cards face up: 13 columns of 8. There is no Deck.

PLAY:
- {_BUILD}
- {_EMPTY_ANY}""",
}


class _SpiderDeck(CardDeck):
    def new_deck(self, num_suits=4):
        """Build literal copies without the shared suit-count multipliers."""
        self.cards = [Card(rank, suit) for _ in range(self.copies)
                      for suit in self.suits for rank in RANKS]


class Spider(CardGame):
    title = "Spider"
    CARD_BACK = "CardBackRed"
    AUTO_MOVE_ORDER = ("tableau",)      # double-click: first legal column
    HELP_RULES = HELP_RULES
    game_title = "Spider"
    geometry = "1000x780"
    tab_rows = 10       # columns in the tableau
    rules = 0           # index into GAME_RULES
    dstacks = 8         # "Completed" piles, one per K..A run
    relaxed_mode = False
    dragon_mode = False

    def _variant(self):
        return GAME_RULES[self.rules]

    def _mice(self):
        return self._variant() == "3blindmice"

    # --------------------------------------------------------------------------
    # 1. LAYOUT
    # --------------------------------------------------------------------------
    def layout(self):
        mice = self._mice()
        if self._variant() == "smp_simon":
            self.stock = []         # Simple Simon has no stock: every card is dealt
        else:
            self.stock = self.add_pile(
                "stock", 60, 80,
                fan=(CARD_WIDTH // 4, 0) if mice else (0, 0),
                show_last=2 if mice else None,
                grab="none", label="Deck",
            )
        for i in range(self.dstacks):
            self.add_pile("waste", 180 + i * 85, 80, grab="none",
                          show_last=1, label="Completed")
        for i in range(self.tab_rows):
            self.add_pile("tableau", 60 + i * 86, 240, fan=(0, 24),
                          grab="run", flip_top=True, label=f"Stack {i + 1}")

    # --------------------------------------------------------------------------
    # 2. DEAL: (cards, face_down) per column; the rest becomes the stock
    # --------------------------------------------------------------------------
    def _column_plan(self):
        name = self._variant()
        if name == "spiderette":     # 1..7, only the top card up
            return [(n, n - 1) for n in range(1, self.tab_rows + 1)]
        if name == "smp_simon":      # 8,8,8,7..1, everything face up
            return [(n, 0) for n in (8, 8, 8, 7, 6, 5, 4, 3, 2, 1)]
        first, rest = FIRST_REST.get(name, (6, 5 if self.dragon_mode else 4))
        plan = []
        for col in range(self.tab_rows):
            count = first if col < 4 else rest
            face_up = name in ALL_FACE_UP or (self._mice() and col >= 4)
            plan.append((count, 0 if face_up else count - 1))
        return plan

    def deal(self, deck):
        for pile, (count, face_down) in zip(self.piles_of("tableau"), self._column_plan()):
            for j in range(min(count, len(deck.cards))):
                face_up = j >= face_down
                pile.append(deck.deal_card(face_up=face_up, unblocked=face_up))
        if self._mice():        # 2 face-up stock cards, only the top one open
            self.stock.append(deck.deal_card(face_up=True, unblocked=False))
            self.stock.append(deck.deal_card(face_up=True, unblocked=True))

    def new_game(self):
        config = GAME_VARIANTS[self._variant()]
        suit_count = int(config["suits"])
        suits = SUITS_LIST[suit_count - 1]
        copies = 8 // len(suits) if suit_count in (1, 2) else int(config["decks"])
        self.deck = _SpiderDeck(suits=suits, copies=copies)
        self._unblocked_history = []
        # layout() only ever adds piles, so throw the old table away first
        self.piles.clear()
        self.layout()
        super().new_game()

    # --------------------------------------------------------------------------
    # 3. MOVE RULES
    # --------------------------------------------------------------------------
    def _fits(self, card, target):
        """3 Blind Mice drop rule: same suit, one lower than the target's top card;
        an empty pile takes only a King (and whatever is on top of it)."""
        if not target:
            return card.value == 13
        return (target[-1].face_up and target[-1].suit == card.suit
                and target[-1].value == card.value + 1)

    def can_grab(self, pile, index):
        if self.game_over or not 0 <= index < len(pile):
            return False
        if self._mice() and pile.kind == "stock" and index == len(pile) - 1:
            return pile[index].unblocked     # 3 Blind Mice: drag the open stock card
        if pile.kind != "tableau":
            return False
        cards = pile[index:]
        if not all(c.face_up for c in cards):
            return False
        # 3 Blind Mice: any face-up card, with everything on top of it
        return self._mice() or all(a.suit == b.suit and a.value == b.value + 1
                                   for a, b in zip(cards, cards[1:]))

    def can_drop(self, cards, source, target):
        source_ok = source.kind == "tableau" or (self._mice() and source.kind == "stock")
        if (self.game_over or not cards or source is target
                or not source_ok or target.kind != "tableau"):
            return False
        index = len(source) - len(cards)
        if not (index >= 0 and source[index:] == list(cards)
                and self.can_grab(source, index)):
            return False
        if self._mice():
            return self._fits(cards[0], target)
        return not target or (target[-1].face_up
                              and target[-1].value == cards[0].value + 1)

    def _finish_runs(self):
        """Move every completed same-suit K..A run to a free "Completed" pile."""
        for pile in self.piles_of("tableau"):
            while len(pile) >= 13:
                run = pile[-13:]
                if (not all(c.face_up and c.suit == run[0].suit for c in run)
                        or [c.value for c in run] != list(range(13, 0, -1))):
                    break
                free = next((p for p in self.piles_of("waste") if not p), None)
                if free is None:
                    break
                free.extend(run)
                del pile[-13:]
                self.score += 100
                if pile:
                    pile[-1].face_up = True
            for card in pile:
                card._unblocked = card.face_up

    def after_move(self, cards, source, target):
        super().after_move(cards, source, target)
        if source.kind == "stock":
            self._unblock_stock_top()
        self._finish_runs()
        self._check_loss()

    def _unblock_stock_top(self):
        """3 Blind Mice: once the open stock card is played, the one under it opens."""
        if self.stock:
            self.stock[-1]._unblocked = True

    # --------------------------------------------------------------------------
    # 4. THE DECK
    # --------------------------------------------------------------------------
    def _mice_stock_target(self):
        """Tableau pile the stock's top card can legally go to, or None."""
        if not self.stock:
            return None
        card = self.stock[-1]
        tableau = self.piles_of("tableau")
        # a pile with a matching card first, an empty pile (Kings only) as a fallback
        return (next((p for p in tableau if p and self._fits(card, p)), None)
                or next((p for p in tableau if not p and self._fits(card, p)), None))

    def stock_clicked(self):
        if self.game_over or not self.stock:
            return
        targets = self.piles_of("tableau")
        if self._mice():
            target = self._mice_stock_target()
            if target is None:      # no legal placement: the card stays put
                self._check_loss()
                return
            self.save_undo()
            target.append(self.stock.pop())
            self._unblock_stock_top()
        else:
            if not self.relaxed_mode and not all(targets):
                return              # no dealing while a column is empty
            self.save_undo()
            for pile in targets:
                if not self.stock:
                    break
                card = self.stock.pop()
                card.face_up = True
                pile.append(card)
        self._finish_runs()
        self._check_loss()
        self.sound("deal")

    # --------------------------------------------------------------------------
    # 5. WIN / LOSS
    # --------------------------------------------------------------------------
    def _builds_on(self, card, under):
        """Does card already sit legally on the card under it?"""
        suit_ok = under.suit == card.suit if self._mice() else True
        return under.face_up and suit_ok and under.value == card.value + 1

    def _useful_move(self, source, i, target):
        """Legal AND makes progress: shuttling a card between two equal cards,
        or a whole column into an empty one, does not count."""
        if not self.can_drop(source[i:], source, target):
            return False
        if i == 0:
            return bool(target)         # empties a column
        under, card = source[i - 1], source[i]
        if not self._builds_on(card, under):
            return True                 # reveals or frees the card underneath
        # already sits where it fits: only moving onto its own suit helps
        return bool(target) and target[-1].suit == card.suit != under.suit

    def _has_moves(self):
        tableau = self.piles_of("tableau")
        return any(self._useful_move(source, i, target)
                   for source in tableau for i in range(len(source))
                   if self.can_grab(source, i)
                   for target in tableau if target is not source)

    def _check_loss(self):
        # the stock only blocks a loss while it can still deal (3 Blind Mice:
        # while its open card can still be placed)
        can_deal = self._mice_stock_target() is not None if self._mice() else bool(self.stock)
        if not can_deal and not self.is_won() and not self._has_moves():
            self.is_lost(True)

    def is_won(self, trigger=False):
        if trigger:
            return True
        waste = self.piles_of("waste")     # one "Completed" pile per K..A run
        return (bool(waste) and all(len(p) == 13 for p in waste)
                and not any(self.piles_of("tableau")) and not self.stock)

    def status_text(self):
        # every redraw rewrites the status line, so the loss message lives here too
        if self.game_over:
            return f"{self.LOSS_MESSAGE}  Total Score: {self.score}"
        return f"Total Score: {self.score}"

    # --------------------------------------------------------------------------
    # 6. UNDO: also restores which cards were open
    # --------------------------------------------------------------------------
    def init_game_state(self):
        super().init_game_state()
        self._unblocked_history = []

    def save_undo(self):
        super().save_undo()
        self._unblocked_history.append(
            (self.decks_used,
             [(card, card.unblocked) for pile in self.piles for card in pile])
        )

    def undo_move(self):
        if not self.undo_history:
            return
        self.decks_used, unblocked_state = self._unblocked_history.pop()
        self.game_over = False
        super().undo_move()
        for card, unblocked in unblocked_state:
            card._unblocked = unblocked
        self.redraw()

    # --------------------------------------------------------------------------
    # 7. BUTTONS: Relaxed, Dragon, variant picker
    # --------------------------------------------------------------------------
    def deal_button_text(self):
        if self._variant() in NO_STOCK:
            return "No Deck"
        return "Deal Card" if self._mice() else "Deal Row"

    def add_buttons(self):
        self.relaxed_mode_button = self.add_button(self._relaxed_mode_text(),
                                                   self.toggle_relaxed_mode, rownum=0, colnum=4)
        self.dragon_mode_button = self.add_button(self._dragon_mode_text(),
                                                  self.toggle_dragon_mode, rownum=0, colnum=5)
        game_titles = tuple(item["title"] for item in GAME_VARIANTS.values())
        self.game_selector = StringVar(self, value="Spider")
        self.spider_game_selector = ttk.Combobox(
            self.control_bar,
            textvariable=self.game_selector,
            values=game_titles,
            state="readonly",
            width=max(map(len, game_titles)),
        )
        self.spider_game_selector.grid(row=0, column=6, padx=4, pady=4)
        self.spider_game_selector.bind(
            "<<ComboboxSelected>>",
            lambda _event: self.toggle_game(self.game_selector.get()),
        )

    def _relaxed_mode_text(self):
        return "Disable Relaxed" if self.relaxed_mode else "Enable Relaxed"

    def _dragon_mode_text(self):
        return "Disable Dragon" if self.dragon_mode else "Enable Dragon"

    def toggle_dragon_mode(self):
        """Dragon deal (5 cards in columns 5+): restarts with the new deal."""
        self.dragon_mode = not self.dragon_mode
        self._refresh_buttons()
        self.new_game()

    def toggle_relaxed_mode(self):
        """Allow dealing onto empty tableau piles, without restarting."""
        self.relaxed_mode = not self.relaxed_mode
        self._refresh_buttons()

    def _refresh_buttons(self):
        self.deal_button.config(text=self.deal_button_text())
        self.relaxed_mode_button.config(text=self._relaxed_mode_text())
        self.dragon_mode_button.config(text=self._dragon_mode_text())

    def toggle_game(self, name):
        """Switch to another spider variant, then start a new game."""
        game = GAME_VARIANTS.get(name) or next(
            (item for item in GAME_VARIANTS.values() if item["title"] == name), None)
        if game is None:
            raise ValueError(f"Unknown Spider game: {name}")
        self.geometry = game["size"]
        self.game_title = game["title"]
        self.tab_rows = game["rows"]
        self.rules = game["rules"]
        self.dstacks = game["dstacks"]
        # here rather than in new_game(): at startup quick_tk adds to the title
        # after new_game() runs, and Reset Game should leave the window size alone
        self.app.root.title(self.game_title)
        self.app.root.geometry(self.geometry)
        self._refresh_buttons()
        self.new_game()


if __name__ == "__main__":
    run_game(Spider, size=CANVAS_SIZE)
