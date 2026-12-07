"""pov_import.py - read a simple POV-Ray scene back into viewer3d objects.

Pure module (no Tk).  It understands the parts of POV-Ray that map onto viewer
objects - spheres, boxes, cylinders, cones, tori, planes, discs, triangles and
meshes, union / difference / intersection, #declare, simple #if, transforms,
textures, the camera and lights - and lists everything else as skipped.  The
source file is only ever read.

POV-Ray is Y-up and left-handed, the viewer is Z-up: swapping y and z converts
one into the other.  All transforms are applied in POV space first.

Patterned or shiny materials are kept exactly: their original POV text goes into
an include file beside the renders and the object points at it with the usual
"lib:<file>:material:<name>" material spec.  Plain colors stay editable.
"""
import math
import os
import re

import numpy as np

import pov_export

MAX_OBJECTS = 2000
SEG = 64                       # steps around a curve when a shape has to become a mesh


class PovError(ValueError):
    """The text could not be read at this point."""


# ----------------------------------------------------------------------------
# tokens
# ----------------------------------------------------------------------------
_TOKEN = re.compile(r"""
    (?P<space>\s+|//[^\n]*)
  | (?P<block>/\*)
  | (?P<string>"(?:\\.|[^"\\\n])*")
  | (?P<number>(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)
  | (?P<directive>\#\s*[A-Za-z_]+)
  | (?P<ident>[A-Za-z_]\w*)
  | (?P<op><=|>=|!=|[{}()\[\]<>,;=+\-*/.!&|?:])
  | (?P<other>.)
""", re.X | re.S)


class Tok:
    """One token and where it sits in its source text."""
    __slots__ = ("kind", "text", "start", "end", "src")

    def __init__(self, kind, text, start, end, src):
        self.kind, self.text, self.start, self.end, self.src = kind, text, start, end, src


def tokenize(src):
    """Return the tokens of a POV source text (comments, nested or not, are dropped)."""
    out, i = [], 0
    while i < len(src):
        m = _TOKEN.match(src, i)
        kind = m.lastgroup
        if kind == "block":                    # /* ... */ may nest in POV
            depth, i = 1, m.end()
            while depth and i < len(src):
                if src.startswith("/*", i):
                    depth, i = depth + 1, i + 2
                elif src.startswith("*/", i):
                    depth, i = depth - 1, i + 2
                else:
                    i += 1
            continue
        if kind != "space":
            text = m.group()
            if kind == "directive":
                text = "#" + text[1:].strip()
            out.append(Tok(kind, text, m.start(), m.end(), src))
        i = m.end()
    return out


# ----------------------------------------------------------------------------
# values and transforms
# ----------------------------------------------------------------------------
class Color:
    """r, g, b, filter, transmit."""
    def __init__(self, v):
        v = [float(x) for x in v]
        self.v = np.array((v + [0.0] * 5)[:5])


def _plain(v):
    """Return a color or number as a numpy array / float."""
    return v.v if isinstance(v, Color) else v


def identity():
    return np.eye(4)


def translate_m(v):
    m = np.eye(4)
    m[:3, 3] = v
    return m


def scale_m(v):
    return np.diag([v[0] or 1.0, v[1] or 1.0, v[2] or 1.0, 1.0])


def rotate_m(v):
    """POV rotate <x,y,z>: about x, then y, then z (degrees), in POV's own coordinates."""
    m = np.eye(4)
    for axis, deg in enumerate(v[:3]):
        c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
        r = np.eye(4)
        i, j = (axis + 1) % 3, (axis + 2) % 3
        r[i, i], r[i, j], r[j, i], r[j, j] = c, -s, s, c
        m = r @ m
    return m


def matrix_m(v):
    """POV matrix <12 numbers>: images of x, y, z, then the translation."""
    m = np.eye(4)
    m[:3, :4] = np.array(v[:12], float).reshape(4, 3).T
    return m


def matrix_text(m):
    """A 4x4 transform written as POV's matrix <...>."""
    vals = np.asarray(m)[:3, :4].T.reshape(-1)
    return "matrix <" + ", ".join(pov_export._n(x) for x in vals) + ">"


def apply(m, p):
    return m[:3, :3] @ np.asarray(p, float) + m[:3, 3]


def swap(p):
    """POV <x, y, z> -> viewer (x, y, z) with y and z exchanged."""
    return np.array((p[0], p[2], p[1]), float)


# ----------------------------------------------------------------------------
# parser
# ----------------------------------------------------------------------------
SHAPES = ("sphere", "box", "cylinder", "cone", "torus", "plane", "disc", "triangle",
          "smooth_triangle", "polygon", "mesh", "mesh2")
COMPOSITES = ("union", "merge", "difference", "intersection")
UNSUPPORTED = ("prism", "lathe", "sor", "sphere_sweep", "text", "blob", "isosurface", "height_field",
               "julia_fractal", "parametric", "superellipsoid", "quadric", "cubic", "quartic", "poly",
               "bicubic_patch", "ovus", "lemon", "nurbs", "polynomial")
APPEARANCE = ("texture", "pigment", "normal", "finish", "interior", "material", "interior_texture")
TRANSFORMS = ("translate", "rotate", "scale", "matrix", "transform")
OPENERS = ("#if", "#ifdef", "#ifndef", "#while", "#for", "#macro", "#switch")


