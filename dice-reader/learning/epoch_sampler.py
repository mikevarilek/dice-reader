"""Coverage is measured on unshifted examples. Extra hard cases and offsets are separate."""
from collections import Counter, defaultdict
import json

import numpy as np

from capture_plan import RETRY
from dice_network import ARCH, Model
from locator_data import load
from poly_data import Dice
from review_jobs import read_json
from review_captures import require
from train_locator import Locator, Sampler


def schedule(items, batch, seed, focus=True):
    """Shuffle complete passes, then balance rare strata and add deliberate rejection crops."""
    require(items,"No eligible training inputs")
    rng=np.random.default_rng(seed)
    ids=list(range(len(items)))
    rng.shuffle(ids)
    extras=[]
    strata=defaultdict(list)
    positives=[]
    for i,item in enumerate(items):
        if item["real"]:
            # Keep identical budgets for paired uniform controls.
            extras.extend([i]*(item["weight"]-1))
        else:
            strata[tuple(item["group"])].append(i)
        if item["shift"]:
            positives.append(i)
    if extras and not focus:
        real=[i for i,item in enumerate(items) if item["real"]]
        control=np.random.default_rng([*np.atleast_1d(seed),499])
        extras=control.choice(real,len(extras)).tolist()
    # Give scarce camera examples additional transformed views, capped to
    # prevent the first few approvals dominating an otherwise synthetic run.
    real=[i for i,item in enumerate(items) if item["real"]]
    if real:
        budget=min(7*len(real),max(0,(len(items)-len(real))//7-len(real)))
        while budget:
            rng.shuffle(real)
            extras.extend(real[:budget])
            budget=max(0,budget-len(real))
    groups=list(strata.values())
    if groups:
        for j in rng.integers(len(groups),size=sum(map(len,groups))//4):
            extras.append(int(rng.choice(groups[j])))
    shifted=rng.choice(positives,len(positives)//6).tolist() if positives else []
    size=len(ids)+len(extras)+len(shifted)
    extras.extend(rng.choice(ids,(-size)%batch).tolist())
    order=[(i,False) for i in extras]+[(i,True) for i in shifted]
    rng.shuffle(order)
    # Mix sources inside batches. Every base example has one normal augmentation.
    order=[(i,False) for i in ids]+order
    rng.shuffle(order)
    return order


def make_model(key, rng, checkpoint, installed):
    if key=="locator":
        net=Locator(rng)
    else:
        kind="shape" if key=="guard" else key
        original=ARCH[kind]
        try:
            if kind=="shape":
                ARCH[kind]=(48,2,16,[(5,2,16),(4,2,32),(3,1,48),(4,2,72),(3,1,224),(1,1,10)])
            net=Model(kind,rng)
        finally:
            ARCH[kind]=original
    net.load(checkpoint)
    graph=net.onnx_bytes(spatial=(384,640)) if key=="locator" else net.onnx_bytes()
    require(graph==installed.read_bytes(),f"Checkpoint differs from {installed}")
    return net


class Trainer:
    def __init__(self,key,seed,start,installed,focus):
        self.key,self.seed,self.focus=key,seed,focus
        self.rng=np.random.default_rng(seed)
        self.model=make_model(key,self.rng,start,installed/(key+".onnx"))
        self.step=0
        self.items=[]
        self.sources=[]
        self.batch=48 if key=="locator" else 32

    def patches(self,paths):
        for path in paths:
            real=path.name in ("photos","no-die")
            negative=path.name=="no-die"
            split=("negative" if negative else "development") if real else "train"
            data=Dice(path,split,True,"all" if real else None)
            index=read_json(path/"index.json")
            weights=read_json(path/"priorities.json")["entries"] if real else None
            if real:
                require([r["roll"] for r in weights]==index["rolls"],"Stale priorities")
            for j in data.eligible:
                roll=index["rolls"][j]
                typ,value=map(int,data.y[j,:2])
                group=[path.name,typ,value]
                if not real:
                    group.extend(roll.split("_")[1:3])
                self.items.append(dict(real=real,source=path.name,index=int(j),roll=roll,group=group,
                    pool=len(self.sources),weight=weights[j]["weight"] if real else 1,shift=not negative,
                    tag=weights[j]["tag"] if real else "synthetic"))
            self.sources.append((data,negative))

    def scenes(self,cache,frames,folders,detail):
        rows,images=load(cache,[],4,False,matched=folders,approved=frames,detail=detail)
        self.sampler=Sampler(rows,images,self.seed)
        offsets=Counter()
        for i,(kind,sample) in enumerate(self.sampler.items):
            idx=sample[0] if kind else sample
            row=rows[idx]
            real=row["source"]=="camera"
            position=offsets[idx]
            offsets[idx]+=1
            tag=row["tags"][position] if row.get("tags") else "empty" if real else "synthetic"
            self.items.append(dict(real=real,source=row["source"],index=i,frame=idx,position=position,
                roll=row["roll"],session=row.get("session"),group=[kind,row["surface"],row.get("arrangement")],
                weight=RETRY.get(tag,1),tag=tag,shift=kind==3))

    def patches_batch(self,draws):
        chunks=defaultdict(list)
        for i,shift in draws:
            entry=self.items[i]
            chunks[entry["pool"]].append((entry["index"],shift))
        inputs=[]
        for pool,rows in chunks.items():
            data,negative=self.sources[pool]
            ids=np.array([i for i,_ in rows])
            if negative:
                inputs.append(data.hard_examples(self.rng,len(ids),ids=ids))
            else:
                method=data.token if self.key=="token" else data.shape
                inputs.append(method(ids,self.rng,rejects=np.array([s for _,s in rows])))
        return tuple(None if part[0] is None else np.concatenate(part) for part in zip(*inputs))

    def epoch(self,epoch,dest):
        order=schedule(self.items,self.batch,[self.seed,epoch],self.focus)
        counts=Counter()
        for i in range(0,len(order),self.batch):
            draws=order[i:i+self.batch]
            self.step+=1
            if self.key=="locator":
                samples=[]
                for j,shift in draws:
                    kind,sample=self.sampler.items[j]
                    samples.append(self.sampler.sample(2 if shift else kind,sample))
                x,y=self.sampler.encode(samples,self.rng)
                self.model.train_batch(x,y,self.step,.00015)
            else:
                x,y,loc=self.patches_batch(draws)
                self.model.fit_step(x,y,loc,.00010,self.step)
            counts.update(draws)
        require(all(counts[i,False] for i in range(len(self.items))),"Incomplete pass")
        stem=dest/self.key
        self.model.save(stem.with_suffix(".npz"))
        if self.key=="locator":
            self.model.export_dense(stem.with_suffix(".onnx"))
        else:
            self.model.export(stem,x)
        with stem.with_suffix(".jsonl").open("x",encoding="utf8") as file:
            for i,item in enumerate(self.items):
                print(json.dumps(dict(item,normal=counts[i,False],shifted=counts[i,True])),file=file)
        return dict(examples=len(self.items),real=sum(item["real"] for item in self.items),
                    draws=len(order),updates=len(order)//self.batch,seed=self.seed)
