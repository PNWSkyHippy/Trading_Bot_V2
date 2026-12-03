"""taichi_preview.py - fast GPU fly-through of the viewer3d scene (Taichi GGUI).

Started by viewer3d's "Taichi preview" button:   python taichi_preview.py <mesh .npz>
The viewer rewrites the .npz whenever the scene is saved; this window reloads it.
Plain colors only - no image textures, CSG cuts or hollows (POV-Ray render has those).

    right-drag   look around          W A S D   move        Q / E   down / up
    arrow keys   look around          Shift     faster      R       back to the viewer's camera
    left-drag on empty space: orbit   middle-drag or Ctrl+left-drag on empty space: pan
    F            fly to what's selected                     Tab     menu on / off (right side)
    C            render a POV-Ray still from exactly this view (freezes the path first if it's playing)
    left-click   select it in the viewer's tree (Shift adds); selected objects show lighter
    left-drag    do the current tool to it (and its group); on release the viewer does it as a
                 transform (saved + listed, like Move by / Rotate / Scale)
    M / T / B    tool: Move (Ctrl: up / down) | Turn about Z (Ctrl: tip about X or Y) | Bigger/smaller
                 (letters: Taichi 1.7 doesn't report the number keys)
    G            snap on / off (starts off): moves to 1/10 grid step, rotations to 15 deg, scale to 0.1
    P            play / stop the Camera Director's path (Director: "Play in Taichi" starts it too)
    U / Y (or Ctrl+Z / Ctrl+Y)   undo / redo - plain U / Y is safer: Taichi can crash on Ctrl+key
    Delete / Backspace   delete what's selected
Menu buttons send CMD lines; anything that needs typing opens a box from the viewer (Taichi 1.7's
GUI has buttons, checkboxes and sliders only). If Taichi's GUI crashes (its own Ctrl/Shift
key-state bug), the viewer reopens it with --resume: same camera, tool and menu (_preview_cam.json).
"""
import json
import math
import os
import sys
import time

import numpy as np
import taichi as ti

import cloudshadow

ti.init(arch=ti.gpu, offline_cache=True)     # Vulkan/CUDA on the PC, Metal on the Mac
ARCH = ti.lang.impl.current_cfg().arch.name
print(f"Taichi preview on {ARCH}")

# ---- sky: a view-filling grid of triangles far behind everything, coloured per vertex ----
# (a full-window image can't be used: GGUI draws set_image over the 3D scene, hiding it; and
#  sprites/particles were ~10x slower than a mesh.)  The grid follows the camera, so it is "at infinity".
SKY_GU, SKY_GV = 96, 60                    # grid cells across / down
SKY_NVERT = (SKY_GU + 1) * (SKY_GV + 1)
SKY_LIGHT = 1.51                             # the preview's lights brighten a lit surface by this much
SKY_MODES = {"off": 0, "gradient": 1, "clouds": 2, "sunset": 3, "stars": 4, "image": 5}
sky_pos = ti.Vector.field(3, ti.f32, shape=SKY_NVERT)
sky_nrm = ti.Vector.field(3, ti.f32, shape=SKY_NVERT)
sky_col = ti.Vector.field(3, ti.f32, shape=SKY_NVERT)
sky_ind = ti.field(ti.i32, shape=SKY_GU * SKY_GV * 6)
sky_tex = ti.Vector.field(3, ti.f32, shape=(1024, 512))      # equirectangular picture, if any


def _sky_indices():
    i, j = np.meshgrid(np.arange(SKY_GU), np.arange(SKY_GV), indexing="ij")
    a = (i * (SKY_GV + 1) + j).ravel()
    b = a + (SKY_GV + 1)
    return np.stack([a, b, a + 1, b, b + 1, a + 1], 1).ravel().astype(np.int32)


sky_ind.from_numpy(_sky_indices())

# ---- cloud shadows: a ground-hugging grid laid just over the ground slab, darkened per vertex where a cloud layer
#      blocks the sun (GGUI has no transparency, so the overlay carries the ground's own colour and is seamless when lit) ----
SH_N = 128                                   # grid cells per side
SH_NV = (SH_N + 1) ** 2
sh_pos = ti.Vector.field(3, ti.f32, shape=SH_NV)
sh_nrm = ti.Vector.field(3, ti.f32, shape=SH_NV)
sh_col = ti.Vector.field(3, ti.f32, shape=SH_NV)
sh_ind = ti.field(ti.i32, shape=SH_N * SH_N * 6)
_i, _j = np.meshgrid(np.arange(SH_N), np.arange(SH_N), indexing="ij")
_a = (_i * (SH_N + 1) + _j).ravel()
_b = _a + (SH_N + 1)
sh_ind.from_numpy(np.stack([_a, _b, _a + 1, _b, _b + 1, _a + 1], 1).ravel().astype(np.int32))
SH_STRENGTH = 0.6                            # how dark full shade is (1 = black)


def find_ground(verts, colors, tri_obj):
    """(object index, z of its top, colour, (xmin, xmax, ymin, ymax)) of the biggest flat slab in the scene, or None."""
    if not len(tri_obj):
        return None
    own = np.repeat(tri_obj, 3)
    vi = np.flatnonzero(own >= 0)
    if not len(vi):
        return None
    vi = vi[np.argsort(own[vi], kind="stable")]               # vertices grouped by owner: one pass for every bounding box
    o, P = own[vi], np.asarray(verts, float)[vi]
    starts = np.flatnonzero(np.r_[True, o[1:] != o[:-1]])
    lo, hi = np.minimum.reduceat(P, starts), np.maximum.reduceat(P, starts)
    ext = hi - lo
    flat = (ext[:, 2] <= 0.05 * np.maximum(ext[:, 0], ext[:, 1])) & (ext[:, 0] * ext[:, 1] > 0)
    if not flat.any():
        return None
    j = int(np.argmax(np.where(flat, ext[:, 0] * ext[:, 1], -1.0)))
    k = int(o[starts[j]])
    mine = vi[o == k]
    top = np.asarray(colors, float)[mine[verts[mine, 2] >= hi[j, 2] - 1e-6]]
    return k, float(hi[j, 2]), top.mean(0), (float(lo[j, 0]), float(hi[j, 0]), float(lo[j, 1]), float(hi[j, 1]))


@ti.func
def _hash3(p):
    # sine-free hash: GPU sin() is too coarse for big arguments and leaves seams between cells
    p3 = p * 0.1031
    p3 = p3 - ti.floor(p3)
    p3 += p3.dot(ti.Vector([p3.y, p3.z, p3.x]) + 33.33)
    q = ti.Vector([(p3.x + p3.y) * p3.z, (p3.x + p3.z) * p3.y, (p3.y + p3.z) * p3.x])
    return q - ti.floor(q)                    # vec3 in 0..1


@ti.func
def _vnoise(p):
    i = ti.floor(p)
    f = p - i
    f = f * f * (3.0 - 2.0 * f)
    acc = 0.0
    for dx in ti.static(range(2)):
        for dy in ti.static(range(2)):
            for dz in ti.static(range(2)):
                o = ti.Vector([float(dx), float(dy), float(dz)])
                w = (f.x if dx else 1.0 - f.x) * (f.y if dy else 1.0 - f.y) * (f.z if dz else 1.0 - f.z)
                acc += w * _hash3(i + o).x
    return acc


@ti.func
def _fbm(p):
    a, s, tot = 0.5, 1.0, 0.0
    for _ in ti.static(range(5)):
        tot += a * _vnoise(p * s)
        a *= 0.5
        s *= 2.0
    return tot / 0.96875


@ti.func
def _lerp3(a, b, t):
    return a + (b - a) * ti.min(ti.max(t, 0.0), 1.0)


@ti.kernel
def sky_frame(mode: ti.i32, p0: ti.f32, p1: ti.f32, p2: ti.f32, p3: ti.f32, p4: ti.f32, p5: ti.f32, p6: ti.f32, p7: ti.f32, p8: ti.f32, p9: ti.f32, p10: ti.f32, p11: ti.f32, p12: ti.f32, p13: ti.f32, p14: ti.f32, p15: ti.f32, p16: ti.f32, p17: ti.f32, p18: ti.f32, p19: ti.f32, p20: ti.f32, p21: ti.f32):
    """Place the grid across the view and colour each vertex by the sky in its direction.
    p0..p21 = eye(3) fwd(3) right(3) up(3) tan(fov/2) aspect dist top(3) horizon(3) rotate
    (scalars: one cheap launch per frame).  World is Z-up; z of the direction plays the part of
    POV's y (the elevation), mirroring pov_export.sky_pov so both windows agree."""
    eye = ti.Vector([p0, p1, p2])
    fwd = ti.Vector([p3, p4, p5])
    rgt = ti.Vector([p6, p7, p8])
    upv = ti.Vector([p9, p10, p11])
    tanh, aspect, dist = p12, p13, p14
    top = ti.Vector([p15, p16, p17])
    hor = ti.Vector([p18, p19, p20])
    rot = p21
    for k in sky_pos:
        iu, iv = k // (SKY_GV + 1), k % (SKY_GV + 1)
        sx = (2.0 * iu / SKY_GU - 1.0) * 1.04             # a little past the edges: no gaps
        sy = (2.0 * iv / SKY_GV - 1.0) * 1.04
        d = (fwd + sx * tanh * aspect * rgt + sy * tanh * upv).normalized()
        sky_pos[k] = eye + d * dist
        sky_nrm[k] = -d                                   # facing the eye: lit evenly, like SKY_LIGHT assumes
        e = d.z                                           # -1 below .. +1 overhead
        c = _lerp3(hor, top, e)                           # gradient: horizon below 0, top at zenith
        if mode == 3:                                     # sunset: same stops as the POV color_map
            p = (e + 1.0) * 0.5
            c = ti.Vector([0.98, 0.62, 0.30])
            if p > 0.5:
                c = _lerp3(ti.Vector([0.98, 0.62, 0.30]), ti.Vector([0.85, 0.40, 0.40]), (p - 0.5) / 0.06)
            if p > 0.56:
                c = _lerp3(ti.Vector([0.85, 0.40, 0.40]), ti.Vector([0.45, 0.25, 0.50]), (p - 0.56) / 0.12)
            if p > 0.68:
                c = _lerp3(ti.Vector([0.45, 0.25, 0.50]), ti.Vector([0.05, 0.07, 0.22]), (p - 0.68) / 0.32)
        elif mode == 2:                                   # clouds over the gradient
            # (a flat sky_sphere has no parallax, so sample noise on the ray direction itself)
            n = _fbm(ti.Vector([d.x * 4.0 + rot * 0.05, d.y * 4.0, d.z * 9.0]))
            a = ti.min(ti.max((n - 0.45) / 0.25, 0.0), 1.0) * 0.85
            a *= ti.min(ti.max(e * 4.0 + 0.4, 0.0), 1.0)  # thin out toward the horizon
            shade = ti.min(ti.max((n - 0.7) / 0.3, 0.0), 1.0)
            cl = _lerp3(ti.Vector([1.0, 1.0, 1.0]), ti.Vector([0.85, 0.87, 0.92]), shade)
            c = c * (1.0 - a) + cl * a
        elif mode == 4:                                   # stars on near-black
            c = ti.Vector([0.01, 0.012, 0.03])
            q = d * 60.0                                  # (blobs ~ a grid cell: sampled per vertex)
            cell = ti.floor(q)
            h = _hash3(cell)
            if h.x > 0.93:
                ctr = cell + 0.3 + 0.4 * ti.Vector([h.y, h.z, h.x])
                r2 = (q - ctr).dot(q - ctr)
                b = ti.max(1.0 - r2 * 9.0, 0.0) * (0.6 + 0.9 * h.y)
                c += ti.Vector([b, b, b * (0.8 + 0.2 * h.z)])
        elif mode == 5:                                   # equirectangular picture
            az = ti.atan2(d.y, d.x) / (2.0 * math.pi) + 0.5 + rot / 360.0
            az = az - ti.floor(az)
            u = az * 1023.0
            v = (ti.min(ti.max(e, -1.0), 1.0) * 0.5 + 0.5) * 511.0
            u0 = int(ti.floor(u))
            v0 = int(ti.floor(v))
            fu, fv = u - u0, v - v0
            u1, v1 = (u0 + 1) % 1024, ti.min(v0 + 1, 511)
            c = (sky_tex[u0, v0] * (1 - fu) + sky_tex[u1, v0] * fu) * (1 - fv) + \
                (sky_tex[u0, v1] * (1 - fu) + sky_tex[u1, v1] * fu) * fv
        sky_col[k] = c / SKY_LIGHT


