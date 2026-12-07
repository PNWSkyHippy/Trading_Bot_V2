import unittest

from card_game_logic import CardDeck, Pile
from TKPyramid import Pyramid


class PyramidDealTests(unittest.TestCase):
    def test_deals_one_face_up_card_per_tableau_slot(self):
        game = Pyramid.__new__(Pyramid)
        game.piles = [Pile("tableau", index, 0, 0) for index in range(28)]
        game.waste = Pile("waste", 0, 0, 0)
        game.piles.append(game.waste)
        game.draw_count = 1
        deck = CardDeck()
        deck.new_deck()

        Pyramid.deal(game, deck)

        tableau = game.piles_of("tableau")
        self.assertEqual([len(pile) for pile in tableau], [1] * 28)
        self.assertTrue(all(pile[0].face_up for pile in tableau))
        self.assertEqual(len(game.waste), 1)
        self.assertTrue(game.waste[0].face_up)
        self.assertEqual(len(deck.cards), 23)


if __name__ == "__main__":
    unittest.main()
