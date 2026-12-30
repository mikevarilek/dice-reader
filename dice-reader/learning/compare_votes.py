"""Development-only analysis of per-model evidence at actual predicted positions."""
import argparse
from collections import Counter
from math import hypot
from pathlib import Path
from summarize_predictions import read,bucket


def expected(r):
    v=int(r["value"])
    if r["sides"]=="4":
        return v+21
    return 0 if r["sides"]=="10" and v==10 else v


def compare(rows):
    rows=[r for r in rows if r["found"]=="True"]
    print("Boxed n. Each pair shows raw misses then wrong votes among scores at least 0.75")
    for sides,group in sorted(bucket(rows,"sides").items(),key=lambda kv:int(kv[0])):
        scores=[]
        for model in ("primary","face","alternate","tip"):
            data=[r for r in group if r[model]]
            if not data:
                continue
            wrong=[r for r in data if int(r[model])!=expected(r)]
            errors=sum(float(r[model+"_score"])>=.75 for r in wrong)
            scores.append(f"{model} {len(wrong)}/{errors}")
        print(f"d{sides:>2}",len(group),", ".join(scores))
    for key in ("type","local_type","guard_type","face_type"):
        valid=[r for r in rows if r[key]]
        if valid:
            print(key,"wrong",sum(r[key]!=r["sides"] for r in valid),"of",len(valid))
    for key in ("","face_","tip_"):
        err=sorted(hypot(float(r[key+"dx"]),float(r[key+"dy"])) for r in rows if r[key+"dx"])
        if err:
            print(key+"offset",*(round(err[int(len(err)*p)],3) for p in (.50,.90,.99)))


def vote(r,names):
    totals=Counter()
    rivals=Counter()
    for name in names:
        if not r[name]:
            continue
        t=int(r[name])
        s=float(r[name+"_score"])
        if t==21:
            continue
        totals[t]+=s
        rivals[t]=max(rivals[t],s)
    if not totals:
        return 21,0.,0.
    t,best=totals.most_common(1)[0]
    return t,best,max([s for v,s in rivals.items() if v!=t]+[0])


def investigate(rows,options):
    if not rows:
        return
    for names in options:
        g=[r for r in rows if r["primary"] and r["type"]==r["sides"]]
        votes=[(t==expected(r),s,a) for r in g for t,s,a in [vote(r,names)]]
        raw=sum(x for x,s,a in votes)
        print("+".join(names),"raw",raw,"/",len(g),end="  ")
        for bound in (1.,1.25,1.50,1.75):
            kept=[x for x,s,a in votes if s>=bound and a<.66]
            print(f"{bound:.2f}: {sum(kept)} correct {len(kept)-sum(kept)} wrong",end="  ")
        print()


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    p.add_argument("groups",nargs="+")
    p.add_argument("--crops",action="store_true")
    args=p.parse_args()
    if set(args.groups)-set("dev cal ex sensor new cam pilot pilotb".split()):
        p.error("Use only development and pilot images")
    rows=[]
    for group in args.groups:
        file=args.folder/(group+("-crops.csv" if args.crops else "-trays.csv"))
        rows.extend(read(file))
    compare(rows)
    investigate([r for r in rows if r["sides"]!="4"],
        [("primary","face"),("primary","alternate"),("face","alternate"),("primary","face","alternate")])
    investigate([r for r in rows if r["sides"]=="4"],
        [("primary","tip"),("face","tip"),("primary","face","alternate"),("primary","face","alternate","tip")])
