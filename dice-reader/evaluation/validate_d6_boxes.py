"""Validate manual annotations, summarize geometry and optionally build a local overlay page."""
import argparse
from collections import Counter
import csv
from html import escape
import json
import os
from pathlib import Path
from urllib.parse import quote

import numpy as np
from PIL import Image


ROOT = Path(__file__).resolve().parents[2]
D6 = ROOT / "dice-image-set" / "real-images" / "d6"
READER = ROOT / "dice-reader"


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def real_boxes():
    centers = read_csv(READER / "d6_centers.csv")
    rows = read_csv(READER / "checks" / "d6_boxes.csv")
    names = [r["file"] for r in rows]
    require(names == sorted(set(names)) == [r["filename"] for r in centers], "Snapshot mismatch")
    require(Counter(int(r["value"]) for r in rows) == {n:40 for n in range(1,7)}, "Value totals")
    allowed = {"clipped", "mark_clipped", "die_uncertain", "mark_uncertain", "appearance_changed"}
    styles = {r["appearance"] for r in centers}
    records = []
    for row, center in zip(rows, centers):
        path = D6 / row["file"]
        with Image.open(path) as image:
            width, height = image.size
        flags = set(filter(None, row["flags"].split("|")))
        x, y, w, h, mx, my, mw, mh = (int(row[k]) for k in "x y w h mx my mw mh".split())
        require(0 <= x <= mx < mx+mw <= x+w <= width, f"{path} x bounds")
        require(0 <= y <= my < my+mh <= y+h <= height, f"{path} y bounds")
        require((x*y == 0 or x+w == width or y+h == height) == ("clipped" in flags), path)
        require((mx*my == 0 or mx+mw == width or my+mh == height) == ("mark_clipped" in flags), path)
        require(row["appearance"] == center["appearance"], path)
        require(flags <= allowed and row["reviewed_appearance"] in styles, path)
        require(("appearance_changed" in flags) == (row["appearance"] != row["reviewed_appearance"]), path)
        require(path.stem.endswith(f"_d6_{row['value']}"), path)
        ox = float(center["x_fraction"])*width
        oy = float(center["y_fraction"])*height
        records.append(dict(file=path, value=int(row["value"]), style=row["reviewed_appearance"],
                            old=row["appearance"], flags=flags, width=width, height=height,
                            die_xywh=(x,y,w,h), mark_xywh=(mx,my,mw,mh),
                            center_error=np.hypot(ox-mx-mw/2, oy-my-mh/2)))
    return records


def measures(record):
    x, y, w, h = record["die_xywh"]
    a, b, u, v = record["mark_xywh"]
    return (max(w,h)/min(record["width"],record["height"]),
            max(u,v)/max(w,h), np.sqrt(u*v/(w*h)), (b+v/2-y-h/2)/h)


def summarize(label, rows):
    if rows:
        values = np.array([measures(r) for r in rows])
        ranges = np.percentile(values, [10,50,90], axis=0).T*100
        print(f"{label:20s} {len(rows):4d}", *[" %5.1f / %5.1f / %5.1f" % tuple(q) for q in ranges])


def gallery(records, output):
    # Link to the original files and draw SVG outlines. Never resample or rewrite a source file.
    with output.open("x", encoding="utf-8") as page:
        page.write("""<!doctype html><html lang="en"><meta charset="utf-8">
<title>Real d6 box review</title>
<style>body{font:15px system-ui;margin:2rem;color:#152738;background:#edf2f1}
main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(340px,100%),1fr));gap:1rem}
article{background:white;padding:1em;border-radius:8px}svg{width:100%}rect{fill:none;stroke-width:3}
input:checked~main rect{display:none}a{color:#006658}h3{margin:0}</style>
<h1>Real d6 box review</h1>
<p>Teal outlines show the visible die. Pink outlines include any orientation mark. Select a filename for the source photo.</p>
<input type="checkbox" id="hide"><label for="hide">Hide boxes</label><main>""")
        for r in sorted(records, key=lambda r:(r["style"], r["value"], r["file"])):
            path = r["file"]
            try:
                link = quote(Path(os.path.relpath(path, output.parent)).as_posix())
            except ValueError:  # Destination is on a separate Windows drive.
                link = path.as_uri()
            size = f'width="{r["width"]}" height="{r["height"]}"'
            page.write(f'<article><h3>{r["style"]} · {r["value"]}</h3>'
                       f'<a href="{link}">{escape(path.name)}</a>'
                       f'<svg viewBox="0 0 {r["width"]} {r["height"]}">'
                       f'<image href="{link}" {size}/>')
            for field, color in [("die_xywh","#36eed9"), ("mark_xywh","#ff335e")]:
                x,y,w,h = r[field]
                page.write(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" stroke="{color}"/>')
            page.write('</svg>' + " · ".join(sorted(r["flags"])) + "</article>")
        page.write('</main></html>')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", type=Path, action="append", default=[])
    parser.add_argument("--gallery", type=Path, help="Create a fresh local HTML review page")
    args = parser.parse_args()
    rows = real_boxes()
    print("Flags", Counter(f for r in rows for f in r["flags"]))
    print("Historical center to mark midpoint distances in pixels (median, max)",
          np.percentile([r["center_error"] for r in rows], [50,100]).round(2))
    clean = [r for r in rows if not r["flags"] & {"clipped","mark_uncertain","die_uncertain"}]
    print("Reviewed group counts by digit, then historical holdout rows also represented in training")
    overlap = 0
    for style in sorted({r["style"] for r in rows}):
        held = [r for r in rows if r["old"] == style]
        seen = {r["style"] for r in rows if r["old"] != style}
        count = sum(r["style"] in seen for r in held)
        overlap += count
        print(style, np.bincount([r["value"] for r in rows if r["style"] == style], minlength=7)[1:],
              f"{count}/{len(held)}")
    print("Historical group overlap", overlap, "/", len(rows))
    print("Percentiles 10 / 50 / 90 expressed as percentages")
    print("Body/frame, mark/body, square root of mark area ratio, signed vertical offset/body height")
    summarize("real", rows)
    summarize("real clean", clean)
    summarize("real unclipped", [r for r in rows if "clipped" not in r["flags"]])
    for group in sorted({r["style"] for r in rows}):
        summarize(group, [r for r in rows if r["style"]==group and "clipped" not in r["flags"]])
    for j in range(1,7):
        summarize(f"real {j}", [r for r in rows if r["value"]==j and "clipped" not in r["flags"]])
    for batch in args.batch:
        with (batch / "labels.jsonl").open(encoding="utf-8") as stream:
            synthetic = [r for r in map(json.loads, stream) if r["dice_type"] == "d6"]
        require(synthetic, f"No d6 records in {batch}")
        summarize(batch.name,synthetic)
        for group in sorted({r["style"] for r in synthetic}):
            summarize(group, [r for r in synthetic if r["style"]==group])
        for j in range(1,7):
            summarize(f"{batch.name} {j}",[r for r in synthetic if r["value"]==j])
    if args.gallery:
        gallery(rows, args.gallery)


if __name__ == "__main__":
    main()
