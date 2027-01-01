"""Summarize the latest local Capture session or show one roll's event history."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import statistics

DEFAULT = Path(__file__).resolve().parents[2] / "local-data" / "diagnostics"


def sessions(folder):
    paths = sorted(folder.glob("reader-*.jsonl"), key=lambda p: p.stat().st_mtime_ns, reverse=True)
    groups = {}
    for path in paths:
        parts = path.stem.split("-")
        if len(parts) == 3 and len(parts[1]) == 32 and parts[2].isdigit():
            groups.setdefault(parts[1], []).append(path)
    return groups


def records(paths):
    for path in sorted(paths):
        with path.open("rb") as stream:
            for number, line in enumerate(stream, 1):
                try:
                    row = json.loads(line)
                except (UnicodeDecodeError, json.JSONDecodeError):
                    if not line.endswith(b"\n"):
                        yield {"kind": "partial_line", "data": {"file": path.name, "line": number}}
                        continue
                    raise ValueError(f"Damaged event at {path}:{number}") from None
                if not isinstance(row, dict) or row.get("v") != 1 or row.get("session") != path.stem.split("-")[1]:
                    raise ValueError(f"Unexpected event at {path}:{number}")
                yield row


def timing(values):
    if not values:
        return None
    values = sorted(values)
    return {"n": len(values), "median": round(statistics.median(values), 2),
            "p95": values[math.ceil(.95 * len(values)) - 1], "max": values[-1]}


def summarize(rows):
    events = Counter()
    decisions = Counter()
    reasons = Counter()
    releases = Counter()
    held_releases = Counter()
    scans = Counter()
    rejected = Counter()
    times = {}
    labels = Counter()
    photos = {}
    polls = Counter()
    peaks = Counter()
    flags, errors, cameras, slow = [], [], [], []
    header = {}
    dropped = 0
    parts = []
    for row in rows:
        kind, data = row["kind"], row.get("data") or {}
        events[kind] += 1
        if kind == "header":
            header = data
            parts.append(row["part"])
        elif kind == "dropped":
            dropped += data["count"]
        elif kind == "polls":
            for key in ("polls", "missing", "waiting", "reading", "held"):
                polls[key] += data[key]
            for key in ("max_gap_ms", "max_camera_ms", "max_poll_ms"):
                peaks[key] = max(peaks[key], data[key])
        elif kind == "release":
            releases[data["reason"]] += 1
            if data["held"]:
                held_releases[data["reason"]] += 1
        elif kind == "decision":
            result = data["result"]
            if result["total"] is not None:
                decisions["total"] += 1
            elif data["clear"]:
                decisions["clear_tray"] += 1
            elif not result["dice"] and result["issue"] == "No dice detected":
                decisions["no_detection"] += 1
            else:
                decisions["withheld"] += 1
                reasons[result["issue"] or "unreadable dice"] += 1
            for die in result["dice"]:
                if not die["accepted"]:
                    rejected[die["reason"] or "unknown"] += 1
            slow.append((data["scene_ms"], row["roll_id"]))
        elif kind in ("error", "flag", "camera"):
            output = {"utc": row["utc"], "roll_id": row["roll_id"], **data}
            {"error": errors, "flag": flags, "camera": cameras}[kind].append(output)
        elif kind == "snapshot" and data["camera"] and not data["synthetic"]:
            photos[data["frame_id"]] = data["result"]
        elif kind == "labels" and data["frame_id"] in photos:
            predicted = photos[data["frame_id"]]
            labels["no_die_regions"] += data["no_die"]
            if data["quick"]:
                labels["confirmed_as_shown"] += 1
            elif not data["complete"] or not predicted or not all(d["readable"] for d in data["dice"]):
                labels["incomplete_or_unscorable"] += 1
            else:
                # Unordered type/value pairs catch same-total changes and repeated dice.
                guesses = Counter(("d" + str(d["sides"]), d["guess"] if d["accepted"] else None)
                                  for d in predicted["dice"])
                actual = Counter((d["sides"], d["value"]) for d in data["dice"])
                labels["pairs_changed" if guesses != actual else "pairs_unchanged"] += 1
        if kind in ("ready", "decision", "inference", "snapshot", "single"):
            if kind == "inference" and data["cancelled"]:
                events["cancelled_inference"] += 1
                continue
            scan = data.get("scan")
            if scan:
                scans["scans"] += 1
                scans["tiled"] += int(scan["tiled"])
                scans["with_reference"] += int(scan["reference"])
                scans["aligned"] += int(scan["aligned"])
                scans["boxes_from_reference"] += scan["from_reference"]
            for key, value in data.items():
                if key.endswith("_ms"):
                    times.setdefault(f"{kind}.{key}", []).append(value)
    return dict(build=header, closed=bool(events["closed"]), dropped=dropped,
                missing_parts=parts != list(range(1, len(parts) + 1)), events=events,
                cameras=cameras, camera_polls=polls, camera_peaks=peaks,
                decisions=decisions, withheld_reasons=reasons, rejected_dice=rejected,
                detector=scans, releases=releases, held_releases=held_releases,
                camera_label_events=labels, timing_ms={k: timing(v) for k, v in times.items()},
                slowest_decisions=[dict(scene_ms=ms, roll_id=roll) for ms, roll in sorted(slow, reverse=True)[:5]],
                flags=flags, errors=errors)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=DEFAULT)
    parser.add_argument("--list", action="store_true", help="Show retained sessions, newest first")
    parser.add_argument("--session", help="Session ID or unique prefix")
    parser.add_argument("--roll", help="Print raw events for a roll ID in the selected session")
    args = parser.parse_args()
    groups = sessions(args.folder)
    if not groups:
        print(f"No reader logs in {args.folder}")
        return
    if args.list:
        for session, paths in groups.items():
            print(session, len(paths), "file(s)")
        return
    matches = [s for s in groups if s.startswith(args.session)] if args.session else [next(iter(groups))]
    if len(matches) != 1:
        parser.error("Choose a unique session from --list")
    session = matches[0]
    rows = records(groups[session])
    if args.roll:
        found = False
        for row in rows:
            if row.get("roll_id") == args.roll:
                print(json.dumps(row))
                found = True
        if not found:
            parser.error("No events for that roll in this session")
    else:
        print(json.dumps(dict(session=session, **summarize(rows)), indent=2))


if __name__ == "__main__":
    main()
