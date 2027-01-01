"""Offline acceptance checks for first-frame truth, persistent splits and full passes."""
from collections import Counter
import json
import unittest

from PIL import Image

import benchmarks
import cohorts
import test_capture_loop
from capture_loop import refresh
from prepare_captures import export_training_examples
from review_decisions import approve
from epoch_sampler import schedule
from epoch_training import score
from review_captures import read_json
from review_jobs import save_json
from test_review_captures import sample,die


class Loop(unittest.TestCase):
    def setUp(self):
        fixture=test_capture_loop.Loop()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        fixture.capture()
        self.card,=fixture.queue()
        self.root=fixture.data
        self.labels=fixture.labels
        self.labels.update(surface="oak")
        self.labels["dice"][0]["die_id"]=""
        approve(self.root,[dict(id=self.card["id"],labels=self.labels)])
        self.runner=fixture.root/"runner"
        self.runner.write_bytes(b"runner")
        self.cache=fixture.root/"cache"

    def capture(self,session="map",name="map",color="orange",frame="first",time=1,labeled=True):
        folder=self.root/"captures"/session/frame
        folder.mkdir(parents=True)
        p,a=sample(frame,"roll",time,truth=[die(suggested=True)])
        save_json(folder/"prediction.json",dict(p,session=session,collection="pool"))
        if labeled:
            save_json(folder/"annotation.json",dict(a,session=session,set=name))
        Image.new("RGB",(160,80),color).save(folder/"frame.png")
        return folder

    def decision(self,role="comparison",value="3",revision=None):
        views,_=benchmarks.first_views(self.root,role)
        key,=views
        labels=dict(self.labels,set="map",dice=[dict(self.labels["dice"][0],text=value)])
        benchmarks.accept(self.root,dict(verify=role,decisions=[dict(id=key,revision=revision,labels=labels)]))

    def test_disputed_first_label_cannot_silently_score(self):
        folder=self.capture()
        page=benchmarks.prepare(self.root,"comparison")
        data=page.read_text(encoding="utf8").split("const jobs=")[1].split(";")[0]
        self.assertFalse(json.loads(data)[0]["labels"]["dice"])
        self.decision(value="4")
        with self.assertRaisesRegex(ValueError,"dispute"):
            benchmarks.seal(self.root,"comparison",self.runner)
        dispute,=self.root.rglob("dispute.json")
        self.decision(value="4",revision=benchmarks.digest(dispute))
        target=benchmarks.seal(self.root,"comparison",self.runner)
        self.assertEqual(read_json(target)["frames"][0]["truth"]["dice"][0]["value"],4)
        self.assertEqual(read_json(folder/"annotation.json")["dice"][0]["value"],3)
        export_training_examples(self.root,self.cache)
        manifest=self.cache/"assisted.json"
        benchmarks.load(self.root,target,"comparison",self.runner,manifest)
        self.runner.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError,"Benchmark changed"):
            benchmarks.load(self.root,target,"comparison",self.runner,manifest)

    def test_unlabeled_first_frame_and_role_persistence(self):
        self.capture(labeled=False)
        self.capture(frame="second",time=2,color="purple")
        benchmarks.prepare(self.root,"comparison")
        self.decision()
        target=benchmarks.seal(self.root,"comparison",self.runner)
        self.assertEqual(read_json(target)["frames"][0]["frame_id"],"first")
        self.capture("south","other","yellow")
        export_training_examples(self.root,self.cache)
        self.assertEqual(cohorts.assignments(self.root)["comparison_sessions"],["map"])
        self.assertEqual(len(json.loads((self.cache/"assisted.json").read_text())),1)
        self.capture("bridge","jade","orange")
        with self.assertRaisesRegex(ValueError,"Mixed roles"):
            cohorts.current_training(self.root)

    def test_withdraw_and_reapprove_unidentified_die(self):
        card,=refresh(self.root)
        self.assertFalse(read_json(self.root/"dice/index.json"))
        approve(self.root,[dict(id=card["id"],revision=card["revision"],hold=True)])
        held,=refresh(self.root)
        self.assertEqual(held["status"],"held")
        with self.assertRaisesRegex(ValueError,"No approved"):
            export_training_examples(self.root,self.cache)
        approve(self.root,[dict(id=held["id"],revision=held["revision"],labels=self.labels)])
        export_training_examples(self.root,self.cache)
        self.assertTrue((self.cache/"photos").is_dir())

    def test_final_roll_count_and_version(self):
        self.capture()
        self.capture("fresh","other","pink")
        benchmarks.declare(self.root,1)
        split=self.root/"splits.json"
        save_json(split,dict(read_json(split),reserved_sessions=["map"],reserved_sets=["map"]))
        with self.assertRaisesRegex(ValueError,"roll count"):
            benchmarks.prepare(self.root,"reserved",2)
        benchmarks.prepare(self.root,"reserved",1)
        self.decision("reserved")
        target=benchmarks.seal(self.root,"reserved",self.runner)
        self.assertEqual(read_json(target)["expected"],1)
        self.capture("map","map","black","another",3)
        with self.assertRaisesRegex(ValueError,"changed"):
            benchmarks.load(self.root,target,"reserved",self.runner,self.cache)

    def test_legacy_snapshot_checks_assignments_without_committing_changes(self):
        self.capture()
        benchmarks.prepare(self.root, "comparison")
        self.capture("south", "other", "yellow")
        before = {p: p.stat().st_mtime_ns for p in self.root.rglob("*")}
        self.assertIn(self.card["id"], cohorts.training_snapshot(self.root))
        self.assertEqual({p: p.stat().st_mtime_ns for p in self.root.rglob("*")}, before)
        self.capture("bridge", "jade", "orange")
        with self.assertRaisesRegex(ValueError, "Mixed roles"):
            cohorts.training_snapshot(self.root)

    def test_surface_note_and_withdrawal(self):
        from capture_policy import validate_surface
        card,=refresh(self.root)
        export_training_examples(self.root,self.cache)
        key=card["id"]
        profile=dict(job=key,revision=card["revision"],surface="oak")
        path=self.root/"review"/key/("background-"+card["revision"]+".json")
        save_json(path,dict(profile,status="new",evidence="grain",next_step="vary width"))
        profile["note_sha256"]=benchmarks.digest(path)
        validate_surface(profile,self.root)
        with self.assertRaisesRegex(ValueError,"Surface recipe"):
            validate_surface(dict(profile,surface="map"),self.root)
        approve(self.root,[dict(id=key,revision=card["revision"],hold=True)])
        with self.assertRaisesRegex(ValueError,"Surface recipe"):
            validate_surface(profile,self.root)

    def test_evidence_and_manual_identity(self):
        self.capture()
        card,=[c for c in refresh(self.root) if c["session"]=="map"]
        job=self.root/"review"/card["id"]
        suggestion=dict(self.labels,set="",dice=[dict(self.labels["dice"][0],die_id="blue")])
        response=dict(id=card["id"],labels=suggestion,notes="",complete=True,agent="fixture",run_id="same")
        save_json(job/"draft.json",response)
        save_json(job/"check.json",response)
        card,=[c for c in refresh(self.root) if c["session"]=="map"]
        self.assertEqual(card["labels"]["dice"][0]["die_id"],"")
        self.assertEqual(card["stage"],"check")
        approve(self.root,[dict(id=card["id"],labels=card["labels"])])
        decision=read_json(job/"approved.json")
        self.assertNotEqual(decision["review_route"],"paired")
        self.assertTrue((job/"evidence"/(decision["evidence"]["draft"]+".json")).is_file())
        save_json(job/"draft.json",dict(response,agent="changed"))
        with self.assertRaisesRegex(ValueError,"evidence changed"):
            refresh(self.root)

    def test_hold_prevents_automatic_reservation(self):
        self.capture()
        card,=[c for c in refresh(self.root) if c["session"]=="map"]
        approve(self.root,[dict(id=card["id"],revision=None,hold=True)])
        with self.assertRaisesRegex(ValueError,"separate sessions"):
            cohorts.current_training(self.root)
        self.assertEqual(cohorts.assignments(self.root)["comparison_sessions"],[])
        self.assertIn("held",[c["status"] for c in refresh(self.root)])

    def test_recheck_needs_a_fresh_vote(self):
        self.capture()
        benchmarks.prepare(self.root,"comparison")
        self.decision()
        seal=benchmarks.seal(self.root,"comparison",self.runner)
        key=read_json(seal)["frames"][0]["verification_id"]
        benchmarks.reopen(self.root,"comparison",key)
        with self.assertRaisesRegex(ValueError,"Stale"):
            self.decision()
        path=benchmarks.first_views(self.root,"comparison")[0][key][-1]
        self.decision(revision=benchmarks.revision(path))
        self.assertNotEqual(seal,benchmarks.seal(self.root,"comparison",self.runner))
        self.assertTrue(seal.exists())

    def test_full_pass_at_different_scales(self):
        for n in (1,100,1000,10000):
            items=[dict(real=i%3!=0,group=[i%6],weight=4 if i%7==0 else 1,shift=i%2==0) for i in range(n)]
            order=schedule(items,32,[7,1])
            draws=Counter(order)
            self.assertTrue(all(draws[i,False]>=1 for i in range(n)))
            self.assertFalse(any(i%2 for i,s in order if s))
            self.assertEqual(len(order)%32,0)
            self.assertEqual(order,schedule(items,32,[7,1]))
            self.assertEqual(len(order),len(schedule(items,32,[7,1],False)))
        self.assertGreater(score(Counter(exact=2)),score(Counter(exact=3,wrong_roll=1)))


if __name__=="__main__":
    unittest.main()
