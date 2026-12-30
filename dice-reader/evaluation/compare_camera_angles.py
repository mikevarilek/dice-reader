"""Post-freeze test of the same 24 synthetic rolls at three camera inclinations.

Use Windows, from dice-reader. All files must be present before the first read.
"""
from collections import Counter
import argparse
import json
from pathlib import Path

from evaluate_checkpoint import DATA, LAB, ROOT
from replay_releases import key, load, require, run, classify

ANGLES = ("00","15","30")
PACKAGE = ROOT/"out/releases/DiceReader-Studio-win-x64.zip"
OUT = LAB/"angle"


def signature(row):
    common = {k:row[k] for k in ("pair_id","lighting","render_seed","rig","width","height","expected_count")}
    same = ("dice_type","style","value","text","center","rotation","radius","yaw","font")
    return dict(**common,dice=[{k:d[k] for k in same} for d in row["dice"]])


def inputs():
    views = {}
    expected = {(f"d{s}",n) for s in (4,6,8,10,12,20) for n in range(1,s+1)}
    for angle in ANGLES:
        group = "tilt"+angle
        DATA[group] = "studio-angle/"+angle
        src,rows = load(group)
        require(len(rows)==25 and len({r["pair_id"] for r in rows})==25, "Incomplete angle batch")
        require(sum(not r["dice"] for r in rows)==1, "Empty reference count")
        require(all(r["split"]=="demo" and int(r["angle_degrees"])==int(angle) and
                    (not r["dice"] or sorted(d["dice_type"] for d in r["dice"])==sorted(set(t for t,v in expected)))
                    for r in rows), "Unexpected labels or camera angle")
        require({(d["dice_type"],d["value"]) for r in rows for d in r["dice"]}==expected,"Missing score")
        if angle!=ANGLES[0]:
            for a,b in zip(views[ANGLES[0]],rows):
                require(signature(a)==signature(b), "Changed source roll "+str(b["pair_id"]))
        views[angle] = rows
    return views


def collect(views):
    records = []
    for index,row in enumerate(views["00"]):
        if not row["dice"]:
            continue
        shots = []
        for angle in ANGLES:
            r = views[angle][index]
            path = OUT/("tilt"+angle)/(key(r)+".json")
            raw = json.loads(path.read_text(encoding="utf-8-sig"))
            score = classify(r,raw)
            for result,die in zip(score["items"],r["dice"]):
                result["box"] = die["die_xywh"]
                result["mark"] = die["mark_xywh"]
            score.update(file=DATA["tilt"+angle]+"/"+r["file"],total=raw["total"],
                         empty=DATA["tilt"+angle]+"/"+r["empty_file"],angle=int(angle))
            shots.append(score)
        records.append(dict(id=row["pair_id"],total=sum(d["value"] for d in row["dice"]),shots=shots))
    hist = Counter(tuple(s["state"] for s in r["shots"]) for r in records)
    print("Outcomes in order 0, 15, 30 degrees",hist)
    (OUT/"comparison.json").write_text(json.dumps(records,indent=2),encoding="utf8")
    template = Path(__file__).with_suffix(".html")
    if template.exists():
        html = template.read_text(encoding="utf8")
        require(html.count("/*SCENES*/[]")==1, "Template changed")
        payload = json.dumps(records,separators=(",",":"),allow_nan=False).replace("<",r"\u003c")
        (ROOT.parent/"render-review/studio-angle.html").write_text(html.replace("/*SCENES*/[]",payload),encoding="utf8")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--verify",action="store_true")
    args = p.parse_args()
    require(Path.cwd()==ROOT,"Run in dice-reader")
    views = inputs()
    for angle in ANGLES:
        run("tilt"+angle,OUT,PACKAGE,args.verify)
    collect(views)


if __name__=="__main__":
    main()
