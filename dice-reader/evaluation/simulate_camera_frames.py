"""Replay the poly-dev trays through a deterministic low-resolution webcam approximation."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter


SEED = 39257
ORIGINAL = (960, 640)
SIZE = (456, 304)
SCALE = SIZE[0] / ORIGINAL[0]


def capture(path, roll_id):
    # A separate stream per frame keeps the same replay if the manifest is reordered.
    digest = sha256(f"{SEED}/{roll_id}".encode()).digest()
    rng = np.random.default_rng(int.from_bytes(digest[:8], "little"))
    ev = round(rng.uniform(-0.16, 0.16), 4)
    warm = round(rng.uniform(-0.03, 0.03), 4)
    blur = round(rng.uniform(0.35, 0.65), 3)
    noise = round(rng.uniform(1.5, 3.5), 3)
    quality = int(rng.integers(76, 91))
    with Image.open(path) as image:
        if image.size != ORIGINAL:
            raise ValueError(f"Expected {ORIGINAL} source pixels in {path}")
        image = image.convert("RGB").resize(SIZE, Image.Resampling.LANCZOS)
    pixels = np.array(image.filter(ImageFilter.GaussianBlur(blur)), dtype=np.float32)
    # Approximate exposure on gamma-encoded input. Noise is in 8-bit channel levels.
    pixels *= 2 ** (ev / 2.2) * np.array([1 + warm, 1, 1 - warm], dtype=np.float32)
    pixels += noise * rng.standard_normal(pixels.shape, dtype=np.float32)
    video = BytesIO()
    Image.fromarray(pixels.round().clip(0, 255).astype("uint8")).save(
        video, "JPEG", quality=quality, subsampling=2)
    # Preserve source filenames for paired CSV comparisons and decode JPEG exactly once.
    with Image.open(video) as frame:
        return frame.copy(), dict(ev=ev, warmth=warm, blur=blur, noise=noise, quality=quality)


def project(item):
    """Scale image coordinates only. World transforms, normalized directions and IDs stay fixed."""
    def scale(values):
        return [round(v * SCALE, 6) for v in values]

    for key in ("die_xywh", "mark_xywh", "cue_xywh"):
        if item.get(key):
            item[key] = scale(item[key])
    for key in ("silhouette", "quad", "face_polygon"):
        if key in item:
            item[key] = [scale(point) for point in item[key]]
    if "visible_ink_pixels" in item:
        item["source_visible_ink_pixels"] = item.pop("visible_ink_pixels")
    for mark in item.get("marks", []):
        project(mark)


def replay(source, output, verify):
    manifest = (source / "scenes.jsonl").read_bytes()
    rows = [json.loads(line) for line in manifest.splitlines()]
    empty = {r["file"]: r for r in rows if not r["dice"]}
    dice = [d for row in rows for d in row["dice"]]
    if (len(rows), len(empty), len(dice)) != (75, 3, 252):
        raise ValueError("Expected the poly-dev snapshot with 72 rolls and three empty trays")
    if len({r["roll_id"] for r in rows}) != len(rows):
        raise ValueError("Duplicate roll IDs")
    for row in rows:
        for key, folder in (("file", "trays"), ("mask", "masks")):
            path = Path(row[key])
            if path.parent != Path(folder) or path.suffix != ".png":
                raise ValueError(f"Invalid {key} path {path}")
    if not verify:
        output.mkdir()  # Never replace a batch or write into the source directory.
        (output / "trays").mkdir()
        (output / "masks").mkdir()

    def emit(relative, data):
        path = output / relative
        if verify:
            if path.read_bytes() != data:
                raise ValueError(f"Replay mismatch in {path}")
        else:
            with path.open("xb") as file:
                file.write(data)

    def png(relative, image):
        data = BytesIO()
        image.save(data, "PNG", compress_level=1)
        emit(relative, data.getvalue())

    settings = {"seed": SEED, "source_manifest_sha256": sha256(manifest).hexdigest(),
                "scale": SCALE, "size": SIZE, "references": {}}
    for name, row in empty.items():
        # A separate exposure of the same empty render prevents identical-pixel empty tests.
        frame, params = capture(source / name, row["roll_id"] + "/reference")
        ref = f"trays/{Path(name).stem}_reference.png"
        png(ref, frame)
        settings["references"][name] = dict(file=ref, sensor=params)

    for row in rows:
        if (row["width"], row["height"]) != ORIGINAL or row["split"] != "dev":
            raise ValueError(f"Unexpected scene metadata in {row['file']}")
        frame, row["sensor"] = capture(source / row["file"], row["roll_id"])
        png(row["file"], frame)
        row["width"], row["height"] = SIZE
        row["empty_file"] = settings["references"][row["empty_file"]]["file"]
        for die in row["dice"]:
            project(die)
        with Image.open(source / row["mask"]) as image:
            mask = image.resize(SIZE, Image.Resampling.NEAREST)
        ids = {0} | {d["mask_id"] for d in row["dice"]}
        if set(np.unique(mask)) != ids:
            raise ValueError(f"Lost a scoring mark in {row['mask']}")
        png(row["mask"], mask)

    emit("settings.json", (json.dumps(settings, indent=2) + "\n").encode())
    emit("scenes.jsonl", "".join(json.dumps(r) + "\n" for r in rows).encode())
    widths = [max(d["die_xywh"][2:]) for d in dice]
    print(f"{'Verified' if verify else 'Created'} {output}: {len(rows)-len(empty)} rolls, "
          f"{len(empty)} empty tests, {len(dice)} dice, {min(widths):.1f}-{max(widths):.1f} px")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--verify", action="store_true", help="Regenerate in memory and compare bytes")
    args = parser.parse_args()
    replay(args.source, args.output, args.verify)
