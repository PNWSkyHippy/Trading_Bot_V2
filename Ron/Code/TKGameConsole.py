"""Game console: a marquee menu that launches each game and returns when it exits.

Solitaire and Blackjack run inside this window. The arcade games run as separate
programs: the menu hides while one is running and reappears when it exits. Each
runs from its own folder, so its relative asset paths and module names (views.py,
constants.py, ...) cannot collide with another game's.

To add a game, add one line to EXTERNAL_GAMES.
"""

import os
import subprocess
import sys
import tempfile
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk
from typing import NamedTuple, Tuple

from quick_tk import QuickApp, ToolView
from TKBlackjack import CANVAS_HEIGHT, launch_blackjack
from TKKlondike import Klondike
from TKPyramid import Pyramid
from TKSpider import Spider

CONSOLE_TITLE = "TK Game Console"
CONSOLE_SIZE = "900x780"

ARCADE_DIR = Path(__file__).resolve().parent / "arcade" / "Tutorial1"
LOG_DIR = Path(tempfile.gettempdir()) / "TKGameConsole"


class ExternalGame(NamedTuple):
    name: str
    folder: str  # working directory, relative to ARCADE_DIR
    args: Tuple[str, ...]  # arguments for the Python interpreter
    venv: str = ""  # folder (relative to ARCADE_DIR) whose .venv must run the game


EXTERNAL_GAMES = (
    ExternalGame("Platformer", ".", ("platformer.py",)),
    ExternalGame("PyMunk Platformer", ".", ("pymunk_platformer.py",)),
    ExternalGame("Dungeon Game", "Dungeon Game", ("game.py",)),
    ExternalGame("FlapPy Bird", "FlapPy-Bird", ("flappy.py",)),
    ExternalGame("MiniJam160 Light", "MiniJam160-Light", ("-m", "mj160"), venv="MiniJam160-Light"),
    ExternalGame("PhotoShip", "PhotoShip", ("main.py",)),
    ExternalGame("Knife Hit", "python-knife-hit/knifehit", ("knifehit.py",)),
    ExternalGame("Stellar Arena", "Stellar-Arena", ("StellarArena.py",)),
    # The empty argument is the seed: blank means random, with no console prompt.
    ExternalGame("Sweeper", "sweeper", ("-m", "sweep", "")),
    ExternalGame("Temporum", "Temporum", ("main.py",)),
    ExternalGame("Asteroids", "asteroids", ("source/__main__.py",)),
    ExternalGame("The Great Skeleton War", "The Great Skeleton War", ("lab_12.py",)),
)


def game_python(game: ExternalGame) -> str:
    """Return the interpreter for a game: its own .venv if it needs one."""
    if game.venv:
        return str(ARCADE_DIR / game.venv / ".venv" / "Scripts" / "python.exe")
    # Use python.exe even when the console itself was started with pythonw.exe.
    executable = Path(sys.executable)
    if executable.name.lower() == "pythonw.exe":
        executable = executable.with_name("python.exe")
    return str(executable)


