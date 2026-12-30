# Dice render experiments

Git keeps only the written guides here. The image batches, masks, logs, manifests and generated HTML are local. The [validation tools](../blender-dice/validation/), [gallery builders](../blender-dice/galleries/) and [reader comparisons](../dice-reader/evaluation/) live with the source code. See [local asset storage](../DEVELOPMENT.md#what-to-back-up-outside-git).

## Studio

[Inspect the Windows readings](studio-results.html) · [Find every score](studio-values.md) · [Compare the real d6s](studio-photos.html) · [Read the results](../docs/reports/studio-results.md)

Open the HTML files locally with their neighboring image folders intact. The main viewer compares the previous and current Windows ZIPs on the same PNGs. Choose a group and result, then select a die. The camera replay is paired with the diverse originals. The twelve-die trials use two of every type. Only the d6 comparison uses physical photographs, with manually supplied die boxes and all photos of that appearance excluded from training for the prediction.

| What to inspect | Local viewer |
|---|---|
| Camera crops beside rendered dice, materials and scoring marks | [Render guide](studio-guide/index.html) |
| Effect of reducing pixel count on the same 96 trays | [Image sizes](studio-camera.html) |
| Matching 720p, 1080p and 4K Blender renders | [Native resolutions](studio-native.html) |
| Same 24 throws at 0°, 15° and 30° from vertical | [Camera angle](studio-angle.html) |
| Dark vein across a leading 1 on the same d12 | [Marbling controls](studio-marble.html) |
| User-selected dice and values | [Custom rolls](studio-custom/readings.html) |
| Repeated types and identical results | [Twelve-die examples](studio-repeats/readings.html) |
| Offline PNG pairs to open manually | [Tabletop Trials](../dice-reader/out/releases/TabletopTrials/Start.html) |

See [Studio capture](../docs/guides/render-training-data.md), [custom render commands](../blender-dice/CUSTOM_ROLLS.md), [the artwork audit](../docs/reports/renderer-experiments.md) and [the Windows evidence](../docs/reports/studio-results.md) for reproduction. The examples now serve as regression and development material. The archived studio-h720, studio-h1080 and studio-h2160 pilot directories had placement differences and are excluded. Use studio-native720, studio-native1080 and studio-native2160 for paired comparisons.

## First mixed reader preview

[Inspect the reader’s predictions](reader-results.html) · [One exact example per score](reader-values.md) · [Browse full rolls](poly-examples/index.html) · [Inspect the real d6 labels](d6-boxes/index.html) · [See the validation report](../docs/guides/mesh-audit.md)

Start with [the proof sheet](poly-checks/proof-sheet.png), [the d4 engraving comparison](poly-checks/d4-comparison.png) and [the six meshes](poly-inspector/six-shapes.png). The [Blender workflow](../docs/guides/baseline-renderer.md) creates the dice, lights, trays and scoring masks. [The reader report](../docs/reports/first-mixed-reader.md) explains how the images are used and why synthetic results do not measure real mixed-dice accuracy.

Open reader-results.html locally with this folder structure intact. Choose a batch and an outcome, click a row for a close-up, then switch between Reader, Reference, Plain and Empty. An orange question mark means a withheld reading. A red box indicates an accepted error. The three numbering studies are paired. The d6 photo tab uses reviewed appearance folds with supplied body boxes.

## Earlier Blender d6 experiment

**Numbered d6.** [Browse 812 Blender frames](numbered-d6/index.html), [view all eight styles](numbered-d6-sheet.png) or [reproduce the numbered d6 training test](../docs/guides/render-numbered-d6.md).
