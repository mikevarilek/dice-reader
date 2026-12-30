"""Run a fresh copy of the Windows ZIP on each held-out tray. No Python ML dependencies."""
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SOURCES = {"test":"test", "analogue":"analogue", "standard":"neighbors-standard",
           "reflected":"neighbors-reflected", "scrambled":"neighbors-scrambled",
           "challenge":"challenge/test"}


def read_csv(path):
    with path.open(encoding="utf-8-sig",newline="") as f:
        return {row["file"]:row for row in csv.DictReader(f)}


def replay(archive,output):
    output.mkdir(parents=True,exist_ok=False)
    with zipfile.ZipFile(archive) as z:
        z.extractall(output)
    exe = output / "DiceReader" / "DiceReader.exe"
    identities = {p.name:sha256(p.read_bytes()).hexdigest() for p in exe.parent.iterdir()
                  if p.suffix.lower() in (".onnx",".exe")}
    identities["zip"]=sha256(archive.read_bytes()).hexdigest()
    (output/"hashes.json").write_text(json.dumps(identities,indent=2),encoding="utf-8")
    failures=[]
    for name,source in SOURCES.items():
        folder=ROOT.parent / "render-review" / ("poly-"+source)
        tail="challenge" if name=="challenge" else "rolls"
        expected=read_csv(ROOT / "out/evaluations/poly" / f"release-{name}-{tail}.csv")
        rows=[json.loads(line) for line in (folder/"scenes.jsonl").read_text().splitlines()]
        dest=output/name
        dest.mkdir()
        n=0
        for row in rows:
            if row.get("challenge")=="empty":continue
            key=row["file"]
            ref=expected[key]
            count=row["expected_count"] if name=="challenge" else max(1,len(row["dice"]))
            target=(dest/Path(key).name).with_suffix(".json")
            cmd=[exe,"--read",folder/row["empty_file"],folder/key,str(count),target]
            proc=subprocess.run(list(map(str,cmd)),capture_output=True,cwd=output,timeout=45)
            if proc.returncode not in (0,2):
                raise RuntimeError(f"{name}/{key}: {proc.returncode} {proc.stderr[-200:]}")
            result=json.loads(target.read_text(encoding="utf-8-sig"))
            total=int(ref["total"]) if ref["total"] else None
            if (result["expected"]!=count or result["total"]!=total or
                len(result["dice"])!=int(ref["found"]) or proc.returncode!=(2 if total is None else 0)
                or (total is not None and sum(d["value"] for d in result["dice"])!=total)):
                failures.append(name+"/"+key)
            for die in result["dice"]:
                if not die["accepted"] and any(die[k] is not None for k in ("dice_type","value","text")):
                    raise ValueError("Unconfirmed symbol in CLI output")
            n+=1
        if n!=len(expected):
            raise ValueError(f"{source} did not cover all evaluated frames")
        print(name,n,"images,",len(failures),"cumulative differences",flush=True)
    if failures:
        raise ValueError(f"Package differs from reference: {failures}")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path,help="Fresh directory for extraction and JSON files")
    parser.add_argument("--archive",type=Path,default=ROOT/"out/releases/DiceReader-win-x64.zip")
    args=parser.parse_args()
    replay(args.archive.resolve(),args.output.resolve())
