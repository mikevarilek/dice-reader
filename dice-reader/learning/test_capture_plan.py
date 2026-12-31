"""Exercise collection and optional training priorities with generated data only."""
import unittest
import numpy as np

import test_capture_loop as fixture
from capture_loop import approve, export, refresh
from capture_plan import failure_tags
from capture_trial import run
from poly_data import Dice
from prepare_captures import collect
from review_jobs import read_json, save_json
from test_review_captures import die, read, sample


class Plan(unittest.TestCase):
    setUp = fixture.Loop.setUp
    capture = fixture.Loop.capture
    queue = fixture.Loop.queue

    def test_regions(self):
        p,a = sample(truth=[die(), die(x=42), die(x=74), die(x=112,score=None)],
                     reads=[read(score=4),read(x=42,accepted=False),read(x=150)])
        a["no_die_boxes"] = [{"box_xywh":[x,8,30,30]} for x in (150,190)]
        self.assertEqual(failure_tags(p,a),
                         (["wrong accepted","withheld","missed","unreadable"],["false accepted","background"]))
        del p["predictions"]
        self.assertEqual(failure_tags(p,a), (["unscored"]*4,["unscored"]*2))

    def test_pending_and_approved(self):
        self.capture()
        card, = self.queue()
        report = self.data/"review/plan.json"
        info = read_json(report)
        self.assertEqual((info["pending"],info["approved"]), (1,0))
        self.assertEqual(len(info["requests"]),6)
        with self.assertRaisesRegex(ValueError, "Approve training"):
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
        with self.assertRaisesRegex(ValueError, "Assign separate"):
            run(self.data, self.root/"scratch", "trial")
        export(self.data,self.root/"packed")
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
        export(self.data,self.root/"packed")
        path = self.root/"packed/photos"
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
