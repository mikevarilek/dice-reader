"""Exercise paired regression and test-set composition independently."""
from copy import deepcopy
import unittest

from trial_changes import compare, render


def frame(key, first, second, small=False):
    def result(exact):
        return dict(counts=dict(readable_rolls=1,exact=int(exact),wrong_roll=int(not exact)))
    width=75 if small else 160
    return dict(session="oak",roll_id=key,set="oak",reference="drawn",
                hashes={"frame.png":key,"annotation.json":"original"},
                truth=dict(dice=[dict(dice_type="d8",die_xywh=[0,0,width,width])]),
                installed=result(first),candidate=result(second))


def report(*rows):
    return dict(frames=list(rows),protocol="Native",cohort="development",
                provenance=dict(installed="base",candidate="candidate",runner_sha256="runner"))


class TrialChanges(unittest.TestCase):
    def test_better_model_on_harder_set(self):
        prior=report(frame("a",True,True),frame("b",False,False))
        current=report(frame("a",True,True),frame("b",False,True),
                       *[frame(str(i),False,False,True) for i in range(3)])
        page=render(current,prior)
        self.assertIn("-30.00 percentage points",page)
        self.assertIn("+20.00 percentage points",page)
        self.assertIn("-50.00 percentage points",page)
        self.assertIn("oak/b",page)
        self.assertIn("3/5",page)

    def test_changed_labels_and_reassigned_images_are_not_additions(self):
        prior=report(frame("a",True,True),frame("b",False,False),frame("c",True,True))
        current=deepcopy(prior)
        current["frames"][0]["hashes"]["annotation.json"]="corrected"
        current["frames"][1]["roll_id"]="moved"
        current["frames"][2]["candidate"]["counts"]["exact"]=0
        groups,_=compare(current,prior)
        self.assertEqual(len(groups["Changed or reassigned"]),2)
        self.assertFalse(groups["Added rolls"])
        self.assertIn("Lost an exact result (1)",render(current,prior))
        self.assertIn("Lost since previous candidate (1) · oak/c",render(current,prior))
        current["provenance"]["runner_sha256"]="new"
        self.assertIn("cannot be attributed",render(current,prior))
        current["cohort"]="reserved"
        with self.assertRaises(ValueError):
            compare(current,prior)

    def test_motion_withheld_after_correct_read(self):
        from replay_video import measure,comparison
        events=[dict(rest_ms=100,end_ms=800,motion_ms=70,total=35)]
        frame=dict(presented=500,selected=300,total=35,status="Total",boxes=[])
        old=measure([frame],events)
        new=measure([dict(frame,total=None,status="Check dice")],events)
        self.assertTrue(new[0]["missed"])
        self.assertEqual(comparison(old,new)[0]["warnings"],["lost correct total"])
        stale=measure([dict(frame,selected=20,total=34),dict(frame,presented=600)],events)
        self.assertEqual((stale[0]["wrong_frames"],stale[0]["stale_frames"],stale[0]["changes"]),(1,1,1))

    def test_no_denominator_or_history(self):
        row=frame("a",True,True)
        for r in ("installed","candidate"):
            row[r]["counts"]=dict(empty=1)
        page=render(report(row))
        self.assertIn("unavailable",page)
        self.assertIn("no previous",page)
        row["truth"]["synthetic"]=True
        with self.assertRaises(ValueError):
            render(report(row))


if __name__=="__main__":
    unittest.main()
