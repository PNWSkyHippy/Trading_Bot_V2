# viewer3d MCP reference

How an AI agent (or you) builds and edits objects in the 3D viewer without clicking.

An agent can read this file by calling the MCP tool `reference` (or the MCP resource
`viewer3d://reference`).

## 1. The three kinds of text

| What | Where it goes | What it does |
|---|---|---|
| **MCP tool call** | an agent calls it, e.g. `turtle_commit(prefix="rk_")` | one action |
| **Command verb** (`add`, `move`, `csg`, ...) | `run_commands`, `live_run`, or a `.cmds` file | creates and edits scene objects |
| **Turtle LOGO** (`fd`, `rt`, `cylinder`, ...) | `turtle_cmd`, `live_turtle`, a `tt` / `ttblock` line, or a `.logo` file | draws with a 3D turtle |

A `.cmds` file is a list of command verbs. Lines between `ttblock` and `endtt` inside it are
turtle LOGO. Run one without any agent, from the app folder (more in section 11):

```powershell
python commands3d.py rocket_holder.cmds
```

A `.logo` file is turtle LOGO only. It cannot group, cut, hollow or export.

## 2. Connecting

The server is `mcp3d_server.py` in the viewer folder (stdio transport).
Needs: `pip install mcp numpy manifold3d`.

Claude Code, from the project folder that should see it:

```powershell
claude mcp add viewer3d -- python "C:\Users\Linda\Trading_Bot_V2\Ron\Code\3dViewerApp\mcp3d_server.py"
```

It is already registered for the `C:\Users\Linda\Trading_Bot_V2` project only. Other MCP clients
take the same thing as config:

```json
{ "mcpServers": { "viewer3d": { "command": "python",
  "args": ["C:\\Users\\Linda\\Trading_Bot_V2\\Ron\\Code\\3dViewerApp\\mcp3d_server.py"] } } }
```

Restart or reconnect the client after the viewer's code changes.

### Your own Python client

No agent needed: your program starts the server itself and calls its tools. Save this as
`mcp_client.py` anywhere, fix `SERVER` if the app folder moves, and run `python mcp_client.py`.
Use a Python that has the three packages above.

```python
import asyncio
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SERVER = r"C:\Users\Linda\Trading_Bot_V2\Ron\Code\3dViewerApp\mcp3d_server.py"


async def main():
    params = StdioServerParameters(command=sys.executable, args=[SERVER])
    async with stdio_client(params) as (read, write):      # starts the server
        async with ClientSession(read, write) as session:
            await session.initialize()                     # required before any call

            tools = (await session.list_tools()).tools
            print("tools:", ", ".join(t.name for t in tools))

            async def call(tool, **args):
                result = await session.call_tool(tool, args)
                text = "\n".join(c.text for c in result.content if c.type == "text")
                failed = result.isError or text.startswith("ERROR") or "ERR |" in text
                print(f"\n== {tool}{'  (FAILED)' if failed else ''}\n{text}")
                return text

            await call("run_commands", text="add cube 10 color red name block")
            await call("list_objects")
            await call("export_mesh", path="client_demo.stl")


asyncio.run(main())
```

- Tool arguments are the names shown in section 4, passed as keywords.
- The server and its scene end when your program ends, so save or export first.
- A failed tool call usually does not raise: look at the text, as `call` does.
- `client_demo.stl` lands in `mcp_work/out` (section 8).
- To drive the open viewer instead, call `live_status`, then `live_run` / `live_turtle` (section 3).

## 3. Two places to work

| | Server scene (default) | Your open viewer (`live_*` tools) |
|---|---|---|
| Visible on screen | no | yes, at once |
| Needs | nothing | viewer running, **Tools > Allow live control (MCP)** ticked |
| Saved | only when you save or export | to the viewer's active scene file after each call |
| Undo | turtle steps only | one call = one viewer undo step |

`live_send` adds the server scene's objects to your viewer. `live_pull` replaces the server scene
with a copy of your viewer's scene, so `validate`, `export_mesh` and `render_preview` work on it.

## 4. MCP tools

### Scene (server scene)

| Tool | Does |
|---|---|
| `run_commands(text)` | run command verbs, one per line (section 5). A failing line does not stop the rest |
| `run_turtle(source)` | run a whole LOGO program and add its meshes straight to the scene |
| `list_objects()` | name, kind, group, colour and bounding box of every object |
| `measure(a, b="")` | size of `a`, or distances between `a` and `b` |
| `validate()` | is each object a closed, printable solid? |
| `save_scene(path)` | scene CSV the viewer can open (mesh files are copied to its `meshes` folder) |
| `open_scene(path)` | load a scene CSV, replacing the server scene |
| `export_mesh(path, scale=1.0, only="", fuse=False)` | STL or OBJ. `fuse=True` = one watertight body for printing. `only` = comma separated names |
| `export_color_parts(prefix, scale=1.0, base="")` | one `<prefix>_<colour>.stl` per colour, for multi-colour printing |
| `render_preview(path="preview.png", az=-60, el=30, size=800)` | a shaded PNG so the agent can see the result (commit first) |
| `reference(section="")` | this document, or only the sections whose heading contains `section` |

