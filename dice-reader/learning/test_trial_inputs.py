"""Camera-derived training data stays in its source split, including fitted finishes."""
import json
from PIL import Image
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from review_decisions import load_reviews
from review_captures import read_json
from review_jobs import save_json
from test_capture_intake import fixture
from trial_inputs import batch_receipt, approved_frames, digest, matched_batches


class TrialInputs(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        repo=Path(temp.name).resolve()
        self.root=repo/"local-data"
        record=fixture(self.root)["candidates"][0]
        self.records,_=load_reviews(self.root)
        self.job=record["selection"][0]["job"]
        self.batch=repo/"render-review/datasets/example"
        self.batch.mkdir(parents=True)
        self.profile=repo/"profile.json"
        self.proof=self.root/"proofs/current"
        self.proof.mkdir(parents=True)
        self.pairs=[(self.profile,self.batch)]
        self.patch=patch("trial_inputs.REPO",repo)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        item=record["selection"][0]
        group=record["group"]
        _,name,typ,identity=group.split("/")
        source=dict(job=self.job,revision=item["revision"],position=item["position"],set=name,type=typ,die_id=identity)
        style=dict(capture_sources=[source])
        save_json(self.profile,style)
        save_json(self.batch/"settings.json",dict(seed=100,poses=1,trays=1,rigs=["mat"],sides=[6],
                                             photo_style=style,split="train"))
        die=dict(style="photo",dice_type="d6",mask_id=1)
        base=dict(mask="mask.png",source="synthetic",split="train")
        pixels=[]
        for key,n in [("labels",6),("scenes",2)]:
            with (self.batch/(key+".jsonl")).open("w") as f:
                for i in range(n):
                    filename=f"{key}-{i}.png"
                    row=dict(die,value=i+1)
                    entry=row if key=="labels" else dict(dice=[row] if i else [])
                    if entry.get("dice")!=[]:
                        pixels.append(dict(file=filename,mask_id=1,value=i+1,sides=6,iou=1))
                    print(json.dumps(dict(base,file=filename,**entry)),file=f)
        save_json(self.batch/"pixels.json",pixels)
        for path in [p["file"] for p in pixels]+["mask.png","scenes-0.png"]:
            Image.new("RGB",(12,12),(len(path),ord(path[-5]),0)).save(self.batch/path)
        for suffix in ("json","npz"):
            (self.batch/("audit."+suffix)).write_bytes(b"fixture")
        batch_receipt.mesh(self.batch,self.batch/"audit",batch_receipt.inputs(self.batch))
        batch_receipt.pixels(self.batch,batch_receipt.snapshot(self.batch))
        sheet=self.proof/"sheet.png"
        sheet.write_bytes(b"fixture")
        task=dict(source=self.job,revision=item["revision"],position=item["position"],sheet=sheet.name,sha256=digest(sheet))
        save_json(self.proof/"tasks.json",dict(group=group,tasks=[task],profile_sha256=digest(self.profile)))
        save_json(self.proof/"review.json",dict(reviews=[dict(verdict="close")]))
        save_json(self.proof/"verified.json",dict(tasks=digest(self.proof/"tasks.json"),
                  feedback=digest(self.proof/"review.json"),status="Reviewed close"))
        for page in ("index","review"):
            (self.proof/(page+".html")).touch()

    def test_only_training_approvals_and_current_proofs(self):
        self.assertEqual(len(approved_frames(self.records)),4)
        batches=matched_batches(self.root,self.records,self.pairs)
        self.assertEqual(batches[0]["sources"][0]["job"],self.job)
        held=self.records.copy()
        held.pop(self.job)
        with self.assertRaisesRegex(ValueError,"held-out"):
            matched_batches(self.root,held,self.pairs)
        (self.proof/"sheet.png").write_bytes(b"different")
        with self.assertRaisesRegex(ValueError,"proof"):
            matched_batches(self.root,self.records,self.pairs)

    def test_changed_inputs_stop_training(self):
        with self.assertRaisesRegex(ValueError,"fresh"):
            matched_batches(self.root,self.records,self.pairs*2)
        settings=self.batch/"settings.json"
        save_json(settings,dict(read_json(settings),split="dev"))
        with self.assertRaisesRegex(ValueError,"training crops"):
            matched_batches(self.root,self.records,self.pairs)
        (self.records[self.job][0]/"frame.png").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError,"changed"):
            approved_frames(self.records)

    def test_exchanged_rgb_after_validation(self):
        a,b=[self.batch/f"labels-{i}.png" for i in (0,1)]
        left,right=a.read_bytes(),b.read_bytes()
        a.write_bytes(right)
        b.write_bytes(left)
        with self.assertRaisesRegex(ValueError,"rendered inputs changed"):
            matched_batches(self.root,self.records,self.pairs)

    def test_conflicting_proof_blocks_the_profile(self):
        import shutil
        second=self.proof.parent/"conflicting"
        shutil.copytree(self.proof,second)
        save_json(second/"verified.json",dict(read_json(second/"verified.json"),status="Revise"))
        with self.assertRaisesRegex(ValueError,"Conflicting"):
            matched_batches(self.root,self.records,self.pairs)

    def test_incomplete_pixel_audit(self):
        save_json(self.batch/"pixels.json",[])
        with self.assertRaisesRegex(ValueError,"Pixel audit"):
            matched_batches(self.root,self.records,self.pairs)


if __name__=="__main__":
    unittest.main()
