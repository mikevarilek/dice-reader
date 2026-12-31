"""Data loading and augmentation for mixed dice. All coordinates are image pixels."""
import json
from pathlib import Path
from functools import lru_cache

import numpy as np
from PIL import Image, ImageFont
from capture_policy import validate_sources

SIDES=(4,6,8,10,12,20)
REJECT=21
TYPES=("other",)+tuple(f"d{s}" for s in SIDES)
# The two withheld physical-style font files (Arial Narrow and Verdana) are excluded.
FONTS=("arial.ttf","arialbd.ttf","trebuc.ttf","calibri.ttf","georgia.ttf",
       "georgiab.ttf","calibrib.ttf","segoeui.ttf","timesbd.ttf","consola.ttf",
       "tahomabd.ttf","tahoma.ttf","cambriab.ttf")
# Include slab, condensed, geometric and high-contrast numerals. The Studio
# development, diverse test and diffuse test font files are all excluded.
PRINT_FONTS=FONTS+("GILB____.TTF","BOOKOSB.TTF","GOTHICB.TTF","ARLRDBD.TTF",
       "Candarab.ttf","ROCKB.TTF","ROCK.TTF","ROCKEB.TTF","GOTHIC.TTF",
       "segoeuib.ttf","BOD_B.TTF","bahnschrift.ttf","GARABD.TTF","BASKVILL.TTF",
       "CENSCBK.TTF","BRITANIC.TTF","COPRGTB.TTF","GILC____.TTF","CENTURY.TTF",
       "courbd.ttf","gadugib.ttf","trebucbd.ttf","GIL_____.TTF","impact.ttf")
COLUMNS=("type","token","cx","cy","span","mx","my","ms")


def targets(d):
    sides=int(d["dice_type"][1:])
    assert sides in SIDES and 1<=d["value"]<=sides
    x,y,w,h=d["die_xywh"]
    u,v,a,b=d["mark_xywh"]
    assert w>0 and h>0 and a>0 and b>0
    token=d["value"]
    if sides==4:
        token+=21  # recognize the apex cluster separately from ordinary face text
    elif sides==10 and token==10:
        token=0
    return (SIDES.index(sides)+1, token, x+w/2,y+h/2,max(w,h),u+a/2,v+b/2,max(a,b))


def pack(folder, out, expected, exclude=()):
    """Store a single contiguous, memory-mappable RGB archive per identical crop size."""
    out=Path(out)
    if not (folder/"settings.json").is_file():
        raise ValueError("Incomplete render batch")
    profile=json.loads((folder/"settings.json").read_text(encoding="utf8")).get("photo_style",{})
    validate_sources(profile)
    if expected=="train" and profile:
        from trial_inputs import batch_receipt
        batch_receipt.verify(folder)
    if (out/"index.json").exists():
        raise FileExistsError("Use a fresh output directory")
    out.mkdir(exist_ok=True,parents=True)
    rows=[json.loads(s) for s in (folder/"labels.jsonl").read_text(encoding="utf8").splitlines()]
    if not all(d["source"]=="synthetic" and d["split"]==expected for d in rows):
        raise ValueError("Unexpected data source or split")
    rows=[r for r in rows if r["style"] not in exclude]
    assert rows and len({r["roll_id"] for r in rows})==len(rows)
    with Image.open(folder/rows[0]["file"]) as im:
        w,h=im.size
    rgb=np.lib.format.open_memmap(out/"rgb.npy","w+",np.uint8,(len(rows),h,w,3))
    marks=[]
    for i,d in enumerate(rows):
        with Image.open(folder/d["file"]) as im:
            assert im.size==(w,h)
            rgb[i]=np.asarray(im.convert("RGB"))
        marks.append(targets(d))
    rgb.flush()
    np.save(out/"targets.npy",np.array(marks,'f'))
    (out/"index.json").write_text(json.dumps(dict(split=expected,folder=str(folder.resolve()),
        **({"capture_sources":profile["capture_sources"]} if "capture_sources" in profile else {}),
        styles=sorted(set(d["style"] for d in rows)),rigs=sorted(set(d["rig"] for d in rows)),
        rolls=[d["roll_id"] for d in rows])))
    print("Packed",folder,expected,len(rows),rgb.shape,flush=True)


def load(folder, split,skip_corrupt=False):
    index=json.loads((folder/"index.json").read_text())
    validate_sources(index,skip_corrupt=skip_corrupt)
    if index["split"]!=split:
        raise ValueError(f"Expected {split}, got {index['split']} in {folder}")
    rgb=np.load(folder/"rgb.npy",mmap_mode="r",allow_pickle=False)
    labels=np.load(folder/"targets.npy",allow_pickle=False)
    assert len(rgb)==len(labels)==len(index["rolls"])
    return rgb,labels


