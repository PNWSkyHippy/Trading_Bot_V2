"""commands3d.py - headless command layer for the 3D viewer (Project 2 seed).

A GUI-free way to BUILD a scene from a sequence of plain-text draw commands and
read / write it as scene CSV or printable STL/OBJ.  It reuses the viewer's own
build / transform / save / collect code - all module-level in viewer3d, no Tk -
so a CLI or an MCP server can produce the exact same geometry the interactive
viewer does, without ever opening a window.

    from commands3d import Session
    sess = Session()
    sess.run('''
        add cylinder 6 40 at 0,0,0 color silver      # rocket body
        add cone 6 14 at 0,0,40 color red            # nose
        add box 2 8 10 at 7,0,4 color red name fin    # a fin
        rotate fin 45 on z
        export rocket.stl scale 2
    ''')

Verbs (one per line; '#' starts a comment):
    new
    add <shape> <nums...> [at x,y,z] [color c1 [c2]] [name <n>]
        shapes: cube <size> | box <dx> <dy> <dz> | sphere <r> |
                cylinder <r> <h> | cone <r> <h> |
                prism <sides> <r> <h> | pyramid <sides> <r> <h>
    import <file> [name <n>] [scale <s>]
    move <name> [by] <dx,dy,dz>
    rotate <name> <deg> on <x|y|z> [about center|origin|x,y,z]
    scale <name> <factor> [about center|origin|x,y,z]
    settle <name>           lowest point to Z = 0
    measure <a> [b]
    color <name> <c1> [c2]
    rename <old> <new>
    delete <name>
    list
    save <file.csv>
    open <file.csv>
    export <file.stl|.obj> [scale <s>] [only <name>[,<name>...]]
    turtle <file.logo>      run a 3D LOGO program (see turtle3d.py) -> grouped mesh objects
    group <name|@grp>[,<name>...] <group>   |  ungroup <name>[,<name>...]
    csg <tool|@grp> <combine|cut|overlap|none> <target|@grp>
    hollow <name> <wall> [none|top|bottom|both]      (mesh openings run along world Z)
    replicate <name|@grp> <n> [step dx,dy,dz] [size f] [group g]
    validate [name]         is each solid closed / watertight (printable)?

  Turtle studio (a live 3D turtle that persists between lines; same engine as the viewer's
  Tools > Turtle Studio window, see turtle_session.py):
    tt <LOGO...>            run one line of 3D LOGO on the studio turtle (fd rt up roll goto pensize
                            color circle sphere cylinder beginfill loadstl ... see MCP_REFERENCE.md)
    ttblock ... endtt       the lines between are ONE LOGO program (for to..end, repeat blocks)
    tundo [n]               undo the last n tt/ttblock steps      tclear = erase drawing, keep pose
    treset                  new turtle, empty drawing             tstats / tprops / tsource
    tset key=val ...        set properties: pencolor fillcolor pensize detail fillmode fillthick
                            speed shape joints pen visible x y z heading pitch roll
    tsave <f.logo> | tload <f.logo> [add]
    tcommit [prefix <p>] [nobake] [clear]     the drawing -> normal scene objects (mesh3d), which
                            then take move/rotate/scale/group/csg/hollow/replicate/export like any other

Shapes are centred on `at` (default origin); cylinders/cones/prisms/pyramids
stand up the +Z axis.  rotate/scale default to the object's own centre.
"""
import os
import re
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import viewer3d as V      # noqa: E402  module-level build/run_tf/parse_row/save_scene/load_scene
import solids3d           # noqa: E402
import mesh_io            # noqa: E402

num = V.num
Entry = V.Entry
_ADD_KW = ("at", "color", "name")


class CmdError(Exception):
    """A command that could not be carried out (reported per line, not fatal to a batch)."""


# ---- token / argument parsing ----------------------------------------------

def _tokens(line):
    """Split on whitespace but keep "double quoted" runs (for paths with spaces),
    leaving backslashes untouched so Windows paths survive."""
    return [a or b for a, b in re.findall(r'"([^"]*)"|(\S+)', line)]


def _isnum(tok):
    try:
        float(tok)
        return True
    except ValueError:
        return False


def _xyz(tok):
    parts = tok.split(",")
    if len(parts) != 3:
        raise CmdError(f"expected x,y,z but got '{tok}'")
    try:
        return tuple(float(p) for p in parts)
    except ValueError:
        raise CmdError(f"bad coordinate '{tok}'")


