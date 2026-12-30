# Render and read a specific roll

[Compare two Windows builds on 16 mixed rolls](../render-review/studio-custom/readings.html) · [Same roll at native 720p, 1080p and 4K](../render-review/studio-native.html) · [Change the veins on a marbled die](../render-review/studio-marble.html)

The [Windows app](../docs/guides/studio-desktop.md) includes **Roll lab** for immediate local trials without Blender. For a portable set of 24 full 3D scenes, [extract the example pack](../dice-reader/out/releases/DiceReader-Tabletop-Trials.zip) and open Start.html. The developer workflow here renders new physical arrangements. A separate Blender render is required for every view.

![Twelve freshly rendered dice with repeat types on felt](../render-review/studio-custom/trays/fc2aab1da4e0_roll_0003.png)

The example above uses four d6s, two d8s, one d12, one d20, two d10s and two d4s. The reader returned 46. [Inspect the scoring regions and any disagreements](../render-review/studio-custom/readings.html#batch=custom&file=fc2aab1da4e0_roll_0003.png&view=after).

## Set the outcome you want to test

From the workspace root in PowerShell, ordinary Python can inspect a proposed roll without loading Blender. It shows scores, printed text and the finish for each die. Omitting a value draws one using the recorded seed.

~~~powershell
python blender-dice/renderer/render_custom_rolls.py --plan --dice "2d20 + d8=7 + d10=0" --seed 812
python blender-dice/validation/test_custom_rolls.py
~~~

- Specify one to twelve dice per expression. Supported shapes are d4, d6, d8, d10, d12 and d20. Separate terms with spaces or plus signs. There are no arithmetic modifiers.
- `2d8=7` sets both d8s to 7. `d8=7 + d8=1` sets one of each. A d10 showing 0 scores 10, so d10=0 and d10=10 produce the same face.
- Repeat the --dice argument to request different mixes in one batch. --repeat 3 runs the entire list three times. Fixed marks stay fixed. Unspecified values and poses can change.
- For one matching set use --styles lagoon. A comma-separated list cycles through shuffled colors within a tray. The [finish and surface tables](renderer/dice_materials.py) define the presets. Tip-only fonts require d4s throughout. Ordinary dice are numbered, with 6/9 cues and the d4 read at its apex.
- Choose diffuse, desk, window, softbox, tent or webcam lighting. Choose 1200x800, 1440x960, 1280x720, 1920x1080 or 3840x2160. Set --tilt to 0–12 degrees off vertical. The two 3:2 modes use a 1200 × 800 placement projection. The 16:9 modes share a 1280 × 720 placement projection. The output is rendered at the requested size. This stops a pixel margin from changing the arrangement. Different aspect ratios can still change a pose.
- The seed controls separate streams for values, material assignment, lighting, placement and path tracing. Keep seed, recipe, order, layout, collection of finishes and field of view fixed for comparisons. Verify world matrices in scenes.jsonl before treating results as paired. A camera-angle change can alter pose visibility and cause placement to be resampled. Use [the matched angle generator](../docs/reports/camera-angles.md) to study angle independently.

## Make an offline comparison

Use [the same Blender and font setup as Studio](../docs/guides/render-training-data.md#start-with-a-small-inspection), with the source workspace and both Windows releases. The launcher looks for BLENDER_EXE, then Blender on PATH, then Blender 5.0 under Program Files. Use a new destination every time. The generator refuses an existing output folder or a saved Blender scene. It runs with factory startup. This workflow needs the two existing Windows ZIPs in dice-reader/out and dice-reader/out/evaluations/studio/baseline. It performs no download or training.

~~~powershell
python blender-dice/renderer/render_custom_rolls.py --read --out render-review/my-first-rolls --seed 812 --dice "2d20 + d8=7 + d10=0" --dice "d4=4 + d6=6 + d8 + d10 + d12=12 + d20" --repeat 2 --styles lagoon,shell --tray flannel
~~~

Open readings.html in the output directory. **Before** and **After** show the old and Studio Windows results. Switch to the reference view to check actual marks. The windows subdirectory contains the replay records. The trays directory contains the original input PNGs. The first image is the matching empty reference. For a direct desktop comparison, use **Open empty tray** once, then set the count and use **Open roll** for each occupied image.

The [launcher](renderer/render_custom_rolls.py) waits for the Blender child. Two local background renders stalled during shutdown after writing the final settings. The --read path lets active rendering finish without a time limit. If the process remains after the complete settings file appears for 90 seconds, it warns, closes just that background child and validates the completed output. A nonzero process exit otherwise fails the run. A render-only session has no parent watchdog.

For a render without running the reader, pass the same options after Blender's separator and omit --read. The separate comparison command can verify or resume a finished dataset. The reader gets no labels. The [validator](../dice-reader/evaluation/evaluate_custom_rolls.py) cross-checks requested scores, recipe hashes, mask IDs, camera settings, matching empty frame and file dimensions. If the output is incomplete, render to a fresh folder.

~~~powershell
$blender = 'C:\Program Files\Blender Foundation\Blender 5.0\blender.exe'
$flags = @('--background','--factory-startup','--python-exit-code','1','--threads','2','--python')
& $blender @flags blender-dice/renderer/render_custom_rolls.py -- --out render-review/new-demo --dice "2d10=0 + d6=6 + 3d4" --seed 717
Push-Location dice-reader
python evaluation/evaluate_custom_rolls.py ../render-review/new-demo --labels
python evaluation/evaluate_custom_rolls.py ../render-review/new-demo
python evaluation/evaluate_custom_rolls.py ../render-review/new-demo --verify
Pop-Location
~~~

For independent checks of the mesh, projected inscriptions, visibility masks and known-position print, use a new audit folder. These tests require the separate Python packages in [the Studio setup](../docs/guides/render-training-data.md). --rays -1 checks every view.

~~~powershell
& $blender @flags blender-dice/validation/validate_blender_meshes.py -- --batch render-review/new-demo --output render-review/new-demo-audit --rays -1
python blender-dice/validation/validate_dataset.py render-review/new-demo render-review/new-demo-audit --report render-review/new-demo-audit/report.json
~~~

## Recorded experiments

These are hand-picked **post-release demonstrations** with new poses, some familiar training and demo finishes, separated silhouettes and known counts. Keep them out of training and independent test estimates.

### Known mixes

The first 16 [felt trays](../render-review/studio-custom/readings.html) used a 1920 × 1080 render with Garnet, Frost, Reef and Dusk. The first preview got 6 of 16 exactly right and withheld ten. Studio returned all 16 exactly. The [independent checks](../render-review/studio-qa/custom/report.json) verified 120 die projections and matched all 160 scoring marks at their known locations. These images preceded the fixed placement-projection change. New reproductions with the same seed can differ if a near-edge placement is resampled.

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

Run the following only in a new output tree with the required assets. The native comparison generator expects these specific directory names. The article's galleries link the local results. The original commands ran on Blender 5.0.0, Cycles OptiX and Windows x64.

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