@lru_cache(maxsize=4)
def grid(size):
    axis=(np.arange(size,dtype='f')+.5)/size-.5
    x,y=np.meshgrid(axis,axis)
    return x.reshape(1,-1),y.reshape(1,-1)


def get_pixels(images,ids,x,y):
    # Sampling coordinates are relative to the top left image boundary.
    # Half-pixel centers keep bilinear interpolation identical in the reader.
    h,w=images.shape[1:3]
    x=(x-.5).clip(0,w-1.001)
    y=(y-.5).clip(0,h-1.001)
    # Flattened pixel addresses can exceed 2**31 even when every image ID fits.
    image_ids=ids.astype(np.int64,copy=False)[:,None]
    xx=x.astype(np.int64)
    yy=y.astype(np.int64)
    a=(x-xx).astype('f')[:,:,None]
    b=(y-yy).astype('f')[:,:,None]
    rgb=images.reshape(-1,images.shape[-1])
    pos=(image_ids*h+yy)*w+xx
    del xx,yy  # Release both wide coordinate grids before gathering RGB values.
    top=rgb.take(pos,axis=0).astype('f')*(1-a) + rgb.take(pos+1,axis=0)*a
    bottom=rgb.take(pos+w,axis=0).astype('f')*(1-a) + rgb.take(pos+(w+1),axis=0)*a
    return top*(1-b)+bottom*b


def unit(a,min_sd):
    a-=a.mean(axis=1,keepdims=True)
    a/=np.maximum(min_sd,np.sqrt((a*a).mean(axis=1,keepdims=True)))
    return a.clip(-3,3)


def soften(a,n,strength):
    t=a.reshape(len(a),n,n)
    mid=t[:,1:-1,1:-1]
    mid+=strength[:,None,None]*(t[:,2:,1:-1]+t[:,:-2,1:-1]+t[:,1:-1,2:]+t[:,1:-1,:-2]-4*mid)
    return a


def shape_input(rgb,rng=None):
    lum=(rgb[:,:,0]+2*rgb[:,:,1]+rgb[:,:,2])*.25
    chroma=np.maximum(np.maximum(rgb[:,:,0],rgb[:,:,1]),rgb[:,:,2])-np.minimum(np.minimum(rgb[:,:,0],rgb[:,:,1]),rgb[:,:,2])
    if rng is not None:
        strength=rng.uniform(0,.205,len(lum)).astype('f')
        noise=rng.uniform(.1,5,(len(lum),1))
        for a in (lum,chroma):
            soften(a,48,strength)
            a+=noise*rng.standard_normal(a.shape,dtype='f')
        # Monochrome and reverse-polarity cases make material shortcuts harder.
        chroma[rng.random(len(lum))<.12]=0
        lum[rng.random(len(lum))<.12]*=-1
    return np.stack([unit(lum,9),unit(chroma,12)],axis=-1).reshape(-1,48,48,2)


def token_input(a,rng=None):
    if rng is not None:
        n=len(a)
        # Apply partial exposure clipping and a local lighting slope.
        u,v=grid(32)
        a+=u*rng.normal(0,14,(n,1))+v*rng.normal(0,14,(n,1))
        soften(a,32,rng.uniform(0,.22,n).astype('f'))
        a+=rng.uniform(.3,6,(n,1))*rng.standard_normal(a.shape,dtype='f')
        a*=rng.choice([-1,1],(n,1))
    return unit(a,7).reshape(-1,32,32,1)


def warp(n,cx,cy,span,angle,aspect=1):
    u,v=grid(n)
    c=(np.cos(angle)*span).astype('f')[:,None]
    s=(np.sin(angle)*span).astype('f')[:,None]
    return (cx.astype('f')[:,None]+c*u*aspect-s*v,cy.astype('f')[:,None]+s*u*aspect+c*v)


