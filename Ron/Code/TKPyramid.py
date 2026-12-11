"""
TKPyramid.py - Pyramid solitaire on card_game_logic.

This file is the template for the other games. A game is only its rules:
the numbered sections below are all you rewrite for Spider, FreeCell or
Pyramid. Drawing, dragging, double-click, right-click deal, undo, scoring
display and the win fireworks all come from card_game_logic.CardGame.
Games:
Pyramid             Complete
Double Pyramid      Complete
Cheops              Complete
Giza                Complete
Apophis             Complete
Anubis              Complete
Triangle            Complete
King Tut            Complete
Dark                Complete
Eleven              Complete
"""
from tkinter import StringVar, ttk

from card_game_logic import CARD_HEIGHT, CARD_WIDTH, CardGame, run_game

SPACING = 10
CANVAS_SIZE = (900, 780)
CANVAS_HEIGHT = 780

GAME_RULES = (
    "thirteens",
    "cheops",
    "giza",
    "apophis",
    "anubis",
    "triangle",
    "king_tut",
    "dark_pyramid",
    "eleven_triangle",
)
STD_RULES = (
    "thirteens", "king_tut", "dark_pyramid", "triangle", "apophis", "anubis", "giza"
)

GAME_VARIANTS = {
    "pyramid": {
        "title": "Pyramid", "size": "900x780", "decks": 1, "rows": 7, "rules": 0, "pstacks": 1, "passes": 3
    }, 
    "dbl_pyramid": {
        "title": "Dbl Pyramid","size":  "900x880", "decks": 2, "rows": 9, "rules": 0, "pstacks": 1, "passes": 1
    }, 
    "cheops": {
        "title": "Cheops", "size":  "900x780", "decks": 1, "rows": 7, "rules": 1, "pstacks": 1, "passes": 1
    },
    "giza": {
        "title": "Giza","size":  "980x820", "decks": 1, "rows": 7, "rules": 2, "pstacks": 8, "passes": 3
    },
    "apophis": {
        "title": "Apophis", "size":  "900x780", "decks": 1, "rows": 7, "rules": 3, "pstacks": 3, "passes": 2
    },
    "anubis": {
        "title": "Anubis","size":  "900x880", "decks": 2, "rows": 9, "rules": 4, "pstacks": 3, "passes": 2
    },
    "triangle": {
        "title": "Triangle","size":  "900x780", "decks": 1, "rows": 7, "rules": 5, "pstacks": 2, "passes": 1
    },
    "king_tut": {
        "title": "King Tut","size":  "900x770", "decks": 1, "rows": 7, "rules": 6, "pstacks": 1, "passes": 0
    },
    "dark_pyramid": {
        "title": "Dark Pyramid","size":  "900x780", "decks": 1, "rows": 7, "rules": 7, "pstacks": 1, "passes": 3
    },
    "eleven_triangle": {
        "title": "Eleven Triangle","size":  "900x780", "decks": 1, "rows": 7, "rules": 8, "pstacks": 3, "passes": 1
    }
}
_PAIRS_13 = ("Remove pairs that add up to 13 (Ace=1, Jack=11, Queen=12). "
             "Kings are 13 and go to the Discards on their own.")
_OPEN = ("A pyramid card is open once both cards covering it are gone; "
         "the bottom row starts open.")
_DRAW_NOTE = ("\"Switch to Draw\" swaps between turning 1 or 3 cards at a time "
              "(starts a new game).")

