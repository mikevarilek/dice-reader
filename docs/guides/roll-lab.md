# Try a synthetic roll

Open **Roll lab** in the frozen Studio reader to try one die of each type. The lab supplies the empty tray and expected count. To check automatic detection on mixed rolls, use [Capture’s full-tray replay](train-reader.md#check-the-detector). You can use the lab offline without a webcam, a Python environment or a Blender installation.

- Use **+** and **−** to select up to 12 dice, including repeats. **One each** and **Clear** change the selection. Press **Roll** to use it. **Random mix** chooses at least two different types and rolls immediately.
- Choose **Mixed colors** or a specific finish. **Retry values** keeps the numbers and changes the positions and angles. Change the finish first to try the same results in a different color.
- Click a die or a comparison row. **Show marks** outlines the known scoring inscriptions on the close-up. **Set face** changes just the selected die and reads the tray again. Pick **0 (scores 10)** for a d10 showing zero. On a d4, use the three small numbers beside the upper tip.
- **Camera** changes how the same settled roll looks to the reader. **Half size** switches between 1200 × 800 and 600 × 400 with any preset. Both changes take effect immediately and preserve the selected die.
- **Show boxes** switches the overlay on and off. The numbered boxes correspond to rows on the right. A dashed box identifies a missed die. **Back to reader** returns to the main window.

**Rolled** comes from the simulated dice. **Reader** shows what the mixed reader accepts from the image. A question mark means it withheld the result, so there is no total. **Wrong** includes a wrong type even if the number and sum are right. **Missed** and **Extra** compare the locations of the simulated dice and the detected boxes.

## Try different camera conditions

Select a die and switch the **Camera** menu while watching its close-up. Compare the same die under each condition. Switch back to **Clean** to see the original composition. The menu has no effect on a connected webcam.

| Preset | What changes |
|---|---|
| Clean | Uses the original tray and matching empty reference at the selected size. |
| Soft focus | Blurs fine detail and adds sensor noise, a small exposure variation and JPEG compression. |
| Light shift | Simulates warmer light entering from the right after the empty reference was captured. Includes mild blur, noise and JPEG compression. |

The [camera simulation](../../dice-reader/desktop/RollLabSensor.cs) processes pixels after resizing. The empty tray and occupied tray get separate noise and exposure variations. Their geometry stays aligned. Each roll has a repeatable sensor seed, so changing a face or switching back to a previous preset keeps the noise pattern stable. A new roll or retry draws a fresh seed independently of the dice. JPEG compression runs in memory. These approximations cannot predict the effects of a particular webcam, autofocus behavior, changing reflections or actual motion.

## Test a selection 20 times

Choose the counts, finish, camera preset and size, then select **Test 20**. Each trial draws new values and positions. The footer counts exact, wrong and withheld rolls as they finish. **Cancel** lets the current read finish and keeps the completed trials.

The lab opens the first wrong accepted roll, or the first withheld roll if there were no wrong totals or layouts. The picker and arrows revisit any completed trial. **Next issue** skips exact results. Every image and decision stays in memory, so navigation does not reroll the dice or repeat inference. **End test** keeps the displayed roll and discards the rest. You can then retry it, change one face or compare resolutions. **New roll** immediately replaces the test with a fresh roll.

## What this checks

The [desktop compositor](../../dice-reader/desktop/RollLab.cs) builds an image from [studio examples](../../render-review/studio-lab) and a common reference plate. Each finish has one rendering for every legal result, with one ordinary zero-based d10 and an apex-reading d4. The packer extracts the bodies and estimates soft contact shadows from a matched empty frame. The simulator changes positions and in-plane angles while keeping the dice separated. It reuses the same render for the same finish, type and value. There are no collisions or actual roll dynamics.

The lab passes the original image, empty reference, expected count and mixed reader to `Tray.Analyze`. That function finds and classifies each die before the lab draws the overlays. The comparison then pairs boxes one to one at intersection over union of at least 0.50. Every type, value and location must match, with no missing or extra detection and a total returned, for a complete success. The displayed time covers that one analysis call. It excludes composition, resizing, camera simulation and the interface.

These are demonstration assets. The examples can expose problems such as a wrong type with the right sum. They cannot estimate real webcam accuracy or measure the stability of a burst. Keep the sprite sheets and generated scenes out of model training, physical evaluation and personal calibration. The lab does not write captures, change the teaching profile or use a live camera as input.

## Developer reproduction

From the workspace root, use the existing [Blender studio](render-training-data.md) batch if present. The following command recreates it only in a fresh location. The local source batch used Blender 5.0.0, OptiX, seed 97843 and 36 samples. Rendering requires the developer setup and fonts listed in the studio guide.

```powershell
$lab = "render-review/studio-lab"
if (!(Test-Path -LiteralPath $lab)) {
    & "C:\Program Files\Blender Foundation\Blender 5.0\blender.exe" --background --factory-startup --python-exit-code 1 --threads 2 --python blender-dice/renderer/render_dataset.py -- --out $lab --group lab --poses 1 --samples 36 --seed 97843
}
```

Use Python with NumPy and Pillow to prepare the app assets. [The packer](../../dice-reader/release/pack_roll_lab.py) accepts the dedicated demo split. It requires all 60 results per finish. It refuses to replace an existing output directory. Verification regenerates the files in memory and compares their bytes against the local pack. A different source export or codec version may change the bytes.

```powershell
$assets = "dice-reader/out/RollLab"
if (!(Test-Path -LiteralPath $assets)) {
    python -s -B dice-reader/release/pack_roll_lab.py $lab $assets
}
python -s -B dice-reader/release/pack_roll_lab.py $lab $assets --verify
```

The four sprite sheets, empty tray and manifest occupy about 10.6 MiB in the original build. Use the [Studio build instructions](../../DEVELOPMENT.md#build-the-windows-app) and staged models. Run the following from `dice-reader` after building. The test writes reports to `out/rolllab-report`.

```powershell
.\out\Check.exe rolllab
```

[RollLabTests.cs](../../dice-reader/checks/RollLabTests.cs) exercises the modal dialog, count limits, repeats, same-value retries, half resolution, the zero face, unchanged neighboring pixels, close during inference, equal-sum errors and missed or extra boxes. It checks the batch counts, cancellation, navigation, retention of original results and separation across 144 random arrangements. A neutral target checks edge alignment, changes in color, independent noise, and reproducibility. The demonstration replay shuffles all 240 supplied sprites with seed 107213 into 40 six-die scenes, reads each scene at both resolutions on **Clean**, and writes [the comparison CSV](../../dice-reader/out/rolllab-report/results.csv). These are paired views of the same 40 scenes. A different model or compositor build can produce different outcomes.

## Export the fixed development trays

To compare reader builds on identical images, run this command from `dice-reader` after packing `out/RollLab` and building the checker.

```powershell
.\out\Check.exe labimages
```

[LabImages.cs](../../dice-reader/checks/LabImages.cs) uses the desktop compositor without loading a model. It exports [rolllab-dev](../../render-review/rolllab-dev) once. Running it again checks the bytes of every expected PNG and the manifest without replacing any files. The original batch has 101 distinct 1200 × 800 PNGs, including a shared empty reference. The images take about 82.6 MiB. The manifest includes a SHA-256 digest for each PNG. Its original SHA-256 is `3e3d55a9c3bb6cd93c7f01f43319724e2ec3e328ccbcd89357ae424ebf4ff0c0`. Reproduction depends on the packed assets, Windows image codec and framework random number generator.

| Series | Seed | Rolls | Selection |
|---|---:|---:|---|
| `replay` | 107213 | 40 | Same full-size rolls as `rolllab`, six dice each, every sprite used once |
| `mixed` | 402917 | 40 | One each of d4, d6, d8, d10, d12 and d20 in assorted finishes |
| `shell` | 170616 | 20 | Two d8s and one d10 in the pale marbled Shell finish |

Use the `lab` group in [the checkpoint evaluator](../../dice-reader/evaluation/evaluate_checkpoint.py) to evaluate the trays. The first row of `scenes.jsonl` is the empty tray paired with itself. The next 100 rows contain 540 dice in total. The export labels every row as `source=synthetic` and `split=demo`. All three series draw from the same sprite pack. Keep them together as a separate development diagnostic and exclude them from training and blind evaluation.

The boxes come from the authored silhouettes and scoring marks transformed with the sprites. `die_xywh` rounds the body bounds out to integer pixels. `mark_xywh` bounds the projected scoring rectangles, including all three d4 tip labels, so it can include more background than a tight visible ink mask. Use that distinction when interpreting oracle crops. All 240 replay labels, finishes and die boxes matched the original full-size replay CSV. All 540 scoring regions fit their dice and all body boxes were disjoint within each roll.

## Reproduce the release camera sweep

The [recorded results](../reports/studio-results.md#actual-roll-lab-code-on-the-development-pc) use a separate [script](../../dice-reader/evaluation/benchmark_roll_lab.ps1) that loads the frozen Windows assembly and its model files, checks the package digests and calls the same scene composition and reading methods. This developer test changes no application files. It requires Windows PowerShell and the original release tree. Use a fresh CSV path from dice-reader.

~~~powershell
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\evaluation\benchmark_roll_lab.ps1 -Rolls 240 -Seed 642193 -Output out/evaluations/studio/practice-next.csv
~~~

The [reference CSV](../../dice-reader/out/evaluations/studio/practice.csv) records one line for each of six paired views of each roll. A correct sum with a different type is still a failure. Two such errors occur on Light shift. Use separate full frames, such as the [custom Blender requests](../../blender-dice/CUSTOM_ROLLS.md), to test new artwork and viewpoints.
