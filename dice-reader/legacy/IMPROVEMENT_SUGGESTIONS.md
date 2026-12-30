# Dice Reader & Dataset — Improvement Suggestions

A collection of actionable ideas for improving real-world performance. Ordered roughly by expected impact.

---

## 1. Dataset — Closing the Sim-to-Real Gap

The core problem is that the model has only ever seen renders from one 3D simulator. Real dice look fundamentally different: surface texture, specular highlights, plastic/metal sheen, embossed vs. painted numerals, worn corners, and random table-surface reflections. The model has no concept of any of this.

### 1.1 Synthetic augmentation at training time (highest ROI)

Rather than generating more clean renders, apply heavy augmentation **during training** to make the model robust to visual noise it hasn't explicitly seen.

Suggested augmentations (via `torchvision.transforms` or `albumentations`):

| Augmentation | Why |
|---|---|
| Gaussian blur (σ 0.5–3.0) | Simulate out-of-focus webcam |
| Motion blur (kernel 3–9px) | Simulate hand/die movement |
| JPEG compression artifacts (quality 40–85) | Simulate lossy webcam encoding |
| Random brightness/contrast/saturation jitter | Lighting variation |
| Random hue shift | Real dice have more color variation than the simulator |
| Gaussian noise | Sensor noise from low-cost webcams |
| Random perspective warp | Viewing angle variation beyond the 0–30° tilt already captured |
| Random erasing / cutout patches | Simulate partial occlusion (fingers, other dice) |
| Simulate table texture overlay | Blend a semi-transparent texture into the background |

Apply at least 3–4 of these stochastically each training step. This alone can close a significant portion of the domain gap without collecting a single new photo.

### 1.2 Replace the third-party simulator with a local renderer

Depending on dice-simulator.com means the pipeline breaks if the site changes or goes down, and limits control over geometry, lighting, and camera. Better options:

- **Blender + Python (`bpy`)** — Full control over geometry, materials (PBR, roughness, IOR), HDRI lighting environments, camera placement, and render quality. Can produce photorealistic renders and export them at scale with no browser dependency.
- **Godot + GDScript headless export** — If the project already has Godot tooling, a minimal scene with a dice mesh can be scripted to render frames and output labels. Easier to set up than Blender pipelines, less photorealistic.
- **PyBullet / MuJoCo** — Physics-based simulation, less useful for render quality but good for generating physically plausible resting orientations.

Using Blender would allow: multiple lighting rigs (overhead, side, two-point), random HDRI backgrounds, physically accurate dice materials (rough plastic, metal, resin), and programmatic control over every variable. This would produce the richest dataset at zero ongoing dependency cost.

### 1.3 Background diversity

Currently every image has the same flat simulator background. In real use, dice sit on:
- Wood grain tables
- Game mats (neoprene with textures/artwork)
- Character sheets
- Hands / fingers
- Foam tiles

