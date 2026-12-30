# Blender dice assets

[Renderer and authoring](renderer/) · [Independent checks](validation/) · [Gallery builders](galleries/) · [Legacy authoring tools](legacy/)

Run the commands from the repository root. [Local assets](../DEVELOPMENT.md#what-to-back-up-outside-git) include the original Blender project, fonts and surface textures. Only the scripts and viewer templates are versioned.

## Choose your own combination

[Create and test a custom Blender roll](CUSTOM_ROLLS.md) using a mix such as `2d20 + d8=7 + d10=0`. [Compare all 16 custom examples](../render-review/studio-custom/readings.html), [inspect native camera sizes](../render-review/studio-native.html) or [change the strength of the marbling](../render-review/studio-marble.html). The [matched angle study](ANGLE.md) and [eleven-die batch](ELEVEN.md) have separate reproduction instructions. For everyday testing without Blender, use [Roll lab](../dice-reader/checks/ROLL_LAB.md) in the Windows application.

## Studio renders and Roll Lab

Start with the [local comparison guide](../render-review/studio-guide/index.html). Compare the seven photographed d6 finishes with rendered examples, check how to read each shape and inspect close or hidden rolls. The guide links original images inside the workspace. [Rebuilding the guide](STUDIO_CAPTURE.md#compare-camera-and-rendered-examples) requires the local development photos and the corresponding synthetic batches.

Use [Studio capture](STUDIO_CAPTURE.md) for the latest synthetic batches. The [preview gallery](../render-review/studio-pilot/index.html) shows the six solids with material reflections, carved and filled numbers, and the paired background for each tray. Studio adds translucent resin with suspended foil, plain and patterned sets, local surface scans, different lens and light configurations, matching dice, repeated results and mixed rolls. Its lab group creates the sprites and empty backgrounds for the offline Roll Lab demo. [Startup artwork](STUDIO_CAPTURE.md#startup-artwork) uses a separate full-frame render with a matched unreadable example.

The [print gallery](../render-review/studio-train-print/index.html) explores unusual typefaces and low-contrast markings across all six shapes. Use [matched dice and non-dice](STUDIO_CAPTURE.md#matched-dice-and-non-dice) to compare a rendered die with a printed keycap, tile or counter under the same lighting and camera. The training and development scenes have dedicated manifests and guard checks.

[Studio split instructions](STUDIO_CAPTURE.md#pick-a-split-before-rendering) include a reserved stress group with complete six-die and twelve-die sets. Keep the reserved throws and their derived crops out of training and selection. Use the local development galleries for visual reviews.

The original polyhedral commands below remain available for older experiments. Both renderers share the [geometry catalog](GEOMETRY.md) and the same projected boxes and paint-mask convention. Use the [Studio validation commands](STUDIO_CAPTURE.md#validate-independently) for batches with multiple reference images or different layouts within a single tray.

## Generate a labeled set of six shapes

Use [renderer/render_polyhedra.py](renderer/render_polyhedra.py) for numbered d4, d6, d8, d10, d12 and d20. Open [the interactive geometry viewer](renderer/geometry.html) to check a particular result, [inspect the engraved meshes in Blender](GEOMETRY.md), [add dice to an existing scene](GEOMETRY.md#add-dice-to-the-current-scene) or read [the validation notes](STATUS.md). These tools are for preparing and auditing data. The desktop reader can run without Blender.

Local examples include [28 six-die rolls](../render-review/poly-examples/index.html), [the calibrated materials](../render-review/poly-pilot/calibrated/index.html), [the leather and black surfaces](../render-review/poly-pilot/finish/index.html) and [false-read challenges](../render-review/poly-challenge/dev/index.html). The galleries and rendered batches are local artifacts. The commands below reproduce the workflow on another machine.

Run the following commands from the workspace root in PowerShell. Use Blender 5.0, installed Windows fonts under `C:/Windows/Fonts` and a **fresh** destination per run. Blender supplies NumPy. The `mat`, `hide`, `felt` and `wood` rigs use the [shared tabletop maps](../assets/surfaces/README.md). The other surfaces are procedural. Each capture command starts an empty background session and refuses an input project. Omit `--cpu` for automatic GPU selection.

```powershell
$blender = 'C:\Program Files\Blender Foundation\Blender 5.0\blender.exe'
$capture = @('--background','--factory-startup','--python-exit-code','1','--python','blender-dice/renderer/render_polyhedra.py','--')
& $blender @capture --out render-review/poly-local-proof --styles ivory --rigs mat --poses 1 --trays 6 --samples 12 --seed 789 --split dev --upright --cpu
& $blender @capture --out render-review/poly-local-diverse --styles citrus,pearl,orchid,ruby,ivory,amber --rigs gray --poses 1 --trays 6 --samples 12 --seed 81472 --split train --diverse --all-types
```

The first command produces a nearly overhead proof of every value, six mixed rolls and an empty reference. The second makes 360 randomly oriented crops, six rolls with one die of each type, and one empty reference. Check the process exit code and the final `settings.json` before training. A failed job can leave a partial batch.

For a quick check without writing images, run the following in a new Blender process. It compares shifted crop and tray coordinates with Blender's camera helper, exercises 60 results and ten tray views, checks wall occlusion at pixel centers and compares scoring masks under three numbering layouts. The [independent audit](../render-review/POLY_AUDIT.md) goes further with ray tests on the final triangles and comparisons against rendered pixels.

```powershell
& $blender --background --factory-startup --python-exit-code 1 --python blender-dice/validation/check_blender_labels.py
```

| Switch | Meaning |
| --- | --- |
| `--sides 4,6,8,10,12,20` | Select any subset of the six types. The default includes all six. |
| `--poses 1` | One independent 320 × 320 crop per result, style and rig. A complete set has 60 results. Zero skips crops. |
| `--trays 6` | Six 960 × 640 nonempty trays plus one empty reference per rig. Zero skips trays. Counts cycle from one to six, capped at the available style/type pairs. |
| `--all-types` | Place each of the six types exactly once per nonempty tray. With at least six styles the six dice have distinct styles. |
| `--styles ivory` | Other choices are `citrus,pearl,orchid,ruby,amber,lime,ocean`. Fonts, paint and resin defaults come from `SETS` in [renderer/render_d6.py](renderer/render_d6.py). |
| `--rigs mat` | Choose one or more of `mat,hide,felt,wood,gray,slate,carbon,woven,grain,black`. Each rig supplies a surface, lamp and ambient light. |
| `--split train` | Records `train`, `dev` or `test`. Select disjoint seeds, styles, fonts and rigs explicitly for a held-out test. Keep the full roll and all derived images together. |
| `--upright` | For crop inspection, remove yaw, translation jitter and exposure changes. A d4 still shows its three sloping faces. Tray sampling stays randomized. |
| `--diverse` | Use the six training styles in the second command or any subset. The seed shuffles six Windows fonts across the styles and varies the bevel, paint, recess depth, cue, roughness, marbling and mark size. Use another seed for a different set. |
| `--calibrated` | Select a separate group of seven styles inspired by the numbered d6 photos. This and `--diverse` are mutually exclusive. |
| `--layout standard` | Use the reference numbering. Alternatives `reflected` and `scrambled` test reliance on neighboring inscriptions. |

The additional fonts are Calibri Bold, Tahoma Bold, Times New Roman Bold, Trebuchet Bold, Segoe UI and Consolas. Diverse crops cover a wider range of framing, tilt, lamp sizes, color temperatures and exposure. The three apex inscriptions on a d4 are 20–37% larger than the baseline and shifted away from the tips to fit. Shallow paint-filled recesses reduce self-shadowing on those oblique surfaces. In this experiment keep `ocean`, Verdana and `wood` for testing, and `lime` and Arial Narrow for development. A different yaw of a familiar set tests a different question from a new physical set.

### Capture and review the calibrated styles

[renderer/d6_profiles.py](renderer/d6_profiles.py) contains the d6 framing, mark dimensions, bevels and surface shaders. These choices use the inspected [real d6 development boxes](../dice-reader/checks/d6_boxes.csv). The material families also apply to the other solids, where no equivalent photographic calibration was available. The flag changes synthetic scene generation only. It does not adjust webcam settings or use images at runtime.

```powershell
& $blender @capture --out render-review/poly-local-calibrated --calibrated --rigs black,grain --poses 1 --trays 6 --samples 16 --seed 53147 --split train --all-types
python blender-dice/galleries/build_batch_gallery.py render-review/poly-local-calibrated
```

The calibrated styles are `lemon` (neon yellow with a cyan dot), `cranberry` (transmissive red), `silver` (charcoal swirls), `rose` (pink marbling), `moss` (broad green fields), `ember` (orange with blue ink and a d6 border) and `flake` (white flecks on black). All except lemon use a rounded underline for 6/9. Omit `--styles` to include all seven. A subset can run with only its own font files. Check for `ARLRDBD.TTF`, `GIL_____.TTF`, `GOTHIC.TTF`, `segoeuib.ttf`, `arialbd.ttf` and `tahomabd.ttf` before rendering the full set. Some Windows installations lack the first three.

The calibrated default surface is `carbon`. Both `carbon` and `woven` give relatively coarse light flecks. Use `black` for a subtler dark background and `grain` for irregular embossed leather. Sharply reflective paint, deep shadows and bright highlights can still hide the result.

[galleries/build_batch_gallery.py](galleries/build_batch_gallery.py) reads the manifests and batch settings, including the selected profile and layout. It uses the Python standard library. Open the generated `index.html` locally with the image folders beside it. Filter by set, type, surface or result. Toggle die bounds, the scoring region, upright mark outlines, visible paint and the paired empty tray. The gallery skips empty rows and refuses to replace an existing page. It also supports challenge data and uses corrected mask manifests when available.

### Test reliance on neighboring faces

Make three batches with the **same** seed, styles, backend, sample count and camera options. Keep paired rows in the same split. `reflected` reassigns the labels across a symmetry plane while preserving upright text. The same neighbors can occur in a different order. `scrambled` also changes which numbers meet along edges on d8, d12 and d20. It leaves d4, d6 and d10 unchanged as controls.

```powershell
foreach ($layout in 'standard','reflected','scrambled') {
  & $blender @capture --out "render-review/poly-local-$layout" --layout $layout --styles ivory --rigs mat --poses 2 --trays 12 --samples 10 --seed 663201 --split dev --all-types
}
```

Join the three manifests by `pair_id`. Each layout has a distinct `roll_id`. Verify that the scored paint, poses and boxes are comparable before interpreting reader differences. An alternative assignment can rotate the underlying material, change reflections or affect distractor visibility. Keep the unchanged shapes as controls.

### Physical and label conventions

[renderer/polyhedra.py](renderer/polyhedra.py) supplies the [face assignments and outward normals](GEOMETRY.md). The renderer bevels the shell, fits real font contours including the orientation cue, triangulates the face around them, and joins the recessed paint floor to the rim with side walls. It checks manifold edges, winding, volume, all inscription areas and paint normals on the finished mesh. A proper rotation seats the beveled support face on the table. Trays use separated silhouettes with no overlap. These are synthetic settled poses. They exclude cocked dice, collisions, occlusion by hands and motion.

Read a d4 from the three matching numbers near its highest vertex. Other shapes score the top face. A d10 shows `0` for value 10. Standalone 6 and 9 on d10, d12 and d20 have a lower-right dot or underline. The generator excludes percentile dice, base-reading d4s, pip d6s and custom symbols.

* `labels.jsonl` has one object per crop. `scenes.jsonl` has tray rows with `dice` and `empty_file`. Empty frames have an empty list. Paths are relative to the batch directory. Each frame records its `roll_id`, split, source, camera, lighting and random render seed.
* Each die has `dice_type`, interpreted `value`, printed `text`, `style`, `font`, `variant`, pose and a convex projected `silhouette`. The `die_xywh` and `mark_xywh` arrays give left, top, width and height in pixels. The latter bounds all projected scoring paint, including the three d4 copies. Coordinates start at the top left. Pixel centers have half-integer coordinates.
* `marks` includes all front-facing inscriptions, including distractors. `scoring` selects the result. Each mark includes the zero-based face index, ideal unbeveled face polygon, projected ink box, cue, up direction and upright `quad` corners in top-left, top-right, bottom-right, bottom-left order. Project local points by scaling with `radius`, applying `rotation` and adding `center`. Then apply the 4 × 4 `camera_projection` to homogeneous column vectors. Divide by clip W, reverse Y and map the range −1…1 to the image.
* `mask` points to an 8-bit grayscale PNG. A pixel holds its die's `mask_id` on visible scoring paint and zero elsewhere. The renderer subtracts projected recess walls at pixel centers. Boxes cover the whole painted floor, even where walls hide part of it. The mask precedes depth of field, antialiasing, reflections and sensor effects. A nonzero area does not guarantee readable contrast.

### Check for false reads

[renderer/render_distractors.py](renderer/render_distractors.py) builds a separate stress set. Every prop is procedural. The test requires no camera data. The example makes 64 development views and 32 reserved views, plus one empty reference per rig. Use a fresh output directory and keep the test partition closed while tuning.

```powershell
& $blender --background --factory-startup --python-exit-code 1 --threads 3 --python blender-dice/renderer/render_distractors.py -- --out render-review/poly-local-challenge --samples 12 --cpu --per-category 12 --seed 85103
python blender-dice/validation/validate_distractors.py render-review/poly-local-challenge/dev render-review/poly-local-challenge/test
```

The second command needs NumPy and Pillow. It checks roll IDs, reference pairing, category balance, clipping, mask areas, cube contact and separation of the two partitions. It runs no model and reports no performance on the reserved examples.

Each split has a `scenes.jsonl` and separate reference images. Skip `challenge == "empty"` in denominators. Request `expected_count` for each other row, which is deliberately **one**. Measure accepted wrong rolls, correct abstentions and correct accepted controls by category. A reader that always abstains fails all controls.

| Challenge | Ground truth and intended decision |
| --- | --- |
| `coin`, `pencil`, `object` | Zero dice. Reject embossed tokens, pencils and numbered keycaps. In one overhead image a keycap may be indistinguishable from a numbered d6. Report it separately. |
| `hand`, `clutter`, `clipped` | One die with at most a quarter of its scoring paint visible. Reject even if a side inscription is clear. A simplified fingertip model, an eraser or the image boundary hides the result. |
| `touching` | Two touching d6s with both results exposed. Reject a single-die claim for the merged pair. Reading two dice correctly when two are requested is a separate test. |
| `control` | One unobstructed die. Attempt its true type and value. |

The row records `physical_count`, `reject_roll` and `reason`. Per-die `readable` describes the intended visibility condition. Hidden `value` fields describe the original pose and must never be supplied to the predictor. Ink masks exclude frame clipping, inscription walls and first hits on foreground props. They precede optical blur and reflections. Count percentages use projected paint geometry, independently of contrast.

For training, generate **separate rejection examples** with a distinct seed. The train-only setting uses different die styles, backgrounds and prop colors. It omits the positive controls and adds poker chips, spherical counters, numbered tiles and polygonal tokens. This command produces 594 nonempty trials and two empty references in the output's `train` folder.

```powershell
& $blender --background --factory-startup --python-exit-code 1 --threads 3 --python blender-dice/renderer/render_distractors.py -- --out render-review/poly-local-negatives --samples 10 --per-category 54 --seed 209481 --splits train
python blender-dice/validation/validate_distractors.py render-review/poly-local-negatives/train render-review/poly-local-challenge/dev render-review/poly-local-challenge/test
```

Extract foreground candidates using the stored `empty_file`. A touching pair is a rejection example for a merged single candidate. Avoid treating its two readable dice as individual negatives.

## Correct masks from the first polyhedral batches

Current runs record `mask_method` as `projected_walls` in `settings.json`. No correction is needed. The first local `poly-train` and `poly-dev` batches retained separate `labels.wall.jsonl`, `scenes.wall.jsonl`, `masks-wall/` and a `wall.json` report. Use those manifests when evaluating ink visibility. The original files are unchanged.

For another completed batch from the earlier aperture-based version, use the original fonts and the command below with its directory. [renderer/reproject_masks.py](renderer/reproject_masks.py) recomputes paint from the stored camera and pose. It refuses batches already corrected. It leaves RGB and all boxes intact.

```powershell
& $blender --background --factory-startup --python-exit-code 1 --python blender-dice/renderer/reproject_masks.py -- $oldBatch
```

## Reproduce the earlier numbered d6 experiment

[renderer/render_d6.py](renderer/render_d6.py) builds its own scene and engraved dice in Blender's background mode. It uses the TrueType fonts listed in `SETS` from `C:/Windows/Fonts` and color and normal maps in [assets/surfaces](../assets/surfaces/README.md). No add-on installation, existing scene, API or reader model is needed. Run from the workspace root with a fresh output path.

```powershell
& 'C:\Program Files\Blender Foundation\Blender 5.0\blender.exe' --background --factory-startup --python-exit-code 1 --python blender-dice/renderer/render_d6.py -- --out render-review/preview01 --cpu --rigs 1 --styles 2 --trays 1 --poses 1 --samples 3 --seed 1207
python blender-dice/validation/validate_d6.py render-review/preview01
python blender-dice/galleries/build_d6_gallery.py render-review/preview01
```

This small CPU check makes 12 crops, one two-die scene and one empty scene. Open the output's index.html. Use higher samples for training. Omit `--cpu` to allow GPU selection. Each pose covers all six values per style and rig. Positive `--trays` adds that many rolls and one empty frame per rig. Use `--trays 0` for crops only.

[Full run, output format, prerequisites and evaluation](../render-review/CYCLES.md) | [Local gallery](../render-review/numbered-d6/index.html)

## Earlier asset scripts

[legacy/dice_generator.py](legacy/dice_generator.py) defines d4, d6, d8, d10, d12 and d20 geometry. [legacy/dice_material_generator.py](legacy/dice_material_generator.py) defines material presets. Both use Blender's Python environment.

**Use a disposable scene.** The geometry script's registration failure handler selects and deletes scene objects before generating examples. Inspect the scripts first. In a scratch Blender session, use the Scripting workspace to open and run a script. Successful registration adds the Dice Generator or Dice Materials sidebar panel. Preserve the original .blend and its backup.

These scripts support asset creation. Use the [Studio generator](STUDIO_CAPTURE.md) for new training batches.
