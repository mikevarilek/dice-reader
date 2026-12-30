"""A controlled 0, 15 and 30 degree camera sweep over the same 24 physical rolls."""
import argparse
from collections import Counter
from dataclasses import asdict
import io
from itertools import combinations
import json
import math
from pathlib import Path
import random
import sys
import time

import bpy
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import render_dataset as studio
import dice_materials as materials
import render_polyhedra as p


ANGLES=(0,15,30)
STYLES=("shell","lagoon","scarlet","citron","aqua","frost")
COUNT=24
WIDTH,HEIGHT=1440,960
DISTANCE=36.
SPAN=15.3
TARGET=(0.,0.,.97)
RIG="flannel"
EV=.63


def camera(scene,cam,degrees):
    """Orbit around a fixed point. Avoid the overhead track-to singularity."""
    radians=math.radians(degrees)
    scene.render.resolution_x,scene.render.resolution_y=WIDTH,HEIGHT
    cam.location=(0.,-DISTANCE*math.sin(radians),TARGET[2]+DISTANCE*math.cos(radians))
    cam.rotation_mode="XYZ"
    cam.rotation_euler=(radians,0.,0.)
    cam.data.sensor_width=36
    cam.data.lens=36*DISTANCE/SPAN
    cam.data.shift_x=cam.data.shift_y=0
    cam.data.dof.use_dof=True
    cam.data.dof.focus_distance=DISTANCE-.76
    cam.data.dof.aperture_fstop=cam.data.lens/160.
    view=p.Project(scene,cam)
    view.matrix=view.matrix.copy()
    view.camera=view.camera.copy()
    xy=view(np.asarray([TARGET,[0,1,TARGET[2]],[1,0,TARGET[2]]]))
    p.require(np.max(abs(xy[0]-[WIDTH/2,HEIGHT/2]))<.002,"optical axis misses target")
    p.require(xy[1,1]<xy[0,1] and xy[2,0]>xy[0,0],"inconsistent camera roll")
    return view


def visible(d,view):
    """Only reject geometry. Do not look at rendered colors or reader predictions."""
    eye=(view.camera-d.center)@d.rotation/d.radius
    for detail in d.asset.details:
        sight=eye-detail.center
        incidence=detail.normal@sight/np.linalg.norm(sight)
        # Avoid degenerate quads on tangent side faces. Every scoring mark,
        # including all three d4 repetitions, must face the camera.
        if abs(incidence)<.001 or (detail.mark.value==d.value and incidence<.036):
            return False
    return True


def position(assets,values,styles,views,rng):
    """Pick one spatial configuration that works from all three viewpoints."""
    shapes=[4]+rng.sample(list(p.SIDES[1:]),5)
    for _ in range(12):
        dice=[]
        boxes=[[] for _ in views]
        for n in shapes:
            asset=assets[n,styles[n]]
            radius=studio.RADIUS[n]*rng.uniform(.932,1.048)
            for attempt in range(1800 if n==4 else 130):
                x,y=rng.uniform(-5.59,5.59),rng.uniform(-3.32,3.32)
                if any(math.dist((x,y),other.center[:2])<=radius+other.radius+.065 for other in dice):
                    continue
                d=p.pose(asset,values[n],x,y,rng.uniform(-math.pi,math.pi),radius)
                if not all(visible(d,v) for v in views):
                    continue
                vertices=d.world(asset.shell)
                projected=[view(vertices) for view in views]
                if any(a.min()<20 or (a>=[WIDTH-20,HEIGHT-20]).any() for a in projected):
                    continue
                bounds=[p.base.box(a) for a in projected]
                if not all(studio.separation(b,c,23.) for b,others in zip(bounds,boxes) for c in others):
                    continue
                # The tetrahedron can be severely foreshortened in the third
                # view even when its face normals point toward the camera.
                if n==4:
                    try:
                        labels=[p.label(d,v,np.zeros((HEIGHT,WIDTH),np.uint8),1) for v in views]
                    except ValueError as ex:
                        if str(ex)!="Insufficient visible scoring marks":
                            raise
                        continue
                    if min(m["visible_ink_pixels"] for r in labels for m in r["marks"] if m["scoring"])<8:
                        continue
                for b,others in zip(bounds,boxes):
                    others.append(b)
                dice.append(d)
                break
            else:
                break
        if len(dice)==6:
            dice.sort(key=lambda d:d.asset.spec.sides)
            return [(d.asset,d.value,*d.center[:2],d.yaw,d.radius) for d in dice]
    raise RuntimeError("No complete matched roll fits the camera sweep")


