"""
Platformer Game

python -m arcade.examples.platform_tutorial.14_multiple_levels
"""
import math
from pathlib import Path

import arcade

import combat

# Constants
WINDOW_WIDTH = 1280
WINDOW_HEIGHT = 720
WINDOW_TITLE = "Platformer"

# Constants used to scale our sprites from their original size
TILE_SCALING = 0.5
COIN_SCALING = 0.5

# Movement speed of player, in pixels per frame
PLAYER_MOVEMENT_SPEED = 5
GRAVITY = 1
PLAYER_JUMP_SPEED = 20
LADDER_CLIMB_SPEED = PLAYER_MOVEMENT_SPEED
LADDER_JUMP_HORIZONTAL_SPEED = PLAYER_MOVEMENT_SPEED * 2

LOCAL_MAP = Path(__file__).resolve().parent / "pymunk_test_map"

LOCK_OPENED = 4

# --- Combat settings (weapons, projectiles and enemies live in combat.py)
PLAYER_MAX_HEALTH = 100
HEALTH_REGEN_PER_SECOND = 1   # 1 HP per second: 99 seconds to go from 1 back to 100
ENEMY_KILL_SCORE = 100        # points for destroying an enemy

# --- Swinging rope settings (all speeds are per frame, like the rest of this file)
ROPE_GRAB_DISTANCE = 40       # how close (pixels) the player must be to the rope to grab it
ROPE_REGRAB_FRAMES = 20       # frames after letting go before the rope can be grabbed again
ROPE_DAMPING = 0.998          # 1.0 = swings forever, smaller = loses energy faster
ROPE_PUMP = 0.3               # how hard LEFT/RIGHT pushes the swing
ROPE_CLIMB_SPEED = 3          # pixels per frame when pressing UP/DOWN on the rope
ROPE_MIN_HOLD = 30            # can't climb closer to the pivot than this (pixels)
ROPE_JUMP_BOOST = 12          # extra upward speed when you jump off with SPACE
ROPE_JUMP_SPEED_MULT = 1.5    # SPACE jump multiplies the rope's own speed by this
ROPE_JUMP_PUSH = 3            # extra sideways kick in the direction you're swinging
ROPE_MAX_RELEASE_SPEED = 24   # cap on the speed you fly off with


class Rope:
    """
    A rope that swings like a pendulum.

    In Tiled, add an Object Layer named "Ropes" and place a POINT object where the
    rope is tied (the pivot). Custom properties on that point (all optional):
        length          rope length in Tiled pixels      (default 300)
        start_angle     starting angle in degrees; 0 = hanging straight down,
                        positive = swung to the right     (default 0)
        swing_strength  multiplier for the LEFT/RIGHT push (default 1)

    The physics is a simple pendulum:
        angle  = how far the rope is from straight down (radians)
        speed  = how fast the angle is changing (radians per frame)
    Each frame gravity pulls the angle back toward 0 (hanging down), and the
    speed is slightly reduced (damping) so it eventually settles.
    """

    def __init__(self, pivot_x, pivot_y, length, start_angle=0.0, swing_strength=1.0):
        self.pivot_x = pivot_x
        self.pivot_y = pivot_y
        self.length = length
        self.angle = math.radians(start_angle)
        self.speed = 0.0
        self.swing_strength = swing_strength
        self.cooldown = 0       # frames until the rope can be grabbed again
        # After letting go, the player must first move out of grab range. Without this,
        # a rope that swings along with you grabs you again the moment the cooldown ends.
        self.must_leave = False
        self.hold_distance = 0  # how far down the rope the player is holding (pixels)

    def point_at(self, distance):
        """World position of the point `distance` pixels down the rope from the pivot."""
        return (
            self.pivot_x + distance * math.sin(self.angle),
            self.pivot_y - distance * math.cos(self.angle),
        )

    def update(self):
        """Advance the pendulum one frame."""
        if self.cooldown > 0:
            self.cooldown -= 1

        # Pendulum equation: gravity accelerates the angle back toward 0.
        # A longer rope has a smaller acceleration, so it swings slower.
        acceleration = -(GRAVITY / self.length) * math.sin(self.angle)
        self.speed += acceleration
        self.speed *= ROPE_DAMPING
        self.angle += self.speed

    def pump(self, direction):
        """Push the swing. direction is -1 (left), +1 (right). Only used while held."""
        # Dividing by the hold distance means a short grip swings more easily,
        # just like pushing near the pivot of a real swing.
        self.speed += direction * ROPE_PUMP * self.swing_strength / max(self.hold_distance, 1)

    def velocity_at(self, distance):
        """
        The speed (vx, vy) a point `distance` pixels down the rope is moving at.
        This is what you carry off with you when you let go.
        """
        tangential = self.speed * distance      # speed along the circle's edge
        return tangential * math.cos(self.angle), tangential * math.sin(self.angle)

    def distance_to_player(self, x, y):
        """
        Returns (gap, hold_distance): how far (x, y) is from the rope line, and how far
        down the rope the closest point is.
        """
        end_x, end_y = self.point_at(self.length)
        seg_x, seg_y = end_x - self.pivot_x, end_y - self.pivot_y
        # Project the player onto the rope line, clamped to the ends of the rope.
        t = ((x - self.pivot_x) * seg_x + (y - self.pivot_y) * seg_y) / (self.length ** 2)
        t = max(0.0, min(1.0, t))
        near_x, near_y = self.pivot_x + seg_x * t, self.pivot_y + seg_y * t
        return math.hypot(x - near_x, y - near_y), t * self.length

    def draw(self):
        end_x, end_y = self.point_at(self.length)
        arcade.draw_line(self.pivot_x, self.pivot_y, end_x, end_y, arcade.color.SADDLE_BROWN, 4)
        arcade.draw_circle_filled(self.pivot_x, self.pivot_y, 5, arcade.color.DARK_BROWN)


