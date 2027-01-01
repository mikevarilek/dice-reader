---
name: match-dice
description: Approximate real numbered dice from photos or Dice Reader snapshots as editable Blender dice and labeled synthetic renders in this repository. Use for matching fonts, engravings, bevels, resin colors and patterns.
---

Work from the repository root. Follow the [development setup](../../DEVELOPMENT.md) for Python, NumPy and Pillow. Use [Blender 5.0](../../blender-dice/README.md). Use the existing renderer and its face numbering. Keep photos and profiles local. Use a fresh name for every output.

## Select the references

Refresh the camera library with `python dice-reader/learning/capture_loop.py`. The [process-captures skill](../process-captures/SKILL.md) ranks candidate views in `local-data/review/intake.json`. Start from `local-data/dice/index.json` or the [review guide](../../docs/guides/review-loop.md). Use only current `approved/<set>/<type>/<die_id>` entries. Old folders can contain superseded or newly reserved references. Pending matches are provisional. Never infer a physical identity from position, shared color or an agent's suggested ID.

Inspect the cropped images and corresponding originals. Each `fit_args` array supplies one complete `--photo` argument using crop coordinates. Pass it as individual arguments from the repository root. Combine distinct clear prints of the same verified die. For a d4, measure one apex numeral manually in the crop. The training box contains the full apex group and cannot serve as the font box. Preserve the source job IDs with the profile so its synthetic derivatives stay in the same split.

Use two or three clear, distinct numerals from the same finish when possible. Include a 6 or 9 to identify the orientation cue. Avoid reflections and clipped whites when sampling. Use only development photos for a training style. Never fit a reserved set or session.

Choose either source for `blender-dice/renderer/fit_photo.py`. Repeat the argument for multiple views of one finish.

* `--capture FRAME_DIR 1` reads the first die in the current approved development review with a body and scoring box. The number is one-based in entry order. Check the image and actual label. Ignore predictions.
* `--photo IMAGE TEXT X Y W H MX MY MW MH` takes the literal printed digits and two boxes in original pixels from top left. Box the body without shadow, then one printed numeral inside it. For a d4 select one apex inscription for font matching. Use a separate full apex group for training labels.

## Match the artwork

Before rendering, list what is visible on each face. Check for a second ink color around the numeral, broken borders, corner symbols, color gradients, veins and wear. Compare another view of the same face to distinguish printed detail from glare. Inspect other values too. A shared border can miss value-specific details.

* Use `--outline .09` for a dark stroke around the engraved number, in fractions of printed height. A dark recess wall alone disappears when viewed from above. The stroke follows the mesh outline. It stays outside the scoring mask.
* For a multicolor d6, make a guide like [amber.json](examples/amber.json). Give each observed value its own photo filename and four face corners in original pixels. Start at the top left **with the number upright**, then go clockwise. Use only visible faces. Other faces keep the procedural resin.
* Trace the decoration as lines of alternating x and y coordinates on the upright face, 0 to 100 from top left. Each line is a separate stroke. The trim color is `trim`, the width is a fraction of face width, and `wear` ranges from 0 to 1. Do not trace the numeral.
* Choose two body colors spanning the actual resin, then supply `--face-guide` and `--photo-root` together. The fitter samples an 11 by 11 color grid per face, filters colors outside the supplied palette and interpolates gaps. Inspect the result for leftover shadows or print. Adjust `gain` for exposure. These colors include some uncertainty from the lighting.

The example uses one reference for the font and six local development photos for the face finishes. Use fresh output names.

~~~powershell
python blender-dice/renderer/fit_photo.py --photo dice-image-set/real-images/d6/36e4bdeddcfb4b_d6_5.png 5 318 267 390 385 449 348 146 197 --pattern swirl --font ARLRDBD.TTF --pigment 359ffa --wall 141923 --primary e7c338 --secondary b42e21 --rounding .19 --depth .045 --scale .90 --outline .090 --cue line --face-guide skills/match-dice/examples/amber.json --photo-root dice-image-set/real-images/d6 --out .local/amber-face.json
~~~

## Refine the finish

