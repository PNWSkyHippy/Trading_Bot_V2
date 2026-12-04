"""turtle_session.py - a live 3D turtle design SESSION: one persistent LOGO interpreter plus the
history, undo, property editing, live preview geometry and commit-to-scene that the viewer's
Turtle Studio window, the headless command layer (commands3d.py) and the MCP server share.

Pure numpy, no Tk.  Everything the user does - a typed command, a key press, a property edit,
a click - becomes a line of LOGO appended to `history`, so the whole design is always a script
that `source()` returns and `save()` writes (and `load()` runs again).

    s = TurtleSession()
    s.run("pensize 2  color red  fd 20  rt 90  fd 10")      # console line(s)
    s.set(pencolor="blue", pensize=1)                        # the property panel
    s.undo()                                                 # revert the last line
    s.preview()                                              # [(name, Mesh3d)] for the viewer
    s.commit(session)                                        # -> scene mesh3d entries
"""
import os
import re

import numpy as np

import turtle3d
from turtle_core import Studio, TurtleError, merged

# property -> LOGO command that sets it (value formatting in _fmt)
_SETTERS = {
    "pencolor": "pencolor", "fillcolor": "fillcolor", "color": "color",
    "pensize": "pensize", "width": "width", "detail": "detail", "fillthick": "fillthick",
    "fillmode": "fillmode", "speed": "speed", "shape": "shape", "fontsize": "fontsize",
}
_BOOLS = {"joints": ("joints on", "joints off"), "pen": ("pd", "pu"), "visible": ("showturtle", "hideturtle")}
_POSE = ("x", "y", "z", "heading", "pitch", "roll")
FILL_MODES = ("auto", "slab", "hull", "flat")
SHAPES = ("classic", "arrow", "turtle", "circle", "sphere", "square", "cube", "triangle",
          "cone", "cylinder", "pyramid")


class RunResult(str):
    """One console line's outcome: the message text plus .printed (LOGO `print` output)."""
    printed = ()
    ok = True


def _fmt(v):
    """A property value as LOGO text."""
    if isinstance(v, (tuple, list)):
        return " ".join(_fmt(x) for x in v)
    if isinstance(v, (int, np.integer)):
        return str(int(v))
    if isinstance(v, (float, np.floating)):
        return repr(round(float(v), 9) + 0.0)
    s = str(v).strip()
    if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*|#[0-9A-Fa-f]{3}(?:[0-9A-Fa-f]{3})?", s):
        return s
    if re.fullmatch(r"[-+]?\d+\.?\d*(?:[eE][-+]?\d+)?", s):
        return s
    raise TurtleError(f"can't use '{s}' as a value here (a name, #rrggbb or a number)")


