"""Fixtures for the bridge from desktop labels to real photo adaptation."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image
import numpy as np

from prepare_captures import collect,write
from test_review_captures import die,sample
from poly_data import Dice


class Preparation(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)

    def save(self,frame,labels,roll="roll",name="Group A",camera="fixture",synthetic=False,shade=0):
        p,a=sample(frame=frame,roll=roll,truth=labels)
        p["camera"]=camera
        p["synthetic"]=a["synthetic"]=synthetic
        a["set"]=name
        path=self.root/p["session"]/frame
        path.mkdir(parents=True)
        Image.new("RGB",(160,80),(shade,10,50)).save(path/"frame.png")
        (path/"annotation.json").write_text(json.dumps(a),encoding="utf8")
        (path/"prediction.json").write_text(json.dumps(p),encoding="utf-8-sig")

    def gather(self,exclude=()):
        return collect(self.root,["session-a"],exclude)

    def test_training_tokens_and_all_shapes(self):
        cases=[(4,3,24),(6,2,2),(8,8,8),(10,10,0),(12,11,11),(20,20,20)]
        for i,(sides,value,token) in enumerate(cases):
            d=die(n=sides,score=value,mark_xywh=[12,14,17,16])
            if token==0:
                d.update(text="0",convention="zero-ten")
            self.save(str(i),[d],roll=str(i),name="train" if i<3 else "Reserve",shade=i)
        rows,skips=self.gather()
        self.assertFalse(skips)
        out=self.root/"patches"
        write(out,rows)
        self.assertEqual(np.load(out/"targets.npy")[:,:2].tolist(),
                         [[i+1,case[2]] for i,case in enumerate(cases)])
        # Each fake prediction is a d6=3. None of the targets may come from it.
        model_input=Dice(out,"development",True,"reserve")
        self.assertEqual([g.tolist() for g in model_input.groups],[[0],[1],[2],[],[],[]])
        self.assertEqual(len(json.loads((out/"sources.json").read_text())),6)
        self.assertEqual(len(self.gather([" RESERVE "])[0]),3)
        with self.assertRaises(FileExistsError):
            write(out,rows)

    def test_only_explicit_human_scoring_regions(self):
        d=die(mark_xywh=[11,11,14,14])
        self.save("a",[d])
        self.save("b",[d,die(x=48,n=8,score=7,mark_xywh=[55,12,10,18])])
        self.save("c",[dict(d,suggested=True)],roll="suggested")
        self.save("d",[die(score=None)],roll="unreadable")
        self.save("e",[die()],roll="no-box")
        self.save("f",[d],camera=None,synthetic=True)
        self.save("g",[d],camera=None)
        self.save("h",[die(n=10,score=10,mark_xywh=[11,11,14,14])],roll="ten")
        rows,skipped=self.gather()
        self.assertEqual([r["frame_id"] for r in rows],["b"])
        self.assertEqual(sum(skipped.values()),7)
        self.assertEqual(skipped["unsupported printed ten"],1)
        self.assertEqual(skipped["not a camera view"],2)

    def test_snapshot_without_reader_decision(self):
        self.save("a",[die(mark_xywh=[10,10,12,12])])
        path=self.root/"session-a/a/prediction.json"
        prediction=json.loads(path.read_text(encoding="utf-8-sig"))
        prediction.update(predictions=None,decision=None,total=None,confirmed_frame=False)
        path.write_text(json.dumps(prediction))
        self.assertEqual(len(self.gather()[0]),1)
        from review_captures import audit
        groups, skipped = audit(self.root)
        self.assertFalse(groups)
        self.assertEqual(skipped["no saved decision"],1)

    def test_mislabeled_duplicate_and_unknown_session(self):
        self.save("a",[die(mark_xywh=[11,11,14,14])])
        self.save("b",[die(n=4,score=1,mark_xywh=[11,11,14,14])],roll="duplicate")
        with self.assertRaisesRegex(ValueError,"Same PNG"):
            self.gather()
        with self.assertRaises(ValueError):
            collect(self.root,[".."],[])


if __name__=="__main__":
    unittest.main()
