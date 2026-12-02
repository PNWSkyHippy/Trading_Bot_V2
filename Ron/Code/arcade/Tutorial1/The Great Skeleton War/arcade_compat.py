"""Game-local adapters for the Arcade APIs used by this older game."""
from functools import lru_cache
from pathlib import Path
import arcade as _arcade
from PIL import Image

ROOT = Path(__file__).resolve().parent


def __getattr__(name):
    return getattr(_arcade, name)


@lru_cache(maxsize=1024)
def load_texture(filename, x=0, y=0, width=0, height=0, scale=1):
    texture = _arcade.load_texture(ROOT / filename)
    if width and height:
        texture = texture.crop(x, y, width, height)
    if scale != 1:
        image = texture.image.resize((max(1, round(texture.width * scale)),
                                      max(1, round(texture.height * scale))), Image.Resampling.LANCZOS)
        texture = _arcade.Texture(image)
    return texture


def load_sound(filename):
    return _arcade.load_sound(ROOT / filename)


def start_render():
    _arcade.get_window().clear()


def draw_texture_rectangle(x, y, width, height, texture, angle=0, alpha=255):
    _arcade.draw_texture_rect(texture, _arcade.XYWH(x, y, width, height), angle=angle, alpha=alpha)


def draw_rectangle_filled(x, y, width, height, color, tilt_angle=0):
    _arcade.draw_rect_filled(_arcade.XYWH(x, y, width, height), color, tilt_angle)


def draw_rectangle_outline(x, y, width, height, color, border_width=1, tilt_angle=0):
    _arcade.draw_rect_outline(_arcade.XYWH(x, y, width, height), color, border_width, tilt_angle)


def draw_lrtb_rectangle_filled(left, right, top, bottom, color):
    _arcade.draw_lrbt_rectangle_filled(left, right, bottom, top, color)


class LegacyText:
    def __init__(self, text, color, size):
        self.text = text
        self.color = color
        self.size = size
        self.label = None


def create_text(text, color, font_size):
    # Text is also created during import, before a graphics context exists.
    return LegacyText(text, color, font_size)


def render_text(text, x, y):
    if text.label is None:
        text.label = _arcade.Text(text.text, x, y, text.color, text.size)
    text.label.position = (x, y)
    text.label.draw()


class Sprite(_arcade.Sprite):
    def __init__(self, filename=None, scale=1, *args, **kwargs):
        if isinstance(filename, (str, Path)):
            filename = ROOT / filename
        super().__init__(filename, scale, *args, **kwargs)

    def draw(self):
        _arcade.draw_sprite(self)


class SpriteList(_arcade.SpriteList):
    def update(self, delta_time=1 / 60, *args, **kwargs):
        # The original sprite implementations use one fixed 60 Hz tick.
        for sprite in list(self):
            sprite.update()


def draw_text(text, x, y, color=(255, 255, 255), font_size=12, **kwargs):
    from collections import OrderedDict
    window = _arcade.get_window()
    labels = getattr(window, '_legacy_text_labels', None)
    if labels is None:
        labels = window._legacy_text_labels = OrderedDict()
    key = (x, y, font_size, tuple(sorted(kwargs.items())))
    label = labels.get(key)
    if label is None:
        label = _arcade.Text(str(text), x, y, color, font_size, **kwargs)
        labels[key] = label
        if len(labels) > 256:
            labels.popitem(last=False)
    else:
        labels.move_to_end(key)
    label.text = str(text)
    label.color = color
    label.draw()
