# Studio timing and stationary rolls

## Studio release

Studio [held its first decision](../../dice-reader/out/evaluations/studio/final-sequence.log) on all 72 synthetic rolls without another analysis during 1,068 stationary polls. It read 52 rolls exactly and withheld the other 20 totals. The [six-die and twelve-die examples](../../dice-reader/out/evaluations/studio/final-live.log) took 1.53 and 2.57 seconds to confirm with the released weights, including the upright numeral model.

[Sustained CPU load](../../dice-reader/checks/StudioLive/README.md) could still prevent Studio from reaching a decision. That study also tests consecutive throws and changes to a face in place. The tables below cover earlier checkpoints. For Capture’s behavior on a recorded webcam roll, see the [4K replay](../../dice-reader/STATUS.md#camera-checks).

## Live loop with six and twelve mixed dice

From `dice-reader`, use a built [desktop package](../guides/studio-desktop.md) in `out/DiceReader` with its mixed models and sample images. Rebuild the check executable if needed. The [live check](../../dice-reader/checks/StabilityTests.cs) needs no physical camera, personal profile or render batches.

```powershell
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\build.ps1 -ChecksOnly
.\out\Check.exe live
```

The check feeds the [camera timer callback](../../dice-reader/desktop/ReaderForm.cs) a fresh copy of the six-die demo at each poll. It repeats the run with two copies side by side, including the same change to the empty reference. It verifies the die types and values in left-to-right order, totals of 40 and 80, and that locking stops even frame acquisition. Two unused alpha bytes identify each exposure. The displayed frame must be the earlier image used for inference. A subsequent fresh frame must have passed the motion checks. A run times out after 30 seconds.

Elapsed time starts after loading the models and running the demo. It includes waiting between ticks, copying pixels, preparing the preview, motion checks, detection and Windows ML CPU inference. The check runs the callback directly on the UI thread with at least the nominal 110 ms between poll starts. It excludes actual camera capture, painting and normal event dispatch. Repeating the same dice measures workload. It adds no independent accuracy samples.

One run under concurrent development load on Windows x64, AMD Ryzen 7 5800, produced the following results before the additional oriented model was enabled. The longest interval stayed below the 800 ms stale-stream limit even when the entire read took several seconds. Rerun the command for timing with the current package and hardware.

| Input | Held total | Elapsed | Time inside callback | Polls | Longest gap | Displayed exposure |
|---|---:|---:|---:|---:|---:|---:|
| 1200 × 800, six dice | 40 | 2,917 ms | 2,215 ms | 18 | 316 ms | 13 |
| 2400 × 800, twelve dice | 80 | 6,142 ms | 5,146 ms | 35 | 243 ms | 26 |

The isolated build used SHA-256 prefixes `3B92196BBFF0` for Check.exe, `F553DA5A9F73` for mixed.png and `B0FCEF4256E1` for mixed-empty.png. Model prefixes were shape `E82E6ECBAF3E`, token `2CD7FCC80146`, refine `CA8B0590F696`, guard `D4CCD717EA9D`, face `AAA26949B22B`, apex `DB06023C7DBB`, alternate `C1E7C5C29A46`, arms `B1970155FE0F`, interior `7F15B62CC012` and small `9CA91740C389`.

### Why long reads used to restart

The previous timer discarded any unlocked result taking over 800 ms. The next call to [Burst.Ready](../../dice-reader/desktop/Tray.cs) independently discarded old votes after the same interval. At a simulated 100 ms per die, twelve sequential predictions cost 1,200 ms. Even a motionless image could never accumulate three votes. A final fast vote could also freeze the old image before checking whether the dice had moved during inference.

Studio keeps one full-resolution source image per observation. It checks the 80 ms work budget after detection and after each die, then yields to the next camera poll. It watches die patches from the start and accepts a completed observation only on a fresh stationary frame. Confirmed motion, resets and stale input discard pending work. The displayed, inspected and saved prediction uses the actual analyzed exposure. Automatic tracking can still update the preview. A locked result stops the timer.

The deterministic checks in `.\out\Check.exe test` simulate twelve predictions at 100 ms each using scripted labels. They reach a decision on poll 39, 4,180 ms after the first poll. A uniformly unclear roll stops after seven observations. Other checks use the numbered-d6 demo with a virtual clock to interrupt a pending lock by motion or missing frames, change the expected count mid-read and verify a manual reroll. These checks leave the 800 ms limit intact. A single model evaluation or driver call that blocks longer than that can still interrupt the vote. Motion completely between polls, a driver repeating stale pixels under new timestamps and real webcam exposure behavior remain untested.

### Numbered d6 regression

The revised detector changed the height of one demo box from 137 to 138 pixels. That shifted the numeral search enough to introduce a competing candidate. [Numerals.Predict](../../dice-reader/desktop/Vision.cs) now checks adjacent crop widths for an otherwise acceptable boxed d6. A disputed reading needs two uncontested confirmations of the same mark. A clear reading needs one. If both neighbors abstain on a clear reading it widens the check once. An accepted contradiction blocks the result. This can require up to five crop evaluations per die. The mixed models and the single-crop probe without a supplied box do not use this check.

The following development comparison held the detector (`E3FC169E4487`) and marks model (`25307E9D8978`) fixed. The before and after versions of Vision.cs were `B457BE5CA405` and `AFA16ECE5C97`. Run `.\out\Check.exe trays fresh` for the current column with the [numbered d6 batches and parity fixture](numbered-d6.md) present. The command rewrites `out/evaluations/desktop/scenes.csv` and `out/evaluations/desktop/fresh.csv`. These are single-frame synthetic tests with the true die count supplied. Matching used 0.50 intersection over union and the full layout rule in [TrayTests.cs](../../dice-reader/checks/TrayTests.cs).

| Batch | Matched, extra | Correct raw | Accepted dice, wrong | Exact rolls | Wrong totals | Withheld |
|---|---|---:|---|---|---|---|
| numbered-d6, seed 1207 | 160/160, 0 | 148 | 122, 0 → 122, 0 | 10 → 11 of 40 | 0 → 0 | 30 → 29 |
| replay, seed 8103 | 320/320, 0 | 302 | 254, 1 → 251, 0 | 29 → 28 of 80 | 1 → 0 | 50 → 52 |

Both versions found no candidates in all eight empty controls. The five-die demo again holds 19. The ambiguous red close-up remains withheld. One correct roll was lost in the second batch and one gained in the first. Both batches informed this change. These results do not measure transfer to a physical tray.

## Stationary sequence replay in automatic mode

[Generator](../../dice-reader/evaluation/simulate_roll_sequence.py) · [C# replay](../../dice-reader/checks/SequenceReplay.cs) · [Live decisions](../../dice-reader/desktop/Tray.cs)

This paired development check compares the first eligible single-frame reading with the first decision from the same live burst. It then keeps polling in automatic mode to see whether the held decision survives a stationary tray and clears on the next layout. The default locked UI stops polling after the first decision. This check exercises the engine directly and leaves the UI and camera out of the loop.

### Reproduce

Start in `dice-reader` with the original `../render-review/poly-dev` batch and the built desktop models in `out/DiceReader`. Use Python with NumPy and Pillow for generation. The replay uses the same C# build tools as the desktop checks. The command rewrites `out/evaluations/desktop/sequence.csv` and `out/evaluations/desktop/sequence-frames.csv`.

```powershell
if (!(Test-Path -LiteralPath ../render-review/poly-sequence)) {
    python -s -B evaluation/simulate_roll_sequence.py
}
python -s -B evaluation/simulate_roll_sequence.py --verify
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\build.ps1 -ChecksOnly
.\out\Check.exe sequence
```

Generation refuses an existing output directory. Verification regenerates the bytes in memory. Python 3.12.14, NumPy 2.3.5 and Pillow 13.0.0 reproduced the entire 28.4 MiB replay byte for byte. Codec and library differences can change JPEG bytes. The [settings](../../render-review/poly-sequence/settings.json) record the source manifest SHA-256, seed 62173 and reference parameters. The [sequences](../../render-review/poly-sequence/sequences.jsonl) retain frame parameters, source IDs, scaled box labels and successors.

### Inputs and timing

These are 72 synthetic development rolls reused from the [single-frame sensor experiment](camera-simulation.md), with 12 rolls of each count from one through six. The 252 dice comprise 40 d4, 36 d6, 37 d8, 51 d10, 39 d12 and 49 d20. Each surface (mat, hide, felt) also has one empty control and an independently processed empty reference. The 1,950 observations and three references had distinct JPEG hashes. All 1,950 decoded observation arrays were also distinct.

- Resize the 960 × 640 render to 456 × 304 with Lanczos filtering. The shorter die box side ranges from 53 to 95 pixels after rounding.
- Per sequence, choose base exposure within ±0.16 EV, opposing red and blue gain shifts within ±3%, Gaussian blur radius 0.35–0.65 pixels and JPEG quality 76–90. Apply slow sinusoidal drift of ±0.045 EV, ±0.4 percentage points of color gain and ±0.065 pixels of blur. Add new independent per-channel Gaussian noise each frame with a sequence standard deviation between 1.5 and 3.5 on an 8-bit scale. Vary quality by up to one and encode once with 4:2:0 chroma subsampling.
- Ticks 0–21 share the same layout at a simulated 110 ms interval. Ticks 0 and 1 add decreasing exposure and blur to simulate settling. Tick 4 adds a Gaussian flare of up to 95 levels near one die center or the middle of the empty tray. Tick 14 shifts the whole image one pixel left and one down. Ground-truth boxes follow this shift.
- Ticks 22–25 show a different layout on the same surface, cycling to the next source scene. These four frames test motion release only. Each starts from the replacement render with the current stream's sensor profile. Changes include transitions onto and off empty trays.

This approximates focus drift, noise and compression. It does not simulate rolling physics, rolling shutter, hands, real autofocus or same-position rerolls. The source is a fixed rendering per layout. Repeated frames add no independent rolls to the denominator.

### What counts

Supply the true positive die count and a separate empty reference. Empty controls request one die so any claimed total is false. The reader infers boxes, types and values. The synthetic labels also place the flare, outside the reader. Use the production `PolyReader("out/DiceReader")`, without training or adjusting thresholds.

Start each stream with a fresh `Burst`. Call `Ready` on each distinct frame using its synthetic timestamp. Analyze only eligible, undecided stationary frames with `Tray.Analyze`. Pass those same reads and pixels to `Confirm`. Save the first eligible read before consensus and the first non-null `Decision` after consensus. Provisional reads are never counted as commitments. Keep calling `Ready` in automatic mode and record any loss of the original decision, even if the replacement happens to have the same sum. A decision can also hold a request to check the dice while showing no total.

- **Exact** requires a total and the correct number of accepted dice. Match predictions one to one in descending bounding-box intersection over union, at least 0.50. Every matching pair must have the correct type and value.
- **Wrong** means a total was returned but that full-layout check failed. **Withheld** means a read or commitment without a total. **None** means the stream ended before any eligible read or commitment, respectively.
- The summary CSV records counts, boxes, decisions and timing per stream. `d8=5+@x.y.w.h` means accepted and `?` means rejected. The matched, type and joint columns count correct pairs regardless of acceptance. A withheld commitment may replace unstable labels with unknowns. Bad accepted dice include extras. `analyses_to_lock` includes all analyses through first commitment, or through tick 21 if none occurred.
- `lost_polls` counts stationary polls after commitment where the original decision was no longer held. `release_probe` is 1–4 for the first change frame that cleared the decision present at tick 21. A value of −1 means it either never cleared or there was no decision to test, distinguished by `decision_at_end`.
- The per-frame CSV records readiness, motion, model calls, raw outcomes and held state. Processing time covers `Ready`, any analysis and `Confirm`. It excludes frame decoding, UI work and CSV logging. The simulated clock does not adjust for slow processing, so ticks to commitment are not measurements of live wall-clock latency.

### Baseline before camera shift compensation

The commands above used a Windows x64 AMD Ryzen 7 5800 CPU, the production weights listed in [release.sha256](../../dice-reader/checks/release.sha256), and these SHA-256 prefixes. The check executable was `AF3A4F8A8032`, the original `Tray.cs` was `8B3C3BFBB7E9`, and the shape, token, refinement and guard models were `9AE26C5E522E`, `1320BB8D4A5C`, `F0473C1EE0DE` and `E5438C88C839`. The original summary CSV SHA-256 began `9E5C7B86F64A`. Subsequent runs of the commands above use the current build.

| On the same 72 nonempty rolls | First eligible | First commitment |
| --- | ---: | ---: |
| Exact total and every die correct | 45 | 44 |
| Wrong accepted roll | 0 | 0 |
| Withheld | 27 | 28 |
| No decision | 0 | 0 |
| Matched dice out of 252 | 252 | 252 |
| Extras | 0 | 0 |
| Correct type | 252 | 213 |
| Correct type and value | 232 | 212 |
| Accepted individual dice | 218 | 213 |
| Wrong accepted individual dice | 1 | 1 |

Consensus rescued no withheld rolls. One initially correct d20 showing 7 became uncertain in `77417_mat_tray_002`. The first commitment read every die correctly and returned a total on 10, 10, 9, 7, 7 and 1 of the 12 rolls at each count from one to six. Both columns include one d4 showing 2 misread as 4 on `77417_felt_tray_005`. Uncertainty about a d20 in that roll prevented a wrong total. The 39 missing type labels at commitment reflect suppressed unstable readings. The initial raw output is the useful comparison for classifier performance.

All first eligible reads occurred at tick 2. The first commitment took three analyses on 43 rolls (tick 5), four on one roll (tick 6), and seven on 28 rolls (tick 9). Each empty control briefly detected the synthetic flare at tick 4 as a 22–23 × 15 pixel candidate. All three were rejected for size. None returned a false total. Each committed to an empty-tray warning after ten analyses across multiple attempts. Across 404 analysis calls, median processing was 67 ms and the 95th percentile was 138 ms under concurrent development load. Those timings include the camera motion comparison on the corresponding frames.

**Automatic mode retained just 57 of 72 initial decisions.** Across 1,039 subsequent stationary polls, the original decision was absent on 120 polls. The single tick 14 camera bump invalidated ten exact and five withheld decisions. This caused 45 extra analyses, all on ticks 19–21. Nine rolls committed again, leaving six still polling by tick 21. All 66 nonempty rolls with a decision still present cleared it on the first change probe. The three empty controls cleared theirs on the third probe.

An independent NumPy reproduction of the sampling and pixel comparisons explained all 15 losses. At tick 14 the thumbnail alone showed 62 local changes and ten quiet frames, with no large changes. Seventeen 36 × 36 die patches crossed both large-motion thresholds on the 15 failed rolls. Their worst patch per roll had 131–180 strongly changed pixels and 71–205 coherent windows, exceeding limits of 129 and 64. Sampling the entire observation and **every** patch at the single known camera displacement (−1, +1) restored a quiet comparison on all 72 rolls. This diagnostic used the known injected offset. An actual fix must estimate motion without labels and preserve sensitivity to one moving die.

These results motivated a change to automatic tracking. Treat this corpus as development data for that change. Test physical motion and stationary webcam footage separately.

### Revised automatic tracking

[Before](../../dice-reader/out/evaluations/desktop/sequence-before.csv) · [After](../../dice-reader/out/evaluations/desktop/sequence.csv) · [Frame log](../../dice-reader/out/evaluations/desktop/sequence-frames.csv)

When a patch indicates large motion and the full view does not, the tracker looks for one common translation of at most one source pixel on either axis. The same offset must restore a quiet comparison in the global thumbnail and every die patch. This demotes a bump to local motion. Persistent local motion still invalidates the result. No reference offsets are supplied.

| Automatic mode on the same 72 development rolls | Before | After |
|---|---:|---:|
| First decisions retained through the stationary period | 57 | 72 |
| Stationary polls after commitment | 1,039 | 1,039 |
| Repeat analyses after commitment | 45 | 0 |
| Rolls left without a decision at the end | 6 | 0 |
| Cleared on first changed frame among rolls with a decision | 66/66 | 72/72 |

All three empty controls cleared on the third changed observation. The first decision was unchanged on every stream. There were 44 exact nonempty rolls, 28 withheld and zero wrong totals. One accepted d4 was still wrong within a withheld roll. The revised run made 359 analyses across all streams. Median and 95th percentile time per analysis frame were about 69 and 146 ms. This includes motion comparison and excludes camera capture. The same replay motivated and exercised this change. It does not establish performance under sustained shake, real hands or rapid consecutive throws.
