"""Build a local, read-only before/after gallery from replay_releases.py results.

Run in dice-reader after replaying each ZIP into separate before and after folders.
    python evaluation/build_roll_gallery.py out/evaluations/studio/deployed
    python evaluation/build_roll_gallery.py out/evaluations/comparison --set dev=../render-review/studio-dev

No inference or network. Keep the original render folders next to the resulting
HTML. The page embeds the labels and both sets of decisions, linking to the PNGs.
"""
import argparse
from collections import Counter
import json
from math import isfinite
import os
from pathlib import Path
import re
from urllib.parse import quote

from box_matching import match_boxes
from evaluate_checkpoint import DATA, ROOT
from replay_releases import classify, digest, key, require
from build_preview_gallery import dimensions

RENDER = ROOT.parent / "render-review"
TEMPLATE = Path(__file__).with_name("build_roll_gallery.html")
DEFAULTS = ("blind", "clean", "blindcam", "dozen")
TITLES = {
    "blind": "Studio renders", "clean": "Light dice on a dark pad",
    "blindcam": "Simulated camera", "new": "Studio development",
    "cam": "Simulated camera", "lab": "Roll Lab", "dozen": "Six or twelve dice",
}
VERSIONS = ("before", "after")


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def numbers(points, n):
    return len(points) == n and all(type(x) in (float, int) and isfinite(x) for x in points)


def validate_die(die, truth):
    box = die["die_xywh"]
    require(numbers(box, 4) and min(box[2:]) > 0, "Invalid die box")
    if truth:
        mark = die["mark_xywh"]
        sides = die["dice_type"]
        require(numbers(mark, 4) and min(mark[2:]) > 0, "Invalid scoring region")
        require(sides in {"d4", "d6", "d8", "d10", "d12", "d20"} and
                1 <= die["value"] <= int(sides[1:]), "Illegal reference die")
    elif die.get("mark_center") is not None:
        require(numbers(die["mark_center"], 2), "Invalid estimated center")


def guess(die, state):
    return dict(state=state, box=die["die_xywh"], center=die.get("mark_center"),
                type=die["dice_type"], value=die["value"], reason=die["reason"] or "")


def compare(scene, pair):
    """Use the same box assignment, coordinate precision and verdict as the ZIP replay."""
    truth = scene["dice"]
    items = []
    for die in truth:
        validate_die(die, True)
        items.append(dict(actual=dict(type=die["dice_type"], value=die["value"], style=die["style"],
                                      box=die["die_xywh"], mark=die["mark_xywh"])))
    summary = {}
    extras = {}
    for version, raw in pair.items():
        guesses = raw["dice"]
        for die in guesses:
            validate_die(die, False)
        result = classify(scene, raw)
        summary[version] = dict(state=result["state"], total=raw["total"], note=raw["status"])
        matches = match_boxes(truth, guesses)
        for i, j in matches.items():
            items[i][version] = guess(guesses[j], result["items"][i]["state"])
        extras[version] = [d for j, d in enumerate(guesses) if j not in matches.values()]
        require(len(extras[version]) == result["extra"], "Unexpected extra count")

    # Extra boxes belong in the inspection table too. Align by location only,
    # after scoring each run independently against the author-provided boxes.
    old, new = extras["before"], extras["after"]
    linked = match_boxes(old, new)
    for i, die in enumerate(old):
        item = dict(before=guess(die, "extra"))
        if i in linked:
            item["after"] = guess(new[linked[i]], "extra")
        items.append(item)
    for j, die in enumerate(new):
        if j not in linked.values():
            items.append(dict(after=guess(die, "extra")))
    return dict(items=items, count=len(truth), score=sum(d["value"] for d in truth), **summary)


def record(folder, name, manifest, required):
    paths = [folder / v / (name + ".json") for v in VERSIONS]
    if not required and not any(p.exists() for p in paths):
        return None, {}
    old, new = map(read, paths)
    require(old["manifest"] == new["manifest"] == digest(manifest), "Manifest changed")
    require(old["images"] == new["images"], "Before and after used different image files")
    return old["images"], dict(before=old["archive"], after=new["archive"])


def check_counts(path, rolls, version):
    """If a replay summary is present, avoid publishing an inconsistent subset."""
    issued = [r for r in rolls if r["count"]]
    controls = [r for r in rolls if not r["count"]]
    states = Counter(r[version]["state"] for r in issued)
    empty = Counter(r[version]["state"] for r in controls)
    report = read(path)
    expected = report["rolls"]["all"]
    require(len(issued) == expected["n"] and
            all(states[k] == expected[k] for k in ("exact", "held", "wrong")) and
            all(empty[k] == report["empty"].get(k, 0) for k in ("empty", "false_total")),
            f"Roll counts disagree with {path}")


