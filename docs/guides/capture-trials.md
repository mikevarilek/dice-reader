# Try a new reader on your own dice

Open [Review Dice.cmd](../../Review%20Dice.cmd) and choose **Capture plan**. The plan shows what you have, where the reader made mistakes and what to photograph next. A trial adapts the detector and eligible readers, then compares them with the installed reader. Your installed app stays in place.

## Decide which dice to set aside

Press **Space** to label a roll. Capture creates a session ID on launch and saves camera photos in one pool. You can add physical set and die IDs with **Ctrl+D** or during [review](review-loop.md). Use a consistent ID for each set. For trials, collect different sets in separate launches.

When you [run a trial](#run-a-local-comparison), the [splitter](../../dice-reader/learning/trial_split.py) groups photos that share a session, a known physical set or an identical camera image. A mixed roll can link several sets. The trial holds out about one in five eligible groups, with at least one for comparison and approved examples left for training. It stops if there is no safe division.

The first trial preparation records roles in `local-data/roles.json`. Each new session inherits the role of any connected set or image. An unrelated new approved session joins training once comparison groups exist. A generic export also pins its training groups, even if only one group exists. Collect a second independent group for validation. Restore the registry from backup if it disappears. A new link between different roles stops the run.

Keep physical set, surface and artwork IDs separate. Use the same set ID across appearances of a physical set. Use a surface ID like `oak` for material, and an artwork ID for a particular print or illustration. Reserve distinct artwork IDs before matching or training when measuring transfer to new designs.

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

Reopen the launcher. A match on **either** a session or a set removes the roll from the active review queue, die library and assisted training export. Use both session and set lists for each explicit assignment. Add `reserved_artwork` for designs you want to withhold. Back up the whole ignored local-data folder with the checkpoints and caches. Git cannot restore these decisions.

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

Use the [developer setup](../../DEVELOPMENT.md), installed Capture checker, matching Studio checkpoints, packed `out/cache/poly/train` and full detector scenes, including the four locator training batches. Run from the repository root.

~~~powershell
& ".\Review Dice.cmd" --verify
~~~

**Verify the first photo of every comparison roll.** The browser hides predictions and prior boxes. Draw each body and scoring region from scratch. Name the set and surface. A cancelled first label still needs verification. A retry cannot supply the answer. Download decisions and drag the JSON onto **Review Dice.cmd**. When two readings disagree, inspect the evidence and confirm the correct answer on the disputed photo. Retain the original and independent labels. The verifier lists unresolved cases and exclusions and blocks scoring until all first exposures have decisions.

~~~powershell
& ".\Review Dice.cmd" --trial first-pass
~~~

Each epoch shuffles and uses every eligible example once with normal augmentation. It adds shifted crops for rejection, balances synthetic groups and repeats scarce camera examples up to seven extra times before adding error practice and batch padding. Each pass covers the detector's individual boxes, marked lookalikes and clear trays. Shape uses eligible positive and negative crops. Token needs a readable print. Guard updates when there are explicit negatives. A literal d10 “10” and unreadable dice still teach the detector. Other specialist weights stay fixed.

The default maximum is five epochs. Training stops after two consecutive epochs without a better validation result. Each wrong roll with a total, total on an unreadable roll or false empty-tray total costs two exact rolls. Ties favor fewer unsafe answers, fewer misses and extras, then more correct dice. A remaining tie keeps the earlier checkpoint. Treat this policy as a starting point. Inspect wrong answers and coverage before accepting any change.

## Read the results

Under `dice-reader/out/`, open `evaluations/trials/first-pass/index.html` for paired results, detector-only and readers-only comparisons and a run without the reference. Check `changes.html` for changes by session, angle, surface, count, size and type. Use `--previous` with another development trial's report.json to score its candidate on the same inventory. Changed labels and added cases appear separately. Reused validation rolls inform model selection, so they cannot establish independent accuracy.

Check `checkpoints/trials/first-pass/trial.json` for hashes, ancestry, parity checks, exclusions, epoch scores and the selected checkpoint. Each model's JSONL in `epochs/<number>/` lists normal and shifted draws per example. The corresponding cache contains `assisted.json`, `training.jsonl`, the validation path and crop arrays. Check the frozen benchmark's exclusions and the intake queue for pending, held and repeated views. Use `--uniform` to redistribute error repeats or `--pairs 3` to compare both policies across three seeds. Use `--detail 480` to compare detector training with the default 960-pixel camera cache on the same rolls.

### Train with matched dice and whole trays

The [training skill](../../skills/train-captures/SKILL.md) describes Blender recipes and visual checks. Each matched training batch needs current source approvals, an independently reviewed close proof and both mesh and pixel receipts. Changing an image, mask, manifest or renderer invalidates the receipt. A surface batch needs a matching observation and visual review. Repeat the input options for each verified batch or omit them when none qualify.

~~~powershell
python -B dice-reader/learning/capture_trial.py $name --epochs 5 --patience 2 --matched $profile $batch --background $surfaceBatch
~~~

### Score a frozen candidate

Before collection, lock the total with `python -B dice-reader/learning/benchmarks.py reserved --declare $rollCount`. For an extension, declare the new cumulative total after verifying the old inventory and before adding rolls. Reserve fresh sessions, sets and any distinct artwork in splits.json before training. Include every first attempt. Keep deliberately staged challenges separate. After freezing the candidate, verify the reserved first photos without predictions. Repeat the verification command after importing the decisions. It prints the sealed inventory path. Assign that path to `$sealed` and choose an unused `$final` folder.

~~~powershell
python -B dice-reader/learning/benchmarks.py reserved --expected $rollCount --open
$models = "dice-reader/out/checkpoints/trials/$name"
$manifest = "dice-reader/out/cache/trials/$name/assisted.json"
python -B dice-reader/evaluation/compare_capture.py --candidate $models --manifest $manifest --output $final --reserved --benchmark $sealed
python -B dice-reader/evaluation/trial_changes.py "$final/report.json"
~~~

The seal covers first exposures, original inputs, verification, exclusions, runner and scoring code. A change requires a new version. To correct a verification, pass `--recheck` with its `verification_id` to benchmarks.py. This archives both answers and requests a new reading. The first-use ledger marks an exposure when replay starts, including interrupted attempts. Treat repeated frames as regression evidence. Never select weights or thresholds using final scores.

### Preview and restore the application

~~~powershell
python -B dice-reader/release/candidate.py preview $name
$preview = "dice-reader/out/previews/$name"
python -B dice-reader/evaluation/replay_video.py $video $output --runner "$preview/CaptureChecks.exe" --models "$preview/DiceReader" --events $events --compare-installed
~~~

Use an unused JSONL output path outside the preview. Supply reviewed intervals as a JSON array with `motion_ms`, `rest_ms`, `end_ms` and expected `total` (null for an empty or unreadable roll). Read the paired `.replay.json` report before deciding. It flags lost correct totals, extra wrong or stale frames and flicker. Check the timing difference, withheld rolls and displayed values in both logs. Run the preview's DiceReader.exe on the webcam. Try a reroll in place, a changed count and Space immediately after lock. Check the saved image and value against the overlay. Only the human trying the preview can confirm promotion.

~~~powershell
python -B dice-reader/release/candidate.py promote $name --video $output --confirm-webcam-and-promote $name
python -B dice-reader/release/candidate.py rollback $backupID
~~~

The second command restores a previous build only when needed. Use the printed backup folder ID. Both operations retain the displaced reader and checker under `out/capture/previous`. A promoted preview carries the selected checkpoints for the next trial. A withdrawn ancestor blocks further adaptation until a clean baseline is restored.

### Check the detector at lower resolutions

After a trial, replay the same development rolls with each camera profile. Replace `first-pass` with the trial name and use fresh output folders. Run from the repository root.

~~~powershell
foreach ($profile in '1080p','1440p') {
    $seal = (Get-Content dice-reader/out/cache/trials/first-pass/validation.json | ConvertFrom-Json).path
    python dice-reader/evaluation/compare_capture.py --webcam-profile $profile --benchmark $seal --candidate dice-reader/out/checkpoints/trials/first-pass --manifest dice-reader/out/cache/trials/first-pass/assisted.json --output "dice-reader/out/evaluations/trials/first-pass-$profile"
}
~~~

Both readers see the same reduced image. Any empty reference gets matching camera settings and independent noise. The report maps detections to the original photo for scoring. Compare misses, abstentions and wrong totals against the native replay. Count each physical roll once across the three views. The simulator cannot validate a physical webcam's frame rate or autofocus.

Open the [local synthetic example](../../dice-reader/out/evaluations/trials/demo-synthetic/index.html) to see the comparison page. To exercise the pipeline without personal data, run `python -B dice-reader/evaluation/smoke_capture_trial.py --epochs`. It exercises a full epoch, diagnostics, preview packaging and checkpoint reuse in temporary folders.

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
