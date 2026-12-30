"""Generate the fixed synthetic development replay documented in docs/reports/roll-sequences.md."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
from math import sin, tau
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

from simulate_camera_frames import ORIGINAL, SIZE, SCALE, project

ROOT = Path(__file__).resolve().parents[2] / "render-review"
SOURCE = ROOT / "poly-dev"
OUTPUT = ROOT / "poly-sequence"
SEED = 62173
STILL = 22
CHANGE = 4
PERIOD_MS = 110


def stream(key):
    digest = sha256(f"{SEED}/{key}".encode()).digest()
    return np.random.default_rng(int.from_bytes(digest[:8], "little"))


def load(row):
    name = Path(row["file"])
    if name.parent != Path("trays") or name.suffix != ".png" or row["split"] != "dev":
        raise ValueError(f"Unexpected source {name}")
    with Image.open(SOURCE / name) as image:
        if image.size != ORIGINAL:
            raise ValueError(name)
        return image.convert("RGB").resize(SIZE, Image.Resampling.LANCZOS)


def sensor(key):
    rng = stream(key)
    return dict(ev=rng.uniform(-.16,.16), warmth=rng.uniform(-.03,.03),
                blur=rng.uniform(.35,.65), noise=rng.uniform(1.5,3.5),
                quality=int(rng.integers(76,91)), phase=rng.uniform(0,tau))


def expose(image, profile, key, tick, glare=None, shift=False):
    rng = stream(f"{key}/{tick}")
    phase = profile["phase"] + tick * .39
    settle = max(0, 2-tick) if tick >= 0 else 0
    ev = profile["ev"] + .045*sin(phase) + .035*settle
    warm = profile["warmth"] + .004*sin(.7*phase)
    blur = profile["blur"] + .065*sin(.8*phase) + .10*settle
    q = profile["quality"] + int(rng.integers(-1,2))
    pixels = np.array(image.filter(ImageFilter.GaussianBlur(blur)), dtype=np.float32)
    if shift:
        # A single camera bump. Extend edge pixels rather than wrapping around.
        pixels = pixels[np.maximum(0,np.arange(SIZE[1])-1)][:,np.minimum(SIZE[0]-1,np.arange(SIZE[0])+1)]
    pixels *= 2**(ev/2.2) * np.array([1+warm,1,1-warm], dtype=np.float32)
    if glare is not None:
        x,y = glare
        yy,xx = np.ogrid[:SIZE[1], :SIZE[0]]
        pixels += (95 * np.exp(-.5*(((xx-x)/6)**2+((yy-y)/4)**2)))[...,None]
    pixels += profile["noise"] * rng.standard_normal(pixels.shape, dtype=np.float32)
    out = BytesIO()
    Image.fromarray(pixels.round().clip(0,255).astype(np.uint8)).save(
        out, "JPEG", quality=q, subsampling=2)
    return out.getvalue(), dict(ev=round(ev,5), warmth=round(warm,5), blur=round(blur,5), quality=q)


def generate(verify):
    raw = (SOURCE/"scenes.jsonl").read_bytes()
    rows = list(map(json.loads, raw.splitlines()))
    empty = {r["rig"]:r for r in rows if not r["dice"]}
    if (len(rows),len(empty),sum(len(r["dice"]) for r in rows)) != (75,3,252):
        raise ValueError("Expected the 72-roll poly-dev snapshot plus three empty controls")
    if len({r["roll_id"] for r in rows})!=75:
        raise ValueError("Duplicate sequence ID")
    if not verify:
        OUTPUT.mkdir()
        (OUTPUT/"frames").mkdir()
    fingerprints = set()
    total_bytes = 0

    def emit(name, data):
        nonlocal total_bytes
        if name.endswith(".jpg"):
            digest = sha256(data).digest()
            if digest in fingerprints:
                raise ValueError(f"Repeated camera frame {name}")
            fingerprints.add(digest)
        path = OUTPUT/name
        total_bytes += len(data)
        if verify:
            if path.read_bytes()!=data:
                raise ValueError(f"Replay mismatch in {path}")
        else:
            with path.open("xb") as f:
                f.write(data)

    references = {}
    for rig,row in empty.items():
        key = row["roll_id"] + "/reference"
        name = f"frames/ref_{Path(row['file']).stem}.jpg"
        exposure = sensor(key)
        data, params = expose(load(row), exposure, key, -1)
        emit(name,data)
        references[rig] = dict(file=name,noise=exposure["noise"],**params)

    sequences = []
    for index,row in enumerate(rows):
        # Move to another actual layout on the same surface. The cyclic order
        # is fixed before evaluation. Successor frames are motion probes only.
        peers = [r for r in rows if r["rig"]==row["rig"]]
        successor = peers[(peers.index(row)+1)%len(peers)]
        key = row["roll_id"]
        profile = sensor(key)
        original, replacement = load(row), load(successor)
        dice = []
        for die in row["dice"]:
            label = {k:die[k] for k in ("dice_type","value","die_xywh")}
            project(label)
            dice.append(label)
        glare = [SIZE[0]/2,SIZE[1]/2]
        if dice:
            x,y,w,h = dice[index%len(dice)]["die_xywh"]
            glare = [round(x+.48*w,3),round(y+.47*h,3)]
        frames = []
        for tick in range(STILL+CHANGE):
            phase = ("change" if tick>=STILL else "settle" if tick<2 else
                     "glare" if tick==4 else "bump" if tick==14 else "still")
            data,params = expose(replacement if tick>=STILL else original,profile,key,tick,
                                 glare if phase=="glare" else None, phase=="bump")
            name = f"frames/{index:03d}_{tick:02d}.jpg"
            emit(name,data)
            frames.append(dict(file=name,ms=tick*PERIOD_MS,phase=phase,**params))
        sequences.append(dict(roll_id=key,rig=row["rig"],split="dev",file=row["file"],dice=dice,
                              empty_file=references[row["rig"]]["file"],frames=frames,glare_xy=glare,
                              successor=successor["roll_id"],noise=profile["noise"]))
    settings = dict(seed=SEED,source="poly-dev",source_manifest_sha256=sha256(raw).hexdigest(),
                    size=SIZE,scale=SCALE,period_ms=PERIOD_MS,stationary_frames=STILL,
                    change_frames=CHANGE,references=references,distinct_jpegs=len(fingerprints))
    emit("settings.json",(json.dumps(settings,indent=2)+"\n").encode())
    emit("sequences.jsonl","".join(json.dumps(r)+"\n" for r in sequences).encode())
    print(f"{'Verified' if verify else 'Generated'} {len(sequences)} sequences, "
          f"{len(fingerprints)} distinct JPEGs, {total_bytes/1024**2:.1f} MiB")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify",action="store_true",help="Regenerate in memory and compare bytes")
    generate(parser.parse_args().verify)
