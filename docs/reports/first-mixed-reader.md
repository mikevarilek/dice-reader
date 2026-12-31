# First Windows preview · Reading mixed numbered dice

This report covers the [first Windows preview](../../dice-reader/out/releases/DiceReader-win-x64.zip). It read 68 of 201 synthetic rolls exactly with a supplied count and empty tray. [Studio](studio-results.md) later read 175 of the same 201 rolls. The folder `out/DiceReader` contains Studio.

[Capture](../../dice-reader/README.md) estimates the count with its own detector. See the [Capture results](../../dice-reader/STATUS.md#ml-detection) for that comparison.

[Desktop guide](../guides/studio-desktop.md) · [Generator](../guides/baseline-renderer.md) · [Independent audit](../guides/mesh-audit.md) · [60 engraved results](../../render-review/poly-checks/proof-sheet.png) · [d6 photo annotations](reviewed-d6-boxes.md)

Jump to [frozen reader results](#frozen-reader-results), [per-die results](#per-die-results-on-full-trays) or [reproduction](#reproduction).

## What changed

The [real photos](../../dice-reader/INVESTIGATION.md) cover numbered d6s only. The [Blender geometry definitions](../../blender-dice/GEOMETRY.md) supply six die types and all 60 outcomes for the synthetic training set.

The new generator has explicit vertices, face loops, scores, axes for lettering and a table-resting pose for each result. It checks the finished engraved solid as well as the mathematical polyhedron. An independent check casts rays into the finished mesh and compares the resulting inscriptions with font templates. It found a d4 issue where some floor pixels were hidden behind the engraving walls. The refined mask accounts for those walls. The pilot's sidecar correction left the die and scoring rectangles unchanged. Shallow, paint-filled lettering and larger d4 numerals are available in revised styles.

[Compare the d4 images](../../render-review/poly-checks/d4-comparison.png) or [inspect a complete six-die roll](../../render-review/poly-examples/index.html). The gallery can show the scoring marks, all visible numbers and the empty reference. The comparison images differ in pose and illumination as well as lettering.

## Reading one roll

1. A stationary camera provides an empty reference. [Detection](../../dice-reader/desktop/Detection.cs) measures foreground differences, allows limited image shifts and exposure changes, suppresses shadows, and groups regions into die boxes. The user supplies the expected count. A count or scene problem blocks the total.
2. The [mixed reader](../../dice-reader/desktop/PolyReader.cs) samples a die region at 16 rotations. A small convolutional model sees brightness and color range at 48 × 48. It votes on the type and predicts where to look for the result. An additional classifier checks for objects such as printed counters and keycaps.
3. A local model adjusts the position and size of the scoring region. A separate classifier reads 32 rotated 32 × 32 crops. The d4 token represents the repeated marks around its raised vertex. A printed d10 zero scores ten. The reader checks that a predicted token makes sense for its predicted shape.
4. The [roll state machine](../../dice-reader/desktop/Tray.cs) waits for a still image. It requires matching types, scores and positions across multiple frames. A majority with a lead of two can settle the roll after three samples. Seven inconclusive observations end in a held retry. Default locking retains a matched image and result and stops polling. A user can explicitly request another read of the same scene or wait for movement before a new roll.

The scores summarize model votes. They are not calibrated probabilities. A stable answer can still be wrong.

## Experimental design

The six types contribute 4 + 6 + 8 + 10 + 12 + 20 = 60 possible results. Every single-die render batch covers every result of every selected style and rig. Shapes are sampled in balanced groups during type training. Glyph training samples visible tokens, including a separate rejection category. Rotations are proper in-plane rotations. Mirroring printed text is excluded.

| Input | Size | Purpose |
|---|---:|---|
| Initial six-style render | 5,400 | Initial type, localization and token training |
| Two varied training batches | 4,320 + 3,240 | New fonts, bevels, contrast, mark and camera variations |
| Training tray crops | 546 | Neighboring dice, lower resolution and perspective |
| Calibrated training render | 3,780 | Seven profiles inspired by the real d6 collection |
| Development renders | 1,080 + 840 | Checkpoints, diagnosis and operating point |
| Negative training scenes | 594 scenes | Extract difficult candidate regions for rejection |
| Physical photos | 240 | Development only, numbered d6 with supplied box |

The real collection has no verified set, session or roll IDs. We retained every file, including partial dice and one clipped mark. The [manual review](reviewed-d6-boxes.md) found 12 group changes that affect the interpretation of the original appearance folds. New folds exclude the entire reviewed group. The released shape and token networks were adapted using all photos. All development photos influenced the design of the calibrated rendering presets. Treat every measurement on them as exploratory. The matched synthetic-only control below measures the difference from adding these photos under this training procedure.

## Interpreting reports

- Single-die reports supply a tight body box. The prediction receives no true type or value. The extra diagnostic column named oracle supplies the type and exact mark center and span to the primary numeral classifier. It measures raw token reading at that location. It excludes the search, voting gates and whole-roll checks.
- Tray reports use the empty photo and expected count. A detection must match a reference box with intersection over union of at least 0.5. Each prediction can be matched at most once. Per-die accepted counts concern matched dice. Misses, extras and accepted extras are reported separately.
- A roll is exact only if every die matched and the reader accepted the correct type and value at every position, with no extras. A released result with an incorrect layout counts as a roll error even if the arithmetic happens to agree. Withheld rolls never count as correct.
- Reusing the same empty image as reference and query is a sanity check. The [sensor replay](camera-simulation.md) includes different perturbations of the empty and occupied frames. It reuses the original rolls. Never add those denominators together.
- The standard, reflected and scrambled evaluations use paired seeds, unchanged scoring faces and other inscriptions in different positions. The [layout definitions](../../blender-dice/GEOMETRY.md) describe which dice actually change.

## Frozen reader results

These are local experiments from December 29, 2026. [Review the pictures and detections](../../render-review/reader-results.html). The gallery reads images from this workspace, including the original d6 photos. It is separate from the application ZIP. Its controls and image paths were exercised in a JavaScript test. Browser rendering could not be checked in this environment.

The [split audit](../../dice-reader/evaluation/audit_splits.py) checked the 23,330 image files in the 15 primary render batches and challenge splits. It found no identical image files across splits and no shared roll or paired-scene identities across splits. It verified the packed crop and tray lists, all 376 training negative IDs, both real-photo samplers, all seven photo exclusion groups and the deployed full-data checkpoints. This checks declared identities and exact contents. It cannot rule out similar scenes or establish physical independence. Derived sensor and sequence replays intentionally reuse development images and are outside that count.

The final synthetic image audit rebuilt 120 mesh instances, including repeated styles. It checked 1,360 glyphs against independent font images and all 4,212 projected dice across the five primary test batches. The [frozen-set report](../guides/mesh-audit.md#frozen-synthetic-test-sets) distinguishes ideal glyph checks from appearance in rendered pixels. The large batches did not repeat the per-pixel camera ray comparison used on smaller pilots.

### Physical numbered d6 development photos

All 240 photos have a supplied, hand-drawn body rectangle. The mixed model must find the result region, predict the shape and read its value. It is allowed to reject the example. The 7 folds are groups of similar appearance, from one speckled photo to 67 yellow photos. The [fold runner](../../dice-reader/learning/adapt_d6_photos.py) predicts each photograph once using weights trained without photographs of its reviewed appearance. The app's shape and numeral weights use **all** 240 photos. Evaluating that copy on the same photos would be misleading.

| Training procedure | Type right | Type and score right before filtering | Correct accepted | Wrong accepted | Withheld |
|---|---:|---:|---:|---:|---:|
| [Synthetic base](../../dice-reader/out/evaluations/poly/release-render-real-crops.csv) | 221 | 193 | 125 | 0 | 115 |
| [Synthetic control with matched extra training](../../dice-reader/out/evaluations/poly/release-control-real-crops.csv) | 225 | 198 | 131 | 0 | 109 |
| [Photo adaptation, seven held-out groups](../../dice-reader/out/checkpoints/poly/adapt3/release/combined-crops.csv) | 238 | 225 | 149 | 0 | 91 |

The matched control starts from the same synthetic checkpoints. It has the same additional 640 shape and 780 numeral updates, batch sizes, seeds, learning rates, base sources and isolated glyph fraction. The photo runs replace five of 48 shape examples and eight of 64 numeral examples per update with real photos. The other images and augmentations drawn by the random generator can differ. Both conditions use the same synthetic refinement and background models. The matched comparison recovered 27 more correct raw readings and 18 more accepted ones. Of the raw gains, 15 came from pink and six from marble. Results are highly dependent on appearance. The one speckled example was still missed.

I repeated the photo-adaptation stage in a separate directory, starting from the existing synthetic checkpoints. The [16 model digests](../../dice-reader/checks/adaptation.sha256) matched byte for byte across runs, including both full-data files and seven pairs of group-excluded files. Repeating the seven evaluations produced an identical [240-row report](../../dice-reader/out/checkpoints/poly/repeat-f3/release/combined-crops.csv). This verifies the final training stage on the same PC. It does not reproduce synthetic data generation from scratch.

Neither the supplied box nor the reviewed group makes this a blind real test. Camera framing, set identity and session independence are unknown. Annotations include 27 truncated bodies and 79 uncertain silhouettes. The earlier [numbered d6 study](numbered-d6.md) used different localization, grouping and scoring. The figures cannot serve as a direct before/after comparison.

### Full synthetic rolls

I fixed the checkpoints, confidence rules and foreground detector on development data before running the five test batches and the challenge test. I later changed the live motion test to reject brief camera shifts. The single-frame code did not change. The [ZIP replay](../../dice-reader/evaluation/replay_first_preview.py) ran the extracted application as a separate process on every test scene. The counts and returned totals agreed with the evaluation harness on all 263 images. [The gallery builder](../../dice-reader/evaluation/build_preview_gallery.py) independently matched the resulting JSON boxes and readings for all 222 nonempty scored trays.

| Test | Nonempty rolls | Exact | Released wrong | Withheld | Matched dice | Extras (accepted) |
|---|---:|---:|---:|---:|---:|---:|
| [Main](../../dice-reader/out/evaluations/poly/release-test-rolls.csv) | 120 | 100 | 1 | 19 | 419/420 | 6 (1) |
| [Textured finishes](../../dice-reader/out/evaluations/poly/release-analogue-rolls.csv) | 48 | 32 | 3 | 13 | 168/168 | 0 |
| [Standard numbering](../../dice-reader/out/evaluations/poly/release-standard-rolls.csv) | 18 | 4 | 0 | 14 | 104/108 | 16 (2) |
| [Reflected placement](../../dice-reader/out/evaluations/poly/release-reflected-rolls.csv) | 18 | 3 | 0 | 15 | 106/108 | 17 (2) |
| [Scrambled neighbors](../../dice-reader/out/evaluations/poly/release-scrambled-rolls.csv) | 18 | 6 | 0 | 12 | 106/108 | 9 (2) |

The main and textured runs have one to six dice per roll. Their exact counts by roll size are 19, 15, 15, 16, 19 and 16 out of 20, then 8, 8, 7, 4, 1 and 4 out of eight. Both use supplied counts. All four incorrect releases had erroneous sums. The main failure was a [ruby d8 showing 7 read as 1](../../render-review/poly-test/trays/hide_tray_008.png). Its roll scored 7 instead of 13. One [wood scene](../../render-review/poly-test/trays/wood_tray_029.png) missed a d4. The textured mistakes were a [silver d4 showing 4](../../render-review/poly-analogue/trays/black_tray_015.png) and [two](../../render-review/poly-analogue/trays/grain_tray_004.png) [flecked d4s](../../render-review/poly-analogue/trays/grain_tray_021.png) showing 3. All three read as 2.

The last three rows use the same 18 six-die arrangements on wood. The poor results matter even though no wrong totals escaped. Reflected placement produced one wrong accepted die in a withheld roll. Extra detections were frequent and even an entirely correct set of matched predictions can be blocked by an extra candidate. The reflected and scrambled runs change neighboring inscriptions and their rendered appearance. This is a paired stress test, not 54 independent rolls or a clean measurement of the effect of numbering alone.

All nine identical-image empty controls produced zero detections. The [separate challenge](../../dice-reader/out/evaluations/poly/release-challenge-challenge.csv) withheld 28/28 invalid totals across four each of coins, pencils, other objects, simulated hands, clutter, clipped dice and touching dice. The four positive controls were correct. These are small synthetic checks with a supplied count. Printed objects can still fool the system.

### Per-die results on full trays

[Inspect each of the 60 outcomes](../../render-review/reader-values.md). All 60 occurred on at least one entirely correct main-test roll, which collectively contained 349 dice. Frequencies differ. A rare result such as d20 showing 20 has less evidence than a common outcome on a d4.

A correct read requires an accepted type **and** value at the matching location. Wrong and withheld are per-die figures, even if the roll as a whole was blocked. The withheld column includes misses. Extra unmatched candidates appear separately in the roll table.

| Type | Main correct | Wrong | Withheld | Textured correct | Wrong | Withheld |
|---|---:|---:|---:|---:|---:|---:|
| d4 | 64/69 | 0 | 5 | 26/34 | 3 | 5 |
| d6 | 60/65 | 0 | 5 | 19/23 | 0 | 4 |
| d8 | 68/71 | 1 | 2 | 19/21 | 0 | 2 |
| d10 | 72/73 | 0 | 1 | 18/23 | 0 | 5 |
| d12 | 67/68 | 0 | 1 | 39/40 | 0 | 1 |
| d20 | 72/74 | 0 | 2 | 24/27 | 0 | 3 |
| All | 403/420 | 1 | 16 | 145/168 | 3 | 20 |

[Main per-die data](../../dice-reader/out/evaluations/poly/release-test-trays.csv) · [Textured per-die data](../../dice-reader/out/evaluations/poly/release-analogue-trays.csv). Before confidence filtering the main run got 419 shapes and 416 type/value pairs correct out of 420. The textured run got 167 shapes and 154 pairs correct out of 168. Supplying the correct shape and exact scoring location to the numeral model returned 417/420 and 163/168 respectively. Centering is part of the problem. Some illuminated or tiny inscriptions remain ambiguous even in exactly positioned crops.

### Single-die renders with supplied boxes

| Test | Crops | Type right | Raw pair right | Correct accepted | Wrong accepted | Withheld |
|---|---:|---:|---:|---:|---:|---:|
| [Main](../../dice-reader/out/evaluations/poly/release-test-crops.csv) | 1,920 | 1,918 | 1,905 | 1,879 | 2 | 39 |
| [Textured](../../dice-reader/out/evaluations/poly/release-analogue-crops.csv) | 840 | 835 | 757 | 695 | 8 | 137 |
| [Standard](../../dice-reader/out/evaluations/poly/release-standard-crops.csv) | 180 | 177 | 174 | 160 | 0 | 20 |
| [Reflected](../../dice-reader/out/evaluations/poly/release-reflected-crops.csv) | 180 | 178 | 169 | 144 | 3 | 33 |
| [Scrambled](../../dice-reader/out/evaluations/poly/release-scrambled-crops.csv) | 180 | 177 | 167 | 152 | 1 | 27 |

The two wrongly accepted main single-die crops were both ocean d20s showing 13 read as 11, on [mat](../../render-review/poly-test/crops/mat_ocean_d20_000_13.png) and [wood](../../render-review/poly-test/crops/wood_ocean_d20_000_13.png). These differ from the d8 error on full trays.

The main split uses four styles, four rigs, two poses and 60 outcomes. Three styles and three rigs appeared in training. On the 120 crops combining the reserved ocean style and wood rig the reader accepted 105 correctly, accepted one incorrectly and withheld 14. On the 1,080 crops with both style and rig familiar it accepted 1,068 correctly, made no accepted mistakes and withheld 12. On the 360 ocean crops off wood it accepted 346 correctly with one error. The 360 other wood crops were exact. A fresh seed does not make a familiar renderer a new physical set.

### Development comparisons and runtime

- On the 72 [original development rolls](../../dice-reader/out/evaluations/poly/release-dev-rolls.csv), 55 were exact, none wrong and 17 withheld. In [the sensor simulation](camera-simulation.md), 43 remained exact and 29 were withheld. On the 36 [calibrated development rolls](../../dice-reader/out/evaluations/poly/release-cal-rolls.csv), 17 were exact, none wrong and 19 withheld. These figures helped select a design.
- In [the automatic tracking replay](roll-sequences.md), 44/72 decisions were exact, 28 withheld and none released incorrectly. One withheld roll contained a wrong accepted d4. A one-pixel camera bump restarted 15 decisions in the first version. Requiring a single translation to explain both the whole view and all die patches preserved all 72 decisions with zero reanalyses. All 72 released on the first changed observation. This was development data for the motion fix.
- On the local Ryzen 7 5800 CPU the [replay benchmark](../../dice-reader/out/evaluations/poly/perf.log) reported median single-frame detection plus reading times of 104, 99 and 118 ms at 720p, 1080p and 2160p. It rescaled one six-die example, warmed up twice at each size and measured 12 repeats. All 36 returned 40. A 4K preview resize fell from 45.76 ms to 10.00 ms with byte-identical sampling. These numbers exclude camera acquisition, decoding, UI drawing, waiting for stillness and startup.
- The packaged executable passed the extracted-folder demo and count check. The [developer test suite](../../dice-reader/out/evaluations/desktop/lock-test.log) passed 191 checks. The four mixed exports differed from NumPy reference logits by at most 0.000011 on the saved test inputs. No inference requests or runtime downloads are required. A clean Windows machine and a physical webcam have not been tested.

### Release choices

The [production configuration](../../dice-reader/desktop/PolyReader.cs) runs one refinement pass, samples the second strongest RGB channel on a subset of views when it has enough contrast, and checks nearby centers for uncertain d4 and d20 marks. The search tests eight offsets and verifies one candidate at all 32 rotations. Competing plausible symbols trigger rejection. A second larger-window reader and a separate multi-scale recentering experiment increased processing cost without a consistent improvement. Neither ships.

A strong background vote of 0.48 or more when background wins blocks a result. Type and token votes each require 0.80. If the refiner predicts the same type with at least 0.60, the minima become 0.72 and 0.66. The local view comes from the same image, so this is correlated evidence. A predicted mark span below nine pixels or a die box with short side below 46 pixels blocks the read. These are operating choices observed on development examples. The scores are not probabilities of a correct answer.

## Reproduction

Developer tools are separate from the Windows package. From this directory on the development PC, use Visual Studio 2022 C# build tools, a Windows SDK, .NET Framework reference assemblies, Python with NumPy and Pillow, and Blender 5.0 with the local fonts and texture assets described in the [Blender instructions](../guides/baseline-renderer.md).

### Check the existing Windows package

From this folder on the development machine, with Python 3.12.14, NumPy 2.3.5 and Pillow 13.0.0, the following commands verify the saved release and rerun its tests. The ZIP check uses only standard Python and Windows, runs the extracted binary locally and refuses to overwrite a result. The application itself needs no Python.

```powershell
python release/verify_release.py
.\out\Check.exe test
.\out\Check.exe perf
.\out\Check.exe sequence
python -m unittest discover -s learning -p "test_*captures.py"
python evaluation/audit_splits.py
```

[SHA-256 manifest](../../dice-reader/checks/release.sha256) · [ZIP replay identities](../../dice-reader/out/evaluations/first-preview/hashes.json) · [CPU timing implementation](../../dice-reader/checks/Throughput.cs). The manifest identifies this build, including its compiled binaries. A rebuild may change binary hashes. The previously frozen single-frame implementation matches the release. Only the automatic motion comparison in the same source file changed after the test run.

### Rebuild and evaluate

Use a fresh working copy for regeneration. [run_baseline_pipeline.py](../../dice-reader/learning/run_baseline_pipeline.py) prints commands when run without `--run`. It invokes Blender in background factory mode and the Python trainer with one OpenBLAS thread. Each render stage requires a fresh destination and a completed settings file. Keep the original [numbered d6 batch](../guides/render-numbered-d6.md) for the separate numbered-cube model. With the five staged model files and demo inputs already present, start at the desktop build.

```powershell
python learning/run_baseline_pipeline.py
python learning/run_baseline_pipeline.py --run render-train render-dev render-examples render-variants render-variants2 render-cal render-cal-dev
python learning/run_baseline_pipeline.py --run negative-objects challenges checks sensors
python learning/run_baseline_pipeline.py --run pack-train pack-dev pack-variants pack-variants2 pack-cal pack-cal-dev pack-trays pack-photos pack-recorded
python learning/run_baseline_pipeline.py --run letters shape1 mark1 refine1 mark2 refine2 hard1 shape3 mark3 refine3 hard3
python learning/run_baseline_pipeline.py --run fold3-shape fold3-token shape-control token-control
python learning/run_baseline_pipeline.py --run marks export-marks stage
python learning/run_baseline_pipeline.py --run desktop regression
python learning/run_baseline_pipeline.py --run fold3-score real-render real-control read-dev read-cal read-sensor read-ex read-ch-dev
```

The recorded negative training set uses [376 proposal boxes](../../dice-reader/checks/negative_boxes.csv) from 594 rendered training scenes. To mine new proposals from the current detector, replace `pack-recorded` with `negative-boxes pack-negatives` and treat the resulting weights as a new experiment. Optional ablation stages include `shape2`, `wide1`, `wide3` and `context`. They are unnecessary for the release.

[Training](../../dice-reader/learning/train_mixed.py) and [ONNX export](../../dice-reader/learning/dice_network.py) use NumPy. The .check files provide input tensors and reference logits for CPU parity tests. These test the network graph. The decoded-image path and complete app are checked separately. Renderer sampling and numerical libraries can change regenerated results. [stage_poly.ps1](../../dice-reader/learning/stage_poly.ps1) copies the four mixed weights into `out` and refuses to replace different staged weights without an explicit option. [build.ps1](../../dice-reader/build.ps1) compiles both the program and checks and copies assets into `out/DiceReader`.

The original test sets are now reported. Replaying them is regression testing. Reserve different sets, lighting, sessions and seeds for future claims.

```powershell
python learning/run_baseline_pipeline.py --run render-test render-analogue render-neighbors-standard render-neighbors-reflected render-neighbors-scrambled
python learning/run_baseline_pipeline.py --run read-test read-analogue read-standard read-reflected read-scrambled read-challenge
python evaluation/summarize_predictions.py out/evaluations/poly/release-test
python release/verify_release.py --pack out/releases/candidate.zip
python evaluation/replay_first_preview.py out/evaluations/candidate-replay --archive out/releases/candidate.zip
python evaluation/build_preview_gallery.py out/evaluations/candidate-replay
```

The last command regenerates [the local review page](../../render-review/reader-results.html). Keep the sibling image folders in place. Use [the sequence guide](roll-sequences.md) to create the multi-frame replay separately. The [physical-roll guide](../guides/physical-rolls.md) describes how to collect independent human labels.
