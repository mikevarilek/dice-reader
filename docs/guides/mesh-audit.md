# Check the shape and printed marks

Run [the geometry and mesh commands](#reproduce-the-generator-audit) to check all 60 results. For a new [photo match](../../skills/match-dice/SKILL.md#make-and-check-a-proof), pass the batch to the mesh audit and enable camera rays in the pixel audit. Use `--wall` only with batches that have the separate wall-corrected labels.

A correct face normal can still leave an unreadable mark. Inspect the RGB image and overlay after the mesh test. Check the d4 apex from oblique angles and look for glare on the print.

## When to repeat a check

The [batch checks](../../blender-dice/validation/batch_receipt.py) track the renderer and the local Python files it imports. Changing line endings or editing an unrelated viewer leaves a check valid. Images, masks, settings and labels must match byte for byte.

Older checks covered the entire renderer folder. Before reusing one of those batches, repeat the mesh and pixel audits on a fresh copy of the batch. For a matched background, regenerate the preview and review it again. Keep the original evidence with the old batch.

## Reading conventions

A d4 result is the number repeated around the upward vertex. Edge-reading tetrahedra need a different parser. The numbered d6 uses the 1/2/3 corner at +Z, −Y, +X. The d10 prints 0 for a result of 10, with opposing printed digits summing to 9. Percentile d10s and pip dice are outside this check. Opposite values on d6, d8, d12 and d20 sum to the side count plus one. Standalone 6 and 9 on d10, d12 and d20 use an underline or dot.

The reference orders are collector entries d8_2, d10_1, d12_3 and d20_4 in [Alea Kybos](https://www.aleakybos.ch/Configurations.htm). We chose one layout per type. Different sets can differ even when they obey the same opposite rule. Compare the [WinGo flat nets, page 6](https://wingogames.com/wp-content/uploads/2024/06/Dice-Template-D4D6D8D10D12D20.pdf#page=6) and the [Dice Lab discussion of number placement](https://www.mathartfun.com/thedicelab.com/BalancedStdPoly.html). In this generator the 2, 8 and 14 around 20 point away from the cap. The d8 and d10 point toward their poles. Text orientation is a style choice.

## Reproduce the generator audit

Run from the workspace root. Choose a new report folder for `$check`. Use Python with NumPy and Pillow, Blender and the Windows fonts required by the renderer. The Blender audit refuses a loaded project. Use only a new background process. The CLI writes local JSON and compressed NumPy sidecars. The optional ray pass scales with projected die area and is intended for small pilots.

```powershell
$blender = "C:\Program Files\Blender Foundation\Blender 5.0\blender.exe"
$check = "render-review/poly-checks"
New-Item -ItemType Directory -Path $check -ErrorAction Stop | Out-Null
python blender-dice/validation/audit_geometry.py --self-test --output "$check/geometry.json"
& $blender --background --factory-startup --python-exit-code 1 --python blender-dice/validation/audit_meshes.py -- --output "$check/mesh"
python blender-dice/validation/audit_fonts.py "$check/mesh" --output "$check/fonts.json"
```

For a fresh pilot, choose a new output path. Use the same geometry and font versions to render and audit.

```powershell
$batch = "render-review/poly-pilot/new-proof"
& $blender --background --factory-startup --python-exit-code 1 --python blender-dice/renderer/render_polyhedra.py -- --out $batch --styles ivory --rigs mat --poses 1 --trays 6 --samples 12 --seed 789 --split dev --upright
& $blender --background --factory-startup --python-exit-code 1 --python blender-dice/validation/audit_meshes.py -- --styles ivory --batch $batch --output "$check/new-proof"
python blender-dice/validation/audit_pixels.py $batch "$check/new-proof" --rays --proof --output "$check/new-proof-rgb.json"
```

For the random pilot replace renderer arguments after `--out $batch` with `--styles citrus,pearl,orchid,lime,ruby,amber,ivory,ocean --rigs mat --poses 1 --trays 18 --samples 10 --seed 3117 --split dev`. Omit `--styles ivory` from the mesh audit and `--proof` from the image audit.

For the revised engraving pilot, use another fresh output directory.

```powershell
$batch = "render-review/datasets/new-diverse"
& $blender --background --factory-startup --python-exit-code 1 --python blender-dice/renderer/render_polyhedra.py -- --out $batch --styles citrus,pearl,orchid,ruby,ivory,amber --rigs gray --poses 1 --trays 6 --samples 12 --seed 81472 --split train --diverse --all-types
& $blender --background --factory-startup --python-exit-code 1 --python blender-dice/validation/audit_meshes.py -- --styles citrus pearl orchid ruby ivory amber --variant 81472 --batch $batch --output "$check/new-diverse"
python blender-dice/validation/audit_fonts.py "$check/new-diverse"
python blender-dice/validation/audit_pixels.py $batch "$check/new-diverse" --rays
```

For the calibrated pilot, run the following with another fresh output directory.

```powershell
$batch = "render-review/datasets/new-calibrated"
& $blender --background --factory-startup --python-exit-code 1 --python blender-dice/renderer/render_polyhedra.py -- --out $batch --calibrated --rigs carbon,woven --poses 1 --trays 6 --samples 12 --seed 53147 --split train --all-types
& $blender --background --factory-startup --python-exit-code 1 --python blender-dice/validation/audit_meshes.py -- --calibrated --variant 53147 --batch $batch --output "$check/new-calibrated"
python blender-dice/validation/audit_fonts.py "$check/new-calibrated"
python blender-dice/validation/audit_pixels.py $batch "$check/new-calibrated" --rays
```

For historical pilots, point `$check` at the matching cached mesh files under `render-review/poly-checks`. Use fresh destinations for any new audits. Add `--wall` to read the corrected labels. To inspect failures in the original masks omit `--wall` and pass `--min-iou 0`.

```powershell
python blender-dice/validation/audit_pixels.py render-review/poly-pilot/proof "$check/ivory" --rays --wall --proof
python blender-dice/validation/audit_pixels.py render-review/poly-pilot/multi "$check/multi" --rays --wall
python blender-dice/validation/audit_pixels.py render-review/poly-dev "$check/multi" --wall
python blender-dice/validation/audit_pixels.py render-review/datasets/poly-variants "$check/diverse"
& $blender --background --factory-startup --python-exit-code 1 --python blender-dice/validation/audit_meshes.py -- --variant 42013 --output "$check/div42013"
python blender-dice/validation/audit_pixels.py render-review/datasets/poly-variants2 "$check/div42013"
python blender-dice/validation/audit_pixels.py render-review/datasets/poly-cal "$check/cal53147"
& $blender --background --factory-startup --python-exit-code 1 --python blender-dice/validation/audit_meshes.py -- --calibrated --variant 7804 --batch render-review/poly-cal-dev --output "$check/cal7804"
python blender-dice/validation/audit_fonts.py "$check/cal7804"
python blender-dice/validation/audit_pixels.py render-review/poly-cal-dev "$check/cal7804" --rays
```

### Reproduce the frozen-set audit

Run from the workspace root with the `$check` directory, Python environment and `$blender` path above. The commands read the original five batches, write sidecars only in `poly-checks` and use CPU mesh queries. No camera rays or new training renders are required here.

```powershell
$env:OPENBLAS_NUM_THREADS = "1"
& $blender --background --factory-startup --python-exit-code 1 --python blender-dice/validation/audit_meshes.py -- --styles ocean ivory ruby citrus --output "$check/test"
& $blender --background --factory-startup --python-exit-code 1 --python blender-dice/validation/audit_meshes.py -- --calibrated --variant 63857 --output "$check/analogue"
foreach ($layout in "standard","reflected","scrambled") {
    python -s -B blender-dice/validation/audit_geometry.py --layout $layout --self-test --output "$check/geometry-$layout.json"
    & $blender --background --factory-startup --python-exit-code 1 --python blender-dice/validation/audit_meshes.py -- --styles ocean ruby pearl --layout $layout --output "$check/neighbors-$layout"
}
foreach ($id in "test","analogue","neighbors-standard","neighbors-reflected","neighbors-scrambled") {
    python -s -B blender-dice/validation/audit_fonts.py "$check/$id" --output "$check/$id-glyphs.json"
    python -s -B blender-dice/validation/audit_pixels.py "render-review/poly-$id" "$check/$id" --side-marks --output "$check/$id-all.json"
}
python -s -B blender-dice/validation/audit_paired_layouts.py --cache $check --output "$check/neighbor-pairs.json"
```

## Recorded findings

The baseline generator passed the independent solid, mesh and lettering checks below. Two separate d4 problems surfaced. Oblique engraving walls hid some annotated ink, and some light-on-dark inscriptions were nearly illegible in RGB. Corrected mask sidecars fix the first issue. The original RGB and its measurements remain recorded here.

Across the original profiles, two diverse seeds and two calibrated seeds, the checks covered 204 shape/style/seed combinations, 1,559,604 final triangles and 2,040 resting placements. All 2,312 orthogonal ray probes of individual inscriptions matched their independently rasterized font templates. These checks concern synthetic geometry and labeling. They say nothing about the accuracy of a webcam read.

[Full 60-result grid](../../render-review/poly-checks/proof-sheet.png) · [Original and revised d4 crops](../../render-review/poly-checks/d4-comparison.png)

The later [frozen synthetic test audit](#frozen-synthetic-test-sets) checked 4,212 annotated dice across five batches. The main remaining risks were illegible ink on steep d4 faces, glare and blur. The 120 mesh builds in that pass include repeated profiles.

## Independent checks

1. [The geometry audit](../../blender-dice/validation/audit_geometry.py) reconstructs a convex hull from all supporting triples. It checks all faces, edge incidence, vertex valences, winding, outward normals, planarity, dimensions, adjacent-face angles for the [five regular solids](https://mathworld.wolfram.com/PlatonicSolid.html), numbering rings, opposites, mark handedness and containment, and all 60 resting orientations. The d10 is a [pentagonal trapezohedron](https://en.wikipedia.org/wiki/Pentagonal_trapezohedron) with ten congruent planar kites. Pole radius is 1 and belt radius is 10/11. Alternating belt heights have magnitude (1 − cos 36°)/(1 + cos 36°), imposed by coplanarity. The audit rejected 65 deliberate defects, including swapped opposing pairs and reversed text.
2. [The mesh audit](../../blender-dice/validation/audit_meshes.py) inspects Blender's final triangles. It pairs directed edges, visits connected triangles, checks Euler characteristic, signed volume, body and paint winding, paint containment, wall separation, non-neighbor BVH intersections and actual ground contact. All 48 style/shape combinations passed, totaling 362,188 triangles and 480 placements. This checks settled geometry only. It does not establish physical roll fairness.
3. [The glyph audit](../../blender-dice/validation/audit_fonts.py) compares 96×96 orthogonal ray probes of each engraved mark to 21 independent FreeType rasters using the same original font file. After checking and separating cues, 544/544 matched the intended token with minimum/median intersection over union (IoU) of 0.905/0.974. All 521 visibly horizontally asymmetric references favored normal over mirrored text. Near-symmetric glyphs alone cannot determine mirror orientation.
4. [The pixel audit](../../blender-dice/validation/audit_pixels.py) projects the measured mesh back into the camera, checks the die and mark boxes, face polygons, oriented quads, cues and scoring convention, and inspects the actual RGB through the recess opening. With `--rays` it checks the scoring mask against first-hit rays from each actual camera. The ray probe includes wall occlusion. The 0.97 default minimum IoU is a development gate for these sizes. Very small score masks can lose several percent to one edge pixel.

## Original development pilots

Blender 5.0.0, Cycles CUDA on RTX 3080 Ti, Windows, Ryzen 7 5800. The checks used CPU, NumPy 2.3.5 and Pillow. Both pilots use the mat rig and split `dev`. The [60-result proof sheet](../../render-review/poly-checks/proof-sheet.png) is a local artifact. It was inspected alongside the full 320 px crops, including d4 apex repetitions, d10 zero and the d20 neighbors around 20.

| Batch | Crop marks matched in RGB | Tray marks matched in RGB | Worst original mask IoU | Worst corrected mask IoU |
|---|---:|---:|---:|---:|
| proof, seed 789, ivory upright, 12 samples, 60 crops + 6 nonempty trays | 68/68 | 29/29 | 0.8786 | 0.9919 |
| multi, seed 3117, 8 styles random yaw, 10 samples, 480 crops + 18 nonempty trays | 533/544 | 91/95 | 0.8305 | 0.9800 |

These are generator diagnostics. They use known die type, style, calibrated pose and exact text regions. They do not measure reader or webcam accuracy. Each d4 contributes three result marks. Each other die contributes one. The crop proof only matched 66/68 when sampling at the paint floor. Moving the RGB patch to the physical opening fixed that mismatch. All 15 remaining multi mismatches were on d4 in pearl, orchid and lime. See [the original pearl 3](../../render-review/poly-pilot/multi/crops/mat_pearl_d4_000_03.png). A correct label does not guarantee a legible photograph.

The old floor-and-aperture test could see two points inside a digit while crossing a wall between them. It overcounted 26 pixels out of 269 on the original upright d4 showing 2. The renderer's correction subtracts projected walls. With corrected sidecars the 81 proof dice differed from independent rays by 4 extra and 9 missing pixels in total. For the 543 multi dice there were 77 extra and 92 missing. Small disagreements near boundaries are retained in the report.

### Revised engraving pilot

The opt-in diverse renderer enlarged and filled the d4 markings. On the gray rig, training split, seed 81472, 6 styles and 12 samples, the independent tests passed on 36 meshes and 360 placements. FreeType matched 408/408 glyphs with minimum IoU 0.920. Of 360 RGB crops and 6 nonempty mixed trays, the aperture test matched 407/408 crop marks and 48/48 tray marks. All d4 marks matched. A bright reflection on [the orchid d20 showing 5](../../render-review/poly-pilot/diverse/crops/gray_orchid_d20_000_05.png) caused a template guess of 3. Minimum camera-mask IoU was 0.9939 across 396 dice. [The new pearl 3](../../render-review/poly-pilot/diverse/crops/gray_pearl_d4_000_03.png) shows the change in legibility. Font, material, lighting and background also changed between pilots, so the effect of shallower engraving alone remains unknown.

### Larger batches

All mesh projections passed in these three batches. This pass checked the photographed mark regions and labels. It did not repeat the expensive per-pixel ray mask pass outside the pilots.

| Local batch | Split and seed | Crops + tray dice | RGB marks in crops | RGB marks in trays | d4 marks across both |
|---|---|---:|---:|---:|---:|
| poly-dev, original geometry | dev 77417 | 1,080 + 252 | 1,187/1,224 | 298/332 | 270/336 |
| poly-variants, revised | train 81472 | 4,320 + 168 | 4,891/4,896 | 206/206 | 921/921 |
| poly-variants2, revised | train 42013 | 3,240 + 126 | 3,662/3,672 | 178/178 | 725/726 |

The original and revised sets differ in more than engraving depth. The revised pilot and the first revised training batch reuse a seed and some poses. Do not pool them as independent evidence. Most disagreements in the revised batches were near specular reflections or very soft focus. See the [saturated ruby d20](../../render-review/datasets/poly-variants/crops/slate_ruby_d20_002_02.png) and [blurred ivory d4](../../render-review/datasets/poly-variants2/crops/slate_ivory_d4_001_03.png). An annotation can be physically accurate while the observed value is unreadable. Only an actual camera evaluation can measure the reader's risk in these cases.

### Calibrated styles

The calibrated training pilot uses approximate d6 appearance cues on seven new styles, including rounded underlines. The other solids have no physical measurements in the dataset. At seed 53147, carbon and woven rigs, 12 samples, 42 meshes and 420 placements passed. All 476 glyphs matched FreeType with minimum/median IoU 0.916/0.978. Gill Sans draws a plain rectangular 1. The aperture check samples a small border around every token in that font to retain contrast. Across 840 crops and 12 mixed trays, the camera ray audit covered 912 dice, minimum mask IoU 0.9849. RGB matching was 944/952 crop marks and 96/96 tray marks. Six mismatches involved d4s.

The larger calibrated batches also passed projected label checks. The training batch `poly-cal` at seed 53147 used black, grain and mat. The development batch `poly-cal-dev` at seed 7804 used black and woven. All 966 development views were independently ray-tested with minimum mask IoU 0.9939.

| Local batch | Crops + tray dice | RGB marks in crops | RGB marks in trays | d4 marks across both |
|---|---:|---:|---:|---:|
| poly-cal | 3,780 + 324 | 4,275/4,284 | 420/420 | 896/900 |
| poly-cal-dev | 840 + 126 | 949/952 | 166/166 | 226/228 |

## Frozen synthetic test sets

After reader evaluation, the same CPU audit checked `poly-test`, `poly-analogue` and the three `poly-neighbors-*` controls. It rebuilt 120 meshes from the recorded settings in Blender 5.0.0, including repeated assets, without rendering new data. These builds passed on 762,296 final triangles and 1,200 resting placements. All 1,360 orthographic glyphs matched FreeType. Minimum overlap was 0.905 on the original profiles, 0.916 on the calibrated profiles and 0.948 on each neighbor layout.

All 4,212 annotated dice passed projection checks. These checks include the camera center, yaw, identity and pose of the scoring face or repeated d4 vertex, visible face polygons, numeral and cue bounds, text orientation, incidence angle, mask area and containment of the mask within projected scoring bounds. Every silhouette corner matched a projected mesh vertex within 0.003 pixel. The entire projected mesh also stayed inside the silhouette to that tolerance. This pass did not repeat the camera-ray comparison of each individual mask pixel. The original proof still passed its ray, text and mask checks after the extensions.

The RGB pass compares image patches with engraved glyphs at the known aperture, font, orientation and die type. The optional `--side-marks` pass also reads every front-facing non-scoring inscription, including steep views into deep recesses. The last column selects only such inscriptions with incidence cosine ≥ 0.50 and a projected short dimension ≥ 12 pixels. That dimension is the smaller singular value of the two average projected aperture edge vectors. The gates use geometry only. These results measure whether the synthesized labels are visible to this template test. They cannot measure automatic reader performance.

| Batch, seed and samples | Crops + tray dice | Matched scoring marks in crops | Matched scoring marks in trays | Other marks matched | Larger, less oblique subset |
|---|---:|---:|---:|---:|---:|
| [Test](../../render-review/poly-checks/test-all.json) 92851, 24 | 1,920 + 420 | 2,173/2,176 | 556/558 | 12,189/12,635 | 3,272/3,272 |
| [Analogue](../../render-review/poly-checks/analogue-all.json) 63857, 22 | 840 + 168 | 949/952 | 236/236 | 5,115/5,439 | 1,363/1,371 |
| [Neighbors standard](../../render-review/poly-checks/neighbors-standard-all.json) 82157, 24 | 180 + 108 | 197/204 | 135/144 | 1,276/1,504 | 365/369 |
| [Neighbors reflected](../../render-review/poly-checks/neighbors-reflected-all.json) 82157, 24 | 180 + 108 | 198/204 | 136/144 | 1,299/1,504 | 369/369 |
| [Neighbors scrambled](../../render-review/poly-checks/neighbors-scrambled-all.json) 82157, 24 | 180 + 108 | 197/204 | 135/144 | 1,313/1,504 | 370/370 |

All five scoring disagreements in `poly-test` were single d4 repetitions with 11–29 visible paint pixels. Each retained two matching repetitions. The [dark blue 3](../../render-review/poly-test/crops/felt_ocean_d4_001_03.png) illustrates low side contrast. In `poly-analogue`, one [moss d4](../../render-review/poly-analogue/crops/grain_moss_d4_000_03.png) repetition blurred. A highlight almost erased the [rose d12 showing 9](../../render-review/poly-analogue/crops/black_rose_d12_000_09.png), while glare and blur obscured the [silver d20 showing 9](../../render-review/poly-analogue/crops/grain_silver_d20_000_09.png). All eight larger non-scoring disagreements in that batch involved silver d20s. Those images warrant an unreadable option even though their geometry is correct.

Each neighbor set has 30 d4s, hence 90 apex repetitions. They accounted for every scoring disagreement there. Standard and scrambled each matched 74/90 repetitions, reflected 76/90. Five, five and three dice respectively had fewer than two matching repetitions. The [pearl d4 showing 3](../../render-review/poly-neighbors-standard/crops/wood_pearl_d4_000_03.png) has almost invisible apex ink. These controls deliberately reuse the older profiles and the same scene seeds. Treat them as paired observations.

### What the layout controls changed

The geometry audit checks opposite sums, text handedness and exact ring orders separately for each layout. In the reflected variant, the number order reverses and glyphs remain right-handed. The scrambled control keeps d4, d6 and d10 unchanged. Its d8 upper ring is 8, 4, 2, 6. Around 12 the order is 10, 4, 5, 2, 6. Around 20 the inner ring is 18, 12, 10 and the next ring is 8, 14, 16, 6, 4, 2. Each layout rejected 65 deliberately damaged specimens.

[Standard d20](../../render-review/poly-neighbors-standard/crops/wood_ocean_d20_000_20.png) · [Reflected d20](../../render-review/poly-neighbors-reflected/crops/wood_ocean_d20_000_20.png) · [Scrambled d20](../../render-review/poly-neighbors-scrambled/crops/wood_ocean_d20_000_20.png)

[The paired layout audit](../../blender-dice/validation/audit_paired_layouts.py) pairs the same 180 crops, 18 nonempty rolls and one empty control by `pair_id`. It compares the projected face boundaries before reading their labels. Position resolves multiple inscriptions on a d4 face. For both alternatives, scoring masks match the standard layout pixel for pixel. Recorded scoring quads differ by at most 0.0001 pixel, allowing for rounding. See the [paired measurements](../../render-review/poly-checks/neighbor-pairs.json).

| Comparison with standard | Changed numbers at 1,504 other mark positions | Larger changed positions decoded correctly in both views | Side text rotations over 3° | Largest projected side center displacement |
|---|---:|---:|---:|---:|
| Reflected | 1,245 | 273/277 | 456 | 12.86 px |
| Scrambled | 1,025 | 294/298 | 479 | 13.12 px |

Changes in the scrambled set occurred only on d8, d12 and d20, at 107, 270 and 648 positions respectively. The layout comparisons also include changes in side text orientation, placement and surface appearance. Averaging absolute RGB differences within the scoring mask for each die, then across all 288 dice, gave 0.36 channel levels for reflection and 0.29 for scrambling on a 0–255 scale. Even the scoring pixels can vary slightly when the object is reoriented. The controls measure sensitivity to the combined layout changes.

## Tray detection on the same workstation

This historical test measures the original Studio foreground algorithm. For automatic Capture measurements, [test the ML detector](train-reader.md#check-the-detector).

[Detection.cs](../../dice-reader/desktop/Detection.cs) compares each frame with the supplied empty tray at a preview width up to 560 px. It compensates for exposure, channel shifts and noise, uses a tighter color threshold on dark neutral backgrounds, and tolerates stronger shadows on bright backgrounds. A comparison of local texture changes along two axes helps locate dark, mottled surfaces. Where the background gives an unambiguous match, it moves the reference by up to six preview pixels. Camera rotations and large changes still require a new reference. Overlapping fragments can join into a single box. For an elongated component with two dense ends and a narrow bridge, the pixel distribution along its longest axis can support two boxes. Ambiguous wide obstructions still require repositioning.

[DetectionTests.cs](../../dice-reader/checks/DetectionTests.cs) matches predicted boxes to truth once each at IoU ≥ 0.5. A complete roll has all boxes matched, no extras and no detector warning. This test supplies an empty reference and uses no expected count or classifier. The columns compare the previous detector and the revised one. All rows were available during development. No row estimates independent reader accuracy.

| Synthetic batch and seed | Matched dice, old → new | Extra boxes, old → new | Complete nonempty rolls, old → new | Revised mean IoU | Revised detect p50 / p95 ms |
|---|---:|---:|---:|---:|---:|
| poly-dev 77417, dev | 243 → 252 / 252 | 35 → 0 | 55 → 72 / 72 | .973 | 13.4 / 15.8 |
| poly-variants 81472, train | 166 → 168 / 168 | 23 → 0 | 34 → 48 / 48 | .967 | 14.0 / 18.4 |
| poly-variants2 42013, train | 125 → 126 / 126 | 14 → 0 | 28 → 36 / 36 | .974 | 14.0 / 16.8 |
| poly-pilot/calibrated 53147, train | 62 → 72 / 72 | 35 → 1 | 1 → 11 / 12 | .959 | 16.2 / 36.1 |
| poly-cal 53147, train | 282 → 324 / 324 | 243 → 0 | 47 → 96 / 96 | .964 | 15.4 / 19.2 |
| poly-cal-dev 7804, dev | 106 → 126 / 126 | 102 → 0 | 15 → 36 / 36 | .964 | 14.2 / 25.8 |
| numbered-d6 1207, original | 158 → 160 / 160 | 5 → 0 | 35 → 40 / 40 | .958 | 13.6 / 18.4 |
| out/replay 8103, second d6 batch | 318 → 320 / 320 | 12 → 2 | 70 → 78 / 80 | .961 | 15.2 / 29.6 |

The first seven rows include 21 empty references compared with themselves. The last row uses four additional empty frames compared to the original d6 backgrounds. Neither detector returned any extra box on these 25 controls. The calibrated pilot and two d6 replay frames still had a second fragment with too little overlap to join confidently. In the live stability replay the previous three boxes around the red close crop became one, but the original d6 classifier still withheld its value. With the revised detector the five-die replay held 19 after three analyses. Preview creation, desktop, camera and recognition costs are excluded from the detector timings. These CPU measurements were made during other development activity and can vary with load.

Run the detection test from `dice-reader` after the normal check build. A separate check executable was used locally to avoid concurrent writes to the user package. The [previous detection method](../../dice-reader/out/evaluations/desktop/audit/previous-detection.cs.txt) and per-frame baseline CSVs remain in the local audit output directory.

```powershell
$folders = "poly-dev","datasets/poly-variants","datasets/poly-variants2","poly-pilot/calibrated","datasets/poly-cal","poly-cal-dev","numbered-d6"
$batches = @($folders | ForEach-Object { "../render-review/$_" }) + "out/replay"
foreach ($data in $batches) {
    .\out\Check.exe detect $data
}
```
