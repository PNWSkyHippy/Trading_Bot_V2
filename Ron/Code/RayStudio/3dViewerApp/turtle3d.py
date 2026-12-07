"""turtle3d.py - a 3D LOGO for the viewer.  Pure numpy, no Tk.

A turtle walks in 3D leaving tubes, stamps its shape, fills solid polygons, writes 3D text,
and whole sub-assemblies (PART) can be placed again and again - mirrored, scaled - nested
into torso / head / arm hierarchies.  Output is triangle meshes grouped by instance path, so
it rides the viewer's colour / transform / Taichi / POV-Ray / STL rails unchanged.

This module is the LANGUAGE (tokenizer, parser, interpreter).  The turtle machinery itself -
every command, undo, fills, stamps, events - lives in turtle_core.Studio, shared with the
Python API (`turtle_core.Turtle`, 2D-turtle method names) and the viewer's Turtle Studio.
Geometry (tubes, slabs, hulls, shapes, text, watertight bake) is turtle_geom.

A program is plain text, so a Python script can write one (fractals, equations ...):
    import turtle3d
    turtle3d.run_file("mickey.logo", session)          # -> scene entries (Session or App)
    facets = turtle3d.facets(open("x.logo").read())    # -> [(a,b,c,normal)] for STL/OBJ
    lg = turtle3d.Logo(); lg.exec("fd 10  rt 90  fd 10")   # persistent: lg.st is the Studio

Language (case-insensitive; ';' or '#' starts a comment; free-form whitespace)
  Frame     turtle starts at 0,0,0 facing +X, left = +Y, up = +Z
  Move      fd n | bk n | goto x y z | teleport x y z | setx/sety/setz v | home | pu | pd
  Turn      rt a | lt a (= yaw a)   up a | down a (= pitch a)   roll a   (bank, + = right)
  Absolute  setheading a | setpitch a | setroll a | setorientation h p r
  Curves    circle r | arc r extent | arcs r extent steps | circlev r | arcv r extent
            (circle/arc turn LEFT in the flat plane; circlev/arcv in the vertical one)
  Pen       pensize r (tube RADIUS) | width d (diameter) | pencolor c | fillcolor c | color c
            joints on|off | detail n (sides, default 12)    colours: name, #rrggbb or r g b
  Solids    cube s | box dx dy dz | sphere r | cylinder r h | cone r h | dot [d]
            (cube/sphere centred on the turtle; box/cylinder/cone run FORWARD from it)
  Mesh file loadstl "part.stl" [scale]   (STL or OBJ; its middle on the turtle, x/y/z along
            forward/left/up, fill colour.  Double or single quotes for names with spaces)
  Shapes    shape name | shapesize s | shapestretch sx sy sz | shear f | tilt a | stamp
            clearstamp id | clearstamps | clearstampn n | showturtle | hideturtle
            shapes: classic arrow turtle circle sphere square cube triangle cone cylinder pyramid
  Fill      beginfill  fd/rt ... endfill   fillmode auto|slab|hull|flat   fillthick t
            begin_poly ... end_poly  addshape name   (a polygon becomes a stampable shape)
  Text      write 'HELLO' | fontsize h              (3D stroke letters, in forward/up plane)
  Undo      undo | setundobuffer n | clear | reset | clearscreen | resetscreen
  Turtles   clone name | select name                 (several turtles share one drawing)
  Screen    degrees | radians | fullcircle n | mode standard|logo | colormode 1|255 | bgcolor c
  State     push | pop     queries (use in expressions or alone to print):
            xcor ycor zcor heading pitch roll isdown filling isvisible pensize width speed
            distance(x,y,z) towards(x,y,z) towardspitch(x,y,z)
  Control   repeat n [ ... ] | while expr [ ... ] | if expr [ ... ] else [ ... ]
            for i a b [ ... ] (step s) | make name expr | to name :a :b ... end | print ...
  Events    onkey 'a' [ ... ] | onclick [ ... ] | onscreenclick [ ... ] | ontimer ms [ ... ]
  Parts     part name :a :b ... endpart            (a reusable assembly, own local frame)
            place name [args] [as inst] [mirror l|f|u ...] [scale s]
            group name ... endgroup                 (just a folder in the scene tree)
            use file                                (splice in turtle_lib/file.logo or ./file.logo)
  Maths     + - * / % ^ ( ) comparisons == != < > <= >= ; sin cos tan asin acos atan atan2
            (degrees), sqrt abs min max int floor ceil round pow exp log rand hypot pi

  `place` puts a copy of the part at the turtle's position and orientation.  Local axes of
  a part are f (forward = its x), l (left = its y), u (up = its z).  `mirror l` flips the
  copy left<->right, so a left arm built at +l becomes the right arm.  Instances become
  groups: "mickey/torso/head/ear_l" and each (instance, colour) becomes one mesh3d entry.
"""
import math
import os
import random
import re
import time

