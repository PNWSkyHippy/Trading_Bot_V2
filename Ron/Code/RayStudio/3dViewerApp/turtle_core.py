"""turtle_core.py - the 3D turtle STUDIO: a "screen" holding turtles, a drawing and an undo journal.

Pure numpy (+ optional manifold3d), no Tk.  Everything that draws or moves goes through
`Studio.do(command, *args)`, so the LOGO interpreter (turtle3d.py), the Python `Turtle`
class (2D-turtle method names) at the bottom of this file, the viewer's Turtle Studio window
and the headless command layer all behave identically.

Frame: a turtle starts at the origin facing +X, left = +Y, up = +Z (the viewer is Z-up).
Orientation is a 3x3 matrix A with columns (forward, left, up) - no gimbal lock.
"""
import math
import os

import numpy as np

import turtle_geom as G


class TurtleError(Exception):
    """Raised for any turtle problem: bad arguments, unknown names, nothing to fill ..."""
    pass


MAX_STEPS = 2_000_000
MAX_CHUNKS = 60_000          # drawn pieces per studio (a runaway drawing loop stops here)
MAX_DEPTH = 400

HERE = os.path.dirname(os.path.abspath(__file__))
MESH_DIRS = tuple(os.path.join(HERE, *d) for d in (("turtle_lib",), (), ("meshes",), ("mcp_work", "out")))

# ---------------------------------------------------------------- the command table
# canonical name -> argument kinds, one letter each:
#   n number | w word | c colour (word, #hex or three numbers) | s text
COMMANDS = {}


def _reg(canon, kinds, *aliases):
    for n in (canon,) + aliases:
        COMMANDS[n] = (canon, kinds)


for _c in (
    ("fd", "n", "forward"), ("bk", "n", "back", "backward"), ("rt", "n", "right"),
    ("lt", "n", "left"), ("yaw", "n"), ("up", "n", "pitch"), ("down", "n"), ("roll", "n"),
    ("pu", "", "penup"), ("pd", "", "pendown"), ("home", ""),
    ("goto", "nnn", "setpos", "setposition"), ("teleport", "nnn"),
    ("setx", "n"), ("sety", "n"), ("setz", "n"), ("setheading", "n", "seth"),
    ("setpitch", "n"), ("setroll", "n"), ("setorientation", "nnn"),
    ("circle", "n"), ("arc", "nn"), ("arcs", "nnn"), ("circlev", "n"), ("arcv", "nn"),
    ("dot", "n"), ("stamp", ""), ("clearstamp", "n"), ("clearstamps", ""), ("clearstampn", "n"),
    ("undo", ""), ("setundobuffer", "n"), ("speed", "n"),
    ("reset", ""), ("clear", ""), ("clearscreen", ""), ("resetscreen", ""),
    ("pensize", "n"), ("width", "n"), ("pencolor", "c"), ("fillcolor", "c"), ("color", "c"),
    ("joints", "w"), ("detail", "n"), ("fillthick", "n"), ("fillmode", "w"),
    ("beginfill", "", "begin_fill"), ("endfill", "", "end_fill"),
    ("begin_poly", ""), ("end_poly", ""), ("addshape", "w", "register_shape"),
    ("shape", "w"), ("shapesize", "n"), ("shapestretch", "nnn"), ("shear", "n", "shearfactor"),
    ("tilt", "n"), ("settiltangle", "n"), ("shapetransform", "nnnnnnnnn"),
    ("showturtle", "", "st"), ("hideturtle", "", "ht"), ("resizemode", "w"),
    ("degrees", ""), ("radians", ""), ("fullcircle", "n"), ("mode", "w"), ("colormode", "n"),
    ("bgcolor", "c"), ("write", "s"), ("fontsize", "n"), ("clone", "w"), ("select", "w"),
    ("tracer", "n"), ("update", ""), ("delay", "n"), ("listen", ""),
    ("mainloop", "", "done", "bye", "exitonclick"), ("title", "s"),
    ("cube", "n"), ("box", "nnn"), ("sphere", "n"), ("cylinder", "nn"), ("cone", "nn"),
    ("push", ""), ("pop", ""), ("loadstl", "s"),
):
    _reg(*_c)

QUERIES = ("xcor", "ycor", "zcor", "heading", "pitch", "roll", "isdown", "filling", "isvisible",
           "pensize", "width", "fillthick", "speed", "detail", "stamps", "items")
QUERY_FUNCS = ("distance", "towards", "towardspitch")
FILL_MODES = ("auto", "slab", "hull", "flat")


# ---------------------------------------------------------------- orientation maths
def orient_matrix(h, p, r):
    """Frame (columns forward, left, up) for heading h, pitch p, roll r (radians)."""
    ch, sh, cp, sp = math.cos(h), math.sin(h), math.cos(p), math.sin(p)
    f = np.array([cp * ch, cp * sh, sp])
    l0 = np.array([-sh, ch, 0.0])
    u0 = np.cross(f, l0)
    cr, sr = math.cos(r), math.sin(r)
    return np.stack([f, l0 * cr + u0 * sr, u0 * cr - l0 * sr], axis=1)


def orient_of(A):
    """(heading, pitch, roll) in radians of a frame matrix (roll = 0 in the straight-up/down case)."""
    f, left = A[:, 0], A[:, 1]
    p = math.asin(max(-1.0, min(1.0, float(f[2]))))
    if math.cos(p) > 1e-9:
        h = math.atan2(f[1], f[0])
        l0 = np.array([-math.sin(h), math.cos(h), 0.0])
        u0 = np.cross(f, l0)
        r = math.atan2(float(left @ u0), float(left @ l0))
    else:
        h, r = math.atan2(-left[0], left[1]), 0.0
    return h, p, r


def _rot_cols(A, i, j, deg):
    """Rotate frame columns i -> j by deg (the old turn maths: col_i' = c*i + s*j)."""
    a = math.radians(deg)
    ca, sa = math.cos(a), math.sin(a)
    ci, cj = A[:, i].copy(), A[:, j].copy()
    A[:, i], A[:, j] = ci * ca + cj * sa, cj * ca - ci * sa


# ---------------------------------------------------------------- data
class Chunk:
    """One drawn piece: instance path, colour name and its closed/open triangle shells."""
    __slots__ = ("path", "color", "shells", "kind", "owner", "sid", "dead", "_tris")

    def __init__(self, path, color, tris=None, shells=None, kind="draw", owner="", sid=None):
        if shells is None:
            shells = [(np.asarray(tris, float).reshape(-1, 3, 3), True)]
        self.path, self.color, self.shells = path, color, shells
        self.kind, self.owner, self.sid, self.dead, self._tris = kind, owner, sid, False, None

    @property
    def tris(self):
        """All triangles of the chunk as one (T,3,3) array."""
        if self._tris is None:
            self._tris = (np.concatenate([s for s, _ok in self.shells]) if self.shells
                          else np.zeros((0, 3, 3)))
        return self._tris


