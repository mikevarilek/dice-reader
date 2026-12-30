# dice-reader

ML-based dice type and value reader from a webcam or image.

## Architecture

```
webcam frame
     │
     ▼
detect.py        ← OpenCV contour detection (runs every frame, fast)
     │ crop per die
     ▼
infer.py         ← DiceNet (MobileNetV2 backbone) in background thread
     │ (type, value, confidence)
     ▼
display overlay
```

**DiceNet** (`model.py`) is a MobileNetV2 backbone pretrained on ImageNet with two
output heads: a 6-class die-type head (d4/d6/d8/d10/d12/d20) and a 20-class
value head (1–20). Both are trained jointly with cross-entropy loss.

The webcam inference loop runs at full camera FPS for display.  ML inference
runs in a background thread at ~4 Hz (configurable), so no frame is ever
blocked.

## Setup

PyTorch CUDA wheels require **Python 3.12**. Create a virtual environment with the right Python first:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\activate
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu124
pip install opencv-python Pillow
```

> Don't have Python 3.12? Install it with `winget install Python.Python.3.12`

**Always activate the venv before running any script:**

```powershell
.\.venv\Scripts\activate
```

## Training

Generate a dataset first with the `dice-image-set` tool, then:

```powershell
.\.venv\Scripts\activate
python train.py --labels ../dice-image-set/labels.jsonl --dataset-root ../dice-image-set --output dice_model.pth --epochs 20
```

Options:

| Flag | Default | Description |
|---|---|---|
| `--epochs` | 20 | Training epochs |
| `--batch-size` | 32 | Batch size |
| `--lr` | 1e-3 | Learning rate |
| `--allow-cpu` | off | Allow training without a GPU (slow) |
| `--augment-heavy` | off | Enable heavy augmentation (see below) |
| `--freeze-backbone` | off | Two-phase backbone freeze schedule (see below) |
| `--freeze-epochs` | 5 | Head-only epochs before unfreezing backbone (used with `--freeze-backbone`) |
| `--unfreeze-blocks` | 3 | Number of trailing backbone blocks to unfreeze in phase 2 |

### `--freeze-backbone`

Standard transfer learning schedule that improves generalization on small datasets:

- **Phase 1 (epochs 1–N):** The MobileNetV2 backbone is fully frozen. Only the type and value heads are trained at full LR. The pretrained ImageNet features are preserved while the heads adapt to dice.
- **Phase 2 (epochs N+1 onward):** The last `--unfreeze-blocks` backbone blocks are unfrozen and trained at `LR / 10`. Fine-tunes the high-level features for dice without disturbing earlier, more general layers.

```powershell
python train.py --labels ../dice-image-set/labels.jsonl --dataset-root ../dice-image-set --output dice_model.pth --epochs 20 --freeze-backbone --freeze-epochs 5 --unfreeze-blocks 3
```

Recommended when training on datasets under ~10K images, where full end-to-end training from epoch 1 risks overfitting.

### `--augment-heavy`

Applies a richer set of augmentations each training step to close the gap between clean
synthetic renders and real-world webcam footage:

| Augmentation | Simulates |
|---|---|
| JPEG artifacts (p=0.4) | Lossy webcam encoding |
| Motion blur 3–5 px (p=0.3) | Die or hand movement |
| Gaussian blur σ 0.5–3.0 (p=0.5) | Out-of-focus webcam |
| Gaussian noise (always, small) | Sensor noise |
| Random erasing / cutout (p=0.3) | Partial occlusion |
| Random perspective warp (p=0.5) | Off-angle viewing |
| Stronger color jitter | Wider lighting variation |

Recommended when the model struggles with real dice after training on synthetic images.

### Sim-to-real workflow (synthetic + real images)

When you have a large synthetic dataset and a small set of real photos, use these flags
together to prevent the real images from being drowned out:

**Step 1 — format your real labels.** Create a `real_labels.jsonl` alongside your real
image folder.  Each line needs at minimum:

```json
{"file": "images/real_001.jpg", "dice_type": "d6", "value": 3, "split": "train", "source": "real"}
```

The `source` field (`"real"`) is what the trainer uses to distinguish the two populations.
Use `"split": "test"` for held-out real images you want as your validation set.

**Step 2 — train with weighted sampling + real val set.**

```powershell
python train.py \
  --labels ../dice-image-set/labels.jsonl \
  --dataset-root ../dice-image-set \
  --real-labels ../real-images:real_labels.jsonl \
  --real-weight 20 \
  --output dice_model.pth \
  --epochs 30 \
  --augment-heavy \
  --freeze-backbone
