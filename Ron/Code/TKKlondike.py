"""
TKKlondike.py - Klondike solitaire and its variants on card_game_logic.

A game is only its rules: drawing, dragging, double-click, right-click deal,
undo, scoring display and the win fireworks all come from
card_game_logic.CardGame.
Variants (pick one from the drop-down):
    Klondike, Double Klondike, Easthaven, Double Easthaven, Agnes Sorel,
    Nine Across, Batsford
"""
from tkinter import StringVar, ttk

from card_game_logic import CardDeck, CardGame, run_game

# deal   "klondike": 1..n cards per column, top card up
#        "three":    3 cards per column, top card up
# stock  "waste":    draw_count cards to the PlayStack, `redeals` turnovers
#        "row":      one card onto every column, no PlayStack
# build  "alt":      down in alternating colours, any run moves
#        "color":    down in the same colour, only same-suit runs move
# empty  "K":        only a King (and its run) fills an empty column
#        "any":      any card or run
#        "base":     only the rank one below the foundation base
# base   "A":        foundations start with an Ace
#        "dealt":    one card is dealt to a foundation and sets the base
#        "first":    the first card played to a foundation sets the base
#        (any base other than "A" wraps: ... Q K A 2 ...)
GAME_VARIANTS = {
    "klondike": dict(title="Klondike", size="900x780", decks=1, cols=7, deal="klondike",
                     stock="waste", redeals=None, build="alt", empty="K", base="A"),
    "double_klondike": dict(title="Double Klondike", size="1060x820", decks=2, cols=9,
                            deal="klondike", stock="waste", redeals=None, build="alt",
                            empty="K", base="A"),
    "easthaven": dict(title="Easthaven", size="900x780", decks=1, cols=7, deal="three",
                      stock="row", redeals=0, build="alt", empty="any", base="A"),
    "double_easthaven": dict(title="Double Easthaven", size="1060x780", decks=2, cols=8,
                             deal="three", stock="row", redeals=0, build="alt",
                             empty="any", base="A"),
    "agnes_sorel": dict(title="Agnes Sorel", size="900x780", decks=1, cols=7, deal="klondike",
                        stock="row", redeals=0, build="color", empty="base", base="dealt"),
    "nine_across": dict(title="Nine Across", size="1000x820", decks=1, cols=9,
                        deal="klondike", stock="waste", redeals=None, build="alt",
                        empty="any", base="first"),
    "batsford": dict(title="Batsford", size="1060x880", decks=2, cols=10, deal="klondike",
                     stock="waste", redeals=0, build="alt", empty="K", base="A",
                     reserve=3),
}

_DRAW_NOTE = ("The \"Switch to Draw\" button swaps between turning 1 or 3 cards "
              "at a time (starts a new game).")

