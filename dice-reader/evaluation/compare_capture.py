"""Compare two mixed readers on held-out development rolls, without installing either."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from html import escape
import json
from math import ceil, isfinite
import os
from pathlib import Path
import platform
import re
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory

from PIL import Image

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT/"learning"))
import review_captures as audit
from review_captures import read_json, require
from webcam_profiles import SIZES, SEED, geometry, simulate
from capture_policy import BAD_DATA, SAFE, damaged, fingerprint, identifiers as physical_sets

INSTALLED = PROJECT/"out/capture/DiceReader"
RUNNER = PROJECT/"out/evaluations/capture/CaptureChecks.exe"
MODELS = tuple(name+".onnx" for name in read_json(PROJECT/"learning/studio_weights.json"))
ROLES = ("installed", "candidate")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def model_hashes(folder):
    return {name: digest(folder/name) for name in (*MODELS,"locator.onnx")}


def split_digest(root, manifest):
    policy = digest(root/"splits.json")
    sidecar = manifest.with_name("comparison.json")
    if not sidecar.exists():
        return policy
    return sha256((policy+digest(sidecar)).encode()).hexdigest()


def split(root, manifest, *, reserved=False):
    rules = read_json(root/"splits.json")
    sidecar = manifest.with_name("comparison.json")
    planned = None
    if sidecar.exists():
        trial = read_json(sidecar)
        require(trial["policy_sha256"] == digest(root/"splits.json") and
                not rules.get("comparison_sessions") and not rules.get("comparison_sets"),
                "Split policy changed since the automatic trial")
        planned = trial["frames"]
        require(isinstance(planned,dict) and planned, "Missing automatic comparison frames")
        for key in ("comparison_sessions", "comparison_sets"):
            rules[key] = trial[key]

    def identifiers(key):
        values = rules.get(key)
        require(type(values) is list and all(isinstance(x, str) and x.strip() for x in values),
                f"Configure {key} in splits.json")
        return {x.strip().casefold() for x in values}

    sessions, sets = identifiers("comparison_sessions"), identifiers("comparison_sets")
    require(sessions and sets, "Assign both comparison_sessions and comparison_sets")
    require(not sessions & identifiers("reserved_sessions") and not sets & identifiers("reserved_sets"),
            "Comparison overlaps a final reserved session or set")
    if reserved:
        sessions, sets = identifiers("reserved_sessions"), identifiers("reserved_sets")
        require(sessions and sets, "Reserve both sessions and physical sets before training")
        for key,held in (("training_sessions",sessions),("training_sets",sets)):
            if key in rules:
                require(not held & identifiers(key), f"Reserved test overlaps {key}")
        planned = None
    training = json.loads(manifest.read_text(encoding="utf-8-sig"))
    require(isinstance(training, list) and training, "Expected a nonempty assisted.json training manifest")
    hashes = set()
    for row in training:
        require(row["schema"] == 2 and row["session"].strip() and row["set"].strip() and row["id"]
                and re.fullmatch("[0-9a-fA-F]{64}", row["image_sha256"]), "Invalid training provenance")
        require(row["session"].strip().casefold() not in sessions and not physical_sets(row) & sets,
                "Comparison overlaps a training session or set")
        hashes.add(row["image_sha256"].lower())
    return sessions, sets, hashes, planned


def select(root, manifest,skip_corrupt=False, *, reserved=False):
    """Select by saved time before inspecting labels. A retry cannot replace an unlabeled first view."""
    sessions, sets, training, planned = split(root, manifest,reserved=reserved)
    if reserved:
        require(not skip_corrupt, "Resolve damaged records before final scoring")
        development,_ = select(root,manifest)
        training.update(h for row in development for k,h in row["hashes"].items() if k.endswith(".png"))
    captures = root.resolve()/"captures"
    folders = {d.name.casefold(): d for d in captures.iterdir() if d.name.casefold() in sessions}
    require(folders.keys() == sessions, "Missing comparison session")
    skipped, seen, selected = Counter(), set(), []
    for session in sorted(folders.values()):
        require(SAFE.fullmatch(session.name) and session.resolve() == session, "Invalid session folder")
        first = {}
        for file in sorted(session.glob("*/prediction.json")):
            require(file.resolve() == file, "Linked prediction file")
            try:
                p = read_json(file)
                require(p["session"] == session.name and p["frame_id"] == file.parent.name
                        and SAFE.fullmatch(p["frame_id"]) and SAFE.fullmatch(p["roll_id"]), "Mismatched IDs")
                stamp = re.fullmatch(r"/Date\((\d+)\)/", p["time"])
                require(stamp, "Invalid timestamp")
            except BAD_DATA as exc:
                damaged(file.parent,exc,skip_corrupt)
                skipped["damaged record"] += 1
                continue
            item = (int(stamp[1]), file, p)
            if p["roll_id"] in first:
                skipped["repeated frame"] += 1
                item = min(item, first[p["roll_id"]])
            first[p["roll_id"]] = item
        for time, file, p in sorted(first.values()):
            label = file.with_name("annotation.json")
            if p["synthetic"] or not p.get("camera") or p.get("manual_boxes") or not label.is_file():
                skipped["not a labeled camera frame"] += 1
                continue
            allowed = ("pool","reserved") if reserved else ("pool","comparison")
            if p.get("collection", "comparison") not in allowed:
                skipped["outside declared comparison group"] += 1
                continue
            require(label.resolve() == label, "Linked annotation file")
            try:
                a = read_json(label)
                name = a.get("set", "").strip()
                if reserved:
                    require(physical_sets(p)<=sets and
                            all(s.strip().casefold() in sets for s in p.get("session_sets",[])),
                            "Reserved session mentions a different physical set")
                if planned is not None:
                    entry = planned.get(session.name.casefold()+"/"+p["roll_id"])
                    if entry is None:
                        skipped["outside trial selection"] += 1
                        continue
                    require(p.get("collection")=="pool" and fingerprint(file.parent)==entry["digest"],
                            "The first photo or its label changed since the trial split")
                    name = name or entry["set"]
                if a.get("assisted") or a.get("synthetic") or name.casefold() not in sets or not physical_sets(a)<=sets:
                    skipped["outside comparison sets or assisted"] += 1
                    continue
                frame, empty = file.with_name("frame.png"), file.with_name("empty.png")
                require(frame.resolve() == frame and empty.resolve() == empty, "Linked image file")
                audit.check(p, a, p["width"], p["height"], allow_unscored=True)
                if not a.get("complete", True):
                    skipped["incomplete first label"] += 1
                    continue
                hashes = {x.name:digest(x) for x in (file, label, frame, empty) if x.is_file()}
            except BAD_DATA as exc:
                damaged(file.parent,exc,skip_corrupt)
                skipped["damaged record"] += 1
                continue
            require(not set(hashes.values()) & training, "Comparison image overlaps training data")
            require(hashes["frame.png"] not in seen, "Duplicate image under different comparison roll IDs")
            seen.add(hashes["frame.png"])
            try:
                for image in [frame] + ([empty] if empty.is_file() else []):
                    with Image.open(image) as im:
                        require(im.format == "PNG" and im.size == (p["width"], p["height"]), "Wrong image dimensions")
                        im.verify()
            except BAD_DATA as exc:
                damaged(file.parent,exc,skip_corrupt)
                skipped["damaged record"] += 1
                continue
            selected.append(dict(session=p["session"], frame_id=p["frame_id"], roll_id=p["roll_id"],
                                 time_ms=time, set=name, reference=audit.tag(p,a)[4],
                                 hashes=hashes, truth=a, width=p["width"], height=p["height"], sensor=geometry(p),
                                 camera=p["camera"], camera_fps=p.get("camera_fps"), format=p.get("format")))
    if planned is not None:
        require(len(selected)==len(planned), "Incomplete automatic comparison. Check the frozen first frames")
    require(selected, "No eligible first frames with original comparison labels")
    return selected, skipped


def replay_input(folder, row, scratch, index, profile):
    paths = dict(frame=str(folder/"frame.png"), empty=None)
    if "empty.png" in row["hashes"]:
        paths["empty"] = str(folder/"empty.png")
    if profile is not None:
        roll = row["session"]+"/"+row["roll_id"]
        for key, source in paths.items():
            if source is None:
                continue
            with Image.open(source) as original:
                view, settings = simulate(original.convert("RGB"), row["sensor"], roll,
                                          profile, restore=False, reference=key=="empty")
            if key=="frame":
                row["simulation"] = dict(settings, profile=profile, seed=SEED)
            path = scratch/f"{index}-{key}.png"
            view.save(path, compress_level=1)
            paths[key] = str(path)
    return dict(index=index, **paths)


def restore_coordinates(row, pair):
    """Map both readers' results to the original, unmodified label coordinates."""
    w,h = row["simulation"]["size"]
    sx,sy = row["width"]/w, row["height"]/h
    for role in ROLES:
        for d in pair[role]["predictions"]:
            x,y,width,height = d["box"]
            left,top = round(x*sx), round(y*sy)
            d["box"] = [left,top,round((x+width)*sx)-left,round((y+height)*sy)-top]
            if d.get("evidence") is not None:
                d["evidence"]["X"] *= sx
                d["evidence"]["Y"] *= sy
                d["evidence"]["Span"] *= max(sx,sy)