import numpy as np

import turtle_geom as G
from turtle_core import (COMMANDS, QUERIES, QUERY_FUNCS, MAX_DEPTH, MAX_STEPS, Chunk, Screen,  # noqa: F401
                         Studio, Turtle, TurtleError, TState, baked, default_studio, merged,
                         orient_matrix, orient_of, reset_default)

HERE = os.path.dirname(os.path.abspath(__file__))
LIB_DIR = os.path.join(HERE, "turtle_lib")

# ---------------------------------------------------------------- tokenizer
_TOK = re.compile(r"""\s*(?:
    (?P<num>\d+\.?\d*(?:[eE][-+]?\d+)?|\.\d+)
  | (?P<str>'[^']*')
  | (?P<hex>\#[0-9A-Fa-f]{3}(?:[0-9A-Fa-f]{3})?(?![0-9A-Za-z_]))
  | (?P<word>[:"]?[A-Za-z_][A-Za-z0-9_]*)
  | (?P<op><=|>=|==|!=|[-+*/%^(),<>=\[\]])
)""", re.X)
_HEX_AT = re.compile(r"#[0-9A-Fa-f]{3}(?:[0-9A-Fa-f]{3})?(?![0-9A-Za-z_])")
_COLOR_PREV = re.compile(r"\b(?:color|pencolor|fillcolor|bgcolor)\s+$", re.I)


_NAME_AFTER = ("shape", "addshape", "register_shape", "use")   # a name follows, may start with a digit
_DIGIT_NAME = re.compile(r"\s*(\d+[A-Za-z_][A-Za-z0-9_]*)")
# after loadstl: a "double quoted" path, or a bare name that ends in a mesh extension
_PATH_ARG = re.compile(r'\s*(?:"([^"]*)"|([^\s\[\]\'"]+\.(?:stl|stla|obj))(?=[\s\]]|$))', re.I)
_PATH_PREV = re.compile(r"\bloadstl\s+$", re.I)


def _strip_comment(raw):
    """Cut a line at its comment: ';' or '#', except inside 'quotes', a "loadstl path" or a #hex
    colour after `color`."""
    q, skip = False, -1
    for i, ch in enumerate(raw):
        if i <= skip:
            continue
        if not q and ch not in " \t":
            m =_PATH_PREV.search(raw[:i]) and _PATH_ARG.match(raw, i)
            if m:
                skip = m.end() - 1
                continue
        if ch == "'":
            q = not q
        elif not q:
            if ch == ";":
                return raw[:i]
            if ch == "#" and not (_HEX_AT.match(raw, i) and _COLOR_PREV.search(raw[:i])):
                return raw[:i]
    return raw


def tokenize(text):
    """Text -> [(kind, value, line, flag)]; kind = num | word | str | op.
    flag: an op glued to what follows it (" -3"), or a word written with a leading ':'."""
    toks = []
    for ln, raw in enumerate(text.splitlines(), 1):
        line = _strip_comment(raw)
        pos = 0
        while pos < len(line):
            if not line[pos:].strip():
                break
            if toks and toks[-1][2] == ln and toks[-1][1] == "loadstl":
                p = _PATH_ARG.match(line, pos)
                if p:
                    toks.append(("str", p.group(1) if p.group(1) is not None else p.group(2), ln, False))
                    pos = p.end()
                    continue
            d = _DIGIT_NAME.match(line, pos)
            if d and toks and toks[-1][2] == ln and toks[-1][1] in _NAME_AFTER:
                toks.append(("word", d.group(1).lower(), ln, False))      # e.g. addshape 3drect
                pos = d.end()
                continue
            m = _TOK.match(line, pos)
            if not m:
                raise TurtleError(f"line {ln}: can't read '{line[pos:].strip()[:20]}'")
            start, pos = m.start(m.lastgroup), m.end()
            glued = (start > 0 and line[start - 1] in " \t" and pos < len(line)
                     and line[pos] not in " \t")      # " -3": a new (negative) argument
            if m.group("num") is not None:
                toks.append(("num", float(m.group("num")), ln, False))
            elif m.group("str") is not None:
                toks.append(("str", m.group("str")[1:-1], ln, False))
            elif m.group("hex") is not None:
                toks.append(("word", m.group("hex").lower(), ln, False))
            elif m.group("word") is not None:
                w = m.group("word")
                toks.append(("word", w.lower().lstrip(':"'), ln, w[0] == ":"))
            else:
                toks.append(("op", m.group("op"), ln, glued))
    return toks


