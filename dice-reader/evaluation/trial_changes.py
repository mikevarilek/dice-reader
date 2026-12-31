"""Measure paired reader changes separately from changes in the camera evaluation set."""
import argparse
from collections import Counter
from hashlib import sha256
from html import escape
import json
from pathlib import Path


def require(ok, message):
    if not ok:
        raise ValueError(message)


def index(report):
    rows, images = {}, set()
    for row in report["frames"]:
        require(not row["truth"].get("synthetic") and not row.get("simulation"),
                "Use native camera reports only")
        key = (row["session"].casefold(),row["roll_id"])
        photo = row["hashes"]["frame.png"]
        require(key not in rows and photo not in images,"Duplicate roll or image in report")
        rows[key] = row
        images.add(photo)
    require(rows,"No comparison rolls")
    return rows


def counts(rows, role):
    total = Counter()
    for row in rows:
        total.update(row[role]["counts"])
    return total


def rate(c):
    return 100*c["exact"]/c["readable_rolls"] if c["readable_rolls"] else None


def delta(a,b):
    return "unavailable" if a is None or b is None else f"{b-a:+.2f} percentage points"


def fraction(a,b):
    return f"{a}/{b} ({100*a/b:.1f}%)" if b else "—"


def compare(current, previous=None):
    now = index(current)
    cohorts = {"All current rolls":list(now.values())}
    notes = []
    if previous:
        require(previous.get("cohort","development")==current.get("cohort","development"),
                "Keep reserved and development reports separate")
        old = index(previous)
        keys = now.keys() & old.keys()
        same = {k for k in keys if all(now[k][s]==old[k][s] for s in ("hashes","truth","set","reference"))}
        old_images = {r["hashes"]["frame.png"] for r in old.values()}
        added = {k for k in now.keys()-old.keys() if now[k]["hashes"]["frame.png"] not in old_images}
        changed = now.keys()-same-added
        for label,group in [("Unchanged rolls",same),("Added rolls",added),("Changed or reassigned",changed)]:
            cohorts[label] = [now[k] for k in sorted(group)]
        notes.append(f"{len(old)} previous frames. {len(old.keys()-now.keys())} previous roll IDs dropped. "
                     f"{len(changed)} changed or reassigned frames excluded from the unchanged and added groups.")
        a,b = previous["provenance"],current["provenance"]
        same_protocol = a["runner_sha256"]==b["runner_sha256"] and previous["protocol"].split(" First use ")[0]==current["protocol"].split(" First use ")[0]
        if same and same_protocol:
            prior_score = counts([old[k] for k in same],"candidate")
            latest_score = counts(cohorts["Unchanged rolls"],"candidate")
            notes.append(f'Previous candidate vs current candidate on unchanged rolls: '
                         f'{fraction(prior_score["exact"],prior_score["readable_rolls"])} to '
                         f'{fraction(latest_score["exact"],latest_score["readable_rolls"])} '
                         f'({delta(rate(prior_score),rate(latest_score))}).')
            for label,direction in [("Gained",1),("Lost",-1)]:
                ids = ["/".join(k) for k in sorted(same) if
                       now[k]["candidate"]["counts"].get("exact",0)-
                       old[k]["candidate"]["counts"].get("exact",0)==direction]
                notes.append(f'{label} since previous candidate ({len(ids)}) · {", ".join(ids) or "None"}')
        prior = next((r for r in ("installed","candidate") if a[r]==b["installed"]),None)
        stable = (same and prior and same_protocol and
                  all(old[k][prior]["counts"]==now[k]["installed"]["counts"] for k in same))
        if stable:
            before = counts(old.values(),prior)
            baseline = counts(now.values(),"installed")
            candidate = counts(now.values(),"candidate")
            notes.append(f"The previous {prior} matches the installed reader. Its previous score was "
                         f'{fraction(before["exact"],before["readable_rolls"])}. '
                         f"Changing only the evaluation set moved that reader by {delta(rate(before),rate(baseline))}. "
                         f"Changing only the model on the current set moved accuracy by {delta(rate(baseline),rate(candidate))}.")
        else:
            notes.append("The prior reader, replay protocol or repeat results differ. A historical change cannot be attributed to the test set alone.")
        common = counts(cohorts["Unchanged rolls"],"installed")
        new = counts(cohorts["Added rolls"],"installed")
        if rate(common) is not None and rate(new) is not None:
            notes.append(f'On the fixed installed reader, added rolls scored {delta(rate(common),rate(new))} '
                         'relative to unchanged rolls. This measures the observed mix. It cannot establish why the scores differ.')
        else:
            notes.append("Insufficient unchanged or added readable rolls to compare difficulty.")
    else:
        notes.append("First comparison. There is no previous test inventory to assess a change in difficulty.")
    return cohorts,notes


