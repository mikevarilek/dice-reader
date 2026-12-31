# Renderer experiments · 2026-12-30

The [Blender renderer](../../blender-dice/renderer) passed its label and panel checks. These experiments test the generated images, labels and handoff to the original and Studio Windows readers. See the [latest renderer checks](../../blender-dice/STATUS.md) for the backgrounds used to train Capture’s detector.

Both Blender rendering paths loaded all nine [shared surface sets](../../assets/surfaces/README.md). The Studio reader correctly read all six dice on a [new oak tray](../../render-review/studio-surfaces-smoke/readings.html) and returned 29.

Both Windows builds processed the [six-die scene](../../render-review/studio-git-smoke/readings.html). This confirms that the scripts run together. It does not establish camera accuracy. Keep training batches under `render-review/datasets/`.

## Custom rolls and camera studies

[Custom rolls](../../blender-dice/CUSTOM_ROLLS.md) accept repeated dice and specified results. The optional `--read` command checks the original and Studio ZIPs with a supplied count. Ten planning and launcher tests passed. Three fully rendered camera sizes retain identical world poses over 24 rolls and 192 labeled dice per size. The [comparison](../../render-review/studio-native.html) verifies this before creating the viewer. Early attempts in studio-h720, studio-h1080 and studio-h2160 used a resolution-dependent placement margin and are excluded. At 1080p a [paired material check](../../render-review/studio-marble.html) changes the dark vein colors on Patina, and fixes the camera and poses. Both lighter variants eliminated three incorrect totals in this particular batch.

[Angle checks](camera-angles.md) cover the same 24 rolls from three directions, including all 60 legal outcomes. A separate [eleven-die study](eleven-dice.md) completes the set of rendered roll sizes through twelve. The camera and print checks measure artwork fidelity. Use [reader results](studio-results.md) for automatic recognition.

All the new custom examples are diagnostic or demo data. Keep them out of model selection. Future work should test unseen physical materials and fonts and vary pigment contrast during training, especially where dark detail intersects print. No live mixed-dice photographs were available.

## Studio and Roll Lab