def _splice_uses(toks, base_dir, seen=()):
    out, i = [], 0
    while i < len(toks):
        t = toks[i]
        if t[0] == "word" and t[1] == "use" and i + 1 < len(toks):
            name = str(toks[i + 1][1])
            path = _find_lib(name, base_dir)
            if path in seen:
                raise TurtleError(f"line {t[2]}: circular use '{name}'")
            with open(path, "r", encoding="utf-8") as fh:
                sub = tokenize(fh.read())
            out += _splice_uses(sub, os.path.dirname(path), seen + (path,))
            i += 2
            continue
        out.append(t)
        i += 1
    return out


def _find_lib(name, base_dir):
    cands = []
    for d in (base_dir, LIB_DIR):
        if d:
            cands += [os.path.join(d, name), os.path.join(d, name + ".logo")]
    for c in cands:
        if os.path.isfile(c):
            return c
    raise TurtleError(f"use: no library '{name}' (looked in {base_dir or '.'} and turtle_lib/)")


# ---------------------------------------------------------------- parser
# canonical command table comes from turtle_core; the language also takes these optional args
OPTIONAL = {"dot": "N", "clone": "W"}
KEYWORDS = {"repeat", "while", "if", "else", "for", "step", "make", "let", "to", "end", "part",
            "endpart", "group", "endgroup", "place", "use", "print", "onkey", "onkeypress",
            "onkeyrelease", "onclick", "onscreenclick", "ontimer"}
FUNCS = {
    "sin": lambda a: math.sin(math.radians(a)), "cos": lambda a: math.cos(math.radians(a)),
    "tan": lambda a: math.tan(math.radians(a)), "asin": lambda a: math.degrees(math.asin(a)),
    "acos": lambda a: math.degrees(math.acos(a)), "atan": lambda a: math.degrees(math.atan(a)),
    "atan2": lambda a, b: math.degrees(math.atan2(a, b)), "hypot": math.hypot,
    "sqrt": math.sqrt, "abs": abs, "min": min, "max": max, "int": lambda a: float(int(a)),
    "floor": lambda a: float(math.floor(a)), "ceil": lambda a: float(math.ceil(a)),
    "round": lambda a: float(round(a)), "pow": pow, "exp": math.exp, "log": math.log,
    "rand": lambda a=1.0, b=None: random.uniform(a, b) if b is not None else random.uniform(0, a),
}
CONSTS = {"pi": math.pi, "true": 1.0, "false": 0.0}
PLACE_KW = ("as", "mirror", "scale")
_EVENT_KEYS = ("onkey", "onkeypress", "onkeyrelease")


