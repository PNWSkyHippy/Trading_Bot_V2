"""turtle_geom.py - pure-numpy geometry for the 3D turtle studio (no Tk, no viewer imports).

Everything here returns SHELLS: (T,3,3) triangle arrays in the turtle's local frame
(forward = +x, left = +y, up = +z) that are closed, outward-wound solids - except `flat`,
which is an open two-sided sheet.  turtle_core wraps shells into chunks; `bake_shells`
unions the closed ones with manifold3d so overlapping tubes / joints / stamps become one
watertight solid (what STL printing and the viewer's CSG need).
"""
import math

import numpy as np

try:
    import manifold3d as _m
except ImportError:                      # pragma: no cover - optional dependency
    _m = None


class GeomError(Exception):
    """Raised for degenerate input (a straight-line fill, an unknown shape ...)."""
    pass


# ---------------------------------------------------------------- primitives
def unit(v):
    """v scaled to length 1 (v itself when it has no length)."""
    n = np.linalg.norm(v)
    return v / n if n > 0 else v


def box_pts(f0, f1, w, h):
    """12 triangles of a box spanning f0..f1, lateral +-w/2, vertical +-h/2, in (f,l,u)."""
    x0, x1, y, z = f0, f1, w / 2, h / 2
    P = np.array([[x0, -y, -z], [x1, -y, -z], [x1, y, -z], [x0, y, -z],
                  [x0, -y, z], [x1, -y, z], [x1, y, z], [x0, y, z]], float)
    quads = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (2, 3, 7, 6), (1, 2, 6, 5), (3, 0, 4, 7)]
    return np.array([P[[a, b, c]] for q in quads for a, b, c in ((q[0], q[1], q[2]), (q[0], q[2], q[3]))])


_SPHERE_CACHE = {}


