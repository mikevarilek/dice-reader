"""Render six numbered shapes with paired trays, varied resin, optics and illumination."""
import argparse
import collections
from dataclasses import asdict, replace
import json
import math
from pathlib import Path
import random
import sys
import time

import bpy
import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import render_d6 as base
import render_polyhedra as p
import dice_materials as m
import camera_profiles as webcam

RADIUS={4:1.44,6:1.54,8:1.38,10:1.285,12:1.34,20:1.5}
SPLITS=dict(a="train",b="train",c="train",tip="train",stone="train",print="train",soft="dev",dev="dev",
            blind="test",clean="test",dozen="test",lab="demo")
SURFACES={
    "a": ("linen","suede","oak","cream","felt","denim"),
    "b": ("oak","felt","cream","denim","linen","suede"),
    "c": ("emboss","knit","pepper"),
    "tip": ("linen","oak","cream","emboss","pepper"),
    "stone": ("flannel","umber"),
    "print": ("knit","emboss","flannel"),
    "soft": ("emboss","pepper"),
    "dev": ("slate","velour"),
    "blind": ("onyx","walnut","wool"),
    "clean": ("pad",),
    "dozen": ("ashwood","baize","granite","storm"),
    "lab": ("lab",),
}


def build_die(sides, style, variant, layout="standard"):
    profile=m.finish(sides,style,variant)
    asset=p.build_die(sides,style,variant,layout,profile=profile,material_factory=m.materials)
    m.foil(asset,variant)
    return asset


def instance(asset):
    """Linked geometry, independent transforms. Allows a matching pair of d6s."""
    obj=asset.obj.copy()
    bpy.context.collection.objects.link(obj)
    for decoration in asset.obj.children:
        twin=decoration.copy()
        twin.parent=obj
        bpy.context.collection.objects.link(twin)
    return replace(asset,obj=obj)


def prepare(args):
    scene, ground, cam, key=base.setup(args)
    backend="CPU"
    if scene.cycles.device=="GPU":
        prefs=bpy.context.preferences.addons["cycles"].preferences
        if "OPTIX" in {t[0] for t in prefs.get_device_types(bpy.context)}:
            candidates=prefs.get_devices_for_type("OPTIX")
            if any(c.type=="OPTIX" for c in candidates):
                prefs.compute_device_type="OPTIX"
                for c in candidates:
                    c.use=c.type=="OPTIX"
        backend=prefs.compute_device_type
    scene.cycles.max_bounces=8
    scene.cycles.transmission_bounces=6
    scene.cycles.glossy_bounces=4
    scene.cycles.diffuse_bounces=2
    scene.cycles.sample_clamp_indirect=2.5
    scene.cycles.use_denoising=not args.raw
    if not args.raw:
        scene.cycles.denoiser="OPTIX" if backend=="OPTIX" else "OPENIMAGEDENOISE"
        scene.cycles.denoising_input_passes="RGB_ALBEDO_NORMAL"
    if args.group=="c":
        scene.view_settings.view_transform="Standard"
        scene.view_settings.look="None"
    else:
        scene.view_settings.view_transform="AgX"
        scene.view_settings.look="AgX - Medium High Contrast"
    scene.render.image_settings.compression=18
    lights=[key]
    for name in ("Window strip","Fill"):
        bpy.ops.object.light_add(type="AREA")
        light=bpy.context.object
        light.name=name
        lights.append(light)
    return scene,ground,cam,lights,backend


