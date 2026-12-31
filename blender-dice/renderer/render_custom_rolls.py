"""Request exact combinations of dice for local Blender demo scenes.

Examples of --dice values: "2d20 + d8=7 + d10=0", "d4=2 d6=6 3d12".
See CUSTOM_ROLLS.md for full commands. Use --plan with ordinary Python to
inspect the chosen faces. Only a render needs Blender.
"""
import argparse
from collections import Counter
from dataclasses import replace
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import random
import re
import shutil
import subprocess
import sys
import time

SIDES = (4, 6, 8, 10, 12, 20)
DEFAULT = "d4 + d6 + d8 + d10 + d12 + d20"
LIGHTS = ("diffuse", "desk", "window", "softbox", "tent", "webcam")
SIZES = {"1200x800": (1200, 800), "1440x960": (1440, 960), "1280x720": (1280, 720),
         "1920x1080": (1920, 1080), "3840x2160": (3840, 2160)}


def parse_dice(expression):
    def invalid(message):
        raise ValueError(f"{expression!r} — {message}")
    terms = re.split(r"\s*\+\s*|\s+", expression.strip().lower())
    dice = []
    for term in terms:
        match = re.fullmatch(r"([1-9][0-9]?)?d(4|6|8|10|12|20)(?:=(0|[1-9][0-9]?))?", term)
        if not match:
            invalid("use terms like d4 + 2d8 + d10=0")
        count, sides, value = match.groups()
        count, sides = int(count or 1), int(sides)
        if value is not None:
            value = int(value)
            if sides==10 and value==0:
                value = 10
            if not 1<=value<=sides:
                invalid(f"d{sides} cannot score {value}")
        if len(dice)+count>12:
            invalid("the Windows reader accepts at most twelve dice")
        dice.extend([(sides,value)]*count)
    return dice


def configuration(argv):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dice",action="append",help="Repeat this option to cycle through different rolls")
    p.add_argument("--repeat",type=int,default=1,help="Number of passes through the list")
    p.add_argument("--styles",default="lagoon,shell,scarlet,citron",
                   help="Comma-separated finishes. One finish gives a matching set.")
    p.add_argument("--patina-contrast",type=float,default=1.,
                   help="Keep the Patina font and geometry, vary its dark veins from 0 (plain) to 1 (original)")
    p.add_argument("--tray",default="flannel")
    p.add_argument("--light",choices=LIGHTS,default="diffuse")
    p.add_argument("--tilt",type=float,default=4.,help="Degrees away from vertical, 0 to 12")
    p.add_argument("--resolution",choices=SIZES,default="1440x960")
    p.add_argument("--layout",choices=("standard","reflected","scrambled"),default="standard")
    p.add_argument("--samples",type=int,default=24)
    p.add_argument("--seed",type=int,default=581933)
    p.add_argument("--cpu",action="store_true")
    p.add_argument("--raw",action="store_true")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--plan",action="store_true",help="Preview the requested faces without rendering")
    mode.add_argument("--read",action="store_true",help="Launch Blender from Python and compare the original and Studio ZIPs with a known count")
    p.add_argument("--out",type=Path)
    a = p.parse_args(argv)
    a.dice = a.dice or [DEFAULT]
    try:
        a.recipes = [parse_dice(raw) for raw in a.dice]
    except ValueError as e:
        p.error(str(e))
    a.styles = tuple(s.strip().lower() for s in a.styles.split(","))
    if not all(a.styles) or len(a.styles)!=len(set(a.styles)):
        p.error("choose one or more distinct finishes")
    if not 0<=a.patina_contrast<=1 or (a.patina_contrast!=1 and "patina" not in a.styles):
        p.error("choose a contrast from 0 to 1 and include patina in the styles")
    if not (0<=a.tilt<=12 and 1<=a.samples<=1024 and 0<=a.seed<=2147483647):
        p.error("use tilt 0 to 12, samples 1 to 1024 and a nonnegative 31-bit seed")
    a.trays = a.repeat*len(a.recipes)
    if not 1<=a.trays<=1000:
        p.error("request 1 to 1000 scenes")
    if not a.plan and (not a.out or a.out.exists()):
        p.error("--out must name a new directory")
    a.sides = tuple(sorted({s for recipe in a.recipes for s,_ in recipe}))
    a.group, a.rigs = "custom",(a.tray,)
    a.quick = a.large = a.all_types = False
    a.poses = a.extra = a.extra_d4 = 0
    return a


