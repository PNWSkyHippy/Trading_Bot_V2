from local_functions import describe
from collections import deque
import random, math
import os, sys
import time
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox
from PIL import Image, ImageTk, ImageDraw, ImageFont
import threading
from typing import Dict, List, Optional, Tuple, Any

# Add parent directories to sys.path to import quick_tk
DEBUG_MODE = True
BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SCRATCH_DIR = os.path.dirname(BASE_DIR)
if SCRATCH_DIR not in sys.path:
    sys.path.insert(0, SCRATCH_DIR)
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from quick_tk import QuickApp, ToolView

DECK_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "CardDeck"))

# Optional Windows audio support
try:
    import winsound
except ImportError:
    winsound = None

CANVAS_WIDTH = 1220
CANVAS_HEIGHT = 770


FACEUP = True
FACEDOWN = False

CARD_WIDTH = 74
CARD_HEIGHT = 104

RED_CARDS = ("Hearts", "Diamonds")

BLACK_CARDS = ("Spades", "Clubs")

CARD_VALUE = {
            "A": 1,
            "2": 2,
            "3": 3,
            "4": 4,
            "5": 5,
            "6": 6,
            "7": 7,
            "8": 8,
            "9": 9,
            "1": 10,
            "J": 11,
            "Q": 12,
            "K": 13
        }

# Sound state
SOUND_ENABLED = True

def play_sound_fx(fx_type: str):
    """Plays non-blocking sound effects on Windows if available."""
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
            elif fx_type == "blackjack":
                for f in [659, 880, 1046, 1318]:
                    winsound.Beep(f, 60)
            elif fx_type == "bust":
                winsound.Beep(330, 110)
                winsound.Beep(260, 160)
            elif fx_type == "shuffle":
                for f in [600, 750, 900, 750, 600]:
                    winsound.Beep(f, 25)
        except Exception:
            pass

    threading.Thread(target=_worker, daemon=True).start()

class CardDeck:
 
    def __init__(self):
        self.cards = self.create_deck()

    def create_deck(self):
        suits = ["Hearts", "Diamonds", "Clubs", "Spades"]
        ranks = [
            "2",
            "3",
            "4",
            "5",
            "6",
            "7",
            "8",
            "9",
            "10",
            "Jack",
            "Queen",
            "King",
            "Ace",
        ]
        card_dir = Path(__file__).with_name("CardDeck")
        self.images = {}
        for suit in suits:
            for rank in ranks:
                image_path = card_dir / f"{rank}_of_{suit}.png"
                if image_path.exists():
                    self.images[f"{rank} of {suit}"] = Image.open(image_path)
        self.images["CardBackRed"] = Image.open(
            Path(__file__).with_name("CardDeck") / "Card_back_red.png"
        )
        self.images["CardBackBlue"] = Image.open(
            Path(__file__).with_name("CardDeck") / "Card_back_blue.png"
        )
        return [f"{rank} of {suit}" for suit in suits for rank in ranks]

    @property
    def remaining(self) -> int:
        return len(self.cards)

    def card_img(self, card):
        """
        Return the PIL image associated with a card name.

        Args:
            card: Card name, such as ``"Ace of Hearts"``.

        Returns:
            The loaded PIL Image for the requested card.

        Raises:
            KeyError: If no image exists for ``card``.
        """
        if card not in self.images:
            rank, suit = card.rsplit(" of ", 1)
            placeholder = Image.new("RGB", (74, 104), "white")
            draw = ImageDraw.Draw(placeholder)
            draw.rounded_rectangle((1, 1, 72, 102), radius=6, outline="#202020", width=2)
            suit_symbol = {"Hearts": "♥", "Diamonds": "♦", "Clubs": "♣", "Spades": "♠"}[suit]
            color = "#c62828" if suit in ("Hearts", "Diamonds") else "#202020"
            draw.text((8, 8), rank, fill=color)
            draw.text((37, 44), suit_symbol, fill=color, anchor="mm")
            self.images[card] = placeholder
        return ImageTk.PhotoImage(self.images[card])

    def shuffle(self):
        import random
        play_sound_fx("shuffle")
        random.shuffle(self.cards)

    def cut(self):
        mid = random.randint(0, len(self.cards) - 1)
        self.cards = self.cards[mid:] + self.cards[:mid]

    def reset_deck(self):
        self.shuffle()
        self.cut()
        self.shuffle()
        self.cut()
        self.shuffle()
     

    def deal(self, num_cards):
        play_sound_fx("deal")
        return [self.cards.pop() for _ in range(num_cards)]

    def describe(self):
        return describe(self.cards)

    def __str__(self):
        return "\n".join(self.cards)

    def show(self):
        if DEBUG_MODE:
            for card in self.cards:
                print(card)

