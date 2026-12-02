"""
combat.py - weapons, projectiles, enemies and breakable objects for platformer.py

Everything here is plain arcade sprites plus a few small classes, so it can be
copied into other games. platformer.py wires these pieces together.

Contents
    PROJECTILE_TYPES   the four projectile kinds (bullet, fireball, laser, rocket)
    Projectile         one flying shot (player's or an enemy's)
    PlayerWeapons      which weapons the player has, their levels and damage
    Enemy              a patrolling, shooting, animated enemy built from Tiled properties
    make_drops         what a destroyed crate leaves behind (key, coins, health...)

Angles in this file are ordinary maths angles in DEGREES:
    0 = right, 90 = up, 180 = left, 270 = down (counter-clockwise).
arcade's Sprite.angle turns the other way round, so a sprite is given -angle.
"""
import math
import random
import re
from pathlib import Path

import arcade
from arcade.resources import resolve
from PIL import Image, ImageDraw

FPS = 60  # the game logic is per-frame; this converts seconds to frames

# --------------------------------------------------------------------------
# Projectile types.  Edit these numbers to rebalance the game.
#   speed      pixels per frame at launch
#   accel      extra speed added every frame (rocket speeds up), up to max_speed
#   damage     base damage.  Player shots multiply this by the weapon's level (see
#              PlayerWeapons).  Enemy shots use their own "damage" property instead.
#   cooldown   seconds between shots when the PLAYER fires this weapon
#   lifetime   seconds before the shot disappears if it hits nothing
# --------------------------------------------------------------------------
PROJECTILE_TYPES = {
    "bullet":   dict(speed=12, accel=0.0, max_speed=12, damage=1, cooldown=0.25, lifetime=2.0),
    "fireball": dict(speed=8,  accel=0.0, max_speed=8,  damage=3, cooldown=0.60, lifetime=2.5),
    "laser":    dict(speed=22, accel=0.0, max_speed=22, damage=2, cooldown=0.15, lifetime=1.2),
    "rocket":   dict(speed=4,  accel=0.3, max_speed=14, damage=8, cooldown=1.00, lifetime=3.0),
}
WEAPON_ORDER = ["bullet", "fireball", "laser", "rocket"]  # keys 1-4 pick these

# Each weapon level adds this fraction of the base damage:
# level 1 = 100%, level 2 = 150%, level 3 = 200% ...
DAMAGE_PER_LEVEL = 0.5

# --------------------------------------------------------------------------
# Textures drawn in code (no image files needed)
# --------------------------------------------------------------------------
_texture_cache = {}


def _cached(name, builder):
    if name not in _texture_cache:
        _texture_cache[name] = arcade.Texture(builder())
    return _texture_cache[name]


