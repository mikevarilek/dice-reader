"""Compare native resolutions or marble contrast while holding poses fixed."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
from statistics import median

from evaluate_checkpoint import DATA, ROOT
from evaluate_custom_rolls import verify_inputs, NEW
from build_roll_gallery import read
from replay_releases import key, load, require, classify, run

HEIGHTS = (720,1080,2160)


def verify_pose(a,b):
    for field in ("lighting","camera_position","lens","render_seed","exposure","focus",
                  "fstop","expected_count","rig","layout","arrangement"):
        require(a[field]==b[field],"View mismatch "+field)
    require(a["width"]*b["height"]==b["width"]*a["height"],"Aspect ratio changed")
    require(len(a["dice"])==len(b["dice"]),"Different die count")
    for x,y in zip(a["dice"],b["dice"]):
        for field in ("dice_type","value","style","text","center","radius","rotation","yaw","font","mask_id"):
            require(x[field]==y[field],"Die mismatch "+field)
        for k in ("die_xywh","mark_xywh"):
            # Blender's projection is single precision. The output boxes are
            # rounded to three decimals independently on each camera.
            require(max(abs(u*b["height"]/a["height"]-v) for u,v in zip(x[k],y[k]))<.01,
                    "Projected rectangle moved")


def read_views(material=False):
    trials = []
    reference = None
    config = None
    paths = [("native"+str(h),h,"4K" if h==2160 else f"{h}p",1.) for h in HEIGHTS]
    if material:
        paths = [("native1080",1080,"Original",1.),("faint",1080,"Fainter",.5),("plain",1080,"Plain",0.)]
    for stem,h,caption,contrast in paths:
        src = ROOT.parent/"render-review"/("studio-"+stem)
        verify_inputs(src)
        request = read(src/"settings.json")["request"]
        require(request.pop("patina_contrast",1.)==contrast and request.pop("resolution").endswith("x"+str(h)),
                "Unexpected contrast or resolution")
        require(config is None or request==config,"Different render request")
        config = request
        DATA["custom"] = src
        run("custom",src/"windows/after",NEW,True)
        _,rows = load("custom")
        require(len(rows)==25 and rows[0]["height"]==h and not rows[0]["dice"],"Wrong size or count")
        if reference is None:
            reference = rows
            trials = [dict(id=f"Native render · roll {idx+1:02d}",total=sum(d["value"] for d in row["dice"]),
                           shots=[]) for idx,row in enumerate(rows[1:])]
        widths = []
        for j,(a,b) in enumerate(zip(reference,rows)):
            verify_pose(a,b)
            output = read(src/"windows/after/custom"/(key(b)+".json"))
            shot = classify(b,output)
            if not b["dice"]:
                require(shot["state"]=="empty" and not shot["extra"],"Nonempty background")
                continue
            shot.update(file=src.name+"/"+b["file"],empty=src.name+"/"+b["empty_file"],
                        width=b["width"],height=h,total=output["total"],title=caption)
            for item,d in zip(shot["items"],b["dice"]):
                item.update(box=d["die_xywh"],mark=d["mark_xywh"])
                widths.append(max(item["box"][2:]))
            trials[j-1]["shots"].append(shot)
        require(len(widths)==192,"Missing labeled dice")
        print(h,"median long side",round(median(widths),1),"px")
        if material:
            print(caption,Counter(d["state"] for t in trials for d in t["shots"][-1]["items"] if d["style"]=="patina"))
    print("Matched physical scenes",Counter(tuple(s["state"] for s in t["shots"]) for t in trials))
    return trials


def gallery(trials,material=False):
    html = Path(__file__).with_name("compare_camera_angles.html").read_text(encoding="utf8")
    captions = {
        "title":"Does a 4K render change the result?",
        "intro":"Switch between three native renders of the same tray. All 192 dice keep their physical positions, rotations, size, finish and value. Select a die to compare its scoring face at all three resolutions.",
        "foot":"24 Blender rolls on oak, viewed 5° off vertical. Each scene was rendered three times at a fixed field of view and light setting. The Windows app received the matching empty image and count. These images do not reproduce a specific webcam."
    }
    if material:
        captions = dict(title="What happens when the veining fades?",
                        intro="The same 1080p rolls with three versions of the pale Patina dice. Compare the leading 1 on a d12 showing 12. The typeface, geometry, positions and light settings stay fixed.",
                        foot="The dark and midtone pigments are blended toward the lightest stone color. Fainter moves both halfway and Plain removes the dark pattern. This changes both contrast and brightness. The reader uses the same weights throughout.")
    for element,body in captions.items():
        html,n = re.subn(f'(<[^<>]+ id="{element}">)[^<>]*(</[^>]+>)',r"\g<1>"+body+r"\g<2>",html)
        require(n==1,"Changed caption "+element)
    for before,after in [
        ("Complete rolls by angle","Complete rolls by finish" if material else "Complete rolls by image size"),
        ('t.title||"Six dice"','t.title||t.shots[0].items.length+" dice"'),
        ("kit?0:8);","kit?0:5);"),
        ("kit?0:1);","kit?0:0);" if material else "kit?0:1);"),
        ('slot=limit(query.get("die"),trials[pos].shots[view].items.length,kit?0:5);',
         'slot=limit(query.get("die"),trials[pos].shots[view].items.length,Math.max(0,trials[pos].shots[0].items.findIndex(d=>d.state!=="correct")));'),
        ("/*SCENES*/[]",json.dumps(trials,separators=(",",":"),allow_nan=False).replace("<",r"\u003c"))
    ]:
        require(html.count(before)==1,"Viewer changed "+before)
        html=html.replace(before,after)
    name = "studio-marble.html" if material else "studio-native.html"
    (ROOT.parent/"render-review"/name).write_text(html,encoding="utf8")


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--material",action="store_true")
    args=p.parse_args()
    require(Path.cwd()==ROOT,"Run from dice-reader")
    gallery(read_views(args.material),args.material)