def start_game(game: ExternalGame):
    """Start an external game. Returns (process, log_path)."""
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    log_path = LOG_DIR / f"{game.name.replace(' ', '_')}.log"
    env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
    with log_path.open("w", encoding="utf-8") as log:
        process = subprocess.Popen(
            [game_python(game), *game.args],
            cwd=ARCADE_DIR / game.folder,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    return process, log_path


class GameMenu(ToolView):
    """Felt-table launcher for the available games."""
    """Felt-table launcher for the available games."""

    title = "Games"
    CARD_GAMES = ("Blackjack", "Klondike", "Pyramid", "Spider")
    GAME_CHOICES = CARD_GAMES + tuple(game.name for game in EXTERNAL_GAMES)
    FELT = "#0d472a"
    RAIL = "#3b2411"
    GOLD = "#e5c158"
    ROW_HEIGHT = 52
    ROW_GAP = 8
    ROW_TOP = 14

    def build_ui(self):
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        self.selected_index = getattr(self.app, "menu_selected_index", 0)
        self.running_game = None

        self.table = tk.Canvas(
            self, bg=self.FELT, highlightthickness=0, height=CANVAS_HEIGHT
        )
        self.table.grid(row=0, column=0, sticky="nsew")
        self.table.bind("<Configure>", self._draw_table)

        self.marquee_panel = tk.Frame(
            self, bg="#0b3824", highlightbackground=self.GOLD, highlightthickness=2
        )
        self.marquee_panel.place(
            relx=0.25, rely=0.31, relwidth=0.5, relheight=0.62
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
        self.marquee.bind("<Configure>", self._on_marquee_resize)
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
            width / 2, height * 0.14, text="GAME CONSOLE",
            fill=self.GOLD, font=("Segoe UI", 30, "bold"), tags="felt"
        )
        self.table.create_text(
            width / 2, height * 0.24, text="Choose your game",
            fill="#d3ddce", font=("Segoe UI", 15), tags="felt"
        )
        self.table.tag_lower("felt")

    def _render_choices(self, event=None):
        self.marquee.delete("choice")
        width = max(self.marquee.winfo_width(), 240)
        step = self.ROW_HEIGHT + self.ROW_GAP
        for index, game_name in enumerate(self.GAME_CHOICES):
            top = self.ROW_TOP + index * step
            is_selected = index == self.selected_index
            is_next = index == (self.selected_index + 1) % len(self.GAME_CHOICES)
            fill = "#174f32" if is_selected else "#0b3824"
            outline = self.GOLD if is_selected else "#45634d"
            text_color = self.GOLD if is_selected else (
                "#829888" if is_next else "#c6d5c8"
            )
            tags = ("choice", f"choice-{index}")
            self.marquee.create_rectangle(
                12, top, width - 12, top + self.ROW_HEIGHT,
                fill=fill, outline=outline, width=3 if is_selected else 1,
                tags=tags
            )
            self.marquee.create_text(
                width / 2, top + self.ROW_HEIGHT / 2, text=game_name,
                fill=text_color,
                font=("Segoe UI", 18, "bold" if is_selected else "normal"),
                tags=tags
            )
            self.marquee.tag_bind(
                f"choice-{index}", "<Button-1>",
                lambda event, choice=index: self._launch_choice(choice)
            )
        self.marquee.configure(scrollregion=(0, 0, width, self._total_height()))

    def _total_height(self):
        return 28 + len(self.GAME_CHOICES) * (self.ROW_HEIGHT + self.ROW_GAP)

    def _on_marquee_resize(self, event=None):
        self._render_choices()
        self._show_selection()

    def _show_selection(self):
        """Scroll just far enough to keep the selected row visible."""
        view_height = self.marquee.winfo_height()
        top = self.ROW_TOP + self.selected_index * (self.ROW_HEIGHT + self.ROW_GAP)
        bottom = top + self.ROW_HEIGHT
        view_top = self.marquee.canvasy(0)
        if top - self.ROW_GAP < view_top:
            self.marquee.yview_moveto((top - self.ROW_TOP) / self._total_height())
        elif bottom + self.ROW_GAP > view_top + view_height:
            self.marquee.yview_moveto(
                (bottom + self.ROW_TOP - view_height) / self._total_height()
            )

    def _set_selection(self, index):
        self.selected_index = index
        self._render_choices()
        self._show_selection()

    def _select_previous(self, event=None):
        self._set_selection((self.selected_index - 1) % len(self.GAME_CHOICES))
        return "break"

    def _select_next(self, event=None):
        self._set_selection((self.selected_index + 1) % len(self.GAME_CHOICES))
        return "break"

    def _scroll_marquee(self, event):
        self.marquee.yview_scroll(-40 if event.delta > 0 else 40, "units")
        return "break"

    def _launch_selected(self, event=None):
        self._launch_choice(self.selected_index)
        return "break"

    def _launch_choice(self, index):
        if self.running_game:
            return
        app = self.app
        app.menu_selected_index = self.selected_index = index
        game_name = self.GAME_CHOICES[index]

        if game_name in self.CARD_GAMES:
            app.return_to_game_menu = lambda app=app: launch_game_menu(app)
            if game_name in ("Klondike", "Pyramid", "Spider"):
                app.root.title(CONSOLE_TITLE)
                app.root.geometry(CONSOLE_SIZE)
                app.set_single_tool(Pyramid if game_name == "Pyramid" else Spider if game_name == "Spider" else Klondike)
            else:
                launch_blackjack(app)
        else:
            self._render_choices()
            self._run_external(EXTERNAL_GAMES[index - len(self.CARD_GAMES)])

    def _run_external(self, game):
        try:
            process, log_path = start_game(game)
        except OSError as error:
            messagebox.showerror(
                CONSOLE_TITLE, f"Could not start {game.name}:\n\n{error}"
            )
            return
        self.running_game = game
        self.set_status(f"Playing {game.name}...")
        self.app.root.withdraw()
        self._watch_game(game, process, log_path)

    def _watch_game(self, game, process, log_path):
        """Poll until the game exits, keeping Tk's event loop responsive."""
        exit_code = process.poll()
        if exit_code is None:
            self.after(200, self._watch_game, game, process, log_path)
            return

        self.running_game = None
        root = self.app.root
        root.deiconify()
        root.lift()
        root.focus_force()
        self.marquee.focus_set()
        self._show_selection()
        if exit_code == 0:
            self.set_status(f"{game.name} closed.")
            return

        self.set_status(f"{game.name} stopped with an error.")
        log_tail = log_path.read_text(encoding="utf-8", errors="replace")[-1500:]
        messagebox.showerror(
            CONSOLE_TITLE,
            f"{game.name} stopped with exit code {exit_code}.\n\n"
            f"{log_tail}\n\nFull log: {log_path}",
        )


def launch_game_menu(app: QuickApp):
    """Display the game launcher inside an existing QuickApp."""
    app.root.title(CONSOLE_TITLE)
    app.root.geometry(CONSOLE_SIZE)
    return app.set_single_tool(GameMenu)


if __name__ == "__main__":
    app = QuickApp(title=CONSOLE_TITLE, size=(900, 600), theme="Dark Obsidian")
    launch_game_menu(app)
    app.run()
