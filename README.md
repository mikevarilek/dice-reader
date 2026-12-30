# Offline dice reader

Read numbered d4, d6, d8, d10, d12 and d20 dice with an overhead webcam on Windows x64. The app runs on the CPU. Photos, labels and model predictions stay on your PC.

## Try Capture

1. Run [DiceReader.exe](dice-reader/out/capture/DiceReader/DiceReader.exe) on the development machine. Keep the models and support folders beside it. If you received a ZIP, extract the whole folder first. If you have only the source, follow the build steps below.
2. Press **Space** on the demo to practice labeling, or press **C** to start the camera. For automatic readings, set the dice count and press **E** with the tray empty before rolling.
3. Press **Space** to save a snapshot. Let go of the desk while the camera settles. Pick the die type with **F1–F6**, type the printed number and press **Enter**. Press **A** to add a missed die. **Ctrl+S** saves the labels. Press **N** before the next throw.

[Keyboard and camera guide](dice-reader/README.md) · [Try specific dice in Blender](blender-dice/CUSTOM_ROLLS.md) · [Match a physical die](skills/match-dice/SKILL.md)

Check each result. The only physical study used individual numbered d6 photos with supplied boxes. Mixed rolls have been tested on synthetic scenes. A stable reading can still be wrong. [See the measurements](dice-reader/STATUS.md).

## Build from Git

Git contains source, checksums, reviewed label tables and small test fixtures. **You need the original Studio ZIP to build Capture with the published models.** Obtain it from the project maintainer or a local backup. Put it at `dice-reader/out/releases/DiceReader-Studio-win-x64.zip`. The build verifies its hash before using it. Without that ZIP you can still run the source tests and render new dice.

Install Python 3.12, Visual Studio 2022 C# build tools, a Windows 10 or 11 SDK and .NET Framework 4.x reference assemblies. Run from the repository root in PowerShell.

~~~powershell
python dice-reader/release/build_capture.py
.\dice-reader\out\capture\DiceReader\DiceReader.exe
~~~

The first command builds the executable and runs the Capture checks. The second launches it. To distribute a copy, add `--pack dice-reader/out/releases/Capture-new.zip` to the build command with an unused filename. This also tests the extracted package. Studio stays separate.

For source tests without any ZIP, camera or training data, run the following.

~~~powershell
python -m pip install -r requirements.txt
python tools/check_workspace.py --git
~~~

## What Git leaves out

Back up original photos, annotations, projects and releases separately. **Avoid `git clean -x` and `git clean -X`** in a workspace with local data. Some measurements link to files available only on the development machine.

| Local files | How to get them |
|---|---|
| Windows ZIPs, executables, 12 ONNX models, five samples and Roll Lab assets | Build Capture above or [restore Studio's 23 inputs](DEVELOPMENT.md#build-the-windows-app). Restore the original comparison ZIPs and Tabletop Trials from backup for exact replays. |
| `%LOCALAPPDATA%\DiceReader\` | The app creates camera settings, calibration and private `captures/`. [Save new rolls](dice-reader/README.md) or restore whole session folders including raw frames, predictions and human labels. |
| `dice-image-set/real-images/` | Restore the original files with the names in [the inventory](dice-reader/checks/d6_boxes.csv). The CSV cannot recover pixels. Use [photo tools](dice-image-set/README.md) for a new study. |
| Blender projects, fonts and tray scans | Install Blender 5.0 and the Windows fonts named in [dice_materials.py](blender-dice/renderer/dice_materials.py) and [fit_photo.py](blender-dice/renderer/fit_photo.py). Restore [nine scan folders](assets/surfaces/README.md) under `assets/surfaces/` for textured trays. Use procedural flannel without scans. [Create editable dice](skills/match-dice/SKILL.md) from your own references. |
| `render-review/` images, masks, labels and HTML | [Render a new batch](docs/guides/render-training-data.md) and run the [gallery tools](blender-dice/galleries/). Keep training batches in `render-review/datasets/`. Restore original batches for exact comparisons. |
| `dice-reader/out/` cache, checkpoints, reference tensors and reports | [Pack and train](docs/guides/train-reader.md) with the matching datasets, then [evaluate](docs/guides/evaluate-studio.md). A release ZIP cannot reproduce training history. |
| Local environments, editor settings, logs, secrets and `.local/` | Recreate environments from requirements files. Restore personal working files privately. No credentials are needed to read dice. |

[Development setup](DEVELOPMENT.md) · [Guide and report index](docs/README.md) · [Workspace rules](AGENTS.md) · [Ignore rules](.gitignore)