class TurtleSession:
    """A persistent 3D turtle: console, history, undo, properties, live preview, commit."""

    def __init__(self, base_dir=None, fill_thick=0.0, max_chunks=20_000):
        self.base_dir = base_dir
        self.fill_thick = fill_thick
        self.max_chunks = max_chunks      # a runaway loop stops here (the Studio default is 60k)
        self.mesh_dirs = []               # folders of loaded .logo files (loadstl looks in them)
        self.reset()

    # ---------------------------------------------------------------- lifecycle
    def reset(self):
        """Throw everything away: a fresh turtle at the origin, no drawing, no history."""
        studio = Studio(fill_thick=self.fill_thick)
        studio.max_chunks = self.max_chunks
        studio.undo_limit = 10 ** 9      # a console line can be thousands of steps; undo must reach its mark
        studio.mesh_dirs = self.mesh_dirs
        self.logo = turtle3d.Logo(studio, self.base_dir)
        self.history = []               # [{"text", "mark", "style", "turtle"}]
        self.revision = 0                 # bumps on every change (cheap "did it change?")
        self.committed = None             # (drawing signature, mesh files) of the last commit
        return "turtle reset"

    @property
    def st(self):
        """The Studio (turtles, drawing, journal)."""
        return self.logo.st

    @property
    def t(self):
        """The current turtle's state."""
        return self.logo.st.t

    # ---------------------------------------------------------------- running
    def run(self, text):
        """Run LOGO text (one line or a whole program) on the turtle.  On an error the drawing
        and pose go back to before the text and TurtleError is raised.  Returns a RunResult."""
        text = text.strip("\n")
        if not text.strip():
            r = RunResult("")
            return r
        st = self.st
        mark, nlog, style, tname = st.mark(), len(st.log), self.t.style(), self.t.name
        try:
            self.logo.exec(text, self.base_dir)
        except TurtleError:
            self._rewind(mark, style, tname)
            raise
        except RecursionError:
            self._rewind(mark, style, tname)
            raise TurtleError("recursion too deep") from None
        except (ValueError, ZeroDivisionError, OverflowError, IndexError, KeyError, TypeError,
                ArithmeticError) as exc:
            self._rewind(mark, style, tname)
            raise TurtleError(f"{type(exc).__name__}: {exc}") from None
        self.history.append({"text": text, "mark": mark, "style": style, "turtle": tname})
        self.revision += 1
        printed = tuple(st.log[nlog:])
        added = len(st.journal) - mark
        r = RunResult(("; ".join(printed)) if printed else (f"ok ({added} step{'s' * (added != 1)})"))
        r.printed = printed
        return r

    def _rewind(self, mark, style, tname):
        """Undo back to `mark` and put the turtle's pen/pose back (used by undo and by errors)."""
        st = self.st
        st.undo_to(mark)
        t = st.turtles.get(tname)
        if t is not None:
            t.set_style(style)
            st._cur = t

    def undo(self, n=1):
        """Undo the last n console lines / edits.  Returns how many were undone.
        (LOGO procedures and variables defined by an undone line stay defined.)"""
        done = 0
        while done < n and self.history:
            h = self.history.pop()
            self._rewind(h["mark"], h["style"], h["turtle"])
            done += 1
        if done:
            self.revision += 1
        return done

    def clear(self):
        """Erase the drawing and the history but keep the pen, pose and definitions."""
        self.st.clear_drawing()
        self.history = []
        self.revision += 1

    # ---------------------------------------------------------------- script files
    def source(self):
        """The whole design as LOGO text (every line that is still in effect)."""
        return "\n".join(h["text"] for h in self.history) + ("\n" if self.history else "")

    def save(self, path):
        """Write the design as a .logo file."""
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(self.source())
        return f"saved {len(self.history)} line(s) to {path}"

    def load(self, path, replace=False):
        """Run a .logo file on this turtle (added as ONE undo step).  replace=True starts fresh."""
        with open(path, "r", encoding="utf-8") as fh:
            text = fh.read()
        if replace:
            self.reset()
        keep = self.base_dir
        self.base_dir = os.path.dirname(os.path.abspath(path))     # `use file` finds neighbours
        if self.base_dir not in self.mesh_dirs:
            self.mesh_dirs.append(self.base_dir)
        try:
            r = self.run(text)
        finally:
            self.base_dir = keep
            self.logo.base_dir = keep
        return r

    # ---------------------------------------------------------------- properties
    def props(self):
        """Every property of the current turtle, as plain Python values."""
        st, t = self.st, self.t
        q = st.query
        return {
            "turtle": t.name, "turtles": list(st.turtles),
            "x": q("xcor"), "y": q("ycor"), "z": q("zcor"),
            "heading": q("heading"), "pitch": q("pitch"), "roll": q("roll"),
            "pen": bool(t.pen), "pensize": float(t.size), "width": float(t.size * 2),
            "pencolor": t.pencolor, "fillcolor": t.fillcolor,
            "fillmode": t.fillmode, "fillthick": float(t.thick), "detail": int(t.detail),
            "joints": bool(t.joints), "speed": int(t.speed), "visible": bool(t.visible),
            "shape": t.shape, "fontsize": float(t.fontsize),
            "filling": t.fill is not None, "stamps": len(t.stamps),
            "items": len(st.live()), "lines": len(self.history),
        }

    def set(self, **kw):
        """Set properties through LOGO lines (so they are in the saved script and undoable).
        Names: pencolor fillcolor color pensize width detail fillthick fillmode speed shape
        fontsize joints pen visible x y z heading pitch roll.  Pose changes MOVE the turtle without
        drawing.  Returns the list of LOGO lines run."""
        cur = self.props()
        lines = []
        for k, v in kw.items():
            if v is None:
                continue
            if k in _SETTERS:
                if k == "fillmode" and str(v) not in FILL_MODES:
                    raise TurtleError(f"fillmode is one of {', '.join(FILL_MODES)}")
                if k == "detail" and float(v) < 3:
                    raise TurtleError("detail (sides) must be at least 3")
                if k in ("pensize", "width") and float(v) <= 0:
                    raise TurtleError(f"{k} must be above 0")
                lines.append(f"{_SETTERS[k]} {_fmt(v)}")
            elif k in _BOOLS:
                on, off = _BOOLS[k]
                want = v if isinstance(v, bool) else str(v).lower() in ("1", "true", "on", "yes", "down")
                lines.append(on if want else off)
            elif k in _POSE:
                cur[k] = float(v)
            else:
                raise TurtleError(f"unknown property '{k}'")
        pose = {k: kw[k] for k in _POSE if kw.get(k) is not None}
        if {"x", "y", "z"} & set(pose):
            lines.append(f"teleport {_fmt(cur['x'])} {_fmt(cur['y'])} {_fmt(cur['z'])}")
        if {"heading", "pitch", "roll"} & set(pose):
            lines.append(f"setorientation {_fmt(cur['heading'])} {_fmt(cur['pitch'])} {_fmt(cur['roll'])}")
        for ln in lines:
            self.run(ln)
        return lines

    # ---------------------------------------------------------------- events (keys / clicks)
    def key(self, key):
        """Fire the program's onkey handlers for this key; returns how many ran.  The effect is
        ONE undo step and is NOT added to the saved script (the handler is in the script)."""
        return self._event("key", key)

    def click(self, x, y, z=0.0):
        """Fire the program's onscreenclick handlers at a point; returns how many ran."""
        return self._event("screenclick", 1, float(x), float(y), float(z))

    def _event(self, kind, arg, *a):
        st = self.st
        mark, style, tname = st.mark(), self.t.style(), self.t.name
        try:
            n = st.fire(kind, arg, *a)
        except Exception as exc:                                   # noqa: BLE001
            self._rewind(mark, style, tname)
            raise TurtleError(f"{type(exc).__name__}: {exc}") from None
        if n and len(st.journal) > mark:
            self.history.append({"text": f"; ({kind} {arg})", "mark": mark, "style": style, "turtle": tname})
            self.revision += 1
        return n

    def run_timers(self):
        """Run pending ontimer callbacks (the Studio has no clock of its own)."""
        st = self.st
        mark, style, tname = st.mark(), self.t.style(), self.t.name
        st.run_timers()
        if len(st.journal) > mark:
            self.history.append({"text": "; (timers)", "mark": mark, "style": style, "turtle": tname})
            self.revision += 1

    # ---------------------------------------------------------------- preview
    def preview(self, cursor=True, mesh_cls=None):
        """Live geometry for the viewer: [(name, Mesh3d)], one per colour (+ the turtle cursor).
        Raw shells, not baked, so it is cheap enough to refresh after every command."""
        if mesh_cls is None:
            import mesh_io
            mesh_cls = mesh_io.Mesh3d
        out = []
        for _path, col, tris in merged(self.st.live()):
            if len(tris):
                out.append((f"turtle {col}", _soup_mesh(mesh_cls, tris, f"turtle {col}", col)))
        if cursor:
            for i, (tris, col) in enumerate(self.st.cursor_shells()):
                if len(tris):
                    out.append((f"turtle cursor {i + 1}", _soup_mesh(mesh_cls, np.asarray(tris), "cursor", col)))
        return out

    def bounds(self):
        """(lo, hi) of everything drawn, or None."""
        tris = [c.tris for c in self.st.live() if len(c.tris)]
        if not tris:
            return None
        P = np.concatenate(tris).reshape(-1, 3)
        return P.min(axis=0), P.max(axis=0)

    def stats(self):
        """A one-line summary: pieces, triangles, colours, size."""
        live = self.st.live()
        tri = sum(len(c.tris) for c in live)
        b = self.bounds()
        size = "" if b is None else " size %s" % " x ".join(f"{v:.3g}" for v in (b[1] - b[0]))
        cols = len({c.color for c in live})
        return f"{len(live)} piece(s), {tri} triangles, {cols} colour(s){size}"

    # ---------------------------------------------------------------- commit
    def commit(self, session, name_prefix="", bake=True, clear=False):
        """Turn the drawing into scene objects (mesh3d entries).  `session` is a commands3d.Session
        or the viewer's App adapter (.entries .mesh_dir ._rebuild).  clear=True empties the
        drawing afterwards (the pose and pen stay) so the next design starts clean."""
        res = turtle3d.commit(self.st, session, name_prefix=name_prefix, bake=bake)
        if res.made:
            files = frozenset(e.mesh_src for e in session.entries if e.name in res.names)
            self.committed = (self._signature(), files)
            if clear:
                self.clear()
        return res

    def _signature(self):
        return tuple((col, hash(np.asarray(tris).tobytes())) for _p, col, tris in merged(self.st.live()))

    def is_committed(self, entries):
        """True while the drawing is exactly what was last committed AND those objects are still
        in `entries`, so a preview of it would only sit on top of the real objects."""
        if not self.committed:
            return False
        signature, files = self.committed
        return files <= {getattr(e, "mesh_src", None) for e in entries} and signature == self._signature()


def _soup_mesh(mesh_cls, tris, name, colour):
    """A display-only Mesh3d from a (T,3,3) triangle soup (no welding)."""
    tris = np.asarray(tris, float).reshape(-1, 3, 3)
    verts = tris.reshape(-1, 3)
    idx = [(3 * i, 3 * i + 1, 3 * i + 2) for i in range(len(tris))]
    return mesh_cls(verts, idx, name=name, bc=colour, fc=colour)
