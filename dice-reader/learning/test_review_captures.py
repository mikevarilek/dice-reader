"""Local schema-2 fixture checks. No saved user captures, models or devices."""
from collections import Counter
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image

import review_captures as audit


def die(x=8, n=6, score=3, **kwargs):
    d = dict(die_xywh=[x, 8, 30, 30], mark_xywh=None, dice_type=f"d{n}",
             value=score, text=str(score) if score is not None else None,
             convention="apex" if n == 4 else "top", readable=score is not None, suggested=False)
    return dict(d, **kwargs)


def read(x=8, n=6, score=3, accepted=True):
    return dict(box=[x, 8, 30, 30], Sides=n, Guess=score, Accepted=accepted)


def sample(frame="first", roll="i", time=100, truth=None, reads=None, total=3):
    ids = dict(session="session-a", roll_id=roll, frame_id=frame, synthetic=False)
    a = dict(ids, schema=2, set="sample", lighting="", actual="",
             dice=[die()] if truth is None else truth, empty=truth == [])
    p = dict(ids, camera="fixture", source="LOCKED FRAME", width=160, height=80,
             confirmed_frame=True, manual_boxes=False, mode="Mixed dice   /   preview",
             time=f"/Date({time})/", expected=max(1, len(a["dice"])),
             predictions=[read()] if reads is None else reads, total=total,
             decision="No total" if total is None else f"Total   {total}")
    return p, a


