import unittest

import TKBlackjack as blackjack


class BlackjackRebetTests(unittest.TestCase):
    def test_rebet_does_not_refund_already_credited_winning_chips(self):
        game = blackjack.BlackjackGameEngine(initial_bankroll=200_000)
        game.last_round_bets = {0: [5_000]}

        settled_station = game.stations[0]
        settled_station.primary_hand.bet = 10_000
        settled_station.primary_hand.chips = [5_000, 5_000]
        settled_station.is_settled = True

        self.assertTrue(game.rebet_previous())

        self.assertEqual(game.bankroll, 195_000)
        self.assertEqual(game.stations[0].bet, 5_000)
        self.assertEqual(game.stations[0].primary_hand.chips, [5_000])
        self.assertFalse(game.stations[0].is_settled)


if __name__ == "__main__":
    unittest.main()