### Turtle studio (server scene)

| Tool | Does |
|---|---|
| `turtle_cmd(source)` | LOGO on the persistent turtle; one call = one undo step; a failing program changes nothing |
| `turtle_state()` | pose, pen, fill and drawing counters |
| `turtle_undo(steps=1)` | undo the last steps |
| `turtle_clear()` | erase the drawing, keep the turtle where it is |
| `turtle_reset()` | new turtle at the origin, nothing drawn |
| `turtle_set(settings)` | `"key=value key=value"` (keys under `tset` in section 5) |
| `turtle_source()` | the design so far as LOGO text |
| `turtle_save(path)` / `turtle_load(path, add=False)` | write / read a `.logo` |
| `turtle_commit(prefix="", bake=True, clear=False)` | turn the drawing into scene objects (section 6) |

### Live viewer

| Tool | Does |
|---|---|
| `live_status()` | is the viewer reachable, which scene file, how many objects |
| `live_list()` | the objects in your viewer |
| `live_run(commands)` | the command verbs, applied in your viewer |
| `live_turtle(source)` | LOGO drawn in your Turtle Studio window (opens it) |
| `live_undo(steps=1, redo=False)` | the viewer's own undo / redo (includes your hand edits) |
| `live_send()` / `live_pull()` | move objects between the two scenes |

## 5. Command verbs

One per line. `<x>` is required, `[x]` optional, `x,y,z` has no spaces. Names are case sensitive.

**Comments and colours.** `#` at the start of a line, or after a space, starts a comment. So a hex
colour in a verb line must be quoted: `color body "#3a7bd5"`. Plain names (`red`, `white`) need no
quotes, and are not checked for spelling. Inside `tt` / `ttblock`, write hex colours bare.

**Paths.** Put paths with spaces in "double quotes".

### Create

| Verb | Notes |
|---|---|
| `new` | clear the scene |
| `add <shape> <numbers> [at x,y,z] [color c1 [c2]] [name n]` | shapes below |
| `import <file.stl\|.obj> [name n] [scale s]` | a mesh file as one object |
| `turtle <file.logo>` | run a LOGO file straight into grouped mesh objects |

| Shape | `at` is |
|---|---|
| `cube size` | the centre |
| `box dx dy dz` | the centre |
| `sphere r` | the centre |
| `cylinder r h` | the middle of the base; stands up +Z |
| `cone r h` | the middle of the base |
| `prism sides r h` | the middle of the base |
| `pyramid sides r h` | the middle of the base |

```cmds
add cylinder 6 40 at 0,0,0 color silver name body
add cone 6 14 at 0,0,40 color red name nose
add box 2 8 10 at 7,0,4 color "#cc3322" name fin
```

### Change one object

| Verb | Notes |
|---|---|
| `move <name> [by] dx,dy,dz` | |
| `rotate <name> <deg> on <x\|y\|z> [about center\|origin\|x,y,z]` | default: its own centre |
| `scale <name> <factor> [about center\|origin\|x,y,z]` | |
| `settle <name>` | drop or lift it so its lowest point is at Z = 0 |
| `color <name> <c1> [c2]` | |
| `rename <old> <new>` | |
| `delete <name>` | |
| `hollow <name> <wall> [none\|top\|bottom\|both]` | openings run along world Z; wall `0` = solid again |

These take one object name, not `@group`. To move a whole group, repeat the line for each member
with the same offset (or the same `about x,y,z`).

### Groups, booleans, copies

| Verb | Notes |
|---|---|
| `group <name\|@grp>[,<name>...] <group>` | `a/b` makes a nested group |
| `ungroup <name\|@grp>[,<name>...]` | |
| `csg <tool\|@grp> <combine\|cut\|overlap> <target\|@grp>` | add the tool to, cut it from, or intersect it with the target |
| `csg <tool\|@grp> none` | remove the boolean (nothing was destroyed) |
| `replicate <name\|@grp> <n> [step dx,dy,dz] [size f] [group g]` | `n` copies, each one step further |

`@grp` means every member of that group.

```cmds
add box 40 20 10 at 0,0,5 name block
add cylinder 4 20 at 0,0,0 name drill
csg drill cut block
add cube 4 at 30,0,2 name peg
replicate peg 3 step 8,0,0 group pegs
group block assembly
```

### Look, check, files

