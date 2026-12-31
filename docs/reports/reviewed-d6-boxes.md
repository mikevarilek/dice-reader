# Body and numeral boxes for 240 numbered d6 photos

**The original test groups overlapped training.** A second visual review changed 12 appearance labels. For 223 of the 240 test photos, the training split contained at least one photo of the same reviewed appearance. Use `reviewed_appearance` when holding out groups. Even the revised groups cannot establish accuracy on unfamiliar physical sets.

[Review all 240 photos with optional overlays](../../render-review/d6-boxes/index.html) · [Download the manual annotations](../../dice-reader/checks/d6_boxes.csv) · [Check the data](../../dice-reader/evaluation/validate_d6_boxes.py)

These are development photos of one numbered d6 per crop, with 40 examples of each result. The source is the fixed [center-label inventory](../../dice-reader/d6_centers.csv) in [real-images/d6](../../dice-image-set/real-images/d6). The labels let us separate die localization, top mark localization and reading with a supplied crop. The photos lack verified set, session and roll IDs. This snapshot contains no pips, other shapes, multi-die scenes or empty trays.

## How to interpret a row

- `file` names the original PNG. `value` is its recorded result. `appearance` preserves the old group for reproducibility. Use `reviewed_appearance` to build new appearance splits.
- `x,y,w,h` enclose the visible body, including visible sides. Exclude the cast shadow. `mx,my,mw,mh` enclose painted ink on the scoring face, including the separate line or dot on a 6. Exclude decorative borders, engraving walls, side digits and marks seen through translucent resin. Estimate the midpoint of a blurred transition.
- Coordinates are in source pixels from the upper left, X increasing rightward and Y downward. Width and height are extents. The pixel interval along X is `[x, x+w)`. Clip boxes at the image boundary.
- `flags` is empty or a list separated by `|`. Flags can overlap.

| Flag | Rows | Meaning |
| --- | ---: | --- |
| `clipped` | 27 | The visible body reaches the crop boundary. |
| `mark_clipped` | 1 | Part of the top mark lies outside [this yellow 2](../../dice-image-set/real-images/d6/be66b9cc8e2149_d6_2.png). |
| `die_uncertain` | 79 | Blur, shadow, dark-on-dark contrast or reflections make at least one body edge approximate. |
| `mark_uncertain` | 24 | The visible ink boundary is ambiguous. |
| `appearance_changed` | 12 | The second visual grouping differs from the historical one. |

I read the four boundaries of each box from a coordinate grid over the source photo, reviewed all 480 outlines on the originals, and compared crops grouped by appearance and result. I revisited ambiguous examples at native resolution. The grid view used roughly 45% scale. Allow several source pixels of uncertainty even on clear boundaries. This is a single visual review process, without a second independent annotator. I used neither reader predictions nor the original center points to place the boxes. As a cross-check, the old points were a median 11.49 pixels from the new ink-box midpoints, with a maximum of 61.35 pixels. The two definitions of center can differ.

There are **213 unclipped** photos and **134 clean** photos after also excluding uncertain boundaries. Keep the full 240 when measuring behavior on the original snapshot. Use the flags to report clearer or clipped subsets separately. Supplying a box at inference measures assisted performance.

## What changed in the group labels

| Historical group | Original count | Reassigned on review | Reviewed count |
| --- | ---: | --- | ---: |
| Green | 28 | 1 to marble | 29 |
| Marble | 54 | 4 to pink, 1 each to red, yellow and green | 50 |
| Orange | 16 | — | 16 |
| Pink | 57 | 2 to marble | 60 |
| Red | 16 | — | 17 |
| Speckled | 1 | — | 1 |
| Yellow | 68 | 1 each to green and pink | 67 |

A single example placed in the wrong group can expose the same appearance in both training and evaluation. For instance, holding out all 16 original red photos still leaves a red example labeled marble in training. Only the orange and speckled historical holdouts were isolated under this review. The 223 overlaps count visual similarities across a split. They do not establish duplicate images or physical die identity.

For a new comparison, partition by reviewed group before augmentation and train fresh models. Keep the original center CSV and historical fold models for reproducing old experiments. Any model trained on all 240 images is ineligible for a held-out claim on this set. The single speckled 6 cannot support a useful estimate for its group.

## Matching the camera in Blender

The table compares the manual boxes with labels for individual d6 crops in two local Blender 5.0.0 training batches. Values are medians across all listed photos. Body fill is the longest body side divided by the shorter frame side. Mark size is the longest mark side divided by the longest body side. Offset is the mark midpoint minus the body midpoint along Y, divided by body height. Negative means above center.

