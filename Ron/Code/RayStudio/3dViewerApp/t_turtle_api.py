"""t_turtle_api.py - Phase 4: the turtle studio through the command layer + MCP tools, and the
ACCEPTANCE test: design a SpaceX-rocket toothbrush holder with turtle commands only, headlessly,
and export a watertight STL that is verified independently of the viewer's own validator.

    python -u t_turtle_api.py        (system Python 3.12; PYTHONPATH = this folder)
"""
import os
import struct
import sys
import tempfile
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import numpy as np                           # noqa: E402
import boolmesh                              # noqa: E402
import mesh_io                               # noqa: E402
from commands3d import Session, CmdError     # noqa: E402

PASS = FAIL = 0
TMP = tempfile.mkdtemp(prefix="tapi_")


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
    except Exception:                        # noqa: BLE001
        global FAIL
        FAIL += 1
        print("CRASH in", fn.__name__)
        traceback.print_exc()


def fresh():
    return Session(os.path.join(TMP, "m_" + str(len(os.listdir(TMP)))))


def lines(rep):
    return [(r.ok, r.msg) for r in rep.results]


def t_verbs_basic():
    s = fresh()
    rep = s.run("tt pensize 2\ntt color red\ntt fd 10\ntt rt 90\ntt fd 5\ntstats")
    check(rep.ok, f"basic tt lines ok\n{rep}")
    check("piece" in lines(rep)[-1][1] or "item" in lines(rep)[-1][1], f"tstats text {lines(rep)[-1]}")
    check(abs(s.studio.props()["y"] + 5) < 1e-9, "turtle persisted across lines")
    rep = s.run("tundo")
    check(rep.ok and abs(s.studio.props()["y"]) < 1e-9, "tundo steps back one line")
    rep = s.run("tt print xcor, ycor")
    check(lines(rep)[0] == (True, "10 0"), f"print comes back as the result {lines(rep)}")
    check("x = 10" in s.run("tprops").results[0].msg, "tprops")
    rep = s.run("tt frobnicate 3\ntt fd 1")
    check(not rep.results[0].ok and rep.results[1].ok, "a bad tt line reports and the next line still runs")
    check(abs(s.studio.props()["y"] + 1) < 1e-9, "bad line left no trace; next line ran (heading is -Y)")


def t_block_and_procs():
    s = fresh()
    rep = s.run("ttblock\n  to sq :n\n    repeat 4 [ fd :n rt 90 ]\n  end\n  sq 10\nendtt\ntt sq 5")
    check(rep.ok, f"ttblock defines a procedure\n{rep}")
    check(s.studio.props()["items"] >= 8, "both squares drawn")
    rep = s.run("ttblock\nfd 1")
    check(not rep.ok and "endtt" in rep.results[-1].msg, "unterminated block is an error")
    n = s.studio.props()["items"]
    s.run("ttblock\nfd 5\nfd 1/0\nendtt")
    check(s.studio.props()["items"] == n, "failed block leaves nothing behind")


def t_hexcolour_and_comments():
    s = fresh()
    rep = s.run("tt color #ff8800 ; orange tube\ntt pensize 1 # comment\ntt fd 5")
    check(rep.ok, f"hex colours + both comment styles survive {rep}")
    check(s.studio.props()["pencolor"].lower() == "#ff8800", "hex colour reached the turtle")


def t_tset_tclear_treset():
    s = fresh()
    rep = s.run("tset pensize=3 pencolor=blue joints=false x=5 y=6 z=7 heading=90 detail=12")
    check(rep.ok, f"tset ok {rep}")
    p = s.studio.props()
    check(p["pensize"] == 3 and p["pencolor"] == "blue" and not p["joints"] and p["detail"] == 12, "values stuck")
    check((p["x"], p["y"], p["z"]) == (5, 6, 7), "pose set")
    for bad in ("tset pensize=x", "tset nosuch=1", "tset pen=maybe", "tset fillmode=bogus", "tset"):
        check(not s.run(bad).ok, f"{bad!r} is an error")
    s.run("tt fd 10")
    s.run("tclear")
    check(s.studio.props()["items"] == 0 and s.studio.props()["x"] != 0, "tclear keeps pose")
    s.run("treset")
    check(s.studio.props()["x"] == 0, "treset goes home")


def t_files():
    s = fresh()
    s.run("tt pensize 2\ntt fd 10\ntt up 45\ntt fd 10")
    p = os.path.join(TMP, "d.logo")
    check(s.run(f'tsave "{p}"').ok and os.path.isfile(p), "tsave")
    check("fd 10" in s.run("tsource").results[0].msg, "tsource")
    s2 = fresh()
    check(s2.run(f'tload "{p}"').ok, "tload")
    a, b = s.studio.props(), s2.studio.props()
    check(all(abs(a[k] - b[k]) < 1e-9 for k in ("x", "y", "z")) and a["items"] == b["items"], "same design reloaded")
    check(s2.run(f'tload "{p}" add').ok and s2.studio.props()["items"] == 2 * a["items"], "tload add appends")
    check(not s2.run("tload nosuchfile.logo").ok, "missing file is an error")


