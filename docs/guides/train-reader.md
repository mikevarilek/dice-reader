# Train the detector and the reading models

Capture first finds dice in a tray. The reading models then inspect each box at the original resolution to identify the die and read its score. Choose the experiment that matches the error you saw.

| Symptom | Where to start |
|---|---|
| A die is missing, two dice share one box, or the reader sees a die on an empty mat | [Check the detector on whole trays](#check-the-detector) |
| The box is right but the type or score is wrong | [Try approved camera patches](capture-trials.md#run-a-local-comparison) |
| You need to reproduce the 11 mixed reading models from Studio | [Rebuild the reading models](#rebuild-the-reading-models) |

You can [build Capture](../../README.md#build-from-git) from the recorded Studio ZIP and `locator.onnx` without training anything. The steps below need the [developer tools](../../DEVELOPMENT.md) and local data. Use new output directories and keep the original weights and reports.

## Train the Capture detector

Start from the repository root. Check that the following batches under `render-review/datasets/` have finished rendering. Each needs its scene labels, images and masks.

- [Studio trays](render-training-data.md#recreate-the-recorded-batches) from `studio-train-a`, `studio-train-b`, `studio-train-c` and `studio-train-stone`.
- [Matched dice and lookalikes](render-training-data.md#matched-dice-and-non-dice) from `studio-guard-train`.
- [Patterned trays](../../blender-dice/README.md#detector-scenes) from `locator-train-1` through `locator-train-4`. Keep `locator-dev` and `locator-check` for replay.

The [loader](../../dice-reader/learning/locator_data.py) uses visible die boxes from the labels. It checks the training split, repeated roll IDs, image dimensions and scoring paint inside the correct boxes. A scene with no labeled dice can contain a numbered distractor. Its supplied count can be one. Use the labels to decide whether a die is present.

1. From `dice-reader/`, print the commands with `python learning/run_training.py --workflow locator`. Check the destination names under `out/checkpoints/locator/`. The trainer refuses existing output folders.
2. To repeat the selected training run, use the following command from the same directory.

~~~powershell
python learning/run_training.py --workflow locator objects prints --run
~~~

3. Check `training.jsonl` and `recipe.json` in each stage directory for the input images, hashes and settings. Keep the `.npz` checkpoint and its `.onnx` export together. Return to the repository root before testing.

The first stage trains for 10,500 updates. The second loads the first stage’s **6,000-update checkpoint** and adds the four patterned batches. It trains for 4,800 more updates. The optional `occlusion` experiment uses extra close-dice trays and [reduced accuracy on clear rolls](../../dice-reader/STATUS.md#ml-detection).

### Include real trays in a separate experiment

The selected detector used synthetic scenes only. [Reserve evaluation sets and sessions](capture-trials.md#decide-which-dice-to-set-aside) before collecting training photos. Review every visible die in Capture, including unreadable ones. Confirm clear trays and draw **No die** boxes around false detections.

The [detector trainer](../../dice-reader/learning/train_locator.py) accepts repeated `--session` arguments. Start with the printed stage command from step 1, give it a new output path and add the training session IDs. It reads the latest saved **in-app annotation** for each eligible roll. Each selected session must supply at least one complete schema-2 annotation with a named set or tray. A skipped box disqualifies the frame. Review Dice approvals in a separate file do not replace the original annotation here. Check the camera rows in `training.jsonl` before comparing runs.

## Check the detector

Use the [installed Capture build and checker](../../DEVELOPMENT.md#build-capture) and the 30 synthetic `locator-check` frames. From the repository root, run three tests on the same frames. The first uses the image alone, the second supplies the matching empty photo and the third supplies the correct boxes to isolate the reading models. Each output path must be new.

~~~powershell
$d = 'dice-reader/out/evaluations/locator/paired-run'
$eval = 'dice-reader/evaluation/evaluate_locator.py'
python $eval installed "$d/automatic" --suite locator-check
python $eval installed "$d/reference" --suite locator-check --reference
python $eval supplied "$d/boxes" --suite locator-check
python dice-reader/evaluation/locator_gallery.py render-review/locator-check "$d/automatic" "$d/reference" "$d/index.html"
~~~

Open `index.html` to compare the boxes with and without a reference. Inspect `summary.json` for each run. Count misses, extra boxes, incorrect totals, withheld totals and false totals on controls. Check `results.jsonl` for individual predictions. A correct score on a supplied crop can still accompany a missed die in automatic mode.

For a new checkpoint, first check that Python and Windows ML see the same pixels and produce matching scores. Replace the example path with the checkpoint you trained. Then repeat the first two replays using the ONNX file in place of `installed` and fresh output names. This leaves the installed EXE and detector unchanged.

~~~powershell
$model = 'dice-reader/out/checkpoints/locator/prints/step-4800.npz'
python dice-reader/evaluation/check_locator.py $model render-review/locator-check/trays/map_001.png
~~~

### Repeat the 580-frame regression

The full run uses the [recorded Studio batches](render-training-data.md#recreate-the-recorded-batches), the paired camera views created when [packing Studio development data](#pack-the-studio-renders) and both patterned replay batches. From the repository root, choose a new output directory.

~~~powershell
$d = 'dice-reader/out/evaluations/locator/full-run'
$eval = 'dice-reader/evaluation/evaluate_locator.py'
$suites = '--suite','studio-guard-dev','--suite','studio-dev','--suite','studio-dev-camera','--suite','locator-dev','--suite','studio-close/dev/tight','--suite','studio-close/dev/contact','--suite','studio-close/dev/challenge','--suite','locator-check'
python $eval installed "$d/automatic" @suites
python $eval installed "$d/reference" @suites --reference
~~~

Compare the two summaries with the [recorded results](../../dice-reader/STATUS.md#ml-detection). Each run uses 580 frames. Camera variants repeat the same layouts. Count each source roll once when reporting independent examples. Reserve new artwork, physical sets and sessions for a new test.

## Rebuild the reading models

The following steps reproduce Studio training. Studio tests provide an empty tray and the expected count. Capture estimates the count and treats the reference as optional.

### How the Studio data reaches the reader

1. [Blender](render-training-data.md) generates calibrated images, mark quadrilaterals, true body boxes, camera poses and masks. Check the finished mesh, visible ink, d4 triple inscription, d10 zero and 6/9 cues before packing. Do not infer truth from the reader's own boxes. The [artwork results](../reports/renderer-experiments.md) and [visual guide](../../render-review/studio-guide/index.html) cover separate aspects of this check.
2. [prepare_datasets.py](../../dice-reader/learning/prepare_datasets.py) verifies source roles, packs the crops and extracts the labeled dice from full training trays. [augment_camera.py](../../dice-reader/learning/augment_camera.py) generates smaller, noisier, differently exposed views of training examples. A simulated view keeps the identity of its source. This includes the paired camera replay of the reserved diverse trays.
3. The first five synthetic training archives contain 17,286 regions. Six new Studio groups add 14,968 single-die crops and 2,100 dice from 600 rolls. Two matched training archives add 624 controls and 624 non-dice for the guard. The first guard corpus adds 376 earlier negative proposals. These counts describe source examples. They do not count the randomized crops, letter samples or camera transformations as independent physical rolls.
4. Training minimizes label and position errors on small image patches using NumPy. Each group of checkpoints starts from the preceding stage. A deep shape reader predicts the die and estimates the center and size of the scoring print. A second network refines this estimate. A guard sees labeled non-dice and real die shapes rendered under matched conditions. The print models inspect color channels and variants of the crop. The d4 models train on the marks by the raised vertex. The d4 arm reader learns to weight the views of the three inscriptions using their projected baselines. A separate upright reader checks difficult non-d4 results. These [views](../../dice-reader/desktop/FaceReader.cs) share pixels and can make the same mistake.
5. Two checkpoints also see a small fraction of physical numbered d6s. Each of seven appearance folds excludes all photos with that appearance. The final deployment copies use all 240 photos. Only group-excluded checkpoints can contribute physical development results. No other physical die images are used.
6. Check the deployed logits against the matching reference tensors using Check.exe. During full-tray tests, give Studio only the two images and the count. Keep the labeled boxes, shapes and values for scoring.

### Developer prerequisites

Run from `dice-reader/` with 64-bit Python, NumPy, Pillow and the [Windows build tools](../../DEVELOPMENT.md#build-the-windows-app). New d4 runs also need the [Capture build and checker](../../DEVELOPMENT.md#build-capture) before training. For the source images, see the separate Blender, GPU and font requirements. The training uses a single OpenBLAS thread per process. Run one stage at a time to limit memory use. Each process reads its own memory-mapped RGB archives and may use several GB of cache. Concurrent training, renderer and Windows ML processes can slow the machine considerably.

For newly labeled camera photos, use the [webcam training and replay profiles](capture-trials.md#train-for-other-webcams). The archived Studio recipes below retain their original inputs.

### Prepare the first inputs

Use the existing `out/cache/poly/` archives, `out/marks.onnx` and original render folders when present. The older [recipe](../../dice-reader/learning/run_baseline_pipeline.py) can rebuild those inputs. Use its render and preparation stages in a clean worktree. Its old desktop and staging targets describe the first preview. The original numbered cube model needs the [d6 corpus](render-numbered-d6.md). When reproducing the first negative proposal set, use the reviewed [recorded boxes](../../dice-reader/checks/negative_boxes.csv).

~~~powershell
$env:OPENBLAS_NUM_THREADS = '1'
python learning/run_baseline_pipeline.py --run render-train render-dev render-examples render-variants render-variants2 render-cal render-cal-dev
python learning/run_baseline_pipeline.py --run negative-objects challenges checks sensors
python learning/run_baseline_pipeline.py --run pack-train pack-dev pack-variants pack-variants2 pack-cal pack-cal-dev pack-trays pack-photos pack-recorded
python learning/run_baseline_pipeline.py --run letters mark1 mark2 mark3
python learning/run_baseline_pipeline.py --run marks export-marks
~~~

The Studio print model starts from `out/checkpoints/poly/mark3.npz`. The `marks` and `export-marks` steps supply the separate cube reader.

### Pack the Studio renders

Choose a new report path to preserve earlier results. Prepare Studio from the [render commands](render-training-data.md#recreate-the-recorded-batches). Render jobs must finish and write settings.json before packing. The guard exporter uses the original Studio detector to propose boxes for negative training. If this changes, check coverage and pairing again before training.

~~~powershell
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\build.ps1 -ChecksOnly
python learning/prepare_datasets.py pack a b c tip stone print dev
python learning/prepare_datasets.py camera blind
.\out\Check.exe hard ../render-review/datasets/studio-guard-train out/cache/studio/guard-neg.csv
python learning/pack_regions.py out/cache/studio/guard-neg --negatives ../render-review/datasets/studio-guard-train out/cache/studio/guard-neg.csv
python learning/pack_regions.py out/cache/studio/guard-pos --trays ../render-review/datasets/studio-guard-train
python learning/prepare_datasets.py audit a b c tip stone print lab dev blind clean dozen --legacy --packed --report out/evaluations/studio/all-splits.json
~~~

The audit checks IDs and file digests, paired training records, label coverage per crop finish and alignment to packed indices. It permits reuse of empty plates. File hashes catch exact copies. Visually similar frames can have different hashes. Render-only source folders, Roll Lab sprites and every derived view of the same underlying image must retain their original split.

### Train

[run_training.py](../../dice-reader/learning/run_training.py) prints exact commands without running them by default. The selected mappings in [studio_weights.json](../../dice-reader/learning/studio_weights.json) name the checkpoints to stage. The production plan builds their dependencies in order. Use a clean workspace or run only the missing stages. The runner refuses existing outputs.

~~~powershell
python learning/run_training.py
python learning/run_training.py --run sensor1 shape1 face1 apex1 digit1 refine1 arms1
python learning/run_training.py --run shape2 primary2 apex2 arms2 face2 refine2 digit2
python learning/run_training.py --run shape3 primary3 digit3 face3 refine3 arms3 apex3
python learning/run_training.py --run shape4 refine4 face4 digit4 primary4 interior small
python learning/run_training.py --run guard8 guard9 arms5 apex5 face5 digit5 oriented
python learning/run_training.py --run shape-all token-all
~~~

### Optional comparisons

For each d4 candidate, the trainer swaps one network in a temporary copy of the installed mixed reader. Development images supply body boxes. The reader predicts print location, size, type and result and decides whether to accept the read. The trainer selects fewer wrong accepted results first, then more correct results, keeping the earlier checkpoint on a tie. The separate 24-angle crop diagnostic cannot select a checkpoint. The published Studio run used a different criterion and remains historical evidence.

The two `-all` stages train on all 240 d6 photos for deployment. Use the following commands to prepare the synthetic controls and seven excluded appearance groups for each model. Run the last two commands after staging and building Studio. The comparison checks the selected checkpoints and refuses existing output. The split audit checks the grouped photo folds and the render inventory.

~~~powershell
python learning/run_training.py --workflow evaluation --run shape-control token-control shape-folds token-folds
python evaluation/evaluate_d6_photos.py
python evaluation/audit_splits.py
~~~

To inspect the six earlier guard experiments, run `python learning/run_training.py --workflow experiments`. Reproducing them also needs the baseline `shape1 hard1 hard3` chain. The shipped guard starts from Studio `shape4` through `guard8` and `guard9`.

Each learner exports a training checkpoint, CPU ONNX graph and reference tensors. Teacher labels for angle, shape and position are training targets. At inference every view comes from the input pixels. New generations may differ with fonts, image codecs, render backends and math libraries. Recheck the acceptance thresholds for each new model. Keep the exact same input data on both sides of a software comparison.

## Verification

See [the Studio report](../reports/studio-results.md) for the desktop build, recorded file digests, test commands and outcomes. The [earlier mixed results](../reports/first-mixed-reader.md) describe a different reader. New work can use all published images for regression. Reserve a different set for a new independent comparison.