HELP_RULES = {
    "Klondike": f"""
GOAL: Build all 52 cards onto the 4 foundations, Ace up to King by suit.

DEAL: 7 columns of 1 to 7 cards, only the top card face up. The rest is the Deck.

PLAY:
- Columns build down in alternating colours (red 6 on black 7). Any properly
  built run can be moved together.
- Only a King (with its run) can go into an empty column.
- A face-down card turns over when it is uncovered.
- Click the Deck to turn cards onto the PlayStack; its top card is playable.
- When the Deck runs out, click it to turn the PlayStack over again (unlimited).
- {_DRAW_NOTE}

SCORE: +10 for each card onto a foundation, -10 for one taken back off.""",

    "Double Klondike": f"""
GOAL: Build all 104 cards (2 decks) onto the 8 foundations, Ace up to King by suit.

DEAL: 9 columns of 1 to 9 cards, only the top card face up. The rest is the Deck.

PLAY:
- Columns build down in alternating colours; runs move together.
- Only a King (with its run) can go into an empty column.
- Click the Deck to turn cards onto the PlayStack; unlimited redeals.
- {_DRAW_NOTE}""",

    "Easthaven": """
GOAL: Build all 52 cards onto the 4 foundations, Ace up to King by suit.

DEAL: 7 columns of 3 cards (2 face down, 1 face up). The rest is the Deck.

PLAY:
- Columns build down in alternating colours; runs move together.
- ANY card or run can go into an empty column.
- Clicking the Deck ("Deal Row") deals one face-up card onto every column.
- There is no PlayStack and no redeal: once the Deck is gone, it is gone.""",

    "Double Easthaven": """
GOAL: Build all 104 cards (2 decks) onto the 8 foundations, Ace up to King by suit.

DEAL: 8 columns of 3 cards (2 face down, 1 face up). The rest is the Deck.

PLAY:
- Columns build down in alternating colours; runs move together.
- ANY card or run can go into an empty column.
- "Deal Row" deals one face-up card onto every column. No redeal.""",

    "Agnes Sorel": """
GOAL: Build all 52 cards onto the 4 foundations, by suit.

DEAL: 7 columns of 1 to 7 cards, top card face up. One card is dealt to the
first foundation: its rank is the BASE every foundation must start on
(shown on the status line).

PLAY:
- Foundations build UP by suit from the base, wrapping round (... Q K A 2 ...).
- Columns build DOWN in the SAME COLOUR, also wrapping (an Ace can go on a 2,
  a King on an Ace).
- Only runs of the same SUIT move together.
- An empty column takes only the rank one below the base (base 5 -> a 4).
- "Deal Row" deals one face-up card onto every column (3 full rows, then 2 cards).
  No PlayStack, no redeal.""",

    "Nine Across": """
GOAL: Build all 52 cards onto the 4 foundations, by suit.

DEAL: 9 columns of 1 to 9 cards, top card face up. The rest is the Deck.

PLAY:
- The FIRST card you put on any foundation sets the base rank: every other
  foundation must start with that rank too (shown on the status line).
- Foundations build up by suit, wrapping round (... Q K A 2 ...).
- Columns build down in alternating colours, also wrapping (a King can go on an Ace).
- ANY card or run can go into an empty column.
- Click the Deck to turn cards onto the PlayStack; unlimited redeals.""",

    "Batsford": f"""
GOAL: Build all 104 cards (2 decks) onto the 8 foundations, Ace up to King by suit.

DEAL: 10 columns of 1 to 10 cards, top card face up. The rest is the Deck.

PLAY:
- Columns build down in alternating colours; runs move together.
- Only a King (with its run) can go into an empty column.
- The "Kings" pile at the right holds up to 3 Kings, from the PlayStack or the
  top of a column, to get them out of the way. Play them back out later.
- Click the Deck to turn cards onto the PlayStack. ONE pass only, no redeal.
- {_DRAW_NOTE}""",
}