class Parser:
    def __init__(self, toks, arity=None):
        self.t = toks
        self.i = 0
        self.arity = dict(arity or {})       # user to/part name -> parameter count
        self._prescan()

    def _prescan(self):
        """Read every to/part header first, so a procedure can be called before its definition."""
        t = self.t
        defs = [i for i, tk in enumerate(t)
                if tk[0] == "word" and tk[1] in ("to", "part") and i + 1 < len(t)]
        for i in defs:
            self.arity.setdefault(t[i + 1][1], 0)
        self.headers = {i: self._params(i + 2, t[i][2]) for i in defs}   # `to` index -> names
        for i, names in self.headers.items():
            self.arity[t[i + 1][1]] = len(names)

    def _params(self, i, ln):
        """Parameter names of a to/part header, from token `i` on line `ln`.  If the body starts on
        the next line, every word is a name.  If it follows on the same line, the names are the
        :words, then any other words up to the first command."""
        j = i
        while j < len(self.t) and self.t[j][2] == ln:
            j += 1
        rest = self.t[i:j]
        one_line = any(tk[0] != "word" or tk[1] in ("end", "endpart") for tk in rest)
        names = []
        for kind, value, _, colon in rest:
            if kind != "word" or value in ("end", "endpart"):
                break
            if one_line and not colon and (self._stmt_word(value) or value in QUERIES):
                break
            names.append(value)
        return names

    # -- plumbing
    def peek(self):
        return self.t[self.i] if self.i < len(self.t) else ("eof", None, 0, False)

    def take(self):
        tk = self.peek()
        self.i += 1
        return tk

    def is_op(self, v):
        tk = self.peek()
        return tk[0] == "op" and tk[1] == v

    def expect_op(self, v):
        tk = self.take()
        if tk[0] != "op" or tk[1] != v:
            raise TurtleError(f"line {tk[2]}: expected '{v}'")

    def word(self):
        tk = self.take()
        if tk[0] != "word":
            raise TurtleError(f"line {tk[2]}: expected a name")
        return tk[1]

    def _stmt_word(self, w):
        return w in COMMANDS or w in KEYWORDS or w in self.arity

    def _expr_start(self, ln):
        """True if the next token begins an expression on line `ln` (for optional arguments)."""
        tk = self.peek()
        if tk[0] == "eof" or tk[2] != ln:
            return False
        if tk[0] == "num":
            return True
        if tk[0] == "op":
            return tk[1] in ("(", "-", "+")
        return tk[0] == "word" and not self._stmt_word(tk[1])

    # -- expressions (precedence climbing)
    def expr(self):
        return self._cmp()

    def _cmp(self):
        a = self._add()
        while self.peek()[0] == "op" and self.peek()[1] in ("<", ">", "<=", ">=", "==", "!=", "="):
            op = self.take()[1]
            a = ("bin", "==" if op == "=" else op, a, self._add())
        return a

    def _add(self):
        a = self._mul()
        while self.peek()[0] == "op" and self.peek()[1] in ("+", "-") and not self.peek()[3]:
            a = ("bin", self.take()[1], a, self._mul())
        return a

    def _mul(self):
        a = self._pow()
        while self.peek()[0] == "op" and self.peek()[1] in ("*", "/", "%"):
            a = ("bin", self.take()[1], a, self._pow())
        return a

    def _pow(self):
        a = self._unary()
        if self.is_op("^"):
            self.take()
            return ("bin", "^", a, self._pow())
        return a

    def _unary(self):
        if self.is_op("-"):
            self.take()
            return ("neg", self._unary())
        if self.is_op("+"):
            self.take()
            return self._unary()
        return self._atom()

    def _atom(self):
        tk = self.take()
        if tk[0] == "num":
            return ("num", tk[1])
        if tk[0] == "op" and tk[1] == "(":
            e = self.expr()
            self.expect_op(")")
            return e
        if tk[0] == "word":
            if self.is_op("(") and (tk[1] in FUNCS or tk[1] in QUERY_FUNCS):
                self.take()
                args = []
                if not self.is_op(")"):
                    args.append(self.expr())
                    while self.is_op(","):
                        self.take()
                        args.append(self.expr())
                self.expect_op(")")
                return ("call" if tk[1] in FUNCS else "qcall", tk[1], args)
            return ("var", tk[1], tk[2])
        if tk[0] == "str":
            raise TurtleError(f"line {tk[2]}: a quoted text is not a number")
        raise TurtleError(f"line {tk[2]}: expected a number or variable")

    # -- statements
    def block(self):
        self.expect_op("[")
        out = []
        while not self.is_op("]"):
            if self.peek()[0] == "eof":
                raise TurtleError("missing ']'")
            out.append(self.stmt())
        self.take()
        return out

    def body(self, *enders):
        out = []
        while True:
            tk = self.peek()
            if tk[0] == "eof":
                raise TurtleError(f"missing '{enders[0]}'")
            if tk[0] == "word" and tk[1] in enders:
                self.take()
                return out
            out.append(self.stmt())

    def program(self):
        out = []
        while self.peek()[0] != "eof":
            out.append(self.stmt())
        return out

    def _arg(self, kind, ln):
        """One command argument of the given kind letter."""
        if kind == "n":
            return self.expr()
        tk = self.peek()
        if kind == "w":
            tk = self.take()
            if tk[0] in ("word", "str"):
                return str(tk[1])
            if tk[0] == "num":
                return f"{tk[1]:g}"
            raise TurtleError(f"line {tk[2]}: expected a name")
        if kind == "s":
            if tk[0] in ("str", "word"):
                self.take()
                return str(tk[1])
            return ("fmt", self.expr())
        if kind == "c":
            if tk[0] in ("word", "str"):
                self.take()
                return str(tk[1])
            return ("rgb", [self.expr(), self.expr(), self.expr()])
        raise TurtleError(f"line {ln}: internal: bad argument kind '{kind}'")

    def stmt(self):
        tk = self.take()
        if tk[0] != "word":
            raise TurtleError(f"line {tk[2]}: unexpected '{tk[1]}'")
        w, ln = tk[1], tk[2]
        if w in QUERIES and (w not in COMMANDS or not self._expr_start(ln)):
            return ("print", [("var", w, ln)], ln)          # a bare query: print it
        if w == "loadstl":                       # file name, then an optional scale
            nxt = self.peek()
            if nxt[2] != ln or nxt[0] not in ("str", "word"):
                raise TurtleError(f'line {ln}: loadstl needs a file name, e.g. loadstl "part.stl"')
            args = [self._arg("s", ln)]
            if self._expr_start(ln):
                args.append(self.expr())
            return ("cmd", "loadstl", args, ln)
        if w in COMMANDS:
            canon, kinds = COMMANDS[w]
            opt = OPTIONAL.get(canon, "")
            if opt:
                args = []
                if opt == "N" and self._expr_start(ln):
                    args.append(self.expr())
                elif opt == "W" and self.peek()[2] == ln and (
                        self.peek()[0] == "str" or (self.peek()[0] == "word"
                                                    and not self._stmt_word(self.peek()[1]))):
                    args.append(self._arg("w", ln))
                return ("cmd", canon, args, ln)
            return ("cmd", canon, [self._arg(k, ln) for k in kinds], ln)
        if w == "repeat":
            return ("repeat", self.expr(), self.block(), ln)
        if w == "while":
            return ("while", self.expr(), self.block(), ln)
        if w == "if":
            cond, yes, no = self.expr(), self.block(), []
            if self.peek()[0] == "word" and self.peek()[1] == "else":
                self.take()
                no = self.block()
            return ("if", cond, yes, no, ln)
        if w == "for":
            var = self.word()
            a, b, step = self.expr(), self.expr(), ("num", 1.0)
            if self.peek()[0] == "word" and self.peek()[1] == "step":
                self.take()
                step = self.expr()
            return ("for", var, a, b, step, self.block(), ln)
        if w in ("make", "let"):
            return ("make", self.word(), self.expr(), ln)
        if w == "print":
            items = [self._arg("s" if self.peek()[0] == "str" else "n", ln)]
            while self.is_op(","):
                self.take()
                items.append(self._arg("s" if self.peek()[0] == "str" else "n", ln))
            return ("print", items, ln)
        if w in _EVENT_KEYS:
            key = self._arg("w", ln).lower()
            return ("on", w, key, self.block(), ln)
        if w in ("onclick", "onscreenclick"):
            return ("on", w, None, self.block(), ln)
        if w == "ontimer":
            return ("ontimer", self.expr(), self.block(), ln)
        if w in ("to", "part"):
            params = self.headers.get(self.i - 1, [])
            name = self.word()
            self.i += len(params)
            body = self.body("end" if w == "to" else "endpart")
            return ("def", w, name, params, body, ln)
        if w == "group":
            return ("group", self.word(), self.body("endgroup"), ln)
        if w == "place":
            name = self.word()
            if name not in self.arity:
                raise TurtleError(f"line {ln}: place: no part named '{name}' (define it first)")
            args = [self.expr() for _ in range(self.arity[name])]
            inst, mirror, scale = None, "", 1.0
            while self.peek()[0] == "word" and self.peek()[1] in PLACE_KW:
                kw = self.take()[1]
                if kw == "as":
                    inst = self.word()
                elif kw == "mirror":
                    mirror += self.word()
                    while self.peek()[0] == "word" and self.peek()[1] in ("l", "f", "u"):
                        mirror += self.take()[1]
                else:
                    scale = self.expr()
            return ("place", name, args, inst, mirror, scale, ln)
        if w in self.arity:
            return ("call", w, [self.expr() for _ in range(self.arity[w])], ln)
        raise TurtleError(f"line {ln}: unknown command '{w}'")


