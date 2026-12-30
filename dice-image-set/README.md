# Dice images and labels

The photo directory stays local. The Git checkout includes [the label builder](build_labels.py), [capture tool](capture_photos.py) and [camera requirements](requirements.txt).

The available [real photos](real-images/d6/) are 240 single-die crops of numbered d6s.

## Inventory and labels

From the workspace root, the first command is read-only and requires only Python. The second writes or replaces `dice-image-set/dev-labels.jsonl`.

```powershell
python dice-image-set/build_labels.py --dry-run
python dice-image-set/build_labels.py --output dev-labels.jsonl
```

[build_labels.py](build_labels.py) scans `real-images/<type>/` recursively. It recognizes six die types and validates values from 1 to the number of faces. It splits real images by value within each type. The [Blender generator](../docs/guides/render-training-data.md) writes its own synthetic labels. The default seed is 42 and the test fraction is 20%. This is an image-level development split. It can share dice and capture conditions between train and test.

## Capture tools

With OpenCV and NumPy installed, run `python dice-image-set/capture_photos.py` from the workspace root. Drag a rectangle, choose the die with A/D, enter the value and press Enter. N toggles background mode. This writes crops to `real-images/`. The label builder skips the background folder. For full frames and manual review use the [Windows capture workflow](../docs/guides/physical-rolls.md). Keep these sessions separate from the original crops.

Future captures should retain raw scenes and independent roll IDs as described in the [evaluation plan](../dice-reader/INVESTIGATION.md). Preserve the printed token separately from its scoring interpretation, particularly d10 zero.
