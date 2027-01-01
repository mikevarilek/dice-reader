"""Exercise collection and optional training priorities with generated data only."""
import unittest
import contextlib
import io
from copy import deepcopy
import numpy as np
from PIL import Image

import test_capture_loop as fixture
from capture_loop import refresh
from prepare_captures import export_training_examples
from review_decisions import approve
from capture_plan import failure_tags, plan, mark_warnings
from capture_policy import validate_sources
from epoch_training import run_epochs as run
from poly_data import Dice
from prepare_captures import collect
from review_captures import check, read_json
from review_jobs import save_json
from test_review_captures import die, read, sample


class Plan(unittest.TestCase):
    setUp = fixture.Loop.setUp
    capture = fixture.Loop.capture
    queue = fixture.Loop.queue

    def test_sizes_use_the_short_side_and_positions_use_saved_tray_coordinates(self):
        self.data.mkdir()
        (self.data/"review").mkdir()
        dice = [dict(die(n=n), die_id=str(n), die_xywh=box) for n, box in (
            (4, [0, 0, 99, 140]), (8, [100, 20, 125, 100]), (12, [400, 200, 150, 150]))]
        p, a = sample(truth=dice)
        p.update(width=800, height=500, sensor_wh=[3840,2160], tray_xywh=[500,500,800,500])
        layout = plan(self.data, {1:(None, p, None, None, dict(annotation=a))})["layout"]
        self.assertEqual((layout["mixed"], layout["close_mixed"]), (1, 1))
        for typ, key, position in (("d4","under_100","edge"), ("d8","100_to_149","edge"),
                                   ("d12","150_plus","center")):
            counts = layout["types"][typ]
            self.assertEqual((counts[key], counts[position], sum(counts.values())), (1, 1, 2))

    def test_quality_flags_only_reference_approved_crops(self):
        self.capture(color="white")
        card, = self.queue()
        report = self.data/"review/plan.json"
        self.assertFalse(read_json(report)["layout"]["warnings"])
        approve(self.data,[dict(id=card["id"], labels=self.labels)])
        refresh(self.data)
        item, = read_json(report)["layout"]["warnings"]
        self.assertEqual(item["flags"], ["possible glare", "possible blur or low contrast"])
        self.assertTrue((self.data/item["image"]).is_file())
        self.assertIn(item["image"], (self.data/"plan.html").read_text(encoding="utf8"))
        image = Image.new("L", (12,12), 40)
        image.paste(175, (5,0,8,12))
        self.assertEqual(mark_warnings(image, [0,0,12,12]), [])

    def test_regions(self):
        p,a = sample(truth=[die(), die(x=42), die(x=74), die(x=112,score=None)],
                     reads=[read(score=4),read(x=42,accepted=False),read(x=150)])
        a["no_die_boxes"] = [{"box_xywh":[x,8,30,30]} for x in (150,190)]
        self.assertEqual(failure_tags(p,a),
                         (["wrong accepted","withheld","missed","unreadable"],["false accepted","background"]))
        del p["predictions"]
        self.assertEqual(failure_tags(p,a), (["unscored"]*4,["unscored"]*2))

    def test_live_errors_request_another_photo_without_reweighting_a_correct_snapshot(self):
        folder = self.capture()
        path = folder/"prediction.json"
        p = read_json(path)
        live = dict(roll_id=p["roll_id"], total=5, decision="Total 5", predictions=[read(score=5)])
        p.update(source="AUTO    /    160 x 80", confirmed_frame=False, live_decision=live)
        save_json(path, p)
        card, = self.queue()
        approve(self.data,[dict(id=card["id"],labels=self.labels)])
        refresh(self.data)
        info = read_json(self.data/"review/plan.json")
        self.assertEqual(info["live_failures"]["wrong accepted"], 1)
        self.assertEqual(info["failures"]["correct"], 1)
        self.assertEqual(info["requests"][0]["priority"], 4)
        export_training_examples(self.data,self.root/"packed")
        row, = read_json(self.root/"packed/photos/priorities.json")["entries"]
        self.assertEqual(row["weight"],1)
        a = read_json(folder/"annotation.json")
        live["roll_id"] = "different"
        with self.assertRaisesRegex(ValueError,"live decision"):
            check(p,a,160,80)
        live.update(roll_id=p["roll_id"], predictions=[read(150)])
        with self.assertRaisesRegex(ValueError,"outside frame"):
            check(p,a,160,80)

    def test_pending_and_approved(self):
        self.capture()
        card, = self.queue()
        report = self.data/"review/plan.json"
        info = read_json(report)
        self.assertEqual((info["pending"],info["approved"]), (1,0))
        self.assertEqual(len(info["requests"]),6)
        with self.assertRaisesRegex(ValueError, "separate sessions"):
            run(self.data, self.root/"scratch", "trial")
        labels = dict(self.labels,view="oblique",lighting="side")
        labels["dice"][0]["text"] = "2"
        approve(self.data,[dict(id=card["id"],labels=labels)])
        refresh(self.data)
        info = read_json(report)
        self.assertEqual(info["failures"], {"wrong accepted":1,"false accepted":1})
        self.assertEqual(info["views"], {"oblique":1})
        self.assertEqual(info["lighting"], {"side":1})
        self.assertEqual(info["requests"][0], dict(type="d6",score=2,count=1,priority=4,covered=1))
        self.assertIn("lookalike", (self.data/"plan.html").read_text(encoding="utf8"))
        with self.assertRaisesRegex(ValueError, "separate sessions"):
            run(self.data, self.root/"scratch", "trial")
        export_training_examples(self.data,self.root/"packed")
        for key in ("photos","no-die"):
            row, = read_json(self.root/"packed"/key/"priorities.json")["entries"]
            self.assertEqual(row["weight"],4)

    def test_older_reserved_view_protects_the_roll_and_its_copy(self):
        first = self.capture("old",time=1)
        label = first/"annotation.json"
        save_json(label,dict(read_json(label),set="test"))
        self.capture("new",time=2,color="red")
        self.capture("copy",roll="copy")
        self.data.mkdir()
        save_json(self.data/"splits.json",dict(reserved_sessions=[],reserved_sets=[],
                  comparison_sessions=["another"],comparison_sets=["test"]))
        self.assertEqual(self.queue(),[])

        active,skips=collect(self.data/"captures",["session-a"],[])
        self.assertEqual(active,[])
        self.assertEqual(skips["reserved"],3)

    def test_damaged_records_require_explicit_override(self):
        self.capture()
        self.capture("second","r2",color="green")
        self.capture("third","r3",color="red")
        self.queue()
        folder=self.data/"captures/session-a/frame"
        for name in ("annotation.json","prediction.json","frame.png"):
            file=folder/name
            original=file.read_bytes()
            file.write_bytes(b"{")
            with self.assertRaisesRegex(ValueError,"skip-corrupt"):
                refresh(self.data)
            err=io.StringIO()
            with contextlib.redirect_stderr(err):
                rows=refresh(self.data,skip_corrupt=True)
            self.assertEqual({r["frame"] for r in rows},{"second","third"})
            self.assertIn("WARNING",err.getvalue())
            self.assertEqual(file.read_bytes(),b"{")
            file.write_bytes(original)
        (self.data/"splits.json").write_text("{")
        with self.assertRaises(ValueError):
            refresh(self.data,skip_corrupt=True)

    def test_mixed_set_revision_and_protection(self):
        self.capture()
        card,=self.queue()
        labels=deepcopy(self.labels)
        labels["no_die"]=[]
        labels["dice"].append(dict(labels["dice"][0],set="indigo",box=[70,8,30,30],mark=[76,14,10,12]))
        approve(self.data,[dict(id=card["id"],labels=labels)])
        card,=refresh(self.data)
        groups=read_json(self.data/"dice/index.json")
        self.assertEqual(set(groups),{"approved/jade/d6/mint","approved/indigo/d6/mint"})
        proof=dict(capture_sources=[dict(job=card["id"],revision=card["revision"])])
        validate_sources(proof,self.data)
        old=self.data/"review"/card["id"]/"approved.json"
        before=old.read_bytes()
        revised=dict(labels,lighting="dark")
        approve(self.data,[dict(id=card["id"],revision=card["revision"],labels=revised)])
        self.assertEqual(old.with_name("approved-"+card["revision"]+".json").read_bytes(),before)
        with self.assertRaisesRegex(ValueError,"superseded"):
            validate_sources(proof,self.data)
        with self.assertRaisesRegex(ValueError,"changed"):
            approve(self.data,[dict(id=card["id"],revision=card["revision"],labels=labels)])
        save_json(self.data/"splits.json",dict(reserved_sessions=[],reserved_sets=["indigo"]))
        self.assertEqual(refresh(self.data),[])
        self.assertEqual(collect(self.data/"captures",["session-a"],[])[0],[])

    def test_retry_succeeds_and_literal_ten_does_not_cover_zero(self):
        self.data.mkdir()
        (self.data/"review").mkdir()
        records={}
        for i in range(3):
            p,a=sample(time=i,truth=[dict(die(),die_id="mint")],reads=[read(score=4 if i==0 else 3)])
            records[i]=(None,p,None,None,dict(annotation=a))
            report=plan(self.data,records)
            if i==0:
                self.assertIn("d6",report["gaps"])
        self.assertFalse(any(r["priority"] for r in report["requests"]))
        p,a=sample(truth=[dict(die(n=10,score=10),die_id="sea")])
        report=plan(self.data,{1:(None,p,None,None,dict(annotation=a))})
        self.assertEqual((report["recorded_scores"],report["trainable_scores"]),(1,0))

    def test_excluded_session(self):
        self.capture()
        self.queue()
        save_json(self.data/"splits.json",dict(reserved_sessions=[],reserved_sets=[],
                  comparison_sessions=[" SESSION-A "],comparison_sets=["other"]))
        self.assertEqual(refresh(self.data),[])
        self.assertEqual(read_json(self.data/"review/plan.json")["pending"],0)
        with self.assertRaisesRegex(ValueError, "Reserved session"):
            collect(self.data/"captures",["session-a"],[])

    def test_priorities_respect_holdout_and_order(self):
        self.capture()
        self.capture("second","r2",color="green")
        self.capture("third","r3",color="red")
        cards = self.queue()
        approve(self.data,[dict(id=r["id"], labels=dict(self.labels,set="held" if i==1 else "jade"))
                           for i,r in enumerate(cards)])
        export_training_examples(self.data,self.root/"packed")
        path = self.root/"packed/photos"
        neg = Dice(path.parent/"no-die","negative",holdout="held")
        self.assertEqual(neg.eligible.tolist(), [0,2])
        neg.focus_errors(path.parent/"no-die")
        self.assertEqual(neg.priority[1],0)
        d = Dice(path,"development",holdout="held")
        d.focus_errors(path)
        np.testing.assert_allclose(d.priority,[.5,0,.5])
        for token in (True,False):
            self.assertNotIn(1,d.sample(np.random.default_rng(7),256,token))
        data = read_json(path/"priorities.json")
        data["entries"].reverse()
        save_json(path/"priorities.json",data)
        with self.assertRaisesRegex(ValueError, "inventory"):
            d.focus_errors(path)


if __name__ == "__main__":
    unittest.main()
