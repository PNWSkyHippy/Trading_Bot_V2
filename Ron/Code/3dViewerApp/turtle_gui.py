"""turtle_gui.py - the Turtle Studio window: design 3D objects by hand with a turtle.

A Tk window on top of turtle_session.TurtleSession (all logic lives there, headless-tested):
  Console   type LOGO, Enter runs it (Up/Down = history); output / errors are listed above
  Pad       buttons + keys for move / turn / pitch / roll / pen / fill / stamp, and a PLAN VIEW you
            can click (click = goto, Shift+click = jump without drawing, right-click = fire the
            program's `onscreenclick`)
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
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import turtle3d
from turtle_core import TurtleError
from turtle_session import TurtleSession, FILL_MODES, SHAPES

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
        self._build()
        self.top.bind("<Key>", self._on_key)
        self.top.bind("<Control-z>", lambda _e: self.undo())
        self.sync()
        self.say("Turtle Studio ready.  Type LOGO below (e.g.  pensize 2  color red  fd 20  rt 90  fd 10)\n"
                 "or use the Pad / Pen tabs.  Help: F1 -> 'turtle studio'.  Commit sends it to the scene.", "dim")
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
        self.v_cmd = tk.StringVar()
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
            [("Cube (s=Step)", lambda: self.cmd(f"cube {S.get()}")), ("Sphere (r=Step)", lambda: self.cmd(f"sphere {S.get()}")),
             ("Undo (Ctrl+Z)", self.undo), ("Clear drawing", self.clear)],
        ]
        for ri, row in enumerate(pad):
            for ci, (txt, fn) in enumerate(row):
                ttk.Button(grid, text=txt, command=fn).grid(row=ri, column=ci, sticky="we", padx=1, pady=1)
        for ci in range(4):
            grid.columnconfigure(ci, weight=1)
        ttk.Label(f, text="Plan view (looking down Z):  click = goto   Shift+click = jump, no line   "
                          "right-click = onscreenclick", foreground="#7f848e").pack(anchor="w", pady=(8, 0))
        self.plan = tk.Canvas(f, width=420, height=330, bg=BG, highlightthickness=1, highlightbackground="#444")
        self.plan.pack(fill="both", expand=True, pady=4)
        self.plan.bind("<Button-1>", lambda e: self._plan_click(e, False))
        self.plan.bind("<Shift-Button-1>", lambda e: self._plan_click(e, True))
        self.plan.bind("<Button-3>", self._plan_event)
        self.plan.bind("<Button-2>", self._plan_event)
        self.plan.bind("<Configure>", lambda _e: self.draw_plan())
        self._plan_map = None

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
                ttk.Combobox(f, textvariable=v, values=list(kind), width=12, state="readonly").grid(row=r, column=1, sticky="w")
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
        """Append a line to the console."""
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

    # ================================================================ keys / plan view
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

    def _plan_xy(self, e):
        m = self._plan_map
        if not m:
            return None
        cx, cy, s = m
        return (e.x - cx) / s, -(e.y - cy) / s

    def _plan_click(self, e, jump):
        p = self._plan_xy(e)
        if p is None:
            return
        z = self.s.props()["z"]
        self.cmd(f"{'teleport' if jump else 'goto'} {p[0]:.4g} {p[1]:.4g} {z:.4g}")

    def _plan_event(self, e):
        p = self._plan_xy(e)
        if p is None:
            return
        z = self.s.props()["z"]
        try:
            n = self.s.click(p[0], p[1], z)
        except TurtleError as exc:
            self.say(f"  error in onscreenclick: {exc}", "err")
            return
        self.say(f"  click at {p[0]:.3g}, {p[1]:.3g}: " + (f"{n} handler(s) ran" if n else "no onscreenclick handler"), "dim")
        self.sync()

    def draw_plan(self):
        """Top-down sketch: footprints of the drawn pieces, the axes and the turtle."""
        c = self.plan
        c.delete("all")
        W, H = max(c.winfo_width(), 50), max(c.winfo_height(), 50)
        b = self.s.bounds()
        pos = self.s.t.p
        xs, ys = [pos[0], 0.0], [pos[1], 0.0]
        if b is not None:
            xs += [b[0][0], b[1][0]]
            ys += [b[0][1], b[1][1]]
        ext = max(max(abs(v) for v in xs + ys) * 1.15, 10.0)
        s = min(W, H) / 2.0 / ext
        cx, cy = W / 2.0, H / 2.0
        self._plan_map = (cx, cy, s)
        step = 10 ** int(__import__("math").floor(__import__("math").log10(ext / 2)))
        step = step * (5 if ext / step > 10 else 1) if ext / step > 10 else step
        g = step
        while g <= ext:
            for v in (g, -g):
                c.create_line(cx + v * s, 0, cx + v * s, H, fill="#2c313a")
                c.create_line(0, cy - v * s, W, cy - v * s, fill="#2c313a")
            g += step
        c.create_line(0, cy, W, cy, fill="#c0504d")
        c.create_line(cx, 0, cx, H, fill="#4da650")
        live = self.s.st.live()
        stride = max(1, len(live) // 3000)
        for ch in live[::stride]:
            if not len(ch.tris):
                continue
            P = ch.tris.reshape(-1, 3)
            lo, hi = P.min(axis=0), P.max(axis=0)
            col = _tk_color(self.top, ch.color)
            c.create_rectangle(cx + lo[0] * s, cy - hi[1] * s, cx + hi[0] * s, cy - lo[1] * s,
                               outline=col, fill="")
        f = self.s.t.A[:, 0]
        n = (f[0] ** 2 + f[1] ** 2) ** 0.5 or 1.0
        fx, fy = f[0] / n, f[1] / n
        px, py = cx + pos[0] * s, cy - pos[1] * s
        L = 11
        c.create_polygon(px + fx * L, py - fy * L, px - fx * L * .6 - fy * L * .6, py + fy * L * .6 - fx * L * .6,
                         px - fx * L * .6 + fy * L * .6, py + fy * L * .6 + fx * L * .6,
                         fill="#ffd866" if self.s.t.pen else "#7f848e", outline="")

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
        """Update everything that shows the turtle: status, forms, plan view, 3D ghost, autosave."""
        p = self.s.props()
        self.status.configure(
            text=f"pos {p['x']:.4g}, {p['y']:.4g}, {p['z']:.4g}   hdg {p['heading']:.4g}  pitch {p['pitch']:.4g}  "
                 f"roll {p['roll']:.4g}   pen {'DOWN' if p['pen'] else 'up'} {p['pencolor']} r={p['pensize']:.3g}"
                 f"{'  FILLING' if p['filling'] else ''}\n{self.s.stats()}")
        self.sync_props()
        self.draw_plan()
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
                    self.load_path(self.autosave, replace=True)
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
        self._save_auto()
        if getattr(self.app, "turtle_studio", None) is self:
            self.app.turtle_studio = None
        self.top.destroy()
        self.app.redraw()


def _tk_color(widget, name):
    """A Tk-safe colour for a LOGO colour name (falls back to white)."""
    try:
        widget.winfo_rgb(name)
        return name
    except tk.TclError:
        return "white"
