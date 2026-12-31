# Render a roll and check the result

To see whether Capture can find and read a specific mix of dice, render a tray and open the roll PNG in [Capture](../dice-reader/README.md). To compare the two archived Windows builds with a supplied count and an empty photo, use [the separate comparison](#compare-the-archived-readers).

For a quick test without Blender, choose **Roll lab** in Capture or extract [Tabletop Trials](../dice-reader/out/releases/DiceReader-Tabletop-Trials.zip) and open `Start.html`. Keep these demos out of training and independent evaluation.

## Set the outcome you want to test

From the workspace root, preview a roll with Python. The plan lists the score, printed text and finish for each die. The seed determines any unspecified values.

~~~powershell
python blender-dice/renderer/render_custom_rolls.py --plan --dice "2d20 + d8=7 + d10=0" --seed 812
~~~

With seed 812, the two d20s show 18 and 5. The d8 shows 7. The d10 shows 0 and scores 10, for a total of 40.

| Choose | How |
|---|---|
| Dice and scores | Use one to twelve numbered d4, d6, d8, d10, d12 or d20 dice. Separate terms with spaces or plus signs. `2d8=7` sets both d8s to 7. `d8=7 + d8=1` sets one of each. A d10 showing 0 scores 10, so `d10=0` and `d10=10` give the same face. |
| Number of rolls | Repeat `--dice` for different mixes. `--repeat 3` runs the whole list three times. Fixed scores stay fixed. Other scores and poses can change. |
| Finish | Use `--styles lagoon` for a matching set or a comma-separated list to cycle through shuffled finishes. [See the presets](renderer/dice_materials.py). Tip-only fonts require d4s throughout. Read the d4 at its apex. |
| Lighting | Set `--light` to `diffuse`, `desk`, `window`, `softbox`, `tent` or `webcam`. |
| Camera | Use `--tilt` from 0 to 12 degrees off vertical. Set `--resolution` to `1200x800`, `1440x960`, `1280x720`, `1920x1080` or `3840x2160`. |

For paired comparisons, keep the seed, recipe order, layout, finishes and field of view fixed. The renderer plans poses at 1200 × 800 for 3:2 or 1280 × 720 for 16:9. It then renders at the requested resolution. Changing aspect ratio or camera angle can still change placement. Check the world matrices in `scenes.jsonl` before treating two renders as the same roll. The [angle study](../docs/reports/camera-angles.md) shows how to vary the camera independently.

## Test Capture on a new tray

Use [Blender 5.0 and the Windows fonts](../docs/guides/render-training-data.md), Python with the [analysis dependencies](../requirements.txt) and [Capture](../README.md#build-from-git). Run from the repository root in PowerShell. Choose a **new** output folder. The default flannel tray needs no scans.

~~~powershell
$blender = 'C:\Program Files\Blender Foundation\Blender 5.0\blender.exe'
$flags = @('--background','--factory-startup','--python-exit-code','1','--threads','2','--python')
& $blender @flags blender-dice/renderer/render_custom_rolls.py -- --out render-review/new-demo --dice "2d20 + d8=7 + d10=0" --seed 812
if ($LASTEXITCODE) { throw "Blender failed. Check the output before continuing." }
Push-Location dice-reader
python evaluation/evaluate_custom_rolls.py ../render-review/new-demo --labels
Pop-Location
~~~

Wait for `settings.json` and a **Verified custom request** message. If either is missing, check the error and render to a fresh folder. The [validator](../dice-reader/evaluation/evaluate_custom_rolls.py) checks the request, labels, mask IDs, camera settings, empty reference and image dimensions.

Press **O** in Capture and open the file ending in `_roll_0000.png` under `render-review/new-demo/trays/`. Check that Capture found four dice and compare their individual scores with the plan. The file ending in `_empty.png` is the reference. Capture can read the occupied photo on its own.

To check the mesh and the visible paint independently, use a new audit folder. The option `--rays -1` checks every view.

~~~powershell
& $blender @flags blender-dice/validation/validate_blender_meshes.py -- --batch render-review/new-demo --output render-review/new-demo-audit --rays -1
python blender-dice/validation/validate_dataset.py render-review/new-demo render-review/new-demo-audit --report render-review/new-demo-audit/report.json
~~~

## Compare the archived readers

The `--read` option tests the original and Studio readers. Both receive an empty image and a supplied count. Keep these results separate from automatic detection in Capture.

Restore `DiceReader-win-x64.zip` and `DiceReader-Studio-win-x64.zip` under `dice-reader/out/releases/`. The [launcher](renderer/render_custom_rolls.py) looks for `BLENDER_EXE`, then Blender on `PATH`, then Blender 5.0 under Program Files. Choose a fresh output folder.

~~~powershell
python blender-dice/renderer/render_custom_rolls.py --read --out render-review/my-first-rolls --seed 812 --dice "2d20 + d8=7 + d10=0" --dice "d4=4 + d6=6 + d8 + d10 + d12=12 + d20" --repeat 2 --styles lagoon,shell --tray flannel
~~~

Open `readings.html` in the output folder. **Before** shows the original build and **After** shows Studio. Switch to the reference view to check the marks. The `windows` folder holds the replay records. The `trays` folder holds the original input images.

To compare an existing demo such as `new-demo`, use the following commands. The second command checks the stored results and rebuilds the viewer.

~~~powershell
Push-Location dice-reader
python evaluation/evaluate_custom_rolls.py ../render-review/new-demo
python evaluation/evaluate_custom_rolls.py ../render-review/new-demo --verify
Pop-Location
~~~

Two local Blender runs stalled during shutdown. The launcher allows unlimited rendering time. If Blender is still running 90 seconds after `settings.json` appears, the launcher checks the frame count, closes its background process and verifies the output. A direct Blender render has no such timeout.

## Recorded experiments

These hand-picked Studio demonstrations use new poses, some familiar finishes, separated dice and known counts. Keep them out of training and independent tests. [Compare native resolutions](../render-review/studio-native.html) or [change the veins on a marbled die](../render-review/studio-marble.html).

### Known mixes

![Twelve dice on felt](../render-review/studio-custom/trays/fc2aab1da4e0_roll_0003.png)

Studio returned 46 for [this roll](../render-review/studio-custom/readings.html#batch=custom&file=fc2aab1da4e0_roll_0003.png&view=after) of four d6s, two d8s, one d12, one d20, two d10s and two d4s.

The first 16 [felt trays](../render-review/studio-custom/readings.html) used a 1920 × 1080 render with Garnet, Frost, Reef and Dusk. The original reader got 6 of 16 exactly right and withheld ten. Studio returned all 16 exactly. The [independent checks](../render-review/studio-qa/custom/report.json) verified 120 die projections and matched all 160 scoring marks at their known locations. These images preceded the fixed placement-projection change. New reproductions with the same seed can differ if a near-edge placement is resampled.

### Repeated dice

The separate [21 twelve-die trials](../render-review/studio-repeats/readings.html) use Lagoon on flannel with a single finish. Three rolls of twelve d4s and three of twelve d10s were all exact. One of three twelve-d6 rolls was exact. Two of three rolls were exact for each of d8, d12 and d20. All three deliberately confusing mixed sets were withheld. Overall, 13 were exact and eight were withheld, with no wrong total. Six of the nine withheld dice were a d6 showing 6. The [artwork audit](../render-review/studio-qa/repeats/report.json) matched all 336 known-position marks over 252 dice.

A separate [upper-limit smoke test](../render-review/studio-limits%20demo/readings.html) exercised scrambled numbering and a folder containing spaces. It included 12 copies of a d4 showing 4, 12 d10s showing 0 and 12 d20s showing 20. One of the d4s was withheld. The other two repeated layouts scored 120 and 240. The single d10 zero and the mixed check were also correct. These five trials only validate the named examples.

### Native resolution

The [comparison](../render-review/studio-native.html) follows 24 settled rolls under desk lighting on oak. They contain 192 dice. The only camera change is rendering resolution. The [pairing check](../dice-reader/evaluation/compare_native_renders.py) requires identical positions, rotations, radii, lighting, labels, focal length, camera location and render seed. Projected body and print rectangles must agree within 0.01 pixel after scaling. The original exploratory h720, h1080 and h2160 folders had placement differences because a fixed seven-pixel border could resample a pose. They are excluded. The corrected batches start with studio-native.

| Native image | Median long side of die | Exact | Wrong | Held | Known-position marks matched |
|---|---:|---:|---:|---:|---:|
| [1280 × 720](../render-review/studio-native720/readings.html) | 122 px | 19 | 2 | 3 | [264/264](../render-review/studio-qa/native720/report.json) |
| [1920 × 1080](../render-review/studio-native1080/readings.html) | 183 px | 19 | 3 | 2 | [264/264](../render-review/studio-qa/native1080/report.json) |
| [3840 × 2160](../render-review/studio-native2160/readings.html) | 366 px | 18 | 3 | 3 | [264/264](../render-review/studio-qa/native2160/report.json) |

Two marbled d12s showing 12 were read as 2 at every resolution. A marbled d20 showing 13 was withheld at 720p and read as 11 at both larger sizes. One d4 changed from exact to held at 4K. There are too few trials for a general claim about the best resolution. No physical webcam was used. The practical point is that a bigger image cannot always separate paint from a similar dark vein.

### Pattern contrast

[Switch between the same 1080p rolls](../render-review/studio-marble.html#roll=6&view=1&die=9&show=1). These three batches vary only the color ramp of Patina resin. At --patina-contrast 1 the original dark veins are present. At 0.5 the two darker pigments move halfway toward the pale base in sRGB. At 0 they have the same color as the base. This changes pattern contrast and average brightness together. The mesh, font, ink, light settings, roll and camera are fixed. These are diagnostic controls. Do not discard the difficult original when evaluating a model.

| Patina | Exact rolls | Wrong rolls | Held rolls | Correct Patina dice |
|---|---:|---:|---:|---:|
| [Original](../render-review/studio-native1080/readings.html) | 19 | 3 | 2 | 28/32 |
| [Fainter](../render-review/studio-faint/readings.html) | 23 | 0 | 1 | 32/32 |
| [Plain](../render-review/studio-plain/readings.html) | 23 | 0 | 1 | 32/32 |

The three wrong totals and one withheld result became exact when the pattern changed. The remaining withheld die in both variants was a translucent Claret d6 showing 6. The [faint](../render-review/studio-qa/faint/report.json) and [plain](../render-review/studio-qa/plain/report.json) image audits each matched all 264 expected inscriptions. A useful next training experiment is to randomize vein strength across several materials and fonts, then test on fresh marbled sets under different lamps. Leave these demo rolls out of fitting.

## Commands for the recorded batches

Run the following only in a new output tree with the required assets. The native comparison generator expects these specific directory names. Restore the [scanned surfaces](../assets/surfaces/README.md) for felt and oak. The original commands ran on Blender 5.0.0, Cycles OptiX and Windows x64.

~~~powershell
python blender-dice/renderer/render_custom_rolls.py --read --out render-review/studio-custom --seed 580761 --tray felt --light window --resolution 1920x1080 --styles garnet,frost,reef,dusk --dice '2d20 + d8=7 + d10=0' --dice '2d4=3 + 2d6 + d8 + d10=6 + d12=9 + d20=20' --dice 'd4 + d6 + d8 + d10 + d12 + d20' --dice '4d6 + 2d8 + d12 + d20 + 2d10 + 2d4' --repeat 4
python blender-dice/renderer/render_custom_rolls.py --read --out render-review/studio-repeats --seed 527105 --tray flannel --light diffuse --resolution 1440x960 --styles lagoon --tilt 6 --samples 24 --dice '12d4' --dice '12d6' --dice '12d8' --dice '12d10' --dice '12d12' --dice '12d20' --dice 'd4=1 + d4=4 + 2d6=6 + d8=1 + d8=7 + d10=0 + d10=9 + d12=2 + d12=12 + d20=1 + d20=11' --repeat 3
python blender-dice/renderer/render_custom_rolls.py --read --out "render-review/studio-limits demo" --dice '12d4=4' --dice '12d10=0' --dice '12d20=20' --dice 'd10=10' --dice 'd4=2 d6=1 d8=7 d10=9 d12=11 d20=19' --seed 612879 --styles shell --light diffuse --layout scrambled --tray flannel --resolution 1200x800 --samples 24 --tilt 12
$scene = @('--seed','591506','--tray','oak','--light','desk','--styles','brass,fruit,claret,night,patina,aqua','--tilt','5','--samples','20','--dice','d4 + d6 + d8 + d10 + d12 + d20','--dice','2d4 + 2d6 + 2d8 + 2d10 + 2d12 + 2d20','--dice','d4=4 + d6=6 + d8=7 + d10=0 + d12=9 + d20=20','--dice','2d20 + d12 + 2d10 + d6 + 2d4','--repeat','6')
python blender-dice/renderer/render_custom_rolls.py --read --out render-review/studio-native720 --resolution 1280x720 @scene
python blender-dice/renderer/render_custom_rolls.py --read --out render-review/studio-native1080 --resolution 1920x1080 @scene
python blender-dice/renderer/render_custom_rolls.py --read --out render-review/studio-native2160 --resolution 3840x2160 @scene
python blender-dice/renderer/render_custom_rolls.py --read --out render-review/studio-faint --resolution 1920x1080 --patina-contrast 0.5 @scene
python blender-dice/renderer/render_custom_rolls.py --read --out render-review/studio-plain --resolution 1920x1080 --patina-contrast 0 @scene
Push-Location dice-reader
python evaluation/compare_native_renders.py
python evaluation/compare_native_renders.py --material
Pop-Location
~~~