| Verb | Notes |
|---|---|
| `list` | every object |
| `measure <a> [b]` | size, or distance between two |
| `validate [name]` | watertight check |
| `save <file.csv>` / `open <file.csv>` | scene files |
| `export <file.stl\|.stla\|.obj> [scale s] [only a,b]` | `scale` = millimetres per viewer unit |

`run_commands` and `live_run` answer each line with `ok | <line>` or `ERR | <line>`, then `->` and
what the verb reported (a size, a file written, the error). The last line is `[all ok]` or the
number of errors.

### Turtle studio verbs

| Verb | Notes |
|---|---|
| `tt <LOGO>` | one line of LOGO on the studio turtle |
| `ttblock` ... `endtt` | several lines as one program |
| `tundo [n]`, `tclear`, `treset` | undo, erase drawing, new turtle |
| `tstats`, `tprops`, `tsource` | what is drawn, turtle properties, design as text |
| `tset key=val ...` | `pencolor fillcolor color pensize detail fillmode fillthick speed shape joints pen visible x y z heading pitch roll` |
| `tsave <f.logo>`, `tload <f.logo> [add]` | |
| `tcommit [prefix p] [nobake] [clear]` | drawing -> scene objects |

```cmds
treset
ttblock
  color white detail 48
  push up 90 cylinder 10 20 pop
  color red
  pu up 90 fd 19 down 90 pd
  push up 90 cone 10 8 pop
endtt
tstats
tcommit prefix toy_
list
validate
export toy.stl scale 1
```

## 6. What `tcommit` / `turtle_commit` creates

- One mesh object **per colour**, named `<prefix>turtle_<colour>` (`<prefix>turtle` when there is
  only one colour). Hex colours appear without the `#`.
- Several objects are put in one group, named from the prefix (else `turtle`).
- The default fuses the overlapping pieces of each colour into a watertight body. `nobake`
  (`bake=False`) skips that.
- Overlap the parts you want fused. Parts that only touch are unreliable.
- Use `list` / `list_objects` to get the exact names before using them.

## 7. Turtle LOGO

The turtle starts at the origin facing +X; left = +Y, up = +Z. Angles are degrees. `;` or `#`
starts a comment. Arguments are separated by spaces: `goto 5 -3 0` is three numbers, so write
subtraction as `5 - 3`. Functions need parentheses: `sqrt(16)`.

| Group | Commands |
|---|---|
| Move | `fd n`, `bk n`, `goto x y z`, `teleport x y z`, `setx v`, `sety v`, `setz v`, `home` |
| Turn (relative) | `rt a`, `lt a`, `up a`, `down a`, `roll a` |
| Turn (absolute) | `seth a` (heading), `setpitch a`, `setroll a`, `setorientation h p r` |
| Curves | `circle r`, `arc r extent`, `arcs r extent steps`, `circlev r`, `arcv r extent` |
| Pen | `pu`, `pd`, `pensize r` (tube radius, `0` draws nothing), `width d`, `joints on\|off`, `dot d` |
| Colour | `color c`, `pencolor c`, `fillcolor c` (name, `#rrggbb`, or `r g b`) |
| Solids (fill colour) | `cube s`, `sphere r` (centred on the turtle); `box dx dy dz` (`dx` forward from the turtle, centred sideways and in height), `cylinder r h`, `cone r h` (start at the turtle, go forward) |
| Smoothness | `detail n` (sides on round things) |
| Mesh file | `loadstl "part.stl" [scale]` |
| Fill | `beginfill` ... `endfill`, `fillthick t`, `fillmode auto\|slab\|hull\|flat` |
| Stamp shapes | `begin_poly` ... `end_poly`, `addshape name`, `shape name`, `shapesize s`, `shapestretch sx sy sz`, `tilt a`, `stamp`, `clearstamps` |
| Text | `write 'HELLO'`, `fontsize h` |
| State | `push`, `pop`, `clone name`, `select name`, `undo`, `clear`, `reset` |
| Control | `make x e`, `repeat n [..]`, `for i a b [..]`, `while e [..]`, `if e [..] else [..]`, `to name :a ... end`, `print` |
| Assemblies | `part name :a ... endpart`, `place name args [as inst] [mirror l\|f\|u] [scale s]`, `group name ... endgroup`, `use file` |
| Values | `xcor ycor zcor heading pitch roll isdown filling pensize width detail`, `distance(x,y,z)`, `towards(x,y)` |

Notes:

- `up` / `down` **tilt** the turtle. Pen up / down are `pu` / `pd`. `up 90` points it at +Z.
- `rt`, `lt`, `up`, `down`, `roll` turn relative to the way the turtle already faces.
  `seth` / `setpitch` / `setroll` set the angle against the world.
- To place a part and come back: `push  ...  pop`.

A stool: four legs with a seat that overlaps their tops, so it fuses into one solid.

