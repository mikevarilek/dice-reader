# Renderer checks and photo matching

## Training batch checks

The [receipt tests](validation/test_batch_receipt.py) cover imported helpers, line endings, unrelated scripts and modified images. A fresh mesh and pixel audit of a [copy of the d6 fixture](../dice-reader/out/evaluations/audit-fixes-5511c4a/batch/validated.json) passed on six crops and two tray views. This checks the existing labels on one design. See [when to repeat a check](../docs/guides/mesh-audit.md#when-to-repeat-a-check).

## Synthetic library

On this checkout, `python -B blender-dice/galleries/build_library.py` indexed 107 finish entries with 530 die previews and 51 background entries from completed local batches. All 581 embedded previews decoded in Edge. The [library](../render-review/library.html) includes development and test renders alongside training examples. It provides visual references only.

## Procedural surface check

On Windows x64, Blender 5.0 CPU rendered six 960 × 640 development frames for a generated grain profile, including two clear controls, two single dice and two mixed rolls. The mixed desk scene shows all six shapes with a notepad, pencil and dark keys. This checks the renderer only. No real observation was matched. The test used `blender -b --factory-startup -t 4 --python-exit-code 1 --python blender-dice/renderer/render_locator_scenes.py -- --out render-review/epoch-surface-dev-2 --split dev --seed 887833 --trays 2 --samples 1 --cpu --surface-profile .local/grain.json` with oak, grain, scale 1.2 and palette 462415 and c08956.

## Detector scenes · 2026-12-31

The [detector scene generator](README.md#detector-scenes) produced 240 training frames, 18 development frames and 30 follow-up frames across six procedural backgrounds. Blender 5.0 used Cycles with OptiX on an RTX 3080 Ti. The [training loader](../dice-reader/learning/locator_data.py) checks each die’s scoring paint against its box. Capture still missed dice on the map and mousepad in [reader testing](../dice-reader/STATUS.md#ml-detection). Reserve new designs for future tests.

## Controlled print check

On Windows with the Ryzen 7 5800, `python blender-dice/validation/audit_pixels.py render-review/amber-faces render-review/amber-faces/audit --rays --proof` matched all six scoring prints on the existing development proof. The minimum paint mask overlap was 0.9995. Fixed-angle checks now require correct print, upright contrast and full scoring ink. Ordinary batches report uncertainty separately, including partial d4 inscriptions. In a disposable copy, substituting a blank white image for the first crop still gave six nominal token matches. The contrast check flagged that image and stopped the proof. These are checks on a familiar synthetic proof and cannot establish camera accuracy or artistic fidelity.

## Decorated cube

[Compare all six faces](../render-review/amber-faces/comparison.html) or [open the editable set](../render-review/amber-mixed/matched-dice.blend). These files are local. The earlier two-color profile missed the dark numeral outline, interrupted frame and red resin on several sides.

The [revised guide](../skills/match-dice/examples/amber.json) describes six physical d6 development photos. I marked the face corners and trim paths by hand. The fitter sampled a coarse resin color grid in each face's own coordinates. Blender drew the outline from the actual engraved mesh. The other five shapes share an estimated color palette and outline. Their physical finishes are unknown.

Follow [the skill](../skills/match-dice/SKILL.md) to recreate the six face proofs, substituting `render-review/amber-faces` for the output. Add `--previous render-review/photo-round` to the comparison command for the earlier version. All six camera-facing marks matched the rendered RGB checks. The minimum visible mask overlap was 99.95%.

A [separate visual review](../render-review/amber-review-aligned/review.html) compared the six aligned amber d6 development photos with that proof. Faces 2 and 5 looked close. The camera image of 3 was blurry. Face 1 lost resin streaks, 4 had different corner artwork and the underline on 6 was shorter and thinner. Correct labels and visible paint still left these differences. The [review guide](../docs/guides/review-reproduction.md#reproduce-the-amber-example) records the command and inputs. This exercise did not use new camera approvals.

For the mixed scene, first create `.local/amber-face.json` with the [amber face guide](../skills/match-dice/SKILL.md#match-the-artwork). Run the following from the repository root in PowerShell. Choose an unused output folder.

~~~powershell
$blender = 'C:/Program Files/Blender Foundation/Blender 5.0/blender.exe'
$base = '--background','--factory-startup','--python-exit-code','1','--python'
$batch = 'render-review/amber-mixed'
& $blender @base blender-dice/renderer/render_polyhedra.py -- --out $batch --photo-style .local/amber-face.json --split dev --rigs carbon --poses 1 --trays 1 --all-types --samples 16 --seed 7907 --cpu
python blender-dice/galleries/build_batch_gallery.py $batch
& $blender @base blender-dice/validation/audit_meshes.py -- --batch $batch --output "$batch/audit"
python blender-dice/validation/audit_pixels.py $batch "$batch/audit" --rays --output "$batch/pixels.json"
~~~

The audit passed six meshes, 60 placements, 68 glyphs and 66 camera views. All 68 crop markings and eight tray markings passed the RGB checks. Minimum mask overlap was 99.67%. The project reopened with all six finish textures packed. [The desktop comparison](../dice-reader/STATUS.md#decorated-cube-replay) covers this one roll.

## First attempt

One numbered d6 photo supplied the yellow resin, blue ink and dark border for a [six-die proof](../render-review/photo-round/index.html). Compare the [source photo](../dice-image-set/real-images/d6/36e4bdeddcfb4b_d6_5.png) with the [rendered 5](../render-review/photo-round/crops/carbon_photo_d6_000_05.png). The outline and reflections still differ. The five other shapes use the same estimated finish. Only the cube has a border.

Blender 5.0 on CPU checked six meshes, 60 face placements and 68 glyphs. The pixel audit found ink at all 68 expected crop locations and eight tray locations. Minimum overlap between the rendered and reconstructed masks was 99.64%. These checks cover label placement. They cannot tell us whether the reader will recognize a physical set.

The [desktop test](../dice-reader/STATUS.md#a-case-to-label-manually) found all six dice and withheld the total after rejecting the cube.

### Reproduce the first attempt

Use the [photo matching instructions](../skills/match-dice/SKILL.md) and the original local development photo. The rounded bold font and dark engraving wall were selected by eye. Choose unused output paths.

~~~powershell
python blender-dice/renderer/fit_photo.py --photo dice-image-set/real-images/d6/36e4bdeddcfb4b_d6_5.png 5 318 267 390 385 449 348 146 197 --pattern border --font ARLRDBD.TTF --pigment 459beb --wall 121523 --primary d2ae31 --secondary bf9624 --rounding .16 --depth .052 --out .local/amber-round.json
$blender = 'C:/Program Files/Blender Foundation/Blender 5.0/blender.exe'
$batch = 'render-review/photo-round'
$base = '--background','--factory-startup','--python-exit-code','1','--python'
& $blender @base blender-dice/renderer/render_polyhedra.py -- --out $batch --photo-style .local/amber-round.json --split dev --rigs carbon --poses 1 --trays 1 --all-types --samples 16 --seed 7907 --cpu
python blender-dice/galleries/build_batch_gallery.py $batch
& $blender @base blender-dice/validation/audit_meshes.py -- --batch $batch --output "$batch/audit"
python blender-dice/validation/audit_pixels.py $batch "$batch/audit" --rays --output "$batch/pixels.json"
~~~

Open `matched-dice.blend` to edit the dice. The profile is also in `settings.json`. The [earlier renderer experiments](../docs/reports/renderer-experiments.md) cover numbering, bevels, camera positions, glare and failure cases.
