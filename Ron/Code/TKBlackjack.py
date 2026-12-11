"""
QuickTk Showcase Example 11: Professional Multi-Hand Blackjack on Canvas
========================================================================
This program is an educational masterclass demonstrating how to fully utilize
the Tkinter Canvas in QuickTk for rich desktop graphical applications:

  1. Canvas Text Rendering:
     - Anchoring, fonts, multi-line formatting, and dynamic text updates.
     - Drop-shadow text styling for high-contrast legibility over patterned felt.
     - Tag-based coordinate manipulation and text bounding boxes.

  2. Adding & Displaying PNG Images:
     - Loading, cropping, and alpha-compositing transparent RGBA PNG images.
     - Dynamic scaling with PIL LANCZOS anti-aliased interpolation.
     - Image caching and lifecycle management to prevent Python garbage collection.
     - Fallback dynamic card renderer for missing assets.

  3. Graphic Placement & Coordinate Geometry:
     - Multi-station casino table geometry (Dealer area, 6-Deck Shoe, Discard tray).
     - 4-Hand curved player layout with geometric arc spacing.
     - 3D isometric chip stacks with staggered vertical offsets.
     - In-station Sub-Hand splitting: splitting a matching pair into Hand A & B right at that station.
     - Central Felt Chip Exchange Area: dedicated zone to exchange / break down chips.

  4. Mouse Event Handling & Interactive Drag-and-Drop:
     - Cursor feedback (<Motion>) with hover glows and state tracking.
     - Picking up single chips or mini-stacks (<Button-1> / Shift-Click).
     - Real-time delta motion dragging (<B1-Motion>) with smooth ghost followers.
     - Target zone snapping and collision testing (<ButtonRelease-1>).
     - Double-click shortcuts (<Double-Button-1>) for fast betting.
     - Right-click (<Button-3>) shortcuts for instant chip breakdown in the rack.

  5. Fluid 60fps Animation Engine:
     - Non-blocking delta-time scheduling using canvas.after().
     - Card flight along curved 3D Bezier trajectories.
     - Visible face-down card twirling (pre-rendered multi-angle rotation frames).
     - 3D horizontal card flip transforms upon landing.
     - Animated deck riffle shuffle and cut sequence.
     - Animated chip sweeps from banker to player and vice-versa.

Blackjack Game Rules Implemented:
  - Multi-hand betting: play up to 4 simultaneous stations.
  - In-Place Splitting: when dealt a pair (e.g. 4-4, 8-8), splits that hand into two independent
    sub-hands (Hand A & Hand B), wagers an additional matching bet, deals replacement cards,
    and plays Hand A to completion (hit/stand) before moving to Hand B!
  - Casino Insurance & Even Money: offered whenever the dealer's upcard is an Ace.
    Players can wager up to 50% of the hand bet. Pays 2 to 1 if the dealer has Blackjack!
  - Chip Exchange (Change & Color Up):
    - Drag a 10K chip to the center to get two 5K chips.
    - Drag 5x 10K chips ($50,000) to the center to get ten 5K chips!
    - Drag two 5K chips to the center (or to Casino Bank) to get one 10K chip!
    - Drag 5K chip to get five 1K chips; drag 1K chip to get two $500 chips.
    - Right-click any chip in the rack to instantly break it down.
  - Starting bankroll: $100,000 in casino chips.
  - Denominations: $500, $1,000, $5,000, $10,000, $25,000, $100,000.
  - Realistic Chip Collection & Doubling:
    - Losing hands have their chips collected by the house, leaving a blank circle (0k).
    - Winning hands have their showing chips doubled (e.g. 1k bet shows 2k chips).
    - Chips cannot be reused for free in subsequent rounds.
  - Standard Casino Rules: Dealer must hit on <= 16, must stand on >= 17.
  - Full player options: Hit, Stand, Double Down (2x), Split Pairs, Late Surrender, Insurance.
  - Payouts: Natural Blackjack (3:2), Standard Win (1:1), Push (Tie, bet returned).
"""

import os
import sys
import math
import random
import threading
from typing import Dict, List, Optional, Tuple, Any

import tkinter as tk
from tkinter import ttk, messagebox
from PIL import Image, ImageTk, ImageDraw, ImageFont

# Optional Windows audio support
try:
    import winsound
except ImportError:
    winsound = None

# Add parent directories to sys.path to import quick_tk
BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SCRATCH_DIR = os.path.dirname(BASE_DIR)
if SCRATCH_DIR not in sys.path:
    sys.path.insert(0, SCRATCH_DIR)
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from quick_tk import QuickApp, ToolView
from card_game_logic import show_rules

BLACKJACK_RULES = """
GOAL: Beat the dealer by getting closer to 21 without going over.

CARD VALUES: 2-10 count face value, Jack/Queen/King count 10, an Ace counts 11
or 1 (whichever helps). Played from a 6-deck shoe, reshuffled at the cut card.

BETTING:
- You start with $100,000 in chips. Drag chips onto up to 4 betting circles to
  play that many hands at once (double-click a chip for a quick bet).
- Clear Bets takes them back; Rebet repeats the last round's bets.
- Then press DEAL.

YOUR CHOICES (on each hand, in turn):
- HIT: take another card.   STAND: keep what you have.
- DOUBLE: on your first 2 cards, double the bet and take exactly one more card.
- SPLIT: a pair (or two 10-value cards) splits into Hand A and Hand B, with a
  matching second bet. Play Hand A, then Hand B. Split hands can't be re-split.
- SURRENDER: on your first 2 cards, give up the hand and get half the bet back.

INSURANCE: When the dealer shows an Ace you may take insurance (half your bet).
It pays 2 to 1 if the dealer has Blackjack. PASS INSURANCE declines it.

DEALER: Draws to 16 and stands on all 17s.

PAYOUTS:
- Blackjack (Ace + 10-value card in your first 2 cards): 3 to 2.
- Win: 1 to 1.   Push (tie): your bet comes back.   Bust (over 21): you lose.

CHIPS: Drag a chip to the centre exchange area to break it into smaller chips,
or two $5K chips to colour up into a $10K. Right-click a chip in the rack to
break it down instantly. Reset $100K starts your bankroll over.
"""


# ==============================================================================
# 1. CONSTANTS & CONFIGURATION
# ==============================================================================
CANVAS_WIDTH = 1220
CANVAS_HEIGHT = 770

CARD_WIDTH = 74
CARD_HEIGHT = 104

# Card Deck path relative to project structure
#DECK_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "CardDeck"))
DECK_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "CardDeck"))
# Chip Denominations: Value -> (Label, BaseColor, StripeColor, TextColor, InlayColor)
CHIP_CONFIG: Dict[int, Dict[str, Any]] = {
    500: {
        "label": "$500",
        "base": (120, 50, 155),       # Royal Purple
        "stripe": (255, 255, 255),    # White
        "text": (120, 50, 155),
        "inlay": (255, 255, 255),
    },
    1000: {
        "label": "$1K",
        "base": (218, 165, 32),       # Vegas Gold
        "stripe": (30, 30, 30),       # Black
        "text": (30, 30, 30),
        "inlay": (255, 255, 255),
    },
    5000: {
        "label": "$5K",
        "base": (139, 58, 30),        # Chocolate Brown
        "stripe": (255, 255, 255),    # White
        "text": (139, 58, 30),
        "inlay": (255, 255, 255),
    },
    10000: {
        "label": "$10K",
        "base": (230, 95, 20),        # Vibrant Orange
        "stripe": (35, 80, 175),      # Blue
        "text": (230, 95, 20),
        "inlay": (255, 255, 255),
    },
    25000: {
        "label": "$25K",
        "base": (22, 135, 65),        # High-Roller Green
        "stripe": (250, 210, 50),     # Gold
        "text": (22, 135, 65),
        "inlay": (255, 255, 255),
    },
    100000: {
        "label": "$100K",
        "base": (25, 28, 38),         # Onyx Black
        "stripe": (0, 235, 255),      # Cyan
        "text": (25, 28, 38),
        "inlay": (255, 215, 0),       # Gold Inlay
    },
}

DENOMINATIONS = [500, 1000, 5000, 10000, 25000, 100000]

# Sound state
SOUND_ENABLED = True


def play_sound_fx(fx_type: str):
    """Plays non-blocking sound effects on Windows if available."""
    if not SOUND_ENABLED or winsound is None:
        return

    def _worker():
        try:
            if fx_type == "chip":
                winsound.Beep(850, 25)
            elif fx_type == "card":
                winsound.Beep(1200, 20)
            elif fx_type == "deal":
                winsound.Beep(950, 18)
            elif fx_type == "win":
                winsound.Beep(880, 70)
                winsound.Beep(1175, 120)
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


# ==============================================================================
# 2. DATA MODELS: CARD, DECK, SUBHAND, PLAYER STATION
# ==============================================================================
class Card:
    """Represents a standard playing card."""
    SUITS = ["Clubs", "Diamonds", "Hearts", "Spades"]
    RANKS = ["2", "3", "4", "5", "6", "7", "8", "9", "10", "Jack", "Queen", "King", "Ace"]

    def __init__(self, rank: str, suit: str):
        self.rank = rank
        self.suit = suit
        self.filename = f"{rank}_of_{suit}.png"

        if rank in ["Jack", "Queen", "King"]:
            self.value = 10
        elif rank == "Ace":
            self.value = 11
        else:
            self.value = int(rank)

    @property
    def is_ace(self) -> bool:
        return self.rank == "Ace"

    def __repr__(self) -> str:
        return f"{self.rank} of {self.suit}"


class Deck:
    """A standard 6-deck casino shoe (312 cards) with cut card penetration."""

    def __init__(self, num_decks: int = 6):
        self.num_decks = num_decks
        self.cards: List[Card] = []
        self.cut_card_index: int = 0
        self.reset_and_shuffle()

    def reset_and_shuffle(self):
        """Builds a fresh shoe and places the cut card at ~75% penetration."""
        self.cards = []
        for _ in range(self.num_decks):
            for suit in Card.SUITS:
                for rank in Card.RANKS:
                    self.cards.append(Card(rank, suit))
        random.shuffle(self.cards)
        self.cut_card_index = int(len(self.cards) * random.uniform(0.70, 0.80))

    def deal_card(self) -> Optional[Card]:
        """Deals one card from the top of the shoe."""
        if not self.cards:
            self.reset_and_shuffle()
        return self.cards.pop()

    @property
    def remaining(self) -> int:
        return len(self.cards)

    @property
    def needs_shuffle(self) -> bool:
        return len(self.cards) <= (len(self.cards) * self.num_decks * 52 - self.cut_card_index)


class SubHand:
    """
    Represents an individual playable hand at a player station.
    If a station splits, it will have SubHand 0 and SubHand 1.
    """

    def __init__(self, station_idx: int, sub_idx: int, bet: int = 0, chips: Optional[List[int]] = None):
        self.station_idx = station_idx
        self.sub_idx = sub_idx  # 0 or 1
        self.cards: List[Card] = []
        self.bet: int = bet
        self.chips: List[int] = list(chips or [])
        self.is_standing: bool = False
        self.is_doubled: bool = False
        self.is_surrendered: bool = False
        self.is_split_hand: bool = False
        self.payout_result: str = ""  # "WIN", "BLACKJACK", "LOSS", "PUSH", "SURRENDER"

    def add_card(self, card: Card):
        self.cards.append(card)

    def calculate_score(self) -> Tuple[int, bool]:
        """Returns (score, is_soft)."""
        score = 0
        aces = 0
        for card in self.cards:
            if card.is_ace:
                aces += 1
                score += 11
            else:
                score += card.value

        while score > 21 and aces > 0:
            score -= 10
            aces -= 1

        is_soft = (aces > 0)
        return score, is_soft

    @property
    def score(self) -> int:
        return self.calculate_score()[0]

    @property
    def is_soft(self) -> bool:
        return self.calculate_score()[1]

    @property
    def is_busted(self) -> bool:
        return self.score > 21

    @property
    def is_blackjack(self) -> bool:
        return len(self.cards) == 2 and self.score == 21 and not self.is_split_hand

    @property
    def can_split(self) -> bool:
        return (
            len(self.cards) == 2
            and not self.is_split_hand
            and not self.is_standing
            and (self.cards[0].rank == self.cards[1].rank or self.cards[0].value == self.cards[1].value)
        )

    @property
    def can_double(self) -> bool:
        return len(self.cards) == 2 and not self.is_standing and not self.is_doubled

    @property
    def can_surrender(self) -> bool:
        return len(self.cards) == 2 and not self.is_standing and not self.is_doubled and not self.is_split_hand


