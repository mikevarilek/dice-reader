"""Pack pre-rendered, synthetic Roll Lab examples. Never run during app startup.

The Blender demo batch uses a common camera and a paired empty frame.
See docs/guides/roll-lab.md for the sprite format and developer workflow.
"""
import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


TYPES = (4, 6, 8, 10, 12, 20)
ORDER = [(s, v) for s in TYPES for v in range(1, s + 1)]
TRAY = (1200, 800)
CELL = 256
HALF = CELL // 2
COLUMNS = 10
OVERSAMPLE = 4


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read_rgb(path):
    with Image.open(path) as image:
        return image.convert("RGB")


def flatten(points):
    return np.asarray(points).round(3).ravel().tolist()


def matte(points):
    mask = Image.new("L", (CELL * OVERSAMPLE,) * 2)
    polygon = [tuple(p) for p in np.round((points + HALF) * OVERSAMPLE).astype(int).tolist()]
    ImageDraw.Draw(mask).polygon(polygon, fill=255)
    return mask.resize((CELL, CELL), Image.Resampling.BOX)


def blurred(channels, radius):
    # Pillow uses an integer blur on 8-bit planes. Scale ratios separately.
    plane = Image.fromarray(np.clip(channels, 0, 255).round().astype(np.uint8))
    return np.asarray(plane.filter(ImageFilter.GaussianBlur(radius)), dtype=np.float32)


def shadow(frame, empty, silhouette):
    # Recover broad contact shadows from a matched pair. Suppress tiny
    # residuals from independent Cycles noise. Exclude the die and edge blur
    # from both numerator and denominator before taking a local luminance ratio.
    valid = np.asarray(silhouette.filter(ImageFilter.MaxFilter(5))) == 0
    luma = np.array([.25, .60, .15], np.float32)
    target = blurred((frame @ luma) * valid, 1.65)
    reference = blurred((empty @ luma) * valid, 1.65)
    with np.errstate(divide="ignore", invalid="ignore"):
        shade = np.where(reference > 2, 1 - target / reference, 0)
    shade = np.clip((shade - .025) * 1.04, 0, .90)
    return blurred(shade * 255, 1.35) / 255


def sprite(row, rgb, empty):
    require(rgb.size == empty.size, f"Unpaired plate for {row['file']}")
    hull = np.asarray(row["silhouette"], dtype=float)
    if len(hull) < 3 or not np.isfinite(hull).all():
        raise ValueError("Invalid silhouette")
    # Center on the projected area centroid. Keep the actual pixel grid so
    # there is only a single interpolation when the user positions the die.
    other = np.roll(hull, -1, axis=0)
    cross = hull[:, 0] * other[:, 1] - hull[:, 1] * other[:, 0]
    center = np.round(((hull + other) * cross[:, None]).sum(0) / (3 * cross.sum())).astype(int)
    hull -= center
    radius = np.linalg.norm(hull, axis=1).max()
    require(36 < radius <= 104, f"{row['file']}: silhouette radius {radius:.1f} px")
    begin, end = center - HALF, center + HALF
    require(np.all(begin >= 0) and np.all(end <= rgb.size), "Die too close to crop edge")
    box = tuple(np.r_[begin, end].tolist())
    pixels = np.asarray(rgb.crop(box), dtype=np.float32)
    background = np.asarray(empty.crop(box), dtype=np.float32)
    silhouette = matte(hull)
    body = np.asarray(silhouette.filter(ImageFilter.MaxFilter(3))
                      .filter(ImageFilter.GaussianBlur(.60)), dtype=np.float32) / 255
    shade = shadow(pixels, background, silhouette)
    # An isolated sprite has no dark rectangular border. Only feather the
    # distant end of the cast shadow. The entire body fits inside this radius.
    xy = np.arange(CELL) + .5 - HALF
    edge = np.clip((124 - np.hypot(xy[:, None], xy)) / 16, 0, 1)
    shade *= edge * edge * (3 - 2 * edge)
    alpha = body + (1 - body) * shade
    color = pixels * (body / np.maximum(alpha, 1e-5))[..., None]
    rgba = np.dstack((color, alpha * 255)).round().clip(0, 255).astype(np.uint8)
    n = int(row["dice_type"][1:])
    value = row["value"]
    visible = "0" if n == 10 and value == 10 else str(value)
    require(row["text"] == visible, "Wrong d10 convention or value")
    result = [m for m in row["marks"] if m["scoring"]]
    require(len(result) == (3 if n == 4 else 1), "Missing scoring mark")
    require(all(m["text"] == visible and m["value"] == value for m in result),
            "Wrong scoring mark")
    info = dict(sides=n, value=value, outline=flatten(hull),
                marks=[flatten(np.asarray(m["quad"]) - center) for m in result])
    return Image.fromarray(rgba), info