class Parser:
    """Reads one scene (and its include files) into nodes, lights, camera and settings."""

    def __init__(self, folder):
        self.folder = folder
        self.vals = {}                  # name -> float / array / Color
        self.objects = {}               # name -> node
        self.blocks = {}                # name -> (kind, source of the block)
        self.declares = []              # verbatim #declare text, in order (for the include file)
        self.libs = []                  # library #include names the file uses
        self.skipped = {}               # message -> count
        self.notes = []
        self.nodes, self.lights = [], []
        self.camera = None
        self.settings = {}
        self.version = self.gamma = None   # first #version / assumed_gamma seen
        self.background = None
        self.defaults = {}              # #default: pigment / finish / normal / texture source
        self.toks, self.i = [], 0
        self.in_lib = 0

    # -------------------------------------------------------------- cursor
    def peek(self, k=0):
        return self.toks[self.i + k] if self.i + k < len(self.toks) else None

    def text(self, k=0):
        t = self.peek(k)
        return t.text if t else None

    def next(self):
        t = self.peek()
        if t is None:
            raise PovError("unexpected end of file")
        self.i += 1
        return t

    def accept(self, text):
        if self.text() == text:
            self.i += 1
            return True
        return False

    def expect(self, text):
        t = self.next()
        if t.text != text:
            line = t.src.count("\n", 0, t.start) + 1
            raise PovError(f"line {line}: expected '{text}' but found '{t.text}'")
        return t

    def comma(self):
        self.accept(",")

    def skip(self, what):
        if not self.in_lib:
            self.skipped[what] = self.skipped.get(what, 0) + 1

    def note(self, what):
        if what not in self.notes and not self.in_lib:
            self.notes.append(what)

    def skip_block(self):
        """Step over { ... } (the cursor is on the '{')."""
        self.expect("{")
        depth = 1
        while depth:
            t = self.next().text
            depth += (t == "{") - (t == "}")

    def block_source(self):
        """Step over name { ... } or { ... } and return the verbatim source."""
        first = self.peek()
        if first.text != "{":
            self.next()
        self.skip_block()
        return first.src[first.start:self.toks[self.i - 1].end]

    # -------------------------------------------------------------- expressions
    def number(self):
        v = _plain(self.expr())
        return float(v if np.isscalar(v) else v[0])

    def vector(self, n=3):
        v = _plain(self.expr())
        if np.isscalar(v):
            return np.full(n, float(v))
        return np.array((list(v) + [0.0] * n)[:n], float)

    def condition(self):
        """Full expression including comparisons and logic (used inside parentheses)."""
        v = self.relation()
        while self.text() in ("&", "|"):
            op = self.next().text
            r = self.relation()
            v = float(bool(v) and bool(r)) if op == "&" else float(bool(v) or bool(r))
        if self.accept("?"):
            a = self.condition()
            self.expect(":")
            b = self.condition()
            v = a if v else b
        return v

    def relation(self):
        v = self.expr()
        while self.text() in ("<", ">", "<=", ">=", "=", "!="):
            op = self.next().text
            a, b = float(np.sum(_plain(v))), float(np.sum(_plain(self.expr())))
            v = float({"<": a < b, ">": a > b, "<=": a <= b, ">=": a >= b,
                       "=": a == b, "!=": a != b}[op])
        return v

    def expr(self):
        v = self.term()
        while self.text() in ("+", "-"):
            op = self.next().text
            v = self.combine(v, self.term(), op)
        return v

    def term(self):
        v = self.unary()
        while self.text() in ("*", "/"):
            op = self.next().text
            v = self.combine(v, self.unary(), op)
        return v

    def combine(self, a, b, op):
        color = isinstance(a, Color) or isinstance(b, Color)
        a, b = _plain(a), _plain(b)
        if not np.isscalar(a) and not np.isscalar(b) and len(a) != len(b):
            n = max(len(a), len(b))
            a = np.array((list(a) + [0.0] * n)[:n])
            b = np.array((list(b) + [0.0] * n)[:n])
        with np.errstate(divide="ignore", invalid="ignore"):
            r = {"+": lambda: a + b, "-": lambda: a - b, "*": lambda: a * b, "/": lambda: a / b}[op]()
        return Color(r) if color else r

    def unary(self):
        if self.accept("-"):
            v = self.unary()
            return Color(-v.v) if isinstance(v, Color) else -v
        if self.accept("+"):
            return self.unary()
        if self.accept("!"):
            return float(not self.unary())
        v = self.primary()
        while self.text() == "." and self.peek(1) and self.peek(1).kind == "ident":
            self.next()
            part = self.next().text
            index = {"x": 0, "y": 1, "z": 2, "u": 0, "v": 1, "red": 0, "green": 1, "blue": 2,
                     "filter": 3, "transmit": 4, "t": 3}.get(part)
            if index is None:
                raise PovError(f"unknown member .{part}")
            v = float(_plain(v)[index])
        return v

    def primary(self):
        t = self.next()
        if t.kind == "number":
            return float(t.text)
        if t.text == "(":
            v = self.condition()
            self.expect(")")
            return v
        if t.text == "<":
            parts = [self.expr()]
            while self.accept(","):
                parts.append(self.expr())
            self.expect(">")
            return np.array([float(_plain(p)) for p in parts])
        name = t.text
        if name in ("color", "colour"):
            return self.color_body()
        if name in ("rgb", "rgbf", "rgbt", "rgbft", "srgb", "srgbf", "srgbt", "srgbft"):
            v = _plain(self.unary())
            letters = name.replace("srgb", "").replace("rgb", "")
            c = [float(v)] * 3 if np.isscalar(v) else list(v[:3]) + [0.0] * (3 - len(v[:3]))
            extra = {"f": 0.0, "t": 0.0}
            for k, ch in enumerate(letters):
                if not np.isscalar(v) and len(v) > 3 + k:
                    extra[ch] = float(v[3 + k])
            return Color(c + [extra["f"], extra["t"]])
        if name in ("red", "green", "blue", "filter", "transmit"):
            self.i -= 1
            return self.color_body()
        if name in self.vals:
            return self.vals[name]
        constants = {"pi": math.pi, "tau": 2 * math.pi, "true": 1.0, "false": 0.0, "on": 1.0,
                     "off": 0.0, "yes": 1.0, "no": 0.0, "clock": 0.0, "clock_delta": 0.0,
                     "image_width": 4.0, "image_height": 3.0, "version": 3.7, "frame_number": 1.0}
        if name in constants:
            return constants[name]
        if name in ("x", "u"):
            return np.array((1.0, 0, 0))
        if name in ("y", "v"):
            return np.array((0, 1.0, 0))
        if name == "z":
            return np.array((0, 0, 1.0))
        if self.text() == "(":
            self.next()
            args = [self.condition()]
            while self.accept(","):
                args.append(self.condition())
            self.expect(")")
            return self.function(name, [_plain(a) for a in args])
        raise PovError(f"unknown name '{name}'")

    def function(self, name, a):
        table = {"sin": math.sin, "cos": math.cos, "tan": math.tan, "asin": math.asin,
                 "acos": math.acos, "atan": math.atan, "atan2": math.atan2, "sqrt": math.sqrt,
                 "pow": math.pow, "abs": abs, "radians": math.radians, "degrees": math.degrees,
                 "int": lambda v: float(int(v)), "floor": math.floor, "ceil": math.ceil,
                 "mod": math.fmod, "div": lambda p, q: float(int(p / q)), "exp": math.exp,
                 "ln": math.log, "log": math.log10, "min": min, "max": max}
        if name in table:
            return float(table[name](*[float(v) for v in a]))
        if name == "vnormalize":
            return a[0] / (np.linalg.norm(a[0]) or 1.0)
        if name == "vlength":
            return float(np.linalg.norm(a[0]))
        if name == "vdot":
            return float(np.dot(a[0], a[1]))
        if name == "vcross":
            return np.cross(a[0], a[1])
        raise PovError(f"function {name}() is not supported")

    def color_body(self):
        """What follows 'color': rgb..., red/green/blue parts, a name or a vector."""
        parts = {"red": 0, "green": 1, "blue": 2, "filter": 3, "transmit": 4}
        if self.text() in parts:
            c = np.zeros(5)
        else:
            v = self.expr()
            c = v.v.copy() if isinstance(v, Color) else \
                Color([v] * 3 if np.isscalar(v) else v).v
        while self.text() in parts:
            k = parts[self.next().text]
            c[k] = self.number()
        return Color(c)

    # -------------------------------------------------------------- statements
    def run(self, src):
        """Read a whole source text."""
        saved = self.toks, self.i
        self.toks, self.i = tokenize(src), 0
        while self.peek():
            self.statement()
        self.toks, self.i = saved

    def statement(self):
        start = self.i
        try:
            self._statement()
        except (PovError, ValueError, TypeError, IndexError, OverflowError,
                ZeroDivisionError, KeyError, np.linalg.LinAlgError) as exc:
            word = self.toks[start].text
            self.skip(f"{word}: {exc}")
            self.i = start + 1
            self.resync()

    def resync(self):
        """After an error: step past the failed statement's braces."""
        if self.text() == "{":
            try:
                self.skip_block()
            except PovError:
                self.i = len(self.toks)

    def _statement(self):
        t = self.next()
        w = t.text
        if t.kind == "directive":
            self.directive(w)
        elif w in SHAPES or w in COMPOSITES or w == "object" or w in UNSUPPORTED:
            self.i -= 1
            node = self.node()
            if node:
                self.nodes.append(node)
        elif w == "camera":
            self.read_camera()
        elif w == "light_source":
            light = self.read_light()
            if light:
                self.lights.append(light)
        elif w == "global_settings":
            self.read_globals()
        elif w == "background":
            self.expect("{")
            self.background = self.color_body()
            self.expect("}")
        elif w == "sky_sphere":
            self.read_sky()
        elif w == "fog":
            self.read_fog()
        elif w in ("media", "rainbow", "light_group"):
            self.skip(w)
            self.skip_block()
        elif w in (";", "}"):
            pass
        else:
            self.skip(f"'{w}' statement")
            self.resync()

    def directive(self, w):
        if w == "#version":
            value = self.expr()
            if self.version is None and isinstance(value, (int, float)):
                self.version = float(value)
            self.accept(";")
        elif w == "#include":
            self.include(self.next().text.strip('"'))
        elif w in ("#declare", "#local"):
            self.declare()
        elif w == "#default":
            self.read_default()
        elif w in ("#if", "#ifdef", "#ifndef"):
            self.expect("(")
            if w == "#if":
                truth = bool(self.condition())
            else:
                name = self.next().text
                known = name in self.vals or name in self.objects or name in self.blocks
                truth = known if w == "#ifdef" else not known
            self.expect(")")
            if not truth:
                self.skip_branch(to_else=True)
        elif w == "#else":                      # end of a taken #if branch
            self.skip_branch(to_else=False)
        elif w == "#end":
            pass
        elif w in OPENERS:
            self.skip(f"{w} (loops and macros are not run)")
            self.skip_branch(to_else=False)
        elif w in ("#debug", "#warning", "#error", "#render", "#statistics"):
            self.next()
        else:
            self.skip(f"{w} directive")

    def skip_branch(self, to_else):
        """Skip to the matching #end (or to #else when to_else)."""
        depth = 0
        while self.peek():
            w = self.next().text
            if w in OPENERS:
                depth += 1
            elif w == "#end":
                if not depth:
                    return
                depth -= 1
            elif w == "#else" and not depth and to_else:
                return

    def include(self, name):
        local = os.path.join(self.folder, name)
        mine = os.path.isfile(local)
        path = local if mine else next((os.path.join(d, name) for d in pov_export.LIB_DIRS
                                        if os.path.isfile(os.path.join(d, name))), None)
        if not mine and name not in self.libs:
            self.libs.append(name)
        if path is None:
            self.skip(f'#include "{name}" (file not found)')
            return
        if self.in_lib > 4:
            return
        with open(path, encoding="latin-1") as f:
            src = f.read()
        if mine:
            self.run(src)
        else:                                   # libraries: only learn their names
            self.in_lib += 1
            keep = len(self.nodes), len(self.lights), len(self.declares), list(self.libs)
            self.run(src)
            del self.nodes[keep[0]:], self.lights[keep[1]:], self.declares[keep[2]:]
            self.libs = keep[3]
            self.in_lib -= 1

    def declare(self):
        first = self.toks[self.i - 1]
        name = self.next().text
        self.expect("=")
        w = self.text()
        keep = True
        if w in SHAPES or w in COMPOSITES or w == "object" or w in UNSUPPORTED:
            node = self.node()
            if node:
                node["name"] = name
                self.objects[name] = node
            else:
                self.objects.pop(name, None)
            keep = False
        elif w in APPEARANCE or w in ("transform", "color_map", "pigment_map", "density",
                                      "texture_map", "normal_map", "colour_map", "media", "fog",
                                      "camera", "light_source", "sky_sphere", "rainbow"):
            source = self.block_source()
            while w == "texture" and self.text() == "texture":      # layered texture
                source += "\n" + self.block_source()
            self.blocks[name] = (w, source)
            keep = w not in ("camera", "light_source", "sky_sphere", "fog", "rainbow")
        elif w in self.blocks:                                  # #declare MyTex = OtherTex
            self.next()
            self.blocks[name] = self.blocks[w]
        elif self.peek().kind == "string" or w in ("array", "function", "spline", "dictionary"):
            keep = False
            if self.peek().kind != "string":
                self.skip(f"#declare {w}")
                while self.peek() and self.text() not in ("{",):
                    self.next()
                self.resync()
            else:
                self.next()
        else:
            self.vals[name] = self.expr()
        end = self.toks[self.i - 1].end
        self.accept(";")
        if keep and not self.in_lib:
            self.declares.append(f"#declare {name} = {first.src[first.end:end].split('=', 1)[1].strip()}"
                                 + (";" if name in self.vals else ""))

    def read_default(self):
        self.expect("{")
        while not self.accept("}"):
            w = self.text()
            if w == "texture":
                self.next()
                self.expect("{")
                while not self.accept("}"):
                    kind = self.text()
                    if kind in ("pigment", "finish", "normal"):
                        self.defaults[kind] = self.block_source()
                    else:
                        self.next()
            elif w in ("pigment", "finish", "normal"):
                self.defaults[w] = self.block_source()
            else:
                self.next()

    # -------------------------------------------------------------- shapes
    def node(self):
        """Read one object statement into a node (or None when it is not supported)."""
        w = self.next().text
        if w in UNSUPPORTED:
            self.skip(f"{w} shape")
            self.skip_block()
            return None
        self.expect("{")
        depth_at = self.i
        try:
            node = {"type": w, "mods": [], "name": ""}
            if w == "object":
                if self.text() in SHAPES or self.text() in COMPOSITES or self.text() in UNSUPPORTED:
                    child = self.node()
                else:
                    ref = self.next().text
                    if self.text() == "(":
                        raise PovError(f"it calls the macro {ref}(), and macros are not run")
                    child = self.objects.get(ref)
                    if child is None:
                        self.skip(f"object '{ref}' (not a shape this reader knows)")
                    node["name"] = ref
                node["child"] = child
            elif w in COMPOSITES:
                node["children"], node["lost"] = [], 0
                while True:
                    t = self.text()
                    if t in SHAPES or t in COMPOSITES or t == "object" or t in UNSUPPORTED:
                        child = self.node()
                        if child:
                            node["children"].append(child)
                        else:
                            node["lost"] += 1
                    elif t in self.objects:
                        node["children"].append(self.objects[self.next().text])
                    elif t == "light_source":
                        self.next()
                        light = self.read_light()
                        if light:
                            self.lights.append(light)
                    else:
                        break
            else:
                node["geom"] = self.geometry(w)
            self.modifiers(node)
            self.expect("}")
        except (PovError, ValueError, TypeError, IndexError, ZeroDivisionError, KeyError) as exc:
            self.skip(f"{w}: {exc}")
            self.i, depth = depth_at, 1
            while depth:
                t = self.next().text
                depth += (t == "{") - (t == "}")
            return None
        if w == "object" and node["child"] is None:
            return None
        return node

    def geometry(self, w):
        """Read the numbers of a primitive."""
        def vec_c():
            v = self.vector()
            self.comma()
            return v

        def num_c():
            v = self.number()
            self.comma()
            return v

        if w == "sphere":
            return {"c": vec_c(), "r": num_c()}
        if w == "box":
            return {"a": vec_c(), "b": vec_c()}
        if w == "cylinder":
            return {"a": vec_c(), "b": vec_c(), "r": num_c()}
        if w == "cone":
            return {"a": vec_c(), "r1": num_c(), "b": vec_c(), "r2": num_c()}
        if w == "torus":
            return {"R": num_c(), "r": num_c()}
        if w == "plane":
            return {"n": vec_c(), "d": num_c()}
        if w == "disc":
            c, n, r = vec_c(), vec_c(), num_c()
            hole = num_c() if self.peek().kind == "number" else 0.0
            return {"c": c, "n": n, "r": r, "hole": hole}
        if w == "triangle":
            return {"tris": [[vec_c(), vec_c(), vec_c()]]}
        if w == "smooth_triangle":
            pts = [vec_c() for _ in range(6)]
            self.note("smooth shading on triangles is not kept (flat faces)")
            return {"tris": [[pts[0], pts[2], pts[4]]]}
        if w == "polygon":
            n = int(num_c())
            pts = [vec_c() for _ in range(n)]
            if len(pts) > 3 and np.allclose(pts[0], pts[-1]):
                pts = pts[:-1]
            return {"tris": [[pts[0], pts[i], pts[i + 1]] for i in range(1, len(pts) - 1)]}
        if w == "mesh":
            tris = []
            while self.text() in ("triangle", "smooth_triangle"):
                kind = self.next().text
                self.expect("{")
                pts = [vec_c() for _ in range(3 if kind == "triangle" else 6)]
                tris.append(pts if kind == "triangle" else [pts[0], pts[2], pts[4]])
                if kind == "smooth_triangle":
                    self.note("smooth mesh shading is not kept (flat faces)")
                while self.text() != "}":
                    self.next()
                    self.note("per-triangle textures in meshes are not kept")
                    if self.text() == "{":
                        self.skip_block()
                self.expect("}")
            return {"tris": tris}
        # mesh2
        verts, faces = [], []
        while self.text() in ("vertex_vectors", "normal_vectors", "uv_vectors", "texture_list",
                              "face_indices", "normal_indices", "uv_indices"):
            name = self.next().text
            if name == "vertex_vectors":
                self.expect("{")
                n = int(num_c())
                verts = [vec_c() for _ in range(n)]
                self.expect("}")
            elif name == "face_indices":
                self.expect("{")
                n = int(num_c())
                for _ in range(n):
                    faces.append([int(v) for v in vec_c()])
                    while self.peek().kind == "number":      # per-face texture numbers
                        self.next()
                        self.comma()
                        self.note("per-triangle textures in meshes are not kept")
                self.expect("}")
            else:
                self.skip_block()
                self.note("smooth normals / UV maps on meshes are not kept")
        return {"tris": [[verts[i] for i in f] for f in faces]}

    def modifiers(self, node):
        """Read transforms and textures that follow a shape's numbers, in order."""
        while self.text() != "}":
            w = self.text()
            if w in TRANSFORMS:
                node["mods"].append(("tf", self.transform()))
            elif w in APPEARANCE:
                node["mods"].append(("app", w, self.block_source()))
            elif w in ("open", "hollow", "no_shadow", "no_image", "no_reflection", "double_illuminate",
                       "sturm"):
                self.next()
                if w == "open":
                    self.note("'open' shapes get end caps")
                if w.startswith("no_") or w == "double_illuminate":
                    self.note(f"'{w}' is not kept")
                if self.text() in ("on", "off", "true", "false"):
                    self.next()
            elif w == "inside_vector":
                self.next()
                self.vector()
            elif w in ("photons", "bounded_by", "radiosity", "uv_mapping"):
                self.next()
                if self.text() == "{":
                    self.skip_block()
            elif w in ("clipped_by", "inverse"):
                raise PovError(f"'{w}' is not supported")
            else:
                raise PovError(f"'{w}' is not supported")
            self.comma()

    def transform(self):
        """Read one translate / rotate / scale / matrix / transform as a 4x4."""
        w = self.next().text
        if w == "translate":
            return translate_m(self.vector())
        if w == "rotate":
            return rotate_m(self.vector())
        if w == "scale":
            return scale_m(self.vector())
        if w == "matrix":
            return matrix_m(self.vector(12))
        if self.text() != "{":                         # transform Name
            name = self.next().text
            return self.transform_block(self.blocks[name][1])
        source = self.block_source()
        return self.transform_block(source)

    def transform_block(self, source):
        saved = self.toks, self.i
        self.toks, self.i = tokenize(source[source.index("{"):]), 0
        m = identity()
        self.expect("{")
        while not self.accept("}"):
            if self.text() == "inverse":
                self.next()
                m = np.linalg.inv(m)
            elif self.text() in TRANSFORMS:
                m = self.transform() @ m
            else:
                m = self.transform_block(self.blocks[self.next().text][1]) @ m
        self.toks, self.i = saved
        return m

    # -------------------------------------------------------------- camera, lights, settings
    def read_camera(self):
        self.expect("{")
        if self.blocks.get(self.text(), ("",))[0] == "camera":     # camera { MyCamera }
            source = self.blocks[self.next().text][1]
            saved = self.toks, self.i
            self.toks, self.i = tokenize(source[source.index("{"):]), 0
            self.read_camera()
            self.toks, self.i = saved
            if self.text() != "}":
                self.note("changes added after a named camera are not kept")
                self.i -= 1
                while self.text() != "{":
                    self.i -= 1
                self.skip_block()
            else:
                self.next()
            return
        loc = np.zeros(3)
        direction, right = np.array((0, 0, 1.0)), np.array((4 / 3, 0, 0))
        sky, look, angle = np.array((0, 1.0, 0)), None, None
        while not self.accept("}"):
            w = self.text()
            if w in TRANSFORMS:
                m = self.transform()
                loc = apply(m, loc)
                direction, right = m[:3, :3] @ direction, m[:3, :3] @ right
                if look is not None:
                    look = apply(m, look)
                continue
            self.next()
            if w == "location":
                loc = self.vector()
            elif w == "look_at":
                look = self.vector()
            elif w == "angle":
                angle = self.number()
                if self.accept(","):
                    self.number()
            elif w == "direction":
                direction = self.vector()
            elif w == "right":
                right = self.vector()
            elif w == "up":
                self.vector()
            elif w == "sky":
                sky = self.vector()
            elif w in ("perspective",):
                pass
            elif w in ("orthographic", "fisheye", "ultra_wide_angle", "omnimax", "panoramic",
                       "spherical", "cylinder"):
                self.note(f"'{w}' camera shown as a normal perspective camera")
                if w == "cylinder":
                    self.number()
            elif w in ("aperture", "blur_samples", "variance", "confidence"):
                self.number()
                self.note("camera focus blur is not kept")
            elif w == "focal_point":
                self.vector()
            elif w == "normal":
                self.skip_block()
                self.note("camera ripple (normal) is not kept")
        if angle is None:
            angle = math.degrees(2 * math.atan(0.5 * np.linalg.norm(right)
                                               / (np.linalg.norm(direction) or 1.0)))
        if look is None:
            look = loc + direction / (np.linalg.norm(direction) or 1.0) * 10
        if not np.allclose(sky / np.linalg.norm(sky), (0, 1, 0)):
            self.note("camera roll (sky) is not kept")
        if float(np.dot(right, (1, 0, 0))) < 0:
            self.note("the file uses a mirrored camera (right -x); the import is not mirrored")
        self.camera = {"eye": swap(loc), "target": swap(look), "angle": float(angle)}

    def read_light(self):
        self.expect("{")
        pos = self.vector()
        self.comma()
        color = np.ones(5) if self.text() == "}" else self.color_body().v
        spec = {"color": None, "intensity": 1.0, "shadowless": False, "fade": None, "fade_power": 2,
                "area": None, "spot": None, "point_at": None}
        spot = {"radius": 30.0, "falloff": 45.0, "tightness": 0.0}
        is_spot, point_at, m_all, size, samples, looks = False, None, identity(), None, 5, False
        while not self.accept("}"):
            w = self.text()
            if w in TRANSFORMS:
                m = self.transform()
                m_all = m @ m_all
                pos = apply(m, pos)
                if point_at is not None:
                    point_at = apply(m, point_at)
                continue
            self.next()
            if w == "spotlight":
                is_spot = True
            elif w in ("radius", "falloff", "tightness"):
                spot[w] = self.number()
            elif w == "point_at":
                point_at = self.vector()
            elif w == "shadowless":
                spec["shadowless"] = True
            elif w == "area_light":
                a = self.vector()
                self.comma()
                b = self.vector()
                self.comma()
                samples = int(self.number())
                self.comma()
                self.number()
                size = float(max(np.linalg.norm(a), np.linalg.norm(b)))
            elif w == "fade_distance":
                spec["fade"] = self.number()
            elif w == "fade_power":
                spec["fade_power"] = self.number()
            elif w == "looks_like":
                self.skip_block()
                looks = True
            elif w in ("parallel", "cylinder"):
                self.note(f"'{w}' lights become ordinary lights")
            elif w in ("adaptive", "media_interaction", "media_attenuation"):
                self.number()
            elif w in ("jitter", "circular", "orient", "area_illumination"):
                if self.text() in ("on", "off"):
                    self.next()
            elif w == "photons":
                self.skip_block()
            else:
                raise PovError(f"'{w}' in a light")
            self.comma()
        if looks:
            self.skip("looks_like shape on a light")
        if self.in_lib:
            return None
        rgb = np.maximum(color[:3], 0)
        top = float(max(1.0, rgb.max()))
        spec["color"] = [float(c / top) for c in rgb]
        spec["intensity"] = top
        spec["pos"] = [float(v) for v in swap(pos)]
        if size is not None:
            spec["area"] = {"size": size, "samples": max(2, samples)}
        if is_spot:
            spec["spot"] = spot
            aim = point_at if point_at is not None else apply(m_all, (0, 0, 1))
            spec["point_at"] = [float(v) for v in swap(aim)]
        spec["name"] = f"light {len(self.lights) + 1}"
        return spec

    def read_globals(self):
        self.expect("{")
        while not self.accept("}"):
            t = self.next()
            w = t.text
            if t.kind == "directive":
                self.directive(w)
            elif w == "radiosity":
                self.skip_block()
                self.settings["radiosity"] = True
            elif w == "photons":
                self.skip_block()
                self.settings["photons"] = True
            elif w == "max_trace_level":
                self.settings["max_trace"] = int(self.number())
            elif w == "ambient_light":
                self.color_body()
                self.note("global ambient_light is not kept")
            elif w == "assumed_gamma":
                if self.peek() and self.peek().text == "srgb":
                    self.next()
                    self.gamma = "srgb"
                else:
                    self.gamma = float(self.number())
            elif w == "{":
                self.i -= 1
                self.skip_block()
            elif w in ("charset",):
                self.next()
            elif w != ";":
                if self.text() != "}":
                    self.number()
                self.note(f"global setting '{w}' is not kept")

    def read_sky(self):
        """A sky_sphere: keep its colors as a bottom-to-top gradient."""
        source = self.block_source()
        saved = self.toks, self.i
        self.toks, self.i = tokenize(source), 0
        colors = []
        while self.peek():
            w = self.next().text
            if w in ("rgb", "rgbf", "rgbt", "color", "colour"):
                self.i -= 1
                try:
                    colors.append(self.expr().v)
                except (PovError, AttributeError, ValueError, TypeError):
                    self.i += 1
            elif w in self.vals and isinstance(self.vals[w], Color):
                colors.append(self.vals[w].v)
        self.toks, self.i = saved
        if colors:
            self.settings["sky_colors"] = (colors[0], colors[-1])
            self.note("sky_sphere kept only as a plain two-color sky")
        else:
            self.skip("sky_sphere")

    def read_fog(self):
        self.expect("{")
        fog = {"fog": True, "fog_type": "distance", "fog_turbulence": 0.0}
        while not self.accept("}"):
            w = self.next().text
            if w == "distance":
                fog["fog_distance"] = self.number()
            elif w in ("color", "colour"):
                fog["fog_color_value"] = self.color_body().v
            elif w in ("rgb", "rgbf", "rgbt"):
                self.i -= 1
                fog["fog_color_value"] = self.expr().v
            elif w == "fog_type":
                fog["fog_type"] = "ground" if int(self.number()) == 2 else "distance"
            elif w == "fog_alt":
                fog["fog_height"] = self.number()
            elif w == "turbulence":
                fog["fog_turbulence"] = float(np.mean(self.vector()))
            elif w == "up":
                self.vector()
            else:
                self.number()
        if not self.in_lib:
            self.settings["fog"] = fog