class Dice:
    def __init__(self,folder,split,robust=False,holdout=None,skip_corrupt=False):
        self.images,self.y=load(folder,split,skip_corrupt)
        self.priority=None
        self.robust=robust
        self.wide=False
        self.interior=False
        self.context=False
        keep=np.ones(len(self.y),bool)
        self.views=None
        if split in ("development","negative"):
            index=json.loads((folder/"index.json").read_text())
            if "webcam" in index:
                from webcam_profiles import MIX, SIZES
                if index["webcam"]["mix"]!=MIX:
                    raise ValueError("Unexpected webcam profile mix. Re-export the camera training data.")
                self.views={"native":self.images}
                for profile in SIZES:
                    view=np.load(folder/f"rgb-{profile}.npy",mmap_mode="r",allow_pickle=False)
                    if view.shape!=self.images.shape or view.dtype!=self.images.dtype:
                        raise ValueError(f"Misaligned {profile} camera patches")
                    self.views[profile]=view
            if split=="development" and (index["source"]!="real" or not holdout):
                raise ValueError("Photo adaptation requires a named holdout or explicit all")
            if holdout and holdout!="all":
                group=holdout.strip().casefold()
                sets=index.get("roll_sets",{})
                keep=np.array([group!=style.casefold() and group not in sets.get(roll,[])
                               for roll,style in zip(index["rolls"],index["styles"],strict=True)])
                if (split=="development" and keep.all()) or not keep.any():
                    raise ValueError(f"Invalid held-out group {holdout}")
        self.eligible=np.flatnonzero(keep)
        self.groups=[np.flatnonzero(keep & (self.y[:,0]==i)) for i in range(1,7)]
        self.token_groups=[np.flatnonzero(keep & (self.y[:,1]==i)) for i in range(26)]
        self.token_groups=[g for g in self.token_groups if len(g)]

    def focus_errors(self, folder):
        """Opt in for approved patches only. Never reintroduce an excluded group."""
        records=json.loads((folder/"priorities.json").read_text(encoding="utf8"))["entries"]
        rolls=json.loads((folder/"index.json").read_text(encoding="utf8"))["rolls"]
        if [r["roll"] for r in records]!=rolls or any(r["weight"] not in (1,2,3,4) for r in records):
            raise ValueError("Priorities do not match the patch inventory")
        eligible=np.concatenate(self.token_groups)
        weights=np.zeros(len(records),dtype=float)
        weights[eligible]=[records[i]["weight"] for i in eligible]
        self.priority=weights/weights.sum()

    def sample(self,rng,n,token,membership=None):
        groups=self.token_groups if token else self.groups
        groups=[g for g in groups if len(g)]
        if self.robust and not token and len(groups)==6:
            selected=rng.choice(6,size=n,p=[.20,.14,.14,.14,.14,.24])
        else:
            selected=rng.integers(len(groups),size=n)
        ids=np.empty(n,dtype=int)
        picker=rng if membership is None else membership
        for i,g in enumerate(groups):
            k=selected==i
            # Preserve the chosen class exactly. A difficult d6 may replace
            # another d6 slot, never a d4. Use identical draws for the control.
            if membership is None and self.priority is None:
                ids[k]=g[rng.integers(len(g),size=k.sum())]
                continue
            draws=picker.random(k.sum())
            prob=np.ones(len(g))/len(g)
            if self.priority is not None:
                weights=self.priority[g]
                prob=.5*(prob+weights/weights.sum())
            ids[k]=g[np.searchsorted(prob.cumsum(),draws).clip(max=len(g)-1)]
        return ids

    def pixels(self,ids,rng,x,y):
        # Select a view after choosing eligible patches. No new class slots,
        # increased error weights or extra independent rolls. Evaluation stays native.
        if self.views is None or rng is None:
            return get_pixels(self.images,ids,x,y)
        from webcam_profiles import MIX
        choices=rng.choice(len(MIX),size=len(ids),p=list(MIX.values()))
        result=np.empty((*x.shape,self.images.shape[-1]),dtype="f")
        for i,key in enumerate(MIX):
            use=choices==i
            if use.any():
                result[use]=get_pixels(self.views[key],ids[use],x[use],y[use])
        return result

    def camera(self,rgb,rng):
        if not self.robust or rng is None:
            return rgb
        n=len(rgb)
        # White balance drift, clipping and contrast. Never mirror printed marks.
        gain=rng.uniform(.70,1.26,(n,1,1))*rng.uniform(.91,1.09,(n,1,3))
        rgb*=gain.astype('f')
        rgb+=rng.normal(0,9,(n,1,1)).astype('f')
        return np.clip(rgb,0,255,out=rgb)

    def shape(self,ids,rng,turn=0,*,rejects=None):
        typ,_,x,y,span,mx,my,ms=self.y[ids].T
        n=len(ids)
        labels=typ.astype(int)
        if rng is None:
            cx=x
            cy=y
            width=1.22*span
            angle=np.full(n,turn,'f')
            aspect=1
        else:
            width=span*(rng.uniform(1.02,1.46,n) if self.robust else rng.uniform(1.08,1.36,n))
            angle=rng.uniform(-np.pi,np.pi,n)
            cx=x+span*rng.normal(0,.04 if self.robust else .028,n)
            cy=y+span*rng.normal(0,.04 if self.robust else .028,n)
            aspect=rng.uniform(.96,1.04,(n,1)).astype('f')
            # Truncated dice and slices of the tray are rejection examples.
            reject=rng.random(n)<.08 if rejects is None else rejects
            angle_offset=rng.uniform(-np.pi,np.pi,n)
            radius=rng.uniform(.72,1.25,n)*span
            cx[reject]+=radius[reject]*np.cos(angle_offset[reject])
            cy[reject]+=radius[reject]*np.sin(angle_offset[reject])
            labels[reject]=0
        if self.interior:
            # Both a d8 and d20 can present as hexagons. Make the second
            # classifier attend to the internal structure of the facets.
            width*=.90/1.22
        rgb=self.pixels(ids,rng,*warp(48,cx,cy,width,angle,aspect))
        dx=(mx-cx)/width
        dy=(my-cy)/width
        tx=(dx*np.cos(angle)+dy*np.sin(angle))/np.asarray(aspect).reshape(-1)
        ty=dy*np.cos(angle)-dx*np.sin(angle)
        coords=np.stack([tx*9,ty*9,2.5*np.log(ms/width/.24)],axis=1).astype('f')
        return shape_input(self.camera(rgb,rng),rng),labels,coords

    def hard_examples(self,rng,n,membership=None,*,ids=None):
        picker=rng if membership is None else membership
        ids=ids if ids is not None else (self.eligible[picker.integers(len(self.eligible),size=n)] if self.priority is None else
             picker.choice(len(self.y),size=n,p=self.priority))
        # Non-dice are always negatives, even when a printed number is visible.
        _,_,cx,cy,span,_,_,_=self.y[ids].T
        width=span*rng.uniform(1.07,1.39,n)
        angle=rng.uniform(-np.pi,np.pi,n)
        x=cx+span*rng.normal(0,.023,n)
        y=cy+span*rng.normal(0,.023,n)
        rgb=self.pixels(ids,rng,*warp(48,x,y,width,angle))
        return shape_input(self.camera(rgb,rng),rng),np.zeros(n,int),np.zeros((n,3),'f')

    def refine(self,ids,rng,turn=0):
        typ,_,_,_,_,mx,my,ms=self.y[ids].T
        n=len(ids)
        # A second look near the provisional reading. Use wider offsets for
        # d4 apexes and the small top triangles of a d20.
        train=rng is not None
        if not train:
            rng=np.random.default_rng(933)
        jitter=np.where((typ==1)|(typ==6),.228,.145)
        cx=mx+ms*np.clip(rng.normal(size=n)*jitter,-.55,.55)
        cy=my+ms*np.clip(rng.normal(size=n)*jitter,-.55,.55)
        width=ms*2.45*np.exp(rng.normal(.025,.135,n).clip(-.32,.37))
        angle=rng.uniform(-np.pi,np.pi,n)
        rgb=self.pixels(ids,rng if train else None,*warp(48,cx,cy,width,angle))
        dx=(mx-cx)/width
        dy=(my-cy)/width
        tx=dx*np.cos(angle)+dy*np.sin(angle)
        ty=dy*np.cos(angle)-dx*np.sin(angle)
        coords=np.stack([tx*9,ty*9,2.5*np.log(ms/width*2.45)],axis=1).astype('f')
        return shape_input(self.camera(rgb,rng if train else None),rng if train else None),typ.astype(int),coords

    def token(self,ids,rng,turn=0,*,rejects=None):
        _,v,x,y,span,mx,my,ms=self.y[ids].T
        n=len(ids)
        labels=v.astype(int)
        if rng is None:
            cx=mx
            cy=my
            width=ms*(2.27 if self.wide else 1.92 if self.context else 1.60)
            angle=np.full(n,turn,'f')
            aspect=1
        else:
            angle=rng.uniform(-np.pi,np.pi,n)
            if self.wide:
                # The context model sees the full face and cannot rely on perfect
                # centering. It can notice a missing leading one on 10, 11 or 12.
                width=ms*rng.uniform(1.87,2.74,n)
            elif self.context:
                width=ms*rng.uniform(1.60,2.22,n)
            else:
                width=ms*(rng.uniform(1.26,2.06,n) if self.robust else rng.uniform(1.34,1.90,n))
            aspect=rng.uniform(.93,1.07,(n,1)).astype('f')
            shift=.145 if self.wide else .124 if self.context else .094 if self.robust else .066
            cx=mx+ms*rng.normal(0,shift,n)
            cy=my+ms*rng.normal(0,shift,n)
            reject=rng.random(n)<(.10 if self.wide or self.context else .16) if rejects is None else rejects
            angle_offset=rng.uniform(-np.pi,np.pi,n)
            distance=ms*rng.uniform(.80 if self.wide else .72 if self.context else .63,1.4,n)
            cx[reject]=mx[reject]+distance[reject]*np.cos(angle_offset[reject])
            cy[reject]=my[reject]+distance[reject]*np.sin(angle_offset[reject])
            labels[reject]=REJECT
        rgb=self.pixels(ids,rng,*warp(32,cx,cy,width,angle,aspect))
        rgb=self.camera(rgb,rng)
        channel=rgb.var(axis=1).argmax(axis=1)
        a=rgb[np.arange(len(ids)),:,channel]
        return token_input(a,rng),labels,None