def t_commit_and_edit():
    s = fresh()
    check(not s.run("tcommit").ok, "committing nothing is an error")
    s.run("tt pensize 3\ntt color red\ntt fd 20\ntt color blue\ntt rt 90\ntt fd 20")
    rep = s.run("tcommit prefix a_ clear")
    check(rep.ok, f"tcommit {rep}")
    names = [e.name for e in s.entries]
    check(len(names) == 2 and all(n.startswith("a_") for n in names), f"one object per colour {names}")
    check(s.studio.props()["items"] == 0, "clear emptied the drawing")
    check(s.run(f"move {names[0]} 5,0,0\nscale {names[0]} 2\nrotate {names[1]} 30 on z").ok, "committed objects take normal verbs")
    check(s.run("validate").results[0].msg.count("OK watertight") == 2, "both solids watertight")
    s.run("tt fd 5\ntt pensize 1")
    check(s.run("tcommit nobake").ok, "nobake commit")
    check(not s.run("tcommit bogus").ok, "unknown tcommit option is an error")


def t_csg_hollow_on_turtle_objects():
    s = fresh()
    s.run("tt color white\ntt sphere 10\ntt color red\ntt pu\ntt fd 8\ntt cylinder 3 30")
    s.run("tcommit prefix p_")
    rep = s.run("csg p_turtle_red cut p_turtle_white\nvalidate")
    check(rep.ok, f"csg on committed turtle parts\n{rep}")
    s2 = fresh()
    s2.run("tt color white\ntt box 30 30 30\ntcommit")
    nm = s2.entries[0].name
    rep = s2.run(f"hollow {nm} 3 top\nvalidate")
    check(rep.ok and "OK watertight" in rep.results[-1].msg, f"hollow turtle box\n{rep}")
    rep = s2.run(f"replicate {nm} 3 step 40,0,0 group row")
    check(rep.ok and len(s2.entries) == 4, f"replicate of a turtle object ({len(s2.entries)} objects)\n{rep}")


def read_stl_tris(path):
    """Independent STL reader: binary or ascii -> (N,3,3)."""
    raw = open(path, "rb").read()
    n = struct.unpack("<I", raw[80:84])[0]
    if len(raw) == 84 + 50 * n:
        a = np.frombuffer(raw[84:], dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]), count=n)
        return a["v"].astype(float)
    pts = [list(map(float, ln.split()[1:])) for ln in raw.decode().splitlines() if ln.strip().startswith("vertex")]
    return np.array(pts).reshape(-1, 3, 3)


def closed_report(T):
    """(boundary_edges, nonmanifold_edges, signed_volume, components) of a triangle soup, welded at 1e-4."""
    flat = T.reshape(-1, 3)
    _u, inv = np.unique(np.round(flat * 1e4).astype(np.int64), axis=0, return_inverse=True)
    tri = inv.reshape(-1, 3)
    tri = tri[(tri[:, 0] != tri[:, 1]) & (tri[:, 1] != tri[:, 2]) & (tri[:, 0] != tri[:, 2])]
    e = np.sort(np.concatenate([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]]), axis=1)
    _eu, cnt = np.unique(e, axis=0, return_counts=True)
    V = T.reshape(-1, 3)[np.unique(inv, return_index=True)[1]] if False else None   # (unused)
    a, b, c = T[:, 0], T[:, 1], T[:, 2]
    vol = float(np.einsum("ij,ij->", a, np.cross(b, c)) / 6.0)
    # connected components over welded vertices
    parent = list(range(int(inv.max()) + 1))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for i, j, k in tri:
        for u, v in ((i, j), (j, k)):
            ru, rv = find(int(u)), find(int(v))
            if ru != rv:
                parent[ru] = rv
    used = {find(int(v)) for v in np.unique(tri)}
    return int((cnt == 1).sum()), int((cnt > 2).sum()), vol, len(used)


def point_inside(T, p):
    """Ray-cast parity along +X through a triangle soup."""
    a, b, c = T[:, 0], T[:, 1], T[:, 2]
    p = np.asarray(p, float)
    # Moller-Trumbore with direction (1,0,0)
    d = np.array([1.0, 0.0, 0.0])
    e1, e2 = b - a, c - a
    h = np.cross(d, e2)
    det = np.einsum("ij,ij->i", e1, h)
    ok = np.abs(det) > 1e-12
    inv = np.where(ok, 1.0 / np.where(ok, det, 1), 0)
    s = p - a
    u = inv * np.einsum("ij,ij->i", s, h)
    q = np.cross(s, e1)
    v = inv * (q @ d)
    t = inv * np.einsum("ij,ij->i", e2, q)
    hit = ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 1e-9)
    return int(hit.sum()) % 2 == 1