class TState:
    """One turtle: pose, pen, colours, fill/poly recording, shape and cursor settings."""

    def __init__(self, name="turtle"):
        self.name = name
        self.p = np.zeros(3)
        self.A = np.eye(3)                 # columns: forward, left, up
        self.pen = True
        self.size = 0.5                    # pen RADIUS (width = 2 * size)
        self.pencolor = "white"
        self.fillcolor = "white"
        self.joints = True
        self.detail = 12
        self.thick = 0.0
        self.fillmode = "auto"
        self.shape = "classic"
        self.ssize = np.ones(3)
        self.shear = 0.0
        self.tilt = 0.0
        self.matrix = None
        self.visible = True
        self.speed = 3
        self.resizemode = "noresize"
        self.fontsize = 6.0
        self.fill = None                   # list of points while filling
        self.poly = None                   # list of points while recording a polygon
        self.polyfinal = []
        self.polyframe = np.eye(3)         # how the turtle pointed at begin_poly
        self.stack = []
        self.stamps = {}
        self.joint = None                  # (pos, size, color, detail) of the last joint sphere

    def style(self):
        return (self.p.copy(), self.A.copy(), self.pen, self.size, self.pencolor, self.fillcolor,
                self.joints, self.detail, self.thick, self.fillmode)

    def set_style(self, s):
        (self.p, self.A, self.pen, self.size, self.pencolor, self.fillcolor,
         self.joints, self.detail, self.thick, self.fillmode) = s


