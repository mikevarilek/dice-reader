# Web App Migration Plan (ONNX + Browser)

Zero-install browser app: webcam feed → die detection → ML inference → overlay.
No Python, no server, no install. Works from a static file host (GitHub Pages, etc.).

---

## Architecture

```
Browser
  │
  ├── getUserMedia()          ← webcam capture (built-in browser API)
  ├── <canvas>                ← frame capture + annotated display
  │
  ├── detect.js               ← port of legacy/detect.py  (opencv.js or pure JS)
  │     Canny edges → contours → bounding boxes → NMS
  │
  ├── infer.js                ← port of legacy/infer.py  (onnxruntime-web)
  │     CLAHE → resize 224×224 → normalize → ONNX model → type + value
  │
  └── app.js                  ← port of legacy/webcam.py display loop
        requestAnimationFrame loop, inference at ~4 Hz, overlay drawing
```

The ONNX model (~14 MB) is the only file that replaces all of PyTorch + torchvision.

---

## Step 1 — Export the model to ONNX

Add `export_onnx.py` to this directory:

```python
import torch
from model import DiceNet, DICE_TYPES, DICE_FACES

model = DiceNet(pretrained=False)
model.load_state_dict(torch.load("dice_model.pth", map_location="cpu"))
model.eval()

dummy = torch.zeros(1, 3, 224, 224)

# ONNX doesn't support dict outputs — flatten to a fixed list:
# output[0]        = type_logits  (1, 7)
# output[1..6]     = value_logits for d4, d6, d8, d10, d12, d20  (in DICE_FACES order)
class FlatDiceNet(torch.nn.Module):
    def __init__(self, inner):
        super().__init__()
        self.inner = inner
    def forward(self, x):
        type_logits, value_logits = self.inner(x)
        return (type_logits,) + tuple(value_logits[die] for die in DICE_FACES)

flat_model = FlatDiceNet(model)

torch.onnx.export(
    flat_model, dummy, "dice_model.onnx",
    input_names=["image"],
    output_names=["type_logits"] + [f"value_{die}" for die in DICE_FACES],
    dynamic_axes={"image": {0: "batch"}},
    opset_version=17,
)
print("Exported dice_model.onnx")
```

Run once after training:
```powershell
python export_onnx.py
```

### Why the wrapper class?

PyTorch's `DiceNet.forward()` returns a dict (`value_logits`). ONNX requires a flat
tuple of tensors as output. `FlatDiceNet` converts the dict to a fixed-order tuple with
one tensor per die type in `DICE_FACES` order. The JS side reads them back by index.

---

## Step 2 — Port die detection (`legacy/detect.py` → JS)

This is the largest single piece of work. Two options:

### Option A: opencv.js (recommended, ~8 MB WASM)

Loads a WebAssembly build of OpenCV into the browser. The port is nearly line-for-line
identical to `legacy/detect.py`:

```js
// detect.js (opencv.js version)
function detectDice(src, minArea = 1500) {
  const gray    = new cv.Mat();
  const blurred = new cv.Mat();
  const edges   = new cv.Mat();
  const kernel  = cv.Mat.ones(3, 3, cv.CV_8U);

  cv.cvtColor(src, gray, cv.COLOR_RGBA2GRAY);
  cv.GaussianBlur(gray, blurred, new cv.Size(5, 5), 0);
  cv.Canny(blurred, edges, 30, 100);
  cv.dilate(edges, edges, kernel);

  const contours  = new cv.MatVector();
  const hierarchy = new cv.Mat();
  cv.findContours(edges, contours, hierarchy, cv.RETR_EXTERNAL, cv.CHAIN_APPROX_SIMPLE);

  const maxArea = src.rows * src.cols * 0.25;
  const boxes = [];

  for (let i = 0; i < contours.size(); i++) {
    const c    = contours.get(i);
    const area = cv.contourArea(c);
    if (area < minArea || area > maxArea) continue;

    const hull     = new cv.Mat();
    cv.convexHull(c, hull);
    const hullArea = cv.contourArea(hull);
    hull.delete();
    if (hullArea < minArea) continue;

    const rect   = cv.boundingRect(c);
    const aspect = Math.max(rect.width, rect.height) / Math.max(Math.min(rect.width, rect.height), 1);
    if (aspect > 3.0) continue;

    boxes.push(rect);  // { x, y, width, height }
  }

  // cleanup
  [gray, blurred, edges, kernel, contours, hierarchy].forEach(m => m.delete());

  return nms(boxes);
}
```

**opencv.js gotcha:** All `cv.Mat` objects are heap-allocated in WASM memory. Call
`.delete()` on every `Mat` you create or you'll leak memory every frame.

### Option B: Pure JS Canny (no extra dependency)

Implement a minimal Canny + connected-components pass in ~150 lines of vanilla JS
operating on `ImageData` pixel arrays. Slower to write, but no 8 MB WASM load.
Only worth doing if opencv.js load time is a problem.

---

## Step 3 — Port preprocessing + inference (`legacy/infer.py` → JS)

