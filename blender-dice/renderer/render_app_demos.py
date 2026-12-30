"""Render startup artwork and a matching unreadable example. Demo split only."""
import argparse
from dataclasses import asdict
from itertools import combinations
import json
import math
from pathlib import Path
import random
import sys

import bpy
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import render_distractors as challenge
import render_dataset as studio
import dice_materials as materials
import render_polyhedra as p


# Assignment is independent of composition. The coordinates give a desired
# image-space box center and maximum dimension, plus yaw in degrees.
SCORES={4:3,6:3,8:3,10:4,12:7,20:20}
DESIGNS={
    "arc": {
        4: ("inkblue", 592, 233, 226, 21),
        6: ("garnet", 244, 203, 206, 17),
        8: ("aqua", 198, 547, 219, -16),
        10: ("citron", 893, 566, 211, 14),
        12: ("reef", 969, 209, 219, -12),
        20: ("shell", 536, 575, 248, -9),
    },
    "aurora": {
        4: ("ochre", 303, 564, 231, -12),
        6: ("pine", 933, 224, 204, -21),
        8: ("drift", 219, 228, 211, 10),
        10: ("frost", 584, 208, 212, 17),
        12: ("fruit", 669, 528, 222, 3),
        20: ("dusk", 987, 579, 248, 13),
    },
    "ember": {
        4: ("aqua", 232, 239, 222, 0),
        6: ("char", 304, 579, 215, 12),
        8: ("scarlet", 948, 198, 219, 22),
        10: ("indigo", 995, 543, 212, -21),
        12: ("shell", 640, 571, 224, -4),
        20: ("citron", 581, 215, 249, 12),
    },
    "jewel": {
        4: ("biscuit", 953, 583, 219, 30),
        6: ("citron", 631, 508, 212, -11),
        8: ("fruit", 574, 184, 205, -21),
        10: ("lagoon", 944, 236, 218, 18),
        12: ("frost", 213, 227, 214, -15),
        20: ("pine", 267, 570, 245, -16),
    },
}
SIZE=(1200,800)
SPAN=13.3


def place(asset,value,placement,project):
    _,x,y,width,angle=placement
    scale=SPAN/project.w
    center=np.array([x,y],float)
    xy=(center-np.array([project.w,project.h])/2)*[scale,-scale]
    radius=studio.RADIUS[asset.spec.sides]
    # Reproject the rounded shell rather than assuming a sphere. Small
    # translations and scale adjustments converge in a long-lens view.
    for _ in range(7):
        d=p.pose(asset,value,*xy,math.radians(angle),radius)
        shell=project(d.world(asset.shell))
        error=center-(shell.min(axis=0)+shell.max(axis=0))/2
        size=max(np.ptp(shell,axis=0))
        if np.linalg.norm(error)<.002 and abs(size-width)<.002:
            break
        xy+=error*[scale,-scale]
        radius*=width/size
    else:
        raise ValueError("Could not align die with demo layout")
    p.require(shell.min()>60 and (shell<np.array(SIZE)-60).all(),"frame margin")
    p.require(studio.top_visible(d,project),"foreshortened apex")
    return d


def cover_apex(d,project):
    """Size a matte paper disc on the actual rounded point of the d4.

    Intersect sight lines for the ink and aperture on all three scoring faces
    with the disc's lower plane. Add a few pixels of safety for lens blur.
    """
    p.require(d.asset.spec.sides==4,"Expected a d4")
    z=d.world(d.asset.shell)[:,2].max()
    center=np.r_[d.center[:2],z]
    marks=[m for m in d.asset.details if m.mark.value==d.value]
    p.require(len(marks)==3,"Expected three scoring inscriptions")
    local=np.vstack([m.ink+height*m.normal for m in marks for height in (0.,m.depth)])
    world=d.world(local)
    t=(z-world[:,2])/(project.camera[2]-world[:,2])
    at_plane=world+t[:,None]*(project.camera-world)
    radius=float(np.linalg.norm(at_plane-center,axis=1).max()+.036)
    props=challenge.Props(challenge.matrix(*center))
    props.lathe("Opaque paper disc",[(radius,0.),(radius,.009),(radius-.003,.012)],"111218",segments=128)
    bpy.context.view_layer.update()
    return props,dict(kind="matte_disc",center=center.tolist(),radius=radius)


def light(scene,lights,seed):
    meta=studio.illuminate(scene,lights,random.Random(seed),"lab")
    meta["preset"]="display"
    # Keep a cool edge reflection and a key away from the top-face specular.
    for lamp,data,power in zip(lights,meta["lights"],[713,211,148]):
        lamp.location.x*=1.31
        lamp.location.y*=1.31
        p.base.aim(lamp,(0,0,1.1))
        lamp.data.energy=power
        data.update(position=list(lamp.location),power=power)
    return meta


