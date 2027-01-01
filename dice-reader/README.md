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

## Record a test video

**Recording includes the entire camera frame, even outside a selected tray.** Check what is visible first. Recording is off until you start it.

1. Wait for live video. Press **F9** or click **Record**. The red **Stop** button shows elapsed video time. Recording targets 30 fps at the delivered resolution. The title bar shows the measured rate and the number of frames skipped by the encoder. The reader still checks the latest image about ten times per second. It leaves out audio, controls, guides and boxes.
2. Include a few seconds of an empty tray, then roll, let the dice settle and pick them up. Press **F8** to flag a problem. Press **Space** to review the original photo and save corrections. Video pauses while you label.
3. Press **F9** again. Wait for the save message, then click **Recordings**. Switching to More tools, opening camera settings, disconnecting or closing the app also ends the clip.

Capture prefers a supported mode at 30 fps or higher, then favors higher resolution. A saved camera setting takes priority. If your camera delivers fewer than 30 frames per second, the clip keeps that slower timing. Faster cameras supply up to 30 distinct frames per second.

Each run has its own folder under `local-data/recordings/` or `%LOCALAPPDATA%\DiceReader\recordings` for a portable copy. Keep `roll.mp4` and `events.jsonl` together. The timeline records the session, camera settings, tray, frame times, flags and reader predictions. Snapshot entries link to the original photo by frame ID. A missing `image_ms` means the selected exposure wasn't recorded.

Clips stay on disk until you remove them. Recording uses Windows H.264 compression, so keep the original photos for training. A slow encoder can skip frames to keep live reading responsive. Check the dropped count before using the clip for timing. A file named `roll.partial.mp4` is unfinished. The reader does not add clips to training or use predictions as verified labels.

## Investigate a bad reading

**Press F8 in the live view when something goes wrong.** The reader marks that moment in the local log and keeps watching the roll. F8 saves no photo. If the boxes or values are wrong, also press **Space** and save your corrections while the roll is still visible. This gives us the original pixels to replay. For a long wait or a disappearing total, flag it even if you can't save a photo.

The app automatically writes local diagnostics to `local-data/diagnostics/` in this checkout. A standalone copy uses `%LOCALAPPDATA%\DiceReader\diagnostics`. The log contains times, session and roll IDs, model and app hashes, camera format and available controls, detector proposals, per-die guesses, scores, votes, releases, save outcomes, corrections and errors. The app sends nothing out. Logs contain no images, video, audio or free-form notes. Video recording is a separate action.

The reader keeps up to 32 recent log files, starting a new file at about 2 MiB or when you restart. Copy the logs elsewhere before a long investigation. The title bar warns if logging fails. To turn it off for a launch, set `$env:DICE_READER_DIAGNOSTICS = "0"` in PowerShell before starting the EXE from that shell.

### Inspect the log

From the repository root, run `python dice-reader/evaluation/reader_diagnostics.py` for the latest session. Use `--list` for older sessions, `--session ID` to select one and `--roll ID` for a timeline. Look in `flags` for F8 markers. Follow `frame_id` from a snapshot to the corresponding `prediction.json` and `annotation.json` even after review moves the folder.

- Check for dropped events, missing parts, partial lines or a missing close event before drawing conclusions. The current session stays open until exit.
- Camera polls count what the automatic reader sampled. A missing poll means no fresh frame was available. Gaps can include dialogs or UI delays. These counts do not measure the webcam's frame rate.
- `decision.scene_ms` starts at the first frame after a reset. `decision.vote_ms` starts at the first queued attempt. Each attempt separates queue, detection and value reading time. Motion can trigger several resets during one throw. Use `held_releases` for decisions and corrections that were actually released.
- Compare corrections with the prediction for the same saved frame. `pairs_changed` counts edited type and value combinations, including equal totals. Quick confirmations and incomplete edits are separate. These are selected examples, so the counts cannot establish model accuracy.

## Collect camera photos

Check the count and every displayed value. If they’re correct, **Shift+Space** confirms the whole roll and saves the exact camera frame behind it. You can confirm a reading even when the reader withholds the total. If it shows “No dice detected”, use this shortcut only when the tray is empty.

Wait for “Saved as shown”. A repeated press won’t save a duplicate. Press **Space** to fill in a question mark, add a missed die, or correct a saved result.

