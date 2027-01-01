"""Collection priorities and per-patch training weights, scoped to active development data."""
from collections import Counter, defaultdict
from html import escape
from itertools import combinations

import numpy as np
from PIL import Image

from review_captures import TYPES, iou, match
from review_jobs import save_json


def failure_tags(p, annotation):
    """Match whole bodies, ignoring the prediction's type, score and acceptance."""
    guesses = p.get("predictions")
    dice = annotation["dice"]
    negatives = annotation.get("no_die_boxes", [])
    if guesses is None:
        return ["unscored"]*len(dice), ["unscored"]*len(negatives)
    pairs = match(dice, guesses)
    positive = []
    for i, die in enumerate(dice):
        if not die["readable"]:
            tag = "unreadable"
        elif i not in pairs:
            tag = "missed"
        else:
            g = guesses[pairs[i]]
            if not g["Accepted"]:
                tag = "withheld"
            elif (g["Sides"], g["Guess"]) != (TYPES[die["dice_type"]], die["value"]):
                tag = "wrong accepted"
            else:
                tag = "correct"
        positive.append(tag)
    extra = [g for j, g in enumerate(guesses) if j not in pairs.values() and g["Accepted"]]
    negative = ["false accepted" if any(iou(b["box_xywh"], g["box"]) >= .5 for g in extra)
                else "background" for b in negatives]
    return positive, negative


# A missed detection needs detector work. Increasing the frequency of an
# already cropped classifier example cannot teach the detector to find it.
WEIGHT = {"wrong accepted": 4, "false accepted": 4, "withheld": 2}
RETRY = dict(WEIGHT, missed=3)


def patch_priorities(out, rows):
    # Same order as pack_regions.store. Avoid duplicating individual photos on disk.
    entries = [dict(roll=r["roll_id"], tag=d["failure"], weight=WEIGHT.get(d["failure"], 1))
               for r in rows for d in r["dice"]]
    save_json(out/"priorities.json", dict(entries=entries))


def near(a, b):
    """An axis-aligned box can only suggest possible contact."""
    x, y, w, h = a
    u, v, s, t = b
    gap = max(u-x-w, x-u-s, v-y-h, y-v-t)
    return gap <= .05 * min(w, h, s, t)


def record_layout(layout, p, dice):
    for d in dice:
        x, y, w, h = d["die_xywh"]
        counts = layout["types"][d["dice_type"]]
        side = min(w, h)
        counts["under_100" if side < 100 else "100_to_149" if side < 150 else "150_plus"] += 1
        cx, cy = (x + w/2)/p["width"], (y + h/2)/p["height"]
        counts["edge" if min(cx, cy, 1-cx, 1-cy) < .2 else "center"] += 1
    if len({d["dice_type"] for d in dice}) > 1:
        layout["mixed"] += 1
        if any(a["dice_type"] != b["dice_type"] and near(a["die_xywh"], b["die_xywh"])
               for a, b in combinations(dice, 2)):
            layout["close_mixed"] += 1


def mark_warnings(image, mark):
    """Triage only. Bright ink and low contrast can also trigger these hints."""
    x, y, w, h = mark
    patch = np.asarray(image.crop((x, y, x+w, y+h)).convert("L"), dtype=np.float32)
    flags = []
    if (patch >= 250).mean() >= .15:
        flags.append("possible glare")
    if min(w, h) >= 6:
        # Look for sharp transitions across the print in either direction.
        step = max(np.percentile(np.abs(np.diff(patch, axis=axis)), 95) for axis in (0, 1))
        if step < max(12, .12 * np.ptp(patch)):
            flags.append("possible blur or low contrast")
    return flags


def inspect_marks(root, groups):
    # The die library already contains unscaled, revision-specific crops.
    for group, rows in groups.items():
        if not group.startswith("approved/"):
            continue
        for row in rows:
            if row["mark"]:
                with Image.open(root/row["image"]) as im:
                    flags = mark_warnings(im, row["mark"])
                if flags:
                    yield dict(group=group, image=row["image"], job=row["job"], flags=flags)


LAYOUT_COLUMNS = ("under_100", "100_to_149", "150_plus", "center", "edge")