def replay(root, candidate, selected, profile=None):
    with TemporaryDirectory(prefix="capture-pair-") as scratch:
        source, result = Path(scratch)/"input.jsonl", Path(scratch)/"output.jsonl"
        with source.open("x", encoding="utf8") as f:
            for i, row in enumerate(selected):
                folder = root/row.get("stage","captures")/row["session"]/row["frame_id"]
                item = replay_input(folder,row,Path(scratch),i,profile)
                print(json.dumps(item),file=f)
        subprocess.run([RUNNER, "--replay", INSTALLED, candidate, source, result], cwd=PROJECT,
                       check=True, stdout=subprocess.DEVNULL, timeout=120+60*len(selected))
        pairs = [json.loads(line) for line in result.read_text(encoding="utf8").splitlines()]
        if profile is not None:
            for row, pair in zip(selected, pairs, strict=True):
                restore_coordinates(row,pair)
        return pairs


def summarize(selected, results):
    require(len(selected) == len(results), "Replay is incomplete")
    summary = {}
    for role in ROLES:
        totals = Counter({key:0 for key in ("dice predictions accepted missed extra accepted_extra "
                          "accepted_unreadable right wrong raw_joint readable readable_matched type_correct "
                          "readable_type_correct readable_rolls exact withheld wrong_roll unreadable_sent "
                          "unreadable_rolls empty empty_with_boxes empty_sent").split()})
        by_type, by_reference, times = {}, defaultdict(Counter), []
        for i, (row, pair) in enumerate(zip(selected, results)):
            require(pair["index"] == i, "Mismatched replay order")
            result = pair[role]
            require(isfinite(result["latency_ms"]) and result["latency_ms"] >= 0, "Invalid latency")
            times.append(result["latency_ms"])
            # This replay supplies no count. Never reuse the historical reader's count or predictions.
            reading = dict(result, source="AUTO    /    replay", camera="replay", synthetic=False,
                           expected=max(1,len(result["predictions"])))
            counts = audit.compare(reading, row["truth"], by_type)
            require(not counts["inconsistent"], "Inconsistent displayed total")
            counts["accepted_errors"] = counts["wrong"]+counts["accepted_extra"]+counts["accepted_unreadable"]
            counts["abstentions"] = counts["readable_matched"]-counts["right"]-counts["wrong"]
            counts["totals_sent"] = int(result["total"] is not None)
            row[role] = dict(result, counts=counts,
                             matches=audit.match(row["truth"]["dice"], result["predictions"]))
            totals.update(counts)
            by_reference[row["reference"]].update(counts)
        summary[role] = dict(counts=totals, by_type=by_type, by_reference=by_reference,
                             latency_ms=dict(median=median(times), p95=sorted(times)[ceil(.95*len(times))-1],
                                             observations=len(times)))
    return summary


