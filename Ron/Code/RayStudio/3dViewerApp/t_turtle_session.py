"""t_turtle_session.py - Phase 3 logic: the live turtle design session (headless).

    python -u t_turtle_session.py        (system Python 3.12; PYTHONPATH = this folder)
"""
import os
import sys
import tempfile
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import numpy as np                       # noqa: E402
import boolmesh                          # noqa: E402
import mesh_io                           # noqa: E402
from commands3d import Session           # noqa: E402
from turtle_core import TurtleError      # noqa: E402
from turtle_session import TurtleSession  # noqa: E402

PASS = FAIL = 0
TMP = tempfile.mkdtemp(prefix="tsess_")


def check(cond, what):
    global PASS, FAIL
    if cond:
        PASS += 1
    else:
        FAIL += 1
        print("FAIL:", what)


def case(fn):
    try:
        fn()
    except Exception:                    # noqa: BLE001
        global FAIL
        FAIL += 1
        print("CRASH in", fn.__name__)
        traceback.print_exc()


def t_run_and_undo():
    s = TurtleSession()
    r = s.run("pensize 2\ncolor red\nfd 10")
    check(r.startswith("ok"), f"ok message ({r!r})")
    check(abs(s.props()["x"] - 10) < 1e-9, "moved to x=10")
    s.run("rt 90\nfd 5")
    p = s.props()
    check(abs(p["y"] + 5) < 1e-9, f"turned right then fd -> y=-5 ({p['y']})")
    n0 = s.props()["items"]
    check(s.undo() == 1, "undo returns 1")
    p = s.props()
    check(abs(p["y"]) < 1e-9 and abs(p["x"] - 10) < 1e-9, "undo restores pose")
    check(s.props()["items"] < n0, "undo removes the drawing")
    check(s.undo(5) == 1, "undo more than there is stops at the start")
    check(s.props()["items"] == 0 and s.props()["pensize"] == 0.5, "fully undone incl. pen style")
    check(s.undo() == 0, "nothing left to undo")


def t_error_leaves_no_trace():
    s = TurtleSession()
    s.run("fd 10")
    n = len(s.history)
    for bad in ("fd 5\nfrobnicate 3", "fd 5\nfd 1/0", "repeat 3 [ fd", "goto 1 2", "color"):
        try:
            s.run(bad)
            check(False, f"error expected for {bad!r}")
        except TurtleError:
            pass
    p = s.props()
    check(abs(p["x"] - 10) < 1e-9 and len(s.history) == n, f"failed lines leave pose+history alone {p['x']}")
    check(s.props()["items"] == 1, "no half-drawn pieces from failed lines")


def t_print_and_queries():
    s = TurtleSession()
    r = s.run("fd 3\nprint xcor, ycor, zcor")
    check(r.printed == ("3 0 0",) and str(r) == "3 0 0", f"print captured {r.printed}")
    r = s.run("heading")
    check("0" in r.printed[0], "bare query prints")


def t_procedures_persist():
    s = TurtleSession()
    s.run("to sq :n\nrepeat 4 [ fd :n rt 90 ]\nend")
    s.run("sq 10")
    s.run("make k 7")
    s.run("fd :k")
    check(abs(s.props()["x"] - 7) < 1e-9, "variable persists across lines")
    check(s.props()["items"] >= 5, "procedure drew")


def t_properties():
    s = TurtleSession()
    lines = s.set(pensize=2, pencolor="blue", fillcolor="#ff8800", fillmode="hull", fillthick=1.5,
                  detail=16, joints=False, speed=7, shape="cube")
    check(len(lines) == 9, f"9 setter lines {lines}")
    p = s.props()
    check(p["pensize"] == 2 and p["pencolor"] == "blue" and p["fillcolor"] == "#ff8800", "colours/size set")
    check(p["fillmode"] == "hull" and p["fillthick"] == 1.5 and p["detail"] == 16, "fill+detail set")
    check(not p["joints"] and p["speed"] == 7 and p["shape"] == "cube", "joints/speed/shape set")
    s.set(x=5, y=6, z=7)
    p = s.props()
    check((p["x"], p["y"], p["z"]) == (5, 6, 7), f"teleported {p['x'], p['y'], p['z']}")
    check(s.props()["items"] == 0, "pose move draws nothing")
    s.set(heading=90, pitch=30, roll=10)
    p = s.props()
    check(abs(p["heading"] - 90) < 1e-6 and abs(p["pitch"] - 30) < 1e-6 and abs(p["roll"] - 10) < 1e-6,
          f"orientation set {p['heading'], p['pitch'], p['roll']}")
    s.set(pen=False)
    check(not s.props()["pen"], "pen up")
    s.set(pen=True, visible=False)
    p = s.props()
    check(p["pen"] and not p["visible"], "pen down + hidden")
    for bad in ({"fillmode": "bogus"}, {"detail": 2}, {"pensize": 0}, {"nosuch": 1}, {"pencolor": "dark red"}):
        try:
            s.set(**bad)
            check(False, f"expected error for {bad}")
        except TurtleError:
            pass
    # undo restores the pen style (not journaled by the Studio itself)
    before = s.props()["pensize"]
    s.set(pensize=9)
    s.undo()
    check(s.props()["pensize"] == before, "undo of a property edit restores it")