class SwingingRope(Rope):
    """
    A rope that swings back and forth on its own, forever, like a gauntlet trap.

    Unlike Rope, gravity and damping don't affect it and the player can't change
    its swing. Place POINT objects on an Object Layer named "swinging_ropes".
    Custom properties (all optional):
        length          rope length in Tiled pixels            (default 300)
        max_angle       how far it swings each way, in degrees (default 45)
        start_angle     where it is when the level starts, in degrees; anything
                        between -max_angle and +max_angle       (default 0)
        swing_speed     full back-and-forth swings per second   (default 0.5)
                        use a negative number to start swinging left first

    Because every rope gets its own start_angle, max_angle and swing_speed,
    they don't have to move together: give each a different start_angle and
    speed to make them out of step.

    The motion is simple harmonic: angle = max_angle * sin(phase), and the
    phase advances by a fixed amount every frame.
    """

    def __init__(self, pivot_x, pivot_y, length, max_angle=45.0, start_angle=0.0,
                 swing_speed=0.5):
        super().__init__(pivot_x, pivot_y, length, start_angle=0.0)
        self.max_angle = math.radians(abs(max_angle))
        # Phase advance per frame (assumes arcade's default 60 updates per second).
        self.phase_step = 2 * math.pi * swing_speed / 60
        # Work out the phase that gives the requested start angle:
        # angle = max_angle * sin(phase)  ->  phase = asin(angle / max_angle)
        if self.max_angle > 0:
            ratio = max(-1.0, min(1.0, math.radians(start_angle) / self.max_angle))
            self.phase = math.asin(ratio)
        else:
            self.phase = 0.0
        self._apply_phase()

    def _apply_phase(self):
        self.angle = self.max_angle * math.sin(self.phase)
        # Angular speed (radians per frame) = slope of the curve. The player needs
        # this to know how fast they're moving when they let go.
        self.speed = self.max_angle * math.cos(self.phase) * self.phase_step

    def update(self):
        if self.cooldown > 0:
            self.cooldown -= 1
        self.phase += self.phase_step
        self._apply_phase()

    def pump(self, direction):
        """The player can't push a swinging rope."""
        pass