def outcome(counts):
    for field, label in (("exact","Exact"), ("wrong_roll","Wrong roll"), ("withheld","Withheld"),
                         ("empty_sent","False total"), ("empty","Empty tray"),
                         ("unreadable_sent","Total on unreadable roll")):
        if counts.get(field):
            return label
    return "Unreadable"


def roll_detail(row, root, folder):
    frame = root/row.get("stage","captures")/row["session"]/row["frame_id"]/"frame.png"
    photo = escape(Path(os.path.relpath(frame,folder)).as_posix())
    title = escape(row["set"]+" / "+row["roll_id"])
    results = [row[role] for role in ROLES]
    before, after = [outcome(r["counts"]) for r in results]
    html = [f'<details><summary>{title} &middot; {before} &rarr; {after}</summary>',
            f'<p>Session {escape(row["session"])} &middot; {escape(row["reference"])} labels</p>',
            f'<a href="{photo}"><img loading="lazy" src="{photo}" alt="Original comparison roll"></a>',
            '<table><tr><th>Label</th><th>Installed</th><th>Candidate</th></tr>']

    def prediction(item):
        if item is None:
            return "Missed"
        status = "" if item["Accepted"] else " (withheld)"
        return escape(f'd{item["Sides"]} = {item["Guess"]}{status}')

    def line(label, values):
        html.append(f'<tr><td>{label}</td><td>{values[0]}</td><td>{values[1]}</td></tr>')

    for i, die in enumerate(row["truth"]["dice"]):
        label = escape(die["dice_type"]+" = "+(str(die["value"]) if die["readable"] else "?"))
        line(label, [prediction(r["predictions"][r["matches"][i]]) if i in r["matches"] else "Missed"
                     for r in results])
    line("Extra boxes", ["<br>".join(prediction(p) for j,p in enumerate(r["predictions"])
                                     if j not in r["matches"].values()) or "None" for r in results])
    line("Decision", [escape(r["decision"]) for r in results])
    html.append("</table></details>")
    return "".join(html)


