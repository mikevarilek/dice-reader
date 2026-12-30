# Inspecting the numbered dice

Open [the interactive viewer](renderer/geometry.html) in a browser. It works offline as a single file. Pick a result, rotate the solid, reveal outward normals and glyph bounds, or print the unfolded net. Teal shows the scoring face or apex. Orange shows the table contact face. For example, [d10 with a printed 0](renderer/geometry.html#d10-10) shows how that result differs from a printed 10 on a d12.

The viewer draws ideal faces and simple upright labels. See [the six engraved shapes](../render-review/poly-inspector/six-shapes.png) for the actual Blender meshes. Open [all 60 results in Blender](../render-review/poly-inspector/all-values.blend) to inspect them from any angle. The meshes are embedded. Select a die and look under Object Properties → Custom Properties for its type, printed token, reading convention and result.

## Add dice to the current scene

Use [renderer/dice_panel.py](renderer/dice_panel.py) in Blender 5 on Windows. Keep the file in this folder beside the geometry and capture scripts. This is a session tool. You can save the finished meshes in a normal project without installing an add-on.

1. In Blender's **Scripting** workspace, choose **Text → Open** in the Text Editor. Open `blender-dice/renderer/dice_panel.py` from disk. With the pointer over that editor, press **Alt+P** or choose **Run Script**.
2. Go back to **Layout**. In the 3D Viewport, enter **Object Mode**, leave Local View, press **N** and choose the **Dice** tab.
3. Place the **3D cursor** in an open area. Its Z coordinate is the table height. The tool spaces a set internally. Check for collisions with anything already there, including the startup cube at the origin.
4. Choose **Style**, **Numbering**, **Height** and **Yaw**. Height sets the finished mesh's vertical span in scene units. Yaw turns the die around world Z. Choose **Die** and **Result** for one die and click **Add d… at cursor**. The result is capped at the selected die's maximum. A d4 reads at its apex. A d10 set to 10 displays 0.
5. To add one of each shape, click **Add all six · highest results**. This centers a three-by-two grid on the cursor. Each die shows its highest result, independently of the single-die controls.

Each click creates a new **Engraved dice** collection in the scene root. The previous selection stays active. Select the new meshes in the Outliner to move or inspect them. Use Material Preview for resin, ink and engraving walls, or choose **Material** as the Solid viewport's color source. The initial result is stored as a custom property. If you rotate the mesh later this label stays fixed. **Ctrl+Z** undoes an insertion. Run the script again in a new Blender session to restore the panel.

Styles use installed fonts from `C:/Windows/Fonts`. If the panel reports a missing font, choose another style. The script generates meshes in a temporary scene and returns to the user's scene before linking the finished collection. It never opens or saves a project itself.

## Build an inspection scene

Use Blender 5 on Windows with the local fonts listed under `SETS` in [renderer/render_d6.py](renderer/render_d6.py). The inspector uses the same [engraved mesh generator](renderer/render_polyhedra.py) as the new polyhedral capture job. It needs no project file, add-on installation, camera, desk texture or model. In the Blender Text Editor, open [renderer/inspect_dice.py](renderer/inspect_dice.py) from disk and run it in Object Mode. It creates and switches to a new scene, preserving existing scenes. Start with a fresh Blender session if you want a standalone project.

From the workspace root, this opens an inspection scene containing one example of each shape.

```powershell
$blender = 'C:\Program Files\Blender Foundation\Blender 5.0\blender.exe'
& $blender --factory-startup --python blender-dice/renderer/inspect_dice.py
```

To write a project copy and CPU preview, choose a **new** destination directory. The background commands refuse existing destinations and input projects. The first produces six shapes with their highest result showing. The second places every result in order on a grid, reusing each mesh. The last opens a single interactive die.

```powershell
& $blender --background --factory-startup --python-exit-code 1 --python blender-dice/renderer/inspect_dice.py -- --out render-review/inspect-six --preview
& $blender --background --factory-startup --python-exit-code 1 --python blender-dice/renderer/inspect_dice.py -- --all-values --out render-review/inspect-all --preview
& $blender --factory-startup --python blender-dice/renderer/inspect_dice.py -- --sides 10 --value 10 --style ocean
```

Omit `--preview` to save only `dice.blend`. The default style is ivory. The linked six-shape PNG and all-values project above came from the two default ivory layouts in Blender 5.0.0. A separate background reload of the 60-pose scene found 60 render-visible dice, six shared meshes, maximum absolute rotation component error below 0.00000028 and maximum distance from the lowest vertex to the table below 0.00000012 in model units. The default scene in the original factory startup remains separate.

## What changed

The old [legacy/dice_generator.py](legacy/dice_generator.py) numbers faces by Blender mesh iteration order. Geometry creation and cleanup determine that order, so the intended opposite pairs and neighbors are lost. Its d10 is a pentagonal bipyramid. When one triangle rests on the table there is no parallel face on top. A camera looking for one level scoring face gets a physically different task.

These are measured results from [legacy/probe_original_geometry.py](legacy/probe_original_geometry.py) in Blender 5.0.0 on Windows. The probe uses the original class defaults, size 1, built-in font, digit size 0.6 and depth 0.05. It records shell polygons before engraving, actual cutter vertices before each boolean and the finished mesh. It imports the class without running the script's registration fallback.

| Die | Old shell | Old opposite printed pairs | Pairs meeting the chosen convention |
| --- | --- | --- | --- |
| d4 | 4 triangles | Apex labels | 12 cutters |
| d6 | 6 squares | 1–3, 2–4, 5–6 | 0 of 3 |
| d8 | 8 triangles | 1–7, 2–8, 3–5, 4–6 | 0 of 4 |
| d10 | 10 triangles | No parallel pairs | 0 of 5 |
| d12 | 12 pentagons | 1–7, 2–3, 4–12, 5–8, 6–9, 10–11 | 1 of 6 |
| d20 | 20 triangles | 1–19, 2–18, 3–20, 4–16, 5–17, 6–13, 7–14, 8–15, 9–11, 10–12 | 1 of 10 |

All original shell normals pointed outward in this run. No projected cutter was mirrored or crossed a face boundary with the default font. The finished old d6 had four nonmanifold edges. The other five meshes had none. The old add-on draws plain digits without a separate 6/9 cue. These observations apply to these settings and Blender version. The separate numbered-d6 [renderer/render_d6.py](renderer/render_d6.py) already uses defined face rotations and has its own engraving workflow.

## The new convention

[renderer/polyhedra.py](renderer/polyhedra.py) defines each die independently of Blender. Five shapes are [regular Platonic solids](https://mathworld.wolfram.com/PlatonicSolid.html). The d10 is a [pentagonal trapezohedron](https://mathworld.wolfram.com/PentagonalTrapezohedron.html) with ten congruent planar kites, twelve vertices and twenty edges.

We picked one physical numbering pattern per shape. The ring sequences below follow the photographed configurations in [Alea Kybos’ dice collection](https://www.aleakybos.ch/Configurations.htm). Read the upper rings counterclockwise from outside, looking down the positive Z axis. Each lower face sits directly opposite the corresponding upper face, so the sequence runs clockwise when viewed from below. The geometry viewer lets you inspect every edge and adjacent face.

| Die | Reference ordering in model coordinates | Opposite rule |
| --- | --- | --- |
| d4 | Vertices 1, 2, 3 around the bottom and 4 above. Every vertex has its own number on the three incident faces. | Read the three matching apex marks. The base lacks that value. |
| d6 | 1 on +Z, 2 on −Y, 3 on +X. The pose and glyph axes match the separate d6 capture script. | Sum 7 |
| d8 | 8, 6, 4, 2 around +Z, starting at 45° from +X. This matches the all-upright 8-first ordering catalogued as a possible d8_2. | Sum 9 |
| d10 | 9, 1, 7, 3, 5 around +Z, starting at +X. Configuration d10_1. | Printed tokens sum to 9. Printed 0 scores 10. |
| d12 | 12 on +Z then 3, 11, 9, 7, 8 from upper left. Configuration d12_3. | Sum 13 |
| d20 | 20 on +Z. From upper left in each ring, 2, 8, 14 then 18, 12, 10, 16, 6, 4. Configuration d20_4. | Sum 21 |

The orders describe face locations. Glyph rotations are explicit design choices. D8 and d10 marks point toward their own pole. D12 and d20 cap labels point to a reference vertex and the other labels toward a vertex away from their hemisphere's pole. Manufacturers vary digit orientation, font, cues, neighbors, and even opposite sums. The bounds reserve room for a 6/9 cue, with the actual line or dot chosen by the renderer. The real reading convention must be checked on unfamiliar sets. [Base-reading d4s](https://www.awesomedice.com/blogs/news/how-do-you-read-a-d4-die), [percentile dice](https://www.dndbeyond.com/sources/dnd/br-2024/playing-the-game), pip d6s and custom symbols are outside this generator's label convention.

### Alternative numbering for testing

The sidebar, `make_die(n, layout=...)` and `renderer/render_polyhedra.py --layout` support three arrangements. Each uses the same solid, valid opposing pairs, d4 apex convention, d10 zero mapping and readable glyphs.

| Layout | What changes |
| --- | --- |
| `standard` | The reference arrangement above. This remains the default and is the one in the interactive viewer. |
| `reflected` | Reverses the cyclic order of neighbors on every solid. The same numbers still touch. Each glyph is built afresh in the destination face's right-handed frame. |
| `scrambled` | Changes which numbers touch on 8 of 12 d8 edges and all 30 edges on each of d12 and d20. D4, d6 and d10 stay standard. |

The scrambled version is a deliberate stress test. Its upper rings in the same order as the table above are 8, 4, 2, 6 on d8, then 12, 10, 4, 5, 2, 6 on d12 and 20, 18, 12, 10, 8, 14, 16, 6, 4, 2 on d20. The lower faces follow the usual complementary sums. Pair the same results, styles and poses across layouts to check how much a reader depends on neighboring numbers. Treat the different layouts of the same roll as related observations.

### Geometry and placement

- `make_die(n)` returns model-space vertices, outward CCW face loops, normals, interpreted results and face-local marks sharing the same face indices. The origin is the center and maximum vertex radius is 1. A d10 has shorter belt radii. A d4 face's value identifies the result when that face is on the table.
- For the d10, poles are at Z = ±1. Ten belt points are spaced 36° apart at radial distance 10/11, alternating between heights ±a. A kite contains a pole and three successive belt points. For coplanarity, `(1+a) cos(36°) = 1−a`, giving `a = tan²(18°)`. The chosen pole-to-belt ratio is a style parameter. [Real d10 proportions vary](https://rpg.stackexchange.com/questions/114672/is-there-a-standard-d10-dimension-ratio/114735).
- A mark has separate `text` and `value`, in-plane `right` and `up` axes, and a rectangle centered on the face plane. Right crossed with up gives the outward normal. The four corners run top left, top right, bottom right, bottom left as seen from outside. Fitting the entire rectangle leaves room at the edges before beveling. The d10 mark shifts toward the broad end of the kite. The d20 reserves a wider rectangle lower in the triangle for two digits.
- `die.pose(value)` is a proper rotation. Transform points with `R @ point` or arrays with `points @ R.T`. Additional yaw is a rotation about world Z applied afterward. Seat the finished mesh by subtracting its actual lowest world Z. The scoring face is horizontal except on a d4, where the apex is highest. In an overhead orthographic view a d4 apex mark projects to just one third of its model height. This is a physical source of difficulty even with perfect geometry.

## Checks

With Python and NumPy, run the first two commands. They cover topology, exact dimensions, poses, mark containment, d4 separation, d6 rotation compatibility and viewer consistency. The net builder checks that every fold coincides in both faces, all faces preserve orientation and no two polygons overlap. Regenerate only the embedded viewer coordinates with `python blender-dice/renderer/build_geometry_viewer.py --update` after changing the specification. The last command runs the optional historical probe.

```powershell
python blender-dice/validation/test_polyhedra.py -v
python blender-dice/renderer/build_geometry_viewer.py
& $blender --background --factory-startup --python-exit-code 1 --python blender-dice/legacy/probe_original_geometry.py
```

An offline headless browser check also exercised all 60 poses, checked glyph transform handedness, the number of visible faces from above and below, d4 mark selection, narrow-screen layout and one-page net printing. Geometry checks establish shape and labeling consistency. Real-camera recognition still requires separately labeled photographs and roll tests.

The nine NumPy tests now cover 180 poses across all three layouts. Run the [panel probe](renderer/check_blender_panel.py) from the workspace root for the Blender-side insertion tests.

```powershell
& $blender --background --factory-startup --python-exit-code 1 --python blender-dice/renderer/check_blender_panel.py
```

Blender 5.0.0 passed a double Text Editor run, six single insertions and a full set from the 3D Viewport sidebar context. The probe checks dimensions, separation, pose, existing selections, active layer and collection, font use and rollback. An intentional partial build prints `Error: Simulated failure`. Expect a final `Panel OK` and exit code zero. Background testing uses explicit undo checkpoints and compares object and data inventories after undo and redo. It does not simulate clicking a visible sidebar or pressing keyboard shortcuts.

The optional full check also passed all 270 sidebar combinations on this Windows PC. It creates six shapes in each of the 15 styles and three layouts and checks the highest result for each. This requires all the preset fonts in [renderer/render_d6.py](renderer/render_d6.py) and [renderer/d6_profiles.py](renderer/d6_profiles.py).

```powershell
& $blender --background --factory-startup --threads 1 --python-exit-code 1 --python blender-dice/renderer/check_blender_panel.py -- --all-styles
```