class GameView(arcade.Window):
    """
    Main application class.
    """

    def __init__(self):

        # Call the parent class and set up the window
        super().__init__(WINDOW_WIDTH, WINDOW_HEIGHT, WINDOW_TITLE)

        # Variable to hold our texture for our player
        self.player_texture = None

        # Separate variable that holds the player sprite
        self.player_sprite = None

        # Variable to hold our Tiled Map
        self.tile_map = None

        # Replacing all of our SpriteLists with a Scene variable
        self.scene = None

        # A variable to store our camera object
        self.world_camera = None

        # A variable to store our gui camera object
        self.gui_camera = None

        # This variable will store our score as an integer.
        self.score = 0

        # This variable will store the text for score that we will draw to the screen.
        self.score_text = None

        self.keys_text = None
        self.moving_sprites_list = None

        # Level number to load
        self.level = 1

        self.keys_found = 0
        self.exit_x = None
        self.up_pressed = False
        self.down_pressed = False
        self.is_climbing = False
        self.is_ladder_jumping = False
        self.auto_ladder_jump_x = False
        self.facing_direction = 1

        # Swinging ropes (see the Rope class)
        self.ropes = []
        self.held_rope = None        # the Rope the player is holding, or None
        self.rope_flying = False     # True after letting go, until we land
        self.rope_air_frames = 0
        self.left_pressed = False
        self.right_pressed = False

        # Combat (see combat.py). Health and weapons are created in setup().
        self.health = PLAYER_MAX_HEALTH
        self.weapons = None          # combat.PlayerWeapons
        self.projectiles = None      # SpriteList of flying shots (player's and enemies')
        self.enemies = None          # SpriteList of combat.Enemy
        self.breakables = None       # SpriteList of shootable crates etc.
        self.pickups = None          # SpriteList of health packs, weapon stars, level-up gems
        self.mouse_down = False      # left mouse button held = fire at the cursor
        self.fire_key_down = False   # F key held = fire the way the player faces
        self.mouse_x = 0
        self.mouse_y = 0

        # Should we reset the score?
        self.reset_score = True

        # Load sounds
        self.collect_coin_sound = arcade.load_sound(":resources:sounds/coin1.wav")
        self.jump_sound = arcade.load_sound(":resources:sounds/jump1.wav")
        self.gameover_sound = arcade.load_sound(":resources:sounds/gameover1.wav")
        self.shoot_sound = arcade.load_sound(":resources:sounds/laser1.wav")
        self.hit_sound = arcade.load_sound(":resources:sounds/hit1.wav")
        self.explode_sound = arcade.load_sound(":resources:sounds/explosion1.wav")

    def setup(self):
        """Set up the game here. Call this function to restart the game."""
        self.keys_found = 0
        self.up_pressed = False
        self.down_pressed = False
        self.is_climbing = False
        self.is_ladder_jumping = False
        self.auto_ladder_jump_x = False
        self.held_rope = None
        self.rope_flying = False
        self.rope_air_frames = 0

        layer_options = {
            "Platforms": {
                "use_spatial_hash": True
            }
        }

        # Load our TileMap
#        if LOCAL_MAP.exists():
        map_name = f"{LOCAL_MAP}{self.level}.json"
        print(f"Loading map: {map_name}")
#        else:
 #           map_name = ":resources:/tiled_maps/pymunk_test_map.json"

        self.tile_map = arcade.load_tilemap(
#            f":resources:tiled_maps/map2_level_{self.level}.json",
            map_name,
            scaling=TILE_SCALING,
            layer_options=layer_options,
        )

        # Create our Scene Based on the TileMap
        self.scene = arcade.Scene.from_tilemap(self.tile_map)
        self.moving_sprites_list = self.scene["Moving Platforms"]
        self.create_ropes()

        self.player_texture = arcade.load_texture(
            ":resources:images/animated_characters/female_adventurer/femaleAdventurer_idle.png"
        )

        # Add Player Spritelist before "Foreground" layer. This will make the foreground
        # be drawn after the player, making it appear to be in front of the Player.
        # Setting before using scene.add_sprite allows us to define where the SpriteList
        # will be in the draw order. If we just use add_sprite, it will be appended to the
        # end of the order.
