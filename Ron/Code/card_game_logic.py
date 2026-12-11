"""
card_game_logic.py - the shared engine behind the TK solitaire games.

Everything that is the same in every solitaire lives here, once:

    Card, CardDeck     one card; a shuffled deck (several decks or fewer
                       suits too, for Spider)
    Pile               one stack of cards on the table and how it is drawn
    CardTableCanvas    drawing, click / drag / drop, double-click, right-click,
                       the shuffle animation and the win fireworks
    CardGame           the game itself: moves, scoring, undo, buttons, win check

A new game is a subclass of CardGame that fills in the GAME HOOKS below.
TKKlondike.py is the worked example. Copy it and rewrite its numbered sections.

    layout()                       1. create the piles with self.add_pile(...)
    deal(deck)                     2. put shuffled cards onto the piles
    can_grab(pile, index)          3. which cards may be picked up (has a default)
    can_drop(cards, source, target)   where picked-up cards may go (required)
    stock_clicked()                4. what clicking the deck does (optional)
    move_score(cards, source, target) 5. points for a move (optional)
    is_won()                          the win condition (has a default)
    after_move(cards, source, target) clean-up after a move (has a default)
    add_buttons()                  extra buttons on the control bar (optional)

The engine calls your hooks. You never draw anything or handle the mouse
yourself, and every move or deal is undoable automatically.
"""
import math
import random
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import ttk

from PIL import Image, ImageDraw, ImageTk

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from quick_tk import QuickApp, ToolView  # noqa: E402

try:                         # optional Windows beeps
    import winsound
except ImportError:
    winsound = None

DEBUG_MODE = False         # shows the "Test Win Game" button
SOUND_ENABLED = True

CARD_DIR = HERE / "CardDeck"
CANVAS_WIDTH = 1220
CANVAS_HEIGHT = 1050
CARD_WIDTH = 74
CARD_HEIGHT = 104
FELT_COLOR = "#0d472a"
RAIL_COLOR = "#2b170c"

SUITS = ("Hearts", "Diamonds", "Clubs", "Spades")



SUITS_LIST = [
    ("Spades",),
    ("Spades", "Hearts"),
    ("Spades", "Hearts", "Clubs"),
    ("Spades", "Hearts", "Clubs", "Diamonds")

]

RANKS = ("2", "3", "4", "5", "6", "7", "8", "9", "10",
         "Jack", "Queen", "King", "Ace")
RANK_VALUE = {"Ace": 1, "Jack": 11, "Queen": 12, "King": 13,
              **{str(n): n for n in range(2, 11)}}
RED_SUITS = ("Hearts", "Diamonds")
SUIT_SYMBOL = {"Hearts": "♥", "Diamonds": "♦", "Clubs": "♣", "Spades": "♠"}
CARD_BACK_FILES = {"CardBackRed": "Card_back_red.png",
                   "CardBackBlue": "Card_back_blue.png"}



def play_sound_fx(fx_type: str):
    """Play a short non-blocking Windows beep pattern, if sound is available."""
    if not SOUND_ENABLED or winsound is None:
        return

    def _worker():
        try:
            if fx_type == "aces":
                winsound.Beep(850, 25)
            elif fx_type == "card":
                winsound.Beep(1200, 20)
            elif fx_type == "deal":
                winsound.Beep(950, 18)
            elif fx_type == "win":
                winsound.Beep(880, 70)
                winsound.Beep(1175, 120)
            elif fx_type == "shuffle":
                for f in (600, 750, 900, 750, 600):
                    winsound.Beep(f, 25)
            elif fx_type == "lost":
                winsound.Beep(330, 110)
                winsound.Beep(260, 160)
            elif fx_type == "firework_launch":
                for frequency, duration in (
                    (230, 45), (310, 45), (430, 50), (590, 60), (760, 80)
                ):
                    winsound.Beep(frequency, duration)
            elif fx_type == "firework_sphere":
                winsound.Beep(100, 100)
                for _ in range(random.randint(5, 9)):
                    winsound.Beep(random.randint(850, 2100), random.randint(12, 28))
            elif fx_type == "firework_waterfall":
                for frequency in (1450, 1220, 1040, 860, 710, 580, 460, 360):
                    winsound.Beep(frequency, 45)
                    if random.random() < 0.5:
                        winsound.Beep(random.randint(1200, 2200), 12)
            elif fx_type == "firework_boom":
                winsound.Beep(90, 180)
                winsound.Beep(55, 240)
        except Exception:
            pass

    threading.Thread(target=_worker, daemon=True).start()


# ==============================================================================
# CARDS AND DECK
# ==============================================================================
class Card:
    """One playing card. Only `face_up` ever changes during a game."""

    __slots__ = ("rank", "suit", "face_up", "_unblocked")

    def __init__(self, rank: str, suit: str, face_up: bool = False):
        self.rank = rank
        self.suit = suit
        self.face_up = face_up
        self._unblocked: bool = True

    @property
    def name(self) -> str:
        return f"{self.rank} of {self.suit}"

    @property
    def unblocked(self) -> bool:
        """Ace = 1, 2-10 = face value, Jack = 11, Queen = 12, King = 13."""
        return self._unblocked
        
    @property
    def value(self) -> int:
        """Ace = 1, 2-10 = face value, Jack = 11, Queen = 12, King = 13."""
        return RANK_VALUE[self.rank]

    @property
    def color(self) -> str:
        return "Red" if self.suit in RED_SUITS else "Black"

    def __repr__(self):
        return f"<{self.name}{'' if self.face_up else ' (down)'}>"


