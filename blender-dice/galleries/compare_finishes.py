"""Align local reference photos and Blender renders for visual inspection."""
import argparse
import json
import math
import os
from pathlib import Path
from urllib.parse import quote

from PIL import Image


def rendered_faces(folder):
    if not (folder / "settings.json").is_file():
        raise ValueError(f"Wait for the batch to finish in {folder}")
    views = {}
    for line in (folder / "labels.jsonl").read_text(encoding="utf8").splitlines():
        row = json.loads(line)
        if row["dice_type"] == "d6":
            views.setdefault(str(row["value"]), (row["file"], row["silhouette"], row["yaw"]))
    return views


def panel(folder, name, points, angle, output):
    path = (folder / name).resolve()
    if not path.is_relative_to(folder.resolve()):
        raise ValueError("Use local photos or renders from the chosen folder")
    url = quote(Path(os.path.relpath(path, output.parent)).as_posix())
    c, s = math.cos(angle), math.sin(angle)
    x, y = zip(*[(u*c - v*s, u*s + v*c) for u, v in points])
    side = 1.23 * max(max(x)-min(x), max(y)-min(y))
    left = (min(x)+max(x)-side)/2
    top = (min(y)+max(y)-side)/2
    with Image.open(path) as image:
        width, height = image.size
    return f"""<a href="{url}"><svg viewBox="{left} {top} {side} {side}">
    <image href="{url}" width="{width}" height="{height}" transform="rotate({math.degrees(angle)})"/>
    </svg></a>"""


def compare(guide, photos, batches, output):
    sources = json.loads(guide.read_text(encoding="utf-8-sig"))["faces"]
    views = [rendered_faces(folder) for folder in batches]
    rows = []
    for key in sorted(sources, key=lambda k: (k != "5", int(k))):
        source = sources[key]
        corners = source["corners"]
        a, b = corners[:2]
        angle = -math.atan2(b[1]-a[1], b[0]-a[0])
        row = [panel(photos, source["file"], corners, angle, output)]
        for folder, batch in zip(batches, views):
            row.append(panel(folder, *batch[key], output))
        rows.append("<section>" + "".join(row) + "</section>")
    previous = "<b>Earlier render</b>" if len(batches) == 2 else ""
    page = f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Cube finish comparison</title>
<style>
body {{max-width:1060px;margin:2rem auto;padding:0 3%;background:#10151b;color:#edf1f3;font:16px system-ui}}
h1 {{margin:0;font-size:clamp(23px,4vw,36px)}} p {{color:#bac6d3;line-height:1.5}}
header,section {{display:grid;grid-template-columns:repeat({1+len(batches)},1fr);gap:1vw}}
header {{position:sticky;top:0;background:#10151b;padding:16px 0;color:#71dfbf;font-size:clamp(12px,2vw,17px)}}
section {{margin-bottom:1vw}} svg {{display:block;width:100%;border-radius:8px;background:#080b10}}
</style><h1>Cube finish comparison</h1>
<p>Compare the border, ink outline and resin colors on each face. Views are rotated and scaled for inspection.
Select a tile to open its original image.</p>
<header><b>Camera</b>{previous}<b>New render</b></header>
{''.join(rows)}</html>"""
    with output.open("x", encoding="utf8") as stream:
        stream.write(page)
    print(output.resolve())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("guide", type=Path)
    parser.add_argument("photos", type=Path)
    parser.add_argument("batch", type=Path)
    parser.add_argument("--previous", type=Path)
    args = parser.parse_args()
    folders = [args.previous, args.batch] if args.previous else [args.batch]
    compare(args.guide, args.photos, folders, args.batch / "comparison.html")
