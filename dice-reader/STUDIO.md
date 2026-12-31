# Studio release

Studio is the original Windows x64 reader. Its mixed mode expects an empty reference and a die count. For automatic detection and keyboard labeling use [Capture](README.md). Capture adds a detector to Studio’s twelve models.

Missing an ONNX file during the original build? [Restore Studio’s 23 inputs](../DEVELOPMENT.md#build-the-windows-app) from the recorded ZIP. With the local test fixtures and reference tensors in place, run the following from `dice-reader/` after building.

```powershell
.\out\Check.exe test
```

[Studio controls](../docs/guides/studio-desktop.md) · [Published file hashes](checks/release.sha256) · [Detailed results](../docs/reports/studio-results.md)

## Package checks

The [source checkout workflow](../DEVELOPMENT.md) passed an isolated Git export on Windows. The checker compiled without data. Restoring 23 inputs from the verified ZIP allowed a full build and fresh package smoke test. The original archive still matches its catalog. The [local archive](../DEVELOPMENT.md#retired-material) includes the checker used for the published results. The current checker isolates temporary profiles and writes reports under `out/evaluations/desktop/`. All 252 checks passed after the migration.

[Windows Studio ZIP](out/releases/DiceReader-Studio-win-x64.zip) · [Quick start](QUICKSTART.txt) · [Results](../docs/reports/studio-results.md) · [Comparison gallery](../render-review/studio-results.html) · [Example pack](out/releases/DiceReader-Tabletop-Trials.zip)

## Supported dice

Mixed mode detects numbered d4, d6, d8, d10, d12 and d20 dice with an empty reference and expected count. A d4 reads at the tip. A d10 printed 0 scores 10. Pips, base-read d4s, percentile dice and custom symbols are outside its training. An alternative still-image path accepts hand-drawn boxes. Teaching a local profile is optional. Everything runs on the CPU with Windows ML. The Windows x64 archive passed [integrity and startup checks](release/verify_release.py), including missing models, incorrect counts, withheld labels, invalid inputs and overwrite protection. The [core tests](out/evaluations/studio/final-test.log) passed 252 checks.

[Roll Lab](../docs/guides/roll-lab.md) exercises mixed mode offline on up to 12 dice with repeated types, chosen values, three camera modes and two sizes. **Test 20** compares every location, shape and score. The lab reuses 240 sprites. [Tabletop Trials](out/releases/TabletopTrials/Start.html) offers 27 image pairs from full Blender renders. All 27 replays matched the answer key, including known errors. [Custom rolls](../blender-dice/CUSTOM_ROLLS.md) are a separate developer tool.

## What the tests showed

- The Windows ZIP gave 272 exact and 34 withheld results on 306 reserved synthetic originals. The mixed subset went from 68 to 175 exact out of 201. A second 96-roll test with all six types gave 81 exact, one wrong total and 14 withheld. The 12-die subset was 38 exact, one wrong, nine withheld. One altered camera replay also exposed a wrong result.
- Real numbered d6 photos with supplied boxes and the evaluated appearance group excluded from training gave 204 correct and 36 withheld out of 240. The all-synthetic version got 187 correct. No other physical dice were used for training. There is no independent real mixed-roll validation.
- The ZIP and checker [agreed](out/evaluations/studio/parity/equivalence.json) on decisions over 771 frames, including empty controls and repeated views. All 60 possible scores occurred on completely correct synthetic mixed rolls. Fresh post-release tests found failures on 1 versus 7, dark veins near leading digits, small d10s and d20 side facets. Camera tilt can cause individual wrong readings even when the total is withheld.

## Live behavior

The camera settings dialog includes delivered resolution and available controls. Studio’s default lock confirms a decision, freezes the corresponding frame and stops polling. Use New roll before throwing again. [Simulated stationary streams](out/evaluations/studio/final-sequence.log) retained all 72 decisions with zero repeat analyses. The reader gave 52 correct results and withheld 20 totals. [Five consecutive throws](checks/StudioLive/README.md) worked at normal priority. Under severe contention a 12-die read timed out. No real driver, clean PC or live physical camera was validated.
