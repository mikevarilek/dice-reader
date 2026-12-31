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
from capture_trial import run, paired_trials
from compare_capture import compare, write_summary
from capture_loop import approve
from review_jobs import read_json, save_json


def exercise(t, output=None, pairs=False, webcam_profiles=False, detector=False):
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
    report=run(t.data,t.root/'scratch','fixture',steps=2,locator_steps=2 if detector else 0)
    if detector:
        record = read_json(t.root/'scratch/checkpoints/trials/fixture/trial.json')
        if record["detector"]["recipe"]["approved"]!=1 or record["installed"]["locator.onnx"]==record["candidate"]["locator.onnx"]:
            raise AssertionError("Expected a separate detector trained on one approved fixture")
    split=read_json(t.root/"scratch/cache/trials/fixture/comparison.json")
    if split["comparison_sessions"]!=["compare"] or len(split["frames"])!=2:
        raise AssertionError("Automatic split did not retain the full comparison session")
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
        scores=paired_trials(t.data,t.root/"scratch","controls",2,3)
        if len(scores)!=6:
            raise AssertionError("Missing control trials")
    if output:
        output.mkdir(parents=True, exist_ok=False)
        report["protocol"] = ("Synthetic demonstration only. Two training updates per model on generated "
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report",type=Path,help="Keep a demo report in a new folder")
    parser.add_argument("--pairs",action="store_true",help="Also exercise three matched pairs")
    parser.add_argument("--detector",action="store_true",help="Also update and verify the detector")
    parser.add_argument("--webcam-profiles",action="store_true",help="Also test simulated 1080p and 1440p tray replays")
    args = parser.parse_args()
    fixture = Loop()
    fixture.setUp()
    try:
        exercise(fixture,args.report,args.pairs,args.webcam_profiles,args.detector)
    finally:
        fixture.doCleanups()
