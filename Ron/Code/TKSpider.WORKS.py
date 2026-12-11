"""
TKSpider.py - Spider solitaire on card_game_logic.

This file is the template for the other games. A game is only its rules:
the numbered sections below are all you rewrite for Spider, FreeCell or
Pyramid. Drawing, dragging, double-click, right-click deal, undo, scoring
display and the win fireworks all come from card_game_logic.CardGame.
Games:
Spider             	ToDo
Spider 1 Suit       ToDo
Spider 2 Suits      ToDo
Relaxed             ToDo
Spiderette          ToDo
Will o'the Wisp     ToDo
Simple Simon        ToDo
Mrs. Mop            ToDo
"""
from tkinter import StringVar, ttk

from musicpy import C, play

from arcade import load_sound, play_sound
from card_game_logic import CARD_HEIGHT, CARD_WIDTH, Card, CardDeck, RANKS, CardGame, run_game

SPACING = 10
CANVAS_SIZE = (900, 780)
CANVAS_HEIGHT = 780

SUITS_LIST = [
    ("Spades",),
    ("Spades", "Hearts"),
    ("Spades", "Hearts", "Clubs"),
    ("Spades", "Hearts", "Clubs", "Diamonds")

]

GAME_RULES = (
    "spider",
    "spider_1st",
    "spider_2st",
    "spiderette",
    "willo_wisp",
    "smp_simon",
    "mrs_mop",
)
STD_RULES = (
    "spider", "spider_1st", "spider_2st", "spiderette", "willo_wisp", "smp_simon", "mrs_mop"
)

GAME_VARIANTS = {
    "spider": {
        "title": "Spider", "size": "900x780", "decks": 2, "rows": 10, "rules": 0, "dstacks": 8, "passes": 1, "suits": 4
    }, 
    "spider_1st": {
        "title": "Spider 1 Suit","size":  "900x780", "decks": 2, "rows": 10, "rules": 1, "dstacks": 8, "passes": 1, "suits": 1
    }, 
    "spider_2st": {
        "title": "Spider 2 Suits", "size":  "900x780", "decks": 2, "rows": 10, "rules": 2, "dstacks": 8, "passes": 1, "suits": 2
    },
    "spiderette": {
        "title": "Spiderette", "size":  "900x780", "decks": 2, "rows": 7, "rules": 4, "dstacks": 8, "passes": 1, "suits": 4
    },
    "willo_wisp": {
        "title": "Will o'the Wisp","size":  "900x880", "decks": 2, "rows": 9, "rules": 4, "dstacks": 8, "passes": 2, "suits": 4
    },
    "smp_simon": {
        "title": "Simple Simon","size":  "900x780", "decks": 1, "rows": 7, "rules": 5, "dstacks": 8, "passes": 1, "suits": 4
    },
    "mrs_mop": {
        "title": "Mrs. Mop","size":  "900x770", "decks": 1, "rows": 7, "rules": 6, "dstacks": 8, "passes": 0, "suits": 4
    }
}

class Spider(CardGame):
    title = "Spider"
    CARD_BACK = "CardBackRed"
    AUTO_MOVE_ORDER = ("foundation",)
    MAX_DECK_PASS = 3
    game_title = "Spider"
    geometry = "900x780"
    tab_rows = 10     # Rows in the tableau
    rules = 0
    dstacks = 1 
    relaxed_mode = False
    dstacks = 8

    MAX_DECK_PASS = 1
    draw_count = 1
        # layout() only ever add
# inherited 
#   draw_count          # How many cads to deal per playstack pile
#   deck.copies         # How many decks of cards to use
    # --------------------------------------------------------------------------
    # 1. LAYOUT: where every pile sits and how it is drawn
    # --------------------------------------------------------------------------
    def layout(self):
        _, y_offs = self.geometry.split("x")
        y_offs = int(y_offs) - 180 - int(f'{self.draw_count * 24 if GAME_RULES[self.rules] == "giza" else 0}')
        x_offs = 340 if self.dstacks < 4 else 150

        if GAME_RULES[self.rules] == 8:
            self.stock = []     # no deck, and forget the last game's stock pile
        else:
            self.stock = self.add_pile("stock", 100, 100, show_last=1,
                                grab="none", label="Deck")

        waste_offs = 24 if GAME_RULES[self.rules] != "spiderette" else 0
        waste_fan = (
            (0, waste_offs)
            if waste_offs
            else (22 if self.draw_count > 1 else 0, 1)
        )
        
        if GAME_RULES[self.rules] == 8:
            for idx in range(self.dstacks):
                self.waste = self.add_pile("waste", x_offs + idx * 80, y_offs,
                                fan=waste_fan,
                                show_last=3 if self.draw_count > 1 else 2,
                                grab="top", label="PlayStack")

        for row in range(8):					
        	self.foundation = self.add_pile("foundation", 250 + (row * 80), 100,
                            fan=(0, 1), grab="top", label="Discards")

        x_offset = 100
        y_offset = 250
        for row in range(self.tab_rows):
