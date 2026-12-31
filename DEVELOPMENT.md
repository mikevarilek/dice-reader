# Working from Git

Run commands from the repository root unless a section changes directory. The Windows reader runs offline. Python is for development. Blender is only needed for authoring and rendering.

## Check the source

Use Python 3.12 and the [two analysis dependencies](requirements.txt). The optional webcam capture script has [separate requirements](dice-image-set/requirements.txt).

~~~powershell
python -m pip install -r requirements.txt
python tools/check_workspace.py --git
~~~

The check runs geometry and roll planning tests, verifies the training commands and exercises labeling and gallery code with temporary fixtures. With `--git` it also checks file exclusions and follows source links and heading references in Markdown and the architecture guide. It uses no training data, weights or devices. Omit `--git` in an exported source folder. Use `git status --short --untracked-files=all` before staging. Git ignores local images, so check the actual candidate paths when adding a new fixture.

## Use the capture and photo matching skills

In this checkout, ask Codex to [process new captures](skills/process-captures/SKILL.md) or [match a die in Blender](skills/match-dice/SKILL.md). The repository instructions point to the current versions. For the intake report alone, run `python -B dice-reader/learning/capture_loop.py refresh` and open `local-data/intake.html`. This reads only the checkout’s collection.

To make `$match-dice` available in other sessions, copy the folder once and restart Codex. Run this only if the destination is unused.

~~~powershell
$skills = Join-Path $HOME '.codex\skills'
New-Item -ItemType Directory -Path $skills -Force | Out-Null
$destination = Join-Path $skills 'match-dice'
if (Test-Path -LiteralPath $destination) { throw 'A local match-dice skill already exists.' }
Copy-Item -LiteralPath .\skills\match-dice -Destination $destination -Recurse
~~~

## Build Capture

Follow the [Capture build instructions](README.md#build-from-git) to produce [DiceReader.exe](dice-reader/out/capture/DiceReader/DiceReader.exe). The default inputs are the Studio ZIP and `locator.onnx` beside it. Pass `--studio PATH` or `--locator PATH` to specify other locations. The build checks both file hashes.

The [builder](dice-reader/release/build_capture.py) combines the frozen `desktop/` sources with `capture/` in a temporary folder. It adapts the camera controls, movement checks, model loading and snapshot saving there. Capture starts with the camera. Only `--preview` opens a demo for a screenshot.

The checks run with isolated profiles. They test automatic counting, empty trays and missing or altered models in an extracted copy. Only a passing build replaces the app. Look in `dice-reader/out/evaluations/capture/` for the checker and screenshots and `dice-reader/out/capture/previous/` for the previous build. Use `--pack` with an unused filename to keep a distribution archive. [Review and export captures](docs/guides/review-loop.md) separately.

## Build the Windows app

Use this procedure only for the original Studio interface.

Use Windows x64, Visual Studio 2022 C# build tools, a Windows 10 or 11 SDK and .NET Framework 4.x reference assemblies. The checker can be compiled without any models.

~~~powershell
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\dice-reader\build.ps1 -ChecksOnly
~~~

For a complete build obtain a copy of the recorded **DiceReader-Studio-win-x64.zip**. Keep that ZIP outside the checkout or in the ignored `dice-reader/out/releases/` folder. The following example uses the latter. The [restore tool](dice-reader/release/restore_build_inputs.py) verifies the ZIP and each asset against [the release catalog](dice-reader/checks/release.sha256). It stages 12 ONNX files, five example images and six Roll lab files. It skips identical files, refuses conflicts and leaves the executable in the ZIP. No complete training corpus is needed.

~~~powershell
python dice-reader/release/restore_build_inputs.py dice-reader/out/releases/DiceReader-Studio-win-x64.zip
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\dice-reader\build.ps1
python dice-reader/release/verify_release.py --pack dice-reader/out/releases/local-test.zip
~~~

The last step creates a **new** archive and launches it from a temporary directory for offline checks. Choose an unused filename. A rebuild can have a different executable digest. Use a separate checkout when preserving the recorded package. The default verifier without `--pack` checks the original build, desktop code, model selection and inputs against the published catalog. The [checker manifest](dice-reader/checks/runner.sha256) covers test files changed since publication. The full Windows regression suite also needs local fixtures and reference tensors. See [the recorded study](docs/reports/studio-results.md).

## Render and train

Preview a custom combination with ordinary Python. This command prints the plan without running Blender.

~~~powershell
python blender-dice/renderer/render_custom_rolls.py --plan --dice "2d20 + d8=7 + d10=0"
~~~

For new images follow [custom rolls](blender-dice/CUSTOM_ROLLS.md) or [dataset capture](docs/guides/render-training-data.md). Use a fresh output folder. Textured trays use [shared tabletop maps](assets/surfaces/README.md). Run `python tools/check_workspace.py --surfaces` to verify all 27 maps after restoring them. The die lettering uses Windows fonts. Keep the empty reference with its roll, labels, masks and settings. [The validation commands](docs/guides/mesh-audit.md) distinguish Blender checks from ordinary Python scripts.

From `dice-reader/` run `python learning/run_training.py` to print the training plan. The default plan builds the original production weights. Use `--workflow locator` to inspect the [Capture detector recipe](docs/guides/train-reader.md#train-the-capture-detector). Use `--workflow evaluation` or `--workflow experiments` to inspect the other plans. Training requires `--run` and named stages. See [training](docs/guides/train-reader.md) for the earlier baseline, dataset packing and photo splits. The [evaluation protocol](docs/guides/evaluate-studio.md) describes the reserved rolls. The [release comparison](dice-reader/evaluation/replay_releases.py) needs both archived Windows ZIPs and the referenced local image batches.

## What to back up outside Git

Use the [local file inventory](README.md#what-git-leaves-out) before moving a checkout.

## Retired material

The local folder `.local/retired/reader-cleanup/` holds superseded render batches, diagnostic outputs and a copy of the checker used at publication. The relocation map records the original paths in saved training commands. The trial page archive references identical assets in `dice-reader/out/releases/TabletopTrials/`. Keep those assets together when backing up the evaluation records.
