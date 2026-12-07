"""turtle_view.py - the 3D view inside the Turtle Studio: orbit / pan / zoom on a plain Tk canvas.

Orthographic camera, Z up.  Mouse:  drag = rotate, right- or middle-drag (or Shift+drag) = pan,
wheel = zoom, click = goto, Shift+click = jump without drawing, right-click = `onscreenclick`.
A click lands on the WORK PLANE through the turtle (the grid shows it): the XY floor at the
turtle's height when you look down on it, or the upright XZ / YZ plane in a front / side view.
"""
import math
import struct
import tkinter as tk
import zlib

import numpy as np

PRESETS = {"top": (-90.0, 90.0), "front": (-90.0, 0.0), "side": (0.0, 0.0), "iso": (-60.0, 30.0)}
MAX_STILL = 60000     # triangles drawn when the view is still
MAX_MOVING = 8000     # ... and while dragging, so rotating stays usable
DRAG_PX = 4           # the mouse must move this far before a click counts as a drag
BG = "#1e2127"
AXIS_COLORS = ("#e06c75", "#98c379", "#61afef")
PLANE_NAMES = {0: ("YZ", "x"), 1: ("XZ", "y"), 2: ("XY", "z")}


class OrbitCamera:
    """az = which side we look from (about Z), el = how far above (both in degrees)."""

    def __init__(self):
        self.az, self.el = PRESETS["iso"]
        self.scale = 20.0                    # pixels per unit
        self.center = np.zeros(3)            # the point at the middle of the view
        self.auto = True                     # keep everything framed until the user pans / zooms

    def basis(self):
        """(right, up, toward the eye) unit vectors."""
        a, e = math.radians(self.az), math.radians(self.el)
        ca, sa, ce, se = math.cos(a), math.sin(a), math.cos(e), math.sin(e)
        return (np.array([-sa, ca, 0.0]), np.array([-se * ca, -se * sa, ce]), np.array([ce * ca, ce * sa, se]))

    def project(self, P, W, H):
        """World points (...,3) -> screen xy (...,2) and depth (bigger = nearer)."""
        r, u, d = self.basis()
        Q = np.asarray(P, float) - self.center
        xy = np.stack([W / 2.0 + (Q @ r) * self.scale, H / 2.0 - (Q @ u) * self.scale], axis=-1)
        return xy, Q @ d

    def work_axis(self):
        """The axis (0 x, 1 y, 2 z) that clicks hold fixed."""
        d = self.basis()[2]
        if abs(d[2]) >= 0.34:                # looking down (or up) by 20 degrees or more
            return 2
        return 0 if abs(d[0]) > abs(d[1]) else 1

    def unproject(self, sx, sy, W, H, axis, value):
        """The world point under screen (sx, sy) on the plane  coordinate[axis] == value."""
        r, u, d = self.basis()
        P = self.center + r * ((sx - W / 2.0) / self.scale) - u * ((sy - H / 2.0) / self.scale)
        P = P + d * ((value - P[axis]) / d[axis])
        P[axis] = value
        return P

    def rotate(self, daz, del_):
        self.az = (self.az + daz + 180.0) % 360.0 - 180.0
        self.el = max(-90.0, min(90.0, self.el + del_))

    def pan(self, dx, dy):
        """Slide the picture by (dx, dy) screen pixels."""
        r, u, _d = self.basis()
        self.center = self.center - r * (dx / self.scale) + u * (dy / self.scale)
        self.auto = False

    def zoom(self, factor, sx, sy, W, H):
        """Zoom about the screen point (sx, sy), which stays put."""
        r, u, _d = self.basis()
        old = self.scale
        self.scale = max(0.01, min(5000.0, old * factor))
        self.center = self.center + (r * (sx - W / 2.0) - u * (sy - H / 2.0)) * (1.0 / old - 1.0 / self.scale)
        self.auto = False

    def fit(self, points, W, H):
        """Frame the given points (the same size whichever way you then rotate)."""
        P = np.asarray(points, float).reshape(-1, 3)
        lo, hi = P.min(axis=0), P.max(axis=0)
        self.center = (lo + hi) / 2.0
        radius = max(float(np.linalg.norm(hi - lo)) / 2.0 * 1.1, 10.0)
        self.scale = max(min(W, H), 50) / 2.0 / radius


