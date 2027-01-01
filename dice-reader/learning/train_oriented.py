"""A second pass for ambiguous printed numerals. Learn which way is up.

Start with the face network. Preserve its reading and type outputs but
replace location regression with an auxiliary direction estimate. Only one
scoring numeral is allowed in training, so d4s never enter this model.
"""
import argparse
import json
from pathlib import Path
import time
import numpy as np

from poly_data import Dice, warp, get_pixels, shape_input
from dice_network import Model
from train_face import ce


def source(path,role):
    data=Dice(path,role,True)
    index=json.loads((path/"index.json").read_text())
    if "sensor" in index:
        base=Path(index["inputs"][0])
        index=json.loads((base/"index.json").read_text())
    angles=np.full(len(data.y),np.nan,'f')
    count=0
    with (Path(index["folder"])/"labels.jsonl").open(encoding="utf8") as f:
        for i,line in enumerate(f):
            r=json.loads(line)
            if r["source"]!="synthetic" or r["split"]!=role or r["roll_id"]!=index["rolls"][i]:
                raise ValueError("Missing synthetic source or different order")
            count+=1
            if r["dice_type"]=="d4":
                continue
            m,=[m for m in r["marks"] if m["scoring"]]
            up=np.asarray(m["up"])
            if abs(np.linalg.norm(up)-1)>.002 or m["value"]!=r["value"]:
                raise ValueError("Invalid orientation or printed score")
            angles[i]=np.arctan2(up[0],-up[1])
    if count!=len(index["rolls"]):
        raise ValueError("Incomplete projected labels")
    data.angles=angles
    data.token_groups=[g[np.isfinite(angles[g])] for g in data.token_groups]
    data.token_groups=[g for g in data.token_groups if len(g)]
    return data


def sample(ds,ids,rng,train=True):
    t,mark,_,_,_,x,y,size=ds.y[ids].T
    n=len(ids)
    rot=rng.uniform(-np.pi,np.pi,n)
    delta=ds.angles[ids]-rot
    if train:
        close=rng.random(n)<.28
        delta[close]=rng.normal(0,.42,close.sum())
        rot=ds.angles[ids]-delta
    width=size*1.87*np.exp(rng.normal(0,.128 if train else .075,n).clip(-.28,.35))
    dx,dy=rng.normal(0,.10 if train else .06,(2,n)).clip(-.26,.26)*size
    aspect=rng.uniform(.91,1.09,(n,1)).astype('f') if train else 1
    bad=rng.random(n)<(.09 if train else 0)
    distance=rng.uniform(.70,1.45,n)*size
    a=rng.uniform(-np.pi,np.pi,n)
    dx[bad]=distance[bad]*np.sin(a[bad])
    dy[bad]=distance[bad]*np.cos(a[bad])
    mark[bad]=21
    rgb=get_pixels(ds.images,ids,*warp(48,x+dx,y+dy,width,rot,aspect))
    if train:
        rgb=ds.camera(rgb,rng)
    image=shape_input(rgb,rng if train else None)
    return image,mark.astype(int),t.astype(int),np.stack((np.cos(delta),np.sin(delta)),axis=1).astype("f"),bad


def train(args):
    start=time.perf_counter()
    rng=np.random.default_rng(args.seed)
    model=Model("face",rng)
    model.load(args.start)
    # Do not carry spatial outputs into the direction estimate.
    model.layers[-1].w[:,33:]=0
    model.layers[-1].b[33:]=0
    train=[source(p,"train") for p in args.datasets]
    w=np.asarray([sum(map(len,d.token_groups))**.5 for d in train])
    evalrng=np.random.default_rng(521391)
    dev=[]
    for path in args.dev:
        d=source(path,"dev")
        ids=np.flatnonzero(np.isfinite(d.angles))
        dev.extend(sample(d,ids[i:i+64],evalrng,False) for i in range(0,len(ids),64))
    print("Coverage",*[sum(map(len,d.token_groups)) for d in train],flush=True)
    true=np.concatenate([b[1] for b in dev])
    angle=np.concatenate([b[3] for b in dev])
    best=-1
    for i in range(1,args.steps+1):
        lr=args.lr*(.045+.955*.5*(1+np.cos(np.pi*i/args.steps)))*min(1,.33+i/95)
        d=train[rng.choice(len(train),p=w/w.sum())]
        ids=d.sample(rng,args.batch,True)
        x,labels,kind,phase,bad=sample(d,ids,rng)
        out=model.forward(x,True)
        grad=np.zeros_like(out)
        # Concentrate recognition on orientations near the printed baseline.
        factor=.20+1.6*((1+phase[:,0])*.5)**3
        factor[bad]=1.
        grad[:,:26]=ce(out[:,:26],labels)*factor[:,None]
        grad[:,26:33]=.12*ce(out[:,26:33],kind)
        grad[:,33:35]=.93*(out[:,33:35]-phase)
        grad[bad,26:]=0
        grad/=len(x)
        for j in reversed(range(len(model.layers))):
            grad=model.layers[j].grad(grad,j>0)
        for layer in model.layers:
            layer.update(lr,i)
        if i in (100,args.steps) or i%args.report==0:
            pred=np.concatenate([model.forward(b[0]) for b in dev])
            hit=pred[:,:26].argmax(1)==true
            err=np.linalg.norm(pred[:,33:35]-angle,axis=1).mean()
            upright=hit[angle[:,0]>.85].mean()
            score=.7*upright+.3*hit.mean()-.12*err
            print(i,"%.1fs"%(time.perf_counter()-start),"dev %.4f upright %.4f angle %.4f"%(hit.mean(),upright,err),
                  "saved" if score>=best else "",flush=True)
            if score>=best:
                model.export(args.out,x)
                model.save(args.out.with_suffix(".npz"))
                best=score


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("out",type=Path)
    p.add_argument("--datasets",type=Path,nargs="+",required=True)
    p.add_argument("--dev",type=Path,nargs="+",required=True)
    p.add_argument("--start",type=Path,required=True)
    p.add_argument("--batch",type=int,default=48)
    p.add_argument("--steps",type=int,default=6600)
    p.add_argument("--seed",type=int,default=37111)
    p.add_argument("--lr",type=float,default=.00074)
    p.add_argument("--report",type=int,default=550)
    train(p.parse_args())
