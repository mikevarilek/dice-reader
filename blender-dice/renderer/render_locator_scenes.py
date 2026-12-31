"""Fresh full trays for testing foreground detection across printed surfaces.

Run inside Blender with factory startup. Never import these sets as Studio crops.
"""
import argparse
import math
import json
import re
from pathlib import Path
import random
import sys

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_dataset as studio
from render_distractors import Props, matrix

SURFACES = ("map", "mousepad", "worn", "border", "gingham", "desk")


def artwork(name, seed, profile=None):
    # A tile covers the central 20 Blender units of the 36-unit ground plane.
    # Draw the prints in linear light. The camera, shadows, bump and glare
    # are rendered together with the dice.
    n = 1536
    rng = np.random.default_rng(seed)
    axis = (np.arange(n,dtype='f')+.5)/n*20-10
    x,y = axis[None,:],axis[:,None]
    a = rng.uniform(-.6,.6)
    u,v = x*math.cos(a)+y*math.sin(a),y*math.cos(a)-x*math.sin(a)
    rgba = np.ones((n,n,4),'f')
    c = rgba[:,:,:3]

    def color(code):
        return (np.array(list(bytes.fromhex(code)))/255)**2.2

    def fill(mask, code):
        c[mask] = color(code)

    def disc(cx,cy,r):
        return (x-cx)**2+(y-cy)**2<r*r

    if profile and profile["design"]=="grain":
        grain=(v+.08*np.sin(.72*u+v)+.07*np.sin(.21*u-1.4*v))*profile["scale"]
        fiber=np.sin(28*grain+2*np.sin(7*grain)+.42*np.sin(87*grain))
        fraction=np.clip(.5+.12*fiber+.20*np.sin(8*grain)+.1*np.cos(2*grain),0,1)[:,:,None]
        dark,light=map(color,profile["palette"])
        c[:]=dark+fraction*(light-dark)
    elif name=="map":
        # Island contours, route, compass rose and mountain symbols.
        z = np.zeros_like(u)
        for i in range(14):
            s = 1.25**i
            z += np.sin(u*s+rng.uniform(0,6))*np.cos(v*s*.83+rng.uniform(0,6))/s
        c[:] = color("20485a")
        for level,ink in [(-.22,"427782"),(-.1,"a8ac87"),(0,"dec681"),
                          (.1,"a08e55"),(.24,"698055"),(.57,"44583c"),(.83,"947950")]:
            fill(z>level,ink)
        fill((abs(y-1.7*np.sin(x*.76+a))<.035)&((x%.34)<.2),"e4d9bb")
        for i in range(32):
            cx,cy=rng.uniform(-7,7),rng.uniform(-5,5)
            rise=y-cy
            fill((rise>0)&(rise<.44-abs(x-cx)*1.1),"3c3831")
            fill((rise>.26)&(rise<.44-abs(x-cx)*1.1),"f4e2c9")
        dx,dy=x+rng.uniform(-5,5),y-rng.uniform(-3,3)
        rad=np.hypot(dx,dy)
        fill(abs(rad-1)<.04,"e3ca80")
        fill(rad<.24+np.cos(4*np.arctan2(dy,dx))**12,"f5d886")
    elif name=="mousepad":
        c[:] = color("171632")
        for i in range(22):
            line = v+.68*np.abs(u-rng.uniform(-5,5))-rng.uniform(-4,6)
            fill((line>0)&(line<rng.uniform(.035,.47)),
                 rng.choice(["293c71","197b9a","a54068","424385","101023"]))
        center=rng.uniform(-4,4)
        for i in range(3):
            fill(abs(np.hypot(u+center,v)-1.3-i*.2)<.045,"b2cbd5")
    elif name=="worn":
        phase=47*v+7*np.sin(u*.58+v)+np.sin(4*u+v)
        c[:]=color("946443")*(1+.16*np.cos(phase)+.13*np.sin(phase*.27))[:,:,None]
        fill(abs(v%3.8-1.8)<.02,"342b24")
        for i in range(95):
            cx,cy=rng.uniform(-8,8),rng.uniform(-6,6)
            fill((abs(x-cx)<rng.uniform(.05,1.3)) &
                 (abs(y-cy+(x-cx)*rng.uniform(-1,1))<rng.uniform(.004,.016)),
                 rng.choice(["c79970","503627","cca981"]))
        fill(abs(np.hypot(x+2,y+1)-2.1)<.04,"674937")
    elif name=="border":
        c[:]=color("352031")
        rim=np.maximum(abs(x)-6.9,abs(y)-4.38)
        fill(rim>0,"17191c")
        fill((abs(rim+.12)<.023)|(abs(rim+.48)<.041),"c89b56")
        fill((abs(rim+.30)<.12)&(abs(((x+y)*3)%1-.5)<.13),"ab724a")
        petals=int(rng.integers(4,12))
        for i in range(petals):
            rad=math.tau*i/petals+a
            fill(abs(np.hypot(x-1.2*math.cos(rad),y-1.2*math.sin(rad))-1.1)<.026,"bc905c")
        fill(disc(0,0,.36),"e7c889")
    elif name=="gingham":
        unit=rng.uniform(.55,1.04)
        c[:]=color("eed8c2")
        fill(((u%unit)<unit/2)|((v%unit)<unit/2),"c17862")
        fill(((u%unit)<unit/2)&((v%unit)<unit/2),"802e38")
        fill((abs(u%unit-.06)<.011)|(abs(v%unit-.06)<.011),"523a3c")
    else:
        c[:]=color("947151")*(1+.18*np.sin(44*y+3*np.cos(.7*x+y)))[:,:,None]
    if profile and profile["design"]!="grain":
        dark,light=map(color,profile["palette"])
        c[:]=dark+np.clip(c.mean(axis=2,keepdims=True)**.6,0,1)*(light-dark)
    c *= rng.uniform(.83,1.1,(n,n,1)).astype('f')
    image=bpy.data.images.new("Print "+name,width=n,height=n,float_buffer=True)
    image.colorspace_settings.name="Non-Color"
    image.pixels.foreach_set(rgba.ravel())
    image.update()
    mat=studio.m.Material(name,"282729",.54 if name in ("worn","desk") else .81)
    mapping=mat.nodes.new("ShaderNodeMapping")
    mat.link(mat.coords["UV"],mapping.inputs["Vector"])
    mapping.inputs["Scale"].default_value=(1.8,1.8,1.)
    mapping.inputs["Location"].default_value=(-.4,-.4,0.)
    tex=mat.nodes.new("ShaderNodeTexImage")
    tex.image=image
    mat.link(mapping.outputs[0],tex.inputs["Vector"])
    mat.shader("Base Color",tex.outputs["Color"])
    mat.bump(mat.noise(450,2),.21,.009)
    return mat.mat