_sky_tex_key = [None]


def _hex(s, default):
    s = str(s or default).lstrip("#")
    if len(s) != 6:
        s = default.lstrip("#")
    return [int(s[k:k + 2], 16) / 255.0 for k in (0, 2, 4)]


def sky_load_image(path):
    """Fill sky_tex from a picture file (cached by path + mtime); False if it can't be read."""
    try:
        key = (path, os.path.getmtime(path))
        if key == _sky_tex_key[0]:
            return True
        from PIL import Image
        im = Image.open(path).convert("RGB").resize((1024, 512), Image.BILINEAR)
        arr = np.asarray(im, np.float32) / 255.0                  # (512, 1024, 3), row 0 = top
        sky_tex.from_numpy(np.ascontiguousarray(arr[::-1].transpose(1, 0, 2)))   # [u, v], v up
        _sky_tex_key[0] = key
        return True
    except Exception as ex:
        print(f"sky image: {ex}", file=sys.stderr, flush=True)
        return False


_del_was = [False]


def _del_edge():
    """True once per press of the Delete key while one of THIS process's windows has focus.
    Taichi's GGUI has no name for Delete (only BackSpace), so ask Windows directly."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        u = ctypes.windll.user32
        pid = ctypes.c_ulong()
        u.GetWindowThreadProcessId(u.GetForegroundWindow(), ctypes.byref(pid))
        down = pid.value == os.getpid() and bool(u.GetAsyncKeyState(0x2E) & 0x8000)
    except Exception:
        return False
    fired = down and not _del_was[0]
    _del_was[0] = down
    return fired


class Buf:
    """Fixed-size GPU fields that grow (doubling) when the scene gets bigger."""
    def __init__(self):
        self.cap, self.n = 0, 0
        self.fields = None

    def load(self, *arrays):
        n = len(arrays[0])
        if n > self.cap:
            self.cap = max(1024, 1 << (n - 1).bit_length())
            self.fields = [ti.Vector.field(3, ti.f32, self.cap) for _ in arrays]
        for f, a in zip(self.fields or [], arrays):
            pad = np.zeros((self.cap, 3), np.float32)
            pad[:n] = a
            f.from_numpy(pad)
        self.n = n


def clip_tris(v, n, c, pt, nd, flip):
    """Cut the triangle soup (3T, 3) at the plane through pt with normal nd, keeping the side
    the normal points away from ((v - pt) . nd <= 0; the other side when flip).  Straddling triangles are split, so the edge is clean."""
    if not len(v):
        return v, n, c
    s = -1.0 if flip else 1.0
    d = (((v - pt) @ nd) * s).reshape(-1, 3)             # <= 0 is kept
    ins = d <= 0
    cnt = ins.sum(1)
    V, N, C = (a.reshape(-1, 3, 3).astype(np.float64) for a in (v, n, c))
    out = [[V[cnt == 3], N[cnt == 3], C[cnt == 3]]]

    def cut(sel, k_odd):
        idx = (k_odd[:, None] + np.arange(3)) % 3        # odd vertex first
        r = np.arange(len(idx))[:, None]
        return V[sel][r, idx], N[sel][r, idx], C[sel][r, idx], d[sel][r, idx]

    def mix(A, i, j, dd):
        t = (dd[:, i] / (dd[:, i] - dd[:, j]))[:, None]
        return [x[:, i] + (x[:, j] - x[:, i]) * t for x in A]

    for want in (1, 2):
        sel = cnt == want
        if not sel.any():
            continue
        odd = np.argmax(ins[sel], 1) if want == 1 else np.argmin(ins[sel], 1)
        v3, n3, c3, d3 = cut(sel, odd)
        A = (v3, n3, c3)
        p01, p02 = mix(A, 0, 1, d3), mix(A, 0, 2, d3)
        if want == 1:                                    # vertex 0 inside: one small triangle
            out.append([np.stack([a[:, 0], b, e], 1) for a, b, e in zip(A, p01, p02)])
        else:                                            # vertex 0 outside: a quad -> two triangles
            out.append([np.stack([b, a[:, 1], a[:, 2]], 1) for a, b in zip(A, p01)])
            out.append([np.stack([b, a[:, 2], e], 1) for a, b, e in zip(A, p01, p02)])
    res = [np.concatenate([o[i] for o in out]).reshape(-1, 3).astype(np.float32) for i in range(3)]
    return res[0], res[1], res[2]


def clip_segs(v, c, pt, nd, flip):
    """Same cut for line segments (2S, 3)."""
    if not len(v):
        return v, c
    s = -1.0 if flip else 1.0
    d = (((v - pt) @ nd) * s).reshape(-1, 2)
    V, C = v.reshape(-1, 2, 3).astype(np.float64), c.reshape(-1, 2, 3).astype(np.float64)
    a_in, b_in = d[:, 0] <= 0, d[:, 1] <= 0
    keep = a_in | b_in
    V, C, d, a_in = V[keep], C[keep], d[keep], a_in[keep]
    mid = (a_in != (d[:, 1] <= 0))
    t = np.where(mid, d[:, 0] / np.where(mid, d[:, 0] - d[:, 1], 1.0), 0.0)[:, None]
    pv, pc = V[:, 0] + (V[:, 1] - V[:, 0]) * t, C[:, 0] + (C[:, 1] - C[:, 0]) * t
    first_out = mid & ~a_in                              # start is outside: it moves to the cut
    last_out = mid & a_in                                # end is outside
    V[first_out, 0], C[first_out, 0] = pv[first_out], pc[first_out]
    V[last_out, 1], C[last_out, 1] = pv[last_out], pc[last_out]
    return V.reshape(-1, 3).astype(np.float32), C.reshape(-1, 3).astype(np.float32)


def load(path):
    for _ in range(5):                      # the viewer may be mid-write
        try:
            with np.load(path) as d:
                return {k: d[k] for k in d.files}
        except (OSError, ValueError, EOFError):
            time.sleep(0.1)
    return None


def ray_tris(o, d, V):
    """Distance along the ray o + t*d to each triangle of V (T, 3, 3); inf where it misses."""
    e1, e2 = V[:, 1] - V[:, 0], V[:, 2] - V[:, 0]
    p = np.cross(d, e2)
    det = np.einsum("ij,ij->i", e1, p)
    ok = np.abs(det) > 1e-12
    inv = 1.0 / np.where(ok, det, 1.0)
    s = o - V[:, 0]
    u = np.einsum("ij,ij->i", s, p) * inv
    q = np.cross(s, e1)
    v = (q @ d) * inv
    t = np.einsum("ij,ij->i", e2, q) * inv
    return np.where(ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 0), t, np.inf)


def ray_segs(o, d, A, B, tol):
    """Distance along the ray to each segment A-B that passes within tol*distance of it
    (tol = an angle, so a few pixels wide at any depth); inf otherwise."""
    e = B - A
    w = o - A
    b, c = e @ d, np.einsum("ij,ij->i", e, e)
    dd, ee = w @ d, np.einsum("ij,ij->i", e, w)
    den = c - b * b
    t = np.clip(np.where(den > 1e-12, (ee - b * dd) / np.where(den > 1e-12, den, 1), 0), 0, 1)
    s = np.maximum(b * t - dd, 0)
    gap = np.linalg.norm(o + s[:, None] * d - (A + t[:, None] * e), axis=1)
    return np.where((s > 0) & (gap <= tol * s), s, np.inf)


def ray_points(o, d, P):
    """Along-ray distance and perpendicular gap to each point P (N, 3)."""
    w = np.asarray(P, float) - o
    s = w @ d
    gap = np.linalg.norm(w - s[:, None] * d, axis=1)
    return s, gap


def pick(data, o, d, tol):
    """(object number, distance) of what the ray hits first - planes only when nothing else
    is there - or (-1, inf)."""
    own_t, own_l, plane = data["tri_obj"], data["seg_obj"], data["obj_plane"]
    best, who = np.inf, -1
    if len(own_t):
        t = ray_tris(o, d, data["verts"].reshape(-1, 3, 3).astype(float))
        t[own_t < 0] = np.inf
        i = int(np.argmin(t))
        best, who = t[i], own_t[i]
    plane_hit = None
    if len(own_l):
        L = data["lverts"].reshape(-1, 2, 3).astype(float)
        s = ray_segs(o, d, L[:, 0], L[:, 1], tol)
        s[own_l < 0] = np.inf
        is_plane = plane[np.maximum(own_l, 0)] & (own_l >= 0)
        sp = np.where(is_plane, s, np.inf)
        s[is_plane] = np.inf
        i = int(np.argmin(s))
        if s[i] < best:
            best, who = s[i], own_l[i]
        j = int(np.argmin(sp))
        if np.isfinite(sp[j]):
            plane_hit = own_l[j], sp[j]
    Q = data.get("plane_quads")
    if plane_hit is None and Q is not None and len(Q):         # inside a plane's grid
        T = np.concatenate([Q[:, [0, 1, 2]], Q[:, [0, 2, 3]]])
        t = ray_tris(o, d, T)
        i = int(np.argmin(t))
        if np.isfinite(t[i]):
            plane_hit = np.concatenate([data["plane_obj"]] * 2)[i], t[i]
    if not np.isfinite(best):
        return plane_hit if plane_hit is not None else (-1, np.inf)
    return int(who), float(best)


def pick_handle(hpts, o, d, tol):
    """Index of the director handle nearest the ray (within tol, an angle), or -1."""
    if hpts is None or len(hpts) == 0:
        return -1
    s, gap = ray_points(o, d, hpts)
    ok = (s > 0) & (gap <= tol * s)
    if not ok.any():
        return -1
    return int(np.argmin(np.where(ok, s, np.inf)))


def axis_param(c0, e, o, d):
    """Where along the line c0 + t*e the ray o + s*d passes closest (t), or None if parallel."""
    w0 = c0 - o
    b = e @ d
    den = 1.0 - b * b
    if abs(den) < 1e-6:
        return None
    return float((b * (d @ w0) - (e @ w0)) / den)


def plane_hit(o, d, p0, n):
    """Where the ray o + t*d meets the plane through p0 with normal n (None if it can't)."""
    den = d @ n
    if abs(den) < 1e-9:
        return None
    t = ((p0 - o) @ n) / den
    return o + t * d if t > 0 else None


AXES = {"xrot": (1.0, 0, 0), "yrot": (0, 1.0, 0), "zrot": (0, 0, 1.0)}


def rot(op, deg):
    """3x3 rotation about a world axis, right-hand rule (same as the library's xrot/yrot/zrot)."""
    k = np.array(AXES[op])
    t = np.radians(deg)
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + np.sin(t) * K + (1 - np.cos(t)) * K @ K


def angles(v):
    """(heading, elevation) in radians of direction v (Z up)."""
    v = np.asarray(v, float)
    return np.arctan2(v[1], v[0]), np.arcsin(np.clip(v[2] / max(np.linalg.norm(v), 1e-12), -1, 1))


def direction(az, el):
    return np.array([np.cos(el) * np.cos(az), np.cos(el) * np.sin(az), np.sin(el)])


MENU_X = 0.79                                # the menu's left edge (0..1 of the window width)
MENU_BTN = (0.11, 0.08)                      # the "Menu" button box while the menu is hidden (w, h)

# director handles you can drag in this window: role -> colour / name (mirrors the viewer overlay)
HCOL = {"a": (0.32, 0.82, 0.40), "b": (1.0, 0.83, 0.26), "c": (1.0, 0.42, 0.42),
        "target_a": (0.30, 0.82, 0.88), "target_c": (0.30, 0.82, 0.88),
        "light": (1.0, 0.95, 0.63)}
HNAME = {"a": "start", "b": "through", "c": "end", "target_a": "aim start",
         "target_c": "aim end", "light": "light"}


def handle_role(tag):
    return "light" if tag.startswith("light") else tag.split(":")[-1]


def handle_label(tag):
    """Plain-English name of a director handle, e.g. 'camera start (move 2)'."""
    if tag.startswith("light"):
        return f"light {int(tag.split(':')[-1]) + 1}"
    parts = tag.split(":")                       # seg:i:role
    m = int(parts[1]) + 1
    return {"a": f"camera position - start of move {m}",
            "c": f"camera position - end of move {m}",
            "b": f"arc bulge point of move {m}",
            "target_a": f"look-at (aim) - start of move {m}",
            "target_c": f"look-at (aim) - end of move {m}"}.get(parts[2], parts[2])


def handle_short(tag):
    """Terse name for a label pinned onto the handle in 3D, e.g. 'cam start 1', 'look-at 1', 'light 1'."""
    if tag.startswith("light"):
        return f"light {int(tag.split(':')[-1]) + 1}"
    parts = tag.split(":")                        # seg:i:role
    m = int(parts[1]) + 1
    return {"a": f"cam start {m}", "c": f"cam end {m}", "b": f"arc {m}",
            "target_a": f"look-at {m} (start)", "target_c": f"look-at {m} (end)"}.get(parts[2], parts[2])


def main():
    path = sys.argv[1]
    win = ti.ui.Window("viewer3d - Taichi preview", (1280, 800), vsync=True)
    canvas, scene, gui = win.get_canvas(), win.get_scene(), win.get_gui()
    cam = ti.ui.Camera()
    tris, lines, hmark = Buf(), Buf(), Buf()   # hmark: the live marker while dragging a director handle
    data, stamp, cam_id, play_id, radius = None, None, None, None, 1.0
    move_r = [1.0]                           # size of the real objects only (no grid/axes/camera path/director markers)
    spd = [1.0]                              # user fly-speed multiplier: , slower  . faster  / reset
    play = [None]                            # time the camera path started playing, or None
    fov = [45.0]                             # vertical, degrees (the Camera doesn't report it back)
    test = os.environ.get("TI_PICK_TEST")    # self-test: compare picks against the drawn image
    cam_file = os.path.join(os.path.dirname(os.path.abspath(path)), "_preview_cam.json")
    resume = None                            # --resume: where the last window was (after a crash)
    if "--resume" in sys.argv[2:]:
        try:
            with open(cam_file, encoding="utf-8") as f:
                resume = json.load(f)
        except (OSError, ValueError):
            resume = None
    sec = {"on": False, "pt": None, "rot": [0.0, 0.0, 0.0], "R": np.eye(3), "ring": None, "selkey": b"", "staged": [], "open": False, "flip": False, "gz": None, "all": False}   # slice plane
    giz = Buf()                              # the plane's little gizmo (plane + 3 axis arrows)

    def sec_normal():
        return sec["R"] @ np.array([0.0, 0.0, 1.0])

    def set_rot(deg):
        """Slider / preset turn: Euler degrees (about X, then Y, then Z) -> the plane's rotation."""
        sec["rot"] = [float(a) for a in deg]
        rx, ry, rz = (math.radians(a) for a in deg)
        Rx = np.array([[1, 0, 0], [0, math.cos(rx), -math.sin(rx)], [0, math.sin(rx), math.cos(rx)]])
        Ry = np.array([[math.cos(ry), 0, math.sin(ry)], [0, 1, 0], [-math.sin(ry), 0, math.cos(ry)]])
        Rz = np.array([[math.cos(rz), -math.sin(rz), 0], [math.sin(rz), math.cos(rz), 0], [0, 0, 1]])
        sec["R"] = Rz @ Ry @ Rx

    def sync_rot():
        """After a ring drag: the Euler numbers the sliders should show for sec["R"]."""
        R = sec["R"]
        sec["rot"] = [math.degrees(math.atan2(R[2, 1], R[2, 2])),
                      math.degrees(math.asin(max(-1.0, min(1.0, -R[2, 0])))),
                      math.degrees(math.atan2(R[1, 0], R[0, 0]))]

    def axis_rot(ax, ang):
        K = np.array([[0, -ax[2], ax[1]], [ax[2], 0, -ax[0]], [-ax[1], ax[0], 0]])
        return np.eye(3) + math.sin(ang) * K + (1 - math.cos(ang)) * (K @ K)

    def ring_basis(i):
        e = np.eye(3)[i]
        u = np.eye(3)[(i + 1) % 3]
        return e, u, np.cross(e, u)

    def ring_segs():
        """Three turn rings around the slice point (X red, Y green, Z blue): (A, B, axis index)."""
        c, r = sec["pt"], radius * 0.2
        A, B, who = [], [], []
        th = np.linspace(0, 2 * math.pi, 33)
        for i in range(3):
            _e, u, w = ring_basis(i)
            pts = [c + r * (math.cos(t) * u + math.sin(t) * w) for t in th]
            A += pts[:-1]; B += pts[1:]; who += [i] * 32
        return np.array(A), np.array(B), np.array(who)

    def upload(v, nrm, col, lv, lcol):
        """Send the scene to the GPU, cut at the slice plane when it's on."""
        v, nrm, col, lv, lcol = (np.asarray(a, np.float32) for a in (v, nrm, col, lv, lcol))
        shade["dropped"] = False
        g = shadow_ground()
        if g is not None and len(v) == len(data["tri_obj"]) * 3 and not (sec["on"] and sec["pt"] is not None):
            top = (data["tri_obj"] == g[0]) & (nrm[0::3, 2] > 0.9)       # the shadow grid takes the ground's top face's place
            if top.any():
                keep = np.repeat(~top, 3)
                v, nrm, col = v[keep], nrm[keep], col[keep]
                shade["dropped"] = True
        if sec["on"] and sec["pt"] is not None and data is not None and (
                len(v) != len(data["tri_obj"]) * 3 or len(lv) != len(data["seg_obj"]) * 2):
            try:                                             # scene and selection out of step: show it all
                with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "_slice_debug.log"), "a") as f:
                    f.write(f"{time.strftime('%H:%M:%S')} mismatch v={len(v)} tri_obj={len(data['tri_obj'])} lv={len(lv)} seg_obj={len(data['seg_obj'])}\n")
            except OSError:
                pass
        elif sec["on"] and sec["pt"] is not None:
            planes = sec["staged"] + [(sec["pt"].copy(), sec_normal(), sec["flip"])]
            sel = np.append(data.get("obj_sel", np.zeros(0, bool)), False) if data is not None else np.zeros(1, bool)
            ts = sel[data["tri_obj"]] if len(sel) == len(data["obj_iids"]) + 1 and not sec["all"] else None
            only = ts is not None and ts.any()               # only the selected objects get cut
            if only:
                tv, sv = np.repeat(ts, 3), np.repeat(sel[data["seg_obj"]], 2)
                rv, rn, rc, rlv, rlc = v[~tv], nrm[~tv], col[~tv], lv[~sv], lcol[~sv]
                v, nrm, col, lv, lcol = v[tv], nrm[tv], col[tv], lv[sv], lcol[sv]
            if not only and not sec["all"]:
                planes = []                                  # nothing selected: leave the scene alone
            for pt, nd, fl in planes:
                v, nrm, col = clip_tris(v, nrm, col, pt, nd, fl)
                lv, lcol = clip_segs(lv, lcol, pt, nd, fl)
            if only:
                v, nrm, col = (np.concatenate([a, b]) for a, b in ((rv, v), (rn, nrm), (rc, col)))
                lv, lcol = np.concatenate([rlv, lv]), np.concatenate([rlc, lcol])
        tris.load(v, nrm, col)
        lines.load(lv, lcol)

    def gizmo_pts():
        """Little plane + X/Y/Z arrows at the slice point: (segments, colors, tips)."""
        c, nd, L = sec["pt"], sec_normal(), radius * 0.25
        u = np.cross(nd, [1.0, 0, 0] if abs(nd[0]) < 0.9 else [0, 1.0, 0])
        u /= np.linalg.norm(u)
        w = np.cross(nd, u)
        q = [c + L * 0.7 * (a * u + b * w) for a, b in ((1, 1), (-1, 1), (-1, -1), (1, -1))]
        vv, cc = [], []
        yel, wht = (1.0, 0.9, 0.2), (1.0, 1.0, 1.0)
        for i in range(4):
            vv += [q[i], q[(i + 1) % 4]]; cc += [yel, yel]
        vv += [q[0], q[2], q[1], q[3]]; cc += [yel] * 4
        vv += [c, c + nd * L * 0.45]; cc += [wht, wht]              # points at the half that goes
        tips = []
        for i, col in enumerate(((1.0, 0.25, 0.25), (0.3, 1.0, 0.3), (0.35, 0.5, 1.0))):
            e = np.eye(3)[i]
            tip = c + e * L
            tips.append(tip)
            side = np.eye(3)[(i + 1) % 3] * L * 0.08
            vv += [c, tip, tip, tip - e * L * 0.18 + side, tip, tip - e * L * 0.18 - side]
            cc += [col] * 6
        for pt, nd2, _f in sec["staged"]:                      # planes already added (dim)
            u2 = np.cross(nd2, [1.0, 0, 0] if abs(nd2[0]) < 0.9 else [0, 1.0, 0])
            u2 /= np.linalg.norm(u2)
            w2 = np.cross(nd2, u2)
            q2 = [pt + L * 0.7 * (a * u2 + b * w2) for a, b in ((1, 1), (-1, 1), (-1, -1), (1, -1))]
            dim = (0.55, 0.5, 0.15)
            for i in range(4):
                vv += [q2[i], q2[(i + 1) % 4]]; cc += [dim, dim]
            vv += [q2[0], q2[2], q2[1], q2[3], pt, pt + nd2 * L * 0.3]; cc += [dim] * 6
        ra, rb, rw = ring_segs()
        rcol = ((1.0, 0.25, 0.25), (0.3, 1.0, 0.3), (0.35, 0.5, 1.0))
        for a_, b_, w_ in zip(ra, rb, rw):
            vv += [a_, b_]; cc += [rcol[w_]] * 2
        return np.array(vv, np.float32), np.array(cc, np.float32), np.array(tips)

    saved = [None]                           # what's in cam_file now
    menu = {"show": True, "sections": {"selected", "tools", "edit", "view", "objects"}, "folders": set()}

    def cam_state():
        return {"eye": [float(v) for v in cam.curr_position], "look": [float(v) for v in cam.curr_lookat],
                "up": [float(v) for v in cam.curr_up], "fov": fov[0], "tool": tool[0], "snap": snap[0],
                "menu": menu["show"], "sections": sorted(menu["sections"]), "folders": sorted(menu["folders"])}

    def save_cam():
        st = cam_state()
        if st != saved[0]:
            saved[0] = st
            try:
                with open(cam_file + ".tmp", "w", encoding="utf-8") as f:
                    json.dump(st, f)
                os.replace(cam_file + ".tmp", cam_file)
            except OSError:
                pass

    def set_cam(st):
        cam.position(*st["eye"])
        cam.lookat(*st["look"])
        cam.up(*st["up"])
        set_fov(st["fov"])
        tool[0], snap[0], menu["show"] = st.get("tool", "move"), bool(st.get("snap")), bool(st.get("menu", True))
        menu["sections"] = set(st.get("sections", menu["sections"]))
        menu["folders"] = set(st.get("folders", ()))

    def on_ui(cx, cy):
        """Is window point (cx, cy) on the HUD box or the menu?"""
        return ((cx < 0.53 and cy > 1 - 0.16) or (menu["show"] and cx >= MENU_X)
                or (not menu["show"] and cx >= 1 - MENU_BTN[0] and cy > 1 - MENU_BTN[1]))

    def send(line):
        print(line, flush=True)

    def send_cam():
        """Hand the viewer this window's live camera so the render frames what you see here."""
        w, h = win.get_window_shape()
        e, l, u = cam.curr_position, cam.curr_lookat, cam.curr_up
        send("CMD cam %.6f %.6f %.6f %.6f %.6f %.6f %.6f %.6f %.6f %.6f %.6f" % (
            e[0], e[1], e[2], l[0], l[1], l[2], u[0], u[1], u[2], fov[0], w / max(h, 1)))

    def snapshot_here():
        """Freeze wherever the camera is right now - stop any camera-path playback or fly-to so the
        frame holds - and render a POV-Ray still from exactly this eye / aim / fov."""
        play[0] = fly[0] = None
        send_cam()
        send("CMD render")

    def set_fov(f):
        fov[0] = float(f)
        cam.fov(fov[0])

    def to_view(d):
        eye, tgt = d["eye"].astype(float), d["target"].astype(float)
        cam.position(*eye)
        cam.lookat(*tgt)
        cam.up(0.0, 0.0, 1.0)                # the viewer is Z-up
        set_fov(d["fov"])

    def ray(cx, cy):
        """Eye and unit direction through window point (cx, cy), both 0..1 with y up."""
        eye = np.array([float(v) for v in cam.curr_position])
        f = np.array([float(v) for v in cam.curr_lookat]) - eye
        f /= np.linalg.norm(f)
        r = np.cross(f, [float(v) for v in cam.curr_up])
        r /= np.linalg.norm(r)
        u = np.cross(r, f)
        w, h = win.get_window_shape()
        t = np.tan(np.radians(fov[0]) / 2)
        d = f + (2 * cx - 1) * t * (w / h) * r + (2 * cy - 1) * t * u
        return eye, d / np.linalg.norm(d), 2 * t / h          # last: radians per pixel

    def project(P):
        """World point -> (cx, cy) window coords 0..1 y-up, or None if behind the camera. Inverse of ray()."""
        eye = np.array([float(v) for v in cam.curr_position])
        f = np.array([float(v) for v in cam.curr_lookat]) - eye
        f /= np.linalg.norm(f) + 1e-12
        r = np.cross(f, [float(v) for v in cam.curr_up]); r /= np.linalg.norm(r) + 1e-12
        u = np.cross(r, f)
        w, h = win.get_window_shape()
        t = np.tan(np.radians(fov[0]) / 2)
        wv = np.asarray(P, float) - eye
        fz = float(wv @ f)
        if fz <= 1e-6:
            return None
        return 0.5 + (wv @ r) / (fz * t * (w / h)) * 0.5, 0.5 + (wv @ u) / (fz * t) * 0.5

    def n_path():
        return len(data["path_cam"]) if data is not None and "path_cam" in data else 0

    def path_frame(i):
        cam.position(*data["path_cam"][i].astype(float))
        cam.lookat(*data["path_look"][i].astype(float))
        cam.up(*data["path_up"][i].astype(float))
        set_fov(data["path_fov"][i])

    drag = None                              # left-drag in progress: what, where it started, plane
    hdrag = None                             # dragging a director handle: {tag, p0, pos, raw, at, moved}
    pending = []                           # (object mask, M, pivot, shift, ticket): sent, viewer not done yet
    sent = [None]                            # tickets handed out (starts at the viewer's moves_done)
    shown = [None]                           # transforms now on the GPU (to skip re-uploading)
    reupload = shown                         # draw_menu has its own local `shown`

    def sec_refresh():
        reupload[0] = None
        src = view[0] or data
        upload(src["verts"], src["normals"], data["colors"], src["lverts"], data["lcolors"])
    view = [None]                            # the scene as drawn (pending moves done) - clicks pick this
    tool = ["move"]                          # M / T / B: move, turn (rotate), bigger/smaller (scale)
    snap = [False]                           # G
    labels = [True]                          # N: floating name tags pinned on the director handles

    def drag_xf():
        """(mask, M, pivot, shift) for the drag in progress: v -> (v - pivot) @ M.T + pivot + shift."""
        M, t = np.eye(3), np.zeros(3)
        if drag["op"] == "move":
            t = drag["delta"]
        elif drag["op"] == "scale":
            M = np.eye(3) * drag["amt"]
        else:
            M = rot(drag["op"], drag["amt"])
        return drag["mask"], M, drag["pivot"], t

    trk_t = [None]                           # shot time (s) while the path plays; None = objects at rest

    shade = {"src": None, "t": None, "ground": None, "dropped": False}

    def shadow_ground():
        """(object index, top z, colour, (xmin, xmax, ymin, ymax)) of the ground the cloud shadows fall on, or None."""
        if data is None or "cl_n" not in data or int(data["cl_n"]) == 0 or "tri_obj" not in data:
            return None
        if shade["src"] is not data:
            shade.update(src=data, t=None, ground=find_ground(data["verts"], data["colors"], data["tri_obj"]))
        return shade["ground"]

    def update_shadows():
        """Re-colour the shadow grid for the clouds at the shot time (rest = t 0); True when it should be drawn.
        Only redone when the scene reloads or the time moves 0.1 s - the clouds drift slowly."""
        g = shadow_ground()
        if g is None or not shade["dropped"]:            # the ground's own top face must be out of the way
            return False
        t = 0.0 if trk_t[0] is None else round(float(trk_t[0]) * 10) / 10
        if shade["t"] == t:
            return True
        shade["t"] = t
        _k, gz, gcol, (x0, x1, y0, y1) = g
        xs, ys = np.linspace(x0, x1, SH_N + 1), np.linspace(y0, y1, SH_N + 1)
        X, Y = np.meshgrid(xs, ys, indexing="ij")
        clouds = {"sun": {"az": data["cl_sun"][0], "el": data["cl_sun"][1]},
                  "layers": [{"alt": data["cl_alt"][i], "heading": data["cl_heading"][i], "speed": data["cl_speed"][i],
                              "coverage": data["cl_coverage"][i], "soft": data["cl_soft"][i],
                              "density": data["cl_density"][i], "size": data["cl_size"][i], "seed": data["cl_seed"][i]}
                             for i in range(int(data["cl_n"]))]}
        dark = cloudshadow.ground_shadow(X, Y, gz, clouds, t)
        pos = np.stack([X, Y, np.full_like(X, gz)], -1).reshape(-1, 3)
        col = (np.asarray(gcol, float)[None, :] * (1.0 - SH_STRENGTH * dark.reshape(-1, 1)))
        sh_pos.from_numpy(pos.astype(np.float32))
        sh_nrm.from_numpy(np.tile(np.array([0, 0, 1], np.float32), (SH_NV, 1)))
        sh_col.from_numpy(col.astype(np.float32))
        return True

    def trk_xfs():
        """(mask, M, centre, shift) for each Director object track at the playing time - the same
        pose the Director's renders use: scale, then x/y/z turns about the object's centre, then move."""
        if trk_t[0] is None or data is None or "trk_key" not in data or not len(data["trk_key"]):
            return []
        who, C, K = data["trk_who"], data["trk_c"], data["trk_key"]
        out = []
        for iid in dict.fromkeys(who.tolist()):
            sel = who == iid
            mask = data["obj_iids"] == iid
            if not mask.any():
                continue
            ks = K[sel][np.argsort(K[sel][:, 0], kind="stable")]
            t = trk_t[0]
            if t <= ks[0, 0]:
                a = b = ks[0]
            elif t >= ks[-1, 0]:
                a = b = ks[-1]
            else:
                j = int(np.searchsorted(ks[:, 0], t, side="right")) - 1
                a, b = ks[j], ks[j + 1]
            span = b[0] - a[0]
            u = 0.0 if span <= 0 else (t - a[0]) / span
            if b[8] > 0.5:
                u = u * u * (3 - 2 * u)
            p = a[1:8] + (b[1:8] - a[1:8]) * u          # move xyz, rot xyz, scale
            M = rot("zrot", p[5]) @ rot("yrot", p[4]) @ rot("xrot", p[3]) * p[6]
            out.append((mask, M, C[sel][0].astype(float), p[0:3].copy()))
        return out

    def show_offsets():
        """Draw dragged / not-yet-saved objects where they're going."""
        xfs = [p[:4] for p in pending] + ([drag_xf()] if drag and drag["moved"] else []) + trk_xfs()
        key = b"".join(m.tobytes() + M.tobytes() + np.asarray(c).tobytes() + t.tobytes()
                       for m, M, c, t in xfs)
        if key == shown[0]:
            return
        shown[0] = key
        own_v = np.repeat(data["tri_obj"], 3)
        own_l = np.repeat(data["seg_obj"], 2)
        v, nrm = data["verts"].astype(float), data["normals"].astype(float)
        lv = data["lverts"].astype(float)
        Q = data.get("plane_quads")
        Q = Q.astype(float) if Q is not None and len(Q) else None
        for mask, M, c, t in xfs:
            m = np.append(mask, False)           # last row: owner -1 (grid etc.) never moves
            sv, sl = m[own_v], m[own_l]
            v[sv] = (v[sv] - c) @ M.T + c + t
            lv[sl] = (lv[sl] - c) @ M.T + c + t
            nn = nrm[sv] @ M.T
            nrm[sv] = nn / np.maximum(np.linalg.norm(nn, axis=1, keepdims=True), 1e-12)
            if Q is not None:
                sq = m[data["plane_obj"]]
                Q[sq] = (Q[sq] - c) @ M.T + c + t
        upload(v, nrm, data["colors"], lv, data["lcolors"])
        view[0] = dict(data, verts=v, lverts=lv, **({"plane_quads": Q} if Q is not None else {}))

    def drawn_pivot(k):
        """Object k's group middle where it's drawn now (after its not-yet-saved transforms)."""
        p = np.asarray(data["obj_pivot"][k], float)
        for mask, M, c, t, _tk in pending:
            if mask[k]:
                p = (p - c) @ M.T + c + t
        return p

    nav = [None]                             # orbit / pan of the view in progress (empty-space drag)
    fly = [None]                             # fly-to in progress: from, to, start time

    def eye_look():
        eye = np.array([float(v) for v in cam.curr_position])
        f = np.array([float(v) for v in cam.curr_lookat]) - eye
        return eye, f / max(np.linalg.norm(f), 1e-12)

    def start_nav(how, button, cx, cy):
        """Orbit about / pan at the point straight ahead: what's under the middle of the
        window, else level with the scene's middle."""
        eye, f = eye_look()
        _k, dist = pick(view[0] or data, eye, f, 0.002)
        if not np.isfinite(dist):
            dist = float(np.clip((data["center"] - eye) @ f, radius * 0.05, radius * 4))
        nav[0] = {"how": how, "button": button, "at": (cx, cy), "eye": eye, "f": f,
                  "pivot": eye + f * dist, "dist": dist}

    def turn_scale():
        """The move-scale keys also fine-tune turning, but x10 of a turn is just spinning: cap it."""
        return float(np.clip(spd[0], 0.01, 3.0))

    def do_nav():
        n = nav[0]
        if not win.is_pressed(n["button"]):
            nav[0] = None
            return
        cx, cy = win.get_cursor_pos()
        w, h = win.get_window_shape()
        dx, dy = (cx - n["at"][0]) * w, (cy - n["at"][1]) * h          # pixels, y up
        if n["how"] == "orbit":                  # right: turn the scene right; up: see it from lower
            az, el = angles(n["eye"] - n["pivot"])
            eye = n["pivot"] + n["dist"] * direction(az - dx * 0.006 * turn_scale(), np.clip(el - dy * 0.006 * turn_scale(), -1.55, 1.55))
            look = n["pivot"]
        else:                                    # pan: the point you grabbed stays under the mouse
            r = np.cross(n["f"], [0.0, 0.0, 1.0])
            r = r / np.linalg.norm(r) if np.linalg.norm(r) > 1e-9 else np.array([1.0, 0, 0])
            u = np.cross(r, n["f"])
            s = n["dist"] * 2 * np.tan(np.radians(fov[0]) / 2) / h
            shift = -(dx * r + dy * u) * s * spd[0]
            eye, look = n["eye"] + shift, n["pivot"] + shift
        cam.position(*eye)
        cam.lookat(*look)
        cam.up(0.0, 0.0, 1.0)

    walk = {"t": None, "mouse": None}

    focus = {"t": -9.0, "d": None}
    last_step = [0.0]                        # world units moved per frame (at 60 fps), for the HUD

    def focus_step():
        """Per-frame move step that follows how far away what you're looking at is (so close up
        it's fine, zoomed out it's quick); falls back to the scene's size. Re-measured ~4x/sec
        only while a move key is held - the ray test is too slow for every frame."""
        eye, f = eye_look()
        lo_s, hi_s = move_r[0] * 2e-4, move_r[0] * 0.05
        keys = any(win.is_pressed(k) for k in "wasdqe")
        now = time.perf_counter()
        if keys and now - focus["t"] > 0.25 and data is not None and "tri_obj" in data:
            focus["t"] = now
            try:
                _k, dd = pick(view[0] or data, eye, f, 0.002)
            except Exception:                        # noqa: BLE001 - keep flying on any pick problem
                dd = np.inf
            if not np.isfinite(dd):
                dd = float(np.linalg.norm(data["center"] - eye))
            focus["d"] = dd
        dd = focus["d"] if focus["d"] is not None else move_r[0]
        return float(np.clip(dd * 0.006, lo_s, hi_s))

    def walk_look(speed):
        """WASD QE move, right-drag look. Taichi's own track_user_inputs scales both by the
        frame time, so one slow frame (scene reload, another window starting) flung the view."""
        now = time.perf_counter()
        dt = min(now - walk["t"], 0.05) if walk["t"] is not None else 0.0
        walk["t"] = now
        eye, f = eye_look()
        side = np.cross([0.0, 0.0, 1.0], f)
        side = side / np.linalg.norm(side) if np.linalg.norm(side) > 1e-9 else np.array([0.0, 1.0, 0])
        step = speed * dt * 60.0
        mv = sum((s * v for k, s, v in (("w", 1, f), ("s", -1, f), ("a", 1, side), ("d", -1, side),
                                        ("e", 1, np.array([0.0, 0, 1])), ("q", -1, np.array([0.0, 0, 1])))
                  if win.is_pressed(k)), np.zeros(3))
        eye = eye + mv * step
        cur = win.get_cursor_pos()
        rmb = win.is_pressed(ti.ui.RMB)
        if rmb and walk["mouse"] is None:            # a right-drag that starts on the menu / HUD doesn't look
            walk["ui"] = on_ui(*cur)
        if rmb and walk["mouse"] is not None and not walk.get("ui"):
            az, el = angles(f)
            ts = turn_scale()
            f = direction(az - (cur[0] - walk["mouse"][0]) * 2.0 * ts,
                          np.clip(el + (cur[1] - walk["mouse"][1]) * 2.0 * ts, -1.55, 1.55))
        walk["mouse"] = cur if rmb else None
        cam.position(*eye)
        cam.lookat(*(eye + f))
        cam.up(0.0, 0.0, 1.0)

    def arrow_look():
        yaw = int(win.is_pressed(ti.ui.LEFT)) - int(win.is_pressed(ti.ui.RIGHT))
        pitch = int(win.is_pressed(ti.ui.UP)) - int(win.is_pressed(ti.ui.DOWN))
        if yaw or pitch:
            step = np.radians(1.2 * (3.0 if win.is_pressed(ti.ui.SHIFT) else 1.0) * turn_scale())
            eye, f = eye_look()
            az, el = angles(f)
            cam.lookat(*(eye + direction(az + yaw * step, np.clip(el + pitch * step, -1.55, 1.55))))
            cam.up(0.0, 0.0, 1.0)

    def fly_to(lo, hi):
        """Glide to frame the box lo..hi, keeping the viewing direction."""
        eye, f = eye_look()
        ctr = (lo + hi) / 2
        size = max(float(np.linalg.norm(hi - lo)) / 2, radius * 0.005)
        dist = size / np.tan(np.radians(fov[0]) / 2) * 1.3
        d0 = max(float((ctr - eye) @ f), dist * 0.1)
        fly[0] = (eye, eye + f * d0, ctr - f * dist, ctr, time.time())

    def do_fly():
        e0, l0, e1, l1, t0 = fly[0]
        s = min((time.time() - t0) / 0.5, 1.0)
        s = s * s * (3 - 2 * s)
        cam.position(*(e0 + (e1 - e0) * s))
        cam.lookat(*(l0 + (l1 - l0) * s))
        cam.up(0.0, 0.0, 1.0)
        if s >= 1:
            fly[0] = None

    def selected_box():
        """(lo, hi) around the selected objects as drawn, or None."""
        src = view[0] or data
        sel = np.append(data.get("obj_sel", np.zeros(0, bool)), False)
        if len(sel) < len(data["obj_iids"]) + 1:
            return None
        pts = [src["verts"].reshape(-1, 3, 3)[sel[data["tri_obj"]]].reshape(-1, 3),
               src["lverts"].reshape(-1, 2, 3)[sel[data["seg_obj"]]].reshape(-1, 3),
               np.asarray(data["obj_pivot"], float).reshape(-1, 3)[sel[:-1]]]    # points have no faces
        pts = np.concatenate(pts).astype(float)
        return (pts.min(0), pts.max(0)) if len(pts) else None

    def fit_all():
        fly_to(data["center"] - radius * 0.7, data["center"] + radius * 0.7)

    def draw_menu(g):
        def section(key, title):
            opened = key in menu["sections"]
            if g.button(f"{'-' if opened else '+'} {title}##sec_{key}"):
                menu["sections"] ^= {key}
            return opened
        if g.button("Swap to text menu  (hide this, raise viewer window)"):
            menu["show"] = False                 # 3D view clears; the Tk text menu comes to the front
            send("CMD viewer")                   # (bring it back with the Menu button, top-right, or Tab)
        if g.button("Render snapshot from here  (C)" + ("  - stops the path" if play[0] is not None else "")):
            snapshot_here()                       # freeze this exact view (even mid-playback) and render it
        l_name, l_sel = data.get("list_name", []), data.get("list_sel", [])
        chosen = [str(n) for n, s in zip(l_name, l_sel) if s]
        if section("selected", "Selected: " + (chosen[0] + (f" +{len(chosen) - 1}" if len(chosen) > 1 else "")
                                               if chosen else "nothing")):
            if not chosen:
                g.text("click an object (Shift adds)")
            else:
                for label, cmd in (("Properties - exact coords  (Enter)", "props"), ("Rename...", "rename"),
                                   ("Colors...", "colors"), ("Material / texture...", "material"),
                                   ("Twin...", "twin"), ("CSG combine / cut...", "csg"),
                                   ("Hollow...", "hollow"), ("Align (first clicked stays)...", "align"),
                                   ("Settle to Z=0", "settle"), ("Measure (1 = size, 2 = distance)", "measure"),
                                   ("Help on this  (H)", "help")):
                    if g.button(f"{label}##sel_{cmd}"):
                        send(f"CMD {cmd}")
        if section("tools", "Tools"):
            for key, name, letter in (("move", "Move", "M"), ("rotate", "Turn", "T"), ("scale", "Size", "B")):
                if g.button(f"{'>' if tool[0] == key else ' '} {name}  ({letter})##tool_{key}") and drag is None:
                    tool[0] = key
            snap[0] = g.checkbox("Snap  (G)", snap[0])
            for label, cmd in (("Properties - exact coords  (Enter)", "props"), ("Move by numbers...", "move_by"), ("Center to...", "move_to"),
                               ("Rotate by numbers...", "rotate"), ("Scale by numbers...", "scale")):
                if g.button(label):
                    send(f"CMD {cmd}")
        if section("edit", "Edit"):
            for label, line in (("Undo  (U or Ctrl+Z)", "KEY undo"), ("Redo  (Y or Ctrl+Y)", "KEY redo"),
                                ("Delete selected  (Del)", "KEY delete"), ("Select all", "CMD select_all"),
                                ("Select none", "CMD select_none"), ("Properties...", "CMD props"),
                                ("Group selected...", "CMD tag"), ("Ungroup", "CMD untag"),
                                ("Replicate...", "CMD replicate"),
                                ("Ring copy (around a pivot)...", "CMD ring"),
                                ("Move all by numbers (lift scene)...", "CMD move_all"),
                                ("Rescale world...", "CMD rescale_world"),
                                ("Undo last transform", "CMD undo_tf")):
                if g.button(label):
                    send(line)
        if section("scripts", "Scripts"):
            for label, cmd in (("Run script...", "run_script"), ("Replay", "replay"),
                               ("Keep script objects", "keep_script")):
                if g.button(label):
                    send(f"CMD {cmd}")
        if section("layers", "Layers"):
            hidden = {str(x) for x in data.get("layers_hidden", [])}
            for i, name in enumerate(data.get("layers", [])):
                name = str(name)
                shown = name not in hidden
                if g.checkbox(f"{name}##lyr{i}", shown) != shown:
                    send(f"CMD layer_show {i} {0 if shown else 1}")
            if g.button("Set selected to layer..."):
                send("CMD set_layer")
        if section("add", "Add"):
            for i, kind in enumerate(data.get("add_kinds", [])):
                if g.button(f"{kind}...##add{i}"):
                    send(f"CMD add {i}")
            if g.button("Prism beam (cast rainbow)##prism"):
                send("CMD prism")
        if section("view", "View"):
            if g.button("Fly to selected  (F)"):
                box = selected_box()
                if box is not None:
                    fly_to(*box)
            if g.button("Fit all"):
                fit_all()
            if g.button("Viewer's view  (R)"):
                to_view(data)
            grid = bool(data.get("grid_on", True))
            if g.checkbox("Grid", grid) != grid:
                send(f"CMD grid {0 if grid else 1}")
            for key, cmd in (("Scene objects", "show_scene"), ("Script objects", "show_script")):
                cur = bool(data.get(cmd, True))
                if g.checkbox(key, cur) != cur:
                    send(f"CMD {cmd} {0 if cur else 1}")
            changed = False
            on = g.checkbox("Slice plane  (section view / cut an object)", sec["on"])
            if on != sec["on"]:
                sec["on"], changed = on, True
                if on and len(data["verts"]):
                    sec["staged"] = []
                    box = selected_box()
                    sec["pt"] = (np.asarray(box[0], float) + np.asarray(box[1], float)) / 2 if box is not None                         else (data["verts"].min(0) + data["verts"].max(0)).astype(float) / 2
            if sec["on"] and sec["pt"] is not None:
                g.text("arrows slide the plane; grab a colored ring (the line itself) to turn it")
                lo, hi = data["verts"].min(0), data["verts"].max(0)
                for i, nm in enumerate("XYZ"):
                    p = g.slider_float(f"{nm} position##secp{i}", float(min(max(sec["pt"][i], lo[i]), hi[i])),
                                       float(lo[i]), float(hi[i]))
                    if abs(p - sec["pt"][i]) > 1e-9:
                        sec["pt"][i], changed = p, True
                for i, nm in enumerate("XYZ"):
                    a = g.slider_float(f"turn about {nm}##secr{i}", float(sec["rot"][i]), -180.0, 180.0)
                    if a != sec["rot"][i]:
                        rr = list(sec["rot"]); rr[i] = a
                        set_rot(rr)
                        changed = True
                for label, rot in (("Plane flat (cuts across Z)", (0, 0, 0)), ("Plane faces X", (0, 90, 0)),
                                   ("Plane faces Y", (-90, 0, 0))):
                    if g.button(label + "##secpre"):
                        set_rot(rot)
                        changed = True
                fl = g.checkbox("Cut away the other side", sec["flip"])
                if fl != sec["flip"]:
                    sec["flip"], changed = fl, True
                op = g.checkbox("Leave the cut OPEN (no flat cap)", sec["open"])
                if op != sec["open"]:
                    sec["open"] = op
                al = g.checkbox("Cut everything in the preview", sec["all"])
                if al != sec["all"]:
                    sec["all"] = al
                    sec_refresh()
                if g.button("Move plane to the selected object##secctr"):
                    box = selected_box()
                    if box is not None:
                        sec["pt"] = (np.asarray(box[0], float) + np.asarray(box[1], float)) / 2
                        sec_refresh()
                g.text("white arrow points to the half that goes")
                if g.button("Add this plane, set up another cut##secadd"):
                    sec["staged"].append((sec["pt"].copy(), sec_normal(), sec["flip"]))
                    changed = True
                if sec["staged"] and g.button(f"Drop the last added plane ({len(sec['staged'])})##secdrop"):
                    sec["staged"].pop()
                    changed = True
                if g.button("CUT the selected object here  (all planes, Ctrl+Z undoes)##seccut"):
                    planes = sec["staged"] + [(sec["pt"], sec_normal(), sec["flip"])]
                    send("CMD slice " + " ".join("%.6g %.6g %.6g %.6g %.6g %.6g %d" % (
                        p[0], p[1], p[2], n[0], n[1], n[2], 1 if f else 0) for p, n, f in planes)
                         + (" open" if sec["open"] else ""))
                    sec["staged"] = []
                    changed = True
            if g.button("QUICK CUT: selected object = scissors, poof##qcut"):
                send("CMD quickcut")
            if g.button("QUICK KEEP: trim to where the selected overlaps##qkeep"):
                send("CMD quickcut keep")
            if changed:
                sec_refresh()
            if n_path() and g.button("Stop camera path  (P)##path" if play[0] is not None
                                     else "Play camera path  (P)##path"):
                toggle_play()
        if section("camera", "Camera"):
            e, l = cam.curr_position, cam.curr_lookat
            g.text(f"Eye   {e[0]:.1f}  {e[1]:.1f}  {e[2]:.1f}")
            g.text(f"Look  {l[0]:.1f}  {l[1]:.1f}  {l[2]:.1f}")
            g.text(f"FOV   {fov[0]:.1f}")
            if g.button("Add camera key here  (new waypoint)"):
                send_cam()
                send("CMD add_cam_key")
            if g.button("Set selected key = this view"):
                send_cam()
                send("CMD set_cam_key")
            if g.button("Save this view as a snapshot..."):
                send_cam()
                send("CMD save_view")
            if g.button("Go to a saved view...  (then press R)"):
                send("CMD goto_view")
            if g.button("Open Camera Director"):
                send("CMD director")
        if section("director", "Director  (edit the shot here)"):
            g.text("drag the cone / cyan+ / light handles in 3D to aim")
            g.text("- path -")
            if g.button("+ Line move##dir"):
                send("CMD dir_line")
            if g.button("+ Arc move##dir"):
                send("CMD dir_arc")
            if g.button("Delete current move##dir"):
                send("CMD dir_del_move")
            if g.button("Steps in this move...##dir"):
                send("CMD dir_steps")
            if g.button("FPS (path sampling)...##dir"):
                send("CMD dir_fps")
            if g.button("Camera roll...##dir"):
                send("CMD dir_roll")
            if g.button("New shot from this view##dir"):
                send_cam()
                send("CMD dir_new_shot")
            g.text("- lights -")
            if g.button("+ Light##dir"):
                send("CMD dir_add_light")
            if g.button("Delete light##dir"):
                send("CMD dir_del_light")
            g.text("- render / export -")
            if g.button("Size  w x h...##dir"):
                send("CMD dir_size")
            if g.button("GIF playback fps...##dir"):
                send("CMD dir_giffps")
            if g.button("Render this frame##dir"):
                send_cam()
                send("CMD dir_render_frame")
            if g.button("Render movie (frames + GIF)##dir"):
                send("CMD dir_render_movie")
            if g.button("Stop movie##dir"):
                send("CMD dir_stop_movie")
            if g.button("Preview GIF##dir"):
                send("CMD dir_preview_gif")
            if g.button("Rebuild GIF (no re-render)##dir"):
                send("CMD dir_rebuild_gif")
            if g.button("Export POV animation##dir"):
                send("CMD dir_export")
            g.text("- project -")
            if g.button("Save project...##dir"):
                send("CMD dir_save")
            if g.button("Load project...##dir"):
                send("CMD dir_load")
        if section("file", "Scene file"):
            if g.button("Open scene...  (.csv)"):
                send("CMD open_scene")
            if g.button("Save scene as...  (.csv)"):
                send("CMD save_scene_as")
            if g.button("Import mesh...  (STL / OBJ)"):
                send("CMD importmesh")
            if g.button("Export mesh for printing...  (STL / OBJ)"):
                send("CMD exportmesh")
            g.text("edits autosave to scene3d.csv")
        if section("pov", "POV-Ray render"):
            if g.button(f"Quality: {data.get('pov_q', 'Draft')}  (click to switch)"):
                send("CMD pov_q")
            if g.button(f"Size: {data.get('pov_w', '640')} px..."):
                send("CMD pov_w")
            if g.button("Render now - from this view  (C)"):
                snapshot_here()
            if g.button("Save .pov file..."):
                send_cam()
                send("CMD save_pov")
            if g.button("Open POV GUI"):
                send_cam()
                send("CMD pov_gui")
        if section("lighting", "Lighting / global illumination"):
            rad = bool(data.get("rs_radiosity", False))
            if g.checkbox("Radiosity  (indirect bounce light)", rad) != rad:
                send(f"CMD rset radiosity {0 if rad else 1}")
            rq = str(data.get("rs_radq", "medium"))
            if g.button(f"  radiosity quality: {rq}  (click to cycle)"):
                order = ["low", "medium", "high"]
                nxt = order[(order.index(rq) + 1) % 3] if rq in order else "medium"
                send(f"CMD rset radq {nxt}")
            pho = bool(data.get("rs_photons", False))
            if g.checkbox("Photons  (caustics in glass / gems / metal)", pho) != pho:
                send(f"CMD rset photons {0 if pho else 1}")
            cnt = int(data.get("rs_photons_count", 20000))
            if g.button(f"  photon count: {cnt:,}  (click to cycle)"):
                opts = [10000, 20000, 50000, 100000, 250000]
                nxt = opts[(opts.index(cnt) + 1) % len(opts)] if cnt in opts else 20000
                send(f"CMD rset photons_count {nxt}")
            mt = int(data.get("rs_max_trace", 5))
            if g.button(f"  max trace level: {mt}  (click to raise)"):
                steps = [5, 8, 10, 12, 15, 20, 30]
                nxt = steps[(steps.index(mt) + 1) % len(steps)] if mt in steps else 10
                send(f"CMD rset max_trace {nxt}")
            fog = bool(data.get("rs_fog", False))
            if g.checkbox("Fog / mist  (atmosphere)", fog) != fog:
                send(f"CMD rset fog {0 if fog else 1}")
            ftp = str(data.get("rs_fog_type", "ground"))
            if g.button(f"  fog type: {ftp}  (click to toggle)"):
                send(f"CMD rset fog_type {'distance' if ftp == 'ground' else 'ground'}")
            fds = float(data.get("rs_fog_distance", 18.0))
            if g.button(f"  fog distance: {fds:g}  (click to cycle)"):
                opts = [6, 12, 18, 30, 60]
                i = min(range(len(opts)), key=lambda k: abs(opts[k] - fds))
                send(f"CMD rset fog_distance {opts[(i + 1) % len(opts)]}")
            g.text("fog height / turbulence / colour: full panel (F6)")
            sk = str(data.get("rs_sky", "off"))
            if g.button(f"Sky: {sk}  (click to cycle)"):
                order = list(SKY_MODES)
                if not str(data.get("rs_sky_path", "")):
                    order.remove("image")
                send(f"CMD rset sky {order[(order.index(sk) + 1) % len(order)] if sk in order else 'gradient'}")
            if sk != "off":
                g.text("sky colours / picture: full panel (F6)")
            g.text("on = richer light, slower render. Off for quick Draft previews.")
            if g.button("Render now with these  (F9)"):
                send_cam()
                send("CMD rset render")
            if g.button("Open full Lighting panel  (viewer, F6)"):
                send("CMD lighting")
        if section("lights", "Lights  (soft shadows / spots / fade)"):
            names = [str(x) for x in data.get("lights_name", [])]
            ints = list(data.get("lights_int", []))
            shad = list(data.get("lights_shadowless", []))
            area = list(data.get("lights_area", []))
            spot = list(data.get("lights_spot", []))
            fade = list(data.get("lights_fade", []))
            auto = bool(data.get("lights_auto", True))
            n = len(names)
            g.text("AUTO: default key + fill" if auto else f"{n} custom light(s)")
            if auto:
                g.text("edit a control below to take over the lighting")
            if n:
                li = int(menu.get("light_i", 0)) % n
                menu["light_i"] = li
                if g.button(f"light: {names[li]}  ({li + 1}/{n})  (click to cycle)"):
                    menu["light_i"] = (li + 1) % n
                g.text(f"  brightness {float(ints[li]):.2f}")
                if g.button("  brighter  +0.25"):
                    send(f"CMD lset {li} intensity {min(5.0, float(ints[li]) + 0.25):.2f}")
                if g.button("  dimmer  -0.25"):
                    send(f"CMD lset {li} intensity {max(0.0, float(ints[li]) - 0.25):.2f}")
                sh = bool(shad[li])
                if g.checkbox("  shadowless (pure fill)", sh) != sh:
                    send(f"CMD lset {li} shadowless {0 if sh else 1}")
                ar = bool(area[li])
                if g.checkbox("  soft shadows (area light)", ar) != ar:
                    send(f"CMD lset {li} area {0 if ar else 1}")
                sp = bool(spot[li])
                if g.checkbox("  spotlight cone (aims at target)", sp) != sp:
                    send(f"CMD lset {li} spot {0 if sp else 1}")
                fd = bool(fade[li])
                if g.checkbox("  distance fade", fd) != fd:
                    send(f"CMD lset {li} fade {0 if fd else 1}")
                if g.button("  remove this light"):
                    menu["light_i"] = max(0, li - 1)
                    send(f"CMD lset del {li}")
            if g.button("Add a light (at camera)"):
                send("CMD lset add")
            if g.button("Reset to auto key + fill"):
                menu["light_i"] = 0
                send("CMD lset reset")
            g.text("fine numbers (colour, size, cone angle) are in the viewer panel")
            if g.button("Render now with these  (F9)"):
                send_cam()
                send("CMD lset render")
            if g.button("Open full Lights panel  (viewer, F5)"):
                send("CMD lights")
        if section("windows", "Windows"):
            for label, cmd in (("Camera Director", "director"), ("Lathe tool", "lathe"),
                               ("Turtle Studio", "turtle_studio"),
                               ("Render POV-Ray", "render"), ("Viewer window", "viewer")):
                if g.button(label):
                    if cmd == "render":
                        send_cam()
                    send(f"CMD {cmd}")
        if section("help", "Help"):
            if g.button("Help on the selection  (H)"):
                send("CMD help")
            if g.button("Help contents (whole program)"):
                send("CMD help_menu")
            if g.button("About this preview window"):
                send("CMD help_taichi")
        if section("objects", "Objects"):
            fids, names = data.get("list_fids", []), data.get("list_folders", [])
            l_iid, l_fold = data.get("list_iid", []), data.get("list_fold", [])
            for fi, (fid, label) in enumerate(zip(fids, names)):
                fid = str(fid)
                opened = fid in menu["folders"]
                if g.button(f"{'-' if opened else '+'} {label}##f_{fid}"):
                    menu["folders"] ^= {fid}
                if opened:
                    for j in np.nonzero(l_fold == fi)[0]:
                        if g.button(f"   {'* ' if l_sel[j] else ''}{l_name[j]}##o_{l_iid[j]}"):
                            send(f"PICK {l_iid[j]} {'add' if win.is_pressed(ti.ui.SHIFT) else 'set'}")
        if g.button("Hide menu  (Tab)"):
            menu["show"] = False

    def toggle_play():
        play[0] = None if play[0] is not None else time.time()
        if play[0] is None:
            cam.up(0.0, 0.0, 1.0)

    frame = 0
    while win.running:
        if frame % 15 == 0:                  # ~4 times a second: has the viewer saved?
            try:
                t = os.path.getmtime(path)
            except OSError:
                t = stamp
            if t != stamp:
                d = load(path)
                if d is not None:
                    stamp, data = t, d
                    upload(d["verts"], d["normals"], d["colors"], d["lverts"], d["lcolors"])
                    shown[0] = view[0] = None
                    skey = np.asarray(d.get("obj_sel", [])).tobytes()
                    if skey != sec["selkey"]:                       # picked something else: the plane follows
                        sec["selkey"] = skey
                        sec["staged"] = []
                        box = selected_box() if sec["on"] and sec["pt"] is not None else None
                        if box is not None:
                            sec["pt"] = (np.asarray(box[0], float) + np.asarray(box[1], float)) / 2
                            upload(d["verts"], d["normals"], d["colors"], d["lverts"], d["lcolors"])
                    done = int(d.get("moves_done", 0))
                    if sent[0] is None:
                        sent[0] = done
                    pending[:] = [p for p in pending if p[4] > done]   # the viewer has these now
                    if drag and len(drag["mask"]) != len(d["obj_iids"]):
                        drag = None                                    # scene changed under the drag
                    radius = float(d["radius"])
                    move_r[0] = float(d.get("move_radius", radius))
                    cam.z_near(radius * 1e-4)
                    cam.z_far(radius * 20)
                    if int(d["cam_id"]) != cam_id:     # viewer asked to jump to its view
                        cam_id = int(d["cam_id"])
                        if resume is not None:         # (reopened after a crash: where it was)
                            set_cam(resume)
                            resume = None
                        else:
                            to_view(d)
                    pid = int(d.get("play_id", 0))
                    if (play_id is None and bool(d.get("start_play", False))) or \
                            (play_id is not None and pid != play_id):
                        play[0] = time.time() if n_path() else None   # director: "Play in Taichi"
                    play_id = pid
        frame += 1

        if _del_edge() and drag is None:                  # the Delete key (GGUI never reports it)
            print("KEY delete", flush=True)
        for e in win.get_events(ti.ui.PRESS):
            if e.key in (",", ".", "/"):                  # fly speed: slower / faster / reset
                spd[0] = 1.0 if e.key == "/" else float(np.clip(spd[0] * (0.1 if e.key == "," else 10.0), 1e-4, 1e4))
            elif e.key == "p" and n_path():                 # (re)play the camera path
                toggle_play()
            elif e.key == "r" and data is not None:
                play[0] = fly[0] = None
                to_view(data)
            elif e.key == "c":                            # render a still from exactly this view
                snapshot_here()                           #   (freezes the path first if it's playing)
            elif e.key == "f" and data is not None and "tri_obj" in data:
                box = selected_box()
                if box is not None:
                    fly_to(*box)
            elif e.key == ti.ui.TAB:
                menu["show"] = not menu["show"]
            elif e.key in ("F1", "?", "h"):               # best-effort: GGUI rarely reports F-keys
                print("CMD help", flush=True)
            elif e.key in ("m", "t", "b") and drag is None:
                tool[0] = {"m": "move", "t": "rotate", "b": "scale"}[e.key]
            elif e.key == "g":
                snap[0] = not snap[0]
            elif e.key == "n":
                labels[0] = not labels[0]
            elif e.key == ti.ui.RETURN and drag is None:
                send("CMD props")
            elif e.key in ("u", "y") and not win.is_pressed(ti.ui.CTRL) and drag is None:
                # plain U / Y: Taichi's own ImGui asserts (and kills this window) on some Ctrl+key presses
                print(f"KEY {'redo' if e.key == 'y' else 'undo'}", flush=True)
            elif e.key in ("z", "y") and win.is_pressed(ti.ui.CTRL) and drag is None:
                redo = e.key == "y" or win.is_pressed(ti.ui.SHIFT)
                print(f"KEY {'redo' if redo else 'undo'}", flush=True)
            elif e.key in (ti.ui.BACKSPACE, "Delete") and drag is None:
                print("KEY delete", flush=True)
            elif e.key == ti.ui.MMB and data is not None and "tri_obj" in data and drag is None:
                cx, cy = win.get_cursor_pos()
                if not on_ui(cx, cy):
                    play[0] = fly[0] = None
                    start_nav("pan", ti.ui.MMB, cx, cy)
            elif e.key == ti.ui.LMB and data is not None and "tri_obj" in data:
                cx, cy = win.get_cursor_pos()
                if on_ui(cx, cy):                         # the HUD box / the menu's buttons
                    continue
                o, d, px = ray(cx, cy)
                if sec["on"] and sec["pt"] is not None and sec["gz"] is None and drag is None:
                    _gv, _gc, tips = gizmo_pts()
                    A = np.repeat(sec["pt"][None], 3, 0)
                    hit = ray_segs(o, d, A, tips, px * 16)       # anywhere along an arrow
                    ok = np.isfinite(hit)
                    if ok.any():
                        j = int(np.argmin(hit))
                        e_ = np.eye(3)[j]
                        sec["gz"] = {"ax": j, "c0": sec["pt"].copy(), "t0": axis_param(sec["pt"], e_, o, d)}
                        continue
                    ra, rb, rw = ring_segs()
                    rh = ray_segs(o, d, ra, rb, px * 12)               # then the turn rings
                    if np.isfinite(rh).any():
                        i = int(rw[int(np.argmin(rh))])
                        e_, u_, w_ = ring_basis(i)
                        p = plane_hit(o, d, sec["pt"], e_)
                        if p is not None:
                            q = p - sec["pt"]
                            sec["ring"] = {"i": i, "R0": sec["R"].copy(), "a0": math.atan2(q @ w_, q @ u_)}
                            continue
                hk = pick_handle(data.get("dir_hpts"), o, d, px * 9)   # a director handle first
                if hk >= 0 and drag is None:
                    hp = data["dir_hpts"][hk].astype(float)
                    hdrag = {"tag": str(data["dir_htag"][hk]), "p0": hp, "pos": hp.copy(),
                             "raw": np.zeros(3), "at": (cx, cy), "moved": False}
                    print(f"[grab handle] {hdrag['tag']}", file=sys.stderr, flush=True)
                    continue
                if pending:
                    show_offsets()                       # make sure view[0] matches what's drawn
                k, dist = pick(view[0] or data, o, d, px * 5)
                iid = str(data["obj_iids"][k]) if k >= 0 else None
                print(f"[click] {cx:.3f},{cy:.3f} -> {iid} ({tool[0]})", file=sys.stderr, flush=True)
                if test:
                    print(f"cursor {cx:.4f} {cy:.4f} -> {iid}")
                if iid:
                    print(f"PICK {iid} {'add' if win.is_pressed(ti.ui.SHIFT) else 'set'}", flush=True)
                    grp = int(data["obj_move"][k]) if "obj_move" in data else -1
                    if grp >= 0:                              # hold and drag to move / turn / size it
                        drag = {"k": k, "mask": data["obj_move"] == grp, "p0": o + d * dist,
                                "raw": np.zeros(3), "delta": np.zeros(3), "amt": 0.0,
                                "op": tool[0], "pivot": drawn_pivot(k),
                                "at": (cx, cy), "moved": False}
                elif not win.is_pressed(ti.ui.SHIFT):        # empty space: orbit (Ctrl: pan) the view
                    play[0] = fly[0] = None
                    start_nav("pan" if win.is_pressed(ti.ui.CTRL) else "orbit", ti.ui.LMB, cx, cy)

        if sec["ring"] is not None:                           # turning the slice plane
            if not win.is_pressed(ti.ui.LMB):
                sec["ring"] = None
            else:
                cx, cy = win.get_cursor_pos()
                o, d, _px = ray(cx, cy)
                rg = sec["ring"]
                e_, u_, w_ = ring_basis(rg["i"])
                p = plane_hit(o, d, sec["pt"], e_)
                if p is not None:
                    q = p - sec["pt"]
                    ang = math.atan2(q @ w_, q @ u_) - rg["a0"]
                    sec["R"] = axis_rot(e_, ang) @ rg["R0"]
                    sync_rot()
                    sec_refresh()
        if sec["gz"] is not None:                             # dragging a slice-plane arrow
            if not win.is_pressed(ti.ui.LMB):
                sec["gz"] = None
            else:
                cx, cy = win.get_cursor_pos()
                o, d, _px = ray(cx, cy)
                gz = sec["gz"]
                e_ = np.eye(3)[gz["ax"]]
                t = axis_param(gz["c0"], e_, o, d)
                if t is not None and gz["t0"] is not None:
                    new = gz["c0"] + e_ * (t - gz["t0"])
                    if np.linalg.norm(new - sec["pt"]) > 1e-9:
                        sec["pt"] = new
                        sec_refresh()

        if hdrag is not None:
            cx, cy = win.get_cursor_pos()
            if not win.is_pressed(ti.ui.LMB):                 # let go: write the handle back to the shot
                if hdrag["moved"]:
                    p = np.round(hdrag["pos"], 4)
                    print(f"[dh {frame}] release-write {hdrag['tag']}", file=sys.stderr, flush=True)
                    send("CMD dir_set %s %.6g %.6g %.6g" % (hdrag["tag"], p[0], p[1], p[2]))
                hdrag = None
            else:
                w, h = win.get_window_shape()
                if not hdrag["moved"] and \
                        abs(cx - hdrag["at"][0]) * w + abs(cy - hdrag["at"][1]) * h > 4:
                    hdrag["moved"] = True
                ctrl = win.is_pressed(ti.ui.CTRL)
                print(f"[dh {frame}] move-ray {hdrag['tag']} ctrl={ctrl}", file=sys.stderr, flush=True)
                o, d, _px = ray(cx, cy)
                if ctrl:                                      # Ctrl: up / down, on a wall facing you
                    n = np.array([d[0], d[1], 0.0])
                    n = n / np.linalg.norm(n) if np.linalg.norm(n) > 1e-6 else np.array([1.0, 0, 0])
                else:                                         # flat across the floor
                    n = np.array([0.0, 0.0, 1.0])
                p0 = hdrag["p0"] + hdrag["raw"]               # switching Ctrl mid-drag keeps going smoothly
                hit = plane_hit(o, d, p0, n)
                if hit is not None and np.linalg.norm(hit - p0) < radius * 8:
                    step = hit - p0
                    step[:2] = (0.0, 0.0) if ctrl else step[:2]
                    step[2] = step[2] if ctrl else 0.0
                    hdrag["raw"] = hdrag["raw"] + step
                g = float(data.get("snap", 0)) if data is not None else 0.0
                raw = hdrag["raw"]
                hdrag["pos"] = hdrag["p0"] + (np.round(raw / g) * g if snap[0] and g > 0 else raw)
                print(f"[dh {frame}] move-pos {hdrag['pos']}", file=sys.stderr, flush=True)

        hover = None                                          # the handle the cursor is over (when not dragging)
        if hdrag is None and data is not None and len(data.get("dir_hpts", [])):
            hx, hy = win.get_cursor_pos()
            if not on_ui(hx, hy):
                ho, hd, hpx = ray(hx, hy)
                hhk = pick_handle(data.get("dir_hpts"), ho, hd, hpx * 12)
                if hhk >= 0:
                    hover = (str(data["dir_htag"][hhk]), data["dir_hpts"][hhk].astype(float))

        mark = None                                           # bright marker: where a drag is going, or what's hovered
        if hdrag is not None and hdrag["moved"]:
            mark = (handle_role(hdrag["tag"]), hdrag["pos"])
        elif hover is not None:
            mark = (handle_role(hover[0]), hover[1])
        if mark is not None:
            role, p = mark
            r = radius * 0.03
            col = HCOL.get(role, (1.0, 1.0, 1.0))
            vv, cc = [], []
            for off in (np.array([r, 0, 0.0]), np.array([0, r, 0.0]), np.array([0, 0, r]),
                        np.array([r, r, r]) / 1.7, np.array([r, -r, r]) / 1.7,
                        np.array([-r, r, r]) / 1.7, np.array([-r, -r, r]) / 1.7):
                vv += [p - off, p + off]; cc += [col, col]
            if hdrag is not None:
                print(f"[dh {frame}] mark-load n={len(vv)}", file=sys.stderr, flush=True)
            hmark.load(np.array(vv, np.float32), np.array(cc, np.float32))
        else:
            hmark.n = 0

        if drag is not None:
            cx, cy = win.get_cursor_pos()
            if not win.is_pressed(ti.ui.LMB):                 # let go: tell the viewer
                iid, op = data["obj_iids"][drag["k"]], drag["op"]
                msg = None
                if drag["moved"] and op == "move":
                    drag["delta"] = dv = np.round(drag["delta"], 3)
                    if np.any(dv):
                        msg = f"XF {iid} move {dv[0]:g} {dv[1]:g} {dv[2]:g}"
                elif drag["moved"] and op in AXES:
                    drag["amt"] = round(drag["amt"], 3)
                    if drag["amt"]:
                        msg = f"XF {iid} {op} {drag['amt']:g}"
                elif drag["moved"] and op == "scale":
                    drag["amt"] = round(drag["amt"], 4)
                    if drag["amt"] != 1:
                        msg = f"XF {iid} scale {drag['amt']:g}"
                print(f"[release] {op} moved={drag['moved']} -> {msg or 'nothing (no change)'}",
                      file=sys.stderr, flush=True)
                if msg:
                    sent[0] = (sent[0] or 0) + 1
                    pending.append(drag_xf() + (sent[0],))
                    print(msg, flush=True)
                drag = None
            else:
                w, h = win.get_window_shape()
                px_x, px_y = (cx - drag["at"][0]) * w, (cy - drag["at"][1]) * h   # y up
                ctrl = win.is_pressed(ti.ui.CTRL)
                if not drag["moved"] and abs(px_x) + abs(px_y) > 4:
                    drag["moved"] = True
                    if drag["op"] == "rotate":                # pick the axis once, as the drag starts
                        drag["sign"] = 1.0
                        if ctrl:                              # tip about the world axis across the screen
                            eye = np.array([float(v) for v in cam.curr_position])
                            f = np.array([float(v) for v in cam.curr_lookat]) - eye
                            r = np.cross(f, [0.0, 0.0, 1.0])
                            drag["op"] = "xrot" if abs(r[0]) >= abs(r[1]) else "yrot"
                            drag["sign"] = -np.sign(r[0] if drag["op"] == "xrot" else r[1]) or 1.0
                        else:
                            drag["op"] = "zrot"
                    elif drag["op"] == "scale":
                        drag["amt"] = 1.0
                if drag["moved"] and drag["op"] == "move":
                    o, d, _px = ray(cx, cy)
                    if ctrl:                                  # Ctrl: up / down, on a wall facing you
                        n = np.array([d[0], d[1], 0.0])
                        n = n / np.linalg.norm(n) if np.linalg.norm(n) > 1e-6 else np.array([1.0, 0, 0])
                    else:                                     # flat across the floor
                        n = np.array([0.0, 0.0, 1.0])
                    p0 = drag["p0"] + drag["raw"]             # (switching Ctrl mid-drag keeps going smoothly)
                    hit = plane_hit(o, d, p0, n)
                    if hit is not None and np.linalg.norm(hit - p0) < radius * 4:
                        step = hit - p0
                        if not ctrl:
                            step[2] = 0.0
                        else:
                            step[:2] = 0.0
                        drag["raw"] = drag["raw"] + step
                    g = float(data.get("snap", 0))
                    drag["delta"] = np.round(drag["raw"] / g) * g if snap[0] and g > 0 else drag["raw"].copy()
                elif drag["moved"] and drag["op"] == "zrot":  # sideways: clockwise from above to the right
                    a = -px_x * 0.5
                    drag["amt"] = round(a / 15) * 15.0 if snap[0] else a
                elif drag["moved"] and drag["op"] in ("xrot", "yrot"):   # up: top tips away from you
                    a = px_y * 0.5 * drag["sign"]
                    drag["amt"] = round(a / 15) * 15.0 if snap[0] else a
                elif drag["moved"] and drag["op"] == "scale":   # up bigger, down smaller
                    f = float(np.exp(px_y * 0.005))
                    drag["amt"] = max(round(f, 1), 0.1) if snap[0] else f
        if play[0] is not None:
            i = int((time.time() - play[0]) * float(data["path_fps"]))
            if i >= n_path():
                play[0] = None
                i = n_path() - 1
            path_frame(i)
            trk_t[0] = i / float(data["path_fps"]) if play[0] is not None else None   # objects play along; rest when done
            if "tri_obj" in data and (pending or drag or shown[0] is not None or trk_t[0] is not None):
                show_offsets()
            if play[0] is None:
                cam.up(0.0, 0.0, 1.0)                     # done: free flying again from the last frame
        else:
            trk_t[0] = None
            if data is not None and "tri_obj" in data and (pending or drag or shown[0] is not None):
                show_offsets()
            fast = 5.0 if win.is_pressed(ti.ui.SHIFT) else 1.0
            last_step[0] = focus_step() * fast * spd[0]
            walk_look(last_step[0])
            if nav[0] is not None:
                do_nav()
            elif fly[0] is not None:
                do_fly()
            else:
                arrow_look()
        if frame % 30 == 0:                               # for --resume after a crash
            save_cam()

        scene.set_camera(cam)
        scene.ambient_light((0.35, 0.35, 0.35))
        pos = cam.curr_position
        scene.point_light(pos=(float(pos[0]), float(pos[1]), float(pos[2])), color=(0.75, 0.75, 0.75))
        sun = (data["center"] + np.array([0.6, -0.4, 1.0]) * radius * 4) if data is not None else (0, 0, 1)
        scene.point_light(pos=tuple(float(v) for v in sun), color=(0.45, 0.45, 0.45))
        if tris.n:
            v, nrm, col = tris.fields
            scene.mesh(v, normals=nrm, per_vertex_color=col, two_sided=True, vertex_count=tris.n)
        if update_shadows():
            scene.mesh(sh_pos, indices=sh_ind, normals=sh_nrm, per_vertex_color=sh_col, two_sided=True)
        if lines.n:
            lv, lc = lines.fields
            scene.lines(lv, width=2, per_vertex_color=lc, vertex_count=lines.n)
        if hmark.n:
            hv, hc = hmark.fields
            scene.lines(hv, width=4, per_vertex_color=hc, vertex_count=hmark.n)
        if sec["on"] and sec["pt"] is not None:
            gv_, gc_, _t = gizmo_pts()
            giz.load(gv_, gc_)
            gv, gc = giz.fields
            scene.lines(gv, width=4, per_vertex_color=gc, vertex_count=giz.n)
        canvas.set_background_color((0.11, 0.12, 0.14))
        smode = SKY_MODES.get(str(data.get("rs_sky", "off")), 0) if data is not None else 0
        if smode == 5 and not sky_load_image(str(data.get("rs_sky_path", ""))):
            smode = 1                                         # unreadable picture: plain gradient
        if smode:
            ww, wh = win.get_window_shape()
            ep = np.array([float(v) for v in cam.curr_position])
            sf = np.array([float(v) for v in cam.curr_lookat]) - ep
            sf /= np.linalg.norm(sf) + 1e-12
            sr = np.cross(sf, [float(v) for v in cam.curr_up])
            sr /= np.linalg.norm(sr) + 1e-12
            su = np.cross(sr, sf)
            sky_r = float(radius) * 10.0                      # inside the far plane (radius * 20)
            sky_frame(smode, *ep.tolist(), *sf.tolist(), *sr.tolist(), *su.tolist(),
                      float(np.tan(np.radians(fov[0]) / 2)), float(ww) / max(float(wh), 1.0), sky_r,
                      *_hex(data.get("rs_sky_top"), "#2a5fb0"), *_hex(data.get("rs_sky_horizon"), "#bcd6f0"),
                      float(data.get("rs_sky_rotate", 0.0)))
            scene.mesh(sky_pos, indices=sky_ind, normals=sky_nrm, per_vertex_color=sky_col, two_sided=True)
        if hdrag is not None:
            print(f"[dh {frame}] submit begin hmark.n={hmark.n}", file=sys.stderr, flush=True)
        canvas.scene(scene)
        if hdrag is not None:
            print(f"[dh {frame}] submit ok", file=sys.stderr, flush=True)
        tip = None                                               # one name tag, pinned on the handle you point at / drag
        if hdrag is not None and hdrag["moved"]:
            tip = (hdrag["tag"], hdrag["pos"])
        elif hover is not None:
            tip = (hover[0], hover[1])
        if data is not None and labels[0] and tip is not None:
            sp = project(tip[1])
            if sp is not None and 0.0 < sp[0] < 1.0 and 0.0 < sp[1] < 1.0:
                lx = min(max(sp[0] + 0.010, 0.0), 0.84)
                ly = min(max((1.0 - sp[1]) - 0.015, 0.0), 0.95)  # GGUI window y runs top-down
                with gui.sub_window(handle_short(str(tip[0])), lx, ly, 0.16, 0.04):
                    pass
        with gui.sub_window("preview", 0.01, 0.01, 0.52, 0.15) as g:
            g.text(f"{tris.n // 3:,} triangles   GPU: {ARCH}")
            g.text("right-drag / arrows look | WASD QE move | left-drag empty: orbit (Ctrl / middle: pan)")
            g.text(f"Shift fast | , /10  . x10  / reset (move scale x{spd[0]:g} = {last_step[0]:.4g} units/frame) | F fly to selected | R viewer's view | Tab menu")
            if data is not None and len(data.get("dir_hpts", [])):
                g.text("DIRECTOR:  cone = a camera  |  cyan +  = its LOOK-AT (the spot it's aimed at, floats in mid-air)")
                g.text("green cone = move START  |  red cone = move END  |  orange line = flight path  |  burst = light")
                g.text("point at a handle to see its name (N toggles)  |  drag any handle to move it (Ctrl = up/down)")
                if hover is not None and not (hdrag and hdrag["moved"]):
                    g.text(f">> {handle_label(hover[0])}  -  click-drag to move")
            sn = f"snap ON (move {float(data.get('snap', 0)):g})" if snap[0] and data is not None else "snap off"
            if hdrag and hdrag["moved"]:
                p = hdrag["pos"]
                g.text(f"moving {handle_label(hdrag['tag'])}")
                g.text(f"   -> {p[0]:.3f}, {p[1]:.3f}, {p[2]:.3f}   (Ctrl: up / down)   {sn}")
            elif drag and drag["moved"] and drag["op"] == "move":
                dv = drag["delta"]
                g.text(f"moving {dv[0]:.3f}, {dv[1]:.3f}, {dv[2]:.3f}   (Ctrl: up / down)   {sn}")
            elif drag and drag["moved"] and drag["op"] in AXES:
                g.text(f"{drag['op']} {drag['amt']:.1f} deg about the group center   {sn}")
            elif drag and drag["moved"] and drag["op"] == "scale":
                g.text(f"scale x{drag['amt']:.3f} about the group center (drag up / down)   {sn}")
            else:
                hint = {"move": "move (Ctrl: up/down)", "rotate": "rotate Z (Ctrl: tip X/Y)",
                        "scale": "scale (up / down)"}[tool[0]]
                g.text(f"tool M/T/B: {hint} | G {sn}")
            if play[0] is not None:
                i = min(int((time.time() - play[0]) * float(data["path_fps"])), n_path() - 1)
                g.text(f"camera path: frame {i + 1} / {n_path()}   (P stop)")
            elif n_path():
                g.text(f"camera path: {n_path()} frames (orange)   P play")
        if menu["show"] and data is not None:
            with gui.sub_window("menu", MENU_X, 0.0, 1 - MENU_X, 1.0) as g:
                draw_menu(g)
        elif data is not None:                            # hidden: keep a way back by mouse
            with gui.sub_window("menu ", 1 - MENU_BTN[0], 0.0, MENU_BTN[0], MENU_BTN[1]) as g:
                if g.button("Menu  (Tab)"):
                    menu["show"] = True
        if test and data is not None and frame == 90:
            self_test(win, data, ray)
        win.show()


