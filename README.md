# Offline dice reader

## Source checkout

Start with the [developer guide](DEVELOPMENT.md) to run tests, build the app from the existing release ZIP or generate a new batch. Git contains the code, test fixtures, label tables and release checksums. The Windows build, local galleries, photos and training data below are available on the development machine. A fresh clone needs separate assets for those links.

| Task | Start here |
|---|---|
| Build the reader | [Windows source](dice-reader/desktop/Program.cs) · [Build script](dice-reader/build.ps1) · [Release tools](dice-reader/release/) |
| Render a roll | [Custom combinations](blender-dice/CUSTOM_ROLLS.md) · [Dataset generator](blender-dice/renderer/render_dataset.py) |
| Verify geometry and images | [Validation tools](blender-dice/validation/) · [Gallery builders](blender-dice/galleries/) |
| Work with camera photos | [Photo tools](dice-image-set/README.md) · [Review saved rolls](dice-reader/checks/CAPTURES.md) |
| Train or score a model | [Training instructions](dice-reader/learning/STUDIO_TRAINING.md) · [Evaluation tools](dice-reader/evaluation/) |

## Try the local build

[Windows x64 Studio ZIP](dice-reader/out/releases/DiceReader-Studio-win-x64.zip) · [Launch the local build](dice-reader/out/DiceReader/DiceReader.exe) · [Quick start](dice-reader/QUICKSTART.txt) · [Reader guide](dice-reader/README.md) · [Results](dice-reader/STUDIO.md)

Extract the whole folder and run **DiceReader.exe**. Open **Roll lab** to try any mix of one to twelve numbered d4, d6, d8, d10, d12 and d20 dice. Set individual values, choose a finish, change simulated camera conditions or run **Test 20**. The reader sees the empty tray, the image and the expected count. You can compare every reading with the actual roll.

To test full Blender scenes, [open Tabletop Trials](dice-reader/out/releases/TabletopTrials/Start.html) or [extract the optional ZIP](dice-reader/out/releases/DiceReader-Tabletop-Trials.zip). Choose one of 24 trials, load the indicated empty and occupied images in Dice Reader, then reveal the answers. The collection includes known errors. It works offline and needs no extra software.

[View the Roll lab screenshot](dice-reader/out/rolllab-report/lab.png)

This Windows preview runs locally on the CPU. The twelve ONNX files include eleven used for mixed dice and one for the separate numbered cube mode. No account, inference service, LLM, Python, Blender or model download is needed to run it. Keep the extracted files together. A clean PC and live webcam remain unverified.

## What changed

[Compare both Windows builds on the same rolls](render-review/studio-results.html) · [Inspect all 60 results](render-review/studio-values.md) · [Try different image sizes](render-review/studio-camera.html) · [Compare real d6 photos](render-review/studio-photos.html)

| Same inputs for both builds | First preview exact | Studio exact | Studio wrong | Studio withheld |
|---|---:|---:|---:|---:|
| 306 original synthetic trays | 122 | 272 | 0 | 34 |
| Of those, 201 with two or more die types | 68 | 175 | 0 | 26 |
| 96 additional synthetic trays, one or two of each type | 13 | 81 | 1 | 14 |
| 228 camera simulations paired with the diverse originals | 112 | 187 | 1 | 40 |
| 240 real numbered d6 photos, supplied boxes | 149 | 204 | 0 | 36 |

The first four rows require every position, type and result to match. Each image uses an empty reference and a supplied count. Rows overlap. The physical photos used models trained without the pictured appearance group, with one die box drawn by hand. These are development photos. **Physical mixed-roll accuracy is unknown.** Check the numbers before using a total.