def write_summary(report, root, folder):
    fields = [("Readable rolls", "readable_rolls"), ("Exact rolls", "exact"),
              ("Wrong rolls with a total", "wrong_roll"), ("Withheld rolls", "withheld"),
              ("Readable dice", "readable"), ("Accepted regions", "accepted"),
              ("Wrong accepted regions", "accepted_errors"), ("Missed dice", "missed"),
              ("Extra boxes", "extra"), ("Withheld matched dice", "abstentions"),
              ("Empty trays", "empty"), ("False totals on empty trays", "empty_sent"),
              ("Unreadable rolls", "unreadable_rolls"), ("Totals on unreadable rolls", "unreadable_sent")]
    rows = []
    for label, key in fields:
        cells = [report[role]["counts"].get(key, 0) for role in ROLES]
        rows.append(f"<tr><td>{label}</td><td>{cells[0]}</td><td>{cells[1]}</td></tr>")
    ms = [report[r]["latency_ms"]["median"] for r in ROLES]
    rows.append(f"<tr><td>Median read time (ms)</td><td>{ms[0]:.1f}</td><td>{ms[1]:.1f}</td></tr>")
    changes = []
    unchanged = []
    for row in report["frames"]:
        left, right = [outcome(row[r]["counts"]) for r in ROLES]
        target = unchanged if left == right else changes
        target.append(roll_detail(row,root,folder))
    skipped = ", ".join(f"{escape(k)} ({v})" for k,v in report["skipped"].items()) or "None"
    body = f"""<!DOCTYPE html><html lang="en"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1"><title>Reader comparison</title>
    <style>body{{max-width:840px;margin:40px auto;padding:0 4%;font:16px/1.5 system-ui;color:#173740}}
    td,th{{padding:8px;text-align:right}}td:first-child,th:first-child{{text-align:left}}
    table{{width:100%;border-collapse:collapse;overflow-wrap:anywhere}}img{{width:100%;border-radius:8px}}
    tr:nth-child(even){{background:#e8f5f3}}a,summary{{color:#006353}}summary{{cursor:pointer;font-weight:bold}}
    details{{border-top:1px solid #abc;padding:12px 0;overflow-wrap:anywhere}}</style>
    <h1>Same rolls, two readers</h1><p>{escape(report["protocol"])}</p>
    <table><tr><th>Measure</th><th>Installed</th><th>Candidate</th></tr>{"".join(rows)}</table>
    <p>Check misses, withheld results and wrong totals together. A version that answers less often can
    appear safer. No model has been installed.</p><p>Skipped frames &middot; {skipped}</p>
    <a href="report.json">Full predictions, timings and source hashes</a>
    <h2>Changed outcomes ({len(changes)})</h2>{"".join(changes)}
    <h2>Same outcome ({len(unchanged)})</h2>{"".join(unchanged)}</html>"""
    (folder/"index.html").write_text(body, encoding="utf8")


