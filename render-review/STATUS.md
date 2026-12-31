# Render review · 2026-12-31

The [detector gallery](../dice-reader/out/evaluations/locator/index.html) compares the same 30 scenes in `locator-check` with and without an aligned empty image. Keep these and `locator-dev` out of training. See [render commands](../blender-dice/README.md#detector-scenes) and [reader results](../dice-reader/STATUS.md#ml-detection).

The [photo-match gallery](photo-round/index.html) includes a six-die tray and a [Blender project](photo-round/matched-dice.blend) based on one d6. See [what was measured](../blender-dice/STATUS.md). Keep these examples in development.

Training-only batches live under `datasets/`. The Studio and baseline split audits passed after relocation. Superseded height, sensor, guard, lab and Cycles pilots are in the [local archive](../DEVELOPMENT.md#retired-material).

The current renderer uses [shared tabletop textures](../assets/surfaces/README.md).

The collection stays at its original path. Validation and gallery sources moved to the [generator](../docs/guides/baseline-renderer.md) and [reader evaluation tools](../dice-reader/evaluation/). The stored checker and package results still agree for 771 frames and 3,417 labeled dice.

[Studio comparison](studio-results.html) · [Each score](studio-values.md) · [Native resolutions](studio-native.html) · [Material study](studio-marble.html) · [Camera angles](studio-angle.html) · [Real d6 photos](studio-photos.html)

Studio is the current workflow. The [automatic results](../docs/reports/studio-results.md) and [artwork validation](../docs/reports/renderer-experiments.md) answer different questions. Both Windows ZIPs ran on the same 683 inputs across the four reserved and paired groups, including empty controls. Every outcome appeared on at least one completely correct mixed original. The new reader still got one 12-die roll and one simulated camera roll wrong. The separate [angle study](../docs/reports/camera-angles.md) shows side-face errors and widespread withheld readings far from overhead. Marbled print, keycaps, close placement and small numbers remain difficult.

The offline viewers depend on local image folders. They retain held and wrong results. The [portable sample pack](../dice-reader/out/releases/TabletopTrials/Start.html) is independent of those folders. The real-photo page links the reviewed development photos locally. Only numbered d6 examples have real counterparts in this workspace.

The next step is independently labeled physical capture with boxes, scores, sessions and true empty trials. Do not count camera, layout, material or resolution variations of a roll as independent evidence. Keep demo, training, development and reserved data separate. The first [six-shape audit](../docs/guides/mesh-audit.md), [previous Windows comparison](reader-results.html) and [older d6 experiments](../docs/guides/render-numbered-d6.md) remain for reference.