# ==============================================================================
# 5. SOLITAIRE CANVAS COMPONENT (GRAPHICS, RENDERING & DRAG-AND-DROP)
# ==============================================================================
class SolitaireCanvas(tk.Canvas):
    """
    The central visual workstation: handles table rendering, in-station split display,
    center chip exchange zone, 3D chip stacks, drag-and-drop mechanics, and 60fps animations.
    """

    def __init__(self, parent: tk.Widget, tool_view: "SolitaireCanvasTool", **kwargs):
        super().__init__(parent, width=CANVAS_WIDTH, height=CANVAS_HEIGHT, bg="#0d472a", highlightthickness=0, **kwargs)
        self.tool_view = tool_view

        self.stacklist_coords = [
            (110, 200),   # Stack 1
            (220, 200),   # Stack 2
            (330, 200),   # Stack 3
            (440, 200),   # Stack 4
            (550, 200),   # Stack 5
            (660, 200),   # Stack 6
            (770, 200)    # Stack 7
        ]

        self.aces_stack_coords = [
            (110, 50),   # Aces Stack 1
            (220, 50),   # Aces Stack 2
            (330, 50),   # Aces Stack 3
            (440, 50)    # Aces Stack 4
        ]

        self.play_stack_coords = (600, 50)   # Play Stack 1
        
      
        self.play_stack_pos = (600,50)
      
        self.card_deck_pos = (800,50) 

        self.drag_mode = "single"
        self.drag_data: Optional[Dict[str, Any]] = None
        self.hovered_spot: Optional[int] = None

        self.anim_in_progress = False
        self.fireworks_active = False
        self.fireworks_finished = False
        self.fireworks_after_id = None
        self.fireworks_started_at = 0.0
        self.fireworks_last_frame = 0.0
        self.fireworks_next_launch = 0.0
        self.fireworks_rockets = []
        self.fireworks_particles = []
        self.fireworks_booms = []
        self.render_all()
        self._bind_mouse_events()
    

    def _bind_mouse_events(self):
        """Binds all mouse interaction handlers."""
        self.bind("<Button-1>", self._on_mouse_down)
        self.bind("<B1-Motion>", self._on_mouse_drag)
        self.bind("<ButtonRelease-1>", self._on_mouse_up)
        self.bind("<Double-Button-1>", self._on_mouse_double_click)

    # --------------------------------------------------------------------------
    # Interactive Mouse Event Pipeline

    def _source_at(self, x: int, y: int) -> Optional[Dict[str, Any]]:
        """Return the playable face-up card selection under a canvas point."""
        for index, (cx, cy) in enumerate(self.stacklist_coords):
            stack = self.tool_view.stack_list[index]
            if not stack:
                continue
            bottom = cy + (len(stack) - 1) * 24 + CARD_HEIGHT // 2
            if not (
                cx - CARD_WIDTH // 2 <= x <= cx + CARD_WIDTH // 2
                and cy - CARD_HEIGHT // 2 <= y <= bottom
            ):
                continue

            card_index = min(
                max((y - (cy - CARD_HEIGHT // 2)) // 24, 0),
                len(stack) - 1,
            )
            cards = tuple(list(stack)[card_index:])
            if not all(card[1] for card in cards):
                return None
            return {
                "kind": "tableau",
                "index": index,
                "card_index": card_index,
                "cards": cards,
                "center_x": cx,
                "center_y": cy + card_index * 24,
            }

        play_stack = self.tool_view.play_stack
        if play_stack:
            cx, cy = self.play_stack_pos
            top_x = cx + (min(len(play_stack), 3) - 1) * 22
            if (
                top_x - CARD_WIDTH // 2 <= x <= top_x + CARD_WIDTH // 2
                and cy - CARD_HEIGHT // 2 <= y <= cy + CARD_HEIGHT // 2
            ):
                return {
                    "kind": "waste",
                    "index": 0,
                    "card_index": len(play_stack) - 1,
                    "cards": (play_stack[-1],),
                    "center_x": top_x,
                    "center_y": cy,
                }

        for index, (cx, cy) in enumerate(self.aces_stack_coords):
            foundation = self.tool_view.aces_stack_list[index]
            if not foundation:
                continue
            top_y = cy + len(foundation) - 1
            if (
                cx - CARD_WIDTH // 2 <= x <= cx + CARD_WIDTH // 2
                and top_y - CARD_HEIGHT // 2 <= y <= top_y + CARD_HEIGHT // 2
            ):
                return {
                    "kind": "foundation",
                    "index": index,
                    "card_index": len(foundation) - 1,
                    "cards": (foundation[-1],),
                    "center_x": cx,
                    "center_y": top_y,
                }
        return None

    def _pile(self, kind: str, index: int):
        if kind == "tableau":
            return self.tool_view.stack_list[index]
        if kind == "waste":
            return self.tool_view.play_stack
        if kind == "foundation":
            return self.tool_view.aces_stack_list[index]
        raise ValueError(f"Unknown solitaire pile type: {kind}")

    def _card_properties(self, card: Any) -> Tuple[int, str, str]:
        name = self.tool_view.card_name(card)
        rank, suit = name.split(" of ", 1)
        value = CARD_VALUE[rank[0]]
        color = "Red" if suit in RED_CARDS else "Black"
        return value, suit, color

    def _can_move_cards(
        self,
        source_kind: str,
        source_index: int,
        card_index: int,
        target_kind: str,
        target_index: int,
    ) -> bool:
        source = self._pile(source_kind, source_index)
        target = self._pile(target_kind, target_index)
        if source is target or not source or not 0 <= card_index < len(source):
            return False

        cards = list(source)[card_index:]
        if not cards or not all(card[1] for card in cards):
            return False
        if source_kind != "tableau" and (
            card_index != len(source) - 1 or len(cards) != 1
        ):
            return False

        if target_kind == "foundation":
            if source_kind == "foundation" or len(cards) != 1:
                return False
            value, suit, _ = self._card_properties(cards[0])
            if not target:
                return value == 1
            top_value, top_suit, _ = self._card_properties(target[-1])
            return suit == top_suit and value == top_value + 1

        if target_kind != "tableau":
            return False

        for lower_card, upper_card in zip(cards, cards[1:]):
            lower_value, _, lower_color = self._card_properties(lower_card)
            upper_value, _, upper_color = self._card_properties(upper_card)
            if upper_value != lower_value - 1 or upper_color == lower_color:
                return False

        value, _, color = self._card_properties(cards[0])
        if value == 1:
            return False
        if not target:
            return value == 13
        target_value, _, target_color = self._card_properties(target[-1])
        return value == target_value - 1 and color != target_color

    def _move_cards_to(
        self,
        source_kind: str,
        source_index: int,
        card_index: int,
        target_kind: str,
        target_index: int,
    ) -> bool:
        """Move a legal card or face-up tableau sequence and record one undo."""
        if not self._can_move_cards(
            source_kind, source_index, card_index, target_kind, target_index
        ):
            return False

        source = self._pile(source_kind, source_index)
        destination = self._pile(target_kind, target_index)
        cards = tuple(list(source)[card_index:])
        exposed_card = (
            source[card_index - 1]
            if source_kind == "tableau" and card_index > 0
            else None
        )
        exposed_face_up = exposed_card[1] if exposed_card is not None else None
        score_before = self.tool_view.total_score

        for _ in cards:
            source.pop()
        destination.extend(cards)
        if source_kind == "tableau" and source:
            source[-1][1] = FACEUP
        if target_kind == "foundation":
            self.tool_view.total_score += 10

        self.tool_view._record_move(
            source,
            card_index,
            destination,
            cards,
            exposed_card,
            score=score_before,
            exposed_face_up=exposed_face_up,
        )
        play_sound_fx("aces" if target_kind == "foundation" else "card")
        return True

    def _move_selection_automatically(self, selection: Dict[str, Any]) -> bool:
        """Apply the first legal double-click destination for a selected card."""
        source_kind = selection["kind"]
        source_index = selection["index"]
        card_index = selection["card_index"]

        if source_kind != "foundation":
            for target_index in range(len(self.tool_view.aces_stack_list)):
                if self._can_move_cards(
                    source_kind, source_index, card_index, "foundation", target_index
                ):
                    return self._move_cards_to(
                        source_kind,
                        source_index,
                        card_index,
                        "foundation",
                        target_index,
                    )

        for target_index in range(len(self.tool_view.stack_list)):
            if self._can_move_cards(
                source_kind, source_index, card_index, "tableau", target_index
            ):
                return self._move_cards_to(
                    source_kind,
                    source_index,
                    card_index,
                    "tableau",
                    target_index,
                )
        return False

    def _destination_at(self, x: int, y: int) -> Optional[Tuple[str, int]]:
        for index, (cx, cy) in enumerate(self.stacklist_coords):
            stack = self.tool_view.stack_list[index]
            top_y = cy + (len(stack) - 1) * 24 if stack else cy
            if (
                cx - CARD_WIDTH // 2 <= x <= cx + CARD_WIDTH // 2
                and cy - CARD_HEIGHT // 2 <= y <= top_y + CARD_HEIGHT // 2
            ):
                return "tableau", index

        for index, (cx, cy) in enumerate(self.aces_stack_coords):
            foundation = self.tool_view.aces_stack_list[index]
            top_y = cy + len(foundation) - 1 if foundation else cy
            if (
                cx - CARD_WIDTH // 2 <= x <= cx + CARD_WIDTH // 2
                and top_y - CARD_HEIGHT // 2 <= y <= top_y + CARD_HEIGHT // 2
            ):
                return "foundation", index
        return None

    def _on_mouse_down(self, event: tk.Event):
        """Start dragging the clicked face-up card or tableau sequence."""
        if self.anim_in_progress:
            return

        selection = self._source_at(event.x, event.y)
        if selection is None:
            return

        center_x = selection["center_x"]
        center_y = selection["center_y"]
        self.drag_data = {
            "source": selection["kind"],
            "source_index": selection["index"],
            "source_card_index": selection["card_index"],
            "cards": selection["cards"],
            "start_x": center_x,
            "start_y": center_y,
            "curr_x": event.x,
            "curr_y": event.y,
            "grab_dx": event.x - center_x,
            "grab_dy": event.y - center_y,
        }
        self.render_all()

    def _on_mouse_drag(self, event: tk.Event):
        """Move the full card or tableau-sequence preview with the pointer."""
        if self.anim_in_progress or not self.drag_data:
            return
        self.drag_data["curr_x"] = event.x
        self.drag_data["curr_y"] = event.y
        self.render_all()

    def _on_mouse_up(self, event: tk.Event):
        """Commit a legal drop, leaving invalid drops and undo history unchanged."""
        if self.anim_in_progress or not self.drag_data:
            return

        drag_data = self.drag_data
        target = self._destination_at(event.x, event.y)
        try:
            if target is not None:
                target_kind, target_index = target
                self._move_cards_to(
                    drag_data["source"],
                    drag_data["source_index"],
                    drag_data["source_card_index"],
                    target_kind,
                    target_index,
                )
        finally:
            self.drag_data = None
            self.render_all()

    def _on_mouse_double_click(self, event: tk.Event):
        """Move a selected card to its first legal destination or deal the stock."""
        if self.anim_in_progress:
            return

        self.drag_data = None
        selection = self._source_at(event.x, event.y)
        if selection is not None:
            self._move_selection_automatically(selection)
        else:
            cx, cy = self.card_deck_pos
            if (
                cx - CARD_WIDTH // 2 <= event.x <= cx + CARD_WIDTH // 2
                and cy - CARD_HEIGHT // 2 <= event.y <= cy + CARD_HEIGHT // 2
            ):
                self.tool_view.deal_playcards()
        self.render_all()

    def animate_shuffle_and_cut(self):
        """Renders an authentic visual riffle shuffle and cut sequence."""
        self.anim_in_progress = True
        play_sound_fx("shuffle")
#        cx = CANVAS_WIDTH // 2
#        cy = 200
        cx, cy = self.card_deck_pos 
        self.create_text(cx, cy - 80, text="♠ SHUFFLING & CUTTING DECK ♠", fill="#ffd700", font=("Segoe UI", 16, "bold"), tags="shuffle_anim")

        total_steps = 20

        def _step_shuffle(step: int):
            if step > total_steps:
                self.delete("shuffle_anim")
#                self.engine.deck.reset_and_shuffle()
                self.anim_in_progress = False
                self.render_all()
#                on_complete()
                return

            self.delete("shuffle_cards")
            spread = math.sin((step / total_steps) * math.pi) * 80
            self.create_image(cx - spread, cy, image=self.tool_view.card_photo("CardBackRed"), tags=("shuffle_anim", "shuffle_cards"))
            self.create_image(cx + spread, cy, image=self.tool_view.card_photo("CardBackRed"), tags=("shuffle_anim", "shuffle_cards"))

            if step > total_steps // 2:
                cut_x = cx + (step - total_steps // 2) * 4
                self.create_rectangle(cut_x - 30, cy - 40, cut_x + 30, cy + 40, fill="#ffff00", outline="#ccaa00", width=2, tags=("shuffle_anim", "shuffle_cards"))

            self.after(35, lambda: _step_shuffle(step + 1))

        _step_shuffle(0)


    # --------------------------------------------------------------------------
    # Master Render Pipeline
    # --------------------------------------------------------------------------
    def render_all(self):
        """Full redraw of the casino felt table."""
        self.delete("all")

        self._draw_felt_background()
        self.tool_view.draw_card_table(self)
        self._draw_drag_ghost()
        if self.tool_view.total_score == 520:
            self.tool_view.set_status("Congratulations! You've won the game!")
            if not self.fireworks_active and not self.fireworks_finished:
                self._start_fireworks()
        else:
            self.tool_view.set_status(f'Total Score: {self.tool_view.total_score}')
            if self.fireworks_active:
                self.stop_fireworks()
            self.fireworks_finished = False
        self._draw_fireworks_frame()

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
        target_x = (
            random.uniform(130, 460)
            if direction < 0
            else random.uniform(760, CANVAS_WIDTH - 130)
        )
        self.fireworks_rockets.append({
            "x": start_x,
            "y": CANVAS_HEIGHT - 4,
            "vx": (target_x - start_x) / random.uniform(0.9, 1.4),
            "vy": -random.uniform(470, 620),
            "target_y": random.uniform(95, 430),
            "kind": random.choices(
                ("sphere", "waterfall", "boom"), weights=(5, 3, 2), k=1
            )[0],
            "color": random.choice(
                ("#ffec8b", "#ff9f43", "#f7f7ff", "#ff6b6b")
            ),
            "trail": [],
        })
        play_sound_fx("firework_launch")

    @staticmethod
    def _clamp_firework_center(x: float, y: float, radius: float) -> Tuple[float, float]:
        margin = radius + 3
        return (
            min(max(x, margin), CANVAS_WIDTH - margin),
            min(max(y, margin), CANVAS_HEIGHT - margin),
        )

    def _create_firework_burst(self, rocket):
        kind = rocket["kind"]
        if kind == "boom":
            radius = random.uniform(130, 290)
            x, y = self._clamp_firework_center(
                rocket["x"], rocket["y"], radius
            )
            self.fireworks_booms.append({
                "x": x,
                "y": y,
                "age": 0.0,
                "life": 1.3,
                "radius": radius,
            })
            play_sound_fx("firework_boom")
            return

        radius = random.uniform(76, 210)
        x, y = self._clamp_firework_center(rocket["x"], rocket["y"], radius)
        color_choices = (
            "#ff5252", "#ffb300", "#ffee58", "#69f0ae",
            "#40c4ff", "#7c4dff", "#ff80ab", "#ffffff",
        )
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
                    "kind": kind,
                    "x": x,
                    "y": y,
                    "prev_x": x,
                    "prev_y": y,
                    "vx": math.cos(angle) * speed,
                    "vy": math.sin(angle) * speed,
                    "age": 0.0,
                    "life": life,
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
                "kind": kind,
                "origin_x": x,
                "origin_y": y,
                "x": x,
                "y": y,
                "prev_x": x,
                "prev_y": y,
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
                particle["x"] = (
                    particle["origin_x"]
                    + math.sin(particle["angle"]) * particle["radius"]
                )
                particle["y"] = (
                    particle["origin_y"]
                    + particle["fall_speed"] * particle["age"]
                    + 35 * particle["age"] ** 2
                )
            if (
                2 <= particle["x"] <= CANVAS_WIDTH - 2
                and 2 <= particle["y"] <= CANVAS_HEIGHT - 2
            ):
                active_particles.append(particle)
        self.fireworks_particles = active_particles

        active_booms = []
        for boom in self.fireworks_booms:
            boom["age"] += delta
            if boom["age"] < boom["life"]:
                active_booms.append(boom)
        self.fireworks_booms = active_booms

        self._draw_fireworks_frame()
        self.fireworks_after_id = self.after(16, self._animate_fireworks)

    @staticmethod
    def _fade_firework_color(color: str, brightness: float) -> str:
        brightness = max(0.12, min(brightness, 1.0))
        channels = tuple(
            round(int(color[index:index + 2], 16) * brightness)
            for index in (1, 3, 5)
        )
        return "#{:02x}{:02x}{:02x}".format(*channels)

    def _draw_fireworks_frame(self):
        if not self.fireworks_active:
            return

        self.delete("fireworks")
        for rocket in self.fireworks_rockets:
            trail = rocket["trail"] + [(rocket["x"], rocket["y"])]
            for index in range(1, len(trail)):
                self.create_line(
                    *trail[index - 1],
                    *trail[index],
                    fill=rocket["color"],
                    width=2,
                    tags="fireworks",
                )
            self.create_oval(
                rocket["x"] - 3,
                rocket["y"] - 3,
                rocket["x"] + 3,
                rocket["y"] + 3,
                fill="#fff7c2",
                outline="",
                tags="fireworks",
            )

        for particle in self.fireworks_particles:
            brightness = 1 - particle["age"] / particle["life"]
            self.create_line(
                particle["prev_x"],
                particle["prev_y"],
                particle["x"],
                particle["y"],
                fill=self._fade_firework_color(particle["color"], brightness),
                width=2,
                tags="fireworks",
            )

        for boom in self.fireworks_booms:
            progress = boom["age"] / boom["life"]
            radius = boom["radius"] * progress
            color = "#fff4cf" if progress < 0.25 else "#d7c7a1"
            self.create_oval(
                boom["x"] - radius,
                boom["y"] - radius,
                boom["x"] + radius,
                boom["y"] + radius,
                outline=color,
                width=max(1, round(5 * (1 - progress))),
                tags="fireworks",
            )
            if progress < 0.2:
                flash_radius = boom["radius"] * (0.2 - progress) / 0.2
                self.create_oval(
                    boom["x"] - flash_radius,
                    boom["y"] - flash_radius,
                    boom["x"] + flash_radius,
                    boom["y"] + flash_radius,
                    fill="#fff8e6",
                    outline="",
                    tags="fireworks",
                )

    def _draw_drag_ghost(self):
        if not self.drag_data:
            return

        center_x = self.drag_data["curr_x"] - self.drag_data["grab_dx"]
        center_y = self.drag_data["curr_y"] - self.drag_data["grab_dy"]
        for offset, card in enumerate(self.drag_data["cards"]):
            self.create_image(
                center_x,
                center_y + offset * 24,
                image=self.tool_view.card_entry_photo(card),
                tags="drag_ghost",
            )

    def _is_dragged_card(self, entry) -> bool:
        return bool(
            self.drag_data
            and any(entry is dragged_card for dragged_card in self.drag_data["cards"])
        )

    def _draw_felt_background(self):
        """Renders the rich velvet emerald felt, casino lettering, and Chip Exchange zone."""
        self.create_rectangle(0, 0, CANVAS_WIDTH, CANVAS_HEIGHT, fill="#0d472a", outline="")

        # Outer wooden table rail
        self.create_rectangle(0, 0, CANVAS_WIDTH, 14, fill="#2b170c", outline="")
        self.create_rectangle(0, CANVAS_HEIGHT - 14, CANVAS_WIDTH, CANVAS_HEIGHT, fill="#2b170c", outline="")
        self.create_rectangle(0, 0, 14, CANVAS_HEIGHT, fill="#2b170c", outline="")
        self.create_rectangle(CANVAS_WIDTH - 14, 0, CANVAS_WIDTH, CANVAS_HEIGHT, fill="#2b170c", outline="")

        # Classic semicircular blackjack table arc
 #       self.create_arc(
 #           80, -220, CANVAS_WIDTH - 80, 680,
 #           start=200, extent=140, style="arc",
 #           outline="#166d40", width=4
 #       )
 #       self.create_arc(
 #           170, -140, CANVAS_WIDTH - 170, 610,
 #           start=200, extent=140, style="arc",
 #           outline="#c5a059", width=2, dash=(6, 4)
 #       )

        # High-roller golden table banner with drop shadow
 #       banner_y = 265
 #       self.create_text(
 #           CANVAS_WIDTH // 2 + 1, banner_y + 1,
 #           text="BLACKJACK PAYS 3 TO 2",
 #           fill="#062816", font=("Segoe UI", 16, "bold")
 #       )
 #       self.create_text(
 #           CANVAS_WIDTH // 2, banner_y,
 #           text="BLACKJACK PAYS 3 TO 2",
 #           fill="#e5c158", font=("Segoe UI", 16, "bold")
 #       )

        # Dealer rules text
 #       self.create_text(
 #           CANVAS_WIDTH // 2, banner_y + 26,
 #           text="Dealer Must Draw to 16 and Stand on all 17s",
 #           fill="#a3d9b8", font=("Segoe UI", 11, "bold")
 #       )

        # Insurance Banner Line
 #       ins_glow = (self.engine.state == BlackjackGameEngine.STATE_INSURANCE)
 #       ins_color = "#ffd700" if ins_glow else "#e5c158"
 #       self.create_text(
 #           CANVAS_WIDTH // 2, banner_y + 46,
 #           text="★ INSURANCE PAYS 2 TO 1 ★",
 #           fill=ins_color, font=("Segoe UI", 10 if not ins_glow else 11, "bold")
 #       )

class Solitaire(ToolView):
    title = "Solitaire"

    def __init__(self, parent=None, app=None):
        super().__init__(parent, app=app)
        self.build_ui()

    @staticmethod
    def card_name(entry):
        """Return the card description stored in a stack entry."""
        return entry[0][0]

    def card_entry_photo(self, entry):
        """Return a cached PhotoImage for a face-up or face-down card."""
        card = self.card_name(entry) if entry[1] else "CardBackRed"
        return self.card_photo(card)

    def card_photo(self, card):
        """Return the cached PhotoImage for a named card or card back."""
        if card not in self._photo_images:
            if card == "CardBackRed":
                self._photo_images[card] = ImageTk.PhotoImage(
                    self.cards.images[card]
                )
            else:
                self._photo_images[card] = self.cards.card_img(card)
        return self._photo_images[card]




    def draw_card_table(self, canvas):
        """Draw the stock, play pile, foundations, and tableau onto the canvas."""
        for index, (dx, dy) in enumerate(self.aces_list_pos):
            canvas.create_rectangle(
                dx - 40, dy - 50, dx + 40, dy + 50,
                fill="#18201a", outline="#3b4d40", width=2
            )
            canvas.create_text(
                dx, dy + 55, text=f"Aces{index + 1}",
                fill="#8da394", font=("Segoe UI", 9, "bold")
            )
            for level, entry in enumerate(self.aces_stack_list[index]):
                if canvas._is_dragged_card(entry):
                    continue
                canvas.create_image(
                    dx, dy + level,
                    image=self.card_entry_photo(entry)
                )
        dx, dy = self.play_stack_pos
        canvas.create_rectangle(
            dx - 40, dy - 50, dx + 40, dy + 50,
            fill="#18201a", outline="#3b4d40", width=2
        )
        canvas.create_text(
            dx, dy + 55, text="PlayStack",
            fill="#8da394", font=("Segoe UI", 9, "bold")
        )
        j = 0
        for i in range(max(0, len(self.play_stack) - 3), len(self.play_stack)):
            entry = self.play_stack[i]
            if not canvas._is_dragged_card(entry):
                canvas.create_image(
                    dx + j * 22, dy,
                    image=self.card_entry_photo(entry)
                )
            j += 1
        dx, dy = self.card_deck_pos
        canvas.create_rectangle(
            dx - 40, dy - 50, dx + 40, dy + 50,
            fill="#18201a", outline="#3b4d40", width=2
        )
        canvas.create_text(
            dx, dy + 55, text="Deck",
            fill="#8da394", font=("Segoe UI", 9, "bold")
        )
        if self.cards.remaining > 0:
            canvas.create_image(dx, dy, image=self.card_photo("CardBackRed"))

        for index, (dx, dy) in enumerate(self.stack_list_pos):
            canvas.create_rectangle(
                dx - 40, dy - 50, dx + 40, dy + 50,
                fill="#18201a", outline="#3b4d40", width=2
            )
            canvas.create_text(
                dx, dy + 55, text=f"Stack{index + 1}",
                fill="#8da394", font=("Segoe UI", 9, "bold")
            )
            for level, entry in enumerate(self.stack_list[index]):
                if canvas._is_dragged_card(entry):
                    continue
                canvas.create_image(
                    dx, dy + level * 24,
                    image=self.card_entry_photo(entry)
                )

    def build_ui(self):
        self.FaceDown = False
        self.FaceUp = True  
        self.cards = CardDeck()
        self.total_score = 0
        self.stack_list_pos = [
            (110, 200),
            (220, 200),
            (330, 200),
            (440, 200),
            (550, 200),
            (660, 200),
            (770, 200)
        ]

        self.aces_list_pos = [
            (110, 50),
            (220, 50),
            (330, 50),
            (440, 50)
        ]

        self.play_stack_pos = (600,50)

        self.card_deck_pos = (800,50) 

        self.stack_list = [
            deque(),
            deque(),
            deque(), 
            deque(), 
            deque(),
            deque(),
            deque(),
        ]
        self.aces_stack_list  = [
            deque(),
            deque(),
            deque(),
            deque()
        ]
        self.play_stack = deque()
        self._photo_images = {}
        self.undo_history = deque()

        # Configure layout (Left Form / Right Console)

        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)


        self.table_frame = ttk.Frame(self, style="TFrame")
        self.table_frame.grid(row=0, column=0, sticky="nsew")
        self.table_frame.columnconfigure(0, weight=1)
        self.table_frame.rowconfigure(0, weight=1)

        self.canvas = SolitaireCanvas(self.table_frame, tool_view=self)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.reset_game()
        self.control_bar = ttk.Frame(self.table_frame, style="Surface.TFrame")
        self.control_bar.grid(row=1, column=0, sticky="ew", padx=8, pady=6)
        self.control_bar.columnconfigure(12, weight=1) 
        self.control_bar.rowconfigure(2, weight=1)
        self.set_status("Welcome to TKSolitaire!")  

        self._build_action_buttons()

    def _build_action_buttons(self):
        self.deal_button = ttk.Button(
            self.control_bar, text="Deal 3 Cards", command=self.deal_playcards
        )
        self.deal_button.grid(row=0, column=0, padx=4, pady=4)

        self.undo_button = ttk.Button(
            self.control_bar, text="Undo", command=self.undo_move
        )
        self.undo_button.grid(row=0, column=1, padx=4, pady=4)

        self.end_game_button = ttk.Button(
            self.control_bar, text="End Game", command=self.end_game
        )
        self.end_game_button.grid(row=0, column=2, padx=4, pady=4)

        self.reset_button = ttk.Button(
            self.control_bar, text="Reset Game", command=self.reset_game
        )
        self.reset_button.grid(row=0, column=3, padx=4, pady=4)
        if DEBUG_MODE:
            self.test_win_button = ttk.Button(
                self.control_bar, text="Test Win Game", command=self.test_win_game
            )
            self.test_win_button.grid(row=0, column=4, padx=4, pady=4)

    def test_win_game(self):
        """Force a win condition for testing the fireworks animation."""
        self.canvas.stop_fireworks()
        self.undo_history.clear()
        for pile in self.stack_list:
            pile.clear()
        for pile in self.aces_stack_list:
            pile.clear()
        self.play_stack.clear()
        self.cards.cards = self.cards.create_deck()
        self.cards.reset_deck()
        self.canvas.animate_shuffle_and_cut()
        self.total_score = 520
        for i in range(4):
            for j in range(13):
                card = [self.cards.deal(1), self.FaceUp]
                self.aces_stack_list[i].append(card)
        self.canvas.render_all()
        self.canvas._start_fireworks()
        
    def end_game(self):
        """Return to the opening game menu, or close the app if unavailable."""
        self.canvas.stop_fireworks()
        return_to_menu = getattr(self.app, "return_to_game_menu", None)
        if callable(return_to_menu):
            return_to_menu()
        else:
            self.app.exit()

    def _record_move(
        self,
        source,
        source_index,
        destination,
        cards,
        exposed_card=None,
        *,
        score=None,
        exposed_face_up=None,
    ):
        """Store the inverse of a successful card move for unlimited undo."""
        self.undo_history.append({
            "source": source,
            "source_index": source_index,
            "destination": destination,
            "cards": tuple(cards),
            "exposed_card": exposed_card,
            "exposed_face_up": (
                exposed_card[1]
                if exposed_card is not None and exposed_face_up is None
                else exposed_face_up
            ),
            "score": self.total_score if score is None else score,
        })

    def undo_move(self):
        """Undo the latest card movement without undoing any stock deals."""
        if not self.undo_history:
            return

        move = self.undo_history[-1]
        source = move["source"]
        destination = move["destination"]
        cards = move["cards"]
        if len(destination) < len(cards) or any(
            destination[len(destination) - len(cards) + offset] is not card
            for offset, card in enumerate(cards)
        ):
            raise RuntimeError("Undo history no longer matches the card piles")

        self.undo_history.pop()
        for _ in cards:
            destination.pop()
        for offset, card in enumerate(cards):
            source.insert(move["source_index"] + offset, card)

        exposed_card = move["exposed_card"]
        if exposed_card is not None:
            exposed_card[1] = move["exposed_face_up"]
        self.total_score = move["score"]
        self.canvas.render_all()

    def reset_game(self):
        self.canvas.stop_fireworks()
        self.undo_history.clear()
        for pile in self.stack_list:
            pile.clear()
        for pile in self.aces_stack_list:
            pile.clear()
        self.play_stack.clear()
        self.cards.cards = self.cards.create_deck()
        self.cards.reset_deck()
        self.canvas.animate_shuffle_and_cut()
        self.total_score = 0
        for i in range(7):
            for j in range(i+1):
                self.stack_list[i].append(
                    [self.cards.deal(1), self.FaceUp if j == i else self.FaceDown]
                )

        self.play_stack.append([self.cards.deal(1), self.FaceUp])
        self.play_stack.append([self.cards.deal(1), self.FaceUp])
        self.play_stack.append([self.cards.deal(1), self.FaceUp])
        self.canvas.render_all()

    def deal_playcards(self):
        if self.cards.remaining == 0 and self.play_stack:
            self.cards.cards.extend(
                self.card_name(entry) for entry in reversed(self.play_stack)
            )
            self.play_stack.clear()

        if self.cards.remaining < 3:
            while self.cards.remaining:
                  self.play_stack.append([self.cards.deal(1), self.FaceUp])
            play_sound_fx("deal")
            self.canvas.render_all()
            return

        played_card = False
        for _ in range(min(3, self.cards.remaining)):
            self.play_stack.append([self.cards.deal(1), self.FaceUp])
            played_card = True
        if played_card:
            play_sound_fx("deal")
            self.canvas.render_all()


class GameMenu(ToolView):
    """Felt-table launcher for the available card games."""

    title = "Card Games"
    GAME_CHOICES = ("Blackjack", "Solitaire")
    FELT = "#0d472a"
    RAIL = "#3b2411"
    GOLD = "#e5c158"

    def build_ui(self):
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        self.selected_index = 0

        self.table = tk.Canvas(
            self, bg=self.FELT, highlightthickness=0, height=CANVAS_HEIGHT
        )
        self.table.grid(row=0, column=0, sticky="nsew")
        self.table.bind("<Configure>", self._draw_table)

        self.marquee_panel = tk.Frame(
            self, bg="#0b3824", highlightbackground=self.GOLD, highlightthickness=2
        )
        self.marquee_panel.place(
            relx=0.25, rely=0.34, relwidth=0.5, relheight=0.48
        )
        self.marquee_panel.rowconfigure(0, weight=1)
        self.marquee_panel.columnconfigure(0, weight=1)

        self.marquee = tk.Canvas(
            self.marquee_panel, bg="#0b3824", highlightthickness=0,
            yscrollincrement=1
        )
        self.marquee.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(
            self.marquee_panel, orient="vertical", command=self.marquee.yview
        )
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.marquee.configure(yscrollcommand=scrollbar.set)
        self.marquee.bind("<Configure>", self._render_choices)
        self.marquee.bind("<MouseWheel>", self._scroll_marquee)
        self.marquee.bind("<Up>", self._select_previous)
        self.marquee.bind("<Down>", self._select_next)
        self.marquee.bind("<Return>", self._launch_selected)
        self.marquee.focus_set()
        self._render_choices()

    def _draw_table(self, event):
        self.table.delete("felt")
        width, height = event.width, event.height
        self.table.create_rectangle(
            12, 12, width - 12, height - 12,
            outline=self.RAIL, width=18, tags="felt"
        )
        self.table.create_rectangle(
            24, 24, width - 24, height - 24,
            outline=self.GOLD, width=2, tags="felt"
        )
        self.table.create_text(
            width / 2, height * 0.16, text="CARD TABLE",
            fill=self.GOLD, font=("Segoe UI", 30, "bold"), tags="felt"
        )
        self.table.create_text(
            width / 2, height * 0.25, text="Choose your game",
            fill="#d3ddce", font=("Segoe UI", 15), tags="felt"
        )
        self.table.tag_lower("felt")

    def _render_choices(self, event=None):
        self.marquee.delete("choice")
        width = max(self.marquee.winfo_width(), 240)
        row_height = 78
        row_gap = 12
        for index, game_name in enumerate(self.GAME_CHOICES):
            top = 14 + index * (row_height + row_gap)
            is_selected = index == self.selected_index
            is_next = index == (self.selected_index + 1) % len(self.GAME_CHOICES)
            fill = "#174f32" if is_selected else "#0b3824"
            outline = self.GOLD if is_selected else "#45634d"
            text_color = self.GOLD if is_selected else (
                "#829888" if is_next else "#c6d5c8"
            )
            tags = ("choice", f"choice-{index}")
            self.marquee.create_rectangle(
                12, top, width - 12, top + row_height,
                fill=fill, outline=outline, width=3 if is_selected else 1,
                tags=tags
            )
            self.marquee.create_text(
                width / 2, top + row_height / 2, text=game_name,
                fill=text_color,
                font=("Segoe UI", 21, "bold" if is_selected else "normal"),
                tags=tags
            )
            self.marquee.tag_bind(
                f"choice-{index}", "<Button-1>",
                lambda event, choice=index: self._launch_choice(choice)
            )
        total_height = 28 + len(self.GAME_CHOICES) * (row_height + row_gap)
        self.marquee.configure(scrollregion=(0, 0, width, total_height))

    def _set_selection(self, index):
        self.selected_index = index
        self._render_choices()

    def _select_previous(self, event=None):
        self._set_selection((self.selected_index - 1) % len(self.GAME_CHOICES))
        return "break"

    def _select_next(self, event=None):
        self._set_selection((self.selected_index + 1) % len(self.GAME_CHOICES))
        return "break"

    def _scroll_marquee(self, event):
        self.marquee.yview_scroll(-1 if event.delta > 0 else 1, "units")
        return "break"

    def _launch_selected(self, event=None):
        self._launch_choice(self.selected_index)
        return "break"

    def _launch_choice(self, index):
        self.selected_index = index
        app = self.app
        app.return_to_game_menu = lambda app=app: launch_game_menu(app)

        game_name = self.GAME_CHOICES[index]
        if game_name == "Solitaire":
            app.root.geometry("900x600")
            app.set_single_tool(Solitaire)
        elif game_name == "Blackjack":
            if __package__:
                from .TKBlackjack import launch_blackjack
            else:
                from TKBlackjack import launch_blackjack
            launch_blackjack(app)
        else:
            raise ValueError(f"Unknown game choice: {game_name}")


    """
    def on_run(self, inputs: dict):
        # 3. Drop in your backend logic!
        # inputs is automatically a clean dict: {'username': '...', 'mode': '...', 'file_path': '...'}

        self.console.write_heading("Starting Task")
        self.console.write_line(
            f"Running mode {inputs['mode']} on {inputs['file_path']}..."
        )
        inputs['threads'] = 20
        self.threads.set(20)
        inputs['mode'] = "Slower" 
        
        Reading everything at once (e.g., in a submit or action callback)
            data = self.form.get_values()
            user = data["username"]
         Or updating from a dictionary or loaded config
            self.form.set_values({"username": "Alice"})
        
        self.form.set_values({'mode': "Slower"})
        inputs['username'] = "Gordon"
        self.namebox.set("Gordon")
        self.console.write_line(f"Updated inputs: {inputs}")
        self.set_status("Task completed successfully!")
    """


def launch_game_menu(app: QuickApp):
    """Display the card-game launcher inside an existing QuickApp."""
    app.root.title("TK Solitaire")
    app.root.geometry("900x600")
    return app.set_single_tool(GameMenu)


if __name__ == "__main__":
    app = QuickApp(title="TK Solitaire", size=(900, 600), theme="Dark Obsidian")
    launch_game_menu(app)
    app.run()