**Suggestion:** After screenshotting the die, composite it over a random background crop from a freely-licensed texture library (e.g. CC0 textures from ambientCG or Poly Haven). This can be done in post-processing on existing renders by removing the flat background (it's a known solid color) and alpha-compositing over a texture.

### 1.4 Simulate blur as a post-processing step on existing images

Webcams at short distances often have narrow depth of field. You can simulate this cheaply on existing renders:
- Apply a mild radial blur from center-outward (edges blurrier than center)
- Vary the degree of blur per sample

This requires no new generation — just a post-processing pass on the existing `images/` directory.

### 1.5 Value distribution balance across all die types

A d20 has 20 values and a d4 has only 4. At 100 samples per value, you need 5× more d20 images than d4 images. Verify that `--balanced` balances at the **value level per type**, not just at the die-type level. Rare values on high-face dice (e.g., rolling a 20 on a d20) are statistically less common in physics simulations and may be underrepresented, causing poor accuracy on those values.

---

## 2. Detection — Reducing False Positives

The current detector (`legacy/detect.py`) uses contour-based edge detection with only area and aspect ratio filtering. It has no concept of what a die looks like — any similarly-shaped object (a phone, a coaster, a piece of paper) passes the filter.

### 2.1 Add a binary "is this a die?" confidence gate

After ML inference, add a threshold check on `type_conf` before displaying a label. If `type_conf < 0.6` (or some tuned threshold), suppress the label entirely rather than showing a low-confidence guess.

This is the simplest fix for false positives and requires no retraining — just a threshold in `legacy/webcam.py`.

### 2.2 Train an explicit "background/not-a-die" class

Add a 7th class to the type head: `"none"` (or `"background"`). During training, feed it cropped patches of non-dice objects (table surface, coins, game tokens, paper) labeled as `"none"`. The model then learns to explicitly reject non-dice rather than being forced to classify everything as one of 6 die types.

Generating "none" class samples: crop random rectangles from tabletop photos, or collect them from rejected detections in the webcam session.

### 2.3 Geometric shape filtering in the detector

Real dice have predictable geometry:
- **d6**: very square bounding box (aspect ≈ 1:1)
- **d4**: triangular, atypical bounding box
- **d20**: nearly circular convex hull

Compute the **solidity** (`contour_area / hull_area`) and **circularity** (`4π × area / perimeter²`) of each contour. Many false positives (fingers, edges of objects) will have low solidity. A minimum solidity of ~0.75 rejects most non-convex garbage.

### 2.4 Temporal consistency filtering

A die sitting on a table doesn't move between frames. False positives tend to flicker — a region is detected in one frame but not the next. Track detections across frames and only display a label once a region has been consistently detected for N consecutive frames (e.g., N=3–5 at 4 Hz = 0.75–1.25 seconds). This is a simple rolling buffer, no ML required.

---

## 3. Inference — Handling Blur and Low-Quality Input

### 3.1 Preprocessing: sharpening before inference

Before feeding a crop to the model, apply an unsharp mask or Laplacian sharpening filter. This won't recover information that's truly lost, but it can help with mild blur — especially since all training images are crisp renders. Making the input look more like the training data increases the chance of a correct prediction.

```python
# Example: simple unsharp mask
import cv2
blurred = cv2.GaussianBlur(crop, (0, 0), 3)
sharp = cv2.addWeighted(crop, 1.5, blurred, -0.5, 0)
```

### 3.2 Preprocessing: blur detection and skip

Compute the **Laplacian variance** of each crop before sending it to inference. If the variance is below a threshold, the crop is too blurry to classify reliably — skip inference and display a "?" or nothing instead of a confident wrong answer.

```python
def is_too_blurry(crop, threshold=80):
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    return cv2.Laplacian(gray, cv2.CV_64F).var() < threshold
```

Threshold needs calibration per-camera, but values around 50–150 work well for typical webcams.

### 3.3 Multi-crop ensemble

Instead of feeding one crop per die to the model, take the same crop with slight augmentation (2–3 rotations, flips, slight brightness shifts) and average the softmax outputs before making a prediction. This is test-time augmentation (TTA) — it's slower but more robust. The background inference thread at 4 Hz can absorb the extra cost.

### 3.4 Temporal vote ensemble

Instead of displaying the latest prediction, maintain a rolling buffer of the last N=5 predictions for each tracked die region. Display the **majority vote** type and value. This smooths out frame-to-frame noise from blur, lighting flicker, and low-confidence frames, and only requires a deque per tracked region.

---

## 4. Model Architecture

### 4.1 Freeze the backbone, fine-tune only the heads (faster convergence)

Currently the entire MobileNetV2 backbone is trainable from epoch 1. With a small dataset (< 10K images), this risks overfit. A better schedule:
1. Freeze `model.features`, train only the two heads for 5 epochs.
2. Unfreeze the last 2–3 backbone blocks, train at 10× lower LR for remaining epochs.

This is standard transfer learning practice and usually improves generalization on small datasets.

### 4.2 Separate detection and classification models

Consider splitting the problem:
- **Stage 1 (fast):** Binary die/not-die classifier or a lightweight object detector (e.g. YOLOv8-nano) that outputs bounding boxes. Runs every frame.
- **Stage 2 (slower):** DiceNet on confirmed die crops only.

YOLOv8-nano can be fine-tuned on a die detection dataset (just bounding boxes, no value labels needed) and runs at real-time speed. This would dramatically cut false positives at the detection stage, before the classifier is even invoked.

### 4.3 Label smoothing

Add label smoothing (ε=0.1) to the cross-entropy loss. This reduces overconfidence on training data and produces better-calibrated confidence scores at inference time — meaning the confidence values you display to the user would be more meaningful.

---

## 5. Dataset Generation — Structural Improvements

### 5.1 Decouple from the third-party website

Every run of `render_web_simulator.py` depends on `dice-simulator.com` being up, not changing its DOM, and responding fast. The Playwright automation is fragile by nature. Moving to a self-hosted renderer (see §1.2) would make generation:
- Fully offline
- Faster (no network latency, no animation wait)
- More controllable (custom die meshes, materials, scene setup)

### 5.2 Render more die orientations per roll

Currently the camera is randomized after each roll. If the animation settle time is the bottleneck, consider taking **multiple screenshots per roll** at different camera angles (e.g., 4–8 angles around the same settled die). This multiplies dataset size with minimal extra time cost, since the expensive step (waiting for the physics to settle) is done once per roll.

### 5.3 Synthetic "hard negatives" for the "none" class

Generate patches that look superficially like dice — circular coins, square tokens, round counters — and label them as background. These are **hard negatives**: they fool the contour detector but should be rejected by the classifier. Pillow can generate simple geometric shapes with randomized colors at zero cost.

### 5.4 Render-time background randomization

Instead of post-processing compositing (§1.3), pass a random background into the renderer directly. In Blender this means randomizing the HDRI or the table surface material. In the current Playwright-based setup, you can inject a `background-image: url(...)` CSS property into the page body before screenshotting, using a texture served from a local file server.

---

## 6. Evaluation

### 6.1 Build a small real-photo validation set

Even a few dozen real photos (phone camera, good lighting, 6 die types × a few values each) would give an honest benchmark of real-world performance, separate from the synthetic test split. Currently the test split is drawn from the same synthetic distribution as training — it can't tell you how the model performs on real dice.

### 6.2 Per-value confusion matrices

Log confusion matrices for both the type head and each value head. The common failure modes to watch for:
- **d6 vs. d8**: similar shape at some angles
- **d10 vs. d%**: (percentile dice) if ever added
- Value confusions: `6` vs. `9`, `1` vs. `7` (rotation-dependent numerals)

### 6.3 Confidence calibration plot

Plot expected confidence vs. actual accuracy (a reliability diagram). If a model says 90% confidence but is only right 60% of the time, the confidence scores are misleading. Use temperature scaling post-training to calibrate.

---

## Priority Summary

| Priority | Item | Effort | Expected Impact |
|---|---|---|---|
| 🔴 High | Augmentation at train time (blur, noise, perspective) | Low | High — directly addresses webcam blur |
| 🔴 High | Confidence gate for false positive suppression | Very Low | High — immediate UX improvement |
| 🔴 High | Blur detection & skip in inference | Low | High — stops bad predictions from blurry frames |
| 🟡 Medium | Temporal vote ensemble | Low | Medium — smooths flicker |
| 🟡 Medium | "None" class / hard negatives | Medium | Medium — reduces false positives at model level |
| 🟡 Medium | Background compositing on existing renders | Medium | Medium — better background diversity |
| 🟡 Medium | Geometric solidity filter in detector | Low | Medium — cheaper false positive filter |
| 🟢 Low | Local Blender renderer | High | High long-term, but high setup cost |
| 🟢 Low | Multi-crop TTA ensemble | Low | Medium — accuracy boost at inference cost |
| 🟢 Low | Backbone freeze + unfreeze schedule | Low | Medium — better generalization |
| 🟢 Low | Real-photo validation set | Medium | Essential for honest benchmarking |