#            for col in range(int(f'{6 if row < 4 else 4}')):
            x = x_offset + row * (CARD_WIDTH + 10)
            y = y_offset
            #  + col * (CARD_HEIGHT // 4)
            self.add_pile("tableau", x, y,
                            fan=(0, 24), grab="run", flip_top=True,
                            label=f"Stack{row * (row + 1) // 2}")
            x_offset -= CARD_WIDTH / 9
 

    # --------------------------------------------------------------------------
    # 2. DEAL: one face-up card per tableau slot, then the first draw.
    #    Whatever is left in the deck becomes the stock automatically.
    # --------------------------------------------------------------------------
    def deal(self, deck):
        # index of the first card in the bottom row: 21 for 7 rows, 36 for 9
        unlocked_start = self.tab_rows * (self.tab_rows - 1) // 2
        for index, pile in enumerate(self.piles_of("tableau")):
            if index < 4:
                for j in range(6):
                    f_up = not (j < 5)   
                    if not deck.cards:
                        break
                    pile.append(deck.deal_card(face_up=f_up, unblocked=f_up))
            else:
                for j in range (5):
                    f_up = not (j < 4)
                    if not deck.cards:
                        break
                    pile.append(deck.deal_card(face_up=f_up, unblocked=f_up))

    #----------------------------------------------------------------------------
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
                and source.kind in ("tableau")
                and (source.kind == "tableau" or first.unblocked)
            )
        return target.kind in ("tableau") and self._pair_is(cards, source, target)

    def _match(self, first, second):
        """Return whether two face-up cards pair under the current rule."""
        if not (first.face_up and second.face_up):
            return False
        if GAME_RULES[self.rules] in STD_RULES:
            return first.value == second.value - 1
#        elif GAME_RULES[self.rules] == "eleven_triangle":
#            return (first.value > 10 and second.value > 10 and first.value == second.value) or (first.value + second.value == 11)
#        return abs(first.value - second.value) <= 1  # cheops: same rank or one apart
        return False

    def _pair_is(self, cards, source, target):
        """Return whether dropping cards on target's single open card is a legal pair."""
        if (
            len(cards) != 1
            or source.kind not in ("tableau")
            or target is source
            or not target
        ):
            return False
#        if target.kind == "waste":       # PlayStack top with PlayStack top
#            return source.kind == "waste" and self._match(cards[0], target[-1])
        if target.kind != "tableau" or len(target) != 1:
            return False
        first, second = cards[0], target[-1]
        if source.kind == "tableau" and not first.unblocked:
            return False
        return second.unblocked and self._match(first, second)

    def move(self, source, index, target):
        # a spider card dropped on a PlayStack is the same pair, the other way round
 #       if source.kind == "tableau" and target.kind == "tableau" and target:
 #           return self.move(target, len(target) - 1, source)
        if (
            not self.game_over
            and target.kind in ("tableau")
            and source.kind in ("tableau")
            and self.can_grab(source, index)
            and self._pair_is(source[index:], source, target)
        ):
            self.save_undo()
            first = source.pop()
            second = target.pop()
            self.foundation.extend((first, second))
            self.score += 20
            self._refresh_tableau_unblocked(source, target)
            self._refresh_unblocked()
            self.sound("aces")
            return True
        return super().move(source, index, target)

    def auto_move(self, source, index):
        if not self.can_grab(source, index):
            return False
        card = source[index]
        if GAME_RULES[self.rules] in STD_RULES:
            return self.move(source, index, self.foundation)
        if source.kind not in ("tableau"):
            return False
        if source.kind == "tableau":
            for tabl in self.piles_of("tableau"):
                if (
                    tabl
                    and self._match(card, tabl[-1])
                    and self.move(tabl, len(tabl) - 1, source)
                ):
                    return True
        return any(
            target is not source
            and target
            and (target.kind == "tableau" or target[-1].unblocked)
            and self._match(card, target[-1])
            and self.move(source, index, target)
            for target in self.piles_of("tableau")
            + (self.piles_of("tableau") if source.kind == "tableau" else [])
        )

    def _has_moves(self):
        """Can anything still be removed from the open spider and PlayStack cards?"""
        cards = [p[-1] for p in self.piles_of("tableau") if p and p[-1].unblocked]
        cards += [p[-1] for p in self.piles_of("tableau") if p]
