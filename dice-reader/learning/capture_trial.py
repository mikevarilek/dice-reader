"""Fine-tune experimental readers, verify Windows ML, and replay paired development rolls."""
import argparse
from pathlib import Path
import subprocess

from epoch_training import OUT, run_epochs
from review_captures import require
from capture_policy import DATA
from review_jobs import save_json
from review_labels import valid_name


def paired_trials(root,destination,name,pairs,seed_offset=0,skip_corrupt=False,**epoch_options):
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
            report=run_epochs(root,destination,trial,focus=focus,seed_offset=offset,
                              skip_corrupt=skip_corrupt,**epoch_options)
            provenance=report["provenance"]
            cohort=([r["hashes"] for r in report["frames"]],provenance["training_manifest_sha256"],
                    provenance["installed"],provenance["splits_sha256"],provenance["runner_sha256"],provenance["benchmark"])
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
        <p>Each pair uses the same seed, complete base inventory and augmentation policy.
        All runs reuse the same development rolls. Compare within each pair.</p>
        <table><tr><th>Trial</th><th>Exact rolls</th><th>Wrong rolls</th><th>Withheld</th>
        <th>Missed dice</th><th>Extra boxes</th><th>False empty-tray totals</th></tr>"""
        +"".join(rows)+'</table><p><a href="pairs.json">Counts by die type and error</a></p></html>',encoding="utf8")
    print(target/"index.html")
    return scores


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name")
    parser.add_argument("--epochs",type=int,default=5,help="Maximum complete passes over each eligible population")
    parser.add_argument("--patience",type=int,default=2,help="Stop after this many passes without a validation gain")
    parser.add_argument("--detail",type=int,choices=(480,960),default=960,help="Longest camera side for detector crops")
    parser.add_argument("--previous",type=Path,help="Prior development trial report.json to replay on the current inventory")
    parser.add_argument("--background",type=Path,action="append",default=[],help="Reviewed procedural detector batch")
    parser.add_argument("--matched", nargs=2, type=Path, action="append", default=[], metavar=("PROFILE","BATCH"),
                        help="Include a reviewed matching profile and its fresh training crops and trays. Repeat per die.")
    parser.add_argument("--seed-offset",type=int,default=0,help="Repeat both comparison arms with the same seed offset")
    parser.add_argument("--skip-corrupt",action="store_true",help="Exclude damaged training records with warnings")
    parser.add_argument("--pairs",type=int,help="Compare weighted and uniform trials across this many seeds")
    parser.add_argument("--uniform", action="store_true", help="Distribute extra real draws uniformly")
    args = parser.parse_args()
    try:
        require(args.seed_offset>=0,"Seed offset must be nonnegative")
        options=dict(epochs=args.epochs,patience=args.patience,detail=args.detail,matched=args.matched,
                     backgrounds=args.background,previous=args.previous)
        if args.pairs is not None:
            require(not args.uniform,"--pairs already includes uniform controls")
            paired_trials(DATA,OUT,args.name,args.pairs,args.seed_offset,args.skip_corrupt,**options)
        else:
            run_epochs(DATA,OUT,args.name,focus=not args.uniform,seed_offset=args.seed_offset,
                       skip_corrupt=args.skip_corrupt,**options)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as err:
        parser.error(str(err))
