# Camera angle diagnostic

Studio read 21 of 24 synthetic rolls exactly from directly overhead. At 30° from vertical, it located every die but withheld all 24 totals. The [reader results](studio-results.md#how-close-to-overhead) show which values went wrong. This report explains how to reproduce the three camera views.

[renderer/render_camera_angles.py](../../blender-dice/renderer/render_camera_angles.py) renders the same 24 six-die rolls at 0°, 15° and 30° off vertical. Each view has one empty reference and 24 occupied frames at 1440 × 960. Use [00](../../render-review/studio-angle/00/scenes.jsonl), [15](../../render-review/studio-angle/15/scenes.jsonl) and [30](../../render-review/studio-angle/30/scenes.jsonl) as three views of one experiment. Every record is synthetic, with group angle and split demo. Keep all three views together and out of training.

Match by pair_id. Each camera image has a unique roll_id. Paths are relative to each angle folder. The usual labels.jsonl is empty because there are no isolated crops. In every roll there is one numbered die of each type. Results vary across rolls and cover all 60 possibilities. The three copies of each roll retain the same results, die IDs, mesh, material, world coordinates, orientation, size, lights, surface, exposure, focus distance and Cycles sample seed. Each of the six finishes appears four times per shape. Read the d4 around the apex and the d10's single 0 as 10.

The perspective camera follows a 36-unit arc radius around a fixed target 0.97 units above the tray, toward negative world Y. Its focal length is 84.71 mm on a 36 mm sensor. No image rotation, warping or perspective correction is applied. The scene uses a diffuse light rig, a dark flannel surface and 0.63 EV exposure compensation.

## Reproduce from the workspace root

Use Blender 5.0 in background factory mode, the existing [Studio dependencies](../guides/render-training-data.md) and fresh destinations. Python with NumPy and Pillow is only needed for the independent image audit. The original output used Windows, Blender 5.0.0, Cycles OptiX, an RTX 3080 Ti and 36 samples per pixel. The seeds control the assets and ground, pose sequence, lighting and rendering respectively.

~~~powershell
$blender = 'C:\Program Files\Blender Foundation\Blender 5.0\blender.exe'
$flags = @('--background','--factory-startup','--python-exit-code','1','--threads','2','--python')
$batch = 'render-review/studio-angle'
$run = @('blender-dice/renderer/render_camera_angles.py','--','--out',$batch,'--seed','713429','--pose-seed','38172','--light-seed','809611','--sample-seed','4917','--samples','36')
$env:OPENBLAS_NUM_THREADS = '1'
& $blender @flags @run --plan
& $blender @flags @run
foreach ($view in @('00','15','30')) {
    $audit = "render-review/studio-qa/angle-$view"
    & $blender @flags blender-dice/validation/validate_blender_meshes.py -- --batch "$batch/$view" --output $audit --rays -1
    python blender-dice/validation/validate_dataset.py "$batch/$view" $audit --report "$audit/report.json"
}
~~~

The first invocation checks placement and scoring visibility without writing images. The second refuses an existing destination. The final [angles.json](../../render-review/studio-angle/angles.json) is written only after the cross-view checks pass.

## What the comparison can show

The camera moves while the rendered dice stay fixed. Perspective means each die sees a slightly different camera direction. A 30° view can hide a scoring face of a tetrahedron. To retain all three apex marks the generator selects only placements and yaws with positive viewing incidence and at least eight projected paint pixels per inscription at every angle. It also requires separated body bounds and a 20-pixel image margin. The d4s therefore favor the side of the tray closer to the tilted camera. The colors and typefaces come from existing Studio demo and training finishes. This controlled sample cannot estimate accuracy on arbitrary throws, unseen dice sets or real webcams.

## Render checks

All 75 images have unique roll IDs. After matching on pair IDs, the simulated poses and lighting agreed across all three views. The smallest projected box gap was 23.35 pixels and the smallest frame margin was 35.75 pixels. The independent mesh audit covered 36 meshes, 360 resting placements and 408 inscriptions. Every inscription matched its oriented FreeType stencil, with minimum intersection over union (IoU) of 0.950. Each camera report compares 144 projected paint masks with independent first-hit rays through the actual engraved meshes.

| Camera and report | Angle at d4 center | Smallest scoring mark in pixels | Median pixels across d4 copies | Median pixels in largest d4 copy per die | Minimum mask IoU | Rendered marks matching known stencil |
|---|---|---:|---:|---:|---:|---:|
| [0°](../../render-review/studio-qa/angle-00/report.json) | 1.51°–9.49° | 124 | 285.5 | 371.5 | 0.99927 | 192/192 |
| [15°](../../render-review/studio-qa/angle-15/report.json) | 10.07°–15.05° | 77 | 252 | 505.5 | 0.99097 | 192/192 |
| [30°](../../render-review/studio-qa/angle-30/report.json) | 25.07°–29.25° | 12 | 75.5 | 741.5 | 0.99543 | 191/192 |

The pixel counts measure projected paint area before blur. Tilting exposes more of one d4 number and foreshortens the others. The sole stencil mismatch occurred on a 28-pixel copy on the aqua d4 in [roll 007 at 30°](../../render-review/studio-angle/30/trays/roll_007.png). Its other copies, covering 100 and 801 pixels, both matched. The stencil comparison uses the known location, orientation and typeface to verify rendering. It gives no estimate of reader accuracy.
