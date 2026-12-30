---
name: match-dice
description: Approximate real numbered dice from photos or Dice Reader snapshots as editable Blender dice and labeled synthetic renders in this repository. Use for matching fonts, engravings, bevels, resin colors and patterns.
---

Work from the dice repository root with the local Python, NumPy, Pillow and Blender 5 setup in README.md. Use the existing renderer and its face numbering. Keep photos and profiles local. Use a fresh name for every output.

## Select the references

Inspect the images. Group matching physical finishes together. Prefer two or three clear different numerals, including a 6 or 9 to identify the cue. Avoid reflections and clipped whites when sampling. Use only development photos for a training style. Never fit a reserved set or session.

Choose either source for `blender-dice/renderer/fit_photo.py`. Repeat the argument for multiple views of one finish.

* `--capture FRAME_DIR 1` reads the first die in a human annotation with a body and scoring box. The number is one-based in entry order. Check the image and actual label. Ignore predictions.
* `--photo IMAGE TEXT X Y W H MX MY MW MH` takes the literal printed digits and two boxes in original pixels from top left. Box the body without shadow, then one printed numeral inside it. For a d4 select one apex inscription for font matching. Use a separate full apex group for training labels.

For example, this development crop shows a yellow-orange cube with a blue 5 and a dark border.

~~~powershell
python blender-dice/renderer/fit_photo.py --photo dice-image-set/real-images/d6/36e4bdeddcfb4b_d6_5.png 5 318 267 390 385 449 348 146 197 --pattern border --pigment 459beb --wall 121523 --out .local/example.json
~~~

## Refine the finish

The fitter compares rotated ink silhouettes with installed fonts and estimates color and print size. Inspect the top candidates. Compare the foot of 1, open or closed 4, curvature, serif and stroke weight. Override `--font` with a Windows font filename if the first choice looks wrong. Verify ink separation on a second value where possible.

* Choose `--pattern solid`, `swirl`, `marble`, `flecks`, `border` (cube only) or `transparent`. Use six hex digits for `--primary`, `--secondary`, `--pigment` and `--wall`. If glare changes the apparent ink, use `--ink-sample` for its photographed color and `--pigment` for the color to render. For flecks specify the accent as secondary. For flat colors only primary is used.
* Compare silhouette corners with the render. Start at `--rounding .17` and try .10 for crisp edges or .24 for rounded ones. Check an oblique numeral for a dark inset wall. Start at `--depth .029` and try .012 for shallow or .045 for deep. These are relative model parameters. The mesh builder limits the bevel and keeps d4 cuts shallow.
* Adjust `--scale` for numeral size, `--roughness` for highlight width and `--texture-scale` for vein frequency. Use `--cue dot`, `line` or `none`. Large dice keep a 6/9 cue for disambiguation. Check ranges in `blender-dice/renderer/photo_style.py`.

## Make and check a proof

Choose the actual sides. For a full set omit `--sides 6` and add `--all-types`. The example uses CPU rendering and a procedural tray.

~~~powershell
$blender = 'C:/Program Files/Blender Foundation/Blender 5.0/blender.exe'
$batch = 'render-review/example-proof'
$base = '--background','--factory-startup','--python-exit-code','1','--python'
& $blender @base blender-dice/renderer/render_polyhedra.py -- --photo-style .local/example.json --sides 6 --out $batch --rigs carbon --poses 1 --trays 1 --samples 16 --split dev --seed 7907 --cpu
python blender-dice/galleries/build_batch_gallery.py $batch
& $blender @base blender-dice/validation/audit_meshes.py -- --batch $batch --output "$batch/audit"
python blender-dice/validation/audit_pixels.py $batch "$batch/audit" --rays --output "$batch/pixels.json"
~~~

Check each exit code. Stop on errors. Wait for settings.json before reading a batch. Inspect the same printed value in the photo and render, other digits, orientation cues and tray masks. Revise the profile and repeat in a new folder if a visible mismatch matters. Report the profile, matched-dice.blend, index.html, validation results and remaining differences. Separate estimates from known properties. A single photo cannot determine physical depth or unseen numbering.

For requested training data use a new seed, `--split train` and a fresh `render-review/datasets/` folder. Keep derivatives of a reference in its assigned split. Use `dice-reader/learning/poly_data.py` to pack compatible crops. The independent Studio production recipe does not automatically include new batches.