def desk():
    # Keep the physical obstacles on the left and right edges. Reject
    # placements entering either strip so these remain complete labels.
    props=Props(matrix())
    props.box("Notepad",(-6.8,.7,.09),(2.8,4.2,.18),"d9ca9d",.04)
    for i in range(12):
        props.box("Rule",(-6.8,-1+i*.3,.182),(2.7,.012,.003),"7898ae")
    for i in range(4):
        props.box("Key",(6.85,-2.4+i*1.55,.18),(1.38,1.36,.36),"252930",.105)
    props.box("Pencil",(-6.2,-2.8,.075),(4.4,.16,.15),"e7a331",.045)
    return props


class Session(studio.Session):
    def trays(self,scenes,rig):
        args=self.args
        index=args.rigs.index(rig)
        profile=args.surface_profile
        design=profile["design"] if profile else rig
        if profile:
            self.meta["surface_profile"]=profile
        self.meta["rigs"][rig] = dict(design=design, seed=args.seed+index)
        rng=random.Random(f"{args.seed}:{rig}")
        self.ground.active_material=artwork(design,args.seed+index,profile)
        props=desk() if design=="desk" or (profile and index==1) else None
        light=studio.illuminate(self.scene,self.lights,rng,rng.choice(["window","diffuse","softbox"]))
        view=studio.camera(self.scene,self.cam,(960,640),(0,0,.97),rng.uniform(.018,.12),44.,15.4,.79,.23)
        empty=self.shot(scenes,rig+"_empty",rig,[],view,rng,light,.6,"empty")
        for j in range(args.trays):
            sides=(studio.p.SIDES[index],) if j==0 else studio.p.SIDES
            if j>=2:
                sides=rng.sample(sides,1+j%6)
            objects=[(self.inventory.assets[n,rng.choice(args.styles)],rng.randint(1,n)) for n in sides]
            for _ in range(500):
                poses=studio.scatter(objects,view,rng,centered=bool(props),min_gap=8)
                if not props or all(-3.95+d.radius<d.center[0]<6.1-d.radius for d in poses):
                    break
            else:
                raise RuntimeError("Could not separate dice and desk objects")
            self.shot(scenes,f"{rig}_{j:03d}",rig,poses,view,rng,light,.6,"roll",empty)
        if props:
            props.clear()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--split",choices=("train","dev","test"),required=True)
    parser.add_argument("--seed",type=int,required=True)
    parser.add_argument("--trays",type=int,default=2)
    parser.add_argument("--samples",type=int,default=12)
    parser.add_argument("--cpu",action="store_true")
    parser.add_argument("--surface-profile",type=Path,help="Procedural surface recipe linked to an approved observation")
    args=parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    if args.trays<2 or args.samples<1 or bpy.data.filepath:
        parser.error("Start from factory settings and render at least two rolls per surface")
    args.group="locator"
    studio.SPLITS[args.group]=args.split
    args.layout="standard"
    args.styles={"train":("aqua","drift","bone","rouge","night"),"dev":("lagoon","shell","scarlet"),
                 "test":("jade","lilac","violet")}[args.split]
    args.rigs=SURFACES
    if args.surface_profile:
        profile=json.loads(args.surface_profile.read_text(encoding="utf8"))
        if (profile["design"] not in (*SURFACES,"grain") or not .25<=profile["scale"]<=4
                or len(profile["palette"])!=2 or not all(re.fullmatch("[0-9a-fA-F]{6}",c) for c in profile["palette"])
                or not re.fullmatch("[a-z0-9_-]{1,48}",profile["surface"])):
            parser.error("Invalid procedural design, palette, surface or scale")
        if args.split=="train":
            sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"dice-reader/learning"))
            from capture_policy import validate_surface
            validate_surface(profile)
        args.surface_profile=profile
        args.rigs=[profile["surface"]+suffix for suffix in ("-plain","-objects")]
    # Session.run installs a temporary ground before each surface is drawn.
    for key in args.rigs:
        studio.m.GROUNDS[key]=studio.m.GROUNDS["lab"]
    args.quick=args.large=args.all_types=args.raw=False
    args.poses=args.extra=args.extra_d4=0
    Session(args).run()


if __name__=="__main__":
    main()
