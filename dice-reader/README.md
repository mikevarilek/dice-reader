# Dice Reader for Windows

[Windows x64 Studio ZIP](out/DiceReader-Studio-win-x64.zip) · [Quick start](QUICKSTART.txt) · [Measurements and reproduction](STUDIO.md) · [Compare the two readers](../render-review/studio-results.html) · [Status](STATUS.md)

Extract the entire ZIP and open **DiceReader.exe**, or [launch the local build](out/DiceReader/DiceReader.exe). Leave the model files, RollLab and sample folders together. Windows ML runs on the CPU. Reading needs no account, server, LLM, model download, Python or Blender. The extracted ZIP was tested on the development PC. Startup on a clean PC and physical webcam performance still need verification.

**Mixed dice** is the default. It predicts the type and result of numbered d4, d6, d8, d10, d12 and d20 dice. Use a d4 with the result repeated around the raised tip and a d10 printed 0–9, where 0 means 10. Use clearly distinguished 6s and 9s. Pips, base-reading d4s, percentile dice and custom symbols are outside the mixed model's training.

## Test a mixed roll without a camera

[The Windows Roll lab with one of each die](out/rolllab-report/lab.png)

1. Start the app. The opening image should total 40. Click any die to see the estimated scoring region. Change **Expected dice** to 5 to see the total disappear. Try **Demos → Mixed dice with a difficult mark** to see a withheld result.
2. Click **Roll lab**. Use **One each**, **Random mix** or the **+** and **−** buttons. Roll up to twelve dice with repeated types. Compare **Rolled** and **Reader** for each die. A wrong type still counts as an error when the total matches.
3. Click a die or row. Use **Set face** to pick its result. **Show marks** outlines the actual print. **Retry values** changes the arrangement while keeping the scores. Try a different finish.
4. Compare **Clean**, [Soft focus](out/rolllab-report/SoftFocus.png) and [Light shift](out/rolllab-report/LightShift.png) on the same tray. **Half size** reduces both dimensions by half.
5. **Test 20** repeats your selection with new values and positions. Use the arrows or **Next issue** to inspect a problem. **End test** keeps that image. **Back to reader** restores the previous input.

[Roll lab](checks/ROLL_LAB.md) uses 240 reusable Blender renders, one per finish and result. It rotates and places them on the tray. There is no physics simulation. The real mixed reader gets the image, empty tray and count. Only the comparison step uses the answer key. The lab never trains the model.

## Test a full Blender scene

[Open Tabletop Trials](out/TabletopTrials/Start.html) or [extract the optional example pack](out/DiceReader-Tabletop-Trials.zip) and open Start.html. The browser shows the requested count and folder. In **Mixed dice**, set that count. Choose **Open empty tray** for empty.png followed by **Open roll** for roll.png in the same folder. Click **Reveal answers** on the page to see the known marks and the saved Studio results. When switching camera views, use the new view's own empty tray.

There are 24 selected trials with 27 pairs of images, including wrong and withheld results. They cover all counts 1–12. These are full Blender renders. For new combinations and saved answer keys, developers can [specify a custom roll](../blender-dice/CUSTOM_ROLLS.md).

## How much can I trust it?

