"""Train a second opinion on local face structure, lettering and position.

The only inputs are image channels. A type prediction is an auxiliary task and
never a hint from metadata. Random rotation preserves print handedness.
"""
import argparse
from pathlib import Path
import time
import numpy as np

from poly_data import Dice, warp, get_pixels, shape_input
from dice_network import ARCH, Model

# 48 -> 22 -> 10 -> 8 -> 3 -> 1. Use the same inputs as the shape network.
ARCH["face"]=(48,2,16,[(5,2,16),(4,2,32),(3,1,40),(4,2,64),(3,1,224),(1,1,36)])
ARCH["apex"]=(48,2,16,[(5,2,16),(4,2,32),(3,1,40),(4,2,64),(3,1,128),(1,1,8)])


def ce(logits,labels):
    p=np.exp(logits-logits.max(1,keepdims=True))
    p/=p.sum(1,keepdims=True)
    p[np.arange(len(p)),labels]-=1
    return p


def sample(d,ids,rng,apex,dev=False):
    t,token,cx,cy,span,x,y,ms=d.y[ids].T
    n=len(t)
    a=rng.uniform(-np.pi,np.pi,n)
    # Deviations include the independent first-stage localization error.
    scatter=np.where((t==6)|(t==1),.166,.110)
    if dev:
        scatter*=.72
    dx,dy=np.clip(rng.normal(size=(2,n))*scatter,-.45,.45)*ms
    base=1.66 if apex else 1.84
    size=ms*base*np.exp(rng.normal(0,.148 if not dev else .10,n).clip(-.34,.39))
    if apex:
        # Include unrelated numbers and texture, not just four legal guesses.
        labels=np.maximum(token.astype(int)-22,0)
        reject=t!=1
        labels[reject]=4
    else:
        labels=token.astype(int)
        reject=np.zeros(n,bool)
    bad=rng.random(n)<(.0 if dev else .086)
    radius=rng.uniform(.76,1.50,n)*ms
    phi=rng.uniform(-np.pi,np.pi,n)
    dx[bad]=radius[bad]*np.cos(phi[bad])
    dy[bad]=radius[bad]*np.sin(phi[bad])
    labels[bad]=4 if apex else 21
    reject|=bad
    aspect=rng.uniform(.94,1.06,(n,1)).astype('f') if not dev else np.ones((n,1),'f')
    rgb=get_pixels(d.images,ids,*warp(48,x+dx,y+dy,size,a,aspect))
    photo=None if dev else rng
    if not dev:
        # Vary black level, white balance, ink clarity, lighting and compression noise.
        rgb=d.camera(rgb,rng)
        # Random channel drop prevents exclusive reliance on a single metal's hue.
        rows=np.flatnonzero(rng.random(n)<.14)
        rgb[rows]=rgb[rows,:,rng.integers(3,size=len(rows))][:,:,None]
    im=shape_input(rgb,photo)
    tx=-(dx*np.cos(a)+dy*np.sin(a))/aspect[:,0]
    ty=dx*np.sin(a)-dy*np.cos(a)
    loc=np.stack([9*tx/size,9*ty/size,2.5*np.log(ms*base/size)],axis=1).astype('f')
    return im,labels,t.astype(int),loc,reject


def stream(args):
    start=time.perf_counter()
    rng=np.random.default_rng(args.seed)
    apex=args.kind=="apex"
    model=Model(args.kind,rng)
    if args.start:
        model.load(args.start)
    sources=[Dice(p,"train",True) for p in args.datasets]
    valid=[Dice(p,"dev") for p in args.dev]
    weights=np.asarray([len(d.y)**.4 for d in sources])
    photo=Dice(args.photos,"development",True,args.holdout) if args.photos else None
    if photo and (apex or not np.all(photo.y[:,0]==2)):
        raise ValueError("Only numbered d6 photos are eligible, and only for the face reader")
    if not all(len(ds.groups[0])>0 for ds in sources):
        raise ValueError("Need d4 data in every synthetic source")
    dev=[]
    for d in valid:
        ids=np.arange(len(d.y)) if not apex else d.groups[0]
        valrng=np.random.default_rng(986)
        for i in range(0,len(ids),64):
            dev.append(sample(d,ids[i:i+64],valrng,apex,True))
    args.out.parent.mkdir(parents=True,exist_ok=True)
    best=-np.inf
    count=5 if apex else 26
    acc=[]
    for i in range(1,args.steps+1):
        lr=args.lr*(.06+.94*.5*(1+np.cos(np.pi*i/args.steps)))*min(1,.18+i/140)
        d=sources[rng.choice(len(sources),p=weights/weights.sum())]
        nreal=6 if photo else 0
        n=args.batch-nreal
        ids=d.sample(rng,n,True)
        take=int(n*(.88 if apex else .058))
        ids[:take]=rng.choice(d.groups[0],take)
        data=sample(d,ids,rng,apex)
        if photo:
            add=sample(photo,photo.sample(rng,nreal,True),rng,False)
            data=tuple(np.concatenate(pair) for pair in zip(data,add))
        images,labels,typ,loc,reject=data
        y=model.forward(images,True)
        acc.append((y[:,:count].argmax(1)==labels).mean())
        grad=np.empty_like(y)
        grad[:,:count]=ce(y[:,:count],labels)
        if not apex:
            grad[:,26:33]=.28*ce(y[:,26:33],typ)
        grad[:,-3:]=.42*(y[:,-3:]-loc).clip(-1.25,1.25)
        grad[reject,-3:]=0
        grad/=len(y)
        for j in reversed(range(len(model.layers))):
            grad=model.layers[j].grad(grad,j>0)
        for layer in model.layers:
            layer.update(lr,i)
        if i in (100,args.steps) or i%args.report==0:
            pred=np.concatenate([model.forward(row[0]) for row in dev])
            labels,types,loc=[np.concatenate([row[k] for row in dev]) for k in (1,2,3)]
            hit=pred[:,:count].argmax(1)==labels
            by=[hit[types==k].mean() for k in np.unique(types)]
            err=np.linalg.norm(pred[:,-3:-1]-loc[:,:2],axis=1)/9
            score=.55*hit.mean()+.45*np.mean(by)-.5*err.mean()
            print(i,"%.1fs"%(time.perf_counter()-start),"train %.4f"%np.mean(acc),
                "dev %.4f"%hit.mean(),"by_type",*[round(float(x),4) for x in by],
                "p90 %.4f"%np.quantile(err,.90),"saved" if score>=best else "",flush=True)
            if score>=best:
                best=score
                model.export(args.out,images)
                model.save(args.out.with_suffix(".npz"))
            acc.clear()


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("kind",choices=["face","apex"])
    p.add_argument("out",type=Path)
    p.add_argument("--datasets",nargs="+",type=Path,required=True)
    p.add_argument("--dev",nargs="+",type=Path,required=True)
    p.add_argument("--steps",type=int,default=14500)
    p.add_argument("--batch",type=int,default=64)
    p.add_argument("--report",type=int,default=500)
    p.add_argument("--seed",type=int,default=12944)
    p.add_argument("--lr",type=float,default=.0018)
    p.add_argument("--start",type=Path)
    p.add_argument("--photos",type=Path)
    p.add_argument("--holdout")
    args=p.parse_args()
    if min(args.steps,args.report)<1 or args.batch<16:
        p.error("Invalid batch, step or reporting interval")
    stream(args)