# ----------------------------------------------------------------------------
# appearance -> what the viewer needs
# ----------------------------------------------------------------------------
def hex_color(rgb):
    """'#rrggbb' for a 0..1 color."""
    return "#%02x%02x%02x" % tuple(int(round(min(max(float(c), 0.0), 1.0) * 255)) for c in rgb[:3])


class Look:
    """Works out the preview color of a material and whether a plain color says it all."""

    def __init__(self, parser):
        self.p = parser

    def inspect(self, source, depth=0):
        """(colors found, set of keywords found) following #declare names."""
        p = self.p
        saved = p.toks, p.i
        p.toks, p.i = tokenize(source), 0
        colors, words, refs = [], {}, []
        while p.peek():
            t = p.next()
            w = t.text
            if w in ("color", "colour", "rgb", "rgbf", "rgbt", "rgbft", "srgb", "red"):
                p.i -= 1
                mark = p.i
                try:
                    v = p.expr()
                    if isinstance(v, Color):
                        colors.append(v.v)
                except (PovError, ValueError, TypeError, IndexError):
                    p.i = mark + 1
            elif t.kind == "ident":
                if w in p.vals and isinstance(p.vals[w], Color):
                    colors.append(p.vals[w].v)
                elif w in p.blocks and depth < 6:
                    refs.append(p.blocks[w][1])
                else:
                    words.setdefault(w, None)
                    if p.peek() and (p.peek().kind == "number" or p.text() in ("-", "<")):
                        mark = p.i
                        try:
                            words[w] = float(np.mean(_plain(p.expr())))
                        except (PovError, ValueError, TypeError, IndexError):
                            p.i = mark
        p.toks, p.i = saved
        for ref in refs:
            c, w = self.inspect(ref, depth + 1)
            colors += c
            words.update(w)
        return colors, words

    def describe(self, apps):
        """apps: [(kind, source, after-matrix)] -> (hex color, plain?, patterned?)."""
        colors, words, kinds = [], {}, {k for k, _s, _m in apps}
        for kind, source, _m in apps:
            c, w = self.inspect(source)
            words.update(w)
            if kind in ("texture", "pigment", "material"):
                colors += c
        patterns = ("wood", "marble", "granite", "agate", "bozo", "checker", "brick", "hexagon",
                    "gradient", "image_map", "leopard", "onion", "spotted", "wrinkles", "crackle",
                    "radial", "color_map", "colour_map", "pigment_map", "texture_map", "tiles",
                    "spiral1", "spiral2", "bumps", "dents", "ripples", "waves", "cells", "dents",
                    "agate", "boxed", "spherical", "planar", "cylindrical", "average", "object")
        patterned = any(k in words for k in patterns) or "normal" in kinds or "normal" in words
        if colors:
            rgb = np.mean([c[:3] for c in colors], axis=0) if patterned and "checker" not in words \
                else colors[0][:3]
        else:
            rgb = (0.7, 0.7, 0.72)
        see_through = bool(colors) and (colors[0][3] > 0.01 or colors[0][4] > 0.01)
        shiny = (words.get("reflection") or 0) > 0.15 or "reflection" in words and words["reflection"] is None
        special = any(k in words for k in ("metallic", "emission", "irid", "ior", "media", "subsurface"))
        glowing = (words.get("ambient") or 0) > 0.5
        plain = not (patterned or see_through or shiny or special or glowing
                     or kinds & {"interior", "material", "interior_texture"})
        if "texture" in kinds:      # a library texture name we could not open stays as written
            plain = plain and bool(colors)
        return hex_color(rgb), plain, patterned


