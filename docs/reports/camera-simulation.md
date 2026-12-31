# Low-resolution tray replay

[Original frame](../../render-review/poly-dev/trays/mat_tray_005.png) · [Camera approximation](../../render-review/poly-sensor/trays/mat_tray_005.png) · [Generator](../../dice-reader/evaluation/simulate_camera_frames.py)

The [first mixed reader](first-mixed-reader.md) read 55 of 72 synthetic development rolls exactly. After simulated webcam degradation, it read 43 of the same 72 rolls exactly. It found all 252 dice in both runs. The difference came from reading the dice.

In the degraded images, the longest side of each die spanned 53–99 pixels. This replay combines several effects and cannot establish real camera accuracy or a minimum webcam resolution. See [Capture’s webcam guidance](../../dice-reader/README.md#webcam-controls) for setup.

## Reproduce

Run these commands from `dice-reader` on Windows with NumPy, Pillow, a built `out/Check.exe` and the four mixed ONNX models with matching `.check` files. The replay needs about 14 MB of disk space and leaves source images and model files untouched. Use **one** of the first two commands. The first verifies an existing replay byte for byte. The second creates a fresh one and refuses any existing output directory.

```powershell
python evaluation/simulate_camera_frames.py ../render-review/poly-dev ../render-review/poly-sensor --verify
python evaluation/simulate_camera_frames.py ../render-review/poly-dev ../render-review/poly-sensor
```

Use the same executable and weights for both passes. Pick new report names to keep earlier measurements. These commands create a new executable copy and CSVs for a repeat.

```powershell
New-Item -ItemType Directory -Force -Path out/evaluations/desktop | Out-Null
Copy-Item -LiteralPath out/Check.exe -Destination out/evaluations/desktop/sensor-repeat.exe
& .\out\evaluations\desktop\sensor-repeat.exe poly out/shape.onnx out/token.onnx ../render-review/poly-dev out/evaluations/desktop/sensor-repeat-before trays --refine=out/refine.onnx --guard=out/guard.onnx --production
& .\out\evaluations\desktop\sensor-repeat.exe poly out/shape.onnx out/token.onnx ../render-review/poly-sensor out/evaluations/desktop/sensor-repeat-after trays --refine=out/refine.onnx --guard=out/guard.onnx --production
python evaluation/summarize_predictions.py out/evaluations/desktop/sensor-repeat-after
```

## What changed

The source was `poly-dev/scenes.jsonl`, Blender 5.0.0 seed 77417 with 20 samples. There are 24 trays on each of mat, hide and felt, plus one empty view per surface. Each frame has from one to six dice or is empty. The replay seed is 39257. Each frame has its own random stream keyed by the original roll ID.

- Downsample 960 × 640 to 456 × 304 with Lanczos filtering. Use Gaussian blur radius 0.35–0.65 output pixels.
- Apply approximate exposure drift within ±0.16 EV in gamma-encoded RGB and vary the red and blue gains in opposing directions by up to 3%. Add independent Gaussian noise with standard deviation 1.5–3.5 on an 8-bit scale.
- Compress once as JPEG at quality 76–90 with 4:2:0 chroma subsampling. Save the decoded RGB as PNG to retain the same filenames.
- Generate a separately degraded empty reference per surface for background subtraction. Even the three empty tests now use different pixels from their references. The original empty tests compared the render to itself.

All rolls retain their source IDs, labels and development split. All pixel coordinates including ink and cue boxes, silhouettes, quads and face polygons use the same factor of 19/40. The nearest-neighbor mask preserves projected scoring-ink IDs. Its pixels describe geometry before blur and compression. Original visible ink counts are explicitly named `source_visible_ink_pixels`. Sensor parameters appear under `sensor` in each row and in [the reference settings](../../render-review/poly-sensor/settings.json).

With NumPy 2.3.5 and Pillow 13.0.0, `--verify` reproduced every output byte. A separate comparison against the source checked all 55,438 coordinate components within 0.000001 pixel, all 252 scoring masks against their transformed mark bounds within one pixel, and all 75 IDs and frame/reference pairings. Library and codec changes may alter bytes across machines.

## Released mixed reader

On [the original](../../dice-reader/out/evaluations/poly/release-dev-rolls.csv), 55 of 72 rolls were exact. On [the sensor replay](../../dice-reader/out/evaluations/poly/release-sensor-rolls.csv), 43 were exact. Neither released a wrong total. Forty-three were exact in both versions, 12 only in the original and 17 in neither. The detector found all 252 dice in each run with no extra boxes. Correct accepted dice fell from 233 to 211. The d4 fell from 35 to 27 of 40 and d20 from 45 to 37 of 49. The [multi-frame replay](roll-sequences.md) probes the separate issue of stationary decisions.

## Initial paired result

These numbers record a specific development build. The old run omitted the guard and production flags and used `out/evaluations/desktop/sensor-check.exe` and prefixes `out/evaluations/desktop/sensor-before` and `out/evaluations/desktop/sensor-after`. SHA-256 prefixes for the executable, shape, token and refinement models were `16EBCE033055`, `D04F49E97549`, `A2E85D6813F7` and `541EAB6836B0` respectively. Later models or threshold changes require rerunning both passes.

| Metric | [Original](../../dice-reader/out/evaluations/desktop/sensor-before-trays.csv) | [Degraded](../../dice-reader/out/evaluations/desktop/sensor-after-trays.csv) |
| --- | ---: | ---: |
| Matched dice at IoU ≥ 0.5 | 252/252 | 252/252 |
| Extra detections | 0 | 0 |
| Correct type | 252/252 | 252/252 |
| Correct raw type and result | 229/252 | 219/252 |
| Correct value with supplied type and mark box | 246/252 | 240/252 |
| Accepted individual dice | 190/252 | 182/252 |
| Wrong among accepted dice | 1/190 | 0/182 |
| Exact rolls | [32/72](../../dice-reader/out/evaluations/desktop/sensor-before-rolls.csv) | [30/72](../../dice-reader/out/evaluations/desktop/sensor-after-rolls.csv) |
| Wrong rolls among totals shown | 0/32 | 0/30 |
| Rolls withheld | 40/72 | 42/72 |
| Empty tests with false detections | 0/3 | 0/3 |
| CPU p50 / p95 per frame | 71.2 / 151.0 ms | 68.6 / 178.8 ms |

The reader was given the expected count and the empty reference. It predicted each die's type and value. Exact rolls require all boxes matched, all types and values accepted and correct, and no extras. The assisted value row uses the known type and projected scoring-ink center and span. It is separate from automatic reading. Timing covers tray analysis on 75 frames using Windows ML CPU on a Ryzen 7 5800. It excludes file I/O, camera capture, temporal locking, UI and assisted runs.

| Die | Raw correct before | Raw correct after | Accepted after |
| --- | ---: | ---: | ---: |
| d4 | 31/40 | 27/40 | 19/40 |
| d6 | 35/36 | 35/36 | 31/36 |
| d8 | 36/37 | 34/37 | 28/37 |
| d10 | 49/51 | 48/51 | 45/51 |
| d12 | 38/39 | 38/39 | 29/39 |
| d20 | 40/49 | 37/49 | 30/49 |

**The small difference in exact rolls hides changes on 12 trays.** Twenty-five rolls were exact on both, seven only on the original, five only after degradation and 35 on neither. At the die level, 12 raw guesses went from correct to incorrect and two improved. D4 and d20 lost the most correct guesses. In the linked example, the pearl d20 showing 6 was read as 9 both times. Lower confidence caused the reader to withhold that guess in the degraded frame. The original roll was already withheld for a different die.

This replay combines several effects in one pass. It does not isolate which effect caused a failure. The three synthetic surfaces and 72 reused arrangements provide no independent evidence about new objects, changing shadows, moving hands, actual autofocus behavior or physical dice.