# ---------------------------------------------------------------- the studio
class Studio:
    """The "screen": turtles, the drawing (a list of Chunks), the undo journal, events."""

    def __init__(self, fill_thick=0.0):
        self.fill_thick = fill_thick
        self.chunks = []
        self.turtles = {}
        self._cur = None
        self.journal = []
        self.undo_limit = 1000
        self._ent = None
        self._compound = 0
        self.base = (np.eye(3), np.zeros(3))
        self.path = ()
        self.full = 360.0
        self.mode_ = "standard"
        self.colormode_ = 1.0
        self.bg = "white"
        self.tracer_n = 1
        self.delay_ms = 10
        self.title_ = "3D turtle"
        self.events = {}
        self.timers = []
        self.hooks = {}                    # GUI hooks: update, redraw, textinput, numinput, bgcolor
        self.log = []
        self.user_shapes = {}
        self._sid = 0
        self.steps = 0
        self.max_chunks = MAX_CHUNKS
        self.script_dir = None             # folder of the running script (loadstl looks here first)
        self.mesh_dirs = []                # more folders loadstl looks in
        self.new_turtle("turtle")

    # ---- turtles
    @property
    def t(self):
        return self._cur

    def new_turtle(self, name, like=None):
        if name in self.turtles:
            raise TurtleError(f"there is already a turtle called '{name}'")
        t = TState(name)
        t.thick = self.fill_thick
        if like is not None:
            for k in ("p", "A", "ssize"):
                setattr(t, k, getattr(like, k).copy())
            for k in ("pen", "size", "pencolor", "fillcolor", "joints", "detail", "thick", "fillmode",
                      "shape", "shear", "tilt", "visible", "speed", "resizemode", "fontsize"):
                setattr(t, k, getattr(like, k))
            t.matrix = None if like.matrix is None else like.matrix.copy()
        self.turtles[name] = t
        if self._cur is None:
            self._cur = t
        return t

    def child_state(self, parent):
        """A fresh turtle for a placed part: same pen look, own pose, not registered."""
        c = TState(parent.name)
        c.pencolor, c.fillcolor, c.size, c.detail, c.joints, c.fillmode = (
            parent.pencolor, parent.fillcolor, parent.size, parent.detail, parent.joints, parent.fillmode)
        c.thick = self.fill_thick
        c.shape, c.fontsize = parent.shape, parent.fontsize
        return c

    # ---- journal / undo
    def _act(self, stamps=False):
        """Open a new undo entry for the current turtle (once per top-level command)."""
        if self._compound:
            return self._ent
        t = self.t
        self._ent = {"t": t.name, "p": t.p.copy(), "A": t.A.copy(), "joint": t.joint,
                     "fill": None if t.fill is None else (t.fill, len(t.fill)),
                     "poly": None if t.poly is None else (t.poly, len(t.poly)),
                     "stamps": dict(t.stamps) if stamps else None, "added": [], "removed": []}
        self.journal.append(self._ent)
        if len(self.journal) > self.undo_limit:
            del self.journal[:len(self.journal) - self.undo_limit]
        return self._ent

    def begin_compound(self):
        """Group everything drawn until end_compound() into ONE undo step (e.g. a placed part)."""
        if self._compound == 0:
            self._act()
        self._compound += 1

    def end_compound(self):
        self._compound -= 1

    def mark(self):
        """A bookmark for undo_to(): the journal length now."""
        return len(self.journal)

    def undo_to(self, mark):
        """Undo every action since `mark` (a whole console line or program).  Returns the count."""
        n = 0
        while len(self.journal) > mark:
            self._revert(self.journal.pop(), batch=True)
            n += 1
        if n:                              # one pass, not one per step (a runaway loop is 60k steps)
            self.chunks = [c for c in self.chunks if not c.dead]
        return n

    def _revert(self, e, batch=False):
        t = self.turtles.get(e["t"])
        if t is not None:
            t.p, t.A, t.joint = e["p"], e["A"], e["joint"]
            for key in ("fill", "poly"):
                if e[key] is None:
                    setattr(t, key, None)
                else:
                    lst, n = e[key]
                    del lst[n:]
                    setattr(t, key, lst)
            if e["stamps"] is not None:
                t.stamps = dict(e["stamps"])
        if e["added"]:
            for c in e["added"]:
                c.dead = True
            if not batch:
                ids = {id(c) for c in e["added"]}
                self.chunks = [c for c in self.chunks if id(c) not in ids]
        for c in e["removed"]:
            c.dead = False
            self.chunks.append(c)

    def _add(self, chunk):
        if len(self.chunks) >= self.max_chunks:
            raise TurtleError(f"drawing too large ({self.max_chunks} pieces) - infinite loop? "
                              "(raise Studio.max_chunks if this is intended)")
        ent = self._ent if (self._ent is not None) else self._act()
        ent["added"].append(chunk)
        self.chunks.append(chunk)
        return chunk

    # ---- dispatch
    def do(self, cmd, *args):
        """Run one turtle command by name (any alias); returns its value if it has one."""
        ent = COMMANDS.get(cmd)
        if ent is None:
            raise TurtleError(f"unknown turtle command '{cmd}'")
        self.steps += 1
        if self.steps > MAX_STEPS:
            raise TurtleError("program too long (step limit hit - infinite loop?)")
        if not self._compound:
            self._ent = None
        try:
            return getattr(self, "c_" + ent[0])(*args)
        except G.GeomError as exc:
            raise TurtleError(str(exc))

    def do_for(self, name, cmd, *args):
        """do() on the named turtle (the current one is restored afterwards)."""
        if name not in self.turtles:
            raise TurtleError(f"no turtle called '{name}'")
        keep = self._cur
        self._cur = self.turtles[name]
        try:
            return self.do(cmd, *args)
        finally:
            self._cur = keep

    # ---- angle / colour helpers
    def _deg(self, a):
        return float(a) * 360.0 / self.full

    def _ang(self, deg):
        return float(deg) * self.full / 360.0

    def _color(self, v):
        if isinstance(v, (tuple, list, np.ndarray)):
            if len(v) != 3:
                raise TurtleError("a colour is a name, #rrggbb or three numbers r g b")
            k = 255.0 if self.colormode_ >= 255 else 1.0
            ch = [max(0, min(255, int(round(float(x) / k * 255)))) for x in v]
            return "#%02x%02x%02x" % tuple(ch)
        s = str(v).strip().lower()
        if s.startswith("#") and len(s) == 4:
            s = "#" + "".join(c * 2 for c in s[1:])
        return s or "white"

    # ---- geometry placement
    def _emit(self, shells, color, kind="draw", closed=True, sid=None, lin=None):
        """Local (f,l,u)-frame shells at the turtle's pose -> a Chunk."""
        t = self.t
        R, tr = self.base
        Lin = R @ (t.A if lin is None else t.A @ lin)
        off = R @ t.p + tr
        flip = np.linalg.det(Lin) < 0
        out = []
        for s in shells:
            P = s @ Lin.T + off
            out.append((P[:, [0, 2, 1]] if flip else P, closed))
        return self._add(Chunk(self.path, color, shells=out, kind=kind, owner=t.name, sid=sid))

    def _emit_world(self, shells, color, kind="draw", closed=True):
        """Shells already in the current part's frame (e.g. a tube between two points)."""
        R, tr = self.base
        flip = np.linalg.det(R) < 0
        out = []
        for s in shells:
            P = s @ R.T + tr
            out.append((P[:, [0, 2, 1]] if flip else P, closed))
        return self._add(Chunk(self.path, color, shells=out, kind=kind, owner=self.t.name))

    # ---- motion core
    def _go(self, new, draw=None):
        t = self.t
        new = np.asarray(new, float)
        draw = t.pen if draw is None else draw
        if draw and t.size > 0 and np.linalg.norm(new - t.p) > 1e-12:
            skip = (t.joint is not None and t.joints and np.allclose(t.joint[0], t.p)
                    and t.joint[1] == t.size and t.joint[2] == t.pencolor and t.joint[3] == t.detail)
            self._emit_world(G.tube_shells(t.p, new, t.size, t.detail, t.joints, skip_a=skip), t.pencolor)
            t.joint = (new.copy(), t.size, t.pencolor, t.detail) if t.joints else None
        t.p = new
        if t.fill is not None:
            t.fill.append(new.copy())
        if t.poly is not None:
            t.poly.append(new.copy())

    def c_fd(self, d):
        self._act()
        self._go(self.t.p + self.t.A[:, 0] * float(d))

    def c_bk(self, d):
        self.c_fd(-float(d))

    def c_lt(self, a):
        self._act()
        _rot_cols(self.t.A, 0, 1, self._deg(a))

    def c_rt(self, a):
        self.c_lt(-float(a))

    c_yaw = c_lt

    def c_up(self, a):
        self._act()
        _rot_cols(self.t.A, 0, 2, self._deg(a))

    def c_down(self, a):
        self.c_up(-float(a))

    def c_roll(self, a):
        self._act()
        _rot_cols(self.t.A, 1, 2, self._deg(a))

    def c_pu(self):
        self.t.pen = False

    def c_pd(self):
        self.t.pen = True

    def c_goto(self, x, y, z=None):
        if z is None:                      # goto(x, y) keeps the height; goto((x,y,z)) as a tuple too
            if isinstance(x, (tuple, list, np.ndarray)):
                x, y, z = x
            else:
                z = self.t.p[2]
        self._act()
        self._go(np.array([x, y, z], float))

    def c_teleport(self, x, y, z):
        self._act()
        self._go(np.array([x, y, z], float), draw=False)

    def c_setx(self, x):
        self.c_goto(x, self.t.p[1], self.t.p[2])

    def c_sety(self, y):
        self.c_goto(self.t.p[0], y, self.t.p[2])

    def c_setz(self, z):
        self.c_goto(self.t.p[0], self.t.p[1], z)

    def c_home(self):
        self._act()
        t = self.t
        t.p = np.zeros(3)
        t.A = self._home_frame()
        if t.fill is not None:
            t.fill.append(t.p.copy())
        if t.poly is not None:
            t.poly.append(t.p.copy())

    def _home_frame(self):
        return orient_matrix(math.pi / 2 if self.mode_ == "logo" else 0.0, 0.0, 0.0)

    # ---- absolute orientation
    def _hpr(self):
        return orient_of(self.t.A)

    def c_setheading(self, a):
        self._act()
        h, p, r = self._hpr()
        d = self._deg(a)
        self.t.A = orient_matrix(math.radians(90.0 - d if self.mode_ == "logo" else d), p, r)

    def c_setpitch(self, a):
        self._act()
        h, p, r = self._hpr()
        self.t.A = orient_matrix(h, math.radians(max(-90.0, min(90.0, self._deg(a)))), r)

    def c_setroll(self, a):
        self._act()
        h, p, r = self._hpr()
        self.t.A = orient_matrix(h, p, math.radians(self._deg(a)))

    def c_setorientation(self, h, p, r):
        self._act()
        hd = self._deg(h)
        self.t.A = orient_matrix(math.radians(90.0 - hd if self.mode_ == "logo" else hd),
                                 math.radians(max(-90.0, min(90.0, self._deg(p)))),
                                 math.radians(self._deg(r)))

    # ---- queries
    def query(self, name, *args):
        v = self._query(name, *args)
        if isinstance(v, float):
            v = round(v, 9) + 0.0          # kill 1e-15 noise and -0.0
        return v

    def _query(self, name, *args):
        t = self.t
        if name == "xcor":
            return float(t.p[0])
        if name == "ycor":
            return float(t.p[1])
        if name == "zcor":
            return float(t.p[2])
        if name == "heading":
            d = math.degrees(self._hpr()[0])
            return self._ang((90.0 - d if self.mode_ == "logo" else d) % 360.0)
        if name == "pitch":
            return self._ang(math.degrees(self._hpr()[1]))
        if name == "roll":
            return self._ang(math.degrees(self._hpr()[2]))
        if name == "isdown":
            return 1.0 if t.pen else 0.0
        if name == "filling":
            return 1.0 if t.fill is not None else 0.0
        if name == "isvisible":
            return 1.0 if t.visible else 0.0
        if name == "pensize":
            return float(t.size)
        if name == "width":
            return float(t.size * 2)
        if name == "fillthick":
            return float(t.thick)
        if name == "speed":
            return float(t.speed)
        if name == "detail":
            return float(t.detail)
        if name == "stamps":
            return float(len(t.stamps))
        if name == "items":
            return float(len(self.chunks))
        if name in QUERY_FUNCS:
            if len(args) == 1 and isinstance(args[0], (tuple, list, np.ndarray)):
                args = tuple(args[0])
            d = np.array([args[0], args[1], args[2] if len(args) > 2 else t.p[2]], float) - t.p
            if name == "distance":
                return float(np.linalg.norm(d))
            if name == "towards":
                a = math.degrees(math.atan2(d[1], d[0]))
                return self._ang((90.0 - a if self.mode_ == "logo" else a) % 360.0)
            return self._ang(math.degrees(math.atan2(d[2], math.hypot(d[0], d[1]))))
        raise TurtleError(f"unknown query '{name}'")

    # ---- circles, arcs, dots
    def _arc(self, r, extent, steps, plane):
        t = self.t
        r = float(r)
        ext = 360.0 if extent is None else self._deg(extent)
        frac = abs(ext) / 360.0
        if steps is None:
            steps = 1 + int(max(min(11 + abs(r) / 6.0, 59.0), 36.0) * frac)
        steps = max(1, int(steps))
        w = ext / steps
        w2 = w / 2.0
        step = 2.0 * r * math.sin(math.radians(w2))
        if r < 0:
            step, w, w2 = -step, -w, -w2
        turn = (lambda a: _rot_cols(t.A, 0, 1, a)) if plane == "l" else (lambda a: _rot_cols(t.A, 0, 2, a))
        self._act()
        turn(w2)
        for _ in range(steps):
            self._go(t.p + t.A[:, 0] * step)
            turn(w)
        turn(-w2)

    def c_circle(self, r, extent=None, steps=None):
        self._arc(r, extent, steps, "l")

    def c_arc(self, r, extent):
        self._arc(r, extent, None, "l")

    def c_arcs(self, r, extent, steps):
        self._arc(r, extent, steps, "l")

    def c_circlev(self, r, extent=None, steps=None):
        self._arc(r, extent, steps, "u")

    def c_arcv(self, r, extent):
        self._arc(r, extent, None, "u")

    def c_dot(self, size=None, color=None):
        t = self.t
        self._act()
        d = float(size) if size is not None else 2.0 * (2 * t.size)
        if d > 0:
            self._emit([G.sphere_pts(d / 2.0, t.detail)], self._color(color) if color is not None
                       else t.pencolor, kind="dot")

    # ---- stamps and shapes
    def _shape_unit(self, t):
        """Built-in shapes are 1 unit big and get enlarged; your own shapes stamp at true size."""
        return 1.0 if t.shape in self.user_shapes else G.SHAPE_UNIT

    def _shape_lin(self, t):
        if t.matrix is not None:
            return t.matrix * self._shape_unit(t)
        a = math.radians(t.tilt)
        Rt = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1.0]])
        Sh = np.eye(3)
        Sh[0, 1] = t.shear
        return Rt @ Sh @ np.diag(t.ssize) * self._shape_unit(t)

    def shape_chunk_shells(self, t=None):
        """(shells, lin) of a turtle's current shape in its local frame - used by stamp and the cursor."""
        t = t or self.t
        return G.shape_shells(t.shape, t.detail, self.user_shapes), self._shape_lin(t)

    def c_stamp(self):
        t = self.t
        self._act(stamps=True)
        shells, lin = self.shape_chunk_shells(t)
        self._sid += 1
        c = self._emit(shells, t.fillcolor, kind="stamp", sid=self._sid, lin=lin)
        t.stamps[self._sid] = c
        return self._sid

    def _remove_stamps(self, sids):
        self._act(stamps=True)
        for s in sids:
            for tt in self.turtles.values():
                c = tt.stamps.pop(s, None)
                if c is not None and not c.dead:
                    c.dead = True
                    self.chunks = [x for x in self.chunks if x is not c]
                    self._ent["removed"].append(c)

    def c_clearstamp(self, sid):
        self._remove_stamps([int(sid)])

    def c_clearstamps(self):
        self._remove_stamps(list(self.t.stamps))

    def c_clearstampn(self, n):
        ids = sorted(self.t.stamps)
        n = int(n)
        self._remove_stamps(ids[:n] if n >= 0 else ids[n:])

    def c_addshape(self, name, shape=None):
        """Define a shape from the recorded polygon (or given 3D points / triangles): its hull."""
        pts = self.t.polyfinal if shape is None else shape
        if len(pts) == 0:
            raise TurtleError("addshape: record a polygon first (begin_poly ... end_poly)")
        arr = np.asarray(pts, float)
        if shape is None:
            # relative to the turtle at begin_poly (position and facing), so a stamp does not
            # depend on where or which way it pointed while recording
            arr = (arr - arr[0]) @ self.t.polyframe
        if arr.ndim == 3 and arr.shape[1:] == (3, 3):
            shells = [arr]
        else:
            P = arr.reshape(-1, 3)
            try:
                shells = [G.hull(P)]
            except G.GeomError:
                # flat (planar / 3-point) outline: a thin slab so the shape is still a closed solid
                ext = float(np.ptp(P, axis=0).max()) or 1.0
                shells = [G.slab(P, np.array([0.0, 0.0, 1.0]), 0.1 * ext)]
        self.user_shapes[str(name)] = shells

    def getshapes(self):
        return sorted(set(G.SHAPE_BUILDERS) | set(self.user_shapes))

    def c_shape(self, name):
        name = str(name)
        G.shape_shells(name, 6, self.user_shapes)         # raises for an unknown name
        self.t.shape = name

    def c_shapesize(self, s):
        self.t.ssize = np.full(3, float(s))
        self.t.matrix = None

    def c_shapestretch(self, sx, sy, sz):
        self.t.ssize = np.array([sx, sy, sz], float)
        self.t.matrix = None

    def c_shear(self, f):
        self.t.shear = float(f)
        self.t.matrix = None

    def c_tilt(self, a):
        self.t.tilt += self._deg(a)

    def c_settiltangle(self, a):
        self.t.tilt = self._deg(a)

    def c_shapetransform(self, *m):
        if len(m) != 9:
            raise TurtleError("shapetransform takes 9 numbers (a 3x3 matrix, row by row)")
        self.t.matrix = np.array(m, float).reshape(3, 3)

    def c_showturtle(self):
        self.t.visible = True

    def c_hideturtle(self):
        self.t.visible = False

    def c_resizemode(self, m):
        self.t.resizemode = str(m)

    def c_speed(self, s):
        self.t.speed = int(max(0, min(10, round(float(s)))))

    # ---- pen and colour
    def c_pensize(self, r):
        self.t.size = max(0.0, float(r))

    def c_width(self, d):
        self.t.size = max(0.0, float(d) / 2.0)

    def c_pencolor(self, c):
        self.t.pencolor = self._color(c)

    def c_fillcolor(self, c):
        self.t.fillcolor = self._color(c)

    def c_color(self, c):
        self.t.pencolor = self.t.fillcolor = self._color(c)

    def c_joints(self, w):
        self.t.joints = str(w).lower() not in ("off", "0", "false", "no")

    def c_detail(self, n):
        self.t.detail = int(max(3, float(n)))

    def c_fillthick(self, v):
        self.t.thick = max(0.0, float(v))

    def c_fillmode(self, m):
        m = str(m).lower()
        if m not in FILL_MODES:
            raise TurtleError(f"fillmode is one of {', '.join(FILL_MODES)}")
        self.t.fillmode = m

    def c_fontsize(self, h):
        self.t.fontsize = max(0.1, float(h))

    def pen(self, pen=None, **kw):
        """2D-turtle pen(): no argument returns the pen state dict; otherwise sets the given keys."""
        t = self.t
        if pen is None and not kw:
            return {"shown": t.visible, "pendown": t.pen, "pencolor": t.pencolor, "fillcolor": t.fillcolor,
                    "pensize": t.size * 2, "width": t.size * 2, "radius": t.size, "speed": t.speed,
                    "resizemode": t.resizemode, "stretchfactor": tuple(t.ssize), "shearfactor": t.shear,
                    "tilt": t.tilt, "joints": t.joints, "detail": t.detail, "fillthick": t.thick,
                    "fillmode": t.fillmode, "shape": t.shape}
        d = dict(pen or {})
        d.update(kw)
        for k, v in d.items():
            if k == "shown":
                t.visible = bool(v)
            elif k == "pendown":
                t.pen = bool(v)
            elif k == "pencolor":
                self.c_pencolor(v)
            elif k == "fillcolor":
                self.c_fillcolor(v)
            elif k in ("pensize", "width"):
                self.c_width(v)
            elif k == "radius":
                self.c_pensize(v)
            elif k == "speed":
                self.c_speed(v)
            elif k == "resizemode":
                self.c_resizemode(v)
            elif k == "stretchfactor":
                self.c_shapestretch(*(v if len(v) == 3 else (v[1], v[0], v[0])))
            elif k == "shearfactor":
                self.c_shear(v)
            elif k == "tilt":
                t.tilt = float(v)
            elif k == "joints":
                t.joints = bool(v)
            elif k == "detail":
                self.c_detail(v)
            elif k == "fillthick":
                self.c_fillthick(v)
            elif k == "fillmode":
                self.c_fillmode(v)
            elif k == "shape":
                self.c_shape(v)
            else:
                raise TurtleError(f"pen(): unknown key '{k}'")

    # ---- fill and polygons
    def c_beginfill(self):
        self._act()
        t = self.t
        t.fill = [t.p.copy()]

    def c_endfill(self):
        self._act()
        t = self.t
        pts = t.fill
        if pts is None:
            raise TurtleError("endfill: no beginfill")
        t.fill = None
        mode = t.fillmode
        if mode == "auto":
            mode = "slab" if t.thick > 0 else "flat"
        up = t.A[:, 2]
        if mode == "hull":
            P = G.clean_polygon(pts)
            if t.thick > 0 and len(P) >= 3:
                n = G.unit(G.newell(P))
                n = n if np.dot(n, up) >= 0 else -n
                P = np.concatenate([P, P + n * t.thick])
            shell, closed = G.hull(P), True
        elif mode == "slab":
            if t.thick <= 0:
                raise TurtleError("fillmode slab needs fillthick > 0 (try: fillthick 1)")
            shell, closed = G.slab(pts, up, t.thick), True
        else:
            shell, closed = G.flat(pts, up), False
        self._emit_world([shell], t.fillcolor, kind="fill", closed=closed)

    def c_begin_poly(self):
        self._act()
        t = self.t
        t.poly = [t.p.copy()]
        t.polyframe = t.A.copy()

    def c_end_poly(self):
        self._act()
        t = self.t
        if t.poly is not None:
            t.polyfinal = list(t.poly)
            t.poly = None

    def get_poly(self):
        return [tuple(map(float, p)) for p in self.t.polyfinal]

    # ---- text
    def c_write(self, text, move=False, align="left", height=None):
        t = self.t
        h = float(height) if height else t.fontsize
        stroke = max(t.size * 2, 0.12 * h)
        depth = t.thick if t.thick > 0 else stroke
        shells, width = G.text_shells(str(text), h, stroke, depth)
        shift = {"left": 0.0, "center": -width / 2, "centre": -width / 2, "right": -width}.get(str(align), 0.0)
        self._act()
        if shells:
            self._emit([s + np.array([shift, 0, 0]) for s in shells], t.pencolor, kind="text")
        if move:
            self._go(t.p + t.A[:, 0] * (width + shift), draw=False)

    # ---- plain solids (the old stamps)
    def _solid(self, shells):
        self._act()
        self._emit(shells, self.t.fillcolor)

    def c_cube(self, s):
        self._solid([G.box_pts(-s / 2, s / 2, s, s)])

    def c_box(self, dx, dy, dz):
        self._solid([G.box_pts(0.0, dx, dy, dz)])

    def c_sphere(self, r):
        self._solid([G.sphere_pts(r, self.t.detail)])

    def c_cylinder(self, r, h):
        self._solid([G.cylinder_shell(r, h, self.t.detail)])

    def c_cone(self, r, h):
        self._solid([G.cone_shell(r, h, self.t.detail)])

    # ---- mesh files
    def find_mesh(self, name):
        """The full path of an STL/OBJ file named by loadstl (the extension may be left off)."""
        name = os.path.expanduser(str(name).strip())
        if not name:
            raise TurtleError("loadstl needs a file name")
        dirs = [d for d in (self.script_dir, *self.mesh_dirs, *MESH_DIRS) if d]
        bases = [name] if os.path.isabs(name) else [os.path.join(d, name) for d in dirs]
        known = os.path.splitext(name)[1].lower() in (".stl", ".stla", ".obj")
        for base in bases:
            for ext in ([""] if known else [".stl", ".obj", ""]):
                if os.path.isfile(base + ext):
                    return os.path.abspath(base + ext)
        where = "" if os.path.isabs(name) else " (looked next to the script, in turtle_lib, the app folder, meshes and mcp_work/out)"
        raise TurtleError(f"loadstl: no mesh file '{name}'{where}")

    def c_loadstl(self, name, scale=1.0):
        """Draw an STL/OBJ file at the turtle in the fill colour: the middle of its box sits on
        the turtle and the file's x, y, z run forward, left, up.  Returns the triangle count."""
        import mesh_io
        scale = float(scale)
        if not (scale > 0 and math.isfinite(scale)):
            raise TurtleError("loadstl: the scale must be more than 0")
        path = self.find_mesh(name)
        label = os.path.basename(path)
        try:
            verts, tris = mesh_io.load_base(path)
        except Exception as exc:                    # noqa: BLE001 - any unreadable file
            raise TurtleError(f"loadstl: can't read {label}: {exc}")
        if not len(tris):
            raise TurtleError(f"loadstl: {label} has no usable triangles")
        soup = np.asarray(verts, float)[np.asarray(tris, np.intp)]
        if not np.isfinite(soup).all():
            raise TurtleError(f"loadstl: {label} has broken (non-finite) coordinates")
        lo, hi = soup.reshape(-1, 3).min(axis=0), soup.reshape(-1, 3).max(axis=0)
        self._solid([(soup - (lo + hi) / 2.0) * scale])
        size = " x ".join(f"{v:.4g}" for v in (hi - lo) * scale)
        line = f"loaded {label}: {len(soup)} triangles, size {size}"
        self.log.append(line)
        self._hook("print", line)
        return len(soup)

    # ---- push / pop
    def c_push(self):
        self.t.stack.append(self.t.style())

    def c_pop(self):
        t = self.t
        if not t.stack:
            raise TurtleError("pop with nothing pushed")
        t.set_style(t.stack.pop())

    # ---- undo / reset / clear
    def c_undo(self):
        for i in range(len(self.journal) - 1, -1, -1):
            if self.journal[i]["t"] == self.t.name:
                self._revert(self.journal.pop(i))
                return 1.0
        return 0.0

    def c_setundobuffer(self, n):
        self.undo_limit = max(0, int(n)) if n else 0
        del self.journal[:max(0, len(self.journal) - self.undo_limit)]

    def undobufferentries(self):
        return sum(1 for e in self.journal if e["t"] == self.t.name)

    def _clear_turtle(self, t):
        self._act()
        gone = [c for c in self.chunks if c.owner == t.name]
        ids = {id(c) for c in gone}
        for c in gone:
            c.dead = True
        self.chunks = [c for c in self.chunks if id(c) not in ids]
        if self._ent is not None:
            self._ent["removed"] += gone
            self._ent["stamps"] = dict(t.stamps)
        t.stamps = {}
        t.joint = None

    def c_clear(self):
        self._clear_turtle(self.t)

    def c_reset(self):
        t = self.t
        self._clear_turtle(t)
        old = self.turtles[t.name]
        fresh = TState(t.name)
        fresh.thick = self.fill_thick
        fresh.A = self._home_frame()
        fresh.stamps = {}
        self.turtles[t.name] = fresh
        if self._cur is old:
            self._cur = fresh

    def c_clearscreen(self):
        self.chunks, self.journal = [], []
        for t in self.turtles.values():
            t.stamps, t.joint, t.fill, t.poly = {}, None, None, None
        self.events.clear()
        self.timers.clear()
        self._hook("redraw")

    def c_resetscreen(self):
        self.c_clearscreen()
        self.turtles = {}
        self._cur = None
        self.new_turtle("turtle")
        self._cur.A = self._home_frame()
        self._api_taken = set()

    # ---- clones / turtle selection
    def c_clone(self, name=None):
        if name is None:
            i = 2
            while f"turtle{i}" in self.turtles:
                i += 1
            name = f"turtle{i}"
        return self.new_turtle(str(name), like=self.t).name

    def c_select(self, name):
        if name not in self.turtles:
            raise TurtleError(f"no turtle called '{name}' (have: {', '.join(self.turtles)})")
        self._cur = self.turtles[name]

    # ---- screen settings
    def c_degrees(self, full=360.0):
        self.full = float(full)

    def c_radians(self):
        self.full = 2 * math.pi

    def c_fullcircle(self, n):
        if float(n) <= 0:
            raise TurtleError("fullcircle must be > 0")
        self.full = float(n)

    def c_mode(self, m):
        m = str(m).lower()
        if m not in ("standard", "logo"):
            raise TurtleError("mode is 'standard' (heading 0 = +X, counter-clockwise) or 'logo' (0 = +Y, clockwise)")
        if m != self.mode_:
            self.mode_ = m
            for t in self.turtles.values():
                t.A = self._home_frame()

    def c_colormode(self, n):
        if float(n) not in (1.0, 255.0):
            raise TurtleError("colormode is 1 or 255")
        self.colormode_ = float(n)

    def c_bgcolor(self, c):
        self.bg = self._color(c)
        self._hook("bgcolor", self.bg)

    def c_tracer(self, n):
        self.tracer_n = int(n)

    def c_update(self):
        self._hook("update")

    def c_delay(self, ms):
        self.delay_ms = int(ms)

    def c_listen(self):
        pass

    def c_mainloop(self):
        self.run_timers()

    def c_title(self, s):
        self.title_ = str(s)
        self._hook("title", self.title_)

    def _hook(self, name, *a):
        fn = self.hooks.get(name)
        return fn(*a) if fn else None

    # ---- events
    def on(self, kind, arg, fn, add=False):
        """Register `fn` for ('key'|'keypress'|'keyrelease'|'click'|'release'|'drag'|'screenclick', arg)."""
        if fn is None:
            self.events.pop((kind, arg), None)
            return
        lst = self.events.setdefault((kind, arg), [])
        if not add:
            lst.clear()
        lst.append(fn)

    def fire(self, kind, arg=None, *a):
        """Call the handlers registered for an event; returns how many ran."""
        n = 0
        for fn in list(self.events.get((kind, arg), [])):
            fn(*a)
            n += 1
        return n

    def ontimer(self, fn, ms=0):
        self.timers.append((int(ms), fn))
        self._hook("timer", fn, int(ms))

    def run_timers(self):
        """Headless: run every pending ontimer callback (shortest delay first)."""
        guard = 0
        while self.timers and guard < 100000:
            guard += 1
            self.timers.sort(key=lambda x: x[0])
            _ms, fn = self.timers.pop(0)
            fn()

    def textinput(self, title, prompt):
        return self._hook("textinput", title, prompt)

    def numinput(self, title, prompt, default=None, minval=None, maxval=None):
        return self._hook("numinput", title, prompt, default, minval, maxval)

    # ---- results
    def live(self):
        """Chunks currently in the drawing."""
        return [c for c in self.chunks if not c.dead]

    def clear_drawing(self):
        """Forget every drawn chunk and the undo history (turtles keep their pose)."""
        self.chunks, self.journal = [], []
        for t in self.turtles.values():
            t.stamps, t.joint = {}, None

    def cursor_shells(self):
        """[(world tris, color)] of the visible turtle cursors (shape at pose) for the GUI."""
        out = []
        for t in self.turtles.values():
            if not t.visible:
                continue
            try:
                shells, lin = self.shape_chunk_shells(t)
            except G.GeomError:
                continue
            Lin = t.A @ lin
            flip = np.linalg.det(Lin) < 0
            for s in shells:
                P = s @ Lin.T + t.p
                out.append((P[:, [0, 2, 1]] if flip else P, t.fillcolor))
        return out


