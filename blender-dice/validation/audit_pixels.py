"""Audit projected mesh annotations and measured RGB. See docs/guides/mesh-audit.md."""
import argparse
from collections import Counter
from functools import lru_cache
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image

from audit_geometry import Failure, audit, check_pose, close, require, unit, visible_text
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "renderer"))
from polyhedra import make_die


def box(points):
    return np.r_[points.min(axis=0),np.ptp(points,axis=0)]


def check_silhouette(screen,hull):
    # The renderer rounds projected shell points to .001 px before computing
    # its convex hull. Independently require support by the finished mesh in
    # both directions. A matching bounding box alone can miss cut-off corners.
    require(len(hull)>=3 and len(np.unique(hull,axis=0))==len(hull),"duplicate silhouette corner")
    edges=np.roll(hull,-1,axis=0)-hull
    outer=unit(edges[:,[1,0]]*[1,-1])
    boundary=(hull*outer).sum(1)
    require(np.max(screen@outer.T-boundary)<.003,"silhouette excludes mesh")
    distances=(screen*screen).sum(1)[:,None]+(hull*hull).sum(1)-2*(screen@hull.T)
    require(distances.min(0).max()<.003**2,"silhouette corner misses mesh")


def patch(rgb,quad,size,border):
    # Project unit-square pixel centers into the actual RGB image. Sample
    # bilinearly, taking care to distinguish pixel centers and image corners.
    a,b,c,d=quad
    g,h=np.linalg.solve(np.stack([b-c,d-c],axis=1),a-b+c-d)
    t=(np.arange(-border,size+border)+.5)/size
    u,v=t[None,:,None],t[:,None,None]
    uv=(a+u*((1+g)*b-a)+v*((1+h)*d-a))/(1+g*u+h*v)-.5
    x,y=np.moveaxis(uv,-1,0)
    i,j=x.astype(int),y.astype(int)
    fx,fy=(x-i)[...,None],(y-j)[...,None]
    return ((1-fy)*((1-fx)*rgb[j,i]+fx*rgb[j,i+1])
            +fy*((1-fx)*rgb[j+1,i]+fx*rgb[j+1,i+1]))


def normalize(a):
    centered=a-a.mean(0)
    return centered/max(np.linalg.norm(centered),1e-8)


def reference(mask):
    # A small box filter softens the hard edges of the geometric ray samples.
    g=np.pad(mask.astype(float),1,mode="edge")
    soft=sum(g[j:j+len(mask),i:i+len(mask)] for i in range(3) for j in range(3))
    return normalize(soft.ravel())


