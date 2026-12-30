"""Build labels.jsonl from real-images using a development split by face value.

Paths are relative to dice-image-set. Synthetic labels come directly from Blender.
Run with --dry-run to inspect the photo inventory without writing a manifest.
"""
import argparse
import json
import random
import re
import sys
from collections import defaultdict
from pathlib import Path

# ---------------------------------------------------------------------------
# Die type config
# ---------------------------------------------------------------------------

# Valid face values per die type.
DICE_MAX: dict[str, int] = {
    "d4":  4,
    "d6":  6,
    "d8":  8,
    "d10": 10,
    "d12": 12,
    "d20": 20,
}
ALL_DICE = list(DICE_MAX)

# ---------------------------------------------------------------------------
# Filename parsers
# ---------------------------------------------------------------------------

# real-images/{die}/0ad4a52e9f654b_d6_6.png
_REAL_RE = re.compile(
    r"^[a-f0-9]+_(d(?:4|6|8|10|12|20))_(\d+)\.png$",
    re.IGNORECASE,
)


def _parse_real(path: Path, root: Path, die: str) -> dict | None:
    m = _REAL_RE.match(path.name)
    if not m:
        return None
    file_die = m.group(1).lower()
    if file_die != die:
        print(
            f"  [warn] die type in filename ({file_die}) does not match folder ({die}): {path.name}",
            file=sys.stderr,
        )
        return None
    value = int(m.group(2))
    max_val = DICE_MAX[die]
    if not (1 <= value <= max_val):
        print(
            f"  [warn] value {value} out of range for {die} (1-{max_val}): {path.name}",
            file=sys.stderr,
        )
        return None
    return {
        "file": path.relative_to(root).as_posix(),
        "dice_type": die,
        "value": value,
        "source": "real",
    }


# ---------------------------------------------------------------------------
# Split assignment
# ---------------------------------------------------------------------------

def _assign_splits(records: list[dict], test_fraction: float, rng: random.Random) -> list[dict]:
    """Stratified train/test split by face value for real images."""
    by_value: dict[int, list[dict]] = defaultdict(list)
    for r in records:
        by_value[r["value"]].append(r)

    result = []
    for value, group in sorted(by_value.items()):
        rng.shuffle(group)
        n_test = max(1, round(len(group) * test_fraction))
        for i, r in enumerate(group):
            r["split"] = "test" if i < n_test else "train"
            result.append(r)
    return result


# ---------------------------------------------------------------------------
# Per-die scanning
# ---------------------------------------------------------------------------

def _scan_real(die: str, root: Path, test_fraction: float, rng: random.Random) -> list[dict]:
    die_dir = root / "real-images" / die
    if not die_dir.exists():
        return []

    raw = []
    for png in sorted(die_dir.rglob("*.png")):
        rec = _parse_real(png, root, die)
        if rec:
            raw.append(rec)
        else:
            if not _REAL_RE.match(png.name):
                print(f"  [warn] unrecognised real filename: {png.name}", file=sys.stderr)
    return _assign_splits(raw, test_fraction, rng)


# ---------------------------------------------------------------------------
# Stats printer
# ---------------------------------------------------------------------------

def _print_stats(die: str, records: list[dict]) -> None:
    counts = defaultdict(int)
    for record in records:
        counts[record["value"], record["split"]] += 1
    train = sum(r["split"] == "train" for r in records)
    print(f"\n  {die.upper()}  {train} train / {len(records) - train} test")
    print("    Face     Train     Test")
    for value in range(1, DICE_MAX[die] + 1):
        print(f"    {value:<5} {counts[value, 'train']:>8} {counts[value, 'test']:>8}")


def build(args: argparse.Namespace) -> None:
    root = Path(__file__).parent  # dice-image-set/
    rng = random.Random(args.seed)

    all_records: list[dict] = []

    for die in args.dice:
        real = _scan_real(die, root, args.real_test_fraction, rng)
        if not real:
            print(f"  [skip] {die}: no images found in real-images/")
            continue
        _print_stats(die, real)
        all_records.extend(real)

    print(f"\nTotal records: {len(all_records)}")

    if args.dry_run:
        print(f"[dry-run] would write {len(all_records)} records to {args.output}")
        return

    out_path = root / args.output
    with open(out_path, "w", encoding="utf-8") as f:
        for r in all_records:
            f.write(json.dumps(r) + "\n")
    print(f"Wrote {len(all_records)} records to {out_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Build labels.jsonl from the real-images photo collection.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python build_labels.py
  python build_labels.py --dice d6 d8 d20
  python build_labels.py --dry-run
  python build_labels.py --real-test-fraction 0.25 --seed 7
""",
    )
    parser.add_argument(
        "--dice", nargs="+", default=ALL_DICE, choices=ALL_DICE, metavar="DIE",
        help=(
            f"Die types to include (default: all). Choices: {', '.join(ALL_DICE)}. "
            "Die types with no images on disk are skipped."
        ),
    )
    parser.add_argument(
        "--output", default="labels.jsonl",
        help="Output filename relative to dice-image-set/ (default: labels.jsonl)",
    )
    parser.add_argument(
        "--real-test-fraction", type=float, default=0.2,
        help="Fraction of real images reserved for the test split, stratified by face value (default: 0.2)",
    )
    parser.add_argument(
        "--seed", type=int, default=42,
        help="Random seed for reproducible splits (default: 42)",
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Print stats and exit without writing any files",
    )
    build(parser.parse_args())
