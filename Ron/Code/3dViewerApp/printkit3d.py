"""printkit3d.py - print and preview helpers for a headless commands3d.Session (used by MCP).

fused_export   union everything into one watertight body and write it (STL / OBJ)
color_export   one STL per colour, shared coordinates, no overlaps (multi-colour printing)
render         a shaded colour PNG of the scene, so a design can be checked without the GUI
publish_meshes copy mesh sidecars where the viewer looks, so a saved scene CSV opens there
"""
import os
import shutil

import numpy as np

import boolmesh
import mesh_io
import turtle_view
import viewer3d as V
from commands3d import CmdError

VIEWER_MESHES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "meshes")

_RGB = {"black": (25, 25, 25), "white": (245, 245, 245), "red": (205, 25, 35), "orange": (255, 130, 0),
        "yellow": (255, 215, 0), "green": (0, 155, 70), "blue": (0, 75, 190), "gray": (128, 128, 128),
        "grey": (128, 128, 128), "cyan": (0, 200, 220), "magenta": (220, 0, 220), "purple": (128, 0, 160),
        "pink": (255, 150, 180), "brown": (140, 80, 40), "gold": (230, 180, 0), "teal": (0, 128, 128)}


def _rgb(name):
    s = str(name or "").strip().lower()
    if s.startswith("#") and len(s) == 7:
        try:
            return tuple(int(s[k:k + 2], 16) for k in (1, 3, 5))
        except ValueError:
            pass
    return _RGB.get(s, (180, 180, 180))


def _groups(session, scale=1.0, only=None):
    """[(name, colour, facets)] for what would be printed (booleans done)."""
    entries = session.entries
    if only:
        want = set(only)
        missing = want - {e.name for e in entries}
        if missing:
            raise CmdError(f"no such object(s): {', '.join(sorted(missing))}")
    for e in entries:
        if e.obj is None:
            session._rebuild(e)
    chosen = [e for e in entries if e.name in set(only)] if only else None
    groups, _skipped = V.scene_groups(entries, scale, only=chosen)
    if not groups:
        raise CmdError("nothing printable (only points/lines/planes, or empty)")
    colour = {e.name: (e.c1 or "teal").lower() for e in entries}
    return [(name, colour.get(name, "teal"), fac) for name, fac in groups]


def _solid(items):
    """Boolean union of [(name, facets)] into one Manifold."""
    solids = []
    for name, fac in items:
        try:
            solids.append(boolmesh.to_manifold(fac))
        except boolmesh.BoolError as exc:
            raise CmdError(f"'{name}' is not a closed solid: {exc}")
    return boolmesh._union(solids)


def _write(path, name, man):
    facets = boolmesh.to_facets(man)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    if os.path.splitext(path)[1].lower() == ".obj":
        mesh_io.write_obj(path, [(name, facets)])
    else:
        mesh_io.write_stl(path, [(name, facets)], binary=True, name=name)
    return len(facets)


def _describe(man, n):
    x0, y0, z0, x1, y1, z1 = man.bounding_box()
    return (f"{n} facets, {len(man.decompose())} piece(s), size {x1 - x0:.1f} x {y1 - y0:.1f} x {z1 - z0:.1f}, "
            f"volume {man.volume():.0f}")


def fused_export(session, path, scale=1.0, only=None):
    """Write the scene as ONE unioned watertight body."""
    man = _solid([(n, f) for n, _c, f in _groups(session, scale, only)])
    name = os.path.splitext(os.path.basename(path))[0]
    n = _write(path, name, man)
    return f"fused into one solid -> {path}: {_describe(man, n)}"


def color_export(session, prefix, scale=1.0, base=""):
    """Write <prefix>_<colour>.stl per colour.  The base colour (default: biggest volume) has the
    other colours cut out of it, so no two parts overlap."""
    by = {}
    for name, col, fac in _groups(session, scale):
        by.setdefault(col, []).append((name, fac))
    solids = {col: _solid(items) for col, items in by.items()}
    base = (base or "").strip().lower() or max(solids, key=lambda c: solids[c].volume())
    if base not in solids:
        raise CmdError(f"no objects of colour '{base}' (have: {', '.join(sorted(solids))})")
    taken = None
    parts = {}
    for col in sorted(c for c in solids if c != base):
        parts[col] = solids[col] if taken is None else solids[col] - taken
        taken = solids[col] if taken is None else taken + solids[col]
    parts[base] = solids[base] if taken is None else solids[base] - taken
    out = []
    for col, man in parts.items():
        path = f"{prefix}_{col.lstrip('#')}.stl"
        if man.is_empty():
            out.append(f"{col}: nothing left, not written")
            continue
        n = _write(path, col, man)
        out.append(f"{col}{' (base)' if col == base else ''} -> {path}: {_describe(man, n)}")
    return "\n".join(out)


def render(session, path, az=-60.0, el=30.0, size=800):
    """A shaded PNG looking from azimuth `az` (about Z) and elevation `el` (degrees)."""
    size = int(max(100, min(2000, size)))
    tris, cols = [], []
    for _name, col, fac in _groups(session):
        P = boolmesh._array(fac)
        tris.append(P)
        cols.append(np.tile(np.array(_rgb(col), float), (len(P), 1)))
    P, base = np.concatenate(tris), np.concatenate(cols)
    cam = turtle_view.OrbitCamera()
    cam.az, cam.el = float(az), max(-90.0, min(90.0, float(el)))
    pts = P.reshape(-1, 3)
    r, u, d = cam.basis()
    cam.center = (pts.min(axis=0) + pts.max(axis=0)) / 2.0
    Q = pts - cam.center
    cam.scale = 0.46 * size / max(np.abs(Q @ r).max(), np.abs(Q @ u).max(), 1e-9)
    N = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
    N = N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)
    front = N @ d > 0
    P, base, N = P[front], base[front], N[front]
    light = d + 0.6 * u - 0.4 * r
    shade = 0.3 + 0.7 * np.abs(N @ (light / np.linalg.norm(light)))
    rgb = np.clip(base * shade[:, None], 0, 255).astype(int)
    xy, depth = cam.project(P, size, size)
    img = turtle_view.raster(xy, depth, rgb, size, size)
    img[img[..., 3] == 0] = (96, 104, 116, 255)                   # mid grey: black parts stay visible
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(turtle_view.to_png(img))
    return f"rendered az={cam.az:g} el={cam.el:g} -> {path}"


def publish_meshes(session, dest=VIEWER_MESHES):
    """Copy the scene's mesh sidecars into the viewer's meshes folder.  Returns how many."""
    n = 0
    for e in session.entries:
        src = os.path.join(session.mesh_dir, os.path.basename(e.mesh_src or ""))
        out = os.path.join(dest, os.path.basename(e.mesh_src or ""))
        if e.mesh_src and os.path.isfile(src) and not os.path.exists(out):
            os.makedirs(dest, exist_ok=True)
            shutil.copyfile(src, out)
            n += 1
    return n