def illuminate(scene, lights, rng, preset):
    """Three soft sources, varying temperature, apparent size and direction."""
    warm,cool=rng.choice([("ffecdd","ebf2ff"),("fff5eb","bcd8ff"),("ffdae3","d5f6ff"),
                         ("fffdf4","eae8ff"),("e7f1ff","ffddc5")])
    a=rng.uniform(-math.pi,math.pi)
    k=rng.uniform(.8,1.25)
    if preset=="webcam":
        lamps,ambient=webcam.lamps(rng,a,warm,cool)
    elif preset=="tent":
        # A broad key, opposing softbox and pale bounce fill reduce the
        # brightness steps between adjacent facets of white dice.
        lamps=[(8.6,a,10.,9.,9.,335*k,warm),(8.,a+2.8,8.,7.4,8.9,290,cool),
               (8.7,a-1.49,7.,6.8,8.,168,"fffaf7")]
        ambient=rng.uniform(.55,.93)
    elif preset=="lab":
        # A softbox displaced slightly from the camera gives all sprites a
        # short cast shadow, without mirroring the lamp on their top faces.
        a=2.26
        lamps=[(5.6,a,11,6.,5.,550,"fff6ee"),(7.,a+2.7,7.,1.6,5.,172,"dfedff"),
               (6.,a-1.56,9.,5.,5.,115,"fff9f5")]
        ambient=.38
    elif preset=="diffuse":
        lamps=[(7.,a,11.,7.,8.,516*k,warm),(8.,a+2.5,8.,5.,6.,225,cool),
               (6.,a-1.7,9.,6.,6.,146,"fff8f1")]
        ambient=.36
    elif preset=="desk":
        lamps=[(5.,a,8.,3.4,3.5,358*k,warm),(7.5,a+2.5,5.,1.2,4.,76,cool),
               (4.,a-1.7,9.,6.,5.,103,cool)]
        ambient=.165
    elif preset=="window":
        lamps=[(8.,a,9.,6.4,9.,660*k,cool),(7.,a-2.5,5.,2.,4.7,111,warm),
               (6.,a+2.,9.,5.3,5.3,154,warm)]
        ambient=.31
    else:
        lamps=[(6.,a,9.,6.8,4.1,464*k,warm),(7.5,a+2.25,5.,1.65,6.,147,cool),
               (6.,a-1.71,7.,6.,6.,125,"fff6ee")]
        ambient=.26
    details=[]
    for lamp,(r,az,z,w,h,energy,tint) in zip(lights,lamps):
        lamp.location=(r*math.cos(az),r*math.sin(az),z)
        base.aim(lamp,(0,0,1.1))
        lamp.data.shape="RECTANGLE"
        lamp.data.size=w
        lamp.data.size_y=h
        lamp.data.energy=energy
        lamp.data.color=base.color(tint)[:3]
        details.append(dict(position=list(lamp.location),size=[w,h],power=energy,hex_color=tint))
    world=scene.world.node_tree.nodes["Background"]
    world.inputs["Strength"].default_value=ambient
    world.inputs["Color"].default_value=(.885,.925,1.,1.)
    return dict(preset=preset,lights=details,ambient=ambient)


def camera(scene,cam,size,at,tilt,distance,span,focus_offset,aperture):
    scene.render.resolution_x,scene.render.resolution_y=size
    p.aim_camera(cam,at,tilt,distance)
    cam.data.lens=36.*distance/span
    cam.data.dof.focus_distance=distance-focus_offset
    # Crops emulate cutting a small rectangle from a frame. Scale the virtual
    # lens and f-number together so magnification does not enlarge the aperture.
    cam.data.dof.aperture_fstop=(cam.data.lens/1000.)/aperture
    return p.Project(scene,cam)


def crop_camera(scene,cam,d,rng):
    tilt=rng.triangular(.008,.169,.078) if d.asset.spec.sides==4 else rng.triangular(.008,.428,.154)
    distance=rng.uniform(17,38)
    offset=rng.triangular(-.41,1.83,.91)
    aperture=rng.uniform(.115,.47)
    fraction=rng.triangular(.4,.855,.61)
    if d.asset.style in m.GROUPS["c"]:
        tilt,fraction,offset,aperture=webcam.reading_view(rng,d.asset.spec.sides,d.asset.style)
    elif d.asset.style in m.PRINT_FONTS:
        tilt=rng.uniform(.008,.176) if d.asset.spec.sides==4 else rng.triangular(.014,.365,.118)
        distance=rng.uniform(20.,50.)
        fraction=rng.uniform(.407,.814)
        aperture=rng.uniform(.12,.38)
    elif d.asset.style in m.GROUPS["stone"]:
        tilt=rng.triangular(.002,.112,.024)
        distance=rng.uniform(51.,91.)
        fraction=rng.uniform(.418,.752)
        aperture=rng.uniform(.13,.38)
    elif d.asset.style in m.TIP_FONTS:
        tilt=rng.uniform(.012,.207)
        fraction=rng.uniform(.385,.846)
        aperture=rng.uniform(.087,.425)
    project=camera(scene,cam,(320,320),d.center,tilt,distance,4.3,offset,aperture)
    shell=project(d.world(d.asset.shell))/320.
    ratio=fraction/max(np.ptp(shell,axis=0))
    cx,cy=((shell.min(axis=0)+shell.max(axis=0))/2-.5)*ratio
    jitter=min(.112,.5*(1.-fraction)-.04)
    cam.data.lens*=ratio
    cam.data.dof.aperture_fstop*=ratio
    cam.data.shift_x=cx+rng.uniform(-jitter,jitter)
    cam.data.shift_y=-cy+rng.uniform(-jitter,jitter)
    return p.Project(scene,cam)


