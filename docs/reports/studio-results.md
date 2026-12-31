# Dice Reader Studio · Windows CPU results

[Reader guide](../guides/studio-desktop.md) · [ZIP](../../dice-reader/out/releases/DiceReader-Studio-win-x64.zip) · [Before and after](../../render-review/studio-results.html) · [Each result](../../render-review/studio-values.md) · [Training](../guides/train-reader.md)

Studio read **175 of 201 synthetic mixed rolls completely correctly**. The first Windows preview read 68 of the same rolls correctly. Both applications received an empty reference, an occupied tray and the expected count. The camera was near overhead. The reader had to find the dice, identify each type and read each number.

[Capture](../../dice-reader/STATUS.md#ml-detection) uses a different detector, estimates the count and can start without an empty photo. Its results are reported separately.

**Studio’s mixed-roll tests used renders.** The only real examples in this study were previously examined photographs of individual numbered d6s. All images of d4, d8, d10, d12 and d20 dice in the study were synthetic. The render engine, family of meshes, conventions and setup assumptions are shared between training and testing. A successful render test cannot tell us the chance of reading an unfamiliar physical set.

![Mixed roll from a full Blender scene](../../render-review/studio-blind/trays/onyx_tray_0075.png)

[Inspect this ten-die roll](../../render-review/studio-results.html#batch=blind&file=onyx_tray_0075.png&view=after). The first preview withheld the answer. Studio located all ten, read them correctly and returned 67.

Jump to [roll comparisons](#the-same-inputs-through-both-zips), [additional tests](#additional-tests), [performance](#performance-and-stability) or [reproduction commands](#developer-reproduction).

## What changed

**Images.** [Studio capture](../guides/render-training-data.md) adds separated settled rolls, matching sets, repeated types, resin with internal foil, painted recesses, marbling, metal, real material scans, perspective, defocus and varied light. An additional camera simulation changes detail, exposure, white balance, noise, blur and compression. The empty frame and occupied frame can differ. See the [render guide](../../render-review/studio-guide/index.html) and [artwork checks](renderer-experiments.md).

The [geometry catalog](../../blender-dice/GEOMETRY.md) defines the shapes, numbered faces, reading directions and resting poses. Each d4 has three copies of the result at the raised tip. The d10 uses kite faces and its printed 0 scores 10. A wide-font check caught an underline too short to distinguish some 6s and 9s. The finished artwork was rechecked after the underline was extended. Camera projection, the first visible surface at a pixel and known-font comparisons check different things. Seeing the correct inscription in a mesh does not establish that a reader will recognize it.

**Detection.** The [foreground detector](tray-detection.md) compares each pixel with what the reference color would look like at the new brightness. This helps separate cast shadows on wood from material changes. Additional checks handle dim backgrounds, fragments of one body, narrowly spaced dice, small shifts and bright reflections. The count cannot force an extra box into existence.

**Learning.** The [training runs](../guides/train-reader.md) added 14,968 individual renders and 2,100 dice from 600 training rolls to earlier synthetic data. They also added 624 non-dice and 624 matched dice for rejection training. Only the shape and primary numeral models in mixed mode used the 240 real d6 photos. Different models inspect the outline, local facets, size, numeral and the three-way pattern at a d4 tip. An upright reader can weigh in on ambiguous print. [Decision logic](../../dice-reader/desktop/FaceReader.cs) checks agreement and strong conflicts. These are correlated views of the same pixels, so multiple models can confidently make the same mistake.

**Windows app.** The [Roll lab](../guides/roll-lab.md) runs the actual mixed reader on synthetic compositions and compares every detected location and reading with its answer. A camera timer can yield between dice while processing a large roll. The reader checks for movement before displaying a completed decision. The default lock freezes the matching frame and stops further polling. The archive contains 25 files, including eleven mixed-mode ONNX models, the separate numbered cube model and the local demo assets. The twelve models occupy 8,336,828 bytes.

## The same inputs through both ZIPs

The [protocol](../guides/evaluate-studio.md) defined the reserved groups and scoring before the comparison. The selected executable, model files and thresholds were frozen before scoring. [Recorded hashes](../../dice-reader/checks/release.sha256) identify the Studio release. [The first ZIP](../../dice-reader/out/releases/DiceReader-win-x64.zip) and [its earlier study](first-mixed-reader.md) remain available. Each replay started a new extracted Windows process per input. The process received only two image paths, a count and an output path. The labels stayed outside the process.

An **exact** result requires a total, one box per actual die, no extras and the right type and value at each location. Boxes are paired one to one by decreasing overlap with intersection over union of at least 0.50. A released sum with any mismatch is **wrong**, including a correct sum with the wrong type. A roll with no total is **withheld** and stays in the denominator. A confident error inside a withheld roll counts in the per-die figures.

| Original synthetic inputs | Rolls | First exact | First wrong | First held | Studio exact | Studio wrong | Studio held |
|---|---:|---:|---:|---:|---:|---:|---:|
| Diverse finishes | 228 | 107 | 4 | 117 | 194 | 0 | 34 |
| Pale finish under diffuse light | 78 | 15 | 0 | 63 | 78 | 0 | 0 |
| **Primary comparison** | **306** | **122** | **4** | **180** | **272** | **0** | **34** |
| Two or more types | 201 | 68 | 1 | 132 | 175 | 0 | 26 |
| All six types present | 24 | 4 | 0 | 20 | 19 | 0 | 5 |
| A type appears more than once | 185 | 59 | 3 | 123 | 159 | 0 | 26 |

Only the first two rows add up to the primary comparison. The last three are overlapping subsets. Of the 306 rolls, 121 were exact for both, 151 became exact, one went from exact to withheld and 33 were exact for neither build. Three of the four first-preview mistakes changed the numeric sum. Neither reader found any dice on the 28 primary empty controls. Zero observed wrong totals for Studio here is compatible with errors on further rolls.

| Number of dice | Trials | First exact | Studio exact | Studio held |
|---|---:|---:|---:|---:|
| 1 | 49 | 34 | 47 | 2 |
| 2 | 49 | 23 | 44 | 5 |
| 3 | 49 | 21 | 44 | 5 |
| 4 | 49 | 17 | 43 | 6 |
| 5 | 49 | 16 | 41 | 8 |
| 6 | 49 | 9 | 43 | 6 |
| 7 | 3 | 1 | 3 | 0 |
| 8 | 3 | 1 | 2 | 1 |
| 9 | 3 | 0 | 2 | 1 |
| 10 | 3 | 0 | 3 | 0 |

There are only three rolls per size above six here. Use the separate repeated-type test for more evidence on larger groups.

### Individual dice on the 306 originals

| Type | Dice | First correct | First wrong | Studio correct | Studio wrong | Studio withheld | Missed |
|---|---:|---:|---:|---:|---:|---:|---:|
| d4 | 188 | 143 | 7 | 186 | 0 | 2 | 0 |
| d6 | 204 | 102 | 0 | 195 | 0 | 9 | 0 |
| d8 | 202 | 125 | 6 | 192 | 0 | 10 | 0 |
| d10 | 163 | 139 | 0 | 156 | 0 | 6 | 1 |
| d12 | 183 | 133 | 0 | 177 | 0 | 6 | 0 |
| d20 | 191 | 172 | 2 | 188 | 0 | 3 | 0 |
| **All** | **1,131** | **814** | **15** | **1,094** | **0** | **36** | **1** |

The first preview produced two extra boxes and Studio produced three. Studio missed one d10. It withheld 20 readings for unclear numerals, 12 for uncertain shape, three as possible non-dice and one for a type and value conflict. Of the 37 missed or withheld labels, 17 were the number 2 in the Sand finish. [See two of these on the same tray](../../render-review/studio-results.html#batch=blind&file=onyx_tray_0010.png&view=after).

Every one of the [60 scoring outcomes](../../render-review/studio-values.md) occurred in at least one exact roll with multiple types. The linked examples are selected successes. The counts beside each example include misses and withheld readings.

## Additional tests

| Study | Rolls | First exact | First wrong | First held | Studio exact | Studio wrong | Studio held |
|---|---:|---:|---:|---:|---:|---:|---:|
| Changed camera pixels on the 228 diverse rolls | 228 | 112 | 9 | 107 | 187 | 1 | 40 |
| One of each type, new surfaces | 48 | 10 | 6 | 32 | 43 | 0 | 5 |
| Two of each type, new surfaces | 48 | 3 | 3 | 42 | 38 | 1 | 9 |

- The simulated camera replay degraded and resampled the same 228 layouts. It had 118 exact, one wrong and 31 withheld results on the subset of 150 mixed rolls. The [incorrect five-die roll](../../render-review/studio-results.html#batch=blindcam&file=wool_tray_0022.png&die=3&view=after) changed from 47 to 53 because a jade d8 showing 1 was read as 7. Studio missed two d8s and produced six extra boxes over the whole replay.
- The separate [six and twelve dice comparison](../../render-review/studio-results.html#batch=dozen) covers four surfaces and 864 actual dice. Studio read 841 correctly, withheld 16, missed five and misread two, with two extra boxes. Both mistakes were on [one tray](../../render-review/studio-results.html#batch=dozen&file=baize_tray_0013.png&die=1&view=after). An upside-down 7 on a red d8 and another on a d12 were both read as 1. This changed 51 to 39. The four empty plates and 21 camera replay controls had no detections.
- A separate post-release [eleven-die demonstration](../../dice-reader/out/evaluations/studio/deployed/after/eleven-report.json) returned 11 exact and one withheld roll in 12 attempts. The reader withheld one d8 and correctly read the other 131 dice. These are supplemental examples using two familiar finishes.

![Twelve dice in the roll that produced 39 instead of 51](../../render-review/studio-dozen/trays/baize_tray_0013.png)

### Real numbered d6 photographs and the synthetic-only control

[Inspect the individual photos](../../render-review/studio-photos.html). These are the same 240 photographs of individual numbered cubes in all three comparisons. The readers received a hand-drawn body box and still had to identify the shape, find the mark and read the value. For the two runs that used photos, all members of the pictured [reviewed appearance group](reviewed-d6-boxes.md) were excluded from training for that prediction. The deployed weights used all 240 and cannot measure their own transfer to these photos.

| Appearance | Photos | First preview correct | Studio synthetic only | Studio with excluded group |
|---|---:|---:|---:|---:|
| Green | 29 | 12 | 23 | 25 |
| Marble | 50 | 25 | 29 | 37 |
| Orange | 16 | 10 | 16 | 16 |
| Pink | 60 | 27 | 41 | 48 |
| Red | 17 | 16 | 11 | 11 |
| Speckled | 1 | 0 | 0 | 0 |
| Yellow | 67 | 59 | 67 | 67 |
| **All** | **240** | **149** | **187** | **204** |

There were no wrong accepted reads in the three photo runs. They withheld 91, 53 and 36 respectively. Relative to the first preview, the group-excluded Studio models gained 64 and lost nine. The [red group](../../render-review/studio-photos.html#group=red) regressed. Real d6 training gained 17 over the new pure synthetic control with no losses on this inventory. Appearance groups are visual estimates. The images influenced development, including rendering styles.

With the same helpers and decision rules, [the all-synthetic model](../../dice-reader/out/evaluations/studio/strict-synthetic/weights.json) read 270 of 306 original synthetic rolls exactly, including 173 of 201 mixed. It also read 187 of 228 camera replays and 79 of 96 six- or twelve-die rolls exactly, with one wrong accepted roll in each of those two studies. The two changed networks saw the same number of fine-tuning steps. Their photo batches were replaced by synthetic examples. These controls used the Windows checker. The release results above used the shipped executable.

[Request specific Blender rolls](../../blender-dice/CUSTOM_ROLLS.md) and compare both builds on your own recipes. [Native resolution study](../../render-review/studio-native.html) uses a separate set of matched 720p, 1080p and 4K views.

## Setting up a camera

### How large should the dice appear?

[Compare five image sizes](../../render-review/studio-camera.html) using the same 96 synthetic rolls and empty plates. The Windows process received each reduced-size pair at that size. The camera position, field of view and underlying roll were unchanged. The dimensions below apply to this 3:2 image, not a particular webcam. Body and print sizes are medians of the longer side of the corresponding labeled rectangles. The d4 print region covers several inscriptions.

| Image | Body | Print | Six exact / 48 | Twelve exact / 48 | Wrong / 96 | Held / 96 |
|---|---:|---:|---:|---:|---:|---:|
| 1440 × 960 | 165 px | 56 px | 43 | 38 | 1 | 14 |
| 1080 × 720 | 124 px | 42 px | 44 | 40 | 1 | 11 |
| 720 × 480 | 82 px | 28 px | 42 | 29 | 1 | 24 |
| 540 × 360 | 62 px | 21 px | 37 | 18 | 1 | 40 |
| 360 × 240 | 41 px | 14 px | 0 | 0 | 0 | 96 |

For a second check, Blender independently rendered [24 matched oak trays](../../render-review/studio-native.html) at 1280 × 720, 1920 × 1080 and 3840 × 2160. Exact / wrong / held counts were 19 / 2 / 3, 19 / 3 / 2 and 18 / 3 / 3. A marbled d12 showing 12 was read as 2 twice at all three sizes. The [pattern comparison](../../render-review/studio-marble.html) kept the original lighting, poses and font. Fading the dark stone veins at 1080p changed the outcome to 23 exact, zero wrong and one withheld. The finish change also brightened the body. These were small, post-release diagnostics with familiar styles. Neither more pixels nor agreement across views guarantees the right digit.

A useful starting point is to frame the tray so a die spans roughly 120 pixels or more. Check an actual saved frame at native size. Moving the camera closer or optically zooming in can help. Cropping alone leaves the pixel count on the die unchanged. Sampling changes can also affect shadow edges and the contrast of a stroke. This small difference between the two largest versions does not establish an optimal webcam resolution.

### How close to overhead?

[Compare three views of the same 24 rolls](../../render-review/studio-angle.html). The additional [controlled camera test](camera-angles.md) keeps each settled pose and all scene lighting fixed, with a matching empty reference at each angle. The d4 poses were selected to retain all three visible apex marks. These comparisons were added after the release was frozen. Each contains the same 144 dice.

| Tilt away from vertical | Exact rolls | Wrong rolls | Held rolls | Correct labels | Wrong labels | Held labels |
|---|---:|---:|---:|---:|---:|---:|
| 0° | 21 | 0 | 3 | 141 | 0 | 3 |
| 15° | 22 | 1 | 1 | 142 | 1 | 1 |
| 30° | 0 | 0 | 24 | 75 | 25 | 44 |

The reader located every die in these views. At 15° it [read a side marked 18](../../render-review/studio-angle.html#roll=9&view=2&die=6&show=1) on a d20 showing 2, changing 23 to 39. At 30° every d4 was wrong or withheld, and 13 d20s had wrong accepted values. Another die prevented a total on all 24 rolls. **A withheld total does not guarantee that the individual numbers displayed are correct.** Mount the camera directly over the tray and aim down. Zooming or raising resolution alone cannot tell the model which face is highest.

### Close rolls, clutter and earlier tests

The [installed checker](../../dice-reader/out/evaluations/studio/release/weights.json) got all 18 tightly spaced test rolls and 8 of 12 rolls with projected contact exactly right. It withheld the other four and all 12 tests with clipping, occlusion, hands or invalid placement. On the separate matched development challenge it got 82 of 84 unobstructed controls right and withheld two. It withheld 78 of 84 non-dice but accepted five keycap examples and one tile. Keep printed objects out of the tray. These are designed challenges with no estimate of how often they happen in play.

On the earlier main and textured trays, Studio scored [117 of 120](../../dice-reader/out/evaluations/studio/release/main.log) and [38 of 48](../../dice-reader/out/evaluations/studio/release/analogue.log) exact with zero wrong accepted rolls. On the same 18 layouts under three numbering arrangements the new results were 13, 10 and 13 exact, with no wrong accepted roll. Those older inputs were used during development. They are regression checks.

## Roll lab and the sample tray pack

Open **Roll lab** for new local compositions, fixed values and **Test 20**. Check the [guide](../guides/roll-lab.md) for how it compares answers. The built-in lab reuses 240 Blender renderings. A different placement of the same sprite is useful for debugging the detector but cannot test a new die design.

[Open the answer key](../../dice-reader/out/releases/TabletopTrials/Start.html) or [get the optional Tabletop Trials ZIP](../../dice-reader/out/releases/DiceReader-Tabletop-Trials.zip). Extract the folder and open Start.html. It shows which tray to use and hides the answers. In the Windows app set **Mixed dice** and the requested count. Click **Open empty tray** for empty.png, then **Open roll** for roll.png in the same folder. Click **Reveal answers** on the page. Its predictions are saved from the Studio release. The page itself performs no recognition.

The 24 chosen trials contain 27 pairs of unannotated pictures covering all counts 1–12 and all 60 legal outcomes. The sample includes deliberately chosen failures. It is a teaching set. The gallery and answer key are local, with no links to personal camera images.

### Actual Roll lab code on the development PC

The [release assembly sweep](../../dice-reader/evaluation/benchmark_roll_lab.ps1) exercised 240 generated arrangements with fixed seeds. Each was read at both sizes in each of the three camera modes. A block of ten alternates six and twelve dice and covers a mixed palette and all four individual finishes. Each table entry gives exact / wrong / held out of 120. The six rows are paired.

| Image | Camera | One of each type | Two of each type |
|---|---|---:|---:|
| 1200 × 800 | Clean | 119 / 0 / 1 | 115 / 0 / 5 |
| 1200 × 800 | Soft focus | 118 / 0 / 2 | 113 / 0 / 7 |
| 1200 × 800 | Light shift | 118 / 1 / 1 | 118 / 0 / 2 |
| 600 × 400 | Clean | 120 / 0 / 0 | 88 / 0 / 32 |
| 600 × 400 | Soft focus | 117 / 0 / 3 | 108 / 0 / 12 |
| 600 × 400 | Light shift | 119 / 0 / 1 | 116 / 1 / 3 |

[Trials 111 and 200](../../dice-reader/out/evaluations/studio/practice.csv) returned the right sum but labeled a d8 showing 1 as a d20 showing 1 under Light shift. At half size on Clean, all 32 withheld twelve-die trials had d10 issues. The smaller demo dice and fixed sprite boundaries make this a different task from full Blender scenes. The separate 40-pose [UI replay](../../dice-reader/out/rolllab-report/results.csv) returned 39 exact on full-size and 40 on half-size images.

## Performance and stability

The test host was Windows x64 with an AMD Ryzen 7 5800. Inference used Windows ML on the CPU. Blender rendering used an RTX 3080 Ti in the development environment. These hardware needs are separate. The [core suite](../../dice-reader/out/evaluations/studio/final-test.log) passed 252 checks. [Preview and tray timing](../../dice-reader/out/evaluations/studio/final-perf.log) repeated a single six-die scene, resized to 720p, 1080p and 2160p. After warmup, the median detection and reading times were about 326, 327 and 320 ms. All 36 readings returned 40. This excludes the camera, startup, preview and waiting for a still roll. The first build was faster on that scene.

A separate [CPU scheduling check](cpu-performance.md) showed much slower confirmation with fewer logical processors available. A single allowed processor failed to lock six dice within 30 seconds. The test exercises thread scheduling on one development PC. It does not establish a minimum processor count.

A [timed callback replay](../../dice-reader/out/evaluations/studio/final-live.log) fed the six-die example and then two copies side by side. Confirmation took 1.53 and 2.57 seconds respectively. A [separate simulated motion replay](../../dice-reader/out/evaluations/studio/final-sequence.log) of 72 development rolls gave 52 correct first decisions, zero wrong totals and 20 withheld. Automatic mode held all 72 through 1,068 stationary polls with zero repeat analyses. All 75 cases including three empty controls released by the fourth changed observation. The controls had some false boxes and no false total. See [the camera tests](roll-sequences.md) for limitations.

A [second live-loop test](../../dice-reader/checks/StudioLive/README.md) at normal priority gave the right results on five successive six- and twelve-die synthetic throws with 42 dice. No new exposures were acquired while locked. Changing only a d10 from a 4 to a printed 0 and back cleared the previous reading after three changed polls each way. The displayed total went from 40 to 46 to 40. An earlier below-normal-priority run during severe CPU contention timed out on a twelve-die scene after repeated gaps longer than 800 ms. Use a lower camera format or reduce competing load if this happens. The tests exercise the reader with supplied images. They do not simulate every driver, focus or exposure failure.

### Check the evaluation against the actual application

The [checker parity audit](../../dice-reader/evaluation/verify_checker_parity.py) compares the model hashes, input files, counts, decisions, missed and extra boxes, accepted types and values against the Studio ZIP. [All 771 inputs and 3,417 labeled dice](../../dice-reader/out/evaluations/studio/parity/equivalence.json) matched across the original, simulated, additional count and camera angle studies. This is an implementation check. It includes several views of the same rolls.

On the 1,131 primary dice, 1,130 boxes matched, the internal type was right on 1,124 and the type and value were both right on 1,110 before acceptance. Of these, 1,094 passed all checks. The 16 withheld correct guesses are the cost of conservative acceptance on these images. If the checker is supplied with the true type and scoring location, its diagnostic numeral read matches 1,116. At 30° that diagnostic gets 134 of 144 while only 91 raw type and value pairs are correct and 75 are accepted correctly. This points to finding the scoring face as an important source of failure at steep angles. The diagnostic has extra information and cannot replace an automatic measurement.

## Developer reproduction

Use Windows PowerShell from the dice-reader directory. The package itself does not need these tools. The [training guide](../guides/train-reader.md) covers NumPy, Pillow, ONNX generation, the render batches and selected checkpoints. See [build requirements](../guides/studio-desktop.md#build-prerequisites-for-developers). Logs and image directories here are local generated files. Keep previous release folders before staging new models. Never put personal profiles, capture images or training data in the shipping folder.

### Verify what is here

~~~powershell
python release/verify_release.py
python release/pack_roll_lab.py ../render-review/studio-lab out/RollLab --verify
python evaluation/audit_splits.py
python learning/prepare_datasets.py audit a b c tip stone print lab dev blind clean dozen --legacy --packed
python evaluation/replay_releases.py out/evaluations/studio/deployed/before out/releases/DiceReader-win-x64.zip blind clean blindcam dozen --verify
python evaluation/replay_releases.py out/evaluations/studio/deployed/after out/releases/DiceReader-Studio-win-x64.zip blind clean blindcam dozen --verify
python evaluation/build_roll_gallery.py out/evaluations/studio/deployed
python evaluation/report_face_coverage.py
python evaluation/test_roll_gallery.py
python evaluation/build_photo_gallery.py
python evaluation/compare_image_sizes.py --verify
python evaluation/compare_camera_angles.py --verify
python evaluation/package_tabletop_trials.py out/releases/TabletopTrials --pack out/releases/DiceReader-Tabletop-Trials.zip --verify --replay
python evaluation/verify_checker_parity.py out/evaluations/studio/parity
~~~

The release ZIP is 23,226,295 bytes, SHA-256 `64a420e05efaec7ba18eae6310d6dbbb25dc53995a5c4216886f7677897e889e`. The optional tray pack is 65,148,245 bytes, SHA-256 `d04435838d175a41eee3d2cf8f0db2ebe27dc131c79a9df77f88ce30c2f7f7e7`. The [original catalog](../../dice-reader/checks/release.sha256) records the shipping app and the checker at publication. The [runner catalog](../../dice-reader/checks/runner.sha256) verifies subsequent test-only edits. The release check extracts a temporary copy, verifies startup and the demo, tests withheld and invalid results, prevents overwrites and checks the diagnostic for missing models. The tray pack verification replays all 27 PNG pairs when --replay is supplied.

### Rebuild in a separate working copy

The inputs include out/marks.onnx, original numbered-d6 sample PNGs, studio-demos, the prepared out/RollLab directory and all selected weights and .check tensors in out/checkpoints/studio. If the staging script finds a different existing file it stops. Archive the previous files before using its -Replace switch. Rebuilding can change compiler outputs and hashes.

~~~powershell
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\learning\stage_studio.ps1
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\build.ps1
.\out\Check.exe test
.\out\Check.exe live
.\out\Check.exe perf
.\out\Check.exe labimages
.\out\Check.exe rolllab
.\out\Check.exe sequence
python release/verify_release.py --pack out/releases/NextPreview.zip --record checks/next-release.sha256
~~~

For a fresh comparison remove --verify on the first run and use new before and after folders and the appropriate release archive. Never resume a different reader into a previous output directory. [replay_releases.py](../../dice-reader/evaluation/replay_releases.py) reuses existing recorded JSONs when the input digests match. Its --verify mode checks and rescores existing records. Use an empty directory for a new run through the executable. The Windows checker does not replace testing the actual ZIP.

~~~powershell
python evaluation/evaluate_checkpoint.py out/evaluations/studio/new-snapshot --installed heldtight heldcontact heldinvalid main analogue standard reflected scrambled challenge lookalikes lab
python evaluation/evaluate_checkpoint.py out/evaluations/studio/new-control blind clean blindcam dozen --consensus --shape out/checkpoints/studio/shape-control --refine out/checkpoints/studio/refine4 --guard out/checkpoints/studio/guard9 --token out/checkpoints/studio/token-control --alternate out/checkpoints/studio/digit5 --face out/checkpoints/studio/face5 --arms out/checkpoints/studio/arms5 --apex out/checkpoints/studio/apex5 --interior out/checkpoints/studio/interior --small out/checkpoints/studio/small --oriented out/checkpoints/studio/oriented
python evaluation/verify_checker_parity.py out/evaluations/studio/new-parity --run
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\evaluation\benchmark_roll_lab.ps1 -Output out/evaluations/studio/new-practice.csv
~~~

The parity and practice scripts above expect the recorded Studio deployment. [evaluate_d6_photos.py](../../dice-reader/evaluation/evaluate_d6_photos.py) runs the real-photo control and fold comparison once on fresh outputs using the matching group weights. Keep those outputs and the [split audit](../../dice-reader/out/evaluations/studio/all-splits.json). All published scenes now belong to regression testing. For a new accuracy claim, reserve unseen dice, lighting and scenes before tuning. For physical validation, [capture independently labeled sessions](../guides/physical-rolls.md) with empty frames and failed attempts retained alongside successes.