def make_rolls(inventory,views,seed):
    # One randomized cyclic assignment per six rolls. Every material appears
    # once per roll, and exactly four times for each shape across all rolls.
    style_rng=random.Random(f"style:{seed}")
    values=studio.Coverage(seed,"camera-angle")
    rolls=[]
    for idx in range(COUNT):
        if idx%6==0:
            sequence=style_rng.sample(STYLES,6)
        palette={n:sequence[(j+idx)%6] for j,n in enumerate(p.SIDES)}
        roll={n:values.next_result(n) for n in p.SIDES}
        layout=position(inventory.assets,roll,palette,views,random.Random(f"placement:{seed}:{idx}"))
        rolls.append(layout)
    return rolls


def verify(rows_by_angle):
    ids=set()
    results=set()
    style_counts=Counter()
    summary={}
    for angle,rows in rows_by_angle.items():
        p.require(len(rows)==COUNT+1,"incomplete sweep")
        p.require(not rows[0]["dice"] and rows[0]["empty_file"]==rows[0]["file"],"no reference")
        minima=[]
        apex=[]
        local_angle=[]
        for idx,row in enumerate(rows):
            p.require(row["roll_id"] not in ids and row["split"]=="demo","roll identity")
            ids.add(row["roll_id"])
            p.require(row["empty_file"]==rows[0]["file"],"missing reference")
            p.require(row["camera_projection"]==rows[0]["camera_projection"],"camera moved within an angle")
            origin=np.array(row["camera_position"])
            ray=origin-TARGET
            tilt=math.degrees(math.atan2(np.linalg.norm(ray[:2]),ray[2]))
            p.require(abs(tilt-angle)<.0001 and abs(np.linalg.norm(ray)-DISTANCE)<.0001,"wrong orbit")
            first=rows_by_angle[0][idx]
            for field in ("pair_id","lighting","exposure","render_seed","lens","focus","fstop","rig"):
                p.require(row[field]==first[field],"unmatched "+field)
            if idx==0:
                continue
            dice=row["dice"]
            p.require(row["expected_count"]==len(dice)==6,"wrong count")
            p.require(tuple(int(d["dice_type"][1:]) for d in dice)==p.SIDES,"wrong shapes")
            for d,a in zip(dice,first["dice"]):
                for field in ("value","font","style","dice_type","mask_id","layout","radius","rotation","center","yaw"):
                    p.require(d[field]==a[field],"changed "+field)
                marks=[m for m in d["marks"] if m["scoring"]]
                p.require(len(marks)==(3 if d["dice_type"]=="d4" else 1),"invisible score")
                minima.extend(m["visible_ink_pixels"] for m in marks)
                if d["dice_type"]=="d4":
                    apex.extend(m["visible_ink_pixels"] for m in marks)
                    v=origin-d["center"]
                    local_angle.append(math.degrees(math.atan2(np.linalg.norm(v[:2]),v[2])))
                if angle==0:
                    results.add((d["dice_type"],d["value"]))
                    style_counts[d["dice_type"],d["style"]]+=1
            for a,b in combinations(dice,2):
                p.require(studio.separation(a["die_xywh"],b["die_xywh"],22.99),"projected contact")
                p.require(math.dist(a["center"][:2],b["center"][:2])>a["radius"]+b["radius"],"physical contact")
        p.require(min(minima)>=8,"insufficient projected paint")
        summary[f"{angle:02d}"]=dict(optical_axis_degrees=tilt,
              minimum_paint_pixels=min(minima),apex_pixels_median=float(np.median(apex)),
              d4_center_angle_range=[min(local_angle),max(local_angle)])
    p.require(len(results)==60,"not all values covered")
    p.require(len(style_counts)==36 and set(style_counts.values())=={4},"unbalanced styles")
    print("Verified paired geometry",summary,flush=True)
    return summary


