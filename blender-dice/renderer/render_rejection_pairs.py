"""Contrast genuine numbered dice with similarly printed objects in matched views."""
import argparse
from collections import Counter
from dataclasses import asdict
import json
import math
from pathlib import Path
import random
import sys
import time

import bpy
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import render_distractors as challenge
import render_dataset as studio
import dice_materials as materials
import render_polyhedra as p


# Every paired trial has the same location, yaw, lens, exposure, lamp positions
# and printed typeface. Non-dice retain their own geometry and floor height.
STYLES={
    "train": ("snow","milky","cold","bone","rime","biscuit","drift","frost",
              "canary","aqua","rouge","night"),
    "dev": ("chalk","ceramic","inkblue","midnight"),
}
# Base texture, frequency multiplier, light, camera distance, tilt, span,
# exposure and effective aperture. Distinct seeds give new UV phases.
RIGS={
    "train":{
        "grain": ("pepper",1.,"diffuse",38.,.054,13.9,.56,.18),
        "fibres": ("knit",.81,"window",29.,.13,12.7,.62,.24),
        "blocks": ("emboss",1.24,"softbox",43.,.033,14.5,.79,.15),
        "salt": ("pepper",.67,"desk",34.,.082,12.1,1.04,.27),
    },
    "dev":{
        "flecks": ("pepper",.83,"window",41.,.072,13.1,.61,.24),
        "stitch": ("knit",.64,"softbox",35.,.106,14.2,.57,.17),
        "leather": ("emboss",.91,"diffuse",31.,.04,12.8,.68,.22),
    },
}
NEGATIVES=("object",)*7+("coin","tile","token","chip","ball")
REASONS={k:challenge.TRAIN_CASES[k] for k in NEGATIVES}
REASONS.update(control="One unobstructed, settled die.")


def ground(rig,seed,recipe):
    origin,frequency=recipe[:2]
    mat=materials.ground(origin,seed)
    mat.name=rig
    uv=next(n for n in mat.node_tree.nodes if n.bl_idname=="ShaderNodeMapping")
    rng=random.Random(f"guard:{seed}:{rig}")
    uv.inputs["Rotation"].default_value[2]=rng.uniform(-math.pi,math.pi)
    uv.inputs["Location"].default_value=(rng.random(),rng.random(),0.)
    density=materials.GROUNDS[origin][2]*frequency
    uv.inputs["Scale"].default_value=(density,density,1.)
    return mat


def plan(split,seed,rig):
    rng=random.Random(f"guard:plan:{seed}:{rig}")
    styles=STYLES[split]
    rows=[(6,s,v) for s in styles for v in range(1,7)
          for _ in range(2 if split=="train" else 1)]
    for i,style in enumerate(styles):
        n=(8,12,20)[i%3]
        rows.append((n,style,rng.randint(1,n)))
    rng.shuffle(rows)
    cases=[]
    while len(cases)<len(rows):
        pool=list(NEGATIVES)
        rng.shuffle(pool)
        cases.extend(pool)
    return list(zip(rows,cases))


def number(props,font,text,color,h,height,dx=0.,dy=0.):
    v,faces=p.glyph_mesh(font,text)
    v=v*[height,height,.005]+[dx,dy,h+.004]
    props.part("Printed numeral",v,faces,color)


