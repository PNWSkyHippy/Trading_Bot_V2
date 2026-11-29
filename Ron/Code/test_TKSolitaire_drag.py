import unittest
from collections import deque
from types import SimpleNamespace
from unittest.mock import Mock, patch

import TKSolitaire as solitaire


def card(rank, suit, face_up=True):
    return [[f"{rank} of {suit}"], face_up]


class ResetDeck:
    def __init__(self):
        self.cards = []

    def create_deck(self):
        return [f"Card-{index}" for index in range(52)]

    def reset_deck(self):
        pass

    def deal(self, count):
        return [self.cards.pop() for _ in range(count)]


class SolitaireDragTests(unittest.TestCase):
    def setUp(self):
        self.view = solitaire.Solitaire.__new__(solitaire.Solitaire)
        self.view.stack_list = [deque() for _ in range(7)]
        self.view.aces_stack_list = [deque() for _ in range(4)]
        self.view.play_stack = deque()
        self.view.total_score = 0
        self.view.undo_history = deque()
        self.view.canvas = SimpleNamespace(render_all=lambda: None)

        self.canvas = solitaire.SolitaireCanvas.__new__(solitaire.SolitaireCanvas)
        self.canvas.tool_view = self.view
        self.canvas.stacklist_coords = [
            (110, 200), (220, 200), (330, 200), (440, 200),
            (550, 200), (660, 200), (770, 200),
        ]
        self.canvas.aces_stack_coords = [
            (110, 50), (220, 50), (330, 50), (440, 50),
        ]
        self.canvas.play_stack_pos = (600, 50)
        self.canvas.card_deck_pos = (800, 50)
        self.canvas.drag_data = None
        self.canvas.anim_in_progress = False
        self.canvas.render_all = lambda: None
        self.canvas.fireworks_active = False
        self.canvas.fireworks_finished = False
        self.canvas.fireworks_after_id = None
        self.canvas.fireworks_started_at = 0.0
        self.canvas.fireworks_last_frame = 0.0
        self.canvas.fireworks_next_launch = 0.0
        self.canvas.fireworks_rockets = []
        self.canvas.fireworks_particles = []
        self.canvas.fireworks_booms = []

    def test_drag_moves_face_up_sequence_and_undo_restores_exposed_card(self):
        face_down = card("3", "Spades", face_up=False)
        seven = card("7", "Clubs")
        six = card("6", "Diamonds")
        eight = card("8", "Hearts")
        self.view.stack_list[0].extend((face_down, seven, six))
        self.view.stack_list[1].append(eight)

        with patch.object(solitaire, "play_sound_fx"):
            self.canvas._on_mouse_down(SimpleNamespace(x=110, y=184))
            self.assertEqual(self.canvas.drag_data["cards"], (seven, six))
            self.canvas._on_mouse_drag(SimpleNamespace(x=220, y=200))
            self.canvas._on_mouse_up(SimpleNamespace(x=220, y=200))

        self.assertEqual(list(self.view.stack_list[0]), [face_down])
        self.assertTrue(face_down[1])
        self.assertEqual(list(self.view.stack_list[1]), [eight, seven, six])
        self.assertEqual(len(self.view.undo_history), 1)

        self.view.undo_move()
        self.assertEqual(list(self.view.stack_list[0]), [face_down, seven, six])
        self.assertFalse(face_down[1])
        self.assertEqual(list(self.view.stack_list[1]), [eight])
        self.assertEqual(len(self.view.undo_history), 0)

    def test_illegal_drop_does_not_change_piles_or_record_undo(self):
        seven = card("7", "Clubs")
        eight = card("8", "Spades")
        self.view.stack_list[0].append(seven)
        self.view.stack_list[1].append(eight)

        with patch.object(solitaire, "play_sound_fx"):
            self.canvas._on_mouse_down(SimpleNamespace(x=110, y=200))
            self.canvas._on_mouse_up(SimpleNamespace(x=220, y=200))

        self.assertEqual(list(self.view.stack_list[0]), [seven])
        self.assertEqual(list(self.view.stack_list[1]), [eight])
        self.assertEqual(len(self.view.undo_history), 0)

    def test_waste_drag_moves_only_top_card(self):
        lower = card("5", "Clubs")
        top = card("7", "Clubs")
        target = card("8", "Hearts")
        self.view.play_stack.extend((lower, top))
        self.view.stack_list[0].append(target)

        with patch.object(solitaire, "play_sound_fx"):
            self.canvas._on_mouse_down(SimpleNamespace(x=622, y=50))
            self.assertEqual(self.canvas.drag_data["cards"], (top,))
            self.canvas._on_mouse_up(SimpleNamespace(x=110, y=200))

        self.assertEqual(list(self.view.play_stack), [lower])
        self.assertEqual(list(self.view.stack_list[0]), [target, top])
        self.assertEqual(len(self.view.undo_history), 1)

    def test_double_click_returns_top_foundation_card_to_tableau(self):
        foundation_card = card("7", "Hearts")
        tableau_card = card("8", "Clubs")
        self.view.aces_stack_list[0].append(foundation_card)
        self.view.stack_list[0].append(tableau_card)

        with patch.object(solitaire, "play_sound_fx"):
            self.canvas._on_mouse_double_click(SimpleNamespace(x=110, y=50))

        self.assertEqual(len(self.view.aces_stack_list[0]), 0)
        self.assertEqual(
            list(self.view.stack_list[0]), [tableau_card, foundation_card]
        )
        self.assertEqual(len(self.view.undo_history), 1)

        self.view.undo_move()
        self.assertEqual(list(self.view.aces_stack_list[0]), [foundation_card])
        self.assertEqual(list(self.view.stack_list[0]), [tableau_card])

    def test_drag_returns_top_foundation_card_to_tableau(self):
        foundation_card = card("7", "Hearts")
        tableau_card = card("8", "Clubs")
        self.view.aces_stack_list[0].append(foundation_card)
        self.view.stack_list[0].append(tableau_card)

        with patch.object(solitaire, "play_sound_fx"):
            self.canvas._on_mouse_down(SimpleNamespace(x=110, y=50))
            self.canvas._on_mouse_up(SimpleNamespace(x=110, y=200))

        self.assertEqual(len(self.view.aces_stack_list[0]), 0)
        self.assertEqual(
            list(self.view.stack_list[0]), [tableau_card, foundation_card]
        )
        self.assertEqual(len(self.view.undo_history), 1)

    def test_tableau_sequence_cannot_be_moved_to_foundation(self):
        ace = card("Ace", "Hearts")
        two = card("2", "Hearts")
        self.view.stack_list[0].extend((ace, two))

        moved = self.canvas._move_cards_to(
            "tableau", 0, 0, "foundation", 0
        )

        self.assertFalse(moved)
        self.assertEqual(list(self.view.stack_list[0]), [ace, two])
        self.assertEqual(len(self.view.undo_history), 0)

    def test_fireworks_stop_after_thirty_seconds(self):
        self.canvas.fireworks_active = True
        self.canvas.fireworks_started_at = 10.0
        self.canvas.delete = Mock()
        self.canvas.render_all = Mock()
        self.canvas.after = Mock(return_value="scheduled")

        with patch.object(solitaire.time, "monotonic", return_value=40.1):
            self.canvas._animate_fireworks()

        self.assertFalse(self.canvas.fireworks_active)
        self.assertTrue(self.canvas.fireworks_finished)
        self.canvas.render_all.assert_called_once_with()
        self.canvas.after.assert_not_called()
        self.canvas.delete.assert_called_once_with("fireworks")

    def test_sphere_fireworks_are_larger_longer_and_screen_bounded(self):
        with (
            patch.object(solitaire, "play_sound_fx"),
            patch.object(solitaire.random, "uniform", side_effect=lambda low, high: low),
            patch.object(solitaire.random, "randint", side_effect=lambda low, high: low),
            patch.object(solitaire.random, "random", return_value=1.0),
        ):
            self.canvas._create_firework_burst({
                "kind": "sphere",
                "x": 0,
                "y": 0,
            })

        self.assertEqual(len(self.canvas.fireworks_particles), 30)
        self.assertTrue(all(particle["x"] == 79 for particle in self.canvas.fireworks_particles))
        self.assertTrue(all(particle["y"] == 79 for particle in self.canvas.fireworks_particles))
        self.assertTrue(all(particle["life"] == 1.3 for particle in self.canvas.fireworks_particles))

    def test_boom_fireworks_are_larger_longer_and_screen_bounded(self):
        with (
            patch.object(solitaire, "play_sound_fx"),
            patch.object(solitaire.random, "uniform", side_effect=lambda low, high: high),
        ):
            self.canvas._create_firework_burst({
                "kind": "boom",
                "x": solitaire.CANVAS_WIDTH,
                "y": solitaire.CANVAS_HEIGHT,
            })

        boom = self.canvas.fireworks_booms[0]
        self.assertEqual(boom["radius"], 290)
        self.assertEqual(boom["life"], 1.3)
        self.assertEqual(boom["x"], solitaire.CANVAS_WIDTH - 293)
        self.assertEqual(boom["y"], solitaire.CANVAS_HEIGHT - 293)

    def test_end_game_cancels_fireworks(self):
        self.view.canvas = SimpleNamespace(stop_fireworks=Mock())
        self.view.app = SimpleNamespace(return_to_game_menu=Mock())

        self.view.end_game()

        self.view.canvas.stop_fireworks.assert_called_once_with()
        self.view.app.return_to_game_menu.assert_called_once_with()

    def test_reset_game_cancels_fireworks(self):
        self.view.FaceUp = True
        self.view.FaceDown = False
        deck = ResetDeck()
        self.view.cards = deck
        self.view.stack_list[0].append(card("3", "Clubs"))
        self.view.play_stack.append(card("4", "Hearts"))
        self.view.aces_stack_list[0].append(card("Ace", "Spades"))
        self.view.total_score = 120
        self.view.undo_history.append({"old": "move"})
        self.view.canvas = SimpleNamespace(
            stop_fireworks=Mock(),
            animate_shuffle_and_cut=Mock(),
            render_all=Mock(),
        )

        self.view.reset_game()

        self.view.canvas.stop_fireworks.assert_called_once_with()
        self.view.canvas.render_all.assert_called_once_with()
        self.assertTrue(all(not pile for pile in self.view.aces_stack_list))
        self.assertEqual([len(pile) for pile in self.view.stack_list], list(range(1, 8)))
        self.assertEqual(len(self.view.play_stack), 3)
        self.assertEqual(self.view.total_score, 0)
        self.assertEqual(len(self.view.undo_history), 0)

        visible_cards = [
            entry[0][0]
            for pile in (*self.view.stack_list, self.view.play_stack)
            for entry in pile
        ]
        all_cards = visible_cards + deck.cards
        self.assertEqual(len(all_cards), 52)
        self.assertEqual(len(set(all_cards)), 52)


if __name__ == "__main__":
    unittest.main()