#        if GAME_RULES[self.rules] in STD_RULES and any(c.value == 13 for c in cards):
#            return True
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
                card._unblocked = unblocked
    def _refresh_waste_unblocked(self, *piles):
        for pile in set(piles):
            if pile.kind != "waste":
                continue
            for index, card in enumerate(pile):
                card._unblocked = index == len(pile) - 1

    def _refresh_tableau_unblocked(self, *piles):
        for pile in set(piles):
            if pile.kind != "tableau":
                continue
            for index, card in enumerate(pile):
                card._unblocked = index == len(pile) - 1


    def after_move(self, cards, source, target):
        super().after_move(cards, source, target)
#        if source.kind == "waste":
#            self._refresh_waste_unblocked(source)
#        if source.kind == "tableau" and target.kind == "foundation":
#            self._refresh_unblocked()
        if source.kind == "tableau" and target.kind == "tableau":
            self._refresh_tableau_unblocked(source, target)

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
        if self.rules == 0:
            self.deck.copies = 2
            self.deck.suits = ("Spades", "Hearts", "Clubs", "Diamonds")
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
        if GAME_RULES[self.rules] == 8:    # no deck: only check for a dead end
            if not self.is_won() and not self._has_moves():
                self.is_lost(True)
            return

        targets = self.piles_of("tableau")
        for pile in targets:
            if len(self.stock) <= 0:
                break
            card = self.stock.pop()
            card.face_up = True
            card._unblocked = True
            pile.append(card)
        self.sound("deal")

    # --------------------------------------------------------------------------
    # 5. SCORING: +10 onto a foundation, -10 when a card comes back off one.
    #    Winning: every tableau stack of the spider has been cleared.
    #    Giza also needs every PlayStack cleared (all 52 cards).
    # --------------------------------------------------------------------------
    def is_won(self, trigger: bool = False) -> bool:
        if trigger:
            return True
        # the discards check stops an empty, not-yet-dealt table counting as a win
        cleared = bool(self.foundation) and not any(self.piles_of("tableau"))
        if GAME_RULES[self.rules] == "giza":
            return cleared and not any(self.piles_of("waste"))
        
        # Play at 140 BPM; wait=False lets your game loop continue without blocking
        # Play in place of play_sound_fx (loops seamlessly)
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
        self.relaxed_mode_button = self.add_button(self._relaxed_mode_text(),
                                                self.toggle_relaxed_mode,rownum=0, colnum=4)

        game_titles = tuple(item["title"] for item in GAME_VARIANTS.values())
        self.game_selector = StringVar(self, value="Spider")
        self.spider_game_selector = ttk.Combobox(
            self.control_bar,
            textvariable=self.game_selector,
            values=game_titles,
            state="readonly",
            width=max(map(len, game_titles)),
        )
        self.spider_game_selector.grid(row=0, column=5, padx=4, pady=4)
        self.spider_game_selector.bind(
            "<<ComboboxSelected>>",
            lambda _event: self.toggle_game(self.game_selector.get()),
        )

    def _relaxed_mode_text(self):
        return "Disable Relaxed" if self.relaxed_mode == True else "Enable Relaxed"

    def toggle_relaxed_mode(self):
        """Allow empty tableau piles when dealing, without restarting."""
        self.relaxed_mode = not self.relaxed_mode
        self._refresh_buttons()

    def _refresh_buttons(self):
        self.deal_button.config(text=self.deal_button_text())
        # draw 3 only means something when there is a single PlayStack
        self.relaxed_mode_button.config(text=self._relaxed_mode_text(),
                                    state="normal")
