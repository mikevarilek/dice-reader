# Working from Git

Run commands from the repository root unless a section changes directory. The Windows reader runs offline. Python is for development. Blender is only needed for authoring and rendering.

## Check the source

Use Python 3.12 and the [two analysis dependencies](requirements.txt). The optional webcam capture script has [separate requirements](dice-image-set/requirements.txt).

~~~powershell
python -m pip install -r requirements.txt
python tools/check_workspace.py --git
~~~

The check runs geometry and roll planning tests, verifies the training commands and exercises labeling and gallery code with temporary fixtures. It uses no training data, weights or devices. Omit `--git` in an exported source folder. Use `git status --short --untracked-files=all` before staging. Git ignores local images, so check the actual candidate paths when adding a new fixture.

## Build the Windows app

Use Windows x64, Visual Studio 2022 C# build tools, a Windows 10 or 11 SDK and .NET Framework 4.x reference assemblies. The checker can be compiled without any models.

~~~powershell
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\dice-reader\build.ps1 -ChecksOnly
~~~

For a complete build obtain a copy of the recorded **DiceReader-Studio-win-x64.zip**. Keep that ZIP outside the checkout or in the ignored `dice-reader/out/` folder. The following example uses the latter. The [restore tool](dice-reader/release/restore_build_inputs.py) verifies the ZIP and each asset against [the release catalog](dice-reader/checks/release.sha256). It stages 12 ONNX files, five example images and six Roll lab files. It skips identical files, refuses conflicts and leaves the executable in the ZIP. No complete training corpus is needed.

~~~powershell
python dice-reader/release/restore_build_inputs.py dice-reader/out/DiceReader-Studio-win-x64.zip
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\dice-reader\build.ps1
python dice-reader/release/verify_release.py --pack dice-reader/out/local-test.zip
~~~

The last step creates a **new** archive and launches it from a temporary directory for offline checks. Choose an unused filename. A rebuild can have a different executable digest. Use a separate checkout when preserving the recorded package. The default verifier without `--pack` checks the exact original build and source files. The full Windows regression suite also needs local fixtures and reference tensors. See [the recorded study](dice-reader/STUDIO.md).

## Render and train

Preview a custom combination with ordinary Python. This command prints the plan without running Blender.

~~~powershell
python blender-dice/renderer/render_custom_rolls.py --plan --dice "2d20 + d8=7 + d10=0"
~~~

For new images follow [custom rolls](blender-dice/CUSTOM_ROLLS.md) or [dataset capture](blender-dice/STUDIO_CAPTURE.md). Use a fresh output folder. Textured trays use [shared tabletop maps](assets/surfaces/README.md). Run `python tools/check_workspace.py --surfaces` to verify all 27 maps after restoring them. The die lettering uses Windows fonts. Keep the empty reference with its roll, labels, masks and settings. [The validation commands](render-review/POLY_AUDIT.md) distinguish Blender checks from ordinary Python scripts.

From `dice-reader/` run `python learning/run_training.py` to print the training plan. It trains only with `--run` and named stages. See [training](dice-reader/learning/STUDIO_TRAINING.md) for the earlier baseline, dataset packing and photo splits. The [evaluation protocol](dice-reader/checks/STUDIO_PLAN.md) describes the reserved rolls. The [release comparison](dice-reader/evaluation/replay_releases.py) needs both archived Windows ZIPs and the referenced local image batches.

## What to back up outside Git

| Local path | Contents |
|---|---|
| `dice-reader/out/` | Windows releases, staged models, training archives, checkpoints, test runs and reports |
| `render-review/` | Generated images, masks, manifests and browser reports. Only the hand-written guides and ignore file are tracked here. |
| `dice-image-set/real-images/` | Original photo collection |
| `blender-dice/*.blend`, fonts and `assets/surfaces/` | Authoring assets. Keep the original paths when restoring. |
| `%LOCALAPPDATA%\DiceReader\` | Private webcam sessions under `captures/`, profiles, human corrections and predictions |

The reviewed CSV tables describe the development images. They do not contain the pixels. Keep the raw photos, original Blender files and any unique labels backed up independently. **Avoid git clean -x or -X** in a data-bearing workspace. Both can remove ignored files. The old Python reader, simulator and authoring experiments live in the respective `legacy/` folders. Their dependencies are separate from the active workflow.