class CardDeck:
    """
    A deck of Card objects. deal() takes cards off the end of `cards`.

    The default is one normal 52-card deck. Spider-style decks:
        1 suit : CardDeck(suits=("Spades",), copies=8)              104 cards
        2 suits: CardDeck(suits=("Spades", "Hearts"), copies=4)     104 cards
        4 suits: CardDeck(copies=2)                                 104 cards
    """

    def __init__(self, suits=SUITS, copies: int = 1):
        self.suits = tuple(suits)
        self.copies = copies
        self.cards = []

    @property
    def size(self) -> int:
        return len(RANKS) * len(self.suits) * self.copies

    @property
    def remaining(self) -> int:
        return len(self.cards)

    def new_deck(self, num_suits: int = 4):

        if len(self.suits) == 1:
            self.cards = [
                Card(rank, suit)
                for _ in range(self.copies)
                for i in range(4)
                for suit in SUITS_LIST[0]
                for rank in RANKS
            ]

        if len(self.suits) == 2:    
            self.cards = [
                Card(rank, suit)
                for _ in range(self.copies)
                for i in range(2)
                for suit in SUITS_LIST[1]
                for rank in RANKS
            ]

        if len(self.suits) == 4:    
            self.cards = [
                Card(rank, suit)
                for _ in range(self.copies)
                for suit in SUITS_LIST[3]
                for rank in RANKS
            ]

    def shuffle(self):
        random.shuffle(self.cards)

    def cut(self):
        mid = random.randint(0, len(self.cards) - 1)
        self.cards = self.cards[mid:] + self.cards[:mid]

    def reset_deck(self):
        """Fresh shuffle: shuffle, cut, shuffle, cut, shuffle."""
        play_sound_fx("shuffle")
        self.shuffle()
        self.cut()
        self.shuffle()
        self.cut()
        self.shuffle()

    def deal_card(self, face_up: bool = False, unblocked: bool = False) -> Card:
        card = self.cards.pop()
        card.face_up = face_up
        card._unblocked = unblocked
        return card

    def deal(self, count: int, face_up: bool = False):
        return [self.deal_card(face_up) for _ in range(count)]


# ==============================================================================
# RULE HELPERS (use them in can_grab / can_drop)
# ==============================================================================
def is_run(cards, *, alternate_colors=False, same_suit=False) -> bool:
    """
    True if every card is exactly one rank below the card it sits on,
    for example K Q J 10. Add alternate_colors=True for Klondike and FreeCell
    (red on black), or same_suit=True for Spider.
    """
    for card, next_card in zip(cards, cards[1:]):
        if next_card.value != card.value - 1:
            return False
        if alternate_colors and next_card.color == card.color:
            return False
        if same_suit and next_card.suit != card.suit:
            return False
    return True