# ---------------------------------------------------------------- merge / bake
def merged(chunks):
    """Merge chunks by (instance path, colour) -> [(path, colour, tris)] in first-seen order."""
    order, acc = [], {}
    for c in chunks:
        k = (c.path, c.color)
        if k not in acc:
            acc[k] = []
            order.append(k)
        acc[k].append(c.tris)
    return [(p, col, np.concatenate(acc[(p, col)])) for p, col in order]


def baked(chunks):
    """Like merged(), but each group's overlapping closed shells are unioned (manifold3d) into one
    watertight solid.  Returns [(path, colour, tris, info)]; info counts closed/open/bad shells."""
    order, acc = [], {}
    for c in chunks:
        k = (c.path, c.color)
        if k not in acc:
            acc[k] = []
            order.append(k)
        acc[k].extend(c.shells)
    out = []
    for p, col in order:
        tris, info = G.bake_shells(acc[(p, col)])
        out.append((p, col, tris, info))
    return out


# ---------------------------------------------------------------- Python API (2D-turtle names)
_DEFAULT = {"studio": None}


def default_studio():
    """The shared studio behind `Turtle()` / `Screen()` when none is given (like 2D turtle)."""
    if _DEFAULT["studio"] is None:
        _DEFAULT["studio"] = Studio(fill_thick=1.0)
    return _DEFAULT["studio"]