class PlayerStation:
    """
    Represents one of the 4 physical stations on the table.
    Can contain 1 hand normally, or 2 sub-hands if the player split their pair.
    """

    def __init__(self, station_id: int):
        self.station_id = station_id
        self.sub_hands: List[SubHand] = [SubHand(station_id, 0, 0, [])]
        self.insurance_bet: int = 0
        self.insurance_profit: int = 0
        self.is_settled: bool = False

    def clear(self, keep_bet: bool = False):
        """Resets this station back to a single clean hand."""
        orig_bet = self.sub_hands[0].bet if keep_bet else 0
        orig_chips = list(self.sub_hands[0].chips) if keep_bet else []
        self.sub_hands = [SubHand(self.station_id, 0, orig_bet, orig_chips)]
        self.insurance_bet = 0
        self.insurance_profit = 0
        self.is_settled = False

    @property
    def is_split(self) -> bool:
        return len(self.sub_hands) > 1

    @property
    def primary_hand(self) -> SubHand:
        return self.sub_hands[0]

    @property
    def bet(self) -> int:
        return sum(h.bet for h in self.sub_hands)

    @property
    def chips(self) -> List[int]:
        res: List[int] = []
        for h in self.sub_hands:
            res.extend(h.chips)
        return res


class DealerHand:
    """Represents the dealer's hand."""

    def __init__(self):
        self.cards: List[Card] = []
        self.hole_card_hidden: bool = True

    def clear(self):
        self.cards.clear()
        self.hole_card_hidden = True

    def add_card(self, card: Card):
        self.cards.append(card)

    def calculate_score(self, visible_only: bool = False) -> Tuple[int, bool]:
        cards_to_count = self.cards[:1] if (visible_only and self.hole_card_hidden and len(self.cards) > 1) else self.cards
        score = 0
        aces = 0
        for card in cards_to_count:
            if card.is_ace:
                aces += 1
                score += 11
            else:
                score += card.value

        while score > 21 and aces > 0:
            score -= 10
            aces -= 1

        return score, (aces > 0)

    @property
    def score(self) -> int:
        return self.calculate_score(visible_only=False)[0]

    @property
    def visible_score(self) -> int:
        return self.calculate_score(visible_only=True)[0]

    @property
    def is_busted(self) -> bool:
        return self.score > 21

    @property
    def is_blackjack(self) -> bool:
        return len(self.cards) == 2 and self.score == 21


# ==============================================================================
# 3. ASSET MANAGER: IMAGES, ROTATIONS, FLIPS & CHIP TEXTURES
# ==============================================================================
class AssetManager:
    """
    Manages loading, pre-scaling, rotating, and caching of playing cards and
    poker chip graphics. Guarantees Tkinter PhotoImage references are retained.
    """

    def __init__(self):
        self._raw_cards: Dict[str, Image.Image] = {}
        self._scaled_cards: Dict[str, Image.Image] = {}
        self.photo_cards: Dict[str, ImageTk.PhotoImage] = {}
        self.card_back: Optional[Image.Image] = None
        self.photo_card_back: Optional[ImageTk.PhotoImage] = None

        self.card_back_rotations: List[ImageTk.PhotoImage] = []
        self.chip_photos: Dict[int, ImageTk.PhotoImage] = {}
        self.chip_ghost_photos: Dict[int, ImageTk.PhotoImage] = {}
        self._img_refs: Dict[str, Any] = {}

        self._load_and_prepare_assets()

    def _load_and_prepare_assets(self):
        """Loads and pre-renders all graphical assets."""
        back_path = os.path.join(DECK_DIR, "Card_back_blue.png")
        if not os.path.exists(back_path):
            back_path = os.path.join(DECK_DIR, "Card_back_red.png")

        if os.path.exists(back_path):
            self.card_back = Image.open(back_path).convert("RGBA").resize((CARD_WIDTH, CARD_HEIGHT), Image.Resampling.LANCZOS)
        else:
            self.card_back = self._generate_fallback_back()

        self.photo_card_back = ImageTk.PhotoImage(self.card_back)
        self._img_refs["card_back"] = self.photo_card_back

        for angle in range(0, 360, 15):
            rot = self.card_back.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True)
            p = ImageTk.PhotoImage(rot)
            self.card_back_rotations.append(p)
            self._img_refs[f"rot_{angle}"] = p

        for suit in Card.SUITS:
            for rank in Card.RANKS:
                fn = f"{rank}_of_{suit}.png"
                path = os.path.join(DECK_DIR, fn)
                if os.path.exists(path):
                    im = Image.open(path).convert("RGBA").resize((CARD_WIDTH, CARD_HEIGHT), Image.Resampling.LANCZOS)
                else:
                    im = self._generate_fallback_face(rank, suit)

                self._scaled_cards[fn] = im
                photo = ImageTk.PhotoImage(im)
                self.photo_cards[fn] = photo
                self._img_refs[fn] = photo

        for denom, cfg in CHIP_CONFIG.items():
            chip_img = self._render_poker_chip(denom, cfg, size=46)
            photo = ImageTk.PhotoImage(chip_img)
            self.chip_photos[denom] = photo
            self._img_refs[f"chip_{denom}"] = photo

            ghost_img = chip_img.copy()
            alpha = ghost_img.split()[3].point(lambda p: int(p * 0.85))
            ghost_img.putalpha(alpha)
            ghost_photo = ImageTk.PhotoImage(ghost_img)
            self.chip_ghost_photos[denom] = ghost_photo
            self._img_refs[f"ghost_{denom}"] = ghost_photo

    def get_card_photo(self, filename: str) -> ImageTk.PhotoImage:
        return self.photo_cards.get(filename, self.photo_card_back)

    def get_flip_frame(self, filename: str, progress: float) -> ImageTk.PhotoImage:
        """Calculates a 3D horizontal card flip transform (0.0 to 1.0)."""
        if progress < 0.5:
            scale = math.cos(progress * math.pi)
            target_w = max(2, int(CARD_WIDTH * scale))
            im = self.card_back.resize((target_w, CARD_HEIGHT), Image.Resampling.BILINEAR)
        else:
            scale = math.sin((progress - 0.5) * math.pi)
            target_w = max(2, int(CARD_WIDTH * scale))
            face_raw = self._scaled_cards.get(filename, self.card_back)
            im = face_raw.resize((target_w, CARD_HEIGHT), Image.Resampling.BILINEAR)

        frame = Image.new("RGBA", (CARD_WIDTH, CARD_HEIGHT), (0, 0, 0, 0))
        offset_x = (CARD_WIDTH - target_w) // 2
        frame.paste(im, (offset_x, 0))
        return ImageTk.PhotoImage(frame)

    def _render_poker_chip(self, denom: int, cfg: Dict[str, Any], size: int = 46) -> Image.Image:
        """Creates a modern 3D casino poker chip with edge notches, ring inlays, and denomination text."""
        im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)

        # 1. Soft Drop Shadow
        d.ellipse([2, 4, size - 2, size], fill=(0, 0, 0, 95))

        # 2. Outer Rim & Base
        base_color = cfg["base"]
        stripe_color = cfg["stripe"]
        d.ellipse([1, 1, size - 3, size - 3], fill=base_color, outline=(255, 255, 255, 160), width=1)

        # 3. Outer Edge Stripes
        for i in range(8):
            ang = i * (2 * math.pi / 8)
            cx, cy = (size - 2) / 2, (size - 2) / 2
            r_out = (size - 3) / 2
            r_in = r_out - 6
            x1 = cx + math.cos(ang) * r_out
            y1 = cy + math.sin(ang) * r_out
            x2 = cx + math.cos(ang) * r_in
            y2 = cy + math.sin(ang) * r_in
            d.line([(x1, y1), (x2, y2)], fill=stripe_color, width=3)

        # 4. Inner dashed border
        d.ellipse([8, 8, size - 10, size - 10], outline=(255, 255, 255, 110), width=1)

        # 5. Center Core Inlay
        inlay_col = cfg.get("inlay", (255, 255, 255))
        d.ellipse([12, 12, size - 14, size - 14], fill=inlay_col, outline=base_color, width=1)

        # 6. Denomination Text
        label = cfg["label"]
        txt_col = cfg["text"]
        try:
            font = ImageFont.truetype("arialbd.ttf", 10 if len(label) <= 4 else 8)
        except Exception:
            font = ImageFont.load_default()

        bbox = d.textbbox((0, 0), label, font=font)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        tx = (size - 2 - tw) / 2
        ty = (size - 2 - th) / 2 - 1
        d.text((tx, ty), label, fill=txt_col, font=font)

        return im

    def _generate_fallback_back(self) -> Image.Image:
        im = Image.new("RGBA", (CARD_WIDTH, CARD_HEIGHT), (25, 45, 110, 255))
        d = ImageDraw.Draw(im)
        d.rectangle([3, 3, CARD_WIDTH - 4, CARD_HEIGHT - 4], outline=(255, 255, 255, 230), width=2)
        for y in range(8, CARD_HEIGHT - 8, 8):
            d.line([(8, y), (CARD_WIDTH - 8, y + 6)], fill=(50, 85, 180, 180), width=1)
        return im

    def _generate_fallback_face(self, rank: str, suit: str) -> Image.Image:
        im = Image.new("RGBA", (CARD_WIDTH, CARD_HEIGHT), (255, 255, 255, 255))
        d = ImageDraw.Draw(im)
        d.rectangle([0, 0, CARD_WIDTH - 1, CARD_HEIGHT - 1], outline=(180, 180, 180, 255), width=1)
        is_red = suit in ["Hearts", "Diamonds"]
        col = (215, 25, 30) if is_red else (20, 20, 25)
        try:
            font = ImageFont.truetype("arialbd.ttf", 12)
        except Exception:
            font = ImageFont.load_default()
        d.text((6, 5), rank, fill=col, font=font)
        d.text((CARD_WIDTH - 18, CARD_HEIGHT - 20), rank, fill=col, font=font)
        return im


