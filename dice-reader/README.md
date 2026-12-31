# Read and label dice

Run [DiceReader.exe](out/capture/DiceReader/DiceReader.exe). Capture automatically opens the first camera Windows lists. If it cannot start, connect a camera or check camera access, then press **C** to retry. You can also press **O** to open a photo or choose **More tools** then **Demos**. Demo labels stay marked as synthetic.

## Read a roll

Point the camera down at a plain, contrasting surface. Roll the dice with room between them. The app counts the dice it finds, waits for a stable reading and watches for movement. Roll again when ready. **Ctrl+R** starts a new roll explicitly in either view. In **More tools**, Capture also watches for changes before an empty reference is available.

You can start with dice in view. Capture estimates the surface color at startup. It checks a steady, clear tray for small objects and waits for movement before using that view as a background. If it misses dice, move them aside briefly or choose **More tools** to select a smaller tray area.

**Check the count and values.** A missed die can leave a plausible partial total. A stationary result can still be wrong. Printed numbers on d4, d6, d8, d10, d12 and d20 dice are supported.

## Label a snapshot

1. Press **Space**, then take your hands off the desk. Capture ignores the first 0.8 seconds and waits for at least four fresh frames spanning half a second without significant motion. **Esc** cancels. After eight seconds without a steady image, nothing is saved.
2. Automatic mode reads the saved photo once. The suggested values can differ from the live result. Check the amber box. **Enter** confirms a suggestion. To correct it, use **Tab** or **Shift+Tab** to change type and type the printed number. Read a d4 at the raised tip. A d10 printed 0 scores 10.
3. Review every die, including any the reader missed. When all boxes are done, press **Enter** again to save. Choose **Save no dice** only when the photo contains no dice.
4. Wait for the live view before rolling again. The camera pauses while you edit. **Space** reopens your latest corrections for an unchanged roll. Motion or a stale camera feed clears them.

| Key | Action |
|---|---|
| **N** or **No die** | Cross out a box containing no die and move on. It contributes nothing to the count or total. |
| **U**, then **Enter** | Keep a real die whose value is unreadable. |
| **A** | Add a missing die. You can also drag a box on the photo. |
| **Arrows** / **Shift+arrows** | Move or resize a box. Hold **Ctrl** for one-pixel steps. |
| **M** | Switch between the die and its scoring ink. Editing the outer box clears the ink box. |
| **Delete** / **Ctrl+Z** | Skip without labeling the box or undo the last label, including **No die**. |
| **Ctrl+D** | Enter a default set, an optional **This die** override for the highlighted box and the lighting. **Enter** advances through the fields. |
| **Ctrl+S** / **Esc** | Save completed labels or exit review. Press **Esc** again to discard edits. |

The app saves the original photo before review. This checkout writes to `local-data/captures/<session>/<frame>/` at the project root. A copy outside the project uses `%LOCALAPPDATA%\DiceReader\captures\`. Keep the entire folder. The photo is `frame.png`. Capture stores its reading and any separate live decision in `prediction.json`. Your confirmed labels go in `annotation.json`.

You can also draw a box around a distracting object and press **N**. The app saves those regions in `no_die_boxes`. Saving labels does not retrain the reader. See [an example](out/evaluations/capture/no-die.png).

For everyday use, confirm or correct the values you can see. You can fill in missing boxes and IDs later through [Review Dice.cmd](../Review%20Dice.cmd). The [review guide](../docs/guides/review-loop.md) covers agent drafts, approval history, grouped references and recovery from damaged files. For an independent box study, enter the set ID, draw new boxes with **A** and mark each readable numeral with **M**. Adjusted suggestions still count as assisted. [Collect physical rolls](../docs/guides/physical-rolls.md) explains how to separate tests from training.

Open **Capture plan** in the review page for missing faces and conditions. You can [train and compare a candidate](../docs/guides/capture-trials.md) on separate development rolls without replacing the installed reader.

## Webcam controls

Press **C** to stop the camera, choose another from the list and press **C** again to start it. Open **Camera settings** while the camera is running. Select a format and check **Receiving** for the actual resolution. Clear **Auto** next to **Exposure** if available. Choose a lower resolution if preview or analysis lags.

## Live results

For a saved image use **O**. **More tools** offers manual reference and count controls, tray selection, locking and personal calibration. A locked or paused frame stays fixed when you press **Space**. **Back** returns to automatic mixed dice.

[Original Studio controls](../docs/guides/studio-desktop.md) · [Build instructions](../README.md#build-from-git) · [Test results](STATUS.md)
