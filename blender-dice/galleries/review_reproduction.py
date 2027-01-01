"""Prepare private photo and proof comparisons for an independent visual review."""
import argparse
from hashlib import sha256
from html import escape
import json
import math
from pathlib import Path
import sys

from PIL import Image, ImageDraw, ImageFont

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO/"dice-reader/learning"))
from review_captures import TYPES, read_json, require
from capture_policy import DATA
from review_jobs import save_json

FIELDS = ("finish", "gradients_and_decoration", "ink_and_font", "bevel", "geometry", "suggested_adjustments")


def _inside(root, name):
    path = (root/name).resolve()
    require(path.is_relative_to(root.resolve()) and path.is_file(), f"Missing or unsafe image {name}")
    return path


def approved_views(root, group):
    # A cached index can outlive a decision or split change. Check its job IDs
    # against the active approvals, then take pixels from that original frame.
    from review_decisions import load_reviews
    parts = group.split("/")
    require(len(parts) == 4 and parts[0] == "approved" and parts[2] in TYPES,
            "Choose an approved set, die type and physical ID")
    _, set_id, typ, die_id = parts
    rows = read_json(root/"dice/index.json").get(group)
    require(rows, "This group has no active references. Refresh the die library.")
    records, _ = load_reviews(root)
    views = []
    for row in rows:
        job, number = row["job"], row["position"]
        require(job in records and records[job][4], "Stale, unapproved or reserved reference")
        folder, _, _, _, decision = records[job]
        labels = decision["labels"]
        require(type(number) is int and 1 <= number <= len(labels["dice"]), "Stale reference position")
        die = labels["dice"][number-1]
        if row.get("revision"):
            require(sha256((records[job][3]/"approved.json").read_bytes()).hexdigest()==row["revision"],
                    "Approval changed. Refresh the die library.")
        require((die.get("set",labels["set"]), die["type"], die["die_id"], die["text"]) ==
                (set_id, typ, die_id, row["text"]), "Reference and approval differ")
        if die["text"] is not None:
            views.append((die["text"], folder/"frame.png", die["box"], job, number, None))
    require(views, "No readable faces for this die")
    return typ, views


def amber_views():
    """Only the six named legacy d6 development photos, independent of the private library."""
    guide = read_json(REPO/"skills/match-dice/examples/amber.json")
    views = []
    for text, face in guide["faces"].items():
        image = _inside(REPO/"dice-image-set/real-images/d6", face["file"])
        x, y = zip(*face["corners"])
        box = [min(x), min(y), max(x)-min(x), max(y)-min(y)]
        a, b = face["corners"][:2]
        angle = math.atan2(b[1]-a[1], b[0]-a[0])
        views.append((text, image, box, image.name, 1, (angle, face["corners"])))
    return "d6", views


def proof_faces(batch, profile, typ):
    require((batch/"settings.json").is_file(), "Wait for the complete proof and settings.json")
    settings = read_json(batch/"settings.json")
    require(settings["split"] == "dev" and TYPES[typ] in settings["sides"], "Use a dev proof of this type")
    style = read_json(profile)
    require(style and style == settings.get("photo_style") and "photo" in settings["styles"],
            "This proof did not use the selected photo style")
    faces = {}
    for line in (batch/"labels.jsonl").read_text(encoding="utf8").splitlines():
        row = json.loads(line)
        if row["dice_type"] != typ:
            continue
        require((row["source"], row["split"], row["style"]) == ("synthetic", "dev", "photo"),
                "Expected a synthetic development proof with the photo style")
        value = row["value"]
        require(type(value) is int and 1 <= value <= TYPES[typ], "Invalid rendered score")
        text = "0" if typ == "d10" and value == 10 else str(value)
        require(row["text"] == text and row["convention"] == ("apex" if typ == "d4" else "top"),
                "The render's score, reading convention or printed text differs")
        faces.setdefault(text, row)
    return faces


def _tile(path, box, alignment=None):
    x, y, w, h = box
    with Image.open(path) as image:
        require(0 <= x < x+w <= image.width and 0 <= y < y+h <= image.height,
                "Body box outside image")
        span = max(w, h)
        if alignment:
            angle, points = alignment
            cx, cy = x+w/2, y+h/2
            c, s = math.cos(angle), math.sin(angle)
            span = 2*max(max(abs((u-cx)*c+(v-cy)*s), abs((v-cy)*c-(u-cx)*s)) for u, v in points)
            image = image.rotate(math.degrees(angle), resample=Image.Resampling.BICUBIC, center=(cx, cy))
        side = math.ceil(span*1.17)
        u, v = round(x+(w-side)/2), round(y+(h-side)/2)
        return image.crop((u, v, u+side, v+side)).convert("RGB").resize((420, 420), Image.Resampling.LANCZOS)


def _sheet(left, right, typ, text, path):
    sheet = Image.new("RGB", (876, 482), "#101c26")
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(size=20)
    for x, tile, name in [(12, left, "Camera"), (444, right, "Blender")]:
        draw.text((x+6, 12), f"{name}     /     {typ}     /     {text}", fill="#b6f6de", font=font)
        sheet.paste(tile, (x, 50))
    sheet.save(path)
    return sha256(path.read_bytes()).hexdigest()