def _kv(tokens):
    """['pensize=2', 'pen=false', 'pencolor=red'] -> {'pensize': 2.0, 'pen': False, 'pencolor': 'red'}."""
    out = {}
    for t in tokens:
        if "=" not in t:
            raise CmdError(f"expected key=value but got '{t}'")
        k, v = t.split("=", 1)
        k, low = k.strip().lower(), v.strip().lower()
        if k in ("joints", "pen", "visible"):
            if low not in ("true", "false", "on", "off", "1", "0", "yes", "no"):
                raise CmdError(f"{k} wants true/false, not '{v}'")
            out[k] = low in ("true", "on", "1", "yes")
        elif k in ("pencolor", "fillcolor", "color", "fillmode", "shape"):
            out[k] = v.strip()
        else:
            try:
                out[k] = float(v)
            except ValueError:
                raise CmdError(f"{k} wants a number, not '{v}'")
    return out


def _pivot(tok):
    """A rotate/scale pivot token -> 'center' | 'origin' | (x,y,z)."""
    low = tok.lower()
    return low if low in ("center", "origin") else _xyz(tok)


# ---- shape number builders (match viewer3d.build's expected nums) -----------

def _cube_nums(size, c):
    s = size / 2.0
    cx, cy, cz = c
    base = [(cx - s, cy - s, cz - s), (cx + s, cy - s, cz - s),
            (cx + s, cy + s, cz - s), (cx - s, cy + s, cz - s)]
    top = [(x, y, cz + s) for (x, y, _z) in base]
    return [v for p in base + top for v in p]


def _box_nums(dx, dy, dz, c):
    hx, hy, hz = dx / 2.0, dy / 2.0, dz / 2.0
    cx, cy, cz = c
    base = [(cx - hx, cy - hy, cz - hz), (cx + hx, cy - hy, cz - hz),
            (cx + hx, cy + hy, cz - hz), (cx - hx, cy + hy, cz - hz)]
    top = [(x, y, cz + hz) for (x, y, _z) in base]
    return [v for p in base + top for v in p]


def _round_nums(r, h, c):
    """cylinder / cone: base centre, a base-edge point, height, +Z axis."""
    cx, cy, cz = c
    return [cx, cy, cz, cx + r, cy, cz, h, 0.0, 0.0, 1.0]


def _center_xyz(obj):
    """Best-effort world centre of a built object, for a baked scale pivot."""
    try:
        return tuple(float(v) for v in obj.get_center().get_xyz())
    except Exception:
        return (0.0, 0.0, 0.0)


# ---- the session ------------------------------------------------------------

def _bbox_mid(points):
    """Middle of the box around a list of xyz points (a group's centre)."""
    lo = [min(p[i] for p in points) for i in range(3)]
    hi = [max(p[i] for p in points) for i in range(3)]
    return tuple((a + b) / 2 for a, b in zip(lo, hi))


