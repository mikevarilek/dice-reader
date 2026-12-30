"""Train a small CPU diagnostic on generated images and check against real numbered d6s."""
from pathlib import Path
import argparse
import csv
import json
import sys

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parents[2] / "render-review"
sys.path.insert(0, str(HERE.parent / "dice-reader" / "evaluation"))
from probe_d6_centers import load_photos, automatic_centers, polar_features, SIZE


def read(path):
    return [json.loads(row) for row in path.read_text().splitlines()]


def features(images, points):
    return polar_features(images, points, .135)


def compare(a, b):
    # Sum even powers of correlation over rotations. This is a kernel for
    # ridge regression. Also return the nearest-template score used previously.
    high = np.zeros((len(a), len(b)), np.float32)
    kernel = np.zeros_like(high)
    x = a.reshape(len(a), -1)
    for step in range(a.shape[1]):
        y = np.roll(b, step, axis=1).reshape(len(b), -1)
        score = np.abs(x @ y.T)
        np.maximum(high, score, out=high)
        kernel += score ** 6
    return high, kernel / 4


def main(folder, predictions=None):
    photos, manual, groups, truth = load_photos()
    auto = features(photos, automatic_centers(photos))
    guided = features(photos, manual)
    rows = read(folder / "labels.jsonl")
    refs = []
    for r in rows:
        with Image.open(folder / r["file"]) as im:
            refs.append(np.array(im.convert("RGB").resize((SIZE, SIZE)), dtype=np.float32))
    refs = np.stack(refs)
    labels = np.array([r["value"] for r in rows])
    boxes = np.array([r["mark_xywh"] for r in rows])
    centers = (boxes[:, :2] + boxes[:, 2:] / 2) / 320
    proj = features(refs, centers)
    print("Crops", len(refs), "median mark offset %", round(100*np.median(np.linalg.norm(centers-.5, axis=1)), 2))
    def report(name, guess):
        ok = guess == truth
        print(name, int(ok.sum()), "/", len(truth), np.bincount(truth[ok], minlength=7)[1:])
    found = features(refs, automatic_centers(refs))
    scores, k_found = compare(auto, found)
    report("automatic on both", labels[scores.argmax(axis=1)])
    for n in [24,48]:
        if len(labels) < n:
            continue
        rng = np.random.default_rng(413)
        counts = []
        for _ in range(1000):
            idx = np.concatenate([rng.choice(np.flatnonzero(labels == f), n//6, replace=False)
                                  for f in range(1,7)])
            counts.append((labels[idx][scores[:,idx].argmax(axis=1)] == truth).sum())
        print(n,"balanced references (mean of 1000 draws)", np.mean(counts))
    automatic, k_auto = compare(auto, proj)
    hand, k_hand = compare(guided, proj)
    report("automatic real / projected synthetic", labels[automatic.argmax(axis=1)])
    report("manual real / projected synthetic", labels[hand.argmax(axis=1)])

    synthetic_kernel = compare(proj, proj)[1]
    def classify(train, test, y):
        weights = np.linalg.solve(train + .1*np.eye(len(y)), np.eye(6)[y-1])
        return (test @ weights).argmax(axis=1)+1
    report("trained synthetic only / automatic real", classify(synthetic_kernel, k_auto, labels))
    report("trained synthetic only / manual real", classify(synthetic_kernel, k_hand, labels))
    # Every real image is tested once with its entire appearance group excluded.
    results = {}
    for mode, real_features, cross, synth in [
        ("manual real + projected synth", guided, k_hand, synthetic_kernel),
        ("automatic real + automatic synth", auto, k_found, compare(found, found)[1]),
    ]:
        print(mode)
        real_kernel = compare(real_features, real_features)[1]
        base, mixed = np.zeros_like(truth), np.zeros_like(truth)
        for group in np.unique(groups):
            test = groups == group
            train = ~test
            rr = real_kernel[train][:, train]
            eval_real = real_kernel[test][:, train]
            base[test] = classify(rr, eval_real, truth[train])
            merged = np.block([[rr, cross[train]], [cross[train].T, synth]])
            mixed[test] = classify(merged, np.hstack([eval_real, cross[test]]),
                                   np.concatenate([truth[train],labels]))
            print(group, int((base[test]==truth[test]).sum()), int((mixed[test]==truth[test]).sum()), "/", test.sum())
        report("trained real only", base)
        report("trained mixed", mixed)
        print("gained", ((base!=truth)&(mixed==truth)).sum(), "lost", ((base==truth)&(mixed!=truth)).sum())
        results[mode.split()[0]] = (base, mixed)
    if predictions:
        with (HERE.parent / "dice-reader" / "d6_centers.csv").open(newline="") as f:
            names = [row["filename"] for row in csv.DictReader(f)]
        with predictions.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["filename", "appearance", "value", "real_only", "mixed",
                             "guided_real_only", "guided_mixed"])
            writer.writerows(zip(names, groups, truth, *results["automatic"], *results["manual"], strict=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--predictions", type=Path, help="Save paired predictions on the real photos to CSV")
    args = parser.parse_args()
    main(args.folder, args.predictions)
