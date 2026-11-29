import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import TKBlackjack as blackjack


class BlackjackInsuranceTests(unittest.TestCase):
    def test_dealer_hole_card_is_revealed_after_flip(self):
        dealer = blackjack.DealerHand()
        dealer.add_card(blackjack.Card("Ace", "Spades"))
        dealer.add_card(blackjack.Card("King", "Hearts"))
        canvas = blackjack.BlackjackCanvas.__new__(blackjack.BlackjackCanvas)
        canvas.engine = SimpleNamespace(dealer_hand=dealer)
        canvas.dealer_pos = (500, 100)
        canvas._step_flip = Mock(
            side_effect=lambda _coord, _filename, _step, complete: complete()
        )

        with patch.object(blackjack, "play_sound_fx"):
            canvas.animate_dealer_hole_flip(Mock())

        self.assertFalse(dealer.hole_card_hidden)
        canvas._step_flip.assert_called_once()

    def test_insurance_offsets_dealer_blackjack_loss_as_round_push(self):
        engine = blackjack.BlackjackGameEngine(initial_bankroll=100_000)
        station = engine.stations[0]
        hand = station.primary_hand
        hand.bet = 100
        hand.chips = [500]
        hand.cards = [
            blackjack.Card("10", "Clubs"),
            blackjack.Card("7", "Diamonds"),
        ]
        station.insurance_bet = 50
        engine.bankroll -= 150
        engine.dealer_hand.cards = [
            blackjack.Card("Ace", "Spades"),
            blackjack.Card("King", "Hearts"),
        ]
        engine.dealer_hand.hole_card_hidden = True

        tool = blackjack.BlackjackCanvasTool.__new__(blackjack.BlackjackCanvasTool)
        tool.engine = engine
        tool.canvas = SimpleNamespace(
            animate_dealer_hole_flip=Mock(),
            render_all=Mock(),
        )
        tool.update_action_buttons = Mock()
        tool.set_status = Mock()

        with patch.object(blackjack, "play_sound_fx"):
            tool._evaluate_insurance_outcome()

        self.assertEqual(station.insurance_profit, 100)
        self.assertEqual(station.insurance_bet, 0)
        self.assertEqual(engine.bankroll, 100_000)

        with patch.object(blackjack, "play_sound_fx"):
            tool.settle_round()

        self.assertEqual(hand.payout_result, "PUSH (INSURANCE)")
        self.assertTrue(station.is_settled)
        self.assertEqual(engine.bankroll, 100_000)
        self.assertTrue(
            any("Round Pushed" in call.args[0] for call in tool.set_status.call_args_list)
        )
        tool.canvas.animate_dealer_hole_flip.assert_called_once()

    def test_player_blackjack_shows_insurance_push_result(self):
        engine = blackjack.BlackjackGameEngine(initial_bankroll=100_000)
        station = engine.stations[0]
        hand = station.primary_hand
        hand.bet = 100
        hand.chips = [500]
        hand.cards = [
            blackjack.Card("Ace", "Clubs"),
            blackjack.Card("King", "Diamonds"),
        ]
        station.insurance_profit = 100
        engine.dealer_hand.cards = [
            blackjack.Card("Ace", "Spades"),
            blackjack.Card("King", "Hearts"),
        ]
        engine.dealer_hand.hole_card_hidden = False

        tool = blackjack.BlackjackCanvasTool.__new__(blackjack.BlackjackCanvasTool)
        tool.engine = engine
        tool.canvas = SimpleNamespace(render_all=Mock())
        tool.update_action_buttons = Mock()
        tool.set_status = Mock()

        with patch.object(blackjack, "play_sound_fx"):
            tool.settle_round()

        self.assertEqual(hand.payout_result, "PUSH + INSURANCE WIN")
        self.assertIn("Round Won!", tool.set_status.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