class Glyphs:
    """Isolated training glyphs, independent of a particular die layout or face color."""
    def __init__(self,fonts=FONTS,engraved=False):
        self.engraved=engraved
        glyphs,labels=[],[]
        for file in fonts:
            path=Path("C:/Windows/Fonts")/file
            font=ImageFont.truetype(str(path),56)
            for val in range(21):
                mask=font.getmask(str(val),mode="L")
                w,h=mask.size
                data=np.array(mask,dtype=np.uint8).reshape(h,w)
                for cue in (["line","dot"] if val in (6,9) else ["none"]):
                    canvas=np.zeros((160,160),np.uint8)
                    left=(160-w)//2
                    top=(160-h)//2
                    canvas[top:top+h,left:left+w]=data
                    if cue=="line":
                        canvas[top+h+4:top+h+8,left:left+w]=255
                    elif cue=="dot":
                        yy,xx=np.ogrid[:160,:160]
                        canvas[(yy-top-h+3)**2+(xx-left-w-6)**2<=12]=255
                    y,x=np.where(canvas>8)
                    glyphs.append(canvas)
                    labels.append((val,(x.min()+x.max()+1)/2,(y.min()+y.max()+1)/2,max(np.ptp(x),np.ptp(y))+1))
        self.images=np.stack(glyphs)[:,:,:,None]
        self.y=np.array(labels,'f')

    def batch(self,rng,n):
        ids=rng.integers(len(self.y),size=n)
        val,cx,cy,ms=self.y[ids].T
        labels=val.astype(int)
        angle=rng.uniform(-np.pi,np.pi,n)
        width=ms*rng.uniform(1.34,1.90,n)
        aspect=rng.uniform(.86,1.14,(n,1)).astype('f')
        cx=cx+ms*rng.normal(0,.066,n)
        cy=cy+ms*rng.normal(0,.066,n)
        neg=rng.random(n)<.12
        distance=ms*rng.uniform(.65,1.45,n)
        cx[neg]+=distance[neg]*np.cos(angle[neg])
        cy[neg]+=distance[neg]*np.sin(angle[neg])
        labels[neg]=REJECT
        data=get_pixels(self.images,ids,*warp(32,cx,cy,width,angle,aspect))[:,:,0]
        if self.engraved:
            # Oblique illumination of an inset mark creates a bright lip on
            # one edge and a dark lip on the other. Vary the cast direction
            # independently of the direction in which the digit is printed.
            patch=data.reshape(n,32,32)
            ux,uy=rng.integers(-1,2,(2,n,1,1))
            xx,yy=np.meshgrid(np.arange(32),np.arange(32))
            k=np.arange(n)[:,None,None]
            bright=patch[k,(yy+uy).clip(0,31),(xx+ux).clip(0,31)]
            dark=patch[k,(yy-uy).clip(0,31),(xx-ux).clip(0,31)]
            patch+=rng.uniform(0,.36,(n,1,1))*(bright-dark)
            # Vary paint coverage without altering the handedness of the type.
            patch*=rng.uniform(.84,1.12,patch.shape)
            soften(data,32,rng.uniform(0,.16,n).astype('f'))
        data*=rng.uniform(.15,.96,(n,1))
        return token_input(data,rng),labels,None


if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument("folder",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--split",choices=["train","dev","test"],required=True)
    p.add_argument("--exclude",nargs="*",default=[])
    args=p.parse_args()
    pack(args.folder,args.out,args.split,args.exclude)
