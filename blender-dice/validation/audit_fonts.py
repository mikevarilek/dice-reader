"""Compare ray-tested Blender paint to independent FreeType numerals. See docs/guides/mesh-audit.md."""
import argparse
from functools import lru_cache
import json
from pathlib import Path

import numpy as np
from PIL import ImageFont

from audit_geometry import require, visible_text


def trim(mask):
    y,x=np.where(mask)
    require(len(y)>0,"missing ink")
    return mask[y.min():y.max()+1,x.min():x.max()+1]


def strip_cue(mask,cue):
    """Find actual empty space before an underline or a lower-right dot."""
    if cue=="none":
        return mask
    a=mask if cue=="line" else mask.T
    gaps=np.flatnonzero(~a.any(axis=1))
    require(len(gaps)>0,f"no gap before {cue}")
    j=int(gaps[-1])
    require(.55<j/len(a)<.97,"cue is misplaced")
    tail=a[j+1:]
    if cue=="line":
        # The rounded calibrated stroke is shorter than the full-width
        # rectangular one. Both should be centered, broad and continuous.
        x=np.flatnonzero(tail.any(axis=0))
        require(len(x)>.55*tail.shape[1] and len(x)>3*tail.shape[0] and trim(tail).mean()>.85,
                "undersized or fragmented underline")
        require(abs(x[0]+x[-1]+1-tail.shape[1])<.12*tail.shape[1],"off-center underline")
    else:
        require(not tail[:,:int(tail.shape[1]*.65)].any(),"dot not at lower right")
        blob=trim(tail)
        require(.56<blob.mean()<.95,"dot shape")
    return trim(mask[:j] if cue=="line" else mask[:,:j])


def square(mask,size):
    y,x=mask.shape
    g=(np.arange(size)+.5)/size
    return mask[np.ix_((y*g).astype(int),(x*g).astype(int))]


@lru_cache(None)
def templates(path,size):
    # Use Pillow's font renderer, bypassing Blender's FONT object, vector
    # outlines, meshes, label string construction and mask generator.
    font=ImageFont.truetype(str(path),256)
    out=[]
    for number in range(21):
        glyph=font.getmask(str(number),mode="L")
        ink=np.asarray(glyph,dtype=np.uint8).reshape(glyph.size[::-1])>=128
        out.append(square(trim(ink),size))
    return np.array(out)


def compare(mask,reference):
    candidates=np.array([mask,mask[:,::-1],mask[::-1,::-1],mask[::-1]])
    match=np.logical_and(candidates[:,None],reference)
    union=np.logical_or(candidates[:,None],reference)
    scores=match.sum((2,3))/union.sum((2,3))
    return scores


def inspect(meshes,rasters,fonts):
    records=[]
    for m in meshes:
        for d in m["details"]:
            target=int(visible_text(m["sides"],d["value"]))
            ink=rasters[d["id"]]
            shape=strip_cue(ink,d["cue"])
            ref=templates(fonts/m["font"],ink.shape[0])
            scores=compare(square(shape,ink.shape[0]),ref)
            guesses=scores[0]
            predicted=int(guesses.argmax())
            score=float(guesses[target])
            flipped=float(max(scores[1:,target]))
            # Symmetric digits can tie under flips, e.g. many 0s. Mark only
            # those where their reference itself is visibly asymmetric.
            asymmetry=float(1-compare(ref[target],ref[[target]])[1,0])
            records.append(dict(id=d["id"],target=target,guess=predicted,iou=score,
                                rotated_or_flipped=flipped,mirror=float(scores[1,target]),
                                mirror_asymmetry=asymmetry))
    return records


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mesh",type=Path,help="Base name of mesh audit sidecars")
    parser.add_argument("--fonts",type=Path,default=Path("C:/Windows/Fonts"))
    parser.add_argument("--output",type=Path)
    args=parser.parse_args()
    meshes=json.loads(args.mesh.with_suffix(".json").read_text(encoding="utf8"))["meshes"]
    with np.load(args.mesh.with_suffix(".npz")) as data:
        results=inspect(meshes,data,args.fonts)
    require(len(results)>0,"no inscriptions")
    if args.output:
        args.output.write_text(json.dumps(results,indent=2)+"\n",encoding="utf8")
    for r in results:
        tag=r["id"]
        require(r["target"]==r["guess"] and r["iou"]>.80, f"{tag}: unexpected numeral {r}")
        require(r["rotated_or_flipped"]<=r["iou"]+.015,f"{tag}: wrong orientation {r}")
        if r["mirror_asymmetry"]>.08:
            require(r["mirror"]<r["iou"],f"{tag}: likely mirror")
    print(f"PASS {len(results)} inscriptions, {len(meshes)} meshes. "
          f"Min/median IoU {min(r['iou'] for r in results):.3f}/"
          f"{np.median([r['iou'] for r in results]):.3f}. "
          f"{sum(r['mirror_asymmetry']>.08 for r in results)} asymmetric references.")


if __name__=="__main__":
    main()
