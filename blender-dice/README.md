# Render dice in Blender

Choose the output you need. Run the commands from the repository root. Use Blender 5.0 and installed Windows fonts for rendering. Use Python 3.12 with the [analysis dependencies](../requirements.txt) for checks and galleries.

| I want to… | Start here |
|---|---|
| Render a particular roll | [Choose dice, values, camera and output](CUSTOM_ROLLS.md) |
| Copy the look of a real set | [Fit a finish from photos and save an editable Blender project](../skills/match-dice/SKILL.md) |
| Inspect geometry or edit a die by hand | [Face numbering, axes and Blender panel](GEOMETRY.md) |
| Generate labeled training images | [Render and split batches](../docs/guides/render-training-data.md) |
| Check a batch | [Compare Blender meshes, visible paint and image labels](../docs/guides/mesh-audit.md) |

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

[Current validation](STATUS.md) · [Earlier rendering procedures](../docs/guides/baseline-renderer.md)