class Sweep:
    def __init__(self,args):
        self.args=args
        self.root=args.out
        self.count=0
        self.start=time.monotonic()
        self.scene,self.ground,self.cam,self.lights,self.backend=studio.prepare(args)
        self.inventory=studio.Inventory(args)
        self.ground.active_material=materials.ground(RIG,args.seed)
        self.lighting=studio.illuminate(self.scene,self.lights,random.Random(args.light_seed),"diffuse")
        self.views={a:camera(self.scene,self.cam,a) for a in ANGLES}
        self.rolls=make_rolls(self.inventory,list(self.views.values()),args.pose_seed)

    def shot(self,angle,idx,layout,view):
        args=self.args
        dice=[p.pose(*params) for params in layout]
        stem=f"roll_{idx-1:03d}" if idx else "empty"
        seed=random.Random(f"sample:{args.sample_seed}:{stem}")
        empty="trays/empty.png"
        if args.plan:
            mask=np.zeros((HEIGHT,WIDTH),np.uint8)
            row=dict(file=f"trays/{stem}.png",empty_file=empty,split="demo",
                     pair_id=f"studio_angle_{args.seed}_{stem}",rig=RIG,
                     camera_position=view.camera.tolist(),camera_projection=view.matrix.tolist(),
                     lighting=self.lighting,render_seed=seed.randrange(2**24),exposure=EV,
                     lens=self.cam.data.lens,focus=self.cam.data.dof.focus_distance,
                     fstop=self.cam.data.dof.aperture_fstop,expected_count=len(dice),
                     dice=[p.label(d,view,mask,i) for i,d in enumerate(dice,1)])
        else:
            out=io.StringIO()
            studio.Session.shot(self,out,stem,RIG,dice,view,seed,self.lighting,EV,
                                "all" if idx else "empty",empty)
            row=json.loads(out.getvalue())
        row.update(roll_id=f"angle_{angle:02d}_{row['pair_id']}",angle_degrees=angle,
                   camera_target=TARGET,camera_distance=DISTANCE)
        return row

    def run(self):
        args=self.args
        batches={}
        if not args.plan:
            self.root.mkdir(exist_ok=False,parents=True)
        for angle in ANGLES:
            folder=self.root/f"{angle:02d}"
            args.out=folder
            if not args.plan:
                for sub in ("trays","crops","masks"):
                    (folder/sub).mkdir(parents=True)
            view=camera(self.scene,self.cam,angle)
            p.require(np.array_equal(view.matrix,self.views[angle].matrix),"camera changed")
            batches[angle]=[self.shot(angle,i,dice,view)
                            for i,dice in enumerate([[]]+self.rolls)]
        self.scene.render.use_persistent_data=False
        stats=verify(batches)
        if args.plan:
            return
        for angle,rows in batches.items():
            folder=self.root/f"{angle:02d}"
            meta=dict(seed=args.seed,pose_seed=args.pose_seed,light_seed=args.light_seed,sample_seed=args.sample_seed,
                      samples=args.samples,blender=bpy.app.version_string,backend=self.backend,
                      view_transform=self.scene.view_settings.view_transform,look=self.scene.view_settings.look,
                      denoiser=self.scene.cycles.denoiser,studio=True,group="angle",layout="standard",split="demo",
                      styles={s:asdict(materials.SETS[s]) for s in STYLES},sides=p.SIDES,rigs={RIG:materials.GROUNDS[RIG]},
                      poses=0,trays=COUNT,extra=0,large=False,all_types=True,quick=False,
                      mask_method="projected_walls",frames=len(rows),angle_degrees=angle,
                      assets={a.obj.name:dict(a.report,layout=a.layout) for a in self.inventory.assets.values()})
            (folder/"labels.jsonl").touch(exist_ok=False)
            with (folder/"scenes.jsonl").open("x",encoding="utf8") as dst:
                for row in rows:
                    dst.write(json.dumps(row,separators=(",",":"),allow_nan=False)+"\n")
            (folder/"settings.json").write_text(json.dumps(meta,indent=2)+"\n",encoding="utf8")
        (self.root/"angles.json").write_text(json.dumps(stats,indent=2)+"\n",encoding="utf8")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--samples",type=int,default=36)
    parser.add_argument("--seed",type=int,default=713429)
    parser.add_argument("--pose-seed",type=int,default=38172)
    parser.add_argument("--light-seed",type=int,default=809611)
    parser.add_argument("--sample-seed",type=int,default=4917)
    parser.add_argument("--plan",action="store_true",help="Check geometry without rendering or writing files")
    parser.add_argument("--cpu",action="store_true")
    args=parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    if args.samples<1 or min(args.seed,args.pose_seed,args.light_seed,args.sample_seed)<0:
        parser.error("Use positive samples and nonnegative seeds")
    if args.out.exists() and not args.plan:
        parser.error("Choose a fresh destination")
    args.cpu=args.cpu or args.plan
    args.group="angle"
    args.layout="standard"
    args.styles=STYLES
    args.raw=False
    studio.SPLITS["angle"]="demo"
    Sweep(args).run()

