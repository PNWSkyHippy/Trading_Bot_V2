# RayStudio

The 3D viewer (scene editor) and TkRay_Tracer (render studio) as one project.
These are copies. The originals in `Ron\Code\3dViewerApp` and `Ron\Code\RayTrace` are not used or changed.

## Start

Run either one; each opens the other when needed.

    3dViewerApp\viewer3d.py        design the scene
    RayTrace\src\TkRay_Tracer.py   render, camera strips, movie maker, image editing

## Work

1. In the editor, design the scene and set the view, width and Draft/Final.
2. Press **Send to Render Studio** (button under the POV-Ray panel, or the Render menu).
3. In the studio, press **Render POV Still** (or a camera strip / Camera Director).

**3D Scene Editor** in the studio (F8, Edit menu, or its button) opens the editor or brings it forward.

Each send writes a new `3dViewerApp\pov\sent_<scene>_<time>.pov`. Sending again does not change a
render already running. Old `sent_*.pov` files can be deleted.

## Good to know

- Send is in the editor's main (menu) window, not inside the Taichi window.
- In Taichi mode the render is framed like the Taichi view at its normal 1280x800 shape. If you resize
  that window, the left and right edges can differ a little.
- Scenes are copies taken when this project was made. Work saved in one place does not appear in the other.
- Live control (MCP) is still registered to the original viewer, and both viewers share one
  connection file, so turn live control on in only one of them at a time.

## Progress bar fix (here and in the original)

With CustomTkinter installed, `quick_tk\core\forms.py` `add_ctk_progress` called itself until Python gave up
(`RecursionError`), so the studio's render buttons failed. Fixed in this project's `quick_tk` copy and in the
original `Ron\Code\quick_tk`.
`add_ctk_switch`, `add_ctk_segmented_button`, `add_ctk_slider`, `add_ctk_entry` and `add_ctk_textbox` still have
the same pattern in both copies (the studio does not use them).

## Before retiring the originals

- Copy over any scenes, meshes and turtle files made in the originals since the copy.
- Point the MCP registration at `RayStudio\3dViewerApp\mcp3d_server.py`.
- Update the Mac copy.
- `pov_scene_studio.py` (the old editor) was left out on purpose.
