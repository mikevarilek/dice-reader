"""Keep every view of a roll together as it moves through review and training."""
from collections import defaultdict
from hashlib import sha256

from capture_policy import POOL_STAGES, fingerprint, registry, roll_key
from review_captures import read_json, require
from review_decisions import approve, automatic_labels, load_reviews
from review_jobs import save_json
from review_labels import assess, original_labels


def prepare(root):
    root.mkdir(parents=True, exist_ok=True)
    for name in POOL_STAGES:
        (root / name).mkdir(parents=True, exist_ok=True)


def move(folder, root, stage):
    target = root / stage / folder.parent.name / folder.name
    if folder == target:
        return folder
    require(folder.resolve() == folder and target.resolve() == target, "Unexpected linked capture path")
    target.parent.mkdir(parents=True, exist_ok=True)
    require(not target.exists(), f"Duplicate destination {target}")
    folder.rename(target)
    return target


def group_views(links):
    groups = defaultdict(list)
    for folder, (prediction, _, _, digest) in links.items():
        groups[roll_key(prediction)].append((folder, digest.hex()))
    return groups


def claim_images(groups, roles, owners):
    """Give previously assigned rolls first claim on identical pixels."""
    duplicates = set()
    for key in sorted(groups, key=lambda roll: (roll not in roles, roll)):
        hashes = {digest for _, digest in groups[key]}
        if any(owners.get(digest, key) != key for digest in hashes):
            if key in roles:
                raise ValueError(f"Duplicate image connects previously assigned rolls at {key}")
            duplicates.add(key)
        else:
            owners.update(dict.fromkeys(hashes, key))
    return duplicates


def assign_roles(active, duplicates, roles):
    """Keep existing assignments and aim for 15% validation once two rolls qualify."""
    new = [key for key, record in active.items()
           if record.decision and key not in roles and key not in duplicates]
    new.sort(key=lambda key: sha256(("roll-v1/" + key).encode()).digest())
    validation_count = list(roles.values()).count("validation")
    for key in new:
        total = len(roles) + 1
        target = max(1 if total > 1 else 0, (15 * total + 50) // 100)
        if validation_count < target:
            roles[key] = "validation"
            validation_count += 1
        else:
            roles[key] = "training"


def destination(record, key, duplicates, roles):
    if key in duplicates:
        return "excluded"
    if record.decision:
        return "dataset/" + roles[key]
    if (record.job / "hold.json").exists():
        return "needs-review"
    stage = assess(record.job, record.prediction, original_labels(record.annotation))[-1]
    return "needs-review" if stage == "human" else "processing"


def route_view(root, path, record, stage):
    if path == record.folder:
        status = dict(job=record.job.name, stage=stage, decision=record.decision)
    else:
        hold = root / "review" / fingerprint(path)[:20] / "hold.json"
        if record.decision and hold.exists():
            revision = sha256(hold.read_bytes()).hexdigest()
            hold.rename(hold.with_name(f"superseded-{revision}.json"))
        status = dict(stage=stage, superseded_by=record.job.name)
    summary = move(path, root, stage) / "review.json"
    if not summary.exists() or read_json(summary) != status:
        save_json(summary, status)


def organize(root, records, links, skip_corrupt=False):
    """Persist ownership before moving anything. A retry resumes a partial move."""
    prepare(root)
    state = registry(root)
    roles = state.setdefault("rolls", {})
    groups = group_views(links)
    duplicates = claim_images(groups, roles, state.setdefault("owners", {}))

    pending = []
    for job, record in records.items():
        if roll_key(record.prediction) in duplicates:
            continue
        labels = automatic_labels(record)
        if labels is not None:
            pending.append(dict(id=job, labels=labels))
    if pending:
        approve(root, pending, skip_corrupt, automatic=True)
        records, _ = load_reviews(root, skip_corrupt)

    active = {roll_key(record.prediction): record for record in records.values()}
    assign_roles(active, duplicates, roles)
    for key, views in groups.items():
        if key in roles:
            for _, digest in views:
                role = state["images"].setdefault(digest, roles[key])
                require(role == roles[key], "Conflicting image role")
    save_json(root / "roles.json", state)
    (root / "review").mkdir(exist_ok=True)
    (root / "review/roles-required").touch()
    (root / "review/rolls-required").touch()

    for key, views in groups.items():
        if key in active:
            record = active[key]
            stage = destination(record, key, duplicates, roles)
            for path, _ in views:
                route_view(root, path, record, stage)
    return load_reviews(root, skip_corrupt)[0]


def selected(root, records, role):
    state = registry(root)
    return {key: record for key, record in records.items()
            if record.decision and state["rolls"].get(roll_key(record.prediction)) == role
            and record.folder.parent.parent == root / "dataset" / role}


def process(root, skip_corrupt=False):
    prepare(root)
    links = {}
    records, _ = load_reviews(root, skip_corrupt, links=links, prepare_jobs=True)
    return organize(root, records, links, skip_corrupt)