def reset_default():
    """Throw the shared default studio away."""
    _DEFAULT["studio"] = None


class Screen:
    """TurtleScreen/_Screen names over a Studio.  Window-only ones are harmless no-ops here."""

    def __init__(self, studio=None):
        self._s = studio or default_studio()

    def bgcolor(self, *c):
        if c:
            self._s.c_bgcolor(c[0] if len(c) == 1 else c)
        return self._s.bg

    def colormode(self, n=None):
        if n is not None:
            self._s.c_colormode(n)
        return self._s.colormode_

    def mode(self, m=None):
        if m is not None:
            self._s.c_mode(m)
        return self._s.mode_

    def delay(self, ms=None):
        if ms is not None:
            self._s.c_delay(ms)
        return self._s.delay_ms

    def tracer(self, n=None, delay=None):
        if n is not None:
            self._s.c_tracer(n)
        if delay is not None:
            self._s.c_delay(delay)
        return self._s.tracer_n

    def update(self):
        self._s.c_update()

    def clear(self):
        self._s.c_clearscreen()

    clearscreen = clear

    def reset(self):
        self._s.c_resetscreen()

    resetscreen = reset

    def turtles(self):
        return [Turtle(self._s, n) for n in self._s.turtles]

    def getshapes(self):
        return self._s.getshapes()

    def register_shape(self, name, shape=None):
        self._s.c_addshape(name, shape)

    addshape = register_shape

    def listen(self, *a):
        pass

    def onkey(self, fun, key):
        self._s.on("key", key, fun)

    onkeyrelease = onkey

    def onkeypress(self, fun, key=None):
        self._s.on("keypress", key, fun)

    def onscreenclick(self, fun, btn=1, add=None):
        self._s.on("screenclick", btn, fun, bool(add))

    onclick = onscreenclick

    def ontimer(self, fun, t=0):
        self._s.ontimer(fun, t)

    def textinput(self, title, prompt):
        return self._s.textinput(title, prompt)

    def numinput(self, title, prompt, default=None, minval=None, maxval=None):
        return self._s.numinput(title, prompt, default, minval, maxval)

    def title(self, s):
        self._s.c_title(s)

    def setup(self, *a, **k):
        pass

    def screensize(self, *a, **k):
        return (400, 300)

    def setworldcoordinates(self, *a, **k):
        pass

    def bgpic(self, *a, **k):
        return "nopic"

    def window_width(self):
        return 800

    def window_height(self):
        return 600

    def getcanvas(self):
        return None

    def mainloop(self):
        self._s.run_timers()

    done = mainloop

    def bye(self):
        pass

    def exitonclick(self):
        self._s.run_timers()


