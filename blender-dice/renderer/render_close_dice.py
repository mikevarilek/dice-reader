"""Paired nearby, physically touching and genuinely unreadable dice scenes."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import random
import sys
import time

import bpy
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import render_distractors as obstacles
import render_dataset as studio
import dice_materials as materials
import render_polyhedra as p
from mark_masks import screen_hull


POOLS={
    "train": (("knit","felt","linen","suede"),("aqua","bone","rouge","night","drift")),
    "dev": (("pepper","oak","cream"),("char","garnet","petal","drift")),
    "test": (("wool","walnut","onyx"),("violet","jade","cobalt","lilac")),
}
REASONS={
    "hand":"Fingers cover a scoring mark.",
    "clipped":"The image boundary cuts off a scoring mark.",
    "stacked":"The upper die blocks the result on the lower die.",
    "touching":"An eraser blocks an inscription on one of two contacting dice.",
}


def point_distances_squared(points,polygon):
    edges=np.roll(polygon,-1,axis=0)-polygon
    offset=points[:,None,:]-polygon
    along=np.clip((offset*edges).sum(2)/(edges*edges).sum(1),0.,1.)
    return ((offset-along[:,:,None]*edges)**2).sum(2)


def gap(a,b):
    """Euclidean gap for convex polygons. Negative means penetration."""
    edges=np.vstack((np.roll(a,-1,axis=0)-a,np.roll(b,-1,axis=0)-b))
    axes=edges[:,[1,0]]*[1.,-1.]/np.linalg.norm(edges,axis=1)[:,None]
    left,right=a@axes.T,b@axes.T
    depth=max((right.min(0)-left.max(0)).max(),(left.min(0)-right.max(0)).max())
    if depth<=0:
        return float(depth)
    return math.sqrt(min(point_distances_squared(a,b).min(),point_distances_squared(b,a).min()))


def outline(d,project):
    return np.asarray(screen_hull(project(d.world(d.asset.shell))))


def fits(hull,project):
    return hull.min()>6 and (hull<[project.w-6,project.h-6]).all()


class Drawer:
    """Use linked geometry instances for repeated dice of a single style."""
    def __init__(self,inventory,rng):
        self.inventory=inventory
        self.rng=rng
        self.used=Counter()

    def take(self,sides,style=None):
        if style is None:
            style=self.rng.choice(self.inventory.styles)
        key=sides,style
        repeated=self.inventory.instances[key]
        if self.used[key]>=len(repeated):
            repeated.append(studio.instance(repeated[0]))
        self.used[key]+=1
        return repeated[self.used[key]-1]


def near_pair(drawer,project,kind,index):
    """Align two horizontal support planes of the actual rounded shells.

    Physical contact either uses a cube wall with a support vertex on another
    die, or two identical solids at opposite yaw with coincident support points.
    For a positive target, move away from the support plane and solve the
    projected gap independently. Positive gaps prove separation in 3-D too.
    """
    rng=drawer.rng
    angle=rng.uniform(-math.pi,math.pi)
    normal=np.array([math.cos(angle),math.sin(angle)])
    origin=np.array([rng.uniform(-2.27,2.27),rng.uniform(-1.18,1.18)])
    repeat=kind=="contact" and index%2==0
    if repeat:
        n=m=p.SIDES[(index//2)%6]
    elif kind!="tight":
        n,m=6,p.SIDES[1+(index//2)%5]
    else:
        # Rotate the first member across count and spacing strata.
        n,m=p.SIDES[(index+index//6)%6],rng.choice(p.SIDES)
    A=drawer.take(n)
    B=drawer.take(m,A.style if repeat or rng.random()<.31 else None)
    va=rng.randint(1,n)
    vb=va if repeat else rng.randint(1,m)
    ra=studio.RADIUS[n]*rng.uniform(.94,1.04)
    rb=ra if repeat else studio.RADIUS[m]*rng.uniform(.91,1.01)
    ya=rng.uniform(-math.pi,math.pi)
    yb=ya+math.pi if repeat else rng.uniform(-math.pi,math.pi)
    if kind!="tight" and not repeat:
        ya=angle
        ra=1.67
    zero_a=p.pose(A,va,0,0,ya,ra)
    zero_b=p.pose(B,vb,0,0,yb,rb)
    a,b=zero_a.world(A.shell),zero_b.world(B.shell)
    i=int(np.argmax(a[:,:2]@normal))
    j=i if repeat else int(np.argmin(b[:,:2]@normal))
    hit_a=a[i].copy()
    hit_b=b[j].copy()
    if kind!="tight" and not repeat:
        # Other support point must touch the flat part of the cube's side.
        half=ra/math.sqrt(3.)
        inset=ra*A.bevel_width+.02
        if not inset<hit_b[2]<2*half-inset:
            return
        # Leave a flat patch between the rounded corner and the opening
        # of the engraved numeral. The middle of a cube wall can be empty.
        tangent=np.array([-normal[1],normal[0]])
        wall=max(A.details,key=lambda d:(zero_a.rotation@d.normal)[:2]@normal)
        extents=zero_a.world(wall.quad)[:,:2]@tangent
        edge=half-inset
        sign=1 if index%2==0 else -1
        start=(sign*extents).max()
        if start+.02>=edge:
            return
        hit_a[:2]=normal*half+tangent*sign*.5*(edge+start)
        hit_a[2]=hit_b[2]
    delta=hit_a[:2]-hit_b[:2]
    def place(clearance):
        offset=.5*(delta+clearance*normal)
        first=p.pose(A,va,*(origin-offset),ya,ra)
        second=p.pose(B,vb,*(origin+offset),yb,rb)
        proj=outline(first,project),outline(second,project)
        return [first,second],proj,gap(*proj)
    pair,hulls,distance=place(0.)
    clearance=0.
    target=0.
    if kind=="tight":
        target=rng.uniform(3.12,7.88) if index%2==0 else rng.uniform(9.12,15.88)
        if distance>target:
            return
        lo,hi=0.,.72
        for _ in range(11):
            clearance=(lo+hi)/2.
            pair,hulls,distance=place(clearance)
            if distance<target:
                lo=clearance
            else:
                hi=clearance
        if abs(target-distance)>.05:
            return
    elif abs(hit_a[2]-hit_b[2])>1.e-6 or distance>.003:
        return
    if not all(fits(h,project) for h in hulls) or not all(studio.top_visible(d,project) for d in pair):
        return
    separation=(pair[1].world(B.shell)[:,:2]@normal).min()-(pair[0].world(A.shell)[:,:2]@normal).max()
    p.require(abs(separation-clearance)<2.e-6,"unexpected physical overlap")
    info=dict(pair_ids=[1,2],gap_px=distance,target_px=target,clearance=float(separation),
              support_axis=normal.tolist(),physical_contact=kind!="tight")
    if kind!="tight":
        point=hit_a.copy()
        point[:2]+=pair[0].center[:2]
        info["contact_point"]=point.tolist()
    return pair,list(hulls),info


def nearby(drawer,project,kind,index):
    rng=drawer.rng
    result=near_pair(drawer,project,kind,index)
    if not result:
        return
    dice,hulls,info=result
    count=(2,4,6)[index%3] if kind=="tight" else 2
    while len(dice)<count:
        sides=rng.choice(p.SIDES)
        asset=drawer.take(sides)
        value=rng.randint(1,sides)
        r=studio.RADIUS[sides]*rng.uniform(.915,1.005)
        for _ in range(75):
            x,y=rng.uniform(-5.8,5.8),rng.uniform(-3.48,3.48)
            if any(math.hypot(x-d.center[0],y-d.center[1])<=r+d.radius+.035 for d in dice):
                continue
            d=p.pose(asset,value,x,y,rng.uniform(-math.pi,math.pi),r)
            hull=outline(d,project)
            if not fits(hull,project) or not studio.top_visible(d,project):
                continue
            if min(gap(hull,e) for e in hulls)<=19:
                continue
            dice.append(d)
            hulls.append(hull)
            break
        else:
            return
    return dice,info


def layout(kind,index,split,inventory,project,rng):
    drawer=Drawer(inventory,rng)
    props=obstacles.Props(obstacles.matrix())
    details={}
    info={}
    if kind in ("tight","contact","touching"):
        pair=nearby(drawer,project,kind,index)
        if not pair:
            return
        dice,details=pair
        if kind=="touching":
            # Rest the eraser along the first cube, clear of the contact wall.
            a=dice[0]
            height=a.world(a.asset.shell)[:,2].max()
            props=obstacles.Props(obstacles.matrix(*a.center[:2],height+.001,a.yaw+math.pi/2))
            info=obstacles.clutter(props,rng,split)
    else:
        x,y=rng.uniform(-2.15,2.15),rng.uniform(-1.55,1.55)
        yaw=rng.uniform(-math.pi,math.pi)
        sides=p.SIDES[index%6]
        if kind=="stacked":
            bottom=p.pose(drawer.take(6),rng.randint(1,6),x,y,yaw,1.78)
            upper_n=(8,10,12,20)[index%4]
            top=p.pose(drawer.take(upper_n),rng.randint(1,upper_n),
                       x+rng.uniform(-.24,.24),y+rng.uniform(-.16,.16),
                       rng.uniform(-math.pi,math.pi),rng.uniform(1.02,1.18))
            # Both horizontal faces extend around the support axis. The mass
            # center projects inside the lower top plane, away from its bevel.
            support=float(bottom.world(bottom.asset.shell)[:,2].max())
            top.center[2]+=support
            top.asset.obj.matrix_world.translation.z+=support
            dice=[bottom,top]
            info=dict(prop="stack",support_height=support)
        else:
            asset=drawer.take(sides)
            value=rng.randint(1,sides)
            radius=studio.RADIUS[sides]
            if kind=="clipped":
                die=obstacles.place_clipped(asset,value,radius,yaw,project,rng)
            else:
                die=p.pose(asset,value,x,y,yaw,radius)
                height=die.world(asset.shell)[:,2].max()
                props=obstacles.Props(obstacles.matrix(x,y,height+.84,rng.uniform(-.49,.49)))
                info=obstacles.hand(props,rng,split)
            dice=[die]
    return dice,details,props,info


def annotate(kind,dice,project,props,mask):
    labels=[]
    for code,d in enumerate(dice,1):
        readable=kind in ("tight","contact") or code>1
        # Ray-test all other physical objects before accepting a scoring pixel.
        tree=obstacles.prop_tree(props.objects+[o.asset.obj for o in dice if o is not d])
        visible=obstacles.annotate(d,project,tree,mask,code,readable)
        fraction=visible["visible_fraction"]
        if (readable and fraction!=1.) or (not readable and fraction>.25):
            return
        if min(visible["die_xywh"][2:])<32:
            return
        if kind=="clipped" and visible["die_xywh"]==visible["full_die_xywh"]:
            return
        if kind!="clipped":
            full=p.label(d,project,np.zeros_like(mask),code)
            if not np.allclose(full["die_xywh"],visible["die_xywh"],atol=.002):
                raise ValueError("inconsistent projected bounds")
            visible.update(full)
        else:
            visible.update(layout=d.asset.layout,variant=d.asset.variant,font=d.asset.font,
                           convention="apex" if d.asset.spec.sides==4 else "top",
                           silhouette=outline(d,project).tolist())
        visible.update(material_family=materials.SETS[d.asset.style].family,
                       scoring_rule={4:"apex",10:"zero-ten"}.get(d.asset.spec.sides,"top"))
        labels.append(visible)
    return labels


def sample(kind,index,split,inventory,project,rng):
    if kind=="empty":
        return [],{},obstacles.Props(obstacles.matrix()),{},np.zeros((project.h,project.w),np.uint8),[]
    for _ in range(60):
        result=layout(kind,index,split,inventory,project,rng)
        if result is None:
            continue
        dice,details,props,info=result
        bpy.context.view_layer.update()
        for d in dice:
            p.require(np.allclose(np.asarray(d.asset.obj.matrix_world)[:3,3],d.center,atol=2.e-6),
                      "object center mismatch")
        mask=np.zeros((project.h,project.w),np.uint8)
        labels=annotate(kind,dice,project,props,mask)
        if labels:
            for label in labels:
                if not label["readable"]:
                    for mark in label.get("marks",[]):
                        if mark["scoring"]:
                            mark["unobstructed_ink_pixels"]=mark.pop("visible_ink_pixels")
            return dice,details,props,info,mask,labels
        props.clear()
    raise ValueError(f"No suitable layout for {kind} index {index}")


def rolls(subset,split,rig_id):
    if subset=="challenge":
        count={"train":12,"dev":2,"test":1}[split]
        return [(kind,rig_id*count+i) for kind in REASONS for i in range(count)]
    count=12 if subset=="tight" else 4
    if split=="test" and subset=="tight":
        count=6
    return [(subset,rig_id*count+i) for i in range(count)]


def run(args):
    if not args.plan:
        args.out.mkdir(parents=True,exist_ok=False)
    scene,ground,cam,lights,backend=studio.prepare(args)
    rigs,styles=POOLS[args.split]
    args.styles=styles
    inventory=studio.Inventory(args)
    for subset in ("tight","contact","challenge"):
        start=time.monotonic()
        root=args.out/subset
        records=[]
        if not args.plan:
            (root/"trays").mkdir(parents=True)
            (root/"masks").mkdir()
        for r,rig in enumerate(rigs):
            if not args.plan:
                ground.active_material=materials.ground(rig,args.seed)
            setup=random.Random(f"studio-close:{args.seed}:{rig}:{subset}")
            lighting=studio.illuminate(scene,lights,setup,"diffuse" if subset=="tight" else "softbox")
            project=studio.camera(scene,cam,(960,640),(0,0,1.),setup.uniform(.04,.105),
                                  setup.uniform(33,39),15.2,.8,.18)
            exposure=setup.uniform(.3,.79)
            empty=None
            for kind,index in [("empty",0)]+rolls(subset,args.split,r):
                stem=f"{args.split}_{rig}_{subset}_{kind}_{index:03d}"
                rng=random.Random(f"{args.seed}:{stem}")
                dice,details,props,info,mask,labels=sample(kind,index,args.split,inventory,project,rng)
                file=f"trays/{stem}.png"
                mask_file=f"masks/{stem}.png"
                if kind=="empty":
                    empty=file
                scene.cycles.seed=rng.randrange(2**24)
                scene.view_settings.exposure=exposure
                if not args.plan:
                    for d in dice:
                        d.asset.obj.hide_render=False
                        for obj in d.asset.obj.children:
                            obj.hide_render=False
                    scene.render.filepath=str((root/file).resolve())
                    bpy.ops.render.render(write_still=True)
                    p.base.mask_png(root/mask_file,mask)
                    for d in dice:
                        d.asset.obj.hide_render=True
                        for obj in d.asset.obj.children:
                            obj.hide_render=True
                props.clear()
                key=f"close_{args.seed}_{stem}"
                row=dict(file=file,mask=mask_file,empty_file=empty,dice=labels,expected_count=len(labels),
                         physical_count=len(labels),source="synthetic",split=args.split,rig=rig,layout="standard",
                         roll_id=key,pair_id=key,group="close-"+subset,arrangement=kind,spacing=details,
                         width=project.w,height=project.h,camera_projection=project.matrix.tolist(),
                         camera_position=project.camera.tolist(),lens=cam.data.lens,focus=cam.data.dof.focus_distance,
                         fstop=cam.data.dof.aperture_fstop,exposure=exposure,render_seed=scene.cycles.seed,
                         lighting=lighting)
                if subset=="challenge":
                    row.update(challenge=kind,reject_roll=True,prop=info,reason=REASONS.get(kind,"Empty reference."))
                records.append(row)
        if not args.plan:
            with (root/"scenes.jsonl").open("x",encoding="utf8") as out:
                for record in records:
                    out.write(json.dumps(record,separators=(",",":"),allow_nan=False)+"\n")
            (root/"labels.jsonl").touch(exist_ok=False)
            meta=dict(seed=args.seed,split=args.split,group="close-"+subset,layout="standard",
                      blender=bpy.app.version_string,samples=args.samples,backend=backend,styles=styles,
                      rigs=rigs,sides=p.SIDES,frames=len(records),studio=subset!="challenge",
                      assets={a.obj.name:dict(a.report,layout=a.layout) for a in inventory.assets.values()})
            if subset=="challenge":
                meta.update(categories=REASONS,per_category=(len(records)-len(rigs))//len(REASONS))
            (root/"settings.json").write_text(json.dumps(meta,indent=2),encoding="utf8")
        print(f"{subset}: {len(records)-len(rigs)} cases, {len(rigs)} references, "
              f"{time.monotonic()-start:.1f}s",flush=True)
    scene.render.use_persistent_data=False


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--seed",type=int,required=True)
    parser.add_argument("--samples",type=int,default=28)
    parser.add_argument("--split",choices=tuple(POOLS),required=True)
    parser.add_argument("--plan",action="store_true",help="Validate placements and mask visibility without rendering")
    parser.add_argument("--raw",action="store_true")
    parser.add_argument("--cpu",action="store_true")
    args=parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    if bpy.data.filepath:
        parser.error("Use factory startup and an unsaved scene")
    args.group="close"
    args.layout="standard"
    if args.plan:
        args.cpu=True
    run(args)

