#!/usr/bin/env python3
"""
Synthetic "none" / background patch generator for DiceNet training.

Generates patches that look like non-dice objects (table surfaces, coins,
tokens, textures) so the model learns to explicitly reject false positives
rather than forcing every contour into one of the 6 die classes.

Patch types
-----------
  noise          Pure Gaussian noise
  gradient       Smooth colour gradient (simulates flat surfaces / mats)
  solid          Solid colour with subtle random blemishes
  circle_token   Coin/counter-like circular object (hard negative)
  square_token   Rounded-rect token that isn't a die (hard negative)
  checkerboard   Regular grid pattern
  wood_grain     Horizontal line texture (wood / mat grain)
  blob           Random overlapping colour blobs

Usage
-----
  python generate_backgrounds.py                    # 1 000 patches (default)
  python generate_backgrounds.py --count 2000
  python generate_backgrounds.py --count 500 --seed 7
"""

import argparse
import json
import random
import uuid
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

EXPERIMENT_DIR = Path(__file__).parent
LABELS_FILE    = EXPERIMENT_DIR / "labels.jsonl"
PATCH_SIZE     = 128   # generated size; model resizes to 224 anyway


# -- generators ----------------------------------------------------------------

def _rnd_color(rng: random.Random) -> tuple:
    return (rng.randint(0, 255), rng.randint(0, 255), rng.randint(0, 255))


def _add_noise(arr: np.ndarray, rng: random.Random, sigma: float = None) -> np.ndarray:
    if sigma is None:
        sigma = rng.uniform(3, 25)
    noise = np.random.normal(0, sigma, arr.shape)
    return np.clip(arr.astype(float) + noise, 0, 255).astype(np.uint8)


def gen_noise(rng, size):
    arr = np.random.randint(0, 256, (size, size, 3), dtype=np.uint8)
    return Image.fromarray(arr)


def gen_gradient(rng, size):
    import math
    c1 = np.array(_rnd_color(rng), dtype=float)
    c2 = np.array(_rnd_color(rng), dtype=float)
    angle = rng.uniform(0, math.tau)
    xs = np.linspace(0, 1, size)
    ys = np.linspace(0, 1, size)
    xg, yg = np.meshgrid(xs, ys)
    t = np.clip(xg * math.cos(angle) + yg * math.sin(angle), 0, 1)
    arr = (c1 * (1 - t[:, :, None]) + c2 * t[:, :, None]).astype(np.uint8)
    return Image.fromarray(_add_noise(arr, rng, sigma=rng.uniform(2, 10)))


def gen_solid(rng, size):
    c = _rnd_color(rng)
    img = Image.new("RGB", (size, size), c)
    draw = ImageDraw.Draw(img)
    for _ in range(rng.randint(0, 15)):
        x, y = rng.randint(0, size), rng.randint(0, size)
        r = rng.randint(1, 12)
        shade = tuple(min(255, max(0, c[i] + rng.randint(-50, 50))) for i in range(3))
        draw.ellipse([x - r, y - r, x + r, y + r], fill=shade)
    return img