class CaptureReview(unittest.TestCase):
    def saved(self, p, a):
        path = self.root / p["session"] / p["frame_id"]
        path.mkdir(parents=True)
        (path/"prediction.json").write_text(json.dumps(p), encoding="utf-8-sig")
        if a:
            (path/"annotation.json").write_text(json.dumps(a), encoding="utf-8")
        Image.new("RGB", (160, 80)).save(path/"frame.png")
        return path

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_inferred_count_does_not_imply_a_user_setting(self):
        p, a = sample(truth=[die(), die(58)])
        p.update(source="AUTO    /    160 x 80", expected=1)
        self.assertEqual(audit.tag(p, a)[3], "automatic count, burst")
        counts = audit.compare(p, a)
        self.assertEqual(counts["missed"], 1)
        self.assertEqual(counts["wrong_roll"], 1)
        self.assertEqual(counts["count_setting_mismatch"], 0)
        p.update(camera=None, source="PHOTO    /    image.png")
        self.assertEqual(audit.tag(p, a)[3], "automatic count, photo")

    def test_incomplete_first_frame_stays_unscored(self):
        p,a=sample(truth=[])
        a.update(complete=False,empty=False,skipped_boxes=[[8,8,30,30]])
        self.saved(p,a)
        self.saved(*sample("retry",time=101))
        scores,skips=audit.audit(self.root)
        self.assertFalse(scores)
        self.assertEqual(skips,{"incomplete labels":1,"repeated decision":1})
        with self.assertRaisesRegex(ValueError,"incomplete"):
            audit.compare(p,a)
        for patch in [dict(empty=True),dict(complete=True),dict(skipped_boxes=[[159,0,20,20]])]:
            with self.assertRaises(ValueError):
                audit.check(p,dict(a,**patch),160,80)

    def test_adjusting_a_suggestion_preserves_provenance(self):
        p, a = sample(truth=[die(x=11, suggested=True)])
        a["proposal_boxes"] = [p["predictions"][0]["box"]]
        audit.check(p, a, 160, 80)
        self.assertEqual(audit.tag(p, a)[-1], "suggested")
        a["dice"][0]["suggested"] = False
        with self.assertRaises(ValueError):
            audit.check(p, a, 160, 80)

    def test_zero_apex_and_per_type(self):
        self.saved(*sample(truth=[die(n=4, score=2, mark_xywh=[10, 10, 16, 20]),
                                  die(50, 10, 10, text="0", convention="zero-ten")],
                           reads=[read(50, 10, 10), read(n=4, score=2)], total=12))
        details = {}
        groups, skipped = audit.audit(self.root, by_type=details)
        self.assertFalse(skipped)
        (tag, counts), = groups.items()
        self.assertEqual(counts["exact"], 1)
        self.assertEqual(counts["right"], 2)
        self.assertEqual(details[tag]["d4"]["marks"], 1)
        self.assertEqual(details[tag]["d10"]["raw_joint"], 1)

    def test_wrong_release_and_correct_sum_do_not_hide_each_other(self):
        p, a = sample(total=4)
        bad = audit.compare(p, a)
        self.assertEqual((bad["wrong_roll"], bad["incorrect_sum"], bad["inconsistent"]), (1, 1, 1))
        p["total"] = 3  # The visible decision still says 4.
        self.assertEqual(audit.compare(p, a)["exact"], 0)
        p, a = sample(truth=[die(), die(60, score=5)],
                      reads=[read(score=5), read(60, score=3)], total=8)
        swapped = audit.compare(p, a)
        self.assertEqual((swapped["wrong_roll"], swapped["incorrect_sum"], swapped["wrong"]), (1, 0, 2))

    def test_extra_accepted_and_missed(self):
        p, a = sample(reads=[read(80)])
        counts = audit.compare(p, a)
        self.assertEqual((counts["missed"], counts["extra"], counts["accepted_extra"]), (1, 1, 1))
        self.assertEqual((counts["wrong_roll"], counts["wrong"]), (1, 0))

    def test_explicit_no_die_boxes(self):
        p, a = sample(reads=[read(), read(x=65)])
        false_box = dict(box_xywh=[66, 8, 30, 30], suggested=True, proposal_xywh=read(x=65)["box"])
        manual = dict(box_xywh=[120, 12, 20, 20], suggested=False)
        a["no_die_boxes"] = [false_box, manual]
        audit.check(p, a, 160, 80)
        c = audit.compare(p, a)
        self.assertEqual((c["marked_no_die"], c["dice"], c["right"], c["accepted_extra"]), (2, 1, 1, 1))
        for bad in (None, [manual, manual], [dict(manual, box_xywh=die()["die_xywh"])],
                    [dict(manual, box_xywh=[145, 20, 20, 20])], [dict(false_box, suggested=False)],
                    [dict(false_box, proposal_xywh=read(x=75)["box"])]):
            with self.assertRaises(ValueError):
                audit.check(p, dict(a, no_die_boxes=bad), 160, 80)
        p, a = sample(truth=[])
        a["no_die_boxes"] = [dict(false_box, box_xywh=read()["box"], proposal_xywh=read()["box"])]
        audit.check(p, a, 160, 80)
        c = audit.compare(p, a)
        self.assertEqual((c["marked_no_die"], c["empty_sent"], c["dice"]), (1, 1, 0))

    def test_unreadable_empty_and_unstable(self):
        p, a = sample(truth=[die(score=None)])
        audit.check(p, a, 160, 80)
        counts = audit.compare(p, a)
        self.assertEqual((counts["accepted_unreadable"], counts["unreadable_sent"]), (1, 1))
        self.assertEqual(counts["wrong"] + counts["readable_rolls"], 0)
        empty = audit.compare(*sample(truth=[]))
        self.assertEqual((empty["empty"], empty["empty_with_boxes"], empty["empty_sent"]), (1, 1, 1))
        clean = audit.compare(*sample(truth=[], reads=[], total=None))
        self.assertEqual((clean["empty"], clean["empty_with_boxes"], clean["empty_sent"]), (1, 0, 0))
        p, a = sample(reads=[read(n=0, score=0, accepted=False)], total=None)
        audit.check(p, a, 160, 80)
        held = audit.compare(p, a)
        self.assertEqual((held["matched"], held["type_correct"], held["withheld"]), (1, 0, 1))

    def test_unaccepted_raw_right(self):
        p, a = sample(reads=[read(accepted=False)], total=None)
        p["expected"] = 2
        result = audit.compare(p, a)
        self.assertEqual((result["raw_joint"], result["right"], result["withheld"]), (1, 0, 1))
        self.assertEqual(result["count_setting_mismatch"], 1)

    def test_one_to_one_matching_avoids_greedy_error(self):
        # The first proposal overlaps both labels. Only the second can be
        # reassigned to give two matches, despite its lower overlap.
        actual = [die(12), die(24)]
        self.assertEqual(audit.match(actual, [read(15), read(2)]), {0: 1, 1: 0})
        self.assertEqual(len(audit.match(actual, [read(15)])), 1)
        self.assertEqual(audit.match(actual, []), {})

    def test_no_answer_is_distinct_from_a_miss(self):
        p, a = sample("waiting", time=10, total=None)
        p.update(predictions=None, decision=None)
        self.saved(p, a)
        self.saved(*sample("miss", reads=[], total=None))
        groups, skipped = audit.audit(self.root)
        counts, = groups.values()
        self.assertEqual((counts["missed"], counts["withheld"]), (1, 1))
        self.assertEqual(skipped["no saved decision"], 1)

    def test_retries_use_first_saved_decision_not_directory_order(self):
        self.saved(*sample("z", reads=[read(score=1)], total=1))
        self.saved(*sample("a", time=101))
        groups, skipped = audit.audit(self.root)
        counts, = groups.values()
        self.assertEqual((counts["wrong_roll"], counts["exact"]), (1, 0))
        self.assertEqual(skipped["repeated decision"], 1)
        groups, skipped = audit.audit(self.root, frames=True)
        counts, = groups.values()
        self.assertEqual((counts["frames"], counts["exact"], counts["roll_ids"]), (2, 1, 1))

    def test_unlabeled_first_decision_does_not_select_a_retry(self):
        p, _ = sample("z")
        self.saved(p, None)
        self.saved(*sample("a", time=101))
        groups, skipped = audit.audit(self.root)
        self.assertFalse(groups)
        self.assertEqual(skipped, Counter({"no labels": 1, "repeated decision": 1}))

    def test_sources_manual_and_suggested_boxes(self):
        p, a = sample()
        camera = audit.tag(p, a)
        p.update(camera=None, source="CROP   /   sample.png", confirmed_frame=False, manual_boxes=True)
        manual = audit.tag(p, a)
        a["dice"][0]["suggested"] = True
        assisted = audit.tag(p, a)
        del a["dice"][0]["suggested"]
        del p["manual_boxes"]
        legacy = audit.tag(p, a)
        self.assertEqual(len({camera, manual, assisted, legacy}), 4)
        self.assertEqual(legacy[3:], ("unknown input", "unknown boxes"))
        audit.check(p, a, 160, 80)
        p["synthetic"] = a["synthetic"] = True
        self.assertEqual(audit.tag(p, a)[0], "demo")

    def test_whole_image_numbered_d6_has_no_detector(self):
        p, a = sample()
        p.update(camera=None, source="CROP   /   single.png", mode="Numbered d6", confirmed_frame=False)
        with self.assertRaises(ValueError):
            audit.check(p, a, 160, 80)
        p["predictions"][0]["box"] = [0, 0, 160, 80]
        audit.check(p, a, 160, 80)
        self.assertEqual(audit.compare(p, a)["right"], 1)
        p["source"] = "ROLL   /   single.png"
        self.assertEqual(audit.compare(p, a)["right"], 0)

    def test_optional_mark_center_and_legacy_display(self):
        p, a = sample(truth=[die(mark_xywh=[10, 10, 16, 20])])
        del p["total"]
        p["predictions"][0]["evidence"] = dict(X=12., Y=23.)
        audit.check(p, a, 160, 80)
        score = audit.compare(p, a)
        self.assertEqual((score["mark_estimates"], score["inside_mark"], score["exact"]), (1, 1, 1))
        p["predictions"][0]["evidence"]["X"] = 26.
        self.assertEqual(audit.compare(p, a)["inside_mark"], 0)

    def test_cli_filters_by_session_and_preserves_files(self):
        folder = self.saved(*sample())
        p, a = sample()
        p["session"] = a["session"] = "session-b"
        self.saved(p, a)
        before = {path: path.read_bytes() for path in folder.iterdir()}
        result = subprocess.run([sys.executable, "-B", audit.__file__, str(self.root),
                                 "--by-type", "--session", "session-a"],
                                check=True, capture_output=True, text=True)
        record = json.loads(result.stdout.splitlines()[1])
        self.assertEqual(record["by_type"]["d6"]["right"], 1)
        self.assertEqual(record["counts"]["roll_ids"], 1)
        self.assertEqual(before, {path: path.read_bytes() for path in folder.iterdir()})
        groups, skipped = audit.audit(self.root)
        self.assertEqual(next(iter(groups.values()))["roll_ids"], 2)
        self.assertFalse(skipped)

    def test_corrupt_or_unpaired_files(self):
        self.saved(*sample("i", "i")).joinpath("frame.png").write_bytes(b"not an image")
        self.saved(*sample("ii", "ii")).joinpath("prediction.json").write_text("{", encoding="utf-8")
        self.saved(*sample("iii", "iii")).joinpath("annotation.json").write_text("[]", encoding="utf-8")
        with self.assertRaisesRegex(ValueError,"skip-corrupt"):
            audit.audit(self.root)
        groups, skipped = audit.audit(self.root,skip_corrupt=True)
        self.assertFalse(groups)
        self.assertEqual(sum(skipped.values()), 3)
        self.assertNotIn(str(self.root), str(skipped))

    def test_invalid_records_are_skipped(self):
        for i, mutate in enumerate([
            lambda p, a: p.update(width=159),
            lambda p, a: a.update(frame_id="other"),
            lambda p, a: a.update(synthetic=True),
            lambda p, a: a.update(empty=False, dice=[], actual="I think it is three"),
            lambda p, a: a.update(dice=[die(), die()]),
            lambda p, a: a.update(dice=[die(mark_xywh=[9, 9, 40, 40])]),
            lambda p, a: a.update(dice=[die(n=10, score=10, text="0")]),
            lambda p, a: a.update(dice=[die(readable=False)]),
            lambda p, a: p.update(manual_boxes="false"),
            lambda p, a: p.update(total=True),
            lambda p, a: p.update(predictions=[read(140)]),
            lambda p, a: p.update(predictions=[read(accepted=1)]),
            lambda p, a: p.update(predictions=[read(score=0)]),
            lambda p, a: p.update(predictions=[read(score=7)]),
            lambda p, a: a.update(dice=[die(50, suggested=True)]),
            lambda p, a: a.update(dice=[die(mark_xywh=[])]),
            lambda p, a: p.update(time="invalid"),
        ]):
            p, a = sample(str(i), str(i))
            mutate(p, a)
            self.saved(p, a)
        with self.assertRaisesRegex(ValueError,"skip-corrupt"):
            audit.audit(self.root)
        groups, skipped = audit.audit(self.root,skip_corrupt=True)
        self.assertFalse(groups)
        self.assertEqual(sum(skipped.values()), i+1)


if __name__ == "__main__":
    unittest.main()