| Source | Count | Body fill | Mark size | Vertical offset |
| --- | ---: | ---: | ---: | ---: |
| Real, all | 240 | 57.7% | 40.8% | −2.8% |
| Real, unclipped | 213 | 57.6% | 40.9% | −2.8% |
| Real, clean | 134 | 58.2% | 41.7% | −1.4% |
| `poly-train`, seed 17381, 18 samples | 540 | 66.4% | 45.5% | −4.4% |
| `poly-variants`, seed 81472, 15 samples | 432 | 64.9% | 44.6% | −7.3% |

The baseline fills too much of the frame on average. Broader variation brings the scale slightly closer and shifts the ink farther above center. Pose, rotation and the mix of fonts all affect these ratios. Synthetic labels measure projected geometry before camera degradation. Real labels follow visible ink. The figures describe the distribution of this crop collection. They do not determine physical die size, lens settings or recognition accuracy.

Useful comparisons for the next render pass include the following.

- [Yellow](../../dice-image-set/real-images/d6/726769498f6448_d6_4.png) shows a pronounced tilt and blue-green paint. The median offset among 59 unclipped yellow photos is −11.1%, versus −4.2% for 90 baseline citrus renders. Median mark size is 38.3% versus 46.4%. [A 6 uses a dot](../../dice-image-set/real-images/d6/532ca0222aa24d_d6_6.png). White glare can cover much of the ink.
- [Red](../../dice-image-set/real-images/d6/4a71202a04e94e_d6_1.png) shows other digits through the resin and a plain vertical stroke for 1. Median mark size among 15 unclipped red photos is 33.5%, versus 43.4% for 90 baseline ruby renders.
- [Pink](../../dice-image-set/real-images/d6/c0b1314607964e_d6_3.png) has rounded stroke ends and broad black swirls. Its median mark size of 46.7% already resembles baseline orchid at 45.2%. [Marble](../../dice-image-set/real-images/d6/2201535b833144_d6_6.png) combines angular pale digits, a fine dark edge and silver swirls. [Green](../../dice-image-set/real-images/d6/86d79abb71354f_d6_4.png) has broad fields of lime and dark green. [Orange](../../dice-image-set/real-images/d6/fda0396be4bb47_d6_6.png) has blue paint with a dark outline and a broken dark border. The lone [speckled photo](../../dice-image-set/real-images/d6/0ad4a52e9f654b_d6_6.png) has a red digit and underline.
- All six non-yellow groups use a bar beneath the 6. Including the cue, median mark size on the 36 unclipped real sixes reaches 49.5%, compared with 46.4% on 90 baseline synthetic sixes. Shrinking every synthetic glyph by one factor would worsen this particular gap.
- The green and yellow photos linked above have appreciably rounded corners. A rough circular fit to the projected silhouette gives about 10% of the shorter body span on green and 12% at the upper two corners on yellow. I fit straight lines to the middle of each edge and measured the diagonal setback from their intersection. For a quarter circle, setback along each axis is `radius × (1 − 1/√2)`. Blur and perspective limit the estimate. Baseline d6 bevel widths in `settings.json` range from 3.2% to 7.2% of model edge length. Try some more rounded examples while keeping the sharper shapes.
- Include dark charcoal surfaces, embossed brown grids, sharply defined shadows, glossy spots, sensor grain and defocus. These photos cannot establish how often the same conditions occur on other tables or for other die shapes.

## Reproduce the checks

Run from the workspace root with Python, NumPy and Pillow. These CPU checks ran on Windows with a Ryzen 7 5800. They read the CSV and PNG dimensions, verify filename and value consistency, box containment, clipping flags and appearance changes, and print the group counts, overlap and percentiles. Use the second command when both local batches exist. The last writes a new HTML file linking to the source photos and refuses to overwrite an existing file.

```powershell
python dice-reader/evaluation/validate_d6_boxes.py
python dice-reader/evaluation/validate_d6_boxes.py --batch render-review/datasets/poly-train --batch render-review/datasets/poly-variants
python dice-reader/evaluation/validate_d6_boxes.py --gallery render-review/d6-boxes/gallery.html
```

The [offline review page](../../render-review/d6-boxes/index.html) was checked in Chrome with 240 image elements and 480 outlines. Check “Hide boxes” to inspect the original edges. The automated checks cannot decide whether a visually estimated boundary or appearance label is correct.
