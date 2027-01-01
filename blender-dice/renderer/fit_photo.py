"""Estimate a Blender finish from human-selected body and numeral regions."""
import argparse
import sys
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageFont, ImageOps
from photo_style import LIMITS, PATTERNS, load_style

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"dice-reader/learning"))
from capture_policy import DATA, active_references, read


def approved_source(path,number=None,text=None,body=None,mark=None,root=DATA):
    """Always measure original pixels. Library crops supply coordinates only."""
    path=path.resolve()
    if number is None and not path.is_relative_to(root):
        if "captures" in path.parts or "local-data" in path.parts:
            raise ValueError("Import and approve camera snapshots in this checkout first")
        return (path,body,mark,text),None
    view=None
    if number is None:
        index=read(root/"dice/index.json")
        view=next((v for k,views in index.items() if k.startswith("approved/") for v in views
                   if (root/v["image"]).resolve()==path),None)
        if view is None:
            raise ValueError("Select an approved library crop or use --capture")
        number=view["position"]
    for folder,job,record,revision in active_references(root):
        if view is None:
            if folder.resolve()!=path:
                continue
        elif view["job"]!=job or view.get("revision")!=revision:
            continue
        labels=record["labels"]
        if not 1<=number<=len(labels["dice"]):
            raise ValueError("Choose an approved die by its one-based position")
        if not record["annotation"]["human_approved"]:
            die=labels["dice"][number-1]
            if not (record.get("automatic") and record.get("evidence",{}).get("draft") and
                    die.get("die_id") and (die.get("set") or labels.get("set"))):
                raise ValueError("Identify this training die before matching its finish")
        d=labels["dice"][number-1]
        if not d["mark"] or d["text"] is None:
            raise ValueError("Choose a readable mark")
        target=d["mark"]
        if view:
            if text!=d["text"] or body!=view["box"]:
                raise ValueError("Crop differs from the approved view")
            x,y,w,h=d["box"]
            target=[mark[0]+x-body[0],mark[1]+y-body[1],*mark[2:]]
            if target!=d["mark"] and d["type"]!="d4":
                raise ValueError("Print box differs from the approved view")
            mx,my,mw,mh=target
            if not (x<=mx and y<=my and mx+mw<=x+w and my+mh<=y+h):
                raise ValueError("Print outside approved body")
        if d["type"]=="d4" and target==d["mark"]:
            raise ValueError("Box a single apex print using --photo on the approved crop")
        source=dict(job=job,revision=revision,position=number,set=d.get("set",labels["set"]),
                    die_id=d["die_id"],type=d["type"])
        return (folder/"frame.png",d["box"],target,d["text"]),source
    raise ValueError("Missing, stale, unapproved or reserved camera reference")


FONTS = ("arialbd.ttf","arial.ttf","ARLRDBD.TTF","tahomabd.ttf","segoeuib.ttf",
         "calibrib.ttf","georgiab.ttf","timesbd.ttf","GOTHIC.TTF","trebucbd.ttf","consolab.ttf")


def region(image, box):
    x,y,w,h=box
    if min(x,y)<0 or min(w,h)<4 or x+w>image.width or y+h>image.height:
        raise ValueError("Box outside the image or too small")
    return image.crop((x,y,x+w,y+h))


def rgb(pixels):
    return "".join(f"{v:02x}" for v in np.clip(np.round(pixels),0,255).astype(int))