# ==============================================================================
# 4. GAME ENGINE & CONTROLLER
# ==============================================================================
class BlackjackGameEngine:
    """Encapsulates all casino Blackjack rules, scoring, and state machine transitions."""

    STATE_BETTING = "BETTING"
    STATE_SHUFFLING = "SHUFFLING"
    STATE_DEALING = "DEALING"
    STATE_INSURANCE = "INSURANCE"
    STATE_PLAYER_TURN = "PLAYER_TURN"
    STATE_DEALER_TURN = "DEALER_TURN"
    STATE_SETTLING = "SETTLING"

    def __init__(self, initial_bankroll: int = 100000):
        self.initial_bankroll = initial_bankroll
        self.bankroll = initial_bankroll
        self.deck = Deck(num_decks=6)

        self.stations: List[PlayerStation] = [PlayerStation(i) for i in range(4)]
        self.dealer_hand = DealerHand()

        self.state = self.STATE_BETTING
        self.active_turn_target: Tuple[int, int] = (0, 0)
        self.last_round_bets: Dict[int, List[int]] = {}

        self.player_chips: Dict[int, int] = {}
        self.reset_player_chip_breakdown()

    def reset_player_chip_breakdown(self):
        """Builds an authentic starter chip rack from the player bankroll."""
        self.player_chips = {denom: 0 for denom in DENOMINATIONS}
        rem = self.bankroll

        distribution = [
            (25000, 2),
            (10000, 3),
            (5000, 2),
            (1000, 8),
            (500, 4),
        ]
        for denom, target_count in distribution:
            if rem >= denom * target_count:
                self.player_chips[denom] = target_count
                rem -= denom * target_count

        for denom in reversed(DENOMINATIONS):
            if rem >= denom:
                count = rem // denom
                self.player_chips[denom] += count
                rem -= count * denom

    def add_to_bankroll(self, amount: int):
        self.bankroll += amount
        rem = amount
        for denom in reversed(DENOMINATIONS):
            if rem >= denom:
                count = rem // denom
                self.player_chips[denom] += count
                rem -= count * denom

    def deduct_chips(self, denom: int, count: int = 1) -> bool:
        """Deducts specific chips from player inventory."""
        if self.player_chips.get(denom, 0) >= count:
            self.player_chips[denom] -= count
            self.bankroll -= denom * count
            return True

        total_needed = denom * count
        if self.bankroll >= total_needed:
            self.bankroll -= total_needed
            self.rebalance_chip_inventory()
            return True
        return False

    def rebalance_chip_inventory(self):
        """Re-synthesizes chip stacks to match total current bankroll."""
        rem = self.bankroll
        self.player_chips = {d: 0 for d in DENOMINATIONS}
        for denom in reversed(DENOMINATIONS):
            if rem >= denom:
                c = rem // denom
                self.player_chips[denom] = c
                rem -= c * denom

    # --------------------------------------------------------------------------
    # Chip Exchange & Change Engine (Color Down & Color Up)
    # --------------------------------------------------------------------------
    def exchange_chips_breakdown(self, denom: int, count: int) -> Tuple[bool, str]:
        """
        Breaks down larger chips into smaller denominations (Color Down / Change).
        For example:
          - 1x $10,000 -> 2x $5,000
          - 5x $10,000 ($50,000) -> 10x $5,000
          - 1x $100,000 -> 4x $25,000
          - 1x $25,000 -> 2x $10,000 + 1x $5,000
          - 1x $5,000 -> 5x $1,000
          - 1x $1,000 -> 2x $500
        """
        if self.player_chips.get(denom, 0) < count:
            return False, "Not enough chips to exchange."

        breakdown_map: Dict[int, List[Tuple[int, int]]] = {
            100000: [(25000, 4)],
            25000: [(10000, 2), (5000, 1)],
            10000: [(5000, 2)],
            5000: [(1000, 5)],
            1000: [(500, 2)],
        }

        if denom not in breakdown_map:
            return False, "$500 is the minimum table chip. Drop two $500 chips to color up into $1K."

        # Deduct original chips
        self.player_chips[denom] -= count

        desc_parts = []
        for target_denom, factor in breakdown_map[denom]:
            added_count = factor * count
            self.player_chips[target_denom] = self.player_chips.get(target_denom, 0) + added_count
            cfg = CHIP_CONFIG[target_denom]
            desc_parts.append(f"{added_count}x {cfg['label']}")

        orig_cfg = CHIP_CONFIG[denom]
        total_val = denom * count
        return True, f"Dealer changed {count}x {orig_cfg['label']} (${total_val:,}) into {' and '.join(desc_parts)}."

    def exchange_chips_combine(self, denom: int, count: int) -> Tuple[bool, str]:
        """
        Combines smaller chips into higher denominations (Color Up).
        For example:
          - 2x $5,000 -> 1x $10,000
          - 2x $500 -> 1x $1,000
          - 5x $1,000 -> 1x $5,000
        """
        if self.player_chips.get(denom, 0) < count:
            return False, "Not enough chips to color up."

        total_val = denom * count
        higher_denoms = [d for d in DENOMINATIONS if d > denom]
        if not higher_denoms:
            return False, "Already highest denomination ($100,000)."

        for target_denom in reversed(higher_denoms):
            if total_val >= target_denom:
                num_target = total_val // target_denom
                remainder = total_val % target_denom

                self.player_chips[denom] -= count
                self.player_chips[target_denom] = self.player_chips.get(target_denom, 0) + num_target
                if remainder > 0:
                    rem_count = remainder // denom
                    self.player_chips[denom] += rem_count

                orig_cfg = CHIP_CONFIG[denom]
                target_cfg = CHIP_CONFIG[target_denom]
                return True, f"Dealer colored up {count}x {orig_cfg['label']} into {num_target}x {target_cfg['label']}."

        return False, f"Need at least ${higher_denoms[0]:,} to color up into higher chips."

    def get_exchange_preview(self, denom: int, count: int, prefer_combine: bool = False) -> str:
        """Returns the dynamic hover preview text for the on-table exchange area."""
        orig_lbl = CHIP_CONFIG[denom]["label"]
        tot_val = denom * count

        if prefer_combine or (denom == 5000 and count % 2 == 0) or (denom == 500 and count % 2 == 0) or (denom == 1000 and count >= 5 and count % 5 == 0):
            if denom == 5000 and count % 2 == 0:
                return f"COLOR UP: {count}x $5K → {count // 2}x $10K"
            elif denom == 500 and count % 2 == 0:
                return f"COLOR UP: {count}x $500 → {count // 2}x $1K"
            elif denom == 1000 and count >= 5 and count % 5 == 0:
                return f"COLOR UP: {count}x $1K → {count // 5}x $5K"

        if denom == 10000:
            return f"CHANGE: {count}x $10K (${tot_val:,}) → {count * 2}x $5K"
        elif denom == 5000:
            return f"CHANGE: {count}x $5K (${tot_val:,}) → {count * 5}x $1K"
        elif denom == 1000:
            return f"CHANGE: {count}x $1K (${tot_val:,}) → {count * 2}x $500"
        elif denom == 25000:
            return f"CHANGE: {count}x $25K → {count * 2}x $10K + {count}x $5K"
        elif denom == 100000:
            return f"CHANGE: {count}x $100K → {count * 4}x $25K"
        elif denom == 500:
            return "$500 is minimum chip. Drag 2x $500 to color up"
        return f"Exchange {count}x {orig_lbl}"

    # --------------------------------------------------------------------------
    # Betting & Station Control
    # --------------------------------------------------------------------------
    def clear_settled_bets_if_any(self):
        """Clears any settled winning/pushing visual chips from previous round so they are not reused for free."""
        has_settled = any(st.is_settled for st in self.stations)
        if has_settled:
            for st in self.stations:
                st.clear(keep_bet=False)

    def place_bet(self, station_idx: int, denom: int, count: int = 1) -> bool:
        """Places chips onto a specific station's primary betting spot."""
        if self.state != self.STATE_BETTING:
            return False

        self.clear_settled_bets_if_any()

        total_amount = denom * count
        if self.bankroll < total_amount:
            return False

        if not self.deduct_chips(denom, count):
            return False

        st = self.stations[station_idx]
        primary = st.primary_hand
        primary.bet += total_amount
        for _ in range(count):
            primary.chips.append(denom)
        st.is_settled = False
        return True

    def remove_bet_chips(self, station_idx: int, count: Optional[int] = None) -> int:
        """Refunds chips from a station's betting pool back to the player bankroll."""
        if self.state != self.STATE_BETTING:
            return 0

        st = self.stations[station_idx]
        primary = st.primary_hand
        if not primary.chips:
            return 0

        if count is None or count >= len(primary.chips):
            refund_amount = primary.bet
            for denom in primary.chips:
                self.player_chips[denom] = self.player_chips.get(denom, 0) + 1
            self.bankroll += refund_amount
            st.clear(keep_bet=False)
            return refund_amount
        else:
            refund_amount = 0
            for _ in range(count):
                if primary.chips:
                    denom = primary.chips.pop()
                    primary.bet -= denom
                    refund_amount += denom
                    self.player_chips[denom] = self.player_chips.get(denom, 0) + 1
            self.bankroll += refund_amount
            return refund_amount

    def clear_all_bets(self):
        """Clears all betting spots and refunds all chips to bankroll."""
        if self.state != self.STATE_BETTING:
            return
        for i in range(4):
            self.remove_bet_chips(i)

    def rebet_previous(self) -> bool:
        """Restores previous round's bets if bankroll permits."""
        if self.state != self.STATE_BETTING or not self.last_round_bets:
            return False

        # Settled payout chips are already credited; clear them before refunding new bets.
        self.clear_settled_bets_if_any()
        self.clear_all_bets()

        total_req = sum(sum(chips) for chips in self.last_round_bets.values())
        if self.bankroll < total_req:
            return False

        for st_idx, chips in self.last_round_bets.items():
            for denom in chips:
                self.place_bet(st_idx, denom, 1)
        return True

    @property
    def active_stations(self) -> List[PlayerStation]:
        return [st for st in self.stations if st.bet > 0 and not st.is_settled]

    @property
    def total_active_bets(self) -> int:
        return sum(st.bet for st in self.active_stations)

    def get_current_subhand(self) -> Optional[SubHand]:
        st_idx, sub_idx = self.active_turn_target
        if 0 <= st_idx < len(self.stations):
            st = self.stations[st_idx]
            if 0 <= sub_idx < len(st.sub_hands):
                return st.sub_hands[sub_idx]
        return None