def build(batch, profile, out, group=None, *, root=DATA):
    require(not out.exists(), "Use a fresh output directory")
    typ, sources = amber_views() if group is None else approved_views(root, group)
    faces = proof_faces(batch, profile, typ)
    revisions = {r["job"]:r.get("revision") for r in read_json(root/"dice/index.json")[group]} if group else {}
    tasks, reviews = [], []
    for text, *_ in sources:
        require(text in faces, f"No {typ} proof with the printed mark {text}")
        _inside(batch, faces[text]["file"])
    out.mkdir(parents=True, exist_ok=False)
    for i, (text, path, box, job, position, alignment) in enumerate(sources, 1):
        render = faces[text]
        image = _inside(batch, render["file"])
        name = f"pair-{i:03}.png"
        upright = (-render["yaw"], render["silhouette"]) if alignment else None
        digest = _sheet(_tile(path, box, alignment), _tile(image, render["die_xywh"], upright),
                        typ, text, out/name)
        tasks.append(dict(sheet=name, sha256=digest, source=job, position=position, revision=revisions.get(job), proof=render["file"],
                          text=text, score=render["value"]))
        reviews.append(dict(sheet=name, sha256=digest, verdict="", **dict.fromkeys(FIELDS, "")))
    save_json(out/"tasks.json", dict(group=group or "legacy amber development example", dice_type=typ,
              profile_sha256=sha256(profile.read_bytes()).hexdigest(), tasks=tasks))
    save_json(out/"feedback-template.json", dict(reviewer="", reviews=reviews))
    links = "".join(f'<a href="{t["sheet"]}"><img loading="lazy" src="{t["sheet"]}" '
                    f'alt="Camera and render showing {typ} print {t["text"]}"></a>' for t in tasks)
    (out/"index.html").write_text(f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Die reproduction review</title>
<style>body{{font:16px/1.5 system-ui;background:#f3f6f8;color:#152333;max-width:876px;margin:2em auto;padding:0 1em}}
img{{width:100%;border-radius:12px;margin-bottom:12px}}a{{color:#006458}}</style>
<h1>{escape(group or "Amber development example")}</h1>
<p>Compare the same printed face. Images are scaled to similar sizes. Lighting and rotation can differ.
Check the finish, gradients, decoration, print, bevel and geometry. Record uncertain details explicitly.</p>
<p><a href="feedback-template.json">Feedback template</a> · <a href="tasks.json">Source records</a></p>
{links}</html>""", encoding="utf8")
    return tasks


def check_feedback(folder, feedback):
    data = read_json(feedback)
    tasks = read_json(folder/"tasks.json")["tasks"]
    require(isinstance(data["reviewer"], str) and data["reviewer"].strip(), "Name the independent reviewer")
    require(len(data["reviews"]) == len(tasks) > 0, "Review every pair once")
    sections = []
    for task, review in zip(tasks, data["reviews"]):
        path = _inside(folder, task["sheet"])
        require(task["sheet"] == review["sheet"] and
                task["sha256"] == review["sha256"] == sha256(path.read_bytes()).hexdigest(),
                "Review order or comparison image changed")
        require(review["verdict"] in ("close", "revise", "uncertain"), "Choose close, revise or uncertain")
        for field in FIELDS:
            require(isinstance(review[field], str) and review[field].strip(), f"Missing {field}")
        notes = "".join(f'<dt>{field.replace("_", " ").capitalize()}</dt><dd>{escape(review[field])}</dd>'
                        for field in FIELDS)
        sections.append(f'<section><h2>{escape(task["sheet"])} · {review["verdict"]}</h2>'
                        f'<img src="{escape(task["sheet"])}" alt="Camera and render"><dl>{notes}</dl></section>')
    report = folder/(feedback.stem+".html")
    page = f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Visual review</title>
<style>body{{font:16px/1.5 system-ui;background:#f3f6f8;color:#152333;max-width:876px;margin:2em auto;padding:0 1em}}
img{{width:100%;border-radius:12px}}dt{{font-weight:bold;color:#006458}}dd{{margin:0 0 1em}}
section{{border-top:1px solid #c5d0d6}}</style><h1>Visual review</h1>
<p>{escape(data["reviewer"])} · <a href="index.html">Comparison sheets</a></p>
{''.join(sections)}</html>"""
    if report.exists():
        require(report.read_text(encoding="utf8") == page,
                "An earlier review differs. Preserve it and use a new feedback filename.")
    else:
        with report.open("x", encoding="utf8") as f:
            f.write(page)
    if feedback.resolve()==(folder/"review.json").resolve():
        verdicts = {r["verdict"] for r in data["reviews"]}
        status = "Revise" if "revise" in verdicts else "Uncertain" if "uncertain" in verdicts else "Reviewed close"
        save_json(folder/"verified.json",dict(status=status, tasks=sha256((folder/"tasks.json").read_bytes()).hexdigest(),
                                              feedback=sha256(feedback.read_bytes()).hexdigest()))
    return len(tasks)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch", type=Path)
    parser.add_argument("--profile", type=Path)
    parser.add_argument("--out", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--die", help="Current approved group key in local-data/dice/index.json")
    mode.add_argument("--amber-example", action="store_true", help="Use only the six legacy development photos")
    mode.add_argument("--check", type=Path, help="Validate a completed response in a comparison folder")
    args = parser.parse_args()
    if args.check:
        print(check_feedback(args.batch, args.check), "complete review entries")
    else:
        if not args.profile or not args.out:
            parser.error("Provide --profile and a fresh --out folder")
        print(len(build(args.batch, args.profile, args.out, args.die)), "pairs in", args.out/"index.html")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        sys.exit(f"Review failed. {exc}")