```logo
to leg :h
  push up 90 cylinder 2 :h pop
end
color #8a5a2b
repeat 4 [ push pu fd 12 pd leg 15 pop rt 90 ]
pu up 90 fd 15 down 90 bk 14 pd
box 28 28 2
```

### `loadstl`

`loadstl "part.stl" [scale]` draws an STL or OBJ file as part of the design, in the fill colour.

- The middle of the part's bounding box lands on the turtle; the file's own origin is not kept.
- The file's x / y / z run along the turtle's forward / left / up, so turn the turtle to aim it.
- The extension may be left off. A name without a folder is looked for next to the `.logo` being
  loaded, then in `turtle_lib`, the viewer folder, `meshes`, `mcp_work/out`.
- A saved `.logo` stores the file name, not the triangles. Keep the file.
- It prints the triangle count and size.
- STL has no colour. A mesh with gaps in its surface may not fuse or cut cleanly.
- The turtle cannot cut holes: commit, then use `csg ... cut`.

Editing an exported or downloaded part (use a full path if the file is somewhere else):

```text
treset
tt color #3a7bd5 loadstl "C:/parts/bracket.stl"
tt pu up 90 fd 10 down 90 pd color red sphere 3
tcommit prefix edit_
```

## 8. Where relative file names go

| Used in | A relative name means |
|---|---|
| `save_scene`, `open_scene`, `export_mesh`, `export_color_parts`, `render_preview`, `turtle_save`, `turtle_load` | `mcp_work/out` in the viewer folder |
| paths **inside** `run_commands` text | the server process's current folder: **use full paths** |
| `python commands3d.py file.cmds` | the folder you run it from |
| `live_run` | reading: `mcp_work/out`, then the viewer folder, then `turtle_lib`; writing: `mcp_work/out` |

## 9. How live mode differs

- `new` starts a new timestamped scene and `open` switches the viewer to that file. Nothing is erased.
- The turtle verbs draw in your Turtle Studio window. Before `tclear`, `treset` or `tload`
  replaces a design, a copy is saved in `mcp_work/out`.
- It will not overwrite an existing file outside `mcp_work`.
- A line that fails leaves the scene as it was.
- `delete` and `rename` also update booleans that pointed at the object. (In the server scene they
  do not.)
- Requests wait while an animation script is running.
- The viewer listens on this computer only. The server finds it by itself; there is nothing to
  configure beyond the menu tick.

## 10. A good routine for an agent

1. `live_status` if the user wants to watch; otherwise work in the server scene.
2. Look before editing: `list_objects` or `live_list`.
3. Draw with the turtle or `add`; check with `turtle_state` / `tstats`.
4. Commit, then `render_preview` and look at the picture (`live_pull` first for the live scene).
5. For printing: `validate`, then `export_mesh(fuse=True)`.
6. Tell the user the full paths of any files written.

## 11. Without MCP: `commands3d.py`

The same command verbs (section 5), including the turtle verbs, with no server and no `mcp`
package (`numpy` and `manifold3d` are still used). Run it from the app folder.

One script, or several run in order as one scene:

```powershell
python commands3d.py rocket_holder.cmds
```

```powershell
python commands3d.py first.cmds second.cmds
```

Piped lines (with no file name, or `-`, it reads standard input):

```powershell
"add cube 10 name block", "export block.stl" | python commands3d.py
```

If you run it with nothing piped in, type the lines, then press Ctrl+Z and Enter to run them.

- It starts with an **empty scene** and keeps nothing. End with `save` or `export`; `open
  scene.csv` first to carry on from an earlier one.
- Turtle drawings need `tcommit` before `save` or `export`.
- Relative file names mean the folder you run it from.
- Mesh data (`import`, `turtle`, `tcommit`) is written to the app's `meshes` folder, and saved
  scenes refer to it by name. Do not delete files a scene still uses.
- It prints `ok |` / `ERR |` per line. A failed line does not stop the rest. The exit code is `0`
  when all succeeded, otherwise `1`.
- It cannot reach the open viewer: use File > Open scene there on the saved `.csv`.
- MCP-only extras are not here: `render_preview`, `export_color_parts`, fused export, `live_*`.

From your own Python program (put the app folder on the path):

```python
import sys

sys.path.insert(0, r"C:\Users\Linda\Trading_Bot_V2\Ron\Code\3dViewerApp")
from commands3d import Session

scene = Session()
report = scene.run("""
add cylinder 6 40 color silver name body
add cone 6 14 at 0,0,40 color red name nose
export demo_rocket.stl
""")
print(report)                       # the same text the command line prints
for r in report.results:            # or line by line
    if not r.ok:
        print("failed:", r.line, "->", r.msg)
```

`run` never raises. `report.ok` and `report.errors` summarise it, and calling `run` again keeps
adding to the same scene.
