"""turtle_gui.py - the Turtle Studio window: design 3D objects by hand with a turtle.

A Tk window on top of turtle_session.TurtleSession (all logic lives there, headless-tested):
  Console   type LOGO, Enter runs it (Up/Down = history); output / errors are listed above
  Pad       buttons + keys for move / turn / pitch / roll / pen / fill / stamp, a command line, and
            a 3D VIEW (turtle_view.py) you can rotate / pan / zoom and click (click = goto,
            Shift+click = jump without drawing, right-click = fire the program's `onscreenclick`)
  Pen       every property of the turtle in a form (colours, radius, sides, fill mode + thickness,
            speed, cursor shape, joints, pen, visible, and the pose x y z heading pitch roll)
  Script    the design as LOGO text - edit it and Rebuild
and a bottom row: Undo / Clear / Reset / Open / Add / Save / Commit-to-scene.

The drawing shows live in the 3D view (Tk canvas and Taichi preview alike) as a ghost via
app.ghosts, so nothing touches taichi_preview.  Commit turns it into normal mesh3d scene
objects - move / rotate / scale / group / CSG / hollow / replicate / STL-OBJ export all work.

`app` needs: .root .ghosts .redraw() .refresh() .save() .pick(var, parent) .turtle_adapter()
(and optionally .open_help(topic)); see viewer3d.App.open_turtle_studio.
"""
import os
import re
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import turtle3d
from turtle_core import TurtleError, MESH_DIRS
from turtle_session import TurtleSession, FILL_MODES, SHAPES
from turtle_view import TurtleView, tidy

HERE = os.path.dirname(os.path.abspath(__file__))
AUTOSAVE = os.path.join(HERE, "turtle_studio_autosave.logo")
BG, FG, ACC = "#1e2127", "#d7dae0", "#5c9cf5"