HELP_RULES = {
    "Pyramid": f"""
GOAL: Clear every card from the pyramid.

DEAL: A 7-row pyramid of 28 face-up cards. The rest is the Deck.

PLAY:
- {_PAIRS_13}
- {_OPEN}
- Pair an open pyramid card with another open card or the PlayStack's top card
  (drag one onto the other, or double-click).
- Click the Deck to turn cards onto the PlayStack.
- 3 passes through the Deck in total.
- {_DRAW_NOTE}""",

    "Dbl Pyramid": f"""
GOAL: Clear every card from the pyramid.

DEAL: 2 decks. A 9-row pyramid of 45 face-up cards. The rest is the Deck.

PLAY:
- {_PAIRS_13}
- {_OPEN}
- Click the Deck to turn cards onto the PlayStack. ONE pass only.
- {_DRAW_NOTE}""",

    "Cheops": f"""
GOAL: Clear every card from the pyramid.

DEAL: A 7-row pyramid of 28 face-up cards. The rest is the Deck.

PLAY:
- Remove pairs of the SAME rank or ONE RANK APART (7+7, 7+8, 7+6).
  No wrap: King and Ace are not a pair. Kings are not removed on their own.
- {_OPEN}
- Click the Deck to turn cards onto the PlayStack. ONE pass only.
- {_DRAW_NOTE}""",

    "Giza": f"""
GOAL: Clear every card: the pyramid AND all 8 PlayStacks.

DEAL: A 7-row pyramid of 28 face-up cards. The other 24 cards are dealt face up
into 8 PlayStacks of 3. There is no Deck.

PLAY:
- {_PAIRS_13}
- {_OPEN}
- Only the top card of each PlayStack is playable; PlayStack cards can pair with
  each other as well as with the pyramid.
- "Check Moves" just tells you whether you are stuck.""",

    "Apophis": f"""
GOAL: Clear every card from the pyramid.

DEAL: A 7-row pyramid of 28 face-up cards. The rest is the Deck.

PLAY:
- {_PAIRS_13}
- {_OPEN}
- There are 3 PlayStacks: each Deck click puts one card on each of them.
  Their top cards can pair with each other and with the pyramid.
- 2 passes through the Deck.""",

    "Anubis": f"""
GOAL: Clear every card from the pyramid.

DEAL: 2 decks. A 9-row pyramid of 45 face-up cards. The rest is the Deck.

PLAY:
- {_PAIRS_13}
- {_OPEN}
- 3 PlayStacks: each Deck click puts one card on each of them.
- 2 passes through the Deck.""",

    "Triangle": f"""
GOAL: Clear every card from the pyramid.

DEAL: A 7-row pyramid of 28 face-up cards. The rest is the Deck.

PLAY:
- {_PAIRS_13}
- {_OPEN}
- 2 PlayStacks: each Deck click puts one card on each of them.
- ONE pass through the Deck.""",

    "King Tut": f"""
GOAL: Clear every card from the pyramid.

DEAL: A 7-row pyramid of 28 face-up cards. The rest is the Deck.

PLAY:
- {_PAIRS_13}
- {_OPEN}
- Click the Deck to turn 3 cards onto the PlayStack.
- UNLIMITED passes through the Deck.
- {_DRAW_NOTE}""",

    "Dark Pyramid": f"""
GOAL: Clear every card from the pyramid.

DEAL: A 7-row pyramid. Only the bottom row is face up; every other card is face
DOWN until it is uncovered. The rest is the Deck.

PLAY:
- {_PAIRS_13}
- {_OPEN} Cards turn face up as they open.
- Click the Deck to turn cards onto the PlayStack. 3 passes in total.
- {_DRAW_NOTE}""",

    "Eleven Triangle": f"""
GOAL: Clear every card from the pyramid.

DEAL: A 7-row pyramid of 28 face-up cards. The rest is the Deck.

PLAY:
- Remove pairs that add up to 11 (Ace=1 ... 10).
- Picture cards pair with the SAME picture: Jack+Jack, Queen+Queen, King+King.
- {_OPEN}
- 3 PlayStacks: each Deck click puts one card on each of them.
- ONE pass through the Deck.""",
}


class Pyramid(CardGame):
    title = "Pyramid"
    CARD_BACK = "CardBackRed"
    AUTO_MOVE_ORDER = ("foundation",)
    MAX_DECK_PASS = 3
    HELP_RULES = HELP_RULES
    game_title = "Pyramid"
    geometry = "900x780"
    tab_rows = 7        # Rows in the tableau
    rules = 0
    pstacks = 1         # how many stacks of playable cards dealt