class Turtle:
    """A turtle in a Studio with the 2D `turtle` method names, plus the 3D ones
    (yaw / pitch / roll, setpitch, setroll, setorientation, getpitch, getroll, setz, zcor)."""

    def __init__(self, studio=None, name=None, shape=None):
        self._s = studio or default_studio()
        taken = getattr(self._s, "_api_taken", set())
        if name is None:                   # the first Turtle() adopts the studio's own 'turtle'
            name = "turtle"
            i = 1
            while name in taken:
                i += 1
                name = f"turtle{i}"
        if name not in self._s.turtles:
            self._s.new_turtle(name)
        taken.add(name)
        self._s._api_taken = taken
        self._n = name
        if shape:
            self.shape(shape)

    def _d(self, cmd, *a):
        return self._s.do_for(self._n, cmd, *a)

    def _q(self, name, *a):
        keep = self._s._cur
        self._s._cur = self._s.turtles[self._n]
        try:
            return self._s.query(name, *a)
        finally:
            self._s._cur = keep

    # -- motion
    def forward(self, d):
        self._d("fd", d)

    fd = forward

    def backward(self, d):
        self._d("bk", d)

    bk = back = backward

    def left(self, a):
        self._d("lt", a)

    lt = left

    def right(self, a):
        self._d("rt", a)

    rt = right

    def yaw(self, a):
        self._d("lt", a)

    def pitch(self, a):
        self._d("up", a)

    def roll(self, a):
        self._d("roll", a)

    def up(self, angle=None):
        """No argument: pen up (2D turtle).  With an angle: pitch the nose up (3D)."""
        self._d("pu") if angle is None else self._d("up", angle)

    def down(self, angle=None):
        """No argument: pen down (2D turtle).  With an angle: pitch the nose down (3D)."""
        self._d("pd") if angle is None else self._d("down", angle)

    def goto(self, x, y=None, z=None):
        self._d("goto", x, y, z)

    setpos = setposition = goto

    def teleport(self, x, y=None, z=None):
        if y is None and isinstance(x, (tuple, list)):
            x, y, z = x
        self._d("teleport", x, y, self.position()[2] if z is None else z)

    def setx(self, v):
        self._d("setx", v)

    def sety(self, v):
        self._d("sety", v)

    def setz(self, v):
        self._d("setz", v)

    def setheading(self, a):
        self._d("setheading", a)

    seth = setheading

    def setpitch(self, a):
        self._d("setpitch", a)

    def setroll(self, a):
        self._d("setroll", a)

    def setorientation(self, h, p, r):
        self._d("setorientation", h, p, r)

    def home(self):
        self._d("home")

    def circle(self, radius, extent=None, steps=None):
        self._d("circle", radius, extent, steps)

    def circlev(self, radius, extent=None, steps=None):
        """Like circle() but in the vertical (forward/up) plane."""
        self._d("circlev", radius, extent, steps)

    def dot(self, size=None, *color):
        self._d("dot", size, (color[0] if len(color) == 1 else color) if color else None)

    def stamp(self):
        return self._d("stamp")

    def clearstamp(self, stampid):
        self._d("clearstamp", stampid)

    def clearstamps(self, n=None):
        self._d("clearstamps") if n is None else self._d("clearstampn", n)

    def undo(self):
        self._d("undo")

    def setundobuffer(self, size):
        self._d("setundobuffer", size if size is not None else 0)

    def undobufferentries(self):
        return self._s.undobufferentries()

    def speed(self, s=None):
        if s is not None:
            self._d("speed", s)
        return self._s.turtles[self._n].speed

    def reset(self):
        self._d("reset")

    def clear(self):
        self._d("clear")

    # -- state
    def position(self):
        p = self._s.turtles[self._n].p
        return (float(p[0]), float(p[1]), float(p[2]))

    pos = position

    def xcor(self):
        return self._q("xcor")

    def ycor(self):
        return self._q("ycor")

    def zcor(self):
        return self._q("zcor")

    def heading(self):
        return self._q("heading")

    def getpitch(self):
        return self._q("pitch")

    def getroll(self):
        return self._q("roll")

    def distance(self, x, y=None, z=None):
        if y is None and isinstance(x, (tuple, list)):
            x, y, z = (list(x) + [0])[:3] if len(x) == 2 else x
        return self._q("distance", x, y, 0.0 if z is None else z)

    def towards(self, x, y=None, z=None):
        if y is None and isinstance(x, (tuple, list)):
            x, y, z = (list(x) + [0])[:3] if len(x) == 2 else x
        return self._q("towards", x, y, 0.0 if z is None else z)

    def towardspitch(self, x, y, z):
        return self._q("towardspitch", x, y, z)

    def degrees(self, fullcircle=360.0):
        self._s.c_degrees(fullcircle)

    def radians(self):
        self._s.c_radians()

    # -- pen / colour
    def pendown(self):
        self._d("pd")

    pd = pendown

    def penup(self):
        self._d("pu")

    pu = penup

    def isdown(self):
        return self._s.turtles[self._n].pen

    def pensize(self, width=None):
        """2D pensize == width: the pen DIAMETER."""
        if width is not None:
            self._d("width", width)
        return self._s.turtles[self._n].size * 2

    width = pensize

    def penradius(self, r=None):
        if r is not None:
            self._d("pensize", r)
        return self._s.turtles[self._n].size

    def pen(self, pen=None, **kw):
        keep = self._s._cur
        self._s._cur = self._s.turtles[self._n]
        try:
            return self._s.pen(pen, **kw)
        finally:
            self._s._cur = keep

    def pencolor(self, *c):
        if c:
            self._d("pencolor", c[0] if len(c) == 1 else c)
        return self._s.turtles[self._n].pencolor

    def fillcolor(self, *c):
        if c:
            self._d("fillcolor", c[0] if len(c) == 1 else c)
        return self._s.turtles[self._n].fillcolor

    def color(self, *c):
        if not c:
            t = self._s.turtles[self._n]
            return (t.pencolor, t.fillcolor)
        if len(c) == 1:
            self._d("color", c[0])
        elif len(c) == 2:
            self._d("pencolor", c[0])
            self._d("fillcolor", c[1])
        elif len(c) == 3:
            self._d("color", c)
        elif len(c) == 6:
            self._d("pencolor", c[:3])
            self._d("fillcolor", c[3:])
        else:
            raise TurtleError("color(): give 1 or 2 colours, or r,g,b triples")

    def filling(self):
        return self._s.turtles[self._n].fill is not None

    def begin_fill(self):
        self._d("beginfill")

    def end_fill(self):
        self._d("endfill")

    def fillthick(self, t):
        self._d("fillthick", t)

    def fillmode(self, m):
        self._d("fillmode", m)

    def begin_poly(self):
        self._d("begin_poly")

    def end_poly(self):
        self._d("end_poly")

    def get_poly(self):
        return [tuple(map(float, p)) for p in self._s.turtles[self._n].polyfinal]

    def write(self, arg, move=False, align="left", font=None):
        h = None
        if font:
            h = float(font[1]) if isinstance(font, (tuple, list)) and len(font) > 1 else None
        self._d("write", str(arg), move, align, h) if False else self._write(str(arg), move, align, h)

    def _write(self, text, move, align, height):
        keep = self._s._cur
        self._s._cur = self._s.turtles[self._n]
        try:
            self._s._ent = None
            self._s.c_write(text, move, align, height)
        finally:
            self._s._cur = keep

    # -- shape / cursor
    def shape(self, name=None):
        if name is not None:
            self._d("shape", name)
        return self._s.turtles[self._n].shape

    def register_shape(self, name, shape=None):
        keep = self._s._cur
        self._s._cur = self._s.turtles[self._n]      # use this turtle's recorded polygon
        try:
            self._s.c_addshape(name, shape)
        finally:
            self._s._cur = keep

    addshape = register_shape

    def get_shapepoly(self):
        """The current shape as triangles (T,3,3) in unit-size local coordinates."""
        sh = G.shape_shells(self._s.turtles[self._n].shape, 12, self._s.user_shapes)
        return np.concatenate(sh) if sh else np.zeros((0, 3, 3))

    def shapesize(self, sx=None, sy=None, sz=None):
        t = self._s.turtles[self._n]
        if sx is not None:
            if sy is None:
                self._d("shapesize", sx)
            else:
                self._d("shapestretch", sx, sy, sx if sz is None else sz)
        return tuple(t.ssize)

    turtlesize = shapesize

    def shearfactor(self, f=None):
        if f is not None:
            self._d("shear", f)
        return self._s.turtles[self._n].shear

    def tilt(self, a):
        self._d("tilt", a)

    def settiltangle(self, a):
        self._d("settiltangle", a)

    def tiltangle(self, a=None):
        if a is not None:
            self._d("settiltangle", a)
        return self._s._ang(self._s.turtles[self._n].tilt)

    def shapetransform(self, *m):
        t = self._s.turtles[self._n]
        if m:
            self._d("shapetransform", *(np.asarray(m, float).reshape(-1)))
        return tuple((t.matrix if t.matrix is not None else self._s._shape_lin(t) / self._s._shape_unit(t)).reshape(-1))

    def showturtle(self):
        self._d("showturtle")

    st = showturtle

    def hideturtle(self):
        self._d("hideturtle")

    ht = hideturtle

    def isvisible(self):
        return self._s.turtles[self._n].visible

    def resizemode(self, m=None):
        if m is not None:
            self._d("resizemode", m)
        return self._s.turtles[self._n].resizemode

    # -- clones / screen / events
    def clone(self):
        return Turtle(self._s, self._s.do_for(self._n, "clone", None))

    def getturtle(self):
        return self

    getpen = getturtle

    def getscreen(self):
        return Screen(self._s)

    def screens(self):
        return [self.getscreen()]

    def onclick(self, fun, btn=1, add=None):
        self._s.on("click", (self._n, btn), fun, bool(add))

    def onrelease(self, fun, btn=1, add=None):
        self._s.on("release", (self._n, btn), fun, bool(add))

    def ondrag(self, fun, btn=1, add=None):
        self._s.on("drag", (self._n, btn), fun, bool(add))

    # -- 3D solids (not in 2D turtle)
    def cube(self, s):
        self._d("cube", s)

    def box(self, dx, dy, dz):
        self._d("box", dx, dy, dz)

    def sphere(self, r):
        self._d("sphere", r)

    def cylinder(self, r, h):
        self._d("cylinder", r, h)

    def cone(self, r, h):
        self._d("cone", r, h)

    def loadstl(self, path, scale=1.0):
        return self._d("loadstl", path, scale)

    def push(self):
        self._d("push")

    def pop(self):
        self._d("pop")