def _unit_sphere(n):
    """Cached unit sphere (closed, outward) with ~n segments round."""
    sph = _SPHERE_CACHE.get(n)
    if sph is None:
        rings = max(4, n // 2)
        a = np.pi * np.arange(rings + 1) / rings
        b = 2 * np.pi * np.arange(n + 1) / n
        A, B = np.meshgrid(a, b, indexing="ij")
        P = np.stack([np.sin(A) * np.cos(B), np.sin(A) * np.sin(B), np.cos(A)], axis=-1)   # (rings+1, n+1, 3)
        tris = []
        for i in range(rings):
            p00, p01, p10, p11 = P[i, :-1], P[i, 1:], P[i + 1, :-1], P[i + 1, 1:]
            if i > 0:
                tris.append(np.stack([p00, p01, p10], axis=1))
            if i < rings - 1:
                tris.append(np.stack([p01, p11, p10], axis=1))
        sph = fix_winding(np.concatenate(tris), np.zeros(3))
        if len(_SPHERE_CACHE) > 64:
            _SPHERE_CACHE.clear()
        _SPHERE_CACHE[n] = sph
    return sph


def sphere_pts(r, n):
    """Closed sphere of radius r about the origin with ~n segments round."""
    return _unit_sphere(max(6, int(n))) * float(r)


def cyl_pts(r0, r1, h, n):
    """Cylinder / cone along +f from 0..h (axis f); cross-section in (l,u). r1=0 -> cone."""
    n = max(3, int(n))
    tris = []
    ang = [2 * math.pi * k / n for k in range(n + 1)]
    ring = lambda r, f: [(f, r * math.cos(a), r * math.sin(a)) for a in ang]  # noqa: E731
    A, B = ring(r0, 0.0), ring(r1, h)
    for k in range(n):
        if r1 > 1e-12:
            tris.append((A[k], B[k], B[k + 1]))
        tris.append((A[k], B[k + 1], A[k + 1]) if r1 > 1e-12 else (A[k], B[0], A[k + 1]))
        tris.append(((0.0, 0.0, 0.0), A[k + 1], A[k]))
        if r1 > 1e-12:
            tris.append(((h, 0.0, 0.0), B[k], B[k + 1]))
    return np.array(tris, float)


def fix_winding(tris, centre):
    """Make a closed, roughly convex mesh face outward (used for the primitives)."""
    if not len(tris):
        return tris
    nrm = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    mid = tris.mean(1) - centre
    flip = np.einsum("ij,ij->i", nrm, mid) < 0
    out = tris.copy()
    out[flip] = out[flip][:, [0, 2, 1]]
    return out


def cylinder_shell(r, h, n):
    """Closed cylinder along +f from 0..h."""
    return fix_winding(cyl_pts(r, r, h, n), np.array([h / 2, 0.0, 0.0]))


def cone_shell(r, h, n):
    """Closed cone along +f from 0..h."""
    return fix_winding(cyl_pts(r, 0.0, h, n), np.array([h / 2, 0.0, 0.0]))


def frame_along(axis):
    """3x3 matrix whose first column is `axis` (unit) - columns are (f, l, u), right-handed."""
    z = unit(np.asarray(axis, float))
    helper = np.array([1.0, 0, 0]) if abs(z[0]) < 0.9 else np.array([0, 1.0, 0])
    x = unit(np.cross(helper, z))
    y = np.cross(z, x)
    return np.stack([z, x, y], axis=1)


def xform(tris, lin, t=None):
    """Apply a 3x3 linear map (+ translation); a mirroring map flips the winding back."""
    P = tris @ np.asarray(lin, float).T
    if t is not None:
        P = P + t
    if np.linalg.det(lin) < 0:
        P = P[:, [0, 2, 1]]
    return P


def tube_shells(a, b, r, n, joints=True, skip_a=False):
    """Shells for a pen stroke a -> b of radius r: a cylinder plus (optional) joint spheres."""
    axis = np.asarray(b, float) - np.asarray(a, float)
    h = float(np.linalg.norm(axis))
    M = frame_along(axis)
    out = [cylinder_shell(r, h, n) @ M.T + a]
    if joints:
        sph = sphere_pts(r, n)
        if not skip_a:
            out.append(sph + a)
        out.append(sph + b)
    return out


# ---------------------------------------------------------------- polygons -> solids
def newell(pts):
    """Area-weighted normal of a (possibly slightly bent) polygon."""
    N = np.zeros(3)
    for i in range(len(pts)):
        N += np.cross(pts[i], pts[(i + 1) % len(pts)])
    return N


def triangulate(poly):
    """Ear-clip a simple 2D polygon (n,2) -> (m,3) vertex indices, counter-clockwise."""
    P = np.asarray(poly, float)
    n = len(P)
    if n < 3:
        return np.zeros((0, 3), int)
    area = 0.0
    for i in range(n):
        j = (i + 1) % n
        area += P[i, 0] * P[j, 1] - P[j, 0] * P[i, 1]
    idx = list(range(n)) if area > 0 else list(range(n))[::-1]
    out = []
    eps = 1e-12 * max(1.0, float(np.abs(P).max()) ** 2)

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    guard = 0
    while len(idx) > 3 and guard < 4 * n * n:
        guard += 1
        m = len(idx)
        for k in range(m):
            i0, i1, i2 = idx[k - 1], idx[k], idx[(k + 1) % m]
            a, b, c = P[i0], P[i1], P[i2]
            if cross(a, b, c) <= eps:
                continue                           # reflex or collinear: not an ear
            ear = True
            for q in idx:
                if q in (i0, i1, i2):
                    continue
                p = P[q]
                if cross(a, b, p) >= -eps and cross(b, c, p) >= -eps and cross(c, a, p) >= -eps:
                    if np.allclose(p, a) or np.allclose(p, b) or np.allclose(p, c):
                        continue                   # touching duplicate vertex - ignore
                    ear = False
                    break
            if ear:
                out.append((i0, i1, i2))
                del idx[k]
                break
        else:                                      # no ear (degenerate): drop the flattest vertex
            m = len(idx)
            k = min(range(m), key=lambda q: abs(cross(P[idx[q - 1]], P[idx[q]], P[idx[(q + 1) % m]])))
            del idx[k]
    if len(idx) == 3 and cross(P[idx[0]], P[idx[1]], P[idx[2]]) > eps:
        out.append(tuple(idx))
    return np.array(out, int).reshape(-1, 3)


def clean_polygon(pts):
    """Drop consecutive duplicates and a repeated closing point."""
    pts = [np.asarray(p, float) for p in pts]
    out = []
    for p in pts:
        if not out or np.linalg.norm(p - out[-1]) > 1e-9:
            out.append(p)
    while len(out) > 1 and np.linalg.norm(out[0] - out[-1]) <= 1e-9:
        out.pop()
    return np.array(out, float).reshape(-1, 3)


def _plane_basis(n):
    helper = np.array([1.0, 0, 0]) if abs(n[0]) < 0.9 else np.array([0, 1.0, 0])
    e1 = unit(np.cross(helper, n))
    e2 = np.cross(n, e1)
    return e1, e2


def polygon_tris(pts, n):
    """Triangles (T,3,3) of the polygon `pts` facing along n (concave polygons are fine)."""
    e1, e2 = _plane_basis(n)
    flat2 = np.stack([pts @ e1, pts @ e2], axis=1)
    ix = triangulate(flat2)
    if not len(ix):
        raise GeomError("fill: the outline is degenerate (no area)")
    return pts[ix]


def slab(pts, up_hint, thick):
    """Planar outline extruded `thick` along the face normal -> a closed solid.

    The normal is the polygon's own (Newell) normal flipped to agree with `up_hint`.
    Works for concave outlines.  Returns the (T,3,3) shell."""
    pts = clean_polygon(pts)
    if len(pts) < 3:
        raise GeomError("fill needs at least 3 points")
    N = newell(pts)
    if np.linalg.norm(N) < 1e-12:
        raise GeomError("fill: the points are in a straight line")
    n = unit(N)
    if np.dot(n, up_hint) < 0:
        n = -n
        pts = pts[::-1]
    top = polygon_tris(pts, n)                  # faces +n (CCW about n)
    off = n * thick
    parts = [top + off, top[:, [0, 2, 1]]]
    m = len(pts)
    for i in range(m):
        j = (i + 1) % m
        parts.append(np.array([[pts[i], pts[j], pts[j] + off], [pts[i], pts[j] + off, pts[i] + off]]))
    return np.concatenate(parts)


def flat(pts, up_hint):
    """Zero-thickness two-sided polygon (an open sheet, never watertight)."""
    pts = clean_polygon(pts)
    if len(pts) < 3:
        raise GeomError("fill needs at least 3 points")
    N = newell(pts)
    if np.linalg.norm(N) < 1e-12:
        raise GeomError("fill: the points are in a straight line")
    n = unit(N)
    if np.dot(n, up_hint) < 0:
        n = -n
        pts = pts[::-1]
    top = polygon_tris(pts, n)
    return np.concatenate([top, top[:, [0, 2, 1]]])


def manifold_tris(man):
    """(T,3,3) triangle array out of a Manifold."""
    mesh = man.to_mesh()
    V = np.asarray(mesh.vert_properties, float)[:, :3]
    T = np.asarray(mesh.tri_verts, np.intp)
    return V[T]


def hull(points):
    """Convex-hull solid of 3D points (needs manifold3d)."""
    if _m is None:
        raise GeomError("hull needs manifold3d (pip install manifold3d)")
    P = np.asarray(points, float).reshape(-1, 3)
    if len(P) < 4:
        raise GeomError("hull needs at least 4 points")
    man = _m.Manifold.hull_points(P)
    if man.is_empty() or man.volume() <= 1e-12:
        raise GeomError("hull: the points are flat (all in one plane) - use fillmode slab")
    return manifold_tris(man)


# ---------------------------------------------------------------- shapes (size 1, forward = +x)
def _shape_arrow(n):
    return [cylinder_shell(0.1, 0.55, n), cone_shell(0.3, 0.45, n) + np.array([0.55, 0, 0])]


def _shape_turtle(n):
    body = sphere_pts(0.5, n) * np.array([0.5, 0.42, 0.2])
    head = sphere_pts(0.14, n) + np.array([0.5, 0, 0.04])
    legs = [sphere_pts(0.11, n) + np.array([x, y, -0.06]) for x in (0.25, -0.25) for y in (0.38, -0.38)]
    tail = xform(cone_shell(0.07, 0.2, n), np.diag([-1.0, 1, 1]), np.array([-0.45, 0, 0]))
    return [body, head] + legs + [tail]


def _shape_triangle(n):
    pts = np.array([[0.6, 0, 0], [-0.4, 0.5, 0], [-0.4, -0.5, 0]], float)
    return [slab(pts, np.array([0, 0, 1.0]), 0.3) - np.array([0, 0, 0.15])]


SHAPE_BUILDERS = {
    "classic": _shape_arrow,
    "arrow": _shape_arrow,
    "turtle": _shape_turtle,
    "circle": lambda n: [sphere_pts(0.5, n)],
    "sphere": lambda n: [sphere_pts(0.5, n)],
    "square": lambda n: [box_pts(-0.5, 0.5, 1.0, 1.0)],
    "cube": lambda n: [box_pts(-0.5, 0.5, 1.0, 1.0)],
    "triangle": _shape_triangle,
    "cone": lambda n: [cone_shell(0.5, 1.0, n)],
    "cylinder": lambda n: [cylinder_shell(0.5, 1.0, n)],
    "pyramid": lambda n: [cone_shell(0.5, 1.0, 4)],
    "blank": lambda n: [],
}
SHAPE_UNIT = 6.0                     # shapesize 1 draws a shape this many units long


def shape_shells(name, detail, user=None):
    """Closed shells of the named shape at size 1 (before SHAPE_UNIT / shapesize)."""
    if user and name in user:
        return [np.array(s, float) for s in user[name]]
    if name not in SHAPE_BUILDERS:
        raise GeomError(f"unknown shape '{name}' (have: {', '.join(sorted(set(SHAPE_BUILDERS) | set(user or [])))})")
    return SHAPE_BUILDERS[name](max(6, int(detail)))


# ---------------------------------------------------------------- stroke font for write()
_DOT = [[(1.5, 0), (2.5, 0), (2.5, 1), (1.5, 1), (1.5, 0)]]
_O = [(1, 0), (3, 0), (4, 1), (4, 5), (3, 6), (1, 6), (0, 5), (0, 1), (1, 0)]
_P = [(0, 0), (0, 6), (3, 6), (4, 5), (4, 4), (3, 3), (0, 3)]
FONT = {
    "A": [[(0, 0), (2, 6), (4, 0)], [(0.8, 2.4), (3.2, 2.4)]],
    "B": [[(0, 0), (0, 6), (3, 6), (4, 5), (4, 4), (3, 3), (0, 3)], [(3, 3), (4, 2), (4, 1), (3, 0), (0, 0)]],
    "C": [[(4, 5), (3, 6), (1, 6), (0, 5), (0, 1), (1, 0), (3, 0), (4, 1)]],
    "D": [[(0, 0), (0, 6), (2.5, 6), (4, 4.5), (4, 1.5), (2.5, 0), (0, 0)]],
    "E": [[(4, 6), (0, 6), (0, 0), (4, 0)], [(0, 3), (3, 3)]],
    "F": [[(4, 6), (0, 6), (0, 0)], [(0, 3), (3, 3)]],
    "G": [[(4, 5), (3, 6), (1, 6), (0, 5), (0, 1), (1, 0), (3, 0), (4, 1), (4, 3), (2, 3)]],
    "H": [[(0, 0), (0, 6)], [(4, 0), (4, 6)], [(0, 3), (4, 3)]],
    "I": [[(1, 6), (3, 6)], [(2, 6), (2, 0)], [(1, 0), (3, 0)]],
    "J": [[(4, 6), (4, 1), (3, 0), (1, 0), (0, 1)]],
    "K": [[(0, 0), (0, 6)], [(4, 6), (0, 2.6)], [(1, 3.4), (4, 0)]],
    "L": [[(0, 6), (0, 0), (4, 0)]],
    "M": [[(0, 0), (0, 6), (2, 3), (4, 6), (4, 0)]],
    "N": [[(0, 0), (0, 6), (4, 0), (4, 6)]],
    "O": [_O],
    "P": [_P],
    "Q": [_O, [(2.5, 1.5), (4, 0)]],
    "R": [_P, [(2, 3), (4, 0)]],
    "S": [[(4, 5), (3, 6), (1, 6), (0, 5), (0, 4), (1, 3), (3, 3), (4, 2), (4, 1), (3, 0), (1, 0), (0, 1)]],
    "T": [[(0, 6), (4, 6)], [(2, 6), (2, 0)]],
    "U": [[(0, 6), (0, 1), (1, 0), (3, 0), (4, 1), (4, 6)]],
    "V": [[(0, 6), (2, 0), (4, 6)]],
    "W": [[(0, 6), (1, 0), (2, 3), (3, 0), (4, 6)]],
    "X": [[(0, 0), (4, 6)], [(0, 6), (4, 0)]],
    "Y": [[(0, 6), (2, 3), (4, 6)], [(2, 3), (2, 0)]],
    "Z": [[(0, 6), (4, 6), (0, 0), (4, 0)]],
    "0": [_O, [(1, 1), (3, 5)]],
    "1": [[(1, 5), (2, 6), (2, 0)], [(1, 0), (3, 0)]],
    "2": [[(0, 5), (1, 6), (3, 6), (4, 5), (4, 4), (0, 0), (4, 0)]],
    "3": [[(0, 5), (1, 6), (3, 6), (4, 5), (4, 4), (3, 3), (1.5, 3)],
          [(3, 3), (4, 2), (4, 1), (3, 0), (1, 0), (0, 1)]],
    "4": [[(3, 0), (3, 6), (0, 2), (4, 2)]],
    "5": [[(4, 6), (0, 6), (0, 3.2), (3, 3.5), (4, 2.5), (4, 1), (3, 0), (1, 0), (0, 1)]],
    "6": [[(3.5, 6), (1, 6), (0, 5), (0, 1), (1, 0), (3, 0), (4, 1), (4, 2.5), (3, 3.5), (0, 3)]],
    "7": [[(0, 6), (4, 6), (1.5, 0)]],
    "8": [[(1, 3), (0, 4), (0, 5), (1, 6), (3, 6), (4, 5), (4, 4), (3, 3), (1, 3), (0, 2), (0, 1),
           (1, 0), (3, 0), (4, 1), (4, 2), (3, 3)]],
    "9": [[(0.5, 0), (3, 0), (4, 1), (4, 5), (3, 6), (1, 6), (0, 5), (0, 3.5), (1, 2.5), (4, 3)]],
    ".": _DOT,
    ",": [[(2, 1), (2, 0), (1, -1)]],
    "-": [[(0.5, 3), (3.5, 3)]],
    "+": [[(0.5, 3), (3.5, 3)], [(2, 1.5), (2, 4.5)]],
    "=": [[(0.5, 2), (3.5, 2)], [(0.5, 4), (3.5, 4)]],
    "_": [[(0, 0), (4, 0)]],
    ":": [[(1.5, 0), (2.5, 0), (2.5, 1), (1.5, 1), (1.5, 0)], [(1.5, 4), (2.5, 4), (2.5, 5), (1.5, 5), (1.5, 4)]],
    "/": [[(0, 0), (4, 6)]],
    "!": [[(2, 6), (2, 2)]] + _DOT,
    "?": [[(0, 5), (1, 6), (3, 6), (4, 5), (4, 4), (2, 3), (2, 2)]] + _DOT,
    "(": [[(3, 6), (1.5, 4.5), (1.5, 1.5), (3, 0)]],
    ")": [[(1, 6), (2.5, 4.5), (2.5, 1.5), (1, 0)]],
    "'": [[(2, 6), (2, 4.5)]],
    "*": [[(0.5, 1.5), (3.5, 4.5)], [(0.5, 4.5), (3.5, 1.5)], [(2, 1), (2, 5)]],
    "%": [[(0, 0), (4, 6)], [(0.2, 4.5), (1.2, 4.5), (1.2, 5.5), (0.2, 5.5), (0.2, 4.5)],
          [(2.8, 0.5), (3.8, 0.5), (3.8, 1.5), (2.8, 1.5), (2.8, 0.5)]],
    "<": [[(3.5, 5), (0.5, 3), (3.5, 1)]],
    ">": [[(0.5, 5), (3.5, 3), (0.5, 1)]],
}
_BOX_GLYPH = [[(0, 0), (4, 0), (4, 6), (0, 6), (0, 0)]]
GLYPH_ADV = 6.0                       # advance per character in glyph units (glyph is 4 wide, 6 high)


def text_width(text, height):
    """Width of `text` written `height` tall."""
    return len(text) * GLYPH_ADV * (height / 6.0)


def text_shells(text, height, stroke, depth):
    """Closed beam shells spelling `text` in the local (f, u) plane, thickness along l.

    Origin = start of the baseline; text runs along +f, glyphs stand along +u,
    extruded +-depth/2 along l.  Returns (shells, advance)."""
    s = height / 6.0
    shells, x0 = [], 0.0
    for ch in text:
        if ch == " ":
            x0 += GLYPH_ADV * s
            continue
        glyph = FONT.get(ch.upper(), _BOX_GLYPH)
        for line in glyph:
            for (ax, ay), (bx, by) in zip(line[:-1], line[1:]):
                a = np.array([x0 + ax * s, 0.0, ay * s])
                b = np.array([x0 + bx * s, 0.0, by * s])
                d = b - a
                L = float(np.linalg.norm(d))
                d = d / L if L > 1e-12 else np.array([1.0, 0, 0])
                m = np.array([-d[2], 0.0, d[0]])
                M = np.stack([d, np.array([0.0, 1, 0]), m], axis=1)
                box = box_pts(-stroke / 2, L + stroke / 2, depth, stroke)
                shells.append(box @ M.T + a)
        x0 += GLYPH_ADV * s
    return shells, x0


# ---------------------------------------------------------------- bake: overlapping shells -> one solid
def _man(tris):
    import boolmesh
    return boolmesh.to_manifold(tris)


def bake_shells(shells):
    """shells: [(tris, closed)].  Union all the closed ones with manifold3d into one watertight
    mesh and keep the open ones raw.  Returns (tris (N,3,3), info) with
    info = {"closed": n shells unioned, "open": n open sheets, "bad": n closed-looking shells that
    manifold refused, "baked": bool}."""
    info = {"closed": 0, "open": 0, "bad": 0, "baked": False}
    if not shells:
        return np.zeros((0, 3, 3)), info
    raw, men = [], []
    if _m is None:
        for t, ok in shells:
            raw.append(t)
            info["open" if not ok else "closed"] += 1
        return np.concatenate(raw), info
    for t, ok in shells:
        if not ok:
            raw.append(t)
            info["open"] += 1
            continue
        try:
            men.append(_man(t))
            info["closed"] += 1
        except Exception:                       # noqa: BLE001 - boolmesh.BoolError or a bad shell
            raw.append(t)
            info["bad"] += 1
    out = []
    if men:
        man = men[0] if len(men) == 1 else _m.Manifold.batch_boolean(men, _m.OpType.Add)
        if not man.is_empty():
            out.append(manifold_tris(man))
        info["baked"] = True
    out += raw
    return (np.concatenate(out) if out else np.zeros((0, 3, 3))), info
