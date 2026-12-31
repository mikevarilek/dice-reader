"""Fine-tune experimental readers, verify Windows ML, and replay paired development rolls."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys

from capture_loop import export, resolve
from trial_split import plan
from review_captures import require, read_json
from review_jobs import DATA, REPO, save_json
from webcam_profiles import MIX, SEED
from review_labels import valid_name
from trial_inputs import approved_frames, matched_batches

PROJECT = REPO/"dice-reader"
OUT = PROJECT/"out"
sys.path.insert(0, str(PROJECT/"evaluation"))
import compare_capture as replay


def train_options(cache, steps, focus, seed_offset=0, extra=()):
    """Fixed-budget experiments. Selection never looks at the comparison scores."""
    positives = (cache/"photos").is_dir()
    negatives = (cache/"no-die").is_dir()
    common = ["--paired-sampling", "--dataset", str(OUT/"cache/poly/train"), "--robust", "--steps", str(steps),
              "--report", str(steps), "--batch", "32", "--lr", ".00010", "--glyph-ratio", "0"]
    if extra:
        common.extend(["--extra", *map(str,extra)])
    if focus:
        common.append("--focus-errors")
    photos = ["--photos", str(cache/"photos"), "--holdout", "all", "--photo-ratio", ".125"] if positives else []
    rejects = ["--extra-negative", str(cache/"no-die"), "--negative-ratio", ".125"] if negatives else []
    require(positives or negatives, "No patches available")
    recipes = {"shape": common + ["--deep", "--seed", "4004"] + photos + rejects}
    if positives:
        recipes["token"] = common + ["--seed", "3086"] + photos
    if negatives:
        recipes["guard"] = common + ["--deep", "--seed", "54812"] + rejects
    for options in recipes.values():
        k = options.index("--seed")+1
        options[k] = str(int(options[k])+seed_offset)
    return recipes


def train_detector(models, installed, frames, batches, steps, seed):
    from train_locator import train
    start = OUT/"checkpoints/locator/prints/step-4800.npz"
    folder = models/"detector"
    args = argparse.Namespace(out=folder,session=[],prints=4,near=False,seed=seed,start=start,steps=steps)
    require(replay.digest(start.with_suffix(".onnx"))==installed["locator.onnx"],
            "Installed detector differs from the selected checkpoint")
    train(args, matched=[Path(b["folder"]) for b in batches], approved=frames,
          installed=replay.INSTALLED/"locator.onnx")
    checkpoint = folder/f"step-{steps}.npz"
    parity = subprocess.run([sys.executable,"-B",PROJECT/"evaluation/check_locator.py",checkpoint,
                             REPO/frames[0]["file"]],check=True,capture_output=True,text=True)
    shutil.copyfile(checkpoint.with_suffix(".onnx"),models/"locator.onnx")
    return dict(recipe=read_json(folder/"recipe.json"), windows_ml=parity.stdout)


def run(root, destination, name, steps=100, focus=True, seed_offset=0, skip_corrupt=False,
        *, matched=(), locator_steps=0):
    require(valid_name(name) and steps > 0, "Choose a new trial name and a positive update count")
    require(locator_steps>=0 and (not matched or locator_steps), "Matched trials need positive --locator-steps")
    cache = destination/"cache/trials"/name
    models = destination/"checkpoints/trials"/name
    results = destination/"evaluations/trials"/name
    require(not any(path.exists() for path in (cache,models,results)), "Choose a new trial name")
    links = {}
    records, _ = resolve(root,skip_corrupt,links=links)
    require(any(record[4] for record in records.values()), "Approve training rolls before starting a trial")
    split_hash = replay.digest(root/"splits.json")
    training, comparison = plan(records, links, read_json(root/"splits.json"))
    require(replay.RUNNER.is_file(), "Build Capture to produce its Windows ML checker")
    batches = matched_batches(root,training,matched)
    require(steps>len(batches),"Allow at least one update per synthetic source, including the original dataset")
    frames = approved_frames(training) if locator_steps else []
    export(root, cache,skip_corrupt,records=training,allow_trays=bool(locator_steps))
    manifest = cache/"assisted.json"
    if comparison:
        comparison["policy_sha256"] = split_hash
        save_json(cache/"comparison.json", comparison)
        print("Automatic comparison", len(comparison["comparison_sessions"]), "sessions,",
              len(comparison["frames"]), "first photos")
    del records, links
    require(replay.digest(root/"splits.json")==split_hash, "Split policy changed during export")
    split_hash = replay.split_digest(root,manifest)
    replay.select(root,manifest,skip_corrupt)  # Refuse missing or overlapping evaluation data before training.
    extra = []
    for i,batch in enumerate(batches):
        from poly_data import pack
        path = cache/f"matched-{i}"
        pack(Path(batch["folder"]),path,"train")
        batch["packed"] = {key:replay.digest(path/key) for key in ("rgb.npy","targets.npy","index.json")}
        extra.append(path)
    has_patches = (cache/"photos").is_dir() or (cache/"no-die").is_dir()
    recipes = train_options(cache,steps,focus,seed_offset,extra) if has_patches else {}
    catalog = read_json(PROJECT/"learning/studio_weights.json")
    installed = replay.model_hashes(replay.INSTALLED)
    record = dict(name=name, updates=steps, focus_errors=focus, installed=installed,
                  webcam=dict(mix=MIX, seed=SEED),
                  training_manifest_sha256=replay.digest(manifest), splits_sha256=split_hash,
                  synthetic_index_sha256=replay.digest(OUT/"cache/poly/train/index.json"), runs={})
    models.mkdir(parents=True,exist_ok=False)
    if locator_steps:
        record["matched"] = batches
        record["detector"] = train_detector(models,installed,frames,batches,locator_steps,174720+seed_offset)
    else:
        shutil.copyfile(replay.INSTALLED/"locator.onnx", models/"locator.onnx")
    for key, stem in catalog.items():
        if key not in recipes:
            shutil.copyfile(replay.INSTALLED/(key+".onnx"), models/(key+".onnx"))
            continue
        start = OUT/"checkpoints/studio"/stem
        require(replay.digest(start.with_suffix(".onnx")) == installed[key+".onnx"],
                f"Installed {key} differs from the checkpoint export")
        kind = "shape" if key == "guard" else key
        args = [sys.executable, "-B", str(PROJECT/"learning/train_mixed.py"), kind, str(models/key),
                "--start", str(start.with_suffix(".npz")), "--verify-start", str(replay.INSTALLED/(key+".onnx")), *recipes[key]]
        if skip_corrupt:
            args.append("--skip-corrupt")
        record["runs"][key] = dict(command=args, start_sha256=replay.digest(start.with_suffix(".npz")))
        print("Training experimental", key, flush=True)
        with (models/(key+".log")).open("x", encoding="utf8") as log:
            subprocess.run(args, check=True, cwd=PROJECT, stdout=log, stderr=subprocess.STDOUT,
                           env=dict(os.environ,OPENBLAS_NUM_THREADS="1"))
    if recipes:
        parity = subprocess.run([replay.RUNNER, "--check-models", *[models/(k+".onnx") for k in recipes]],
                                check=True, cwd=PROJECT, capture_output=True, timeout=120)
        record["windows_ml"] = parity.stdout.decode(errors="replace")
        require(record["windows_ml"].count("max logit error") == len(recipes), "Rebuild the Capture checker")
    if locator_steps:
        current_links = {}
        current,_ = resolve(root,skip_corrupt,links=current_links)
        current,_ = plan(current,current_links,read_json(root/"splits.json"))
        require(approved_frames(current)==frames and matched_batches(root,current,matched)==
                [{k:v for k,v in batch.items() if k!="packed"} for batch in batches],
                "Training approvals or synthetic sources changed during training")
    record["candidate"] = replay.model_hashes(models)
    save_json(models/"trial.json", record)
    require(replay.split_digest(root,manifest)==split_hash and replay.digest(manifest)==record["training_manifest_sha256"]
            and replay.model_hashes(replay.INSTALLED)==installed, "Inputs changed during training")
    report = replay.compare(root, models, manifest, results,skip_corrupt)
    for role in replay.ROLES:
        c = report[role]["counts"]
        print(f'{role}: {c["exact"]}/{c["readable_rolls"]} exact rolls, '
              f'{c["empty_sent"]}/{c["empty"]} empty trays with a total')
    print(results/"index.html")
    return report


def paired_trials(root,destination,name,steps,pairs,seed_offset=0,skip_corrupt=False):
    """Repeat the same training/comparison cohorts across weighted and control runs."""
    require(valid_name(name) and len(name)<=30 and pairs>=2, "Use a short trial name and at least two pairs")
    target=destination/"evaluations/trials"/name
    require(not target.exists(),"Choose a new trial name")
    target.mkdir(parents=True,exist_ok=False)
    expected=None
    rows=[]
    scores=[]
    for offset in range(seed_offset,seed_offset+pairs):
        for focus,arm in [(False,"uniform"),(True,"weighted")]:
            trial=f"{name}-{offset}-{arm}"
            report=run(root,destination,trial,steps,focus,offset,skip_corrupt)
            provenance=report["provenance"]
            cohort=([r["hashes"] for r in report["frames"]],provenance["training_manifest_sha256"],
                    provenance["installed"],provenance["splits_sha256"],provenance["runner_sha256"])
            if expected is None:
                expected=cohort
            require(expected==cohort,"The readers, labels, rolls or split changed across trials")
            candidate=report["candidate"]
            scores.append(dict(name=trial,seed_offset=offset,arm=arm,counts=candidate["counts"],
                               by_type=candidate["by_type"]))
            c=candidate["counts"]
            rows.append(f'<tr><td><a href="../{trial}/index.html">{trial}</a></td>'
                        f'<td>{c["exact"]}/{c["readable_rolls"]}</td><td>{c["wrong_roll"]}</td>'
                        f'<td>{c["withheld"]}</td><td>{c["missed"]}</td><td>{c["extra"]}</td>'
                        f'<td>{c["empty_sent"]}/{c["empty"]}</td></tr>')
    save_json(target/"pairs.json",scores)
    (target/"index.html").write_text("""<!doctype html><html lang="en"><meta charset="utf-8">
        <title>Sampling comparison</title><style>body{max-width:960px;margin:40px auto;padding:0 3%;
        font:16px/1.5 system-ui;color:#173740}td,th{padding:9px;text-align:left}
        tr:nth-child(even){background:#e8f5f3}a{color:#006353}</style>
        <h1>Does repeating difficult examples help?</h1>
        <p>Each pair uses the same seed, class mix and camera transformations.
        All runs reuse the same development rolls. Compare within each pair.</p>
        <table><tr><th>Trial</th><th>Exact rolls</th><th>Wrong rolls</th><th>Withheld</th>
        <th>Missed dice</th><th>Extra boxes</th><th>False empty-tray totals</th></tr>"""
        +"".join(rows)+'</table><p><a href="pairs.json">Counts by die type and error</a></p></html>',encoding="utf8")
    print(target/"index.html")
    return scores


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name")
    parser.add_argument("--steps", type=int, default=100)
    parser.add_argument("--locator-steps", type=int, default=0, help="Also adapt the detector to approved full trays")
    parser.add_argument("--matched", nargs=2, type=Path, action="append", default=[], metavar=("PROFILE","BATCH"),
                        help="Include a reviewed matching profile and its fresh training crops and trays. Repeat per die.")
    parser.add_argument("--seed-offset",type=int,default=0,help="Repeat both comparison arms with the same seed offset")
    parser.add_argument("--skip-corrupt",action="store_true",help="Exclude damaged training records with warnings")
    parser.add_argument("--pairs",type=int,help="Compare weighted and uniform trials across this many seeds")
    parser.add_argument("--uniform", action="store_true", help="Use the original sampler as a control")
    args = parser.parse_args()
    try:
        require(args.seed_offset>=0,"Seed offset must be nonnegative")
        if args.pairs is not None:
            require(not args.matched and not args.locator_steps,"Use a single trial for detector changes")
            require(not args.uniform,"--pairs already includes uniform controls")
            paired_trials(DATA,OUT,args.name,args.steps,args.pairs,args.seed_offset,args.skip_corrupt)
        else:
            run(DATA, OUT, args.name, args.steps, not args.uniform,args.seed_offset,args.skip_corrupt,
                matched=args.matched,locator_steps=args.locator_steps)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as err:
        parser.error(str(err))
