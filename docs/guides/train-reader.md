# Training the Windows Studio reader

Reading a roll only needs the extracted Windows package. These are developer instructions for the local artifacts. The training workspace is much larger than the ZIP. Use a fresh destination for regeneration and keep the originals for comparison.

## Data flow

1. [Blender](render-training-data.md) generates calibrated images, mark quadrilaterals, true body boxes, camera poses and masks. Check the finished mesh, visible ink, d4 triple inscription, d10 zero and 6/9 cues before packing. Do not infer truth from the reader's own boxes. The [artwork results](../reports/renderer-experiments.md) and [visual guide](../../render-review/studio-guide/index.html) cover separate aspects of this check.
2. [prepare_datasets.py](../../dice-reader/learning/prepare_datasets.py) verifies source roles, packs the crops and extracts the labeled dice from full training trays. [augment_camera.py](../../dice-reader/learning/augment_camera.py) generates smaller, noisier, differently exposed views of training examples. A simulated view keeps the identity of its source. This includes the paired camera replay of the reserved diverse trays.
3. The first five synthetic training archives contain 17,286 regions. Six new Studio groups add 14,968 single-die crops and 2,100 dice from 600 rolls. Two matched training archives add 624 controls and 624 non-dice for the guard. The first guard corpus adds 376 earlier negative proposals. These counts describe source examples. They do not count the randomized crops, letter samples or camera transformations as independent physical rolls.
4. Training minimizes label and position errors on small image patches using NumPy. Each group of checkpoints starts from the preceding stage. A deep shape reader predicts the die and estimates the center and size of the scoring print. A second network refines this estimate. A guard sees labeled non-dice and real die shapes rendered under matched conditions. The print models inspect color channels and variants of the crop. The d4 models train on the marks by the raised vertex. The d4 arm reader learns to weight the views of the three inscriptions using their projected baselines. A separate upright reader checks difficult non-d4 results. These [views](../../dice-reader/desktop/FaceReader.cs) share pixels and can make the same mistake.
5. Two checkpoints also see a small fraction of physical numbered d6s. Each of seven appearance folds excludes all photos with that appearance. The final deployment copies use all 240 photos. Only group-excluded checkpoints can contribute physical development results. No other physical die images are used.
6. Check the deployed logits against the matching reference tensors using Check.exe. The desktop reader must not receive the annotated shapes, die positions, desired values or layout in automatic tray mode. Score only what the deployed system would emit. Comparing the image with an empty reference and supplying the count are part of the task.

## Developer prerequisites

Run from `dice-reader` with 64-bit Python, NumPy and Pillow, and the Windows build tools described in [the project README](studio-desktop.md). For the source images, see the separate Blender, GPU and font requirements. The training uses a single OpenBLAS thread per process. Run stages in sequence for lower memory use. Each process reads its own memory-mapped RGB archives and may use several GB of cache. Concurrent training, renderer and Windows ML processes can slow the machine considerably.

For newly labeled camera photos, use the [webcam training and replay profiles](capture-trials.md#train-for-other-webcams). The archived Studio recipes below retain their original inputs.

### Prepare the first inputs

Use the existing `out/cache/poly/` archives, out/marks.onnx and original render folders when present. The older [recipe](../../dice-reader/learning/run_baseline_pipeline.py) can rebuild those inputs. Use its render and preparation stages in a clean worktree. Its old desktop and staging targets describe the first preview. The original numbered cube model needs the [d6 corpus](render-numbered-d6.md). When reproducing the first negative proposal set, use the reviewed [recorded boxes](../../dice-reader/checks/negative_boxes.csv).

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

Prepare Studio from the [render commands](render-training-data.md#recreate-the-recorded-batches). Render jobs must finish and write settings.json before packing. The guard exporter uses the actual detector to propose boxes for negative training. If this changes, check coverage and pairing again before training.

~~~powershell
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\build.ps1 -ChecksOnly
python learning/prepare_datasets.py pack a b c tip stone print dev
python learning/prepare_datasets.py camera blind
.\out\Check.exe hard ../render-review/datasets/studio-guard-train out/cache/studio/guard-neg.csv
python learning/pack_regions.py out/cache/studio/guard-neg --negatives ../render-review/datasets/studio-guard-train out/cache/studio/guard-neg.csv
python learning/pack_regions.py out/cache/studio/guard-pos --trays ../render-review/datasets/studio-guard-train
python learning/prepare_datasets.py audit a b c tip stone print lab dev blind clean dozen --legacy --packed --report out/evaluations/studio/all-splits.json
~~~

The audit checks IDs and file digests, paired training records, label coverage per crop finish and alignment to packed indices. It permits reuse of empty plates. File hashes catch exact copies, not all forms of visual similarity. Render-only source folders, Roll Lab sprites and every derived view of the same underlying image must retain their original split.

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

New d4 training runs require the [Capture build and checker](../../DEVELOPMENT.md#build-capture). They score each candidate in the installed mixed reader, replacing just the corresponding d4 network in a temporary directory. Development images supply body boxes. The reader predicts print location, size, type and result and decides whether to accept the read. The trainer selects fewer wrong accepted results first, then more correct results, keeping the earlier checkpoint on a tie. The separate 24-angle crop diagnostic cannot select a checkpoint. The published Studio run used a different criterion and remains historical evidence.

The two `-all` stages train on all 240 d6 photos for deployment. Use the following commands to prepare the synthetic controls and seven excluded appearance groups for each model. Run the last command after staging and building Studio. It checks the selection and refuses an existing comparison.

~~~powershell
python learning/run_training.py --workflow evaluation --run shape-control token-control shape-folds token-folds
python evaluation/evaluate_d6_photos.py
~~~

To inspect the six earlier guard experiments, run `python learning/run_training.py --workflow experiments`. Reproducing them also needs the baseline `shape1 hard1 hard3` chain. The shipped guard starts from Studio `shape4` through `guard8` and `guard9`.

Each learner exports a training checkpoint, CPU ONNX graph and reference tensors. Teacher labels for angle, shape and position are training targets. At inference every view comes from the input pixels. New generations may differ with fonts, image codecs, render backends and math libraries. Re-run the operating-point checks for each new model selection. Keep the exact same input data on both sides of a software comparison.

## Verification

See [the Studio report](../reports/studio-results.md) for the desktop build, recorded file digests, test commands and outcomes. Old results in [POLYHEDRAL.md](../reports/first-mixed-reader.md) describe a different reader. New work can use all published images for regression. Reserve a different set for a new independent comparison.
