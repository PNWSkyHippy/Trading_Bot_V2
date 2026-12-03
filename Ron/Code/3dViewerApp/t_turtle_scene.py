"""t_turtle_scene.py - Phase 2: turtle objects ride every scene rail (headless).

    python -u t_turtle_scene.py        (system Python 3.12; PYTHONPATH = this folder)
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
import turtle3d                          # noqa: E402
import viewer3d as V                     # noqa: E402
from commands3d import Session           # noqa: E402

PASS = FAIL = 0


def check(cond, what):
    global PASS, FAIL
    if cond:
        PASS += 1
    else:
        FAIL += 1
        print("FAIL:", what)


def vol(session, name=None):
    groups, _ = V.scene_groups(session.entries, 1.0, only=[session._find(name)] if name else None)
    return sum(boolmesh.to_manifold(f).volume() for _, f in groups), groups


def bbox(entry):
    v = np.asarray(entry.obj.verts if hasattr(entry.obj, "verts") else entry.obj.tris)
    return v.min(axis=0), v.max(axis=0)


def case(fn):
    try:
        fn()
    except Exception:                    # noqa: BLE001
        global FAIL
        FAIL += 1
        print("CRASH in", fn.__name__)
        traceback.print_exc()


TMP = tempfile.mkdtemp(prefix="tscene_")


def fresh():
    return Session(os.path.join(TMP, "meshes"))


BOX = """
pensize 1
color red
penup
pendown
fd 10
"""

# a fat tube (fused) and a short stubby one
CYL_A = "color red\npensize 3\nfd 20\n"
CYL_B = "color blue\npensize 2\npenup\ngoto 0 0 3\npendown\nfd 20\n"


def t_commit_basic():
    s = fresh()
    r = turtle3d.run(CYL_A, s, name_prefix="a_")
    check(r.made == 1, f"one object made ({r})")
    e = s.entries[0]
    check(e.kind == "mesh3d" and e.obj is not None, "entry is a built mesh3d")
    v, _ = vol(s)
    check(v > 0, "closed solid has volume")
    check(not r.open and not r.bad, "no open/bad shells")


def t_transforms():
    s = fresh()
    turtle3d.run(CYL_A, s)
    n = s.entries[0].name
    lo0, hi0 = bbox(s.entries[0])
    s.move(n, (5, 6, 7))
    lo1, hi1 = bbox(s.entries[0])
    check(np.allclose(lo1 - lo0, [5, 6, 7], atol=1e-6), "move shifts mesh")
    s.scale(n, 2.0, "origin")
    lo2, hi2 = bbox(s.entries[0])
    check(np.allclose((hi2 - lo2), (hi1 - lo1) * 2, atol=1e-5), "scale doubles size")
    s.rotate(n, 90, "z", "origin")
    check(bbox(s.entries[0])[1] is not None, "rotate ok")
    v, g = vol(s)
    check(v > 0 and len(g) == 1, "still exports after move/rotate/scale")


def t_hex_colours():
    s = fresh()
    r = turtle3d.run("color #ff8800\npensize 2\nfd 10\n", s)
    check(r.made == 1, "hex colour object made")
    e = s.entries[0]
    check(str(e.c1).startswith("#") or e.c1 in ("orange",), f"colour kept ({e.c1})")
    s.color(e.name, "#00ff00", "#112233")
    check(e.obj is not None, "recolour with hex")
    try:
        import tkinter as tk
        root = tk.Tk(); root.withdraw()
        root.winfo_rgb(e.c1)
        root.destroy()
        check(True, "tk understands the colour")
    except Exception as exc:             # noqa: BLE001
        check(False, f"tk colour: {exc}")


def t_group_and_csg():
    s = fresh()
    turtle3d.run(CYL_A, s, name_prefix="p")
    turtle3d.run(CYL_B, s, name_prefix="q")
    names = [e.name for e in s.entries]
    check(len(names) == 2, f"two objects {names}")
    a, b = names
    va, _ = vol(s, a)
    vb, _ = vol(s, b)
    # combine: b merges into a  (one solid)
    s.csg(b, "combine", a)
    vc, g = vol(s)
    check(len(g) == 1, f"combine -> one solid ({len(g)})")
    check(vc < va + vb and vc > max(va, vb), f"combine volume sane {vc:.2f} vs {va:.2f}+{vb:.2f}")
    # cut
    s.csg(b, "cut", a)
    vcut, g = vol(s)
    check(len(g) == 1 and vcut < va - 1, f"cut removes material {vcut:.2f} < {va:.2f}")
    # overlap
    s.csg(b, "overlap", a)
    vov, g = vol(s)
    check(len(g) == 1 and 0 < vov < min(va, vb), f"overlap {vov:.2f}")
    check(abs((vcut + vov) - va) < 1e-3 * va + 1e-6, "cut + overlap == whole target")
    s.csg(b, "none", "")
    v2, g = vol(s)
    check(len(g) == 2, "csg none -> two solids again")


def t_group_tag():
    s = fresh()
    turtle3d.run("color red\nfd 10\nright 90\ncolor blue\nfd 10\n", s, name_prefix="g")
    s.group([e.name for e in s.entries], "widget/arms")
    check(all(V.gsegs(e) == ["widget", "arms"] for e in s.entries), "nested group tag")
    check(len(s._members("@widget")) == len(s.entries), "@group selects all")
    s.group([e.name for e in s.entries], "")
    check(all(not e.group for e in s.entries), "ungroup")


def t_hollow():
    s = fresh()
    turtle3d.run("color white\npensize 5\nfd 20\n", s, name_prefix="h")
    n = s.entries[0].name
    v0, _ = vol(s)
    msg = s.hollow(n, 1.0, "top")
    v1, g = vol(s)
    check(0 < v1 < v0, f"hollow reduces volume {v1:.1f} < {v0:.1f} ({msg})")
    s.hollow(n, 0)
    v2, _ = vol(s)
    check(abs(v2 - v0) < 1e-6 * v0, "hollow off restores")


def t_replicate():
    s = fresh()
    turtle3d.run("color red\npensize 2\nfd 10\n", s, name_prefix="r")
    n = s.entries[0].name
    s.group([n], "post")
    msg = s.replicate("@post", 3, (10, 0, 0), 1.0, "")
    check(len(s.entries) == 4, f"3 copies ({msg})")
    check(len({e.name for e in s.entries}) == 4, "unique names")
    check(len({tuple(V.gsegs(e)) for e in s.entries}) == 4, "whole groups renamed per copy")
    v, g = vol(s)
    check(len(g) == 4, "all copies export")
    xs = sorted(bbox(e)[0][0] for e in s.entries)
    check(np.allclose(np.diff(xs), 10, atol=1e-4), f"copies step 10 apart {xs}")
    # size per copy
    s2 = fresh()
    turtle3d.run("pensize 2\nfd 10\n", s2, name_prefix="z")
    s2.replicate(s2.entries[0].name, 2, (0, 0, 0), 2.0, "")
    h = [bbox(e)[1][0] - bbox(e)[0][0] for e in s2.entries]
    check(h[1] > h[0] * 1.9, f"size per copy grows {h}")


def t_replicate_csg_links():
    s = fresh()
    turtle3d.run(CYL_A, s, name_prefix="p")
    turtle3d.run(CYL_B, s, name_prefix="q")
    a, b = [e.name for e in s.entries]
    s.csg(b, "cut", a)
    s.replicate(b, 1, (0, 40, 0))                     # copy the tool only: still cuts the original
    check(len(s.entries) == 3, "tool copied")
    s.group([a, b], "pair")
    s.csg(b, "none", "")
    s.csg(b, "cut", a)
    s.replicate("@pair", 1, (0, 80, 0))
    new = [e for e in s.entries if e.name not in (a, b)][-2:]
    check(any(e.csg and e.csg[1] in {x.name for x in new} for e in new),
          f"copied pair cuts its own copy {[ (e.name, e.csg) for e in new]}")


def t_export_watertight():
    s = fresh()
    turtle3d.run("color red\npensize 2\nfd 15\nright 90\nfd 15\n", s, name_prefix="w")
    for ext in (".stl", ".obj"):
        out = os.path.join(TMP, "x" + ext)
        msg = s.export(out)
        check(os.path.getsize(out) > 100, f"{ext} written ({msg})")
    verts, tris = mesh_io.load_base(os.path.join(TMP, "x.stl"))
    f = [(verts[a], verts[b], verts[c], (0, 0, 1)) for a, b, c in tris]
    try:
        m = boolmesh.to_manifold(f)
        check(m.volume() > 0, "STL re-imports as a manifold with volume")
    except boolmesh.BoolError as exc:
        check(False, f"STL not watertight: {exc}")
    rep = s.validate()
    check("OK watertight" in rep, rep)


def t_save_open():
    s = fresh()
    turtle3d.run(CYL_A, s, name_prefix="p")
    turtle3d.run(CYL_B, s, name_prefix="q")
    a, b = [e.name for e in s.entries]
    s.csg(b, "cut", a)
    s.hollow(a, 1.0, "top")
    s.group([a, b], "grp")
    s.move(a, (1, 2, 3))
    path = os.path.join(TMP, "scene.csv")
    s.save(path)
    s2 = Session(s.mesh_dir)
    msg = s2.open(path)
    check("could not build" not in msg, msg)
    ea, eb = s2._find(a), s2._find(b)
    check(eb.csg and eb.csg[0] == "cut" and eb.csg[1] == a, f"csg round-trip {eb.csg}")
    check(ea.hollow and ea.hollow[1] == "top", f"hollow round-trip {ea.hollow}")
    check(V.gsegs(ea) == ["grp"], "group round-trip")
    v1, _ = vol(s)
    v2, _ = vol(s2)
    check(abs(v1 - v2) < 1e-6 * max(v1, 1), f"same geometry after reload {v1:.3f} {v2:.3f}")


def t_verbs_text():
    s = fresh()
    turtle3d.run(CYL_A, s, name_prefix="p")
    turtle3d.run(CYL_B, s, name_prefix="q")
    a, b = [e.name for e in s.entries]
    rep = s.run(f"""
        csg {b} cut {a}
        hollow {a} 1 top
        group {a},{b} pair
        replicate @pair 2 step 0,50,0 group all
        validate
        export {os.path.join(TMP, 'v.stl')}
    """)
    check(rep.ok, str(rep))
    bad = s.run("csg nosuch cut x\nhollow nosuch 1\nreplicate nosuch 2\nhollow %s -1 bogus" % a)
    check(bad.errors == 4, f"4 clean errors ({bad.errors})")


if __name__ == "__main__":
    for fn in [v for k, v in sorted(globals().items()) if k.startswith("t_") and callable(v)]:
        case(fn)
    print(f"pass {PASS} fail {FAIL}")
    sys.exit(1 if FAIL else 0)
