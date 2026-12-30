#!/usr/bin/env python3
"""
Parallel dice dataset generator.

Launches N instances of render_web_simulator.py simultaneously, each writing to
its own temp worker directory, then merges all results into the output directory.

Usage:
    python run_simulator_workers.py --count 6000 --workers 4
    python run_simulator_workers.py --count 6000 --workers 3 --balanced --fast
    python run_simulator_workers.py --count 6000 --workers 4 --clear

All flags except --workers are forwarded to render_web_simulator.py.
"""

import argparse
import json
import shutil
import subprocess
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path


GENERATOR = Path(__file__).parent / "render_web_simulator.py"


def divide_count(total: int, workers: int) -> list[int]:
    """Distribute total images as evenly as possible across workers."""
    base, remainder = divmod(total, workers)
    return [base + (1 if i < remainder else 0) for i in range(workers)]


def merge_workers(worker_dirs: list[Path], output_dir: Path) -> int:
    """
    Merge all worker output directories into output_dir.
    Returns total number of records merged.
    """
    labels_path = output_dir / "labels.jsonl"
    total_records = 0
    images_moved = 0

    for split in ["train", "test"]:
        for die in ["d4", "d6", "d8", "d10", "d12", "d20"]:
            (output_dir / "images" / split / die).mkdir(parents=True, exist_ok=True)

    with open(labels_path, "a", encoding="utf-8") as labels_out:
        for wdir in worker_dirs:
            # Move images
            for img in wdir.glob("images/**/*.png"):
                rel = img.relative_to(wdir)
                dest = output_dir / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(img), dest)
                images_moved += 1

            # Append labels
            worker_labels = wdir / "labels.jsonl"
            if worker_labels.exists():
                with open(worker_labels, encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if line:
                            labels_out.write(line + "\n")
                            total_records += 1

    print(f"Merged {images_moved} images and {total_records} label records.")
    return total_records


def write_merged_stats(output_dir: Path, worker_dirs: list[Path], elapsed: float) -> None:
    """Read all worker stats and write a combined dataset_stats.json."""
    all_records = []
    labels_path = output_dir / "labels.jsonl"
    if labels_path.exists():
        with open(labels_path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        all_records.append(json.loads(line))
                    except json.JSONDecodeError:
                        pass

    total = len(all_records)
    train_count = sum(1 for r in all_records if r.get("split") == "train")
    test_count  = sum(1 for r in all_records if r.get("split") == "test")
    die_dist    = dict(Counter(r["dice_type"] for r in all_records))

    val_dist: dict = {}
    for r in all_records:
        val_dist.setdefault(r["dice_type"], {})
        key = str(r["value"])
        val_dist[r["dice_type"]][key] = val_dist[r["dice_type"]].get(key, 0) + 1

    tilt_values = [r["camera"]["tilt_px"] for r in all_records
                   if "camera" in r and "tilt_px" in r["camera"]]

    stats = {
        "total_samples": total,
        "train_count": train_count,
        "test_count": test_count,
        "train_ratio_actual": round(train_count / total, 4) if total else 0,
        "dice_type_distribution": die_dist,
        "value_distribution_per_type": val_dist,
        "camera_tilt_stats": {
            "tilt_px_min":  round(min(tilt_values), 1) if tilt_values else 0,
            "tilt_px_max":  round(max(tilt_values), 1) if tilt_values else 0,
            "tilt_px_mean": round(sum(tilt_values) / len(tilt_values), 1) if tilt_values else 0,
        },
        "generation": {
            "workers": len(worker_dirs),
            "total_elapsed_s": round(elapsed, 1),
            "avg_s_per_sample": round(elapsed / total, 2) if total else 0,
            "samples_per_hour": int(3600 / (elapsed / total)) if total else 0,
        },
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }

    path = output_dir / "dataset_stats.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(stats, f, indent=2)
    print(f"Stats written to {path}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run multiple render_web_simulator.py instances in parallel.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python run_simulator_workers.py --count 6000 --workers 4
  python run_simulator_workers.py --count 6000 --workers 3 --balanced --fast
  python run_simulator_workers.py --count 200  --workers 2 --clear
        """,
    )

    parser.add_argument("--workers", type=int, default=2,
                        help="Number of parallel browser instances (default: 2)")
    parser.add_argument("--count", type=int, default=200,
                        help="Total images to generate across all workers (default: 200)")
    parser.add_argument("--output-dir", default=".",
                        help="Root output directory (default: current directory)")
    parser.add_argument("--balanced", action="store_true",
                        help="Balance die-type sampling per worker")
    parser.add_argument("--fast", action="store_true",
                        help="Tighten UI timeouts for faster generation")
    parser.add_argument("--color-interval", type=int, default=1, metavar="N",
                        help="Change colors every N rolls (default: 1)")
    parser.add_argument("--train-ratio", type=float, default=0.8,
                        help="Train/test split ratio (default: 0.8)")
    parser.add_argument("--clear", action="store_true",
                        help="Clear existing data from output directory before starting")
    parser.add_argument("--url", default=None,
                        help="Override dice simulator URL")

    args = parser.parse_args()

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    if args.clear:
        # Clear via render_web_simulator.py so the logic stays in one place
        subprocess.run(
            [sys.executable, str(GENERATOR), "--count", "0",
             "--output-dir", str(output_dir), "--clear"],
            check=True,
        )

    counts = divide_count(args.count, args.workers)
    worker_dirs = [output_dir / f"_worker_{i}" for i in range(args.workers)]

    # Build per-worker command lines
    procs: list[subprocess.Popen] = []
    for i, (wdir, wcount) in enumerate(zip(worker_dirs, counts)):
        wdir.mkdir(parents=True, exist_ok=True)
        cmd = [
            sys.executable, str(GENERATOR),
            "--count", str(wcount),
            "--output-dir", str(wdir),
            "--train-ratio", str(args.train_ratio),
            "--color-interval", str(args.color_interval),
        ]
        if args.balanced:
            cmd.append("--balanced")
        if args.fast:
            cmd.append("--fast")
        if args.url:
            cmd += ["--url", args.url]

        print(f"[worker {i}] launching  count={wcount}  dir={wdir.name}")
        # Each worker gets its own console window so you can watch them
        procs.append(subprocess.Popen(
            cmd,
            creationflags=subprocess.CREATE_NEW_CONSOLE if sys.platform == "win32" else 0,
        ))

    print(f"\n{args.workers} workers running — waiting for all to finish...\n")
    t_start = time.monotonic()

    # Poll so we can show which workers finished
    running = list(range(args.workers))
    while running:
        time.sleep(2)
        done = [i for i in running if procs[i].poll() is not None]
        for i in done:
            rc = procs[i].returncode
            status = "OK" if rc == 0 else f"FAILED (exit {rc})"
            print(f"[worker {i}] finished — {status}")
            running.remove(i)

    elapsed = time.monotonic() - t_start
    print(f"\nAll workers done in {elapsed:.0f}s. Merging...\n")

    merge_workers(worker_dirs, output_dir)
    write_merged_stats(output_dir, worker_dirs, elapsed)

    # Clean up worker temp dirs
    for wdir in worker_dirs:
        shutil.rmtree(wdir, ignore_errors=True)

    print(f"\nDone. Output: {output_dir.resolve()}")


if __name__ == "__main__":
    main()
