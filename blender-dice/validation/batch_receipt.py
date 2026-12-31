"""Content receipts shared by Blender, pixel checks and training imports."""
from hashlib import sha256
from pathlib import Path
import json

HERE=Path(__file__).resolve().parent


def digest(path):
    if not path.is_file() or not path.stat().st_size:
        raise ValueError(f"Missing or empty audit input {path}")
    return sha256(path.read_bytes()).hexdigest()


def inputs(folder,background=False):
    folder=folder.resolve()
    files=["settings.json","scenes.jsonl"]
    if not background:
        files.append("labels.jsonl")
    for manifest in list(files[1:]):
        for line in (folder/manifest).read_text(encoding="utf8").splitlines():
            row=json.loads(line)
            files.extend([row["file"],row["mask"]])
    if not all((folder/f).resolve().is_relative_to(folder) for f in files):
        raise ValueError("Render path escapes batch")
    stamps={k:digest(folder/k) for k in files}
    code={p.name:digest(p) for p in sorted((HERE.parent/"renderer").glob("*.py"))}
    return dict(files=stamps,renderer=code)


def mesh(folder,base,initial):
    if inputs(folder)!=initial:
        raise ValueError("Inputs changed during mesh audit")
    initial["mesh"]={ext:digest(base.with_suffix("."+ext)) for ext in ("json","npz")}
    initial["validator"]=digest(HERE/"audit_meshes.py")
    base.with_suffix(".mesh.json").write_text(json.dumps(initial,sort_keys=True),encoding="utf8")


def snapshot(folder):
    result=inputs(folder)
    result["mesh"]={ext:digest(folder/("audit."+ext)) for ext in ("json","npz")}
    result["validator"]=digest(HERE/"audit_meshes.py")
    if result!=json.loads((folder/"audit.mesh.json").read_text(encoding="utf8")):
        raise ValueError("Mesh audit or rendered inputs changed")
    result["pixel_validator"]=digest(HERE/"audit_pixels.py")
    return result


def pixels(folder,initial):
    if snapshot(folder)!=initial:
        raise ValueError("Batch changed during pixel audit")
    initial["pixels"]=digest(folder/"pixels.json")
    (folder/"validated.json").write_text(json.dumps(initial,sort_keys=True),encoding="utf8")


def verify(folder):
    receipt=snapshot(folder)
    receipt["pixels"]=digest(folder/"pixels.json")
    if receipt!=json.loads((folder/"validated.json").read_text(encoding="utf8")):
        raise ValueError("Pixel receipt differs. Rerun the mesh and pixel audits.")
    return digest(folder/"validated.json")
