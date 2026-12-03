"""t_turtle_gui.py - Phase 3 GUI smoke test: drives the Turtle Studio window with a fake App (Tk, withdrawn).

    python -u t_turtle_gui.py        (system Python 3.12; PYTHONPATH = this folder)
"""
import os
import sys
import tempfile
import traceback
import tkinter as tk

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import numpy as np                             # noqa: E402

import turtle_gui                              # noqa: E402
from commands3d import Session                 # noqa: E402
from turtle_session import TurtleSession       # noqa: E402

PASS = FAIL = 0
TMP = tempfile.mkdtemp(prefix="tgui_")


def check(cond, what):
    global PASS, FAIL
    if cond:
        PASS += 1
    else:
        FAIL += 1
        print("FAIL:", what)


class FakeApp:
    """Just what TurtleStudioWindow touches."""

    def __init__(self, root):
        self.root = root
        self.ghosts = []
        self.turtle_studio = None
        self.redraws = self.saves = self.refreshes = 0
        self.sess = Session(os.path.join(TMP, "meshes"))

    def redraw(self):
        self.redraws += 1

    def save(self):
        self.saves += 1

    def refresh(self):
        self.refreshes += 1

    def pick(self, var, parent=None):
        var.set("green")

    def turtle_adapter(self):
        return self.sess


def pump(root, n=5):
    for _ in range(n):
        root.update()
        root.after(40)
        root.update()


class Ev:
    """A fake mouse event."""

    def __init__(self, x, y, state=0, delta=0):
        self.x, self.y, self.state, self.delta = int(round(x)), int(round(y)), state, delta


def screen_of(v, point):
    W, H = v.size()
    xy, _d = v.cam.project(np.array(point, float), W, H)
    return float(xy[0]), float(xy[1])


def click(v, sx, sy, button=1, state=0):
    v._down(Ev(sx, sy, state), button)
    v._up(Ev(sx, sy, state))


def drag(v, x0, y0, x1, y1, button=1, state=0):
    v._down(Ev(x0, y0, state), button)
    v._drag(Ev(x1, y1, state))
    v._up(Ev(x1, y1, state))


def view_checks(root, w):
    """The 3D view: presets, clicks on the work plane, rotate / pan / zoom."""
    v = w.view
    w.cmd("home\nteleport 0 0 0", echo=False)
    root.update()
    for name, target, plane in (("top", (10, 20, 0), 2), ("front", (10, 0, 15), 1), ("side", (0, 12, 8), 0),
                                ("iso", (-6, 14, 0), 2)):
        w.cmd("teleport 0 0 0", echo=False)
        v.preset(name)
        v.draw()
        check(v.cam.work_axis() == plane, f"{name}: work plane axis {v.cam.work_axis()}")
        click(v, *screen_of(v, target))
        got = w.s.t.p
        tol = 1.5 / v.cam.scale                 # one pixel of rounding
        check(np.abs(got - target).max() < tol, f"{name} click goto {got.round(2)} wanted {target}")
    n = w.s.props()["items"]
    click(v, *screen_of(v, (5, 5, 0)), state=1)
    check(w.s.props()["items"] == n and abs(w.s.t.p[0] - 5) < 0.3, "shift+click jumps without drawing")

    pose = w.s.t.p.copy()
    az, el = v.cam.az, v.cam.el
    drag(v, 100, 100, 160, 140)
    check(v.cam.az != az and v.cam.el != el and np.allclose(w.s.t.p, pose), "drag rotates and does not move the turtle")
    c0 = v.cam.center.copy()
    drag(v, 100, 100, 150, 100, button=3)
    check(not np.allclose(v.cam.center, c0) and not v.cam.auto, "right-drag pans")
    c0 = v.cam.center.copy()
    drag(v, 100, 100, 100, 150, state=1)
    check(not np.allclose(v.cam.center, c0), "shift+drag pans")
    W, H = v.size()
    under = v.point_at(120, 90)
    s0 = v.cam.scale
    v._wheel(Ev(120, 90, delta=120), True)
    check(v.cam.scale > s0, "wheel zooms in")
    check(np.allclose(v.point_at(120, 90), under, atol=1e-6), "zoom keeps the point under the cursor")
    v.fit()
    check(v.cam.auto, "Fit frames the drawing again")
    sx, sy = screen_of(v, w.s.t.p)
    check(0 <= sx <= W and 0 <= sy <= H, "turtle on screen after Fit")
    check(len(v.canvas.find_withtag("turtle")) == 3 and len(v.canvas.find_all()) > 30, "view drew turtle + solids")

    w.cmd("onclick_seen = 0", echo=False)
    click(v, 50, 50, button=3)
    check("onscreenclick" in w.v_last.get(), f"right-click reports ({w.v_last.get()!r})")

    v.preset("iso")
    w.cmd("cube 5", echo=False)
    v.draw()
    _p, _i, closed, _n = v._triangles()
    check(closed.all(), "all shells closed")
    w._view_key("rotate", 15, 0, always=True)
    w._view_key("zoom", 1.25, always=True)
    w._view_key("preset", "top", always=True)
    check(v.cam.el == 90, "Ctrl-key view commands")