# ==============================================================================
# PILES
# ==============================================================================
class Pile(list):
    """
    One stack of cards on the table: a list of Card objects, bottom first, so
    pile[-1] is the top card. Piles compare by identity (pile is other_pile),
    never by their contents.

    kind       a name your rules check: "stock", "waste", "foundation",
               "tableau", "cell" ... anything you like. A pile of kind
               "stock" calls stock_clicked() when it is double- or right-clicked.
    index      which one of that kind (0, 1, 2 ...), set by add_pile().
    x, y       canvas centre of the bottom card.
    fan        (dx, dy) pixels between cards: (0, 24) cascades down a column,
               (22, 0) spreads sideways, (0, 0) squares them into one stack.
    show_last  draw only the top N cards (the Klondike waste shows 3).
               None draws them all.
    grab       what the player may pick up: "none", "top" (the top card only)
               or "run" (a face-up card and everything on top of it).
    flip_top   turn the new top card face up after cards leave this pile.
    label      text printed under the empty slot.
    """

    __eq__ = object.__eq__
    __ne__ = object.__ne__
    __hash__ = object.__hash__

    def __init__(self, kind, index, x, y, *, fan=(0, 0), show_last=None,
                 grab="top", flip_top=False, label=""):
        super().__init__()
        self.kind = kind
        self.index = index
        self.x = x
        self.y = y
        self.fan = fan
        self.show_last = show_last
        self.grab = grab
        self.flip_top = flip_top
        self.label = label

    def __repr__(self):
        return f"Pile({self.kind}[{self.index}], {list.__repr__(self)})"

    def first_visible(self) -> int:
        if self.show_last is None:
            return 0
        return max(0, len(self) - self.show_last)

    def card_xy(self, index):
        """Canvas centre of the card at `index`."""
        slot = max(index - self.first_visible(), 0)
        return self.x + slot * self.fan[0], self.y + slot * self.fan[1]

    def top_xy(self):
        return self.card_xy(len(self) - 1) if self else (self.x, self.y)

    def contains(self, px, py) -> bool:
        """True if the point is on the empty slot or on any drawn card."""
        top_x, top_y = self.top_xy()
        return (
            min(self.x, top_x) - CARD_WIDTH // 2 <= px <= max(self.x, top_x) + CARD_WIDTH // 2
            and min(self.y, top_y) - CARD_HEIGHT // 2 <= py <= max(self.y, top_y) + CARD_HEIGHT // 2
        )

    def card_index_at(self, px, py):
        """Index of the topmost drawn card under the point, or None."""
        for index in range(len(self) - 1, self.first_visible() - 1, -1):
            cx, cy = self.card_xy(index)
            if (abs(px - cx) <= CARD_WIDTH // 2
                    and abs(py - cy) <= CARD_HEIGHT // 2):
                return index
        return None


# ==============================================================================
# TABLE CANVAS: DRAWING, MOUSE, FIREWORKS
# You should not need to change this for a new game.
# ==============================================================================
class CardTableCanvas(tk.Canvas):
    """Draws a CardGame's piles and turns mouse actions into game calls."""

    def __init__(self, parent: tk.Widget, game: "CardGame", **kwargs):
        super().__init__(parent, width=CANVAS_WIDTH, height=CANVAS_HEIGHT,
                         bg=FELT_COLOR, highlightthickness=0, **kwargs)
        self.game = game
        self.drag = None
        self.anim_in_progress = False
        self._images = {}       # PIL images, by card name or back name
        self._photos = {}       # Tk PhotoImages, same keys

        self.fireworks_active = False
        self.fireworks_finished = False
        self.fireworks_after_id = None
        self.fireworks_started_at = 0.0
        self.fireworks_last_frame = 0.0
        self.fireworks_next_launch = 0.0
        self.fireworks_rockets = []
        self.fireworks_particles = []
        self.fireworks_booms = []

        self.bind("<Button-1>", self._on_mouse_down)
        self.bind("<B1-Motion>", self._on_mouse_drag)
        self.bind("<ButtonRelease-1>", self._on_mouse_up)
        self.bind("<Double-Button-1>", self._on_mouse_double_click)
        self.bind("<Button-3>", self._on_right_mouse_down)

    # ------------------------------------------------------------------ images
    def photo(self, key: str):
        """Cached PhotoImage for a card name ("Ace of Hearts") or a back name."""
        if key not in self._photos:
            self._photos[key] = ImageTk.PhotoImage(self._load_image(key))
        return self._photos[key]

    def card_photo(self, card: Card):
        return self.photo(card.name if card.face_up else self.game.CARD_BACK)

    def _load_image(self, key: str):
        if key in CARD_BACK_FILES:
            path = CARD_DIR / CARD_BACK_FILES[key]
        else:
            rank, suit = key.split(" of ", 1)
            path = CARD_DIR / f"{rank}_of_{suit}.png"
        if path.exists():
            return Image.open(path)
        return self._placeholder(key)

    @staticmethod
    def _placeholder(key: str):
        """A drawn card for any image file that is missing."""
        image = Image.new("RGB", (CARD_WIDTH, CARD_HEIGHT), "white")
        draw = ImageDraw.Draw(image)
        draw.rounded_rectangle((1, 1, CARD_WIDTH - 2, CARD_HEIGHT - 2),
                               radius=6, outline="#202020", width=2)
        if " of " in key:
            rank, suit = key.split(" of ", 1)
            color = "#c62828" if suit in RED_SUITS else "#202020"
            draw.text((8, 8), rank, fill=color)
            draw.text((CARD_WIDTH // 2, CARD_HEIGHT // 2),
                      SUIT_SYMBOL.get(suit, "?"), fill=color, anchor="mm")
        else:
            draw.rectangle((6, 6, CARD_WIDTH - 7, CARD_HEIGHT - 7), fill="#8b1a1a")
        return image

    # ------------------------------------------------------------- hit-testing
    def _card_at(self, x, y):
        """(pile, index) of the card drawn on top at the point, or None."""
        for pile in reversed(self.game.piles):
            index = pile.card_index_at(x, y)
            if index is not None:
                return pile, index
        return None

    def _piles_at(self, x, y):
        """Every pile under the point, topmost first."""
        return [pile for pile in reversed(self.game.piles) if pile.contains(x, y)]

    # ------------------------------------------------------------ mouse events
    def _on_mouse_down(self, event):
        """Start dragging the clicked card (and anything on top of it)."""
        if self.anim_in_progress:
            return
        hit = self._card_at(event.x, event.y)
        if hit is None or not self.game.can_grab(*hit):
            return
        pile, index = hit
        card_x, card_y = pile.card_xy(index)
        self.drag = {
            "pile": pile,
            "index": index,
            "cards": pile[index:],
            "x": event.x,
            "y": event.y,
            "grab_dx": event.x - card_x,
            "grab_dy": event.y - card_y,
        }
        self.render_all()

    def _on_mouse_drag(self, event):
        if self.anim_in_progress or not self.drag:
            return
        self.drag["x"], self.drag["y"] = event.x, event.y
        self.render_all()

    def _on_mouse_up(self, event):
        """Drop on the first pile under the pointer that accepts the cards."""
        if self.anim_in_progress or not self.drag:
            return
        drag, self.drag = self.drag, None
        for target in self._piles_at(event.x, event.y):
            if self.game.move(drag["pile"], drag["index"], target):
                break
        self.render_all()

    def _on_mouse_double_click(self, event):
        """Double-click the deck to deal, or a card to send it somewhere legal."""
        if self.anim_in_progress:
            return
        self.drag = None
        piles = self._piles_at(event.x, event.y)
        if piles and piles[0].kind == "stock":
            self.game.click_stock()
            return
        hit = self._card_at(event.x, event.y)
        if hit is not None and self.game.can_grab(*hit):
            self.game.auto_move(*hit)
        self.render_all()

    def _on_right_mouse_down(self, event):
        """Right-click the deck to deal."""
        if self.anim_in_progress:
            return
        self.drag = None
        piles = self._piles_at(event.x, event.y)
        if piles and piles[0].kind == "stock":
            self.game.click_stock()
            return
        self.render_all()

    # ---------------------------------------------------------------- drawing
    def render_all(self):
        """Full redraw: felt, piles, the card being dragged, win status."""
        self.delete("all")
        self._draw_felt_background()
        for pile in self.game.piles:
            self._draw_pile(pile)
        self._draw_drag_ghost()

        if self.game.is_won():
            self.game.set_status(self.game.WIN_MESSAGE)
            if not self.fireworks_active and not self.fireworks_finished:
                play_sound_fx("win")
                self._start_fireworks()
        else:
            self.game.set_status(self.game.status_text())
            if self.fireworks_active:
                self.stop_fireworks()
            self.fireworks_finished = False
        self._draw_fireworks_frame()

    def _draw_pile(self, pile: Pile):
        x, y = pile.x, pile.y
        self.create_rectangle(x - 40, y - 50, x + 40, y + 50,
                              fill="#18201a", outline="#3b4d40", width=2)
        if pile.label:
            self.create_text(x, y + 55, text=pile.label,
                             fill="#8da394", font=("Segoe UI", 9, "bold"))
        dragged = self.drag["cards"] if self.drag and self.drag["pile"] is pile else ()
        for index in range(pile.first_visible(), len(pile)):
            card = pile[index]
            if any(card is moving for moving in dragged):
                continue
            self.create_image(*pile.card_xy(index), image=self.card_photo(card))

    def _draw_drag_ghost(self):
        if not self.drag:
            return
        fan_x, fan_y = self.drag["pile"].fan
        if (fan_x, fan_y) == (0, 0):
            fan_y = 24
        left = self.drag["x"] - self.drag["grab_dx"]
        top = self.drag["y"] - self.drag["grab_dy"]
        for offset, card in enumerate(self.drag["cards"]):
            self.create_image(left + offset * fan_x, top + offset * fan_y,
                              image=self.card_photo(card), tags="drag_ghost")

    def _draw_felt_background(self):
        self.create_rectangle(0, 0, CANVAS_WIDTH, CANVAS_HEIGHT,
                              fill=FELT_COLOR, outline="")
        self.create_rectangle(0, 0, CANVAS_WIDTH, 14, fill=RAIL_COLOR, outline="")
        self.create_rectangle(0, CANVAS_HEIGHT - 14, CANVAS_WIDTH, CANVAS_HEIGHT,
                              fill=RAIL_COLOR, outline="")
        self.create_rectangle(0, 0, 14, CANVAS_HEIGHT, fill=RAIL_COLOR, outline="")
        self.create_rectangle(CANVAS_WIDTH - 14, 0, CANVAS_WIDTH, CANVAS_HEIGHT,
                              fill=RAIL_COLOR, outline="")

    # ------------------------------------------------------ shuffle animation
    def animate_shuffle_and_cut(self):
        """A short riffle-and-cut animation over the deck (or table centre)."""
        self.anim_in_progress = True
        play_sound_fx("shuffle")
        stock = self.game.first_pile("stock")
        cx, cy = (stock.x, stock.y) if stock is not None else (CANVAS_WIDTH // 2, 200)
        self.create_text(cx, cy - 80, text="♠ SHUFFLING & CUTTING DECK ♠",
                         fill="#ffd700", font=("Segoe UI", 16, "bold"),
                         tags="shuffle_anim")
        total_steps = 20
        back = self.photo(self.game.CARD_BACK)

        def _step_shuffle(step: int):
            if step > total_steps:
                self.delete("shuffle_anim")
                self.anim_in_progress = False
                self.render_all()
                return
            self.delete("shuffle_cards")
            spread = math.sin((step / total_steps) * math.pi) * 80
            self.create_image(cx - spread, cy, image=back,
                              tags=("shuffle_anim", "shuffle_cards"))
            self.create_image(cx + spread, cy, image=back,
                              tags=("shuffle_anim", "shuffle_cards"))
            if step > total_steps // 2:
                cut_x = cx + (step - total_steps // 2) * 4
                self.create_rectangle(cut_x - 30, cy - 40, cut_x + 30, cy + 40,
                                      fill="#ffff00", outline="#ccaa00", width=2,
                                      tags=("shuffle_anim", "shuffle_cards"))
            self.after(35, lambda: _step_shuffle(step + 1))

        _step_shuffle(0)

    # --------------------------------------------------------------- fireworks
    def _start_fireworks(self):
        if self.fireworks_active or self.fireworks_finished:
            return
        self.fireworks_active = True
        self.fireworks_started_at = time.monotonic()
        self.fireworks_last_frame = self.fireworks_started_at
        self.fireworks_next_launch = self.fireworks_started_at
        self._launch_firework()
        self.fireworks_after_id = self.after(16, self._animate_fireworks)

    def stop_fireworks(self, completed: bool = False):
        if self.fireworks_after_id is not None:
            self.after_cancel(self.fireworks_after_id)
            self.fireworks_after_id = None
        self.fireworks_active = False
        self.fireworks_finished = completed
        self.fireworks_rockets.clear()
        self.fireworks_particles.clear()
        self.fireworks_booms.clear()
        self.delete("fireworks")

    def _launch_firework(self):
        start_x = CANVAS_WIDTH / 2 + random.uniform(-105, 105)
        direction = random.choice((-1, 1))
        target_x = (random.uniform(130, 460) if direction < 0
                    else random.uniform(760, CANVAS_WIDTH - 130))
        self.fireworks_rockets.append({
            "x": start_x,
            "y": CANVAS_HEIGHT - 4,
            "vx": (target_x - start_x) / random.uniform(0.9, 1.4),
            "vy": -random.uniform(470, 620),
            "target_y": random.uniform(95, 430),
            "kind": random.choices(("sphere", "waterfall", "boom"),
                                   weights=(5, 3, 2), k=1)[0],
            "color": random.choice(("#ffec8b", "#ff9f43", "#f7f7ff", "#ff6b6b")),
            "trail": [],
        })
        play_sound_fx("firework_launch")

    @staticmethod
    def _clamp_firework_center(x, y, radius):
        margin = radius + 3
        return (min(max(x, margin), CANVAS_WIDTH - margin),
                min(max(y, margin), CANVAS_HEIGHT - margin))

    def _create_firework_burst(self, rocket):
        kind = rocket["kind"]
        if kind == "boom":
            radius = random.uniform(130, 290)
            x, y = self._clamp_firework_center(rocket["x"], rocket["y"], radius)
            self.fireworks_booms.append(
                {"x": x, "y": y, "age": 0.0, "life": 1.3, "radius": radius})
            play_sound_fx("firework_boom")
            return

        radius = random.uniform(76, 210)
        x, y = self._clamp_firework_center(rocket["x"], rocket["y"], radius)
        color_choices = ("#ff5252", "#ffb300", "#ffee58", "#69f0ae",
                         "#40c4ff", "#7c4dff", "#ff80ab", "#ffffff")
        color = random.choice(color_choices)
        if kind == "sphere":
            play_sound_fx("firework_sphere")
            streamer_count = random.randint(30, 76)
            for index in range(streamer_count):
                angle = 2 * math.pi * index / streamer_count
                angle += random.uniform(-0.08, 0.08)
                life = random.uniform(1.3, 2.7)
                speed = random.uniform(radius * 0.75, radius * 1.25) / life
                self.fireworks_particles.append({
                    "kind": kind, "x": x, "y": y, "prev_x": x, "prev_y": y,
                    "vx": math.cos(angle) * speed, "vy": math.sin(angle) * speed,
                    "age": 0.0, "life": life,
                    "color": random.choice(color_choices) if random.random() < 0.35 else color,
                })
            return

        play_sound_fx("firework_waterfall")
        spigot_count = random.randint(6, 12)
        streamer_count = random.randint(36, 76)
        spin_direction = random.choice((-1, 1))
        for index in range(streamer_count):
            spigot = index % spigot_count
            angle = (spigot / max(spigot_count - 1, 1) - 0.5) * 0.65
            angle += random.uniform(-0.12, 0.12)
            self.fireworks_particles.append({
                "kind": kind, "origin_x": x, "origin_y": y,
                "x": x, "y": y, "prev_x": x, "prev_y": y,
                "angle": angle,
                "spin": spin_direction * random.uniform(3.0, 6.5),
                "radius": random.uniform(0, 5),
                "spread": random.uniform(14, 32),
                "fall_speed": random.uniform(40, 85),
                "age": 0.0,
                "life": random.uniform(2.0, 3.6),
                "color": random.choice(color_choices) if random.random() < 0.25 else color,
            })

    def _animate_fireworks(self):
        self.fireworks_after_id = None
        if not self.fireworks_active:
            return
        now = time.monotonic()
        if now - self.fireworks_started_at >= 30:
            self.stop_fireworks(completed=True)
            self.render_all()
            return

        delta = min(now - self.fireworks_last_frame, 0.05)
        self.fireworks_last_frame = now
        if now >= self.fireworks_next_launch:
            self._launch_firework()
            self.fireworks_next_launch = now + random.uniform(0.35, 0.72)

        active_rockets = []
        for rocket in self.fireworks_rockets:
            rocket["trail"].append((rocket["x"], rocket["y"]))
            if len(rocket["trail"]) > 9:
                rocket["trail"].pop(0)
            rocket["x"] += rocket["vx"] * delta
            rocket["y"] += rocket["vy"] * delta
            rocket["vy"] += 315 * delta
            rocket["x"] = min(max(rocket["x"], 4), CANVAS_WIDTH - 4)
            rocket["y"] = min(max(rocket["y"], 4), CANVAS_HEIGHT - 4)
            if rocket["y"] <= rocket["target_y"] or rocket["vy"] >= -80:
                self._create_firework_burst(rocket)
            else:
                active_rockets.append(rocket)
        self.fireworks_rockets = active_rockets

        active_particles = []
        for particle in self.fireworks_particles:
            particle["age"] += delta
            if particle["age"] >= particle["life"]:
                continue
            particle["prev_x"], particle["prev_y"] = particle["x"], particle["y"]
            if particle["kind"] == "sphere":
                particle["x"] += particle["vx"] * delta
                particle["y"] += particle["vy"] * delta
                particle["vy"] += 245 * delta
                particle["vx"] *= 0.992
            else:
                particle["angle"] += particle["spin"] * delta
                particle["radius"] += particle["spread"] * delta
                particle["x"] = (particle["origin_x"]
                                 + math.sin(particle["angle"]) * particle["radius"])
                particle["y"] = (particle["origin_y"]
                                 + particle["fall_speed"] * particle["age"]
                                 + 35 * particle["age"] ** 2)
            if (2 <= particle["x"] <= CANVAS_WIDTH - 2
                    and 2 <= particle["y"] <= CANVAS_HEIGHT - 2):
                active_particles.append(particle)
        self.fireworks_particles = active_particles

        self.fireworks_booms = [boom for boom in self.fireworks_booms
                                if (boom.__setitem__("age", boom["age"] + delta)
                                    or boom["age"] < boom["life"])]

        self._draw_fireworks_frame()
        self.fireworks_after_id = self.after(16, self._animate_fireworks)

    @staticmethod
    def _fade_firework_color(color, brightness):
        brightness = max(0.12, min(brightness, 1.0))
        channels = tuple(round(int(color[i:i + 2], 16) * brightness) for i in (1, 3, 5))
        return "#{:02x}{:02x}{:02x}".format(*channels)

    def _draw_fireworks_frame(self):
        if not self.fireworks_active:
            return
        self.delete("fireworks")
        for rocket in self.fireworks_rockets:
            trail = rocket["trail"] + [(rocket["x"], rocket["y"])]
            for index in range(1, len(trail)):
                self.create_line(*trail[index - 1], *trail[index],
                                 fill=rocket["color"], width=2, tags="fireworks")
            self.create_oval(rocket["x"] - 3, rocket["y"] - 3,
                             rocket["x"] + 3, rocket["y"] + 3,
                             fill="#fff7c2", outline="", tags="fireworks")

        for particle in self.fireworks_particles:
            brightness = 1 - particle["age"] / particle["life"]
            self.create_line(particle["prev_x"], particle["prev_y"],
                             particle["x"], particle["y"],
                             fill=self._fade_firework_color(particle["color"], brightness),
                             width=2, tags="fireworks")

        for boom in self.fireworks_booms:
            progress = boom["age"] / boom["life"]
            radius = boom["radius"] * progress
            color = "#fff4cf" if progress < 0.25 else "#d7c7a1"
            self.create_oval(boom["x"] - radius, boom["y"] - radius,
                             boom["x"] + radius, boom["y"] + radius,
                             outline=color, width=max(1, round(5 * (1 - progress))),
                             tags="fireworks")
            if progress < 0.2:
                flash = boom["radius"] * (0.2 - progress) / 0.2
                self.create_oval(boom["x"] - flash, boom["y"] - flash,
                                 boom["x"] + flash, boom["y"] + flash,
                                 fill="#fff8e6", outline="", tags="fireworks")


# ==============================================================================
# THE GAME
# ==============================================================================
class CardGame(ToolView):
    """
    Base class for one solitaire. Subclass it and fill in the GAME HOOKS.
    The rest of the class is the engine and normally stays untouched.
    """

    title = "Card Game"
    CARD_BACK = "CardBackRed"          # or "CardBackBlue"
    DECK_SUITS = SUITS                 # see CardDeck for Spider-style decks
    DECK_COPIES = 1
    AUTO_MOVE_ORDER = ("foundation", "tableau")   # where a double-click tries
    WIN_MESSAGE = "Congratulations! You've won the game!"
    LOSS_MESSAGE = "You have lost..Please try again"
    MAX_DECKS = 3
    game_over = False

    # ==========================================================================
    # GAME HOOKS: override these in your game
    # ==========================================================================
    def layout(self):
        """Create every pile with self.add_pile(...). Runs once."""
        raise NotImplementedError

    def deal(self, deck: CardDeck):
        """
        Put cards from the freshly shuffled deck onto the piles. Whatever is
        still in the deck afterwards goes face down onto the "stock" pile, if
        the game has one.
        """
        raise NotImplementedError

    def can_grab(self, pile: Pile, index: int) -> bool:
        """
        May the player pick up pile[index:]? The default follows pile.grab and
        needs every card face up. Override it to add run rules.
        """
        if not 0 <= index < len(pile) or pile.grab == "none":
            return False
        if pile.grab == "top" and index != len(pile) - 1:
            return False
        return all(card.face_up for card in pile[index:])

    def can_drop(self, cards, source: Pile, target: Pile) -> bool:
        """May `cards` (lifted from `source`) be placed on `target`?"""
        raise NotImplementedError

    def stock_clicked(self):
        """The deck was clicked: deal from it. Call self.save_undo() first."""

    def move_score(self, cards, source: Pile, target: Pile) -> int:
        """Points added (or, when negative, taken away) for a move."""
        return 0

    def is_lost(self, trigger: bool = False) -> bool:
        """Default: no cards are on a "tableau" pile."""
        if trigger:
            self.lost_game()
            return True
        return False
#        return not any(pile.kind == "tableau" for pile in self.piles)

    def lost_game(self):
        self.set_status(self.LOSS_MESSAGE)
        self.game_over = True
        play_sound_fx("lost")


    def is_won(self, trigger: bool = False) -> bool:
        """Default: every card is on a "foundation" pile."""
        if trigger:
            return True
        foundations = self.piles_of("foundation")
        return bool(foundations) and sum(map(len, foundations)) == self.deck.size

    def after_move(self, cards, source: Pile, target: Pile):
        """Runs after every successful move. The default flips exposed cards."""
        if source.flip_top and source and not source[-1].face_up:
            source[-1].face_up = True

    def add_buttons(self):
        """Add game-specific buttons with self.add_button(text, command)."""

    # rules shown by the Help button, keyed by the game's title
    HELP_RULES = {}

    def help_key(self) -> str:
        """Title of the game being played (variant games keep it in game_title)."""
        return getattr(self, "game_title", self.title)

    def help_text(self) -> str:
        return self.HELP_RULES.get(self.help_key(), "No rules written for this game yet.")

    def show_help(self):
        """Open the rules for the current game, replacing any rules window already open."""
        old = getattr(self, "_help_window", None)
        if old is not None and old.winfo_exists():
            old.destroy()
        self._help_window = show_rules(self, self.help_key(), self.help_text())

    def deal_button_text(self) -> str:
        return "Deal"

    def status_text(self) -> str:
        return f"Score: {self.score}"

    # ==========================================================================
    # ENGINE: helpers your hooks can call
    # ==========================================================================
    def add_pile(self, kind, x, y, **options) -> Pile:
        """Create a pile and put it on the table (see Pile for the options)."""
        pile = Pile(kind, len(self.piles_of(kind)), x, y, **options)
        self.piles.append(pile)
        return pile

    def piles_of(self, kind):
        return [pile for pile in self.piles if pile.kind == kind]

    def first_pile(self, kind):
        return next((pile for pile in self.piles if pile.kind == kind), None)

    def add_button(self, text, command, rownum=0, colnum=0):
        button = ttk.Button(self.control_bar, text=text, command=command)
        button.grid(row=rownum, column=colnum, padx=4, pady=4)
        self._button_column += 1
        return button

    def sound(self, fx_type):
        play_sound_fx(fx_type)

    def redraw(self):
        self.canvas.render_all()

    def save_undo(self):
        """Remember the whole table so undo_move() can put it back."""
        self.undo_history.append(
            (self.score, [[(card, card.face_up) for card in pile] for pile in self.piles])
        )

    # ==========================================================================
    # ENGINE: actions
    # ==========================================================================
    def move(self, source: Pile, index: int, target: Pile) -> bool:
        """Move source[index:] onto target if the rules allow. True if it moved."""
        if target is source or not self.can_grab(source, index):
            return False
        cards = source[index:]
        if not self.can_drop(cards, source, target):
            return False
        self.save_undo()
        self.score += self.move_score(cards, source, target)
        del source[index:]
        target.extend(cards)
        self.after_move(cards, source, target)
        self.sound("aces" if target.kind == "foundation" else "card")
        return True

    def auto_move(self, source: Pile, index: int) -> bool:
        """Double-click: the first legal target, in AUTO_MOVE_ORDER."""
        for kind in self.AUTO_MOVE_ORDER:
            for target in self.piles_of(kind):
                if target is not source and self.move(source, index, target):
                    return True
        return False

    def click_stock(self):
        """The deck was clicked (canvas or Deal button)."""
        self.stock_clicked()
        self.redraw()
 
    def undo_move(self):
        """Put the table back as it was before the last move or deal."""
        if not self.undo_history:
            return
        self.score, saved = self.undo_history.pop()
        for pile, cards in zip(self.piles, saved):
            pile[:] = [card for card, _ in cards]
            for card, face_up in cards:
                card.face_up = face_up
        self.redraw()

    def new_game(self):
        self.canvas.stop_fireworks()
        self.undo_history.clear()
        for pile in self.piles:
            pile.clear()
        self.decks_used = 0
        self.score = 0
        self.game_over = False
        self.deck.new_deck()
        self.deck.reset_deck()
        self.canvas.animate_shuffle_and_cut()
        self.deal(self.deck)
        stock = self.first_pile("stock")
        if stock is not None:
            for card in self.deck.cards:     # keeps deal order: next card on top
                card.face_up = False
            stock.extend(self.deck.cards)
            self.deck.cards.clear()
        self.redraw()

    def end_game(self):
        """Return to the game menu, or close the app if there is none."""
        self.canvas.stop_fireworks()
        return_to_menu = getattr(self.app, "return_to_game_menu", None)
        if callable(return_to_menu):
            return_to_menu()
        else:
            self.app.exit()

    def test_win_game(self):
        """Debug: stack every card on the foundations to show the win screen."""
        self.canvas.stop_fireworks()
        self.undo_history.clear()
        cards = [card for pile in self.piles for card in pile] + self.deck.cards
        self.deck.cards = []
        for pile in self.piles:
            pile.clear()
        foundations = self.piles_of("foundation")
        if foundations:
            runs = []
            for suit in sorted({card.suit for card in cards}):
                same = sorted((c for c in cards if c.suit == suit), key=lambda c: c.value)
                copies = max(len(same) // len(RANKS), 1)
                runs += [same[n::copies] for n in range(copies)]
            for n, run in enumerate(runs):
                for card in run:
                    card.face_up = True
                foundations[n % len(foundations)].extend(run)
        self.redraw()

    # ==========================================================================
    # ENGINE: window set-up (quick_tk calls build_ui once)
    # ==========================================================================
    def init_game_state(self):
        """Everything except the widgets; tests can call this without Tk."""
        self.deck = CardDeck(self.DECK_SUITS, self.DECK_COPIES)
        self.piles = []
        self.score = 0
        self.undo_history = []
        self.decks_used = 0
        self.draw_count = 1
        self.layout()

    def build_ui(self):
        self.init_game_state()
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        self.table_frame = ttk.Frame(self, style="TFrame")
        self.table_frame.grid(row=0, column=0, sticky="nsew")
        self.table_frame.columnconfigure(0, weight=1)
        self.table_frame.rowconfigure(0, weight=1)

        self.canvas = CardTableCanvas(self.table_frame, game=self)
        self.canvas.grid(row=0, column=0, sticky="nsew")

        self.control_bar = ttk.Frame(self.table_frame, style="Surface.TFrame")
        self.control_bar.grid(row=1, column=0, sticky="ew", padx=8, pady=6)
        self.control_bar.columnconfigure(18, weight=1)
        self.control_bar.rowconfigure(12, weight=1)
        self._button_column = 0
        if self.first_pile("stock") is not None:
            self.deal_button = self.add_button(self.deal_button_text(), self.click_stock, rownum=0,colnum=0)
        self.add_button("Undo", self.undo_move, rownum=0, colnum=1)
        self.add_button("End Game", self.end_game, rownum=0, colnum=2)
        self.add_button("Reset Game", self.new_game,rownum=0,colnum=3)
        if DEBUG_MODE:
            self.add_button("Test Win Game", self.test_win_game,rownum=0, colnum=5)
        self.add_buttons()
        # column 18 stretches, so Help always sits at the far right
        self.add_button("Help", self.show_help, rownum=0, colnum=19)

        self.new_game()


def show_rules(parent, title, text):
    """Open a scrollable, read-only window showing a game's rules."""
    window = tk.Toplevel(parent)
    window.title(f"{title} - Rules")
    window.geometry("560x600")
    window.transient(parent.winfo_toplevel())
    frame = ttk.Frame(window)
    frame.pack(fill="both", expand=True)
    rules = tk.Text(frame, wrap="word", padx=14, pady=10, font=("Segoe UI", 11),
                    relief="flat")
    scroll = ttk.Scrollbar(frame, command=rules.yview)
    rules.config(yscrollcommand=scroll.set)
    scroll.pack(side="right", fill="y")
    rules.pack(side="left", fill="both", expand=True)
    rules.tag_configure("heading", font=("Segoe UI", 15, "bold"))
    rules.insert("1.0", title + "\n\n", "heading")
    rules.insert("end", text.strip())
    rules.config(state="disabled")
    ttk.Button(window, text="Close", command=window.destroy).pack(pady=6)
    return window


def run_game(game_class, title=None, size=(900, 780), theme="Dark Obsidian"):
    """Open a window running one game: run_game(Klondike)."""
    app = QuickApp(title=title or f"TK {game_class.title}", size=size, theme=theme)
    app.set_single_tool(game_class)
    app.run()
