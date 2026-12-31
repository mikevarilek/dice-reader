"""Inspect finished Blender meshes in a fresh background process. See docs/guides/mesh-audit.md."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import sys

import bpy
from mathutils.bvhtree import BVHTree
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "renderer")]
from audit_geometry import LAYOUTS, SHAPES, audit, check_pose, close, require, unit
import render_polyhedra as generator


def triangles(mesh):
    """Read actual render tessellation rather than cutter input or pre-bevel faces."""
    mesh.calc_loop_triangles()
    points = np.empty(3*len(mesh.vertices), np.float32)
    indices = np.empty(3*len(mesh.loop_triangles), np.int32)
    roles = np.empty(len(mesh.loop_triangles), np.int32)
    mesh.vertices.foreach_get("co", points)
    mesh.loop_triangles.foreach_get("vertices", indices)
    mesh.loop_triangles.foreach_get("material_index", roles)
    return points.reshape(-1,3).astype(float), indices.reshape(-1,3), roles


def topology(points, indices, roles):
    """Check oriented edge incidences and a connected genus-zero shell."""
    require(len(np.unique(points, axis=0)) == len(points), "unwelded duplicate vertices")
    require(set(np.unique(indices))==set(range(len(points))), "unreferenced mesh vertices")
    require(set(roles)=={0,1,2}, "missing body, recess or inscription material")
    # Pack directed vertex pairs, then pair opposite directed edges exactly.
    tail = indices.ravel().astype(np.int64)
    head = np.roll(indices,-1,axis=1).ravel().astype(np.int64)
    base = len(points)
    fwd, rev = base*tail+head, base*head+tail
    a, b = np.argsort(fwd), np.argsort(rev)
    require(np.all(head!=tail) and np.all(np.diff(fwd[a])>0) and np.array_equal(fwd[a], rev[b]),
            "mesh is open, flipped, degenerate or non-manifold")
    require(len(points)-len(head)//2+len(indices)==2, "wrong Euler characteristic")
    neighbor = np.empty_like(head)
    neighbor[a] = b//3
    neighbor = neighbor.reshape(-1,3)
    seen = set()
    stack = [0]
    while stack:
        i = stack.pop()
        if i not in seen:
            seen.add(i)
            stack.extend(neighbor[i])
    require(len(seen)==len(indices), "detached surfaces")
    require(np.all(roles[neighbor[roles==1]]!=0), "paint abuts body without walls")
    x,y,z=points[indices].transpose(1,0,2)
    normals=np.cross(y-x,z-x)
    require(np.linalg.norm(normals,axis=1).min()>1e-12, "zero-area triangle")
    volume = np.sum(normals*x)/6
    require(volume>0, "mesh has inward normals")
    tree=BVHTree.FromPolygons(points.tolist(),indices.tolist(),all_triangles=True)
    for p,q in tree.overlap(tree):
        if p<q and set(indices[p]).isdisjoint(indices[q]):
            raise ValueError(f"non-neighbor triangle intersection {p}, {q}")
    return tree, normals, float(volume)


def raycast(tree, roles, quad, normal, resolution):
    # Orthographic probes go through actual mesh surfaces. This catches a layer
    # of body covering some of the paint even if metadata and cutter agree.
    a,b,_,d = quad
    g=(np.arange(resolution)+.5)/resolution
    origins = (a+.05*normal + g[:,None,None]*(d-a) + g[:,None]*(b-a)).reshape(-1,3)
    direction=tuple(-normal)
    samples=np.fromiter((tree.ray_cast(tuple(p),direction,.06)[2] for p in origins),
                        dtype=np.int32, count=len(origins))
    return (roles[samples]==1).reshape(resolution,resolution)


def camera_rays(row,die,tree,values):
    """Predict foreground pixel IDs by first surface hit, including wall occlusion."""
    width,height=row["width"],row["height"]
    left,top,w,h=die["die_xywh"]
    y,x=np.mgrid[int(top):int(top+h)+1,int(left):int(left+w)+1]
    y,x=y.ravel(),x.ravel()
    unit_pixel=np.column_stack([2*(x+.5)/width-1,1-2*(y+.5)/height,
                                np.zeros(len(x)),np.ones(len(x))])
    world=unit_pixel@np.linalg.inv(row["camera_projection"]).T
    center=np.asarray(die["center"])
    camera=np.asarray(row["camera_position"])
    origin=(camera-center)@die["rotation"]/die["radius"]
    directions=unit((world[:,:3]/world[:,3:]-camera)@die["rotation"])
    camera_local=tuple(origin)
    def hit(v):
        index=tree.ray_cast(camera_local,tuple(v))[2]
        return index is not None and values[index]==die["value"]
    hits=np.fromiter((hit(v) for v in directions),dtype=bool,count=len(x))
    return (x+width*y)[hits]


def check_mesh(asset,resolution,rasters,samples):
    spec=asset.spec
    audit(spec,asset.layout)
    style,n=asset.style,spec.sides
    points,indices,roles=triangles(asset.obj.data)
    tree,normals,volume=topology(points,indices,roles)
    paint=points[indices[roles==1]]
    ink_normals=normals[roles==1]
    body=roles==0
    require(np.all((points[indices[body,0]]*normals[body]).sum(1)>0),"inverted body triangle")
    polys = spec.vertices[np.asarray(spec.faces)]
    offsets = (polys[:,0]*spec.normals).sum(1)
    require((points@spec.normals.T-offsets).max() < 2e-6,"outside original hull")
    angles=np.cross(polys,np.roll(polys,-1,axis=1)).sum(1)
    full_volume=np.sum(angles*polys[:,0])/6
    fraction=float(volume/full_volume)
    require(.87<fraction<1,"implausible volume after bevel")
    expected = {(i,m.value) for i,marks in enumerate(spec.marks) for m in marks}
    found = set()
    ownership=np.zeros(len(paint),int)
    values=np.zeros(len(indices),int)
    details=[]
    for detail in asset.details:
        i=detail.face
        m=detail.mark
        key=i,m.value
        require(key in expected-found,"extra or duplicate inscription")
        found.add(key)
        normal=spec.normals[i]
        require(0<detail.depth<.04,"unexpected recess depth")
        base=m.center-detail.depth*normal
        # Assign by all three vertices against the maximum designed envelope.
        delta=paint-base
        match=((abs(delta@normal)<2e-6) & (abs(delta@m.up)<m.height/2+2e-6)
               & (abs(delta@m.right)<m.width/2+2e-6)).all(1)
        require(match.any(),f"no paint for d{n} face {i} inscription {m.text}")
        ownership+=match
        values[np.flatnonzero(roles==1)[match]]=m.value
        require(np.all(ink_normals[match]@normal>0),"reversed floor normal")
        xyz=paint[match].reshape(-1,3)
        x=(xyz-base)@m.right
        y=(xyz-base)@m.up
        left,right=min(x),max(x)
        top,bottom=max(y),min(y)
        close([left+right,top+bottom],0,"off-center inscription",3e-6)
        quad=base+np.outer([left,right,right,left],m.right)+np.outer([top,top,bottom,bottom],m.up)
        close(quad,detail.quad,"actual paint differs from declared rectangle",3e-6)
        cue=detail.cue
        if n>=10 and m.text in ("6","9"):
            require(cue in ("dot","line"),"missing mark to distinguish 6 / 9")
        elif m.text not in ("6","9"):
            require(cue=="none","unexpected extra mark")
        # Sidecar lets the independent RGB audit reproject paint and test text
        # against rasterizations of original font files outside Blender.
        tag=f"{style}_d{n}_{i}_{m.value}"
        rasters[tag+"_xyz"]=np.unique(xyz,axis=0).astype(np.float32)
        if resolution:
            rasters[tag]=raycast(tree,roles,quad,normal,resolution)
            fill=rasters[tag].mean()
            # Gill Sans's numeral 1 is a solid rectangular stroke. Its tight
            # rectangle legitimately has no empty pixels. The font pass checks
            # this against FreeType independently of the material IDs.
            require(fill>.05 and (fill<.95 or m.text=="1"),
                    f"{tag}: suspicious paint coverage ({fill:.4f})")
        details.append(dict(id=tag,face=i,value=m.value,text=m.text,quad=quad.tolist(),cue=cue,
                            depth=float(detail.depth),cue_points=np.asarray(detail.cue_points).tolist()))
    require(expected==found and np.all(ownership==1),"missing or unassigned paint triangles")
    rasters[f"{style}_d{n}_vertices"]=points.astype(np.float32)
    for row,die in samples:
        key=f"rays_{row['roll_id']}_{die['mask_id']}"
        rasters[key]=camera_rays(row,die,tree,values)
    # Exercise all real placements including camera-independent random yaw.
    minimum=np.inf
    for v in range(1,n+1):
        scale=.75+v/32
        generator.place(asset,v,1.3,-2.1,v*np.sqrt(2),scale)
        matrix=np.asarray(asset.obj.matrix_world)
        check_pose(spec,v,matrix[:3,:3]/scale,3e-6,asset.layout)
        close(matrix[:2,3],[1.3,-2.1],"placement drift",2e-6)
        z=points@matrix[2,:3]+matrix[2,3]
        close(z.min(),0,"floating or sinking die",2e-6)
        contact=(z[indices]<3e-6).all(1)
        require(np.any(contact) and np.all(roles[contact]==0),"no flat, unpainted ground contact")
        area=np.linalg.norm(normals[contact],axis=1).sum()/2
        require(area>.2,"tiny contact patch")
        minimum=min(float(area),minimum)
    return dict(style=style,sides=n,vertices=len(points),triangles=len(indices),
                volume_fraction=round(fraction,6),min_contact_area=round(minimum,6),
                font=asset.font,variant=asset.variant,details=details)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    calibrated=getattr(generator,"CALIBRATED_STYLES",{})
    parser.add_argument("--styles",nargs="+",choices=sorted(set(generator.STYLES)|set(calibrated)))
    parser.add_argument("--variant",type=int,help="Use the renderer's --diverse seed")
    parser.add_argument("--calibrated",action="store_true",help="Use calibrated styles with --variant SEED")
    parser.add_argument("--layout",choices=LAYOUTS,default="standard")
    parser.add_argument("--sides",nargs="+",type=int,choices=list(SHAPES),default=list(SHAPES))
    parser.add_argument("--output",type=Path,required=True,help="Base name for JSON + NPZ sidecars")
    parser.add_argument("--resolution",type=int,default=96,help="Orthographic paint probe resolution (0 skips)")
    parser.add_argument("--batch",type=Path,help="Ray-test every crop and tray in a small render batch")
    args=parser.parse_args(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else [])
    initial=None
    if args.batch and (args.batch/"settings.json").is_file():
        config=json.loads((args.batch/"settings.json").read_text(encoding="utf8"))
        if config["split"]=="train" and "photo_style" in config:
            import batch_receipt
            initial=batch_receipt.inputs(args.batch)
        if "photo_style" in config:
            from photo_style import validate_style
            generator.calibration.register_photo(validate_style(config["photo_style"]))
            args.calibrated=True
            args.variant=config["seed"]
            args.styles=["photo"]
            args.sides=config["sides"]
            args.layout=config["layout"]
    if args.calibrated and (args.variant is None or not calibrated):
        parser.error("Use --variant SEED with a calibrated renderer")
    styles=calibrated if args.calibrated else (
        generator.TRAIN_STYLES if args.variant is not None else generator.STYLES)
    if args.styles and not set(args.styles).issubset(styles):
        parser.error("This variant supports only "+", ".join(styles))
    require(bpy.app.background and not bpy.data.filepath,"use background factory startup only")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    data=[]
    rasters={}
    samples=defaultdict(list)
    if args.batch:
        for f in ("labels.jsonl","scenes.jsonl"):
            for line in (args.batch/f).read_text(encoding="utf8").splitlines():
                row=json.loads(line)
                for die in row.get("dice",[row]):
                    samples[die["style"],die["dice_type"]].append((row,die))
    for style in args.styles or styles:
        for n in args.sides:
            asset=generator.build_die(n,style,args.variant,layout=args.layout)
            require(asset.layout==args.layout,"wrong asset layout")
            data.append(check_mesh(asset,args.resolution,rasters,samples[style,f"d{n}"]))
            print(f"PASS {style} d{n}: {data[-1]['triangles']} triangles, {n} poses",flush=True)
    info=dict(blender=bpy.app.version_string,resolution=args.resolution,meshes=data,layout=args.layout)
    args.output.with_suffix(".json").write_text(json.dumps(info)+"\n",encoding="utf8")
    np.savez_compressed(args.output.with_suffix(".npz"),**rasters)
    if initial:
        require(args.resolution>0,"Ray sampling required")
        batch_receipt.mesh(args.batch,args.output,initial)
    probes=sum(len(m["details"]) for m in data) if args.resolution else 0
    print(f"PASS {len(data)} meshes, {sum(m['sides'] for m in data)} placements, "
          f"{probes} glyphs ray-tested, {sum(k.startswith('rays_') for k in rasters)} camera views")


if __name__=="__main__":
    main()
