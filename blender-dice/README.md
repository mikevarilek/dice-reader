# Render dice in Blender

[Browse the synthetic dice and backgrounds](../render-review/library.html). Run `python -B blender-dice/galleries/build_library.py` from the checkout root to update the standalone page after rendering. It reads completed batches under `render-review` and groups random variations under their design.

Choose the output you need. Run the commands from the repository root. Use Blender 5.0 and installed Windows fonts for rendering. Use Python 3.12 with the [analysis dependencies](../requirements.txt) for checks and galleries.

| I want to… | Start here |
|---|---|
| Render a particular roll | [Choose dice, values, camera and output](CUSTOM_ROLLS.md) |
| Copy the look of a real set | [Fit a finish from photos and save an editable Blender project](../skills/match-dice/SKILL.md) |
| Inspect geometry or edit a die by hand | [Face numbering, axes and Blender panel](GEOMETRY.md) |
| Train or test the ML detector | [Render six patterned backgrounds](#detector-scenes) |
| Generate labeled training images | [Render and split batches](../docs/guides/render-training-data.md) |
| Check a batch | [Compare Blender meshes, visible paint and image labels](../docs/guides/mesh-audit.md) · [When to repeat a check](../docs/guides/mesh-audit.md#when-to-repeat-a-check) |

## Match a decorated cube

Use the [face guide example](../skills/match-dice/examples/amber.json) for gradients, broken borders and different artwork on each value. The [skill](../skills/match-dice/SKILL.md#match-the-artwork) explains how to mark corners and strokes. Compare the camera images against the finished renders with [compare_finishes.py](galleries/compare_finishes.py). Keep the comparison local because it links to the original photos.

Fixed-angle proofs require a correct, high-contrast numeral on every scoring mark. Ordinary rendered batches report uncertain prints separately. For camera finishes the fitter reads current approvals and records their revisions. Refit after changing a decision.

Use the [interactive Blender guide](../docs/architecture/index.html#blender) to inspect scoring faces and visible paint on all six shapes. For approved camera references, [compare matching faces independently](../docs/guides/review-reproduction.md) before using a finish for training.

## Preview a roll without Blender

~~~powershell
python blender-dice/renderer/render_custom_rolls.py --plan --dice "2d20 + d8=7 + d10=0"
~~~

Check the planned dice and values before rendering. The default flannel tray uses no scan files. For scanned trays [restore the surface maps](../assets/surfaces/README.md).

Keep training scenes under `render-review/datasets/` and proofs under `render-review/`. Use a new folder for each run. Wait for `settings.json` before opening a gallery or packing images.

## Detector scenes

The [training skill](../skills/train-captures/SKILL.md#render-an-observed-background) turns a reviewed surface observation into a procedural scene recipe. Pass the recipe to `render_locator_scenes.py --surface-profile` with the usual fresh output, split, seed and sampling options. The renderer creates plain and cluttered views with separate empty controls. Review the actual pixels and boxes before adding them to a detector trial.

The [scene generator](renderer/render_locator_scenes.py) draws a map, a printed mousepad, a worn table, a decorative tray, patterned cloth and a cluttered desk. Each background gets an empty photo, a single die and a roll with all six types. Set `--trays` to more than two to add mixed rolls. Each image is 960 × 640 pixels. These backgrounds need no scanned textures.

Training, development and test batches use different dice finishes. They share artwork templates. Use a new design or a physical session to check how well the detector handles unfamiliar surfaces.

Run the following commands in PowerShell only if the output folders are unused. Keep the original development batch for paired comparisons. Its artwork predates the latest variations in the generator.

```powershell
$blender = 'C:/Program Files/Blender Foundation/Blender 5.0/blender.exe'
$render = 'blender-dice/renderer/render_locator_scenes.py'
foreach ($i in 1..4) {
    & $blender --background --factory-startup --python-exit-code 1 --python $render -- --out "render-review/datasets/locator-train-$i" --split train --seed (853210 + $i) --samples 8 --trays 9
    if ($LASTEXITCODE) { throw "Render failed for batch $i" }
}
& $blender --background --factory-startup --python-exit-code 1 --python $render -- --out render-review/locator-dev --split dev --seed 700361 --samples 8
& $blender --background --factory-startup --python-exit-code 1 --python $render -- --out render-review/locator-check --split test --seed 190438 --samples 12 --trays 4
```

Check `settings.json` against `scenes.jsonl` in each folder. Expect 60 frames in each training batch, 18 in `locator-dev` and 30 in `locator-check`, including six empty frames per batch. Use the [training guide](../docs/guides/train-reader.md#train-the-capture-detector) to train a detector and the [gallery](../render-review/README.md) to inspect the results.

Only the optional obstruction experiment used the extra close-dice batch below.

```powershell
& $blender --background --factory-startup --python-exit-code 1 --python blender-dice/renderer/render_close_dice.py -- --out render-review/datasets/locator-near --split train --samples 8 --seed 745681
```

[Current validation](STATUS.md) · [Earlier rendering procedures](../docs/guides/baseline-renderer.md)
