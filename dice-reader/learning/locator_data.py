"""Full-scene labels for the die locator. The only synthetic inputs are training batches."""
from hashlib import sha256
import json
from pathlib import Path

from PIL import Image
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
BATCHES = ("train-a", "train-b", "train-c", "train-stone", "guard-train")


def synthetic(prints=0,near=False,matched=()):
    names = ["studio-"+name for name in BATCHES]
    names.extend(f"locator-train-{i}" for i in range(1,prints+1))
    if near:
        names.extend("locator-near/"+key for key in ("tight","contact","challenge"))
    seen = set()
    folders = [(name,ROOT/"render-review/datasets"/name) for name in names]
    for name,folder in folders+[("matched",path) for path in matched]:
        if name.startswith("locator-"):
            info = json.loads((folder/"settings.json").read_text())
            group = "close-"+folder.name if name.startswith("locator-near/") else "locator"
            if (info["split"] != "train" or info["group"] != group
                    or info["frames"] != len((folder/"scenes.jsonl").read_text().splitlines())):
                raise ValueError(f"Invalid locator inventory {folder}")
        for line in (folder/"scenes.jsonl").read_text().splitlines():
            r = json.loads(line)
            path = (folder/r["file"]).resolve()
            if (not path.is_relative_to(folder) or r["source"] != "synthetic"
                    or r["split"] != "train"):
                raise ValueError(f"Unexpected training source {path}")
            if r["roll_id"] in seen:
                raise ValueError(f"Repeated training roll {path}")
            seen.add(r["roll_id"])
            boxes = [d["die_xywh"] for d in r["dice"]]
            blocked = [not d.get("readable",True) for d in r["dice"]]
            if r.get("reject_roll") and boxes and not any(blocked):
                raise ValueError(f"Conflicting rejection label {path}")
            # The mask describes projected scoring paint. It need not reach
            # the silhouette, but its pixels must lie inside their own die.
            with Image.open(folder/r["mask"]) as mask:
                if mask.size != (r["width"], r["height"]):
                    raise ValueError(f"Mask dimensions {path}")
                ids = np.asarray(mask)
                yy, xx = np.nonzero(ids)
                values = ids[yy, xx]
                if (set(values) - {d["mask_id"] for d in r["dice"]} or
                        {d["mask_id"] for d in r["dice"] if d.get("readable",True)} - set(values)):
                    raise ValueError(f"Mask IDs {path}")
                for d in r["dice"]:
                    selected = values == d["mask_id"]
                    if not selected.any():
                        continue
                    x, y, w, h = d["die_xywh"]
                    if (xx[selected].min() < x-2 or xx[selected].max() > x+w+2 or
                            yy[selected].min() < y-2 or yy[selected].max() > y+h+2):
                        raise ValueError(f"Paint outside body {path}")
            prop = r.get("prop", {}).get("xywh") if not boxes else None
            yield dict(file=path.relative_to(ROOT).as_posix(), boxes=boxes,
                       negatives=[prop] if prop else [], size=[r["width"],r["height"]],
                       roll=r["roll_id"], pair=r["pair_id"], surface=r["rig"],
                       blocked=blocked, arrangement=r.get("arrangement","photo") if name=="matched" else r["arrangement"],
                       source="synthetic", **({"matched":True} if name=="matched" else {}))


def real(sessions):
    from capture_policy import DATA, eligible, rules
    from review_jobs import validate_input
    from review_captures import check
    from prepare_captures import overlaps_die

    active, _ = eligible(DATA, *rules(DATA), validate=validate_input)
    latest = {}
    for folder, p, a in active:
        if p["session"] not in sessions or not a:
            continue
        key = (p["session"], p["roll_id"])
        stamp = (int(p["time"][6:-2]), p["frame_id"])
        if key not in latest or stamp > latest[key][0]:
            latest[key] = stamp, folder, p, a
    found = set()
    for (session, roll), (_, folder, p, a) in sorted(latest.items()):
        if (a.get("schema") != 2 or not a.get("complete", True) or a.get("skipped_boxes")
                or a.get("set", "").strip().lower() in ("", "all")):
            continue
        check(p, a, p["width"], p["height"], allow_unscored=True)
        if not a["dice"] and not a.get("empty"):
            continue
        found.add(session)
        yield dict(file=(folder/"frame.png").relative_to(ROOT).as_posix(),
                   boxes=[d["die_xywh"] for d in a["dice"]],
                   negatives=[d["box_xywh"] for d in a.get("no_die_boxes", [])
                              if not overlaps_die(d["box_xywh"], a["dice"])],
                   size=[p["width"],p["height"]], roll=roll, pair=roll, surface=a["set"],
                   session=session, source="camera")
    if found != set(sessions):
        raise ValueError(f"No eligible complete labeled frames in {set(sessions)-found}")


def load(out, sessions, prints=0, near=False, *, matched=(), approved=()):
    rows = list(synthetic(prints,near,matched))
    if sessions:
        rows.extend(real(sessions))
    rows.extend(approved)
    images = []
    for row in rows:
        path = ROOT/row["file"]
        digest = sha256(path.read_bytes()).hexdigest()
        if row.get("sha256",digest)!=digest:
            raise ValueError(f"Training image changed {path}")
        row["sha256"] = digest
        with Image.open(path) as im:
            if list(im.size) != row["size"]:
                raise ValueError(f"Frame dimensions {path}")
            for x, y, w, h in row["boxes"]+row["negatives"]:
                if not (w > 0 and h > 0 and x >= 0 and y >= 0 and x+w <= im.width and y+h <= im.height):
                    raise ValueError(f"Invalid box {path}")
            # RGB training cache retains aspect ratio. No horizontal mirroring.
            im.thumbnail((480, 480), Image.Resampling.BILINEAR)
            images.append(im.convert("RGB"))
    with (out/"training.jsonl").open("x", encoding="utf8") as f:
        for row in rows:
            print(json.dumps(row, sort_keys=True), file=f)
    return rows, images
