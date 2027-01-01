"""Persistent roles for complete sessions, known physical sets and identical frames."""
from hashlib import sha256

from capture_policy import BAD_DATA, damaged, fingerprint, read, registry, identifiers, pool_mode, SAFE
from roll_pool import claim_images, group_views, selected
from review_jobs import save_json
from review_decisions import load_reviews
from review_captures import require
from trial_split import plan


def assignments(root):
    rules = read(root/"splits.json")
    state = registry(root)
    for role in ("training","comparison","reserved"):
        for dim in ("sessions","sets","artwork"):
            key = role+"_"+dim
            values = rules.get(key,[])
            require(isinstance(values,list) and all(isinstance(x,str) and SAFE.fullmatch(x) for x in values),
                    f"Invalid {key}")
            rules[key] = sorted({s.casefold() for s in values} |
                                {x for x,v in state[dim].items() if v==role})
    for dim in ("sessions","sets","artwork"):
        seen=set()
        for role in ("training","comparison","reserved"):
            values=set(rules[role+"_"+dim])
            require(not seen & values, f"Conflicting {dim} assignments. Inspect splits.json and roles.json")
            seen.update(values)
    return rules


def planned_roles(root, records, links, *, export_only=False, skip_corrupt=False):
    """Assign groups once. Never release prior reservations when more photos arrive."""
    rules=assignments(root)
    state=registry(root)
    if not rules["comparison_sessions"] and not rules["comparison_sets"]:
        try:
            _,held=plan(records,links,rules,verify=True)
        except ValueError as exc:
            if not export_only or "separate sessions" not in str(exc):
                raise
        else:
            rules.update({k:held[k] for k in ("comparison_sessions","comparison_sets")})
    require(export_only or (rules["comparison_sessions"] and rules["comparison_sets"]),
            "Assign comparison sessions and sets together")
    def claim(dim,key,role):
        before=state[dim].setdefault(key,role)
        require(before==role,f"{dim} {key} connects {role} and {before}. Resolve the identities before proceeding.")
    for role in ("training","comparison","reserved"):
        for dim in ("sessions","sets","artwork"):
            for key in rules[role+"_"+dim]:
                claim(dim,key,role)
    active={p["session"].casefold() for _,p,_,_,decision in records.values() if decision}
    # Include retries and explicitly held-out captures in the graph. A session
    # joining previously separate components must fail before any export.
    nodes=[]
    holds=set()
    for path in sorted((root/"captures").glob("*/*/prediction.json")):
        folder=path.parent
        if (root/"review"/fingerprint(folder)[:20]/"hold.json").exists():
            holds.add(folder.parent.name.casefold())
        if folder in links:
            p,_,names,digest=links[folder]
            image=digest.hex()
        else:
            try:
                p=read(path)
                if not (folder/"frame.png").is_file():
                    raise ValueError("Missing frame")
                if (folder/"annotation.json").exists():
                    read(folder/"annotation.json")
                if not p.get("synthetic"):
                    require(p["session"]==folder.parent.name and p["frame_id"]==folder.name,"Mismatched capture identity")
            except BAD_DATA as exc:
                damaged(folder,exc,skip_corrupt)
                continue
            if p.get("synthetic") or not p.get("camera") or p.get("manual_boxes"):
                continue
            require(p["session"]==folder.parent.name and p["frame_id"]==folder.name,"Mismatched capture identity")
            names=identifiers(p)|{s.casefold() for s in p.get("session_sets",[])}
            if (folder/"annotation.json").exists():
                names.update(identifiers(read(folder/"annotation.json")))
            decision=root/"review"/fingerprint(folder)[:20]/"approved.json"
            if decision.exists():
                a=read(decision)["annotation"]
                names.update(identifiers(a))
            image=sha256((folder/"frame.png").read_bytes()).hexdigest()
        session=p["session"].casefold()
        nodes.append([("sessions",session),("images",image)]+[("sets",n) for n in names])
        if p.get("collection") in ("reserved","comparison"):
            claim("sessions",session,p["collection"])
    # Propagate known roles before assigning any remaining new group.
    for stage in range(2):
        if stage:
            for s in active:
                if s not in state["sessions"]:
                    claim("sessions",s,"training")
        while True:
            changed=False
            for node in nodes:
                roles={state[dim][key] for dim,key in node if key in state[dim]}
                require(len(roles)<=1,f"Mixed roles in {node[0][1]}. Inspect set IDs, repeated images and assignments.")
                if roles:
                    for dim,key in node:
                        if key not in state[dim]:
                            claim(dim,key,next(iter(roles)))
                            changed=True
            if not changed:
                break
    for _,p,_,_,decision in records.values():
        if decision:
            role=state["sessions"][p["session"].casefold()]
            a=decision["annotation"]
            if a.get("artwork"):
                claim("artwork",a["artwork"],role)
    require(not any(state["sessions"].get(s) in ("comparison","reserved") for s in holds),
            "Resolve holds before assigning these sessions to evaluation")
    return state


def training_sessions(records, state):
    return {key: record for key, record in records.items()
            if state["sessions"].get(record.prediction["session"].casefold()) == "training"}


def training_snapshot(root, skip_corrupt=False):
    """Check existing assignments without creating tasks, assigning rolls or moving photos."""
    links = {}
    records, _ = load_reviews(root, skip_corrupt, links=links)
    state = registry(root)
    if pool_mode(root):
        require("rolls" in state, "Process captures before using the training set.")
        claim_images(group_views(links), state["rolls"], state["owners"].copy())
        return selected(root, records, "training")
    # Check legacy session conflicts in memory. Only persisted assignments count.
    planned_roles(root, records, links, skip_corrupt=skip_corrupt)
    return training_sessions(records, state)


def current_training(root, skip_corrupt=False, *, export_only=False):
    if pool_mode(root):
        return training_snapshot(root, skip_corrupt)
    links = {}
    records, _ = load_reviews(root, skip_corrupt, links=links, prepare_jobs=True)
    state = planned_roles(root, records, links, export_only=export_only, skip_corrupt=skip_corrupt)
    save_json(root / "roles.json", state)
    (root / "review").mkdir(exist_ok=True)
    (root / "review/roles-required").touch()
    return training_sessions(records, state)


if __name__=="__main__":
    from capture_policy import DATA
    training=current_training(DATA)
    print(sum(bool(v.decision) for v in training.values()),"training approvals")
    print(DATA/"roles.json")