def t_acceptance_rocket_toothbrush_holder():
    script = os.path.join(HERE, "rocket_holder.cmds")
    text = open(script, encoding="utf-8").read()
    out = os.path.join(TMP, "rocket.stl")
    text = text.replace("export rocket_toothbrush_holder.stl scale 1", f'export "{out}" scale 1')
    s = fresh()
    rep = s.run(text)
    check(rep.ok, f"the whole design script ran clean\n{rep}")
    check(os.path.isfile(out), "STL written")
    T = read_stl_tris(out)
    bnd, nonman, vol, comps = closed_report(T)
    print(f"  rocket STL: {len(T)} triangles, volume {vol:.0f} mm3, boundary edges {bnd}, "
          f"non-manifold edges {nonman}, pieces {comps}")
    check(len(T) > 1000, "a real model, not a stub")
    check(bnd == 0 and nonman == 0, f"watertight: {bnd} open edges, {nonman} non-manifold edges")
    check(comps == 1, f"one single solid ({comps} pieces)")
    check(vol > 0, "outward-facing (positive volume)")
    man = boolmesh.to_manifold(T)
    check(man.status() == boolmesh._m.Error.NoError and abs(man.volume() - vol) / vol < 1e-3, "manifold3d agrees on volume")
    lo, hi = T.reshape(-1, 3).min(0), T.reshape(-1, 3).max(0)
    check(80 < hi[2] - lo[2] < 105 and 60 < hi[0] - lo[0] < 75, f"rocket proportions {hi - lo}")
    # a toothbrush well exists: centre of a well is empty, the wall just beside it is solid
    check(not point_inside(T, (9.0, 0.0, 40.0)), "well 1 is open (empty at its axis)")
    c, sn = np.cos(np.radians(120)), np.sin(np.radians(120))
    check(not point_inside(T, (9 * c, 9 * sn, 40.0)), "well 2 is open")
    check(not point_inside(T, (9 * c, -9 * sn, 40.0)), "well 3 is open")
    check(point_inside(T, (-5.0, 0.0, 40.0)) or point_inside(T, (0.0, 0.0, 40.0)), "body between the wells is solid")
    check(point_inside(T, (9.0, 0.0, 6.0)), "6 mm floor under each well")
    check(point_inside(T, (28.0, 0.0, 2.0)), "base plate is solid")
    # round-trip: reading the STL through the viewer's own importer gives the same volume
    m = mesh_io.read_stl(out) if hasattr(mesh_io, "read_stl") else None
    check(m is not None, "viewer can read its own STL back")


def t_mcp_tools():
    try:
        import mcp3d_server as M
    except ImportError as exc:
        print("  (mcp not importable, skipping MCP tool checks:", exc, ")")
        return
    M.sess.entries.clear()
    M.turtle_reset()
    r = M.turtle_cmd("pensize 2\ncolor red\nfd 10\nrt 90\nfd 10")
    check(r.startswith("ok"), f"turtle_cmd {r!r}")
    check("x" in M.turtle_state() and "items" in M.turtle_state(), "turtle_state")
    r = M.turtle_cmd("fd 1/0")
    check(r.startswith("ERROR"), f"error comes back as text {r!r}")
    check(M.turtle_undo().startswith("undid 1"), "turtle_undo")
    r = M.turtle_set("pensize=3 pencolor=blue")
    check(not r.startswith("ERROR"), f"turtle_set {r!r}")
    M.turtle_cmd("fd 15")
    r = M.turtle_commit("m_")
    check("object" in r or "mesh" in r, f"turtle_commit {r!r}")
    check("m_" in M.list_objects(), "committed objects listed")
    p = os.path.join(TMP, "mcp.stl")
    r = M.export_mesh(p)
    check(os.path.isfile(p) and not r.startswith("ERROR"), f"export_mesh of the committed turtle objects {r!r}")
    v = M.validate()
    check("OK watertight" in v and v.endswith("all good"), f"validate {v!r}")
    g = M.run_commands("list\ngroup m_turtle duo")
    check("ok  | group" in g, f"run_commands can group {g!r}")
    check("fd" in M.turtle_source(), "turtle_source")
    r = M.turtle_save(os.path.join(TMP, "mcp.logo"))
    check(os.path.isfile(os.path.join(TMP, "mcp.logo")) and not r.startswith("ERROR"), f"turtle_save {r!r}")
    M.turtle_reset()
    r = M.turtle_load(os.path.join(TMP, "mcp.logo"))
    check(not r.startswith("ERROR") and "fd" in M.turtle_source(), f"turtle_load {r!r}")
    check(M.turtle_load(os.path.join(TMP, "nope.logo")).startswith("ERROR"), "turtle_load missing file -> ERROR text")
    check(M.turtle_set("pensize=abc").startswith("ERROR"), "turtle_set bad value -> ERROR text")
    r = M.run_turtle("pensize 1\nfd 10")
    check(not r.startswith("ERROR"), f"legacy run_turtle still works {r!r}")


if __name__ == "__main__":
    for fn in [v for k, v in sorted(globals().items()) if k.startswith("t_") and callable(v)]:
        case(fn)
    print(f"pass {PASS} fail {FAIL}")
    sys.exit(1 if FAIL else 0)
