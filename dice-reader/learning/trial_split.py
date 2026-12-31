"""Choose a reproducible development comparison for one trial, without moving photos."""
from collections import defaultdict
from hashlib import sha256

from capture_policy import fingerprint
from review_captures import require


def plan(records, links, rules, *, preview=False, verify=False):
    """Use complete first exposures for scoring. Later reviews may identify the set only."""
    if rules.get("comparison_sessions") or rules.get("comparison_sets"):
        require(rules.get("comparison_sessions") and rules.get("comparison_sets"),
                "Incomplete comparison assignment in splits.json")
        return records, None

    # Connect every view, including retries omitted by the normal review queue.
    # A mixed roll can connect several physical sets across different sessions.
    owners = {}
    neighbors = defaultdict(set)
    first = {}
    groups = defaultdict(set)
    fixed = {s.strip().casefold() for s in rules.get("training_sessions", [])}
    fixed_sets = {s.strip().casefold() for s in rules.get("training_sets", [])}
    for folder, (p, a, names, digest) in links.items():
        session = p["session"].casefold()
        if p.get("collection") != "pool" or names & fixed_sets:
            fixed.add(session)
        for key in [digest, *names]:
            peer = owners.setdefault(key, session)
            neighbors[peer].add(session)
            neighbors[session].add(peer)
        groups[session].update(names)
        roll = (session, p["roll_id"])
        stamp = (int(p["time"][6:-2]), p["frame_id"])
        if roll not in first or stamp < first[roll][0]:
            first[roll] = stamp, folder, a

    approvals = {}
    for _, p, _, job, decision in records.values():
        if (job/"hold.json").exists():
            fixed.add(p["session"].casefold())
        if decision:
            approvals[p["session"].casefold(), p["roll_id"]] = decision["annotation"]["set"]
    train = {session for session, _ in approvals}
    frames = defaultdict(dict)
    for key, (_, folder, a) in first.items():
        if verify and groups[key[0]]:
            name=approvals.get(key) or (a or {}).get("set") or sorted(groups[key[0]])[0]
            frames[key[0]]["/".join(key)]=dict(set=name,digest=None if preview else fingerprint(folder))
            continue
        if not a or a.get("assisted") or a.get("synthetic") or not a.get("complete", True) or a.get("skipped_boxes"):
            continue
        name = a.get("set", "").strip() or approvals.get(key)
        if name:
            frames[key[0]]["/".join(key)] = dict(set=name, digest=None if preview else fingerprint(folder))

    choices = []
    visited = set()
    for session in sorted(neighbors):
        if session in visited:
            continue
        component, queue = set(), [session]
        while queue:
            node = queue.pop()
            if node not in component:
                component.add(node)
                queue.extend(neighbors[node] - component)
        visited.update(component)
        if component & fixed or not any(frames.get(s) for s in component):
            continue
        # Stable pseudo-random order, independent of predictions, errors and model seed.
        rank = sha256("\n".join(sorted(component)).encode()).hexdigest()
        choices.append((rank, component))

    held = set()
    target = max(1, (len(choices)+2)//5)
    for _, component in sorted(choices):
        if train - held - component:
            held.update(component)
            target -= 1
            if not target:
                break
    require(held, "Need separate sessions with different physical sets for comparison. "
            "Keep collecting rolls and identify the sets in Review Dice. No photos were split.")
    selected = {k:v for s in sorted(held) for k,v in sorted(frames[s].items())}
    split = dict(comparison_sessions=sorted(held), comparison_sets=sorted(set().union(*(groups[s] for s in held))),
                 frames=selected)
    training = {k:r for k,r in records.items() if r[1]["session"].casefold() not in held}
    return training, split
