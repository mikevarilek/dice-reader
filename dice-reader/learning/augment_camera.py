"""Camera approximations for mixed dice. Derivatives always keep the source split.

Packing training crops never opens a dev/test source. Tray replays deliberately
keep dimensions and all annotations fixed. Sensor blur and sampling reduce
effective detail without changing the camera projection or empty-frame alignment.
"""
import argparse
import hashlib
from io import BytesIO
import json
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter


def stream(seed, roll):
    digest=hashlib.sha256(f"{seed}:{roll}".encode("utf8")).digest()
    return np.random.default_rng(int.from_bytes(digest[:8],"big"))


def capture(im,rng,scale,training,optics=None,noise_rng=None):
    """Approximate small-sensor blur, edge enhancement, white balance and MJPEG."""
    w,h=im.size
    size=(max(1,round(w*scale)),max(1,round(h*scale)))
    edge=int(rng.integers(0,106))
    sigma=rng.uniform(.32,.79 if training else .63)
    im=im.resize(size,Image.Resampling.LANCZOS).filter(ImageFilter.GaussianBlur(sigma))
    if optics is not None:
        im=optics(im)
    ev=rng.uniform(-.48,.33) if training else rng.uniform(-.13,.13)
    temp=rng.uniform(-.105,.105) if training else rng.uniform(-.025,.025)
    black=rng.uniform(-12,10) if training else rng.uniform(-2,2)
    noise=rng.uniform(.75,5 if training else 3.25)
    quality=int(rng.integers(69 if training else 77,96))
    pixels=np.asarray(im).astype('f')
    pixels*=2**(ev/2.2)*np.array([1+temp,1,1-temp],dtype='f')
    pixels+=black
    noise_rng = rng if noise_rng is None else noise_rng
    pixels+=noise*noise_rng.standard_normal(pixels.shape,dtype='f')
    im=Image.fromarray(pixels.round().clip(0,255).astype(np.uint8))
    if edge:
        im=im.filter(ImageFilter.UnsharpMask(radius=.9,percent=edge,threshold=4))
    buf=BytesIO()
    im.save(buf,"JPEG",quality=quality,subsampling=2)
    with Image.open(buf) as jpeg:
        return jpeg.copy(),dict(edge=edge,sigma=sigma,ev=ev,temp=temp,black=black,noise=noise,
            quality=quality,size=list(size))


def training(paths,out,seed,side=192):
    sources=[]
    for path in paths:
        meta=json.loads((path/"index.json").read_text())
        if meta.get("split")!="train" or meta.get("source","synthetic")!="synthetic" or "sensor" in meta:
            raise ValueError(f"Requires original synthetic train data in {path}.")
        a=np.load(path/"rgb.npy",mmap_mode="r",allow_pickle=False)
        y=np.load(path/"targets.npy",allow_pickle=False)
        if a.ndim!=4 or a.shape[1]!=a.shape[2] or a.shape[3]!=3 or len(a)!=len(meta["rolls"]) or y.shape!=(len(a),8):
            raise ValueError("Invalid corpus")
        sources.append((a,y,meta["rolls"]))
    out.mkdir(parents=True,exist_ok=False)
    n=sum(len(a) for a,_,_ in sources)
    images=np.lib.format.open_memmap(out/"rgb.npy","w+",np.uint8,(n,side,side,3))
    labels=np.empty((n,8),'f')
    rolls=[]
    j=0
    for a,y,ids in sources:
        for k,rid in enumerate(ids):
            rng=stream(seed,f"{rid}/{k}")
            # Keep one useful scale per image, spanning near-limit and clear views.
            resolution=rng.uniform(68,162)/y[k,4]
            small,_=capture(Image.fromarray(a[k]),rng,min(1.,resolution),True)
            images[j]=small.resize((side,side),Image.Resampling.BICUBIC)
            labels[j]=y[k]
            labels[j,2:]*=side/a.shape[1]
            rolls.append(rid)
            j+=1
        images.flush()
        print(j,"of",n,"sensor samples",flush=True)
    np.save(out/"targets.npy",labels)
    (out/"index.json").write_text(json.dumps(dict(source="synthetic",split="train",
        rolls=rolls,inputs=list(map(str,paths)),sensor=dict(seed=seed,side=side))),encoding="utf8")


def trays(folder,out,seed,scale,split):
    if split not in ("dev","test") or not .25<=scale<=1:
        raise ValueError("Invalid replay split or camera scale")
    manifest=(folder/"scenes.jsonl").read_bytes()
    rows=list(map(json.loads,manifest.splitlines()))
    if not rows or any(r["split"]!=split or r["source"]!="synthetic" for r in rows):
        raise ValueError("Unexpected tray sources")
    out.mkdir(parents=True,exist_ok=False)
    (out/"trays").mkdir()
    params={}
    def make(name,ref):
        path=Path(name)
        if path.parent!=Path("trays") or path.suffix.lower()!=".png":
            raise ValueError(name)
        actual="trays/"+path.stem+("_reference" if ref else "")+".png"
        if actual in params:
            if not ref:
                raise ValueError(f"Duplicate image {name}")
            return actual
        with Image.open(folder/name) as im:
            small,params[actual]=capture(im.convert("RGB"),stream(seed,actual),scale,False)
            small.resize(im.size,Image.Resampling.BICUBIC).save(out/actual,compress_level=2)
        return actual

    for row in rows:
        row["empty_file"]=make(row["empty_file"],True)
        row["file"]=make(row["file"],False)
        # The ideal ink mask is in the original render directory.
        if "mask" in row:
            row["source_mask"]=row.pop("mask")
    (out/"scenes.jsonl").write_text("".join(json.dumps(r)+"\n" for r in rows),encoding="utf8")
    (out/"settings.json").write_text(json.dumps(dict(seed=seed,source=str(folder),split=split,
        scale=scale,sha256=hashlib.sha256(manifest).hexdigest(),frames=params),indent=2),encoding="utf8")
    print(len(rows),"camera replays incl",sum(not r["dice"] for r in rows),"empty controls")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("split",choices=["train","dev","test"])
    p.add_argument("out",type=Path)
    p.add_argument("source",type=Path,nargs="+")
    p.add_argument("--scale",type=float,default=.63)
    p.add_argument("--seed",type=int,default=211438)
    args=p.parse_args()
    if args.split=="train":
        training(args.source,args.out,args.seed)
    elif len(args.source)==1:
        trays(args.source[0],args.out,args.seed,args.scale,args.split)
    else:
        p.error("Give a single render batch for a paired tray replay.")