def tray_camera(scene,cam,rng,width,large=False,clean=False):
    tilt=rng.uniform(.018,.05) if clean else rng.uniform(.025,.136)
    distance=rng.uniform(30,41)
    span=rng.uniform(17.4,18.8) if large else rng.uniform(13.9,15.1 if clean else 17.6)
    return camera(scene,cam,(width,2*width//3),(0,0,.97),tilt,distance,span,
                  rng.uniform(.07,1.26),rng.uniform(.11,.36))


def lab_camera(scene,cam,size):
    return camera(scene,cam,size,(0,0,.94),.019,69.,size[0]/55.,.765,.13)


def separation(box,other,gap):
    x,y,w,h=box
    a,b,c,d=other
    return x+w+gap<a or a+c+gap<x or y+h+gap<b or b+d+gap<y


def top_visible(d,project):
    if d.asset.spec.sides!=4:
        return True
    eye=(project.camera-d.center)@d.rotation/d.radius
    cosine=[]
    for mark in d.asset.details:
        if mark.mark.value==d.value:
            v=eye-mark.center
            cosine.append(mark.normal@v/np.linalg.norm(v))
    return min(cosine)>.075 and sorted(cosine)[1]>.191


def scatter(roll,project,rng,centered=False,min_gap=0.):
    # Intersect rays through the requested image locations with a plane just
    # above the table. Confirm all bounds against the posed shell itself.
    z=.95
    h=project.matrix[[0,1,3],:]
    inv=np.linalg.inv(np.column_stack((h[:,0],h[:,1],h[:,3]+h[:,2]*z)))
    def xy(u,v):
        r=inv@[u,v,1.]
        return r[0]/r[2],r[1]/r[2]
    ordered=sorted(roll,key=lambda item:item[0].spec.sides!=4)
    scale=rng.uniform(.89,.975) if len(roll)>6 else rng.uniform(.90,1.07)
    gap=max(min_gap,rng.uniform(.002,.031)*project.w)
    for attempt in range(24):
        dice,boxes=[],[]
        if attempt==7:
            scale*=.94
            gap=max(min_gap,gap*.55)
        for asset,value in ordered:
            radius=RADIUS[asset.spec.sides]*scale*rng.uniform(.97,1.035)
            for trial in range(90):
                if centered and trial<48:
                    x,y=xy(rng.triangular(-.77,.77,0),rng.triangular(-.74,.74,0))
                else:
                    x,y=xy(rng.uniform(-.89,.89),rng.uniform(-.827,.827))
                if any(math.hypot(x-d.center[0],y-d.center[1])<radius+d.radius+.035 for d in dice):
                    continue
                d=p.pose(asset,value,x,y,rng.uniform(-math.pi,math.pi),radius)
                if not top_visible(d,project):
                    continue
                hull=project(d.world(asset.shell))
                if hull.min()<7 or (hull>=[project.w-7,project.h-7]).any():
                    continue
                box=base.box(hull)
                if not all(separation(box,b,gap) for b in boxes):
                    continue
                boxes.append(box)
                dice.append(d)
                break
            else:
                break
        if len(dice)==len(roll):
            rng.shuffle(dice)
            return dice
    raise RuntimeError("No non-overlapping tray layout found")


class Coverage:
    """Stratify held-out throws independent of the camera and scene RNG.

    Three of every type in each shuffled block allow repeats. The 72-tray
    recipe gives at least eight full blocks even before single-type rolls,
    intentional pairs and complete sets. Shuffle the numbers separately.
    """
    def __init__(self,seed,rig):
        self.rng=random.Random(f"studio:coverage:{seed}:{rig}")
        self.shapes=[]
        self.values=collections.defaultdict(list)

    def shapes_for(self,count):
        while len(self.shapes)<count:
            block=list(p.SIDES)*3
            self.rng.shuffle(block)
            self.shapes.extend(block)
        result=self.shapes[:count]
        del self.shapes[:count]
        return result

    def next_result(self,sides):
        if not self.values[sides]:
            self.values[sides]=list(range(1,sides+1))
            self.rng.shuffle(self.values[sides])
        return self.values[sides].pop()


class Inventory:
    def __init__(self,args):
        self.assets={}
        self.styles=args.styles
        self.group=args.group
        self.sides=(4,) if self.group=="tip" else getattr(args,"sides",None) or p.SIDES
        self.instances=collections.defaultdict(list)
        for j,style in enumerate(args.styles):
            layout=args.layout if args.layout!="mixed" else ("standard","reflected","scrambled")[j%3]
            for sides in self.sides:
                a=build_die(sides,style,args.seed,layout)
                self.assets[sides,style]=a
                self.instances[sides,style].append(a)

    def roll(self,index,rng,all_types,large_count=0,coverage=None):
        # Count cycles through 1..6. Include mixed sets, a single matching
        # colorway, and runs of the same die, down to two identical results.
        count=index%5+2 if self.group=="soft" else index%6+1
        mode=(index//(5 if self.group=="soft" else 6))%6
        if self.group=="dozen":
            # Every other scene doubles the whole set. Every third pair
            # coordinates all the finishes, cycling through the inventory.
            copies=1+index%2
            types=list(p.SIDES)*copies
            cohort=index//2
            if cohort%3==0 or len(self.styles)==1:
                styles=[self.styles[(cohort//3)%len(self.styles)]]*len(types)
                kind="matching"
            elif cohort%3==1 and copies==2:
                a,b=rng.sample(self.styles,2)
                styles=[a]*6+[b]*6
                kind="two_sets"
            else:
                styles=[self.styles[k%len(self.styles)] for k in range(len(types))]
                rng.shuffle(styles)
                kind="mixed"
        elif large_count:
            types=list(p.SIDES)+rng.choices(p.SIDES,k=large_count-len(p.SIDES))
            styles=rng.choices(self.styles,k=large_count)
            kind="large"
        elif all_types or (count==6 and mode==0):
            types=list(p.SIDES)
            styles=(rng.sample(self.styles,6) if len(self.styles)>=6 else rng.choices(self.styles,k=6))
            kind="all"
        elif mode==1:
            types=coverage.shapes_for(count) if coverage else rng.choices(p.SIDES,k=count)
            styles=[rng.choice(self.styles)]*count
            kind="matching"
        elif mode==2:
            types=[rng.choice(p.SIDES)]*count
            styles=rng.choices(self.styles,k=count)
            kind="same_type"
        else:
            types=coverage.shapes_for(count) if coverage and mode!=4 else rng.choices(p.SIDES,k=count)
            styles=rng.choices(self.styles,k=count)
            kind="mixed"
            if mode==4 and count>=2:
                types[1],styles[1]=types[0],styles[0]
                kind="pair"
        roll=[]
        seen=collections.Counter()
        for k,(s,style) in enumerate(zip(types,styles)):
            key=(s,style)
            while len(self.instances[key])<=seen[key]:
                self.instances[key].append(instance(self.assets[key]))
            asset=self.instances[key][seen[key]]
            if k==1 and kind=="pair" and index%2==1:
                value=roll[0][1]
            else:
                value=coverage.next_result(s) if coverage else rng.randint(1,s)
            roll.append((asset,value))
            seen[key]+=1
        return roll,kind


class Session:
    def __init__(self,args):
        self.args=args
        args.out.mkdir(parents=True,exist_ok=False)
        for folder in ("masks","crops","trays"):
            (args.out/folder).mkdir()
        self.scene,self.ground,self.cam,self.lights,backend=prepare(args)
        self.inventory=Inventory(args)
        self.start=time.monotonic()
        self.count=0
        self.meta=dict(seed=args.seed,samples=args.samples,blender=bpy.app.version_string,backend=backend,
                       view_transform=self.scene.view_settings.view_transform,look=self.scene.view_settings.look,
                       denoiser=self.scene.cycles.denoiser if not args.raw else None,
                       studio=True,group=args.group,layout=args.layout,split=SPLITS[args.group],
                       styles={name:asdict(m.SETS[name]) for name in args.styles},sides=self.inventory.sides,
                       rigs={k:m.GROUNDS[k] for k in args.rigs},poses=args.poses,trays=args.trays,
                       extra=args.extra,large=args.large,all_types=args.all_types,quick=args.quick,mask_method="projected_walls",
                       assets={a.obj.name:dict(a.report,layout=a.layout) for a in self.inventory.assets.values()})
        if args.extra_d4:
            self.meta["extra_d4"]=args.extra_d4
        print("Studio",backend,self.meta["denoiser"],"running",args.out,flush=True)

    def shot(self,out,stem,rig,dice,project,rng,lighting,exposure,kind,empty=None):
        scene,cam,args=self.scene,self.cam,self.args
        file=("crops/" if kind=="crop" else "trays/")+stem+".png"
        mask_file="masks/"+stem+".png"
        mask=np.zeros((project.h,project.w),dtype=np.uint8)
        scene.view_settings.exposure=exposure
        scene.cycles.seed=rng.randrange(2**24)
        labels=[]
        for code,d in enumerate(dice,1):
            d.asset.obj.hide_render=False
            for obj in d.asset.obj.children:
                obj.hide_render=False
            record=p.label(d,project,mask,code)
            record.update(material_family=m.SETS[d.asset.style].family,
                          scoring_rule={4:"apex",10:"zero-ten"}.get(d.asset.spec.sides,"top"))
            labels.append(record)
        scene.render.filepath=str((args.out/file).resolve())
        bpy.ops.render.render(write_still=True)
        base.mask_png(args.out/mask_file,mask)
        pair_id=f"studio_{args.group}_{args.seed}_{stem}"
        row=dict(file=file,mask=mask_file,rig=rig,roll_id=f"{args.layout}_{pair_id}",pair_id=pair_id,
                 layout=args.layout,source="synthetic",split=SPLITS[args.group],width=project.w,height=project.h,
                 lens=cam.data.lens,focus=cam.data.dof.focus_distance,exposure=exposure,
                 fstop=cam.data.dof.aperture_fstop,lighting=lighting,render_seed=scene.cycles.seed,
                 camera_position=project.camera.tolist(),camera_projection=project.matrix.tolist(),
                 group=args.group,arrangement=kind)
        if kind=="crop":
            row.update(labels[0])
            if empty:
                row.update(empty_file=empty)
        else:
            row.update(dice=labels,empty_file=empty or file,expected_count=len(labels))
        out.write(json.dumps(row,separators=(",",":"),allow_nan=False)+"\n")
        out.flush()
        for d in dice:
            d.asset.obj.hide_render=True
            for obj in d.asset.obj.children:
                obj.hide_render=True
        self.count+=1
        if self.count%20==0:
            print(f"Studio wrote {self.count} in {time.monotonic()-self.start:.2f}s",flush=True)
        return file

    def lab(self,labels,scenes):
        args,scene,cam=self.args,self.scene,self.cam
        rng=random.Random(args.seed)
        self.ground.active_material=m.ground("lab",args.seed)
        light=illuminate(scene,self.lights,rng,"lab")
        exposure=.62
        for name,size in (("tray",(1200,800)),("crop",(320,320))):
            project=lab_camera(scene,cam,size)
            empty=self.shot(scenes,"lab_"+name+"_empty","lab",[],project,rng,light,exposure,"empty")
        for (sides,style),asset in self.inventory.assets.items():
            for i in range(args.poses):
                for value in range(1,2 if args.quick else sides+1):
                    stem=f"lab_{style}_d{sides}_{i:03d}_{value:02d}"
                    yaw=random.Random(f"{args.seed}:{stem}").uniform(-math.pi,math.pi)
                    radius=RADIUS[sides]*(1.04 if sides in (6,8) else 1.015)
                    d=p.pose(asset,value,0,0,yaw,radius)
                    self.shot(labels,stem,"lab",[d],project,rng,light,exposure,"crop",empty)

    def trays(self,scenes,rig):
        args,scene,cam=self.args,self.scene,self.cam
        if not args.trays:
            return
        clean=args.group in ("clean","soft","stone")
        coverage=Coverage(args.seed,rig) if SPLITS[args.group]=="test" else None
        dozen=args.group=="dozen"
        block=args.trays if dozen else 12
        for i in range(args.trays+(4 if args.large else 0)):
            large_count=(7+i-args.trays) if i>=args.trays else 0
            if (i%block==0 and i<args.trays) or i==args.trays:
                name=f"{rig}_{i//block:03d}"
                if large_count:
                    name+="_large"
                rng=random.Random(f"studio:trays:{args.seed}:{name}")
                preset="diffuse" if clean else rng.choice(("desk","window","softbox"))
                if args.group=="c":
                    preset="webcam"
                elif args.group=="stone":
                    preset="tent"
                elif dozen:
                    preset={"ashwood":"window","baize":"diffuse","granite":"softbox","storm":"desk"}[rig]
                light=illuminate(scene,self.lights,rng,preset)
                if dozen:
                    # A slightly longer lens keeps peripheral d4 tips visible.
                    project=camera(scene,cam,(args.width,2*args.width//3),(0,0,.97),rng.uniform(.034,.091),
                                   rng.uniform(41,53),rng.uniform(18.9,20.),rng.uniform(.4,1.),rng.uniform(.14,.29))
                    exposure=rng.uniform(.48,.79)+(.29 if preset=="desk" else 0.)
                else:
                    project=tray_camera(scene,cam,rng,args.width,bool(large_count),clean)
                    exposure=rng.uniform(.2,.88)
                empty=self.shot(scenes,name+"_empty",rig,[],project,rng,light,exposure,"empty")
            roll,kind=self.inventory.roll(i,rng,args.all_types,large_count,coverage)
            dice=scatter(roll,project,rng,centered=(i%5 in (0,2)),min_gap=.009*args.width if dozen else 0.)
            self.shot(scenes,f"{rig}_tray_{i:04d}",rig,dice,project,rng,light,exposure+rng.uniform(-.04,.04),kind,empty)

    def crops(self,labels,rig):
        args,scene,cam=self.args,self.scene,self.cam
        for (sides,style),asset in self.inventory.assets.items():
            times=args.poses+{4:2*args.extra+args.extra_d4,20:args.extra}.get(sides,0)
            for i in range(times):
                for value in range(1,2 if args.quick else sides+1):
                    stem=f"{rig}_{style}_d{sides}_{i:03d}_{value:02d}"
                    rng=random.Random(f"studio:crop:{args.seed}:{stem}")
                    yaw=rng.uniform(-math.pi,math.pi)
                    radius=RADIUS[sides]*rng.uniform(.923,1.09)
                    d=p.pose(asset,value,rng.uniform(-3,3),rng.uniform(-1.92,1.92),yaw,radius)
                    preset="webcam" if args.group=="c" else rng.choice(("desk","window","softbox"))
                    if args.group=="soft":
                        preset="diffuse"
                    elif args.group=="stone":
                        preset=rng.choice(("tent","tent","diffuse"))
                    elif args.group=="print":
                        preset=rng.choice(("diffuse","diffuse","window","softbox","tent","desk"))
                    elif args.group=="tip":
                        preset=rng.choice((preset,"diffuse","webcam","softbox"))
                    light=illuminate(scene,self.lights,rng,preset)
                    project=crop_camera(scene,cam,d,rng)
                    exposure=rng.triangular(-.31,1.37,.59)
                    if args.group=="c":
                        exposure=rng.triangular(-.49,1.28,.52)+(.78 if style=="sunbeam" else 0.)
                    elif args.group=="stone":
                        exposure=rng.triangular(-.82,.92,.17)
                    self.shot(labels,stem,rig,[d],project,rng,light,exposure,"crop")

    def run(self):
        args=self.args
        with (args.out/"labels.jsonl").open("x",encoding="utf-8") as labels, \
             (args.out/"scenes.jsonl").open("x",encoding="utf-8") as scenes:
            if args.group=="lab":
                self.lab(labels,scenes)
            else:
                for rig in args.rigs:
                    self.ground.active_material=m.ground(rig,args.seed)
                    self.trays(scenes,rig)
                    self.crops(labels,rig)
        self.scene.render.use_persistent_data=False
        self.meta.update(frames=self.count,render_seconds=time.monotonic()-self.start)
        (args.out/"settings.json").write_text(json.dumps(self.meta,indent=2),encoding="utf-8")
        print(f"Studio complete, {self.count} images in {self.meta['render_seconds']:.2f}s",flush=True)


def parse():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--group",choices=GROUP_NAMES,required=True)
    parser.add_argument("--seed",type=int,required=True)
    parser.add_argument("--styles",type=lambda s:s.split(","))
    parser.add_argument("--rigs",type=lambda s:s.split(","))
    parser.add_argument("--sides",type=lambda s:tuple(map(int,s.split(","))),
                        help="Optional shape subset for crop-only proofs, e.g. 4,6,20.")
    parser.add_argument("--poses",type=int,default=1)
    parser.add_argument("--trays",type=int,default=12)
    parser.add_argument("--extra",type=int,default=0,help="Extra d20 passes. Each adds two extra d4 passes too.")
    parser.add_argument("--extra-d4",type=int,default=0,help="Additional d4 crop passes only.")
    parser.add_argument("--samples",type=int,default=24)
    parser.add_argument("--width",type=int,default=960)
    parser.add_argument("--layout",choices=("standard","reflected","scrambled","mixed"),default="standard")
    parser.add_argument("--all-types",action="store_true")
    parser.add_argument("--large",action="store_true",help="Append one tray each of 7, 8, 9 and 10 dice per rig.")
    parser.add_argument("--quick",action="store_true",help="Render only value 1 for each crop style and shape.")
    parser.add_argument("--cpu",action="store_true")
    parser.add_argument("--raw",action="store_true",help="Skip the final RGB denoising pass.")
    args=parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    for key,allowed in (("styles",m.GROUPS[args.group]),("rigs",SURFACES[args.group])):
        selected=getattr(args,key) or allowed
        if len(set(selected))!=len(selected) or not set(selected)<=set(allowed):
            parser.error(f"--{key} allows a subset of {allowed}")
        setattr(args,key,list(selected))
    if min(args.seed,args.poses,args.trays,args.extra,args.extra_d4)<0 or args.samples<1 or args.width<768 or args.width%3:
        parser.error("Require non-negative counts, positive samples and a width divisible by three of at least 768")
    if args.sides and (args.trays or args.group in ("tip","lab") or
                       len(set(args.sides))!=len(args.sides) or not set(args.sides)<=set(p.SIDES)):
        parser.error("--sides accepts a unique subset of 4,6,8,10,12,20 with --trays 0 outside tip or lab")
    if args.extra_d4 and (args.group in ("lab","tip") or (args.sides and 4 not in args.sides)):
        parser.error("--extra-d4 requires a crop group with d4s outside lab or tip")
    if args.group=="lab":
        args.trays=0
        if args.extra or args.large or args.layout!="standard":
            parser.error("Use --poses and standard layout for lab sprites")
    if args.group=="dozen":
        if args.extra or args.extra_d4 or args.quick or args.large or args.all_types or args.trays<2 or args.trays%2:
            parser.error("Dozen requires a positive even number of ordinary tray views per surface")
        args.poses=0
    if args.group=="tip":
        args.trays=0
        if args.large or args.extra or args.all_types:
            parser.error("The tip group takes --poses only for d4 crops")
    if args.large and (args.all_types or args.trays<=0):
        parser.error("Use --large with nonempty mixed trays only")
    focused=args.extra and (not args.sides or set(args.sides)&{4,20})
    if not (args.poses or args.trays or focused or args.extra_d4):
        parser.error("Specify at least one pose or tray")
    return args


GROUP_NAMES=tuple(m.GROUPS)
if __name__=="__main__":
    Session(parse()).run()