Ask Codex to [process the captures](../skills/process-captures/SKILL.md). Independent visual review fills in scoring boxes. Rolls with matching readings pass automatically. Resolve exceptions in [Review Dice.cmd](../Review%20Dice.cmd). Processing assigns about 15% of accepted rolls to validation. [Check the training count](../docs/guides/review-loop.md#process-new-captures) without moving photos, or [start a trial](../docs/guides/capture-trials.md).

**Ctrl+D** adds optional IDs for matching Blender dice. Record surfaces separately during review. See the [synthetic library](../render-review/library.html) to inspect the results.

## Label a snapshot

1. **Space** opens the photo behind the result. Capture waits if a reading is still in progress. **Ctrl+Space** takes a fresh photo after the scene settles. **Esc** cancels either wait. Both time out after eight seconds.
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
| **Ctrl+S** / **Esc** | Save labels or discard the review. If you made edits, press **Esc** twice to discard. |

**Save draft** appears if you skip any boxes. Capture withholds the total and keeps this frame out of empty tray detection. Use **Space** to finish the same roll, or finish a training draft in Review Dice. For comparison rolls, use **Ctrl+Z** to resolve skips before saving. A later snapshot cannot replace the first one for scoring.

The editor holds the photo in memory until you save. Discarding a review leaves no new photo, prediction or labels. Any earlier save of that roll stays intact. This checkout writes to `local-data/incoming/<session>/<frame>/` at the project root. A copy outside the project uses `%LOCALAPPDATA%\DiceReader\captures\`. Keep the entire folder. The photo is `frame.png`. Capture stores its reading and any separate live decision in `prediction.json`. Your confirmed labels go in `annotation.json`.

The prediction includes the reader version, SHA-256 hashes of the executable and all thirteen models, the camera mode and the settings the driver reports when you open the editor or press **Shift+Space**. Controls such as focus, exposure, gain and white balance vary by camera. Automatic settings may change between the exposure and the settings check, especially on a paused frame.

Camera snapshots record lens settings even when the [angle guides](#angle-guides) are hidden. In `prediction.json`, `camera_lens` contains the horizontal, vertical and diagonal fields of view in degrees, focal lengths and optical center in full-frame pixels, and the calibration source. Capture prefers a manual correction for the current view, then checks the camera. The source distinguishes measured distances, a typed angle, frame or format calibration, and estimates from the driver.

Each prediction and confirmed die has a `view_angle_deg` measured from the lens axis to the center of its box. Moving the box in Capture or Review Dice recalculates the angle using the tray offset. The approved export keeps this information in `assisted.json`. Without calibration the lens and angles are `null`. You can still label the roll. Older files may lack these fields.

To label an extra distracting object, press **A**, draw its box and press **N**. The app saves those regions in `no_die_boxes`. Saving labels does not retrain the reader. See [an example](out/evaluations/capture/no-die.png).

For everyday use, confirm or correct the values you can see. Ask Codex to [process new captures](../docs/guides/review-loop.md#process-new-captures) for independent readings, likely die matches and recommendations for Blender. You can fill in missing boxes and IDs later through [Review Dice.cmd](../Review%20Dice.cmd). The [review guide](../docs/guides/review-loop.md) covers agent drafts, approval history, grouped references and recovery from damaged files. For independent boxes, drag a new rectangle directly over the current suggestion. Use **M** to mark the readable numeral. Moving or resizing a suggestion still counts as assisted. **A** adds a die and keeps the current suggestion for later review. [Collect physical rolls](../docs/guides/physical-rolls.md) explains how to separate tests from training.

Open **Capture plan** in the review page for missing faces and conditions. You can [train and compare a candidate](../docs/guides/capture-trials.md) on separate development rolls without replacing the installed reader.

## Webcam controls

| Camera format | Guidance |
|---|---|
| 3840 × 2160 (4K) | Preferred for collecting training photos and covering a large tray |
| 2560 × 1440 | Recommended for everyday use |
| 1920 × 1080 | Provisional minimum at 15 fps |
| Smaller or slower | Unsupported. Capture shows a warning and keeps running. |

Aim straight down and focus on the print. Try to keep the shorter side of every detected die box at least **100 pixels**. A warning below that target leaves the reading intact. Move the camera closer or narrow its field of view. Selecting a tray area alone adds no detail. A missed die has no box to measure.

Capture checks the full delivered image size and the frame rate reported by the selected mode. It flags unknown rates separately. The live preview can update more slowly. Capture respects your saved format, even when it falls below the minimum. Otherwise it looks for supported formats that can deliver about 30 fps first. Within that group it prefers 4K, then 1440p, then 1080p.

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

Pass a recording folder to replay every encoded frame with the original tray selection. Add `--reader-samples` to compare only the frames used by the live reader. This option requires the sample timeline and stops if a sampled exposure is missing. Replay checks the timestamps against the timeline and lists F8 flags. Confirm the expected dice and totals yourself before scoring a clip. The empty reference from a previous session is not embedded.

Run this from the repository root. Choose a new output filename on each run.

```powershell
$video = Read-Host "Path to a recording folder or a video file"
python dice-reader/evaluation/replay_video.py $video dice-reader/out/evaluations/capture/replay.jsonl
```

The [Windows replay tool](evaluation/replay_video.py) uses Media Foundation and the Capture checker. For a standalone progressive BT.709 file, it samples the whole frame about ten times per second. Allow about 119 MiB of temporary space per second of 4K footage at ten frames per second or 356 MiB at 30 fps. It removes the temporary frames after replay. The log records input and selected frame times, decisions, processing delays and completed predictions. Check peak lag before interpreting a timing result. Use `--offset-ms 50` for another sampling phase. Use `--reference` only if the first sampled frame is a clear tray. The video and logs stay local. Add `--diagnostics` to record automatic reader events alongside the replay. For the example above, pass `--folder dice-reader/out/evaluations/capture/replay.jsonl.diagnostics` to the summary tool.