# ----------------------------------------------------------------------------
# flatten nodes -> placed leaves
# ----------------------------------------------------------------------------
def flatten(node, path=(), counter=None):
    """Return the leaves of a node tree.  Each leaf: {type, geom, m, apps, group, csg, name}."""
    counter = counter if counter is not None else {}
    t = node["type"]
    if t == "object":
        leaves = flatten(node["child"], path, counter)
        if node["name"] and len(leaves) == 1 and not leaves[0]["name"]:
            leaves[0]["name"] = node["name"]
    elif t in COMPOSITES:
        leaves = composite(node, path, counter)
    else:
        leaves = [{"type": t, "geom": node["geom"], "m": identity(), "apps": [], "group": list(path),
                   "csg": None, "name": node["name"], "key": object()}]
    had = [bool(leaf["apps"]) for leaf in leaves]
    for mod in node["mods"]:
        if mod[0] == "tf":
            for leaf in leaves:
                leaf["m"] = mod[1] @ leaf["m"]
                leaf["apps"] = [(k, s, mod[1] @ a) for k, s, a in leaf["apps"]]
        else:
            for leaf, own in zip(leaves, had):
                if not own:
                    leaf["apps"].append((mod[1], mod[2], identity()))
    return leaves


def composite(node, path, counter):
    """union / merge -> one group; difference / intersection -> first part plus csg tools."""
    t = node["type"]
    counter[t] = counter.get(t, 0) + 1
    gname = clean_name(node["name"] or f"{t}{counter[t]}")
    if gname in counter.setdefault("groups", set()):
        gname = f"{gname}_{counter[t]}"
    counter["groups"].add(gname)
    kids = node["children"]
    if t in ("union", "merge"):
        out = []
        for child in kids:
            out += flatten(child, path + (gname,), counter)
        return out
    if node["lost"] or len(kids) < 1:
        raise PovError(f"{t} left out because one of its parts is not supported")
    parts = [flatten(child, path + (gname,), counter) for child in kids]
    if any(leaf["type"] in ("plane", "disc", "triangle", "smooth_triangle", "polygon")
           for part in parts for leaf in part):
        raise PovError(f"{t} with a plane or flat shape is not supported")
    if any(leaf["csg"] for part in parts[1:] for leaf in part):
        raise PovError(f"{t} nested inside another cut is not supported")
    base = parts[0]
    if len(base) > 1:
        if any(leaf["csg"] for leaf in base) and len({leaf["group"][-1] for leaf in base}) > 1:
            raise PovError(f"{t} of a complex first part is not supported")
        sub = f"{gname}_body"
        solid = [leaf for leaf in base if not leaf["csg"]]
        if len(solid) > 1:
            for leaf in solid:
                leaf["group"] = list(path) + [gname, sub]
            target = ("@", sub)
        else:
            target = ("leaf", solid[0]["key"])
    else:
        target = ("leaf", base[0]["key"])
    op = "cut" if t == "difference" else "overlap"
    out = list(base)
    for k, part in enumerate(parts[1:], 1):
        if len(part) > 1:
            sub = f"{gname}_tool{k}"
            for leaf in part:
                leaf["group"] = list(path) + [gname, sub]
            part[0]["csg"] = (op, target, sub)
        else:
            part[0]["csg"] = (op, target, "")
        out += part
    return out


