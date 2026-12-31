# Offline dice reader

Read numbered d4, d6, d8, d10, d12 and d20 dice with an overhead webcam on Windows x64. The app runs on the CPU. Photos, labels and model predictions stay on your PC.

## Try Capture

Keep all 13 models and the support folders beside [DiceReader.exe](dice-reader/out/capture/DiceReader/DiceReader.exe). Extract the whole folder if you received a ZIP. If you have only the source, [build Capture](#build-from-git) first.

1. Open the EXE. Capture starts the first camera Windows lists. Press **C** to stop or retry. Without a camera, press **O** to open a photo or choose **More tools** then **Demos**.
2. Aim straight down and focus on the numbers. Use [1080p at 15 fps or higher](dice-reader/README.md#webcam-controls). Prefer 4K for a large tray and aim for at least 100 pixels across each die.
3. Roll with space between the dice. The [local detector](dice-reader/README.md#ml-detection) can start with dice in view. On a printed mat, clear the surface and click **Set empty tray** first.
4. **Check the count before trusting a total.** A missed die can leave a plausible sum. Capture holds the reading until the scene changes.

The reader supports numbered dice, including d4s read at the tip and d10s where 0 scores 10. Pips and percentile dice are outside the training set. [See the test results and limits](dice-reader/STATUS.md).

## Improve the reader with your rolls

1. Press **Space** to review the exact photo behind the held result. **Shift+Space** takes a fresh photo. [Correct the labels](dice-reader/README.md#label-a-snapshot), then press **Enter** after the last die to save.
2. Capture groups photos automatically. Add optional set and die IDs with **Ctrl+D** or identify them later in review.
3. Open [Review Dice.cmd](Review%20Dice.cmd) to compare photos with corrections. For a guided pass, ask Codex to [process the new dice captures](skills/process-captures/SKILL.md). Open **Capture intake** for pending decisions, possible matches and errors by viewing angle. Check the differences, approve the rolls you trust and drag the downloaded decisions file onto the launcher.
4. Use **Capture plan** to find missing faces and **Backgrounds** in Capture intake to inspect unfamiliar surfaces. Once you have approved examples from separate sets and sessions, ask Codex to [train on the reviewed captures](skills/train-captures/SKILL.md). Verify the first comparison photos with `Review Dice.cmd --verify`. Training covers all eligible examples each epoch and uses those verified rolls to choose a candidate. Final tests and installation stay separate. The [trial guide](docs/guides/capture-trials.md) covers the automatic split and reserved tests.

The [review guide](docs/guides/review-loop.md) covers damaged records, training exports and grouping photos of one die for Blender. The [interactive architecture guide](docs/architecture/index.html) shows how a roll becomes a reading and how the models learn.

[Keyboard and camera guide](dice-reader/README.md) · [Try specific dice in Blender](blender-dice/CUSTOM_ROLLS.md) · [Match a physical die](skills/match-dice/SKILL.md) · [Open work](TODO.md)

## Build from Git

Git contains source, checksums, reviewed label tables and small test fixtures. **Capture needs two local build inputs.** Put `DiceReader-Studio-win-x64.zip` and the [selected detector](dice-reader/STATUS.md#ml-detection) `locator.onnx` in `dice-reader/out/releases/`. Obtain both from the project maintainer or a local backup. The build verifies both hashes. You can run the source tests and render new dice without these files.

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
