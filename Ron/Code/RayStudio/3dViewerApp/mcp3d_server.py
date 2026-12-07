"""mcp3d_server.py - MCP server for the 3D viewer (stdio).

One in-memory scene per server process, built with the same verbs as commands3d and the
turtle3d LOGO language.  Those tools never draw on screen: they return text results and write
files (STL / OBJ / scene CSV) whose paths they report back.  Relative paths land in
./mcp_work/out next to this file.  The live_* tools instead drive the viewer window the user
has open (see live_link.py).

Full documentation: MCP_REFERENCE.md next to this file, also served by the `reference` tool.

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

try:
    from mcp.server.fastmcp import Image  # noqa: E402
except ImportError:                     # mcp 2.x
    from mcp.server.mcpserver import Image  # noqa: E402

import boolmesh  # noqa: E402
import live_link  # noqa: E402
import printkit3d  # noqa: E402
import turtle3d  # noqa: E402
import viewer3d as V  # noqa: E402
from commands3d import CmdError, Session  # noqa: E402

WORK = os.path.join(HERE, "mcp_work")
OUT = os.path.join(WORK, "out")
os.makedirs(OUT, exist_ok=True)

REFERENCE = os.path.join(HERE, "MCP_REFERENCE.md")

mcp = FastMCP("viewer3d", instructions=(
    "Builds and edits 3D objects for the user's viewer: a headless scene, a 3D LOGO turtle, and live_* "
    "tools for the window the user has open.  Call the `reference` tool once before first use: it lists "
    "every command verb, the turtle language, file path rules and how live mode differs."))
sess = Session(mesh_dir=os.path.join(WORK, "meshes"))


def _path(p):
    return p if os.path.isabs(p) else os.path.join(OUT, p)


def _reference(section=""):
    """MCP_REFERENCE.md, or only its sections whose heading contains `section`."""
    try:
        with open(REFERENCE, encoding="utf-8") as fh:
            text = fh.read()
    except OSError as exc:
        return f"ERROR: {exc}"
    want = section.strip().lower()
    if not want:
        return text
    heads, parts, level, keep, fenced = [], [], 0, False, False
    for line in text.splitlines():
        fenced ^= line.startswith("```")
        if not fenced and line.startswith("#"):
            n = len(line) - len(line.lstrip("#"))
            heads.append(line.lstrip("# "))
            if keep and n <= level:
                keep = False
            if not keep and n > 1 and want in line.lower():
                keep, level = True, n
        if keep:
            parts.append(line)
    return "\n".join(parts) if parts else f"no section matches '{section}'.  Headings: {'; '.join(heads[1:])}"


@mcp.tool()
def reference(section: str = "") -> str:
    """READ THIS FIRST.  The full documentation of this server: every tool, command verb and turtle
    command, file path rules, live mode.  `section` = part of a heading ('verbs', 'turtle logo',
    'loadstl', 'live') to get only that part."""
    return _reference(section)


@mcp.resource("viewer3d://reference", mime_type="text/markdown")
def reference_resource() -> str:
    """MCP_REFERENCE.md: how to use this server."""
    return _reference()


@mcp.tool()
def run_commands(text: str) -> str:
    """Run viewer verbs, one per line ('#' comments).  Verbs: new | add <shape> <nums> [at x,y,z]
    [color c1 [c2]] [name n] | import <file> | move <name> dx,dy,dz | rotate <name> <deg> on <x|y|z>
    [about center|origin|x,y,z] | scale <name> <f> | settle <name> | measure <a> [b] |
    color <name> <c> | rename | delete | list |
    save <f.csv> | open <f.csv> | export <f.stl|.obj> [scale s] | turtle <f.logo> |
    group <names> <grp> | ungroup <names> | csg <tool|@grp> <combine|cut|overlap|none> <target|@grp> |
    hollow <name> <wall> [none|top|bottom|both] | replicate <name|@grp> <n> [step dx,dy,dz] [size f]
    [group g] | validate [name].
    Turtle studio verbs (same engine as the viewer's Turtle Studio window): tt <LOGO line> |
    ttblock ... endtt (multi-line LOGO) | tundo [n] | tclear | treset | tstats | tprops | tsource |
    tset key=val ... | tsave f | tload f [add] | tcommit [prefix p] [nobake] [clear].
    Shapes: cube s | box dx dy dz | sphere r | cylinder r h | cone r h | prism sides r h | pyramid sides r h.
    A hex colour in a verb line must be quoted ("#3a7bd5"), else '#' starts a comment.  Use full
    file paths here.  See the `reference` tool for details.
    Each command comes back as 'ok |' or 'ERR |', with '->' and what it reported underneath.
    A failing line doesn't stop the rest."""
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
    beginfill endfill fillthick push pop repeat n [..] if/for/make to name :arg ... end,
    loadstl "part.stl" [scale] (draw an STL/OBJ file at the turtle; see reference('loadstl')).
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
    '<prefix>turtle_<colour>' (just '<prefix>turtle' if single-coloured).  Several objects are
    grouped (named from the prefix, else 'turtle'; csg / replicate take '@name').  Then use run_commands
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
        box = "no bbox"                                        # only when it failed to build
        if e.obj is not None:
            lo, hi = V.bbox([e])                               # the same box `measure` reports
            box = f"x[{lo[0]:.2f},{hi[0]:.2f}] y[{lo[1]:.2f},{hi[1]:.2f}] z[{lo[2]:.2f},{hi[2]:.2f}]"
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
    """Save the scene as a viewer CSV (open it in the viewer).  Relative paths go to mcp_work/out.
    Mesh files it refers to are copied into the viewer's meshes folder so it opens there."""
    p = _path(path)
    msg = sess.save(p)
    n = printkit3d.publish_meshes(sess)
    return f"{msg}\n{n} mesh file(s) copied to the viewer's meshes folder"


@mcp.tool()
def open_scene(path: str) -> str:
    """Load a viewer scene CSV, replacing the current scene."""
    try:
        return sess.open(_path(path))
    except CmdError as exc:
        return f"ERROR: {exc}"


@mcp.tool()
def export_mesh(path: str, scale: float = 1.0, only: str = "", fuse: bool = False) -> str:
    """Write the scene as STL (binary) or OBJ by extension.  `scale` = viewer units to mm.
    `only` = comma separated object names.  fuse=true boolean-unions everything into ONE watertight
    body (use it for 3D printing).  Returns the absolute path written."""
    p = _path(path)
    names = [n for n in only.split(",") if n] or None
    try:
        msg = printkit3d.fused_export(sess, p, scale, names) if fuse else sess.export(p, scale, names)
    except CmdError as exc:
        return f"ERROR: {exc}"
    return f"{msg}\n{os.path.abspath(p)}"


@mcp.tool()
def export_color_parts(prefix: str, scale: float = 1.0, base: str = "") -> str:
    """Multi-colour printing: write <prefix>_<colour>.stl for each colour, all in the same
    coordinates (load them together as parts of one object).  `base` colour (default: the largest)
    has the others cut out so parts never overlap.  Relative paths go to mcp_work/out."""
    try:
        return printkit3d.color_export(sess, _path(prefix), scale, base)
    except CmdError as exc:
        return f"ERROR: {exc}"


@mcp.tool(structured_output=False)
def render_preview(path: str = "preview.png", az: float = -60.0, el: float = 30.0, size: int = 800) -> list:
    """Render the committed scene to a shaded colour PNG so you can SEE the design.  az = side looked
    from (degrees about Z; -90 front, 0 from +X), el = height above (90 top, -90 bottom).
    Returns the file path and the picture.  Run turtle_commit first."""
    p = _path(path)
    try:
        msg = printkit3d.render(sess, p, az, el, size)
    except CmdError as exc:
        return [f"ERROR: {exc}"]
    return [f"{msg}\n{os.path.abspath(p)}", Image(path=p)]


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


# --------------------------------------------------------------------------------------------
# Live control: the live_* tools act on the viewer window the user already has open (they need
# Tools > Allow live control (MCP) ticked there).  Every other tool above works on this server's
# own headless scene; live_send / live_pull move objects between the two.
# --------------------------------------------------------------------------------------------
def _live(op, **args):
    try:
        return live_link.request(op, **args)
    except live_link.LiveError as exc:
        return f"ERROR: {exc}"


@mcp.tool()
def live_status() -> str:
    """Is the user's viewer window reachable?  Reports its active scene file, object count and
    undo depth."""
    s = _live("status")
    if isinstance(s, str):
        return s
    return (f"connected: {s['objects']} object(s) in {s['scene']}\n"
            f"Turtle Studio {'open' if s['studio_open'] else 'closed'}; undo {s['undo']}, redo {s['redo']}")


@mcp.tool()
def live_run(commands: str) -> str:
    """Run viewer verbs (same list as run_commands, one per line) IN THE USER'S OPEN VIEWER; they
    see the result at once and it is saved to their active scene file.  One call = one undo step
    (new / open switch files).  Differences: 'new' starts a new timestamped scene and 'open'
    switches the viewer to that file (nothing is erased); the turtle verbs (tt, tcommit, ...) draw
    in the viewer's Turtle Studio window; relative paths are in mcp_work/out and existing files
    outside mcp_work are never overwritten.  Use live_list to see object names first."""
    return _live("run", text=commands)


@mcp.tool()
def live_turtle(source: str) -> str:
    """Draw LOGO in the viewer's Turtle Studio window (opens it) as one undoable step, so the user
    watches the design appear.  Same language as turtle_cmd.  Follow with live_run('tcommit') to
    put the drawing into their scene."""
    return _live("run", text=f"ttblock\n{source}\nendtt")


@mcp.tool()
def live_list() -> str:
    """List the objects in the user's open viewer with kind, group, colour and bounding box."""
    return _live("list")


@mcp.tool()
def live_undo(steps: int = 1, redo: bool = False) -> str:
    """Undo (or redo=true) scene changes in the user's viewer.  This is the viewer's own undo
    history, so it also covers changes the user made by hand."""
    return _live("undo", steps=steps, redo=redo)


@mcp.tool()
def live_send() -> str:
    """Add every object of THIS server's scene (built with run_commands / turtle_commit / ...) to
    the user's open viewer.  Clashing names get a number; nothing there is replaced."""
    if not sess.entries:
        return "this server's scene is empty - nothing to send"
    path = os.path.join(OUT, "_live_send.csv")
    V.save_scene(path, sess.entries)
    return _live("append", scene=path, mesh_dir=sess.mesh_dir)


@mcp.tool()
def live_pull() -> str:
    """Copy the user's current viewer scene INTO this server (replacing this server's scene), so
    validate / export_mesh / render_preview work on what the user sees."""
    s = _live("status")
    if isinstance(s, str):
        return s
    if not os.path.isfile(s["scene"]):
        return "the viewer's scene has not been saved yet"
    entries = V.load_scene(s["scene"])
    failed = []
    for e in entries:
        if e.mesh_src:
            src = os.path.join(s["mesh_dir"], os.path.basename(e.mesh_src))
            e.mesh_src = live_link._copy_mesh(src, sess.mesh_dir)
        try:
            sess._rebuild(e)
        except Exception as exc:                                   # noqa: BLE001 - report, keep going
            failed.append(f"{e.name} ({exc})")
    sess.entries = [e for e in entries if e.obj is not None]
    msg = f"pulled {len(sess.entries)} object(s) from {s['scene']}"
    return msg + (f"; could not build: {', '.join(failed)}" if failed else "")


if __name__ == "__main__":
    mcp.run()