def nice_step(span):
    """A grid spacing of 1, 2 or 5 times a power of ten, about span / 8."""
    raw = max(span, 1e-6) / 8.0
    base = 10.0 ** math.floor(math.log10(raw))
    for m in (1, 2, 5, 10):
        if raw <= m * base:
            return m * base
    return 10 * base


def tidy(v):
    """A coordinate as LOGO text (no exponents for the tiny leftovers of the projection)."""
    v = round(float(v), 3) + 0.0
    return f"{v:.7g}"


def raster(xy, depth, rgb, W, H):
    """Z-buffer the triangles into an RGBA picture (H,W,4), clear where nothing is.

    xy (T,3,2) screen points, depth (T,3) bigger = nearer, rgb (T,3).  Every pixel takes the
    nearest face, so large faces can't paint over each other the way whole-triangle sorting did.
    """
    img = np.zeros((W * H, 4), np.uint8)
    zbuf = np.full(W * H, -np.inf)
    x, y = xy[..., 0], xy[..., 1]
    # twice the signed screen area; edge-on triangles cover nothing
    area = (x[:, 1] - x[:, 0]) * (y[:, 2] - y[:, 0]) - (x[:, 2] - x[:, 0]) * (y[:, 1] - y[:, 0])
    ok = np.abs(area) > 1e-9
    x, y, z, rgb, area = x[ok], y[ok], depth[ok], rgb[ok], area[ok]
    # edge functions A*x + B*y + C = distance in pixels from that edge, positive inside
    x1, y1 = np.roll(x, -1, axis=1), np.roll(y, -1, axis=1)
    A, B = y - y1, x1 - x
    C = x * y1 - x1 * y
    k = np.sign(area)[:, None] / np.maximum(np.hypot(A, B), 1e-12)
    A, B, C = A * k, B * k, C * k
    # depth as a plane over the screen
    dz1, dz2 = z[:, 1] - z[:, 0], z[:, 2] - z[:, 0]
    za = (dz1 * (y[:, 2] - y[:, 0]) - dz2 * (y[:, 1] - y[:, 0])) / area
    zb = (dz2 * (x[:, 1] - x[:, 0]) - dz1 * (x[:, 2] - x[:, 0])) / area
    zc = z[:, 0] - za * x[:, 0] - zb * y[:, 0]
    zlo, zhi = z.min(axis=1), z.max(axis=1)
    # one entry per (triangle, pixel row), cut down to the columns that row really covers: long
    # thin pen tubes would be very slow if their whole bounding box were tested
    j0 = np.clip(np.floor(y.min(axis=1) - 0.5), 0, H).astype(int)
    j1 = np.clip(np.ceil(y.max(axis=1) + 0.5), 0, H).astype(int)
    rows = np.maximum(j1 - j0, 0)
    t = np.repeat(np.arange(len(rows)), rows)
    py = j0[t] + np.arange(len(t)) - np.repeat(np.cumsum(rows) - rows, rows)
    left, right = np.floor(x.min(axis=1))[t], np.ceil(x.max(axis=1))[t]
    for e in range(3):                               # 0.4 px slack closes hairline seams
        a = A[t, e]
        need = -0.4 - B[t, e] * (py + 0.5) - C[t, e]             # inside where a * x >= need
        with np.errstate(divide="ignore", invalid="ignore"):
            at = need / a
        left = np.where(a > 1e-12, np.maximum(left, at), left)
        right = np.where(a < -1e-12, np.minimum(right, at), right)
        right = np.where((np.abs(a) <= 1e-12) & (need > 0), left - 1.0, right)
    i0 = np.clip(np.ceil(left - 0.5), 0, W).astype(int)          # pixel centres in [left, right]
    i1 = np.clip(np.floor(right - 0.5) + 1, 0, W).astype(int)
    keep = i1 > i0
    t, py, i0, wide = t[keep], py[keep], i0[keep], (i1 - i0)[keep]
    total = np.cumsum(wide)
    start = 0
    while start < len(t):                            # in batches, to bound the memory used
        done = total[start - 1] if start else 0
        end = max(start + 1, int(np.searchsorted(total, done + 1_000_000, side="right")))
        n = wide[start:end]
        span = np.repeat(np.arange(start, end), n)
        px = i0[span] + np.arange(len(span)) - np.repeat(np.cumsum(n) - n, n)
        k, pix = t[span], py[span] * W + px
        zz = za[k] * (px + 0.5) + zb[k] * (py[span] + 0.5) + zc[k]
        zz = np.clip(zz, zlo[k], zhi[k]) + k * 1e-7  # ties: drawn last wins
        np.maximum.at(zbuf, pix, zz)
        win = zz >= zbuf[pix]
        img[pix[win], :3] = rgb[k[win]]
        img[pix[win], 3] = 255
        start = end
    return img.reshape(H, W, 4)


