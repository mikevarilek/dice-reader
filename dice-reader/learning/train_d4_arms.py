"""Recognize upright inscriptions around an apex without assuming a yaw.

A local window is wider along the printed baseline than along its height.
The model learns when its x axis is roughly parallel to one of the three
baselines and when it is looking at the gap between inscriptions.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import time
import shutil
import subprocess
from tempfile import TemporaryDirectory
import numpy as np
from PIL import Image

from dice_network import Model, ARCH
from poly_data import load, get_pixels, grid, unit, soften
from train_face import ce
from augment_camera import capture, stream

ARCH["arms"]=(32,2,24,[(5,2,16),(4,2,32),(3,1,48),(4,1,128),(1,1,5)])


class Arms:
    def __init__(self,path,split):
        src=path
        index=json.loads((path/"index.json").read_text())
        if "sensor" in index:
            folders=[Path(p) for p in index["inputs"]]
            if len(folders)!=2:
                raise ValueError("Use a paired camera simulation of one Studio source")
            src=folders[0]
            if not (src/"index.json").is_file():
                src=path.parent/src.name
            index=json.loads((src/"index.json").read_text())
        images,labels=load(path,split)
        base=Path(index["folder"])
        if not (base/"labels.jsonl").is_file():
            # Older packed indexes predate the training data folder move.
            base=Path(__file__).resolve().parents[2]/"render-review"/("datasets" if split=="train" else "")/base.name
        ids=[]
        angles=[]
        self.boxes=[]
        for i,line in enumerate((base/"labels.jsonl").read_text(encoding="utf8").splitlines()):
            if labels[i,0]!=1:
                continue
            row=json.loads(line)
            if (row["source"]!="synthetic" or row["split"]!=split or
                row["roll_id"]!=index["rolls"][i] or row["dice_type"]!="d4" or
                row["value"]!=labels[i,1]-21):
                raise ValueError("Inconsistent d4 training source")
            quad=np.asarray([m["quad"] for m in row["marks"] if m["scoring"]])
            if quad.shape!=(3,4,2):
                raise ValueError("Expect three apex marks")
            x=quad[:,1]+quad[:,2]-quad[:,0]-quad[:,3]
            # Multiplication by three folds the baselines onto one direction.
            angles.append(np.angle(np.exp(3j*np.arctan2(x[:,1],x[:,0])).mean())/3)
            ids.append(i)
            self.boxes.append(row["die_xywh"])
        if not ids:
            raise ValueError("No d4s in source")
        self.rgb=images[ids]
        self.y=labels[ids]
        self.phase=np.asarray(angles,dtype='f')

    def webcam(self,seed):
        # Draw a fresh exposure without changing dataset membership. The smallest
        # tetrahedra tend to have only a few pixels per numeral stem.
        imgs=[]
        for i,pixels in enumerate(self.rgb):
            rng=stream(seed,str(i))
            target=rng.uniform(56,106)/self.y[i,4]
            im,_=capture(Image.fromarray(pixels),rng,min(target,1),True)
            imgs.append(np.asarray(im.resize((144,144),Image.Resampling.BICUBIC)))
        factor=144/self.rgb.shape[1]
        self.boxes=np.rint(np.asarray(self.boxes)*factor).astype(int).tolist()
        self.y[:,2:]*=factor
        self.rgb=np.asarray(imgs)

    def sample(self,ids,rng=None,turn=0):
        _,token,_,_,_,cx,cy,span=self.y[ids].T
        n=len(ids)
        if rng is not None:
            turn=rng.uniform(-np.pi,np.pi,n)
            cx+=span*rng.normal(0,.067,n).clip(-.19,.19)
            cy+=span*rng.normal(0,.067,n).clip(-.19,.19)
            span*=np.exp(rng.normal(0,.12,n).clip(-.29,.29))
        else:
            turn=np.full(n,turn,'f')
        u,v=grid(32)
        u=u*1.16
        v=v*.69+.274
        c=(span*np.cos(turn)).astype('f')[:,None]
        s=(span*np.sin(turn)).astype('f')[:,None]
        rgb=get_pixels(self.rgb,ids,cx[:,None]+c*u-s*v,cy[:,None]+s*u+c*v)
        if rng is not None:
            rgb*=rng.uniform(.69,1.3,(n,1,1))
            rgb+=rng.normal(0,7,(n,1,3))
            np.clip(rgb,0,255,out=rgb)
        l=(rgb[:,:,0]+2*rgb[:,:,1]+rgb[:,:,2])*.25
        a,b,d=rgb.transpose(2,0,1)
        chroma=np.maximum(np.maximum(a,b),d)-np.minimum(np.minimum(a,b),d)
        if rng is not None:
            strength=rng.uniform(0,.21,n)
            for data in (l,chroma):
                soften(data,32,strength)
                data+=rng.uniform(.15,4,(n,1))*rng.standard_normal(data.shape,dtype='f')
                data*=rng.choice([-1,1],(n,1))
            chroma[rng.random(n)<.16]=0
        patches=np.stack([unit(l,9),unit(chroma,12)],axis=-1).reshape(n,32,32,2)
        return patches,token.astype(int)-22,np.cos(3*(turn-self.phase[ids])).astype('f')


def evaluate(model,ds):
    ids=np.arange(len(ds.y))
    scores=np.zeros((len(ids),4))
    errors=[]
    for i in range(24):
        x,labels,phase=ds.sample(ids,turn=i*np.pi/12)
        pred=model.forward(x)
        p=np.exp(pred[:,:4]-pred[:,:4].max(1,keepdims=True))
        p/=p.sum(1,keepdims=True)
        scores+=p*np.exp(2*pred[:,4:].clip(-2,2))
        errors.append(np.abs(pred[:,4]-phase).mean())
    return (scores.argmax(1)==labels).mean(),np.mean(errors)


class RoutedEvaluation:
    """Score the changing branch through the Windows ML reader on dev crops."""
    def __init__(self, work, valid, small):
        self.branch="small" if small else "arms"
        self.folder=Path(work)
        project=Path(__file__).resolve().parents[1]
        self.runner=project/"out/evaluations/capture/CaptureChecks.exe"
        app=project/"out/capture/DiceReader"
        if not self.runner.is_file():
            raise ValueError("Build Capture before scoring d4 development checkpoints")
        for key in json.loads((project/"learning/studio_weights.json").read_text()):
            if key!=self.branch:
                shutil.copyfile(app/(key+".onnx"),self.folder/(key+".onnx"))
        self.source=self.folder/"tips.jsonl"
        self.expected=[]
        self.companions={f.name:sha256(f.read_bytes()).hexdigest() for f in self.folder.glob("*.onnx")}
        with self.source.open("x",encoding="utf8") as f:
            for ds in valid:
                for image,box,target in zip(ds.rgb,ds.boxes,ds.y,strict=True):
                    path=self.folder/f"{len(self.expected)}.png"
                    Image.fromarray(image).save(path)
                    x,y,w,h=map(round,box)
                    width,height=image.shape[1],image.shape[0]
                    box=[x,y,min(w,width-x),min(h,height-y)]
                    print(json.dumps(dict(image=str(path),box=box)),file=f)
                    self.expected.append(int(target[1])-21)

    def score(self,model,x,iteration):
        model.export(self.folder/self.branch,x)
        dest=self.folder/f"votes-{iteration}.jsonl"
        subprocess.run([self.runner,"--d4-dev",self.folder,self.source,dest],check=True,timeout=3600)
        votes=[json.loads(s) for s in dest.read_text(encoding="utf8").splitlines()]
        hits=wrong=routed=0
        for vote,expected in zip(votes,self.expected,strict=True):
            if vote["branch"]!=self.branch:
                continue
            routed+=1
            if vote["Accepted"]:
                if vote["Sides"]==4 and vote["Guess"]==expected:
                    hits+=1
                else:
                    wrong+=1
        self.count=routed
        if not routed:
            raise ValueError("No development samples reached the selected d4 branch")
        print(f"dev {self.branch} routed {routed}/{len(votes)}, correct {hits}, wrong {wrong}, withheld {routed-hits-wrong}",flush=True)
        # Prefer fewer accepted mistakes, then greater coverage. Other
        # branches are invariant across candidates and cannot earn credit.
        return -wrong,hits


def train(args,work):
    start=time.perf_counter()
    rng=np.random.default_rng(args.seed)
    model=Model("arms",rng)
    if args.start:
        model.load(args.start)
    train=[Arms(path,"train") for path in args.datasets]
    if args.webcam:
        for i,ds in enumerate(train):
            ds.webcam(args.seed+i)
    valid=[Arms(path,"dev") for path in args.dev]
    if args.webcam:
        for i,ds in enumerate(valid):
            ds.webcam(718205+i)
    w=np.sqrt([len(d.y) for d in train])
    print("train",*[len(d.y) for d in train],"dev",*[len(d.y) for d in valid],flush=True)
    args.out.parent.mkdir(parents=True,exist_ok=True)
    routed=RoutedEvaluation(work,valid,args.webcam)
    with args.out.with_suffix(".selection.jsonl").open("x",encoding="utf8") as log:
        print(json.dumps(dict(branch=routed.branch,companion_models=routed.companions,
                              checker=sha256(routed.runner.read_bytes()).hexdigest())),file=log)
    best=None
    accuracies=[]
    for i in range(1,args.steps+1):
        lr=args.lr*(.055+.945*.5*(1+np.cos(np.pi*i/args.steps)))*min(1,.2+i/120)
        ds=train[rng.choice(len(train),p=w/w.sum())]
        ids=rng.integers(len(ds.y),size=args.batch)
        x,labels,phase=ds.sample(ids,rng)
        pred=model.forward(x,True)
        # Steer classification effort to upright patches, without needing the
        # orientation of this letter to test the network on another image.
        factor=.15+1.85*((1+phase)*.5)**2
        delta=np.empty_like(pred)
        delta[:,:4]=ce(pred[:,:4],labels)*factor[:,None]
        delta[:,4]=.88*(pred[:,4]-phase)
        delta/=len(x)
        accuracies.append(np.average(pred[:,:4].argmax(1)==labels,weights=factor))
        for j in reversed(range(len(model.layers))):
            delta=model.layers[j].grad(delta,j>0)
        for layer in model.layers:
            layer.update(lr,i)
        if i in (100,args.steps) or i%args.report==0:
            result=np.array([evaluate(model,d) for d in valid])
            score=routed.score(model,x,i)
            selected=best is None or score>best
            print(i,"%.1fs"%(time.perf_counter()-start),"train %.4f"%np.mean(accuracies),
                  "dev",*[round(float(a),4) for a in result[:,0]],"angle %.4f"%result[:,1].mean(),
                  "saved" if selected else "",flush=True)
            accuracies.clear()
            with args.out.with_suffix(".selection.jsonl").open("a",encoding="utf8") as log:
                print(json.dumps(dict(update=i,wrong=-score[0],correct=score[1],
                                      routed=routed.count,total=len(routed.expected),selected=selected)),file=log)
            if selected:
                model.export(args.out,x)
                model.save(args.out.with_suffix(".npz"))
                best=score


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("out",type=Path)
    p.add_argument("--datasets",type=Path,nargs="+",required=True)
    p.add_argument("--dev",type=Path,nargs="+",required=True)
    p.add_argument("--start",type=Path)
    p.add_argument("--webcam",action="store_true")
    p.add_argument("--batch",type=int,default=64)
    p.add_argument("--steps",type=int,default=9100)
    p.add_argument("--seed",type=int,default=49730)
    p.add_argument("--lr",type=float,default=.0017)
    p.add_argument("--report",type=int,default=500)
    args=p.parse_args()
    if args.batch<24 or min(args.steps,args.report)<1:
        p.error("Invalid training parameters")
    with TemporaryDirectory() as work:
        train(args,work)