class Inspector:
    def __init__(self,mesh,rays,side_marks=False):
        meta=json.loads(mesh.with_suffix(".json").read_text(encoding="utf8"))
        self.size=meta["resolution"]
        require(self.size>0,"mesh sidecar must include orthographic samples")
        self.meshes={(m["style"],m["sides"]):m for m in meta["meshes"]}
        with np.load(mesh.with_suffix(".npz")) as z:
            self.data={name:z[name] for name in z.files}
        self.rays=rays
        self.side_marks=side_marks
        self.layout=meta.get("layout","standard")
        self.specs={n:make_die(n,layout=self.layout) for n in {n for _,n in self.meshes}}
        for spec in self.specs.values():
            audit(spec,self.layout)

    @lru_cache(None)
    def references(self,style,n):
        lookup={d["text"]:self.data[d["id"]] for d in self.meshes[style,n]["details"]}
        # A plain rectangular "1" has zero variance in its tight rectangle.
        # Include a thin rim in *all* comparisons for any such font.
        border=max(2,self.size//16) if any(mask.all() for mask in lookup.values()) else 0
        matrix=np.stack([reference(np.pad(mask,border)) for mask in lookup.values()])
        return list(lookup),matrix,border

    def decode(self,rgb,quad,style,n,detail):
        # Absolute RGB correlations handle both dark-on-light and light-on-dark.
        # Label string does not participate in choosing the winning template.
        tokens,matrix,border=self.references(style,n)
        samples=normalize(patch(rgb,quad,self.size,border).reshape(-1,3))
        scores=np.linalg.norm(matrix@samples,axis=1)
        i=tokens.index(detail["text"])
        flipped=reference(np.pad(self.data[detail["id"]][:,::-1],border))
        return dict(guess=tokens[int(scores.argmax())],score=float(scores[i]),
                    mirror=float(np.linalg.norm(flipped@samples)))

    def check_die(self,row,rgb,mask,die):
        n=int(die["dice_type"][1:])
        spec=self.specs[n]
        value,style=die["value"],die["style"]
        rotation,center=np.array(die["rotation"]),np.array(die["center"])
        radius=die["radius"]
        require(radius>0,"invalid scale")
        require(die["text"]==visible_text(n,value),"result token")
        require(die["convention"]==("apex" if n==4 else "top"),"wrong scoring rule")
        require(die.get("layout","standard")==self.layout,"wrong die layout")
        top=check_pose(spec,value,rotation,4e-6,self.layout)
        # The local +Y reference is the first mark on the named face.
        # For a d4 this is the hidden face opposite the scoring apex.
        marker=spec.marks[list(spec.values).index(value)][0]
        yaw=die["yaw"]
        close(rotation@marker.up,[-np.sin(yaw),np.cos(yaw),0.],"recorded yaw",2e-6)
        width,height=row["width"],row["height"]
        def project(xyz):
            world=radius*np.asarray(xyz)@rotation.T+center
            matrix=np.asarray(row["camera_projection"])
            projected=world@matrix[:,:3].T+matrix[:,3]
            require(projected[:,3].min()>0,"point behind camera")
            return (projected[:,:2]/projected[:,3:]*[1,-1]+1)*[width/2,height/2]
        vertices=self.data[f"{style}_d{n}_vertices"]
        close((radius*vertices@rotation[2]+center[2]).min(),0,"tray contact",3e-6)
        screen=project(vertices)
        require(screen.min()>=0 and (screen<[width,height]).all(),"clipped die")
        close(box(screen),die["die_xywh"],"inaccurate die box",.003)
        close(box(np.asarray(die["silhouette"])),die["die_xywh"],"silhouette extrema",.003)
        check_silhouette(screen,np.asarray(die["silhouette"]))
        camera=(row["camera_position"]-center)@rotation/radius
        mesh=self.meshes[style,n]
        require(die.get("variant")==mesh.get("variant"),"wrong variant")
        require(die.get("font",mesh["font"])==mesh["font"],"wrong font")
        details={(d["face"],d["value"]):d for d in mesh["details"]}
        expected={key for key in details if
                  (camera-spec.vertices[spec.faces[key[0]][0]])@spec.normals[key[0]]>0}
        records=[]
        adjacent=[]
        ink=[]
        pixels=0
        actual=np.flatnonzero(mask.ravel()==die["mask_id"])
        centers=np.column_stack((actual%width,actual//width))+.5
        assigned=np.zeros(len(actual),bool)
        for m in die["marks"]:
            i=m["face"]
            key=i,m["value"]
            require(key in expected,"missing, invisible or repeated inscription")
            expected.remove(key)
            d=details[key]
            require(m["text"]==d["text"] and m["cue"]==d["cue"],"incorrect inscription")
            score=i in top and m["value"]==value
            require(m["scoring"]==score,"wrong scoring inscription")
            close(project(spec.vertices[list(spec.faces[i])]),m["face_polygon"],"face polygon",.002)
            quad=project(d["quad"])
            close(quad,m["quad"],"projected paint corners",.002)
            opening=np.array(d["quad"])+spec.normals[i]*d["depth"]
            incidence=unit(camera-opening.mean(axis=0))@spec.normals[i]
            close(incidence,m["incidence"],"viewing angle",.000002)
            close(unit(quad[0]+quad[1]-quad[2]-quad[3]),m["up"],"printed up vector",.0002)
            require(np.linalg.det([quad[1]-quad[0],quad[3]-quad[0]])>0,"mirrored inscription")
            xyz=project(self.data[d["id"]+"_xyz"])
            close(box(xyz),m["mark_xywh"],"lettering extent",.003)
            if d["cue"]!="none":
                close(box(project(d["cue_points"])),m["cue_xywh"],"cue extent",.003)
            else:
                require(m["cue_xywh"] is None,"spurious cue")
            if score:
                ink.append(xyz)
                pixels+=m["visible_ink_pixels"]
                inside=((centers>=xyz.min(0)-.01)&(centers<=xyz.max(0)+.01)).all(1)
                require(inside.sum()>=m["visible_ink_pixels"],"score mark missing mask pixels")
                assigned|=inside
                # The RGB surface includes dark recess walls. Look through the
                # opening, which can diverge from the paint plane on a steep d4.
                rim=project(opening)
                records.append(dict(face=i,pixels=m["visible_ink_pixels"],**self.decode(rgb,rim,style,n,d)))
            elif self.side_marks:
                # Score all front-facing neighbors, including edge-on marks.
                # The subset gate uses geometry alone, never the decoded token.
                rim=project(opening)
                a,b,c,e=rim
                axes=np.stack((b+c-a-e,c+e-a-b))/2
                minor=float(np.linalg.svd(axes,compute_uv=False)[-1])
                adjacent.append(dict(face=i,text=d["text"],incidence=float(incidence),minor=minor,
                                     center=rim.mean(0).tolist(),large=bool(incidence>=.50 and minor>=12),
                                     **self.decode(rgb,rim,style,n,d)))
        require(not expected,"visible marks missing")
        require(len(records)==(3 if n==4 else 1),"incorrect number of result marks")
        close(box(np.vstack(ink)),die["mark_xywh"],"result extent",.003)
        require(len(actual)==pixels and pixels>0,"mask area")
        require(assigned.all(),"mask extends outside the scoring inscriptions")
        result=dict(file=row["file"],style=style,sides=n,value=value,text=die["text"],
                    mask_id=die["mask_id"],pixels=pixels,marks=records)
        result["partial_scoring_ink"]=bool(die.get("partial_scoring_ink",False))
        result["print_uncertain"]=result["partial_scoring_ink"] or any(
            m["guess"]!=die["text"] or m["score"]<=.50 or m["score"]<m["mirror"]-.015 for m in records)
        if self.side_marks:
            result["adjacent"]=adjacent
        if self.rays:
            ray=self.data[f"rays_{row['roll_id']}_{die['mask_id']}"]
            both=len(np.intersect1d(actual,ray,assume_unique=True))
            result.update(iou=both/(len(actual)+len(ray)-both),extras=len(actual)-both,missed=len(ray)-both)
        return result

    def inspect(self,base,wall=False):
        settings=json.loads((base/"settings.json").read_text(encoding="utf8"))
        require(settings.get("layout","standard")==self.layout,"mesh and batch layouts differ")
        results=[]
        seen=set()
        coverage=Counter()
        scenes=Counter()
        for group in ("labels","scenes"):
            name=group+(".wall.jsonl" if wall else ".jsonl")
            for line in (base/name).read_text(encoding="utf8").splitlines():
                row=json.loads(line)
                require(row.get("layout","standard")==self.layout,"wrong frame layout")
                require(row["roll_id"] not in seen,"duplicate roll")
                seen.add(row["roll_id"])
                require(row["source"]=="synthetic" and row["split"]==settings["split"],"wrong origin")
                camera_clip=np.asarray(row["camera_projection"])@np.r_[row["camera_position"],1]
                close(camera_clip[[0,1,3]],0,"camera center differs from projection",.0001)
                with Image.open(base/row["file"]) as im:
                    rgb=np.asarray(im.convert("RGB"))
                with Image.open(base/row["mask"]) as im:
                    mask=np.asarray(im)
                require(rgb.shape[:2]==mask.shape==(row["height"],row["width"]),"image dimensions")
                dice=row.get("dice",[row])
                require(set(np.unique(mask))==set(range(len(dice)+1)),"unexpected mask IDs")
                if group=="labels":
                    coverage[row["rig"],row["style"],row["dice_type"],row["value"]]+=1
                else:
                    scenes[row["rig"]]+=1
                    require((base/row["empty_file"]).is_file(),"missing empty reference")
                for i,die in enumerate(dice,1):
                    require(i==die["mask_id"],"nonsequential mask IDs")
                    try:
                        results.append(self.check_die(row,rgb,mask,die))
                    except Failure as e:
                        raise Failure(f"{row['file']} #{i}: {e}") from e
        for rig in settings["rigs"]:
            require(scenes[rig]==settings["trays"]+int(settings["trays"]>0),"tray count")
            for style in settings["styles"]:
                for n in settings["sides"]:
                    for value in range(1,n+1):
                        require(coverage[rig,style,f"d{n}",value]==settings["poses"],"incomplete crop coverage")
        return results


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch",type=Path)
    parser.add_argument("mesh",type=Path,help="Base path of Blender mesh audit sidecars")
    parser.add_argument("--rays",action="store_true",help="Use rays from mesh audit --batch on these views")
    parser.add_argument("--side-marks",action="store_true",help="Measure RGB of non-scoring inscriptions too")
    parser.add_argument("--wall",action="store_true",help="Use corrected .wall.jsonl sidecars on older batches")
    parser.add_argument("--min-iou",type=float,default=.97,help="Require this mask overlap with --rays")
    parser.add_argument("--output",type=Path)
    parser.add_argument("--proof",action="store_true",help="Require upright contrast and correct token on clear proof crops")
    args=parser.parse_args()
    settings=json.loads((args.batch/"settings.json").read_text(encoding="utf8"))
    initial=None
    if settings["split"]=="train" and settings.get("photo_style"):
        import batch_receipt
        require(args.rays and not args.wall and args.min_iou>=.97 and args.output and
                args.output.resolve()==(args.batch/"pixels.json").resolve() and
                args.mesh.resolve()==(args.batch/"audit").resolve(),"Use audit --rays and pixels.json for training")
        initial=batch_receipt.snapshot(args.batch)
    results=Inspector(args.mesh,args.rays,args.side_marks).inspect(args.batch,args.wall)
    fixed="proof_angle" in json.loads((args.batch/"settings.json").read_text(encoding="utf8"))
    if args.output:
        args.output.write_text(json.dumps(results,indent=2)+"\n",encoding="utf8")
    print(f"Projected bounds, orientation and annotations validated for {len(results)} dice")
    if args.proof or fixed:
        require(any(r["file"].startswith("crops/") for r in results),"no controlled proof crops")
    for group in ("crops","trays"):
        rows=[r for r in results if r["file"].startswith(group+"/")]
        if not rows:
            continue
        scores=[(m,r["text"]) for r in rows for m in r["marks"]]
        matched=sum(m["guess"]==token for m,token in scores)
        print(f"{group}: {matched}/{len(scores)} visible result marks matched by RGB correlation, "
              f"median {np.median([m['score'] for m,_ in scores]):.3f}.")
        if args.side_marks:
            side=[m for r in rows for m in r["adjacent"]]
            large=[m for m in side if m["large"]]
            print(f"  Other marks: {sum(m['guess']==m['text'] for m in side)}/{len(side)}, "
                  f"large subset {sum(m['guess']==m['text'] for m in large)}/{len(large)}.")
        if args.rays:
            print(f"  Mask IoU range {min(r['iou'] for r in rows):.4f} to {max(r['iou'] for r in rows):.4f}, "
                  f"{sum(r['extras'] for r in rows)} extra and {sum(r['missed'] for r in rows)} missing pixels.")
        print("  Uncertain prints",sum(r["print_uncertain"] for r in rows),"of",len(rows))
        if group=="crops" and (args.proof or fixed):
            require(not any(r["partial_scoring_ink"] for r in rows),"partial scoring ink in proof crop")
            require(matched==len(scores),"unexpected text in proof crop")
            require(all(m["score"]>.50 and m["score"]>=m["mirror"]-.015 for m,_ in scores),
                    "proof crop lacks a clear upright inscription")
    if args.rays:
        worst=min(results,key=lambda r:r["iou"])
        require(worst["iou"]>=args.min_iou,
                f"low mask IoU {worst['iou']:.4f} on {worst['file']} #{worst['mask_id']}")


    if initial:
        batch_receipt.pixels(args.batch,initial)


if __name__=="__main__":
    main()