def to_png(img):
    """An RGBA array as PNG bytes (Tk reads these directly, transparency included)."""
    H, W = img.shape[:2]
    rows = np.zeros((H, 1 + W * 4), np.uint8)        # each row starts with filter type 0
    rows[:, 1:] = img.reshape(H, W * 4)

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows.tobytes(), 1)) + chunk(b"IEND", b""))


class TurtleView:
    """The canvas.  `session` is a TurtleSession; on_goto(point, jump) and on_click(point) are
    called for clicks that were not drags."""

    def __init__(self, parent, session, on_goto, on_click, width=420, height=330):
        self.s = session
        self.on_goto, self.on_click = on_goto, on_click
        self.cam = OrbitCamera()
        self.canvas = tk.Canvas(parent, width=width, height=height, bg=BG, highlightthickness=1,
                                highlightbackground="#444", highlightcolor="#5c9cf5", takefocus=1)
        self._rgb = {}
        self._press = None                   # (button, x, y, last x, last y, shift)
        self._dragging = False
        self._later = None
        c = self.canvas
        for b in (1, 2, 3):
            c.bind(f"<ButtonPress-{b}>", lambda e, b=b: self._down(e, b))
            c.bind(f"<B{b}-Motion>", self._drag)
            c.bind(f"<ButtonRelease-{b}>", self._up)
        c.bind("<MouseWheel>", lambda e: self._wheel(e, e.delta > 0))
        c.bind("<Button-4>", lambda e: self._wheel(e, True))
        c.bind("<Button-5>", lambda e: self._wheel(e, False))
        c.bind("<Motion>", self._hover)
        c.bind("<Leave>", lambda _e: c.delete("hover"))
        c.bind("<Configure>", lambda _e: self.draw())

    # ================================================================ view commands
    def size(self):
        c = self.canvas
        W, H = c.winfo_width(), c.winfo_height()
        if W < 50 or H < 50:                 # not laid out yet
            W, H = int(c.cget("width")), int(c.cget("height"))
        return W, H

    def preset(self, name):
        self.cam.az, self.cam.el = PRESETS[name]
        self.draw()

    def fit(self):
        self.cam.auto = True
        self.draw()

    def rotate(self, daz, del_):
        self.cam.rotate(daz, del_)
        self.draw()

    def zoom(self, factor):
        W, H = self.size()
        self.cam.zoom(factor, W / 2.0, H / 2.0, W, H)
        self.draw()

    def point_at(self, sx, sy):
        """The work-plane point under a screen position."""
        W, H = self.size()
        axis = self.cam.work_axis()
        return self.cam.unproject(sx, sy, W, H, axis, float(self.s.t.p[axis]))

    # ================================================================ mouse
    def _down(self, e, button):
        self.canvas.focus_set()              # so the movement keys work after a click
        self._press = (button, e.x, e.y, e.x, e.y, bool(e.state & 0x0001))
        self._dragging = False

    def _drag(self, e):
        if not self._press:
            return
        button, x0, y0, lx, ly, shift = self._press
        if not self._dragging:
            if abs(e.x - x0) < DRAG_PX and abs(e.y - y0) < DRAG_PX:
                return
            self._dragging = True
        dx, dy = e.x - lx, e.y - ly
        if button == 1 and not shift:
            self.cam.rotate(-dx * 0.5, dy * 0.5)
        else:
            self.cam.pan(dx, dy)
        self._press = (button, x0, y0, e.x, e.y, shift)
        if self._later is None:              # coalesce: one redraw per idle moment
            self._later = self.canvas.after(15, self._redraw_moving)

    def _redraw_moving(self):
        self._later = None
        self.draw(moving=self._dragging)

    def _up(self, e):
        press, self._press = self._press, None
        if not press:
            return
        if self._dragging:
            self._dragging = False
            self.draw()
            return
        p = self.point_at(e.x, e.y)
        if press[0] == 1:
            self.on_goto(p, press[5])
        else:
            self.on_click(p)

    def _wheel(self, e, closer):
        W, H = self.size()
        self.cam.zoom(1.15 if closer else 1 / 1.15, e.x, e.y, W, H)
        self.draw()
        return "break"

    def _hover(self, e):
        c = self.canvas
        c.delete("hover")
        p = self.point_at(e.x, e.y)
        W, H = self.size()
        c.create_text(W - 6, H - 6, anchor="se", fill="#abb2bf", font=("Consolas", 9), tags="hover",
                      text="click = " + "  ".join(tidy(round(v, 1)) for v in p))

    # ================================================================ drawing
    def _color(self, name):
        rgb = self._rgb.get(name)
        if rgb is None:
            try:
                rgb = np.array(self.canvas.winfo_rgb(name), float) / 257.0
            except tk.TclError:
                rgb = np.array([255.0, 255.0, 255.0])
            self._rgb[name] = rgb
        return rgb

    def _triangles(self):
        """Every drawn triangle: (T,3,3) points, colour index, closed flag, colour table."""
        tris, idx, closed, table = [], [], [], {}
        for ch in self.s.st.live():
            k = table.setdefault(ch.color, len(table))
            for shell, is_closed in ch.shells:
                if len(shell):
                    tris.append(shell)
                    idx.append(np.full(len(shell), k))
                    closed.append(np.full(len(shell), bool(is_closed)))
        if not tris:
            return np.zeros((0, 3, 3)), np.zeros(0, int), np.zeros(0, bool), []
        return np.concatenate(tris), np.concatenate(idx), np.concatenate(closed), list(table)

    def draw(self, moving=False):
        c = self.canvas
        c.delete("all")
        W, H = self.size()
        cam, t = self.cam, self.s.t
        P, idx, closed, names = self._triangles()
        if cam.auto:
            pts = [np.zeros(3), t.p]
            if len(P):
                flat = P.reshape(-1, 3)
                pts += [flat.min(axis=0), flat.max(axis=0)]
            cam.fit(pts, W, H)
        span = max(W, H) / cam.scale
        self._draw_grid(W, H, span)
        shown, total = self._draw_solids(P, idx, closed, names, W, H, moving)
        self._draw_turtle(W, H)
        self._draw_axes(W, H, min(W, H) / cam.scale * 0.3)
        axis = cam.work_axis()
        plane, letter = PLANE_NAMES[axis]
        text = f"clicks move in the {plane} plane ({letter} = {tidy(round(float(t.p[axis]), 2))})"
        if shown < total:
            text += f"    showing {shown} of {total} faces"
        c.create_text(6, 6, anchor="nw", fill="#7f848e", font=("Consolas", 9), text=text)

    def _line(self, a, b, W, H, **kw):
        xy, _d = self.cam.project(np.array([a, b]), W, H)
        self.canvas.create_line(*xy.ravel().tolist(), **kw)

    def _draw_grid(self, W, H, span):
        """Grid on the work plane, so you can see where a click will land."""
        axis = self.cam.work_axis()
        i, j = [k for k in range(3) if k != axis]
        step = nice_step(min(W, H) / self.cam.scale)
        mid = self.cam.center.copy()
        mid[axis] = self.s.t.p[axis]
        half = min(span, step * 20)
        for a, b in ((i, j), (j, i)):
            first = math.ceil((mid[a] - half) / step)
            last = math.floor((mid[a] + half) / step)
            for n in range(first, last + 1):
                p0, p1 = mid.copy(), mid.copy()
                p0[a] = p1[a] = n * step
                p0[b], p1[b] = mid[b] - half, mid[b] + half
                self._line(p0, p1, W, H, fill="#3b4252" if n == 0 else "#2c313a")

    def _draw_axes(self, W, H, length):
        o = np.zeros(3)
        for k, name in enumerate("XYZ"):
            tip = o.copy()
            tip[k] = length
            self._line(o, tip, W, H, fill=AXIS_COLORS[k], width=2)
            xy, _d = self.cam.project(tip * 1.1, W, H)
            self.canvas.create_text(float(xy[0]), float(xy[1]), text=name, fill=AXIS_COLORS[k],
                                    font=("Segoe UI", 9, "bold"))

    def _draw_solids(self, P, idx, closed, names, W, H, moving):
        """Depth-tested picture with simple shading.  Returns (faces drawn, faces facing us)."""
        limit = MAX_MOVING if moving else MAX_STILL
        if not len(P):
            return 0, 0
        r, u, d = self.cam.basis()
        N = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
        keep = ~closed | (N @ d > 0)         # back faces of closed solids are never visible
        P, idx, N = P[keep], idx[keep], N[keep]
        total = len(P)
        if total > limit:
            pick = np.linspace(0, total - 1, limit).astype(int)
            P, idx, N = P[pick], idx[pick], N[pick]
        N = N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)
        light = d + 0.6 * u - 0.4 * r
        shade = 0.25 + 0.75 * np.abs(N @ (light / np.linalg.norm(light)))
        base = np.array([self._color(n) for n in names])[idx]
        rgb = np.clip(35 + base * shade[:, None] * 0.86, 0, 255).astype(int)
        xy, depth = self.cam.project(P, W, H)
        # the canvas keeps no reference to its image, so hold one here
        self._image = tk.PhotoImage(master=self.canvas, data=to_png(raster(xy, depth, rgb, W, H)), format="png")
        self.canvas.create_image(0, 0, anchor="nw", image=self._image, tags="solids")
        return len(P), total

    def _draw_turtle(self, W, H):
        """An arrow showing where the turtle is, which way it faces and which way is its 'up'."""
        t = self.s.t
        p, f, left, up = t.p, t.A[:, 0], t.A[:, 1], t.A[:, 2]
        k = 13.0 / self.cam.scale
        if abs(p[2]) > 1e-6:                 # height marker down to the floor
            foot = np.array([p[0], p[1], 0.0])
            self._line(p, foot, W, H, fill="#7f848e", dash=(3, 3))
        tip, tail = p + f * k * 1.4, p - f * k * 0.7
        body = "#ffd866" if t.pen else "#9aa0ab"
        for pts, fill in (([tip, tail + left * k * 0.8, tail - left * k * 0.8], body),
                          ([tip, tail, tail + up * k * 0.8], "#d19a66")):
            xy, _d = self.cam.project(np.array(pts), W, H)
            self.canvas.create_polygon(xy.ravel().tolist(), fill=fill, outline=fill, width=2, tags="turtle")
        xy, _d = self.cam.project(p, W, H)
        x, y = float(xy[0]), float(xy[1])
        self.canvas.create_oval(x - 3, y - 3, x + 3, y + 3, fill="white", outline="", tags="turtle")