```js
// infer.js
// Requires: onnxruntime-web  (npm or CDN)
// <script src="https://cdn.jsdelivr.net/npm/onnxruntime-web/dist/ort.min.js"></script>

const DICE_TYPES = ["d4", "d6", "d8", "d10", "d12", "d20", "none"];
const DICE_FACES = { d4: 4, d6: 6, d8: 8, d10: 10, d12: 12, d20: 20 };
const MEAN = [0.485, 0.456, 0.406];
const STD  = [0.229, 0.224, 0.225];

let session = null;

async function loadModel(modelUrl) {
  session = await ort.InferenceSession.create(modelUrl);
}

async function predict(cropCanvas) {
  // 1. Resize crop to 224×224
  const resized = resizeTo224(cropCanvas);           // returns ImageData

  // 2. CLAHE on L channel
  const clahd = applyCLAHE(resized);                // see note below

  // 3. ImageData → Float32Array normalized tensor  [1, 3, 224, 224]
  const tensor = imageDataToTensor(clahd);

  // 4. Run ONNX model
  const feeds  = { image: tensor };
  const output = await session.run(feeds);

  // 5. Read type logits
  const typeLogits = output["type_logits"].data;    // Float32Array, length 7
  const typeIdx    = argmax(softmax(typeLogits));
  const dieType    = DICE_TYPES[typeIdx];

  if (dieType === "none") return { type: "none", value: null, typeConf: 0, valueConf: 0 };

  // 6. Read value logits for the predicted die type
  const valueLogits = output[`value_${dieType}`].data;
  const valueProbs  = softmax(valueLogits);
  const valueIdx    = argmax(valueProbs);

  return {
    type:      dieType,
    value:     valueIdx + 1,       // 1-indexed face value
    typeConf:  softmax(typeLogits)[typeIdx],
    valueConf: valueProbs[valueIdx],
  };
}
```

### CLAHE in JS

`legacy/infer.py` applies CLAHE (contrast-limited adaptive histogram equalization) to the L
channel before inference. This must be replicated or the model will see different input
statistics than it was trained on.

Options:
- **opencv.js**: `cv.createCLAHE(2.0, new cv.Size(8, 8))` — exact match to Python
- **Pure JS**: ~80-line histogram equalization on the luminance channel. Not identical
  to CLAHE but close enough for most lighting conditions

If you skip CLAHE entirely, accuracy will drop noticeably on high-contrast or
low-light dice. Don't skip it.

---

## Step 4 — Main loop (`legacy/webcam.py` → JS)

```js
// app.js
const video  = document.getElementById("webcam");
const canvas = document.getElementById("overlay");
const ctx    = canvas.getContext("2d");

let lastResults = [];
let inferring   = false;

async function inferenceLoop() {
  if (inferring) return;
  inferring = true;

  // Capture current frame to an offscreen canvas
  const frame = captureFrame(video);
  const boxes = detectDice(frame);       // Step 2

  const results = [];
  for (const box of boxes) {
    const crop = cropFrame(frame, box);
    const pred = await predict(crop);    // Step 3
    results.push({ box, pred });
  }

  lastResults = results;
  inferring = false;
}

function drawLoop() {
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(video, 0, 0);

  for (const { box, pred } of lastResults) {
    if (pred.type === "none") continue;
    const label = `${pred.type}=${pred.value}  ${(pred.typeConf * 100).toFixed(0)}%`;
    ctx.strokeStyle = "#00dc00";
    ctx.lineWidth   = 2;
    ctx.strokeRect(box.x, box.y, box.width, box.height);
    ctx.fillStyle = "#00dc00";
    ctx.font      = "16px monospace";
    ctx.fillText(label, box.x, Math.max(box.y - 6, 16));
  }

  requestAnimationFrame(drawLoop);
}

// Start webcam
navigator.mediaDevices.getUserMedia({ video: true }).then(stream => {
  video.srcObject = stream;
  video.play();
  setInterval(inferenceLoop, 250);  // ~4 Hz inference
  requestAnimationFrame(drawLoop);  // full FPS display
});
```

The display loop runs at full FPS via `requestAnimationFrame`. Inference runs on a
250ms timer in parallel — same pattern as the Python threading approach.

---

## File layout for the web app

```
dice-web/
  index.html          ← single entry point, loads everything
  app.js              ← main loop (Step 4)
  detect.js           ← die region detection (Step 2)
  infer.js            ← ONNX inference + preprocessing (Step 3)
  dice_model.onnx     ← exported model (Step 1), ~14 MB
```

External CDN deps (no npm required for a minimal build):
```html
<script src="https://cdn.jsdelivr.net/npm/onnxruntime-web/dist/ort.min.js"></script>
<script src="https://docs.opencv.org/4.8.0/opencv.js" async></script>
```

To serve locally during development:
```powershell
python -m http.server 8080
# then open http://localhost:8080
```

Browsers block `getUserMedia` on `file://` URLs — you must use a local server.

---

## Effort estimate

| Task | Effort |
|------|--------|
| `export_onnx.py` | ~30 min |
| `infer.js` (tensor prep, softmax, model output parsing) | ~2 hours |
| `detect.js` with opencv.js | ~2 hours |
| CLAHE in JS (opencv.js version) | ~1 hour |
| `app.js` webcam loop + canvas overlay | ~2 hours |
| HTML shell + wiring everything together | ~1 hour |
| **Total** | **~8 hours** |

The ONNX export and JS inference wiring are straightforward. The opencv.js Mat memory
management is the most error-prone part — leak one Mat per frame and the tab crashes
within minutes.

---

## What you don't get (vs. the Python version)

- **No CUDA acceleration** — ONNX Runtime Web uses WebAssembly (CPU) or WebGPU (where
  supported). For ~4 Hz inference on MobileNetV2 crops this is fine; WebAssembly is
  fast enough.
- **No CLI flags** — `--conf-gate`, `--temporal-window` etc. become UI controls instead
- **No `--camera N`** — browser camera selection is handled by the browser's own device
  picker

The temporal filter (`TemporalFilter` / `_vote`) is pure logic with no OpenCV
dependency and ports directly to JS with no changes to the algorithm.