The [Studio generator](../guides/render-training-data.md) adds six-shape renders with paired camera views, plain and patterned sets, visible foil inside resin, mixed lighting, true lens defocus and scenes with repeated dice and values. Try the [local camera and render comparison](../../render-review/studio-guide/index.html), [synthetic gallery](../../render-review/studio-pilot/index.html), [camera-profile proof](../../render-review/studio-sensor-second/index.html) or [Roll Lab source artwork](../../render-review/studio-lab/index.html). Generated galleries are local. The [reproduction commands](../guides/render-training-data.md#recreate-the-recorded-batches) require separate fresh directories.

**Validation conditions.** Windows, Blender 5.0.0, Cycles OptiX on an RTX 3080 Ti. The [independent audit routines](../guides/mesh-audit.md) are called by [validation/validate_blender_meshes.py](../../blender-dice/validation/validate_blender_meshes.py) and [validation/validate_dataset.py](../../blender-dice/validation/validate_dataset.py). All recorded views undergo camera projection checks against reconstructed meshes. A subset or all camera views then undergo a separate first-hit test for paint masks. The RGB counts below use known locations and the exact typeface. Each d4 has three marks. These counts measure the visibility of the generated artwork. They do not measure the reader's accuracy. The original four projection and wall-occlusion regression tests also passed.

| Studio batch | Crops | Nonempty trays | Die projections | Verified physical inscriptions | First-hit views, worst mask IoU | RGB crop matches | RGB tray matches |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Lab, demo only | 240 | 0 | 240 | 272/272 | 24, 1.0000 | 272/272 | — |
| Train A | 3,520 | 240 | 4,360 | 544/544 | 96, 0.9965 | 4,479/4,480 | 1,086/1,086 |
| Train B | 3,520 | 240 | 4,360 | 544/544 | 96, 0.9924 | 4,480/4,480 | 1,170/1,170 |
| Train C | 1,848 | 108 | 2,226 | 476/476 | 84, 0.9881 | 2,352/2,352 | 516/520 |
| Train Tip | 2,400 | 0 | 2,400 | 180/180 | 15, 0.9969 | 7,199/7,200 | — |
| Train Print | 1,880 | 0 | 1,880 | 680/680 | 60, 0.9963 | 2,280/2,280 | — |
| Train Stone | 1,800 | 12 | 1,842 | 340/340 | 52, 0.9884 | 2,040/2,040 | 50/50 |
| Development | 704 | 128 | 1,192 | 272/272 | 1,192, 0.9810 | 896/896 | 690/690 |
| Soft development | 360 | 60 | 600 | 204/204 | 600, 0.9914 | 408/408 | 304/304 |
| Reserved blind | 900 | 228 | 1,758 | 340/340 | 1,758, 0.9884 | 1,020/1,020 | 1,130/1,130 |
| Reserved clean | 0 | 78 | 273 | 68/68 | 273, 0.9900 | — | 377/377 |
| Reserved dozen | 0 | 96 | 864 | 272/272 | 864, 0.9877 | — | 1,152/1,152 |

One [indigo d20 crop](../../render-review/datasets/studio-train-a/crops/linen_indigo_d20_001_16.png) in A has strong glare over 16. The appearance check favored 18. In C, four gray marbled d4s showing 3 had one apex inscription each confused with 1. See [one difficult tray](../../render-review/datasets/studio-train-c/trays/emboss_tray_0011.png). One [slender Tip inscription](../../render-review/datasets/studio-train-tip/crops/cream_tower_d4_001_03.png) covered only 15 pixels. This view favored 4 for one of three copies of 3. The independent mesh checks confirmed the glyphs. A sharp mask alone does not guarantee a readable number.

The [Print batch](../../render-review/datasets/studio-train-print/index.html) adds ten font files distinct from all other recorded Studio groups. Each set shows all 60 outcomes. The resulting 1,880 crops include 200 d4s and 600 d20s. The first geometry check found that a fixed-length rounded underline was too short under the widest 6 and 9. A full-width underline corrected that before production. The final check matched 680 physical inscriptions and all 2,280 known-position RGB marks. The 60 camera probes sample one view per shape and style. The ability to identify these strokes using a known location and font is separate from recognition in an unknown photo.

Every surface in blind, clean and dozen independently covers all 60 die and value combinations. The blind group contains 20 rolls with an identical shape, value and style repeated in one frame. The clean group contains 12. The reserved groups were checked by automated geometry and artwork comparisons only in this generator audit.

Dozen is a separate stress set. At each of four fixed camera setups it pairs a single empty reference with 12 rolls containing one of each type and 12 more containing two of each type. Across all surfaces that is 864 dice, 144 of each shape. The 96 nonempty rolls include 32 coordinated single-finish rolls, 16 with two complete sets of different finishes and 48 rolls with mixed colors. The rendered images are 1440 × 960. The assigned bounding boxes have a minimum gap of 0.9% of the image width. Independent first-hit checks covered all 864 views of individual dice. The four font files and set recipes are distinct from the 14 other recorded Studio groups, including the demonstration artwork. All 108 scoring marks for standalone 6 and 9 have an orientation cue. The [split checker](../../dice-reader/learning/prepare_datasets.py) reported 100 source images with 60 distinct tray results using the command below.

~~~powershell
python dice-reader/learning/prepare_datasets.py audit dozen
~~~

The [nearby and obstructed rolls](../guides/render-training-data.md#nearby-touching-and-obstructed-dice) have three separate tasks. Both splits passed [independent geometric checks](../../blender-dice/validation/validate_close_dice.py) for the nearest pair, actual physical contact and the expected count including obstructed dice. The first-hit tests target the separated positive cases. The other two tasks use the renderer's obstruction checks in addition to the independent geometry review.

| Split | Tight rolls | Contact rolls | Obstructed rolls | Closest gap of 3–8 / 9–16 px | Tight first-hit views, worst IoU | Known-position tight / contact marks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Development | 36 | 12 | 24 | 18 / 18 | 144, 0.9886 | 176/176 and 28/28 |
| Reserved | 18 | 12 | 12 | 9 / 9 | 72, 0.9960 | 98/98 and 28/28 |

[Demo artwork](../guides/render-training-data.md#demo-artwork) includes four paired layouts with six dice each. The demo audit verified 272 of 272 physical inscriptions and 52 of 52 readable marks over 44 readable dice. Their worst paint-mask IoU was 0.9972. In the four diagnostic frames the paper discs blocked all 3,075 independently cast scoring rays to the d4s. The underlying geometry still exposes other corner digits. The convention requires a visible apex result.

The [local guide](../../render-review/studio-guide/index.html) passed offline headless Chrome checks at widths of 1,360, 390 and 320 pixels across all 20 examples. The cases include the seven photographed finishes, generated scoring conventions, gap and contact examples, and hidden results. The guide links camera originals locally without embedding them.

### Matched dice and non-dice

The [guard batches](../guides/render-training-data.md#matched-dice-and-non-dice) pair numbered dice with keycaps and other distractors on textured dark trays. The training sample has 12 sets and four backgrounds. The development sample uses four different finishes and font files, plus three new variants of the ground patterns. Compare the matching material and number on [the marble d6](../../render-review/datasets/studio-guard-train/trays/train_fibres_control_003.png) and [the keycap](../../render-review/datasets/studio-guard-train/trays/train_fibres_object_003.png).

| Split | True dice, including d6 | Non-dice, including keycaps | Empty references | Verified inscriptions | First-hit views, worst IoU | Known-position control marks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Training | 624, including 576 d6 | 624, including 364 keycaps | 4 | 232/232 | 24, 0.9974 | 624/624 |
| Development | 84, including 72 d6 | 84, including 49 keycaps | 3 | 72/72 | 84, 0.9983 | 84/84 |

The [guard checks](../../blender-dice/validation/validate_rejection_pairs.py) passed for all 708 pairs. They verified camera, exposure, lighting, font, yaw and ground position, projected boxes and matching positive records across both indexes. The training check used --rays 1 and development used --rays -1. Offline gallery checks in headless Chrome verified the paired background toggle, expected decision and keycap filter. These figures give the number of generated trials. Only a subset of distractors may lead to a detected box or an erroneous accepted read.

### Comparison with the available numbered d6 photos

The first training set had accurately sized d6 paint but brighter, smoother backgrounds and sharper marks than the available real photos. The second camera pilot used darker procedural grounds, greater lens defocus, less highlight compression and the original seven d6 color families. Median statistics over the known boxes are below. Run [validation/measure_photometry.py](../../blender-dice/validation/measure_photometry.py) on studio-train-a and studio-sensor-second with the 213 unclipped real development crops. Units and scaling are given in [the measurement instructions](../guides/render-training-data.md#validate-independently).

| Source | Numbered d6 views | Body fraction | Mark fraction | Vertical offset | Background median | Background detail | Relative edge | Score contrast |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Real development | 213 | 57.6% | 40.9% | −2.8% | 22.6 | 15.7 | 0.373 | 155.6 |
| Train A | 240 | 61.5% | 41.6% | −5.6% | 44.3 | 2.2 | 0.495 | 154.4 |
| Train B | 240 | 62.1% | 41.8% | −5.9% | 42.2 | 2.0 | 0.485 | 150.4 |
| Second camera pilot | 126 | 57.6% | 41.8% | −2.7% | 26.7 | 11.8 | 0.416 | 102.5 |
| Train C | 126 | 55.9% | 41.9% | −2.6% | 26.5 | 11.2 | 0.416 | 104.1 |

The second pilot brought framing, background detail and edge strength closer to the observed medians. Local score contrast was lower. Keep the simpler sets as well as the more camera-like variants. No equivalent real photographic comparison exists here for the other five shapes.

## Polyhedral capture

[renderer/render_polyhedra.py](../../blender-dice/renderer/render_polyhedra.py) uses a fresh [geometry specification](../../blender-dice/GEOMETRY.md). Open the [interactive solids and unfolded nets](../../blender-dice/renderer/geometry.html), inspect [the six finished meshes](../../render-review/poly-inspector/six-shapes.png), or follow the [independent audit](../guides/mesh-audit.md). These checks cover synthetic geometry and labels. Reader accuracy on real dice still requires labeled camera captures.

An initial attempt to subtract text using Blender's Exact Boolean operation left nonmanifold edges on four ivory solids and unreliable triangle normals on d10 and d20. The replacement triangulates every face around the glyph boundaries, joins the upper surface to the recessed paint with explicit walls, and validates the finished mesh before rendering.

The independent audit covered 48 baseline meshes, 480 placements and 544 inscriptions. Every inscription matched the intended font token. An upright proof covered all 60 results. Randomized lighting and orientation exposed two separate d4 failures.

* A camera ray could pass through both the opening and the projected floor while crossing a wall in between. Masking each projected wall raised the worst mask intersection over union against independent first-hit rays from 0.8305 to 0.9800 across the randomized pilot. The corrected sidecars preserve every original die and mark box in all 5,511 train frames and 1,155 development frames, including empty references.
* The original deep, dark recesses made the three steeply angled apex numbers difficult to read. All 15 missed RGB matches in the randomized pilot were on d4. In the diverse pilot, larger, shallower, paint-filled marks recovered all d4 matches. The audit matched 407/408 crop result marks and 48/48 tray result marks across all shapes. The remaining miss was a bright reflection on the orchid d20 showing 5. This check uses known positions, geometry and available fonts. The two pilots also differ in styles, backgrounds and poses, so the improvement cannot be attributed solely to the change in depth.

## Validation after reader evaluation

The [frozen-set audit](../guides/mesh-audit.md#frozen-synthetic-test-sets) rebuilt 120 mesh configurations, including reused styles, and checked 1,360 inscriptions and 4,212 projected dice. The paired numbering controls preserved the scoring masks exactly. The visible RGB check still struggled with individual apex repetitions. Correct projections do not guarantee legible paint. See the [mixed reader measurements](first-mixed-reader.md) for end-to-end results.

## Reproduction

Blender 5.0.0 on Windows, Cycles CUDA on an RTX 3080 Ti. Start with the PowerShell variables in [the capture instructions](../guides/baseline-renderer.md). Use fresh output paths. The first two commands specify the original development pilots. Current renders include corrected wall masks. The diverse run used the second capture example in the README, seed 81472, 360 crops, six mixed trays and one empty. A separate CPU check produced two six-die trays and two empty references using the final command.

```powershell
& $blender @capture --out render-review/new-proof --styles ivory --rigs mat --poses 1 --trays 6 --samples 12 --seed 789 --split dev --upright
& $blender @capture --out render-review/new-multi --styles citrus,pearl,orchid,lime,ruby,amber,ivory,ocean --rigs mat --poses 1 --trays 18 --samples 10 --seed 3117 --split dev
& $blender @capture --out render-review/new-train --styles citrus,pearl,orchid,ruby,amber,ivory --rigs mat,felt,hide --poses 5 --trays 36 --samples 18 --seed 17381 --split train
& $blender @capture --out render-review/new-dev --styles lime,ivory,pearl --rigs mat,hide,felt --poses 2 --trays 24 --samples 20 --seed 77417 --split dev
& $blender @capture --out render-review/new-cpu --styles ivory --rigs gray,slate --poses 0 --trays 1 --samples 2 --seed 81472 --split train --diverse --all-types --cpu
```

The training batch has 5,400 crops and 108 nonempty trays. The development batch has 1,080 crops and 72 nonempty trays. Development includes two familiar styles plus lime. It is a mixed development set. The all-style geometry pilot includes ocean and is excluded from reader training and threshold selection. Do not infer that the art itself has never been inspected. New runs resample any d4 tray placement where fewer than two apex marks retain at least four visible pixels. One original development placement on felt fell below that threshold after wall correction. This can change subsequent layouts for the same legacy seed.

## Calibrated development profiles

The [calibrated pilot](../../render-review/poly-pilot/calibrated/index.html) covers 42 meshes and 476 engraved glyphs. Independent FreeType comparisons matched all 476. The 840 crops and 12 six-die trays provided 912 projected dice for first-hit ray checks. The worst mask intersection over union was 0.9849. Known-position RGB comparisons matched 944/952 crop result marks and 96/96 tray result marks. Six crop misses involved d4, including thin dark ink over silver marbling. The [second surface pilot](../../render-review/poly-pilot/finish/index.html) also shows a nearly obscured result from glare on the black-background cranberry d6 showing 6. Keep ambiguous images available when testing abstention.

```powershell
& $blender @capture --out render-review/new-calibrated --calibrated --rigs carbon,woven --poses 1 --trays 6 --samples 12 --seed 53147 --split train --all-types
& $blender @capture --out render-review/new-surfaces --calibrated --sides 6 --rigs grain,black --poses 2 --trays 3 --samples 14 --seed 53147 --split train
python blender-dice/galleries/build_batch_gallery.py render-review/new-calibrated
```

The framing check compares d6 medians. The 213 real examples are the [manually reviewed boxes](../../dice-reader/checks/d6_boxes.csv) without a clipping flag. They informed the profile and are development data. The synthetic figures use all d6 crops of each indicated batch. Die size is the longest box side divided by the image's shorter dimension. Mark size divides the longest ink-box side by the longest die-box side. Vertical offset divides the difference in box center Y by die height. Negative values place the result higher in the image.

| Source | Dice | Die size | Mark size | Vertical offset |
| --- | ---: | ---: | ---: | ---: |
| Real development photos | 213 | 57.6% | 40.9% | −2.8% |
| Baseline train, seed 17381 | 540 | 66.4% | 45.5% | −4.4% |
| Calibrated pilot, seed 53147 | 84 | 57.0% | 41.9% | −3.1% |

Matching these three d6 measurements does not establish recognition accuracy, or a photographic match on the other five shapes.

With the local batches present, reproduce the medians using Python, NumPy and Pillow. The script prints the 10th, 50th and 90th percentiles for each group.

```powershell
python dice-reader/evaluation/validate_d6_boxes.py --batch render-review/datasets/poly-train --batch render-review/poly-pilot/calibrated
```

## Numbering, visibility and rejection checks

[validation/check_blender_labels.py](../../blender-dice/validation/check_blender_labels.py) passes four tests, including 60 scoring poses under each of three layouts. The [paired pilot commands](../guides/baseline-renderer.md#test-reliance-on-neighboring-faces) used CUDA for standard and reflected layouts and CPU for scrambled. All 192 projected scoring masks per alternative matched their standard counterparts exactly. Die and ink bounds differed by at most 0.001 pixels. On the scrambled sample, all 116 d8, d12 and d20 pairs showed a change to at least one projected side inscription. The other 76 dice retained their labels. The backend difference makes this a geometry check. Use one backend for reader comparisons.

[validation/validate_distractors.py](../../blender-dice/validation/validate_distractors.py) passed structural checks on 594 training negatives plus two references, 64 development trials plus two references and 32 reserved trials plus one reference. The [challenge commands](../guides/baseline-renderer.md#check-for-false-reads) use seed 209481 with CUDA for training and seed 85103 on CPU for development and reserve. All three partitions have disjoint roll IDs, rig sets and die styles. The [development gallery](../../render-review/poly-challenge/dev/index.html) contains the seven rejection categories and unobstructed controls. The fingers are simplified procedural geometry. Keycaps can resemble a numbered cube closely enough to be ambiguous in an overhead image. These sets test the reader's response to designed obstacles, without estimating the frequency of real mistakes.

The offline galleries were exercised in headless Chrome with networking disabled, including filters, mask and box overlays, reference toggling, next/previous navigation and narrow-screen layout. [The audit report](../guides/mesh-audit.md) records independent checks and limitations.

## Earlier numbered d6 workflow

[renderer/render_d6.py](../../blender-dice/renderer/render_d6.py) ran independently in Blender 5.0.0 with CUDA and produced a [validated numbered d6 batch](../guides/render-numbered-d6.md). A separate 14-frame preview passed validation with CPU rendering. Other GPU backends remain unverified.
