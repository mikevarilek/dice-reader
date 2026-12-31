# Render numbered d6 training images

Start with [a 12-crop CPU check](#try-a-small-cpu-batch) or [reproduce the full batch](#reproduce-from-the-workspace-root). For mixed dice, use [the Studio renderer](render-training-data.md).

[Browse the local batch](../../render-review/numbered-d6/index.html) · [All styles and values](../../render-review/numbered-d6-sheet.png) · [Six dice on leather](../../render-review/numbered-d6/trays/hide_tray_009.png) · [Generator](../../blender-dice/renderer/render_d6.py)

![A generated six-die scene under a single area light](../../render-review/numbered-d6/trays/hide_tray_009.png)

Open the generated index.html from disk. Switch between tray scenes, individual dice and empty trays. Filter by surface, die style and value. Use the arrow keys to step through frames and toggle bounds, top corners or the projected paint mask. Values shown here come from the generator. The viewer never runs a reader.

## What is usable

Use these images to supplement real numbered d6 crops, and to prototype numeral localization. Each style has physical cuts for the numerals, recessed paint and beveled edges. Styles vary in font, finish, color and marking of the six. Each appears on all four surfaces, with changes in position, rotation, focus and exposure. The generator places settled dice directly on the surface, so it can cover every value equally without simulating a throw.

The 2026-12-29 batch has 768 individual images (8 styles × 4 setups × 4 placements × 6 faces), 40 multi-die scenes with 2–6 dice and 4 empty views. The 928 dice passed the geometry checks. After mapping the top corners to a square, the lowest overlap between a projected numeral mask and its style/value majority mask was 0.731 (intersection over union). This checks label consistency. A shiny, blurry or low-contrast mark can still be unreadable.

## Try a small CPU batch

[renderer/render_d6.py](../../blender-dice/renderer/render_d6.py) builds its own scene and engraved dice in Blender's background mode. It uses the TrueType fonts listed in `SETS` from `C:/Windows/Fonts` and color and normal maps in [assets/surfaces](../../assets/surfaces/README.md). No add-on installation, existing scene, API or reader model is needed. Run from the workspace root with a fresh output path.

```powershell
& 'C:\Program Files\Blender Foundation\Blender 5.0\blender.exe' --background --factory-startup --python-exit-code 1 --python blender-dice/renderer/render_d6.py -- --out render-review/preview01 --cpu --rigs 1 --styles 2 --trays 1 --poses 1 --samples 3 --seed 1207
if ($LASTEXITCODE -or !(Test-Path 'render-review/preview01/settings.json')) { throw 'Inspect the Blender log before continuing.' }
python blender-dice/validation/validate_d6.py render-review/preview01
python blender-dice/galleries/build_d6_gallery.py render-review/preview01
```

This small CPU check makes 12 crops, one two-die scene and one empty scene. Open `render-review/preview01/index.html` and inspect the paint overlays. Use higher samples for training. Omit `--cpu` to allow GPU selection. Each pose covers all six values per style and rig. Positive `--trays` adds that many rolls and one empty frame per rig. Use `--trays 0` for crops only.

## Reproduce from the workspace root

Use a new output directory for each run. Tested with Blender 5.0.0 on Windows, CUDA on a GeForce RTX 3080 Ti. Use the same fonts and maps as in the small CPU batch. Validation and the classifier use Python with NumPy and Pillow. The viewer builder uses only the standard library.

```powershell
$dir = 'render-review/datasets/run02'
& 'C:\Program Files\Blender Foundation\Blender 5.0\blender.exe' --background --factory-startup --python-exit-code 1 --python blender-dice/renderer/render_d6.py -- --out $dir --poses 4 --trays 10 --samples 20 --seed 1207
if ($LASTEXITCODE -or !(Test-Path "$dir/settings.json")) { throw 'Inspect the Blender log before continuing.' }
python blender-dice/validation/validate_d6.py $dir
python blender-dice/galleries/build_d6_gallery.py $dir
$env:OPENBLAS_NUM_THREADS = '2'
python blender-dice/validation/measure_d6_transfer.py $dir --predictions "$dir/predictions.csv"
```

Open `render-review/datasets/run02/index.html` next to its image directories. To check the existing batch, run `python blender-dice/validation/validate_d6.py render-review/numbered-d6`. The gallery builder and transfer export overwrite their target files. Keep the original gallery and predictions for comparison. Use normal Python mode with assertions enabled for validation. The transfer probe also needs the existing 240 photos and [center annotations](../../dice-reader/d6_centers.csv). It constructs dense similarity matrices and is intended for small pilots.

## Data format

- [settings.json](../../render-review/numbered-d6/settings.json) records the finished batch configuration. [labels.jsonl](../../render-review/numbered-d6/labels.jsonl) contains one row per 320 × 320 single die. [scenes.jsonl](../../render-review/numbered-d6/scenes.jsonl) contains one row per 960 × 640 tray with a `dice` array, empty for negatives.
- Paths are relative to the batch. Image coordinates start at the upper left and increase right and down. `die_xywh` and `mark_xywh` give the projected left, top, width and height in pixels. `top_corners` describes the ideal square face in upright numeral order, starting at its top left and going clockwise.
- Each grayscale mask has zero background. Pixels equal to a die's `mask_id` belong to its top numeral, including any orientation mark. These are geometric projections before optical blur and glare. Recess walls can hide some projected paint. Side numbers are excluded.
- Keep these files separate from real captures. All rows are synthetic training examples. Prefix roll IDs with the run name when combining runs. Names repeat across seeds.

## Does it help on real photos?

[Four photo and render pairs](../../render-review/numbered-d6/real-vs-synthetic.png) · [All 27 corrections and 9 new errors](../../render-review/numbered-d6/changed.png) · [Predictions for all 240 real photos](../../render-review/numbered-d6/predictions.csv)

The example renders were selected by style and value for comparison. Both predictions are for the same real image. The optional CSV export records automatic reads in `real_only` and `mixed`, and hand-centered reads in the two `guided_` columns. The two example sheets illustrate this run and are separate from the CSV export.

**Historical split.** The [reviewed photo inventory](../reports/reviewed-d6-boxes.md) found that 223 of 240 test photos shared their revised appearance with at least one training photo in their original fold. Use `reviewed_appearance` for new comparisons. The command above repeats the historical grouping.

The CPU experiment ran on a Ryzen 7 5800. It trains the same small rotation-tolerant classifier twice per fold, first with real images and then with the same real images plus the 768 synthetic crops. It uses ridge regression on similarities between color patches at different rotations. Each of seven visually estimated real appearance groups was tested once, with that group excluded from the real training data. All 240 queries are already cropped to one die of known type. Tray scenes were excluded.

| How the numeral was located | Real training only | Real plus synthetic | Change |
|---|---:|---:|---:|
| Automatic on all crops | 135/240 (56.3%) | 153/240 (63.8%) | +7.5 points |
| Hand-marked real centers, projected synthetic centers | 173/240 (72.1%) | 194/240 (80.8%) | +8.8 points |

Changes use unrounded counts. Automatic localization gained 27 correct reads and lost 9. The pink group fell from 25 to 24 correct out of 57, and from 33 to 30 with location supplied. The yellow group accounted for 10 of the 18 net additional automatic reads. Training on projected synthetic crops alone gave 112/240 with automatic real centers and 176/240 with hand centers.

A separate nearest-template test scored 160/240 with all 768 automatic synthetic references. With only 24 balanced references it averaged 102/240 across 1,000 draws. More reference images matter. This test cannot isolate the benefit of more realistic lighting alone.

**Limits.** The photos informed the design and have no reliable session IDs. These development scores do not measure generalization to new rolls or full-frame detection. The generator currently avoids touching dice, repeated styles in one tray, severe occlusion and clipped objects. Camera angle and lighting are tied to each surface. It has no pips or other die types. Next, measure numeral localization on unseen real sessions and add close clusters, repeated styles, camera noise and genuinely unreadable examples before scaling up.