def plan(a):
    rows = []
    for j in range(a.trays):
        recipe = j%len(a.recipes)
        # Independent streams keep the values fixed for a change of finish,
        # camera, light or output dimensions.
        scores = random.Random(f"custom:values:{a.seed}:{j}")
        palette = random.Random(f"custom:palette:{a.seed}:{j}")
        queue = []
        labels = []
        for sides,value in a.recipes[recipe]:
            if not queue:
                queue = list(a.styles)
                palette.shuffle(queue)
            score = value if value is not None else scores.randint(1,sides)
            labels.append(dict(sides=sides,style=queue.pop(),value=score,
                               text="0" if sides==score==10 else str(score)))
        rows.append(dict(index=j,expression=a.dice[recipe],dice=labels,
                         total=sum(item["value"] for item in labels)))
    return rows


def tint(base,vein,amount):
    # Interpolate the same sRGB endpoints used to define the Blender color ramp.
    def channel(i):
        a,b=int(base[i:i+2],16),int(vein[i:i+2],16)
        return round(a+(b-a)*amount)
    return "".join(f"{channel(i):02x}" for i in (0,2,4))


def render(args,rows):
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    import render_dataset as studio
    unknown = set(args.styles)-set(studio.m.SETS)
    if unknown:
        raise ValueError("Unknown finishes "+", ".join(sorted(unknown)))
    if args.tray not in studio.m.GROUNDS:
        raise ValueError("Unknown tray "+args.tray)
    if set(args.styles)&set(studio.m.TIP_FONTS) and set(args.sides)!={4}:
        raise ValueError("Tip-specific fonts are only prepared for d4 dice")
    if studio.bpy.data.filepath:
        raise RuntimeError("Use a new, unsaved Blender scene with --factory-startup")
    studio.SPLITS[args.group] = "demo"
    size = SIZES[args.resolution]
    reference = (1280,720) if size[0]*9==size[1]*16 else (1200,800)
    profile = dict(requested=rows,tilt=args.tilt,resolution=args.resolution,light=args.light,
                   layout_reference=reference,
                   tray=args.tray,layout=args.layout,seed=args.seed,samples=args.samples,raw=args.raw)
    if args.patina_contrast!=1:
        profile["patina_contrast"]=args.patina_contrast
    batch = sha256(json.dumps(profile,sort_keys=True).encode("utf8")).hexdigest()[:12]

    class Requested(studio.Session):
        def trays(self,scenes,rig):
            self.meta["request"] = profile
            self.meta["batch"] = batch
            light = studio.illuminate(self.scene,self.lights,random.Random(f"lights:{args.seed}"),args.light)
            largest = max(len(r["dice"]) for r in rows)
            span = (15.4 if largest<=6 else 19.9)*max(1,size[0]/size[1]/1.5)
            # Scatter has a pixel margin. Fix the projection used to choose
            # poses so rendering at another resolution never changes the roll.
            placement = studio.camera(self.scene,self.cam,reference,(0,0,.97),math.radians(args.tilt),48.,span,.8,.22)
            view = studio.camera(self.scene,self.cam,size,(0,0,.97),math.radians(args.tilt),48.,span,.8,.22)
            exposure = .91 if args.light=="desk" else .61
            rng = random.Random(f"custom:render:{args.seed}")
            empty = self.shot(scenes,batch+"_empty",rig,[],view,rng,light,exposure,"empty")
            for row in rows:
                used = Counter()
                objects = []
                for label in row["dice"]:
                    k = (label["sides"],label["style"])
                    instances = self.inventory.instances[k]
                    if used[k]==len(instances):
                        instances.append(studio.instance(self.inventory.assets[k]))
                    objects.append((instances[used[k]],label["value"]))
                    used[k]+=1
                layout = random.Random(f"custom:place:{args.seed}:{row['index']}")
                poses = studio.scatter(objects,placement,layout,min_gap=.009*reference[0])
                if len({d.asset.obj.name for d in poses})!=len(objects):
                    raise ValueError("The same Blender object was used for two dice")
                # scatter places d4s first so all three tip inscriptions are visible.
                # Check identity by multiplicity, never by order or total alone.
                actual = Counter((d.asset.spec.sides,d.value,d.asset.style) for d in poses)
                expected = Counter((d["sides"],d["value"],d["style"]) for d in row["dice"])
                if actual!=expected:
                    raise ValueError(f"Layout differs from request {row['index']}")
                stem = f"{batch}_roll_{row['index']:04d}"
                self.shot(scenes,stem,rig,poses,view,rng,light,exposure,"requested",empty)

    original = studio.m.SETS["patina"]
    try:
        if args.patina_contrast!=1:
            studio.m.SETS["patina"]=replace(original,
                body=tint(original.vein,original.body,args.patina_contrast),
                accent=tint(original.vein,original.accent,args.patina_contrast))
        Requested(args).run()
    finally:
        studio.m.SETS["patina"]=original