```

`--real-weight 20` means each real image is sampled ~20× more often than each synthetic
image per epoch. With a 100:1 ratio this brings real images to ~17% of each epoch.
The validation metric automatically uses your real test split so accuracy reflects true
real-world performance.

**Step 3 — fine-tune on real images only** (optional but recommended):

```powershell
python train.py \
  --labels ../dice-image-set/labels.jsonl \
  --dataset-root ../dice-image-set \
  --real-labels ../real-images:real_labels.jsonl \
  --real-weight 20 \
  --output dice_model.pth \
  --epochs 30 \
  --augment-heavy \
  --freeze-backbone \
  --finetune-real \
  --finetune-epochs 20 \
  --finetune-lr 1e-4
```

This adds a third phase after main training: the backbone is re-frozen and the heads
are fine-tuned on real images only at a low LR. Saves a separate `dice_model_finetune.pth`
checkpoint.

| Flag | Default | Description |
|---|---|---|
| `--real-labels ROOT:PATH` | — | Real image label file (repeat for multiple datasets) |
| `--real-weight` | 10 | Oversample multiplier for real images in WeightedRandomSampler |
| `--finetune-real` | off | Add a real-only fine-tune phase after main training |
| `--finetune-epochs` | 20 | Epochs in the fine-tune phase |
| `--finetune-lr` | 1e-4 | LR for fine-tune (much lower than `--lr` to avoid forgetting) |

**Why this approach works:**

1. Real images in training are upsampled so they appear proportionally, not just once per epoch out of thousands of synthetic images.
2. Validation is measured exclusively on real images, giving you an honest sim-to-real accuracy signal.
3. The fine-tune phase uses the full synthetic-pretrained weights as a starting point — the backbone already understands die shapes, faces, and pips. The fine-tune step just adapts the output heads to real-image lighting and texture without discarding everything learned from synthetic data.

## Webcam

```powershell
.\.venv\Scripts\activate
python webcam.py dice_model.pth
```

### Options

| Flag | Default | Description |
|---|---|---|
| `--camera N` | 0 | Camera index |
| `--interval N` | 0.25 | Inference interval in seconds (~4 Hz) |
| `--conf-gate THRESH` | 0.0 (off) | Hide labels below this type confidence (e.g. `0.6`) |
| `--temporal-window N` | 0 (off) | Rolling window size for temporal filtering (e.g. `5`) |
| `--temporal-min N` | 3 | Min consecutive detections before showing a label |

### `--conf-gate`

Suppresses any label where the model's type confidence is below the threshold.
The simplest fix for false positives — no retraining needed.

```powershell
python webcam.py dice_model.pth --conf-gate 0.6
```

### `--temporal-window` (combines 2.4 + 3.4)

Tracks detection regions across inference cycles using centroid proximity. Two
behaviours in one flag:

- **Consistency gate:** a label only appears after the region has been consistently
  detected for `--temporal-min` frames (default 3 = ~0.75 s at 4 Hz). Flickering
  false positives disappear before they can be shown.
- **Vote ensemble:** the displayed type and value are the **majority vote** over the
  last N predictions in the rolling window. Frame-to-frame noise from blur or lighting
  flicker gets smoothed away.

```powershell
python webcam.py dice_model.pth --temporal-window 5 --temporal-min 3
```

All options compose:

```powershell
python webcam.py dice_model.pth --conf-gate 0.6 --temporal-window 5
```

## Files

| File          | Purpose |
|---------------|---------|
| `model.py`    | DiceNet architecture |
| `dataset.py`  | Dataset loader (reads dice-image-set labels.jsonl) |
| `train.py`    | Training script |
| `detect.py`   | Contour-based die region detector |
| `infer.py`    | Batched ML inference engine |
| `webcam.py`   | Live webcam demo |
