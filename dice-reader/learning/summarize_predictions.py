"""Summarize Check.exe poly outputs. Threshold sweeps are for development only."""
import argparse
import csv
from collections import Counter
from pathlib import Path
import statistics

def bucket(rows,key):
    groups={}
    for row in rows:
        groups.setdefault(row[key],[]).append(row)
    return groups

def is_true(v):
    return str(v).lower()=="true"

def matched(row):
    return is_true(row['found'])

def joint(row):
    return row['type']==row['sides'] and row['guess']==row['value']

def count(rows,predicate):
    return sum(bool(predicate(row)) for row in rows)

def pct(a,b):
    return f"{100*a/b:.1f}" if b else "-"

def summary(name,rows):
    found=[r for r in rows if matched(r)]
    sent=[r for r in found if is_true(r["accepted"])]
    right=count(sent,joint)
    offsets=[(float(r["dx"])**2+float(r["dy"])**2)**.5 for r in found]
    p90=sorted(offsets)[int(len(offsets)*.9)] if offsets else 0.
    return (f"{name:12} {len(rows):5} {len(found):5} "
            f"{count(found,lambda r:r['type']==r['sides']):5} "
            f"{count(found,joint):5} {count(rows,lambda r:r['oracle']==r['value']):5} "
            f"{right:5} {len(sent)-right:5} {len(rows)-len(sent):5} "
            f"{pct(right,len(sent)):>6} {pct(len(sent),len(rows)):>6} {p90:.3f}")

def read(path):
    with path.open(encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f))

def describe(path,dev=False):
    data=read(path)
    print(path)
    print("group            n found shape joint guide right wrong  skip  prec% cover%  p90")
    print(summary("all",data))
    for field in ("sides","style","rig"):
        for name,group in bucket(data,field).items():
            print(summary("d"+name if field=="sides" else name,group))
    confusions=Counter((r['sides'],r['type']) for r in data if matched(r) and r['sides']!=r['type'])
    bad=Counter((r['sides']+"/"+r['value'],r['type']+"/"+r['guess'])
                for r in data if is_true(r['accepted']) and not joint(r))
    print("type mistakes",confusions.most_common(10))
    print("wrong accepted",bad.most_common(10))
    print("refusals",Counter(r['reason'] for r in data if r['reason']))
    if dev:
        candidates=[r for r in data if matched(r) and int(r['guess'])>0 and int(r['type'])>0
                    and r["reason"] not in ("Move the camera closer","Die too small","Possible non-die")
                    and float(r["px"])*float(r["ratio"])>=9]
        for threshold in (.5,.65,.75,.80,.85,.9,.95,.98):
            sent=[r for r in candidates if min(float(r['type_score']),float(r['token_score']))>=threshold]
            print(f"  {threshold:.2f} both scores. sent {len(sent)} wrong {len(sent)-count(sent,joint)}")
    print()

def rolls(path):
    rows=read(path)
    for rig,group in [("all",rows)]+list(bucket([dict(row,rig=row['file'].split('/')[-1].split('_')[0]) for row in rows],"rig").items()):
        nonempty=[r for r in group if int(r['expected'])]
        scored=[r for r in nonempty if r['total']]
        correct=count(scored,lambda r:is_true(r['exact']))
        print(f"{rig:10} {len(nonempty):4} rolls  exact {correct}  wrong {len(scored)-correct}  unresolved {len(nonempty)-len(scored)}")
    print("issues",Counter(r["problem"] for r in rows if r["problem"] and int(r["expected"])).most_common(8))

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument("prefix",type=Path)
    p.add_argument("--dev",action="store_true",help="Show candidate score thresholds for development data")
    args=p.parse_args()
    for name in ("crops","trays","rolls"):
        src=Path(f"{args.prefix}-{name}.csv")
        if src.exists():
            if name=="rolls":
                rolls(src)
            else:
                describe(src,args.dev)
