"""Build a local comparison page. Reference existing images, never copy them."""
import argparse
import csv
import json
from pathlib import Path
import struct


ROOT=Path(__file__).resolve().parents[2]
REVIEW=ROOT/"render-review"
PHOTOS=ROOT/"dice-image-set"/"real-images"/"d6"
PAIRS=(
    ("Lime", "86d79abb71354f_d6_4", "emboss_fern",
     "Look at the silver paint in the 4. In the camera photo you can see texture inside the stroke and a dark edge where the paint meets the green resin. The render has smoother strokes."),
    ("Red resin", "4a71202a04e94e_d6_1", "pepper_claret",
     "Compare the straight white 1 and how much paint shows through from the back of the die. A clear finish can put several numerals in one line of sight."),
    ("Yellow", "532ca0222aa24d_d6_6", "knit_sunbeam",
     "Look for the dot beside the cyan 6 and the glare on the rounded edges. Small bright details can disappear first when a camera overexposes."),
    ("Silver", "13ef8bea64014e_d6_1", "emboss_patina",
     "The dark 1 competes with the marbling. Its thin strokes can look like seams, even with an accurate label."),
    ("Pink", "c0b1314607964e_d6_3", "pepper_petal",
     "The white 3 crosses light and dark patches. Its contrast changes along the stroke as the resin underneath gets lighter."),
    ("Amber", "fda0396be4bb47_d6_6", "emboss_cinder",
     "The blue strokes and dark outline are separate from the border decoration. A detector has to keep the border out of the result."),
    ("Speckles", "0ad4a52e9f654b_d6_6", "knit_graphite",
     "The red 6 must stand out from pale flecks. This is the sole manually reviewed example of the speckled black finish."),
)
# Each pair illustrates a different potential confusion. Only training and
# development renders are permitted. Names match the recipes in STUDIO_CAPTURE.
FACES=(
    ("d4 apex", "Three copies of the result",
     "Read the three digits nearest the point where the faces meet, near the middle of the image. All three give the same score. The digits near the outside corners belong to other results.",
     ("soft","emboss_inkblue_d4_000_01"),("soft","pepper_chalk_d4_000_04")),
    ("Heavy strokes", "A wide 1 and a heavy 4",
     "Viewed at a steep angle, a digit can look like a short bar. These d4s have the same scoring convention and different typefaces. Compare the openings inside the digits.",
     ("train-tip","linen_stout_d4_000_01"),("train-tip","linen_cooper_d4_002_04")),
    ("6 and 9", "Find the bottom of the digit",
     "The dot goes at the lower right. An underline belongs below the number. Watch what happens to these cues when the die rotates.",
     ("train-stone","flannel_glacier_d20_000_06"),("soft","emboss_inkblue_d10_000_09")),
    ("d10 zero", "A printed 0 means 10 here",
     "These are single numbered d10s. A 0 is the tenth result. Percentile dice that read 00, 10, 20 and so on need a different convention.",
     ("soft","pepper_chalk_d10_000_10"),("soft","emboss_ochre_d10_000_01")),
    ("d8 and d20", "Two triangular scoring faces",
     "Both shapes show a triangle on top. On pale marbled dice, large soft lights can almost erase the edges. Check the outline, side faces and nearby numbers too.",
     ("train-stone","flannel_alabaster_d8_000_03"),("train-stone","flannel_alabaster_d20_000_11")),
    ("d12 and d20", "A pentagon or a triangle",
     "The d12 has a pentagonal face. The d20 has a triangular one, with more neighbors visible around it. Both examples show the same score.",
     ("dev","slate_ceramic_d12_000_10"),("dev","slate_ceramic_d20_000_10")),
    ("Glare", "The correct label can still be hard to see",
     "Both meshes carry 16. A check using the known face and typeface favored 18 in the first view. A paint outline shows where to look, even if glare hides part of a stroke.",
     ("train-a","linen_indigo_d20_001_16"),("train-a","linen_indigo_d20_000_16")),
)
ROLLS=(
    ("Full set","Six shapes in one roll",
     "A d4, d6, d8, d10, d12 and d20 share a frame. Compare the empty view to see the background that should stay unchanged.",
     "soft","emboss_tray_0004"),
    ("Narrow gap","Separate bodies can share a box",
     "The first pair has only a small gap. Their rectangular bounds can overlap even though their silhouettes are disjoint.",
     "close/dev/tight","dev_oak_tight_tight_012"),
    ("Touching","Two dice, both scores visible",
     "The solids touch at a verified point in 3D. A single connected foreground region does not establish that there is only one die.",
     "close/dev/contact","dev_pepper_contact_contact_003"),
    ("Duplicates","Two identical outcomes",
     "Both dice have the same shape, color and score. The reader needs to count positions as well as values.",
     "close/dev/contact","dev_oak_contact_contact_004"),
    ("Stacked","One score is underneath another die",
     "The top die is readable. The lower result is covered, so the whole roll should be withheld. Hidden scores are omitted here.",
     "close/dev/challenge","dev_oak_challenge_stacked_003"),
    ("Clipped","A score crosses the edge of the frame",
     "The die is partly inside the frame. The cutoff removes scoring paint, so a reliable answer needs a new view.",
     "close/dev/challenge","dev_oak_challenge_clipped_002"),
)


