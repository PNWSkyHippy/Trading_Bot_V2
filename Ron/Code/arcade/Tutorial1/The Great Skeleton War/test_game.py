"""Graphics integration checks for the original game flows."""
import unittest
import arcade
import lab_12
import globalvars
import spell_data


class GameTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.window = lab_12.MyApplication(1440, 768)
        cls.window.set_visible(False)
        cls.window.setup()

    @classmethod
    def tearDownClass(cls):
        cls.window.close()

    def start(self):
        w = self.window
        w.restart()
        w.on_mouse_press(300, 500, arcade.MOUSE_BUTTON_LEFT, 0)
        self.assertFalse(w.main_menu_open)
        w.on_draw()
        w.on_mouse_press(850, 75, arcade.MOUSE_BUTTON_LEFT, 0)
        self.assertTrue(w.game_started)
        w.on_update(1 / 60)
        return w

    def test_menu_instructions_options(self):
        w = self.window
        w.restart()
        w.on_draw()
        w.on_mouse_press(300, 300, arcade.MOUSE_BUTTON_LEFT, 0)
        w.on_draw()
        self.assertGreater(w.instructions, 0)
        w.instructions = 0
        w.on_mouse_press(1400, 730, arcade.MOUSE_BUTTON_LEFT, 0)
        w.on_draw()
        self.assertTrue(w.options_opened)

    def test_gameplay_enemies_wave_and_pause(self):
        w = self.start()
        w.on_mouse_press(690, 640, arcade.MOUSE_BUTTON_LEFT, 0)
        for _ in range(60):
            w.on_update(1 / 60)
        self.assertGreaterEqual(w.wave, 1)
        globalvars.enemy_list.clear()
        for name in ('skeleton', 'armored_skeleton', 'hyperskeleton', 'raptor', 'lich', 'skeletonlord'):
            w.spawn_enemy(name)
        self.assertEqual(len(globalvars.enemy_list), 6)
        w.on_mouse_press(690, 640, arcade.MOUSE_BUTTON_LEFT, 0)
        for frame in range(300):
            w.on_update(1 / 60)
            if frame % 30 == 0:
                w.on_draw()
        self.assertGreaterEqual(w.wave, 1)
        w.on_key_press(arcade.key.P, 0)
        self.assertTrue(w.paused)
        old_time = w.curtime
        w.on_update(0.2)
        self.assertEqual(w.curtime, old_time)
        w.on_key_release(arcade.key.P, 0)
        w.on_key_press(arcade.key.P, 0)
        w.on_key_press(arcade.key.W, 0)
        w.on_update(1 / 60)
        w.on_key_release(arcade.key.W, 0)

    def test_skills_spells_and_damage_text(self):
        w = self.start()
        w.player.give_exp(25)
        self.assertGreater(w.player.skillpoints, 0)
        w.on_mouse_press(50, 718, arcade.MOUSE_BUTTON_LEFT, 0)
        self.assertTrue(globalvars.skills_opened)
        w.on_draw()
        globalvars.skills_opened = False
        w.spawn_enemy('skeleton')
        enemy = globalvars.enemy_list[0]
        enemy.spawn_floater(10, False)
        w.on_draw()
        for entry in spell_data.spells:
            if entry[0] != 'passive':
                w.player.mana_cap = w.player.mana = 150
                w.player.cast_spell(entry[1])
        for _ in range(120):
            w.on_update(1 / 60)
        w.on_draw()

    def test_towers_ages_and_restart(self):
        w = self.start()
        w.current_mouse_x = 500
        w.current_mouse_y = 400
        for age in ('stone', 'medieval', 'industrial'):
            w.age = age
            w.setup_towerdata(age)
            for number in range(7):
                w.create_tower(number)
            w.on_draw()
        self.assertEqual(len(w.tower_list), 21)
        w.countdown = w.countdown_bound
        w.wave = 1
        for _ in range(120):
            w.on_update(1 / 60)
        w.on_draw()
        w.restart()
        self.assertTrue(w.main_menu_open)
        self.assertEqual(len(globalvars.enemy_list), 0)
        w.on_draw()


if __name__ == '__main__':
    unittest.main()