class Session:
    """An in-memory scene the commands build.  Pure data + viewer3d's builders."""

    def __init__(self, mesh_dir=None):
        self.entries = []
        self.mesh_dir = mesh_dir or V.MESH_DIR
        V.MESH_DIR = self.mesh_dir      # build() resolves mesh3d sidecars against this
        self._tt = None                 # the studio turtle (turtle_session.TurtleSession), made on first use

    # -- helpers
    def _unique(self, base):
        names = {e.name for e in self.entries}
        if base not in names:
            return base
        i = 2
        while f"{base}_{i}" in names:
            i += 1
        return f"{base}_{i}"

    def _find(self, name):
        for e in self.entries:
            if e.name == name:
                return e
        raise CmdError(f"no object named '{name}'")

    def _rebuild(self, e):
        """build + replay transforms (the GUI App.rebuild without the GUI / twins)."""
        obj = V.build(e)                                  # raises on bad geometry
        for row in e.transforms:
            V.run_tf(obj, V.parse_row(row), 1.0)
        e.obj = obj
        return obj

    # -- verbs
    def new(self):
        self.entries = []
        return "scene cleared"

    def add(self, shape, nums, at=(0, 0, 0), color=("", ""), name=None):
        shape = shape.lower()
        c1, c2 = (list(color) + ["", ""])[:2]

        def need(n):
            if len(nums) < n:
                raise CmdError(f"'{shape}' needs {n} number(s), got {len(nums)}")

        if shape == "cube":
            need(1); kind, n = "cube3d", _cube_nums(nums[0], at)
        elif shape == "box":
            need(3); kind, n = "cube3d", _box_nums(nums[0], nums[1], nums[2], at)
        elif shape == "sphere":
            need(1); kind, n = "sphere3d", [at[0], at[1], at[2], nums[0]]
        elif shape in ("cylinder", "cone"):
            need(2)
            kind = "cylinder3d" if shape == "cylinder" else "cone3d"
            n = _round_nums(nums[0], nums[1], at)
        elif shape in ("prism", "pyramid"):
            need(3)
            label = "Prism" if shape == "prism" else "Pyramid"
            kind, n = solids3d.add_nums(label, {
                "p": list(at), "e": [at[0] + nums[1], at[1], at[2]],
                "n": [0, 0, 1], "h": nums[2], "s": int(round(nums[0]))})
        else:
            raise CmdError(f"unknown shape '{shape}'")

        e = Entry(kind, self._unique(name or shape), c1, c2, n)
        self._rebuild(e)
        self.entries.append(e)
        return f"added {e.kind} '{e.name}'"

    def import_mesh(self, path, name=None, scale=1.0):
        if not os.path.isfile(path):
            raise CmdError(f"no such file: {path}")
        mesh_io.read_mesh(path)                            # validate before copying
        os.makedirs(self.mesh_dir, exist_ok=True)
        base = os.path.splitext(os.path.basename(path))[0] or "mesh"
        ext = os.path.splitext(path)[1].lower() or ".stl"
        dest = f"{base}_{time.strftime('%Y%m%d-%H%M%S')}{ext}"
        shutil.copyfile(path, os.path.join(self.mesh_dir, dest))
        e = Entry("mesh3d", self._unique(name or base), "white", "teal", [])
        e.mesh_src = dest
        if scale and abs(scale - 1.0) > 1e-12:
            e.transforms.append(["scale", num(scale)])
        self._rebuild(e)
        self.entries.append(e)
        return f"imported '{e.name}' ({len(e.obj.tris)} tris) from {os.path.basename(path)}"

    def move(self, name, d):
        e = self._find(name)
        e.transforms.append(["move", num(d[0]), num(d[1]), num(d[2])])
        self._rebuild(e)
        return f"moved '{name}' by {d[0]},{d[1]},{d[2]}"

    def rotate(self, name, deg, axis, pivot="center"):
        op = {"x": "xrot", "y": "yrot", "z": "zrot"}.get(axis.lower())
        if not op:
            raise CmdError(f"axis must be x, y or z (got '{axis}')")
        piv = None if pivot == "origin" else pivot        # 'origin' -> library default (origin)
        row = [op, num(deg)] + (V._pivot_fields(piv) if piv else [])
        e = self._find(name)
        e.transforms.append(row)
        self._rebuild(e)
        return f"rotated '{name}' {deg} deg on {axis.lower()}"

    def scale(self, name, factor, pivot="center"):
        e = self._find(name)
        if pivot == "center":                              # bake current centre as a fixed point
            piv = _center_xyz(e.obj) if e.obj is not None else (0.0, 0.0, 0.0)
        elif pivot == "origin":
            piv = None
        else:
            piv = pivot
        row = ["scale", num(factor)] + (V._pivot_fields(piv) if piv else [])
        e.transforms.append(row)
        self._rebuild(e)
        return f"scaled '{name}' by {factor}"

    def settle(self, name):
        e = self._find(name)
        dz = V.settle_dz([e])
        if abs(dz) > 1e-9:
            e.transforms.append(["move", num(0), num(0), num(dz)])
            self._rebuild(e)
        return f"settled '{name}' (moved {num(dz)} in Z, lowest point now Z=0)"

    def measure(self, a, b=None):
        ea = self._find(a)
        return V.measure_text([ea], [self._find(b)] if b else None)

    def color(self, name, c1, c2=""):
        e = self._find(name)
        e.c1, e.c2 = c1 or "", c2 or ""
        self._rebuild(e)
        return f"recoloured '{name}'"

    def rename(self, old, new):
        e = self._find(old)
        if any(x.name == new for x in self.entries if x is not e):
            raise CmdError(f"name '{new}' already in use")
        e.name = new
        return f"renamed '{old}' -> '{new}'"

    def delete(self, name):
        e = self._find(name)
        self.entries.remove(e)
        return f"deleted '{name}'"

    def list(self):
        if not self.entries:
            return "scene is empty"
        out = []
        for e in self.entries:
            tf = f" +{len(e.transforms)}tf" if e.transforms else ""
            out.append(f"  {e.name}  [{e.kind}]{tf}")
        return f"{len(self.entries)} object(s):\n" + "\n".join(out)

    def save(self, path):
        V.save_scene(path, self.entries)
        return f"saved {len(self.entries)} object(s) -> {path}"

    def open(self, path):
        if not os.path.isfile(path):
            raise CmdError(f"no such file: {path}")
        self.entries = V.load_scene(path)
        failed = []
        for e in self.entries:
            try:
                self._rebuild(e)
            except Exception as exc:                       # noqa: BLE001 - report, keep going
                failed.append(f"{e.name} ({exc})")
        msg = f"opened {len(self.entries)} object(s) from {path}"
        return msg + (f"; could not build: {', '.join(failed)}" if failed else "")

    def export(self, path, scale=1.0, only=None):
        entries = self.entries
        if only:
            want = set(only)
            entries = [e for e in self.entries if e.name in want]
            missing = want - {e.name for e in entries}
            if missing:
                raise CmdError(f"no such object(s): {', '.join(sorted(missing))}")
        for e in entries:
            if e.obj is None:
                self._rebuild(e)
        groups, skipped = V.scene_groups(self.entries, scale, only=entries if only else None)
        if not groups:
            raise CmdError("nothing printable to export (only points/lines/planes, or empty)")
        ext = os.path.splitext(path)[1].lower()
        if ext == ".obj":
            n = mesh_io.write_obj(path, groups)
        else:
            n = mesh_io.write_stl(path, groups, binary=(ext != ".stla"),
                                  name=os.path.splitext(os.path.basename(path))[0])
        skip = f"; skipped {len(skipped)}" if skipped else ""
        return f"exported {n} facet(s) -> {path}{skip}"

    def turtle(self, path):
        import turtle3d
        if not os.path.isfile(path):
            raise CmdError(f"no such file: {path}")
        try:
            return turtle3d.run_file(path, self)
        except turtle3d.TurtleError as exc:
            raise CmdError(str(exc))

    # -- turtle studio (the live, persistent turtle; see turtle_session.py)
    @property
    def studio(self):
        """The studio turtle session (created on first use)."""
        if self._tt is None:
            import turtle3d
            from turtle_session import TurtleSession
            self._tt = TurtleSession(base_dir=turtle3d.LIB_DIR if os.path.isdir(turtle3d.LIB_DIR) else HERE)
        return self._tt

    def _tcall(self, fn, *a, **k):
        """Call a TurtleSession method, turning its errors into CmdError."""
        from turtle_core import TurtleError
        try:
            return fn(*a, **k)
        except TurtleError as exc:
            raise CmdError(str(exc))

    def tt(self, text):
        """Run LOGO text on the studio turtle (one undo step).  Returns what it printed, or 'ok (n steps)'."""
        return str(self._tcall(self.studio.run, text))

    def tundo(self, n=1):
        """Undo the last n tt steps."""
        k = self.studio.undo(n)
        return f"undid {k} step(s); {self.studio.stats()}"

    def tclear(self):
        """Erase the studio drawing but keep the turtle's pose and pen."""
        self.studio.clear()
        return "drawing cleared (pose and pen kept)"

    def treset(self):
        """Fresh studio turtle: origin, nothing drawn, no history."""
        self.studio.reset()
        return "studio reset"

    def tset(self, **kw):
        """Set turtle properties (see TurtleSession.set)."""
        lines = self._tcall(self.studio.set, **kw)
        return "; ".join(lines) if lines else "nothing to set"

    def tprops(self):
        """The turtle's properties, one per line."""
        p = self.studio.props()
        keys = ("turtle", "x", "y", "z", "heading", "pitch", "roll", "pen", "pencolor", "fillcolor", "pensize",
                "detail", "fillmode", "fillthick", "joints", "filling", "items", "stamps", "lines")
        return "\n".join(f"  {k} = {p[k]:.6g}" if isinstance(p[k], float) else f"  {k} = {p[k]}" for k in keys)

    def tsource(self):
        """The studio design as LOGO text."""
        return self.studio.source()

    def tsave(self, path):
        """Save the studio design as a .logo file."""
        return self._tcall(self.studio.save, path)

    def tload(self, path, replace=True):
        """Load a .logo file into the studio (replace the design, or add to it)."""
        if not os.path.isfile(path):
            raise CmdError(f"no such file: {path}")
        self._tcall(self.studio.load, path, replace=replace)
        return f"loaded {path}; {self.studio.stats()}"

    def tcommit(self, prefix="", bake=True, clear=False):
        """Turn the studio drawing into scene objects.  Returns the commit summary."""
        if not self.studio.st.live():
            raise CmdError("nothing drawn yet")
        try:
            res = self.studio.commit(self, name_prefix=prefix, bake=bake, clear=clear)
        except Exception as exc:                                   # noqa: BLE001
            raise CmdError(f"commit failed: {exc}")
        return str(res)

    # -- grouping / booleans / hollow / copies (headless twins of the GUI's Group, CSG, Hollow, Replicate)
    def _members(self, ref):
        """Entries named by ref: an object name, or @group (every member of that group)."""
        if ref.startswith("@"):
            es = [e for e in self.entries if ref[1:] in V.gsegs(e)]
            if not es:
                raise CmdError(f"no group '{ref[1:]}'")
            return es
        return [self._find(ref)]

    def group(self, names, group):
        """Put the named objects (or @groups) into `group` ('a/b' = nested; '' = ungroup)."""
        group = (group or "").strip().replace(",", "_")
        es = []
        for n in names:
            es += self._members(n)
        for e in es:
            e.group = group
        return f"{len(es)} object(s) -> group '{group}'" if group else f"{len(es)} object(s) ungrouped"

    def csg(self, tool, op, target):
        """tool (name or @group) <op: combine|cut|overlap|none> target (name or @group)."""
        op = op.lower()
        if op not in ("combine", "cut", "overlap", "none"):
            raise CmdError("csg op must be combine, cut, overlap or none")
        tools = self._members(tool)
        g = tool[1:] if tool.startswith("@") else ""
        if op != "none":
            self._members(target)                           # must exist
            own = {e.name for e in tools} | ({"@" + g} if g else set())
            if target in own:
                raise CmdError("a tool can't target itself")
        for e in tools:
            e.csg = None if op == "none" else (op, target, g)
        return f"{tool} {op}s {target}" if op != "none" else f"{tool}: CSG removed"

    def hollow(self, name, wall, opening="none"):
        """Make the (closed) solid hollow with walls `wall` thick; opening none|top|bottom|both; wall 0 = solid."""
        if opening not in V.HOLLOW_OPEN:
            raise CmdError(f"opening must be one of {', '.join(V.HOLLOW_OPEN)}")
        e = self._find(name)
        if wall <= 0:
            e.hollow = None
            return f"'{name}' is solid again"
        try:
            for o in (e.obj, e.twin_obj):
                if o is not None:
                    V.hollow_inner(o, wall, opening)          # does it fit?
        except (ValueError, TypeError) as exc:
            raise CmdError(f"hollow: {exc}")
        e.hollow = (float(wall), opening)
        return f"'{name}' hollow, walls {num(wall)}, open {opening}"

    def replicate(self, ref, n, step=(0, 0, 0), size=1.0, group=""):
        """n copies of an object (or a whole @group), each `step` further along; size = scale per copy.
        CSG links and whole groups are renamed per copy.  Copies share the sidecar mesh file."""
        import copy
        n = int(n)
        if not 1 <= n <= 500:
            raise CmdError("copies must be 1..500")
        if size <= 0:
            raise CmdError("size must be above 0")
        src = self._members(ref)
        ids = {id(e) for e in src}
        segs = list(dict.fromkeys(g for e in src for g in V.gsegs(e)))
        whole = [g for g in segs if all(id(o) in ids for o in self.entries if g in V.gsegs(o))]
        gtaken = {g for e in self.entries for g in V.gsegs(e)}
        ntaken = {e.name for e in self.entries}

        def fresh(base, taken):
            b, k = re.sub(r"_\d+$", "", base), 2
            while f"{b}_{k}" in taken:
                k += 1
            taken.add(f"{b}_{k}")
            return f"{b}_{k}"

        new = []
        for i in range(1, n + 1):
            smap = {g: fresh(g, gtaken) for g in whole}
            nmap = {e.name: fresh(e.name, ntaken) for e in src}
            batch = []
            for e in src:
                c = copy.copy(e)
                c.name = nmap[e.name]
                c.nums = list(e.nums)
                c.transforms = [list(r) for r in e.transforms]
                if any(abs(s) > 0 for s in step):
                    c.transforms.append(["move"] + [num(s * i) for s in step])
                c.group = "/".join(smap.get(g, g) for g in V.gsegs(e))
                if e.csg:
                    op, tgt, g = e.csg
                    tgt = "@" + smap.get(tgt[1:], tgt[1:]) if tgt.startswith("@") else nmap.get(tgt, tgt)
                    c.csg = (op, tgt, smap.get(g, g) if g else "")
                c.obj = c.twin_obj = None
                batch.append(c)
            if abs(size ** i - 1.0) > 1e-12:
                for c in batch:
                    self._rebuild(c)
                mid = _center_xyz(batch[0].obj) if len(batch) == 1 else tuple(
                    float(v) for v in _bbox_mid([_center_xyz(c.obj) for c in batch]))
                for c in batch:
                    c.transforms.append(["scale", num(size ** i)] + V._pivot_fields(mid))
            for c in batch:
                self._rebuild(c)
            new += batch
        self.entries += new
        outer = (group or "").strip().replace(",", "_").replace("/", "_")
        if outer:
            for e in src + new:
                if outer not in V.gsegs(e):
                    e.group = "/".join([outer] + V.gsegs(e)) if V.gsegs(e) else outer
        return f"replicated {len(src)} object(s) x{n}" + (f" into group '{outer}'" if outer else "")

    def validate(self, name=None):
        """Is each object (after CSG/hollow) a single watertight closed solid?  Returns a report line per object."""
        import boolmesh
        out = []
        entries = [self._find(name)] if name else list(self.entries)
        groups, skipped = V.scene_groups(self.entries, 1.0, only=entries if name else None)
        for gname, fac in groups:
            try:
                m = boolmesh.to_manifold(fac)
                out.append(f"  {gname}: OK watertight, {len(fac)} tris, volume {m.volume():.3f}")
            except boolmesh.BoolError as exc:
                out.append(f"  {gname}: NOT closed - {exc}")
        for sname, why in skipped:
            out.append(f"  {sname}: skipped - {why}")
        return "\n".join(out) if out else "nothing to check"

    # -- dispatch
    def _dispatch(self, tok):
        verb = tok[0].lower()
        rest = tok[1:]

        def need(n, what):
            if len(rest) < n:
                raise CmdError(f"{verb} needs {what}")

        if verb == "new":
            return self.new()
        if verb == "add":
            return self._p_add(rest)
        if verb == "import":
            return self._p_import(rest)
        if verb == "move":
            need(2, "a name and dx,dy,dz")
            j = 2 if rest[1].lower() == "by" else 1
            need(j + 1, "dx,dy,dz")
            return self.move(rest[0], _xyz(rest[j]))
        if verb == "rotate":
            return self._p_rotate(rest)
        if verb == "scale":
            need(2, "a name and a factor")
            piv = "center"
            if len(rest) > 2 and rest[2].lower() == "about":
                need(4, "a pivot after 'about'")
                piv = _pivot(rest[3])
            return self.scale(rest[0], float(rest[1]), piv)
        if verb == "settle":
            need(1, "a name")
            return self.settle(rest[0])
        if verb == "measure":
            need(1, "one or two names")
            return self.measure(rest[0], rest[1] if len(rest) > 1 else None)
        if verb == "color":
            need(2, "a name and a colour")
            return self.color(rest[0], rest[1], rest[2] if len(rest) > 2 else "")
        if verb == "rename":
            need(2, "an old and a new name")
            return self.rename(rest[0], rest[1])
        if verb == "delete":
            need(1, "a name")
            return self.delete(rest[0])
        if verb == "list":
            return self.list()
        if verb == "save":
            need(1, "a file path")
            return self.save(rest[0])
        if verb == "open":
            need(1, "a file path")
            return self.open(rest[0])
        if verb == "export":
            return self._p_export(rest)
        if verb == "turtle":
            need(1, "a .logo file")
            return self.turtle(rest[0])
        if verb == "group":                       # group <name|@grp>[,<name>...] <group>   (group '' via 'ungroup')
            need(2, "object name(s) and a group name")
            return self.group([s for s in rest[0].split(",") if s], rest[1])
        if verb == "ungroup":
            need(1, "object name(s)")
            return self.group([s for s in rest[0].split(",") if s], "")
        if verb == "csg":                         # csg <tool|@grp> <combine|cut|overlap|none> <target|@grp>
            need(2, "a tool, an operation and a target")
            if rest[1].lower() == "none":
                return self.csg(rest[0], "none", "")
            need(3, "a tool, an operation and a target")
            return self.csg(rest[0], rest[1], rest[2])
        if verb == "hollow":                      # hollow <name> <wall> [none|top|bottom|both]
            need(2, "a name and a wall thickness")
            return self.hollow(rest[0], float(rest[1]), rest[2].lower() if len(rest) > 2 else "none")
        if verb == "replicate":                   # replicate <name|@grp> <n> [step dx,dy,dz] [size f] [group g]
            need(2, "a name and a copy count")
            step, size, grp, i = (0, 0, 0), 1.0, "", 2
            while i < len(rest):
                k = rest[i].lower()
                if k == "step":
                    step = _xyz(rest[i + 1]); i += 2
                elif k == "size":
                    size = float(rest[i + 1]); i += 2
                elif k == "group":
                    grp = rest[i + 1]; i += 2
                else:
                    raise CmdError(f"unexpected '{rest[i]}' in replicate")
            return self.replicate(rest[0], float(rest[1]), step, size, grp)
        if verb == "validate":
            return self.validate(rest[0] if rest else None)
        # ---- turtle studio (tt / ttblock are handled in run(), which needs the raw line)
        if verb == "tundo":
            return self.tundo(int(rest[0]) if rest else 1)
        if verb == "tclear":
            return self.tclear()
        if verb == "treset":
            return self.treset()
        if verb == "tstats":
            return self.studio.stats()
        if verb == "tprops":
            return self.tprops()
        if verb == "tsource":
            return self.tsource()
        if verb == "tset":
            need(1, "key=value pairs")
            return self.tset(**_kv(rest))
        if verb == "tsave":
            need(1, "a file path")
            return self.tsave(rest[0])
        if verb == "tload":
            need(1, "a .logo file")
            return self.tload(rest[0], replace=not (len(rest) > 1 and rest[1].lower() == "add"))
        if verb == "tcommit":
            prefix, bake, clear, i = "", True, False, 0
            while i < len(rest):
                k = rest[i].lower()
                if k == "prefix":
                    need(i + 2, "a name after 'prefix'")
                    prefix = rest[i + 1]; i += 2
                elif k == "nobake":
                    bake = False; i += 1
                elif k == "clear":
                    clear = True; i += 1
                else:
                    raise CmdError(f"unexpected '{rest[i]}' in tcommit")
            return self.tcommit(prefix, bake, clear)
        if verb in ("tt", "ttblock"):
            raise CmdError(f"{verb} must start the line (give it LOGO text)")
        raise CmdError(f"unknown command '{verb}'")

    def _p_add(self, rest):
        if not rest:
            raise CmdError("add needs a shape")
        shape = rest[0]
        i = 1
        nums = []
        while i < len(rest) and _isnum(rest[i]):
            nums.append(float(rest[i]))
            i += 1
        at, color, name = (0, 0, 0), ("", ""), None
        while i < len(rest):
            k = rest[i].lower()
            if k == "at":
                at = _xyz(rest[i + 1]); i += 2
            elif k == "color":
                c1 = rest[i + 1]; i += 2
                if i < len(rest) and rest[i].lower() not in _ADD_KW:
                    color = (c1, rest[i]); i += 1
                else:
                    color = (c1, "")
            elif k == "name":
                name = rest[i + 1]; i += 2
            else:
                raise CmdError(f"unexpected '{rest[i]}' in add")
        return self.add(shape, nums, at, color, name)

    def _p_import(self, rest):
        if not rest:
            raise CmdError("import needs a file path")
        path = rest[0]
        name, scale, i = None, 1.0, 1
        while i < len(rest):
            k = rest[i].lower()
            if k == "name":
                name = rest[i + 1]; i += 2
            elif k == "scale":
                scale = float(rest[i + 1]); i += 2
            else:
                raise CmdError(f"unexpected '{rest[i]}' in import")
        return self.import_mesh(path, name, scale)

    def _p_rotate(self, rest):
        if len(rest) < 2:
            raise CmdError("rotate needs a name and an angle")
        name = rest[0]
        deg = float(rest[1])
        i = 2
        if i < len(rest) and rest[i].lower() == "on":
            i += 1
        if i >= len(rest):
            raise CmdError("rotate needs an axis (on x|y|z)")
        axis = rest[i]; i += 1
        pivot = "center"
        if i < len(rest) and rest[i].lower() == "about":
            pivot = _pivot(rest[i + 1])
        return self.rotate(name, deg, axis, pivot)

    def _p_export(self, rest):
        if not rest:
            raise CmdError("export needs a file path")
        path = rest[0]
        scale, only, i = 1.0, None, 1
        while i < len(rest):
            k = rest[i].lower()
            if k == "scale":
                scale = float(rest[i + 1]); i += 2
            elif k == "only":
                only = [s for s in rest[i + 1].split(",") if s]; i += 2
            else:
                raise CmdError(f"unexpected '{rest[i]}' in export")
        return self.export(path, scale, only)

    # -- batch runner
    def run(self, text):
        """Run a block of commands.  Never raises: each line's outcome is collected."""
        results = []
        block, block_start = None, ""
        for raw in text.splitlines():
            head = raw.strip().split(None, 1)
            word = head[0].lower() if head else ""
            if block is not None:                           # inside ttblock ... endtt: raw LOGO lines
                if word == "endtt":
                    try:
                        results.append(CmdResult(block_start, True, self.tt("\n".join(block))))
                    except Exception as exc:                # noqa: BLE001
                        results.append(CmdResult(block_start, False, f"{type(exc).__name__}: {exc}"))
                    block = None
                else:
                    block.append(raw)
                continue
            if word == "ttblock":
                block, block_start = [], f"ttblock ({len(results) + 1})"
                continue
            if word == "tt":                                # LOGO does its own comments (and #hex colours)
                try:
                    results.append(CmdResult(raw.strip(), True, self.tt(head[1] if len(head) > 1 else "")))
                except Exception as exc:                    # noqa: BLE001
                    results.append(CmdResult(raw.strip(), False, f"{type(exc).__name__}: {exc}"))
                continue
            line = re.split(r"(?:^|\s)#", raw, 1)[0].strip()
            if not line:
                continue
            try:
                results.append(CmdResult(line, True, self._dispatch(_tokens(line))))
            except Exception as exc:                        # noqa: BLE001 - per-line report
                results.append(CmdResult(line, False, f"{type(exc).__name__}: {exc}"))
        if block is not None:
            results.append(CmdResult(block_start, False, "CmdError: ttblock has no closing 'endtt' (nothing was run)"))
        return CmdReport(results)


class CmdResult:
    __slots__ = ("line", "ok", "msg")

    def __init__(self, line, ok, msg):
        self.line, self.ok, self.msg = line, ok, msg


class CmdReport:
    def __init__(self, results):
        self.results = results

    @property
    def errors(self):
        return sum(1 for r in self.results if not r.ok)

    @property
    def ok(self):
        return self.errors == 0

    def __str__(self):
        lines = []
        for r in self.results:
            lines.append(f"{'ok ' if r.ok else 'ERR'} | {r.line}")
            if r.msg:
                lines.append(f"      -> {r.msg}")
        tail = "all ok" if self.ok else f"{self.errors} error(s)"
        return "\n".join(lines + [f"[{tail}]"])


def main(argv=None):
    """CLI: commands3d.py <script.cmds> [more.cmds ...]   (or '-' / no args = stdin)."""
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv == ["-"]:
        text = sys.stdin.read()
    else:
        text = "\n".join(open(a, encoding="utf-8").read() for a in argv)
    sess = Session()
    report = sess.run(text)
    print(report)
    return 0 if report.ok else 1


if __name__ == "__main__":
    sys.exit(main())
