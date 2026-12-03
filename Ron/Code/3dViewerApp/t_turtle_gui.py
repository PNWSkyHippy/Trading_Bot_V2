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

    # plan view click
    root.update()
    w.draw_plan()
    cx, cy, s = w._plan_map

    class E:
        x = cx + 10 * s
        y = cy - 20 * s
    w._plan_click(E, False)
    p = w.s.props()
    check(abs(p["x"] - 10) < 0.2 and abs(p["y"] - 20) < 0.2, f"plan click goto ({p['x']:.2f}, {p['y']:.2f})")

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