class TurtleStudioWindow:
    """The Turtle Studio window (one per app; reopening raises the existing one)."""

    def __init__(self, app, session=None, autosave=AUTOSAVE, ask_restore=True):
        self.app = app
        self.autosave = autosave
        self.s = session or TurtleSession(base_dir=turtle3d.LIB_DIR if os.path.isdir(turtle3d.LIB_DIR) else HERE)
        self.top = tk.Toplevel(app.root)
        self.top.title("Turtle Studio - design a 3D object with a turtle")
        self.top.geometry("620x820")
        self.top.protocol("WM_DELETE_WINDOW", self.close)
        self._hist, self._hpos = [], 0
        self._ghost_ids = set()
        self._pending = None
        self.vars = {}
        self.v_cmd = tk.StringVar(master=self.top)     # shared by the Console and Pad command lines
        self._build()
        self.top.bind("<Key>", self._on_key)
        self.top.bind("<Control-z>", lambda _e: self.undo())
        self.top.bind("<F1>", lambda _e: self.help("turtle commands"))
        self._bind_view_keys()
        keep, self.autosave = self.autosave, None    # the first paint must not blank the saved design
        self.sync()
        self.autosave = keep
        self.say("Turtle Studio ready.  Type LOGO below (e.g.  pensize 2  color red  fd 20  rt 90  fd 10)\n"
                 "or use the Pad / Pen tabs (the Pad has a 3D view).  F1 = list of all commands and keys.\n"
                 "Commit sends the drawing to the scene.", "dim")
        if ask_restore:
            self._offer_restore()

    # ================================================================ layout
    def _build(self):
        top = self.top
        self.status = ttk.Label(top, text="", anchor="w", font=("Consolas", 9))
        self.status.pack(fill="x", padx=6, pady=(6, 0))
        self.nb = nb = ttk.Notebook(top)
        nb.pack(fill="both", expand=True, padx=6, pady=4)
        self._build_console(nb)
        self._build_pad(nb)
        self._build_pen(nb)
        self._build_script(nb)
        self._build_bottom(top)

    def _build_console(self, nb):
        f = ttk.Frame(nb)
        nb.add(f, text="Console")
        self.out = tk.Text(f, height=20, bg=BG, fg=FG, insertbackground=FG, font=("Consolas", 10),
                           wrap="word", state="disabled")
        sb = ttk.Scrollbar(f, command=self.out.yview)
        self.out.configure(yscrollcommand=sb.set)
        self.out.tag_configure("cmd", foreground=ACC)
        self.out.tag_configure("err", foreground="#ff6b6b")
        self.out.tag_configure("dim", foreground="#7f848e")
        self.out.tag_configure("ok", foreground="#98c379")
        row = ttk.Frame(f)
        row.pack(side="bottom", fill="x", pady=(4, 0))
        ttk.Label(row, text="turtle>").pack(side="left")
        self.entry = ttk.Entry(row, textvariable=self.v_cmd)
        self.entry.pack(side="left", fill="x", expand=True, padx=4)
        ttk.Button(row, text="Run", command=self.run_entry).pack(side="left")
        self.entry.bind("<Return>", lambda _e: self.run_entry())
        self.entry.bind("<Up>", lambda _e: self._history(-1))
        self.entry.bind("<Down>", lambda _e: self._history(1))
        sb.pack(side="right", fill="y")
        self.out.pack(side="left", fill="both", expand=True)
        self.entry.focus_set()

    def _build_pad(self, nb):
        f = ttk.Frame(nb)
        nb.add(f, text="Pad")
        r = ttk.Frame(f)
        r.pack(fill="x", pady=4)
        self.v_step, self.v_turn = tk.StringVar(value="10"), tk.StringVar(value="15")
        ttk.Label(r, text="Step").pack(side="left")
        ttk.Entry(r, textvariable=self.v_step, width=7).pack(side="left", padx=(2, 10))
        ttk.Label(r, text="Turn (deg)").pack(side="left")
        ttk.Entry(r, textvariable=self.v_turn, width=7).pack(side="left", padx=2)
        grid = ttk.Frame(f)
        grid.pack(fill="x")
        S, T = self.v_step, self.v_turn
        pad = [
            [("Forward (Up)", lambda: self.cmd(f"fd {S.get()}")), ("Back (Down)", lambda: self.cmd(f"bk {S.get()}")),
             ("Left (Left)", lambda: self.cmd(f"lt {T.get()}")), ("Right (Right)", lambda: self.cmd(f"rt {T.get()}"))],
            [("Pitch up (PgUp)", lambda: self.cmd(f"up {T.get()}")), ("Pitch down (PgDn)", lambda: self.cmd(f"down {T.get()}")),
             ("Roll left (,)", lambda: self.cmd(f"roll -{T.get()}")), ("Roll right (.)", lambda: self.cmd(f"roll {T.get()}"))],
            [("Pen up/down (Space)", self.toggle_pen), ("Home (Home)", lambda: self.cmd("home")),
             ("Dot", lambda: self.cmd("dot")), ("Stamp", lambda: self.cmd("stamp"))],
            [("Begin fill", lambda: self.cmd("beginfill")), ("End fill", lambda: self.cmd("endfill")),
             ("Circle (r=Step)", lambda: self.cmd(f"circle {S.get()}")), ("Vert. circle", lambda: self.cmd(f"circlev {S.get()}"))],
            [("Begin poly", lambda: self.cmd("begin_poly")), ("End poly", lambda: self.cmd("end_poly"))],
            [("Cube (s=Step)", lambda: self.cmd(f"cube {S.get()}")), ("Sphere (r=Step)", lambda: self.cmd(f"sphere {S.get()}")),
             ("Undo (Ctrl+Z)", self.undo), ("Clear drawing", self.clear)],
        ]
        for ri, row in enumerate(pad):
            for ci, (txt, fn) in enumerate(row):
                ttk.Button(grid, text=txt, command=fn).grid(row=ri, column=ci, sticky="we", padx=1, pady=1)
        for ci in range(4):
            grid.columnconfigure(ci, weight=1)
        # beside Begin / End poly: a name box that saves the recorded polygon as a stamp shape
        poly_row = next(i for i, row in enumerate(pad) if row[0][0] == "Begin poly")
        box = ttk.Frame(grid)
        box.grid(row=poly_row, column=2, sticky="we", padx=1)
        ttk.Label(box, text="Name").pack(side="left", padx=(4, 2))
        self.v_shape_name = tk.StringVar()
        name = ttk.Entry(box, textvariable=self.v_shape_name, width=8)
        name.pack(side="left", fill="x", expand=True)
        name.bind("<Return>", lambda _e: self.save_shape())
        ttk.Button(grid, text="Save shape", command=self.save_shape).grid(row=poly_row, column=3, sticky="we",
                                                                          padx=1, pady=1)
        # a mesh file, drawn at the turtle with the scale beside it
        ttk.Button(grid, text="Load STL…", command=self.load_stl).grid(row=len(pad), column=0, sticky="we",
                                                                       padx=1, pady=1)
        box = ttk.Frame(grid)
        box.grid(row=len(pad), column=1, sticky="we", padx=1)
        ttk.Label(box, text="Scale").pack(side="left", padx=(4, 2))
        self.v_stl_scale = tk.StringVar(value="1")
        ttk.Entry(box, textvariable=self.v_stl_scale, width=8).pack(side="left", fill="x", expand=True)
        bar = ttk.Frame(f)
        bar.pack(fill="x", pady=(8, 0))
        ttk.Label(bar, text="3D view").pack(side="left", padx=(0, 8))
        self.view = TurtleView(f, self.s, self._view_goto, self._view_click)
        for txt, name in (("Top", "top"), ("Front", "front"), ("Side", "side"), ("Iso", "iso")):
            ttk.Button(bar, text=txt, width=6, command=lambda n=name: self.view.preset(n)).pack(side="left", padx=1)
        ttk.Button(bar, text="Fit", width=6, command=self.view.fit).pack(side="left", padx=1)
        ttk.Label(f, text="drag = rotate    right-drag = pan    wheel = zoom\n"
                          "click = goto    Shift+click = jump, no line    right-click = onscreenclick",
                  foreground="#7f848e").pack(anchor="w", pady=(2, 0))
        row = ttk.Frame(f)
        row.pack(side="bottom", fill="x")
        ttk.Label(row, text="turtle>").pack(side="left")
        entry = ttk.Entry(row, textvariable=self.v_cmd)
        entry.pack(side="left", fill="x", expand=True, padx=4)
        ttk.Button(row, text="Run", command=self.run_entry).pack(side="left")
        entry.bind("<Return>", lambda _e: self.run_entry())
        entry.bind("<Up>", lambda e: None if e.state & 0x0004 else self._history(-1))
        entry.bind("<Down>", lambda e: None if e.state & 0x0004 else self._history(1))
        self.v_last = tk.StringVar()
        ttk.Label(f, textvariable=self.v_last, foreground="#5c6370", anchor="w").pack(side="bottom", fill="x")
        self.view.canvas.pack(fill="both", expand=True, pady=4)
        self._pad_tab = f
        nb.bind("<<NotebookTabChanged>>", self._tab_changed)

    def _tab_changed(self, _e=None):
        """Showing the Pad: draw the view and give it the keyboard, so the movement keys work."""
        if self.nb.select() == str(self._pad_tab):
            self.view.canvas.focus_set()
            self.view.draw()

    def _build_pen(self, nb):
        f = ttk.Frame(nb)
        nb.add(f, text="Pen / properties")
        ttk.Label(f, text="Edit then press Apply - only the boxes you changed are sent.",
                  foreground="#7f848e").grid(row=0, column=0, columnspan=4, sticky="w", pady=(2, 6))
        rows = [("pencolor", "Pen colour", "color"), ("fillcolor", "Fill colour", "color"),
                ("pensize", "Pen radius (tube)", "num"), ("detail", "Sides per tube", "num"),
                ("fillmode", "Fill mode", FILL_MODES), ("fillthick", "Fill thickness (0 = flat sheet)", "num"),
                ("speed", "Speed (0-10, cosmetic)", "num"), ("shape", "Cursor shape", SHAPES),
                ("fontsize", "Text height", "num")]
        r = 1
        for key, label, kind in rows:
            ttk.Label(f, text=label).grid(row=r, column=0, sticky="w", padx=4, pady=2)
            v = self.vars[key] = tk.StringVar()
            if kind == "color":
                box = ttk.Frame(f)
                ttk.Entry(box, textvariable=v, width=14).pack(side="left")
                ttk.Button(box, text="...", width=3, command=lambda v=v: self.app.pick(v, self.top)).pack(side="left", padx=2)
                box.grid(row=r, column=1, sticky="w")
            elif kind == "num":
                ttk.Entry(f, textvariable=v, width=10).grid(row=r, column=1, sticky="w")
            else:
                box = ttk.Combobox(f, textvariable=v, values=list(kind), width=12, state="readonly")
                box.grid(row=r, column=1, sticky="w")
                if key == "shape":              # re-read on every open, so addshape names show up
                    box.configure(postcommand=lambda b=box: b.configure(values=self.shape_names()))
                    self.shape_box = box
            r += 1
        for key, label in (("joints", "Round joints between tube segments"), ("pen", "Pen down (drawing)"),
                           ("visible", "Show the turtle cursor")):
            v = self.vars[key] = tk.BooleanVar()
            ttk.Checkbutton(f, text=label, variable=v).grid(row=r, column=0, columnspan=3, sticky="w", padx=4)
            r += 1
        ttk.Separator(f).grid(row=r, column=0, columnspan=4, sticky="we", pady=6)
        r += 1
        ttk.Label(f, text="Pose (moving here does not draw)").grid(row=r, column=0, columnspan=3, sticky="w", padx=4)
        r += 1
        pr = ttk.Frame(f)
        pr.grid(row=r, column=0, columnspan=4, sticky="w", padx=4)
        for i, (key, label) in enumerate((("x", "x"), ("y", "y"), ("z", "z"),
                                          ("heading", "heading"), ("pitch", "pitch"), ("roll", "roll"))):
            v = self.vars[key] = tk.StringVar()
            ttk.Label(pr, text=label).grid(row=i // 3 * 2, column=i % 3, sticky="w", padx=2)
            ttk.Entry(pr, textvariable=v, width=9).grid(row=i // 3 * 2 + 1, column=i % 3, padx=2, pady=(0, 4))
        r += 1
        bb = ttk.Frame(f)
        bb.grid(row=r, column=0, columnspan=4, sticky="w", pady=8, padx=4)
        ttk.Button(bb, text="Apply", command=self.apply_props).pack(side="left", padx=2)
        ttk.Button(bb, text="Revert boxes", command=self.sync_props).pack(side="left", padx=2)
        self._pen_base = {}

    def shape_names(self):
        """Built-in cursor/stamp shapes, then the ones made with addshape."""
        return list(SHAPES) + sorted(set(self.s.st.user_shapes) - set(SHAPES))

    def _build_script(self, nb):
        f = ttk.Frame(nb)
        nb.add(f, text="Script")
        self.script = tk.Text(f, bg=BG, fg=FG, insertbackground=FG, font=("Consolas", 10), wrap="none", undo=True)
        sy = ttk.Scrollbar(f, command=self.script.yview)
        self.script.configure(yscrollcommand=sy.set)
        bb = ttk.Frame(f)
        bb.pack(side="bottom", fill="x", pady=4)
        ttk.Button(bb, text="Show current design", command=self.show_script).pack(side="left", padx=2)
        ttk.Button(bb, text="Rebuild from this text", command=self.rebuild_from_script).pack(side="left", padx=2)
        ttk.Button(bb, text="Run this text (add)", command=self.run_script_text).pack(side="left", padx=2)
        sy.pack(side="right", fill="y")
        self.script.pack(side="left", fill="both", expand=True)

    def _build_bottom(self, top):
        b = ttk.Frame(top)
        b.pack(fill="x", padx=6, pady=(0, 4))
        for txt, fn in (("Undo", self.undo), ("Clear drawing", self.clear), ("Reset", self.reset),
                        ("Open .logo…", self.open_file), ("Add .logo…", lambda: self.open_file(replace=False)),
                        ("Save .logo…", self.save_file)):
            ttk.Button(b, text=txt, command=fn).pack(side="left", padx=1)
        ttk.Button(b, text="Commands (F1)", command=lambda: self.help("turtle commands")).pack(side="right", padx=1)
        c = ttk.LabelFrame(top, text="Commit to the scene")
        c.pack(fill="x", padx=6, pady=(0, 6))
        self.v_prefix = tk.StringVar(value="")
        self.v_bake = tk.BooleanVar(value=True)
        self.v_clear = tk.BooleanVar(value=True)
        ttk.Label(c, text="Name prefix").pack(side="left", padx=4)
        ttk.Entry(c, textvariable=self.v_prefix, width=12).pack(side="left")
        ttk.Checkbutton(c, text="Fuse into solids", variable=self.v_bake).pack(side="left", padx=6)
        ttk.Checkbutton(c, text="Clear drawing after", variable=self.v_clear).pack(side="left")
        ttk.Button(c, text="Commit", command=self.commit).pack(side="right", padx=4, pady=3)
        ttk.Button(c, text="Help", command=lambda: self.help()).pack(side="right")
    # ================================================================ console
    def say(self, text, tag=""):
        """Append a line to the console (results and errors also show under the Pad's 3D view)."""
        if tag != "cmd" and hasattr(self, "v_last"):
            self.v_last.set(text.strip().split("\n")[0][:110])
        self.out.configure(state="normal")
        self.out.insert("end", text + "\n", tag)
        self.out.configure(state="disabled")
        self.out.see("end")

    def run_entry(self):
        """Run the console entry (Enter)."""
        text = self.v_cmd.get()
        if not text.strip():
            return
        self._hist.append(text)
        self._hpos = len(self._hist)
        self.v_cmd.set("")
        self.cmd(text)

    def _history(self, d):
        if not self._hist:
            return "break"
        self._hpos = max(0, min(len(self._hist), self._hpos + d))
        self.v_cmd.set(self._hist[self._hpos] if self._hpos < len(self._hist) else "")
        self.entry.icursor("end")
        return "break"

    def cmd(self, text, echo=True):
        """Run LOGO text through the session, show the result, refresh everything.  Returns ok."""
        if echo:
            self.say("> " + text.replace("\n", "\n  "), "cmd")
        try:
            r = self.s.run(text)
        except TurtleError as exc:
            self.say(f"  error: {exc}", "err")
            self.sync()
            return False
        if r:
            self.say("  " + str(r), "ok" if not r.printed else "")
        self.sync()
        return True

    def save_shape(self):
        """addshape with the name from the Pad's box (ends the polygon first if still recording)."""
        name = self.v_shape_name.get().strip().lower()
        if not re.fullmatch(r"\d*[a-z_][a-z0-9_]*", name):
            self.say("  type a shape name first: letters, digits and _ with no spaces", "err")
            return False
        if name in SHAPES or name == "blank":
            self.say(f"  '{name}' is a built-in shape - pick another name", "err")
            return False
        recording = self.s.t.poly is not None
        if not self.cmd(f"end_poly addshape {name}" if recording else f"addshape {name}"):
            return False
        self.say(f"  saved shape '{name}' - to use it: shape {name}, then Stamp", "ok")
        return True

    def undo(self):
        """Undo the last console line / pad action."""
        n = self.s.undo()
        self.say("  undone" if n else "  nothing to undo", "dim")
        self.sync()

    def clear(self):
        """Erase the drawing (the turtle keeps its place and pen)."""
        self.s.clear()
        self.say("  drawing cleared (pen and position kept)", "dim")
        self.sync()

    def reset(self):
        """Start over: new turtle at the origin, nothing drawn."""
        if self.s.history and not messagebox.askyesno("Turtle Studio", "Throw away the whole design and start over?",
                                                      parent=self.top):
            return
        self.s.reset()
        self.say("  reset - new turtle at the origin", "dim")
        self.sync()

    def toggle_pen(self):
        """Pen up if down, down if up."""
        self.cmd("pu" if self.s.t.pen else "pd")

    # ================================================================ keys / 3D view
    def _typing(self):
        w = self.top.focus_get()
        return isinstance(w, (tk.Entry, ttk.Entry, tk.Text, ttk.Combobox, tk.Spinbox))

    def _on_key(self, e):
        if self._typing():
            return None
        S, T = self.v_step.get(), self.v_turn.get()
        keymap = {"Up": f"fd {S}", "Down": f"bk {S}", "Left": f"lt {T}", "Right": f"rt {T}",
                  "Prior": f"up {T}", "Next": f"down {T}", "comma": f"roll -{T}", "period": f"roll {T}",
                  "Home": "home"}
        if e.keysym in keymap:
            self.cmd(keymap[e.keysym], echo=False)
            return "break"
        if e.keysym == "space":
            self.toggle_pen()
            return "break"
        if e.char and e.char.isprintable():
            try:
                if self.s.key(e.char):
                    self.sync()
            except TurtleError as exc:
                self.say(f"  error in onkey '{e.char}': {exc}", "err")
        return None

    def _view_key(self, action, *args, always=False):
        """A Ctrl+key view command.  Ctrl+arrows are left alone while editing text."""
        if not always and self._typing():
            return None
        getattr(self.view, action)(*args)
        return "break"

    def _bind_view_keys(self):
        for key, action, args in (("Left", "rotate", (-15, 0)), ("Right", "rotate", (15, 0)),
                                  ("Up", "rotate", (0, 15)), ("Down", "rotate", (0, -15))):
            self.top.bind(f"<Control-{key}>", lambda _e, a=action, g=args: self._view_key(a, *g))
        for key, action, args in (("Key-1", "preset", ("top",)), ("Key-2", "preset", ("front",)),
                                  ("Key-3", "preset", ("side",)), ("Key-4", "preset", ("iso",)),
                                  ("Key-0", "fit", ()), ("equal", "zoom", (1.25,)), ("plus", "zoom", (1.25,)),
                                  ("minus", "zoom", (0.8,))):
            self.top.bind(f"<Control-{key}>", lambda _e, a=action, g=args: self._view_key(a, *g, always=True))

    def _view_goto(self, p, jump):
        """A click in the 3D view: go (or jump) to that point on the work plane."""
        self.cmd(f"{'teleport' if jump else 'goto'} " + " ".join(tidy(v) for v in p))

    def _view_click(self, p):
        """A right-click in the 3D view: fire the program's onscreenclick handlers."""
        try:
            n = self.s.click(float(p[0]), float(p[1]), float(p[2]))
        except TurtleError as exc:
            self.say(f"  error in onscreenclick: {exc}", "err")
            return
        self.say("  click at " + ", ".join(f"{v:.3g}" for v in p) + ": "
                 + (f"{n} handler(s) ran" if n else "no onscreenclick handler"), "dim")
        self.sync()

    def draw_view(self):
        """Redraw the 3D view if it is on screen (it is drawn afresh when its tab is shown)."""
        if self.view.canvas.winfo_ismapped():
            self.view.draw()

    # ================================================================ properties form
    def sync_props(self):
        """Fill the Pen tab from the turtle's current state."""
        p = self.s.props()
        self._pen_base = dict(p)
        for k, v in self.vars.items():
            if isinstance(v, tk.BooleanVar):
                v.set(bool(p[k]))
            else:
                x = p[k]
                v.set(f"{x:.6g}" if isinstance(x, float) else str(x))

    def apply_props(self):
        """Send the changed boxes of the Pen tab to the turtle."""
        base, kw = self._pen_base, {}
        for k, v in self.vars.items():
            now = v.get()
            if isinstance(v, tk.BooleanVar):
                if bool(now) != bool(base.get(k)):
                    kw[k] = bool(now)
                continue
            now = str(now).strip()
            old = base.get(k)
            was = f"{old:.6g}" if isinstance(old, float) else str(old)
            if now == "" or now == was:
                continue
            if k in ("pencolor", "fillcolor", "fillmode", "shape"):
                kw[k] = now
            else:
                try:
                    kw[k] = float(now)
                except ValueError:
                    self.say(f"  '{now}' is not a number for {k}", "err")
                    return
        if not kw:
            self.say("  nothing changed", "dim")
            return
        try:
            lines = self.s.set(**kw)
        except TurtleError as exc:
            self.say(f"  error: {exc}", "err")
            self.sync()
            return
        for ln in lines:
            self.say("> " + ln, "cmd")
        self.sync()

    # ================================================================ script / files
    def show_script(self):
        """Put the current design's LOGO into the Script tab."""
        self.script.delete("1.0", "end")
        self.script.insert("1.0", self.s.source())

    def rebuild_from_script(self):
        """Throw the design away and rebuild it from the Script tab's text."""
        text = self.script.get("1.0", "end")
        keep = self.s.source()
        self.s.reset()
        if self.cmd(text, echo=False):
            self.say("  rebuilt from the Script tab", "ok")
        else:
            self.s.reset()
            self.cmd(keep, echo=False) if keep.strip() else None
            self.say("  (your previous design was put back)", "dim")

    def run_script_text(self):
        """Add the Script tab's text to the design as one more step."""
        self.cmd(self.script.get("1.0", "end"), echo=False)

    def open_file(self, replace=True):
        """Load a .logo file (replace the design, or add it on)."""
        path = filedialog.askopenfilename(
            parent=self.top, title="Open a turtle design",
            initialdir=turtle3d.LIB_DIR if os.path.isdir(turtle3d.LIB_DIR) else HERE,
            filetypes=[("Turtle scripts", "*.logo *.txt"), ("All files", "*.*")])
        if path:
            self.load_path(path, replace)

    def load_path(self, path, replace=True):
        """Load `path` into the session."""
        keep = self.s.source() if replace else None
        try:
            self.s.load(path, replace=replace)
        except (TurtleError, OSError) as exc:
            self.say(f"  error: {exc}", "err")
            if replace:
                self.s.reset()
                if keep and keep.strip():
                    self.s.run(keep)
            self.sync()
            return False
        self.say(f"  {'opened' if replace else 'added'} {path}", "ok")
        self.sync()
        return True

    def load_stl(self):
        """Pick an STL/OBJ file and draw it at the turtle."""
        path = filedialog.askopenfilename(
            parent=self.top, title="Load a mesh at the turtle", initialdir=getattr(self, "_mesh_dir", HERE),
            filetypes=[("Mesh files", "*.stl *.stla *.obj"), ("All files", "*.*")])
        if not path:
            return False
        self._mesh_dir = os.path.dirname(path)
        return self.add_mesh(path)

    def add_mesh(self, path):
        """Run `loadstl` for `path`, so the design (and a saved .logo) refers to the file."""
        try:
            scale = float(self.v_stl_scale.get().strip() or 1)
        except ValueError:
            self.say("  the STL scale must be a number", "err")
            return False
        name = os.path.abspath(path)
        try:                    # short name only for the standard folders: those still work after a restart
            base, folder = os.path.basename(name), os.path.dirname(name)
            if (any(os.path.isdir(d) and os.path.samefile(d, folder) for d in MESH_DIRS)
                    and os.path.samefile(self.s.st.find_mesh(base), name)):
                name = base
        except (TurtleError, OSError):
            pass
        name = name.replace("\\", "/")
        return self.cmd(f'loadstl "{name}"' + ("" if scale == 1 else f" {scale:g}"))

    def save_file(self):
        """Save the design as a .logo file."""
        path = filedialog.asksaveasfilename(
            parent=self.top, title="Save the turtle design", defaultextension=".logo",
            initialdir=turtle3d.LIB_DIR if os.path.isdir(turtle3d.LIB_DIR) else HERE,
            filetypes=[("Turtle scripts", "*.logo"), ("All files", "*.*")])
        if path:
            self.say("  " + self.s.save(path), "ok")

    # ================================================================ scene
    def commit(self):
        """Turn the drawing into scene objects."""
        if not self.s.st.live():
            self.say("  nothing drawn yet", "dim")
            return None
        try:
            res = self.s.commit(self.app.turtle_adapter(), name_prefix=self.v_prefix.get().strip(),
                                bake=self.v_bake.get(), clear=self.v_clear.get())
        except Exception as exc:                                   # noqa: BLE001
            self.say(f"  commit failed: {exc}", "err")
            return None
        self.say("  " + str(res), "ok")
        try:
            self.app.save()
            self.app.refresh()
        except Exception as exc:                                   # noqa: BLE001
            self.say(f"  (scene refresh: {exc})", "dim")
        print(str(res))
        self.sync()
        return res

    def help(self, key="turtle studio"):
        """Open the help topic."""
        fn = getattr(self.app, "open_help", None)
        if fn:
            fn(key)

    # ================================================================ refresh
    def sync(self):
        """Update everything that shows the turtle: status, forms, 3D view, ghost, autosave."""
        p = self.s.props()
        self.status.configure(
            text=f"pos {p['x']:.4g}, {p['y']:.4g}, {p['z']:.4g}   hdg {p['heading']:.4g}  pitch {p['pitch']:.4g}  "
                 f"roll {p['roll']:.4g}   pen {'DOWN' if p['pen'] else 'up'} {p['pencolor']} r={p['pensize']:.3g}"
                 f"{'  FILLING' if p['filling'] else ''}"
                 f"{'  RECORDING POLY' if self.s.t.poly is not None else ''}\n{self.s.stats()}")
        self.sync_props()
        self.draw_view()
        self._save_auto()
        self.schedule_preview()

    def schedule_preview(self):
        """Coalesce rapid changes into one 3D-view update."""
        if self._pending is None:
            self._pending = self.top.after(30, self.update_ghost)

    def update_ghost(self):
        """Show the live drawing in the 3D view as a ghost."""
        self._pending = None
        if not self.top.winfo_exists():
            return
        try:
            pv = self.s.preview(cursor=True)
            if self.s.is_committed(getattr(self.app, "entries", ())):      # the real objects are there now
                pv = [g for g in pv if g[0].startswith("turtle cursor")]
        except Exception as exc:                                   # noqa: BLE001
            self.say(f"  (preview: {exc})", "dim")
            pv = []
        mine, self._ghost_ids = self._ghost_ids, {id(o) for _n, o in pv}
        self.app.ghosts = [g for g in self.app.ghosts if id(g[1]) not in mine] + pv
        self.app.redraw()

    def _save_auto(self):
        """Keep the design's LOGO on disk after every change (atomic) so a crash loses nothing."""
        if not self.autosave:
            return
        try:
            tmp = self.autosave + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                fh.write(self.s.source())
            os.replace(tmp, self.autosave)
        except OSError:
            pass

    def _offer_restore(self):
        try:
            if self.autosave and os.path.getsize(self.autosave) > 0 and not self.s.history:
                if messagebox.askyesno("Turtle Studio", "Restore your last unsaved turtle design?", parent=self.top):
                    with open(self.autosave, "r", encoding="utf-8") as fh:
                        text = fh.read()
                    if not self.load_path(self.autosave, replace=True):
                        # e.g. a loadstl file has moved: the failed load blanks the autosave, so keep a copy
                        kept = os.path.splitext(self.autosave)[0] + "_kept.logo"
                        with open(kept, "w", encoding="utf-8") as fh:
                            fh.write(text)
                        self.say(f"  your design was not lost - it is saved in {kept}", "err")
        except OSError:
            pass

    def close(self):
        """Close the window and take the ghost out of the 3D view (the design stays autosaved)."""
        if self._pending is not None:
            try:
                self.top.after_cancel(self._pending)
            except tk.TclError:
                pass
        mine = self._ghost_ids
        self.app.ghosts = [g for g in self.app.ghosts if id(g[1]) not in mine]
        if self.s.history:                          # an untouched window keeps the earlier autosave
            self._save_auto()
        if getattr(self.app, "turtle_studio", None) is self:
            self.app.turtle_studio = None
        self.top.destroy()
        self.app.redraw()