def collection(folder, name, source, output, *, deployed=False, fixture=False):
    require(re.fullmatch(r"[\w-]+", name), "Invalid collection name")
    source = source.resolve()
    manifest = source / "scenes.jsonl"
    hashes, archives = record(folder, name, manifest, deployed)
    rows = [json.loads(line) for line in manifest.read_text(encoding="utf-8-sig").splitlines()]
    stems = {key(scene) for scene in rows}
    require(len(stems) == len(rows) > 0, "Missing or duplicate scene IDs")
    for version in VERSIONS:
        target = folder / version / name
        require({path.stem for path in target.glob("*.json")} == stems,
                f"{target} must have exactly one JSON for every row, including empty controls")

    images = {}

    def image(path):
        if path not in images:
            file = (source / path).resolve()
            require(file.suffix.lower() == ".png" and file.is_relative_to(source), "Unexpected PNG path")
            if hashes is not None:
                require(hashes[path] == digest(file), f"Source image changed: {file}")
            url = quote(Path(os.path.relpath(file, output.parent)).as_posix())
            images[path] = (url, dimensions(file))
        return images[path]

    rolls = []
    for scene in rows:
        try:
            require(scene["source"] == "synthetic", "Use rendered scenes")
            if deployed:
                require(scene["split"] == "test", "Wrong Studio split")
            path, shape = image(scene["file"])
            empty, empty_shape = image(scene["empty_file"])
            require(shape == empty_shape == [scene["width"], scene["height"]], "Image sizes differ")
            pair = {}
            for version in VERSIONS:
                raw = read(folder / version / name / (key(scene) + ".json"))
                require([raw["width"], raw["height"]] == shape, "Reader dimensions differ")
                require(raw.get("fixture", False) is fixture, "Mismatched fixture marker")
                pair[version] = raw
            rolls.append(dict(file=Path(scene["file"]).name, image=path, empty=empty, shape=shape,
                              rig=scene["rig"], **compare(scene, pair)))
        except (ValueError, KeyError, TypeError, OSError) as exc:
            raise ValueError(f"{name}/{scene['file']}: {exc}") from exc

    if hashes is not None:
        require(hashes.keys() == images.keys(), "Image manifest coverage changed")
    for version in VERSIONS:
        counts = Counter(r[version]["state"] for r in rolls)
        report = folder / version / (name + "-report.json")
        if report.exists():
            check_counts(report, rolls, version)
        print(name, version, dict(counts))
    return dict(id=name, title=TITLES.get(name, name.replace("-", " ").title()), rolls=rolls, archives=archives)


def build(folder, groups, output, *, deployed=False, fixture=False):
    require(output.suffix.lower() == ".html" and output.resolve() != TEMPLATE.resolve(), "Choose a new HTML path")
    require(not (deployed and fixture), "Fixtures are for preview only")
    data = [collection(folder, name, src, output, deployed=deployed, fixture=fixture)
            for name, src in groups.items()]
    # The camera simulation changes pixels, never the physical layout. Keep
    # the same file and scoring order when stepping between those views.
    by_name = {group["id"]: group for group in data}
    for a, b in (("blind", "blindcam"), ("new", "cam")):
        if a in by_name and b in by_name:
            def layouts(name):
                return {r["file"]: [i["actual"] for i in r["items"] if "actual" in i]
                        for r in by_name[name]["rolls"]}
            require(layouts(a) == layouts(b), "Camera manifest has different truth labels")
            by_name[a]["paired"] = b
            by_name[b]["paired"] = a
    if deployed:
        require(len({(g["archives"]["before"], g["archives"]["after"]) for g in data}) == 1,
                "Use the same two ZIPs for every study")
    payload = json.dumps(dict(groups=data, fixture=fixture), separators=(",", ":"), allow_nan=False)
    template = TEMPLATE.read_text(encoding="utf8")
    require(template.count("/*DATA*/{}") == 1, "Broken HTML placeholder")
    output.write_text(template.replace("/*DATA*/{}", payload.replace("<", r"\u003c")), encoding="utf8")
    print("Gallery", output)
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="Parent of the before and after replay folders")
    parser.add_argument("--set", action="append", metavar="NAME=FOLDER", dest="sets",
                        help="Use a custom named scene folder instead of the reserved studies")
    parser.add_argument("--output", type=Path, help="Destination page in an existing directory")
    args = parser.parse_args()
    if args.sets:
        groups = {}
        for item in args.sets:
            name, sep, path = item.partition("=")
            if not (sep and name and path) or name in groups:
                parser.error("Each --set must be a unique NAME=FOLDER")
            groups[name] = Path(path)
        default = "studio-preview.html"
    else:
        groups = {name: RENDER / DATA[name] for name in DEFAULTS}
        default = "studio-results.html"
    build(args.folder, groups, args.output or RENDER / default, deployed=not args.sets)


if __name__ == "__main__":
    main()
