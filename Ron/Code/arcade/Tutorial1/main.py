import arcade

window = arcade.open_window(400, 400, "My Game")

window.clear()
arcade.draw_circle_filled(200, 200, 100, arcade.color.BLUE)
arcade.finish_render()

arcade.run()                