def image(path):
    """Return an image reference inside the workspace, relative to the guide folder."""
    if not path.resolve().is_relative_to(ROOT):
        raise ValueError("Expected a workspace image")
    with path.open("rb") as f:
        head=f.read(24)
    if head[:8]!=b"\x89PNG\r\n\x1a\n" or head[12:16]!=b"IHDR":
        raise ValueError(path)
    w,h=struct.unpack(">II",head[16:24])
    return dict(src="../.."+"/"+path.relative_to(ROOT).as_posix(),w=w,h=h)


def photo(r):
    if "clipped" in r["flags"]:
        raise ValueError("Choose an unclipped camera crop")
    die=dict(body=[int(r[k]) for k in ("x","y","w","h")],
             ink=[int(r["m"+k]) for k in ("x","y","w","h")])
    out=image(PHOTOS/r["file"])
    out.update(title="Camera photo",caption="Manual boxes" + (" · body edge uncertain" if r["flags"] else ""),
               dice=[die])
    return out


def examples():
    wanted={}
    def want(group,name,kind="labels"):
        file=("crops/" if kind=="labels" else "trays/")+name+".png"
        wanted.setdefault((group,kind),{})[file]={}
        return wanted[group,kind][file]
    with (ROOT/"dice-reader"/"checks"/"d6_boxes.csv").open(encoding="utf8",newline="") as f:
        photos={Path(r["file"]).stem:r for r in csv.DictReader(f)}
    camera,faces,trays=[],[],[]
    for label,key,rig_style,desc in PAIRS:
        row=photos[key]
        value=int(row["value"])
        camera.append(dict(label=label,title=f"{label} · d6 showing {value}",description=desc,
                           items=[photo(row),want("sensor-second",f"{rig_style}_d6_000_{value:02d}")]))
    for label,title,desc,a,b in FACES:
        faces.append(dict(label=label,title=title,description=desc,items=[want(*a),want(*b)]))
    for label,title,desc,batch,file in ROLLS:
        trays.append(dict(label=label,title=title,description=desc,items=[want(batch,file,"scenes")]))
    for (group,kind),requested in wanted.items():
        base=REVIEW/"datasets" if group.startswith("train-") or group=="guard-train" else REVIEW
        folder=base/("studio-"+group)
        with (folder/(kind+".jsonl")).open(encoding="utf8") as src:
            for line in src:
                row=json.loads(line)
                if row["file"] not in requested:
                    continue
                if row["split"] not in ("train","dev"):
                    raise ValueError("Only training and development batches belong in this guide")
                entry=requested[row["file"]]
                entry.update(image(folder/row["file"]),dice=[])
                if kind=="labels":
                    entry.update(title=f'{row["dice_type"]} · {row["value"]}',
                                 caption=f'{row["style"].capitalize()} · {row["rig"]}')
                    if group=="sensor-second":
                        entry["title"]="Blender render"
                else:
                    empty=image(folder/row["empty_file"])
                    gap=row.get("spacing",{}).get("gap_px")
                    caption=f'{len(row["dice"])} dice' if len(row["dice"])>1 else "1 die"
                    if gap and gap>0:
                        caption+=f" · {gap:.1f} px gap"
                    entry.update(title="Withhold roll" if row.get("reject_roll") else "Readable reference",
                                 caption=caption,empty=empty["src"])
                for die in row.get("dice",[row]):
                    ok=die.get("readable",True)
                    rec=dict(body=die["die_xywh"],value=f'{die["dice_type"]} · {die["value"]}' if ok else "Hidden")
                    if ok:
                        rec.update(ink=die["mark_xywh"],quads=[m["quad"] for m in die["marks"] if m["scoring"]])
                    entry["dice"].append(rec)
        for key,item in requested.items():
            if not item:
                raise ValueError(f"Missing guide image {folder/key}")
    return [camera,faces,trays]


def generate(out):
    if out.resolve().parent!=REVIEW.resolve() or not out.name.startswith("studio-"):
        raise ValueError("Choose a new directory named studio-* under render-review")
    data=json.dumps(examples(),ensure_ascii=False,allow_nan=False,separators=(",",":")).replace("<","\\u003c")
    template=Path(__file__).with_suffix(".html").read_text(encoding="utf8")
    out.mkdir(exist_ok=False)
    target=out/"index.html"
    with target.open("x",encoding="utf8") as dst:
        dst.write(template.replace("/*EXAMPLES*/[]",data))
    print(target.resolve())


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,default=REVIEW/"studio-guide")
    generate(parser.parse_args().out)