#                                     state="normal" if self.dstacks == 1 else "disabled")

    def toggle_game(self, name):
        """Switch to another spider variant, then start a new game."""
        game = GAME_VARIANTS.get(name)
        if game is None:
            game = next(
                (item for item in GAME_VARIANTS.values() if item["title"] == name),
                None,
            )
        if game is None:
            raise ValueError(f"Unknown Spider game: {name}")
        self.geometry = game["size"]
        self.game_title = game["title"]
        self.deck.copies = game["decks"]
        self.tab_rows = game["rows"]
        self.rules = game["rules"]
        self.dstacks = game["dstacks"]
        self.deck.suits = SUITS_LIST[int(game["suits"])-1]
        self.MAX_DECK_PASS = game["passes"]
        self.draw_count = 3 if GAME_RULES[self.rules] in ("king_tut", "giza") else 1
        # here rather than in new_game(): at startup quick_tk adds to the title
        # after new_game() runs, and Reset Game should leave the window size alone
        self.app.root.title(self.game_title)
        self.app.root.geometry(self.geometry)
        self._refresh_buttons()
        self.new_game()

class _SpiderDeck(CardDeck):
    def new_deck(self, num_suits=4):
        """Build literal copies without the shared suit-count multipliers."""
        self.cards = [Card(rank, suit) for _ in range(self.copies)
                      for suit in self.suits for rank in RANKS]


class Spider(Spider):
    """Standard Spider rules; unfinished variants keep their existing hooks."""

    def _standard_spider(self):
        return self.rules in (0, 1, 2)

    def layout(self):
        if not self._standard_spider():
            return super().layout()
        self.stock = self.add_pile("stock", 60, 80, grab="none", label="Deck")
        for i in range(8):
            self.add_pile("waste", 180 + i * 85, 80, grab="none",
                          show_last=1, label="Completed")
        for i in range(10):
            self.add_pile("tableau", 60 + i * 86, 240, fan=(0, 24),
                          grab="run", flip_top=True, label=f"Stack {i + 1}")

    def new_game(self):
        if not self._standard_spider():
            return super().new_game()
        suits = SUITS_LIST[(3, 0, 1)[self.rules]]
        self.deck = _SpiderDeck(suits=suits, copies=8 // len(suits))
        self._unblocked_history = []
        self.piles.clear()
        self.layout()
        CardGame.new_game(self)

    def can_grab(self, pile, index):
        if not self._standard_spider():
            return super().can_grab(pile, index)
        if self.game_over or pile.kind != "tableau" or not 0 <= index < len(pile):
            return False
        cards = pile[index:]
        return (all(c.face_up for c in cards)
                and all(a.suit == b.suit and a.value == b.value + 1
                        for a, b in zip(cards, cards[1:])))

    def can_drop(self, cards, source, target):
        if not self._standard_spider():
            return super().can_drop(cards, source, target)
        if (self.game_over or not cards or source is target
                or source.kind != "tableau" or target.kind != "tableau"):
            return False
        index = len(source) - len(cards)
        return (index >= 0 and source[index:] == list(cards)
                and self.can_grab(source, index)
                and (not target or (target[-1].face_up
                                    and target[-1].value == cards[0].value + 1)))

    def move(self, source, index, target):
        if not self._standard_spider():
            return super().move(source, index, target)
        return CardGame.move(self, source, index, target)

    def auto_move(self, source, index):
        if not self._standard_spider():
            return super().auto_move(source, index)
        return any(self.move(source, index, target)
                   for target in self.piles_of("tableau") if target is not source)

    def _finish_runs(self):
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
        if not self._standard_spider():
            return super().after_move(cards, source, target)
        CardGame.after_move(self, cards, source, target)
        self._finish_runs()
        self._check_loss()

    def stock_clicked(self):
        if not self._standard_spider():
            return super().stock_clicked()
        if self.game_over or not self.stock:
            return
        targets = self.piles_of("tableau")
        if not self.relaxed_mode and any(not pile for pile in targets):
            return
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

    def _has_moves(self):
        if not self._standard_spider():
            return super()._has_moves()
        tableau = self.piles_of("tableau")
        return any(self.can_drop(source[i:], source, target)
                   for source in tableau for i in range(len(source))
                   if self.can_grab(source, i)
                   for target in tableau if target is not source)

    def _check_loss(self):
        if not self.stock and not self.is_won() and not self._has_moves():
            self.is_lost(True)

    def is_won(self, trigger=False):
        if not self._standard_spider():
            return super().is_won(trigger)
        waste = self.piles_of("waste")
        return (len(waste) == 8 and all(len(p) == 13 for p in waste)
                and not any(self.piles_of("tableau")) and not self.stock)

    def deal_button_text(self):
        return "Deal Row" if self._standard_spider() else super().deal_button_text()


if __name__ == "__main__":
    run_game(Spider, size=CANVAS_SIZE)