def self_test(win, data, ray):
    """Pick a grid of window points (triangles only) and check hit / no-hit against the pixels:
    tells whether the ray math (fov, aspect, y direction) matches what Taichi draws."""
    img = win.get_image_buffer_as_numpy()               # (w, h, 4)
    w, h = img.shape[:2]
    bg = np.array([0.11, 0.12, 0.14])
    V = data["verts"].reshape(-1, 3, 3).astype(float)
    C = data["colors"][::3].astype(float)

    def chroma(c):
        return c / (c.sum() + 1e-6)
    agree = {"y up": 0, "y down": 0}
    n = 0
    for gx in np.linspace(0.47, 0.97, 24):
        for gy in np.linspace(0.03, 0.83, 16):
            o, d, _ = ray(gx, gy)
            t = ray_tris(o, d, V)
            i = int(np.argmin(t))
            x = min(int(gx * w), w - 1)
            for name, y in (("y up", int(gy * h)), ("y down", int((1 - gy) * h))):
                px = img[x, min(max(y, 0), h - 1), :3].astype(float)
                if not np.isfinite(t[i]):
                    ok = np.abs(px - bg).max() < 0.02 or px.max() - px.min() < 0.03   # background / grey grid
                else:
                    ok = np.abs(chroma(px) - chroma(C[i])).max() < 0.04
                agree[name] += bool(ok)
            n += 1
    print(f"self-test {n} points  agree: " + "  ".join(f"{k} {v}/{n}" for k, v in agree.items()), flush=True)


if __name__ == "__main__":
    main()