# ---------------------------------------------------------------- interpreter
class Logo:
    """A persistent LOGO interpreter on a Studio: definitions, variables and the drawing survive
    between exec() calls, so a console can feed it one line at a time."""

    def __init__(self, studio=None, base_dir=None):
        self.st = studio or Studio()
        self.defs = {}
        self.arity = {}
        self.genv = {}
        self.counter = {}
        self.depth = 0
        self.steps = 0
        self.base_dir = base_dir

    # -- expression eval
    def ev(self, n, env):
        k = n[0]
        if k == "num":
            return n[1]
        if k == "var":
            name = n[1]
            for scope in reversed(env):
                if name in scope:
                    return scope[name]
            if name in CONSTS:
                return CONSTS[name]
            if name in QUERIES:
                return self.st.query(name)
            raise TurtleError(f"line {n[2]}: '{name}' has no value (use make {name} ...)")
        if k == "neg":
            return -self.ev(n[1], env)
        if k == "call":
            try:
                return float(FUNCS[n[1]](*[self.ev(a, env) for a in n[2]]))
            except (ValueError, ZeroDivisionError, OverflowError, TypeError) as exc:
                raise TurtleError(f"maths error in {n[1]}(): {exc}")
        if k == "qcall":
            return float(self.st.query(n[1], *[self.ev(a, env) for a in n[2]]))
        op, a, b = n[1], self.ev(n[2], env), self.ev(n[3], env)
        try:
            if op == "+":
                return a + b
            if op == "-":
                return a - b
            if op == "*":
                return a * b
            if op == "/":
                return a / b
            if op == "%":
                return math.fmod(a, b)
            if op == "^":
                return a ** b
        except (ZeroDivisionError, OverflowError, ValueError) as exc:
            raise TurtleError(f"maths error in '{a} {op} {b}': {exc}")
        return float({"<": a < b, ">": a > b, "<=": a <= b, ">=": a >= b,
                      "==": abs(a - b) < 1e-9, "!=": abs(a - b) >= 1e-9}[op])

    def _arg(self, a, env):
        if isinstance(a, str):
            return a
        if a[0] == "rgb":
            return tuple(self.ev(x, env) for x in a[1])
        if a[0] == "fmt":
            return f"{self.ev(a[1], env):g}"
        return self.ev(a, env)

    # -- definitions
    def predefine(self, stmts):
        for s in stmts:
            if s[0] == "def":
                self.defs[s[2]] = s
            elif s[0] == "group":
                self.predefine(s[2])

    # -- execution
    def run(self, stmts, env):
        for s in stmts:
            self.steps += 1
            if self.steps > MAX_STEPS:
                raise TurtleError("program too long (step limit hit - infinite loop?)")
            self.execute(s, env)

    def execute(self, s, env):
        k, st = s[0], self.st
        if k == "cmd":
            vals = [self._arg(a, env) for a in s[2]]
            try:
                r = st.do(s[1], *vals)
            except TurtleError as exc:
                msg = str(exc)
                raise TurtleError(msg if msg.startswith("line ") else f"line {s[3]}: {msg}")
            if s[1] == "stamp":
                env[-1]["stampid"] = float(r)
        elif k == "repeat":
            for _ in range(int(round(self.ev(s[1], env)))):
                self.run(s[2], env)
        elif k == "while":
            while self.ev(s[1], env):
                self.run(s[2], env)
        elif k == "if":
            self.run(s[2] if self.ev(s[1], env) else s[3], env)
        elif k == "for":
            a, b, step = self.ev(s[2], env), self.ev(s[3], env), self.ev(s[4], env)
            if step == 0:
                raise TurtleError(f"line {s[-1]}: for: step is 0")
            v = a
            scope = {}
            env2 = env + [scope]
            while (v <= b + 1e-9) if step > 0 else (v >= b - 1e-9):
                scope[s[1]] = v
                self.run(s[5], env2)
                v += step
        elif k == "make":
            env[-1][s[1]] = self.ev(s[2], env)
        elif k == "print":
            vals = [a if isinstance(a, str) else (f"{self.ev(a, env):g}" if a[0] != "fmt"
                                                  else self._arg(a, env)) for a in s[1]]
            line = " ".join(vals)
            st.log.append(line)
            st._hook("print", line)
        elif k == "def":
            self.defs[s[2]] = s
        elif k == "group":
            keep = st.path
            st.path = keep + (s[1],)
            try:
                self.run(s[2], env)
            finally:
                st.path = keep
        elif k == "call":
            d = self.defs.get(s[1])
            if not d:
                raise TurtleError(f"line {s[3]}: '{s[1]}' is not defined")
            self.depth += 1
            if self.depth > MAX_DEPTH:
                self.depth = 0
                raise TurtleError("recursion too deep")
            scope = dict(zip(d[3], [self.ev(a, env) for a in s[2]]))
            try:
                self.run(d[4], [{}, scope])          # procedures see only their own args
            finally:
                self.depth = max(0, self.depth - 1)
        elif k == "place":
            self.place(s, env)
        elif k == "on":
            self._on(s, env)
        elif k == "ontimer":
            st.ontimer(self._closure(s[2], env, st.t.name, ()), int(self.ev(s[1], env)))

    def _closure(self, stmts, env, turtle, argnames):
        """A Python callable that runs a command block as `turtle`, binding args to variables."""
        def fn(*a):
            st = self.st
            keep = st._cur
            st._cur = st.turtles.get(turtle, keep)
            try:
                self.run(stmts, env + [dict(zip(argnames, a))])
            finally:
                st._cur = keep
        return fn

    def _on(self, s, env):
        st = self.st
        _k, kind, key, stmts, _ln = s
        if kind in _EVENT_KEYS:
            st.on({"onkey": "key", "onkeypress": "keypress", "onkeyrelease": "keyrelease"}[kind],
                  key, self._closure(stmts, env, st.t.name, ()), add=True)
        elif kind == "onclick":
            st.on("click", (st.t.name, 1), self._closure(stmts, env, st.t.name, ("clickx", "clicky", "clickz")))
        else:
            st.on("screenclick", 1, self._closure(stmts, env, st.t.name, ("clickx", "clicky", "clickz")))

    def place(self, s, env):
        _, name, args, inst, mirror, scale, ln = s
        st = self.st
        d = self.defs.get(name)
        if not d or d[1] != "part":
            raise TurtleError(f"line {ln}: '{name}' is not a part")
        tu = st.t
        base_name = inst or name
        n = self.counter.get((st.path, base_name), 0)
        self.counter[(st.path, base_name)] = n + 1
        iname = base_name if n == 0 else f"{base_name}_{n + 1}"
        F = np.diag([-1.0 if "f" in mirror else 1.0, -1.0 if "l" in mirror else 1.0,
                     -1.0 if "u" in mirror else 1.0])
        k = float(self.ev(scale, env) if isinstance(scale, tuple) else scale)
        R, t = st.base
        # a mirror reflects the whole placement (position and orientation) in the current
        # part's own frame, so a part placed at +l with `mirror l` lands at -l.
        child_base = (R @ F @ tu.A * k, R @ (F @ tu.p) + t)
        scope = dict(zip(d[3], [self.ev(a, env) for a in args]))
        child = st.child_state(tu)
        keep = (st._cur, st.base, st.path)
        st.begin_compound()                           # the whole part is ONE undo step
        st._cur, st.base, st.path = child, child_base, st.path + (iname,)
        self.depth += 1
        if self.depth > MAX_DEPTH:
            self.depth = 0
            raise TurtleError("recursion too deep")
        try:
            self.run(d[4], [{}, scope])
        finally:
            self.depth = max(0, self.depth - 1)
            st._cur, st.base, st.path = keep
            st.end_compound()

    # -- entry point
    def exec(self, text, base_dir=None):
        """Parse and run `text` (any number of statements); definitions and variables persist."""
        toks = _splice_uses(tokenize(text), base_dir or self.base_dir)
        prog = Parser(toks, self.arity)
        stmts = prog.program()
        self.arity.update(prog.arity)
        self.predefine(stmts)
        self.steps = 0
        self.st.steps = 0
        self.depth = 0
        self.st.script_dir = base_dir or self.base_dir
        self.run(stmts, [self.genv])


