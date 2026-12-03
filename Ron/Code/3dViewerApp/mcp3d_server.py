"""mcp3d_server.py - headless MCP server for the 3D viewer (stdio).

One in-memory scene per server process, built with the same verbs as commands3d and the
turtle3d LOGO language.  It never draws anything: it returns text results and writes
files (STL / OBJ / scene CSV) whose paths it reports back.  Relative paths land in
./mcp_work/out next to this file.

Run:  python mcp3d_server.py            (stdio; point your MCP client at this command)
Needs: pip install mcp  (1.x or 2.x; plus numpy, manifold3d as for the viewer)
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

try:                                    # mcp 1.x
    from mcp.server.fastmcp import FastMCP  # noqa: E402
except ImportError:                     # mcp 2.x renamed it
    from mcp.server.mcpserver import MCPServer as FastMCP  # noqa: E402

import boolmesh  # noqa: E402
import turtle3d  # noqa: E402
import viewer3d as V  # noqa: E402
from commands3d import CmdError, Session  # noqa: E402

WORK = os.path.join(HERE, "mcp_work")
OUT = os.path.join(WORK, "out")
os.makedirs(OUT, exist_ok=True)

mcp = FastMCP("viewer3d")
sess = Session(mesh_dir=os.path.join(WORK, "meshes"))


def _path(p):
    return p if os.path.isabs(p) else os.path.join(OUT, p)


@mcp.tool()
def run_commands(text: str) -> str:
    """Run viewer verbs, one per line ('#' comments).  Verbs: new | add <shape> <nums> [at x,y,z]
    [color c1 [c2]] [name n] | import <file> | move <name> dx,dy,dz | rotate <name> <deg> on <x|y|z>
    [about center|origin|x,y,z] | scale <name> <f> | color <name> <c> | rename | delete | list |
    save <f.csv> | open <f.csv> | export <f.stl|.obj> [scale s] | turtle <f.logo> |
    group <names> <grp> | ungroup <names> | csg <tool|@grp> <combine|cut|overlap|none> <target|@grp> |
    hollow <name> <wall> [none|top|bottom|both] | replicate <name|@grp> <n> [step dx,dy,dz] [size f]
    [group g] | validate [name].
    Turtle studio verbs (same engine as the viewer's Turtle Studio window): tt <LOGO line> |
    ttblock ... endtt (multi-line LOGO) | tundo [n] | tclear | treset | tstats | tprops | tsource |
    tset key=val ... | tsave f | tload f [add] | tcommit [prefix p] [nobake] [clear].
    Shapes: cube s | box dx dy dz | sphere r | cylinder r h | cone r h | prism sides r h | pyramid sides r h.
    Returns one result line per command; a failing line doesn't stop the rest."""
    return str(sess.run(text))


@mcp.tool()
def run_turtle(source: str) -> str:
    """One-shot: run a whole 3D LOGO program (incl. part..endpart/place/group..endgroup) and add its
    meshes straight to the scene.  For interactive design (state persists, undo, fills, commit
    control) use the turtle_* tools instead.
    Language: fd bk rt lt up down roll goto home pu pd pensize color joints detail; stamps cube box
    sphere cylinder cone; beginfill/endfill/fillthick; push/pop; repeat if for make; to..end;
    part..endpart with place <name> args [as inst] [mirror l|f|u] [scale s]; group..endgroup.
    Remember 'goto 5 -3 0' is three arguments (write 5-3 to subtract)."""
    try:
        return turtle3d.run(source, sess)
    except turtle3d.TurtleError as exc:
        return f"ERROR: {exc}"


# --------------------------------------------------------------------------------------------
# Turtle studio: a persistent 3D turtle.  Design with turtle_cmd, then turtle_commit to turn the
# drawing into ordinary scene objects (mesh3d) that take run_commands verbs (csg, hollow, ...).
# Frame: starts at the origin facing +X, left = +Y, up = +Z; 'up 90' points the turtle at +Z.
# Stamps (cube box sphere cylinder cone) start AT the turtle and extend FORWARD along heading.
# --------------------------------------------------------------------------------------------
def _t(fn, *a, **k):
    try:
        return fn(*a, **k)
    except CmdError as exc:
        return f"ERROR: {exc}"


@mcp.tool()
def turtle_cmd(source: str) -> str:
    """Run LOGO on the persistent studio turtle as ONE undoable step (multi-line ok, ';' comments,
    colours are names or #rrggbb).  Commands: fd bk rt lt up down roll goto home pu pd pensize
    color pencolor fillcolor detail joints dot stamp circle arc sphere cylinder cone box cube
    beginfill endfill fillthick push pop repeat n [..] if/for/make to name :arg ... end.
    Functions take parentheses: sqrt(16).  Bare xcor/ycor/zcor/heading/pitch/roll print values.
    Returns 'ok (n steps)' or what the program printed, or 'ERROR: ...' (a failed program changes nothing)."""
    return _t(sess.tt, source)


@mcp.tool()
def turtle_state() -> str:
    """The studio turtle's pose, pen, fill and drawing counters."""
    return sess.tprops() + "\n" + sess.studio.stats()


@mcp.tool()
def turtle_undo(steps: int = 1) -> str:
    """Undo the last `steps` turtle_cmd steps."""
    return _t(sess.tundo, steps)


@mcp.tool()
def turtle_clear() -> str:
    """Erase the drawing but keep the turtle's pose and pen."""
    return _t(sess.tclear)


@mcp.tool()
def turtle_reset() -> str:
    """New turtle at the origin with an empty drawing and no undo history."""
    return _t(sess.treset)


@mcp.tool()
def turtle_set(settings: str) -> str:
    """Set properties directly: 'key=value key=value'.  Keys: pencolor fillcolor pensize detail
    fillmode fillthick speed shape joints pen visible x y z heading pitch roll."""
    from commands3d import _kv
    try:
        return _t(sess.tset, **_kv(settings.split()))
    except (CmdError, ValueError) as exc:
        return f"ERROR: {exc}"


@mcp.tool()
def turtle_source() -> str:
    """The studio design so far as LOGO text (replayable with turtle_load)."""
    return sess.tsource()


@mcp.tool()
def turtle_save(path: str) -> str:
    """Save the studio design as a .logo file (relative paths go to mcp_work/out)."""
    return _t(sess.tsave, _path(path))


@mcp.tool()
def turtle_load(path: str, add: bool = False) -> str:
    """Load a .logo file into the studio, replacing the design (or appending when add=true)."""
    return _t(sess.tload, _path(path), not add)


@mcp.tool()
def turtle_commit(prefix: str = "", bake: bool = True, clear: bool = False) -> str:
    """Turn the drawing into scene objects: one watertight mesh object per colour, named
    '<prefix>turtle_<colour>' (just '<prefix>turtle' if single-coloured).  Then use run_commands
    (group / csg / hollow / replicate / move / validate) and export_mesh.  clear=true empties the
    drawing afterwards."""
    return _t(sess.tcommit, prefix, bake, clear)


@mcp.tool()
def list_objects() -> str:
    """List scene objects with kind, group and bounding box."""
    if not sess.entries:
        return "scene is empty"
    rows = []
    for e in sess.entries:
        try:
            lo, hi = e.obj._bbox()
            box = f"x[{lo[0]:.2f},{hi[0]:.2f}] y[{lo[1]:.2f},{hi[1]:.2f}] z[{lo[2]:.2f},{hi[2]:.2f}]"
        except Exception:                                      # noqa: BLE001 - not every kind has one
            box = "no bbox"
        rows.append(f"{e.name}  [{e.kind}]  group={e.group or '-'}  color={e.c1 or '-'}  {box}")
    return "\n".join(rows)


@mcp.tool()
def measure(a: str, b: str = "") -> str:
    """Size of object `a`, or the distance between objects `a` and `b`."""
    try:
        return sess.measure(a, b or None)
    except CmdError as exc:
        return f"ERROR: {exc}"


@mcp.tool()
def save_scene(path: str) -> str:
    """Save the scene as a viewer CSV (open it in the viewer).  Relative paths go to mcp_work/out."""
    p = _path(path)
    return sess.save(p)


@mcp.tool()
def open_scene(path: str) -> str:
    """Load a viewer scene CSV, replacing the current scene."""
    try:
        return sess.open(_path(path))
    except CmdError as exc:
        return f"ERROR: {exc}"


@mcp.tool()
def export_mesh(path: str, scale: float = 1.0, only: str = "") -> str:
    """Write the scene as STL (binary) or OBJ by extension.  `scale` = viewer units to mm.
    `only` = comma separated object names.  Returns the absolute path written."""
    p = _path(path)
    try:
        msg = sess.export(p, scale, [n for n in only.split(",") if n] or None)
    except CmdError as exc:
        return f"ERROR: {exc}"
    return f"{msg}\n{os.path.abspath(p)}"


@mcp.tool()
def validate() -> str:
    """Printability check: is each object a closed watertight solid?  Lists problems."""
    if not sess.entries:
        return "scene is empty"
    for e in sess.entries:
        if e.obj is None:
            sess._rebuild(e)
    report = sess.validate()
    bad = [ln for ln in report.splitlines() if "NOT closed" in ln]
    return report + ("\nPROBLEMS: " + str(len(bad)) if bad else "\nall good")


if __name__ == "__main__":
    mcp.run()
