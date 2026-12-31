# Read and label dice

Run [DiceReader.exe](out/capture/DiceReader/DiceReader.exe). Capture automatically opens the first camera Windows lists. If it cannot start, connect a camera or check camera access, then press **C** to retry. You can also press **O** to open a photo or choose **More tools** then **Demos**. Demo labels stay marked as synthetic.

## ML detection

Capture uses a local model to find all six dice shapes. Keep all 13 model files beside the EXE. You can start with dice in view. For a printed mat, clear the tray, click **Set empty tray**, then roll. Retake that photo if the camera, mat or lighting changes. Capture checks whether enough of the scene still matches before using the reference to recover missed dice.

**Check the count even when a total appears.** A small, overlapping or camouflaged die can disappear from the sum. Separate the dice and frame the tray more tightly if needed. Compare [annotated examples](out/evaluations/locator/index.html) and [test results](STATUS.md#ml-detection). See [build instructions](../README.md#build-from-git) and the [training recipe](STATUS.md#reproduce-the-detector-comparison).

## Read a roll

Point the camera down at a plain, contrasting surface. Roll the dice with room between them. The app counts the dice it finds, waits for a stable reading and watches for movement. Roll again when ready. **Ctrl+R** starts a new roll explicitly in either view. In **More tools**, Capture also watches for changes before an empty reference is available.

Capture checks a steady, clear tray for small objects and waits for movement before using that view as a background. If the mat itself gets boxes, remove all dice and hands, wait for the image to settle and click **Set empty tray**. You can also choose **More tools** to select a smaller tray area.

**Waiting for a still roll** means Capture is checking movement. **Reading dice** means it is checking up to three photos in the background. Two strong, matching layouts can finish early. Capture keeps the strongest photo supporting the winning layout. It monitors movement without repeatedly classifying a held result. If the dice are stationary and the reader keeps waiting, press **R** or click **Read now**. This checks one fresh frame without saving a photo. Check the result carefully because it has no confirming votes. Movement restarts automatic reading.

**Check the count and values.** A missed die can leave a plausible partial total. A stationary result can still be wrong. Printed numbers on d4, d6, d8, d10, d12 and d20 dice are supported.

## Start a camera session

Choose **New session** (**Ctrl+Shift+R**) or wait for the first camera snapshot to prompt you. Choose **Training** for photos you want to learn from. Use separate sets and sessions for [comparison and final tests](../docs/guides/capture-trials.md#decide-which-dice-to-set-aside).

Enter all set or tray IDs for this session, separated by commas. For example, `jade, red-2, mat` uses `jade` by default. Use lowercase letters, digits, underscores and hyphens. Capture saves the assignments in `local-data/splits.json` before the first camera photo. Use **New session** to switch groups or add another set.

## Label a snapshot

1. In automatic mode press **Space** to label the exact photo behind the result. If a read is still in progress, Capture waits for the decision. Use **Shift+Space** for a fresh photo. This ignores the first 0.8 seconds after the keypress and waits for at least four frames spanning half a second without significant motion. **Esc** cancels either wait. Both time out after eight seconds.
2. A held photo keeps its suggestions. A fresh photo gets its own reading and may differ from the live result. Check the amber box. **Enter** confirms a suggestion. To correct it, use **Tab** or **Shift+Tab** to change type and type the printed number. Read a d4 at the raised tip. A d10 printed 0 scores 10.
3. Review every die, including any the reader missed. When all boxes are done, press **Enter** again to save. Choose **Save no dice** only when the photo contains no dice.
4. Wait for the live view before rolling again. The camera pauses while you edit. **Space** reopens your latest corrections for an unchanged roll. Motion or a stale camera feed clears them.

| Key | Action |
|---|---|
| **N** or **No die** | Cross out a box containing no die and move on. It contributes nothing to the count or total. |
| **U**, then **Enter** | Keep a real die whose value is unreadable. |
| **A** | Add a missing die. You can also drag a box on the photo. |
| **Arrows** / **Shift+arrows** | Move or resize a box. Hold **Ctrl** for one-pixel steps. |
| **M** | Switch between the die and its scoring ink. Editing the outer box clears the ink box. |
| **Delete** / **Ctrl+Z** | Skip a box or undo the last action, including a skip or **No die**. |
| **Ctrl+D** | Edit the default set and lighting. Use **Die set** to override the default for this box. Enter a **Die ID** such as `blue-1` and reuse it for later views of that die. **Enter** advances through the fields. |
| **Ctrl+S** / **Esc** | Save labels or exit review. Press **Esc** again to discard edits. |

**Save draft** appears if you skip any boxes. Capture withholds the total and keeps this frame out of empty tray detection. Use **Space** to finish the same roll, or finish a training draft in Review Dice. For comparison rolls, use **Ctrl+Z** to resolve skips before saving. A later snapshot cannot replace the first one for scoring.

The app saves the original photo before review. This checkout writes to `local-data/captures/<session>/<frame>/` at the project root. A copy outside the project uses `%LOCALAPPDATA%\DiceReader\captures\`. Keep the entire folder. The photo is `frame.png`. Capture stores its reading and any separate live decision in `prediction.json`. Your confirmed labels go in `annotation.json`.

The prediction includes the reader version, SHA-256 hashes of the executable and all thirteen models, the camera mode and the settings the driver reports at save time. Controls such as focus, exposure, gain and white balance vary by camera. Automatic settings may change between the exposure and the save, especially on a paused frame.

You can also draw a box around a distracting object and press **N**. The app saves those regions in `no_die_boxes`. Saving labels does not retrain the reader. See [an example](out/evaluations/capture/no-die.png).

For everyday use, confirm or correct the values you can see. You can fill in missing boxes and IDs later through [Review Dice.cmd](../Review%20Dice.cmd). The [review guide](../docs/guides/review-loop.md) covers agent drafts, approval history, grouped references and recovery from damaged files. For an independent box study, enter the set ID, draw new boxes with **A** and mark each readable numeral with **M**. Adjusted suggestions still count as assisted. [Collect physical rolls](../docs/guides/physical-rolls.md) explains how to separate tests from training.

Open **Capture plan** in the review page for missing faces and conditions. You can [train and compare a candidate](../docs/guides/capture-trials.md) on separate development rolls without replacing the installed reader.

## Webcam controls

| Camera format | Guidance |
|---|---|
| 3840 × 2160 (4K) | Preferred for collecting training photos and covering a large tray |
| 2560 × 1440 | Recommended for everyday use |
| 1920 × 1080 | Provisional minimum at 15 fps |
| Smaller or slower | Unsupported. Capture shows a warning and keeps running. |

Aim straight down and focus on the print. Try to keep the shorter side of every detected die box at least **100 pixels**. A warning below that target leaves the reading intact. Move the camera closer or narrow its field of view. Selecting a tray area alone adds no detail. A missed die has no box to measure.

Capture checks the full delivered image size and the frame rate reported by the selected mode. It flags unknown rates separately. The live preview can update more slowly. Capture respects your saved format, even when it falls below the minimum. Otherwise it prefers a qualifying 4K mode, then 1440p, then 1080p.

Press **C** to stop the camera, choose another from the list and press **C** again to start it. Open **Camera settings** while the camera is running. Select a format and check **Receiving** for the actual resolution. Clear **Auto** next to **Exposure** if available. If the preview lags at 4K, try 1440p or 1080p. Check for blur after changing exposure.

## Live results

For a saved image use **O**. **More tools** offers manual reference and count controls, tray selection, locking and personal calibration. A locked or paused frame stays fixed when you press **Space**. **Back** returns to automatic mixed dice.

[Original Studio controls](../docs/guides/studio-desktop.md) · [Build instructions](../README.md#build-from-git) · [Test results](STATUS.md)

## Replay a camera recording

After building Capture, run this from the repository root with a local progressive BT.709 recording. Choose a new output filename on each run.

```powershell
$video = Read-Host "Path to a local camera video"
python dice-reader/evaluation/replay_video.py $video dice-reader/out/evaluations/capture/replay.jsonl
```

The [Windows replay tool](evaluation/replay_video.py) uses Media Foundation and the Capture checker. It samples about ten frames per second, temporarily using about 119 MiB per second of 4K footage. It removes the temporary frames after replay. The log records input and selected frame times, decisions, processing delays and completed predictions. Check peak lag before interpreting a timing result. Use `--offset-ms 50` for another sampling phase. Use `--reference` only if the first sampled frame is a clear tray. The video and logs stay local.
