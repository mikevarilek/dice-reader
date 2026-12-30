# Why the reader failed and what to try next

Audit of the local workspace on 2026-12-29.

**Recommendation** — Retain the real photos and capture tools. Spend the next experiment on finding the scoring region in real frames. Keep one simple template reader as a control. Test a small local vision model on the same rolls before investing in a large synthetic data run or a new UI.

## What can be established

The current source has several ways to miss a roll or preserve a wrong reading. No original model weights, training log, frozen split manifest or labeled webcam replay is here. We cannot recover the historical failure rate, determine which revision ran, or rank the causes of that particular run. The Tesseract and pip advice in the old workspace notes describes a different pipeline.

| Finding | Consequence |
|---|---|
| [build_labels.py](../dice-image-set/build_labels.py) finds only 240 numbered d6 photos, 40 per face, and no synthetic files. Its default split gives 192 training and 48 validation photos. | An always-d6 classifier gets 48/48 types right. Training on this snapshot provides no examples of other shapes or background rejection. |
| [dataset_stats.json](../dice-image-set/legacy/dataset_stats.json) records 9,997 simulator samples. Its tilt fields are all zero. [render_web_simulator.py](../dice-image-set/legacy/render_web_simulator.py) disables the random tilt call. The retired Godot capture script used D6Rotations and wrote d6 filenames. | The count is historical. Neither varied viewpoints in that run nor an existing six-type local render set can be assumed. Simulator performance would still need real-camera testing. |
| [capture_photos.py](../dice-image-set/capture_photos.py) saves a user rectangle. [legacy/dataset.py](legacy/dataset.py) resizes the whole image to 224 square. [legacy/webcam.py](legacy/webcam.py) passes tight, unpadded contour boxes to [legacy/infer.py](legacy/infer.py). Saved corrections get 15% padding per side. | The numeral can move and change size across the three paths. Contrast enhancement and normalization are shared, but the framing is inconsistent. No step explicitly selects the scoring face. |
| [legacy/detect.py](legacy/detect.py) uses external Canny contours with fixed minimum area 1,500 px² and maximum 25% of frame area. There are no full-frame box labels here. | A broken outline, merged shadow, texture or touching dice can change the crop or remove the die. Even a perfect crop classifier cannot recover a missing box. The actual detector recall is unknown. |
| [legacy/model.py](legacy/model.py) has seven types including background and six separate value heads. [legacy/train.py](legacy/train.py) uses the **true** type in `_value_accuracy` and selects checkpoints by adding type and value accuracy on the split called test. Live inference uses the predicted type. | A correct d8 head can receive credit even if the displayed prediction is d6. The two percentages cannot tell us how often the displayed pair or whole roll is right. The test split acts as validation. |
| The training transforms flip printed numbers horizontally and vertically. The builder ignores the `none` folder even though capture supports it. The simulator accepts zero and the dataset subtracts one. | Single-axis flips produce mirrored text. Background captures need explicit inclusion. A zero reaching a die head becomes target -1. Normalize labels before training and check their range. |
| The webcam keeps the highest confidence product on a track even with voting disabled. Confidence gates default to zero. A matched background prediction cannot beat the lock. | A wrong early label can survive later agreement. A reroll close to the same centroid may retain the prior result. Detection and inference run in the worker, which then sleeps for the requested interval. The default 250 ms sleep is no throughput guarantee. |

**Tracker replay.** I ran the actual `TemporalFilter(window=1, min_frames=1)` with camera and ML imports stubbed. I kept the same 80 × 80 box at (10, 10) and supplied d6=5 at 0.99 for each confidence, then ten d6=2 predictions at 0.95 for each, then a matched `none`. The displayed value stayed 5 for all twelve updates. An empty detection list cleared it. The next 2 was displayed. This isolates the filter from image recognition. It does not establish how often this happened live.

## What the d6 experiment measured

[The diagnostic](evaluation/probe_d6_centers.py) uses all [240 named photos](d6_centers.csv). The CSV adds approximate top-numeral centers as fractions of image width and height from the upper left, plus seven visual groups estimated by inspecting thumbnails. No photo was excluded. Filename suffixes supply reference values. The group labels are coarse, one group has only one image, and the physical identities and capture sessions are unknown.