# ---------------------------------------------------------------- public API
def interpret(source, base_dir=None):
    """Run a program; returns the list of Chunk (path tuple, colour name, (T,3,3) triangles)."""
    lg = Logo(Studio(fill_thick=0.0), base_dir)
    lg.exec(source, base_dir)
    return lg.st.live()


def facets(source, base_dir=None, bake=False):
    """[(a,b,c,normal)] for the whole program - ready for mesh_io.write_stl / write_obj."""
    out = []
    chunks = interpret(source, base_dir)
    rows = [(p, c, t) for p, c, t, _i in baked(chunks)] if bake else merged(chunks)
    for _p, _c, tris in rows:
        out += _tri_facets(tris)
    return out


def _tri_facets(tris):
    out = []
    for a, b, c in tris:
        n = np.cross(b - a, c - a)
        ln = np.linalg.norm(n)
        if ln > 1e-14:
            out.append((a, b, c, n / ln))
    return out


def _entry_name(path, color, multi, taken, default="turtle"):
    base = (path[-1] if path else default)
    if multi:
        base += "_" + re.sub(r"[^\w]", "", color)
    name, i = base, 2
    while name in taken:
        name, i = f"{base}_{i}", i + 1
    return name


class CommitResult(str):
    """The one-line summary of commit()/run(), with counts: .made .tris .names .open .bad"""
    made = tris = 0
    names = open = bad = ()


