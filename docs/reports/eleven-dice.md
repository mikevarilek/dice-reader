# Eleven-die diagnostic

All 176 scoring inscriptions matched the expected lettering across 12 rendered rolls of 11 dice each. The check used known fonts and positions, so it verified the renders and their labels. It did not measure the reader’s accuracy.

[renderer/render_eleven_dice.py](../../blender-dice/renderer/render_eleven_dice.py) creates the demo batch. The [manifest](../../render-review/studio-eleven/scenes.jsonl) contains one empty reference and 12 occupied 1440 × 960 images with 11 dice each. The rows use the ordinary Studio format with relative paths, group eleven, synthetic source and demo split. Keep these examples separate from training and held-out benchmarks.

Each roll starts from two complete sets. Omitting one rotating type from the second set gives 22 examples per shape over the batch. Shuffled value sequences cover all 60 results. In four rolls both sets have the same finish, four have two separate finishes and four shuffle the finishes across shapes. The two finishes are shell and lagoon. Every roll shares the same flannel tray, diffuse light, 0.62 EV exposure and perspective camera 3.44° from vertical. The sampler controls the count, dice conventions and visibility. This cannot establish performance on arbitrary camera footage, touching dice or unfamiliar sets.

## Reproduce from the workspace root

Use fresh paths and the existing [Studio dependencies](../guides/render-training-data.md). The run used Windows, Blender 5.0.0 in factory mode, Cycles OptiX on an RTX 3080 Ti, seed 631732 and 24 samples per pixel. The independent image checks require Python with NumPy and Pillow.

~~~powershell
$blender = 'C:\Program Files\Blender Foundation\Blender 5.0\blender.exe'
$flags = @('--background','--factory-startup','--python-exit-code','1','--threads','2','--python')
$batch = 'render-review/studio-eleven'
$audit = 'render-review/studio-qa/eleven'
$env:OPENBLAS_NUM_THREADS = '1'
& $blender @flags blender-dice/renderer/render_eleven_dice.py -- --out $batch --seed 631732
& $blender @flags blender-dice/validation/validate_blender_meshes.py -- --batch $batch --output $audit --rays -1
python blender-dice/validation/validate_dataset.py $batch $audit --report "$audit/report.json"
~~~

## Render checks

All 13 rows have unique IDs and point to the same empty frame. The narrowest projected gap between boxes was 16.08 px and the smallest image margin was 7.55 px. Each scoring inscription, including all three d4 copies, had at least 70 pixels of visible paint in the projected mask.

The [independent report](../../render-review/studio-qa/eleven/report.json) covers 12 Blender meshes, 120 resting placements and 136 inscriptions. All matched their oriented FreeType stencils, with a minimum intersection over union (IoU) of 0.956. First-hit camera rays agreed with the projected paint masks at IoU 0.99292 or higher for all 132 dice. All 176 rendered scoring inscriptions matched stencils at known positions and orientations using their known fonts. This check only verifies rendering and annotation consistency.
