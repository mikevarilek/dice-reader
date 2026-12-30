# Historical numbered d6 evaluation · 2026-12-29

**For the current app see [mixed results and instructions](first-mixed-reader.md).** This page records the earlier numbered-cube build. A [later review](reviewed-d6-boxes.md) changed 12 appearance labels. In the old folds, 223 of 240 test photos had at least one example of their reviewed appearance in training. These counts describe those specific splits. They cannot establish accuracy on new sets. Detection and tracking have also changed.

[Regression and evaluation output](../../dice-reader/out/evaluations/desktop/final.log) · [Real-only predictions](../../dice-reader/out/evaluations/desktop/real.csv) · [Mixed predictions](../../dice-reader/out/evaluations/desktop/mixed.csv) · [Second tray replay](../../dice-reader/out/evaluations/desktop/fresh.csv)

## Real photo comparison

All tests used one known numbered d6 per image. For each of the seven visually estimated groups in d6_centers.csv, we held out the whole group of real photos, trained from scratch on the remaining real photos, and trained again adding 768 Blender crops. Same network, step count, seed, image pipeline and checks. The synthetic-only model saw no real photos during training. Each test image contributes once per row. The groups lack verified set or session IDs. The photos informed generator design, model design and threshold selection, so these are development results.

| Training | Correct raw guesses | Accepted | Accepted correct | Accepted wrong | Withheld | Correct with supplied center |
|---|---:|---:|---:|---:|---:|---:|
| Real | 150/240 | 110 | 93 | 17 | 130 | 167/240 |
| Synthetic | 156/240 | 89 | 83 | 6 | 151 | 170/240 |
| Real plus synthetic | 170/240 | 114 | 109 | 5 | 126 | 191/240 |

In the mixed experiment, 47.5% of photos received an answer. Of those answers, 5/114 (4.4%) were wrong. Just 109/240 (45.4%) were correctly accepted overall. A raw guess counts even if it failed the acceptance checks. Supplying a center changes the search to a single fixed radius at the annotation. That is a separate diagnostic.

| Appearance | Photos | Real raw correct | Mixed raw correct | Mixed accepted | Mixed wrong among accepted |
|---|---:|---:|---:|---:|---:|
| Green | 28 | 11 | 15 | 5 | 0 |
| Marble | 54 | 34 | 47 | 28 | 1 |
| Orange | 16 | 14 | 14 | 13 | 0 |
| Pink | 57 | 28 | 25 | 14 | 2 |
| Red | 16 | 12 | 15 | 10 | 0 |
| Speckled | 1 | 1 | 0 | 0 | 0 |
| Yellow | 68 | 50 | 54 | 44 | 2 |

The desktop model was subsequently evaluated on synthetic trays. It was fit to all 240 real crops and 768 synthetic crops. Do not score the packaged model on those same crops and treat that as independent accuracy. The previous 135/240 and 153/240 comparison in [the generator study](../guides/render-numbered-d6.md) used a different classifier and no abstention.

## Full-frame synthetic replay

The reader is given a fixed empty reference for each setup, the expected count, and the assumption that all dice are numbered d6s. We match predicted boxes one-to-one at IoU ≥ 0.5. A roll is exact only if every box matches, every value is accepted and correct, and no extra boxes remain. A correct sum alone is insufficient.

| Batch | Matched / dice | Extras | Raw correct on matched | Accepted dice on matched | Incorrect accepted dice | Exact rolls / rolls | Wrong totals shown |
|---|---:|---:|---:|---:|---:|---:|---:|
| Development, seed 1207 | 158/160 | 5 | 148/158 | 121 | 0 | 10/40 | 0/10 |
| Second batch, seed 8103 | 318/320 | 12 | 303/318 | 259 | 1 | 27/80 | 0/27 |

We examined development errors and changed thresholds before rendering the second batch. We kept the numbered-d6 inference settings fixed for that replay. These are single-frame results. With 53 of 80 rolls withheld, the current reader frequently needs a retry. Both batches reuse the same generator, eight die styles and four rigs, and exclude touching dice. Empty views in the original run are compared to themselves. The four new empty views were compared to the original reference images and produced zero detections. No results are available for real trays, mixed polyhedra, moving hands or other hard negatives.

The second batch triggered the generator's strict upright mask overlap check for two slender 1s in [felt 019](../../dice-reader/out/replay/trays/felt_tray_019.png) and [wood 012](../../dice-reader/out/replay/trays/wood_tray_012.png), with IoUs 0.684 and 0.720. We visually confirmed the marks and kept the original thresholds and both scenes. The replay uses image pixels, boxes and values. No masks or data from this batch were used for training.

## Runtime and calibration

Windows x64 build 26200, Ryzen 7 5800, Windows ML CPU. Timing excludes file decoding, camera capture, stabilization, UI and startup. Mixed real crops p50/p95 were 6.0/7.4 ms. Second batch 960 × 640 frames p50/p95 were 24.8/32.7 ms. End-to-end webcam latency is unknown. Eight inputs per model compared NumPy against ONNX logits within 0.00001 maximum absolute difference.

53 regression checks passed, including count mismatch, repeated timestamps, abstention, same-location rerolls, old-layout suppression, profile save/load, value ranges, and the desktop demo. We ran the extracted ZIP in preview mode on this PC. Clean-machine, camera and disconnected-network testing are outstanding.