The fitter compares rotated ink silhouettes with installed fonts and estimates color and print size. Inspect the top candidates. Compare the foot of 1, open or closed 4, curvature, serif and stroke weight. Override `--font` with a Windows font filename if the first choice looks wrong. Verify ink separation on a second value where possible.

* Choose `--pattern solid`, `swirl`, `marble`, `flecks`, `border` (cube only) or `transparent`. Use six hex digits for `--primary`, `--secondary`, `--pigment` and `--wall`. If glare changes the apparent ink, use `--ink-sample` for its photographed color and `--pigment` for the color to render. For flecks specify the accent as secondary. For a uniform resin use solid without a face guide. The measured colors replace the procedural pattern on the specified cube faces.
* Compare silhouette corners with the render. Start at `--rounding .17` and try .10 for crisp edges or .24 for rounded ones. Check an oblique numeral for a dark inset wall. Start at `--depth .029` and try .012 for shallow or .045 for deep. These are relative model parameters. The mesh builder limits the bevel and keeps d4 cuts shallow.
* Adjust `--scale` for numeral size, `--roughness` for highlight width and `--texture-scale` for vein frequency. Use `--cue dot`, `line` or `none`. Large dice keep a 6/9 cue for disambiguation. Check ranges in `blender-dice/renderer/photo_style.py`.

## Make and check a proof

Choose the die type with `--sides`. For a fixed-angle proof, set `--proof-angle` in the renderer and pass `--proof` to the pixel audit. For randomized trays, omit `--proof-angle` and `--proof`, request at least one tray and inspect the flagged print failures. For a full set omit `--sides 6 --proof-angle 9` and use `--all-types --trays 1`. The example uses CPU rendering and a procedural tray. Check each exit code and stop on errors. Wait for `settings.json` before reading the batch.

~~~powershell
$blender = 'C:/Program Files/Blender Foundation/Blender 5.0/blender.exe'
$batch = 'render-review/amber-face-proof'
$base = '--background','--factory-startup','--python-exit-code','1','--python'
& $blender @base blender-dice/renderer/render_polyhedra.py -- --photo-style .local/amber-face.json --sides 6 --proof-angle 9 --out $batch --rigs black --poses 1 --trays 0 --samples 36 --split dev --seed 7907 --cpu
python blender-dice/galleries/build_batch_gallery.py $batch
python blender-dice/galleries/compare_finishes.py skills/match-dice/examples/amber.json dice-image-set/real-images/d6 $batch
& $blender @base blender-dice/validation/audit_meshes.py -- --batch $batch --output "$batch/audit"
python blender-dice/validation/audit_pixels.py $batch "$batch/audit" --rays --proof --output "$batch/pixels.json"
~~~

Use `compare_finishes.py` for a d6 guide only. Pass `--previous EARLIER_BATCH` for a three-way comparison. Open comparison.html and check each visible detail against the reference. The gallery links to local photos. Keep it private.

Inspect the same printed value in the photo and render, other digits, orientation cues and tray masks. Revise the profile and repeat in a new folder if a visible mismatch matters. Report the profile, matched-dice.blend, index.html, validation results and remaining differences. Separate estimates from known properties. A single photo cannot determine physical depth or unseen numbering.

For approved camera references, [prepare a separate visual review](../../docs/guides/review-reproduction.md) from the completed development proof and its exact profile. Have a reviewer who did not fit the profile inspect each matching face without earlier comments. Compare gradients, streaks, corner details, borders, glyphs, 6/9 cues and bevels. Validate the saved feedback against the comparison sheets. Resolve visible mismatches in a fresh proof and report uncertain details. If independent review is unavailable, identify the proof as awaiting review.

For requested training data omit `--proof-angle` and use a new seed, `--split train` and a fresh `render-review/datasets/` folder. Keep derivatives of a reference in its assigned split. Vary finishes across values so a decorative stripe or unique patch of color cannot become a shortcut for recognition. Use `dice-reader/learning/poly_data.py` to pack compatible crops. The independent Studio production recipe does not automatically include new batches.

## Refresh the synthetic library

After finishing new synthetic batches, run `python -B blender-dice/galleries/build_library.py` from the repository root. Link [the offline library](../../render-review/library.html) in the handoff and name the new finishes or backgrounds. Only synthetic renders belong in this page.
