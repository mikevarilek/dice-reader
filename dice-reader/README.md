# Read and label dice

Run [DiceReader.exe](out/capture/DiceReader/DiceReader.exe). Capture automatically opens the first camera Windows lists. If it cannot start, connect a camera or check camera access, then press **C** to retry. You can also press **O** to open a photo or choose **More tools** then **Demos**. Demo labels stay marked as synthetic.

## ML detection

Capture uses a local model to find numbered d4, d6, d8, d10, d12 and d20 dice. Keep all 13 model files beside the EXE. The reader can start with dice in view.

**Check the count before trusting a total.** A small, overlapping or camouflaged die can disappear from the sum. See [annotated examples](out/evaluations/locator/index.html) and [test results](STATUS.md#ml-detection). Developers can [build the app](../README.md#build-from-git) or [train the detector](../docs/guides/train-reader.md#train-the-capture-detector).

## Read a roll

1. Aim the camera straight down. A plain, contrasting surface works best. Use **More tools** to select a smaller tray area if needed.
2. On a printed mat, remove all dice and hands, let the image settle and click **Set empty tray**. Retake the photo if the camera, mat or lighting changes. Capture can use the photo to recover missed dice when enough of the background still matches.
3. Roll with space between the dice. Check the boxes and values when the result appears. If a die is missing, separate the dice or move the camera closer.
4. Roll again when ready. Movement releases the held result. **Ctrl+R** starts a new roll explicitly in either view.

| What you see | What happens next |
|---|---|
| **Waiting for a still roll** | Capture checks for movement. If the dice have stopped and the message stays, press **R** or click **Read now**. This reads one fresh frame without saving or confirming it. |
| **Reading dice** | Capture checks up to three photos. Two strong, matching layouts can finish early. |
| A held reading | Capture keeps the strongest photo supporting the decision and watches for movement. Press **Space** to review that photo. |

Capture can also learn a background from a steady, clear tray. It checks for small objects and waits for movement before using that view as a reference.

## Collect camera photos

Press **Space** to start labeling. Each launch gets a session ID automatically. Repeated views of one roll keep their roll ID. All camera photos join one local pool. Capture leaves training and comparison decisions to the [trial tools](../docs/guides/capture-trials.md#decide-which-dice-to-set-aside).

After review, check **Capture intake** → **Backgrounds** for unfamiliar surfaces. Ask Codex to [train on approved rolls](../skills/train-captures/SKILL.md) to include matched Blender dice and reviewed surfaces in a separate trial. Run `Review Dice.cmd --verify` for blind first-photo checks. Each training epoch covers the eligible detector and reader examples. See the [trial guide](../docs/guides/capture-trials.md) for model selection, preview builds and rollback.

Set and die IDs are optional here. Use **Ctrl+D** or add them later in Review Dice. Reuse a name such as `jade` for the same physical set across sessions. If you want to compare different sets, restart the reader between them so they can be separated.

## Label a snapshot

1. In automatic mode press **Space** to label the exact photo behind the result. If a read is still in progress, Capture waits for the decision. Use **Shift+Space** for a fresh photo. This ignores the first 0.8 seconds after the keypress and waits for at least four frames spanning half a second without significant motion. **Esc** cancels either wait. Both time out after eight seconds.
2. A held photo keeps its suggestions. A fresh photo gets its own reading and may differ from the live result. Check the amber box. **Enter** confirms a suggestion. To correct it, use **Tab** or **Shift+Tab** to change the die type, then enter the printed number. Read a d4 at the raised tip. A d10 printed 0 scores 10.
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

Camera snapshots record lens settings even when the [angle guides](#angle-guides) are hidden. In `prediction.json`, `camera_lens` contains the horizontal, vertical and diagonal fields of view in degrees, focal lengths and optical center in full-frame pixels, and the calibration source. Capture prefers a manual correction for the current view, then checks the camera. The source distinguishes measured distances, a typed angle, frame or format calibration, and estimates from the driver.

Each prediction and confirmed die has a `view_angle_deg` measured from the lens axis to the center of its box. Moving the box in Capture or Review Dice recalculates the angle using the tray offset. The approved export keeps this information in `assisted.json`. Without calibration the lens and angles are `null`. You can still label the roll. Older files may lack these fields.

To label an extra distracting object, press **A**, draw its box and press **N**. The app saves those regions in `no_die_boxes`. Saving labels does not retrain the reader. See [an example](out/evaluations/capture/no-die.png).

For everyday use, confirm or correct the values you can see. Ask Codex to [process new captures](../docs/guides/review-loop.md#process-new-captures) for independent readings, likely die matches and recommendations for Blender. You can fill in missing boxes and IDs later through [Review Dice.cmd](../Review%20Dice.cmd). The [review guide](../docs/guides/review-loop.md) covers agent drafts, approval history, grouped references and recovery from damaged files. For independent boxes, enter the set ID and drag a new rectangle directly over the current suggestion. Use **M** to mark the readable numeral. Moving or resizing a suggestion still counts as assisted. **A** adds a die and keeps the current suggestion for later review. [Collect physical rolls](../docs/guides/physical-rolls.md) explains how to separate tests from training.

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

## Angle guides

In automatic view, click **Angle guides** or press **G**. Aim the camera straight down. The dashed circles estimate where the line of sight reaches **10°, 20° and 35°** from the camera axis. The angle beside each reading uses the center of its box. These are positioning aids. They do not predict accuracy, reject dice or change saved photos.

Press **G** to use your camera’s settings immediately. **Angle guides** shows what the camera reported and lets you change it. Capture checks the video frames and the selected camera format first. If those lack calibration, it asks the Windows driver for the current viewing angle or lens information. A camera-wide estimate can be off if the video is cropped.

If the camera supplies no usable settings, the reader asks for two measurements. Use inches or centimeters for both.

1. Measure across the mat from the left edge of the full camera picture to the right edge. Include any area outside a selected tray.
2. Measure straight down from the lens to the mat.
3. Click **Show guides**. Press **G** to hide or restore the rings for this view.

If you know the angle for the current zoom, **Enter a known angle** accepts the diagonal (corner to corner) or horizontal (left to right) value. Recheck the guides after changing the camera settings or zoom. Photos need their own measurements.

Moving the camera closer shrinks the physical area inside a ring. The visible width of the mat shrinks in the same proportion, so the ring stays the same size on screen when the lens and zoom stay fixed. A selected tray clips the rings without moving their center to the middle of the crop.

With a tilted mount, the angles are relative to the lens axis and can differ from the angle to the mat. Wide-angle distortion and digital cropping can affect the estimates. For a cropped photo, use the field of view of that image. [See an example](out/evaluations/capture/angle-guides.png), [simulated camera settings](out/evaluations/capture/guide-auto.png) and [the measurement steps](out/evaluations/capture/guide-settings.png).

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