# ==============================================================================
# 5. BLACKJACK CANVAS COMPONENT (GRAPHICS, RENDERING & DRAG-AND-DROP)
# ==============================================================================
class BlackjackCanvas(tk.Canvas):
    """
    The central visual workstation: handles table rendering, in-station split display,
    center chip exchange zone, 3D chip stacks, drag-and-drop mechanics, and 60fps animations.
    """

    def __init__(self, parent: tk.Widget, engine: BlackjackGameEngine, assets: AssetManager, tool_view: "BlackjackCanvasTool", **kwargs):
        super().__init__(parent, width=CANVAS_WIDTH, height=CANVAS_HEIGHT, bg="#0d472a", highlightthickness=0, **kwargs)
        self.engine = engine
        self.assets = assets
        self.tool_view = tool_view

        self.station_coords = [
            (230, 480),   # Station 1
            (470, 505),   # Station 2
            (750, 505),   # Station 3
            (990, 480),   # Station 4
        ]

        self.chip_bay_coords: Dict[int, Tuple[int, int]] = {
            500: (330, 700),
            1000: (430, 700),
            5000: (530, 700),
            10000: (630, 700),
            25000: (730, 700),
            100000: (830, 700),
        }

        self.shoe_pos = (1110, 85)
        self.discard_pos = (110, 85)
        self.dealer_pos = (610, 135)

        self.drag_mode = "single"
        self.drag_data: Optional[Dict[str, Any]] = None
        self.hovered_spot: Optional[int] = None
        self.hovered_chip_denom: Optional[int] = None
        self.hovered_exchange: bool = False
        self.hovered_bank: bool = False
        self.exchange_preview_text: str = ""

        self.anim_in_progress = False

        self._bind_mouse_events()
        self.render_all()

    def _bind_mouse_events(self):
        """Binds all mouse interaction handlers."""
        self.bind("<Motion>", self._on_mouse_hover)
        self.bind("<Button-1>", self._on_mouse_down)
        self.bind("<B1-Motion>", self._on_mouse_drag)
        self.bind("<ButtonRelease-1>", self._on_mouse_up)
        self.bind("<Double-Button-1>", self._on_mouse_double_click)
        self.bind("<Button-3>", self._on_mouse_right_click)

    # --------------------------------------------------------------------------
    # Master Render Pipeline
    # --------------------------------------------------------------------------
    def render_all(self):
        """Full redraw of the casino felt table."""
        self.delete("all")

        self._draw_felt_background()
        self._draw_banker_rack()
        self._draw_shoe_and_discard()
        self._draw_dealer_hand()
        self._draw_player_stations()
        self._draw_player_chip_tray()

        if self.drag_data:
            self._draw_drag_ghost()

    def _draw_felt_background(self):
        """Renders the rich velvet emerald felt, casino lettering, and Chip Exchange zone."""
        self.create_rectangle(0, 0, CANVAS_WIDTH, CANVAS_HEIGHT, fill="#0d472a", outline="")

        # Outer wooden table rail
        self.create_rectangle(0, 0, CANVAS_WIDTH, 14, fill="#2b170c", outline="")
        self.create_rectangle(0, CANVAS_HEIGHT - 14, CANVAS_WIDTH, CANVAS_HEIGHT, fill="#2b170c", outline="")
        self.create_rectangle(0, 0, 14, CANVAS_HEIGHT, fill="#2b170c", outline="")
        self.create_rectangle(CANVAS_WIDTH - 14, 0, CANVAS_WIDTH, CANVAS_HEIGHT, fill="#2b170c", outline="")

        # Classic semicircular blackjack table arc
        self.create_arc(
            80, -220, CANVAS_WIDTH - 80, 680,
            start=200, extent=140, style="arc",
            outline="#166d40", width=4
        )
        self.create_arc(
            170, -140, CANVAS_WIDTH - 170, 610,
            start=200, extent=140, style="arc",
            outline="#c5a059", width=2, dash=(6, 4)
        )

        # High-roller golden table banner with drop shadow
        banner_y = 265
        self.create_text(
            CANVAS_WIDTH // 2 + 1, banner_y + 1,
            text="BLACKJACK PAYS 3 TO 2",
            fill="#062816", font=("Segoe UI", 16, "bold")
        )
        self.create_text(
            CANVAS_WIDTH // 2, banner_y,
            text="BLACKJACK PAYS 3 TO 2",
            fill="#e5c158", font=("Segoe UI", 16, "bold")
        )

        # Dealer rules text
        self.create_text(
            CANVAS_WIDTH // 2, banner_y + 26,
            text="Dealer Must Draw to 16 and Stand on all 17s",
            fill="#a3d9b8", font=("Segoe UI", 11, "bold")
        )

        # Insurance Banner Line
        ins_glow = (self.engine.state == BlackjackGameEngine.STATE_INSURANCE)
        ins_color = "#ffd700" if ins_glow else "#e5c158"
        self.create_text(
            CANVAS_WIDTH // 2, banner_y + 46,
            text="★ INSURANCE PAYS 2 TO 1 ★",
            fill=ins_color, font=("Segoe UI", 10 if not ins_glow else 11, "bold")
        )

        # ----------------------------------------------------------------------
        # Central Felt Chip Exchange Area (Change & Color Up)
        # ----------------------------------------------------------------------
        ex_x1, ex_y1, ex_x2, ex_y2 = 450, 216, 770, 256
        is_hover_ex = getattr(self, "hovered_exchange", False)
        ex_outline = "#ffd700" if is_hover_ex else "#c5a059"
        ex_fill = "#145934" if is_hover_ex else "#0b3d24"
        ex_width = 3 if is_hover_ex else 1

        self.create_rectangle(
            ex_x1, ex_y1, ex_x2, ex_y2,
            outline=ex_outline, fill=ex_fill,
            dash=(4, 3) if not is_hover_ex else (), width=ex_width
        )

        if is_hover_ex and getattr(self, "exchange_preview_text", ""):
            self.create_text(CANVAS_WIDTH // 2, (ex_y1 + ex_y2) // 2, text=self.exchange_preview_text, fill="#ffd700", font=("Segoe UI", 10, "bold"))
        else:
            self.create_text(CANVAS_WIDTH // 2, ex_y1 + 11, text="⇄ CHIP EXCHANGE (CHANGE) ⇄", fill="#e5c158", font=("Segoe UI", 9, "bold"))
            self.create_text(CANVAS_WIDTH // 2, ex_y1 + 27, text="Drop 10K here for two 5K (or 50K for ten 5K) | Drop two 5K for 10K", fill="#8da394", font=("Segoe UI", 8))

    def _draw_banker_rack(self):
        """Renders the casino dealer chip tray in the top center with Color Up support."""
        bx1, by1 = 440, 24
        bx2, by2 = 780, 72

        is_hover_bank = getattr(self, "hovered_bank", False)
        rack_outline = "#ffd700" if is_hover_bank else "#3d4150"
        rack_width = 3 if is_hover_bank else 2

        self.create_rectangle(bx1, by1, bx2, by2, fill="#1a1c23", outline=rack_outline, width=rack_width)
        title_text = "CASINO BANK (COLOR UP)" if is_hover_bank else "CASINO BANK"
        title_col = "#ffd700" if is_hover_bank else "#8993a4"
        self.create_text(CANVAS_WIDTH // 2, by1 - 10, text=title_text, fill=title_col, font=("Segoe UI", 9, "bold"))

        denoms = DENOMINATIONS
        col_w = (bx2 - bx1) / len(denoms)
        for idx, denom in enumerate(denoms):
            cx = bx1 + idx * col_w + col_w / 2
            cy = by1 + (by2 - by1) / 2
            for offset in [-6, -3, 0]:
                self.create_image(cx, cy + offset, image=self.assets.chip_photos[denom])

    def _draw_shoe_and_discard(self):
        """Renders the 6-deck acrylic shoe and discard tray."""
        sx, sy = self.shoe_pos
        self.create_rectangle(sx - 48, sy - 40, sx + 48, sy + 40, fill="#1c2024", outline="#c5a059", width=2)
        for i in range(5):
            self.create_rectangle(sx - 40 + i * 2, sy - 30 + i * 2, sx + 36, sy + 30, fill="#2b313a", outline="#111")
        if self.assets.photo_card_back:
            self.create_image(sx, sy, image=self.assets.photo_card_back)

        rem = self.engine.deck.remaining
        self.create_text(sx, sy + 50, text=f"SHOE: {rem} CARDS", fill="#e0f8ff", font=("Segoe UI", 9, "bold"))

        dx, dy = self.discard_pos
        self.create_rectangle(dx - 45, dy - 38, dx + 45, dy + 38, fill="#18201a", outline="#3b4d40", width=2)
        self.create_text(dx, dy + 50, text="DISCARDS", fill="#8da394", font=("Segoe UI", 9, "bold"))

    def _draw_dealer_hand(self):
        """Renders the dealer's cards, hole card, and score badge."""
        dx, dy = self.dealer_pos
        self.create_text(dx, dy - 38, text="DEALER", fill="#ffffff", font=("Segoe UI", 12, "bold"))

        cards = self.engine.dealer_hand.cards
        if not cards:
            self.create_rectangle(dx - CARD_WIDTH // 2, dy - 18, dx + CARD_WIDTH // 2, dy + CARD_HEIGHT - 18, outline="#1f5835", dash=(4, 4), width=2)
            return

        start_x = dx - (len(cards) * 26) // 2
        for idx, card in enumerate(cards):
            cx = start_x + idx * 26
            cy = dy + 32

            if idx == 1 and self.engine.dealer_hand.hole_card_hidden and len(cards) > 1:
                self.create_image(cx, cy, image=self.assets.photo_card_back)
            else:
                self.create_image(cx, cy, image=self.assets.get_card_photo(card.filename))

        # Score Badge
        if self.engine.dealer_hand.hole_card_hidden and len(cards) > 1:
            score_text = f"Showing: {self.engine.dealer_hand.visible_score}"
        else:
            score, is_soft = self.engine.dealer_hand.calculate_score()
            if self.engine.dealer_hand.is_busted:
                score_text = f"BUST ({score})"
            elif self.engine.dealer_hand.is_blackjack:
                score_text = "BLACKJACK!"
            else:
                score_text = f"Score: {score}{' (Soft)' if is_soft else ''}"

        self._draw_pill_badge(dx, dy - 18, score_text, bg_color="#182b20", text_color="#ffd700")

    def _draw_player_stations(self):
        """Renders the 4 player stations. Handles both standard single hands and split hands."""
        for i, (bx, by) in enumerate(self.station_coords):
            st = self.engine.stations[i]
            is_hovered = (self.hovered_spot == i)

            # Station Title
            self.create_text(bx, by - 40, text=f"HAND {i + 1}", fill="#cdd6f4", font=("Segoe UI", 10, "bold"))

            if st.insurance_bet > 0:
                self.create_text(bx, by - 24, text=f"INSURED: ${st.insurance_bet:,}", fill="#ffd700", font=("Segoe UI", 8, "bold"))

            if not st.is_split:
                # ----------------- STANDARD SINGLE HAND -----------------
                hand = st.sub_hands[0]
                is_active = (self.engine.state == BlackjackGameEngine.STATE_PLAYER_TURN and self.engine.active_turn_target == (i, 0))

                r_x, r_y = 48, 26
                circle_outline = "#ffd700" if (is_active or is_hovered) else "#c5a059"
                circle_width = 3 if (is_active or is_hovered) else 2
                circle_fill = "#145934" if is_hovered else ""

                self.create_oval(
                    bx - r_x, by - r_y, bx + r_x, by + r_y,
                    outline=circle_outline, width=circle_width, fill=circle_fill,
                    tags=(f"hand_circle_{i}", "bet_circle")
                )
                self.create_oval(bx - r_x + 6, by - r_y + 4, bx + r_x - 6, by + r_y - 4, outline="#c5a059", dash=(3, 3), width=1)

                if is_active:
                    self.create_text(bx, by - 54, text="▼ YOUR TURN ▼", fill="#ffd700", font=("Segoe UI", 9, "bold"))

                if hand.chips:
                    self._draw_chip_stack(bx, by + 4, hand.chips)
                    self.create_text(bx, by + 34, text=f"${hand.bet:,}", fill="#ffd700", font=("Segoe UI", 11, "bold"))
                else:
                    self.create_text(bx, by + 32, text="[Drag Chip Here]", fill="#4e8c68", font=("Segoe UI", 9))

                if hand.cards:
                    card_y = by - 100
                    start_cx = bx - (len(hand.cards) * 22) // 2
                    for c_idx, card in enumerate(hand.cards):
                        cx = start_cx + c_idx * 22
                        self.create_image(cx, card_y, image=self.assets.get_card_photo(card.filename))

                    score, is_soft = hand.calculate_score()
                    if hand.is_busted:
                        badge_txt = f"BUST ({score})"
                        badge_bg, badge_fg = "#5a1818", "#ff8888"
                    elif hand.is_blackjack:
                        badge_txt = (
                            hand.payout_result
                            if "PUSH" in hand.payout_result
                            else "BLACKJACK! (3:2)"
                        )
                        badge_bg, badge_fg = "#184520", "#ffd700"
                    elif hand.is_surrendered:
                        badge_txt = "SURRENDERED"
                        badge_bg, badge_fg = "#2b2b38", "#aaaaaa"
                    elif hand.payout_result:
                        badge_txt = hand.payout_result
                        if "PUSH" in hand.payout_result or "WIN" in hand.payout_result:
                            badge_bg, badge_fg = "#184520", "#ffd700"
                        else:
                            badge_bg, badge_fg = "#4a1c1c", "#ff9999"
                    else:
                        badge_txt = f"{score}{' (Soft)' if is_soft else ''}"
                        badge_bg, badge_fg = "#1a3324", "#ffffff"

                    self._draw_pill_badge(bx, card_y - 62, badge_txt, bg_color=badge_bg, text_color=badge_fg)

            else:
                # ----------------- SPLIT HANDS (Hand A & Hand B) -----------------
                for sub_idx, sub_hand in enumerate(st.sub_hands):
                    offset_x = -48 if sub_idx == 0 else +48
                    sub_bx = bx + offset_x
                    is_active = (self.engine.state == BlackjackGameEngine.STATE_PLAYER_TURN and self.engine.active_turn_target == (i, sub_idx))

                    r_x, r_y = 36, 22
                    circle_outline = "#ffd700" if is_active else "#c5a059"
                    circle_width = 3 if is_active else 2

                    self.create_oval(
                        sub_bx - r_x, by - r_y, sub_bx + r_x, by + r_y,
                        outline=circle_outline, width=circle_width
                    )

                    label_char = "A" if sub_idx == 0 else "B"
                    if is_active:
                        self.create_text(sub_bx, by - 54, text=f"▼ HAND {label_char} ▼", fill="#ffd700", font=("Segoe UI", 8, "bold"))
                    else:
                        self.create_text(sub_bx, by - 36, text=f"Hand {label_char}", fill="#a6adc8", font=("Segoe UI", 8, "bold"))

                    if sub_hand.chips:
                        self._draw_chip_stack(sub_bx, by + 4, sub_hand.chips)
                        self.create_text(sub_bx, by + 32, text=f"${sub_hand.bet:,}", fill="#ffd700", font=("Segoe UI", 9, "bold"))

                    if sub_hand.cards:
                        card_y = by - 100
                        start_cx = sub_bx - (len(sub_hand.cards) * 18) // 2
                        for c_idx, card in enumerate(sub_hand.cards):
                            cx = start_cx + c_idx * 18
                            self.create_image(cx, card_y, image=self.assets.get_card_photo(card.filename))

                        score, is_soft = sub_hand.calculate_score()
                        if sub_hand.is_busted:
                            badge_txt = f"BUST ({score})"
                            badge_bg, badge_fg = "#5a1818", "#ff8888"
                        elif sub_hand.payout_result:
                            badge_txt = sub_hand.payout_result
                            if "PUSH" in sub_hand.payout_result or "WIN" in sub_hand.payout_result:
                                badge_bg, badge_fg = "#184520", "#ffd700"
                            else:
                                badge_bg, badge_fg = "#4a1c1c", "#ff9999"
                        else:
                            badge_txt = f"{score}{' (Soft)' if is_soft else ''}"
                            badge_bg, badge_fg = "#1a3324", "#ffffff"

                        self._draw_pill_badge(sub_bx, card_y - 62, badge_txt, bg_color=badge_bg, text_color=badge_fg)

    def _draw_player_chip_tray(self):
        """Renders the player's chip rack across the bottom rail with right-click change hints."""
        tray_y1, tray_y2 = 660, 755
        self.create_rectangle(14, tray_y1, CANVAS_WIDTH - 14, tray_y2, fill="#16181f", outline="#2c303c", width=2)

        # Bankroll HUD (Left Side)
        self.create_text(160, tray_y1 + 22, text="PLAYER BANKROLL", fill="#8993a4", font=("Segoe UI", 9, "bold"))
        self.create_text(160, tray_y1 + 52, text=f"${self.engine.bankroll:,}", fill="#ffd700", font=("Segoe UI", 18, "bold"))

        # Total Active Bets (Center-Left)
        active_bets = self.engine.total_active_bets
        self.create_text(CANVAS_WIDTH // 2, tray_y1 + 14, text=f"Total Active Bets: ${active_bets:,}", fill="#a6adc8", font=("Segoe UI", 10))

        # 6 Chip Bays
        for denom, (cx, cy) in self.chip_bay_coords.items():
            count = self.engine.player_chips.get(denom, 0)
            is_hovered = (self.hovered_chip_denom == denom)

            tray_ring_col = "#ffd700" if is_hovered else "#3b4252"
            self.create_oval(cx - 28, cy - 26, cx + 28, cy + 26, fill="#0d0f14", outline=tray_ring_col, width=2)

            if count > 0:
                visible_chips = min(6, count)
                for step in range(visible_chips):
                    offset_y = -step * 3
                    self.create_image(cx, cy + offset_y, image=self.assets.chip_photos[denom])
                self.create_text(cx, cy + 18, text=f"x{count}", fill="#cdd6f4", font=("Segoe UI", 9, "bold"))
            else:
                self.create_text(cx, cy, text="0", fill="#4c566a", font=("Segoe UI", 10))

            cfg = CHIP_CONFIG[denom]
            self.create_text(cx, cy + 34, text=cfg["label"], fill="#e5c158", font=("Segoe UI", 9, "bold"))

        # Instructions / Shortcut tips (Right Side)
        tip_x = CANVAS_WIDTH - 170
        self.create_text(tip_x, tray_y1 + 20, text="DRAG & DROP CHIPS", fill="#ffd700", font=("Segoe UI", 9, "bold"))
        self.create_text(tip_x, tray_y1 + 38, text="• Drag to Center to Exchange / Change", fill="#8da394", font=("Segoe UI", 8))
        self.create_text(tip_x, tray_y1 + 52, text="• Drag to Hand to bet (Double-click quick-bet)", fill="#8da394", font=("Segoe UI", 8))
        self.create_text(tip_x, tray_y1 + 66, text="• Shift-Drag = 5x mini-stack", fill="#8da394", font=("Segoe UI", 8))
        self.create_text(tip_x, tray_y1 + 80, text="• Right-Click chip in tray = instant break", fill="#8da394", font=("Segoe UI", 8))

    def _draw_chip_stack(self, cx: int, cy: int, chips: List[int]):
        """Renders an isometric 3D stacked column of chips."""
        visible = chips[-8:] if len(chips) > 8 else chips
        for idx, denom in enumerate(visible):
            dy = -idx * 4
            self.create_image(cx, cy + dy, image=self.assets.chip_photos[denom])

    def _draw_pill_badge(self, x: int, y: int, text: str, bg_color: str, text_color: str):
        """Draws a rounded capsule badge with centered text."""
        font = ("Segoe UI", 9, "bold")
        bw = max(60, len(text) * 7 + 16)
        bh = 20
        self.create_rectangle(x - bw // 2, y - bh // 2, x + bw // 2, y + bh // 2, fill=bg_color, outline="#334d38", width=1)
        self.create_text(x, y, text=text, fill=text_color, font=font)

    def _draw_drag_ghost(self):
        """Renders the floating translucent chip or mini-stack following the mouse cursor."""
        if not self.drag_data:
            return

        gx = self.drag_data["curr_x"]
        gy = self.drag_data["curr_y"]
        denom = self.drag_data["denom"]
        count = self.drag_data["count"]

        visible = min(5, count)
        for i in range(visible):
            dy = -i * 3
            self.create_image(gx, gy + dy, image=self.assets.chip_ghost_photos[denom], tags="drag_ghost")

        if count > 1:
            total_val = denom * count
            self.create_text(gx + 32, gy, text=f"x{count} (${total_val:,})", fill="#ffd700", font=("Segoe UI", 9, "bold"), tags="drag_ghost")

    # --------------------------------------------------------------------------
    # Interactive Mouse Event Pipeline
    # --------------------------------------------------------------------------
    def _on_mouse_hover(self, event: tk.Event):
        """Hover detection: highlights betting spots, chip racks, and changes cursor."""
        if self.anim_in_progress or self.drag_data:
            return

        mx, my = event.x, event.y
        new_hover_spot = None
        new_hover_chip = None

        for idx, (bx, by) in enumerate(self.station_coords):
            if math.hypot(mx - bx, my - by) <= 52:
                new_hover_spot = idx
                break

        for denom, (cx, cy) in self.chip_bay_coords.items():
            if math.hypot(mx - cx, my - cy) <= 30:
                new_hover_chip = denom
                break

        if new_hover_spot != self.hovered_spot or new_hover_chip != self.hovered_chip_denom:
            self.hovered_spot = new_hover_spot
            self.hovered_chip_denom = new_hover_chip
            if new_hover_spot is not None or new_hover_chip is not None:
                self.config(cursor="hand2")
            else:
                self.config(cursor="")
            self.render_all()

    def _on_mouse_down(self, event: tk.Event):
        """Initiates dragging of a single chip or mini-stack."""
        if self.anim_in_progress or self.engine.state != BlackjackGameEngine.STATE_BETTING:
            return

        mx, my = event.x, event.y
        is_shift = (event.state & 0x0001) != 0

        # 1. Check if clicking on Player Chip Rack
        for denom, (cx, cy) in self.chip_bay_coords.items():
            if math.hypot(mx - cx, my - cy) <= 30:
                available = self.engine.player_chips.get(denom, 0)
                if available <= 0:
                    return

                if is_shift or self.drag_mode == "stack":
                    drag_count = min(5, available)
                elif self.drag_mode == "all":
                    drag_count = available
                else:
                    drag_count = 1

                self.drag_data = {
                    "source": "player_rack",
                    "denom": denom,
                    "count": drag_count,
                    "start_x": cx,
                    "start_y": cy,
                    "curr_x": mx,
                    "curr_y": my,
                }
                play_sound_fx("chip")
                self.render_all()
                return

        # 2. Check if clicking on chips in an existing Bet Pool to pull them back
        for st_idx, (bx, by) in enumerate(self.station_coords):
            if math.hypot(mx - bx, my - by) <= 45:
                st = self.engine.stations[st_idx]
                if st.primary_hand.chips:
                    top_denom = st.primary_hand.chips[-1]
                    count = min(5, len(st.primary_hand.chips)) if (is_shift or self.drag_mode == "stack") else 1
                    refunded = self.engine.remove_bet_chips(st_idx, count=count)
                    self.drag_data = {
                        "source": "bet_pool",
                        "origin_station": st_idx,
                        "denom": top_denom,
                        "count": count,
                        "start_x": bx,
                        "start_y": by,
                        "curr_x": mx,
                        "curr_y": my,
                    }
                    play_sound_fx("chip")
                    self.render_all()
                    return

    def _on_mouse_drag(self, event: tk.Event):
        """Updates drag ghost position and checks hover over stations, exchange, or bank."""
        if not self.drag_data:
            return

        self.drag_data["curr_x"] = event.x
        self.drag_data["curr_y"] = event.y

        # Station circles hover
        hover = None
        for idx, (bx, by) in enumerate(self.station_coords):
            if math.hypot(event.x - bx, event.y - by) <= 52:
                hover = idx
                break
        self.hovered_spot = hover

        # Central Chip Exchange Area hover
        is_center_exchange = (420 <= event.x <= 800 and 175 <= event.y <= 330 and hover is None)
        # Top Casino Bank rack hover
        is_top_bank = (440 <= event.x <= 780 and 20 <= event.y <= 80)

        self.hovered_exchange = is_center_exchange
        self.hovered_bank = is_top_bank

        denom = self.drag_data["denom"]
        count = self.drag_data["count"]
        if is_center_exchange:
            self.exchange_preview_text = self.engine.get_exchange_preview(denom, count, prefer_combine=False)
        elif is_top_bank:
            self.exchange_preview_text = self.engine.get_exchange_preview(denom, count, prefer_combine=True)
        else:
            self.exchange_preview_text = ""

        self.render_all()

    def _on_mouse_up(self, event: tk.Event):
        """Finalizes drop into betting spot, center exchange, top bank, or refunds."""
        if not self.drag_data:
            return

        mx, my = event.x, event.y
        denom = self.drag_data["denom"]
        count = self.drag_data["count"]
        source = self.drag_data["source"]

        # 1. Dropped on a Player Betting Circle?
        target_station = None
        for idx, (bx, by) in enumerate(self.station_coords):
            if math.hypot(mx - bx, my - by) <= 55:
                target_station = idx
                break

        # 2. Dropped in Center Exchange Area?
        is_center_exchange = (420 <= mx <= 800 and 175 <= my <= 330 and target_station is None)
        # 3. Dropped on Top Casino Bank?
        is_top_bank = (440 <= mx <= 780 and 20 <= my <= 80)

        if target_station is not None:
            self.engine.place_bet(target_station, denom, count)
            play_sound_fx("chip")
            self.tool_view.update_action_buttons()

        elif is_center_exchange and source == "player_rack":
            # Break down chips (or combine if 2x 5k)
            prefer_combine = (denom == 5000 and count % 2 == 0) or (denom == 500 and count % 2 == 0) or (denom == 1000 and count >= 5 and count % 5 == 0)
            if prefer_combine:
                success, msg = self.engine.exchange_chips_combine(denom, count)
            else:
                success, msg = self.engine.exchange_chips_breakdown(denom, count)
            if success:
                play_sound_fx("chip")
            self.tool_view.set_status(msg)

        elif is_top_bank and source == "player_rack":
            # Color up chips into larger denominations
            success, msg = self.engine.exchange_chips_combine(denom, count)
            if success:
                play_sound_fx("chip")
            self.tool_view.set_status(msg)

        elif source == "bet_pool":
            play_sound_fx("chip")
            self.tool_view.update_action_buttons()

        self.drag_data = None
        self.hovered_spot = None
        self.hovered_exchange = False
        self.hovered_bank = False
        self.exchange_preview_text = ""
        self.render_all()

    def _on_mouse_double_click(self, event: tk.Event):
        """Double-clicking a chip stack immediately bets 1 chip into the first available station."""
        if self.anim_in_progress or self.engine.state != BlackjackGameEngine.STATE_BETTING:
            return

        mx, my = event.x, event.y
        for denom, (cx, cy) in self.chip_bay_coords.items():
            if math.hypot(mx - cx, my - cy) <= 30:
                target_station = 0
                for i in range(4):
                    if self.engine.stations[i].bet > 0:
                        target_station = i
                        break
                self.engine.place_bet(target_station, denom, 1)
                play_sound_fx("chip")
                self.tool_view.update_action_buttons()
                self.render_all()
                return

    def _on_mouse_right_click(self, event: tk.Event):
        """Right-clicking a chip in the player rack breaks 1 chip down (Shift + Right-Click colors up)."""
        if self.anim_in_progress or self.engine.state != BlackjackGameEngine.STATE_BETTING:
            return

        mx, my = event.x, event.y
        is_shift = (event.state & 0x0001) != 0

        for denom, (cx, cy) in self.chip_bay_coords.items():
            if math.hypot(mx - cx, my - cy) <= 30:
                if is_shift:
                    req_count = 2 if denom in [500, 5000] else (5 if denom == 1000 else 1)
                    success, msg = self.engine.exchange_chips_combine(denom, req_count)
                else:
                    success, msg = self.engine.exchange_chips_breakdown(denom, 1)
                if success:
                    play_sound_fx("chip")
                self.tool_view.set_status(msg)
                self.render_all()
                return

    # --------------------------------------------------------------------------
    # 60fps Animation Routines: Twirl Flight, Card Flip & Deck Cut
    # --------------------------------------------------------------------------
    def animate_deal_card(self, target_coord: Tuple[int, int], card_filename: str, face_up: bool, on_complete: Any):
        """
        Animates a single card flying from shoe to target with a visible face-down
        twirl rotation, followed by a 3D horizontal card flip upon landing.
        """
        self.anim_in_progress = True
        sx, sy = self.shoe_pos
        tx, ty = target_coord

        total_frames = 12
        num_rotations = len(self.assets.card_back_rotations)

        def _step_flight(frame: int):
            if frame > total_frames:
                self.delete("flying_card")
                if face_up:
                    play_sound_fx("card")
                    self._step_flip(target_coord, card_filename, 0, on_complete)
                else:
                    self.anim_in_progress = False
                    on_complete()
                return

            t = frame / total_frames
            curr_x = sx + (tx - sx) * t
            curr_y = sy + (ty - sy) * t - math.sin(t * math.pi) * 45

            rot_idx = (frame * 2) % num_rotations
            photo = self.assets.card_back_rotations[rot_idx]

            self.delete("flying_card")
            self.create_image(curr_x, curr_y, image=photo, tags="flying_card")
            self.after(16, lambda: _step_flight(frame + 1))

        play_sound_fx("deal")
        _step_flight(0)

    def _step_flip(self, target_coord: Tuple[int, int], card_filename: str, step: int, on_complete: Any):
        """Animates 3D horizontal flip transform upon landing."""
        total_flip_steps = 8
        if step > total_flip_steps:
            self.delete("flipping_card")
            self.anim_in_progress = False
            on_complete()
            return

        progress = step / total_flip_steps
        frame_photo = self.assets.get_flip_frame(card_filename, progress)

        self.delete("flipping_card")
        self.create_image(target_coord[0], target_coord[1], image=frame_photo, tags="flipping_card")
        self.assets._img_refs["active_flip"] = frame_photo

        self.after(20, lambda: self._step_flip(target_coord, card_filename, step + 1, on_complete))

    def animate_dealer_hole_flip(self, on_complete: Any):
        """Reveals dealer's hole card in place with flip animation."""
        self.anim_in_progress = True
        cards = self.engine.dealer_hand.cards
        if len(cards) < 2:
            self.anim_in_progress = False
            self.engine.dealer_hand.hole_card_hidden = False
            on_complete()
            return

        target_x = self.dealer_pos[0] - (len(cards) * 26) // 2 + 26
        target_y = self.dealer_pos[1] + 32
        hole_filename = cards[1].filename

        play_sound_fx("card")

        def finish_reveal():
            self.engine.dealer_hand.hole_card_hidden = False
            on_complete()

        self._step_flip((target_x, target_y), hole_filename, 0, finish_reveal)

    def animate_shuffle_and_cut(self, on_complete: Any):
        """Renders an authentic visual riffle shuffle and cut sequence."""
        self.anim_in_progress = True
        play_sound_fx("shuffle")

        cx = CANVAS_WIDTH // 2
        cy = 200

        self.create_text(cx, cy - 80, text="♠ SHUFFLING & CUTTING 6-DECK SHOE ♠", fill="#ffd700", font=("Segoe UI", 16, "bold"), tags="shuffle_anim")

        total_steps = 20

        def _step_shuffle(step: int):
            if step > total_steps:
                self.delete("shuffle_anim")
                self.engine.deck.reset_and_shuffle()
                self.anim_in_progress = False
                self.render_all()
                on_complete()
                return

            self.delete("shuffle_cards")
            spread = math.sin((step / total_steps) * math.pi) * 80
            self.create_image(cx - spread, cy, image=self.assets.photo_card_back, tags=("shuffle_anim", "shuffle_cards"))
            self.create_image(cx + spread, cy, image=self.assets.photo_card_back, tags=("shuffle_anim", "shuffle_cards"))

            if step > total_steps // 2:
                cut_x = cx + (step - total_steps // 2) * 4
                self.create_rectangle(cut_x - 30, cy - 40, cut_x + 30, cy + 40, fill="#ffff00", outline="#ccaa00", width=2, tags=("shuffle_anim", "shuffle_cards"))

            self.after(35, lambda: _step_shuffle(step + 1))

        _step_shuffle(0)


# ==============================================================================
# 6. QUICKTK TOOL VIEW & CONTROLS INTERFACE
# ==============================================================================
class BlackjackCanvasTool(ToolView):
    """
    The main QuickTk tool: manages canvas embedding, action buttons,
    gameplay flow, in-station splitting, insurance bets, chip exchanges, and payouts.
    """

    title = "Blackjack Canvas Masterclass"
    description = "Full-featured multi-hand Blackjack with in-station splitting, insurance, chip exchange, interactive canvas graphics, and 60fps animations"

    def build_ui(self):

        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        self.engine = BlackjackGameEngine(initial_bankroll=100000)
        self.assets = AssetManager()

        self.table_frame = ttk.Frame(self, style="TFrame")
        self.table_frame.grid(row=0, column=0, sticky="nsew")
        self.table_frame.columnconfigure(0, weight=1)
        self.table_frame.rowconfigure(0, weight=1)

        self.canvas = BlackjackCanvas(self.table_frame, self.engine, self.assets, tool_view=self)
        self.canvas.grid(row=0, column=0, sticky="nsew")

        self.control_bar = ttk.Frame(self.table_frame, style="Surface.TFrame")
        self.control_bar.grid(row=1, column=0, sticky="ew", padx=8, pady=6)
        self.control_bar.columnconfigure(12, weight=1)
        self.control_bar.rowconfigure(12, weight=1)

        self._build_action_buttons()
        self.update_action_buttons()

        self.set_status("Welcome to QuickTk Blackjack! Drag chips onto Hand circles (or double-click) to place bets, then click DEAL.")

    def _build_action_buttons(self):
        """Constructs modern styled action controls."""
        self.btn_deal = ttk.Button(self.control_bar, text="▶ DEAL", command=self.on_deal, style="Primary.TButton")
        self.btn_deal.grid(row=0, column=0, padx=(4, 6), pady=4)

        self.btn_hit = ttk.Button(self.control_bar, text="＋ HIT", command=self.on_hit)
        self.btn_hit.grid(row=0, column=1, padx=4, pady=4)

        self.btn_stand = ttk.Button(self.control_bar, text="■ STAND", command=self.on_stand)
        self.btn_stand.grid(row=0, column=2, padx=4, pady=4)

        self.btn_double = ttk.Button(self.control_bar, text="2x DOUBLE", command=self.on_double)
        self.btn_double.grid(row=0, column=3, padx=4, pady=4)

        self.btn_split = ttk.Button(self.control_bar, text="⑂ SPLIT", command=self.on_split)
        self.btn_split.grid(row=0, column=4, padx=4, pady=4)

        self.btn_surrender = ttk.Button(self.control_bar, text="🏳 SURRENDER", command=self.on_surrender)
        self.btn_surrender.grid(row=0, column=5, padx=4, pady=4)

        self.btn_insurance = ttk.Button(self.control_bar, text="★ TAKE INSURANCE", command=self.on_take_insurance)
        self.btn_insurance.grid(row=0, column=6, padx=4, pady=4)

        self.btn_pass_insurance = ttk.Button(self.control_bar, text="PASS INSURANCE", command=self.on_pass_insurance)
        self.btn_pass_insurance.grid(row=0, column=7, padx=4, pady=4)

     #   ttk.Separator(self.control_bar, orient="vertical").grid(row=0, column=8, sticky="ns", padx=8, pady=4)

        self.btn_clear = ttk.Button(self.control_bar, text="Clear Bets", command=self.on_clear_bets)
        self.btn_clear.grid(row=1, column=0, padx=4, pady=4)

        self.btn_rebet = ttk.Button(self.control_bar, text="Rebet", command=self.on_rebet)
        self.btn_rebet.grid(row=1, column=1, padx=4, pady=4)

        self.btn_shuffle = ttk.Button(self.control_bar, text="Shuffle Shoe", command=self.on_shuffle_shoe)
        self.btn_shuffle.grid(row=1, column=2, padx=4, pady=4)

        self.drag_frame = ttk.Frame(self.control_bar)
        self.drag_frame.grid(row=1, column=3, padx=4, pady=4)
        ttk.Label(self.drag_frame, text="Drag:").pack(side="left", padx=(0, 2))
        self.cbo_drag_mode = ttk.Combobox(self.drag_frame, values=["1x Single", "5x Stack"], state="readonly", width=8)
        self.cbo_drag_mode.set("1x Single")
        self.cbo_drag_mode.pack(side="left")
        self.cbo_drag_mode.bind("<<ComboboxSelected>>", self._on_drag_mode_changed)

        self.btn_guide = ttk.Button(self.control_bar, text="ℹ Canvas Guide", command=self.show_canvas_guide)
        self.btn_guide.grid(row=1, column=4, padx=4, pady=4)

        self.btn_reset = ttk.Button(self.control_bar, text="Reset $100K", command=self.on_reset_bankroll)
        self.btn_reset.grid(row=1, column=5, padx=(4, 8), pady=4)

        self.btn_end_game = ttk.Button(
            self.control_bar, text="End Game", command=self.on_end_game
        )
        self.btn_end_game.grid(row=1, column=6, padx=(4, 8), pady=4)

        self.btn_help = ttk.Button(self.control_bar, text="Help", command=self.show_help)
        self.btn_help.grid(row=1, column=7, padx=(4, 8), pady=4)

    def show_help(self):
        """Open the Blackjack rules, replacing any rules window already open."""
        old = getattr(self, "_help_window", None)
        if old is not None and old.winfo_exists():
            old.destroy()
        self._help_window = show_rules(self, "Blackjack", BLACKJACK_RULES)

    def on_end_game(self):
        """Return to the host game's menu, or exit when run standalone."""
        return_to_menu = getattr(self.app, "return_to_game_menu", None)
        if callable(return_to_menu):
            return_to_menu()
        else:
            self.app.exit()

    def _on_drag_mode_changed(self, event=None):
        val = self.cbo_drag_mode.get()
        if "5x" in val:
            self.canvas.drag_mode = "stack"
        else:
            self.canvas.drag_mode = "single" 

    def update_action_buttons(self):
        """Enables/disables buttons in accordance with current casino turn rules."""
        state = self.engine.state
        animating = self.canvas.anim_in_progress

        if animating:
            for btn in [self.btn_deal, self.btn_hit, self.btn_stand, self.btn_double, self.btn_split, self.btn_surrender, self.btn_insurance, self.btn_pass_insurance, self.btn_clear, self.btn_rebet, self.btn_shuffle]:
                btn.configure(state="disabled")
            return

        if state == BlackjackGameEngine.STATE_BETTING:
            can_deal = self.engine.total_active_bets > 0
            self.btn_deal.configure(state="normal" if can_deal else "disabled")
            self.btn_hit.configure(state="disabled")
            self.btn_stand.configure(state="disabled")
            self.btn_double.configure(state="disabled")
            self.btn_split.configure(state="disabled")
            self.btn_surrender.configure(state="disabled")
            self.btn_insurance.configure(state="disabled")
            self.btn_pass_insurance.configure(state="disabled")

            self.btn_clear.configure(state="normal" if can_deal else "disabled")
            self.btn_rebet.configure(state="normal" if self.engine.last_round_bets else "disabled")
            self.btn_shuffle.configure(state="normal")
            self.btn_reset.configure(state="normal")

        elif state == BlackjackGameEngine.STATE_INSURANCE:
            self.btn_deal.configure(state="disabled")
            self.btn_hit.configure(state="disabled")
            self.btn_stand.configure(state="disabled")
            self.btn_double.configure(state="disabled")
            self.btn_split.configure(state="disabled")
            self.btn_surrender.configure(state="disabled")
            self.btn_clear.configure(state="disabled")
            self.btn_rebet.configure(state="disabled")
            self.btn_shuffle.configure(state="disabled")

            tot_ins = sum(st.bet // 2 for st in self.engine.active_stations)
            can_afford = self.engine.bankroll >= tot_ins
            self.btn_insurance.configure(state="normal" if can_afford else "disabled", text=f"★ INSURE (${tot_ins:,})")
            self.btn_pass_insurance.configure(state="normal")

        elif state == BlackjackGameEngine.STATE_PLAYER_TURN:
            self.btn_deal.configure(state="disabled")
            self.btn_insurance.configure(state="disabled")
            self.btn_pass_insurance.configure(state="disabled")
            self.btn_clear.configure(state="disabled")
            self.btn_rebet.configure(state="disabled")
            self.btn_shuffle.configure(state="disabled")
            self.btn_reset.configure(state="disabled")

            curr_hand = self.engine.get_current_subhand()
            if curr_hand:
                self.btn_hit.configure(state="normal" if curr_hand.score < 21 else "disabled")
                self.btn_stand.configure(state="normal")

                can_double = curr_hand.can_double and (self.engine.bankroll >= curr_hand.bet)
                self.btn_double.configure(state="normal" if can_double else "disabled")

                can_split = curr_hand.can_split and (self.engine.bankroll >= curr_hand.bet)
                self.btn_split.configure(state="normal" if can_split else "disabled")

                self.btn_surrender.configure(state="normal" if curr_hand.can_surrender else "disabled")
            else:
                self.btn_hit.configure(state="disabled")
                self.btn_stand.configure(state="disabled")
                self.btn_double.configure(state="disabled")
                self.btn_split.configure(state="disabled")
                self.btn_surrender.configure(state="disabled")
        else:
            for btn in [self.btn_deal, self.btn_hit, self.btn_stand, self.btn_double, self.btn_split, self.btn_surrender, self.btn_insurance, self.btn_pass_insurance, self.btn_clear, self.btn_rebet]:
                btn.configure(state="disabled")

    # --------------------------------------------------------------------------
    # Gameplay Handlers: Deal, Hit, Stand, Double, Split, Insurance, Surrender
    # --------------------------------------------------------------------------
    def on_deal(self):
        """Initiates the deal sequence across all active stations."""
        self.engine.clear_settled_bets_if_any()

        if self.engine.total_active_bets <= 0:
            messagebox.showinfo("Place Bet", "Please drag chips into at least one Hand circle to play!")
            return

        self.engine.last_round_bets = {i: list(st.primary_hand.chips) for i, st in enumerate(self.engine.stations) if st.bet > 0}

        for st in self.engine.stations:
            for h in st.sub_hands:
                h.cards.clear()
                h.payout_result = ""
                h.is_standing = False
            st.insurance_bet = 0
            st.insurance_profit = 0
            st.is_settled = False

        self.engine.dealer_hand.clear()
        self.engine.state = BlackjackGameEngine.STATE_DEALING
        self.update_action_buttons()
        self.set_status("Dealing cards with visible face-down twirl...")

        deal_queue: List[Tuple[str, int, int, bool]] = []
        active_indices = [i for i, st in enumerate(self.engine.stations) if st.bet > 0]

        for i in active_indices:
            deal_queue.append(("player", i, 0, True))
        deal_queue.append(("dealer", 0, 0, True))

        for i in active_indices:
            deal_queue.append(("player", i, 0, True))
        deal_queue.append(("dealer", 0, 0, False))

        self._process_deal_queue(deal_queue, 0)

    def _process_deal_queue(self, queue: List[Tuple[str, int, int, bool]], idx: int):
        """Recursively deals each card in sequence with animations."""
        if idx >= len(queue):
            self._after_initial_deal()
            return

        target_type, st_idx, sub_idx, face_up = queue[idx]
        card = self.engine.deck.deal_card()
        if not card:
            return

        if target_type == "player":
            st = self.engine.stations[st_idx]
            hand = st.sub_hands[sub_idx]
            bx, by = self.canvas.station_coords[st_idx]
            offset_x = -48 if (st.is_split and sub_idx == 0) else (+48 if st.is_split else 0)
            target_coord = (bx + offset_x - (len(hand.cards) * 20) // 2 + len(hand.cards) * 20, by - 100)
            self.canvas.animate_deal_card(
                target_coord, card.filename, face_up,
                on_complete=lambda: self._on_card_dealt(hand, card, queue, idx)
            )
        else:
            d_cards = self.engine.dealer_hand.cards
            target_coord = (self.canvas.dealer_pos[0] - (len(d_cards) * 26) // 2 + len(d_cards) * 26, self.canvas.dealer_pos[1] + 32)
            self.canvas.animate_deal_card(
                target_coord, card.filename, face_up,
                on_complete=lambda: self._on_dealer_card_dealt(card, queue, idx)
            )

    def _on_card_dealt(self, hand: SubHand, card: Card, queue: List[Any], idx: int):
        hand.add_card(card)
        self.canvas.render_all()
        self._process_deal_queue(queue, idx + 1)

    def _on_dealer_card_dealt(self, card: Card, queue: List[Any], idx: int):
        self.engine.dealer_hand.add_card(card)
        self.canvas.render_all()
        self._process_deal_queue(queue, idx + 1)

    def _after_initial_deal(self):
        """Evaluates dealer upcard for Insurance or natural blackjack, otherwise starts player turns."""
        dealer_upcard = self.engine.dealer_hand.cards[0]

        if dealer_upcard.is_ace:
            self.engine.state = BlackjackGameEngine.STATE_INSURANCE
            self.update_action_buttons()
            self.set_status("Dealer shows an ACE! Insurance pays 2:1. Take Insurance or Pass.")
            self.canvas.render_all()
            return

        if dealer_upcard.value == 10 and self.engine.dealer_hand.is_blackjack:
            self.set_status("Dealer has Natural Blackjack!")
            self.canvas.animate_dealer_hole_flip(on_complete=self.settle_round)
            return

        active_hands = [st.primary_hand for st in self.engine.active_stations]
        if all(h.is_blackjack for h in active_hands):
            self.settle_round()
            return

        self.start_player_turns()

    def on_take_insurance(self):
        """Takes insurance (50% of bet) on all active hands."""
        tot_ins = sum(st.bet // 2 for st in self.engine.active_stations)
        if self.engine.bankroll < tot_ins:
            messagebox.showwarning("Insufficient Funds", "Not enough bankroll to take insurance!")
            return

        self.engine.bankroll -= tot_ins
        for st in self.engine.active_stations:
            st.insurance_bet = st.bet // 2

        play_sound_fx("chip")
        self.canvas.render_all()
        self.set_status(f"Insurance of ${tot_ins:,} placed. Dealer checking hole card...")
        self.after(500, self._evaluate_insurance_outcome)

    def on_pass_insurance(self):
        """Passes on insurance and checks dealer hole card."""
        self.set_status("Insurance passed. Dealer checking hole card...")
        self.after(400, self._evaluate_insurance_outcome)

    def _evaluate_insurance_outcome(self):
        """Dealer peeks at hole card: if Blackjack, resolves insurance immediately; otherwise continues play."""
        has_insurance = any(st.insurance_bet > 0 for st in self.engine.stations)

        if self.engine.dealer_hand.is_blackjack:
            play_sound_fx("blackjack")
            if has_insurance:
                tot_payout = 0
                for st in self.engine.stations:
                    if st.insurance_bet > 0:
                        win_amt = st.insurance_bet * 3
                        tot_payout += win_amt
                        st.insurance_profit = win_amt - st.insurance_bet
                        st.insurance_bet = 0
                self.engine.add_to_bankroll(tot_payout)
                self.set_status(f"Dealer has Blackjack! Insurance paid 2:1 (+${tot_payout:,}).")
            else:
                self.set_status("Dealer has Blackjack!")

            self.canvas.animate_dealer_hole_flip(on_complete=self.settle_round)
        else:
            if has_insurance:
                self.set_status("Dealer does not have Blackjack. Insurance bets collected by house.")
                for st in self.engine.stations:
                    st.insurance_bet = 0
                    st.insurance_profit = 0
                play_sound_fx("bust")
            else:
                self.set_status("Dealer does not have Blackjack. Hand continues.")

            self.canvas.render_all()
            self.after(600, self.start_player_turns)

    def start_player_turns(self):
        """Initializes player turn sequence starting at the first active station."""
        active = [i for i, st in enumerate(self.engine.stations) if st.bet > 0]
        if not active:
            return

        self.engine.state = BlackjackGameEngine.STATE_PLAYER_TURN
        self.engine.active_turn_target = (active[0], 0)
        self._advance_player_turn(initial=True)

    def _advance_player_turn(self, initial: bool = False):
        """Advances action to the next sub-hand or station, or triggers dealer turn."""
        st_idx, sub_idx = self.engine.active_turn_target
        active_st_indices = [i for i, st in enumerate(self.engine.stations) if st.bet > 0]

        if not initial:
            st = self.engine.stations[st_idx]
            if st.is_split and sub_idx == 0:
                self.engine.active_turn_target = (st_idx, 1)
            else:
                curr_pos = active_st_indices.index(st_idx)
                if curr_pos + 1 < len(active_st_indices):
                    next_st = active_st_indices[curr_pos + 1]
                    self.engine.active_turn_target = (next_st, 0)
                else:
                    self.run_dealer_turn()
                    return

        curr_hand = self.engine.get_current_subhand()
        if not curr_hand:
            self.run_dealer_turn()
            return

        if curr_hand.is_blackjack:
            self.set_status(f"Station {st_idx + 1} has Natural Blackjack! Advancing...")
            curr_hand.is_standing = True
            self.after(600, self._advance_player_turn)
            return

        hand_label = f"Hand {st_idx + 1}" + (f" ({'A' if curr_hand.sub_idx == 0 else 'B'})" if self.engine.stations[st_idx].is_split else "")
        self.set_status(f"{hand_label} Turn: Hit, Stand, Double, or Split.")
        self.update_action_buttons()
        self.canvas.render_all()

    def on_hit(self):
        """Draws one card for the active sub-hand."""
        curr_hand = self.engine.get_current_subhand()
        if not curr_hand:
            return

        card = self.engine.deck.deal_card()
        if not card:
            return

        st_idx, sub_idx = self.engine.active_turn_target
        st = self.engine.stations[st_idx]
        bx, by = self.canvas.station_coords[st_idx]
        offset_x = -48 if (st.is_split and sub_idx == 0) else (+48 if st.is_split else 0)
        target_coord = (bx + offset_x - (len(curr_hand.cards) * 18) // 2 + len(curr_hand.cards) * 18, by - 100)

        self.canvas.animate_deal_card(
            target_coord, card.filename, face_up=True,
            on_complete=lambda: self._on_hit_complete(curr_hand, card)
        )

    def _on_hit_complete(self, hand: SubHand, card: Card):
        hand.add_card(card)
        self.canvas.render_all()

        st_idx = self.engine.active_turn_target[0]
        hand_lbl = f"Hand {st_idx + 1}" + (f" ({'A' if hand.sub_idx == 0 else 'B'})" if self.engine.stations[st_idx].is_split else "")

        if hand.is_busted:
            play_sound_fx("bust")
            self.set_status(f"{hand_lbl} Busted with {hand.score}!")
            self.after(700, self._advance_player_turn)
        elif hand.score == 21:
            self.set_status(f"{hand_lbl} reached 21! Standing...")
            hand.is_standing = True
            self.after(500, self._advance_player_turn)
        else:
            self.update_action_buttons()

    def on_stand(self):
        """Stands on current sub-hand and advances."""
        curr_hand = self.engine.get_current_subhand()
        if curr_hand:
            curr_hand.is_standing = True
            st_idx = self.engine.active_turn_target[0]
            hand_lbl = f"Hand {st_idx + 1}" + (f" ({'A' if curr_hand.sub_idx == 0 else 'B'})" if self.engine.stations[st_idx].is_split else "")
            self.set_status(f"{hand_lbl} Stands on {curr_hand.score}.")
        self._advance_player_turn()

    def on_double(self):
        """Doubles bet, receives exactly one card, and stands."""
        curr_hand = self.engine.get_current_subhand()
        if not curr_hand:
            return

        double_amount = curr_hand.bet
        if self.engine.bankroll < double_amount:
            messagebox.showwarning("Insufficient Funds", "Not enough bankroll to double down!")
            return

        self.engine.bankroll -= double_amount
        curr_hand.bet += double_amount
        curr_hand.chips.extend(curr_hand.chips)
        curr_hand.is_doubled = True

        card = self.engine.deck.deal_card()
        if not card:
            return

        st_idx, sub_idx = self.engine.active_turn_target
        st = self.engine.stations[st_idx]
        bx, by = self.canvas.station_coords[st_idx]
        offset_x = -48 if (st.is_split and sub_idx == 0) else (+48 if st.is_split else 0)
        target_coord = (bx + offset_x - (len(curr_hand.cards) * 18) // 2 + len(curr_hand.cards) * 18, by - 100)

        self.canvas.animate_deal_card(
            target_coord, card.filename, face_up=True,
            on_complete=lambda: self._on_double_complete(curr_hand, card)
        )

    def _on_double_complete(self, hand: SubHand, card: Card):
        hand.add_card(card)
        hand.is_standing = True
        self.canvas.render_all()
        st_idx = self.engine.active_turn_target[0]
        hand_lbl = f"Hand {st_idx + 1}" + (f" ({'A' if hand.sub_idx == 0 else 'B'})" if self.engine.stations[st_idx].is_split else "")
        self.set_status(f"{hand_lbl} Doubled to ${hand.bet:,} - Final score: {hand.score}")
        self.after(600, self._advance_player_turn)

    def on_split(self):
        """
        Splits matching pair at the current station into two independent sub-hands
        (Hand A & Hand B), wagers an additional matching bet, deals replacement cards,
        and plays Hand A before moving to Hand B.
        """
        curr_hand = self.engine.get_current_subhand()
        if not curr_hand or not curr_hand.can_split:
            return

        match_bet = curr_hand.bet
        if self.engine.bankroll < match_bet:
            messagebox.showwarning("Insufficient Funds", "Not enough bankroll to match split bet!")
            return

        st_idx = self.engine.active_turn_target[0]
        st = self.engine.stations[st_idx]

        self.engine.bankroll -= match_bet

        split_card = curr_hand.cards.pop()
        curr_hand.is_split_hand = True

        sub_hand_1 = SubHand(st_idx, 1, bet=match_bet, chips=list(curr_hand.chips))
        sub_hand_1.cards.append(split_card)
        sub_hand_1.is_split_hand = True

        st.sub_hands = [curr_hand, sub_hand_1]

        card_a = self.engine.deck.deal_card()
        card_b = self.engine.deck.deal_card()
        if card_a:
            curr_hand.add_card(card_a)
        if card_b:
            sub_hand_1.add_card(card_b)

        play_sound_fx("card")
        self.canvas.render_all()
        self.update_action_buttons()
        self.set_status(f"Hand {st_idx + 1} Split! Playing Hand 1A first.")

    def on_surrender(self):
        """Forfeits half the wager and stands down."""
        curr_hand = self.engine.get_current_subhand()
        if not curr_hand:
            return

        refund = curr_hand.bet // 2
        self.engine.add_to_bankroll(refund)
        curr_hand.is_surrendered = True
        curr_hand.is_standing = True
        curr_hand.payout_result = "SURRENDER"
        curr_hand.chips.clear()
        curr_hand.bet = 0

        st_idx = self.engine.active_turn_target[0]
        self.set_status(f"Hand {st_idx + 1} Surrendered. Refunded ${refund:,}.")
        self.canvas.render_all()
        self._advance_player_turn()

    # --------------------------------------------------------------------------
    # Dealer Turn & Settlement Engine
    # --------------------------------------------------------------------------
    def run_dealer_turn(self):
        """Reveals dealer hole card and applies standard casino hit/stand rules."""
        self.engine.state = BlackjackGameEngine.STATE_DEALER_TURN
        self.update_action_buttons()
        self.set_status("Dealer's turn: revealing hole card...")

        self.canvas.animate_dealer_hole_flip(on_complete=self._evaluate_dealer_draws)

    def _evaluate_dealer_draws(self):
        """Dealer draws cards until reaching 17 or higher."""
        self.engine.dealer_hand.hole_card_hidden = False
        self.canvas.render_all()

        dealer = self.engine.dealer_hand

        all_done = True
        for st in self.engine.active_stations:
            for h in st.sub_hands:
                if not (h.is_busted or h.is_surrendered):
                    all_done = False
                    break
        if all_done:
            self.settle_round()
            return

        if dealer.score < 17:
            card = self.engine.deck.deal_card()
            if not card:
                self.settle_round()
                return

            d_cards = dealer.cards
            target_coord = (self.canvas.dealer_pos[0] - (len(d_cards) * 26) // 2 + len(d_cards) * 26, self.canvas.dealer_pos[1] + 32)
            self.set_status(f"Dealer hits (current score: {dealer.score})...")

            self.canvas.animate_deal_card(
                target_coord, card.filename, face_up=True,
                on_complete=lambda: self._on_dealer_draw_step(card)
            )
        else:
            self.set_status(f"Dealer stands on {dealer.score}.")
            self.after(500, self.settle_round)

    def _on_dealer_draw_step(self, card: Card):
        self.engine.dealer_hand.add_card(card)
        self.canvas.render_all()
        self.after(400, self._evaluate_dealer_draws)

    def settle_round(self):
        """
        Calculates all payouts and executes authentic chip visuals:
          - Losing hands have chips collected to house bank (blank spot, 0k).
          - Winning hands have showing chips doubled (1k wins 1k -> shows 2k).
          - Natural blackjack shows 2.5x chips.
          - Winnings added to bankroll; chips cannot be reused for free.
        """
        self.engine.state = BlackjackGameEngine.STATE_SETTLING
        self.update_action_buttons()

        dealer_score = self.engine.dealer_hand.score
        dealer_bust = self.engine.dealer_hand.is_busted
        dealer_bj = self.engine.dealer_hand.is_blackjack

        total_won = 0
        total_lost = 0

        for st in self.engine.stations:
            if st.bet <= 0:
                continue

            total_won += st.insurance_profit
            for hand in st.sub_hands:
                if hand.is_surrendered or hand.bet <= 0:
                    continue

                orig_bet = hand.bet
                p_score = hand.score

                if hand.is_busted:
                    hand.payout_result = "LOSS"
                    hand.chips.clear()
                    hand.bet = 0
                    total_lost += orig_bet

                elif hand.is_blackjack:
                    if dealer_bj:
                        hand.payout_result = (
                            "PUSH + INSURANCE WIN"
                            if st.insurance_profit
                            else "PUSH"
                        )
                        self.engine.add_to_bankroll(orig_bet)
                    else:
                        profit = int(orig_bet * 1.5)
                        hand.payout_result = f"BLACKJACK! (+${profit:,})"
                        hand.chips.extend(hand.chips)
                        hand.bet = orig_bet + profit
                        self.engine.add_to_bankroll(orig_bet + profit)
                        total_won += profit

                elif dealer_bust:
                    hand.payout_result = f"WIN (+${orig_bet:,})"
                    hand.chips.extend(hand.chips)
                    hand.bet = orig_bet * 2
                    self.engine.add_to_bankroll(orig_bet * 2)
                    total_won += orig_bet

                elif p_score > dealer_score:
                    hand.payout_result = f"WIN (+${orig_bet:,})"
                    hand.chips.extend(hand.chips)
                    hand.bet = orig_bet * 2
                    self.engine.add_to_bankroll(orig_bet * 2)
                    total_won += orig_bet

                elif p_score == dealer_score:
                    hand.payout_result = "PUSH"
                    self.engine.add_to_bankroll(orig_bet)

                else:
                    if st.insurance_profit == orig_bet:
                        hand.payout_result = "PUSH (INSURANCE)"
                    elif st.insurance_profit:
                        hand.payout_result = "LOSS (INSURED)"
                    else:
                        hand.payout_result = "LOSS"
                    hand.chips.clear()
                    hand.bet = 0
                    total_lost += orig_bet

            st.is_settled = True

        if total_won > 0:
            play_sound_fx("blackjack" if any("BLACKJACK" in h.payout_result for st in self.engine.stations for h in st.sub_hands) else "win")
        elif total_lost > 0:
            play_sound_fx("bust")

        if total_won > total_lost:
            summary = f"Round Won! Net Profit: +${total_won - total_lost:,}"
        elif total_lost > total_won:
            summary = f"Round Lost: -${total_lost - total_won:,}"
        else:
            summary = "Round Pushed (Break-Even)."

        self.set_status(f"{summary} | Place new bets or click Rebet.")
        self.engine.state = BlackjackGameEngine.STATE_BETTING
        self.canvas.render_all()
        self.update_action_buttons()

    # --------------------------------------------------------------------------
    # Table Utilities & Guide
    # --------------------------------------------------------------------------
    def on_clear_bets(self):
        self.engine.clear_all_bets()
        self.canvas.render_all()
        self.update_action_buttons()
        self.set_status("All bets cleared.")

    def on_rebet(self):
        if self.engine.rebet_previous():
            self.canvas.render_all()
            self.update_action_buttons()
            self.set_status("Previous round bets restored.")
        else:
            messagebox.showinfo("Rebet", "Cannot rebet: insufficient bankroll or no previous bets recorded.")

    def on_shuffle_shoe(self):
        self.set_status("Shuffling 6-deck shoe...")
        self.canvas.animate_shuffle_and_cut(on_complete=lambda: self.set_status("Shoe shuffled! Ready to deal."))

    def on_reset_bankroll(self):
        if messagebox.askyesno("Reset Bankroll", "Reset player bankroll back to $100,000 in chips?"):
            self.engine.bankroll = 100000
            self.engine.reset_player_chip_breakdown()
            self.engine.clear_all_bets()
            self.canvas.render_all()
            self.update_action_buttons()
            self.set_status("Bankroll reset to $100,000.")

    def show_canvas_guide(self):
        """Displays an interactive modal explaining the Canvas Architecture."""
        guide = (
            "=== QuickTk Canvas Mastery Cheatsheet ===\n\n"
            "1. TEXT RENDERING:\n"
            "   • canvas.create_text(x, y, text='...', font=('Segoe UI', 14, 'bold'), fill='#color')\n"
            "   • Drop shadow: draw secondary text at (x+1, y+1) with a dark color before foreground.\n"
            "   • Dynamic updates: canvas.itemconfigure(text_id, text='New Score').\n\n"
            "2. PNG IMAGES & TRANSPARENCY:\n"
            "   • PIL Image.open('card.png').convert('RGBA').resize((w, h), Image.Resampling.LANCZOS)\n"
            "   • PhotoImage references MUST be retained in an instance dict (e.g. self._img_refs)\n"
            "     otherwise Python's garbage collector destroys the image on canvas.\n\n"
            "3. GEOMETRY & COORDINATES:\n"
            "   • Arrange stations in polar coordinates or math curves (arcs for authentic tables).\n"
            "   • In-station splitting: separate sub-hands by offset_x (-48px and +48px).\n"
            "   • Central Chip Exchange Zone: (450, 216, 770, 256) for Change & Color Up.\n"
            "   • Stagger 3D chip stacks: loop over count with dy = -3px per layer.\n\n"
            "4. MOUSE DRAG & DROP PIPELINE:\n"
            "   • <Button-1>: Record start coordinates, create a translucent 'ghost' image tag.\n"
            "   • <B1-Motion>: Update ghost coords with canvas.coords('drag_ghost', event.x, event.y).\n"
            "   • <ButtonRelease-1>: Hit-test drop targets (bet circles, center exchange, top bank).\n"
            "   • <Button-3>: Right-click any chip in the tray to break down 1 chip instantly!\n\n"
            "5. 60FPS ANIMATION LOOP:\n"
            "   • Non-blocking animation via canvas.after(ms, callback).\n"
            "   • Rotate card frames with PIL .rotate(angle) to create the twirling flight effect.\n"
            "   • Flip cards by scaling width from 1.0 down to 0 (back) and 0 up to 1.0 (face)."
        )
        messagebox.showinfo("QuickTk Canvas Guide", guide)


# ==============================================================================
# 7. MAIN APPLICATION LAUNCHER
# ==============================================================================
def launch_blackjack(app: QuickApp):
    """Display Blackjack inside an existing QuickApp."""
    app.root.title("QuickTk Blackjack Canvas Showcase")
    app.root.geometry("1260x840")
    return app.set_single_tool(BlackjackCanvasTool)


if __name__ == "__main__":
    app = QuickApp(
        title="QuickTk Blackjack Canvas Showcase",
        size=(1260, 840),
        theme="Emerald Forest"
    )
    launch_blackjack(app)
    app.run()