def clean_name(name):
    return re.sub(r"[^\w\-]+", "_", name).strip("_") or "shape"


# ----------------------------------------------------------------------------
# a placed leaf -> viewer kind + numbers (POV space in, viewer space out)
# ----------------------------------------------------------------------------
def _perp(n):
    n = n / np.linalg.norm(n)
    u = np.cross(n, (1.0, 0, 0) if abs(n[0]) < 0.9 else (0, 1.0, 0))
    return u / np.linalg.norm(u)


def _similar(a):
    """The uniform scale of a 3x3 matrix, or None if it stretches or shears."""
    g = a.T @ a
    s2 = float(np.trace(g)) / 3
    return math.sqrt(s2) if s2 > 0 and np.allclose(g, np.eye(3) * s2, atol=1e-5 * s2) else None


def _round_frame(a, axis):
    """If a circle square to `axis` stays a circle square to the new axis: (u radius vector, new axis)."""
    u = _perp(axis)
    w = np.cross(axis / np.linalg.norm(axis), u)
    au, aw, an = a @ u, a @ w, a @ axis
    lu, lw, ln = np.linalg.norm(au), np.linalg.norm(aw), np.linalg.norm(an)
    if min(lu, lw, ln) < 1e-9 or abs(lu - lw) > 1e-5 * lu or abs(au @ aw) > 1e-5 * lu * lw \
            or abs(au @ an) > 1e-5 * lu * ln or abs(aw @ an) > 1e-5 * lw * ln:
        return None
    return au, an


