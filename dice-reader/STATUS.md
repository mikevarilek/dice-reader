# Reader status · 2026-12-30

## Capture

[Capture](README.md) adds keyboard labeling, a simpler home screen and a wait for still camera frames. The [build](release/build_capture.py) passed 51 checks in a fresh source export, including simulated shake, stalled frames, keyboard entry, unreadable marks, proposal corrections and d10 zero. The extracted package opened the demo and read the six-die total of 40. The models are unchanged. A physical camera on a vibrating desk still needs testing.

### Decorated cube replay

The unchanged Capture executable returned the correct six types, values and total of 34 on [the revised development scene](../render-review/amber-mixed/trays/carbon_tray_000.png). See [the saved output](../render-review/amber-mixed/capture-read.json). The earlier render below had one rejection. Both runs used the same values, horizontal positions, orientations, lighting and camera. Bevels, print size, engraving and color changed together. This single synthetic example cannot isolate the cause or predict physical performance.

Use the same CPU, supplied count, empty reference procedure and command below with `render-review/amber-mixed` in both paths. The [renderer record](../blender-dice/STATUS.md#decorated-cube) gives the exact scene recipe.

### A case to label manually

On the [six-die photo match](../render-review/photo-round/trays/carbon_tray_000.png), Capture located all six dice. It correctly accepted d4=4, d8=4, d10=5, d12=7 and d20=12. It rejected d6=2 as **Possible non-die** and withheld the total of 34. The [saved output](../render-review/photo-round/capture-read.json) records the boxes. The cause of the rejection is unknown.

This was one 960 by 640 synthetic development roll on a Ryzen 7 5800 CPU with an empty tray and a supplied count of six. See the [render recipe](../blender-dice/STATUS.md). From the repository root, choose a new JSON filename for a repeat run. Exit code 2 means the total was withheld.

~~~powershell
$tray = 'render-review/photo-round/trays'
$reader = 'dice-reader/out/capture/DiceReader/DiceReader.exe'
Start-Process -FilePath $reader -ArgumentList "--read $tray/carbon_empty.png $tray/carbon_tray_000.png 6 render-review/photo-round/capture-read.json" -Wait -PassThru
~~~

## Studio

The [source checkout workflow](../DEVELOPMENT.md) passed an isolated Git export on Windows. The checker compiled without data. Restoring 23 inputs from the verified ZIP allowed a full build and fresh package smoke test. The original archive still matches its catalog. The [local archive](../DEVELOPMENT.md#retired-material) includes the checker used for the published results. The current checker isolates temporary profiles and writes reports under `out/evaluations/desktop/`. All 252 checks passed after the migration.

[Windows Studio ZIP](out/releases/DiceReader-Studio-win-x64.zip) · [Quick start](QUICKSTART.txt) · [Results](../docs/reports/studio-results.md) · [Comparison gallery](../render-review/studio-results.html) · [Example pack](out/releases/DiceReader-Tabletop-Trials.zip)

## What works locally

Mixed mode detects numbered d4, d6, d8, d10, d12 and d20 dice with an empty reference and expected count. A d4 reads at the tip. A d10 printed 0 scores 10. Pips, base-read d4s, percentile dice and custom symbols are outside its training. An alternative still-image path accepts hand-drawn boxes. Teaching a local profile is optional. Everything runs on the CPU with Windows ML. The Windows x64 archive passed [integrity and startup checks](release/verify_release.py), including missing models, incorrect counts, withheld labels, invalid inputs and overwrite protection. The [core tests](out/evaluations/studio/final-test.log) passed 252 checks.

[Roll lab](../docs/guides/roll-lab.md) exercises mixed mode offline on up to 12 dice with repeated types, chosen values, three camera modes and two sizes. **Test 20** compares every location, shape and score. The lab reuses 240 sprites. [Tabletop Trials](out/releases/TabletopTrials/Start.html) offers 27 image pairs from full Blender renders. All 27 replays matched the answer key, including known errors. [Custom rolls](../blender-dice/CUSTOM_ROLLS.md) are a separate developer tool.

## Measured

- The Windows ZIP gave 272 exact and 34 withheld results on 306 reserved synthetic originals. The mixed subset went from 68 to 175 exact out of 201. A second 96-roll test with all six types gave 81 exact, one wrong total and 14 withheld. The 12-die subset was 38 exact, one wrong, nine withheld. One altered camera replay also exposed a wrong result.
- Real numbered d6 photos with supplied boxes and the evaluated appearance group excluded from training gave 204 correct and 36 withheld out of 240. The all-synthetic version got 187 correct. No other physical dice were used for training. There is no independent real mixed-roll validation.
- The ZIP and checker [agreed](out/evaluations/studio/parity/equivalence.json) on decisions over 771 frames, including empty controls and repeated views. All 60 possible scores occurred on completely correct synthetic mixed rolls. Fresh post-release tests found failures on 1 versus 7, dark veins near leading digits, small d10s and d20 side facets. Camera tilt can cause individual wrong readings even when the total is withheld.

## Live behavior

The camera settings dialog includes delivered resolution and available controls. The default lock confirms a decision, freezes the corresponding frame and stops polling. Use New roll before throwing again. [Simulated stationary streams](out/evaluations/studio/final-sequence.log) retained all 72 decisions with zero repeat analyses. Exactly 52 were correct, 20 were held. [Five consecutive throws](checks/StudioLive/README.md) worked at normal priority. Under severe contention a 12-die read timed out. No real driver, clean PC or live physical camera was validated.

## Next evidence needed

Use the [physical protocol](../docs/guides/physical-rolls.md) to collect new sets and sessions, especially textured d12s, matching dice, printed objects and normal and poor lighting. Preserve wrong totals, empty frames, misses and unreadable labels. Verify 4K delivery, auto exposure and focus with actual hardware. Compare any future model against these regression cases and a newly reserved set.
