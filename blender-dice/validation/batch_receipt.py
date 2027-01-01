"""Content receipts shared by Blender, pixel checks and training imports."""
import ast
from hashlib import sha256
from pathlib import Path
import json

HERE=Path(__file__).resolve().parent


def digest(path):
    if not path.is_file() or not path.stat().st_size:
        raise ValueError(f"Missing or empty audit input {path}")
    return sha256(path.read_bytes()).hexdigest()


def source_hashes(entry):
    """Follow local imports, including those in Blender-only code, without executing them."""
    folders = (HERE, HERE.parent / "renderer", HERE.parents[1] / "dice-reader" / "learning")
    sources = {p.stem: p for folder in folders for p in folder.glob("*.py")}
    pending = {entry}
    stamps = {}
    while pending:
        path = sources[pending.pop()]
        if path.name in stamps:
            continue
        # Git can check out identical Python source with different line endings.
        source = path.read_bytes().replace(b"\r\n", b"\n").replace(b"\r", b"\n")
        stamps[path.name] = sha256(source).hexdigest()
        for node in ast.walk(ast.parse(source, filename=str(path))):
            if isinstance(node, ast.ImportFrom) and node.module in sources:
                pending.add(node.module)
            elif isinstance(node, ast.Import):
                pending.update(alias.name for alias in node.names if alias.name in sources)
    return dict(sorted(stamps.items()))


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
    code = source_hashes("render_locator_scenes" if background else "render_polyhedra")
    return dict(files=stamps,renderer=code)


def mesh(folder,base,initial):
    if inputs(folder)!=initial:
        raise ValueError("Inputs changed during mesh audit")
    initial["mesh"]={ext:digest(base.with_suffix("."+ext)) for ext in ("json","npz")}
    initial["validator"]=source_hashes("audit_meshes")
    base.with_suffix(".mesh.json").write_text(json.dumps(initial,sort_keys=True),encoding="utf8")


def snapshot(folder):
    result=inputs(folder)
    result["mesh"]={ext:digest(folder/("audit."+ext)) for ext in ("json","npz")}
    result["validator"]=source_hashes("audit_meshes")
    if result!=json.loads((folder/"audit.mesh.json").read_text(encoding="utf8")):
        raise ValueError("Mesh audit or rendered inputs changed. Rerun the mesh and pixel audits.")
    result["pixel_validator"]=source_hashes("audit_pixels")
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
