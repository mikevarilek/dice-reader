"""Local reader logs stay independent from camera folders and training."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from reader_diagnostics import records, sessions, summarize
from replay_video import recording_info


def event(kind, **data):
    return dict(kind=kind, roll_id="roll", utc="now", data=data)


class DiagnosticTests(unittest.TestCase):
    def test_recording_uses_timing_and_tray_only(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "events.jsonl"
            rect = [2, 4, 300, 245]
            rows = [dict(kind="start", schema=1, width=3840, height=2160, header=dict(tray_xywh=rect)),
                    dict(kind="frame", ms=0), dict(kind="flag", ms=0),
                    dict(kind="decision", ms=0, prediction=dict(total=90)), dict(kind="frame", ms=230),
                    dict(kind="end", frames=2, dropped=1)]
            def write():
                path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf8")
            write()
            self.assertEqual(recording_info(path.parent), (rect, [0, 230], [0], 1))
            with self.assertRaisesRegex(ValueError, "Missing recorded"):
                recording_info(path.parent, True)
            rows.insert(-1, dict(kind="sample", image_ms=230))
            write()
            self.assertEqual(recording_info(path.parent, True)[1], [230])
            rows[-2]["image_ms"] = None
            write()
            with self.assertRaisesRegex(ValueError, "Missing recorded"):
                recording_info(path.parent, True)
            rows.pop()
            write()
            with self.assertRaisesRegex(ValueError, "incomplete"):
                recording_info(path.parent)
            rect[2] = 4000
            write()
            with self.assertRaisesRegex(ValueError, "Invalid recording tray"):
                recording_info(path.parent)

    def test_rotated_and_interrupted(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            ident = "a" * 32
            path = root / f"reader-{ident}-000003.jsonl"
            header = json.dumps(dict(v=1, kind="header", part=4, session=ident))
            path.write_bytes((header + '\n{"ms":').encode())
            rows = summarize(records(sessions(root)[ident]))
            self.assertTrue(rows["missing_parts"])
            self.assertFalse(rows["closed"])
            self.assertEqual(rows["events"]["partial_line"], 1)
            path.write_text("damaged\n", encoding="utf8")
            with self.assertRaisesRegex(ValueError, "Damaged event"):
                list(records([path]))

    def test_decisions_and_timing(self):
        result = dict(total=None, issue="", dice=[dict(accepted=False, reason="Glare")])
        rows = summarize([
            event("inference", detect_ms=23, cancelled=False),
            event("inference", detect_ms=900, cancelled=True),
            event("inference", detect_ms=27, cancelled=False),
            event("decision", scene_ms=700, clear=False, result=result),
            event("release", reason="stale", held=True),
            event("release", reason="local_motion", held=False),
            event("flag"), event("dropped", count=8), event("closed")])
        self.assertEqual(rows["timing_ms"]["inference.detect_ms"], dict(n=2, median=25, p95=27, max=27))
        self.assertEqual(rows["decisions"], {"withheld": 1})
        self.assertEqual(rows["rejected_dice"], {"Glare": 1})
        self.assertEqual(rows["held_releases"], {"stale": 1})
        self.assertEqual(rows["flags"][0]["roll_id"], "roll")
        self.assertEqual(rows["dropped"], 8)

    def test_corrections_are_separate_from_confirmations_and_demos(self):
        def pair(frame, synthetic=False, quick=False):
            guesses = [dict(sides=6, guess=n, accepted=True) for n in (4, 6)]
            labels = [dict(sides="d6", value=5, readable=True)] * 2
            return [event("snapshot", camera=True, synthetic=synthetic, frame_id=frame,
                          result=dict(dice=guesses)),
                    event("labels", frame_id=frame, quick=quick, complete=True, no_die=0, dice=labels)]
        data = summarize(pair("a") + pair("b", synthetic=True) + pair("c", quick=True))
        self.assertEqual(data["camera_label_events"]["pairs_changed"], 1)
        self.assertEqual(data["camera_label_events"]["confirmed_as_shown"], 1)


if __name__ == "__main__":
    unittest.main()
