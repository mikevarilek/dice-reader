"""Exercise one-session review, role persistence and validation on disposable captures."""
import unittest
from unittest.mock import patch
import trial_lineage
from pathlib import Path
from tempfile import TemporaryDirectory
from PIL import Image
from review_jobs import save_json
from review_captures import read_json
from test_review_captures import sample
from capture_loop import refresh
from prepare_captures import export_training_examples
from review_decisions import approve
from capture_policy import active_references,registry
from roll_pool import prepare, process, selected
import benchmarks


class Pool(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)/"library"
        prepare(self.root)
        self.runner=self.root/"mock"
        self.runner.write_bytes(b"fixture")

    def take(self,n,roll=None,pixels=None,empty=False):
        folder=self.root/"incoming/session-a"/str(n)
        folder.mkdir(parents=True)
        p,a=sample(str(n),str(roll if roll is not None else n),n,**(
            dict(truth=[],reads=[],total=None) if empty else {}))
        save_json(folder/"prediction.json",dict(p,collection="pool"))
        save_json(folder/"annotation.json",dict(a,set="",confirmed_as_shown=True))
        Image.new("RGB",(160,80),(pixels if pixels is not None else n,0,0)).save(folder/"frame.png")
        return folder

    def answer(self,card,text="3",stage="draft",run=None):
        labels=dict(set="",dice=[dict(type="d6",box=[8,8,30,30],mark=[14,14,10,12],
                    text=text,die_id="")] if text else [],no_die=[])
        save_json(self.root/"review"/card["id"]/(stage+".json"),dict(id=card["id"],agent="fixture",
            run_id=run or stage,labels=labels,complete=True,notes=""))

    def accept(self):
        for c in refresh(self.root):
            if c["status"] in ("approved","held"):continue
            for stage in ["draft","check"]:
                self.answer(c,"3" if c["labels"]["dice"] else None,stage)
        return process(self.root)

    def test_verification_reads_one_inventory_and_leaves_pending_photos_alone(self):
        self.take(1)
        self.take(2)
        records = selected(self.root, self.accept(), "training")
        frames = trial_lineage.approved_frames(records)
        self.assertEqual(len(frames), 1)
        approvals = trial_lineage.approval_revisions(frames)
        source = dict(approvals=approvals, matched=[], backgrounds=[])
        trial = dict(source, ancestors=[source] * 4, candidate={}, checkpoints={},
                     training_manifest_sha256=trial_lineage.digest(self.runner), skip_corrupt=False)
        models = self.root.parent / "models"
        models.mkdir()
        save_json(models / "trial.json", trial)

        self.take(3)
        pending = next(card for card in refresh(self.root) if card["frame"] == "3")
        for stage in ("draft", "check"):
            self.answer(pending, stage=stage)
        self.take(4)  # Has no review task yet.

        def inventory():
            return {p.relative_to(self.root): (p.stat().st_mtime_ns, p.read_bytes() if p.is_file() else None)
                    for p in self.root.rglob("*")}

        before = inventory()
        with patch.object(trial_lineage, "model_hashes", return_value={}), \
                patch.object(trial_lineage, "approved_frames", wraps=trial_lineage.approved_frames) as scan:
            self.assertEqual(trial_lineage.verify_trial(self.root, models, self.runner), trial)
            self.assertEqual(scan.call_count, 1)
            from capture_loop import main
            with patch("capture_loop.DATA", self.root), patch("sys.argv", ["capture_loop.py", "verify"]):
                main()
            self.assertEqual(inventory(), before)
            trial["ancestors"][-1] = dict(source, approvals={frames[0]["job"]: "withdrawn"})
            save_json(models / "trial.json", trial)
            with self.assertRaisesRegex(ValueError, "changed or been withdrawn"):
                trial_lineage.verify_trial(self.root, models, self.runner)
            self.assertEqual(scan.call_count, 2)
            self.assertEqual(inventory(), before)

        self.assertTrue(process(self.root)[pending["id"]].decision["automatic"])

    def test_snapshot_never_initializes_missing_policy(self):
        from cohorts import training_snapshot
        self.take(1)
        with self.assertRaisesRegex(ValueError, "splits.json"):
            training_snapshot(self.root)
        self.assertFalse((self.root / "splits.json").exists())
        self.assertFalse((self.root / "review").exists())

    def test_sharing_session_set_and_artwork(self):
        for i in range(20):
            self.take(i,empty=i==0)
        process(self.root)
        for c in refresh(self.root):
            self.assertIn("processing/",c["image"])
        rows=self.accept()
        roles=registry(self.root)["rolls"]
        self.assertEqual(len(selected(self.root,rows,"validation")),3)
        self.assertEqual(len(list(active_references(self.root))),17)
        for folder,p,a,job,d in rows.values():
            self.assertFalse(d["annotation"]["human_approved"])
            self.assertTrue((job/read_json(job/"task.json")["image"]).samefile(folder/"frame.png"))
        cards=refresh(self.root)
        approve(self.root,[dict(id=c["id"],revision=c["revision"],labels=dict(c["labels"],set="jade",surface="oak",artwork="dragon")) for c in cards])
        process(self.root)
        seal=benchmarks.seal(self.root,"comparison",self.runner)
        cache=self.root/"cache"
        export_training_examples(self.root,cache)
        batch=benchmarks.load(self.root,seal,"comparison",self.runner,cache/"assisted.json")
        self.assertEqual(len(batch["frames"]),3)
        bad=batch["frames"][0]
        save_json(cache/"assisted.json",[dict(bad,image_sha256="different")])
        with self.assertRaisesRegex(ValueError,"Training overlap"):
            benchmarks.load(self.root,seal,"comparison",self.runner,cache/"assisted.json")
        self.take(21)
        self.accept()
        self.assertTrue(roles.items()<=registry(self.root)["rolls"].items())

    def test_import_is_repeatable_after_moving_and_one_review_can_pass(self):
        from review_jobs import import_legacy
        from capture_policy import fingerprint
        legacy=self.root.parent/"legacy"
        old=legacy/"session-a"
        old.mkdir(parents=True)
        n=1
        while True:
            folder=self.take(n)
            if int(fingerprint(folder)[:20],16)%10:
                break
            n+=1
        for f in list(folder.parent.iterdir()):
            f.rename(old/f.name)
        import_legacy(self.root,legacy)
        process(self.root)
        item=next(c for c in refresh(self.root) if c["frame"]==str(n))
        self.answer(item)
        record=process(self.root)[item["id"]]
        self.assertTrue(record[4]["automatic"])
        self.assertEqual(import_legacy(self.root,legacy)["already copied"],n)

    def test_duplicate_and_held_retry(self):
        self.take(1)
        c,=refresh(self.root)
        approve(self.root,[dict(id=c["id"],revision=None,hold=True)])
        process(self.root)
        self.take(2,roll=1)
        self.take(3,pixels=1)
        process(self.root)
        self.assertTrue((self.root/"excluded/session-a/3/frame.png").exists())
        rows=self.accept()
        self.assertEqual(len(rows),1)
        self.assertEqual(len(list(active_references(self.root))),1)
        self.assertEqual(len(list((self.root/"dataset/training").glob("*/*/frame.png"))),2)

    def test_missed_die_and_human_override(self):
        folder=self.take(1)
        (folder/"editing").touch()
        self.assertFalse(process(self.root))
        (folder/"editing").unlink()
        c,=refresh(self.root)
        for stage in ("draft","check"):
            self.answer(c,stage=stage)
            path=self.root/"review"/c["id"]/(stage+".json")
            answer=read_json(path)
            answer["labels"]["dice"].append(dict(type="d8",text="4",box=[60,8,30,30],
                                                 mark=[66,14,10,12],die_id=""))
            save_json(path,answer)
            rows=process(self.root)
            if stage=="draft":
                self.assertFalse(rows[c["id"]][4])
        decision=rows[c["id"]][4]
        self.assertTrue(decision["automatic"])
        self.assertEqual(len(decision["annotation"]["dice"]),2)
        c,=refresh(self.root)
        approve(self.root,[dict(id=c["id"],revision=c["revision"],labels=c["labels"])])
        row=process(self.root)[c["id"]]
        self.assertTrue(row[4]["annotation"]["human_approved"])
        self.assertTrue((row[0]/"review.json").exists())
        self.assertEqual(len(read_json(row[0]/"annotation.json")["dice"]),1)

    def test_named_automatic_training_reference_only(self):
        import sys
        from unittest.mock import patch
        renderer=Path(__file__).resolve().parents[2]/"blender-dice/renderer"
        with patch.object(sys,"path",[str(renderer),*sys.path]):
            from fit_photo import approved_source
        for i in range(2):
            raw=self.take(i)/"annotation.json"
            a=read_json(raw)
            a["dice"][0]["die_id"]="blue"
            save_json(raw,dict(a,set="jade"))
        rows=self.accept()
        folder=next(iter(selected(self.root,rows,"training").values()))[0]
        held=next(iter(selected(self.root,rows,"validation").values()))[0]
        photo,source=approved_source(folder,1,root=self.root)
        self.assertEqual((photo[0],source["die_id"]),(folder/"frame.png","blue"))
        with self.assertRaises(ValueError):
            approved_source(held,1,root=self.root)

    def test_conflict_and_invalid_second(self):
        self.take(1)
        c,=refresh(self.root)
        self.answer(c,"5")
        self.answer(c,"5","check")
        self.assertFalse(next(iter(process(self.root).values()))[4])
        self.assertTrue((self.root/"needs-review/session-a/1/frame.png").exists())
        self.answer(c)
        self.answer(c,"3","check",run="draft")
        self.assertFalse(next(iter(process(self.root).values()))[4])

if __name__=="__main__":
    unittest.main()
