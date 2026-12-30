"""Train a small rotation-augmented d6 numeral CNN with NumPy. No downloads."""
from pathlib import Path
import argparse
import csv
import json
import time

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parent
SIZE = 128
N = 24


def corpus(args):
    photos, targets = [], []
    def add(path, x, y, width, value):
        with Image.open(path) as im:
            photos.append(np.asarray(im.convert("RGB").resize((SIZE, SIZE), Image.Resampling.BILINEAR)))
        targets.append((x * SIZE, y * SIZE, width * SIZE, int(value)))
    if args.data != "real":
        for line in (args.batch / "labels.jsonl").read_text().splitlines():
            d = json.loads(line)
            assert d["split"] == "train" and d["dice_type"] == "d6" and d["source"] == "synthetic"
            x, y, w, h = d["mark_xywh"]
            add(args.batch / d["file"], (x+w/2)/320, (y+h/2)/320, max(w,h)/320, d["value"])
    if args.data != "synthetic":
        with (HERE/"d6_centers.csv").open() as f:
            for d in csv.DictReader(f):
                if d["appearance"] in args.exclude:
                    continue
                add(ROOT/"dice-image-set/real-images/d6"/d["filename"], float(d["x_fraction"]),
                    float(d["y_fraction"]), .197, Path(d["filename"]).stem[-1])
    if not photos:
        raise ValueError("No training photos")
    print("Training images", len(photos), args.data, "excluded real groups", args.exclude)
    return np.stack(photos), np.array(targets, dtype=np.float32)


def examples(images, targets, count, rng):
    # Sample across the full pose circle, keeping text handedness intact.
    idx = rng.integers(len(images), size=count)
    x,y,w,value = targets[idx].T
    theta = rng.uniform(0, 2*np.pi, count)
    scale = w * rng.uniform(1.32, 1.95, count)/N
    cx = x + rng.normal(0, .063, count)*w
    cy = y + rng.normal(0, .063, count)*w
    negative = rng.random(count) < .34
    dx,dy = rng.uniform(0,SIZE,(2,count))
    # Exclude accidental positives when sampling background and edges.
    negative &= np.hypot(dx-x,dy-y) > w*.84
    cx[negative],cy[negative],value[negative] = dx[negative],dy[negative],0
    c,s = (scale*np.cos(theta))[:,None], (scale*np.sin(theta))[:,None]
    u,v = np.meshgrid(np.arange(N)-(N-1)/2,np.arange(N)-(N-1)/2)
    u = u.reshape(1,-1)*rng.uniform(.90,1.1,(count,1))
    v = v.reshape(1,-1)
    xx = np.clip(cx[:,None] + c*u - s*v,0,SIZE-1).astype(np.int32)
    yy = np.clip(cy[:,None] + s*u + c*v,0,SIZE-1).astype(np.int32)
    rgb = images[idx[:,None],yy,xx].astype(np.float32)
    channel = rgb.var(axis=1).argmax(axis=1)
    a = rgb[np.arange(count),:,channel]
    a = a.reshape(count,N,N)
    # Simulated soft focus and sensor noise before patch normalization.
    blur = rng.uniform(0,.22,(count,1,1)).astype(np.float32)
    a[:,1:-1,1:-1] += blur*(a[:,2:,1:-1]+a[:,:-2,1:-1]+a[:,1:-1,2:]+a[:,1:-1,:-2]-4*a[:,1:-1,1:-1])
    a += rng.standard_normal(a.shape,dtype=np.float32)*rng.uniform(0,5,(count,1,1))
    a -= a.mean(axis=(1,2),keepdims=True)
    a /= a.std(axis=(1,2),keepdims=True).clip(6)
    a *= rng.choice([-1,1],(count,1,1))
    return a.clip(-3,3)[:,:,:,None], value.astype(int)


def windows(a,k):
    n,h,_,d = a.shape
    b = np.lib.stride_tricks.sliding_window_view(a,(k,k),axis=(1,2))[:,::2,::2]
    return np.ascontiguousarray(b.transpose(0,1,2,4,5,3)).reshape(-1,k*k*d)


def forward(a,p):
    x = windows(a,5)
    h = (x @ p[0] + p[1]).clip(0)
    y = windows(h.reshape(-1,10,10,12),4)
    j = (y @ p[2] + p[3]).clip(0)
    z = j.reshape(-1,16*24)
    k = (z @ p[4]+p[5]).clip(0)
    return k @ p[6]+p[7], (x,h,y,z,k)


def backward(delta, cache, p):
    x,h,y,z,k = cache
    dk = (delta @ p[6].T)*(k>0)
    dj = ((dk @ p[4].T)*(z>0)).reshape(-1,24)
    dy = (dj @ p[2].T).reshape(-1,4,4,4,4,12)
    dh = np.zeros_like(h).reshape(-1,10,10,12)
    for u in range(4):
        for v in range(4):
            dh[:,u:u+8:2,v:v+8:2] += dy[:,:,:,u,v]
    dh = dh.reshape(h.shape)*(h>0)
    return (x.T@dh,dh.sum(0), y.T@dj,dj.sum(0), z.T@dk,dk.sum(0), k.T@delta,delta.sum(0))


def train(args):
    start = time.monotonic()
    rng = np.random.default_rng(args.seed)
    images, targets = corpus(args)
    params = []
    for ni,no in [(25,12),(192,24),(384,96),(96,7)]:
        params.extend([rng.normal(0,(2/ni)**.5,(ni,no)).astype(np.float32),np.zeros(no,np.float32)])
    m,v = [[np.zeros_like(p) for p in params] for _ in range(2)]
    acc=[]
    for step in range(1,args.steps+1):
        a, labels = examples(images,targets,96,rng)
        logits, cache = forward(a,params)
        acc.append((logits.argmax(1)==labels).mean())
        prob = np.exp(logits-logits.max(1,keepdims=True))
        prob /= prob.sum(1,keepdims=True)
        prob[np.arange(len(labels)),labels] -= 1
        lr = .00012+.0015*(1+np.cos(step*np.pi/args.steps))/2
        for i,grad in enumerate(backward(prob/len(labels),cache,params)):
            m[i] *= .9
            m[i] += .1*grad
            v[i] *= .999
            v[i] += .001*grad**2
            params[i] -= lr*np.sqrt(1-.999**step)/(1-.9**step)*m[i]/(np.sqrt(v[i])+1e-8)
        if step%250==0 or step==args.steps:
            print(step,"training stream accuracy",round(np.mean(acc),3),"seconds",round(time.monotonic()-start,1),flush=True)
            acc.clear()
    args.out.parent.mkdir(parents=True,exist_ok=True)
    np.savez(args.out,*params,inputs=a[:8],expected=forward(a[:8],params)[0])


if __name__ == "__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--steps",type=int,default=4500)
    cli.add_argument("--seed",type=int,default=1609)
    cli.add_argument("--batch",type=Path,default=ROOT/"render-review/numbered-d6")
    cli.add_argument("--data",choices=["real","mixed","synthetic"],default="synthetic")
    cli.add_argument("--exclude",nargs="*",default=[])
    cli.add_argument("--out",type=Path,required=True)
    train(cli.parse_args())