The matcher resizes each crop to 160 × 160, samples a disk in polar coordinates, projects its colors onto the strongest color axis and compares normalized patches at 48 rotations. It predicts the closest reference value and always answers. The automatic center looks for strong color edges inside a relatively quiet ring. Its scale assumes these particular crops. The hand-guided variant uses the annotated center on both reference and query photos.

| Input | Default image split | Leave one photo out | Leave one appearance group out |
|---|---:|---:|---:|
| Wide disk, radius 48% of width | 10/48 | 66/240 | 43/240 |
| Fixed central disk, radius 13.5% | 10/48 | 71/240 | 46/240 |
| Automatic center, radius 13.5% | 40/48 | 202/240 | 139/240 |
| Manual center, radius 13.5% | 46/48 | 229/240 | 175/240 |

- **Framing matters.** The median distance between the annotated numeral and image center was 13% of the normalized width, nearly the small patch radius. Automatic centering reduced that distance to 4.5%. On the appearance holdout it recovered 93 more correct answers than a fixed small patch. Hand guidance added another 36. This motivates a dedicated localizer.
- **Familiarity matters.** All 48 default test images had an example of the same visual group and value in training. I verified the seed-42 split against the actual builder. With equal-size reference pools of 172 photos per query, averaging 100 random draws, automatic matching got 194.03/240 with mixed appearances versus 137.89/240 with the query appearance excluded. Reference count alone does not explain the gap.
- **Inspect individual values.** In the automatic appearance holdout, only 11/40 sixes were correct. Eleven were called 1 and eleven were called 5. Fours scored 34/40. A single aggregate hides these failures.
- **CPU cost.** On an AMD Ryzen 7 5800 with Python 3.12.14, NumPy 2.3.5, Pillow 13.0.0 and one OpenBLAS thread, automatic center search alone took 19.1 ms median and 24.2 ms p95 over 240 pre-resized crops in one run. This excludes decoding, resizing, template matching, detection, capture and display.

This is a development experiment on photos inspected during design. It measures a new template method with known type and one pre-cropped die. It cannot estimate DiceNet accuracy, live performance, pip counting, multi-die detection or independent generalization. The 240 images should not become a final acceptance set.

## A practical offline reader

### 1. Control the first capture

Start with a fixed near-overhead webcam, diffuse light, a matte contrasting tray and one stationary numbered d6. Guide the user through framing and focus once. Record an empty tray. Give a specific retry hint for small, blurred, clipped or reflective faces. Measure actual numeral height in pixels. Vary tray size and camera distance to find the minimum readable size for each die, especially two-digit d20s. Upscaling cannot restore a missing underline.

Use low-resolution frame differences to detect motion. Clear prior results immediately on motion or loss of the scene. After settling, take a short burst of distinct sharp frames. Preserve full-resolution pixels for reading. Skip ambiguous cases, compare recent predictions for agreement and expire old results. A user can confirm or correct each proposed roll locally.

### 2. Separate finding, typing and reading

1. **Find and type each die.** For the tray baseline compare an empty-tray difference mask with the existing contour detector. For mixed rolls train or evaluate a small one-stage detector on full real frames with six type labels. Treat missed, merged and duplicate boxes as separate errors. Keep the whole silhouette for type prediction, especially d8 versus d20.
2. **Find the result region.** On each full-resolution die crop predict the top face corners or numeral center and scale. Rectify planar faces where helpful. Keep orientation marks. Train this stage from real annotations plus verified renderer projections. Compare against hand-marked regions to isolate failures.
3. **Read the result.** Compare local templates for a familiar set with a small shared convolutional classifier for printed tokens 0 through 20 plus unreadable. Train with realistic in-plane rotations, exposure, blur and crop jitter. Preserve a whole-crop classifier as a control. Check legal values against predicted type and reject contradictions. Do not force an illegal or uncertain read into a legal number.
4. **Handle exceptions explicitly.** A pip d6 needs top-face pip locations and a valid layout check. A conventional tetrahedral d4 has no horizontal upper face. Detect its repeated apex marks or the corresponding base-edge convention and require agreement when visible. Store literal d10 `0` separately from the standard roll value 10. Treat percentile dice as a separate mode. Use the dot, underline or known neighboring layout for 6 versus 9. If the visible information cannot distinguish them, abstain.
5. **Report the entire roll.** Associate detections across a short settled burst. Show boxes, values and unresolved dice before summing. Never silently return a partial total. Give an explicit retry for touching dice, hands, uncertain count or unresolved readings.

