"""Paired reproduction review with generated fixtures only. No Blender required."""
import contextlib
import io
from pathlib import Path
import sys
import tempfile
import unittest

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/"blender-dice/galleries"))
import review_reproduction as review
from capture_loop import refresh
from review_decisions import approve
from review_jobs import read_json, save_json
from test_review_captures import sample


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.batch = self.root/"batch"
        self.batch.mkdir()
        self.out = self.root/"review-output"
        self.profile = self.root/"style.json"
        self.style = dict(primary="aabbcc", pattern="solid")
        self.settings = dict(split="dev", sides=[4,6,8,10,12,20], photo_style=self.style, styles=dict(photo=[]))
        save_json(self.profile, self.style)
        save_json(self.batch/"settings.json", self.settings)
        self.rows = []
        self.groups = []
        decisions = []
        for sides in self.settings["sides"]:
            typ = "d"+str(sides)
            text = "0" if sides == 10 else str(sides)
            p,_ = sample(typ,typ)
            folder = self.root/"captures"/p["session"]/p["frame_id"]
            folder.mkdir(parents=True)
            save_json(folder/"prediction.json",p)
            image = Image.new("RGB",(160,80),(0,10,sides))
            image.save(folder/"frame.png")
            image.save(self.batch/(typ+".png"))
            self.rows.append(dict(dice_type=typ, text=text, value=sides, split="dev", style="photo",
                                  file=typ+".png", source="synthetic", die_xywh=[10,10,55,55],
                                  convention="apex" if typ=="d4" else "top"))
            self.groups.append("approved/sea/"+typ+"/first")
        self.labels()
        with contextlib.redirect_stdout(io.StringIO()):
            for card in refresh(self.root):
                typ = card["frame"]
                text = "0" if typ == "d10" else typ[1:]
                d = dict(type=typ, text=text, box=[10,10,55,55], mark=[20,20,15,15], die_id="first")
                decisions.append(dict(id=card["id"], labels=dict(set="sea", dice=[d], no_die=[])))
            approve(self.root, decisions)
            refresh(self.root)

    def labels(self):
        import json
        (self.batch/"labels.jsonl").write_text("\n".join(map(json.dumps, self.rows)), encoding="utf8")

    def build(self, index=0):
        return review.build(self.batch, self.profile, self.out, self.groups[index], root=self.root)

    def test_all_types_and_zero_ten(self):
        for i, row in enumerate(self.rows):
            self.out = self.root/("proof-"+row["dice_type"])
            task, = self.build(i)
            self.assertEqual((task["text"], task["score"]), (row["text"], row["value"]))
            with Image.open(self.out/task["sheet"]) as im:
                self.assertEqual(im.size, (876,482))
            with self.assertRaises(ValueError):
                self.build(i)

    def test_stale_pending_reserved(self):
        with self.assertRaisesRegex(ValueError, "approved"):
            review.build(self.batch,self.profile,self.out,"pending/test/d6/a",root=self.root)
        save_json(self.root/"splits.json", dict(reserved_sets=["sea"], reserved_sessions=[]))
        with self.assertRaisesRegex(ValueError, "reserved"):
            self.build()

    def test_wrong_profile_split_or_incomplete_batch(self):
        for patch in (dict(split="train"),dict(split="test"),dict(photo_style={}),dict(sides=[6])):
            save_json(self.batch/"settings.json", dict(self.settings, **patch))
            with self.assertRaises(ValueError):
                self.build()
        (self.batch/"settings.json").unlink()
        with self.assertRaisesRegex(ValueError, "settings.json"):
            self.build()

    def test_wrong_face_or_escaped_file(self):
        original = self.rows[0]
        for patch in (dict(style="other"),dict(split="test"),dict(text="4",value=3),
                      dict(text="3",value=3),dict(file="../style.json"),dict(convention="top")):
            self.rows[0] = dict(original, **patch)
            self.labels()
            with self.assertRaises(ValueError):
                self.build()
        self.rows[3]["text"] = "10"
        self.labels()
        with self.assertRaisesRegex(ValueError, "printed text"):
            self.build(3)

    def test_intake_tracks_only_verified_current_references(self):
        self.out = self.root/"proofs"/"first"
        self.build()
        def history():
            refresh(self.root)
            report=read_json(self.root/"review/intake.json")
            return next(row["proofs"] for row in report["candidates"] if row["group"]==self.groups[0])
        self.assertEqual(history()[0]["status"],"Needs independent review")
        data = read_json(self.out/"feedback-template.json")
        data["reviewer"]="fixture"
        data["reviews"][0].update(verdict="revise",**dict.fromkeys(review.FIELDS,"check the corners"))
        save_json(self.out/"review.json",data)
        review.check_feedback(self.out,self.out/"review.json")
        self.assertEqual(history()[0]["status"],"Revise")
        card=next(c for c in refresh(self.root) if c["frame"]=="d4")
        card["labels"]["lighting"]="side"
        approve(self.root,[dict(id=card["id"],labels=card["labels"],revision=card["revision"])])
        self.assertEqual(history(),[])

    def test_review_fields_and_sheet_fingerprint(self):
        task, = self.build()
        data = read_json(self.out/"feedback-template.json")
        data["reviewer"] = "test reviewer"
        review_file = self.out/"agent.json"
        data["reviews"][0]["verdict"] = "uncertain"
        save_json(review_file, data)
        with self.assertRaisesRegex(ValueError, "Missing finish"):
            review.check_feedback(self.out, review_file)
        data["reviews"][0].update(dict.fromkeys(review.FIELDS, "<mock>"))
        save_json(review_file, data)
        self.assertEqual(review.check_feedback(self.out, review_file), 1)
        self.assertEqual(review.check_feedback(self.out, review_file), 1)  # Recheck without overwriting.
        original = review_file.read_bytes()
        different = review.read_json(review_file)
        different["reviewer"] += " revised"
        review.save_json(review_file, different)
        with self.assertRaisesRegex(ValueError, "earlier review differs"):
            review.check_feedback(self.out, review_file)
        review_file.write_bytes(original)
        self.assertIn("&lt;mock&gt;", (self.out/"agent.html").read_text(encoding="utf8"))
        (self.out/task["sheet"]).write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "image changed"):
            review.check_feedback(self.out, review_file)


if __name__ == "__main__":
    unittest.main()
