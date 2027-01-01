"""Shared camera eligibility. Standard library only, also imported inside Blender."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

REPO = Path(__file__).resolve().parents[2]
DATA = REPO / "local-data"
REVIEW_STAGES = ("incoming", "processing", "needs-review", "dataset/training", "dataset/validation")
POOL_STAGES = (*REVIEW_STAGES, "dataset/test", "excluded")
INPUTS = ("frame.png", "prediction.json", "annotation.json", "empty.png")
SAFE = re.compile(r"[a-zA-Z0-9_-]{1,96}")
BAD_DATA = (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError, SyntaxError)


def read(path):
    data=json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data,dict):
        raise ValueError(f"Expected a JSON object in {path.name}")
    return data


def identifiers(labels):
    values = [labels.get("set",""), *(d.get("set","") for d in labels.get("dice",[]))]
    return {v.strip().casefold() for v in values if v.strip()}


def roll_key(p):
    return p["session"].casefold()+"/"+p["roll_id"]


def pool_mode(root):
    return (root/"incoming").is_dir() or (root/"dataset").is_dir()


def capture_folders(root):
    if not pool_mode(root):
        yield from sorted((root/"captures").glob("*/*"))
        return
    seen=set()
    for stage in ("captures", *REVIEW_STAGES):
        for folder in sorted((root/stage).glob("*/*")):
            if not folder.is_dir():
                continue
            if folder.resolve()!=folder or folder.parts[-2:] in seen:
                raise ValueError(f"Repeated or linked frame at {folder}")
            seen.add(folder.parts[-2:])
            if (folder/"editing").exists():
                continue
            yield folder


def registry(root):
    file=root/"roles.json"
    keys=("sessions","sets","images","artwork")
    if not file.exists():
        if (root/"review/roles-required").exists() or (root/"review/rolls-required").exists():
            raise ValueError("Restore missing roles.json before using captures")
        return {k:{} for k in keys}
    data=read(file)
    if any(not isinstance(data.get(k),dict) or any(role not in ("training","comparison","reserved","validation")
           for role in data[k].values()) for k in keys):
        raise ValueError("Invalid roles.json")
    if (root/"review/rolls-required").exists() and "rolls" not in data:
        raise ValueError("Restore missing roll assignments before continuing")
    if "rolls" in data:
        if not pool_mode(root) or not isinstance(data["rolls"],dict) or not isinstance(data.get("owners"),dict):
            raise ValueError("Restore the roll folders and assignments")
        if any(r not in ("training","validation") for r in data["rolls"].values()):
            raise ValueError("Invalid roll assignment")
        for image,role in data["images"].items():
            if role in ("validation","training") and data["rolls"].get(data["owners"].get(image))!=role:
                raise ValueError("Inconsistent image and roll assignments")
    return data


def rules(root):
    raw = read(root/"splits.json")
    def names(key):
        values = raw.get(key, []) if key.startswith("comparison") else raw[key]
        if not isinstance(values,list) or not all(isinstance(s,str) and s.strip() for s in values):
            raise ValueError(f"Invalid {key} in splits.json")
        return {s.strip().casefold() for s in values}
    state=registry(root)
    def protected(dim):
        return {k for k,v in state[dim].items() if v!="training"}
    return (names("reserved_sessions") | names("comparison_sessions") | protected("sessions"),
            names("reserved_sets") | names("comparison_sets") | protected("sets"))


def fingerprint(folder):
    digest = sha256()
    for name in INPUTS:
        file = folder/name
        if file.exists():
            digest.update(name.encode())
            digest.update(sha256(file.read_bytes()).digest())
    return digest.hexdigest()


def damaged(folder, error, skip):
    message = f"Damaged record {folder}: {error}"
    if not skip:
        raise ValueError(message+" (use --skip-corrupt to exclude affected records)") from error
    print("WARNING: skipped",message,file=sys.stderr)


def eligible(root, sessions, sets, *, skip_corrupt=False, validate=None, links=None):
    """Exclude connected rolls before choosing a view, across all sessions."""
    counts = Counter()
    rows, blocked = [], set()
    protected_sessions, protected_sets = set(sessions), set(sets)
    state=registry(root)
    reserved_artwork={s.casefold() for role in ("comparison","reserved")
                      for s in read(root/"splits.json").get(role+"_artwork",[])} if (root/"splits.json").exists() else set()
    roll_sets = defaultdict(set)
    by_image, by_roll = defaultdict(set), defaultdict(set)
    pooled=pool_mode(root)
    for folder in capture_folders(root):
        if not folder.is_dir():
            continue
        key = (folder.parent.name,folder.name)
        digest = None
        try:
            image = folder/"frame.png"
            if image.is_file():
                digest = sha256(image.read_bytes()).digest()
            p = read(folder/"prediction.json")
            if p["synthetic"] or not p.get("camera") or p.get("manual_boxes"):
                counts["non-camera"] += 1
                continue
            ids = [p[k] for k in ("session","roll_id","frame_id")]
            if (not all(SAFE.fullmatch(k) for k in ids) or ids[0]!=folder.parent.name
                    or ids[2]!=folder.name or not re.fullmatch(r"/Date\((\d+)\)/",p["time"])):
                raise ValueError("Invalid capture identity or time")
            key = tuple(ids[:2])
            if digest and state["images"].get(digest.hex(),"training") in ("comparison","reserved"):
                blocked.add(key)
            # A portable import or an old copy of splits.json can omit the
            # original reservation. Honor the group embedded at capture too.
            collection = p.get("collection", "training")
            declared = p.get("session_sets", [])
            if collection not in ("pool", "training", "comparison", "reserved") or not isinstance(declared, list) or not all(
                    isinstance(name, str) and name.strip() for name in declared):
                raise ValueError("Invalid session assignment")
            groups = {name.strip().casefold() for name in declared}
            if p.get("set"):
                groups.add(p["set"].strip().casefold())
            if collection in ("comparison", "reserved"):
                protected_sessions.add(key[0].casefold())
                protected_sets.update(groups)
            if digest is None:
                raise ValueError("Missing frame.png")
            a = read(folder/"annotation.json") if (folder/"annotation.json").exists() else None
            groups.update(identifiers(a or {}))
            decision = root/"review"/fingerprint(folder)[:20]/"approved.json"
            if decision.with_name("hold.json").exists() and links is None and not pooled:
                blocked.add(key)
            if decision.exists():
                record = read(decision)
                if record["id"] != decision.parent.name:
                    raise ValueError("Approval ID mismatch")
                groups.update(identifiers(record["labels"]))
                groups.update(identifiers(record["annotation"]))
                artwork=record["annotation"].get("artwork")
                if not pooled and artwork and (artwork in reserved_artwork or state["artwork"].get(artwork,"training")!="training"):
                    blocked.add(key)
            roll_sets[key].update(groups)
            if collection in ("comparison", "reserved"):
                protected_sets.update(groups)
            if validate:
                validate(folder,p,a)
            if links is not None:
                links[folder] = p, a, groups, digest
            rows.append((folder,p,a,key))
        except BAD_DATA as exc:
            damaged(folder,exc,skip_corrupt)
            blocked.add(key)
            counts["corrupt"] += 1
        finally:
            if digest is not None:
                by_image[digest].add(key)
                by_roll[key].add(digest)
    blocked.update(k for k, names in roll_sets.items() if k[0].casefold() in protected_sessions or names & protected_sets)
    queue = list(blocked)
    while queue:
        for digest in by_roll[queue.pop()]:
            for key in by_image.pop(digest, set())-blocked:
                blocked.add(key)
                queue.append(key)
    if blocked:
        counts["reserved"] += sum(key in blocked for *_,key in rows)
    active = [(f,p,a) for f,p,a,key in rows if key not in blocked]
    if links is not None:
        for folder,p,a,key in rows:
            if key in blocked:
                del links[folder]
    return active, counts


def verify_evidence(job,decision):
    for name,stamp in decision.get("evidence",{}).items():
        if (name not in ("draft","check","resolution","task") or
                sha256((job/(name+".json")).read_bytes()).hexdigest()!=stamp):
            raise ValueError(f"Approved review evidence changed in {job}")


def active_references(root=DATA,skip_corrupt=False):
    """Resolve current approved views without trusting a cached library index."""
    rows,_ = eligible(root,*rules(root),skip_corrupt=skip_corrupt)
    latest = {}
    state=registry(root)
    for folder,p,a in rows:
        key = (p["session"],p["roll_id"])
        stamp = (a is not None,int(p["time"][6:-2]),p["frame_id"])
        if key not in latest or stamp>latest[key][0]:
            latest[key] = stamp,folder,p
    for _,folder,p in latest.values():
        if pool_mode(root) and (folder.parent.parent!=root/"dataset/training" or state.get("rolls",{}).get(roll_key(p))!="training"):
            continue
        job = fingerprint(folder)[:20]
        path = root/"review"/job/"approved.json"
        if path.exists():
            record=read(path)
            verify_evidence(path.parent,record)
            if not path.with_name("hold.json").exists():
                yield folder, job, record, sha256(path.read_bytes()).hexdigest()


def validate_sources(style,root=DATA,skip_corrupt=False):
    if "raw_sources" in style:
        rows,_=eligible(root,*rules(root),skip_corrupt=skip_corrupt)
        active={fingerprint(f) for f,_,_ in rows if not pool_mode(root) or f.parent.parent==root/"dataset/training"}
        if not set(style["raw_sources"])<=active:
            raise ValueError("Camera training data is stale or reserved. Export the labels again.")
    if "capture_sources" not in style:
        return
    current = {job:revision for _,job,_,revision in active_references(root,skip_corrupt)}
    sources = style["capture_sources"]
    if not sources or any(s["job"] not in current or current[s["job"]]!=s["revision"] for s in sources):
        raise ValueError("Photo style uses a reserved, superseded or missing camera approval. Refit the style.")


def validate_surface(profile, root=DATA):
    """Check the camera source before rendering a new surface."""
    for _, job, decision, stamp in active_references(root):
        if profile["job"] == job and profile["revision"] == stamp:
            return validate_surface_note(profile, root, decision["annotation"])
    raise ValueError("Surface recipe needs a current training approval and matching background note")


def validate_surface_note(profile, root, annotation):
    """Check a background note against an already verified approval."""
    job, stamp = profile["job"], profile["revision"]
    state = registry(root)
    role = (state.get("rolls", {}).get(roll_key(annotation)) if pool_mode(root)
            else state["sessions"].get(annotation["session"].casefold()))
    note = root / "review" / job / ("background-" + stamp + ".json")
    item = read(note)
    if (role == "training" and item["status"] in ("new", "covered") and
            item["job"] == job and item["revision"] == stamp and
            profile["surface"] == annotation.get("surface") == item["surface"] and
            profile.get("artwork", "") == annotation.get("artwork", "") and
            profile["note_sha256"] == sha256(note.read_bytes()).hexdigest()):
        return
    raise ValueError("Surface recipe needs a current training approval and matching background note")
