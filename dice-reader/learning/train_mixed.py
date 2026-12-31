"""Train and export the standalone type/localizer or numeral CNN."""
import argparse
import json
from pathlib import Path
import time

import numpy as np

from dice_network import ARCH,Model
from poly_data import Dice,Glyphs,PRINT_FONTS


def stream(args,rng):
    if getattr(args,"deep",False):
        if args.kind=="token":
            ARCH["token"]=(32,1,32,[(5,2,20),(3,1,28),(4,2,40),(3,1,64),(3,1,224),(1,1,26)])
        else:
            ARCH[args.kind]=(48,2,16,[(5,2,16),(4,2,32),(3,1,48),(4,2,72),(3,1,224),(1,1,10)])
    model=Model(args.kind,rng)
    if args.start is not None:
        model.load(args.start)
    if getattr(args,"verify_start",None):
        if args.start is None or model.onnx_bytes()!=args.verify_start.read_bytes():
            raise ValueError("Loaded checkpoint does not reproduce the installed ONNX model")
    # Keep archived recipes unchanged. Both trial arms draw class slots from
    # the original stream and use a separate stream for choosing real patches.
    membership=(np.random.default_rng([args.seed,9327])
                if getattr(args,"paired_sampling",False) or getattr(args,"focus_errors",False) else None)
    is_shape=args.kind!="token"
    sources=[Dice(path,"train",args.robust) for path in ([args.dataset]+args.extra) if path]
    train=sources[0] if sources else None
    if args.extra and not args.dataset:
        raise ValueError("Supply the primary dataset before --extra")
    weights=np.asarray([len(dataset.y) for dataset in sources],dtype=float)
    if len(sources)>1:
        # Smaller batches such as crops from busy scenes get some extra weight.
        weights=np.sqrt(weights)
        weights/=weights.sum()
    glyphs=None
    if not is_shape and (args.glyph_ratio or not train):
        glyphs=Glyphs(PRINT_FONTS,True) if getattr(args,"engraved",False) else Glyphs()
    skip_corrupt=getattr(args,"skip_corrupt",False)
    photo=Dice(args.photos,"development",True,args.holdout,skip_corrupt) if args.photos else None
    paths=[path for path in [args.negatives,*getattr(args,"extra_negative",[])] if path]
    hard=[Dice(path,"negative",True,getattr(args,"holdout",None),skip_corrupt=skip_corrupt) for path in paths]
    if getattr(args,"focus_errors",False):
        focused=False
        for dataset,path in [(photo,args.photos),*zip(hard,paths)]:
            if path and (path/"priorities.json").is_file():
                dataset.focus_errors(path)
                focused=True
        if not focused:
            raise ValueError("--focus-errors requires an assisted export with priorities.json")
    paired=getattr(args,"paired",None)
    if paired:
        if args.kind!="shape" or not train or getattr(args,"interior",False):
            raise ValueError("Use paired controls with a full shape model")
        controls=Dice(paired[0],"train",True)
        objects=Dice(paired[1],"negative",True)
        def ids(path):
            return [r.rsplit("_",2)[::2] for r in json.loads((path/"index.json").read_text())["rolls"]]
        if ids(paired[0])!=ids(paired[1]):
            raise ValueError("Mismatched control and negative")
        # Size regression is masked on negatives. Give it a finite placeholder.
        objects.y=objects.y.copy()
        objects.y[:,7]=.24*objects.y[:,4]
    if hard and args.kind!="shape":
        raise ValueError("Use hard negatives only for the die-type classifier")
    if (hard or photo) and not train:
        raise ValueError("Adaptation requires the main training set too")
    if not (0<=args.glyph_ratio<1 and 0<=args.photo_ratio<=.35 and 0<=args.negative_ratio<=.35):
        raise ValueError("Invalid batch composition")
    if is_shape and not train:
        raise ValueError("shape training requires a labeled dataset")
    if args.dev:
        valid=Dice(args.dev,"dev")
    elif not train:
        valid=Glyphs(("trebucbd.ttf","segoeuib.ttf","times.ttf"))
    else:
        valid=None
    if getattr(args,"interior",False):
        if args.kind!="shape":
            raise ValueError("Interior training requires a shape model")
        for d in sources+[photo,valid]:
            if isinstance(d,Dice):
                d.interior=True
    if args.wide or args.context:
        if is_shape or not train:
            raise ValueError("Context reading needs rendered mark labels")
        for d in sources+[photo,valid]:
            if isinstance(d,Dice):
                d.wide=args.wide
                d.context=args.context
    if isinstance(valid,Dice):
        types=[]
        dev=[]
        for domain in [valid]+[Dice(path,"dev") for path in args.extra_dev]:
            domain.interior=getattr(args,'interior',False)
            domain.wide=args.wide
            domain.context=args.context
            ids=np.arange(len(domain.y))
            if len(ids)>args.dev_size:
                ids=np.random.default_rng(503).choice(ids,args.dev_size,replace=False)
            types.append(domain.y[ids,0])
            dev.extend(getattr(domain,args.kind)(ids[i:i+96],None) for i in range(0,len(ids),96))
        types=np.concatenate(types)
    elif valid is not None:
        test_rng=np.random.default_rng(987)
        dev=[valid.batch(test_rng,96) for _ in range(8)]
    else:
        dev=[]
    args.out.parent.mkdir(exist_ok=True,parents=True)
    acc=[]
    start=time.perf_counter()
    best=-1
    # Small matched batches can be missed entirely in short trials. Reserve one
    # update per source, then return to the usual square-root sampling weights.
    cover = bool(getattr(args,"paired_sampling",False) and args.extra)
    if cover and args.steps<len(sources):
        raise ValueError("Allow at least one update per synthetic source")
    used = np.zeros(len(sources),dtype=np.int64)
    for i in range(1,args.steps+1):
        lr=args.lr*(.07+.93*.5*(1+np.cos(np.pi*i/args.steps)))
        lr*=min(1,.2+i/140)
        size=args.batch
        num_glyph=0 if is_shape else round(size*args.glyph_ratio) if train else size
        if size>num_glyph:
            if len(sources)>1:
                source=i-1 if cover and i<=len(sources) else rng.choice(len(sources),p=weights)
                used[source]+=1
                train=sources[source]
            nphoto=round(size*args.photo_ratio) if photo else 0
            nhard=round(size*args.negative_ratio) if hard else 0
            npairs=round(.16*size) if paired else 0
            main=size-num_glyph-nphoto-nhard-2*npairs
            if main<1:
                raise ValueError("Leave room for the main dataset")
            ids=train.sample(rng,main,not is_shape)
            if getattr(args,"cubes",False):
                k=round(.30*main)
                ids[:k]=rng.choice(train.groups[1],k)
            a,y,loc=getattr(train,args.kind)(ids,rng)
            if photo:
                indices=photo.sample(rng,nphoto,not is_shape,membership)
                x,z,b=getattr(photo,args.kind)(indices,rng)
                a,y=np.concatenate([a,x]),np.concatenate([y,z])
                if is_shape:
                    loc=np.concatenate([loc,b])
            if hard:
                rejects=hard[0] if len(hard)==1 else hard[rng.integers(len(hard))]
                x,z,b=rejects.hard_examples(rng,nhard,membership)
                a,y,loc=np.concatenate([a,x]),np.concatenate([y,z]),np.concatenate([loc,b])
            if paired:
                # Each minibatch includes both sides of a pair. Apply the
                # same rotation, camera and crop noise to both, so that
                # training cannot use a crop artifact to recognize an object.
                indices=rng.integers(len(controls.y),size=npairs)
                seed=rng.integers(2**32)
                for dataset in (controls,objects):
                    x,z,b=dataset.shape(indices,np.random.default_rng(seed))
                    a,y,loc=np.concatenate([a,x]),np.concatenate([y,z]),np.concatenate([loc,b])
            if num_glyph:
                g,z,_=glyphs.batch(rng,num_glyph)
                a=np.concatenate([a,g])
                y=np.concatenate([y,z])
        else:
            a,y,loc=glyphs.batch(rng,size)
        acc.append(model.fit_step(a,y,loc,lr,i))
        if i%args.report==0 or i==args.steps or i==100:
            log=[str(i),"elapsed","%.1fs"%(time.perf_counter()-start),"train","%.4f"%np.mean(acc)]
            acc.clear()
            score=1 if not dev else -1
            if dev:
                pred=np.concatenate([model.forward(batch) for batch,_,_ in dev])
                labels=np.concatenate([target for _,target,_ in dev])
                guess=pred[:,:7].argmax(axis=1) if is_shape else pred.argmax(axis=1)
                hit=guess==labels
                score=hit.mean()
                log.extend(["dev","%.4f"%score])
                if is_shape:
                    coords=np.concatenate([loc for _,_,loc in dev])
                    err=np.linalg.norm(coords[:,:2]-pred[:,7:9],axis=1)/9
                    log.extend(["center_p50/p90","%.3f/%.3f"%tuple(np.quantile(err,[.5,.9])),
                                "scale_log_mae","%.3f"%(np.abs(pred[:,9]-coords[:,2]).mean()/2.5)])
                    if args.kind=="refine":
                        score=.08*score-4*err.mean()-.18*np.abs(pred[:,9]-coords[:,2]).mean()
                    else:
                        score-=1.6*err.mean()+.1*np.abs(pred[:,9]-coords[:,2]).mean()
                if isinstance(valid,Dice):
                    log.extend(["per_type"]+["%.3f"%hit[types==j].mean()
                                            for j in range(1,7) if np.any(types==j)])
            if score>=best:
                best=score
                model.export(args.out,a)
                model.save(args.out.with_suffix(".npz"))
                log.append("saved")
            print(" ".join(log),flush=True)
    if cover:
        print("Synthetic updates",json.dumps(dict(zip(map(str,[args.dataset,*args.extra]),used.tolist()))))


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("kind",choices=["shape","token","refine"])
    p.add_argument("out",type=Path)
    p.add_argument("--dataset",type=Path)
    p.add_argument("--dev",type=Path)
    p.add_argument("--extra-dev",type=Path,nargs="+",default=[])
    p.add_argument("--extra",type=Path,nargs="+",default=[])
    p.add_argument("--interior",action="store_true")
    p.add_argument("--cubes",action="store_true",help="Increase true cube representation in non-die training")
    p.add_argument("--deep",action="store_true",help="Add a stride-one spatial layer before downsampling")
    p.add_argument("--engraved",action="store_true",help="Extra typefaces and simulated engraving edges")
    p.add_argument("--robust",action="store_true",help="Use stronger crop and camera variations")
    p.add_argument("--start",type=Path)
    p.add_argument("--verify-start",type=Path,help="Require the loaded NPZ to export to this ONNX before training")
    p.add_argument("--skip-corrupt",action="store_true",help="Omit damaged camera records when checking approvals")
    p.add_argument("--paired-sampling",action="store_true",help="Separate sampling from image augmentation")
    p.add_argument("--steps",type=int,default=8500)
    p.add_argument("--batch",type=int,default=64)
    p.add_argument("--seed",type=int,default=4279)
    p.add_argument("--lr",type=float,default=.002)
    p.add_argument("--glyph-ratio",type=float,default=.2)
    window=p.add_mutually_exclusive_group()
    window.add_argument("--context",action="store_true",help="Use a moderate margin around the expected numeral")
    window.add_argument("--wide",action="store_true",help="Read the numeral with wider surrounding context")
    p.add_argument("--photos",type=Path,help="Optional developer photos packed by pack_regions")
    p.add_argument("--holdout",help="Reviewed group to exclude, or 'all' only for deployment")
    p.add_argument("--photo-ratio",type=float,default=.06)
    p.add_argument("--focus-errors",action="store_true",help="Sample reviewed errors more often in assisted inputs")
    p.add_argument("--negatives",type=Path)
    p.add_argument("--paired",type=Path,nargs=2,metavar=("CONTROLS","OBJECTS"))
    p.add_argument("--extra-negative",type=Path,action="append",default=[])
    p.add_argument("--negative-ratio",type=float,default=.14)
    p.add_argument("--dev-size",type=int,default=1200)
    p.add_argument("--report",type=int,default=500)
    args=p.parse_args()
    if args.cubes and (args.kind!="shape" or not args.paired):
        p.error("Use --cubes with paired non-die training")
    if args.engraved and (args.kind!="token" or not args.dataset):
        p.error("--engraved requires a token run with labeled renders")
    if args.extra_dev and not args.dev:
        p.error("--extra-dev requires --dev")
    if args.steps<1 or args.report<1 or args.batch<(32 if args.kind=="token" else 16):
        p.error("Invalid iteration count or batch too small to export")
    stream(args,np.random.default_rng(args.seed))
