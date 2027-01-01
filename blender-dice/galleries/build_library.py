"""Make a standalone contact sheet of finished synthetic assets, without camera originals."""
import argparse
import base64
from collections import defaultdict
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
from urllib.parse import quote

from PIL import Image

ROOT=Path(__file__).resolve().parents[2]
TYPES=("d4","d6","d8","d10","d12","d20")


def signature(data):
    return sha256(json.dumps(data,sort_keys=True).encode()).hexdigest()[:10]


def thumbnail(path,box,kind):
    with Image.open(path) as image:
        if box:
            x,y,w,h=box
            r=.63*max(w,h)
            image=image.crop((max(0,x+w/2-r),max(0,y+h/2-r),
                              min(image.width,x+w/2+r),min(image.height,y+h/2+r)))
        image.thumbnail((420,260) if kind=="Background" else (220,220),Image.Resampling.LANCZOS)
        stream=BytesIO()
        image.convert("RGB").save(stream,"JPEG",quality=89)
        return base64.b64encode(stream.getvalue()).decode()


def catalog(root,out):
    groups={}
    examples=defaultdict(dict)
    def entry(kind,name,recipe,info):
        uid=(kind,name,signature(recipe))
        if uid not in groups:
            groups[uid]=dict(kind=kind,name=name,info=info,ref=uid[-1],batches=set(),views=[],latest=0)
        return uid

    for settings in sorted(root.rglob("settings.json"),key=lambda f:f.stat().st_mtime,reverse=True):
        batch=settings.parent
        cfg=json.loads(settings.read_text(encoding="utf8"))
        styles=cfg.get("styles") or {}
        rigs=cfg.get("rigs") or {}
        if not isinstance(styles,dict) or not isinstance(rigs,dict):
            continue
        style_ids={}
        for style,recipe in styles.items():
            profile=cfg.get("photo_style") if style=="photo" else None
            if profile:
                title=batch.name
                info="Matched · "+profile.get("pattern","resin")+" · "+profile.get("font","")
                recipe=profile
            else:
                title=style
                info=(recipe.get("family","")+" · "+recipe.get("font","") if isinstance(recipe,dict)
                      else str(recipe[0]) if isinstance(recipe,list) and recipe else "")
                if cfg.get("diverse"):
                    info="Variations · "+info
                    recipe=[recipe,"diverse"]
            style_ids[style]=entry("Dice",title,recipe,info)
        ground_ids={}
        for name,recipe in rigs.items():
            if isinstance(recipe,dict):
                recipe={k:v for k,v in recipe.items() if k!="seed"}
                info=recipe.get("design","Procedural")
            else:
                info=recipe[0] or "Procedural" if recipe else "Procedural"
            ground_ids[name]=entry("Background",name,[recipe,cfg.get("surface_profile")],info)
        stamp=settings.stat().st_mtime
        source=batch.relative_to(root).as_posix()

        def offer(uid,slot,path,priority,box=None):
            group=groups[uid]
            group["batches"].add(source)
            group["latest"]=max(stamp,group["latest"])
            previous=examples[uid].get(slot)
            if previous and previous[0]>=priority:
                return
            if path.is_file() and path.resolve().is_relative_to(root):
                examples[uid][slot]=(priority,path,box,source)

        for table in ("labels","scenes"):
            file=batch/(table+".jsonl")
            if not file.exists():
                continue
            with file.open(encoding="utf8") as rows:
                for line in rows:
                    row=json.loads(line)
                    if row.get("source")!="synthetic":
                        continue
                    path=batch/row["file"]
                    if table=="scenes":
                        rig=row.get("rig")
                        if rig in ground_ids:
                            offer(ground_ids[rig],"Tray",path,1 if row.get("dice") else 2)
                    for die in [row] if table=="labels" else row.get("dice",[]):
                        style=die.get("style")
                        typ=die.get("dice_type")
                        if style in style_ids and typ in TYPES:
                            box=die.get("die_xywh")
                            if box:
                                offer(style_ids[style],typ,path,(10000 if table=="labels" else 0)+min(box[2:]),box)
    result=[]
    for uid,g in groups.items():
        for slot in (*TYPES,"Tray"):
            if slot not in examples[uid]:
                continue
            _,path,box,source=examples[uid][slot]
            g["views"].append(dict(slot=slot,batch=source,src=thumbnail(path,box,g["kind"]),
                original=quote(Path(os.path.relpath(path,out.parent)).as_posix())))
        if g["views"]:
            g["batches"]=sorted(g["batches"])
            result.append(g)
    return result


def build(root,out):
    rows=catalog(root.resolve(),out.resolve())
    if not rows:
        raise ValueError("No finished synthetic renders found")
    template=Path(__file__).with_name("library.html").read_text(encoding="utf8")
    out.parent.mkdir(parents=True,exist_ok=True)
    tmp=out.with_suffix(".html.tmp")
    tmp.write_text(template.replace("/*CATALOG*/[]",json.dumps(rows).replace("<",r"\u003c")),encoding="utf8")
    tmp.replace(out)
    for kind in ("Dice","Background"):
        items=[r for r in rows if r["kind"]==kind]
        print(kind,len(items),"designs",sum(len(r["views"]) for r in items),"previews")
    print(out)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,default=ROOT/"render-review")
    args=parser.parse_args()
    build(args.root,args.root/"library.html")
