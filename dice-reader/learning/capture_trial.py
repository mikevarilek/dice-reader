"""Fine-tune experimental readers, verify Windows ML, and replay paired development rolls."""
import argparse
import os
import shutil
import subprocess
import sys

from capture_loop import export, resolve
from trial_split import plan
from review_captures import require, read_json
from review_jobs import DATA, REPO, save_json
from webcam_profiles import MIX, SEED
from review_labels import valid_name

PROJECT = REPO/"dice-reader"
OUT = PROJECT/"out"
sys.path.insert(0, str(PROJECT/"evaluation"))
import compare_capture as replay


def train_options(cache, steps, focus, seed_offset=0):
    """Fixed-budget experiments. Selection never looks at the comparison scores."""
    positives = (cache/"photos").is_dir()
    negatives = (cache/"no-die").is_dir()
    common = ["--paired-sampling", "--dataset", str(OUT/"cache/poly/train"), "--robust", "--steps", str(steps),
              "--report", str(steps), "--batch", "32", "--lr", ".00010", "--glyph-ratio", "0"]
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


def run(root, destination, name, steps=100, focus=True, seed_offset=0, skip_corrupt=False):
    require(valid_name(name) and steps > 0, "Choose a new trial name and a positive update count")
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
    export(root, cache,skip_corrupt,records=training)
    manifest = cache/"assisted.json"
    if comparison:
        comparison["policy_sha256"] = split_hash
        save_json(cache/"comparison.json", comparison)
        print("Automatic comparison", len(comparison["comparison_sessions"]), "sessions,",
              len(comparison["frames"]), "first photos")
    del records, links, training
    require(replay.digest(root/"splits.json")==split_hash, "Split policy changed during export")
    split_hash = replay.split_digest(root,manifest)
    replay.select(root,manifest,skip_corrupt)  # Refuse missing or overlapping evaluation data before training.
    recipes = train_options(cache,steps,focus,seed_offset)
    catalog = read_json(PROJECT/"learning/studio_weights.json")
    installed = replay.model_hashes(replay.INSTALLED)
    record = dict(name=name, updates=steps, focus_errors=focus, installed=installed,
                  webcam=dict(mix=MIX, seed=SEED),
                  training_manifest_sha256=replay.digest(manifest), splits_sha256=split_hash,
                  synthetic_index_sha256=replay.digest(OUT/"cache/poly/train/index.json"), runs={})
    models.mkdir(parents=True,exist_ok=False)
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
    parity = subprocess.run([replay.RUNNER, "--check-models", *[models/(k+".onnx") for k in recipes]],
                            check=True, cwd=PROJECT, capture_output=True, timeout=120)
    record["windows_ml"] = parity.stdout.decode(errors="replace")
    require(record["windows_ml"].count("max logit error") == len(recipes), "Rebuild the Capture checker")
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
    parser.add_argument("--seed-offset",type=int,default=0,help="Repeat both comparison arms with the same seed offset")
    parser.add_argument("--skip-corrupt",action="store_true",help="Exclude damaged training records with warnings")
    parser.add_argument("--pairs",type=int,help="Compare weighted and uniform trials across this many seeds")
    parser.add_argument("--uniform", action="store_true", help="Use the original sampler as a control")
    args = parser.parse_args()
    try:
        require(args.seed_offset>=0,"Seed offset must be nonnegative")
        if args.pairs is not None:
            require(not args.uniform,"--pairs already includes uniform controls")
            paired_trials(DATA,OUT,args.name,args.steps,args.pairs,args.seed_offset,args.skip_corrupt)
        else:
            run(DATA, OUT, args.name, args.steps, not args.uniform,args.seed_offset,args.skip_corrupt)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as err:
        parser.error(str(err))
