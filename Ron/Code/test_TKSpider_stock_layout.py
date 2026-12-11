import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from card_game_logic import CARD_WIDTH, Card, CardDeck
from TKSpider import Spider


class ThreeBlindMiceStockLayoutTests(unittest.TestCase):
    def start_game(self, title):
        game = Spider.__new__(Spider)
        game.deck = CardDeck()
        game.piles = []
        game.undo_history = []
        game.canvas = Mock()
        game.app = SimpleNamespace(root=Mock())
        game._refresh_buttons = Mock()
        game.toggle_game(title)
        return game

    def make_game(self, rules):
        game = Spider.__new__(Spider)
        game.geometry = "1100x780" if rules == 5 else "900x780"
        game.draw_count = 1
        game.rules = rules
        game.dstacks = {4: 4, 5: 12}.get(rules, 8)
        game.tab_rows = 12 if rules == 5 else 10
        game.piles = []
        game.layout()
        return game

    def test_three_blind_mice_shows_both_face_up_stock_cards_with_offset(self):
        game = self.make_game(rules=4)
        deck = CardDeck()
        deck.new_deck()

        game.deal(deck)

        stock = game.first_pile("stock")
        self.assertEqual(len(stock), 2)
        self.assertEqual(stock.show_last, 2)
        self.assertEqual(stock.fan, (CARD_WIDTH // 4, 0))
        self.assertEqual(stock.card_xy(0), (stock.x, stock.y))
        self.assertEqual(stock.card_xy(1), (stock.x + CARD_WIDTH // 4, stock.y))
        self.assertTrue(stock[0].face_up)
        self.assertFalse(stock[0]._unblocked)
        self.assertTrue(stock[1].face_up)
        self.assertTrue(stock[1]._unblocked)

    def test_other_spider_layout_keeps_stock_unfanned(self):
        game = self.make_game(rules=8)

        stock = game.first_pile("stock")
        self.assertIsNone(stock.show_last)
        self.assertEqual(stock.fan, (0, 0))

    def test_chinese_variant_initializes_with_three_suits(self):
        game = self.make_game(rules=5)

        with patch("TKSpider.CardGame.new_game"):
            game.new_game()

        self.assertEqual(game.deck.suits, ("Spades", "Hearts", "Diamonds"))

    def test_chinese_layout_uses_twelve_waste_and_tableau_piles(self):
        game = self.make_game(rules=5)

        self.assertEqual(len(game.piles_of("waste")), 12)
        self.assertEqual(len(game.piles_of("tableau")), 12)

    def test_chinese_deals_six_cards_with_only_the_visible_card_face_up(self):
        game = self.make_game(rules=5)
        deck = CardDeck()
        deck.cards = [Card("Ace", "Spades") for _ in range(72)]

        game.deal(deck)

        tableau = game.piles_of("tableau")
        self.assertEqual([len(pile) for pile in tableau], [6] * 12)
        for pile in tableau:
            self.assertTrue(pile[-1].face_up)
            self.assertTrue(all(not card.face_up for card in pile[:-1]))

    def test_chinese_uses_four_three_suit_decks_and_leaves_84_in_stock(self):
        game = self.start_game("Chinese")

        self.assertEqual(game.deck.suits, ("Spades", "Hearts", "Diamonds"))
        self.assertEqual(game.deck.copies, 4)
        self.assertEqual(len(game.stock), 84)
        self.assertEqual(sum(len(pile) for pile in game.piles), 156)

    def test_mrs_mop_uses_two_decks_and_deals_all_cards_face_up(self):
        game = self.start_game("Mrs. Mop")
        tableau = game.piles_of("tableau")

        self.assertEqual(len(tableau), 13)
        self.assertEqual(len(game.piles_of("waste")), 8)
        self.assertEqual([len(pile) for pile in tableau], [8] * 13)
        self.assertTrue(all(card.face_up for pile in tableau for card in pile))
        self.assertEqual(game.deck.copies, 2)
        self.assertEqual(sum(len(pile) for pile in game.piles), 104)
        self.assertFalse(game.stock)


if __name__ == "__main__":
    unittest.main()
