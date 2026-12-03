"""
TKKlondike.py - Klondike solitaire (draw 1 or draw 3) on card_game_logic.

This file is the template for the other games. A game is only its rules:
the numbered sections below are all you rewrite for Spider, FreeCell or
Pyramid. Drawing, dragging, double-click, right-click deal, undo, scoring
display and the win fireworks all come from card_game_logic.CardGame.
"""
from card_game_logic import CardGame, is_run, run_game


class Klondike(CardGame):
    title = "Klondike"
    CARD_BACK = "CardBackRed"
    AUTO_MOVE_ORDER = ("foundation", "tableau")   # double-click tries these
    draw_count = 3                                # 1 or 3 ("Switch to Draw" button)

    # --------------------------------------------------------------------------
    # 1. LAYOUT: where every pile sits and how it is drawn
    # --------------------------------------------------------------------------
    def layout(self):
        for n in range(4):
            self.add_pile("foundation", 110 + n * 110, 50,
                          fan=(0, 1), grab="top", label=f"Aces{n + 1}")
        self.waste = self.add_pile("waste", 600, 50, fan=(22, 0), show_last=3,
                                   grab="top", label="PlayStack")
        self.stock = self.add_pile("stock", 800, 50, show_last=1,
                                   grab="none", label="Deck")
        for n in range(7):
            self.add_pile("tableau", 110 + n * 110, 200, fan=(0, 24),
                          grab="run", flip_top=True, label=f"Stack{n + 1}")

    # --------------------------------------------------------------------------
    # 2. DEAL: 1..7 cards per column, top card face up, then the first draw.
    #    Whatever is left in the deck becomes the stock automatically.
    # --------------------------------------------------------------------------
    def deal(self, deck):
        for column, pile in enumerate(self.piles_of("tableau")):
            for row in range(column + 1):
                pile.append(deck.deal_card(face_up=(row == column)))
        self.waste.extend(deck.deal(self.draw_count, face_up=True))

    # --------------------------------------------------------------------------
    # 3. MOVE RULES
    #    can_grab: the default (Pile.grab plus "all face up") is enough here,
    #    because face-up Klondike columns are always a valid run.
    # --------------------------------------------------------------------------
    def can_drop(self, cards, source, target):
        first = cards[0]
        if target.kind == "foundation":
            if len(cards) != 1 or source.kind == "foundation":
                return False
            if not target:
                return first.value == 1                 # aces start a foundation
            top = target[-1]
            return first.suit == top.suit and first.value == top.value + 1

        if target.kind == "tableau":
            if first.value == 1 or not is_run(cards, alternate_colors=True):
                return False
            if not target:
                return first.value == 13                # only kings fill a gap
            top = target[-1]
            return top.face_up and first.value == top.value - 1 and first.color != top.color

        return False                                    # never onto waste / stock

    # --------------------------------------------------------------------------
    # 4. THE DECK: deal draw_count cards; when it is empty, turn the waste over
    #    and deal again in the same click.
    # --------------------------------------------------------------------------
    def stock_clicked(self):
        if not self.stock and not self.waste:
            return
        self.save_undo()
        if not self.stock:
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
    #    Winning uses the default is_won(): all 52 cards on the foundations.
    # --------------------------------------------------------------------------
    def move_score(self, cards, source, target):
        points = 0
        if target.kind == "foundation":
            points += 10
        if source.kind == "foundation":
            points -= 10
        return points

    def status_text(self):
        return f"Total Score: {self.score}"

    # --------------------------------------------------------------------------
    # 6. EXTRA BUTTONS: draw 1 / draw 3
    # --------------------------------------------------------------------------
    def deal_button_text(self):
        return "Deal 1 Card" if self.draw_count == 1 else f"Deal {self.draw_count} Cards"

    def add_buttons(self):
        self.draw_mode_button = self.add_button(self._draw_mode_text(),
                                                self.toggle_draw_mode)

    def _draw_mode_text(self):
        return "Switch to Draw 3" if self.draw_count == 1 else "Switch to Draw 1"

    def toggle_draw_mode(self):
        """Swap between draw 1 and draw 3, then start a new game."""
        self.draw_count = 1 if self.draw_count == 3 else 3
        self.deal_button.config(text=self.deal_button_text())
        self.draw_mode_button.config(text=self._draw_mode_text())
        self.new_game()


if __name__ == "__main__":
    run_game(Klondike)
