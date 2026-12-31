# Offline dice reader

Read numbered d4, d6, d8, d10, d12 and d20 dice with an overhead webcam on Windows x64. The app runs on the CPU. Photos, labels and model predictions stay on your PC.

Capture uses [local ML detection](dice-reader/README.md#ml-detection) to find dice. For printed surfaces, clear the mat and click **Set empty tray** before rolling. Check the count before trusting a total.

Use **1080p at 15 fps or higher**. We recommend 1440p and prefer 4K. Aim straight down, focus on the print and frame the tray so each die spans at least 100 pixels. These are [provisional camera targets](dice-reader/README.md#webcam-controls).

## Try Capture

1. Run [DiceReader.exe](dice-reader/out/capture/DiceReader/DiceReader.exe) on the development machine. Keep the models and support folders beside it. If you received a ZIP, extract the whole folder first. If you have only the source, follow the build steps below.
2. Capture starts the first camera Windows lists. Press **C** to stop it or retry. Roll on a plain surface. Capture counts the dice, holds the result and watches for the next throw. Check the count before trusting the total.
3. Press **Space** to label the exact photo behind the held result. **Shift+Space** takes a fresh photo. To practice without a camera, choose **More tools** then **Demos**. Let the camera settle. **Enter** confirms a suggestion. **N** marks a box that contains no die. **Tab** changes the die type. Type a number to correct it. Press **Enter** after the last die to save and return to the live view.

## Improve the reader with your rolls

Open [Review Dice.cmd](Review%20Dice.cmd) to compare the original camera photos with your corrections. For a first pass in Codex, ask “Review my new dice captures with agents.” Check the highlighted differences, approve the rolls you trust and drag the downloaded decisions file onto the launcher. The [review guide](docs/guides/review-loop.md) explains how to keep test dice separate and turn different views of one die into Blender references.

Choose **New session** before saving camera photos. Pick training, comparison or final test and enter the set IDs. **Ctrl+R** starts a new roll in the same session. During label review, **Ctrl+D** records each die's set and physical ID. If a damaged file blocks review, follow the [recovery steps](docs/guides/review-loop.md#damaged-records).

Choose **Capture plan** to find missing scores and difficult faces. Once you have approved examples and separate comparison rolls, [run a trial](docs/guides/capture-trials.md) to compare a new reader with the installed one.

[Explore the interactive architecture guide](docs/architecture/index.html) to follow a roll, inspect [Blender labels](docs/architecture/index.html#blender) and [compare the models](docs/architecture/index.html#models) that read the dice.

[Keyboard and camera guide](dice-reader/README.md) · [Try specific dice in Blender](blender-dice/CUSTOM_ROLLS.md) · [Match a physical die](skills/match-dice/SKILL.md)

Check each result. The only physical study used individual numbered d6 photos with supplied boxes. Mixed rolls have synthetic regression tests and a local webcam video replay. A stable reading can still be wrong. [See the measurements](dice-reader/STATUS.md).

## Build from Git

Git contains source, checksums, reviewed label tables and small test fixtures. **Capture needs two local build inputs.** Put `DiceReader-Studio-win-x64.zip` and the [selected detector](dice-reader/STATUS.md#reproduce-the-detector-comparison) `locator.onnx` in `dice-reader/out/releases/`. Obtain both from the project maintainer or a local backup. The build verifies both hashes. You can run the source tests and render new dice without these files.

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
| Windows ZIPs, executables, 13 Capture models, five samples and Roll Lab assets | Build Capture above or [restore Studio's 23 inputs](DEVELOPMENT.md#build-the-windows-app). Restore the original comparison ZIPs and Tabletop Trials from backup for exact replays. |
| `local-data/` | The checkout saves camera snapshots, review decisions and per-die references here. Git ignores the folder. Back up the entire folder. |
| `%LOCALAPPDATA%\DiceReader\` | Camera settings, calibration and captures from Studio, earlier builds or portable copies. Use the [import command](docs/guides/review-loop.md) to copy captures into the checkout. |
| `dice-image-set/real-images/` | Restore the original files with the names in [the inventory](dice-reader/checks/d6_boxes.csv). The CSV cannot recover pixels. Use [photo tools](dice-image-set/README.md) for a new study. |
| Blender projects, fonts and tray scans | Install Blender 5.0 and the Windows fonts named in [dice_materials.py](blender-dice/renderer/dice_materials.py) and [fit_photo.py](blender-dice/renderer/fit_photo.py). Restore [nine scan folders](assets/surfaces/README.md) under `assets/surfaces/` for textured trays. Use procedural flannel without scans. [Create editable dice](skills/match-dice/SKILL.md) from your own references. |
| `render-review/` images, masks, labels and HTML | [Render a new batch](docs/guides/render-training-data.md) and run the [gallery tools](blender-dice/galleries/). Keep training batches in `render-review/datasets/`. Restore original batches for exact comparisons. |
| `dice-reader/out/` cache, checkpoints, reference tensors and reports | [Pack and train](docs/guides/train-reader.md) with the matching datasets, then [evaluate](docs/guides/evaluate-studio.md). A release ZIP cannot reproduce training history. |
| Local environments, editor settings, logs, secrets and `.local/` | Recreate environments from requirements files. Restore personal working files privately. No credentials are needed to read dice. |

[Development setup](DEVELOPMENT.md) · [Guide and report index](docs/README.md) · [Workspace rules](AGENTS.md) · [Ignore rules](.gitignore)