def layout_section(layout):
    rows = ['<h2>Size and placement</h2><section><p>Each row counts approved dice by shorter box side '
            'and by position. An edge die has its center in the outer fifth of the saved tray. '
            'Try moving a die toward the edge if that column is empty. Aim for at least 100 pixels.</p>',
            '<div style="overflow-x:auto"><table><thead><tr><th>Type</th><th>Under 100 px</th>'
            '<th>100–149 px</th><th>150+ px</th><th>Center</th><th>Edge</th></tr></thead><tbody>']
    for typ, counts in layout["types"].items():
        cells = "".join(f'<td>{counts[key]}</td>' for key in LAYOUT_COLUMNS)
        rows.append(f'<tr><th>{typ}</th>{cells}</tr>')
    rows.append(f'</tbody></table></div><p>Mixed rolls <b>{layout["mixed"]}</b> · '
                f'Possible contact between different types <b>{layout["close_mixed"]}</b>. '
                'Nearby boxes can overlap even when the dice are separate.</p>')
    if not layout["close_mixed"]:
        rows.append('<p>Try placing two different types side by side, touching, with both scores visible.</p>')
    warnings = layout["warnings"]
    if warnings:
        rows.append(f'<details><summary>Check {len(warnings)} marks for glare or blur</summary>'
                    '<p>Bright ink or faint print can trigger a warning. All photos remain eligible. '
                    'Check the crops before adjusting focus or lighting.</p><ul>')
        for item in warnings:
            rows.append(f'<li><a href="{escape(item["image"])}">{escape(item["group"])}</a>'
                        f' · {", ".join(item["flags"])}</li>')
        rows.append('</ul></details>')
    rows.append('</section>')
    return "".join(rows)


