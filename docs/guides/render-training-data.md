# Render training data in Blender

To train [Capture’s detector](train-reader.md#train-the-capture-detector), render the [Studio trays](#recreate-the-recorded-batches), [matched lookalikes](#matched-dice-and-non-dice) and [patterned surfaces](../../blender-dice/README.md#detector-scenes). For the reading models, [the Studio renderer](../../blender-dice/renderer/render_dataset.py) also supplies individual crops. Keep the separate Roll Lab artwork out of training.

1. [Run a small batch](#start-with-a-small-inspection) with Blender 5.0, Windows fonts and the [tray scans](../../assets/surfaces/README.md).
2. [Select the split](#pick-a-split-before-rendering) before generating images for training or evaluation.
3. [Check the labels](#validate-independently) before packing the data.

To repeat the published study, start with the setup below and use the [recorded batch commands](#recreate-the-recorded-batches).

## Start with a small inspection

From the workspace root, use Blender 5.0 in a fresh background process. These example paths must be new. Confirm that the selected TrueType files in [renderer/dice_materials.py](../../blender-dice/renderer/dice_materials.py) are present under C:/Windows/Fonts. The Windows font files stay on the rendering machine. They are not distributed with the app.

~~~powershell
$blender = 'C:\Program Files\Blender Foundation\Blender 5.0\blender.exe'
$base = @('--background','--factory-startup','--python-exit-code','1','--threads','2','--python')
$studio = @('blender-dice/renderer/render_dataset.py','--')
& $blender @base @studio --out render-review/studio-local-pilot --group a --styles garnet,drift,reef,indigo,papaya,char --rigs linen --quick --trays 6 --all-types --samples 24 --seed 71039
if ($LASTEXITCODE -or !(Test-Path 'render-review/studio-local-pilot/settings.json')) { throw 'Inspect the Blender log before continuing.' }
python blender-dice/galleries/build_batch_gallery.py render-review/studio-local-pilot
~~~

Open the generated `index.html`. This run renders six mixed views with one die of each type, a shared empty frame and 36 crops showing 1. Toggle paint masks and projected outlines to compare the actual image and labels. The first local [pilot gallery](../../render-review/studio-pilot/index.html) is available on the rendering machine.

The generator refuses an existing destination or a saved input scene. Check the exit code and the final settings.json. A partial folder may contain valid PNG files and a truncated manifest. Use a fresh directory to retry. Blender supplies NumPy. OptiX on a supported NVIDIA card is preferred for both Cycles rendering and denoising. Other Cycles backends use Open Image Denoise. Use `--cpu` for CPU rendering or `--raw` to omit the final denoiser. Rendering and training have different hardware needs from the reader.

## Compare camera and rendered examples

Open the [local comparison guide](../../render-review/studio-guide/index.html) for seven numbered d6 photo comparisons, face-reading examples, mixed throws and cases that need a new view. The camera examples and their reviewed boxes are development data. All other shapes use simulated examples only. Try the body and scoring overlays, or toggle the paired empty tray. Use the arrow keys to move through a group.

The guide reads relative image links inside this workspace. It never copies the original photos. Keep the generated page and the camera crops local. [galleries/build_render_guide.py](../../blender-dice/galleries/build_render_guide.py) uses only the Python standard library. After generating the recorded batches and confirming the reviewed d6 photos are present, run the following command to create a fresh guide.

~~~powershell
python blender-dice/galleries/build_render_guide.py --out render-review/studio-guide-local
~~~

## Scene design

* **Solids.** The [geometry catalog](../../blender-dice/GEOMETRY.md) and [engraved mesh builder](../../blender-dice/renderer/render_polyhedra.py) seat the actual rounded support face on the table. The scored surface is the top face except on the d4, where three matching inscriptions surround its highest vertex. Standalone 6 and 9 have an orientation cue. A d10 value of 10 is printed as 0. These batches exclude pips, percentile dice, bottom-reading d4s and special symbols.
* **Light and material.** Polished resin, plain plastic, marbled and flecked castings, metal and painted recesses have separate material responses. Transparent and mica finishes contain small, irregular foil fragments inside the shell. The key light, fill, strip reflection and room brightness vary independently of the pose. A mix of warm and cool sources creates colored highlights. Most ground surfaces combine the [shared 2K color, roughness and tangent-space normal scans](../../assets/surfaces/README.md). Procedural grounds use local fibers, grain or embossing.
* **Camera.** Perspective and actual lens defocus are rendered in Cycles. Crop magnification changes both focal length and aperture setting. Lens shift varies framing without changing the physical die. Tray cameras have a modest tilt and a changing field of view. The d4 placement check limits grazing views of apex marks. The tabletops are broad enough to stay out of the frame boundary.
* **Rolls.** Trays mix colors and matching sets. They include repeated types, copies of the same physical design and repeated values. Objects may share mesh data, with distinct world matrices and independent projected labels. Most camera and light configurations last at most 12 nonempty trays. Each has one matched empty view and slight exposure variations. Physical bounding spheres and screen-space boxes are separated. This makes a readable-roll experiment. See [the challenge set](baseline-renderer.md#check-for-false-reads) for merged dice, clipping, clutter and non-dice.
* **Limits.** These are generated settled poses. Real dice can land tilted, touch, roll behind an object or use conventions outside this catalog. The d6 is the only shape with matching real examples here. Paint geometry can be correct while glare, blur or low contrast obscures a result. Synthetic verification alone cannot validate a camera system.

## Pick a split before rendering

Use the named groups below. The generator validates that any subset passed with --styles or --rigs belongs to the selected group. The three test groups have their own font files, styles and surface recipes within Studio. Several use the same material families seen in development. Keep pilots, Roll Lab, held-out renders, crops, repeats, and their derivatives in separate roles. Review and tune only on training or development batches. Run blind inference after model and rejection thresholds are frozen.

| Group | Use | Style and surface options |
| --- | --- | --- |
| a | Train | Garnet, drift, reef, indigo, papaya, char, bone, night. Linen, suede, oak, cream, felt, denim. |
| b | Train | Brass, fruit, frost, dusk, pine, aqua, rouge, canary. Same available surfaces as a. |
| c | Train | Sunbeam, claret, patina, petal, fern, cinder, graphite. Emboss, knit, pepper. |
| print | Train | Ten distinct numeral fonts on knit, emboss or flannel surfaces. |
| tip | Train | Only d4s. Fifteen typefaces on linen, oak, cream, emboss and pepper. |
| stone | Train | Alabaster, glacier, biscuit, opal and rime. Dark flannel and umber surfaces. |
| dev | Development | Cherry, ceramic, midnight, chalk. Slate or velour. |
| soft | Development | Inkblue, chalk, ochre. Familiar dark emboss and pepper backgrounds under diffuse lights. |
| blind | Reserved test | Jade, sand, violet, cobalt, lilac. Onyx, walnut or wool. |
| clean | Reserved test | A single pale set with dark paint under diffuse light, on a dark pad. |
| dozen | Reserved stress test | Willow, porcelainblue, sienna and honey. Ashwood, baize, granite and storm. |
| lab | Demo only | Shell, lagoon, scarlet, citron. Consistent slate matte ground and projection across all renders. |

Use the lowercase names in the command line. The exact list of fonts and material parameters is in [renderer/dice_materials.py](../../blender-dice/renderer/dice_materials.py).

| Option | Effect |
| --- | --- |
| --poses 1 | One 320 × 320 crop for each value, rig and style, 60 per combination. Zero disables regular crops. |
| --sides 6 | Crop-only subset for a standard group with --trays 0. Also accepts comma-separated choices. |
| --extra 1 | Two more d4 passes and one more d20 pass per style and rig, adding 28 crops. |
| --extra-d4 2 | Two additional d4 passes per set and surface. Use with a group that includes d4 except tip and lab. |
| --quick | Crop only the value 1 for a quick visual check. |
| --trays 48 | Nonempty rolls per rig, cycling one through six dice. Zero omits trays. |
| --large | Add one tray each of 7, 8, 9 and 10 dice per rig, with a wider field of view. |
| --width 960 | Tray width in pixels, in a 3:2 frame. Choose a multiple of three at least 768. |
| --all-types | Every nonempty tray gets exactly one of each shape. |
| --layout mixed | Cycle standard, reflected and scrambled layouts across the requested styles. Other choices fix one layout for all sets. Default standard. |
| --samples 28 | Cycles samples per pixel. Higher settings can smooth difficult glossy or transmissive materials. |

Group c uses a different rendering profile. The [camera settings](../../blender-dice/renderer/camera_profiles.py) use the measured d6 crop size and favor a near-vertical lens, with tilted examples, more focus variation, highlights and dark foreground shadows. The Standard color transform permits abrupt highlight clipping. Most other groups use AgX with medium-high contrast. The three procedural ground patterns are inspired by high-frequency detail in the available development photos.

The d4-only group uses the same full physical tetrahedron, including all visible neighboring marks. Its sets range from a narrow vertical 1 to a wide serif 1, with both lining and non-lining numerals. Each pose saves four results per selected set and surface. Choose the pose count directly. No trays are generated. The group excludes fonts used by Studio development and reserve groups.

Print varies lettering and ink on all six shapes. Its ten additional font files differ from all the other Studio groups. They include heavy slab serifs, old-style and condensed figures, short stems, very broad base strokes on 1 and a range of openings in 4. In the [recorded training batch](../../render-review/datasets/studio-train-print/index.html) every shape gets three passes per value. The d4 gets two more, for five per value. Compare [the 1](../../render-review/datasets/studio-train-print/crops/knit_slatebar_d4_000_01.png) with [the 4](../../render-review/datasets/studio-train-print/crops/knit_slatebar_d4_001_04.png) on the same light casting. The broadest font uses a full-width underline for 6 and 9. Varying cap height, wall color, shallow engraving, gloss, camera tilt and the size of the light source changes how clearly the strokes separate.

Stone emphasizes a different difficulty. From directly overhead, pale dice with soft lighting can have very little brightness difference between their top face and their neighbors. The long-lens crop view has a tilt of 0.1–6.4 degrees. Some views use a brighter ambient fill with two large opposing softboxes. Three sets have varying amounts of visible marbling, one has a nearly uniform surface and another simulates frosted resin. Each uses dark ink. The fonts, set recipes and ground textures are distinct from the Studio development, reserved and demo groups.

Soft rolls cycle through two to six dice. Blind and clean use independent shuffled type and result sequences for coverage, with separate modes for deliberate pairs, complete sets and repeated types. At 72 regular trays per surface, the full recipe includes every one of the 60 results on each surface. These throws are stratified. Their value frequencies should not be used to study the fairness of a physical die.

Dozen uses only trays. Alternate rolls contain one or two of each d4, d6, d8, d10, d12 and d20. Every third pair uses the same finish for all dice. Other throws include two coordinated sets and a mix of colors. Each surface has one paired empty reference. Use an even --trays count per surface and --poses 0. The recorded recipe takes 24 rolls on each of four surfaces. This gives 12 of each count on every surface with all 60 individual results covered on each. It uses the standard face layout and a separate seed. The wood and stone surfaces use existing local scans with fresh texture scales and rotations. Other surfaces use procedural grain. Camera distance and framing accommodate 12 dice while the proximity set tests harder contact cases separately.

The lab group produces one shared 320 × 320 crop reference, one 1200 × 800 aligned tray reference and one or more passes over all 60 results per style. The long lens, lighting, viewpoint, center and assigned sizes are shared. Random yaw is stable for each seed, style, pass, type and value. Crop records contain an empty_file. The app can extract the die and its shadow from the pair. No simulated webcam or test model is involved in this artwork step.

## Data contract

Studio preserves [the polyhedral label convention](baseline-renderer.md#physical-and-label-conventions). Files in `labels.jsonl` and `scenes.jsonl` use paths relative to the batch. Read `empty_file` from each tray record because a rig can have several paired backgrounds. Empty shots have zero dice and point to themselves. The group, layout, style, variant seed, materials, camera position, projection, lighting and exposure appear in the manifests or `settings.json`. When the selected layout is mixed, use each individual die's layout. Crops store the die directly in the row. Tray rows include `expected_count`, `arrangement` and `dice`.

For a Capture replay, provide the tray image and optionally its empty reference. Keep the count, box locations, silhouettes, scoring paint and rotations for scoring. The Studio release replay also takes the expected count.

Masks are 8-bit images with per-die IDs at pixel centers. They describe visible scoring paint after the recess walls hide parts of the floor and before sampling, denoising, highlights and defocus. Projected mark bounds cover all scoring paint on the floor, including all three repetitions on a d4. Embedded flakes and material effects do not change the geometric masks.

## Validate independently

Run the desktop Python checks with NumPy and Pillow. Use a fresh audit directory for every Blender invocation. The validation scripts import the existing [independent audit](mesh-audit.md) implementations. They never invoke the dice reader. Numeric validation is separate from predictions.

~~~powershell
$batch = 'render-review/studio-local-pilot'
$audit = 'render-review/studio-local-checks'
$env:OPENBLAS_NUM_THREADS = '1'
& $blender @base blender-dice/validation/validate_blender_meshes.py -- --batch $batch --output $audit --rays 1
python blender-dice/validation/validate_dataset.py $batch $audit --report "$audit/report.json"
~~~

The Blender step reconstructs the exact engraved meshes and verifies the recipe against the batch. It checks connectivity, triangle windings, assignment of paint to all faces, direction of the normals, presence of 6/9 cues and the support area in each scoring pose. It records first-hit ray samples on the paint and, by default, one camera view of each style and shape per modality if available. Set --rays -1 to probe every view. The output includes separate JSON and NPZ files per layout. The [recorded audits](../reports/renderer-experiments.md#studio-and-roll-lab) used --rays 1 for the Lab and training batches and --rays -1 for the development, soft, blind, clean and dozen batches.

The Python step compares the ray stencils to TrueType renderings from Pillow, projects the independently inspected meshes, checks silhouettes, camera poses, coverage, arrangement, tray references and masks. It reports the first-hit intersection over union on the sampled camera views. It also uses known glyph locations and the corresponding font to compare visible RGB against projected numeral templates. That last check can identify a missing or washed-out inscription. It is much easier than reading an unknown die in an unknown view. For a d4 it counts three marks per result.

Run a separate, descriptive comparison against the 213 unclipped manually reviewed d6 development photos if available.

~~~powershell
python blender-dice/validation/measure_photometry.py render-review/datasets/studio-train-a render-review/datasets/studio-train-b render-review/studio-sensor-second render-review/datasets/studio-train-c
~~~

The command reports tenth, fiftieth and ninetieth percentiles. The diagnostic resamples the longest die-box dimension to 144 pixels for comparable light and texture measurements. Background detail is the ninetieth percentile absolute horizontal difference in 8-bit luma outside the die. Relative edge strength uses the 96th percentile luma gradient around the score divided by local 95th-to-5th percentile contrast. These depend on the chosen masks, background texture and printing. They are descriptive checks, separate from model accuracy.

## Nearby, touching and obstructed dice

[renderer/render_close_dice.py](../../blender-dice/renderer/render_close_dice.py) separates three camera tasks in sibling folders, each with scenes.jsonl, empty reference frames, masks and settings. Keep the trial counts separate. All expected counts are the actual physical counts. The close batches have their own validation step because ordinary Studio checks require separated bounding boxes.

* **tight** gives readable dice in groups of two, four or six. The closest two convex silhouettes are 3–8 or 9–16 pixels apart in the 960 × 640 frame. Their axis-aligned boxes can overlap. The first two mask IDs identify this pair.
* **contact** gives two readable dice in verified physical contact. A pair of opposed support points or a vertex touching a cube wall defines the contact. Every result remains visible in the geometric paint mask. This is a positive case, even if the detector merges the two bodies.
* **challenge** asks the reader to withhold the total. A fingertip, frame boundary, stacked die or eraser on one of two touching dice hides at least 75% of one score. Props are simplified procedural models. A partially hidden result is unavailable to the reader even though the generator knows it. The ground-truth expected count includes both dice in a stack.

~~~powershell
$close = 'render-review/studio-local-close/dev'
$closeAudit = 'render-review/studio-local-close-checks'
& $blender @base blender-dice/renderer/render_close_dice.py -- --out $close --seed 301931 --split dev --samples 28
& $blender @base blender-dice/validation/validate_blender_meshes.py -- --batch "$close/tight" --output $closeAudit --rays -1
python blender-dice/validation/validate_close_dice.py $close $closeAudit --report "$closeAudit/report.json"
python blender-dice/galleries/build_batch_gallery.py "$close/tight"
~~~

Append `--plan` to the first command to test all placements and paint rays without rendering or creating a batch. The geometry audit reuses the same mesh collection across all three subsets. It measures the first pair's gap from a convex hull of point differences, checks the separating planes and contact witnesses in 3-D, and verifies the visibility, clipping, stack support and mask areas against the expected decision. The separate camera ray probes in this command cover tight rolls. The renderer itself also checks intervening objects by casting rays to the scoring paint before it records the labels.

## Matched dice and non-dice

[renderer/render_rejection_pairs.py](../../blender-dice/renderer/render_rejection_pairs.py) addresses two opposite mistakes. The guard can reject a light numbered d6 against a busy dark textile, or accept a keycap as a d6. Each trial pairs a single physically modeled die with a single similarly printed object. Location on the tabletop, yaw, camera, lamps, exposure and typeface match within each pair. Some objects also share the paint color and full material shader of the die. The printed value can differ. There are stepped, skirted and tapered keycaps, metallic coins, printed tiles, chips, polygonal tokens and round counters with numbered panels.

The training group has twelve die finishes including three additional pale sets, with four high-detail surfaces and light arrangements. One empty image per rig supports the same tray comparison used by the desktop reader. The separate development group uses four distinct die sets and font files, resampled surface textures, different cameras and new prop dimensions. The development finishes include chalk, already used in the soft development batch. Reserve them for development. Neither group uses the blind or clean finishes.

The manifest for [the training gallery](../../render-review/datasets/studio-guard-train/index.html) and [the development gallery](../../render-review/studio-guard-dev/index.html) is scenes.jsonl. Records alternate between the genuine die and its distractor. Each image has a unique roll_id. Keep both members of each pair_id together. All trials use an expected count of one, except the empty references. Only negative trials have reject_roll set to true. These have an empty dice array and a prop record with its actual projected box. Use a predicted foreground box when measuring detection. Positive trials have exactly one entry in dice. The labels.jsonl file is an alternative single-die index of those same positive tray images, with coordinates in the entire 768 × 512 frame. Count each control once.

~~~powershell
$guard = 'render-review/datasets/studio-local-guard'
$guardChecks = 'render-review/studio-local-guard-checks'
& $blender @base blender-dice/renderer/render_rejection_pairs.py -- --out $guard --split train --seed 659134 --samples 20
& $blender @base blender-dice/validation/validate_blender_meshes.py -- --batch $guard --output $guardChecks --rays 1
python blender-dice/validation/validate_rejection_pairs.py $guard $guardChecks --report "$guardChecks/report.json"
python blender-dice/galleries/build_batch_gallery.py $guard
~~~

Use `--plan` to check placements without rendering and `--quick` for 12 pairs per rig. A quick run with the production seed is a subset of the same split. Keep it out of training and evaluation. The Studio `hard` export reads only training rows marked for rejection and keeps trials where its detector actually proposed a suitable single box. Compare the number exported with the original count before interpreting any rejection benchmark.

## Demo artwork

[renderer/render_app_demos.py](../../blender-dice/renderer/render_app_demos.py) renders [four paired compositions](../../render-review/studio-demos/index.html) on the same 1200 × 800 flannel surface with one shared empty frame. Capture starts the camera. To view the sample images, choose **More tools** and then **Demos**. It uses a mix of existing non-reserved materials, including familiar training and Lab finishes. Keep its demo split out of training and performance estimates.

The clear example always shows 3 on a d4, d6 and d8, 4 on a d10, 7 on a d12 and 20 on a d20, totaling 40. The diagnostic changes the d10 to a printed 0, which means 10. A matte paper disc rests on the tip of the d4. Its radius comes from the projected sight lines to all three apex inscriptions. The diagnostic has an unknown total. The manifest retains the physical value for inspection, with readable set to false on the d4 and no pixels assigned to it in the visible mask.

~~~powershell
$demo = 'render-review/studio-local-demos'
$demoChecks = 'render-review/studio-local-demo-checks'
& $blender @base blender-dice/renderer/render_app_demos.py -- --out $demo --seed 27438 --samples 160
& $blender @base blender-dice/validation/validate_blender_meshes.py -- --batch $demo --output $demoChecks --rays -1
python blender-dice/validation/validate_app_demos.py $demo $demoChecks --report "$demoChecks/report.json"
python blender-dice/galleries/build_batch_gallery.py $demo
~~~

Use `--designs arc aurora ember jewel` to select the desired compositions. Omitting that option renders all four. Use `--plan` on the first command to check geometry, framing and occlusion without creating files. The independent [demo audit](../../blender-dice/validation/validate_app_demos.py) checks the camera and empty reference, verifies the visible paint against the actual mesh and tests the hidden rays against the inscribed circle of the disc.

## Recreate the recorded batches

Use the workspace-root PowerShell variables from the first example. These are separate runs. Replace existing output paths with fresh folders. The published suites now serve as regression tests. For new work, reserve fresh rolls before choosing settings. The earlier proof folders, including both sensor pilots, were development diagnostics and were excluded from the training sets.

~~~powershell
& $blender @base @studio --out render-review/studio-lab --group lab --poses 1 --samples 36 --seed 97843
& $blender @base @studio --out render-review/datasets/studio-train-a --group a --seed 435891 --samples 28 --layout mixed --poses 1 --extra 1 --trays 48 --rigs linen,suede,oak,cream,felt
& $blender @base @studio --out render-review/studio-dev --group dev --seed 738560 --samples 32 --layout standard --poses 1 --extra 1 --trays 60 --large
& $blender @base @studio --out render-review/datasets/studio-train-b --group b --seed 281037 --samples 28 --layout standard --poses 1 --extra 1 --trays 48 --rigs denim,oak,suede,cream,felt
& $blender @base @studio --out render-review/studio-sensor-second --group c --seed 449125 --samples 30 --sides 6 --trays 0 --poses 1
& $blender @base @studio --out render-review/datasets/studio-train-c --group c --seed 57290 --samples 30 --layout standard --poses 1 --trays 36 --extra 1
& $blender @base @studio --out render-review/datasets/studio-train-tip --group tip --seed 813141 --samples 26 --layout mixed --poses 8
& $blender @base @studio --out render-review/datasets/studio-train-print --group print --seed 305317 --rigs knit --samples 22 --layout standard --poses 3 --extra-d4 2 --trays 0
& $blender @base @studio --out render-review/studio-soft --group soft --seed 312891 --samples 34 --layout standard --poses 1 --trays 30 --width 1200
& $blender @base @studio --out render-review/studio-blind --group blind --seed 623858 --samples 36 --layout standard --poses 1 --trays 72 --width 1200 --large
& $blender @base @studio --out render-review/studio-clean --group clean --seed 567116 --samples 36 --layout standard --poses 0 --trays 78 --width 1200
& $blender @base @studio --out render-review/studio-dozen --group dozen --seed 468201 --width 1440 --layout standard --poses 0 --trays 24 --samples 36
& $blender @base @studio --out render-review/datasets/studio-train-stone --group stone --seed 529728 --samples 26 --layout standard --poses 3 --trays 6 --width 960
& $blender @base blender-dice/renderer/render_close_dice.py -- --out render-review/studio-close/dev --seed 301931 --split dev --samples 28
& $blender @base blender-dice/renderer/render_close_dice.py -- --out render-review/studio-close/test --seed 534987 --split test --samples 28
& $blender @base blender-dice/renderer/render_app_demos.py -- --out render-review/studio-demos --seed 27438 --samples 160
& $blender @base blender-dice/renderer/render_rejection_pairs.py -- --out render-review/datasets/studio-guard-train --split train --seed 659134 --samples 20
& $blender @base blender-dice/renderer/render_rejection_pairs.py -- --out render-review/studio-guard-dev --split dev --seed 975632 --samples 20
~~~

Use the listed seeds, number of samples, style order, selected surfaces and backend to reproduce the scene recipe. GPU model, driver, denoiser, Blender build, fonts and texture revisions may change individual pixels. The original Studio lab and early pilot manifests predate the additional material-family and scoring-rule fields. Their score interpretation and original label fields are unchanged.
