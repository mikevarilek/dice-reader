# Photo matching results

One numbered d6 photo supplied the yellow resin, blue ink and dark border for a [six-die proof](../render-review/photo-round/index.html). Compare the [source photo](../dice-image-set/real-images/d6/36e4bdeddcfb4b_d6_5.png) with the [rendered 5](../render-review/photo-round/crops/carbon_photo_d6_000_05.png). The outline and reflections still differ. The five other shapes use the same estimated finish. Only the cube has a border.

Blender 5.0 on CPU checked six meshes, 60 face placements and 68 glyphs. The pixel audit found ink at all 68 expected crop locations and eight tray locations. Minimum overlap between the rendered and reconstructed masks was 99.64%. These checks cover label placement. They cannot tell us whether the reader will recognize a physical set.

The [desktop test](../dice-reader/STATUS.md#a-case-to-label-manually) found all six dice and withheld the total after rejecting the cube.

## Reproduce the example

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
