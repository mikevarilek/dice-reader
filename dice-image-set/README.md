# Dice images and labels

Use [Capture](../dice-reader/README.md) for new full-tray photos, review and training. The tools here handle individual crops for the original numbered d6 study. Git stores the tools and [reviewed boxes](../dice-reader/checks/d6_boxes.csv). Back up the [photos](real-images/d6/) separately.

## Inventory and labels

The local inventory contains 240 numbered d6 crops, 40 per face. The default split assigns 32 per face to training and eight to testing. The images lack physical die and session IDs, so the two groups may share dice and capture conditions. The installed reader has seen these images. Use the [group review](../docs/reports/reviewed-d6-boxes.md) when interpreting older tests.

From the repository root, check the inventory and validate the boxes without rewriting labels.

```powershell
python dice-image-set/build_labels.py --dry-run
python dice-reader/evaluation/validate_d6_boxes.py
```

The [label builder](build_labels.py) scans `real-images/<type>/` recursively and accepts values from 1 to the number of faces. The default seed is 42. It skips background crops. [Blender](../docs/guides/render-training-data.md) writes its own synthetic labels.

**This command replaces `dice-image-set/dev-labels.jsonl` if it exists.** Use a new output name to preserve a previous export.

```powershell
python dice-image-set/build_labels.py --output dev-labels.jsonl
```

## Capture tools

Install the [camera dependencies](requirements.txt) and run `python dice-image-set/capture_photos.py` from the repository root. Keep new crops separate from the original collection.

1. Drag a rectangle around one die.
2. Choose the type with **A** or **D** and enter its value. For a background crop, press **N**.
3. Press **Enter** and check the saved crop in `real-images/`.

For a new study, [record full rolls](../docs/guides/physical-rolls.md) with stable IDs. Preserve the printed mark separately from its score, especially when a d10 shows 0.