def plan(root, records, groups=None):
    seen, pending, missing, lighting, angles = (Counter() for _ in range(5))
    by_die = defaultdict(Counter)
    errors, live_errors = Counter(), Counter()
    unreviewed = empty = approved = 0
    recorded = Counter()
    layout = dict(types={typ: dict.fromkeys(LAYOUT_COLUMNS, 0) for typ in TYPES},
                  mixed=0, close_mixed=0, warnings=list(inspect_marks(root, groups or {})))
    def timestamp(record):
        return int(record[1]["time"][6:-2])
    for folder, p, original, _, decision in sorted(records.values(),key=timestamp):
        if not decision:
            unreviewed += 1
            for d in (original or {}).get("dice", []):
                if d["readable"]:
                    pending[d["dice_type"], d["value"]] += 1
            continue
        a = decision["annotation"]
        record_layout(layout, p, a["dice"])
        approved += 1
        empty += int(a["empty"])
        lighting[a.get("lighting", "").strip().lower() or "unknown"] += 1
        angles[a.get("view", "unknown")] += 1
        tags, negatives = failure_tags(p, a)
        errors.update(tags + negatives)
        # A live failure can guide the next shoot even if the later photo
        # was easy. Only the photo prediction affects patch sampling weights.
        retries = [RETRY.get(tag, 0) for tag in tags]
        if p.get("live_decision") is not None:
            earlier, rejected = failure_tags(p["live_decision"], a)
            live_errors.update(earlier + rejected)
            retries = [max(r, RETRY.get(t, 0)) for r,t in zip(retries, earlier)]
        for d, tag, retry in zip(a["dice"], tags, retries):
            group = (d.get("set",a["set"]), d["dice_type"], d["die_id"])
            counts = by_die[group] if d['die_id'] else Counter()
            if d["readable"]:
                pair = d["dice_type"], d["value"]
                recorded[pair] += 1
                if folder and folder.parent.parent==root/"dataset/validation":
                    continue
                if d["dice_type"]=="d10" and d["text"]=="10":
                    continue
                seen[pair] += 1
                counts[d["value"]] += 1
                if retry:
                    missing[pair] = retry
                elif tag=="correct":
                    missing[pair] = max(0,missing[pair]-2)
    # Repeat problematic faces first, then fill gaps across shapes.
    starter = {"d4": 1, "d6": 6, "d8": 7, "d10": 10, "d12": 12, "d20": 18}
    requests = []
    gaps = {}
    for typ, sides in TYPES.items():
        candidates = sorted(range(1, sides+1),
                            key=lambda n: (-missing[typ,n], seen[typ,n], bool(pending[typ,n]),
                                           n != starter[typ], n not in (6,9,1,7), n))
        n = candidates[0]
        if missing[typ,n]:
            gap=next((v for v in candidates if not seen[typ,v]),None)
            if gap is not None:
                gaps[typ]=gap
        requests.append(dict(type=typ, score=n, count=seen[typ,n], priority=missing[typ,n],
                             covered=sum(bool(seen[typ,x]) for x in candidates)))
    requests.sort(key=lambda r: (-r["priority"], r["covered"]/TYPES[r["type"]], r["count"]))
    next_light = min(("diffuse", "side", "dim"), key=lambda s: lighting[s])
    next_angle = min(("overhead", "oblique"), key=lambda s: angles[s])
    summary = dict(approved=approved, pending=unreviewed, empty=empty, requests=requests, gaps=gaps,
                   recorded_scores=len(recorded), trainable_scores=len(seen), layout=layout,
                   lighting=lighting, views=angles, failures=errors, live_failures=live_errors, next_light=next_light, next_angle=next_angle)
    save_json(root/"review/plan.json", summary)
    page = ['''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Capture plan · Dice Reader</title><style>
*{box-sizing:border-box}body{margin:auto;padding:32px 4%;max-width:1200px;background:#f3f6f8;color:#172c38;font:16px/1.55 system-ui}
a{color:#006458;font-weight:650}h1{font-size:clamp(30px,4vw,48px);line-height:1.15;letter-spacing:-.04em;margin:30px 0 10px}
h2{margin-top:28px}section{border-radius:14px;background:white;border:1px solid #d9e1e9;padding:18px;margin:12px 0}
div{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0}span{font-size:13px;text-align:center;min-width:44px;border-radius:6px;background:#e9edf2;padding:5px}
span b{display:block;font-size:16px}.low{background:#fbe6c8}.ok{background:#b7e6d6}.err{background:#8e3922;color:white}
p,li{max-width:85ch;overflow-wrap:anywhere}small{color:#4b6574}
table{width:100%;border-collapse:collapse}th,td{padding:6px 10px;text-align:center;white-space:nowrap}
tbody tr:nth-child(odd){background:#f3f6f8}summary{cursor:pointer;color:#006458;font-weight:650}
</style><body><a href="index.html">Review rolls</a> &nbsp; / &nbsp; <a href="dice/index.html">Die library</a>
<h1>What to photograph next</h1>''',
            f'<p>{approved} approved rolls · {unreviewed} waiting · {empty} approved empty trays</p><section>']
    if unreviewed:
        page.append('<b>Review the pending rolls first.</b> Your approvals update the priorities.')
    if approved:
        page.append(f'<p>Try {next_light} lighting and an {next_angle} view. These are among the least recorded conditions. '
                    'Keep the scoring face visible. Record lighting and camera angle during review.</p>')
    else:
        page.append('<p>Start with diffuse light and an overhead camera. Include a clear tray and a second frame with a harmless lookalike.</p>')
    if errors["false accepted"] or live_errors["false accepted"]:
        page.append('<p>Photograph a lookalike the reader counted as a die. Mark it as No die. '
                    'Save a clear tray under the same lighting for comparison.</p>')
    page.append('<p>For development, place the indicated face up. Keep natural rolls from separate sets and sessions for testing.</p><ul>')
    for r in requests:
        value = '0 (scores 10)' if (r['type'],r['score']) == ('d10',10) else r['score']
        reason = 'retry a difficult face' if r['priority'] else 'add a missing face' if not r['count'] else 'add a new angle'
        page.append(f'<li><b>{r["type"]} · {value}</b> to {reason}. {r["covered"]} of {TYPES[r["type"]]} scores covered.</li>')
        if r["type"] in gaps:
            gap = gaps[r["type"]]
            face = "0 (scores 10)" if r["type"]=="d10" and gap==10 else str(gap)
            page.append(f'<li>Also photograph <b>{r["type"]} &middot; {face}</b> to fill a gap.</li>')
    page.append(f'</ul></section><h2>Coverage by score</h2><p>{len(recorded)} recorded scores, {len(seen)} eligible for training. The d10 needs a printed 0 for ten. Each tile shows a score and its trainable count. Green means observed. Amber means a saved label awaits review. Rust marks a reading problem. Gray means no approved example.</p>')
    for typ, sides in TYPES.items():
        page.append(f'<section><b>{typ}</b><div>')
        for n in range(1,sides+1):
            shade = 'err' if missing[typ,n] else 'ok' if seen[typ,n] else 'low' if pending[typ,n] else ''
            page.append(f'<span class="{shade}"><b>{n}</b>{seen[typ,n]}</span>')
        page.append('</div></section>')
    page.append(layout_section(layout))
    page.append('<h2>Per physical die</h2>')
    for (group,typ,name), counts in sorted(by_die.items()):
        need = [str(n) for n in range(1,TYPES[typ]+1) if not counts[n]]
        page.append(f'<p><b>{escape(group)} / {typ} / {escape(name)}</b> · Missing scores {", ".join(need) or "none"}.</p>')
    if not by_die:
        page.append('<p>Approve a die with a consistent physical ID to see its missing faces.</p>')
    page.append('<h2>What the reader struggled with</h2><p>The live vote and saved photo can differ. Each can suggest a face to photograph again. Both refer to the same reviewed roll. They cannot establish accuracy on new dice.</p>')
    if errors["missed"] or live_errors["missed"]:
        page.append("<p>Missed dice need detection checks. Training on labeled crops does not update the detector.</p>")
    for title, counts in (("Saved predictions",errors),("Separate live votes",live_errors),("Lighting",lighting),("Angle",angles)):
        line = " · ".join(f"{escape(k)} {v}" for k,v in counts.items())
        page.append(f'<p><b>{title}</b> &nbsp; {line or "None recorded"}</p>')
    (root/"plan.html").write_text("".join(page)+"</body></html>",encoding="utf8")
    return summary
