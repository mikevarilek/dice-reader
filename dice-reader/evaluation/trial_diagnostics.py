"""Isolate detector, reading and reference effects on exactly the same development exposures."""
from pathlib import Path
from tempfile import TemporaryDirectory
import shutil

import compare_capture as replay
import trial_changes
from model_files import INSTALLED
from review_jobs import save_json
from review_captures import require, read_json
from trial_lineage import verify_trial


def prior_inputs(root,models,manifest,previous):
    prior=read_json(previous)
    trial=previous.parent.name
    old=models.parent/trial
    old_manifest=manifest.parents[1]/trial/manifest.name
    rec=verify_trial(root,old,old_manifest)
    require(prior["cohort"]=="development" and not prior["provenance"].get("webcam_profile") and
            prior["provenance"]["candidate"]==rec["candidate"] and
            prior["provenance"]["training_manifest_sha256"]==rec["training_manifest_sha256"],
            "Previous native development candidate is unavailable or changed")
    return old,old_manifest


def diagnose(root,models,manifest,results,benchmark,report,previous=None):
    require(report["cohort"]=="development","Diagnostics use development rolls only")
    baseline=report["provenance"]
    runs={"both":report}
    for arm in ("detector","readers","without-reference"):
        with TemporaryDirectory() as temp:
            folder=Path(temp)
            for name in baseline["candidate"]:
                changed=arm=="without-reference" or (name=="locator.onnx")==(arm=="detector")
                shutil.copyfile((models if changed else INSTALLED)/name,folder/name)
            result=replay.compare(root,folder,manifest,results/arm,benchmark=benchmark,
                                  without_reference=arm=="without-reference")
            require(result["provenance"]["installed"]==baseline["installed"] and
                    result["provenance"]["runner_sha256"]==baseline["runner_sha256"],"Diagnostic baseline changed")
            runs[arm]=result
    if previous:
        old,old_manifest=prior_inputs(root,models,manifest,previous)
        runs["previous"]=replay.compare(root,old,old_manifest,results/"previous",benchmark=benchmark)
        trial_changes.write(results/"previous/report.json",previous)
        (results/"paired.html").write_text(trial_changes.render(report,runs["previous"])+"</html>",encoding="utf8")
    trial_changes.write(results/"report.json",previous)
    table={"installed":report["installed"]["counts"]}
    for key,run in runs.items():
        table[key]=run["candidate"]["counts"]
    table["installed without reference"]=runs["without-reference"]["installed"]["counts"]
    save_json(results/"diagnostics.json",table)
    rec=read_json(models/"trial.json")
    html=['<h2>Which change helped?</h2><p>Development rolls used for selection. '
          '<a href="changes.html">Accuracy by group and changes in the photos</a></p>'
          '<table><tr><th>Configuration</th><th>Exact / readable</th><th>Wrong rolls</th>'
          '<th>Missed</th><th>Extra</th><th>False totals / empty</th></tr>']
    if previous:
        html.insert(0,'<p><a href="paired.html">Previous and new candidate on today’s rolls</a></p>')
    for name,c in table.items():
        label=f'<a href="{name}/index.html">{name}</a>' if name in runs and name!="both" else name
        html.append(f'<tr><td>{label}</td><td>{c["exact"]}/{c["readable_rolls"]}</td><td>{c["wrong_roll"]}</td>'
                    f'<td>{c["missed"]}</td><td>{c["extra"]}</td><td>{c["empty_sent"]}/{c["empty"]}</td></tr>')
    html.append(f'</table><h2>Selected epoch {rec["selected"]}</h2><p>One incorrect or unsafe total costs two exact rolls. '
                'Ties favor fewer unsafe rolls, fewer misses and extras, then more correct dice.</p>')
    for item in rec["history"]:
        html.append(f'<p>Epoch {item["epoch"]} scored {item["score"][0]}. '+", ".join(
            f'{key} covered {row["examples"]} examples ({row["real"]} camera) in {row["updates"]} updates'
            for key,row in item["coverage"].items())+".</p>")
    file=results/"index.html"
    file.write_text(file.read_text(encoding="utf8").replace("</html>","".join(html)+"</html>"),encoding="utf8")