def gen_circle_token(rng, size):
    """Coin / counter shape -- looks round like some die views but isn't a die."""
    bg = _rnd_color(rng)
    fg = _rnd_color(rng)
    img = Image.new("RGB", (size, size), bg)
    draw = ImageDraw.Draw(img)
    margin = rng.randint(4, size // 5)
    draw.ellipse([margin, margin, size - margin, size - margin], fill=fg)
    # inner ring
    inner = margin + rng.randint(4, 12)
    if inner < size - inner:
        shade = tuple(min(255, max(0, fg[i] + rng.randint(-70, 70))) for i in range(3))
        draw.ellipse([inner, inner, size - inner, size - inner], fill=shade)
    blur_r = rng.uniform(0, 1.5)
    return img.filter(ImageFilter.GaussianBlur(blur_r))


def gen_square_token(rng, size):
    """Rounded square token -- hard negative for d6."""
    bg = _rnd_color(rng)
    fg = _rnd_color(rng)
    img = Image.new("RGB", (size, size), bg)
    draw = ImageDraw.Draw(img)
    margin = rng.randint(4, size // 4)
    radius = rng.randint(0, margin)
    draw.rounded_rectangle([margin, margin, size - margin, size - margin],
                            radius=radius, fill=fg)
    # optional inner mark
    if rng.random() < 0.5:
        inner = margin + rng.randint(6, 18)
        if inner < size - inner:
            shade = tuple(min(255, max(0, fg[i] + rng.randint(-70, 70))) for i in range(3))
            r2 = rng.randint(2, (size - 2 * inner) // 2)
            cx = size // 2
            draw.ellipse([cx - r2, cx - r2, cx + r2, cx + r2], fill=shade)
    return img


def gen_checkerboard(rng, size):
    cols = rng.randint(2, 9)
    c1 = np.array(_rnd_color(rng), dtype=np.uint8)
    c2 = np.array(_rnd_color(rng), dtype=np.uint8)
    cell = max(1, size // cols)
    arr = np.zeros((size, size, 3), dtype=np.uint8)
    for y in range(size):
        for x in range(size):
            arr[y, x] = c1 if ((x // cell) + (y // cell)) % 2 == 0 else c2
    return Image.fromarray(_add_noise(arr, rng, sigma=rng.uniform(2, 8)))


def gen_wood_grain(rng, size):
    """Horizontal line texture resembling wood or neoprene mat."""
    bg = np.array(_rnd_color(rng), dtype=float)
    arr = np.zeros((size, size, 3), dtype=float)
    for y in range(size):
        freq = rng.uniform(0.3, 2.5)
        import math
        wave = math.sin(y * freq * 0.3) * rng.uniform(10, 40)
        for c in range(3):
            arr[y, :, c] = np.clip(bg[c] + wave + np.random.normal(0, 4, size), 0, 255)
    return Image.fromarray(arr.astype(np.uint8))


def gen_blob(rng, size):
    bg = _rnd_color(rng)
    fg = _rnd_color(rng)
    img = Image.new("RGB", (size, size), bg)
    draw = ImageDraw.Draw(img)
    for _ in range(rng.randint(2, 7)):
        cx = rng.randint(size // 4, 3 * size // 4)
        cy = rng.randint(size // 4, 3 * size // 4)
        rx = rng.randint(size // 8, size // 3)
        ry = rng.randint(size // 8, size // 3)
        shade = tuple(min(255, max(0, fg[i] + rng.randint(-40, 40))) for i in range(3))
        draw.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=shade)
    return img


GENERATORS = {
    "noise":        gen_noise,
    "gradient":     gen_gradient,
    "solid":        gen_solid,
    "circle_token": gen_circle_token,
    "square_token": gen_square_token,
    "checkerboard": gen_checkerboard,
    "wood_grain":   gen_wood_grain,
    "blob":         gen_blob,
}

GEN_NAMES = list(GENERATORS.keys())


# -- label I/O -----------------------------------------------------------------

def _read_jsonl(path: Path) -> list:
    with open(path, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def _write_jsonl(path: Path, records: list) -> None:
    with open(path, "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r) + "\n")


# -- main ----------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--count", type=int, default=1000,
                        help="Total none patches to generate (default 1000)")
    parser.add_argument("--test-ratio", type=float, default=0.20,
                        help="Fraction reserved for test split (default 0.20)")
    parser.add_argument("--seed", type=int, default=0,
                        help="Random seed (default 0)")
    parser.add_argument("--output-dir", default=str(EXPERIMENT_DIR),
                        help="Experiment dir containing labels.jsonl (default: this dir)")
    args = parser.parse_args()

    rng = random.Random(args.seed)
    np.random.seed(args.seed)

    root        = Path(args.output_dir)
    labels_file = root / "labels.jsonl"

    # strip existing synthetic none entries (keep real-source ones)
    if labels_file.exists():
        all_records = _read_jsonl(labels_file)
        kept = [
            r for r in all_records
            if not (r.get("dice_type") == "none" and r.get("source") != "real")
        ]
        removed = len(all_records) - len(kept)
    else:
        kept    = []
        removed = 0

    print(f"Stripped {removed} existing synthetic none entries from labels.jsonl")

    # generate patches
    n_test  = max(1, round(args.count * args.test_ratio))
    n_train = args.count - n_test
    new_records = []

    for split, n in [("train", n_train), ("test", n_test)]:
        out_dir = root / "images" / split / "none"
        out_dir.mkdir(parents=True, exist_ok=True)

        for _ in range(n):
            gen_name = rng.choice(GEN_NAMES)
            img      = GENERATORS[gen_name](rng, PATCH_SIZE)

            uid      = uuid.uuid4().hex[:14]
            filename = f"{uid}_none.png"
            img.save(out_dir / filename)

            new_records.append({
                "id":        uid,
                "file":      f"images/{split}/none/{filename}",
                "split":     split,
                "dice_type": "none",
                "value":     None,
                "generator": gen_name,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            })

    # tally by generator
    from collections import Counter
    counts = Counter(r["generator"] for r in new_records)

    _write_jsonl(labels_file, kept + new_records)

    print(f"Generated {len(new_records)} none patches  ({n_train} train / {n_test} test)")
    print("  by generator:")
    for name, cnt in sorted(counts.items()):
        print(f"    {name:<16} {cnt}")
    print(f"Total labels.jsonl: {len(kept) + len(new_records)} records")


if __name__ == "__main__":
    main()
