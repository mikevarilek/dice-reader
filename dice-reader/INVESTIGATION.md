# How numeral position affects d6 recognition

On 240 photos of numbered d6s, the template matcher read 46 values correctly with a fixed center, 139 with automatic centering and 175 with a hand-marked center when the original appearance group was excluded. A die can be centered in the image while its top numeral sits near the edge of the crop.

The experiment used one cropped die of known type per image. [A later review](../docs/reports/reviewed-d6-boxes.md) corrected the appearance groups. Use [Studio](../docs/reports/studio-results.md) for current Windows results and [the capture protocol](../docs/guides/physical-rolls.md) for new physical tests.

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

This is a development experiment on photos inspected during design. It measures a new template method with known type and one pre-cropped die. It cannot estimate Windows reader accuracy, live performance, pip counting, multi-die detection or independent generalization. The 240 images should not become a final acceptance set.

## What changed

The current [reader](README.md) locates each die, estimates the scoring region and checks several views of the print. It can withhold a result. The earlier method always guessed. See [Studio results](../docs/reports/studio-results.md) for the separate Windows tests.

To repeat the diagnostic, restore the original photos and run the following from the repository root.

~~~powershell
$env:OPENBLAS_NUM_THREADS = '1'
python dice-reader/evaluation/probe_d6_centers.py
~~~

## External evidence and limits

The [dieCamera model card](https://huggingface.co/G-G-Games/diecamera-models) describes offline ONNX pipelines for the same six dice. Its authors report 0.411 face accuracy on held-out whole-die crops for one model and 0.55 for d20 in a separate localized evaluation. The test sets differ. Their comparison on shared data has training overlap. Treat those models as candidates for a local benchmark, without assuming accuracy or redistribution rights. The card lists AGPL-3.0. The related [real-frame dataset](https://huggingface.co/datasets/G-G-Games/diecamera-frames) distinguishes verified face values from other labels and lists CC BY-SA 4.0. Review provenance, label quality and terms before reuse. No external weights or images were imported here.

[DiceFinding](https://github.com/TylerDodds/DiceFinding) provides a precedent for controlled overhead geometry and synthetic pose labels. [dicehistogram](https://github.com/markfickett/dicehistogram) illustrates clustering familiar faces under controlled capture. Both are useful comparisons for controlled tests. Neither establishes performance on this workspace's cameras or dice.