def t_script_roundtrip():
    s = TurtleSession()
    s.set(pensize=1.5, pencolor="red")
    s.run("fd 20\nrt 90\nup 30\nfd 10")
    src = s.source()
    check("pensize" in src and "fd 20" in src, "source holds every line")
    path = os.path.join(TMP, "d.logo")
    s.save(path)
    s2 = TurtleSession()
    s2.load(path)
    a, b = s.props(), s2.props()
    check(all(abs(a[k] - b[k]) < 1e-9 for k in ("x", "y", "z", "heading", "pitch", "roll")), "same pose after reload")
    check(a["items"] == b["items"], "same pieces after reload")
    # replace=True
    s2.run("fd 99")
    s2.load(path, replace=True)
    check(abs(s2.props()["x"] - a["x"]) < 1e-9, "load(replace) starts fresh")
    # a loaded file is ONE undo step
    s3 = TurtleSession()
    s3.load(path)
    check(s3.undo() == 1 and s3.props()["items"] == 0, "file load undoes as one step")


def t_events():
    s = TurtleSession()
    s.run("onkey 'w' [ fd 5 ]\nonscreenclick [ goto clickx clicky clickz ]")
    check(s.key("w") == 1 and abs(s.props()["x"] - 5) < 1e-9, "onkey fires")
    check(s.key("q") == 0, "unbound key fires nothing")
    s.click(3, 4, 0)
    p = s.props()
    check((p["x"], p["y"]) == (3, 4), f"click handler got coordinates ({p['x'], p['y']})")
    s.undo()
    check((s.props()["x"], s.props()["y"]) == (5, 0), "event is one undo step")


def t_preview():
    s = TurtleSession()
    check(s.preview(cursor=False) == [], "empty drawing -> no preview")
    s.run("pensize 2\ncolor red\nfd 10\ncolor blue\nfd 10")
    pv = s.preview(cursor=False)
    check(len(pv) == 2, f"one mesh per colour ({[n for n, _ in pv]})")
    for _n, m in pv:
        check(isinstance(m, mesh_io.Mesh3d) and len(m.tris) > 20, "Mesh3d with triangles")
        v, t, _tw = m.triangles()
        check(len(v) == 3 * len(t), "soup arrays are consistent")
    withc = s.preview(cursor=True)
    check(len(withc) > len(pv), "turtle cursor adds a ghost")
    s.set(visible=False)
    check(len(s.preview(cursor=True)) == len(pv), "hidden turtle -> no cursor")
    lo, hi = s.bounds()
    check(hi[0] - lo[0] > 20, f"bounds span the drawing {hi[0] - lo[0]:.1f}")
    check("2 piece" in s.stats() or "piece" in s.stats(), s.stats())


def t_commit():
    s = TurtleSession()
    s.run("pensize 2\ncolor red\nfd 10\nrt 90\nfd 10")
    sc = Session(os.path.join(TMP, "meshes"))
    r = s.commit(sc, name_prefix="p_")
    check(r.made == 1 and sc.entries[0].name.startswith("p_"), f"committed one object ({r})")
    m = boolmesh.to_manifold(__import__("viewer3d").scene_groups(sc.entries, 1.0)[0][0][1])
    check(m.volume() > 0, "committed object is a solid")
    check(s.props()["items"] > 0, "drawing kept by default")
    r2 = s.commit(sc, name_prefix="q_", clear=True)
    check(r2.made == 1 and s.props()["items"] == 0, "clear=True empties the drawing")
    check(abs(s.props()["y"] + 10) < 1e-9, "pose survives clear")
    check(s.commit(sc).made == 0, "committing nothing makes nothing")


def t_runaway():
    s = TurtleSession()
    try:
        s.run("while 1 [ fd 0.001 ]")
        check(False, "runaway loop must stop")
    except TurtleError as exc:
        check("too large" in str(exc) or "too many" in str(exc) or "steps" in str(exc) or "pieces" in str(exc),
              f"runaway stopped cleanly ({exc})")
    check(s.props()["items"] == 0, "runaway rolled back")


def t_reset_and_clear():
    s = TurtleSession()
    s.run("fd 10\nfd 5")
    s.clear()
    p = s.props()
    check(p["items"] == 0 and abs(p["x"] - 15) < 1e-9 and p["lines"] == 0, "clear keeps pose, drops drawing+history")
    s.reset()
    check(s.props()["x"] == 0 and s.props()["items"] == 0, "reset goes home")


if __name__ == "__main__":
    for fn in [v for k, v in sorted(globals().items()) if k.startswith("t_") and callable(v)]:
        case(fn)
    print(f"pass {PASS} fail {FAIL}")
    sys.exit(1 if FAIL else 0)
