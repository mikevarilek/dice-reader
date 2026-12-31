"""Immutable camera inputs and small, prediction-blind tasks for local review."""
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory

from PIL import Image

from review_captures import check, contains, read_json, require

REPO = Path(__file__).resolve().parents[2]
DATA = REPO / "local-data"
INPUTS = ("frame.png", "prediction.json", "annotation.json", "empty.png")
SAFE = re.compile(r"[a-zA-Z0-9_-]{1,96}")


def save_json(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False)+"\n", encoding="utf8")


def policy(root):
    file = root/"splits.json"
    if not file.exists():
        save_json(file, dict(reserved_sessions=[], reserved_sets=[], comparison_sessions=[], comparison_sets=[]))
    rules = read_json(file)
    rules.setdefault("comparison_sessions", [])
    rules.setdefault("comparison_sets", [])
    for key in ("reserved_sessions", "reserved_sets", "comparison_sessions", "comparison_sets"):
        require(isinstance(rules[key], list) and all(isinstance(s, str) and s.strip() for s in rules[key]),
                f"Check {key} in splits.json")
    sessions = rules["reserved_sessions"] + rules["comparison_sessions"]
    sets = rules["reserved_sets"] + rules["comparison_sets"]
    return {s.strip().casefold() for s in sessions}, {s.strip().casefold() for s in sets}


def fingerprint(folder):
    digest = sha256()
    for name in INPUTS:
        file = folder/name
        if file.exists():
            digest.update(name.encode())
            digest.update(sha256(file.read_bytes()).digest())
    return digest.hexdigest()


def import_legacy(root, source):
    """Copy complete snapshots once. Never update or remove an original."""
    require(source.is_dir(), "No previous capture directory found")
    counts = Counter()
    for path in sorted(source.glob("*/*/prediction.json")):
        frame = path.parent
        p = read_json(path)
        require(p["frame_id"] == frame.name and p["session"] == frame.parent.name, "Capture ID mismatch")
        target = root/"captures"/frame.parent.name/frame.name
        if target.exists():
            require(fingerprint(frame) == fingerprint(target), f"Different snapshot already exists at {target}")
            counts["already copied"] += 1
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=target.parent) as work:
            tmp = Path(work)/"frame"
            tmp.mkdir()
            for name in INPUTS:
                if (frame/name).exists():
                    shutil.copy2(frame/name, tmp/name)
            require((tmp/"frame.png").is_file() and fingerprint(tmp) == fingerprint(frame), "Incomplete copy")
            tmp.rename(target)
        counts["copied"] += 1
    return counts


def inventory(root):
    """Prefer the latest labeled view, otherwise the latest raw view. Group before review."""
    selected = {}
    counts = Counter()
    sessions, sets = policy(root)
    held = set()
    views = {}
    have_decisions = bool(sets) and (root/"review").exists()
    for path in sorted((root/"captures").glob("*/*/prediction.json")):
        folder = path.parent
        p = read_json(path)
        if p["synthetic"] or not p.get("camera") or p.get("manual_boxes"):
            counts["non-camera"] += 1
            continue
        ids = [p[k] for k in ("session", "roll_id", "frame_id")]
        require(all(SAFE.fullmatch(k) for k in ids) and ids[0] == folder.parent.name and ids[2] == folder.name,
                f"Invalid IDs in {path}")
        time = re.fullmatch(r"/Date\((\d+)\)/", p["time"])
        require(time, f"Invalid timestamp in {path}")
        a = read_json(folder/"annotation.json") if (folder/"annotation.json").exists() else None
        stamp = (a is not None, int(time[1]), ids[2])
        key = tuple(ids[:2])
        views.setdefault(key, []).append(folder)
        if ids[0].casefold() in sessions or (a or {}).get("set","").strip().casefold() in sets:
            held.add(key)
        elif have_decisions and key not in held:
            decision = root/"review"/fingerprint(folder)[:20]/"approved.json"
            if decision.is_file() and read_json(decision)["labels"]["set"].casefold() in sets:
                held.add(key)
        if key in selected:
            counts["repeated views"] += 1
            if stamp <= selected[key][0]:
                continue
        selected[key] = stamp, folder, p, a
    if held:
        # Reserve every view of a roll, including superseded labels and renamed copies.
        def image_id(folder):
            return sha256((folder/"frame.png").read_bytes()).digest()
        protected = {image_id(folder) for key in held for folder in views[key]}
        for key, folders in views.items():
            if key in held or any(image_id(f) in protected for f in folders):
                counts["reserved"] += 1
                del selected[key]
    return list(selected.values()), counts


def packet(root, folder, p, a):
    """Show pixels and candidate locations. Hide the model and user's readings."""
    digest = fingerprint(folder)
    job = root/"review"/digest[:20]
    job.mkdir(parents=True, exist_ok=True)
    task = job/"task.json"
    if task.is_file():
        require(read_json(task)["digest"] == digest, "Task fingerprint collision")
        return job
    with Image.open(folder/"frame.png") as im:
        require(im.format == "PNG" and im.size == (p["width"], p["height"]), f"Invalid image {folder}")
        if a is not None:
            check(p, a, *im.size, allow_unscored=True)
        im = im.convert("RGB")
        preview = im.copy()
        preview.thumbnail((1200, 900), Image.Resampling.LANCZOS)
        preview.save(job/"overview.jpg", quality=92)
        boxes = [r["box"] for r in p.get("predictions") or []]
        if a:
            boxes += [d["die_xywh"] for d in a["dice"]]
            boxes += [n["box_xywh"] for n in a.get("no_die_boxes", [])]
        regions = []
        for i, b in enumerate(dict.fromkeys(map(tuple, boxes)), 1):
            require(contains([0, 0, *im.size], list(b)), "Candidate outside image")
            x, y, w, h = b
            entry = dict(box=list(b))
            if max(w, h) <= 960:
                pad = max(12, round(max(w, h)*.15))
                area = (max(0, x-pad), max(0, y-pad), min(im.width, x+w+pad), min(im.height, y+h+pad))
                name = f"region-{i}.png"
                im.crop(area).save(job/name)
                entry.update(file=name, offset=list(area[:2]))
            regions.append(entry)
        save_json(task, dict(id=job.name, digest=digest, image=os.path.relpath(folder/"frame.png", job),
                             size=list(im.size), overview_size=list(preview.size), regions=regions))
    return job