def render(report, previous=None):
    groups,notes = compare(report,previous)
    base = groups["All current rolls"]
    if any("first_use" in row for row in base):
        groups["First use"]=[r for r in base if r.get("first_use")]
        groups["Previously scored"]=[r for r in base if not r.get("first_use")]
    left,right = [counts(base,r) for r in ("installed","candidate")]
    body = ['<!doctype html><html lang="en"><meta charset="utf-8"><title>Accuracy changes</title>',
            '<style>body{font:16px/1.5 system-ui;color:#163831;max-width:1100px;margin:3em auto;padding:0 4%}'
            'td,th{padding:.5em;text-align:right}td:first-child,th:first-child{text-align:left}'
            'tr:nth-child(even){background:#edf6f4}table{width:100%;border-collapse:collapse}'
            'section{overflow:auto}a{color:#006253}h2{margin-top:1.6em}</style>',
            '<h1>How did accuracy change?</h1>',
            ('<p><strong>No unchanged benchmark. Historical differences cannot establish improvement or regression.</strong></p>'
             if previous and not groups["Unchanged rolls"] else ''),
            f'<p>{escape(report["protocol"])}</p>',
            f'<p>Exact readable rolls went from <b>{fraction(left["exact"],left["readable_rolls"])}</b> '
            f'to <b>{fraction(right["exact"],right["readable_rolls"])}</b> on the same frames. '
            f'Change in accuracy: {delta(rate(left),rate(right))}.</p>',
            '<p><a href="index.html">Compare individual decisions and timings</a> · '
            '<a href="report.json">Predictions and hashes</a></p>']
    body.extend(f"<p>{escape(n)}</p>" for n in notes)
    body.append('<section><table><tr><th>Rolls</th><th>Reader</th><th>Exact</th><th>Wrong rolls with a total</th><th>Incorrect sums</th>'
                '<th>Withheld</th><th>Misses / dice</th><th>Extras</th><th>False totals / empty</th>'
                '<th>Totals / unreadable</th></tr>')
    for name,rows in groups.items():
        for role in ("installed","candidate"):
            c = counts(rows,role)
            body.append(f'<tr><td>{name} ({len(rows)})</td><td>{role}</td><td>{fraction(c["exact"],c["readable_rolls"])}</td>'
                        f'<td>{c["wrong_roll"]}</td><td>{c["incorrect_sum"]}</td><td>{c["withheld"]}</td><td>{c["missed"]}/{c["dice"]}</td>'
                        f'<td>{c["extra"]}</td><td>{c["empty_sent"]}/{c["empty"]}</td>'
                        f'<td>{c["unreadable_sent"]}/{c["unreadable_rolls"]}</td></tr>')
    body.append('</table></section><h2>What changed in the photos?</h2>'
                '<p>Each column counts frames. A frame can appear in several columns. A die is small below 100 pixels on its shorter side.</p>'
                '<section><table><tr><th>Group</th><th>Sessions</th><th>Multiple dice</th><th>Small dice</th>'
                '<th>With reference</th><th>Dice by type</th></tr>')
    for name,rows in groups.items():
        dice = [r["truth"]["dice"] for r in rows]
        types = Counter(d["dice_type"] for roll in dice for d in roll)
        body.append(f'<tr><td>{name}</td><td>{len(set(r["session"] for r in rows))}</td>'
                    f'<td>{sum(len(ds)>1 for ds in dice)}/{len(rows)}</td>'
                    f'<td>{sum(any(min(d["die_xywh"][2:])<100 for d in ds) for ds in dice)}/{len(rows)}</td>'
                    f'<td>{sum("empty.png" in r["hashes"] for r in rows)}/{len(rows)}</td>'
                    f'<td>{escape(", ".join(f"{k} × {v}" for k,v in sorted(types.items())))}</td></tr>')
    body.append('</table></section>')
    if all("by_type" in report.get(r,{}) for r in ("installed","candidate")):
        body.append('<h2>Where did readings change?</h2><section><table><tr><th>Die</th><th>Reader</th>'
                    '<th>Found</th><th>Right type among found</th><th>Right value given right type</th>'
                    '<th>Right type and value before confidence checks</th><th>Correct and accepted</th></tr>')
        for typ in ("d4","d6","d8","d10","d12","d20"):
            for role in ("installed","candidate"):
                c = Counter(report[role]["by_type"].get(typ,{}))
                if c["dice"]:
                    body.append(f'<tr><td>{typ}</td><td>{role}</td><td>{fraction(c["matched"],c["dice"])}</td>'
                                f'<td>{fraction(c["type_correct"],c["matched"])}</td>'
                                f'<td>{fraction(c["raw_joint"],c["readable_type_correct"])}</td>'
                                f'<td>{fraction(c["raw_joint"],c["readable"])}</td>'
                                f'<td>{fraction(c["right"],c["readable"])}</td></tr>')
        body.append('</table></section><p>Value scores use readable dice. The last two columns include missed dice in the denominator.</p>')
    body.append('<h2>Where do results differ?</h2><p>Each row counts whole rolls. Categories overlap. '
                'Small groups describe these sessions only.</p><section><table><tr><th>Group</th><th>Condition</th>'
                '<th>Installed exact</th><th>Candidate exact</th><th>Gained / lost</th>'
                '<th>Accepted errors, old / new</th><th>Misses, old / new</th></tr>')
    for name,rows in groups.items():
        buckets={}
        for r in rows:
            dice=r["truth"]["dice"]
            angles=[d["view_angle_deg"] for d in dice if d.get("view_angle_deg") is not None]
            labels={"surface "+r["truth"].get("surface","unknown"),"session "+r["session"],"set "+r["set"],
                    "dice "+str(len(dice)),"with reference" if "empty.png" in r["hashes"] else "no reference",
                    "angle unknown" if not angles else "over 15 degrees" if max(angles)>15 else "up to 15 degrees"}
            labels.update(d["dice_type"] for d in dice)
            labels.update("under 100 px" if min(d["die_xywh"][2:])<100 else "100 px or more" for d in dice)
            for label in labels:
                buckets.setdefault(label,[]).append(r)
        for label,subset in sorted(buckets.items()):
            a,b=[counts(subset,k) for k in ("installed","candidate")]
            changes=Counter(r["candidate"]["counts"].get("exact",0)-r["installed"]["counts"].get("exact",0)
                            for r in subset)
            body.append(f'<tr><td>{escape(name)}</td><td>{escape(label)}</td><td>{fraction(a["exact"],a["readable_rolls"])}</td>'
                        f'<td>{fraction(b["exact"],b["readable_rolls"])}</td><td>{changes[1]} / {changes[-1]}</td>'
                        f'<td>{a["accepted_errors"]} / {b["accepted_errors"]}</td><td>{a["missed"]} / {b["missed"]}</td></tr>')
    body.append('</table></section>')
    body.append('<h2>Which rolls changed from installed to candidate?</h2>')
    for label,i in [("Became exact",1),("Lost an exact result",-1)]:
        items = [escape(r["session"]+"/"+r["roll_id"]) for r in base
                 if r["candidate"]["counts"].get("exact",0)-r["installed"]["counts"].get("exact",0)==i]
        body.append(f'<p>{label} ({len(items)}) · {", ".join(items) or "None"}</p>')
    body.append('<p>Small samples and repeated views of the same physical set limit generalization. '
                'Previously scored rolls are regression checks. Only previously untouched, independently reserved rolls can provide fresh test evidence.</p>')
    return "\n".join(body)


def write(current, previous=None):
    paths = [current] + ([previous] if previous else [])
    raw = [p.read_bytes() for p in paths]
    page = render(*[json.loads(s) for s in raw])
    target = current.with_name("changes.html")
    with target.open("x",encoding="utf8") as f:
        f.write(page+"<details><summary>Source reports and SHA-256</summary>")
        for p,s in zip(paths,raw):
            f.write(f"<p>{escape(str(p))} · {sha256(s).hexdigest()}</p>")
        f.write("</details></html>")
    return target


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report",type=Path)
    parser.add_argument("--previous",type=Path)
    args = parser.parse_args()
    print(write(args.report,args.previous))
