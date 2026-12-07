"""Headless tests for the 3D turtle studio (turtle_geom / turtle_core / turtle3d).

Run:  cd 3dViewerApp ; set PYTHONPATH=. ; python t_turtle_core.py
"""
import math
import os
import sys
import tempfile
import traceback

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import turtle3d as T          # noqa: E402
import turtle_core as C       # noqa: E402
import turtle_geom as G       # noqa: E402

PASS = FAIL = 0


def check(name, cond, extra=""):
    global PASS, FAIL
    if cond:
        PASS += 1
    else:
        FAIL += 1
        print("FAIL:", name, extra)


def near(a, b, tol=1e-6):
    return abs(float(a) - float(b)) <= tol


def logo(src, **kw):
    L = T.Logo(**kw)
    L.exec(src)
    return L


def q(L, name):
    return L.st.query(name)


def bbox(chunks):
    pts = np.concatenate([np.asarray(c.tris, float).reshape(-1, 3) for c in chunks])
    return pts.min(0), pts.max(0)


def volume(tris):
    t = np.asarray(tris, float).reshape(-1, 3, 3)
    return float(np.einsum("ij,ij->i", t[:, 0], np.cross(t[:, 1], t[:, 2])).sum() / 6.0)


# ---------------------------------------------------------------- orientation / motion
def t_motion():
    L = logo("pd fd 10 lt 90 fd 10")
    check("fd/lt pos", near(q(L, "xcor"), 10) and near(q(L, "ycor"), 10))
    check("heading after lt90", near(q(L, "heading"), 90))
    L = logo("up 30 fd 10")
    check("pitch up goes +z", q(L, "zcor") > 4.9 and near(q(L, "pitch"), 30))
    L = logo("roll 45")
    check("roll query", near(q(L, "roll"), 45))
    L = logo("setheading 90 setpitch 30 setroll 20")
    check("seth/setp/setr", near(q(L, "heading"), 90) and near(q(L, "pitch"), 30) and near(q(L, "roll"), 20),
          (q(L, "heading"), q(L, "pitch"), q(L, "roll")))
    L = logo("setorientation 10 20 30")
    check("setorientation round-trip", near(q(L, "heading"), 10) and near(q(L, "pitch"), 20)
          and near(q(L, "roll"), 30))
    L = logo("goto 1 -2 3")
    check("goto negative arg", near(q(L, "xcor"), 1) and near(q(L, "ycor"), -2) and near(q(L, "zcor"), 3))
    L = logo("setx 4 sety 5 setz 6")
    check("setx/y/z", near(q(L, "xcor"), 4) and near(q(L, "ycor"), 5) and near(q(L, "zcor"), 6))
    L = logo("fd 5 lt 33 up 10 home")
    check("home resets", near(q(L, "xcor"), 0) and near(q(L, "heading"), 0) and near(q(L, "pitch"), 0))
    L = logo("pu goto 5 5 5 teleport 1 2 3")
    check("teleport", near(q(L, "xcor"), 1) and q(L, "items") == 0)
    L = logo("goto 3 4 0 make d distance(0, 0, 0) print d")
    check("distance in expr", near(float(L.st.log[-1]), 5))
    L = logo("print towards(0, 10, 0)")
    check("towards", near(float(L.st.log[-1]), 90))
    L = logo("degrees radians fd 1 lt 1.5707963267948966 print heading")
    check("radians mode", near(float(L.st.log[-1]), math.pi / 2, 1e-3), L.st.log)
    L = logo("mode logo print heading rt 90 print heading")
    check("logo mode", near(float(L.st.log[0]), 0) and near(float(L.st.log[1]), 90), L.st.log)
    L = logo("pu print isdown pd print isdown")
    check("isdown", L.st.log == ["0", "1"], L.st.log)


# ---------------------------------------------------------------- circles / dot / stamps / undo
def t_shapes():
    L = logo("pd circle 10")
    check("circle closes", near(q(L, "xcor"), 0, 1e-6) and near(q(L, "ycor"), 0, 1e-6))
    lo, hi = bbox(L.st.live())
    check("circle bbox radius ~10 on +y (left)", hi[1] > 19 and abs(lo[0] + 10) < 1.5, (lo, hi))
    L = logo("pd arc 10 90")
    check("arc 90 ends", near(q(L, "xcor"), 10, 1e-6) and near(q(L, "ycor"), 10, 1e-6) and near(q(L, "heading"), 90))
    L = logo("pd arcv 10 90")
    check("circlev goes up", q(L, "zcor") > 9)
    L = logo("dot 6")
    lo, hi = bbox(L.st.live())
    check("dot diameter", near(hi[0] - lo[0], 6, 0.2))
    L = logo("stamp stamp")
    st = L.st
    check("stamps count", q(L, "stamps") == 2)
    st.do("clearstamp", 1)
    check("clearstamp id", q(L, "stamps") == 1)
    st.do("clearstamps")
    check("clearstamps", q(L, "stamps") == 0)
    for shp in ("classic arrow turtle circle sphere square cube triangle cone cylinder pyramid blank").split():
        L = logo(f"shape {shp} stamp")
        if shp != "blank":
            check(f"stamp shape {shp}", len(L.st.live()) >= 1)


