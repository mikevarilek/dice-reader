"""Immutable camera inputs and small, prediction-blind tasks for local review."""
from collections import Counter
import json
import os
import shutil
from tempfile import NamedTemporaryFile, TemporaryDirectory
from pathlib import Path

from PIL import Image

from review_captures import check, contains, read_json, require
from capture_policy import BAD_DATA, damaged, INPUTS, POOL_STAGES, eligible, fingerprint, rules


def save_json(path, data):
    payload = json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False)+"\n"
    with NamedTemporaryFile(dir=path.parent,delete=False) as f:
        temp = Path(f.name)
    try:
        temp.write_text(payload, encoding="utf8")
        os.replace(temp,path)
    finally:
        temp.unlink(missing_ok=True)


def policy(root):
    file = root/"splits.json"
    if not file.exists():
        # A vanished policy must never turn a previously partitioned collection into training data.
        require(not (root/"review").exists(), "Restore missing splits.json before reviewing data")
        save_json(file, dict(reserved_sessions=[], reserved_sets=[], comparison_sessions=[], comparison_sets=[]))
    return rules(root)


def validate_input(folder,p,a):
    if a is None:
        a = dict(p, schema=2, dice=[], empty=True)
    check(p,a,p["width"],p["height"],allow_unscored=True)
    for name in ("frame.png","empty.png"):
        path=folder/name
        if name=="empty.png" and not path.exists():
            continue
        with Image.open(path) as im:
            require(im.format=="PNG" and im.size==(p["width"],p["height"]), "Wrong PNG size or type")
            im.verify()


def import_legacy(root, source,skip_corrupt=False):
    """Copy complete snapshots once. Never update or remove an original."""
    require(source.is_dir(), "No previous capture directory found")
    counts = Counter()
    for path in sorted(source.glob("*/*/prediction.json")):
        frame = path.parent
        targets=[root/stage/frame.parent.name/frame.name for stage in ("captures", *POOL_STAGES)]
        existing=[target for target in targets if target.exists()]
        require(len(existing)<=1, f"Duplicate snapshot folders for {frame}")
        target=existing[0] if existing else targets[0]
        if target.exists() and fingerprint(frame)!=fingerprint(target):
            raise ValueError(f"Different snapshot already exists at {target}")
        try:
            p = read_json(path)
            require(p["frame_id"] == frame.name and p["session"] == frame.parent.name, "Capture ID mismatch")
            if not p["synthetic"] and p.get("camera"):
                validate_input(frame,p,read_json(frame/"annotation.json") if (frame/"annotation.json").exists() else None)
        except BAD_DATA as exc:
            damaged(frame,exc,skip_corrupt)
            counts["corrupt"]+=1
            continue
        if target.exists():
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


def inventory(root, skip_corrupt=False, *, links=None, prepare_jobs=False):
    """Prefer the latest labeled view after excluding every protected roll."""
    selected = {}
    if not prepare_jobs:
        require((root / "splits.json").is_file(), "Missing splits.json. Process captures or restore the saved policy.")
    excluded = policy(root) if prepare_jobs else rules(root)
    rows, counts = eligible(root, *excluded, skip_corrupt=skip_corrupt, validate=validate_input, links=links)
    for folder,p,a in rows:
        stamp = (a is not None,int(p["time"][6:-2]),p["frame_id"])
        key = (p["session"],p["roll_id"])
        if key in selected:
            counts["repeated views"] += 1
            if stamp<=selected[key][0]:
                continue
        selected[key] = stamp,folder,p,a
    return list(selected.values()), counts


def packet(root, folder, p, a, *, create=False):
    """Show pixels and candidate locations. Hide the model and user's readings."""
    digest = fingerprint(folder)
    job = root/"review"/digest[:20]
    task = job/"task.json"
    if task.is_file():
        require(read_json(task)["digest"] == digest, "Task fingerprint collision")
        for name in ("draft","check","resolution"):
            response=job/(name+".json")
            if response.is_file():
                read_json(response)
        return job
    if not create:
        require(not (job / "approved.json").exists(), f"Missing review task for {job.name}. Restore task.json.")
        return job
    job.mkdir(parents=True, exist_ok=True)
    from capture_policy import pool_mode
    source=folder/"frame.png"
    if pool_mode(root):
        # Keep task paths stable as original folders advance through the queue.
        link=job/"source.png"
        if not link.exists():
            try:
                os.link(source,link)
            except OSError:
                shutil.copyfile(source,link)
        if not link.samefile(source) and link.read_bytes()!=source.read_bytes():
            raise ValueError("Damaged review image")
        source=link
    with Image.open(source) as im:
        require(im.format == "PNG" and im.size == (p["width"], p["height"]), f"Invalid image {folder}")
        if a is not None:
            check(p, a, *im.size, allow_unscored=True)
        im = im.convert("RGB")
        preview = im.copy()
        preview.thumbnail((1200, 900), Image.Resampling.LANCZOS)
        preview.save(job/"overview.jpg", quality=92)
        boxes = [r["box"] for r in p.get("predictions") or []]
        if a:
            boxes += a.get("skipped_boxes", [])
            boxes += [d["die_xywh"] for d in a["dice"]]
            boxes += [n["box_xywh"] for n in a.get("no_die_boxes", [])]
        # Unprompted sample for measuring misses shared with the reader.
        blind = int(job.name,16)%10==0
        if blind:
            boxes=[]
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
        save_json(task, dict(id=job.name, digest=digest, image=os.path.relpath(source, job),
                             size=list(im.size), overview_size=list(preview.size), regions=regions, unprompted=blind))
    return job
