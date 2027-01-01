"""Exercise Windows ML and short training runs on temporary generated inputs only."""
import argparse
import shutil
from pathlib import Path
import sys

from PIL import Image, ImageDraw, ImageFont

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT/"learning"))
from test_capture_loop import Loop
from test_review_captures import die, sample
from capture_trial import paired_trials
from compare_capture import compare, write_summary
from model_files import RUNNER
from review_decisions import approve
from review_captures import read_json
from review_jobs import save_json


def exercise(t, output=None, pairs=False, webcam_profiles=False,video=None,events=None,early_stop=False):
    # The test folder mimics camera capture records so the real selection code runs.
    # Keep these synthetic fixtures entirely separate from the camera collection.
    f=t.capture()
    im=Image.new('RGB',(160,80),'#185877')
    ImageDraw.Draw(im).text((19,20),'3',font=ImageFont.truetype('C:/Windows/Fonts/arialbd.ttf',13),fill='white',anchor='mm')
    im.save(f/'frame.png')
    if webcam_profiles:
        p = read_json(f/"prediction.json")
        p.update(sensor_wh=[3840,2160],tray_xywh=[1840,1040,160,80])
        save_json(f/"prediction.json",p)
    c,=t.queue()
    approve(t.data,[dict(id=c["id"],labels=t.labels)])
    # Only the new pooled session can be held out. The older approval stays in training.
    for name in ("mixed","mixed-empty"):
        root=t.data/"captures"/"compare"/name
        root.mkdir(parents=True)
        m=PROJECT/"out/capture/DiceReader/sample"
        shutil.copyfile(m/(name+".png"),root/"frame.png")
        labels=[]
        if name=="mixed":
            shutil.copyfile(m/"mixed-empty.png",root/"empty.png")
            for x,y,w,h,n,v in [(126,122,186,212,8,3),(186,450,233,227,4,3),(477,113,214,186,10,4),(561,416,214,223,12,7),(831,122,207,203,6,3),(865,454,242,250,20,20)]:
                labels.append(die(n=n,score=v,die_xywh=[x,y,w,h]))
        p,a=sample(frame=name,roll=name,truth=labels,reads=[],total=None)
        with Image.open(root/'frame.png') as im:
            p.update(width=im.width,height=im.height,session="compare",collection="pool")
        if webcam_profiles:
            p.update(sensor_wh=[3840,2160],tray_xywh=[1320,680,p["width"],p["height"]])
        a.update(session="compare",set="test")
        save_json(root/'prediction.json',p)
        save_json(root/'annotation.json',a)
    import benchmarks
    from epoch_training import run_epochs
    from review_labels import original_labels
    benchmarks.declare(t.data,1)
    reserved=t.data/"captures/final/one"
    reserved.mkdir(parents=True)
    # Distinct synthetic fixture, generated independently of comparison views.
    Image.new("RGB",(320,200),"#334932").save(reserved/"frame.png")
    p,a=sample("one","third",truth=[],reads=[],total=None)
    save_json(reserved/"prediction.json",dict(p,session="final",collection="pool",width=320,height=200))
    save_json(reserved/"annotation.json",dict(a,session="final",set="copper"))
    splits=t.data/"splits.json"
    save_json(splits,dict(read_json(splits),reserved_sessions=["final"],reserved_sets=["copper"]))
    benchmarks.prepare(t.data,"comparison")
    views,_=benchmarks.first_views(t.data,"comparison")
    items=[]
    for key,(_,_,_,a,_,_) in views.items():
        labels=original_labels(a)
        labels.update(surface="fixture")
        for d in labels["dice"]:
            x,y,w,h=d["box"]
            d["mark"]=[x+w//2,y+h//2,10,10]
        items.append(dict(id=key,revision=None,labels=labels))
    benchmarks.accept(t.data,dict(verify="comparison",decisions=items))
    report=run_epochs(t.data,t.root/"scratch","fixture",epochs=5 if early_stop else 1)
    trial=read_json(t.root/"scratch/checkpoints/trials/fixture/trial.json")
    if early_stop:
        print("Selection",trial["selected"],"after",len(trial["history"]),"epochs")
    assert report["candidate"]["counts"]["readable_rolls"]==1
    print(report["candidate"]["counts"])
    benchmarks.prepare(t.data,"reserved",1)
    final_id,=benchmarks.first_views(t.data,"reserved")[0]
    benchmarks.accept(t.data,dict(verify="reserved",decisions=[
        dict(id=final_id,revision=None,labels=dict(set="copper",surface="felt",dice=[],no_die=[]))]))
    sealed=benchmarks.seal(t.data,"reserved",RUNNER)
    for attempt in range(2):
        final=compare(t.data,t.root/"scratch/checkpoints/trials/fixture",
                      t.root/"scratch/cache/trials/fixture/assisted.json",t.root/f"reserved-{attempt}",
                      reserved=True,benchmark=sealed)
        assert final["frames"][0]["first_use"]==(attempt==0)
    print("First use and repeated final replay verified")
    sys.path.insert(0,str(PROJECT/"release"))
    import candidate
    from tempfile import TemporaryDirectory
    from unittest.mock import patch
    with TemporaryDirectory(dir=PROJECT/"out") as scratch:
        dest=Path(scratch)/"preview"
        models=t.root/"scratch/checkpoints/trials/fixture"
        candidate.preview(t.data,models,t.root/"scratch/cache/trials/fixture/assisted.json",dest)
        if video:
            import subprocess
            cmd=[sys.executable,"-B",PROJECT/"evaluation/replay_video.py",video]
            for arm in ("installed","preview"):
                replay_path=Path(scratch)/(arm+".jsonl")
                options=["--runner",dest/"CaptureChecks.exe","--models",dest/"DiceReader"] if arm=="preview" else []
                if events:
                    options.extend(["--events",events])
                print("Motion",arm,flush=True)
                subprocess.run([*cmd,replay_path,*options],check=True)
        import epoch_training
        from cohorts import current_training
        with patch.object(epoch_training,"INSTALLED",dest/"DiceReader"):
            records = current_training(t.data)
            revisions = epoch_training.approval_revisions(epoch_training.approved_frames(records))
            starts,ancestors=epoch_training.starting_points(t.data, records, revisions)
            assert ancestors and all(starts[k].read_bytes()==(models/(k+".npz")).read_bytes()
                                     for k in ("locator","shape","token","guard"))
        print("Packaged candidate and next training start verified")
        build=candidate.build
        sandbox=Path(scratch)/"isolated"
        old=sandbox/"capture/DiceReader"
        checker=sandbox/"checks"
        checker.mkdir(parents=True)
        shutil.copytree(build.APP,old)
        shutil.copyfile(RUNNER,checker/"CaptureChecks.exe")
        baseline=candidate.files(old)
        with patch.multiple(build,OUT=sandbox,APP=old,REPORT=checker):
            candidate.activate(dest)
            backup,=(sandbox/"capture/previous").iterdir()
            candidate.activate(backup)
            assert candidate.files(old)==baseline
        print("Restored previous reader in isolated checkout")
    print(read_json(t.root/'scratch/checkpoints/trials/fixture/trial.json')['windows_ml'])
    for model in ["installed","candidate"]:
        c = report[model]["counts"]
        if (c["readable_rolls"], c["exact"], c["accepted"], c["empty"], c["empty_sent"]) != (1,1,6,1,0):
            raise AssertionError((model,c))
    if not (t.root/"scratch/evaluations/trials/fixture/index.html").is_file():
        raise AssertionError("Missing comparison page")


    if webcam_profiles:
        # Treat the demo pair as tray selections from a 4K sensor. These
        # trials verify the path and alignment, never physical accuracy.
        scratch=t.root/"scratch"
        for profile in ("1080p","1440p"):
            paired=compare(t.data,scratch/"checkpoints/trials/fixture",
                           scratch/"cache/trials/fixture/assisted.json",
                           scratch/"evaluations/trials"/profile,profile=profile)
            if [r["roll_id"] for r in paired["frames"]]!=[r["roll_id"] for r in report["frames"]]:
                raise AssertionError("The simulated view changed the comparison split")
            for model in ("installed","candidate"):
                c=paired[model]["counts"]
                print(profile, model, {k:c[k] for k in ("exact","missed","extra","wrong_roll","withheld","empty_sent")})

    if pairs:
        scores=paired_trials(t.data,t.root/"scratch","controls",3,epochs=1)
        if len(scores)!=6:
            raise AssertionError("Missing control trials")
    if output:
        output.mkdir(parents=True, exist_ok=False)
        report["protocol"] = ("Synthetic demonstration only. Full-epoch training on generated "
                              "examples. One bundled roll with a clear reference and one empty tray. "
                              "Both readers estimate the count. No physical dice were scored.")
        for row in report["frames"]:
            row["truth"]["synthetic"] = True
            row["reference"] = "demo"
            path = output/"captures"/row["session"]/row["frame_id"]
            path.mkdir(parents=True)
            shutil.copyfile(t.data/"captures"/row["session"]/row["frame_id"]/"frame.png",path/"frame.png")
        save_json(output/"report.json",report)
        write_summary(report,output,output)
        print(output/"index.html")


def smoke_pool(t):
    """Two throws, same camera session, no set IDs. Keep the second for validation."""
    from capture_loop import refresh
    from epoch_training import run_epochs
    from roll_pool import prepare,process
    prepare(t.data)
    for i in range(2):
        name="roll"+str(i)
        folder=t.data/"incoming/session-a"/name
        folder.mkdir(parents=True)
        p,a=sample(name,name,i)
        if i:
            shutil.copyfile(PROJECT/"out/capture/DiceReader/sample/mixed.png",folder/"frame.png")
            boxes=[(126,122,186,212,8,3),(186,450,233,227,4,3),(477,113,214,186,10,4),
                   (561,416,214,223,12,7),(831,122,207,203,6,3),(865,454,242,250,20,20)]
            p,a=sample(name,name,i,truth=[die(n=n,score=v,die_xywh=[x,y,w,h]) for x,y,w,h,n,v in boxes],
                       reads=[],total=None)
            with Image.open(folder/"frame.png") as im:
                p.update(width=im.width,height=im.height)
        else:
            Image.new("RGB",(160,80),"#185877").save(folder/"frame.png")
        save_json(folder/"prediction.json",dict(p,collection="pool"))
        save_json(folder/"annotation.json",dict(a,set=""))
        process(t.data)
        card=next(c for c in refresh(t.data) if c["frame"]==name)
        labels=card["labels"]
        for d in labels["dice"]:
            x,y,w,h=d["box"]
            d["mark"]=[x+w//2,y+h//2,10,10]
        if not i:
            labels["no_die"]=[[70,8,30,30]]
        approve(t.data,[dict(id=card["id"],labels=labels)])
        process(t.data)
    report=run_epochs(t.data,t.root/"scratch","pool",epochs=1)
    assert len(report["frames"])==1 and report["frames"][0]["roll_id"]=="roll1"
    print("Single-session epoch verified",report["candidate"]["counts"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report",type=Path,help="Keep a demo report in a new folder")
    parser.add_argument("--early-stop",action="store_true",help="Exercise the default stopping rule")
    parser.add_argument("--video",type=Path,help="Replay the local clip on installed and temporary preview builds")
    parser.add_argument("--events",type=Path,help="Reviewed replay intervals for --video")
    parser.add_argument("--pairs",action="store_true",help="Also exercise three matched pairs")
    parser.add_argument("--epochs",action="store_true",help="Exercise a full epoch (the default)")
    parser.add_argument("--detector",action="store_true",help=argparse.SUPPRESS)
    parser.add_argument("--webcam-profiles",action="store_true",help="Also test simulated 1080p and 1440p tray replays")
    parser.add_argument("--roll-pool",action="store_true",help="Test training and validation in one session")
    args = parser.parse_args()
    fixture = Loop()
    fixture.setUp()
    try:
        if args.roll_pool:
            smoke_pool(fixture)
        else:
            exercise(fixture,args.report,args.pairs,args.webcam_profiles,args.video,args.events,args.early_stop)
    finally:
        fixture.doCleanups()