# inherited 
#   draw_count          # How many cads to deal per playstack pile
#   deck.copies         # How many decks of cards to use
    # --------------------------------------------------------------------------
    # 1. LAYOUT: where every pile sits and how it is drawn
    # --------------------------------------------------------------------------
    def layout(self):
        _, y_offs = self.geometry.split("x")
        y_offs = int(y_offs) - 180 - int(f'{self.draw_count * 24 if GAME_RULES[self.rules] == "giza" else 0}')
        x_offs = 340 if self.pstacks < 4 else 150

        if GAME_RULES[self.rules] == "giza":
            self.stock = []     # no deck, and forget the last game's stock pile
        else:
            self.stock = self.add_pile("stock", 255, y_offs, show_last=1,
                                grab="none", label="Deck")

        waste_offs = 24 if GAME_RULES[self.rules] == "giza" else 0
        waste_fan = (
            (0, waste_offs)
            if waste_offs
            else (22 if self.draw_count > 1 else 0, 1)
        )
        for idx in range(self.pstacks):
            self.waste = self.add_pile("waste", x_offs + idx * 80, y_offs,
                            fan=waste_fan,
                            show_last=3 if self.draw_count > 1 else 2,
                            grab="top", label="PlayStack")
        self.foundation = self.add_pile("foundation", x_offs + 80 + self.pstacks * 80, y_offs,
                                fan=(0, 1), grab="top", label="Discards")

        x_offset = 440
        y_offset = 50
        for row in range(self.tab_rows):
            for col in range(row + 1):
                x = x_offset + col * (CARD_WIDTH + SPACING) - row * (CARD_WIDTH / 2)
                y = y_offset + row * (CARD_HEIGHT + SPACING) / 2
                self.add_pile("tableau", x, y,
                              fan=(0, 24), grab="run", flip_top=True,
                              label=f"Stack{row * (row + 1) // 2 + col}")
            x_offset -= CARD_WIDTH / 9
 

    # --------------------------------------------------------------------------
    # 2. DEAL: one face-up card per tableau slot, then the first draw.
    #    Whatever is left in the deck becomes the stock automatically.
    # --------------------------------------------------------------------------
    def deal(self, deck):
        # index of the first card in the bottom row: 21 for 7 rows, 36 for 9
        unlocked_start = self.tab_rows * (self.tab_rows - 1) // 2
        for index, pile in enumerate(self.piles_of("tableau")):
            f_up = not (GAME_RULES[self.rules] == "dark_pyramid" and index < unlocked_start)
            if not deck.cards:
                break
            pile.append(deck.deal_card(face_up=f_up, unblocked=index >= unlocked_start))
        for pile in self.piles_of("waste"):
            count = min(self.draw_count, len(deck.cards))
            if GAME_RULES[self.rules] == "giza":
                for card_index in range(count):
                    pile.append(
                        deck.deal_card(
                            face_up=True,
                            unblocked=card_index == count - 1,
                        )
                    )
            elif count:
                pile.extend(deck.deal(count, face_up=True))
            if not deck.cards:
                break

    # --------------------------------------------------------------------------
    # 3. MOVE RULES
    #    Tableau cards may only be picked when no cards overlap them.
    # --------------------------------------------------------------------------
    def can_grab(self, pile, index):
        if pile.kind == "tableau":
            return (
                0 <= index < len(pile)
                and index == len(pile) - 1
                and pile[index].face_up
                and pile[index].unblocked
            )
        return super().can_grab(pile, index)

    def can_drop(self, cards, source, target):
        if self.game_over or not cards:
            return False
        first = cards[0]
        if target.kind == "foundation":
            return (
                GAME_RULES[self.rules] in STD_RULES
                and len(cards) == 1
                and source.kind in ("waste", "tableau")
                and first.value == 13
                and (source.kind == "waste" or first.unblocked)
            )
        return target.kind in ("tableau", "waste") and self._pair_is(cards, source, target)

    def _match(self, first, second):
        """Return whether two face-up cards pair under the current rule."""
        if not (first.face_up and second.face_up):
            return False
        if GAME_RULES[self.rules] in STD_RULES:
            return first.value != 13 and first.value + second.value == 13
        elif GAME_RULES[self.rules] == "eleven_triangle":
            return (first.value > 10 and second.value > 10 and first.value == second.value) or (first.value + second.value == 11)
        return abs(first.value - second.value) <= 1  # cheops: same rank or one apart

    def _pair_is(self, cards, source, target):
        """Return whether dropping cards on target's single open card is a legal pair."""
        if (
            len(cards) != 1
            or source.kind not in ("waste", "tableau")
            or target is source
            or not target
        ):
            return False
        if target.kind == "waste":       # PlayStack top with PlayStack top
            return source.kind == "waste" and self._match(cards[0], target[-1])
        if target.kind != "tableau" or len(target) != 1:
            return False
        first, second = cards[0], target[-1]
        if source.kind == "tableau" and not first.unblocked:
            return False
        return second.unblocked and self._match(first, second)

    def move(self, source, index, target):
        # a pyramid card dropped on a PlayStack is the same pair, the other way round
        if source.kind == "tableau" and target.kind == "waste" and target:
            return self.move(target, len(target) - 1, source)
        if (
            not self.game_over
            and target.kind in ("tableau", "waste")
            and source.kind in ("waste", "tableau")
            and self.can_grab(source, index)
            and self._pair_is(source[index:], source, target)
        ):
            self.save_undo()
            first = source.pop()
            second = target.pop()
            self.foundation.extend((first, second))
            self.score += 20
            self._refresh_waste_unblocked(source, target)
            self._refresh_unblocked()
            self.sound("aces")
            return True
        return super().move(source, index, target)

    def auto_move(self, source, index):
        if not self.can_grab(source, index):
            return False
        card = source[index]
        if GAME_RULES[self.rules] in STD_RULES and card.value == 13:
            return self.move(source, index, self.foundation)
        if source.kind not in ("waste", "tableau"):
            return False
        if source.kind == "tableau":
            for waste in self.piles_of("waste"):
                if (
                    waste
                    and self._match(card, waste[-1])
                    and self.move(waste, len(waste) - 1, source)
                ):
                    return True
        return any(
            target is not source
            and target
            and (target.kind == "waste" or target[-1].unblocked)
            and self._match(card, target[-1])
            and self.move(source, index, target)
            for target in self.piles_of("tableau")
            + (self.piles_of("waste") if source.kind == "waste" else [])
        )

    def _has_moves(self):
        """Can anything still be removed from the open pyramid and PlayStack cards?"""
        cards = [p[-1] for p in self.piles_of("tableau") if p and p[-1].unblocked]
        cards += [p[-1] for p in self.piles_of("waste") if p]
        if GAME_RULES[self.rules] in STD_RULES and any(c.value == 13 for c in cards):
            return True
        return any(self._match(a, b) for i, a in enumerate(cards) for b in cards[i + 1:])

    def _refresh_unblocked(self):
        tableau = self.piles_of("tableau")
        for index, pile in enumerate(tableau):
            row = 0
            while (row + 1) * (row + 2) // 2 <= index:
                row += 1
            if row == self.tab_rows - 1:
                unblocked = True
            else:
                row_start = row * (row + 1) // 2
                column = index - row_start
                child_start = (row + 1) * (row + 2) // 2
                unblocked = not tableau[child_start + column] and not tableau[child_start + column + 1]
            for card in pile:
                card._unblocked = unblocked
                if unblocked:
                    card.face_up = True
                
    def _refresh_waste_unblocked(self, *piles):
        for pile in set(piles):
            if pile.kind != "waste":
                continue
            for index, card in enumerate(pile):
                card._unblocked = index == len(pile) - 1


    def after_move(self, cards, source, target):
        super().after_move(cards, source, target)
        if source.kind == "waste":
            self._refresh_waste_unblocked(source)
        if source.kind == "tableau" and target.kind == "foundation":
            self._refresh_unblocked()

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

    def new_game(self):
        self._unblocked_history = []
        # layout() only ever adds piles, so throw the old table away first; it is
        # then rebuilt for the current variant's rows and the current draw mode
        self.piles.clear()
        self.layout()
        super().new_game()

    # --------------------------------------------------------------------------
    # 4. THE DECK: deal draw_count cards; when it is empty, turn the waste over
    #    and deal again in the same click.
    # --------------------------------------------------------------------------
    def stock_clicked(self):
        if self.game_over:
            return
        if GAME_RULES[self.rules] == "giza":    # no deck: only check for a dead end
            if not self.is_won() and not self._has_moves():
                self.is_lost(True)
            return
        waste_piles = self.piles_of("waste")
        recycle = not self.stock
        if recycle:
            if not any(waste_piles):
                if not self._has_moves():
                    self.is_lost(True)
                return
            if self.MAX_DECK_PASS and (self.decks_used + 1 >= self.MAX_DECK_PASS):
                self.is_lost(True)
                return
        self.save_undo()     # before counting the pass, so Undo gives it back
        if recycle:
            self.decks_used += 1
            for pile in waste_piles:
                for card in reversed(pile):
                    card.face_up = False
                    self.stock.append(card)
                pile.clear()

        if self.pstacks == 1:       # one PlayStack: draw_count cards onto it
            targets = [self.waste] * min(self.draw_count, len(self.stock))
        else:                       # several: one card onto each
            targets = waste_piles[:len(self.stock)]
        for pile in targets:
            card = self.stock.pop()
            card.face_up = True
            card._unblocked = True
            pile.append(card)
        self.sound("deal")

    # --------------------------------------------------------------------------
    # 5. SCORING: +10 onto a foundation, -10 when a card comes back off one.
    #    Winning: every tableau stack of the pyramid has been cleared.
    #    Giza also needs every PlayStack cleared (all 52 cards).
    # --------------------------------------------------------------------------
    def is_won(self, trigger: bool = False) -> bool:
        if trigger:
            return True
        # the discards check stops an empty, not-yet-dealt table counting as a win
        cleared = bool(self.foundation) and not any(self.piles_of("tableau"))
        if GAME_RULES[self.rules] == "giza":
            return cleared and not any(self.piles_of("waste"))
        return cleared

    def move_score(self, cards, source, target):
        points = 0
        if target.kind == "foundation":
            points += 10
        if source.kind == "foundation":
            points -= 10
        return points

    def status_text(self):
        # every redraw rewrites the status line, so the loss message lives here too
        if self.game_over:
            return f"{self.LOSS_MESSAGE}  Total Score: {self.score}"
        return f"Total Score: {self.score}"

    # --------------------------------------------------------------------------
    # 6. EXTRA BUTTONS: draw 1 / draw 3
    # --------------------------------------------------------------------------

    def deal_button_text(self):
        if GAME_RULES[self.rules] == "giza":
            return "Check Moves"
        return "Deal Card" if self.draw_count == 1 else f"Deal {self.draw_count} Cards"

    def add_buttons(self):
        self.draw_mode_button = self.add_button(self._draw_mode_text(),
                                                self.toggle_draw_mode,rownum=0, colnum=4)

        game_titles = tuple(item["title"] for item in GAME_VARIANTS.values())
        self.game_selector = StringVar(self, value="Pyramid")
        self.pyramid_game_selector = ttk.Combobox(
            self.control_bar,
            textvariable=self.game_selector,
            values=game_titles,
            state="readonly",
            width=max(map(len, game_titles)),
        )
        self.pyramid_game_selector.grid(row=0, column=5, padx=4, pady=4)
        self.pyramid_game_selector.bind(
            "<<ComboboxSelected>>",
            lambda _event: self.toggle_game(self.game_selector.get()),
        )

    def _draw_mode_text(self):
        return "Switch to Draw 3" if self.draw_count == 1 else "Switch to Draw 1"

    def toggle_draw_mode(self):
        """Swap between draw 1 and draw 3, then start a new game."""
        self.draw_count = 1 if self.draw_count == 3 else 3
        self._refresh_buttons()
        self.new_game()

    def _refresh_buttons(self):
        self.deal_button.config(text=self.deal_button_text())
        # draw 3 only means something when there is a single PlayStack
        self.draw_mode_button.config(text=self._draw_mode_text(),
                                     state="normal" if self.pstacks == 1 else "disabled")

    def toggle_game(self, name):
        """Switch to another pyramid variant, then start a new game."""
        game = GAME_VARIANTS.get(name)
        if game is None:
            game = next(
                (item for item in GAME_VARIANTS.values() if item["title"] == name),
                None,
            )
        if game is None:
            raise ValueError(f"Unknown Pyramid game: {name}")
        self.geometry = game["size"]
        self.game_title = game["title"]
        self.deck.copies = game["decks"]
        self.tab_rows = game["rows"]
        self.rules = game["rules"]
        self.pstacks = game["pstacks"]
        self.MAX_DECK_PASS = game["passes"]
        self.draw_count = 3 if GAME_RULES[self.rules] in ("king_tut", "giza") else 1
        # here rather than in new_game(): at startup quick_tk adds to the title
        # after new_game() runs, and Reset Game should leave the window size alone
        self.app.root.title(self.game_title)
        self.app.root.geometry(self.geometry)
        self._refresh_buttons()
        self.new_game()

if __name__ == "__main__":
    run_game(Pyramid, size=CANVAS_SIZE)
