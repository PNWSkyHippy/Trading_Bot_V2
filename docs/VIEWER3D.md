# 3D viewer, Turtle Studio, and MCP

Last verified: 2026-12-07 against `Ron/Code/3dViewerApp/viewer3d.py`,
`turtle3d.py`, `turtle_gui.py`, `turtle_core.py`, `live_link.py`,
`mcp3d_server.py`, `commands3d.py`, `boolmesh.py`, `MCP_REFERENCE.md`,
`MAC_PORT_NOTES.md`, `Ron/Code/RayStudio/README.md`, and `handoff.py`.

This is **not** the trading engine. It is the scene editor under `Ron/Code/`.
Do not publish it from this repo (trading history and keys live here) —
`MAC_PORT_NOTES.md` says copy `3dViewerApp` into its own repo when releasing.

## Intent

`viewer3d.py` is a Tk scene editor around the author's `class3d.py` library.
The scene CSV is the source of truth; POV-Ray is the offline renderer; a
Taichi GGUI child process is the default live 3D view.

Turtle Studio (`Tools > Turtle Studio…`) is a 3D LOGO pad that commits
triangle meshes into that scene. An MCP server (`mcp3d_server.py`) can drive
either a headless scene or the **open** viewer (localhost only).

## Which copy is live

| Tree | Role (as of 2026-12-07) |
|---|---|
| `Ron/Code/3dViewerApp/` | **Canonical editor.** This week's turtle / MCP / live-link work landed here. No “Send to Render Studio” button. |
| `Ron/Code/RayStudio/` | Snapshot project: copied viewer + `RayTrace/src/TkRay_Tracer.py` + `handoff.py`. **This** copy has Send to Render Studio. `RayStudio/README.md` still says the originals are unused — that is stale; the original viewer kept moving. |

Work saved in one tree does not appear in the other. Both live-control
implementations write `~/.viewer3d_live.json` (override with
`VIEWER3D_LIVE_FILE`). Tick **Tools > Allow live control (MCP)** in **one**
viewer at a time.

MCP examples in `MCP_REFERENCE.md` hard-code
`C:\Users\Linda\Trading_Bot_V2\...`. Point clients at **this machine's**
`Ron/Code/3dViewerApp/mcp3d_server.py` (or the RayStudio copy you actually
run), not that path.

## How to run

Python **3.12** (`taichi==1.7.4` in `requirements.txt`; 3.13+ has no Taichi
wheels). Working directory must be the viewer folder so `scene3d.csv`,
`pov/`, `meshes/`, and `turtle_lib/` resolve.

```powershell
cd Ron\Code\3dViewerApp
python viewer3d.py              # default: Taichi GPU window is the main view
python viewer3d.py --classic    # old Tk viewport
```

macOS (from `MAC_PORT_NOTES.md`): `python3.12 viewer3d.py` after
`pip install taichi numpy pillow` and `brew install povray`.
`TAICHI_PYTHON` overrides which interpreter launches the preview child.

Window: `1450x920` (Taichi) or `640x920` (`--classic`). F1 / `?` / `H` open
`help3d.py` context help.

### Turtle Studio (in the viewer)

`Tools > Turtle Studio…` opens one `TurtleStudioWindow` (`620x820`). Reopening
raises the existing window. Tabs: Console (LOGO + Enter), Pad (keys + 3D
view), Pen (pose / colours / fill), Script (edit + Rebuild). Bottom row:
Undo / Clear / Reset / Open / Add / Save / **Commit-to-scene**.

Autosave: `turtle_studio_autosave.logo` in the viewer folder. Commit turns
ghosts into normal `mesh3d` entries (move / CSG / STL all work). F1 lists
commands.

### Headless / CLI (no Tk viewer)

From `Ron/Code/3dViewerApp`:

```powershell
python commands3d.py rocket_holder.cmds          # command verbs; ttblock … endtt = LOGO
python turtle3d.py turtle_lib/mickey.logo out.stl
python turtle3d.py turtle_lib/mickey.logo out.csv
python mcp3d_server.py                           # stdio MCP (agent clients spawn this)
```

`turtle3d.py` usage: `program.logo out.stl|out.obj|out.csv`. A `.logo` file
cannot group, cut, hollow, or export by itself — commit or `commands3d` for
that.

Examples live in `turtle_lib/` (`mickey.logo`, `rocket_holder.logo`,
`rubiks_cube.logo`, `shapes.logo`, `3drect.logo`).

## Architecture

```
Ron/Code/3dViewerApp/
  viewer3d.py         Tk App: CSV scene, menus, undo, preview child
  taichi_preview.py   GGUI preview (stdout protocol: PICK / XF / KEY / CMD)
  class3d.py          Author's OO 3D library (learning code — see MAC_PORT_NOTES)
  pov_export.py       scene → pov/scene3d.pov  (Z-up → POV <x,z,y>)
  director3d.py       camera director (F8)
  lathe3d.py          lathe (F7)
  turtle3d.py         LOGO language
  turtle_core.py      turtle state / undo / commands (shared with Studio)
  turtle_geom.py      tubes, stamps, hulls, bake (optional manifold3d)
  turtle_gui.py       Turtle Studio window
  turtle_session.py   headless studio session
  commands3d.py       add/move/csg verbs + Session
  mcp3d_server.py     MCP tools (stdio)
  live_link.py        127.0.0.1 JSON socket for live_* tools
  boolmesh.py         CSG (optional manifold3d)
  MCP_REFERENCE.md    full MCP / verb / LOGO catalog (do not duplicate)
  MAC_PORT_NOTES.md   Mac port memory + library quirks
  t_turtle_*.py       headless / withdrawn-Tk smoke tests
```

