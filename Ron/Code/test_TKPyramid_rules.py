import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from card_game_logic import Card, CardDeck, Pile
import TKPyramid
from TKPyramid import Pyramid


def make_game():
    game = Pyramid.__new__(Pyramid)
    game.piles = [
        Pile("waste", 0, 0, 0, grab="top"),
        Pile("foundation", 0, 0, 0, grab="top"),
    ]
    game.tableau = [
        Pile("tableau", index, 0, 0, grab="run") for index in range(28)
    ]
    game.piles.extend(game.tableau)
    game.waste, game.foundation = game.piles[:2]
    game.score = 0
    game.undo_history = []
    game._unblocked_history = []
    game.game_over = False
    game.draw_count = 1
    game.decks_used = 0
    game.tab_rows = 7
    game.canvas = SimpleNamespace(render_all=lambda: None)
    game.sound = lambda _sound: None
    return game


def put_card(pile, rank, *, unblocked=False):
    card = Card(rank, "Spades", face_up=True)
    card._unblocked = unblocked
    pile.append(card)
    return card


class PyramidRulesTests(unittest.TestCase):
    def test_giza_deal_stacks_cards_down_with_only_bottom_card_unblocked(self):
        game = Pyramid.__new__(Pyramid)
        game.piles = []
        game.geometry = "900x780"
        game.pstacks = 8
        game.rules = TKPyramid.GAME_VARIANTS["giza"]["rules"]
        game.draw_count = 3
        game.tab_rows = 7
        game.layout()
        deck = CardDeck()
        deck.new_deck()

        game.deal(deck)

        waste_piles = game.piles_of("waste")
        self.assertEqual(len(waste_piles), 8)
        self.assertTrue(all(pile.fan == (0, 24) for pile in waste_piles))
        self.assertTrue(all(len(pile) == 3 for pile in waste_piles))
        self.assertTrue(all(card.face_up for pile in waste_piles for card in pile))
        self.assertTrue(
            all(
                [card.unblocked for card in pile] == [False, False, True]
                for pile in waste_piles
            )
        )

    def test_pairing_playstack_tops_unblocks_both_newly_exposed_cards(self):
        game = make_game()
        game.rules = TKPyramid.GAME_VARIANTS["giza"]["rules"]
        first_waste = Pile("waste", 0, 0, 0, grab="top")
        second_waste = Pile("waste", 1, 0, 0, grab="top")
        game.foundation = Pile("foundation", 0, 0, 0)
        game.piles = [first_waste, second_waste, game.foundation]
        game.waste = second_waste

        first_bottom = Card("5", "Hearts", face_up=True)
        first_bottom._unblocked = False
        first_top = put_card(first_waste, "8")
        second_bottom = Card("Queen", "Diamonds", face_up=True)
        second_bottom._unblocked = False
        second_top = put_card(second_waste, "5")
        first_waste.insert(0, first_bottom)
        second_waste.insert(0, second_bottom)

        self.assertTrue(game.move(first_waste, 1, second_waste))

        self.assertEqual(list(game.foundation), [first_top, second_top])
        self.assertTrue(first_bottom.unblocked)
        self.assertTrue(second_bottom.unblocked)

    def test_multi_waste_stock_click_deals_only_available_cards(self):
        for remaining in range(1, 4):   # 0 is a recycle, covered by the next test
            with self.subTest(remaining=remaining):
                game = make_game()
                game.stock = Pile("stock", 0, 0, 0)
                waste_piles = [Pile("waste", index, 0, 0) for index in range(3)]
                game.piles = [game.stock, *waste_piles]
                game.waste = waste_piles[-1]
                game.pstacks = 3
                game.draw_count = 1
                game.MAX_DECK_PASS = 3
                game.stock.extend(
                    Card(str(value), "Clubs") for value in range(1, remaining + 1)
                )
                existing_cards = [
                    Card("King", "Hearts", face_up=True),
                    Card("Queen", "Diamonds", face_up=True),
                    Card("Jack", "Spades", face_up=True),
                ]
                for pile, card in zip(waste_piles, existing_cards):
                    pile.append(card)

                game.stock_clicked()

                self.assertEqual(
                    sum(len(pile) for pile in waste_piles),
                    3 + remaining,
                )
                self.assertTrue(all(card.face_up for pile in waste_piles for card in pile))
                self.assertFalse(game.stock)
                self.assertTrue(
                    all(card in pile for card, pile in zip(existing_cards, waste_piles))
                )

    def test_empty_stock_recycles_every_waste_pile(self):
        game = make_game()
        game.stock = Pile("stock", 0, 0, 0)
        waste_piles = [Pile("waste", index, 0, 0) for index in range(3)]
        game.piles = [game.stock, *waste_piles]
        game.waste = waste_piles[-1]
        game.pstacks = 3
        game.MAX_DECK_PASS = 3
        cards = [Card("Ace", "Spades"), Card("2", "Hearts"), Card("3", "Clubs")]
        for pile, card in zip(waste_piles, cards):
            pile.append(card)

        game.stock_clicked()

        self.assertEqual(sum(len(pile) for pile in waste_piles), 3)
        dealt_cards = [card for pile in waste_piles for card in pile]
        self.assertCountEqual(dealt_cards, cards)
        self.assertTrue(all(card.face_up for card in dealt_cards))

    def test_king_tut_rule_index_supports_card_actions(self):
        game = make_game()
        game.rules = TKPyramid.GAME_VARIANTS["king_tut"]["rules"]
        king = put_card(game.waste, "King")

        self.assertTrue(game.auto_move(game.waste, 0))
        self.assertEqual(list(game.foundation), [king])
        self.assertEqual(game.score, 10)

    def test_king_tut_matches_thirteen_pairs(self):
        game = make_game()
        game.rules = TKPyramid.GAME_VARIANTS["king_tut"]["rules"]
        waste_card = put_card(game.waste, "8")
        tableau_card = put_card(game.tableau[27], "5", unblocked=True)

        self.assertTrue(game.auto_move(game.tableau[27], 0))
        self.assertEqual(list(game.foundation), [waste_card, tableau_card])
        self.assertEqual(game.score, 20)

    def test_every_configured_rule_index_has_a_rule_entry(self):
        configured_rules = {
            variant["rules"] for variant in TKPyramid.GAME_VARIANTS.values()
        }

        self.assertTrue(all(0 <= rule < len(TKPyramid.GAME_RULES) for rule in configured_rules))

    def test_king_tut_has_a_deck_that_can_be_shuffled_and_dealt(self):
        copies = TKPyramid.GAME_VARIANTS["king_tut"]["decks"]
        deck = CardDeck(copies=copies)
        deck.new_deck()

        self.assertGreater(len(deck.cards), 0)
        deck.reset_deck()
        self.assertEqual(len(deck.cards), 52)

    def test_game_selector_lists_titles_defaults_and_passes_selection(self):
        class FakeStringVar:
            def __init__(self, _master, value):
                self.value = value

            def get(self):
                return self.value

        class FakeCombobox:
            def __init__(self, _parent, **options):
                self.options = options

            def grid(self, **options):
                self.grid_options = options

            def bind(self, _event, callback):
                self.callback = callback

        game = Pyramid.__new__(Pyramid)
        game.draw_count = 1
        game.control_bar = object()
        game.add_button = Mock()
        game.toggle_game = Mock()
        expected_titles = tuple(
            item["title"] for item in TKPyramid.GAME_VARIANTS.values()
        )

        with (
            patch.object(TKPyramid, "StringVar", FakeStringVar),
            patch.object(TKPyramid.ttk, "Combobox", FakeCombobox),
        ):
            game.add_buttons()

        selector = game.pyramid_game_selector
        self.assertEqual(selector.options["values"], expected_titles)
        self.assertEqual(selector.options["textvariable"].get(), "Pyramid")
        self.assertEqual(selector.options["state"], "readonly")
        self.assertEqual(selector.grid_options["row"], 0)
        self.assertEqual(selector.grid_options["column"], 5)

        selector.options["textvariable"].value = "King Tut"
        selector.callback(None)
        game.toggle_game.assert_called_once_with("King Tut")

    def test_waste_layout_uses_numeric_fan_and_show_last(self):
        for draw_count, expected_fan_x, expected_visible in ((1, 0, 2), (3, 22, 3)):
            with self.subTest(draw_count=draw_count):
                game = Pyramid.__new__(Pyramid)
                game.piles = []
                game.draw_count = draw_count

                game.layout()

                self.assertEqual(game.waste.fan, (expected_fan_x, 1))
                self.assertEqual(game.waste.show_last, expected_visible)
                self.assertIsInstance(game.waste.show_last, int)
                self.assertTrue(all(isinstance(value, int) for value in game.waste.fan))

    def test_deal_marks_only_bottom_row_unblocked(self):
        game = make_game()
        deck = CardDeck()
        deck.new_deck()

        game.deal(deck)

        self.assertEqual([len(pile) for pile in game.tableau], [1] * 28)
        self.assertTrue(all(pile[0].face_up for pile in game.tableau))
        self.assertEqual(
            [pile[0].unblocked for pile in game.tableau],
            [False] * 21 + [True] * 7,
        )

    def test_refresh_unblocked_flips_only_fully_uncovered_cards_face_up(self):
        game = make_game()
        parent = Card("Queen", "Spades", face_up=False)
        parent._unblocked = False
        game.tableau[20].append(parent)
        left_child = Card("5", "Hearts", face_up=True)
        right_child = Card("4", "Clubs", face_up=True)
        game.tableau[26].append(left_child)
        game.tableau[27].append(right_child)

        game._refresh_unblocked()
        self.assertFalse(parent.unblocked)
        self.assertFalse(parent.face_up)

        game.tableau[26].clear()
        game._refresh_unblocked()
        self.assertFalse(parent.unblocked)
        self.assertFalse(parent.face_up)

        game.tableau[27].clear()
        game._refresh_unblocked()
        self.assertTrue(parent.unblocked)
        self.assertTrue(parent.face_up)

    def test_kings_move_only_to_foundation_for_ten_points(self):
        game = make_game()
        waste_king = put_card(game.waste, "King")
        tableau_king = put_card(game.tableau[25], "King", unblocked=True)
        blocked_king = put_card(game.tableau[20], "King")
        put_card(game.tableau[26], "5", unblocked=True)
        put_card(game.tableau[27], "4", unblocked=True)

        self.assertFalse(game.can_drop([waste_king], game.waste, game.tableau[0]))
        self.assertFalse(game.move(game.tableau[20], 0, game.foundation))
        self.assertTrue(game.move(game.waste, 0, game.foundation))
        self.assertTrue(game.move(game.tableau[25], 0, game.foundation))

        self.assertEqual(game.score, 20)
        self.assertEqual(list(game.foundation), [waste_king, tableau_king])
        self.assertEqual(list(game.tableau[20]), [blocked_king])

    def test_each_waste_king_double_clicks_to_foundation_not_tableau(self):
        game = make_game()
        first = put_card(game.waste, "King")
        second = put_card(game.waste, "King")

        self.assertTrue(game.auto_move(game.waste, 1))
        self.assertEqual(list(game.foundation), [second])
        self.assertTrue(game.auto_move(game.waste, 0))
        self.assertEqual(list(game.foundation), [second, first])
        self.assertEqual(game.score, 20)
        self.assertTrue(all(not pile for pile in game.tableau))

    def test_waste_pair_removal_scores_twenty_and_updates_overlaps(self):
        game = make_game()
        parent = put_card(game.tableau[20], "Queen")
        lower_left = put_card(game.tableau[26], "5", unblocked=True)
        lower_right = put_card(game.tableau[27], "4", unblocked=True)
        next_waste = Card("9", "Hearts", face_up=True)
        first_waste = Card("8", "Hearts", face_up=True)
        game.waste.extend([next_waste, first_waste])

        self.assertTrue(game.move(game.waste, 1, game.tableau[26]))
        self.assertEqual(game.score, 20)
        self.assertEqual(list(game.foundation), [first_waste, lower_left])
        self.assertFalse(parent.unblocked)

        self.assertTrue(game.move(game.waste, 0, game.tableau[27]))
        self.assertEqual(game.score, 40)
        self.assertEqual(
            list(game.foundation),
            [first_waste, lower_left, next_waste, lower_right],
        )
        self.assertTrue(parent.unblocked)

    def test_tableau_pair_removal_and_undo_restore_unblocked_state(self):
        game = make_game()
        parent = Card("Queen", "Spades", face_up=False)
        parent._unblocked = False
        game.tableau[20].append(parent)
        left = put_card(game.tableau[26], "5", unblocked=True)
        right = put_card(game.tableau[27], "8", unblocked=True)

        self.assertTrue(game.move(game.tableau[26], 0, game.tableau[27]))
        self.assertEqual(game.score, 20)
        self.assertEqual(list(game.foundation), [left, right])
        self.assertTrue(parent.unblocked)
        self.assertTrue(parent.face_up)

        game.undo_move()
        self.assertEqual(game.score, 0)
        self.assertEqual(list(game.tableau[26]), [left])
        self.assertEqual(list(game.tableau[27]), [right])
        self.assertFalse(parent.unblocked)
        self.assertFalse(parent.face_up)

    def test_double_click_pairs_tableau_card_with_top_waste_card(self):
        game = make_game()
        waste_card = put_card(game.waste, "8")
        tableau_card = put_card(game.tableau[27], "5", unblocked=True)

        self.assertTrue(game.auto_move(game.tableau[27], 0))

        self.assertEqual(game.score, 20)
        self.assertEqual(list(game.foundation), [waste_card, tableau_card])
        self.assertFalse(game.waste)
        self.assertFalse(game.tableau[27])

    def test_blocked_tableau_card_cannot_be_removed_or_paired(self):
        game = make_game()
        blocked = put_card(game.tableau[0], "5")
        put_card(game.tableau[27], "8", unblocked=True)
        game.waste.append(Card("8", "Hearts", face_up=True))

        self.assertFalse(game.move(game.tableau[0], 0, game.foundation))
        self.assertFalse(game.auto_move(game.tableau[0], 0))
        self.assertEqual(game.score, 0)
        self.assertEqual(list(game.tableau[0]), [blocked])


if __name__ == "__main__":
    unittest.main()