def png(image, **options):
    buffer = BytesIO()
    image.save(buffer, format="PNG", **options)
    return buffer.getvalue()


def pack(rows, tray, pair, output, provenance, verify=False):
    require(tray.size == TRAY, f"Expected {TRAY} empty tray")
    sets = sorted({r["style"] for r in rows})
    require(1 <= len(sets) <= 6, "Expected one to six finishes")
    require(len(rows) == len(sets) * len(ORDER), "Need exactly one example per style and result")
    lookup = {(r["style"], int(r["dice_type"][1:]), r["value"]): r for r in rows}
    require(len(lookup) == len(rows), "Duplicate style, type or value")
    if not verify:
        output.mkdir()
    total = 0

    def publish(name, data):
        nonlocal total
        target = output / name
        if verify:
            require(target.read_bytes() == data, f"Output differs at {target}")
        else:
            with target.open("xb") as f:
                f.write(data)
        total += len(data)

    publish("tray.png", png(tray))
    styles = []
    for index, style in enumerate(sets):
        sheet = Image.new("RGBA", (COLUMNS * CELL, len(ORDER) // COLUMNS * CELL))
        items = []
        for slot, key in enumerate(ORDER):
            row = lookup[(style, *key)]
            cell, item = sprite(row, *pair(row))
            sheet.paste(cell, (slot % COLUMNS * CELL, slot // COLUMNS * CELL))
            items.append(item)
        publish(f"set{index}.png", png(sheet, compress_level=7))
        styles.append(dict(name=style.capitalize(), items=items))
        print(f"{'Verified' if verify else 'Packed'} {len(items)} results in {style}", flush=True)
    data = dict(schema=1, cell=CELL, source="synthetic-demo", provenance=provenance, styles=styles)
    payload = json.dumps(data, separators=(",", ":"))
    publish("rolllab.json", (payload + "\r\n").encode("utf8"))
    print(f"{len(sets)} finishes, {len(rows)} faces, {total / 1024**2:.1f} MiB")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--tray", type=Path, help="Paired full-size empty plate, defaults to trays/lab_tray_empty.png")
    parser.add_argument("--verify", action="store_true", help="Compare existing output with a fresh in-memory pack")
    args = parser.parse_args()
    settings = json.loads((args.source / "settings.json").read_text(encoding="utf8"))
    require(settings["split"] == "demo" and settings.get("group") == "lab",
            "Only the dedicated synthetic demonstration batch is supported")
    manifest = (args.source / "labels.jsonl").read_bytes()
    rows = [json.loads(line) for line in manifest.splitlines()]
    require(all(r["source"] == "synthetic" and r["split"] == settings["split"] for r in rows),
            "Unexpected origin")
    def pair(row):
        return read_rgb(args.source / row["file"]), read_rgb(args.source / row["empty_file"])
    provenance = dict(seed=settings["seed"], folder=args.source.name, labels_sha256=sha256(manifest).hexdigest())
    tray = args.tray or args.source / "trays" / "lab_tray_empty.png"
    pack(rows, read_rgb(tray), pair, args.output, provenance, args.verify)


if __name__ == "__main__":
    main()