Preview protocol (also in `MAC_PORT_NOTES.md`): viewer writes
`pov/_preview.npz` atomically; preview prints `PICK` / `XF` / `KEY` / `CMD`
on stdout; viewer applies them on the Tk thread. While the preview is open
the Tk 3D view is paused unless **Draw here too** is checked.

Live MCP: `Tools > Allow live control (MCP)` → `live_link.set_enabled`.
Port + random token go to `~/.viewer3d_live.json`. Marker file
`.live_link_on` remembers the checkbox. Nothing off localhost can connect.

## MCP (short)

Full tool table, command verbs, and LOGO grammar:
[`Ron/Code/3dViewerApp/MCP_REFERENCE.md`](../Ron/Code/3dViewerApp/MCP_REFERENCE.md)
(also served by the `reference` tool / `viewer3d://reference`).

Needs `mcp` (repo pins `mcp==1.30.0`) and `numpy`. `manifold3d` is **not** in
`requirements.txt`; `boolmesh.available()` / `turtle_geom` treat it as
optional. Without it, CSG / watertight print bake reports failure and leaves
the mesh as-is.

Two places to work:

| | Server scene (`run_commands`, `run_turtle`, …) | Open viewer (`live_*`) |
|---|---|---|
| On screen | no | yes |
| Needs | nothing | viewer running **and** live control ticked |
| Saved | only if you `save_scene` / `export_mesh` | viewer's active scene after each call |

`live_send` copies the server scene into the viewer. `live_pull` replaces the
server scene with the viewer's.

## RayStudio render loop (copy only)

Only `Ron/Code/RayStudio/`:

1. Run `RayStudio/3dViewerApp/viewer3d.py`.
2. **Send to Render Studio** (button under the POV-Ray panel, or Render menu)
   writes `3dViewerApp/pov/sent_<scene>_<time>.pov` and `handoff_state/send.json`.
3. `RayTrace/src/TkRay_Tracer.py` picks it up. **Render POV Still** (or a
   camera strip / Camera Director).

Send is on the editor's **menu** window, not inside the Taichi window. A new
send does not cancel a render already running. Old `sent_*.pov` files can be
deleted. F8 in the **studio** opens or raises the editor.

`RayStudio/README.md` also records a CustomTkinter `add_ctk_progress`
recursion bug that was fixed in both `quick_tk` copies; sibling `add_ctk_*`
helpers still have the same pattern and are unused by the studio.

## Tests

From `Ron/Code/3dViewerApp` (`PYTHONPATH` = this folder):

```powershell
cd Ron\Code\3dViewerApp
$env:PYTHONPATH = "."
python t_turtle_core.py
python t_turtle_api.py
python t_turtle_session.py
python t_turtle_scene.py
python t_turtle_gui.py          # withdrawn Tk; needs a display
```

Do not point tests at the real `scene3d.csv` — copy it to a scratch dir
(`MAC_PORT_NOTES.md` testing pattern).

## Pitfalls

- `cd` into `3dViewerApp` before launch. Imports and CSV/mesh paths are
  relative to that folder (`viewer3d.py` inserts `HERE` on `sys.path`).
- Two viewers with live control share one connection file; the second clobbers
  the token.
- `MCP_REFERENCE.md` Claude snippet is a **Linda** Windows path. Rewrite it.
- `manifold3d` missing ≠ crash, but combine/cut/hollow/print-fuse will not
  produce a watertight body.
- Taichi 1.7.4 GGUI: number keys are never reported; use letters. Don't use
  `Camera.track_user_inputs` (Y-up × dt). ImGui KeyCtrl assert (exit 3) on
  window switches: viewer auto-reopens with `--resume`.
- `class3d.py` / `overloaded_inc.py` are learning code with known quirks
  (spheres have no `_points`; `OpOverloaded` points compare equal). The
  viewer works around them — don't “fix” the library unless asked.
- First run with no `scene3d.csv` executes `test3d_lib.py` and dumps whatever
  `main()` left into the new CSV.
- RayStudio README “originals are unused” is wrong after Dec 2026 turtle
  work. Prefer `Ron/Code/3dViewerApp` unless you need Send to Render Studio.
- POV on Windows historically goes through `wsl povray`; Mac/Linux call
  `povray` directly. Image maps must sit in `pov/`.

## Related

- `docs/CARD_GAMES.md` — Tk card table (same `Ron/Code/` tree, different app).
- `Ron/Code/RayStudio/README.md` — render-studio copy and handoff.
- `Ron/Code/3dViewerApp/MCP_REFERENCE.md` — MCP tools and LOGO/command verbs.
- `Ron/Code/3dViewerApp/MAC_PORT_NOTES.md` — Mac setup, library quirks, preview protocol.
- Trading bot: `docs/README.md`.
