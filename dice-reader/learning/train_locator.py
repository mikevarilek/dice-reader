"""Train a fully convolutional die locator with the reader's CPU CNN tools."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import random
import time

import numpy as np
from PIL import Image, ImageFilter

from dice_network import Model, Layer, patches
from locator_data import load


class Locator(Model):
    # 64 pixel receptive field, 8 pixel spacing. Training one site at a
    # time allows balanced sampling of rare objects and off-center negatives.
    def __init__(self, rng, near=False):
        self.near = near
        self.name = "locator"
        self.batch, self.depth, self.side = 1, 3, 64
        self.layers = []
        depth = 3
        channels = 7 if near else 6
        for k, stride, out in [(4,4,24), (4,2,40), (3,1,48), (3,1,64), (3,1,80), (1,1,channels)]:
            self.layers.append(Layer(rng, k, stride, depth, out, out != channels))
            depth = out

    def dense(self, a):
        for layer in self.layers:
            h, w = [(n-layer.k)//layer.s+1 for n in a.shape[1:3]]
            weight, bias = layer.folded()
            a = (patches(a, layer.k, layer.s) @ weight + bias).reshape(1,h,w,-1)
            if layer.hidden:
                np.maximum(a, 0, out=a)
        return a

    def train_batch(self, x, targets, step, lr):
        y = self.forward(x, True)
        prob = 1/(1+np.exp(-y[:,0].clip(-60,60)))
        delta = (y-targets[:,:y.shape[1]]).clip(-1,1)
        delta[:,0] = prob-targets[:,0]
        delta[targets[:,0] == 0,1:] = 0
        delta[:,1:5] *= 2.5
        # Localize lookalikes as well. A separate logit trained only on
        # centered objects estimates whether the proposal is a die.
        delta[:,5] = (1/(1+np.exp(-y[:,5].clip(-60,60)))-targets[:,5])*targets[:,0]
        if self.near:
            # A completely covered face is still a die. Keep the box and
            # learn the separate warning instead of treating it as empty.
            delta[:,6] = (1/(1+np.exp(-y[:,6].clip(-60,60)))-targets[:,6])*targets[:,0]
        delta /= len(x)
        for i in reversed(range(len(self.layers))):
            delta = self.layers[i].grad(delta, i>0)
        for layer in self.layers:
            layer.update(lr, step)
        return ((prob > .5) == (targets[:,0] > .5)).mean()

    def export_dense(self, dest, width=640, height=384):
        # The same convolution graph runs over every valid site in a frame.
        graph = self.onnx_bytes(spatial=(height,width))
        dest.write_bytes(graph)


class Sampler:
    def __init__(self, rows, images, seed):
        self.images = images
        self.items = []
        self.draws = [0]*len(images)
        self.rng = random.Random(seed)
        self.positive, self.negative, self.empty = [], [], []
        for i, r in enumerate(rows):
            scale = images[i].width/r["size"][0]
            if not r["boxes"] and not r["negatives"]:
                self.empty.append(i)
                self.items.append((0,i))
            for key, samples in [("boxes",self.positive), ("negatives",self.negative)]:
                for x,y,w,h in r[key]:
                    blocked = key=="boxes" and any(r.get("blocked",[]))
                    weight = 2 if "/locator-train-" in r["file"] else 1
                    if "/locator-near/" in r["file"]:
                        weight = 4 if blocked else 2
                    samples.extend([(i,(x+w/2)*scale,(y+h/2)*scale,w*scale,h*scale,blocked)]*weight)

                    self.items.append((3 if key=="boxes" else 1,samples[-1]))

    def sample(self, kind, forced=None):
        rng = self.rng
        target = (0,0,0,0,0,0,0)
        if kind == 0:
            i = forced if forced is not None else rng.choice(self.empty)
            im = self.images[i]
            span = rng.uniform(.12,.94)*im.height
            cx, cy = rng.random()*im.width, rng.random()*im.height
        else:
            i,cx,cy,w,h,blocked = forced if forced is not None else rng.choice(self.negative if kind == 1 else self.positive)
            im = self.images[i]
            size = rng.uniform(21,53)
            dx,dy = rng.uniform(-6,6),rng.uniform(-6,6)
            if kind == 2:
                # Offset from an actual die or zoom in on part of its body.
                if rng.random() < .25:
                    size = rng.uniform(8,15)
                elif rng.random() < .4:
                    size = rng.uniform(72,155)
                    dx,dy = rng.uniform(-24,24),rng.uniform(-24,24)
                else:
                    dx = rng.choice((-1,1))*rng.uniform(10,min(29,size*.76))
                    dy = rng.uniform(-14,14)
                    if rng.random() < .5:
                        dx,dy = dy,dx
            scale = size/max(w,h)
            span = 64/scale
            cx -= dx/scale
            cy -= dy/scale
            if kind != 2:
                target = (1,dx/8,dy/8,2*math.log(w*scale/32),2*math.log(h*scale/32),int(kind!=1),blocked)
        self.draws[i] += 1
        # Pad edge patches with black just as at inference.
        im = im.transform((64,64), Image.Transform.EXTENT,
                          (cx-span/2,cy-span/2,cx+span/2,cy+span/2),Image.Resampling.BILINEAR)
        rotate = rng.randrange(4)
        if rotate:
            im = im.transpose([Image.Transpose.ROTATE_90,Image.Transpose.ROTATE_180,
                               Image.Transpose.ROTATE_270][rotate-1])
            for _ in range(rotate):
                obj,x,y,w,h,die,blocked = target
                target = (obj,y,-x,h,w,die,blocked)
        if rng.random() < .55:
            im = im.filter(ImageFilter.GaussianBlur(rng.uniform(.25,.85)))
        return np.asarray(im), target

    def batch(self, n, rng, additions=()):
        # One of eight slots per category for each new population when available.
        samples = []
        for i in range(n):
            kind = i%6
            source = additions[i//6] if i//6<len(additions) else self
            pool = source.empty if kind==0 else source.negative if kind==1 else source.positive
            samples.append((source if pool else self).sample(kind))
        return self.encode(samples,rng)

    @staticmethod
    def encode(samples,rng):
        n=len(samples)
        x = np.array([s[0] for s in samples], dtype='f')
        y = np.array([s[1] for s in samples], dtype='f')
        x *= rng.uniform(.64,1.35,(n,1,1,1)).astype('f')
        x += rng.uniform(-12,12,(n,1,1,3)).astype('f')
        return x.clip(0,255)/128-1, y


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("out",type=Path)
    cli.add_argument("--steps",type=int,default=8000)
    cli.add_argument("--seed",type=int,default=44153)
    cli.add_argument("--session",action="append",default=[])
    cli.add_argument("--prints",type=int,default=0,help="Include locator-train-1 through this training batch")
    cli.add_argument("--start",type=Path,help="Continue from a compatible synthetic locator")
    cli.add_argument("--near",action="store_true",help="Train an additional obstruction warning")
    args = cli.parse_args()
    if args.prints < 0 or args.steps <= 0:
        cli.error("Use a positive step count and nonnegative batch count")
    train(args)


def train(args, *, matched=(), approved=(), installed=None):
    args.out.mkdir(parents=True,exist_ok=False)
    rows, images = load(args.out,args.session,args.prints,args.near,matched=matched,approved=approved)
    rng = np.random.default_rng(args.seed)
    base = len(rows)-len(approved)-sum(r.get("matched",False) for r in rows)
    sampler = Sampler(rows[:base],images[:base],args.seed)
    additions = []
    middle = len(rows)-len(approved)
    for first,last in [(base,middle),(middle,len(rows))]:
        if first<last:
            additions.append(Sampler(rows[first:last],images[first:last],args.seed+len(additions)+1))
    model = Locator(rng,args.near)
    if args.start:
        # Resume only from a recorded synthetic training population. An old
        # camera checkpoint could carry sets that have since been reserved.
        prior_recipe=json.loads((args.start.parent/"recipe.json").read_text())
        prior_manifest=args.start.parent/"training.jsonl"
        if (prior_recipe["sessions"] or prior_recipe.get("trial") or prior_recipe.get("prints",0)>args.prints or
                prior_recipe["hashes"]["training.jsonl"]!=sha256(prior_manifest.read_bytes()).hexdigest()):
            raise ValueError("Check the starting model's training population")
        allowed={(r["file"],r["sha256"]) for r in rows if r["source"]=="synthetic"}
        if any((r["file"],r["sha256"]) not in allowed for r in
               map(json.loads,prior_manifest.read_text().splitlines())):
            raise ValueError("Starting model used other training images")
        if args.near:
            prior = Locator(rng)
            prior.load(args.start)
            model.layers[:-1] = prior.layers[:-1]
            model.layers[-1].w[:,:6] = prior.layers[-1].w
            model.layers[-1].b[:6] = prior.layers[-1].b
        else:
            model.load(args.start)
    if installed and model.onnx_bytes(spatial=(384,640)) != installed.read_bytes():
        raise ValueError("Starting locator does not match the installed detector")
    start = time.monotonic()
    acc = []
    for step in range(1,args.steps+1):
        x,y = sampler.batch(48,rng,additions)
        lr = (.0007 if args.start else .0018)*(.1+.9*math.cos(step/args.steps*math.pi/2)**2)
        acc.append(model.train_batch(x,y,step,lr))
        if step%250 == 0 or step == args.steps:
            print(step,round(time.monotonic()-start,2),round(float(np.mean(acc)),4),flush=True)
            acc.clear()
        if step%2000 == 0 or step == args.steps:
            model.save(args.out/f"step-{step}.npz")
            model.export_dense(args.out/f"step-{step}.onnx")
    record = dict(seed=args.seed,steps=args.steps,sessions=args.session,prints=args.prints,
                  near=args.near,start=str(args.start) if args.start else None,
                  start_hash=sha256(args.start.read_bytes()).hexdigest() if args.start else None,
                  hashes={p.name:sha256(p.read_bytes()).hexdigest() for p in
                          [Path(__file__), Path(__file__).with_name("locator_data.py"),
                           Path(__file__).with_name("dice_network.py"),args.out/"training.jsonl",
                           *args.out.glob("step-*.*")]})
    if additions:
        record.update(trial=True, approved=len(approved), matched=middle-base)
        record["trial_draws"] = {row["file"]:count for row,count in
            zip(rows[base:],(n for source in additions for n in source.draws),strict=True)}
    (args.out/"recipe.json").write_text(json.dumps(record,indent=2))


if __name__ == "__main__":
    main()