def shape(mask):
    # Keep aspect ratio. Comparing stretched glyphs makes a narrow 1 look wide.
    crop=mask.crop(mask.getbbox())
    # Normalize small webcam marks as well as high-resolution references.
    crop = ImageOps.contain(crop, (34, 34), Image.Resampling.LANCZOS)
    canvas=Image.new("L",(38,38))
    canvas.paste(crop,((38-crop.width)//2,(38-crop.height)//2))
    return np.asarray(canvas,dtype=float)/255


def rank_fonts(mask, text):
    views=np.array([shape(mask.rotate(a,expand=True)) for a in range(0,360,6)])
    scores={}
    for name in FONTS:
        path=Path("C:/Windows/Fonts")/name
        if not path.exists():
            continue
        font=ImageFont.truetype(str(path),88)
        glyph=font.getmask(text,mode="L")
        model=shape(Image.frombytes("L",glyph.size,bytes(glyph)))
        diff=np.mean(np.abs(views-model),axis=(1,2))
        scores[name]=float(diff.min())
    return scores


def measure(path, body, mark, text, ink):
    with Image.open(path) as image:
        image=image.convert("RGB")
        die=region(image,body)
        glyph=region(image,mark)
    x,y,w,h=body
    mx,my,mw,mh=mark
    if not (x<=mx and y<=my and mx+mw<=x+w and my+mh<=y+h):
        raise ValueError("The scoring box must be inside the body")
    pixels=np.asarray(die,dtype=float)
    yy,xx=np.mgrid[:h,:w]
    inside=((xx/w-.5)**2+(yy/h-.5)**2 < .41**2)
    inside[my-y:my-y+mh,mx-x:mx-x+mw]=False
    coat=pixels[inside]
    if len(coat)<32:
        raise ValueError("Leave some visible resin around the numeral")
    coat=coat[np.argsort(coat.mean(axis=1))]
    primary,secondary=[np.median(chunk,axis=0) for chunk in np.array_split(coat,4)[1:3]]
    face=np.asarray(glyph,dtype=float)
    dist=np.linalg.norm(face-(primary+secondary)/2,axis=2)
    if ink:
        target=np.array(list(bytes.fromhex(ink)))
    else:
        target=np.median(face[dist>=np.percentile(dist,85)],axis=0)
    mask=np.linalg.norm(face-target,axis=2)<dist*.75
    if mask.mean()<.015 or mask.mean()>.85:
        raise ValueError("Poor ink separation. Tighten the mark box or supply --ink-sample RRGGBB")
    scores=rank_fonts(Image.fromarray(mask.astype("uint8")*255),text)
    return primary,secondary,target,scores,max(mw,mh)/max(w,h)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--capture",nargs=2,metavar=("FRAME_DIR","DIE_NUMBER"),action="append",default=[])
    parser.add_argument("--photo",nargs=10,metavar=("PATH","TEXT","X","Y","W","H","MX","MY","MW","MH"),
                        action="append",default=[])
    parser.add_argument("--ink-sample", help="Observed ink RRGGBB for matching under glare, independent of the rendered pigment")
    parser.add_argument("--face-guide", type=Path, help="Upright cube corners and trim paths by face")
    parser.add_argument("--photo-root", type=Path, help="Folder containing the guide's development photos")
    parser.add_argument("--outline", type=float, default=0, help="Dark edge width as a fraction of printed height")
    parser.add_argument("--pattern",choices=PATTERNS,default="solid")
    parser.add_argument("--cue",choices=("none","line","dot"),default="line")
    for key in ("font","primary","secondary","pigment","wall"):
        parser.add_argument("--"+key)
    for key in LIMITS:
        parser.add_argument("--"+key.replace("_","-"),dest=key,type=float)
    args=parser.parse_args()
    rows=[]
    sources=[]
    for folder,number in args.capture:
        row,source=approved_source(Path(folder),int(number),root=DATA)
        rows.append(row)
        sources.append(source)
    for file,text,*boxes in args.photo:
        if not text.isdigit() or not 0<=int(text)<=20:
            parser.error("Supply the printed numeral from 0 to 20")
        row,source=approved_source(Path(file),None,text,list(map(int,boxes[:4])),list(map(int,boxes[4:])))
        rows.append(row)
        if source:
            sources.append(source)
    if sources and (len(sources)!=len(rows) or len({(s["set"],s["die_id"],s["type"]) for s in sources})>1):
        parser.error("Fit one approved physical die per profile")
    if not rows:
        parser.error("Provide --photo or --capture")
    sample = args.ink_sample or args.pigment
    if sample and (len(sample) != 6 or any(ch not in "0123456789abcdefABCDEF" for ch in sample)):
        parser.error("Use six hexadecimal digits for the ink sample")
    samples=[measure(*row,sample) for row in rows]
    colors=[rgb(np.median([m[i] for m in samples],axis=0)) for i in range(3)]
    scores={font:np.mean([m[3][font] for m in samples]) for font in samples[0][3]}
    fonts=sorted(scores,key=scores.get)
    if not fonts:
        parser.error("None of the comparison fonts are installed")
    style=dict(primary=colors[0],secondary=colors[1],pigment=colors[2],wall=args.pigment or colors[2],
               pattern=args.pattern,cue=args.cue,font=fonts[0],depth=.029,rounding=.17,
               scale=round(float(np.clip(np.median([m[4] for m in samples])/.43,.78,1.04)),3),
               roughness=.24,texture_scale=1.)
    for key in style:
        if getattr(args,key) is not None:
            style[key]=getattr(args,key)
    if args.pattern=="solid":
        style["secondary"]=style["primary"]
    if args.outline:
        style["outline"] = args.outline
    if bool(args.face_guide) != bool(args.photo_root):
        parser.error("Use --face-guide and --photo-root together")
    if sources:
        style["capture_sources"]=sources
    if args.face_guide:
        if args.photo_root.resolve().is_relative_to(DATA):
            parser.error("Use approved library views for camera references")
        from face_finish import fit_faces
        style["cube_detail"] = fit_faces(args.face_guide, args.photo_root, style)
    args.out.parent.mkdir(parents=True,exist_ok=True)
    with args.out.open("x",encoding="utf8") as f:
        json.dump(style,f,indent=2)
    try:
        load_style(args.out)
    except Exception:
        args.out.unlink()
        raise
    print("Closest fonts:",", ".join(fonts[:3]))
    print(json.dumps({k: v for k, v in style.items() if k != "cube_detail"}, indent=2))
    if "cube_detail" in style:
        print("Measured cube faces:", ", ".join(style["cube_detail"]["faces"]))


if __name__=="__main__":
    main()