def wait_for_render(child,folder,grace=90):
    # Occasionally the GPU process stalls on shutdown after the final settings
    # file. No time limit applies while the renderer is still producing images.
    done_at = None
    while True:
        try:
            status = child.wait(timeout=5)
        except subprocess.TimeoutExpired:
            if done_at is None:
                if (folder/"settings.json").is_file():
                    done_at = time.monotonic()
            elif time.monotonic()-done_at>=grace:
                data = json.loads((folder/"settings.json").read_text(encoding="utf8"))
                if data["group"]!="custom" or data["frames"]!=data["trays"]+1:
                    raise RuntimeError("Blender has not produced a complete render")
                print("Blender stalled after writing the final settings. Closing this background instance and verifying the files.",file=sys.stderr)
                child.terminate()
                child.wait(timeout=30)
                return
            continue
        if status:
            raise subprocess.CalledProcessError(status,child.args)
        return


def render_and_read(argv,folder):
    script = Path(__file__).resolve()
    reader = script.parents[2]/"dice-reader"
    for rel in ("out/releases/DiceReader-Studio-win-x64.zip", "out/releases/DiceReader-win-x64.zip"):
        if not (reader/rel).is_file():
            raise FileNotFoundError("This comparison needs "+str(reader/rel))
    if "bpy" in sys.modules:
        raise RuntimeError("Use ordinary Python for --read. Within Blender, omit --read.")
    blender = os.environ.get("BLENDER_EXE") or shutil.which("blender") or (
        r"C:\Program Files\Blender Foundation\Blender 5.0\blender.exe")
    if not Path(blender).is_file():
        raise FileNotFoundError("Set BLENDER_EXE to the full path of the local Blender executable.")
    child = subprocess.Popen([blender,"--background","--factory-startup","--python-exit-code","1",
                              "--threads","2","--python",str(script),"--",
                              *(arg for arg in argv if arg!="--read")])
    wait_for_render(child,folder)
    subprocess.run([sys.executable,"-s","-B","evaluation/evaluate_custom_rolls.py",str(folder.resolve())],
                   check=True,cwd=reader)


if __name__=="__main__":
    argv = sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else sys.argv[1:]
    args = configuration(argv)
    rows = plan(args)
    if args.plan:
        print(json.dumps(rows,indent=2))
    elif args.read:
        render_and_read(argv,args.out)
    else:
        render(args,rows)