def main():
    root = tk.Tk()
    root.withdraw()
    app = FakeApp(root)
    auto = os.path.join(TMP, "auto.logo")
    w = turtle_gui.TurtleStudioWindow(app, session=TurtleSession(), autosave=auto, ask_restore=False)
    app.turtle_studio = w
    root.update()

    # console
    w.v_cmd.set("pensize 2\ncolor red\nfd 20")
    w.run_entry()
    check(abs(w.s.props()["x"] - 20) < 1e-9, "console line ran")
    w.v_cmd.set("fd 1/0")
    w.run_entry()
    check(abs(w.s.props()["x"] - 20) < 1e-9, "bad line left the turtle alone")
    w.v_cmd.set("fd 3")
    w.run_entry()
    check(w._hist[-1] == "fd 3" and w._hpos == len(w._hist), "history recorded")
    w._history(-1)
    check(w.v_cmd.get() == "fd 3", "Up recalls last line")
    w._history(-1)
    check(w.v_cmd.get() == "fd 1/0", "Up twice recalls the earlier one")
    w.v_cmd.set("")
    w.undo()
    check(abs(w.s.props()["x"] - 20) < 1e-9, "undo button")

    # preview ghost + autosave
    pump(root)
    check(len(app.ghosts) >= 2, f"ghost shows drawing + cursor ({len(app.ghosts)})")
    check(app.redraws > 0, "3D view asked to redraw")
    check(os.path.exists(auto) and "fd 20" in open(auto, encoding="utf-8").read(), "autosave written")
    n_ghost = len(app.ghosts)
    w.cmd("fd 5")
    pump(root)
    check(len(app.ghosts) == n_ghost, "ghost replaced, not piled up")

    # pad
    w.v_step.set("4")
    w.v_turn.set("30")
    for t in ("Pitch up (PgUp)", "Forward (Up)"):
        pass
    w.cmd("up 30")
    w.cmd("fd 4")
    check(w.s.props()["z"] > 1.5, f"pitched up then forward climbs z={w.s.props()['z']:.2f}")
    w.toggle_pen()
    check(not w.s.props()["pen"], "toggle pen up")
    w.toggle_pen()
    check(w.s.props()["pen"], "toggle pen down")

    # properties form
    w.vars["pencolor"].set("blue")
    w.vars["pensize"].set("3")
    w.vars["detail"].set("8")
    w.vars["joints"].set(False)
    w.apply_props()
    p = w.s.props()
    check(p["pencolor"] == "blue" and p["pensize"] == 3 and p["detail"] == 8 and not p["joints"], f"form applied {p['pencolor'], p['pensize']}")
    check(w.vars["pencolor"].get() == "blue", "form re-synced")
    w.vars["x"].set("50")
    w.apply_props()
    check(abs(w.s.props()["x"] - 50) < 1e-9, "pose via form")
    w.vars["pensize"].set("abc")
    w.apply_props()
    check(w.s.props()["pensize"] == 3, "bad number rejected")
    w.sync_props()                       # "Revert boxes" drops the bad entry
    w.vars["fillmode"].set("hull")
    w.apply_props()
    check(w.s.props()["fillmode"] == "hull", "fill mode combo")

    view_checks(root, w)

    # script tab
    w.show_script()
    txt = w.script.get("1.0", "end")
    check("fd 20" in txt, "script tab shows the design")
    n = w.s.props()["items"]
    w.script.delete("1.0", "end")
    w.script.insert("1.0", "pensize 1\nfd 10\nrt 90\nfd 10")
    w.rebuild_from_script()
    check(w.s.props()["items"] == 2, f"rebuild from script ({w.s.props()['items']} items, was {n})")
    w.script.delete("1.0", "end")
    w.script.insert("1.0", "fd 1/0")
    keep = w.s.props()["items"]
    w.rebuild_from_script()
    check(w.s.props()["items"] == keep, "failed rebuild restores the previous design")

    # files
    path = os.path.join(TMP, "x.logo")
    w.say("  " + w.s.save(path))
    check(w.load_path(path, replace=True), "load saved file")
    check(not w.load_path(os.path.join(TMP, "missing.logo")), "missing file reported, not crashed")
    check(w.s.props()["items"] == 2, "design survives a failed load")

    # commit
    w.v_prefix.set("rk_")
    w.v_clear.set(True)
    res = w.commit()
    check(res is not None and res.made >= 1, f"commit made objects ({res})")
    check(any(e.name.startswith("rk_") for e in app.sess.entries), "entry named with prefix")
    check(app.saves == 1 and app.refreshes == 1, "scene saved + refreshed")
    check(w.s.props()["items"] == 0, "drawing cleared after commit")
    check(w.commit() is None, "empty commit is a no-op")

    # events via key
    w.cmd("onkey 'w' [ fd 2 ]", echo=False)
    q0 = w.s.t.p.copy()
    kr = w.s.key("w")
    check(kr == 1 and abs(float(((w.s.t.p - q0) ** 2).sum()) ** 0.5 - 2) < 1e-6, f"onkey bound from the console (key={kr})")

    # close
    w.close()
    check(app.ghosts == [] and app.turtle_studio is None, "close removes ghosts and the handle")
    root.destroy()


if __name__ == "__main__":
    try:
        main()
    except Exception:                  # noqa: BLE001
        FAIL += 1
        traceback.print_exc()
    print(f"pass {PASS} fail {FAIL}")
    sys.exit(1 if FAIL else 0)
