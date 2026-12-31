# Studio evaluation protocol

Use this protocol to reproduce the two frozen Windows releases. Both take an empty photo and an expected count. For the current reader, [test Capture on a tray image alone](train-reader.md#check-the-detector).

Compare the [first Windows preview](../../dice-reader/out/releases/DiceReader-win-x64.zip) with [Studio](../../dice-reader/out/releases/DiceReader-Studio-win-x64.zip). The detector, default parameters, component models, local agreement and abstention logic are frozen together. Release hashes identify the evaluated versions. Preserve all cases on either side, including failures. These published comparisons now serve as regression tests.

## Inputs reserved before scoring

- **Diverse** uses 228 Studio test rolls and 21 empty controls. It includes all 60 results. The paired camera simulation uses those same layouts with roughly 63% effective linear resolution, altered exposure, blur, noise and compression. The supplied empty plate and roll undergo separate transformations.
- **Diffuse** uses 78 rolls and seven empties on a separate pale finish. The diverse and diffuse originals form the primary comparison. Report all 306 rolls, the subset with two or more types, and the subset with all six types.
- **Six or twelve** uses 96 rolls and four empties on separate surfaces. Half have one of each, half have two of each. Report separately from the primary comparison and show each count. This checks load and repeated types with 864 more dice.
- **Close placement** uses separate test scenes with tight gaps and projected contact. Score occluded and invalid test cases as rejection challenges. The earlier polyhedral scenes, synthetic training diagnostics, development camera simulations, matched keycaps and Roll Lab sprites are regression or model-selection data only.
- All physical evidence comes from 240 previously examined, individually boxed, numbered d6 photographs. Compare the original model, the new synthetic-only control and the new group-excluded adaptation. No mixed-dice physical accuracy claim is possible from those photographs.

## How to score

The Windows process receives two images, a count and a fresh output path. It has no access through the command to the reference boxes, expected types or expected values. The empty control uses count 1. For each roll, pair boxes by decreasing overlap, once each, at intersection over union of at least 0.50. Every emitted label must match its corresponding location, type and value. Extra or missing dice, even if they have the same value, fail the exact check.

An **exact** roll has a total and satisfies every check. A **wrong** roll has a total but fails at least one check, including a bad layout with the same numeric sum. Everything without a total is **withheld**. For each individual die, count missing boxes, withheld labels, wrong type, wrong value and correct labels independently of the roll result. Keep accepted mistakes even inside withheld rolls. Report extra boxes and false empty totals separately.

Run [the release replay](../../dice-reader/evaluation/replay_releases.py) on both extracted ZIPs. Independently verify their input and executable archive hashes and the gallery records. As a secondary comparison, run the same threshold rules on the four original and paired groups using the C# checker and the synthetic-only shape-control and token-control checkpoints. All helpers stay fixed. These controls have the same fine-tuning step counts without photo batches. They are a comparison of training recipes. They cannot establish how the physical introduction of other die types would change performance.

## Before interpreting the results

Use [the data audit](../../dice-reader/learning/prepare_datasets.py) and [the photo fold check](../../dice-reader/evaluation/audit_splits.py). Inspect [the generation checks](../reports/renderer-experiments.md). Reserved scenes use distinct roll IDs, seeds and source files. The renderer, meshes, label conventions, shading families and foreground algorithm share assumptions across datasets. Even a perfect held-out score would leave the real-camera question open.