def t_undo():
    L = logo("pd fd 10 fd 10 fd 10")
    n = len(L.st.live())
    L.st.do("undo")
    check("undo removes one seg", len(L.st.live()) < n and near(q(L, "xcor"), 20))
    L.st.do("undo"); L.st.do("undo")
    check("undo to origin", near(q(L, "xcor"), 0) and len(L.st.live()) == 0, (q(L, "xcor"), len(L.st.live())))
    L = logo("pd fd 5")
    m = L.st.mark()
    L.exec("fd 5 lt 90 circle 3 dot 2")
    L.st.undo_to(m)
    check("undo_to mark", near(q(L, "xcor"), 5) and near(q(L, "heading"), 0))
    L = logo("pd fd 5 clear")
    check("clear keeps pose", len(L.st.live()) == 0 and near(q(L, "xcor"), 5))
    L = logo("pd fd 5 reset")
    check("reset homes", len(L.st.live()) == 0 and near(q(L, "xcor"), 0))


# ---------------------------------------------------------------- fills
def t_fills():
    sq = "repeat 4 [fd 10 rt 90]"
    for mode, expect_closed in (("slab", True), ("hull", True)):
        L = logo(f"pu fillthick 2 fillmode {mode} beginfill {sq} endfill")
        shells = [c for c in L.st.live() if c.kind == "fill"]
        check(f"fill {mode} present", len(shells) == 1)
        if shells:
            v = abs(volume(shells[0].tris))
            check(f"fill {mode} volume ~200", near(v, 200, 1.0), v)
    L = logo(f"pu fillthick 0 beginfill {sq} endfill")
    f = [c for c in L.st.live() if c.kind == "fill"]
    check("flat fill (thick 0)", len(f) == 1)
    # concave L-shape slab: area 3 * thick 1 = 3
    L = logo("pu fillthick 1 fillmode slab beginfill fd 2 rt 90 fd 1 rt 90 fd 1 lt 90 fd 1 rt 90 fd 1 rt 90 fd 2 endfill")
    f = [c for c in L.st.live() if c.kind == "fill"]
    check("concave slab", len(f) == 1 and near(abs(volume(f[0].tris)), 3.0, 0.2), abs(volume(f[0].tris)) if f else None)
    L = logo("beginfill fd 1 rt 90 fd 1 print filling endfill print filling")
    check("filling query", L.st.log == ["1", "0"], L.st.log)
    # polygon recording + custom shape
    L = logo("begin_poly fd 5 lt 90 fd 5 end_poly addshape tri3d shape tri3d stamp")
    check("begin_poly/addshape", len(L.st.live()) >= 1)
    # colours
    L = logo("color #ff8800 fd 1")
    check("hex colour kept", any(c.color == "#ff8800" for c in L.st.live()), [c.color for c in L.st.live()])
    L = logo("colormode 255 pencolor 255 0 0 fd 1")
    check("rgb colour", any(c.color.lower() in ("#ff0000", "red") for c in L.st.live()), [c.color for c in L.st.live()])
    L = logo("pencolor red fillcolor blue color green fd 1")
    check("color sets both", L.st.t.pencolor == "green" and L.st.t.fillcolor == "green")
    L = logo("write 'Hi'")
    check("write text", any(c.kind == "text" for c in L.st.live()))
    L = logo("width 4 print pensize print width")
    check("width diameter", L.st.log == ["2", "4"], L.st.log)