def run(args):
    if args.out.exists():
        raise ValueError("Choose a fresh directory")
    if args.seed<0 or args.samples<1:
        raise ValueError("Use a nonnegative seed and positive sample count")
    scene,ground,cam,lights,backend=studio.prepare(args)
    reserved={style for group in ("blind","clean","dozen") for style in materials.GROUPS[group]}
    selected={design:DESIGNS[design] for design in args.designs}
    keys=sorted({(n,v[0]) for spec in selected.values() for n,v in spec.items()})
    styles=sorted({s for _,s in keys})
    if reserved.intersection(styles):
        raise ValueError("Reserved styles may not be used in demo artwork")
    assets={(n,s):studio.build_die(n,s,args.seed) for n,s in keys}
    ground.active_material=materials.ground("flannel",args.seed)
    setup=light(scene,lights,args.seed)
    project=studio.camera(scene,cam,SIZE,(0,0,1.05),.035,54.,SPAN,.79,.113)
    scene.view_settings.exposure=.6
    scene.cycles.seed=args.seed
    common=dict(rig="flannel",split="demo",group="demos",layout="standard",source="synthetic",
                width=project.w,height=project.h,camera_position=project.camera.tolist(),
                camera_projection=project.matrix.tolist(),lens=cam.data.lens,focus=cam.data.dof.focus_distance,
                fstop=cam.data.dof.aperture_fstop,exposure=scene.view_settings.exposure,render_seed=args.seed,
                lighting=setup,empty_file="trays/empty.png")
    rows=[]
    def frame(name,kind,dice):
        for a,b in combinations(dice,2):
            p.require(math.dist(a.center[:2],b.center[:2])>a.radius+b.radius,"physical overlap")
        for d in dice:
            for obj in [d.asset.obj,*d.asset.obj.children]:
                obj.hide_render=False
        diagnostic=kind=="diagnostic"
        props=challenge.Props(challenge.matrix())
        prop=None
        if diagnostic:
            props,prop=cover_apex(dice[0],project)
        tree=challenge.prop_tree(props.objects)
        mask=np.zeros((project.h,project.w),np.uint8)
        labels=[]
        for code,d in enumerate(dice,1):
            record=p.label(d,project,np.zeros_like(mask),code)
            readable=not diagnostic or d.asset.spec.sides!=4
            visible=challenge.annotate(d,project,tree,mask,code,readable)
            p.require(visible["visible_fraction"]==float(readable),"unexpected paint visibility")
            for k in ("visible_fraction","visible_pixels","unobstructed_pixels","readable"):
                record[k]=visible[k]
            if not readable:
                for mark in record["marks"]:
                    if mark["scoring"]:
                        mark["unobstructed_ink_pixels"]=mark["visible_ink_pixels"]
                        mark["visible_ink_pixels"]=0
            record.update(material_family=materials.SETS[d.asset.style].family,
                          scoring_rule={4:"apex",10:"zero-ten"}.get(d.asset.spec.sides,"top"))
            labels.append(record)
        for a,b in combinations(labels,2):
            p.require(studio.separation(a["die_xywh"],b["die_xywh"],51),"insufficient label clearance")
        stem=name+"_"+kind if name else kind
        ident=f"studio_demos_{args.seed}_{stem}"
        row=dict(common,file=f"trays/{stem}.png",mask=f"masks/{stem}.png",roll_id=ident,pair_id=ident,
                 arrangement=kind,design=name,dice=labels,expected_count=len(dice),reject_roll=diagnostic,
                 prop=prop,expected_total=40 if kind=="startup" else None)
        if kind=="startup":
            p.require(sum(d.value for d in dice)==40,"wrong startup total")
        elif diagnostic:
            p.require(labels[3]["text"]=="0" and labels[3]["value"]==10,"wrong diagnostic d10")
            row.update(reason="An opaque disc covers all three scoring marks on the d4.")
        rows.append(row)
        if not args.plan:
            scene.render.filepath=str((args.out/row["file"]).resolve())
            bpy.ops.render.render(write_still=True)
            p.base.mask_png(args.out/row["mask"],mask)
        props.clear()
        for d in dice:
            for obj in [d.asset.obj,*d.asset.obj.children]:
                obj.hide_render=True
        print("Checked",stem,"with",sum(x["readable"] for x in labels),"visible results",flush=True)
    if not args.plan:
        args.out.mkdir(parents=True,exist_ok=False)
        for directory in ("masks","trays"):
            (args.out/directory).mkdir()
    frame("","empty",[])
    for name,design in selected.items():
        for kind in ("startup","diagnostic"):
            dice=[place(assets[n,design[n][0]],10 if kind=="diagnostic" and n==10 else score,
                        design[n],project) for n,score in SCORES.items()]
            frame(name,kind,dice)
    scene.render.use_persistent_data=False
    if not args.plan:
        meta=dict(seed=args.seed,samples=args.samples,split="demo",group="demos",studio=True,
                  rigs={"flannel":materials.GROUNDS["flannel"]},layout="standard",sides=tuple(SCORES),
                  styles={name:asdict(materials.SETS[name]) for name in styles},frames=len(rows),designs=selected,
                  blender=bpy.app.version_string,backend=backend,denoiser=scene.cycles.denoiser,
                  assets={a.obj.name:dict(a.report,layout=a.layout) for a in assets.values()})
        (args.out/"labels.jsonl").touch(exist_ok=False)
        with (args.out/"scenes.jsonl").open("x",encoding="utf8") as f:
            for row in rows:
                f.write(json.dumps(row,separators=(",",":"),allow_nan=False)+"\n")
        (args.out/"settings.json").write_text(json.dumps(meta,indent=2)+"\n",encoding="utf8")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--seed",type=int,default=27438)
    parser.add_argument("--samples",type=int,default=128)
    parser.add_argument("--designs",nargs="+",choices=tuple(DESIGNS),default=list(DESIGNS))
    parser.add_argument("--plan",action="store_true")
    parser.add_argument("--cpu",action="store_true")
    args=parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    if len(set(args.designs))!=len(args.designs):
        parser.error("Choose each design at most once")
    args.cpu=args.cpu or args.plan
    args.group="demos"
    args.raw=False
    run(args)

