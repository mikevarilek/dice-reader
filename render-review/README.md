# Inspect the rendered dice

Open [the synthetic library](library.html) to browse finishes by die shape and inspect backgrounds. The previews work offline. Open a full render to see the original pixels. Refresh after a completed batch with `python -B blender-dice/galleries/build_library.py` from the repository root.

Open [the Capture gallery](../dice-reader/out/evaluations/locator/index.html) to compare automatic detection with and without an empty photo. Toggle **Show labels** to see which dice the reader missed. The 30 scenes in `locator-check` include 24 rolls and six empty trays. Keep that folder and `locator-dev` out of training. See the [render commands](../blender-dice/README.md#detector-scenes) and [Capture results](../dice-reader/STATUS.md#ml-detection).

The [photo-match gallery](photo-round/index.html) shows a six-die tray based on one photographed d6. Open [the Blender project](photo-round/matched-dice.blend) to inspect the artwork or [read the comparison](../blender-dice/STATUS.md) to see what the renderer missed.

## Where the files live

Git keeps this index. The images, labels, masks, logs, Blender projects and viewers stay on the development machine. Open each HTML file with its neighboring image folders intact. The [portable sample pack](../dice-reader/out/releases/TabletopTrials/Start.html) works on its own.

- Put training batches in `render-review/datasets/`. Keep proofs, development rolls and test batches separate under `render-review/`.
- Keep alternate views of one roll together. A new resolution, material or camera angle still shows the same underlying roll.
- [Restore the local files](../DEVELOPMENT.md#what-to-back-up-outside-git) or [render new scenes](../docs/guides/render-training-data.md). Use the [validators](../blender-dice/validation/), [gallery builders](../blender-dice/galleries/) and [reader comparisons](../dice-reader/evaluation/) to inspect a new batch.

## Studio

[Inspect the Windows readings](studio-results.html) · [Find every score](studio-values.md) · [Compare the real d6s](studio-photos.html) · [Read the results](../docs/reports/studio-results.md)

The main viewer compares two archived Windows builds on the same images. Each gets an empty photo and a supplied count. Choose a group and result, then select a die. The simulated camera images share their source rolls with the diverse originals. The twelve-die trials use two of every type. The physical d6 comparison uses hand-labeled boxes and excludes each die’s appearance group from the model that reads it.

| What to inspect | Local viewer |
|---|---|
| Camera crops beside rendered dice, materials and scoring marks | [Render guide](studio-guide/index.html) |
| Effect of reducing pixel count on the same 96 trays | [Image sizes](studio-camera.html) |
| Matching 720p, 1080p and 4K Blender renders | [Native resolutions](studio-native.html) |
| Same 24 throws at 0°, 15° and 30° from vertical | [Camera angle](studio-angle.html) |
| Dark vein across a leading 1 on the same d12 | [Marbling controls](studio-marble.html) |
| User-selected dice and values | [Custom rolls](studio-custom/readings.html) |
| Repeated types and identical results | [Twelve-die examples](studio-repeats/readings.html) |
| Checker and Studio results on 771 frames and 3,417 labeled dice | [Agreement check](../dice-reader/out/evaluations/studio/parity/equivalence.json) |

Use `studio-native720`, `studio-native1080` and `studio-native2160` for [paired comparisons](../blender-dice/CUSTOM_ROLLS.md#native-resolution). The [archived pilot batches](../DEVELOPMENT.md#retired-material) changed die positions between resolutions. The [angle study](../docs/reports/camera-angles.md) shows how a tilted camera can expose distracting side faces.

## First mixed reader preview

[Inspect the reader’s predictions](reader-results.html) · [One exact example per score](reader-values.md) · [Browse full rolls](poly-examples/index.html) · [Inspect the real d6 labels](d6-boxes/index.html) · [See the validation report](../docs/guides/mesh-audit.md)

Start with [the proof sheet](poly-checks/proof-sheet.png), [the d4 engraving comparison](poly-checks/d4-comparison.png) and [the six meshes](poly-inspector/six-shapes.png). The [Blender workflow](../docs/guides/baseline-renderer.md) creates the dice, lights, trays and scoring masks. [The reader report](../docs/reports/first-mixed-reader.md) explains how the images are used and why synthetic results do not measure real mixed-dice accuracy.

Open `reader-results.html` locally with this folder structure intact. Choose a batch and an outcome, click a row for a close-up, then switch between Reader, Reference, Plain and Empty. An orange question mark means a withheld reading. A red box indicates an accepted error. The three numbering studies are paired. The d6 photo tab uses reviewed appearance folds with supplied body boxes.

## Earlier Blender d6 experiment

[Browse 812 Blender frames](numbered-d6/index.html), [view all eight styles](numbered-d6-sheet.png) or [reproduce the numbered d6 training test](../docs/guides/render-numbered-d6.md).
