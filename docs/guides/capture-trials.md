# Try a new reader on your own dice

Open [Review Dice.cmd](../../Review%20Dice.cmd) and choose **Capture plan**. The plan shows what you have, where the reader made mistakes and what to photograph next. The default trial keeps the detector fixed. To teach it new surfaces or include newly matched dice, use the [whole-tray trial](#train-with-matched-dice-and-whole-trays). Both options leave the installed reader intact.

## Decide which dice to set aside

Press **Space** to label a roll. Capture creates a session ID on launch and saves camera photos in one pool. You can add physical set and die IDs with **Ctrl+D** or during [review](review-loop.md). Use a consistent ID for each set. For trials, collect different sets in separate launches.

When you [run a trial](#run-a-local-comparison), the [splitter](../../dice-reader/learning/trial_split.py) groups photos that share a session, a known physical set or an identical camera image. A mixed roll can link several sets. The trial holds out about one in five eligible groups, with at least one for comparison and approved examples left for training. It stops if there is no safe division.

The choice uses a repeatable shuffle of the session IDs. The same inputs produce the same comparison across training seeds. Each trial saves its selection in `comparison.json` beside `assisted.json` in its cache. Photos stay in place and the review queue stays available. Adding photos or identifying more sets can change the next trial’s split.

Only the first saved photo of a roll can score. Give it a complete label in Capture. A later approval can supply a missing set name. It cannot replace the first photo or correct its ground truth for the comparison. Results describe development performance on this split. The trial cannot detect unrecorded physical identities or undo earlier use of a die for training or Blender.

### Independent tests and existing assignments

Keep fresh physical sets and sessions aside for a [final accuracy test](physical-rolls.md) before reviewing, training or matching dice. A random subset of previously reviewed rolls cannot establish independence. For that separate protocol, record the session folder names from `local-data/captures/` and physical set IDs in `local-data/splits.json`. Preserve existing assignments. An explicit comparison takes precedence over the automatic split.

~~~json
{
  "comparison_sessions": ["session-b"],
  "comparison_sets": ["blue", "blue-tray"],
  "reserved_sessions": ["session-c"],
  "reserved_sets": ["copper"]
}
~~~

Reopen the launcher. A match on **either** a session or a set removes the roll from the active review queue, die library and assisted training export. An explicit comparison requires **both** a listed session and a listed set in the original annotation.

## Collect examples that help

1. Check pending rolls first. The plan counts approved scores across all six types, then lists missing scores for each physical die. A printed d10 zero scores 10. A literal 10 counts as recorded only. The plan offers missing scores alongside retries and retires a retry after up to two later correct reads. Deliberately placing a face up is useful for training. Keep those staged examples out of the comparison.
2. Try the suggested angle and light. In review, record **overhead** or **oblique** and use **diffuse**, **side** or **dim** for comparable counts. Save clear trays too. If the reader counts a lookalike, box it as **No die**. An empty photo can train the full-frame detector. The patch trial needs a box around a specific object.
3. Check any proposed physical ID. The tool compares a marked die to approved views of the same type using body color, texture and ink. Suggestions require matching printed numbers and similar glyph shapes. It skips close ties and conflicting matches. Use the proposed ID only if you recognize the object. Changing a box, type or print invalidates that suggestion.
4. Approve and import the decisions. The **Die library** groups confirmed views. Use [match-dice](../../skills/match-dice/SKILL.md) to fit a finish, then [review the Blender proof](review-reproduction.md) with a second reviewer. Trial training uses the existing synthetic cache. New proof images stay separate.

### Check size and placement

On **Capture plan**, look for empty columns under **Size and placement**. The plan measures the shorter side of each approved die box in the original pixels. It counts dice centered in the outer fifth of the saved tray as edge examples. Try a different position or a mixed roll with two types touching. The plan estimates possible contact when boxes overlap or come within 5% of the shorter die dimension. Check the photo to confirm.

Follow the crop links to check possible blur and glare. Weak edges and bright pixels inside a labeled mark can also come from pale print or white paint. These hints never exclude a photo or change its training weight.

## Train for other webcams

Capture at 4K when possible. New exports keep the original photos intact and simulate two lower-resolution views **before** extracting the die and background patches. For each real training patch, the sampler chooses a simulated 1080p view with 45% probability, a simulated 1440p view with 25% probability or the native view with 30% probability. The usual random crop and lighting variations still apply. These percentages describe the real patches in a batch. The synthetic portion follows its existing recipe.

The [simulator](../../dice-reader/learning/webcam_profiles.py) uses the full sensor dimensions and the tray offset. A 180-pixel die at 4K retains roughly 90 pixels of detail at 1080p and 120 at 1440p. It varies focus, corner softness, light falloff, exposure, white balance, noise, sharpening and JPEG compression. Smaller inputs keep their available resolution. A different field of view, camera angle or physical lens distortion still needs additional photos or Blender views.

The views share one label, roll ID, split and sampling weight. Each export stores three 320 × 320 RGB patches per region, roughly 900 KiB total. `index.json` records the simulation settings. Older caches remain readable with native views only. A new trial exports the views automatically.

## Run a local comparison

This developer workflow needs the [Capture build and checker](../../DEVELOPMENT.md), NumPy, Pillow, the packed synthetic training set under `dice-reader/out/cache/poly/train/` and the matching Studio checkpoints in `dice-reader/out/checkpoints/studio/`. A source-only checkout lacks these local inputs. Run from the repository root with a fresh lowercase trial name.

~~~powershell
& ".\Review Dice.cmd" --trial first-pass
~~~

The trial exports approved examples and checks the comparison split before training. It rejects overlapping session IDs, set IDs and duplicate training images in the comparison. It copies `locator.onnx` unchanged. For each model it will update, the trainer checks the checkpoint arrays and verifies that the exported bytes match the installed ONNX file.

By default each changed model gets 100 updates of 32 patches each. Synthetic patches fill the remaining slots in each batch.

| Model | Task | Camera patches per update |
|---|---|---|
| Shape | Identify the type and locate the print | Four dice and four background patches when available |
| Token | Read the printed value | Four dice. The trial skips this model without positive examples. |
| Guard | Reject objects that look like dice | Four background patches. The trial skips this model without negatives. |

The capture plan can request another view after either a live mistake or a mistake on the saved photo. It shows these counts separately. For new automatic snapshots, the sampler compares approved boxes with guesses made on the saved pixels. An earlier live mistake alone leaves that photo at its ordinary sampling weight. It gives a wrong accepted read or accepted background a weight of 4, a withheld read 2 and other patches 1. Positive slots keep the same class mix in both runs. Within each class the sampler gives half the probability to uniform selection and half to selection by error weight. Explicit background boxes use the full weights. Misses stay on the capture plan. Unreviewed predictions cannot create targets.

For a control, run the same budget on the same approvals without the error weights.

~~~powershell
python dice-reader/learning/capture_trial.py control --steps 100 --uniform
~~~

For a stronger comparison, run both samplers from the same starting weights with three different seeds.

~~~powershell
python dice-reader/learning/capture_trial.py sampling --steps 100 --pairs 3
~~~

This runs six training trials. Each pair shares synthetic sampling, class slots and camera variation. The images selected within each class can differ. Open `dice-reader/out/evaluations/trials/sampling/index.html` for paired counts and individual comparisons. The same comparison rolls appear six times. Count them once when describing the size of the dataset.

## Read the results

Open `dice-reader/out/evaluations/trials/first-pass/index.html`. Compare exact rolls, wrong totals, withheld rolls, misses, extra boxes and false totals on empty trays. Check whether a drop in errors came at the cost of fewer answers. Expand **Changed outcomes** for the original photo, exact labels, per-die guesses and extra boxes. Check **Same outcome** too. Two wrong rolls can have different errors. Inspect individual predictions, box matches, timings, label sources and excluded frames in `report.json`. Commands, model hashes, Windows ML checks and training logs live under `dice-reader/out/checkpoints/trials/first-pass/`. The training manifest and patch weights live under `dice-reader/out/cache/trials/first-pass/`.

Both readers see the same pixels and any saved empty reference. They estimate the count themselves. Timing includes the first prediction and excludes opening the image and loading the models. This one-frame replay cannot test locking, flicker or rerolls. It can guide development. Reserve new sessions for an accuracy claim. No trial installs weights or changes the production recipe.

### Train with matched dice and whole trays

After approval, ask Codex to [train on the reviewed captures](../../skills/train-captures/SKILL.md). The skill renders new views of each eligible matched die and checks the mesh, masks and visible numbers before training. The development proof stays out of the training batch.

For a manual run, first check the [detector training inputs](train-reader.md#train-the-capture-detector) and `dice-reader/out/checkpoints/locator/prints/step-4800.npz`. Set `$profile` to the exact finish JSON from a **Reviewed close** proof and `$batch` to the corresponding completed training batch under `render-review/datasets/`. Follow the [skill's render and audit steps](../../skills/train-captures/SKILL.md#make-training-images) to produce `audit.json`, `audit.npz` and `pixels.json` inside the batch. Use a fresh name. Repeat `--matched` for each finish. Omit it to train on approved photos and the original synthetic data alone.

~~~powershell
$name = 'whole-tray-01'
python -B dice-reader/learning/capture_trial.py $name --steps 100 --locator-steps 100 --matched $profile $batch
~~~

The trial checks the source approvals and their revisions against its own training split. A profile or proof using a comparison or reserved view stops the run. Each matched batch supplies crops for the reading models and full scenes for the detector. The first updates sample each synthetic crop source once. Subsequent updates favor larger sources in proportion to the square root of their size.

The detector starts from the installed synthetic checkpoint. It uses the approved full frames listed in this trial, including unreadable dice, empty trays and labeled lookalikes. For each category in a batch of 48 patches, one of eight slots draws from approved photos and one from new renders when available. The original synthetic scenes fill the remaining slots. If the only approvals are empty trays without boxes, only the detector changes. Check `detector/training.jsonl`, `trial.json` and the model logs under the trial checkpoint directory. The update budgets are starting points for experiments.

### Score a frozen candidate

The training command already produces a development comparison. To measure accuracy on previously reserved rolls, finish development first. Use the [physical protocol](physical-rolls.md) and confirm that the sets, sessions and artwork were reserved before matching or training. Run this separate command only for an intended final evaluation. The checker requires the original split, manifest and frozen model hashes. Never tune or pick a candidate using these results.

~~~powershell
$out = 'dice-reader/out'
$models = "$out/checkpoints/trials/$name"
$manifest = "$out/cache/trials/$name/assisted.json"
$final = "$out/evaluations/trials/$name/reserved"
python -B dice-reader/evaluation/compare_capture.py --candidate $models --manifest $manifest --output $final --reserved
~~~

To explain changes over time, set `$report` to the current `report.json` and `$previousReport` to the previous one from the same evaluation group. Omit `--previous` for the first report.

~~~powershell
python -B dice-reader/evaluation/trial_changes.py $report --previous $previousReport
~~~

Open `changes.html` beside the current report. Compare the installed reader and candidate on identical frames. Check the previous candidate on unchanged rolls too. If the installed reader stayed the same, its score on the older and expanded sets measures how the mix affected that reader. Look for actual differences in the number of dice, their size and type. Changed labels, reassigned images and dropped rolls can also shift the average. Prior test rolls now serve as regression checks.

### Check the detector at lower resolutions

After a trial, replay the same development rolls with each camera profile. Replace `first-pass` with the trial name and use fresh output folders. Run from the repository root.

~~~powershell
foreach ($profile in '1080p','1440p') {
    python dice-reader/evaluation/compare_capture.py --webcam-profile $profile --candidate dice-reader/out/checkpoints/trials/first-pass --manifest dice-reader/out/cache/trials/first-pass/assisted.json --output "dice-reader/out/evaluations/trials/first-pass-$profile"
}
~~~

Both readers see the same reduced image. Any empty reference gets matching camera settings and independent noise. The report maps detections to the original photo for scoring. Compare misses, abstentions and wrong totals against the native replay. Count each physical roll once across the three views. The simulator cannot validate a physical webcam's frame rate or autofocus.

Open the [local synthetic example](../../dice-reader/out/evaluations/trials/demo-synthetic/index.html) to see the comparison page. To exercise the pipeline without personal data, run `python dice-reader/evaluation/smoke_capture_trial.py`. It uses generated labels, a temporary training fixture and the bundled demo images. It discards the temporary models when finished.

### Compare two physical webcams

1. Use **Comparison** sessions with the same set IDs on both cameras. Fix both above the tray with similar framing and keep lighting steady. Select 1920 × 1080 at 15 fps on one camera and 3840 × 2160 at 15 fps or higher on the other. Capture an empty tray for each camera. Include all six types, mixed rolls, small dice and empty trials.
2. Photograph each throw on both cameras before moving the dice. Label each first snapshot with consistent physical IDs. Mark unreadable results honestly. Keep failures. Record each pair before looking at the replay.
3. Create `local-data/pairs.csv` with one line per throw, no header. Use the two folder names under `local-data/captures/` for each photo. Put the 1080p photo first, as in `session-a/frame-1,session-b/frame-7`. Never pair by score or by nearest timestamp.
4. Run a [local trial](#run-a-local-comparison) with those comparison sessions. Use its original report and a fresh output file.

~~~powershell
$trial = "dice-reader/out/evaluations/trials/first-pass"
python dice-reader/evaluation/compare_webcams.py "$trial/report.json" local-data/pairs.csv "$trial/webcams.json"
~~~

The [paired report](../../dice-reader/evaluation/compare_webcams.py) uses the installed reader on both views. Check the physical roll count, unpaired frames and missing types first. Compare exact rolls, false totals, misses and accepted errors by type and size. Size groups use manual boxes so missed dice still count. Within each group, `warning_size` counts matched predictions below 100 pixels. The camera rates are nominal. This replay measures single-frame results and cannot measure live throughput or autofocus speed.