#        self.scene.add_sprite_list_after("Player", "Foreground")

        self.player_sprite = arcade.Sprite(self.player_texture)
        self.player_sprite.center_x = 128
        self.player_sprite.center_y = 128
        self.scene.add_sprite("Player", self.player_sprite)
        self.setup_combat()

        # Create a Platformer Physics Engine, this will handle moving our
        # player as well as collisions between the player sprite and
        # whatever SpriteList we specify for the walls.
        # It is important to supply static to the walls parameter. There is a
        # platforms parameter that is intended for moving platforms.
        # If a platform is supposed to move, and is added to the walls list,
        # it will not be moved.
        self.physics_engine = arcade.PhysicsEnginePlatformer(
            self.player_sprite,
            platforms=self.moving_sprites_list,
            walls=[self.scene["Platforms"], self.scene["ExitWalls"], self.breakables],
            gravity_constant=GRAVITY,
            ladders=self.scene["Ladders"],
        )

        # Initialize our camera, setting a viewport the size of our window.
        self.world_camera = arcade.Camera2D()

        # Initialize our gui camera, initial settings are the same as our world camera.
        self.gui_camera = arcade.Camera2D()

        # Reset the score if we should (a new game, or after dying). Going on to the next
        # level keeps score, health and weapons.
        if self.reset_score:
            self.score = 0
        if self.reset_score or self.weapons is None:
            self.health = PLAYER_MAX_HEALTH
            self.weapons = combat.PlayerWeapons()   # starts with just the bullet
        self.reset_score = True

        # Initialize our arcade.Text object for score
        self.score_text = arcade.Text(f"Score: {self.score}", x=0, y=5)

        self.keys_text = arcade.Text(f"Keys: {self.keys_found}", x=0, y=30)
        self.health_text = arcade.Text("", x=18, y=WINDOW_HEIGHT - 27, font_size=12, bold=True)
        self.weapon_text = arcade.Text("", x=10, y=WINDOW_HEIGHT - 55, font_size=12)

        self.background_color = arcade.csscolor.CORNFLOWER_BLUE



    def create_ropes(self):
        """
        Build ropes from two optional object layers in the Tiled map:
          "Ropes"          -> Rope: hangs still until the player pumps it
          "swinging_ropes" -> SwingingRope: swings on its own forever
        """
        self.ropes = []
        # object_lists maps layer name -> list of TiledObject (point objects, rectangles...)
        # Each has .shape (for a point: an (x, y) already converted to game coordinates)
        # and .properties (the custom properties from Tiled).
        for obj in self.tile_map.object_lists.get("Ropes", []):
            x, y = obj.shape
            props = obj.properties or {}
            # Lengths in Tiled are in map pixels, so scale them like everything else.
            length = float(props.get("length", 300)) * TILE_SCALING
            self.ropes.append(
                Rope(
                    pivot_x=x,
                    pivot_y=y,
                    length=length,
                    start_angle=float(props.get("start_angle", 0)),
                    swing_strength=float(props.get("swing_strength", 1)),
                )
            )

        for obj in self.tile_map.object_lists.get("swinging_ropes", []):
            x, y = obj.shape
            props = obj.properties or {}
            self.ropes.append(
                SwingingRope(
                    pivot_x=x,
                    pivot_y=y,
                    length=float(props.get("length", 300)) * TILE_SCALING,
                    max_angle=float(props.get("max_angle", 45)),
                    start_angle=float(props.get("start_angle", 0)),
                    swing_speed=float(props.get("swing_speed", 0.5)),
                )
            )

    def update_ropes(self):
        """
        Swing every rope, then either keep the player attached to the held rope.
        Returns True while the player is holding a rope (the caller then skips
        the normal physics engine update).
        """
        for rope in self.ropes:
            rope.update()

        rope = self.held_rope
        if rope is not None:
            # Keys: LEFT/RIGHT pump the swing, UP/DOWN climb along the rope.
            if self.right_pressed and not self.left_pressed:
                rope.pump(1)
            elif self.left_pressed and not self.right_pressed:
                rope.pump(-1)
            if self.up_pressed and not self.down_pressed:
                rope.hold_distance = max(ROPE_MIN_HOLD, rope.hold_distance - ROPE_CLIMB_SPEED)
            elif self.down_pressed and not self.up_pressed:
                if rope.hold_distance >= rope.length:
                    # Already at the very end of the rope: pressing DOWN again lets go.
                    # A drop falls straight down; it does not keep the rope's speed.
                    self.release_rope(jump=False, keep_speed=False)
                    return False
                rope.hold_distance = min(rope.length, rope.hold_distance + ROPE_CLIMB_SPEED)

            # While holding on, the rope moves the player (no gravity, no walls).
            self.player_sprite.position = rope.point_at(rope.hold_distance)
            self.player_sprite.change_x = 0
            self.player_sprite.change_y = 0
            return True

        # Not holding a rope: after letting go, wait for a landing, then give control back.
        if self.rope_flying:
            self.rope_air_frames += 1
            if self.rope_air_frames > 5 and self.physics_engine.can_jump():
                self.rope_flying = False
                # We keep the speed we flew off with until we land; now go back to
                # whatever the left/right keys say.
                self.player_sprite.change_x = PLAYER_MOVEMENT_SPEED * (
                    int(self.right_pressed) - int(self.left_pressed)
                )
        return False

    def try_grab_rope(self):
        """Grab a rope if the player is touching one (in the air, or holding UP)."""
        in_air = not self.physics_engine.can_jump()
        if not (in_air or self.up_pressed):
            return
        px, py = self.player_sprite.position
        for rope in self.ropes:
            gap, hold_distance = rope.distance_to_player(px, py)
            if rope.must_leave:
                if gap > ROPE_GRAB_DISTANCE:
                    rope.must_leave = False  # we're clear of it; it can be grabbed again
                continue
            if rope.cooldown > 0:
                continue
            if gap <= ROPE_GRAB_DISTANCE and hold_distance >= ROPE_MIN_HOLD / 2:
                self.held_rope = rope
                rope.hold_distance = max(hold_distance, ROPE_MIN_HOLD)
                self.rope_flying = False
                # Carry some of our running/falling momentum into the swing:
                # convert the player's sideways speed into rope angular speed.
                rope.speed += (self.player_sprite.change_x * 0.5) / rope.hold_distance
                arcade.play_sound(self.collect_coin_sound)
                return

    def release_rope(self, jump, keep_speed=True):
        """
        Let go of the rope. By default we keep the speed of the point we were holding
        (a jump). With keep_speed=False we just drop straight down.
        """
        rope = self.held_rope
        vx, vy = rope.velocity_at(rope.hold_distance)
        if jump:
            # A jump is more than just letting go: boost the rope's speed, add an upward
            # kick (this is what makes the arc), and a little sideways push the way
            # we're already swinging (or the way we're facing if the rope is momentarily still).
            vx *= ROPE_JUMP_SPEED_MULT
            vy *= ROPE_JUMP_SPEED_MULT
            vy += ROPE_JUMP_BOOST
            direction = 1 if vx > 0.5 else -1 if vx < -0.5 else self.facing_direction
            vx += direction * ROPE_JUMP_PUSH
            arcade.play_sound(self.jump_sound)
        speed = math.hypot(vx, vy)
        if speed > ROPE_MAX_RELEASE_SPEED:  # don't let a wild swing launch us into orbit
            vx, vy = vx * ROPE_MAX_RELEASE_SPEED / speed, vy * ROPE_MAX_RELEASE_SPEED / speed
        if not keep_speed:
            vx, vy = 0, 0
        self.player_sprite.change_x = vx
        self.player_sprite.change_y = vy
        rope.cooldown = ROPE_REGRAB_FRAMES
        rope.must_leave = True
        self.held_rope = None
        self.rope_flying = True
        self.rope_air_frames = 0

    # ------------------------------------------------------------------ combat
    def get_layer(self, name):
        """The Scene layer called `name`; an empty one is created if the map has none."""
        try:
            return self.scene[name]
        except KeyError:
            self.scene.add_sprite_list(name)
            return self.scene[name]

    def setup_combat(self):
        """
        Find (or create) the combat layers and turn the Tiled tiles in them into game objects.
        Optional layers in the Tiled map (use any you like, all can be left out):
            "Enemies"     tile objects -> combat.Enemy (properties come from Tiled)
            "Breakables"  tile objects -> shootable, solid; "health" and "drops" properties
            "Pickups"     tile objects with a "health", "weapon" or "level_up" property
        """
        self.projectiles = self.get_layer("Projectiles")
        self.pickups = self.get_layer("Pickups")
        self.breakables = self.get_layer("Breakables")
        self.enemies = self.get_layer("Enemies")
        for crate in self.breakables:
            combat.init_breakable(crate)
        for tile in list(self.enemies):
            if isinstance(tile, combat.Enemy):
                continue
            enemy = combat.Enemy(
                tile.properties or {}, tile.center_x, tile.center_y, tile.texture, TILE_SCALING
            )
            enemy.bottom = tile.bottom   # keep the feet where it was placed in Tiled
            tile.remove_from_sprite_lists()
            self.enemies.append(enemy)

    def kill_player(self):
        arcade.play_sound(self.gameover_sound)
        self.setup()

    def fire_player_shot(self, aim_degrees):
        shot = self.weapons.make_shot(
            self.player_sprite.center_x, self.player_sprite.center_y, aim_degrees
        )
        self.projectiles.append(shot)
        arcade.play_sound(self.shoot_sound, volume=0.4)

    def update_combat(self):
        """Health regeneration, firing, enemies, projectiles and pick-ups. Once per frame."""
        px, py = self.player_sprite.center_x, self.player_sprite.center_y

        # 1 HP per second by default
        self.health = min(PLAYER_MAX_HEALTH, self.health + HEALTH_REGEN_PER_SECOND / 60)

        # --- the player fires (left mouse = toward the cursor, F = the way we face)
        self.weapons.tick()
        if (self.mouse_down or self.fire_key_down) and self.weapons.ready():
            if self.mouse_down:
                target = self.world_camera.unproject((self.mouse_x, self.mouse_y))
                aim = math.degrees(math.atan2(target[1] - py, target[0] - px))
                self.facing_direction = 1 if math.cos(math.radians(aim)) >= 0 else -1
            else:
                aim = 0 if self.facing_direction > 0 else 180
            self.fire_player_shot(aim)

        # --- enemies move, animate and shoot
        for enemy in list(self.enemies):
            for shot in enemy.update_enemy(px, py):
                self.projectiles.append(shot)
            if enemy.remove_me:
                enemy.remove_from_sprite_lists()

        # Touching a living enemy is instant death, just like Don't Touch tiles.
        touching = arcade.check_for_collision_with_list(self.player_sprite, self.enemies)
        if any(not enemy.dead for enemy in touching):
            self.kill_player()
            return

        # --- projectiles
        solid = [self.scene["Platforms"], self.scene["ExitWalls"], self.moving_sprites_list]
        for shot in list(self.projectiles):
            if not shot.step():
                shot.remove_from_sprite_lists()
                continue

            if arcade.check_for_collision_with_lists(shot, solid):
                shot.remove_from_sprite_lists()
                continue

            crates = arcade.check_for_collision_with_list(shot, self.breakables)
            if crates:
                shot.remove_from_sprite_lists()
                if shot.from_player:
                    self.damage_breakable(crates[0], shot.damage)
                continue

            if shot.from_player:
                for enemy in arcade.check_for_collision_with_list(shot, self.enemies):
                    if enemy.dead:
                        continue   # shots pass over a body
                    if enemy.take_damage(shot.damage):
                        self.score += ENEMY_KILL_SCORE
                        self.score_text.text = f"Score: {self.score}"
                        arcade.play_sound(self.explode_sound, volume=0.5)
                    else:
                        arcade.play_sound(self.hit_sound, volume=0.4)
                    shot.remove_from_sprite_lists()
                    break
            elif arcade.check_for_collision(shot, self.player_sprite):
                self.health -= shot.damage
                shot.remove_from_sprite_lists()
                arcade.play_sound(self.hit_sound)
                if self.health <= 0:
                    self.kill_player()
                    return

        # --- pick-ups
        for item in arcade.check_for_collision_with_list(self.player_sprite, self.pickups):
            props = item.properties or {}
            if "health" in props:
                self.health = min(PLAYER_MAX_HEALTH, self.health + float(props["health"]))
            if "weapon" in props:
                self.weapons.unlock(str(props["weapon"]))
            if "level_up" in props:
                kind = str(props["level_up"])
                self.weapons.level_up(None if kind == "current" else kind)
            item.remove_from_sprite_lists()
            arcade.play_sound(self.collect_coin_sound)

    def damage_breakable(self, crate, amount):
        """Shoot a crate; when its hit points run out it vanishes and leaves its drops."""
        crate.hp -= amount
        if crate.hp > 0:
            arcade.play_sound(self.hit_sound, volume=0.4)
            return
        for layer_name, drop in combat.make_drops(crate):
            self.get_layer(layer_name).append(drop)
        crate.remove_from_sprite_lists()
        arcade.play_sound(self.explode_sound, volume=0.5)

    def draw_hud(self):
        """Health bar and current weapon, drawn in screen space."""
        x, y, width, height = 10, WINDOW_HEIGHT - 30, 250, 20
        fraction = max(0.0, self.health) / PLAYER_MAX_HEALTH
        if fraction > 0.5:
            fill = arcade.color.LIME_GREEN
        elif fraction > 0.25:
            fill = arcade.color.ORANGE
        else:
            fill = arcade.color.RED
        arcade.draw_lbwh_rectangle_filled(x, y, width, height, (40, 0, 0))
        arcade.draw_lbwh_rectangle_filled(x, y, width * fraction, height, fill)
        arcade.draw_lbwh_rectangle_outline(x, y, width, height, arcade.color.WHITE, 2)
        self.health_text.text = f"Health {int(self.health)}"
        self.health_text.draw()
        weapon = self.weapons.current
        self.weapon_text.text = (
            f"Weapon: {weapon} Lv{self.weapons.levels[weapon]}  "
            f"(damage {self.weapons.damage():g})   keys 1-4 switch"
        )
        self.weapon_text.draw()

    def on_draw(self):
        """Render the screen."""

        # Clear the screen to the background color
        self.clear()

        # Activate our camera before drawing
        self.world_camera.use()

        # Draw our Scene
        self.scene.draw()
        for rope in self.ropes:
            rope.draw()

        # Activate our GUI camera
        self.gui_camera.use()

        # Draw our Score
        self.score_text.draw()

        self.keys_text.draw()
        self.draw_hud()

    def on_update(self, delta_time):
        """Movement and Game Logic"""

        # Ropes first: if we're hanging on one, it moves the player instead of the engine.
        holding_rope = self.update_ropes()

        if not holding_rope:
            on_ladder = self.physics_engine.is_on_ladder()
            if on_ladder:
                if not self.is_ladder_jumping:
                    if self.up_pressed and not self.down_pressed:
                        self.player_sprite.change_y = LADDER_CLIMB_SPEED
                        self.is_climbing = True
                    elif self.down_pressed and not self.up_pressed:
                        self.player_sprite.change_y = -LADDER_CLIMB_SPEED
                        self.is_climbing = True
                    else:
                        self.player_sprite.change_y = 0
                        self.is_climbing = False
            else:
                if self.is_climbing:
                    self.player_sprite.change_y = 0
                if self.is_ladder_jumping and self.auto_ladder_jump_x:
                    self.player_sprite.change_x = 0
                self.is_climbing = False
                self.is_ladder_jumping = False
                self.auto_ladder_jump_x = False

            # This update also moves platforms passed through the engine's platforms list.
            self.physics_engine.update()

            # Swing on if we touch a rope.
            self.try_grab_rope()

        key_hit_list = arcade.check_for_collision_with_list(
            self.player_sprite, self.scene["Keys"]
        )
        for key in key_hit_list:
            key.remove_from_sprite_lists()
            arcade.play_sound(self.collect_coin_sound)
            self.keys_found += 1
            self.keys_text.text = f"Keys: {self.keys_found}"

        exit_walls = self.scene["ExitWalls"]
        if self.keys_found >= LOCK_OPENED and exit_walls:
            # Open the barrier once enough keys have been collected.
            self.exit_x = max(wall.right for wall in exit_walls)
            for wall in list(exit_walls):
                wall.remove_from_sprite_lists()

        if self.exit_x is not None and self.player_sprite.center_x >= self.exit_x:
            # Advance to the next level
            self.level += 1
            self.exit_x = None
            if self.level > 2:
                self.level = 1
                self.reset_score = True  # Reset the score if we should
                self.setup()
            else:
                self.reset_score = False
                # Reload game with new level
                self.setup()

        # See if we hit any coins
        coin_hit_list = arcade.check_for_collision_with_list(
            self.player_sprite, self.scene["Coins"]
        )

        # Loop through each coin we hit (if any) and remove it
        for coin in coin_hit_list:
            # Remove the coin
            coin.remove_from_sprite_lists()
            arcade.play_sound(self.collect_coin_sound)
            self.score += 75
            self.score_text.text = f"Score: {self.score}"

        if arcade.check_for_collision_with_list(
            self.player_sprite, self.scene["Don't Touch"]
        ):
            arcade.play_sound(self.gameover_sound)
            self.setup()

        self.update_combat()

        # Center our camera on the player
        self.world_camera.position = self.player_sprite.position

    def on_key_press(self, key, modifiers):
        """Called whenever a key is pressed."""

        if key == arcade.key.ESCAPE:
            self.setup()

        if key == arcade.key.F:
            self.fire_key_down = True
        for number, kind in enumerate(combat.WEAPON_ORDER):
            if key == arcade.key.KEY_1 + number:
                self.weapons.select(kind)

        if key == arcade.key.UP or key == arcade.key.W:
            self.up_pressed = True
            if self.held_rope is None and not self.physics_engine.is_on_ladder() and self.physics_engine.can_jump():
                self.player_sprite.change_y = PLAYER_JUMP_SPEED
                arcade.play_sound(self.jump_sound)

        if key == arcade.key.DOWN or key == arcade.key.S:
            self.down_pressed = True

        if key == arcade.key.SPACE and self.held_rope is not None:
            self.release_rope(jump=True)
            return

        if key == arcade.key.SPACE:
            on_ladder = self.physics_engine.is_on_ladder() or self.is_climbing
            if on_ladder or self.physics_engine.can_jump():
                self.is_climbing = False
                self.is_ladder_jumping = on_ladder
                self.auto_ladder_jump_x = on_ladder and self.player_sprite.change_x == 0
                if on_ladder:
                    direction = (
                        self.facing_direction
                        if self.auto_ladder_jump_x
                        else (1 if self.player_sprite.change_x > 0 else -1)
                    )
                    self.player_sprite.change_x = direction * LADDER_JUMP_HORIZONTAL_SPEED
                self.player_sprite.change_y = PLAYER_JUMP_SPEED
                arcade.play_sound(self.jump_sound)

        if key == arcade.key.LEFT or key == arcade.key.A:
            self.left_pressed = True
            self.facing_direction = -1
            if self.is_ladder_jumping:
                self.auto_ladder_jump_x = False
            self.player_sprite.change_x = -PLAYER_MOVEMENT_SPEED
        elif key == arcade.key.RIGHT or key == arcade.key.D:
            self.right_pressed = True
            self.facing_direction = 1
            if self.is_ladder_jumping:
                self.auto_ladder_jump_x = False
            self.player_sprite.change_x = PLAYER_MOVEMENT_SPEED

    def on_mouse_press(self, x, y, button, modifiers):
        if button == arcade.MOUSE_BUTTON_LEFT:
            self.mouse_down = True
            self.mouse_x, self.mouse_y = x, y

    def on_mouse_release(self, x, y, button, modifiers):
        if button == arcade.MOUSE_BUTTON_LEFT:
            self.mouse_down = False

    def on_mouse_motion(self, x, y, dx, dy):
        self.mouse_x, self.mouse_y = x, y

    def on_mouse_drag(self, x, y, dx, dy, buttons, modifiers):
        self.mouse_x, self.mouse_y = x, y

    def on_key_release(self, key, modifiers):
        """Called whenever a key is released."""

        if key == arcade.key.F:
            self.fire_key_down = False

        if key == arcade.key.UP or key == arcade.key.W:
            self.up_pressed = False
        elif key == arcade.key.DOWN or key == arcade.key.S:
            self.down_pressed = False

        if key == arcade.key.LEFT or key == arcade.key.A:
            self.left_pressed = False
            self.player_sprite.change_x = 0
        elif key == arcade.key.RIGHT or key == arcade.key.D:
            self.right_pressed = False
            self.player_sprite.change_x = 0


def main():
    """Main function"""
    window = GameView()
    window.setup()
    arcade.run()


if __name__ == "__main__":
    main()