For a [webcam](dice-reader/README.md#webcam-controls), mount it nearly overhead. Start the camera, verify the delivered resolution and exposure, optionally choose **Tray area**, then **Set empty tray**. Enter the expected count and keep the dice apart. Use a d4 read at the raised tip and a d10 marked 0–9. [Lock on read](dice-reader/README.md#live-results) holds the confirmed frame until you choose **New roll** before throwing or **Read again** to retry. [Record physical trials](dice-reader/checks/CAPTURES.md) to check your own set.

## Generator and checks

[Compare camera photos and renders](render-review/studio-guide/index.html) · [All 60 scoring poses](render-review/poly-checks/proof-sheet.png) · [Rotate the solids and unfold their nets](blender-dice/renderer/geometry.html) · [Mesh and artwork checks](blender-dice/STATUS.md)

[Request an exact combination](blender-dice/CUSTOM_ROLLS.md) · [Try 720p, 1080p and 4K](render-review/studio-native.html) · [Compare different marbling](render-review/studio-marble.html) · [Check the camera angle](render-review/studio-angle.html)

The [Blender workflow](blender-dice/STUDIO_CAPTURE.md) renders engraved shapes, lighting, materials, matched empty trays and labels projected from the actual resting geometry. The d10 has kite faces. The reader learned from rendered dice and real numbered d6 photos only. The [training guide](dice-reader/learning/STUDIO_TRAINING.md) and [AGENTS.md](AGENTS.md) describe the workflow. [The first mixed preview](dice-reader/POLYHEDRAL.md) remains available for comparison.

## Historical d6 work

[Photo diagnostic](dice-reader/INVESTIGATION.md) · [Older Blender d6 study](render-review/CYCLES.md) · [Previous reader results](dice-reader/RESULTS.md)

The table below uses the original appearance labels. A [second visual review](dice-reader/checks/D6_BOXES.md) changed 12 labels. Old appearance splits cannot establish generalization to unseen sets.

### What the photos told us

I tested a simple rotation-tolerant template matcher on these photos. The die type was given. Each query was excluded from its own reference set.

| What the matcher saw | Other photos allowed | Same appearance excluded |
|---|---:|---:|
| Wide view of the crop | 66/240 | 43/240 |
| Small patch at the image center | 71/240 | 46/240 |
| Small patch located automatically | 202/240 | 139/240 |
| Small patch centered by hand | 229/240 | 175/240 |

Finding the right numeral made the biggest difference. Unfamiliar dice still caused frequent errors. Appearance groups are visual estimates because the original photos lack set and session IDs. These are exploratory **value-only** results from a new diagnostic. See [Studio](dice-reader/STUDIO.md) for the Windows reader results.

Start with the [investigation and offline implementation plan](dice-reader/INVESTIGATION.md) for the failure analysis, external evidence, and proposed tests. The next useful experiment is to compare automatic and manually marked top faces on fresh full-frame rolls of known and unseen dice.

## Reproduce the earlier photo diagnostic

Run from this directory. The first command uses standard Python and leaves the dataset untouched. The second needs NumPy and Pillow. Neither uses the webcam, network, PyTorch or a checkpoint.

```powershell
python dice-image-set/build_labels.py --dry-run
python dice-reader/evaluation/probe_d6_centers.py
```

See [reader setup](dice-reader/README.md) for the tested developer environment. The current Windows preview uses the system CPU runtime.

## Workspace

| Directory | What is here |
|---|---|
| [dice-reader](dice-reader/README.md) | Windows app, C# checks, training, evaluation and packaging |
| [dice-image-set](dice-image-set/README.md) | Real d6 photos, capture and label tools |
| [blender-dice](blender-dice/README.md) | Polyhedral meshes, font and material tooling, labeled synthetic capture |
| [render-review](render-review/README.md) | Local render batches, generated galleries and study notes |
| [assets/surfaces](assets/surfaces/README.md) | Shared 2K tabletop textures and checksums for Blender |

[AGENTS.md](AGENTS.md) covers working conventions. See [local storage and backups](DEVELOPMENT.md#what-to-back-up-outside-git) for datasets, checkpoints and release files.

Training renders live in `render-review/datasets/`. Development and test scenes stay in `render-review/`. Under `dice-reader/out/`, open `releases/` for distributable ZIPs, `evaluations/` for reports, `checkpoints/` for learned weights and `cache/` for packed training data. The runnable app remains in `DiceReader/`.