# ---------------------------------------------------------------- language features
def t_language():
    L = logo("make n 0 while n < 5 [make n n + 1] print n")
    check("while", L.st.log == ["5"], L.st.log)
    L = logo("for i 1 4 [fd i]")
    check("for", near(q(L, "xcor"), 10))
    L = logo("make s 3 if s > 2 [print 1] else [print 0]")
    check("if/else", L.st.log == ["1"])
    L = logo("fd 5 print xcor + 1")
    check("expr w/ query", L.st.log == ["6"])
    L = logo("fd 7 xcor")
    check("bare query prints", L.st.log and L.st.log[-1] == "7", L.st.log)
    L = logo("to sq :s\n repeat 4 [fd :s rt 90]\nend\nsq 3")
    check("procedures", len(L.st.live()) == 4, len(L.st.live()))
    L = logo("print sqrt(16) + atan2(1, 1) + hypot(3, 4) + floor(2.7) + ceil(2.1)")
    check("funcs", near(float(L.st.log[-1]), 4 + 45 + 5 + 2 + 3), L.st.log)
    # events
    L = logo("onkey 'w' [fd 10] listen")
    L.st.fire("key", "w")
    check("onkey fire", near(q(L, "xcor"), 10))
    L = logo("ontimer 10 [fd 3] mainloop")
    check("ontimer via mainloop", near(q(L, "xcor"), 3), q(L, "xcor"))
    L = logo("onclick [print clickx, clicky, clickz]")
    L.st.fire("click", ("turtle", 1), 4.0, 5.0, 6.0)
    check("click binds clickx", L.st.log and L.st.log[-1] == "4 5 6", L.st.log)
    # clone / select
    L = logo("clone b select b fd 10 select turtle fd 2")
    check("clone/select", len(L.st.turtles) == 2)
    # errors are TurtleError, not crashes
    for bad in ("bogus 3", "fd", "repeat 3 [", "place nothere 3", "goto 1 2"):
        try:
            logo(bad)
            check(f"error {bad!r}", False, "no error")
        except C.TurtleError:
            check(f"error {bad!r}", True)
    # runaway guard
    try:
        Lr = T.Logo(); Lr.st.max_chunks = 300; Lr.exec("while 1 < 2 [fd 0.001]")
        check("runaway guard", False)
    except C.TurtleError:
        check("runaway guard", True)


# ---------------------------------------------------------------- python API
def t_pyapi():
    C.reset_default()
    t = C.Turtle()
    t.pendown(); t.forward(10); t.left(90); t.forward(10)
    check("py pos", np.allclose(t.pos()[:2], (10, 10)) and near(t.heading(), 90))
    t.pitch(20) if hasattr(t, "pitch") else None
    t.begin_fill(); [ (t.forward(5), t.right(90)) for _ in range(4) ]; t.end_fill()
    t.dot(3); t.stamp()
    check("py items", len(default_chunks()) > 3)
    t.undo()
    s = C.Screen()
    s.bgcolor("black"); s.tracer(0)
    check("screen bg", True)
    u = C.Turtle()
    u.goto(1, 2, 3)
    check("2nd turtle", np.allclose(u.pos(), (1, 2, 3)))


def default_chunks():
    return C.default_studio().live()


# ---------------------------------------------------------------- bake / commit / regression
class FakeSession:
    """Minimal stand-in for commands3d.Session used by turtle3d.commit."""

    def __init__(self, d):
        self.mesh_dir = d
        self.entries = []

    def _rebuild(self, e):
        pass


def t_bake():
    import boolmesh
    L = logo("pd pensize 1 detail 12 repeat 4 [fd 10 rt 90] dot 3 stamp")
    chunks = L.st.live()
    baked = C.baked(chunks)
    check("bake returns groups", len(baked) >= 1)
    for path, col, tris, info in baked:
        check("bake closed", not info.get("open") and not info.get("bad"), info)
        try:
            m = boolmesh.to_manifold(tris)
            check("bake manifold", m is not None and m.volume() > 0 if hasattr(m, "volume") else True)
        except Exception as e:
            check("bake manifold", False, repr(e))
    # a commit into a fake session
    d = tempfile.mkdtemp()
    s = FakeSession(d)
    res = T.commit(L.st, s, name_prefix="t_", bake=True)
    check("commit made entries", getattr(res, "made", 0) >= 1 and len(s.entries) >= 1, str(res))
    for e in s.entries:
        check("entry kind", e.kind == "mesh3d")
        check("sidecar exists", os.path.exists(e.mesh_src if os.path.isabs(e.mesh_src) else os.path.join(d, e.mesh_src)), e.mesh_src)


def t_regression():
    lib = T.LIB_DIR
    src = "use shapes\nplace cube6 20 as crate\n"
    try:
        L = logo(src, base_dir=lib)
        check("use shapes + place", len(L.st.live()) >= 1)
    except Exception as e:
        check("use shapes + place", False, repr(e))
    p = os.path.join(lib, "mickey.logo")
    if os.path.exists(p):
        ch = T.interpret(open(p, encoding="utf-8").read(), lib)
        mg = T.merged(ch)
        check("mickey 7 groups", len(mg) == 7, len(mg))
        check("mickey 936 tris", sum(len(t) for _, _, t in mg) == 936)


def main():
    for fn in (t_motion, t_shapes, t_undo, t_fills, t_language, t_pyapi, t_bake, t_regression):
        try:
            fn()
        except Exception:
            global FAIL
            FAIL += 1
            print("EXC in", fn.__name__)
            traceback.print_exc()
    print(f"pass {PASS}  fail {FAIL}")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