class Klondike(CardGame):
    title = "Klondike"
    CARD_BACK = "CardBackRed"
    AUTO_MOVE_ORDER = ("foundation", "tableau", "reserve")   # double-click tries these
    draw_count = 3                                # 1 or 3 ("Switch to Draw" button)
    variant = "klondike"
    HELP_RULES = HELP_RULES

    @property
    def rules(self):
        return GAME_VARIANTS[self.variant]

    def help_key(self):
        return self.rules["title"]

    # --------------------------------------------------------------------------
    # 1. LAYOUT: where every pile sits and how it is drawn
    # --------------------------------------------------------------------------
    def layout(self):
        rules = self.rules
        self.deck = CardDeck(copies=rules["decks"])
        self.stock = self.add_pile("stock", 40, 50, show_last=1,
                                   grab="none", label="Deck")
        self.waste = (self.add_pile("waste", 130, 50, fan=(22, 0), show_last=3,
                                    grab="top", label="PlayStack")
                      if rules["stock"] == "waste" else [])
        for n in range(4 * rules["decks"]):
            self.add_pile("foundation", 300 + n * 86, 50,
                          fan=(0, 1), grab="top", label=f"Found{n + 1}")
        for n in range(rules["cols"]):
            self.add_pile("tableau", 40 + n * 96, 200, fan=(0, 24),
                          grab="run", flip_top=True, label=f"Stack{n + 1}")
        if rules.get("reserve"):           # Batsford: room for up to 3 Kings
            self.add_pile("reserve", 40 + rules["cols"] * 96, 200, fan=(0, 30),
                          grab="top", label="Kings")

    # --------------------------------------------------------------------------
    # 2. DEAL: then the first draw. What is left becomes the stock.
    # --------------------------------------------------------------------------
    def deal(self, deck):
        rules = self.rules
        self.redeals_used = 0
        for column, pile in enumerate(self.piles_of("tableau")):
            count = column + 1 if rules["deal"] == "klondike" else 3
            for row in range(count):
                pile.append(deck.deal_card(face_up=(row == count - 1)))
        if rules["base"] == "dealt":
            self.first_pile("foundation").append(deck.deal_card(face_up=True))
        if rules["stock"] == "waste":
            self.waste.extend(deck.deal(self.draw_count, face_up=True))

    # --------------------------------------------------------------------------
    # 3. MOVE RULES
    # --------------------------------------------------------------------------
    def _wraps(self):
        return self.rules["base"] != "A"

    def _base(self):
        """Rank every foundation starts on, or None while Nine Across has no base yet."""
        if self.rules["base"] == "A":
            return 1
        return next((p[0].value for p in self.piles_of("foundation") if p), None)

    def _one_below(self, lower, upper):
        """Is `lower` exactly one rank below `upper` (King below Ace when wrapping)?"""
        if self._wraps():
            return lower.value % 13 + 1 == upper.value
        return lower.value == upper.value - 1

    def _builds(self, card, under):
        """May `card` sit on `under` in the tableau?"""
        if not (under.face_up and self._one_below(card, under)):
            return False
        if self.rules["build"] == "color":
            return card.color == under.color
        return card.color != under.color

    def can_grab(self, pile, index):
        if not super().can_grab(pile, index):
            return False
        cards = pile[index:]
        pairs = list(zip(cards, cards[1:]))
        if self.rules["build"] == "color":     # only same-suit runs move as a unit
            return all(b.suit == a.suit and self._one_below(b, a) for a, b in pairs)
        return all(self._builds(b, a) for a, b in pairs)

    def can_drop(self, cards, source, target):
        first = cards[0]
        if target.kind == "foundation":
            if len(cards) != 1 or source.kind == "foundation":
                return False
            if not target:
                base = self._base()
                return base is None or first.value == base
            top = target[-1]
            return first.suit == top.suit and self._one_below(top, first)

        if target.kind == "tableau":
            if source.kind == "foundation" and len(source) == 1 and self._wraps():
                return False                    # never lift the card that sets the base
            if first.value == 1 and not self._wraps():
                return False                    # Aces only ever go up to a foundation
            if target:
                return self._builds(first, target[-1])
            empty = self.rules["empty"]
            if empty == "K":
                return first.value == 13
            if empty == "base":
                base = self._base()
                return base is not None and first.value == (base - 2) % 13 + 1
            return True

        if target.kind == "reserve":           # Batsford: Kings only, 3 at most
            return (len(cards) == 1 and first.value == 13
                    and len(target) < self.rules["reserve"])

        return False                            # never onto waste / stock

    # --------------------------------------------------------------------------
    # 4. THE DECK
    # --------------------------------------------------------------------------
    def stock_clicked(self):
        if self.rules["stock"] == "row":
            self._deal_row()
        else:
            self._deal_to_waste()

    def _deal_row(self):
        """Easthaven / Agnes Sorel: one face-up card onto every column."""
        if not self.stock:
            return
        self.save_undo()
        for pile in self.piles_of("tableau"):
            if not self.stock:
                break
            card = self.stock.pop()
            card.face_up = True
            pile.append(card)
        self.sound("deal")

    def _deal_to_waste(self):
        """Deal draw_count cards; when the stock is empty, turn the waste over
        (if a redeal is left) and deal again in the same click."""
        redeals = self.rules["redeals"]
        if not self.stock and (not self.waste
                               or (redeals is not None and self.redeals_used >= redeals)):
            return
        self.save_undo()
        if not self.stock:
            self.redeals_used += 1
            for card in reversed(self.waste):
                card.face_up = False
                self.stock.append(card)
            self.waste.clear()
        for _ in range(min(self.draw_count, len(self.stock))):
            card = self.stock.pop()
            card.face_up = True
            self.waste.append(card)
        self.sound("deal")

    # --------------------------------------------------------------------------
    # 5. SCORING: +10 onto a foundation, -10 when a card comes back off one.
    #    Winning uses the default is_won(): every card on the foundations.
    # --------------------------------------------------------------------------
    def move_score(self, cards, source, target):
        points = 0
        if target.kind == "foundation":
            points += 10
        if source.kind == "foundation":
            points -= 10
        return points

    def status_text(self):
        base = self._base() if self.piles else 1
        if base not in (None, 1):
            name = {11: "Jack", 12: "Queen", 13: "King"}.get(base, str(base))
            return f"Total Score: {self.score}    Foundations start at: {name}"
        return f"Total Score: {self.score}"

    # --------------------------------------------------------------------------
    # 6. UNDO: the redeal count goes back with the table
    # --------------------------------------------------------------------------
    def save_undo(self):
        super().save_undo()
        self._redeal_history.append(self.redeals_used)

    def undo_move(self):
        if self.undo_history:
            self.redeals_used = self._redeal_history.pop()
        super().undo_move()

    def new_game(self):
        self._redeal_history = []
        # layout() only ever adds piles, so throw the old table away first
        self.piles.clear()
        self.layout()
        super().new_game()

    # --------------------------------------------------------------------------
    # 7. EXTRA BUTTONS: draw 1 / draw 3, variant picker
    # --------------------------------------------------------------------------
    def deal_button_text(self):
        if self.rules["stock"] == "row":
            return "Deal Row"
        return "Deal 1 Card" if self.draw_count == 1 else f"Deal {self.draw_count} Cards"

    def add_buttons(self):
        self.draw_mode_button = self.add_button(self._draw_mode_text(),
                                                self.toggle_draw_mode, colnum=4)
        titles = tuple(v["title"] for v in GAME_VARIANTS.values())
        self.game_selector = StringVar(self, value=self.rules["title"])
        selector = ttk.Combobox(self.control_bar, textvariable=self.game_selector,
                                values=titles, state="readonly",
                                width=max(map(len, titles)))
        selector.grid(row=0, column=5, padx=4, pady=4)
        selector.bind("<<ComboboxSelected>>",
                      lambda _event: self.toggle_game(self.game_selector.get()))

    def _draw_mode_text(self):
        return "Switch to Draw 3" if self.draw_count == 1 else "Switch to Draw 1"

    def _refresh_buttons(self):
        self.deal_button.config(text=self.deal_button_text())
        self.draw_mode_button.config(
            text=self._draw_mode_text(),
            state="normal" if self.rules["stock"] == "waste" else "disabled")

    def toggle_draw_mode(self):
        """Swap between draw 1 and draw 3, then start a new game."""
        self.draw_count = 1 if self.draw_count == 3 else 3
        self._refresh_buttons()
        self.new_game()

    def toggle_game(self, title):
        """Switch to another Klondike variant, then start a new game."""
        self.variant = next(key for key, v in GAME_VARIANTS.items() if v["title"] == title)
        self.app.root.title(title)
        self.app.root.geometry(self.rules["size"])
        self._refresh_buttons()
        self.new_game()


if __name__ == "__main__":
    run_game(Klondike)