def commit(studio, session, name_prefix="", bake=True, default_name="turtle", chunks=None):
    """Turn the studio's drawing into scene objects: one mesh3d entry per (instance, colour).

    With bake=True each entry's overlapping closed shells (tubes, joints, stamps, slabs) are
    unioned into ONE watertight solid, so it works with CSG / hollow / STL export.  Flat
    (open) sheets can't be watertight; they're kept and reported in .open.
    `session` is a commands3d.Session (or anything with .entries, .mesh_dir, ._rebuild)."""
    import mesh_io
    Entry = getattr(session, "Entry", None)
    if Entry is None:
        import viewer3d as V
        Entry = V.Entry
    chunks = studio.live() if chunks is None else chunks
    if bake:
        rows = baked(chunks)
    else:
        rows = [(p, c, t, {"closed": 0, "open": 0, "bad": 0, "baked": False}) for p, c, t in merged(chunks)]
    if not rows:
        return CommitResult("turtle drew nothing")
    os.makedirs(session.mesh_dir, exist_ok=True)
    by_path = {}
    for p, col, _t, _i in rows:
        by_path.setdefault(p, set()).add(col)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    taken = {e.name for e in session.entries}
    made, tris_n, names, openg, badg = 0, 0, [], [], []
    built = [(i, p, c, f, info) for i, (p, c, t, info) in enumerate(rows) for f in [_tri_facets(t)] if f]
    outer = _outer_group([p for _i, p, _c, _f, _n in built], session.entries, name_prefix, default_name)
    for idx, path, col, fac, info in built:
        name =name_prefix + _entry_name(path, col, len(by_path[path]) > 1, taken, default_name)
        taken.add(name)
        fn = f"turtle_{re.sub(r'[^A-Za-z0-9_.-]', '_', name)}_{stamp}_{idx}.stl"
        mesh_io.write_stl(os.path.join(session.mesh_dir, fn), [(name, fac)], binary=True, name=name)
        e = Entry("mesh3d", name, col, col, [])          # fill too: the 3D preview draws the fill colour
        e.mesh_src = fn
        e.group = "/".join(outer + tuple(path))
        session._rebuild(e)
        session.entries.append(e)
        made += 1
        tris_n += len(fac)
        names.append(name)
        if info.get("open"):
            openg.append(name)
        if info.get("bad"):
            badg.append(name)
    msg = f"turtle built {made} mesh object(s), {tris_n} triangles"
    if openg:
        msg += f"; open sheets (not watertight) in: {', '.join(openg)}"
    if badg:
        msg += f"; could not fuse: {', '.join(badg)}"
    if outer:
        msg += f"; grouped as '{outer[0]}'"
    r = CommitResult(msg)
    r.made, r.tris, r.names, r.open, r.bad = made, tris_n, tuple(names), tuple(openg), tuple(badg)
    r.group = outer[0] if outer else ""
    return r


