"""Build a local review page in a polyhedral or challenge batch. Standard library only."""
import argparse
import json
from pathlib import Path


def summarize(row):
    dice = []
    for die in row.get("dice", [row]):
        item = {k: die[k] for k in ("style", "dice_type", "text", "value", "die_xywh", "mark_xywh")}
        item["visible"] = die.get("visible_fraction")
        item["quads"] = [m["quad"] for m in die.get("marks", []) if m["scoring"]]
        dice.append(item)
    out = {k: row[k] for k in ("file", "mask", "width", "height", "rig", "split")}
    out.update(dice=dice, empty=row.get("empty_file"), kind=row.get("challenge") or
               ("tray" if "dice" in row else "crop"), reason=row.get("reason"))
    if row.get("group") == "demos":
        out["kind"] = row["arrangement"]
    if "reject_roll" in row:
        out["decision"] = "Reject" if row["reject_roll"] else "Read"
    return out


def generate(folder):
    if not (folder/"settings.json").is_file():
        raise ValueError("Choose a completed batch directory")
    settings = json.loads((folder/"settings.json").read_text(encoding="utf-8"))
    mode = ("studio "+settings["group"] if settings.get("studio") else
            "challenge" if "categories" in settings else
            "calibrated" if settings.get("calibrated") else
            "diverse" if settings.get("diverse") else "baseline")
    layout = settings.get("layout", "standard")
    suffix = ".wall.jsonl" if (folder/"wall.json").is_file() else ".jsonl"
    frames = []
    paired = settings.get("group") == "guard"
    # The guard manifest aliases positive scenes in labels.jsonl. Keep one
    # copy and display each genuine die beside its corresponding distractor.
    for stem in (("scenes",) if paired else ("scenes", "labels")):
        file = folder/(stem+suffix)
        if not file.is_file():
            continue
        with file.open(encoding="utf-8") as stream:
            for line in stream:
                row = json.loads(line)
                if "empty_file" in row and row["empty_file"] == row["file"]:
                    continue
                entry = summarize(row)
                for field in ("file", "mask", "empty"):
                    name = entry.get(field)
                    if name and (not (folder/name).is_file() or not (folder/name).resolve().is_relative_to(folder.resolve())):
                        raise ValueError(f"Expected a local batch image for {field}")
                frames.append(entry)
    if not frames:
        raise ValueError("No crops or nonempty trials found")
    if not paired:
        frames.sort(key=lambda x: (x["kind"] == "crop", -len(x["dice"])))
    data = json.dumps(frames, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")
    template = Path(__file__).with_name("batch_gallery.html").read_text(encoding="utf-8")
    destination = folder/"index.html"
    info = dict(mode=mode, layout=layout, seed=settings["seed"])
    template = template.replace("/*BATCH*/{}", json.dumps(info).replace("<", "\\u003c"))
    with destination.open("x", encoding="utf-8") as out:
        out.write(template.replace("/*FRAME_DATA*/[]", data))
    print(f"{len(frames)} views in {destination.resolve()}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    generate(parser.parse_args().folder)

