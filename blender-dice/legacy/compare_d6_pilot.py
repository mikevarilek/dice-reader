"""Measure the sample renders against the local d6 reference set, without training."""
import argparse
import json
from pathlib import Path
import re
import sys

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parents[2] / "render-review"
sys.path.insert(0, str(HERE.parent / "dice-reader" / "evaluation"))
from probe_d6_centers import SIZE, automatic_centers, load_photos, polar_features, similarities


def measure(folder):
    files = sorted(folder.rglob("*.png"))
    stats = []
    images = []
    values = []
    for path in files:
        with Image.open(path) as im:
            rgb = im.convert("RGB")
            images.append(np.array(rgb.resize((SIZE, SIZE)), dtype=np.float32))
            y = np.asarray(rgb.resize((320, 320))) @ [.299, .587, .114]
        values.append(int(path.stem[-1]) if folder.name == "d6" else
                      int(re.match(r"d6_face(\d)_", path.name)[1]))
        border = np.ones_like(y, dtype=bool)
        border[20:-20, 20:-20] = False
        stats.append([np.median(y), np.median(y[border]), np.mean(y > 245) * 100])
    print(folder.name, len(files), "images")
    print("Median image / border brightness, mean near-white %:",
          *np.round([*np.median(stats, axis=0)[:2], np.mean(stats, axis=0)[2]], 2))
    return np.stack(images), np.array(values)


def check_manifest(folder):
    rows = [json.loads(line) for line in (folder / "regions.jsonl").read_text().splitlines()]
    assert len(rows) == len(set(r["file"] for r in rows)) == 24
    positions = []
    rows.sort(key=lambda row: row["file"])
    for row in rows:
        assert (folder / row["file"]).is_file()
        assert row["file"].startswith(f"d6_face{row['value']}_")
        assert len(row["top_corners"]) == 4
        assert np.all((np.array(row["top_corners"]) >= 0) & (np.array(row["top_corners"]) <= 320))
        x, y, w, h = row["die_xywh"]
        a, b, u, v = row["mark_xywh"]
        assert 0 <= x <= a < a+u <= x+w <= 320
        assert 0 <= y <= b < b+v <= y+h <= 320
        positions.append([(a+u/2)/320, (b+v/2)/320])
    for style in {r["style"] for r in rows}:
        assert sorted(r["value"] for r in rows if r["style"] == style) == list(range(1, 7))
    print("All 24 records passed geometric bounds and filename checks")
    return np.array(positions)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pilot", type=Path, default=HERE / "pilot_01")
    args = parser.parse_args()
    positions = check_manifest(args.pilot)
    real = HERE.parent / "dice-image-set" / "real-images" / "d6"
    _, centers, _, truth = load_photos()
    for name, points in [("Real (manual)", centers), ("Pilot (projected)", positions)]:
        print(name, "median numeral offset %:",
              round(np.median(np.linalg.norm(points - .5, axis=1)) * 100, 1))
    photos, labels = measure(real)
    assert np.array_equal(labels, truth)
    queries = polar_features(photos, automatic_centers(photos), .135)
    for folder in [HERE / "baseline", args.pilot]:
        samples, values = measure(folder)
        assert np.all(np.bincount(values)[1:] == len(samples) // 6)
        refs = polar_features(samples, automatic_centers(samples), .135)
        scores = similarities(np.concatenate([queries, refs]))[:len(queries), len(queries):]
        correct = values[scores.argmax(axis=1)] == truth
        print("Template matches on real crops:", correct.sum(), "/", len(correct))
        print("By value:", np.bincount(truth[correct], minlength=7)[1:])
        if folder == HERE / "baseline":
            rng = np.random.default_rng(413)
            counts = []
            for _ in range(1000):
                ids = np.concatenate([rng.choice(np.flatnonzero(values == n), 4, replace=False)
                                      for n in range(1, 7)])
                guesses = values[ids][scores[:, ids].argmax(axis=1)]
                counts.append((guesses == truth).sum())
            print("24 balanced baseline templates, 1000 draws, mean / min / max:",
                  np.mean(counts), min(counts), max(counts))
        else:
            guided = polar_features(photos, centers, .135)
            projected = polar_features(samples, positions, .135)
            for label, q, r in [("automatic real, projected pilot", queries, projected),
                                ("manual real, projected pilot", guided, projected)]:
                score = similarities(np.concatenate([q, r]))[:len(q), len(q):]
                print(label, (values[score.argmax(axis=1)] == truth).sum(), "/", len(truth))


if __name__ == "__main__":
    main()
