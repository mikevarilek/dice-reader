# dice-image-set

A labeled image dataset generator for training ML models to identify physical-style
dice — dice type (d4/d6/d8/d10/d12/d20), rolled value, and dice color.

Images are captured from a web-based 3D dice simulator with randomized colors on
each roll to create visual diversity.

## Setup

```bash
pip install -r requirements.txt
python -m playwright install chromium
```

## Usage

The URL defaults to `https://dice-simulator.com/app/`, so you can run without specifying it:

```bash
python generate_dataset.py --count 500
```

### Options

| Flag | Default | Description |
|------|---------|-------------|
| `--url` | `https://dice-simulator.com/app/` | Dice simulator URL |
| `--count` | 200 | Total number of images to generate |
| `--output-dir` | `.` | Root directory to write dataset into |
| `--train-ratio` | 0.8 | Fraction of images for training split |
| `--balanced` | false | Equal die-type counts (see below) |
| `--headless` | false | Run browser invisibly (faster for large runs) |
| `--seed` | none | Random seed for reproducible sessions |

### Examples

```bash
# Quick visible test — watch it run
python generate_dataset.py --count 20

# Balanced dataset, headless
python generate_dataset.py --count 6000 --balanced --headless --output-dir ./dataset

# Reproducible run with custom split
python generate_dataset.py --count 500 --balanced --seed 42 --train-ratio 0.85
```

### `--balanced` explained

Without `--balanced`, each roll picks a die type uniformly at random. Over 6000 rolls
you'll get roughly equal counts, but with natural variance.

With `--balanced`, the script always rolls whichever die type(s) have the fewest
samples so far. This guarantees perfectly even die-type distribution — useful when you
want exactly N images per die type. Values within each die type are still random
(determined by the physics simulation).

## Output Structure

```
<output-dir>/
  images/
    train/
      d4/   <id>_d4_<value>.png   (e.g. abc123_d4_3.png)
      d6/
      d8/
      d10/
      d12/
      d20/
    test/
      d4/ d6/ d8/ d10/ d12/ d20/
  labels.jsonl        ← one JSON record per image
  dataset_stats.json  ← distribution summary
```

### labels.jsonl record format

Each line is a self-contained JSON object:

```json
{
  "id": "3f1a9b42c7d0e8",
  "file": "images/train/d6/3f1a9b42c7d0e8_d6_4.png",
  "split": "train",
  "dice_type": "d6",
  "value": 4,
  "colors": {
    "dice": "#e74c3c",
    "text": "#ffffff",
    "background": "#1a2a3a",
    "box": "#2c3e50"
  },
  "timestamp": "2026-02-23T10:00:00.000000+00:00"
}
```

The file is append-safe: if you run the script multiple times (e.g. a crash mid-run),
each run adds to the existing file without losing previous records. You can resume
by simply running the script again — the image count picks up where you left off.

### dataset_stats.json

Generated at the end of each run:

```json
{
  "total_samples": 500,
  "train_count": 400,
  "test_count": 100,
  "train_ratio_target": 0.8,
  "train_ratio_actual": 0.8,
  "dice_type_distribution": { "d6": 91, "d20": 85, ... },
  "value_distribution_per_type": {
    "d6": { "1": 15, "2": 14, "3": 16, ... }
  },
  "generated_at": "2026-02-23T10:30:00Z"
}
```

## How It Works

1. Opens the dice simulator in a Playwright-controlled Chromium browser
2. Initializes the camera to a straight-down (top-down) position
3. For each sample:
   - Picks a die type (random or balanced)
   - Opens the **Settings panel** and randomizes all color inputs (dice body, text, background, box)
   - Sets that die type to count=1, all others to 0
   - Clicks **Roll**
   - Waits for the Three.js animation to settle (polls result text until stable)
   - Applies a **random camera tilt** (0–30° from straight-down, any azimuth)
   - Screenshots the canvas element (the 3D die render area)
   - Resets the camera back to top-down for the next roll
   - Saves with a structured filename and appends a record to `labels.jsonl`
4. Assigns train/test split using a running ratio to maintain the target split evenly

### Camera Tilt Logic

After each roll settles, the camera is tilted to a random angle before screenshotting:

- **Elevation**: 0–30° from straight-down (uniform random) — guarantees the top face is always visible
- **Azimuth**: 0–360° (any direction around the die)
- **Method**: simulates a mouse drag on the Three.js canvas using OrbitControls geometry
- After screenshotting, the camera is reset to top-down for the next roll

The `camera` field in each label record contains `tilt_deg`, `azimuth_deg`, and the raw drag deltas for reference.

## Color Randomization

Colors are set by finding `<input type="color">` elements in the Settings panel and
firing synthetic `input`/`change` events. The slot order assumed is:
`dice body → text → background → box`

If the site's Settings panel uses a different structure (sliders, presets, etc.),
adjust `try_randomize_colors()` in `generate_dataset.py`. Look for `COLOR_SLOT_NAMES`
at the top of the file.

## Tips for Large Runs

- Use `--headless` — visible mode is slower due to rendering overhead
- Use `--seed` for reproducibility and debugging
- The script is crash-safe: `labels.jsonl` is flushed after every image
- Run multiple parallel instances pointing to different `--output-dir` folders,
  then merge the `labels.jsonl` files and re-split if needed
- Aim for at least **~100 samples per die value** for reasonable ML training coverage:
  - d4: 4 values × 100 = 400 samples
  - d6: 6 × 100 = 600 samples
  - d8: 8 × 100 = 800 samples
  - d10: 10 × 100 = 1000 samples
  - d12: 12 × 100 = 1200 samples
  - d20: 20 × 100 = 2000 samples
  - **Total: ~6000 samples** for balanced coverage
