# Reader status · 2026-12-31

## ML detection

[Run Capture](out/capture/DiceReader/DiceReader.exe) · [Compare detections](out/evaluations/locator/index.html) · [Remaining work](../TODO.md#detection-improvements)

Capture now requires the ML detector for automatic reads, photos, manual retries and video replay. A missing or altered detector stops the app. In a trace of all 28 single-die flecked scenes, the original detector returned one rectangle covering the entire frame. The original locator discarded it at the 55% area limit before classification. Supplying labeled boxes recovered 28/28. Capture locates dice on the current frame and keeps an empty reference optional.

[DieLocator](capture/DieLocator.cs) packs three scaled views into a 640 × 384 RGB image. Every eight pixels the network scores a 64-pixel neighborhood, estimates a box and scores whether the object looks like a die. The reader merges duplicates, checks nearby edges, and can repeat the scan on overlapping tiles of a 960 × 544 view for small candidates. It also uses changed regions to recover missed boxes when at least 60% of a sampled reference matches. This heuristic can accept a contaminated reference. The original 12 model files stay fixed. Capture also checks borderline d6 crops with the existing background classifier at additional scales.

### Paired development results

Each entry counts completely correct rolls with every die matched once at intersection over union ≥ 0.5, the correct type and value accepted, and no extra boxes. The supplied-box column bypasses detection. No count was supplied to the other runs. Camera variants share source rolls with Studio development.

| Synthetic scenes | Previous | ML | Previous + empty | ML + empty | Supplied boxes |
|---|---:|---:|---:|---:|---:|
| Flecked mat | 0/28 | 27/28 | 28/28 | 27/28 | 28/28 |
| Woven fabric | 27/28 | 27/28 | 28/28 | 27/28 | 27/28 |
| Embossed leather | 9/28 | 27/28 | 26/28 | 26/28 | 28/28 |
| Studio development | 113/128 | 117/128 | 122/128 | 122/128 | 122/128 |
| Paired camera variations | 107/128 | 119/128 | 120/128 | 120/128 | 120/128 |

Capture withheld every remaining positive roll in this table. It gave false totals on 4/87 empty or lookalike controls without a reference and 6/87 with one. The previous build gave 5/87 and 6/87. Across all 171 mat scenes the ML reader found all 84 dice but proposed 51 extras without a reference, including objects ultimately rejected. On the first printed development batch the ML reader read 5/12 rolls exactly, or 6/12 with a reference. Close pairs scored 23/36 and 25/36, touching pairs 10/12 both ways. Both configurations gave **four unsafe totals on 24 deliberately incomplete scenes**. An experimental obstruction classifier reduced automatic Studio performance to 102/128. We left it out.

### Fresh synthetic follow-up

We fixed the settings before opening the 30 scenes in `locator-check`. The six artwork families were familiar, with different seeds, layouts and finishes. These examples are now regression inputs. Both runs withheld totals on all six empty scenes.

| Mode | Exact | Wrong total | Withheld | Matched dice | Extra boxes | False empty |
|---|---:|---:|---:|---:|---:|---:|
| Current image | 14/24 | 3/24 | 7/24 | 70/84 | 4 | 1/24 |
| Matching empty photo | 17/24 | 0/24 | 7/24 | 82/84 | 4 | 0/24 |

On these same scenes the previous locator withheld all 24 totals without calibration and matched 0/84 dice. With an empty photo it matched all 84 dice and gave 17 exact rolls, seven withheld and zero wrong totals. The gain from the ML reader was in starting without a reference. Use a clean empty photo for busy surfaces.

All three wrong totals came from missing dice on maps or mousepads. Among matched dice, each mode guessed three types incorrectly and made zero value errors given the correct type. Accepted matched reads were correct on 62/62 and 71/71. In the [first map example](out/evaluations/locator/index.html) both automatic reads were right, yet four dice were missing and the total was 6 instead of 23. On a separate 4K fixture with 100-pixel demo boxes, the coarse pass found 0/6 and the detail pass recovered 4/6. Check the count.

### CPU and live behavior

On Windows x64, Ryzen 7 5800, Windows ML CPU, the automatic pass took 13.1 ms median and 22.6 ms p95 for detection across 580 frames. Full reads took 29.9 and 74.8 ms. With a reference those pairs were 23.4/28.7 and 39.1/88.1 ms. The first detections took 48.3 and 49.2 ms after loading. These measures exclude startup, file decoding and display. Python and Windows ML input tensors matched exactly on three photos and renders. Peak output difference was under 0.000015.

The installed checker replayed 276 frames from the [annotated 4K recording](#camera-checks). From the four settled timestamps it took 815, 533, 544 and 920 ms to show 35, 6, 32 and a withheld total. No clipped interval produced a total. Each held decision kept its boxes and selected frame without repeating predictions. Replay excludes camera driver and screen latency.

Both the installed build and a fresh source export passed 244 checks and extraction tests. On the 171 mat frames and 30 patterned frames without a reference and the 30 patterned frames with a reference, all decisions and predictions matched the original ML experiment. Physical camera trials and a clean offline machine test are pending.

Five fresh processes per build read the six-die sample, wrote a result and exited. From the app directory the command was `DiceReader.exe --auto-read sample/mixed.png OUTPUT.json` with a new destination each time. The original ML build took 422 ms on its first run and 343 ms median. The previous reader took 299 and 303 ms. These include model loading, with Windows file caching enabled. Neither command opens the webcam.

### Reproduce the detector comparison

Run from the workspace root with the developer dependencies, Studio archive, pinned `locator.onnx`, training data and [new renders](../blender-dice/README.md#detector-scenes). Choose unused output paths. For a normal build use [the two release inputs](../README.md#build-from-git) and skip training. The historical comparison used the previous detector before its removal. Stored replay recipes preserve the commands and hashes. The locator workflow uses the five original training batches (1,903 frames, 2,724 boxes) and adds 240 printed frames for 2,143 images and 3,468 boxes. The loader checks each paint mask against its die boxes. Training shared zero roll IDs, pair IDs or file hashes with the 580 replay frames. No camera session was eligible for the mixed-data experiment. Only fully reviewed training sessions with a specific set ID may be added via `train_locator.py --session`.

```powershell
Push-Location dice-reader
python learning/run_training.py --workflow locator objects prints --run
Pop-Location
$d = 'dice-reader/out/evaluations/locator'
$model = 'dice-reader/out/checkpoints/locator/prints/step-4800.onnx'
python dice-reader/release/build_capture.py
python dice-reader/evaluation/check_locator.py ($model -replace 'onnx$','npz') render-review/locator-dev/trays/map_001.png render-review/studio-guard-dev/trays/dev_flecks_control_010.png dice-reader/out/evaluations/capture/motion-video-01/frame3218.png
$eval = 'dice-reader/evaluation/evaluate_locator.py'
python $eval supplied "$d/supplied"
$suites = '--suite','studio-guard-dev','--suite','studio-dev','--suite','studio-dev-camera','--suite','locator-dev','--suite','studio-close/dev/tight','--suite','studio-close/dev/contact','--suite','studio-close/dev/challenge','--suite','locator-check'
python $eval installed "$d/frozen" @suites
python $eval installed "$d/frozen-ref" @suites --reference
python dice-reader/evaluation/locator_gallery.py render-review/locator-check "$d/frozen" "$d/frozen-ref" "$d/index.html"
$clip = "$HOME/Pictures/Camera Roll/WIN_20261230_21_00_36_Pro.mp4"
python dice-reader/evaluation/replay_video.py $clip "$d/default-video.jsonl"
python $eval installed "$d/default" --suite locator-check --suite studio-guard-dev
python $eval installed "$d/default-ref" --suite locator-check --reference
```

The selected detector SHA-256 is `466ab14fc14635038dc3002dfeda51a176395963e13c47ebd7af26f97dfa8037`. Training manifests and recipes live beside the checkpoints. Replay directories contain the invocation and hashes, input pairs, raw detections and summaries by surface, size, count and type. See [automatic](out/evaluations/locator/frozen/summary.json) and [reference](out/evaluations/locator/frozen-ref/summary.json) breakdowns. The optional `occlusion` stage uses the extra close-dice training batch.

## Capture

The checkout writes snapshots under `local-data/captures/`. See the [review loop](../docs/guides/review-loop.md) and [architecture map](../docs/architecture/index.html). A portable copy still uses the Windows profile. Camera preferences and calibration stay in place.

### Session and review checks

On Windows x64, an isolated source copy built with `python dice-reader/release/build_capture.py` passed 231 Capture checks and the extracted package checks. The [session fixtures](checks/capture/CollectionChecks.cs) cover conflicts between groups, older labels, camera controls and skipped boxes. The tests used simulated controls and generated or bundled images. They cannot establish which settings a physical camera reports.

From `dice-reader/learning/`, `python -B -m unittest test_capture_loop test_prepare_captures test_review_captures` passed 37 tests with temporary records. They include a stale split file, physical IDs after an agent changes box order, explicit draft approval and exclusion of incomplete rolls from scoring and raw exports.

### Camera checks

One 27.57 s BRIO recording served as development data. We marked 26 intervals before scoring, including hands entering, releases, shadows, three clipped layouts, removals and two partial repositionings. The reader had no expected count, empty reference or labels. The [timed check](checks/capture/VideoReplay.cs) on Windows x64, Ryzen 7 5800, used 276 samples of the 3840 × 2160 video. The observations below are related views of one session. Only numbered d6, d12 and d20 dice appear.

| Observed stop | First held result | Delay | Held reading |
|---|---|---|---|
| 3.010 s | 3.820 s | 810 ms | 35 from 3, 13, 11, 2, 6 |
| 9.299 s | 9.829 s | 530 ms | 6 on a single d20 |
| 15.796 s | 16.336 s | 540 ms | 32 from 3, 5, 14, 6, 4 |
| 23.316 s | 24.236 s | 920 ms | 11 and 4 read. One oblique d20 withheld |

The held frames never changed and generated zero further predictions before the next grab or the end. None of the three clipped intervals produced a total. The short right-edge stop produced no decision before repositioning. The installed EXE reproduced all four decisions on the selected PNGs with `--auto-read`. A 50 ms offset, a paired downsample to 1080p and a separately supplied first-frame reference gave the same held outcomes. These times include the preview resize, motion, live model startup and voting. They exclude the webcam driver and display painting. The stop times have roughly one sample of uncertainty. Physical camera validation remains open.

In a preliminary replay of the previous source with a simulated 80 ms work budget the detector proposed 10 regions for one d20, or 22 with an initial reference. No complete layouts settled. Median per-box prediction time across 108 calls was 37.2 ms. In the timed run above it was 13.4 ms across 55 calls. A previous pass on the same clip measured 12.4 ms. Other local CPU tests overlapped part of the final run. The mix of proposals and scheduling changed. The end-to-end improvement also depends on direct detection, fewer votes and moving model calls off the UI thread. A color check recovered weak turquoise and red markings. There was no retraining. See the [replay instructions](README.md#replay-a-camera-recording). The local report and VTT are in `out/evaluations/capture/motion-video-01/` alongside `checked-samples.jsonl`. The MP4 and all derivatives stay outside version control.

### Automatic count on development renders

Single-frame regression on the same Windows CPU, 128 rolls with 488 dice and 12 empty controls per row. The camera variation uses the same underlying rolls. No count, type, box or personal calibration was supplied. Greedy matches use box IoU of at least 0.5. A complete roll needs the right type and value at every location and no missing or extra boxes.

| Input | Matched | Right type | Right type and value before rejection | Correct / accepted matches | Missed / extra | Exact / issued rolls |
|---|---:|---:|---:|---:|---:|---:|
| Earlier studio-dev, no reference | 427 | 424 | 424 | 414 / 414 | 61 / 142 | 34 / 34 |
| Current studio-dev, no reference | 482 | 481 | 481 | 473 / 474 | 6 / 12 | 113 / 113 |
| studio-dev, matching reference, both versions | 488 | 488 | 488 | 482 / 482 | 0 / 0 | 122 / 122 |
| Current studio-dev-camera, no reference | 479 | 477 | 475 | 470 / 470 | 9 / 22 | 107 / 109 |
| Current studio-dev-camera, matching reference | 488 | 488 | 486 | 480 / 480 | 0 / 0 | 120 / 120 |

The two unmatched camera-variation totals had the right type and value lists but failed the location check. No empty control produced a total. Without a reference the earlier reader missed every die on one roll. The current reader always proposed at least one region on the nonempty studio-dev rolls. The first direct detector missed dim red dice, giving 12 incorrect accepted layouts. The revised color mask and reference selection corrected those cases.

On the separate studio-guard-dev challenge, without a reference Capture accepted 5 of 87 negative or empty scenes, including keycaps and a tile. It returned 36 exact rolls out of 84 positive controls and missed all 28 controls on the flecked mat. A supplied reference produced 82 exact controls and 6 false accepts, the same results as the earlier reader with a reference. Use a plain mat. These development inputs were used for iteration.

Run from the repository root with an unused output name. Local input manifests follow `render-review/<suite>/scenes.jsonl` order, one row each without and with the scene's empty file. Each row holds index, frame and empty paths. The scorer uses the installed side only.

```powershell
$app = "dice-reader/out/capture/DiceReader"
$d = "dice-reader/out/evaluations/capture/motion-video-01"
foreach ($suite in "studio-dev","studio-dev-camera","studio-guard-dev") {
    & dice-reader/out/evaluations/capture/CaptureChecks.exe --replay $app $app "$d/$suite.jsonl" "$d/$suite-repeat.jsonl"
}
```

### Camera controls and snapshots

Capture uses a [provisional minimum](README.md#webcam-controls) of 1920 × 1080 at 15 fps and warns about detected boxes under 100 pixels on the shorter side. Tests cover saved low-resolution choices, the delivered dimensions, unknown or low reported rates, a 4K sensor with a small box and removal of the warning on disconnect. These checks use simulated modes.

On Windows with a Ryzen 7 5800, `python dice-reader/evaluation/smoke_capture_trial.py --webcam-profiles` exercised the [training mix and paired replay](../docs/guides/capture-trials.md#train-for-other-webcams). Two updates each for shape, guard and token used a synthetic training cache, one generated d6 and one background patch. The comparison treated the bundled mixed roll and empty tray as tray selections from a 4K sensor. At native detail, simulated 1440p and simulated 1080p, both readers accepted all six dice correctly, returned the exact roll and gave the empty control no total. These were three views of the same two fixtures with automatic count and an empty reference for the positive roll. They provide no estimate of cross-camera accuracy.

Capture checks for persistent changes outside known boxes as well as within them. At 4K the original detector still missed a 48-pixel test square after the lock released. The revised size thresholds now pass it to the classifier. [Generated scenes](checks/capture/CameraScenes.cs) cover a second object, brief movement, glare, exposure drift, noise, corrected misses and stale frames. Very low contrast can still fool both checks. A potential empty reference stays out of its own roll and a correction can invalidate it.

In the [snapshot check](checks/capture/CaptureChecks.cs), a controlled predictor read 3 live and 5 from a later exposure with a changed mark. Space kept the original 3 and its exact photo without another prediction. Shift+Space saved the newer 5 with the live vote recorded separately. The [capture plan](learning/test_capture_plan.py) requests another example after either mistake. Only the saved prediction influences sampling weights.

On a Ryzen 7 5800 running Windows, the fresh export build below measured 60 stationary observations of a generated empty tray at each resolution. Average times were 0.21 ms at 1280 × 720, 0.48 ms at 1920 × 1080 and 2.39 ms at 3840 × 2160. These measurements exclude acquisition, display and inference. The small-object tests use a controlled predictor. They establish motion and detection behavior on those fixtures. [Physical camera checks](../TODO.md#physical-webcam-check) remain open.

### Split and packaging checks

The [review procedure](../docs/guides/review-loop.md) explains split checks, bypassing damaged records, individual set overrides and versioned corrections.

On Windows and a Ryzen 7 5800, a fresh source export plus the recorded Studio ZIP passed `python dice-reader/release/verify_release.py` and `python dice-reader/release/build_capture.py`. The latter staged a new executable, ran 231 Capture checks and verified an extracted copy. Automatic count on the bundled six-die image returned 40. The clear tray returned no total. The incomplete distribution failed as expected with one or all mixed models missing. These checks use local fixtures. They do not establish clean-machine startup or physical webcam performance.

From `dice-reader/`, `python evaluation/audit_splits.py` found no exact nonempty file or roll/family overlap in the recorded synthetic splits. `python learning/prepare_datasets.py audit a b c tip stone print lab dev blind clean dozen --legacy --packed` also passed. The audits cover the prepared inventories. They cannot establish independence of new personal photos or untracked copies.

### Review trial

On this Windows machine, `python dice-reader/learning/capture_loop.py import` copied six 3840 × 2160 camera frames from three sessions. Running `& ".\Review Dice.cmd" --refresh` grouped three repeated views into one of four rolls. A low-effort GPT-6 Luna pass labeled all four. Three went to an independent medium-effort GPT-6.1 Terra check. One reviewer confused a speckled d12 with a d20. The other flagged the top number on a yellow d20. One large rejected region intersected a real die. The proposed correction omitted that region and preserved the saved 18 for human review. No personal approvals or training runs came from this trial. Four rolls cannot establish reviewer accuracy or the cheapest reliable configuration.

The assisted export smoke test used the generated `Loop.capture()` fixture in [test_capture_loop.py](learning/test_capture_loop.py), with one approved d6 and one background box, on the Ryzen 7 5800. From the workspace root, the commands below show the two transient training runs. Here `$cache` denotes the fixture export and `$checkpoints` a fresh temporary folder. Both produced finite checkpoints and ONNX files. The photo fitter also accepted the library arguments from a generated fixture. It recovered the test background color but preferred Trebuchet Bold for a small Arial Bold numeral, so the proposed font still needs visual review. No dev or test split was scored.

~~~powershell
python dice-reader/learning/train_mixed.py shape "$checkpoints/shape" --dataset dice-reader/out/cache/poly/train --photos "$cache/photos" --holdout all --photo-ratio .20 --batch 32 --steps 2 --glyph-ratio 0 --extra-negative "$cache/no-die" --negative-ratio .20
python dice-reader/learning/train_mixed.py token "$checkpoints/token" --dataset dice-reader/out/cache/poly/train --photos "$cache/photos" --holdout all --photo-ratio .20 --batch 32 --steps 2 --glyph-ratio 0
~~~

### Paired trial

The [trial launcher](../docs/guides/capture-trials.md) compares a temporary reader with the installed one. On Windows with a Ryzen 7 5800, run `python dice-reader/evaluation/smoke_capture_trial.py --report dice-reader/out/evaluations/trials/demo-synthetic` after building Capture. Use a new folder to preserve the [synthetic comparison](out/evaluations/trials/demo-synthetic/index.html). Two updates each for shape, guard and token used the existing synthetic training cache, a generated d6 patch and one background patch. The largest Windows ML output difference from the export checks was below 0.000012. Each reader accepted six of six dice correctly on one familiar synthetic roll and sent no total on one empty tray. The roll used its saved empty reference and automatic count. This verifies the training and replay path only. No personal rolls were approved, trained on or scored. Physical identity suggestions and error weighting still need real comparisons.

The extended exercise `python dice-reader/evaluation/smoke_capture_trial.py --pairs` also ran three weighted and uniform pairs with two updates per model. All six candidates read the demo roll and empty control correctly. Only one positive and one negative patch were available, so this checks the comparison machinery and gives no evidence favoring either sampler.

### D4 checkpoint selection

The Capture checker now runs the full recognition path on development crops with supplied body boxes. It estimates mark positions, chooses a size branch and combines the model votes. From `dice-reader/` on the same CPU, use an unused output directory.

~~~powershell
$dir = "out/checkpoints/trials/d4-smoke-"+[Guid]::NewGuid().ToString("N")
python learning/train_d4_arms.py "$dir/arms" --datasets out/cache/poly/train out/cache/studio/a-sensor --dev out/cache/poly/dev --steps 2 --report 1 --start out/checkpoints/studio/arms3.npz
python learning/train_d4_arms.py "$dir/small" --datasets out/cache/poly/train out/cache/studio/a-sensor --dev out/cache/poly/dev --steps 2 --report 1 --start out/checkpoints/studio/arms3.npz --webcam
~~~

Both trials sampled 360 synthetic train crops and 480 sensor variants. The normal branch took 72 of 72 development crops, accepted 71 correctly and withheld one. With simulated webcam resizing, 25 of those 72 crops reached the small branch. It accepted 22 correctly and withheld three. Both updates tied on each branch, so the earlier checkpoint remained selected. The `.selection.jsonl` files include companion model hashes and the routed counts. This checks selection on paired synthetic examples with supplied boxes. No release weights changed.

### Reader checks

[Capture](README.md) now estimates the dice count, watches for new throws and opens label review inside the reader. The models and the original Studio app are unchanged. The window requests the first camera on startup. A [missing camera](out/evaluations/capture/no-camera.png) leaves the preview blank and offers a retry. See the [optional demo](out/evaluations/capture/main.png) and [label editor](out/evaluations/capture/labels.png).

From the repository root, `python dice-reader/release/build_capture.py` built the Windows executable and passed 140 [Capture checks](checks/capture/CaptureChecks.cs) on the Ryzen 7 5800. The tests simulated a delayed camera lookup returning no devices, then explicitly opened the bundled synthetic mixed sample with the installed models. They covered a start with dice already visible, a clear tray, a repeat throw at the same positions, keyboard review, stale frames and simulated shake.

**No die** or **N** records a [rejected region](out/evaluations/capture/no-die.png) separately from skipped boxes and unreadable dice. The checks covered mixed and all-rejected rolls, undo, repeated review and a drawn background box. The original machine decisions remain available for comparison.

`python -B -m unittest discover -s dice-reader/learning` passed 51 tests. The [optional negative export](../docs/guides/physical-rolls.md#training-the-type-classifier-on-false-detections) was also checked with a generated camera fixture and two shape training updates using `out/cache/poly/train`, `--extra-negative`, `--negative-ratio 0.25 --batch 16 --steps 2`. A temporary ONNX model exported successfully. This checks compatibility only. No camera photos or installed weights were changed.

On the bundled mixed sample the automatic reader found all six dice and returned 40 without a supplied count or clear reference. The test deliberately changed a 3 to a 5. The displayed total stayed at 42 during repeated stationary frames and Space reopened the correction. After a clear frame sequence and the original throw, the total returned to 40.

This is a regression check on one familiar roll. Automatic counting can miss a die and still present a partial total. The earlier Studio measurements below used a supplied count and a reference. They do not measure this new workflow. Windows camera enumeration failed in the test environment, so [physical checks](../TODO.md) remain open.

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