def keycap(props,rng,r,h,tint,ink,font,text):
    mode=rng.choice(("skirt","step","taper","taper"))
    top=rng.uniform(.67,.83)*r
    if mode=="step":
        # Compact stepped cap, including shallow broad-shouldered variants.
        props.box("Lower skirt",(0,0,h*.13),(r*2,r*2,h*.26),tint,.066)
        props.box("Upper cap",(0,0,h*.59),(r*1.89,r*1.89,h*.82),tint,.155)
        top=.78*r
    else:
        profiles=[(.96*r,0.),(r,.041),(r,.2*h),(.97*r,.22*h),
                  (top+.042,h-.043),(top,h)]
        if mode=="taper":
            profiles=[(.974*r,0.),(r,.041),(top+.037,h-.044),(top,h)]
        # Rounded square rings make a solid with beveled top and bottom lips.
        arc=8
        verts=[]
        for half,z in profiles:
            rad=min(.155,.19*half)
            for sx,sy,quarter in ((1,1,0),(-1,1,1),(-1,-1,2),(1,-1,3)):
                for angle in np.linspace(quarter*math.pi/2,(quarter+1)*math.pi/2,arc):
                    verts.append([sx*(half-rad)+rad*math.cos(angle),
                                  sy*(half-rad)+rad*math.sin(angle),z])
        width=arc*4
        faces=[tuple(reversed(range(width))),tuple(range(len(verts)-width,len(verts)))]
        for layer in range(len(profiles)-1):
            for i in range(width):
                a,b=layer*width+i,layer*width+(i+1)%width
                faces.append((a,b,b+width,a+width))
        props.part("Sculpted keycap",verts,faces,tint)
    if rng.random()<.24:
        number(props,font,text,ink,h,.69*top,-.29*top,.32*top)
    else:
        number(props,font,text,ink,h,rng.uniform(.85,1.39)*top)
    return mode


def prop_for(case,d,rng,project):
    props=challenge.Props(challenge.matrix(*d.center[:2],yaw=d.yaw))
    finish=materials.SETS[d.asset.style]
    tint,ink=finish.body,finish.paint
    font=finish.font
    text=str(d.value) if d.value<10 and rng.random()<.72 else str(rng.randrange(10))
    r=d.radius/math.sqrt(3)*rng.uniform(.895,1.115)
    h=rng.uniform(.153,.393)
    variant="plain"
    if case=="object":
        h=r*rng.uniform(.57,1.085)
        variant=keycap(props,rng,r,h,tint,ink,font,text)
    elif case=="tile":
        w=rng.uniform(1.42,2.07)*r
        props.box("Number tile",(0,0,h*.5),(w,2.09*r,h),tint,rng.uniform(.026,.075))
        number(props,font,text,ink,h,r*rng.uniform(.78,1.22))
    elif case=="coin":
        r*=1.1
        h=rng.uniform(.093,.173)
        tint,ink=rng.choice([("ae7749","f8dfb3"),("9e9c97","eae6de"),("b98140","321b0d"),
                              ("b4bfc9","263348"),("857e59","edd588")])
        props.lathe("Stamped coin",[(r-.024,0.),(r,.017),(r,h-.019),(r-.022,h),
                                    (r-.061,h),(r-.076,h-.023)],tint,metal=True)
        props.legend(text,font,1.09*r,h-.023,ink,True)
        for a in np.arange(18)*math.tau/18:
            props.lathe("Bead",[(.019,h-.024),(.014,h-.012)],ink,
                        challenge.matrix(.78*r*math.cos(a),.78*r*math.sin(a)),True,segments=8)
    elif case=="token":
        sides=rng.choice((5,6,8))
        variant=f"{sides}-gon"
        r*=1.16
        props.lathe("Game counter",[(r-.037,0.),(r,.037),(r,h-.037),(r-.037,h)],tint,segments=sides)
        number(props,font,text,ink,h,r*.946)
    elif case=="chip":
        r*=1.18
        props.lathe("Chip",[(r-.024,0.),(r,.024),(r,h-.024),(r-.024,h)],tint)
        for a in np.arange(8)*math.tau/8:
            props.box("Edge paint",(.83*r,0,h+.001),(.16*r,.24*r,.004),ink,
                      basis=challenge.matrix(yaw=a))
        props.lathe("Color panel",[(r*.613,h),(r*.60,h+.008)],ink)
        number(props,font,text,tint,h+.008,r*.788)
    elif case=="ball":
        angles=np.linspace(.045,math.pi-.61,37)
        profile=[(r*math.sin(a),r*(math.cos(.045)-math.cos(a))) for a in angles]
        h=profile[-1][1]
        body=props.lathe("Round counter",profile,tint)
        for f in body.data.polygons:
            f.use_smooth=len(f.vertices)==4
        props.lathe("Flat number panel",[(r*.54,h),(r*.526,h+.013)],ink)
        number(props,font,text,tint,h+.013,r*.669)
    else:
        raise ValueError(case)
    paired=case in ("object","tile","token") and rng.random()<.54
    if paired:
        for obj in props.objects:
            if obj.name.startswith("Printed numeral"):
                continue
            obj.data.materials[0]=d.asset.obj.data.materials[0]
    bpy.context.view_layer.update()
    vertices=np.array([tuple(o.matrix_world@v.co) for o in props.objects for v in o.data.vertices])
    p.require(abs(vertices[:,2].min())<1.e-5,"prop support")
    projected=project(vertices)
    p.require(projected.min()>6 and (projected<[project.w-6,project.h-6]).all(),"prop clipping")
    info=dict(prop="keycap" if case=="object" else case,variant=variant,
              font=font,text=text,color=tint,ink=ink,matched_resin=paired,
              anchor=d.center[:2].tolist(),yaw=d.yaw,xywh=p.base.box(projected))
    return props,info