def _outer_group(paths, entries, name_prefix, default_name):
    """() or (name,): the group that makes a several-object commit move as ONE object.

    Not needed for a single object, or when everything already sits under one group."""
    if len(paths) < 2 or (paths[0] and all(p[:1] == paths[0][:1] for p in paths)):
        return ()
    taken = {g for e in entries for g in (getattr(e, "group", "") or "").split("/") if g}
    taken.update(g for p in paths for g in p)
    base = re.sub(r"[^A-Za-z0-9_.-]+", "_", name_prefix).strip("_-.") or default_name
    name, n = base, 2
    while name in taken:
        name, n = f"{base}_{n}", n + 1
    return (name,)


def run(source, session, base_dir=None, name_prefix="", bake=True):
    """Interpret `source` and add its meshes to `session` as mesh3d entries.

    `session` is a commands3d.Session (or anything with .entries, .mesh_dir, ._rebuild).
    Returns a one-line summary (a CommitResult)."""
    lg = Logo(Studio(fill_thick=0.0), base_dir)
    lg.exec(source, base_dir)
    return commit(lg.st, session, name_prefix, bake)


def run_file(path, session, bake=True):
    with open(path, "r", encoding="utf-8") as fh:
        return run(fh.read(), session, base_dir=os.path.dirname(os.path.abspath(path)), bake=bake)


def main(argv=None):
    import sys
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) < 2:
        print("usage: turtle3d.py program.logo out.stl|out.obj|out.csv")
        return 2
    src, out = argv[0], argv[1]
    ext = os.path.splitext(out)[1].lower()
    if ext == ".csv":
        from commands3d import Session
        s = Session()
        print(run_file(src, s))
        print(s.save(out))
        return 0
    import mesh_io
    with open(src, "r", encoding="utf-8") as fh:
        fac = facets(fh.read(), os.path.dirname(os.path.abspath(src)), bake=True)
    groups = [("turtle", fac)]
    n = mesh_io.write_obj(out, groups) if ext == ".obj" else mesh_io.write_stl(out, groups)
    print(f"wrote {n} facets -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
