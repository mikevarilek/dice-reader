# Reader status · 2027-01-01

## Recording and replay

[Capture records silent MP4 clips](README.md#record-a-test-video) with Windows Media Foundation. The app and Capture checker exclude Roll Lab. The frozen Studio archive still contains its original simulator. On Windows 11 x64 with a Ryzen 7 5800, `python -B dice-reader/release/build_capture.py` passed 299 checks, including 15 and 60 fps camera inputs. The previous 10 fps build also passed 294 checks from a fresh export. The extracted package passed its startup and model tests. The original Studio archive passed `python -B dice-reader/release/verify_release.py`.

The simulated camera recorded the bundled six-die image, an empty tray and the same six dice again. The [30 fps test clip](out/evaluations/recording-30/run1/roll.mp4) retained 111 of 111 frames at 1200 × 800 and an F8 marker at 1.167 seconds. Replay gave 40, empty, 40 for all 111 frames and again for just the 37 frames sampled by the live reader.

Two six-second tests supplied 180 full 3840 × 2160 frames at 30 fps with recognition running on a separate 100 ms cycle. Both wrote 180 frames with zero encoder skips. The first used scaled demo images. The second used the first 180 decoded frames from the development camera recording, paced at 30 fps for the test. The local commands were `python -B dice-reader/out/evaluations/recording-30/probe.py` and `python -B dice-reader/out/evaluations/recording-30/moving.py`. These probes bypassed the physical driver and live display. Sustained 4K webcam performance remains unmeasured.

To repeat the simulated camera check from the repository root, use new output names.

~~~powershell
Push-Location dice-reader
./out/evaluations/capture/CaptureChecks.exe capture (Resolve-Path out/capture/DiceReader).Path out/evaluations/recording-30/run1
Pop-Location
python -B dice-reader/evaluation/replay_video.py dice-reader/out/evaluations/recording-30/run1 dice-reader/out/evaluations/recording-30/full.jsonl --diagnostics
python -B dice-reader/evaluation/replay_video.py dice-reader/out/evaluations/recording-30/run1 dice-reader/out/evaluations/recording-30/sampled.jsonl --reader-samples
~~~

## Local diagnostics

[Press F8 to flag a problem](README.md#investigate-a-bad-reading) in the live reader. The Windows 11 x64 build on a Ryzen 7 5800 passed 281 Capture checks with `python -B dice-reader/release/build_capture.py`. The tests exercised rotation, a blocked log directory, flags, correction events and links from quick saves to the original predictions. A simulated camera test recorded one missing frame in three polls, a 450 ms polling gap and a maximum acquisition time of 12 ms.

On the [4K development recording](#camera-checks), automatic replay logged 30 inference passes and ten decisions across 276 samples, with no reported drops. The three scored totals appeared 819, 538 and 531 ms after the annotated stops. Five other reviewed intervals had no false totals. Peak replay lag was 16.6 ms. The log showed two edge warnings and one unclear numeral. This replay skips the physical webcam driver and cannot measure its delivery rate or establish independent accuracy.

Run from the repository root with a fresh output path. The reviewed intervals and recording are local.

~~~powershell
$clip = "$HOME/Pictures/Camera Roll/WIN_20261230_21_00_36_Pro.mp4"
$out = "dice-reader/out/evaluations/diagnostic-checks/camera-v1.jsonl"
python -B dice-reader/evaluation/replay_video.py $clip $out --diagnostics --events .local/epoch-events.json
python -B dice-reader/evaluation/reader_diagnostics.py --folder "$out.diagnostics"
~~~

## Capture training loop

[Verification](learning/trial_lineage.py) reads the saved assignments. The [roll tests](learning/test_roll_pool.py) check that a trial with four ancestors reads one approval inventory, leaves pending reviews and files untouched, and rejects a stale ancestor. The [session tests](learning/test_epoch_loop.py) also check older collections for conflicting assignments without saving changes.

The [epoch trial](../docs/guides/capture-trials.md) assigns groups persistently and requires blind verification of first photos. It adapts the detector, shape, guard and token models when their inputs qualify. With Windows 11 x64, Ryzen 7 5800, NumPy and Windows ML, `python -B dice-reader/evaluation/smoke_capture_trial.py --epochs` exercised 4,173 detector targets, 5,402 shape and guard examples each and 5,401 token examples in one epoch. Camera records were temporary fixtures. The installed and candidate readers each got the bundled mixed roll right (1/1) and displayed no total on the empty control (0/1 false totals). The preview passed 266 Capture checks and extraction checks. Its four checkpoints loaded as the next trial's starting point. The same test also exercised restoring the previous build in isolation.

**The temporary candidate lost a total on the 4K recording.** With `--early-stop --webcam-profiles --video "$clip" --events .local/epoch-events.json` added to the command above, the trial selected epoch 1 after three passes. The [recording below](#camera-checks) provided 276 observations per build on the same CPU. The installed reader gave the expected totals at 3/3 readable stops. The preview gave 2/3. At 3.010 s both showed 3, 13, 11, 2 and 6. The preview displayed Check dice and withheld 35. At 9.299 s and 15.796 s both gave 6 and 32. Neither build changed a held reading within the eight annotated intervals or sent a total on any of the three clipped rolls. Median model times per box were 13.5 ms installed and 12.4 ms preview, 55 calls each. These related views of one development session cannot establish a speed or accuracy improvement. No candidate was installed. Physical testing remains open.

## ML detection

The [matched trial](../docs/guides/capture-trials.md#train-with-matched-dice-and-whole-trays) can adapt a separate detector to approved frames and new renders. Run `python dice-reader/evaluation/smoke_capture_trial.py --epochs` from the root to exercise training, Windows ML checks and paired replay on generated examples. This workflow check provides no physical accuracy estimate. The installed detector remains synthetic-only.

[Run Capture](out/capture/DiceReader/DiceReader.exe) · [Compare detections](out/evaluations/locator/index.html) · [Remaining work](../TODO.md#detection-improvements)

**Check the count on busy surfaces.** On 24 new synthetic rolls, Capture read 14 exactly, withheld seven totals and gave three wrong totals because it missed dice. With a matching empty photo it read 17 rolls exactly and withheld the rest. We have yet to measure accuracy on an independent set of physical mixed rolls.

Capture requires `locator.onnx` for automatic reads, photos, manual retries and video replay. A missing or altered detector stops the app. The [build](../README.md#build-from-git) verifies its SHA-256 before installation.

[DieLocator](capture/recognition/DieLocator.cs) packs three scaled views into a 640 × 384 RGB image. Every eight pixels the network scores a 64-pixel neighborhood, estimates a box and scores whether the object looks like a die. The reader merges duplicates, checks nearby edges, and can repeat the scan on overlapping tiles of a 960 × 544 view for small candidates. It also uses changed regions to recover missed boxes when at least 60% of a sampled reference matches. This heuristic can accept a contaminated reference. This comparison kept the twelve reading models fixed. Capture also checks borderline d6 crops with the existing background classifier at additional scales.

### Paired development results

For an exact roll, Capture must accept the right type and value for every die with no extra boxes. We match each detection to at most one labeled die. The overlap must cover at least half the combined area of the two boxes. The supplied-box column bypasses detection. No count was supplied to the other runs. Camera variants share source rolls with Studio development.

| Synthetic scenes | Previous | ML | Previous + empty | ML + empty | Supplied boxes |
|---|---:|---:|---:|---:|---:|
| Flecked mat | 0/28 | 27/28 | 28/28 | 27/28 | 28/28 |
| Woven fabric | 27/28 | 27/28 | 28/28 | 27/28 | 27/28 |
| Embossed leather | 9/28 | 27/28 | 26/28 | 26/28 | 28/28 |
| Studio development | 113/128 | 117/128 | 122/128 | 122/128 | 122/128 |
| Paired camera variations | 107/128 | 119/128 | 120/128 | 120/128 | 120/128 |

Capture withheld every remaining positive roll in this table. It gave false totals on 4/87 empty or lookalike controls without a reference and 6/87 with one. The previous build gave 5/87 and 6/87. Across all 171 mat scenes the ML reader found all 84 dice but proposed 51 extras without a reference, including objects ultimately rejected. On the first printed development batch the ML reader read 5/12 rolls exactly, or 6/12 with a reference. For close pairs it read 23/36 exactly without a reference and 25/36 with one. For touching pairs it read 10/12 both ways. Both configurations gave **four unsafe totals on 24 deliberately incomplete scenes**. An experimental obstruction classifier reduced exact reads on the Studio development set to 102/128 without a reference. We left it out.

### Fresh synthetic follow-up

We fixed the settings before opening the 30 scenes in `locator-check`. The six artwork families were familiar, with different seeds, layouts and finishes. These examples are now regression inputs. Both runs withheld totals on all six empty scenes.

| Mode | Exact | Wrong total | Withheld | Matched dice | Extra boxes | False empty |
|---|---:|---:|---:|---:|---:|---:|
| Current image | 14/24 | 3/24 | 7/24 | 70/84 | 4 | 1/24 |
| Matching empty photo | 17/24 | 0/24 | 7/24 | 82/84 | 4 | 0/24 |

On these same scenes the previous locator withheld all 24 totals without calibration and matched 0/84 dice. With an empty photo it matched all 84 dice and gave 17 exact rolls, seven withheld and zero wrong totals. The gain from the ML reader was in starting without a reference. Use a clean empty photo for busy surfaces.

All three wrong totals came from missing dice on maps or mousepads. Among matched dice, each mode guessed three types incorrectly and made zero value errors given the correct type. Accepted matched reads were correct on 62/62 and 71/71. In the [first map example](out/evaluations/locator/index.html) both automatic reads were right, yet four dice were missing and the total was 6 instead of 23. On a separate 4K fixture with 100-pixel demo boxes, the coarse pass found 0/6 and the detail pass recovered 4/6. Check the count.

### CPU and live behavior

We timed 580 frames on a Ryzen 7 5800 running Windows ML on the CPU under Windows x64. The full reading includes detection. The 95th percentile shows the time within which 95% of frames finished.

| Input | Detection median | Detection 95th percentile | Full reading median | Full reading 95th percentile |
|---|---:|---:|---:|---:|
| Current image only | 13.1 ms | 22.6 ms | 29.9 ms | 74.8 ms |
| With an empty photo | 23.4 ms | 28.7 ms | 39.1 ms | 88.1 ms |

The first detections after loading took 48.3 ms and 49.2 ms respectively. The timings exclude startup, file decoding and display. On three test images Python and Windows ML prepared identical input pixels. Their largest output difference was below 0.000015.

The [4K replay](#camera-checks) measures the delay from a stationary roll to a held reading, including motion checks and voting.

Both the installed build and a fresh source export passed 244 checks and extraction tests. All 231 replays matched the original ML experiment. We checked 171 mat frames and 30 patterned frames without a reference, then the same 30 patterned frames with a reference. Physical camera trials and a clean offline machine test are pending.

Five fresh processes per build read the six-die sample, wrote a result and exited. From the app directory the command was `DiceReader.exe --auto-read sample/mixed.png OUTPUT.json` with a new destination each time. The original ML build took 422 ms on its first run and 343 ms median. The previous reader took 299 and 303 ms. These include model loading, with Windows file caching enabled. Neither command opens the webcam.

### Training and reproduction

See [train the Capture detector](../docs/guides/train-reader.md#train-the-capture-detector) and [generate the printed backgrounds](../blender-dice/README.md#detector-scenes). The selected model used 1,903 images with 2,724 boxes from five training batches, then 240 additional printed scenes. The combined inventory contains 2,143 images and 3,468 boxes. All were synthetic. No camera session qualified for the mixed-data experiment.

Training shared no roll IDs, pair IDs or exact file hashes with the 580 replay frames. The same artwork families occur on both sides. [Automatic results](out/evaluations/locator/frozen/summary.json) and [results with an empty reference](out/evaluations/locator/frozen-ref/summary.json) break down errors by surface, size, count and type. The recipe and raw detections sit beside each summary. The SHA-256 of the selected detector is `466ab14fc14635038dc3002dfeda51a176395963e13c47ebd7af26f97dfa8037`.

Run the following from the repository root with the [prepared scenes](../docs/guides/train-reader.md#check-the-detector). The first two commands after setup cover the 580 frames in the timing table. The rest repeat the recording and installation checks. Set `$clip` to your local copy of the recording. Each run needs new output paths.

```powershell
$d = 'dice-reader/out/evaluations/locator/run-' + [guid]::NewGuid().ToString('N')
$eval = 'dice-reader/evaluation/evaluate_locator.py'
$clip = "$HOME/Pictures/Camera Roll/WIN_20261230_21_00_36_Pro.mp4"
$suites = '--suite','studio-guard-dev','--suite','studio-dev','--suite','studio-dev-camera','--suite','locator-dev','--suite','studio-close/dev/tight','--suite','studio-close/dev/contact','--suite','studio-close/dev/challenge','--suite','locator-check'
python $eval installed "$d/automatic" @suites
python $eval installed "$d/reference" @suites --reference
python dice-reader/evaluation/replay_video.py $clip "$d/default-video.jsonl"
python $eval installed "$d/default" --suite locator-check --suite studio-guard-dev
python $eval installed "$d/default-ref" --suite locator-check --reference
```

## Capture

### Edge warnings and Shift+Space

The [locator](capture/recognition/DieLocator.cs) checks whether a detected box reaches the border or a model proposal supports a clipped outline. A stray outline alone no longer triggers an edge warning. [Shift+Space](README.md#collect-camera-photos) lets you confirm readable dice when the total is withheld. The saved prediction retains the warning and the missing total.

On Windows x64 with a Ryzen 7 5800, the [installed reader checks](out/evaluations/edge-2c9671e/build1.log) passed 313 checks. We replayed 25 saved 4K photos from one development session with the same 13 models before and after the change. Every box and individual reading stayed the same. The reader showed 17 totals instead of 10. All seven additional totals matched the saved labels. Both versions showed 20 on one roll labeled 32. These photos helped develop the change and do not measure independent accuracy.

From the checkout root, run the following with the local [input list](out/evaluations/edge-2c9671e/inputs.jsonl) and an unused output filename. The list points to the original camera folders and may need updating after processing. Compare [earlier](out/evaluations/edge-2c9671e/before.jsonl) and [installed](out/evaluations/edge-2c9671e/installed.jsonl) results. The [4K video replay](out/evaluations/edge-2c9671e/retest.replay.json) still withheld the total when a fifth die was clipped.

~~~powershell
.\dice-reader\out\evaluations\capture\CaptureChecks.exe --locator dice-reader/out/capture/DiceReader installed dice-reader/out/evaluations/edge-2c9671e/inputs.jsonl dice-reader/out/evaluations/edge-2c9671e/repeat.jsonl
~~~

### Session and review checks

The [session checks](checks/capture/CollectionChecks.cs) cover conflicting assignments, older labels, simulated camera controls and skipped boxes. The [review tests](learning/test_capture_loop.py) exercise split changes, physical IDs after box reordering, draft approval and exclusion of incomplete rolls from scoring and exports. See [review and recovery](../docs/guides/review-loop.md).

### Camera checks

One 27.57 s BRIO recording served as development data. We marked 26 intervals before scoring, including hands entering, releases, shadows, three clipped layouts, removals and two partial repositionings. The reader had no expected count, empty reference or labels. The [timed check](checks/capture/VideoReplay.cs) on Windows x64, Ryzen 7 5800, used 276 samples of the 3840 × 2160 video. The observations below are related views of one session. Only numbered d6, d12 and d20 dice appear.

| Observed stop | First held result | Delay | Held reading |
|---|---|---|---|
| 3.010 s | 3.825 s | 815 ms | 35 from 3, 13, 11, 2, 6 |
| 9.299 s | 9.832 s | 533 ms | 6 on a single d20 |
| 15.796 s | 16.340 s | 544 ms | 32 from 3, 5, 14, 6, 4 |
| 23.316 s | 24.236 s | 920 ms | 11 and 4 read. One oblique d20 withheld |

The [installed replay](out/evaluations/locator/default-video.jsonl) kept each held photo and its boxes unchanged without further predictions until movement. None of the three clipped intervals produced a total. Median prediction time was 13.5 ms per box across 50 calls. Timing includes resizing, motion checks, model startup during replay and voting. It excludes camera driver and display time. Each observed stop has about one sample of uncertainty.

See [replay instructions](README.md#replay-a-camera-recording). The original report, interval captions and checked frames are under `out/evaluations/capture/motion-video-01/`. The recording and derivatives stay outside Git.

### Automatic count on development renders

The [paired results](#paired-development-results) compare the same rolls before and after the detector change. On all 28 flecked single-die scenes the previous detector drew one box covering the frame. It rejected that box at the 55% area limit before classification. Supplying the correct boxes recovered all 28. The ML detector read 27 of those rolls exactly without a reference.

The earlier camera simulation produced two totals with the right list of types and values but the wrong locations. We count both as errors. The original comparison logs and commands under `out/evaluations/locator/` refer to the detector used at the time.

### Angle guides

[Capture](README.md#angle-guides) draws optional circles and approximate die angles in the preview. [Geometry checks](checks/capture/AngleChecks.cs) cover 90° diagonal and horizontal fields of view, proportional width and height measurements, invalid metadata, the optical center, selected tray offsets, letterboxing and the same projection at 1080p and 4K. [Camera setup](capture/camera/CameraLens.cs) prefers calibration from a frame or the selected format. It can also read the driver’s current diagonal field of view or 35 mm equivalent focal lengths. Tests use simulated responses, including delayed calibration, malformed data and unavailable controls. The demo checks automatic setup, both manual methods and the shortcut. Changing the overlay preserves the photo and prediction. [Snapshot tests](checks/capture/AngleChecks.cs) cover hidden rings, a measured override, a cropped tray, a corrected box and a held exposure with different optics from the preview. [Review tests](learning/test_capture_loop.py) check corrected angles through export, missing calibration and older approvals. The physical webcam and the estimates on a mounted camera still need testing.

### Camera controls and snapshots

Capture uses a [provisional minimum](README.md#webcam-controls) of 1920 × 1080 at 15 fps and warns about detected boxes under 100 pixels on the shorter side. Tests cover saved low-resolution choices, the delivered dimensions, unknown or low reported rates, a 4K sensor with a small box and removal of the warning on disconnect. These checks use simulated modes.

On Windows with a Ryzen 7 5800, `python dice-reader/evaluation/smoke_capture_trial.py --webcam-profiles` exercised the [training mix and paired replay](../docs/guides/capture-trials.md#train-for-other-webcams). Two updates each for shape, guard and token used a synthetic training cache, one generated d6 and one background patch. The comparison treated the bundled mixed roll and empty tray as tray selections from a 4K sensor. At native detail, simulated 1440p and simulated 1080p, both readers accepted all six dice correctly, returned the exact roll and gave the empty control no total. These were three views of the same two fixtures with automatic count and an empty reference for the positive roll. They provide no estimate of cross-camera accuracy.

Capture checks for persistent changes outside known boxes as well as within them. The 4K test with a 48-pixel square checks the edge and motion logic with a controlled predictor. It cannot establish whether the ML detector will find a real die that small. [Generated scenes](checks/capture/CameraScenes.cs) cover a second object, brief movement, glare, exposure drift, noise, corrected misses and stale frames. Very low contrast can still fool both checks. A potential empty reference stays out of its own roll and a correction can invalidate it.

The [snapshot check](checks/capture/CaptureChecks.cs) read 3 live and 5 on a later exposure. **Shift+Space** saved the original 3 and its exact pixels once without opening the editor. **Space** opened that same exposure. **Ctrl+Space** requests a fresh exposure. The editor keeps the photo in memory until Save. The checks confirm that discarding a fresh photo or a reopened roll creates no capture folder and leaves earlier saves intact.

[Physical camera checks](../TODO.md#physical-webcam-check) remain open.

### Automatic capture and trial splits

On Windows 11 x64 with a Ryzen 7 5800 CPU, `python -B dice-reader/release/build_capture.py` passed 272 checks including simulated camera input and package startup. The [roll checks](learning/test_roll_pool.py) assigned 17 of 20 generated throws to training and three to validation in one session. Reusing the same set and artwork did not alter the split.

`python -B dice-reader/evaluation/smoke_capture_trial.py --roll-pool` ran one epoch with the local synthetic corpus and one generated camera record, using a different roll in the same session for validation. The candidate read all six dice on that bundled validation frame. This verifies integration only. Live Shift+Space timing and independent reviewer accuracy still need real-world checks.

### Split and packaging checks

On Windows x64 with a Ryzen 7 5800, `python dice-reader/release/build_capture.py` passed the [Capture checks](checks/capture/CaptureChecks.cs) with both required inputs. The extracted sample returned 40 for six dice and no total for an empty tray. Missing or changed detector files stopped the reader. `python dice-reader/release/verify_release.py` verified the original Studio package separately.

From `dice-reader/`, `python evaluation/audit_splits.py` found no exact nonempty file or roll/family overlap in the recorded synthetic splits. `python learning/prepare_datasets.py audit a b c tip stone print lab dev blind clean dozen --legacy --packed` also passed. The audits cover the prepared inventories. They cannot establish independence of new personal photos or untracked copies.

### Capture intake

[Capture intake](../docs/guides/review-loop.md#process-new-captures) distinguishes automated acceptance from human decisions. The [intake checks](learning/test_capture_intake.py) exercise appearance suggestions, duplicate checks, skipped work, orientation cues and legacy reservations. Only training views supply Blender references. See the [synthetic library](../render-review/library.html) for rendered examples.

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

The [camera startup checks](checks/capture/CaptureChecks.cs) simulate a delayed device lookup and a missing camera. The window offers a retry. See the [demo](out/evaluations/capture/main.png) and [label editor](out/evaluations/capture/labels.png).

**No die** or **N** records a [rejected region](out/evaluations/capture/no-die.png) separately from skipped boxes and unreadable dice. The checks covered mixed and all-rejected rolls, undo, repeated review and a drawn background box. The original machine decisions remain available for comparison.

The [optional negative export](../docs/guides/physical-rolls.md#training-the-type-classifier-on-false-detections) was also checked with a generated camera fixture and two shape training updates using `out/cache/poly/train`, `--extra-negative`, `--negative-ratio 0.25 --batch 16 --steps 2`. A temporary ONNX model exported successfully. This checks compatibility only. No camera photos or installed weights were changed.

On the bundled mixed sample the automatic reader found all six dice and returned 40 without a supplied count or clear reference. The test deliberately changed a 3 to a 5. The displayed total stayed at 42 during repeated stationary frames and Space reopened the correction. After a clear frame sequence and the original throw, the total returned to 40.

This checks review behavior on a familiar roll. Both examples below use the supplied-count interface and a matching reference.

### Decorated cube replay

The supplied-count reader returned the correct six types, values and total of 34 on [the revised development scene](../render-review/amber-mixed/trays/carbon_tray_000.png). See [the saved output](../render-review/amber-mixed/capture-read.json). The earlier render below had one rejection. Both runs used the same values, horizontal positions, orientations, lighting and camera. Bevels, print size, engraving and color changed together. This single synthetic example cannot isolate the cause or predict physical performance.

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

The [archived Studio results](STUDIO.md) used a supplied count and empty reference. Keep those numbers separate from automatic Capture results. [Open work](../TODO.md) covers physical camera checks and fresh test sets.
