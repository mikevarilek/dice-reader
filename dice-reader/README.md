# Take a photo and label the dice

Open [DiceReader.exe](out/capture/DiceReader/DiceReader.exe) from the local build or the extracted Capture folder. Start on the six-die example if you want to practice. Demo labels stay marked as synthetic.

## Capture a roll

1. Point the camera down at the tray and press **C**. For automatic boxes and a total, set the dice count, clear the tray and press **E**. You can skip this for manual labeling.
2. Roll the dice. Press **Space** and take your hands off the desk. The app ignores the first 0.8 seconds and waits for at least four fresh frames spanning half a second without significant movement. **Esc** cancels. After eight seconds without a steady image, try again.
3. The app saves the raw photo before opening the label window. A locked reading, paused camera or open photo already has a fixed image. **Space** uses that exact image.
4. Save the labels, then press **N** before a new throw. This releases the previous result and starts a new roll ID.

## Label a snapshot

The amber box shows the current die. Suggestions appear from left to right. Check the visible number yourself. The last die type stays selected.

| Key | Action |
|---|---|
| **F1 / F2 / F3 / F4 / F5 / F6** | Choose d4 / d6 / d8 / d10 / d12 / d20. **Tab** cycles types. |
| **Digits**, then **Enter** | Enter the printed number and advance. A d10 printed 0 scores 10. Read a d4 at the top vertex. |
| **U**, then **Enter** | Mark a die unreadable, including an ambiguous 6 or 9. |
| **A** | Add a missed die. You can also drag a box on the photo. |
| **Arrows** / **Shift+arrows** | Move or resize the box. Hold **Ctrl** for one-pixel adjustments. |
| **M** | Switch between the die and its scoring ink. Adjust the outer box first. Changing it clears the ink box. |
| **Delete** / **Ctrl+Z** | Skip the current box or reopen the last entry. |
| **E** | Mark a tray empty after skipping all boxes. |
| **F7** | Enter the physical set ID and lighting. Press **Enter** to move through both fields. |
| **Ctrl+S** / **Esc** | Save completed labels or leave the photo without labels. |

Find each snapshot under `%LOCALAPPDATA%\DiceReader\captures\`. Keep the whole folder. The raw photo is `frame.png`. Your labels are in `annotation.json`. The reader's guess is in `prediction.json`.

For training, enter a set ID and mark each readable numeral with **M**. Use independent boxes from **A**. Adjusted suggestions still count as assisted. [Collect physical rolls](../docs/guides/physical-rolls.md) explains how to separate tests from training.

## Webcam controls

Open **Camera settings** after starting the camera. Select a format and check **Receiving** for the actual resolution. Clear **Auto** next to **Exposure** if the camera offers it. Apply changes and set the empty tray again. Choose a lower resolution if preview or analysis lags.

## Live results

A locked result stops camera polling. Press **N** to resume. For a saved image use **O**. **More tools** opens the original controls for selecting a tray area, personal calibration and advanced input. Use **F2** there to take a snapshot. **Back** returns to mixed dice with locking enabled.

[Original Studio controls and command line](../docs/guides/studio-desktop.md) · [Build instructions](../README.md#build-from-git) · [Test results](STATUS.md)