def _revolve(a, b, r1, r2):
    """Triangles of a capped cylinder / cone between a and b."""
    n = b - a
    u = _perp(n)
    w = np.cross(n / np.linalg.norm(n), u)
    ang = [2 * math.pi * i / SEG for i in range(SEG)]
    ring = lambda c, r: [c + r * (math.cos(t) * u + math.sin(t) * w) for t in ang]   # noqa: E731
    lo, hi = ring(a, r1), ring(b, r2)
    tris = []
    for i in range(SEG):
        j = (i + 1) % SEG
        if r1 > 0:
            tris += [[lo[i], lo[j], hi[j]], [a, lo[j], lo[i]]]
        if r2 > 0:
            tris += [[lo[i], hi[j], hi[i]], [b, hi[i], hi[j]]]
    return tris


def _grid_tris(rows, wrap_rows):
    tris = []
    for i in range(len(rows) - (0 if wrap_rows else 1)):
        p, q = rows[i], rows[(i + 1) % len(rows)]
        for j in range(len(p)):
            k = (j + 1) % len(p)
            tris += [[p[j], p[k], q[k]], [p[j], q[k], q[j]]]
    return tris


def tessellate(t, g):
    """Triangles of a primitive in its own POV space."""
    if "tris" in g:
        return g["tris"]
    ang = [2 * math.pi * i / SEG for i in range(SEG)]
    if t == "sphere":
        rows = [[g["c"] + g["r"] * np.array((math.cos(la) * math.cos(lo), math.sin(la),
                                             math.cos(la) * math.sin(lo))) for lo in ang]
                for la in (-math.pi / 2 + math.pi * i / (SEG // 2) for i in range(SEG // 2 + 1))]
        return _grid_tris(rows, False)
    if t == "torus":
        rows = [[np.array(((g["R"] + g["r"] * math.cos(b)) * math.cos(a), g["r"] * math.sin(b),
                           (g["R"] + g["r"] * math.cos(b)) * math.sin(a))) for a in ang] for b in ang]
        return _grid_tris(rows, True)
    if t == "box":
        a, b = g["a"], g["b"]
        c = [np.array((b[0] if i & 1 else a[0], b[1] if i & 2 else a[1], b[2] if i & 4 else a[2]))
             for i in range(8)]
        quads = ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3))
        return [tri for q in quads for tri in ([c[q[0]], c[q[1]], c[q[2]]], [c[q[0]], c[q[2]], c[q[3]]])]
    if t == "cylinder":
        return _revolve(g["a"], g["b"], g["r"], g["r"])
    if t == "cone":
        return _revolve(g["a"], g["b"], g["r1"], g["r2"])
    if t == "disc":
        n = g["n"] / np.linalg.norm(g["n"])
        u = _perp(n)
        w = np.cross(n, u)
        rows = [[g["c"] + r * (math.cos(a) * u + math.sin(a) * w) for a in ang]
                for r in (g["hole"], g["r"])]
        return _grid_tris(rows, False)
    raise PovError(f"cannot turn {t} into a mesh")


def as_mesh(leaf):
    """A leaf as viewer-space triangles."""
    m = leaf["m"]
    return "mesh3d", [], [[swap(apply(m, p)) for p in tri] for tri in tessellate(leaf["type"], leaf["geom"])]


def place(leaf, patterned, focus):
    """(kind, nums, triangles or None) for a leaf."""
    t, g, m = leaf["type"], leaf["geom"], leaf["m"]
    a = m[:3, :3]
    if abs(np.linalg.det(a)) < 1e-12:
        raise PovError(f"{t} is squashed flat")
    pt = lambda p: list(swap(apply(m, p)))      # noqa: E731
    mesh = lambda: as_mesh(leaf)                # noqa: E731
    if t == "sphere":
        c, r = g["c"], abs(g["r"])
        s = _similar(a)
        if s:
            return "sphere3d", pt(c) + [r * s], None
        axes = [a[:, i] * r for i in range(3)]
        if all(abs(axes[i] @ axes[j]) < 1e-5 * np.linalg.norm(axes[i]) * np.linalg.norm(axes[j])
               for i, j in ((0, 1), (0, 2), (1, 2))):
            center = apply(m, c)
            tips = [list(swap(center + axes[i])) for i in (0, 2, 1)]    # viewer x, y, z
            return "ellipsoid3d", list(swap(center)) + tips[0] + tips[1] + tips[2], None
        return mesh()
    if t == "box":
        lo, hi = np.minimum(g["a"], g["b"]), np.maximum(g["a"], g["b"])
        if np.min(hi - lo) < 1e-6:
            return mesh()
        cols = [a[:, i] for i in range(3)]
        if not all(abs(cols[i] @ cols[j]) < 1e-5 * np.linalg.norm(cols[i]) * np.linalg.norm(cols[j])
                   for i, j in ((0, 1), (0, 2), (1, 2))):
            return mesh()
        base = [(lo[0], lo[1], lo[2]), (hi[0], lo[1], lo[2]), (hi[0], lo[1], hi[2]), (lo[0], lo[1], hi[2])]
        top = [(x, hi[1], z) for x, _y, z in base]
        return "cube3d", [v for p in base + top for v in pt(p)], None
    if t in ("cylinder", "cone"):
        p1, p2 = g["a"], g["b"]
        r1, r2 = (g["r"], g["r"]) if t == "cylinder" else (g["r1"], g["r2"])
        r1, r2 = abs(r1), abs(r2)
        if r2 > r1:                              # build from the wider end
            p1, p2, r1, r2 = p2, p1, r2, r1
        axis = p2 - p1
        if np.linalg.norm(axis) < 1e-9 or r1 <= 0:
            raise PovError(f"{t} has no size")
        frame = _round_frame(a, axis)
        if frame is None:
            return mesh()
        radial, along = frame
        center = apply(m, p1)
        radial = radial * r1
        base = list(swap(center)) + list(swap(center + radial))
        n = list(swap(along / np.linalg.norm(along)))
        height = float(np.linalg.norm(along))
        if abs(r1 - r2) < 1e-9 * r1:
            return "cylinder3d", base + [height] + n, None
        if r2 <= 0:
            return "cone3d", base + [height] + n, None
        return "truncatedcone3d", base + list(swap(center + along)) + [r2 / r1], None
    if t == "torus":
        R, r = abs(g["R"]), abs(g["r"])
        s = _similar(a)
        # a bent-tube torus is drawn in pieces, so a pattern would break at the joins
        if not s or patterned or not 0 < r < R:
            return mesh()
        center = apply(m, (0, 0, 0))
        ring = apply(m, (R, 0, 0))
        n = a @ np.array((0, 1.0, 0))
        return "curvedtorus3d", list(swap(center)) + list(swap(ring)) + [r * s, 4] \
            + list(swap(n / np.linalg.norm(n))), None
    if t == "plane":
        n = g["n"] / np.linalg.norm(g["n"])
        p = apply(m, n * g["d"])
        n2 = np.linalg.inv(a).T @ n
        n2 /= np.linalg.norm(n2)
        vp, vn = swap(p), swap(n2)
        center = focus - vn * float(np.dot(focus - vp, vn))      # the part of the plane in view
        return "plane3d", list(center) + list(vn), None
    if t == "disc":
        frame = _round_frame(a, g["n"])
        if frame is None or g["hole"] > 0:
            return mesh()
        center = apply(m, g["c"])
        n = np.linalg.inv(a).T @ g["n"]
        edge = center + frame[0] * abs(g["r"])
        return "circle3d", list(swap(center)) + list(swap(edge)) + list(swap(n / np.linalg.norm(n))), None
    return mesh()


# ----------------------------------------------------------------------------
# public entry points
# ----------------------------------------------------------------------------
def read(path):
    """Read a .pov file.  Returns a dict:
      objects  [{name, kind, nums, tris, color, mat_key, group, csg}]
      materials {mat_key: {"apps": [...]}}   (materials to keep as written)
      camera, lights, render, skipped, notes, files (image maps to copy)"""
    folder = os.path.dirname(os.path.abspath(path))
    with open(path, encoding="utf-8", errors="replace") as f:
        src = f.read()
    p = Parser(folder)
    p.run(src)

    leaves, counter = [], {}
    for node in p.nodes:
        try:
            leaves += flatten(node, (), counter)
        except PovError as exc:
            p.skip(str(exc))
    if len(leaves) > MAX_OBJECTS:
        p.skip(f"objects after the first {MAX_OBJECTS}")
        leaves = leaves[:MAX_OBJECTS]

    cam = p.camera
    focus = np.array(cam["target"] if cam else (0, 0, 0), float)
    look = Look(p)
    objects, materials, names, key_name = [], {}, set(), {}
    counts = {}
    for leaf in leaves:
        apps = list(leaf["apps"])
        have = {k for k, _s, _a in apps}
        if not have & {"texture", "material"}:
            for kind in ("pigment", "finish", "normal"):
                if kind not in have and kind in p.defaults:
                    apps.append((kind, p.defaults[kind], identity()))
        try:
            color, plain, patterned = look.describe(apps) if apps else ("#000000", True, False)
            kind, nums, tris = place(leaf, patterned, focus)
        except (PovError, ValueError, np.linalg.LinAlgError) as exc:
            p.skip(str(exc))
            continue
        base = clean_name(leaf["name"]) if leaf["name"] else None
        stem = base or leaf["type"]
        counts[stem] = counts.get(stem, 0) + 1
        name = stem if base and counts[stem] == 1 else f"{stem}{counts[stem]}"
        while name in names:
            counts[stem] += 1
            name = f"{stem}{counts[stem]}"
        names.add(name)
        key_name[leaf["key"]] = name
        obj = {"name": name, "kind": kind, "nums": [float(v) for v in nums], "tris": tris,
               "color": color, "mat_key": None, "group": "/".join(leaf["group"]), "csg": None,
               "_csg": leaf["csg"]}
        if apps and not plain:
            obj["mat_key"] = name
            materials[name] = apps
        objects.append(obj)
    for obj in objects:
        csg = obj.pop("_csg")
        if csg:
            op, (how, ref), tool_group = csg
            target = "@" + ref if how == "@" else key_name.get(ref)
            if target:
                obj["csg"] = (op, target, tool_group)

    # an infinite plane needs a square to stand for it in the viewer: big enough to carry the rest
    reach = [np.linalg.norm(np.array(o["nums"][:3]) - focus)
             for o in objects if o["kind"] != "plane3d" and o["tris"] is None]
    reach += [np.linalg.norm(v - focus) for o in objects if o["tris"] for tri in o["tris"] for v in tri]
    size = float(min(max(10.0, 3 * max(reach, default=0.0)), 200.0))
    for o in objects:
        if o["kind"] == "plane3d":
            o["nums"].append(size)

    render = {k: v for k, v in p.settings.items() if k in ("radiosity", "photons", "max_trace")}
    fog = p.settings.get("fog")
    if fog:
        value = fog.pop("fog_color_value", None)
        render.update(fog)
        if value is not None:
            render["fog_color"] = hex_color(value)
    # what POV-Ray assumes when the file does not say: linear from #version 3.7 on, else sRGB
    gamma = p.gamma or (1.0 if p.version is not None and p.version >= 3.7 else "srgb")
    if gamma != 1.0:
        render["gamma"] = gamma
    sky = p.settings.get("sky_colors")
    bg = p.background.v if p.background is not None else np.zeros(5)
    render["sky"] = "gradient"                          # a background color = a one-color sky
    render["sky_horizon"] = hex_color(sky[0] if sky else bg)
    render["sky_top"] = hex_color(sky[1] if sky else bg)

    files = []
    for source in [src] + p.declares:
        for name in re.findall(r'image_map\s*\{[^}"]*"([^"]+)"', source):
            full = os.path.join(folder, name)
            if os.path.isfile(full) and full not in files:
                files.append(full)
    if not cam:
        p.note("no camera in the file - the view was fitted to the objects")
    if not p.lights:
        p.note("no lights in the file - the viewer's default lights are used")
    skipped = [f"{what}" + (f"  (x{n})" if n > 1 else "") for what, n in p.skipped.items()]
    return {"objects": objects, "materials": materials, "camera": cam, "lights": p.lights,
            "render": render, "skipped": skipped, "notes": p.notes, "files": files,
            "libs": p.libs, "declares": p.declares}


def exported_frame(item):
    """The matrix viewer3d's POV export applies to this object's material (identity if none)."""
    probe = {**item, "mat": "lib:probe.inc:material:ProbeMaterial", "mat_scale": 1.0}
    text = pov_export.shape_pov(probe, lambda _c: (128, 128, 128), set())
    hit = re.search(r"ProbeMaterial\s*matrix <([^>]*)>", text)
    return matrix_m([float(v) for v in hit.group(1).split(",")]) if hit else identity()


def material_text(name, apps, frame):
    """#declare one material, undoing the matrix the exporter will add around it."""
    inner = lambda s: s[s.index("{") + 1:s.rindex("}")].strip()      # noqa: E731
    textures, loose, other, loose_m = [], [], [], identity()
    for kind, source, after in apps:
        moved = "" if np.allclose(after, identity()) else "\n    " + matrix_text(after)
        if kind == "texture":
            textures.append([source[source.index("{") + 1:source.rindex("}")].strip(), moved])
        elif kind in ("pigment", "normal", "finish"):
            loose.append(source)
            loose_m = after
        elif kind == "material":
            other.append(inner(source) + moved)
        elif kind == "interior" or not moved:          # POV refuses a transform inside interior {}
            other.append(source)
        else:
            other.append(source[:source.rindex("}")] + moved + "\n}")
    if loose:
        if textures:
            textures[-1][0] += "\n    " + "\n    ".join(loose)
        else:
            moved = "" if np.allclose(loose_m, identity()) else "\n    " + matrix_text(loose_m)
            textures.append(["\n    ".join(loose), moved])
    parts = [o for o in other if o.lstrip()[:7] not in ("interio",)]      # material {..} bodies first
    parts += [f"texture {{\n    {body}{moved}\n  }}" for body, moved in textures]
    parts += [o for o in other if o.lstrip()[:7] == "interio"]
    if not np.allclose(frame, identity()) and abs(np.linalg.det(frame)) > 1e-12:    # flat: leave it
        parts.append(matrix_text(np.linalg.inv(frame)))
    return f"#declare {name} = material {{\n  " + "\n  ".join(parts) + "\n}\n"


def include_text(result, source_name, material_names, items):
    """The include file holding the kept materials.
    material_names {mat_key: POV name}; items {mat_key: the viewer's pov item}."""
    out = [f"// Materials kept from {source_name} (imported by viewer3d)."]
    out += [f'#include "{lib}"' for lib in result["libs"]]
    out += result["declares"]
    for key, pov_name in material_names.items():
        frame = exported_frame(items[key]) if key in items else identity()
        out.append(material_text(pov_name, result["materials"][key], frame))
    return "\n".join(out) + "\n"
