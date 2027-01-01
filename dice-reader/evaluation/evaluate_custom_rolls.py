"""Validate an exact Blender request and compare both real Windows packages."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

from evaluate_checkpoint import DATA, ROOT
from build_roll_gallery import build, read
from build_preview_gallery import dimensions
from replay_releases import require, run

sys.path.insert(0,str(ROOT.parent/"blender-dice"/"renderer"))
from render_custom_rolls import SIZES, parse_dice

OLD = ROOT/"out/releases/DiceReader-win-x64.zip"
NEW = ROOT/"out/releases/DiceReader-Studio-win-x64.zip"


def expected_labels(request):
    requested = parse_dice(request["expression"])
    labels = request["dice"]
    require(len(requested)==len(labels), "Wrong number of dice in request")
    result = Counter()
    for (sides,value),d in zip(requested,labels):
        require(sides==d["sides"] and 1<=d["value"]<=sides, "Illegal score")
        require(value is None or d["value"]==value, "Fixed score changed")
        text = "0" if sides==d["value"]==10 else str(d["value"])
        require(text==d["text"], "Incorrect printed d10 or numeral")
        result[f"d{sides}",d["value"],d["style"],text]+=1
    require(request["total"]==sum(d["value"] for d in labels),"Incorrect true total")
    return result


def verify_inputs(folder):
    config = read(folder/"settings.json")
    require(config["split"]=="demo" and config["group"]=="custom","Use only render_custom_rolls.py demo batches")
    profile = config["request"]
    batch = sha256(json.dumps(profile,sort_keys=True).encode("utf8")).hexdigest()[:12]
    require(batch==config["batch"] and profile["seed"]==config["seed"], "Inconsistent request")
    rows = list(map(json.loads,(folder/"scenes.jsonl").read_text(encoding="utf8").splitlines()))
    require(len(rows)==config["frames"]==len(profile["requested"])+1==config["trays"]+1, "Incomplete batch")
    empty = rows[0]
    require(empty["file"]==f"trays/{batch}_empty.png" and empty["dice"]==[],"Expected empty plate first")
    for i,r in enumerate(rows):
        require(r["group"]=="custom" and r["split"]=="demo" and r["source"]=="synthetic",
                "Unexpected source")
        require(r["expected_count"]==len(r["dice"]) and r["empty_file"]==empty["file"],
                "Wrong count or reference")
        for k in ("camera_projection","lighting","lens","exposure","camera_position","rig"):
            require(r[k]==empty[k],"Reference and roll changed "+k)
        for name in ("file","mask"):
            target = (folder/r[name]).resolve()
            require(target.is_relative_to(folder) and target.suffix.lower()==".png" and
                    dimensions(target)==[r["width"],r["height"]]==list(SIZES[profile["resolution"]]),
                    "Invalid PNG or dimensions")
        if i:
            ref = profile["requested"][i-1]
            require(ref["index"]==i-1 and r["file"]==f"trays/{batch}_roll_{i-1:04d}.png","Unexpected file")
            actual = Counter((d["dice_type"],d["value"],d["style"],d["text"]) for d in r["dice"])
            require(actual==expected_labels(ref),"Request and rendering disagree")
            require({d["mask_id"] for d in r["dice"]}==set(range(1,len(r["dice"])+1)),"Missing mask IDs")
    return batch


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("batch",type=Path)
    p.add_argument("--verify",action="store_true",help="Only check existing results and rebuild the viewer")
    p.add_argument("--labels",action="store_true",help="Check only the supplied scene files")
    args=p.parse_args()
    require(Path.cwd()==ROOT,"Run in dice-reader")
    src = args.batch.resolve()
    batch = verify_inputs(src)
    print("Verified custom request",batch,flush=True)
    if args.labels:
        return
    DATA["custom"] = src
    dest=src/"windows"
    for version,archive in (("before",OLD),("after",NEW)):
        run("custom",dest/version,archive,args.verify)
    build(dest,{"custom":src},src/"readings.html")


if __name__=="__main__":
    main()