def _draw_bullet():
    img = Image.new("RGBA", (16, 8), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((0, 0, 15, 7), fill=(255, 200, 40, 255))
    d.ellipse((4, 2, 12, 5), fill=(255, 255, 220, 255))
    return img


def _draw_fireball():
    img = Image.new("RGBA", (28, 28), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((0, 0, 27, 27), fill=(230, 70, 10, 255))
    d.ellipse((5, 5, 22, 22), fill=(255, 160, 20, 255))
    d.ellipse((10, 10, 17, 17), fill=(255, 250, 180, 255))
    return img


def _draw_laser():
    img = Image.new("RGBA", (40, 8), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, 39, 7), radius=3, fill=(40, 200, 255, 255))
    d.rounded_rectangle((3, 2, 36, 5), radius=2, fill=(230, 255, 255, 255))
    return img


def _draw_rocket():
    img = Image.new("RGBA", (40, 16), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.polygon([(0, 8), (9, 3), (9, 13)], fill=(255, 150, 20, 255))        # flame
    d.rectangle((8, 4, 29, 11), fill=(170, 170, 180, 255))                # body
    d.polygon([(29, 3), (39, 8), (29, 12)], fill=(210, 40, 40, 255))      # nose
    d.polygon([(8, 4), (14, 4), (8, 0)], fill=(120, 120, 130, 255))       # fins
    d.polygon([(8, 11), (14, 11), (8, 15)], fill=(120, 120, 130, 255))
    return img


def _draw_health_pack():
    img = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((1, 1, 30, 30), radius=6, fill=(245, 245, 245, 255), outline=(60, 60, 60, 255))
    d.rectangle((13, 6, 18, 25), fill=(220, 30, 30, 255))
    d.rectangle((6, 13, 25, 18), fill=(220, 30, 30, 255))
    return img


_BUILDERS = {
    "bullet": _draw_bullet,
    "fireball": _draw_fireball,
    "laser": _draw_laser,
    "rocket": _draw_rocket,
    "health_pack": _draw_health_pack,
}


def get_texture(name):
    """A generated texture by name: bullet, fireball, laser, rocket, health_pack."""
    return _cached(name, _BUILDERS[name])


# --------------------------------------------------------------------------
# Projectiles
# --------------------------------------------------------------------------
class Projectile(arcade.Sprite):
    """One flying shot. Call step() every frame; it returns False when the shot has expired."""

    def __init__(self, kind, x, y, aim_degrees, damage, from_player):
        super().__init__(get_texture(kind))
        stats = PROJECTILE_TYPES[kind]
        self.kind = kind
        self.damage = damage
        self.from_player = from_player
        self.speed = stats["speed"]
        self.accel = stats["accel"]
        self.max_speed = stats["max_speed"]
        self.frames_left = int(stats["lifetime"] * FPS)
        self._dx = math.cos(math.radians(aim_degrees))
        self._dy = math.sin(math.radians(aim_degrees))
        self.center_x = x
        self.center_y = y
        self.angle = -aim_degrees  # arcade turns clockwise, our angles are counter-clockwise

    def step(self):
        if self.accel:
            self.speed = min(self.max_speed, self.speed + self.accel)
        self.center_x += self._dx * self.speed
        self.center_y += self._dy * self.speed
        self.frames_left -= 1
        return self.frames_left > 0


# --------------------------------------------------------------------------
# Player weapons
# --------------------------------------------------------------------------
class PlayerWeapons:
    """
    Which weapons the player owns, which is selected, each weapon's level, and the
    cooldown between shots.  Damage = base damage * (1 + DAMAGE_PER_LEVEL * (level - 1)).

    The player starts with only the "bullet".  Pick-ups call unlock() and level_up().
    """

    def __init__(self, unlocked=("bullet",)):
        self.unlocked = list(unlocked)
        self.current = self.unlocked[0]
        self.levels = {kind: 1 for kind in PROJECTILE_TYPES}
        self.cooldown = 0  # frames until the next shot is allowed

    def damage(self, kind=None):
        kind = kind or self.current
        base = PROJECTILE_TYPES[kind]["damage"]
        return base * (1 + DAMAGE_PER_LEVEL * (self.levels[kind] - 1))

    def unlock(self, kind):
        if kind in PROJECTILE_TYPES and kind not in self.unlocked:
            self.unlocked.append(kind)
        if kind in PROJECTILE_TYPES:
            self.current = kind  # switch to a freshly found weapon

    def level_up(self, kind=None):
        kind = kind or self.current
        self.levels[kind] += 1

    def select(self, kind):
        if kind in self.unlocked:
            self.current = kind

    def tick(self):
        if self.cooldown > 0:
            self.cooldown -= 1

    def ready(self):
        return self.cooldown <= 0

    def make_shot(self, x, y, aim_degrees):
        """Create a Projectile for the current weapon and start the cooldown."""
        self.cooldown = int(PROJECTILE_TYPES[self.current]["cooldown"] * FPS)
        return Projectile(self.current, x, y, aim_degrees, self.damage(), from_player=True)


# --------------------------------------------------------------------------
# Enemy artwork
# --------------------------------------------------------------------------
# Enemy art is looked up by the tile's "sprite_set" property:
#   1. enemy_sprites/<sprite_set>/   (your own pictures - see below)
#   2. arcade's built-in characters  (zombie, robot, male_person, female_person,
#                                     male_adventurer, female_adventurer)
#   3. the picture of the Tiled tile itself (used for "idle" only)
#
# Your own art: put PNGs in enemy_sprites/<sprite_set>/ named by what they show,
# facing RIGHT.  Several frames of one animation are numbered:
#     idle.png            standing still
#     walk0.png walk1.png ...   moving (legs/arms)
#     fire0.png fire1.png ...   shooting
#     dead0.png dead1.png ...   dropping dead (plays once, then the body is removed)
# Anything missing falls back to something sensible.  Left-facing pictures are
# made automatically by mirroring.
LOCAL_ENEMY_ART = Path(__file__).resolve().parent / "enemy_sprites"
_CHARACTER_DIR = Path(resolve(":resources:images/animated_characters"))
_frames_cache = {}


def _natural_key(path):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", path.name)]


def load_enemy_frames(sprite_set, fallback_texture):
    """
    Returns {"idle": {"right": [...], "left": [...]}, "walk": ..., "fire": ..., "dead": ...}
    plus the flags "has_fire_art" and "has_dead_art".
    """
    key = (sprite_set, id(fallback_texture))
    if key in _frames_cache:
        return _frames_cache[key]

    right = {"idle": [], "walk": [], "fire": [], "dead": []}
    local = LOCAL_ENEMY_ART / str(sprite_set) if sprite_set else None
    builtin = _CHARACTER_DIR / str(sprite_set) if sprite_set else None

    if local is not None and local.is_dir():
        for state in right:
            for f in sorted(local.glob(f"{state}*.png"), key=_natural_key):
                right[state].append(arcade.load_texture(f))
    elif builtin is not None and builtin.is_dir():
        files = {f.stem: f for f in builtin.glob("*.png")}
        prefix = next(iter(files)).split("_")[0]
        if f"{prefix}_idle" in files:
            right["idle"] = [arcade.load_texture(files[f"{prefix}_idle"])]
        for n in range(8):
            if f"{prefix}_walk{n}" in files:
                right["walk"].append(arcade.load_texture(files[f"{prefix}_walk{n}"]))
        if f"{prefix}_fall" in files:
            right["dead"] = [arcade.load_texture(files[f"{prefix}_fall"])]

    has_fire_art = bool(right["fire"])
    has_dead_art = len(right["dead"]) > 1  # one picture = we tip it over in code instead
    if not right["idle"]:
        right["idle"] = [fallback_texture]
    for state in ("walk", "fire", "dead"):
        if not right[state]:
            right[state] = right["idle"]

    frames = {"has_fire_art": has_fire_art, "has_dead_art": has_dead_art}
    for state, textures in right.items():
        frames[state] = {"right": textures, "left": [t.flip_left_right() for t in textures]}
    _frames_cache[key] = frames
    return frames


# --------------------------------------------------------------------------
# Enemies
# --------------------------------------------------------------------------
_DIRECTIONS = {"right": (1, 0), "left": (-1, 0), "up": (0, 1), "down": (0, -1), "wait": (0, 0)}
_BASE_ANGLES = {"right": 0, "up": 90, "left": 180, "down": 270}

WALK_FRAME_TICKS = 4     # game frames each walking picture is shown
FIRE_POSE_FRAMES = 18    # how long the "firing" picture is shown after a shot
HIT_FLASH_FRAMES = 6     # enemy flashes red this long when hit
DEATH_FRAME_TICKS = 6    # frames per picture of your own death animation
DEATH_HOLD_FRAMES = 40   # how long the body stays after dying, before it is removed


def _num(props, key, default):
    """Read a number from Tiled properties (they may arrive as int, float or text)."""
    try:
        return float(props.get(key, default))
    except (TypeError, ValueError):
        return float(default)


def _flag(props, key, default=False):
    value = props.get(key, default)
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes")
    return bool(value)


def parse_steps(text, tile_scaling):
    """
    Turn "right:300:1, up:100:0.5, wait:0:2" into [(dx, dy, distance_in_pixels, pause_frames), ...]
    Each step is  direction : distance : pause.
        direction  left, right, up, down, or wait (stand still)
        distance   in Tiled pixels (scaled for you like everything else)
        pause      seconds to stand still when the step ends
    After the last step the enemy starts again from the first (it patrols).
    """
    steps = []
    for part in str(text or "").replace(";", ",").split(","):
        part = part.strip()
        if not part:
            continue
        bits = [b.strip() for b in part.split(":")]
        dx, dy = _DIRECTIONS[bits[0].lower()]
        distance = float(bits[1]) if len(bits) > 1 and bits[1] else 0.0
        pause = float(bits[2]) if len(bits) > 2 and bits[2] else 0.0
        steps.append((dx, dy, distance * tile_scaling, pause * FPS))
    return steps


class Enemy(arcade.Sprite):
    """
    A patrolling, shooting, animated enemy.  Everything is set by custom properties on
    the Tiled tile object (or on the tile in the tileset, which every copy inherits):

        sprite_set      which artwork to use (see "Enemy artwork" above)
        health          hits it can take (default 3)
        speed           pixels per frame while walking (default 2)
        steps           the patrol, e.g. "right:300:1, left:300:1"  (see parse_steps)
        start_facing    "right" (default) or "left" when standing still
        face_player     true = always turns to look at the player when in fire_range
        projectile      bullet, fireball, laser or rocket (default bullet)
        fire_rate       shots per second; 0 = never shoots (default 0)
        fire_delay      seconds before the first shot (default = one full interval)
        fire_direction  facing (default), up, down, left, right, or player
        fire_angle      degrees added to the fire direction (see aim_angle)
        fire_range      only shoots when the player is this many Tiled pixels away or
                        closer; 0 = anywhere (default 900)
        damage          how much health one hit of its projectile takes from the player
                        (default 10)

    Touching a living enemy kills the player outright (handled in platformer.py).
    """

    def __init__(self, props, x, y, fallback_texture, tile_scaling):
        self.frames = load_enemy_frames(props.get("sprite_set"), fallback_texture)
        super().__init__(self.frames["idle"]["right"][0])
        self.center_x = x
        self.center_y = y
        self.scale = _num(props, "scale", 1)  # 1 = same size as the player picture

        self.health = _num(props, "health", 3)
        self.speed = _num(props, "speed", 2) * tile_scaling * 2  # same feel at any map scale
        self.steps = parse_steps(props.get("steps", ""), tile_scaling)
        self.step_index = 0
        self.step_moved = 0.0
        self.pause_left = 0
        self.moving = False

        self.facing = -1 if str(props.get("start_facing", "right")).lower() == "left" else 1
        self.face_player = _flag(props, "face_player")

        self.projectile = str(props.get("projectile", "bullet")).lower()
        if self.projectile not in PROJECTILE_TYPES:
            self.projectile = "bullet"
        self.fire_rate = _num(props, "fire_rate", 0)
        self.fire_direction = str(props.get("fire_direction", "facing")).lower()
        self.fire_angle = _num(props, "fire_angle", 0)
        self.fire_range = _num(props, "fire_range", 900) * tile_scaling
        self.damage = _num(props, "damage", 10)
        interval = FPS / self.fire_rate if self.fire_rate > 0 else 0
        self.fire_timer = _num(props, "fire_delay", interval / FPS) * FPS

        self.dead = False
        self.remove_me = False   # becomes True when the death animation is over
        self.death_frames = 0
        self.fire_pose = 0
        self.hit_flash = 0
        self.tick = 0
        self._apply_picture()

    # ----- being shot -----
    def take_damage(self, amount):
        """Returns True if this hit killed the enemy."""
        if self.dead:
            return False
        self.health -= amount
        self.hit_flash = HIT_FLASH_FRAMES
        if self.health <= 0:
            self.dead = True
            self.moving = False
            return True
        return False

    # ----- aiming -----
    def aim_angle(self, player_x, player_y):
        """
        The angle (degrees, counter-clockwise, 0 = right) this enemy shoots at.

        fire_direction picks the starting direction; fire_angle is then added to it.
        For "facing", a positive fire_angle always tilts UP from the way the enemy looks,
        so fire_angle=55 shoots 55 degrees above straight ahead whether it faces left or
        right.  For up/down/left/right/player it is simply added counter-clockwise.
        """
        if self.fire_direction == "player":
            base = math.degrees(math.atan2(player_y - self.center_y, player_x - self.center_x))
            return base + self.fire_angle
        if self.fire_direction in _BASE_ANGLES:
            return _BASE_ANGLES[self.fire_direction] + self.fire_angle
        # "facing"
        return self.fire_angle if self.facing > 0 else 180 - self.fire_angle

    # ----- per-frame update -----
    def update_enemy(self, player_x, player_y):
        """Move, animate and maybe shoot. Returns a list of new enemy Projectiles."""
        if self.dead:
            self._animate_death()
            return []

        self._move()

        distance = math.hypot(player_x - self.center_x, player_y - self.center_y)
        in_range = self.fire_range <= 0 or distance <= self.fire_range
        if self.face_player and in_range:
            self.facing = 1 if player_x >= self.center_x else -1

        shots = []
        if self.fire_rate > 0:
            self.fire_timer -= 1
            if self.fire_timer <= 0 and in_range:
                angle = self.aim_angle(player_x, player_y)
                reach = max(self.width, self.height) / 2
                shots.append(
                    Projectile(
                        self.projectile,
                        self.center_x + math.cos(math.radians(angle)) * reach,
                        self.center_y + math.sin(math.radians(angle)) * reach,
                        angle,
                        self.damage,
                        from_player=False,
                    )
                )
                self.fire_timer = FPS / self.fire_rate
                self.fire_pose = FIRE_POSE_FRAMES
            elif self.fire_timer <= 0:
                self.fire_timer = 0  # ready, waiting for the player to come in range

        self._apply_picture()
        return shots

    def _move(self):
        """Walk the patrol: go the step's distance, pause, then do the next step."""
        self.moving = False
        if self.pause_left > 0:
            self.pause_left -= 1
            return
        if not self.steps:
            return
        dx, dy, distance, pause = self.steps[self.step_index]
        step_size = min(self.speed, distance - self.step_moved)
        if step_size > 0 and (dx or dy):
            self.center_x += dx * step_size
            self.center_y += dy * step_size
            self.step_moved += step_size
            self.moving = True
            if dx:
                self.facing = 1 if dx > 0 else -1
        if self.step_moved >= distance - 1e-6:   # step finished
            self.pause_left = pause
            self.step_moved = 0.0
            self.step_index = (self.step_index + 1) % len(self.steps)

    def _apply_picture(self):
        """Choose the right animation picture (and tint) for what the enemy is doing."""
        side = "right" if self.facing > 0 else "left"
        tint = arcade.color.WHITE
        if self.fire_pose > 0:
            self.fire_pose -= 1
            pictures = self.frames["fire"][side]
            progress = FIRE_POSE_FRAMES - self.fire_pose - 1
            index = min(len(pictures) - 1, progress * len(pictures) // FIRE_POSE_FRAMES)
            if not self.frames["has_fire_art"]:
                tint = (255, 235, 150)   # no firing art yet: just glow yellow
        elif self.moving:
            self.tick += 1
            pictures = self.frames["walk"][side]
            index = (self.tick // WALK_FRAME_TICKS) % len(pictures)
        else:
            pictures = self.frames["idle"][side]
            index = 0
        if self.hit_flash > 0:
            self.hit_flash -= 1
            tint = arcade.color.RED
        self.texture = pictures[index]
        self.color = tint

    def _animate_death(self):
        """Play the death animation, then ask to be removed."""
        self.death_frames += 1
        side = "right" if self.facing > 0 else "left"
        pictures = self.frames["dead"][side]
        self.color = arcade.color.WHITE   # (setting the colour resets alpha, so do it first)
        if self.frames["has_dead_art"]:
            # Your own frames: play through once, then hold the last one.
            index = min(len(pictures) - 1, self.death_frames // DEATH_FRAME_TICKS)
            self.texture = pictures[index]
            total = len(pictures) * DEATH_FRAME_TICKS + DEATH_HOLD_FRAMES
        else:
            # One picture: tip it over backwards, then fade it out.
            self.texture = pictures[0]
            fall = min(1.0, self.death_frames / 20)
            self.angle = -self.facing * 90 * fall   # falls away from the way it faces
            fade = max(0.0, 1.0 - max(0, self.death_frames - 20) / DEATH_HOLD_FRAMES)
            self.alpha = int(255 * fade)
            total = 20 + DEATH_HOLD_FRAMES
        if self.death_frames >= total:
            self.remove_me = True


# --------------------------------------------------------------------------
# Breakable objects and what they drop
# --------------------------------------------------------------------------
def init_breakable(sprite):
    """Give a sprite from the "Breakables" layer its hit points (property: health, default 1)."""
    sprite.hp = _num(sprite.properties, "health", 1)


def make_drops(sprite):
    """
    Build the sprites a destroyed breakable leaves behind, from its "drops" property.
    Returns a list of (layer_name, sprite) - the caller adds each sprite to that layer.

    "drops" is a comma separated list; each item can be:
        key              a key (counts toward opening the exit)
        coin             one coin
        coins:5          a stash of 5 coins
        health           a health pack restoring 25   (health:50 restores 50)
        weapon:fireball  unlocks that weapon
        level_up         raises the current weapon's level   (level_up:laser = that weapon)
        none             nothing
    """
    drops = []
    x, y = sprite.center_x, sprite.center_y
    text = str(sprite.properties.get("drops", "none"))
    for item in text.split(","):
        name, _, arg = item.strip().partition(":")
        name = name.lower()
        if name == "key":
            drops.append(("Keys", _item(":resources:images/items/keyYellow.png", 0.5, x, y)))
        elif name == "coin":
            drops.append(("Coins", _item(":resources:images/items/coinGold.png", 0.5, x, y)))
        elif name == "coins":
            for _ in range(int(arg or 5)):
                spot = (x + random.randint(-45, 45), y + random.randint(-10, 40))
                drops.append(("Coins", _item(":resources:images/items/coinGold.png", 0.5, *spot)))
        elif name == "health":
            pack = _item(get_texture("health_pack"), 1.0, x, y)
            pack.properties["health"] = float(arg or 25)
            drops.append(("Pickups", pack))
        elif name == "weapon" and arg in PROJECTILE_TYPES:
            star = _item(":resources:images/items/star.png", 0.5, x, y)
            star.properties["weapon"] = arg
            drops.append(("Pickups", star))
        elif name == "level_up":
            gem = _item(":resources:images/items/gemYellow.png", 0.5, x, y)
            gem.properties["level_up"] = arg or "current"
            drops.append(("Pickups", gem))
    return drops


def _item(picture, scale, x, y):
    item = arcade.Sprite(picture, scale=scale)
    item.center_x = x
    item.center_y = y
    return item