def run(args):
    split=args.split
    styles=STYLES[split]
    rigs=RIGS[split]
    held={s for g in ("blind","clean","dozen") for s in materials.GROUPS[g]}
    if split=="train":
        held.update(STYLES["dev"])
        held.update(materials.GROUPS["soft"]+materials.GROUPS["dev"])
    fonts={materials.SETS[s].font.casefold() for s in styles}
    reserved={materials.SETS[s].font.casefold() for s in held}
    if set(styles)&held or fonts&reserved:
        raise ValueError("Guard materials or typefaces overlap a reserved set")
    plans={k:plan(split,args.seed,k) for k in rigs}
    if args.quick:
        plans={k:v[:12] for k,v in plans.items()}
    scene,floor,cam,lights,backend=studio.prepare(args)
    keys=sorted({(n,s) for plan_rows in plans.values() for (n,s,_),_ in plan_rows})
    assets={(n,s):studio.build_die(n,s,args.seed) for n,s in keys}
    if not args.plan:
        args.out.mkdir(parents=True,exist_ok=False)
        for folder in ("trays","masks"):
            (args.out/folder).mkdir()
    records=[]
    t0=time.monotonic()
    for rig,recipe in rigs.items():
        _,_,preset,distance,tilt,span,ev,aperture=recipe
        floor.active_material=ground(rig,args.seed,recipe)
        rng=random.Random(f"guard:rig:{args.seed}:{rig}")
        project=studio.camera(scene,cam,(768,512),(0.,0.,1.),tilt,distance,span,.51,aperture)
        illumination=studio.illuminate(scene,lights,rng,preset)
        scene.cycles.seed=rng.randrange(2**24)
        ref=f"trays/{split}_{rig}_empty.png"
        common=dict(empty_file=ref,rig=rig,group="guard",layout="standard",split=split,source="synthetic",
                    width=project.w,height=project.h,lighting=illumination,render_seed=scene.cycles.seed,
                    camera_position=project.camera.tolist(),camera_projection=project.matrix.tolist(),
                    lens=cam.data.lens,focus=cam.data.dof.focus_distance,fstop=cam.data.dof.aperture_fstop)
        def shot(case,pair_id,exposure,i=None,die=None,info=None):
            stem=f"{split}_{rig}_{case}"+("" if i is None else f"_{i:03d}")
            mask=np.zeros((project.h,project.w),np.uint8)
            scene.view_settings.exposure=exposure
            dice=[]
            if die is not None:
                for obj in [die.asset.obj,*die.asset.obj.children]:
                    obj.hide_render=False
                d=p.label(die,project,mask,1)
                pixels=int(mask.sum())
                d.update(readable=True,visible_fraction=1.,visible_pixels=pixels,
                         unobstructed_pixels=pixels,material_family=materials.SETS[die.asset.style].family,
                         scoring_rule="top",full_die_xywh=d["die_xywh"],full_mark_xywh=d["mark_xywh"])
                dice.append(d)
            row=dict(common,file=f"trays/{stem}.png",mask=f"masks/{stem}.png",challenge=case,
                     pair_id=pair_id,roll_id=f"guard_{args.seed}_{stem}",expected_count=int(case!="empty"),
                     physical_count=len(dice),dice=dice,arrangement=case,exposure=exposure,
                     reject_roll=case in NEGATIVES,reason=REASONS.get(case,"Empty reference."),prop=info or {})
            if not args.plan:
                scene.render.filepath=str((args.out/row["file"]).resolve())
                bpy.ops.render.render(write_still=True)
                p.base.mask_png(args.out/row["mask"],mask)
            records.append(row)
            if die is not None:
                for obj in [die.asset.obj,*die.asset.obj.children]:
                    obj.hide_render=True
            if len(records)%40==0:
                print(f"Guard checked {len(records)} frames in {time.monotonic()-t0:.2f}s",flush=True)
        shot("empty",f"guard_{args.seed}_{rig}_ref",ev)
        for i,((n,style,value),case) in enumerate(plans[rig]):
            pair=f"guard_{args.seed}_{split}_{rig}_{i:03d}"
            rng=random.Random(pair)
            x,y=rng.uniform(-.33,.33)*span,rng.uniform(-.177,.177)*span
            radius=studio.RADIUS[n]*rng.uniform(.849,1.122)
            die=p.pose(assets[n,style],value,x,y,rng.uniform(-math.pi,math.pi),radius)
            exposure=ev+rng.uniform(-.033,.033)
            shot("control",pair,exposure,i,die)
            props,info=prop_for(case,die,rng,project)
            shot(case,pair,exposure,i,info=info)
            props.clear()
    scene.render.use_persistent_data=False
    counts=Counter(r["challenge"] for r in records)
    if not args.plan:
        with (args.out/"scenes.jsonl").open("x",encoding="utf8") as scenes, \
             (args.out/"labels.jsonl").open("x",encoding="utf8") as labels:
            for row in records:
                scenes.write(json.dumps(row,separators=(",",":"),allow_nan=False)+"\n")
                if row["dice"]:
                    alias=dict(row)
                    alias.update(alias.pop("dice")[0])
                    labels.write(json.dumps(alias,separators=(",",":"),allow_nan=False)+"\n")
        meta=dict(studio=True,group="guard",split=split,layout="standard",seed=args.seed,rigs=rigs,
                  quick=args.quick,samples=args.samples,frames=len(records),backend=backend,
                  sides=sorted({n for n,s in keys}),categories=REASONS,counts=counts,
                  styles={s:asdict(materials.SETS[s]) for s in styles},blender=bpy.app.version_string,
                  assets={a.obj.name:dict(a.report,layout=a.layout) for a in assets.values()})
        (args.out/"settings.json").write_text(json.dumps(meta,indent=2)+"\n",encoding="utf8")
    print(f"Guard {split} complete in {time.monotonic()-t0:.2f}s",counts,flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--split",choices=tuple(STYLES),required=True)
    parser.add_argument("--seed",type=int,required=True)
    parser.add_argument("--samples",type=int,default=20)
    parser.add_argument("--quick",action="store_true")
    parser.add_argument("--cpu",action="store_true")
    parser.add_argument("--plan",action="store_true")
    args=parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    if args.out.exists() or args.seed<0 or args.samples<1:
        parser.error("Use a fresh output path, nonnegative seed and positive samples")
    args.cpu=args.cpu or args.plan
    args.raw=False
    args.group="guard"
    run(args)