The optional My dice workflow uses whole-appearance templates. With a single synthetic red d6, six labeled examples, supplied boxes and 18 other poses on the same mat, it got 10 correct, withheld 8 and got 0 wrong. We used this small example to tune the search. Support for six label ranges is tested. Recognition of the other five types and pips remains unmeasured.

## Camera settings verification

The [updated run](../../dice-reader/out/evaluations/desktop/camera-test.log) passed 69 checks including the original 53. The new [camera tests](../../dice-reader/checks/CameraTests.cs) use simulated formats, driver responses and preview frames. They exercise format ordering and fallback candidates, auto and manual exposure, stepping, received dimensions, refusals, and missing controls. We launched the updated executable from an extracted ZIP in preview mode. Windows camera enumeration returned error 0x80070002 in this session. Physical capture, negotiation and hardware readback are unverified.

The implementation uses [Windows camera controls](https://learn.microsoft.com/en-us/uwp/api/windows.media.devices.videodevicecontroller?view=winrt-26100), [timed exposure](https://learn.microsoft.com/en-us/uwp/api/windows.media.devices.exposurecontrol?view=winrt-26100) and [frame source formats](https://learn.microsoft.com/en-us/uwp/api/windows.media.capture.frames.mediaframesource.setformatasync?view=winrt-26100).

## Live decision stability

[The roll lock build](../../dice-reader/out/evaluations/desktop/lock-test.log) passed 97 checks. The earlier test used independent noise and missed the effect of local glare. In a new 55-frame replay we applied a one-pixel horizontal shift and a 6 × 6 patch of glare every tenth frame, starting at frame six. [The previous build](../../dice-reader/out/evaluations/desktop/before-motion.log) ran 18 full tray analyses and dropped the result for 25 frames after settling. In updated automatic mode the reader ran three analyses and held 19 throughout the remaining frames. A crop with one ivory die held 5. A separate red die crop split into three detections and held a count mismatch after seven analyses. These are synthetic replay results. No change to the classifier was made.

The default interface now locks a successful frame and stops polling entirely. The desktop checks verify that the snapshot persists across elapsed time, Read again releases it, disabling the checkbox restores automatic tracking, and changing the count releases a locked roll. The following earlier results describe automatic mode.

[The original stability run](../../dice-reader/out/evaluations/desktop/stability-test.log) passed 87 checks, including [stationary scene and reroll tests](../../dice-reader/checks/StabilityTests.cs). The full classifier ran on a 90-frame synthetic replay of the five-die demo with added pixel noise, isolated outliers and brightness drift. Three full tray analyses were sufficient. The displayed total stayed at 19 from frame five through frame 90. Removing the dice cleared the decision on the next frame. Additional checks used scripted conflicting reads, a small changed area within a die in a 3840 × 2160 image, and the desktop Read again action. These checks cover the hold behavior. Live webcam testing is still outstanding.

The vote requires at least three matches, a strict majority of all observations, and a lead of two over conflicting complete reads combined. A match requires matching die types, values and locations. Invalid frames contribute no positive votes. After seven observations without consensus, a held retry replaces provisional results. In automatic mode, the reader compares the scene and individual regions to stationary references. Large changes trigger immediately. Local changes require three consecutive frames and sufficient coverage. Small or low-contrast motion can escape detection. Use New roll before a throw or Read again to force another vote.

## Reproduce from dice-reader

Developer prerequisites are Visual Studio 2022 C# build tools, .NET Framework reference assemblies, a Windows SDK with Windows.winmd, and Python with NumPy and Pillow. The tested build uses the Windows .NET Framework and [Windows ML CPU session](https://learn.microsoft.com/en-us/uwp/api/windows.ai.machinelearning.learningmodelsession?view=winrt-26100). The small exporter writes a fixed graph per the [ONNX schema](https://github.com/onnx/onnx/blob/main/onnx/onnx.proto). No external model download is required.

Use the existing [batch](../guides/render-numbered-d6.md), real images and d6_centers.csv. Rebuilding writes generated files under out. The first command requires staged mixed models and sample renders for the current executable. Use a fresh output area. Old appearance folds are retained only for historical comparisons. With existing artifacts, use the second command to rerun the checks. The evaluation executable accepts one or more of test, real, mixed, synthetic, trays and fresh. Bare .onnx paths run numerical parity with their adjacent .check files.

```powershell
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File learning/train_d6_models.ps1 -Folds
.\out\Check.exe test real mixed synthetic trays fresh
```

To recreate the second replay in a fresh workspace, run the following from the workspace root before using fresh. The generator refuses to overwrite an existing directory.

```powershell
& 'C:\Program Files\Blender Foundation\Blender 5.0\blender.exe' --background --factory-startup --python-exit-code 1 --python blender-dice/renderer/render_d6.py -- --out dice-reader/out/replay --poses 1 --trays 20 --samples 16 --seed 8103
python blender-dice/validation/validate_d6.py dice-reader/out/replay
```

The mask check above is expected to flag the cases described earlier. To rebuild the desktop app with existing model files and package it again, run from dice-reader.

```powershell
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File build.ps1
.\out\Check.exe test
python release/verify_release.py --pack out/releases/candidate.zip
```
