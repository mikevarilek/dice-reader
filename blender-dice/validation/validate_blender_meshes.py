"""Check Studio meshes in Blender. Optionally save the independent audit's sidecars."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import sys

import bpy
import numpy as np

HERE=Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "renderer")]
import render_dataset as s
import dice_materials as m
import render_polyhedra as p
sys.dont_write_bytecode=True
from audit_meshes import check_mesh
from audit_geometry import require


def audit_batch(args):
    batch=args.batch
    config=json.loads((batch/"settings.json").read_text(encoding="utf8"))
    require(config["studio"],"Expected Studio batch")
    samples=defaultdict(list)
    if args.rays:
        for name in (("scenes",) if config["group"]=="guard" else ("labels","scenes")):
            with (batch/(name+".jsonl")).open(encoding="utf8") as stream:
                for line in stream:
                    row=json.loads(line)
                    for die in row.get("dice",[row]):
                        key=(die["style"],int(die["dice_type"][1:]),name)
                        if args.rays<0 or len(samples[key])<args.rays:
                            samples[key].append((row,die))
    args.output.mkdir(exist_ok=False,parents=True)
    layouts={v["layout"] for v in config["assets"].values()}
    for layout in sorted(layouts):
        rasters={}
        meshes=[]
        for style in config["styles"]:
            for sides in config["sides"]:
                # Artwork and guard sets use sparse style and shape combinations.
                key=f"d{sides}_{style}"
                if config["group"] in ("demos","guard") and key not in config["assets"]:
                    continue
                expected=config["assets"][key]
                if expected["layout"]!=layout:
                    continue
                asset=s.build_die(sides,style,config["seed"],layout)
                require(expected==dict(asset.report,layout=asset.layout),"mesh recipe changed after capture")
                views=samples[style,sides,"labels"]+samples[style,sides,"scenes"]
                mesh=check_mesh(asset,args.resolution,rasters,views)
                meshes.append(mesh)
        path=args.output/layout
        info=dict(blender=bpy.app.version_string,resolution=args.resolution,meshes=meshes,layout=layout)
        path.with_suffix(".json").write_text(json.dumps(info)+"\n",encoding="utf8")
        np.savez_compressed(path.with_suffix(".npz"),**rasters)
        print(f"PASS {layout}: {len(meshes)} meshes, {sum(m['sides'] for m in meshes)} placements, "
              f"{sum(len(m['details']) for m in meshes)} inscriptions, "
              f"{sum(k.startswith('rays_') for k in rasters)} camera ray probes",flush=True)


def smoke():
    for j,style in enumerate(m.SETS):
        for sides in ((4,) if style in m.TIP_FONTS else p.SIDES):
            asset=s.build_die(sides,style,15233+j)
            for value in range(1,sides+1):
                d=p.pose(asset,value,0,0,.7,1.5)
                h=d.world(asset.shell)[:,2]
                require(np.abs(h.min())<1.e-6 and (h<1.e-5).sum()>=3,"table contact")
    print((len(m.SETS)-len(m.TIP_FONTS))*len(p.SIDES)+len(m.TIP_FONTS), "meshes passed", flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch",type=Path)
    parser.add_argument("--output",type=Path)
    parser.add_argument("--rays",type=int,default=1,
                        help="Number of crop and tray views per shape and set to ray cast. -1 means all.")
    parser.add_argument("--resolution",type=int,default=96)
    args=parser.parse_args(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else [])
    if bool(args.batch)!=bool(args.output):
        parser.error("Specify both --batch and --output, or neither.")
    if not bpy.app.background or bpy.data.filepath:
        raise RuntimeError("Use Blender background factory startup")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if args.batch:
        audit_batch(args)
    else:
        smoke()
