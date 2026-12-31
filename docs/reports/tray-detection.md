# How Studio finds dice in a calibrated tray

Studio needs an empty reference photo. [Capture](../../dice-reader/STATUS.md#ml-detection) can start with dice already in view. It uses a trained detector and can use the tray comparison described here to recover missed dice.

In Studio, [Detection.cs](../../dice-reader/desktop/Detection.cs) compares the empty tray and the occupied frame. It returns candidate boxes in source pixels before it sees the expected count or model scores. [Tray.Analyze](../../dice-reader/desktop/Tray.cs) checks the count, size and predictions separately. A good box can still produce a wrong reading or no total.

## Why six dice on wood were a problem

The previous detector compared the change in the red, green and blue channels. A cast shadow on brown wood can dim each channel by a similar *fraction* while changing each by a very different *amount*. The darker part of a translucent red die can do the reverse. Parts of the same die then appeared as separate objects.

The revised detector asks what the calibrated background color would look like at the observed brightness. For a darkened pixel, it scales the reference RGB by the ratio of the channel sums, then measures the spread of the three remaining differences. This suppresses proportional dimming while recovering color changes. Near black, ratios are unreliable. The detector retains separate checks for strong light and dark changes, exposure drift and color noise.

On dim trays, weak changes can bridge fragments of a textured face when supported by stronger pixels and edges along both axes. These links do not seed detections, count toward the minimum size, expand the measured box or add weight to the test that separates touching dice. Bright surfaces can reflect color across a whole shadow, so they do not use those links. A broad patch of faint brightening can itself provide foreground evidence on a dark tray. On a bright tray, pale regions need stronger neighboring marks. This keeps a smooth highlight from becoming a candidate in the focused check.

The cleanup step preserves a narrow strip of background between strong edges. For a connected silhouette, the detector looks for two broad regions separated by a narrower section. A wider connection needs clearer elongation and two compact, balanced halves before it can be split. Dice in broad contact can still appear to be one object.

A second problem came from tiny camera movements. A half-pixel shift can make two adjacent whole-pixel offsets score almost equally well. The old registration test treated the tie as a failure and often left the tray texture misaligned. The new test requires a clear improvement over zero shift and offsets outside the winning 3 × 3 neighborhood. It moves only the empty reference, by at most six pixels per axis in the preview.

Keep the camera fixed and recapture the empty tray after changing its position, framing, focus or light. This is a small translation correction. It cannot register arbitrary tilts, zoom or a changing surface. Deep shadows, reflections, overlapping dice and objects resembling dice remain failure modes.

## Regression checks

The runs below use local synthetic data on Windows x64 with a Ryzen 7 5800 and Windows ML CPU. These batches were available during development, including the one named `poly-test`. They provide regression checks. Physical tray accuracy remains unmeasured. No camera or saved user rolls were used.

The comparison freezes the starting reader and changes the foreground detector. The tables compare `Detection.cs` SHA-256 prefixes `B2A32F9A0AC06924` and `F10B794F3C35F0DD`. The later textured-tray correction is measured separately below. Model SHA-256 prefixes were `9AE26C5E522E76CC` for shape, `1320BB8D4A5C7A58` for token, `F0473C1EE0DE26C9` for refinement and `E5438C88C8395A6F` for the guard. A newer package may produce different totals.

### Detection alone

Match each labeled die to an unused predicted rectangle at 50% or greater intersection over union. A complete scene has every die matched, no extra boxes and no detector warning. Empty controls are scored separately. Each arrow shows previous → revised.

| Synthetic batch | Dice | Matched | Extra boxes | Complete rolls |
|---|---:|---:|---:|---:|
| `poly-test` | 420 | 419 → 420 | 6 → 0 | 115 → 120 of 120 |
| `poly-dev` | 252 | 252 → 252 | 0 → 0 | 72 → 72 of 72 |
| `poly-sensor` | 252 | 252 → 252 | 0 → 0 | 72 → 72 of 72 |
| `poly-neighbors-standard` | 108 | 104 → 108 | 16 → 0 | 10 → 18 of 18 |
| `poly-neighbors-reflected` | 108 | 106 → 108 | 17 → 0 | 10 → 18 of 18 |
| `poly-neighbors-scrambled` | 108 | 106 → 108 | 9 → 0 | 12 → 18 of 18 |
| `studio-dev` | 488 | 462 → 488 | 127 → 0 | 99 → 128 of 128 |
| `studio-dev-camera` | 488 | 468 → 488 | 104 → 0 | 101 → 128 of 128 |
| `studio-close/dev/tight` | 144 | 142 → 144 | 3 → 0 | 33 → 36 of 36 |
| `studio-close/dev/contact` | 24 | 17 → 23 | 2 → 0 | 7 → 11 of 12 |

All 26 original studio misses were dark cherry dice on velour. The camera replay uses the same frames and labels with reduced effective resolution, JPEG compression, noise and exposure changes. The reader skips recognition entirely when there are more than 12 candidates. That explains why the original `studio-dev` production report counted 445 matches and 101 extras while the raw detector found 462 matches and 127 extras.

The close scenes helped develop these rules. Half the tight rolls had a 3–8 pixel gap at 960 × 640 and half had a 9–16 pixel gap. The contact scenes each had two physically touching dice with visible results. A d6 and d10 touching along a wide section were still merged on oak. The count check withheld the total.

The revised detector also matched every labeled die, with zero extras or warnings, on `poly-train` (378 dice), `poly-variants` (168), `poly-variants2` (126), `poly-cal` (324), `poly-cal-dev` (126), `poly-examples` (168), `poly-analogue` (168) and both numbered d6 scene batches (160 and 320). These include training and degraded copies. Avoid adding them together as independent trials.

### Reflections on a textured tray

In `studio-soft/trays/emboss_tray_0022.png`, light reflected from ochre dice colored the textured surface. Scattered pixels joined a d4 to a d6. Splitting the pair worked, but the d6 box enclosed much of the shadow. A trial that reduced weak color support across the whole image recovered this die and fragmented a d4 elsewhere.

The correction in `E3FC169E4487DFC4` acts only after a successful split. Weak links must account for more than a fifth of the connected pixels, and measured pixels must cover less than half the enclosing rectangle. The detector then looks for solid patches in each half. It keeps a smaller rectangle only when a majority of measured pixels have solid surrounding support and the new rectangle is dense and die-shaped.

On this frame the d6 overlap rose from 0.42 to 0.94 and the other three rectangles stayed identical. With the frozen models all four dice were accepted correctly, totaling 31. Across the `studio-soft` development batch this changed 239/240 matches, one extra and 59/60 complete rolls to **240/240 matches, zero extras and 60/60 complete rolls**. All six empty controls stayed clear.

A direct comparison against `F10B794F3C35F0DD` found no other changes in ordered boxes or warnings across 1,732 frames. This covered the earlier polyhedral regression and invalid-object batches, `studio-dev`, `studio-close/dev` and `studio-soft`. The camera-degraded studio and legacy d6 batches in the earlier table were measured before this correction.

### Isolated dice on textured leather

In two `studio-guard-dev` controls the shadow of a blue die crossed a raised pattern in the leather. The dark streaks became part of the same connected component as the die. Counting components still found one die, but the larger crop pulled in much of the tray.

The correction in `0D3F0C5513A8C926` applies only to a single warning-free box. A sparse component must cover nearly the same area as that box after fragment merging. Its shorter side must span at least 32 preview pixels. The detector checks for a dense interior with a neighborhood radius of one sixteenth of the shorter side, capped at half the minimum object size. It keeps the tighter bounds only if the interior passes the existing support and shape checks and the area falls by at least a third. Applying this kind of correction across multi-die rolls in a trial cut into valid silhouettes on `poly-train` and `poly-cal`.

| Development image | Box before → after (width × height) | Overlap before → after | Mixed prediction |
|---|---|---|---|
| dev_leather_control_003 | 211 × 157 → 139 × 140 | 0.583 → 0.965 | d6 showing 5 in both |
| dev_leather_control_022 | 186 × 149 → 113 × 119 | 0.433 → 0.892 | d6 showing 2 in both |

Only these two rows changed in a serial comparison against `E3FC169E4487DFC4` of ordered boxes and detector warnings on 2,171 scene records. The 25 batches comprised the earlier polyhedral and numbered d6 batches, `poly-challenge/dev`, `poly-challenge/test`, `poly-negatives/train`, `studio-dev`, `studio-dev-camera`, `studio-soft`, all three `studio-close/dev` folders and `studio-guard-dev`. The comparison used the supplied images without adding further camera perturbations. Overlaps use integer label rectangles. We reran the two changed controls with the [mixed models used for the live check](roll-sequences.md). Numbered d6 mode changed from a refusal to a correct 5 on control 003 and kept the correct 2 on 022. Finding the same number on an oversized box still counted as a localization failure below 0.50 overlap. Both controls were used to develop the change.

The same before and after predictions held with the additional oriented model (`CFED04915F3B`). The focused checks cover connected shadow streaks, a clipped extension and the corners of a triangular die.

### Small camera movements

A separate stress check changed only the reference image before preview resizing. The basic shift samples each empty frame at `(x + 4.4, y − 2.3)` source pixels, with clamped edges, bilinear interpolation and nearest-even rounding. The dice and their labels stay fixed. The focused tests include a smaller self-contained half-pixel example.

| Reference perturbation | Complete `poly-dev` rolls of 72 | Complete `poly-sensor` rolls of 72 |
|---|---:|---:|
| Shift | 52 → 72 | 59 → 72 |
| Shift and slight rotation | 48 → 72 | 50 → 71 |
| Shift, color gains and noise | 44 → 68 | 55 → 70 |

The small rotation adds `−0.0025 × (y − height/2)` to the sampling x coordinate and `0.0025 × (x − width/2)` to y. The color case applies blue, green and red gains of 1.13, 1.055 and 0.94 after interpolation. It then adds independent integer noise from −2 to 2 before rounding and clipping, using .NET Framework `new Random(347)` per reference in row-major BGR order. The revised detector matched every labeled die in these perturbations. Extra boxes caused the remaining failures.

### End-to-end decisions

These are single-frame predictions on the actual proposed boxes with the true die count supplied. An exact roll requires the correct type and value on every matched die and a released total. Wrong releases include any incorrect complete reading, even if the sum happens to match. Other rolls are withheld. The sensor rows use degraded copies of the development images. The three six-die numbering runs share 18 placements and differ in face labels. Keep them paired in comparisons.

| Synthetic batch | Exact rolls | Wrong rolls | Withheld | Wrong / accepted matched dice |
|---|---:|---:|---:|---:|
| `poly-test` | 100 → 106 of 120 | 1 → 1 | 19 → 13 | 1/404 → 1/406 |
| `poly-dev` | 55 → 55 of 72 | 0 → 0 | 17 → 17 | 0/233 → 0/233 |
| `poly-sensor` | 43 → 43 of 72 | 0 → 0 | 29 → 29 | 0/211 → 0/212 |
| `poly-neighbors-standard` | 4 → 7 of 18 | 0 → 0 | 14 → 11 | 0/90 → 0/94 |
| `poly-neighbors-reflected` | 3 → 5 of 18 | 0 → 0 | 15 → 13 | 1/84 → 1/87 |
| `poly-neighbors-scrambled` | 6 → 6 of 18 | 0 → 0 | 12 → 12 | 0/91 → 0/92 |
| `poly-analogue` | 32 → 32 of 48 | 3 → 3 | 13 → 13 | 3/148 → 3/148 |
| `poly-cal-dev` | 17 → 16 of 36 | 0 → 0 | 19 → 20 | 0/100 → 0/99 |
| `poly-cal` | 61 → 60 of 96 | 1 → 1 | 34 → 35 | 1/277 → 1/276 |
| `studio-close/dev/tight` | 19 → 22 of 36 | 1 → 1 | 16 → 13 | 1/128 → 1/130 |
| `studio-close/dev/contact` | 6 → 9 of 12 | 0 → 0 | 6 → 3 | 0/13 → 0/19 |

A slightly different box changes the pixels used to read the die. Two batches each lost one exact roll to abstention. On `poly-test`, raw matched proposals with both type and value correct rose from 416 to 418 of 420. On the 18 standard six-die scenes, 103 of 108 were raw joint matches but only seven rolls passed every check. The tight set included a wrong d4 value with the correct die type. Finding every box still leaves a substantial reading problem.

The invalid-roll checks in `poly-challenge/dev` and `poly-challenge/test` withheld 56/56 and 28/28 invalid totals. All 8 and 4 positive controls were read correctly. All 24 occluded or clipped rolls in `studio-close/dev/challenge` were withheld with the actual physical count supplied. The larger `poly-negatives/train` benchmark still released eight false totals among 594 invalid scenes, all eight involving clutter. The same scenes were wrong before and after the detector change. These data include training negatives and cannot establish safety on unseen objects.

One rejected trial allowed isolated weak color increases to expand ordinary boxes. A yellow square token slipped past the object guard when its proposed crop shifted by a pixel and grew two pixels taller. The revised detector keeps the earlier rectangle on that frame and the guard withholds the total. Small crop changes can still affect the guard.

The comparison used isolated builds of the same reader. During detector adjustments, the replay compared ordered rectangles and warning text on each frame and reran inference on changed scenes. Unchanged boxes and warnings reused the earlier result on the same image with the same frozen models. A separate check verified that an implementation optimization preserved all 1,853 sets of ordered boxes and warnings before the close-scene work. The two `studio-dev` batches were tested for detection alone.

### Reproducing the checks

Use the [reader build instructions](../guides/studio-desktop.md) from `dice-reader`. Keep the executable, model files and parity checks together. The focused fixtures in [DetectionTests.cs](../../dice-reader/checks/DetectionTests.cs) run in the normal self-test. They cover color changes, cast shadows, fragmented faces, adjacent objects, clipping and whole- and half-pixel camera shifts.

For a local batch that exists on disk, run the following in PowerShell. Change `$batch` to compare other folders and choose a fresh report directory each time.

```powershell
.\out\Check.exe test
$batch = '..\render-review\poly-dev'
$report = Join-Path 'out' ('detect-' + [Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $report | Out-Null
.\out\Check.exe detect $batch
$models = @(
    '--production', '--consensus', '--refine=out/refine.onnx', '--guard=out/guard.onnx',
    '--face=out/face.onnx', '--apex=out/apex.onnx', '--alternate=out/alternate.onnx',
    '--arms=out/arms.onnx', '--interior=out/interior.onnx', '--small=out/small.onnx',
    '--oriented=out/oriented.onnx'
)
.\out\Check.exe poly out/shape.onnx out/token.onnx $batch "$report/roll" trays @models
```

This command uses the Studio desktop models. The earlier four-model comparison used only the production, refinement and guard options. For the tightly spaced dice, set `$batch` to `..\render-review\studio-close\dev\tight`. For challenge batches such as `..\render-review\studio-guard-dev`, use `challenge` in place of `trays` on the last line. Challenge scenes can include deliberately invalid rolls. Review their rejection flags and positive controls separately. Timing from this comparison is unsuitable for throughput estimates because other work was running on the same host.
