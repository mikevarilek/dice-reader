"""Offline diagnostic on the fixed numbered d6 photo collection. Requires NumPy and Pillow."""
import csv
import random
import time
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parents[1]
PHOTOS = HERE.parent / "dice-image-set" / "real-images" / "d6"
SIZE = 160


def load_photos():
    with (HERE / "d6_centers.csv").open(newline="") as f:
        rows = list(csv.DictReader(f))
    names = [r["filename"] for r in rows]
    if names != sorted(set(names)) or len(names) != 240:
        raise ValueError("Expected the 240 unique annotations in filename order")
    photos = []
    for name in names:
        with Image.open(PHOTOS / name) as im:
            photos.append(np.array(im.convert("RGB").resize((SIZE, SIZE)), dtype=np.float32))
    centers = np.array([[float(r["x_fraction"]), float(r["y_fraction"])] for r in rows])
    styles = np.array([r["appearance"] for r in rows])
    values = np.array([int(Path(name).stem.split("_")[-1]) for name in names])
    return np.stack(photos), centers, styles, values


def polar_features(images, centers, radius):
    # Rotation becomes a circular shift along the angle axis. Local color
    # differences keep cyan ink visible even on bright yellow plastic.
    angle = np.arange(48) * (2 * np.pi / 48)
    rays = np.stack((np.cos(angle), np.sin(angle)), axis=-1)
    radii = np.linspace(0.03, 1, 16)
    xy = centers[:, None, None, :] + radius * rays[:, None, :] * radii[:, None]
    x, y = np.rint(xy * SIZE - 0.5).astype(int).clip(0, SIZE - 1).transpose(3, 0, 1, 2)
    pixels = images[np.arange(len(images))[:, None, None], y, x]
    pixels -= pixels.mean(axis=(1, 2), keepdims=True)
    # Select the principal color axis of each patch, ignoring sign at match time.
    flat = pixels.reshape(len(images), -1, 3)
    axis = np.linalg.eigh(flat.transpose(0, 2, 1) @ flat)[1][:, :, -1]
    signal = np.einsum("narc,nc->nar", pixels, axis)
    return signal / np.maximum(np.linalg.norm(signal, axis=(1, 2), keepdims=True), 1e-6)


def similarities(features):
    flat = features.reshape(len(features), -1)
    scores = np.zeros((len(flat), len(flat)), dtype=np.float32)
    for shift in range(features.shape[1]):
        rotated = np.roll(features, shift, axis=1).reshape(flat.shape)
        np.maximum(scores, np.abs(flat @ rotated.T), out=scores)
    return scores


def legacy_test(values):
    # Reproduce build_labels.py on the current real-only d6 collection.
    rng = random.Random(42)
    test = np.zeros(len(values), dtype=bool)
    for value in np.unique(values):
        indices = list(np.flatnonzero(values == value))
        rng.shuffle(indices)
        test[indices[:round(len(indices) * 0.2)]] = True
    return test


def automatic_centers(images):
    # At this capture scale a numeral often has strong edges inside a quiet ring.
    y, x = np.mgrid[-25:26, -25:26]
    distance = np.hypot(x, y)
    regions = [distance < 14, (distance > 17) & (distance < 23)]
    masks = np.stack([k / k.sum() for k in regions]).reshape(2, -1).astype(np.float32)
    centers, times = [], []
    for image in images:
        start = time.perf_counter()
        p = np.pad(image, ((2, 2), (2, 2), (0, 0)), mode="edge")
        dy = p[4:, 2:-2] - p[:-4, 2:-2]
        dx = p[2:-2, 4:] - p[2:-2, :-4]
        gradient = np.sqrt(np.sum(dx**2 + dy**2, axis=2))
        windows = np.lib.stride_tricks.sliding_window_view(
            np.pad(gradient, 25, "reflect"), (51, 51)
        )[::2, ::2]
        inner, outer = (windows.reshape(-1, 51 * 51) @ masks.T).T
        # The denominator floor suppresses nearly uniform areas.
        y, x = np.unravel_index((inner / (10 + outer)).argmax(), windows.shape[:2])
        centers.append([x, y])
        times.append(time.perf_counter() - start)
    print("Automatic center only, ms per crop (p50, p95):",
          np.round(1000 * np.percentile(times, [50, 95]), 1))
    return np.array(centers) * 2 / SIZE


def compare_equal_banks(scores, different, values):
    # Hold the query and template count fixed. Both pools exclude the query.
    rng = np.random.default_rng(42)
    size = different.sum(axis=1).min()
    correct = np.zeros((2, 100), dtype=int)
    for i, row in enumerate(scores):
        for j, eligible in enumerate((np.isfinite(row), different[i])):
            pool = np.flatnonzero(eligible)
            order = rng.random((100, len(pool))).argsort(axis=1)
            banks = pool[order[:, :size]]
            nearest = banks[np.arange(100), row[banks].argmax(axis=1)]
            correct[j] += values[nearest] == values[i]
    print("Automatic, equal banks of", size, "templates, 100 draws")
    print("Mean correct out of", len(values), "(mixed, unseen appearance):",
          correct.mean(axis=1))


def main():
    images, centers, styles, values = load_photos()
    automatic = automatic_centers(images)
    print("Median automatic error (% of crop):",
          round(100 * np.median(np.linalg.norm(centers - automatic, axis=1)), 1))
    test = legacy_test(values)
    different = styles[:, None] != styles[None, :]
    print("Photos by appearance and value (1-6)")
    for style in np.unique(styles):
        print(style, np.bincount(values[styles == style], minlength=7)[1:])
    print("Test photos with same appearance and value in train:",
          sum(any((values[~test] == v) & (styles[~test] == s)) for v, s in zip(values[test], styles[test])))
    print("Median center offset (% of crop):", round(100 * np.median(np.linalg.norm(centers - .5, axis=1)), 1))
    print("Input | legacy 48 | leave one photo out | leave one appearance out")
    for label, points, radius in [
        ("wide", np.full_like(centers, .5), .48),
        ("center", np.full_like(centers, .5), .135),
        ("automatic", automatic, .135),
        ("guided", centers, .135),
    ]:
        scores = similarities(polar_features(images, points, radius))
        np.fill_diagonal(scores, -np.inf)
        predictions = values[np.where(different, scores, -np.inf).argmax(axis=1)]
        legacy = values[~test][scores[test][:, ~test].argmax(axis=1)]
        single = values[scores.argmax(axis=1)]
        print(label, (legacy == values[test]).sum(), (single == values).sum(),
              (predictions == values).sum())
        if label == "automatic":
            automatic_scores = scores
            confusion = np.zeros((6, 6), dtype=int)
            np.add.at(confusion, (values - 1, predictions - 1), 1)
    print("Automatic appearance holdout (true rows, predicted columns)")
    print(confusion)
    compare_equal_banks(automatic_scores, different, values)


if __name__ == "__main__":
    main()
