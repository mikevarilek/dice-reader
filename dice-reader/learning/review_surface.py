"""Prepare a visual contact sheet and sign off only the exact inspected training batch."""
import argparse
from pathlib import Path

from PIL import Image, ImageDraw
from capture_policy import DATA, validate_surface
from locator_data import synthetic
from review_captures import require
from review_jobs import REPO, read_json, save_json
from trial_inputs import batch_receipt


def inspect(folder, reviewer=None, notes=None):
    require(folder.is_relative_to((REPO/"render-review/datasets").resolve()),"Use a local training batch")
    info=read_json(folder/"settings.json")
    validate_surface(info["surface_profile"],DATA)
    initial=batch_receipt.inputs(folder,True)
    rows=[r for r in synthetic(matched=[folder],only_matched=True) if r.get("matched")]
    require(info["split"]=="train" and info["frames"]==len(rows)==2*(1+info["trays"]) and
            sum(not r["boxes"] for r in rows)==2 and any(len(r["boxes"])>1 for r in rows),
            "Need two empty controls and mixed rolls")
    sheet=Image.new("RGB",(960,320*((len(rows)+1)//2)))
    for i,row in enumerate(rows):
        with Image.open(REPO/row["file"]) as im:
            require(list(im.size)==row["size"],"Unexpected rendered dimensions")
            im=im.convert("RGB")
            draw=ImageDraw.Draw(im)
            for x,y,w,h in row["boxes"]:
                draw.rectangle((x,y,x+w,y+h),outline="cyan",width=2)
            sheet.paste(im.resize((480,320)),(480*(i%2),320*(i//2)))
    require(initial==batch_receipt.inputs(folder,True),"Batch changed during review")
    image=folder/"surface.jpg"
    pending=folder/"surface-preview.json"
    if reviewer:
        preview=read_json(pending)
        require(notes and notes.strip() and reviewer.strip() and preview["inputs"]==initial and
                preview["sheet"]==batch_receipt.digest(image),"Reinspect the current images before approval")
        save_json(folder/"surface-review.json",dict(preview,reviewer=reviewer,notes=notes))
    else:
        sheet.save(image,quality=94)
        save_json(pending,dict(inputs=initial,sheet=batch_receipt.digest(image)))
        print(image)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("batch",type=Path)
    cli.add_argument("--reviewer")
    cli.add_argument("--notes")
    args=cli.parse_args()
    inspect(args.batch.resolve(),args.reviewer,args.notes)