The Studio ZIP read 175 of 201 mixed synthetic rolls completely correctly and withheld 26. The previous ZIP got 68 right. [All 60 results](../render-review/studio-values.md) occurred on fully correct mixed rolls. On a separate set with two of each type the new reader got 38 of 48 rolls correct, gave [one wrong total](../render-review/studio-results.html#batch=dozen&file=baize_tray_0013.png&die=1&view=after) and withheld nine. A separate [camera simulation](../render-review/studio-results.html#batch=blindcam&file=wool_tray_0022.png&die=3&view=after) also produced a wrong total. Both mistakes involved 1 and 7. [Full results and limits](STUDIO.md).

Only numbered d6s have physical photographs here. With manually drawn body boxes and each appearance group excluded from photo training in turn, the reader correctly accepted 204 of 240 and withheld 36. [Inspect the real photographs](../render-review/studio-photos.html). These images influenced development. **Physical mixed-dice accuracy is unknown.** Check all boxes and numbers before using a total.

## Camera and still images

1. Mount a camera nearly overhead, with steady lighting and a matte, contrasting tray. Click **Start camera**, then **Camera settings**. Choose the format and exposure. Reduce glare and make sure the print is sharp.
2. Optionally select **Tray area** and [drag around the usable surface](out/tray-area.png). The app keeps the original pixels in that rectangle for analysis and saving. Motion elsewhere in the frame is ignored. **Full frame** restores the entire image. Changing camera settings or stopping the camera resets the selection.
3. Let the picture settle, clear the tray and choose **Set empty tray**. Repeat after moving the camera, changing its settings, selecting a new area or changing the light.
4. Set the expected number of dice. The input allows 1–12. The main synthetic comparison covered 1–10. Separate batches include 11 and 12. Roll separated dice within the view and keep hands and unrelated objects out. A missed die and an extra detection can cancel out, so verify the boxes as well as the count.
5. For files, choose **Open empty tray** followed by **Open roll** with the same dimensions and viewpoint. With no reference use **Open photo**, set the count and drag a tight box around each die. Right-click a box to remove it. **Numbered d6** can read a single existing crop without a drawn box. It assumes a numbered cube and cannot verify its type.

[Compare pixel sizes on the same 96 rolls](../render-review/studio-camera.html). As a starting point, frame the tray tightly enough that dice span roughly 120 pixels or more. Read the received resolution and check a saved image at native size. A larger display preview cannot recover missing detail. [Native renders](../render-review/studio-native.html) still had errors on strongly marbled dice at 4K. [Aim directly down](../render-review/studio-angle.html) to avoid reading a side. Tray area excludes clutter but does not optically magnify the dice.

## Live results

With all logical processors available on one Ryzen 7 5800, an [isolated CPU check](checks/CPU.md) confirmed the simulated six-die roll in about 1.3 seconds and twelve dice in 2.1 seconds. Restricting the same machine to four logical processors raised those times to 3.8 and 8.1 seconds. With just one, the live test failed to lock. A busy CPU can prevent confirmation. Try closing heavy background work, using fewer dice or freezing a single frame.

**Lock on read** is checked by default. A complete decision stops polling, freezes the matching frame and displays **LOCKED FRAME**. The camera stays connected. Click **New roll before throwing again** to wait for movement or **Read again** to retry the same position. Changing the count or mode clears a locked result.

Uncheck **Lock on read** for automatic motion tracking. A brief bump can move all the printed edges at once. The app checks for the same one-pixel shift across the entire view and every die before treating a large local change as a temporary bump. On [72 simulated streams](checks/SEQUENCE.md) this eliminated 45 repeat analyses. The mode still checks pixels for a real change. A stable decision can be incorrect.

The reader compares full layouts across frames. Three matching observations can establish a decision. After seven inconclusive observations it holds a retry message. Single images and **Freeze** use one frame without voting. **Resume** returns to live checks.

### Collecting physical results

**Save raw frame + result** writes a local snapshot, optional empty reference and prediction under `%LOCALAPPDATA%\DiceReader\captures`. It opens a [label dialog](out/labels-preview.png) to record the actual position, type, score and optional scoring mark, including misses and unreadable dice. Labels stay separate from predictions. The app does not retrain itself. An [optional developer tool](checks/CAPTURES.md#optional-developer-step-for-future-training) can turn independently drawn camera labels from selected sessions into training patches. [Physical-roll instructions and audit](checks/CAPTURES.md) explain how to avoid counting the same roll twice.

## Personal calibration

**My dice** compares local examples across rotation, scale and position. Teach every value of each included type before attempting a roll. Use **Freeze** on a single die and **Teach face**, then repeat. Enter 10 and check **Printed 0** for a d10 zero. **Undo last** removes the most recent example. The optional profile in `%LOCALAPPDATA%\DiceReader\set.json` contains numeric features and labels. The matcher can confuse similar faces and unfamiliar dice.

## Webcam controls

[Camera settings preview with a simulated camera](out/camera-settings.png)

Start the camera, then use **Camera settings** in the sidebar. The list includes color preview and recording stream formats exposed by Windows. The word Record identifies a video source. The reader does not record video. Choose a format, clear **Auto** beside **Exposure** to adjust the shutter manually, then click **Apply changes**. Check **Receiving** in the dialog and **LIVE** on the main screen for the image dimensions. Click **Done** and set the empty tray again. Changes invalidate the old reference and pending result.

- On first use the reader favors the highest resolution up through 3840 × 2160 at about 15 fps or higher, preferring rates near 30 fps for a given size. The list also includes slower modes. The selected fps is nominal. The recognition loop samples frames separately.
- The reader checks a delivered frame before using a mode and attempts to restore the last working mode if a switch fails. A successful explicit format change is stored per device in `%LOCALAPPDATA%\DiceReader\camera-formats.json`. Other values follow the camera driver and may affect other apps.
- The dialog discovers exposure, exposure bias, focus, white balance, brightness, contrast, zoom, backlight, hue, pan, tilt and roll when available. Timed exposure uses milliseconds. A plain Exposure control uses driver units. Only controls with usable ranges and values appear.
- A smaller on-screen preview does not reduce the resolution of saved frames. If 4K is missing, check the chosen camera, listed formats and USB connection. Start with 1080p if preview or analysis lags.

## Run on a file without opening the window

From the extracted folder in PowerShell, choose a new JSON filename for each run.

```powershell
$p = Start-Process .\DiceReader.exe -ArgumentList '--read sample/mixed-empty.png sample/mixed.png 6 roll.json' -Wait -PassThru
$p.ExitCode
Get-Content .\roll.json
```

Exit code 0 means a total was returned, 2 means the roll was withheld, and 1 indicates an input or runtime error. The JSON contains candidate boxes and mark centers in input-image pixels. Unaccepted dice have null type, value and text. Existing output files are never overwritten. This mode uses the same mixed detector and models as a still image in the UI.

## Build prerequisites for developers

For a fresh checkout, follow the [developer guide](../DEVELOPMENT.md). The [restore tool](release/restore_build_inputs.py) stages the models and artwork from the published ZIP. The [packager](release/verify_release.py) checks startup and known rolls. The [evaluation tools](evaluation/) run comparisons on local datasets.

From the project directory, use 64-bit Windows PowerShell, Visual Studio 2022 C# build tools with the .NET Framework reference assemblies, and the Windows 10 or 11 SDK. The [Studio report](STUDIO.md) lists the package inputs and test commands. Training and regeneration require separate Python packages, Blender and source datasets. Keep each release archive and evaluation folder before building over local outputs.

## Active code

- [Desktop interface](desktop/ReaderForm.cs), [camera](desktop/Camera.cs), [tray selection](desktop/TrayArea.cs) and [local review](desktop/Review.cs).
- [Foreground detection](desktop/Detection.cs), [mixed reader](desktop/PolyReader.cs) and [roll decisions](desktop/Tray.cs).
- [Training guide](learning/STUDIO_TRAINING.md), [CPU implementation](desktop/Network.cs) and [evaluation](STUDIO.md). The [earlier d6 experiment](RESULTS.md) used a separate numeral model.
- [Roll lab](desktop/RollLab.cs), [camera simulation](desktop/RollLabSensor.cs) and [reading agreement](desktop/FaceReader.cs).
- [Original investigation](INVESTIGATION.md) explains why the first design could not establish mixed-dice performance.

## Earlier photo diagnostic

From the workspace root, use Python with NumPy and Pillow. The commands below create a developer environment if needed. Package installation needs a package source. The diagnostic itself runs offline.

```powershell
python -m venv dice-reader/.venv
.\dice-reader\.venv\Scripts\python.exe -m pip install numpy Pillow
$env:OPENBLAS_NUM_THREADS = "1"
.\dice-reader\.venv\Scripts\python.exe dice-reader/evaluation/probe_d6_centers.py
```

Tested with Python 3.12.14, NumPy 2.3.5 and Pillow 13.0.0. [evaluation/probe_d6_centers.py](evaluation/probe_d6_centers.py) reads the 240 files named in [d6_centers.csv](d6_centers.csv) from the sibling real-images/d6 directory. It prints counts, automatic center timing, correct predictions under three reference splits and a confusion matrix. No camera, checkpoint or training is needed. It does not change the photos.

## Original ML prototype

[legacy/detect.py](legacy/detect.py) proposes boxes with OpenCV. [legacy/infer.py](legacy/infer.py) applies local contrast enhancement, square resizing and normalization. [legacy/model.py](legacy/model.py) uses a MobileNetV2 backbone, seven type classes including background, and six per-type value heads. [legacy/webcam.py](legacy/webcam.py) runs detection and inference in a worker and shows tracked results. It opens the camera with Windows DirectShow. An old high-confidence result can persist even with voting disabled.

No compatible legacy PyTorch checkpoint is included. The legacy training script has no six-type physical photo collection here. [legacy/requirements.txt](legacy/requirements.txt) is for the legacy developer stack. The following are reference commands from the workspace root for an environment with compatible torch, torchvision, OpenCV and Pillow. They were not run during this audit.

```powershell
python dice-reader/legacy/train.py --help
python dice-reader/legacy/webcam.py --help
python dice-reader/legacy/webcam.py path/to/trusted-compatible-model.pth --camera 0
```

For historical training, [legacy/dataset.py](legacy/dataset.py) reads JSON lines with `file` relative to the dataset root, `dice_type`, `value`, `source` and `split`. Use 1 through the face count for dice and null for background. The trainer uses `train` and `test` for fitting and checkpoint selection. Keep an independent evaluation outside those splits. Training starts with ImageNet weights and can require a download. CPU training requires `--allow-cpu`. Inference loads a local state dictionary without requesting pretrained weights.

The previous instructions and options are [archived](../history/pre-audit-dice-reader-README.md.txt). legacy/IMPROVEMENT_SUGGESTIONS.md and legacy/WEB_APP_PLAN.md are older design notes. Their assumptions and code snippets need rechecking against the current model.
