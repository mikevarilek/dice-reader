# Dice render experiments

Git keeps only the written guides here. The image batches, masks, logs, manifests and generated HTML are local. The [validation tools](../blender-dice/validation/), [gallery builders](../blender-dice/galleries/) and [reader comparisons](../dice-reader/evaluation/) live with the source code. See [local asset storage](../DEVELOPMENT.md#what-to-back-up-outside-git).

## Studio

[Inspect the Windows readings](studio-results.html) · [Find every score](studio-values.md) · [Compare the real d6s](studio-photos.html) · [Read the results](../dice-reader/STUDIO.md)

Open the HTML files locally with their neighboring image folders intact. The main viewer compares the previous and current Windows ZIPs on the same PNGs. Choose a group and result, then select a die. The camera replay is paired with the diverse originals. The twelve-die trials use two of every type. Only the d6 comparison uses physical photographs, with manually supplied die boxes and all photos of that appearance excluded from training for the prediction.

| What to inspect | Local viewer |
|---|---|
| Camera crops beside rendered dice, materials and scoring marks | [Render guide](studio-guide/index.html) |
| Effect of reducing pixel count on the same 96 trays | [Image sizes](studio-camera.html) |
| Matching 720p, 1080p and 4K Blender renders | [Native resolutions](studio-native.html) |
| Same 24 throws at 0°, 15° and 30° from vertical | [Camera angle](studio-angle.html) |
| Dark vein across a leading 1 on the same d12 | [Marbling controls](studio-marble.html) |
| User-selected dice and values | [Custom rolls](studio-custom/readings.html) |
| Repeated types and identical results | [Twelve-die examples](studio-repeats/readings.html) |
| Offline PNG pairs to open manually | [Tabletop Trials](../dice-reader/out/TabletopTrials/Start.html) |

See [Studio capture](../blender-dice/STUDIO_CAPTURE.md), [custom render commands](../blender-dice/CUSTOM_ROLLS.md), [the artwork audit](../blender-dice/STATUS.md) and [the Windows evidence](../dice-reader/STUDIO.md) for reproduction. The examples now serve as regression and development material. The studio-h720, studio-h1080 and studio-h2160 pilot directories had placement differences and are excluded. Use studio-native720, studio-native1080 and studio-native2160 for paired comparisons.

## First mixed reader preview

[Inspect the reader’s predictions](reader-results.html) · [One exact example per score](reader-values.md) · [Browse full rolls](poly-examples/index.html) · [Inspect the real d6 labels](d6-boxes/index.html) · [See the validation report](POLY_AUDIT.md)

Start with [the proof sheet](poly-checks/proof-sheet.png), [the d4 engraving comparison](poly-checks/d4-comparison.png) and [the six meshes](poly-inspector/six-shapes.png). The [Blender workflow](../blender-dice/README.md) creates the dice, lights, trays and scoring masks. [The reader report](../dice-reader/POLYHEDRAL.md) explains how the images are used and why synthetic results do not measure real mixed-dice accuracy.

Open reader-results.html locally with this folder structure intact. Choose a batch and an outcome, click a row for a close-up, then switch between Reader, Reference, Plain and Empty. An orange question mark means a withheld reading. A red box indicates an accepted error. The three numbering studies are paired. The d6 photo tab uses reviewed appearance folds with supplied body boxes.

## Earlier Blender d6 experiment

**Numbered d6.** [Browse 812 Blender frames](numbered-d6/index.html), [view all eight styles](numbered-d6-sheet.png) or [reproduce the numbered d6 training test](CYCLES.md).

## Earlier Godot d6 experiment

[Compare representative crops and labels](comparison.png) · [48 original renders](baseline.png) · [24 revised renders](pilot_01.png) · [Projected regions](pilot_01/regions.jsonl)

The Godot generator is retired. These results and local images remain available for historical comparison. Use [Blender](../blender-dice/STUDIO_CAPTURE.md) for new renders.

![Sample of six original renders, revised renders, existing webcam photos and label overlays](comparison.png)

Each column shows the same face value. The examples are selected for comparison, with different camera angles and placements. The bottom row shows the projected die box in blue, idealized top corners in green and numeral box in orange. The labels are separate from the training pixels.

## What ran

On 2026-12-29 I used Godot 4.7 stable, Vulkan Forward+ on an RTX 3080 Ti, seed 413. I worked in a scratch copy to avoid starting the saved 38,400-image job. I omitted the invisible Blender reference instance and its external dependency. All active meshes were already embedded in the scene. Godot reported unavailable user shader caching and system certificate access. Both render runs completed and produced readable PNGs. The main scene and normal capture code remain unchanged.

- **baseline/** contains one generated material and one pose for each of the six faces under all eight original presets. Only seed, counts, destination and quit-on-finish changed in the scratch capture loop. The numbers visually match their columns, including the underlined six. This checks one sample per combination, not all possible outputs.
- **pilot/** is the first trial with a smooth tray. **pilot_01/** is the revised trial from the archived preview script, with dark mats, a leather surface, marbling, two meshes, four ink and resin combinations, dot and underline marks, randomized exposure, blur, grain, yaw and placement. Each group holds the physical style, lamp and camera fixed across all six faces. The trial used the scratch output path.
- All images are 320 × 320 single-die crops. The real reference group contains the same 240 development photos used in the [reader investigation](../dice-reader/INVESTIGATION.md). The pilot styles were deliberately chosen to resemble them.

## Differences we can measure

| Measurement | Original 48 | Revised 24 | Real 240 |
|---|---:|---:|---:|
| Median image brightness | 188.6 | 26.1 | 24.2 |
| Median outer border brightness | 179.2 | 24.6 | 22.8 |
| Mean fraction of near-white pixels | 13.53% | 0.34% | 0.74% |
| Median distance of numeral from center, % of width | Unmeasured | 14.1% | 13.0% |

Brightness is 0.299 R + 0.587 G + 0.114 B on 8-bit display values after resizing to 320 square. Each image contributes its median to the group median. The 20-pixel outer band is a background proxy and can contain a die or shadow. Near-white means brightness above 245. Centers are estimated manually for real photos and by the projected ink box center for the pilot. These statistics cannot establish visual realism alone.

## Do these renders help recognize real dice?

Run `python blender-dice/legacy/compare_d6_pilot.py` from the workspace root with the [probe dependencies](../dice-reader/README.md). The script also checks that all four sets have six values, each record names a corresponding file, projected corners fit the image and numeral boxes fit inside the die boxes.

I used the existing rotation-tolerant d6 matcher, keeping its patch radius fixed. Only synthetic examples were used as references. The query set was all 240 real d6 crops.

| Reference images and numeral locations | Real query locations | Correct |
|---|---|---:|
| All 48 original, automatic | Automatic | 62/240 (25.8%) |
| 24 original, automatic, four per value | Automatic | Mean 50.0/240 across 1,000 random subsets, range 20–75 |
| 24 revised, automatic | Automatic | 100/240 (41.7%) |
| 24 revised, projected | Automatic | 92/240 (38.3%) |
| 24 revised, projected | Manually marked | 145/240 (60.4%) |

With automatic locations on both sides, the pilot scored 31, 14, 10, 28, 9 and 8 correct out of 40 for faces 1 through 6. The aggregate disguises poor reads of 3, 5 and 6. Matching the same centering method across both sides may matter. Supplying only the synthetic center slightly hurt, and supplying both centers helped. Test that hypothesis separately.

The fixed patch size favors images with similar scale. Camera, light, mesh, material and framing changed together. The comparison measures their combined effect on a crude template matcher. It says nothing definitive about neural network accuracy or new cameras. No neural network was trained.

## Why the original distribution is risky

1. **Camera and scale.** The original controller orbits the origin, aims at the die center every time and returns zero target offset despite the off-center comment. The cube is 0.16 scene units across. Camera distance is measured from the origin, with the die center 0.08 units higher. At the saved field of view this produces very large crops. A stationary overhead camera sees rolls in different parts of one frame.
2. **Appearance shortcuts.** Only the Helvetica mesh participates. Opaque randomization changes the body and leaves the same cyan numeral material. Material and desk are redrawn inside the face loop, then reused for 40 poses of that one value. A learner can associate an appearance or background with an answer. In the pilot every style shows every value.
3. **Light and optics.** The normal loop allocates equal counts to all presets, including candlelight and overexposure. The original adds the same small blur blend and grain strength everywhere. Shadows, reflections and color clipping vary much more with the actual camera and tray.
4. **Labels.** The original exports a filename. The pilot additionally projects the actual mesh vertices and top ink vertices for boxes and uses the cube's ideal corners for the face polygon. Coordinates are pixels from upper left before optical blur. Boxes include the six's orientation mark. These are geometric approximations, without occlusion masks or readability guarantees.

## What to change before scaling

1. **Measure real capture sessions.** Take empty tray frames and full-resolution photos with known placements near the center and edges. Record field of view, distance, die width, numeral height, blur, clipped highlights and exposure. Keep a separate unseen set and camera session untouched. The existing crops cannot tell us how often a detector will miss a die.
2. **Refine the physical die.** The pilot still has smooth, flat-looking ink. In Blender vary the bevel, real recess depth, paint fill height and dark walls visible around the stroke. Add serif and decorative fonts, different six marks, glossy and translucent resin. Check a neutral six-view sheet for every mesh before using its labels. Compare a small set of matching Blender Cycles reference renders for reflections and translucent materials.
3. **Break correlations.** Cross each die style with multiple lights, surfaces and camera setups. Reuse a setup for all values with independent poses. Keep extreme illumination as a separate stress test. Retain diverse light trays for generalization. Estimate camera noise and focus from actual frames and reduce image size to sensor resolution before cropping. Avoid mirroring text.
4. **Generate the right supervision.** Render full trays with empty scenes, distractors and several dice. Include isolated, touching and partly hidden rolls. Use a separate ID render for visible masks, and tag clipped, unreadable or cocked dice. Store camera and light settings, physical set, session and roll IDs. For a tetrahedral d4 label the repeated result marks, since the d6 top-plane calculation cannot apply.
5. **Test one change at a time.** Compare real-only training, real plus original renders and real plus revised renders using equal budgets. Evaluate identical held-out physical sets and sessions. Score failures on hand-marked faces first, then predicted faces, then full rolls including misses, extras and abstentions. Scale only changes that reduce real errors.