def compare(root, candidate, manifest, output,skip_corrupt=False,profile=None, *, reserved=False, benchmark=None, without_reference=False):
    root, candidate, manifest = root.resolve(), candidate.resolve(), manifest.resolve()
    require(not output.exists(), "Choose a fresh comparison directory")
    if reserved:
        frozen = read_json(candidate/"trial.json")
        require(profile is None and not skip_corrupt and
                frozen["training_manifest_sha256"]==digest(manifest) and
                frozen["splits_sha256"]==split_digest(root,manifest) and
                frozen["installed"]==model_hashes(INSTALLED) and frozen["candidate"]==model_hashes(candidate),
                "Final replay requires the frozen trial, original split and native views")
    import benchmarks
    role="reserved" if reserved else "comparison"
    if benchmark is None and (manifest.parent/"validation.json").exists() and not reserved:
        benchmark=Path(read_json(manifest.parent/"validation.json")["path"])
    require(benchmark,"Use a sealed benchmark")
    batch=benchmarks.load(root,benchmark,role,RUNNER,manifest)
    selected=batch["frames"]
    skipped=Counter(item[2] for item in batch["excluded"])
    if reserved:
        from epoch_training import verify_trial
        verify_trial(root,candidate,manifest)
        require(not without_reference,"Use the original reference for final scoring")
        for row in selected:
            used=root/"benchmarks/used"/(row["hashes"]["frame.png"]+".json")
            used.parent.mkdir(parents=True,exist_ok=True)
            row["first_use"]=not used.exists()
            if row["first_use"]:
                with used.open("x") as file:
                    json.dump(dict(version=benchmark.stem,candidate=frozen["candidate"],report=str(output)),file)
    if without_reference:
        for row in selected:
            row["hashes"].pop("empty.png",None)
    provenance = dict(training_manifest_sha256=digest(manifest), splits_sha256=split_digest(root,manifest),
                      runner_sha256=digest(RUNNER), installed=model_hashes(INSTALLED),
                      candidate=model_hashes(candidate), cpu=os.environ.get("PROCESSOR_IDENTIFIER",platform.processor()),
                      platform=platform.platform())
    if (candidate/"trial.json").exists():
        trial=read_json(candidate/"trial.json")
        provenance["training_exposures"]=[trial.get("approvals",{}),*[r["approvals"] for r in trial.get("ancestors",[])]]
    result = replay(root, candidate, selected, profile)
    require(digest(manifest) == provenance["training_manifest_sha256"]
            and split_digest(root,manifest) == provenance["splits_sha256"]
            and digest(RUNNER) == provenance["runner_sha256"]
            and model_hashes(candidate) == provenance["candidate"]
            and model_hashes(INSTALLED) == provenance["installed"], "Comparison inputs changed during replay")
    for row in selected:
        folder = root/row.get("stage","captures")/row["session"]/row["frame_id"]
        require(all(digest(folder/key) == value for key,value in row["hashes"].items()),
                "Comparison capture changed during replay")
    if benchmark:
        benchmarks.load(root,benchmark,role,RUNNER,manifest)
        provenance.update(benchmark=benchmark.stem,excluded=batch["excluded"])
    label = "Reserved test" if reserved else "Development comparison"
    unit="One reviewed frame per roll" if batch.get("unit")=="roll" else "First camera frame per roll"
    if batch.get("unit")=="roll":label="Roll validation"
    report = dict(cohort="reserved" if reserved else "development",
                  protocol=f"{label}. {unit}. Automatic count, single frame, "
                  "saved empty reference when available. Excludes decode and model loading. Includes first use. "
                  "Alternating reader order. Training exclusions are relative to the supplied manifest.",
                  provenance=provenance, frames=selected, skipped=skipped, **summarize(selected,result))
    if reserved and benchmark:
        fresh=sum(row["first_use"] for row in selected)
        report["protocol"]+=f" First use {fresh}/{len(selected)}. Previously scored cases are regression checks."
    if without_reference:
        report["protocol"]=report["protocol"].replace("saved empty reference when available","reference disabled")
    if profile is not None:
        report["protocol"] += (f" Simulated {profile} profile, capped at source resolution. "
                               "Photos and coordinates shown are the originals. These are paired views of the same rolls.")
        report["provenance"]["webcam_profile"] = profile
    output.mkdir(parents=True,exist_ok=False)
    with (output/"report.json").open("x",encoding="utf8") as f:
        json.dump(report,f,indent=2,allow_nan=False)
    write_summary(report,root,output)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,default=PROJECT.parent/"local-data")
    for option in ("--candidate", "--manifest", "--output"):
        parser.add_argument(option,type=Path,required=True)
    parser.add_argument("--skip-corrupt",action="store_true",help="Omit damaged camera records and count exclusions")
    parser.add_argument("--webcam-profile",choices=SIZES,help="Replay paired, reduced camera views instead of native images")
    parser.add_argument("--benchmark",type=Path,required=True,help="Sealed inventory from benchmarks.py")
    parser.add_argument("--reserved",action="store_true",help="Explicit final replay of frozen trial on preassigned reserved rolls")
    args = parser.parse_args()
    try:
        report = compare(args.root,args.candidate,args.manifest,args.output,args.skip_corrupt,args.webcam_profile,
                         reserved=args.reserved,benchmark=args.benchmark)
    except (KeyError,ValueError,TypeError,OSError,subprocess.SubprocessError) as exc:
        parser.error(str(exc))
    print(json.dumps({role:report[role] for role in ROLES},indent=2))
    print(args.output/"report.json")