### 3. Prove the improvements on fresh data

- **Pilot.** A proposed first collection is four visually distinct numbered d6s × six values × ten independent placements × two sessions = 480 full frames. Change yaw, tray position, light and camera distance. Add empty trays, hands, tokens, edge cases and short reroll clips. Use two sets for development, one for tuning and one untouched. Test familiar sets on separate sessions as a distinct task. One held-out set is a pilot, so rotate and expand sets before claiming generality.
- **Label once.** Keep raw frames, die boxes, result regions, type, visible token, roll value, readability, set, die, roll, session, camera and lighting IDs. Group all views of one roll together. Freeze an independent final evaluation before fitting. [Grouped evaluation](https://scikit-learn.org/stable/modules/cross_validation.html#cross-validation-iterators-for-grouped-data) describes how to keep related examples together.
- **Diagnose in order.** Run the same reader on hand-marked faces, predicted faces inside hand-marked boxes, then the complete detector and tracker. If manual crops fail, inspect optics, label semantics and the reader first. If only predicted crops fail, improve localization. If only live results fail, replay tracking and latency. Compare real-only and real-plus-synthetic training on identical held-out rolls.
- **Expand deliberately.** Add d20 early as a resolution stress test, then d8, d12, d10 and both d4 conventions. Cover each value and independent sets per type. Test multiple separated dice, then touching or occluded dice. Include unseen cameras and lighting. Synthetic material variation is useful only if it improves a frozen real-world comparison.
- **Score each stage.** Record box precision and recall at IoU ≥ 0.5, type confusion, value accuracy with known type, joint correct pairs over all real dice, extra predictions, and exact rolls with no extras or omissions. Record accepted rolls / attempted rolls, wrong accepted rolls / accepted rolls, false reads on negative scenes, and p50/p95 settle-to-display time. Count abstentions as unresolved in overall success.
- **Proposed targets, unverified.** Start with at least 95% coverage and at most 1% wrong among accepted single-die rolls, p95 under 500 ms after settling on a specified ordinary laptop CPU. Report uncertainty and sample counts by type. Even zero errors in 48 independent accepted trials gives a one-sided 95% upper error bound of about 6% using `1 - 0.05^(1/n)`. It takes 299 independent zero-error accepts to get below 1% under that model. Repeated frames of one roll do not qualify.

### 4. Ship the runtime separately from training

My first target would be a self-contained Windows x64 folder with a camera UI, [ONNX Runtime CPU](https://onnxruntime.ai/docs/get-started/with-csharp.html), local model files, class ordering, preprocessing settings and thresholds. A [.NET self-contained publish](https://learn.microsoft.com/en-us/dotnet/core/deploying/#publish-as-self-contained) bundles .NET. Check native dependencies on a clean machine. The user unzips, launches, grants camera access and frames the tray. No pip, PyTorch, GPU setup, server, account or internet connection. Test first launch with networking disabled. Compare exported predictions with the training model on the same pixels before trying quantization.

If browser delivery becomes a priority, [ONNX Runtime Web](https://onnxruntime.ai/docs/tutorials/web/) supports CPU inference via WebAssembly. [Bundle the runtime binaries](https://onnxruntime.ai/docs/tutorials/web/deploy.html), weights and class lists locally and verify offline startup and camera permission in the intended deployment. A CDN dependency would break a cold offline launch.

### External evidence and limits

The [dieCamera model card](https://huggingface.co/G-G-Games/diecamera-models) describes offline ONNX pipelines for the same six dice. Its authors report 0.411 face accuracy on held-out whole-die crops for one model and 0.55 for d20 in a separate localized evaluation. The test sets differ. Their comparison on shared data has training overlap. Treat those models as candidates for a local benchmark, without assuming accuracy or redistribution rights. The card lists AGPL-3.0. The related [real-frame dataset](https://huggingface.co/datasets/G-G-Games/diecamera-frames) distinguishes verified face values from other labels and lists CC BY-SA 4.0. Review provenance, label quality and terms before reuse. No external weights or images were imported here.

[DiceFinding](https://github.com/TylerDodds/DiceFinding) provides a precedent for controlled overhead geometry and synthetic pose labels. [dicehistogram](https://github.com/markfickett/dicehistogram) illustrates clustering familiar faces under controlled capture. Both are useful comparisons for the proposed pilot. Neither establishes performance on this workspace's cameras or dice.
