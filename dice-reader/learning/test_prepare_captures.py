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
from webcam_profiles import MIX, geometry, scale_for, simulate


class Preparation(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)

    def save(self,frame,labels,roll="roll",name="Group A",camera="fixture",synthetic=False,shade=0,rejected=None,time=100):
        p,a=sample(frame=frame,roll=roll,truth=labels,time=time)
        if rejected is not None:
            a["no_die_boxes"]=rejected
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

    def test_camera_profile_alignment(self):
        # A tray crop from a 4K sensor is only half its width at 1080p.
        self.save("a",[die(mark_xywh=[11,11,14,14])])
        folder=self.root/"session-a/a"
        p=folder/"prediction.json"
        meta=dict(json.loads(p.read_text(encoding="utf-8-sig")),sensor_wh=[3840,2160],
                  tray_xywh=[256,144,160,80])
        p.write_text(json.dumps(meta))
        frame=folder/"frame.png"
        pixels=np.zeros((80,160,3),np.uint8)
        pixels[11:25,11:25]=245
        Image.fromarray(pixels).save(frame)
        original=frame.read_bytes()
        rows,_=self.gather()
        out=self.root/"profiles"
        write(out,rows)
        self.assertEqual(frame.read_bytes(),original)
        index=json.loads((out/"index.json").read_text())
        self.assertEqual(index["rolls"],["session-a/roll"])
        self.assertEqual(index["webcam"]["mix"],{"1080p":.45,"1440p":.25,"native":.30})
        info=index["webcam"]["frames"]["session-a/roll"]
        self.assertEqual(info["1080p"]["size"],[80,40])
        self.assertEqual(info["1440p"]["size"],[107,53])
        data=Dice(out,"development",True,"all")
        for key,view in data.views.items():
            self.assertEqual(view.shape,(1,320,320,3))
            y,x=np.where(view[0,:,:,0]>120)
            np.testing.assert_allclose([x.mean()+.5,y.mean()+.5],data.y[0,5:7],atol=3)
            if key!="native":
                self.assertFalse(np.array_equal(view,data.images))
        # Two exports of a roll must receive identical camera conditions.
        args=Image.fromarray(pixels), geometry(meta), "session-a/roll","1080p"
        np.testing.assert_array_equal(simulate(*args)[0],simulate(*args)[0])
        self.assertEqual(scale_for((2160,3840,0,0),"1080p"),.5)
        self.assertEqual(scale_for((1280,720,0,0),"1440p"),1.)
        with self.assertRaisesRegex(ValueError,"tray_xywh"):
            geometry(dict(meta,tray_xywh=[3800,0,160,80]))

    def test_sampling_uses_all_profiles_and_evaluation_stays_native(self):
        data=Dice.__new__(Dice)
        data.views={k:np.full((2,3,3,3),i+1,dtype=np.uint8) for i,k in enumerate(MIX)}
        data.images=data.views["native"]
        n=10000
        ids=np.arange(n)%2
        mid=np.full((n,1),1.5,dtype="f")
        samples=data.pixels(ids,np.random.default_rng(313),mid,mid)
        _,freq=np.unique(samples[:,0,0],return_counts=True)
        np.testing.assert_allclose(freq/n,[.45,.25,.30],atol=.015)
        self.assertTrue((data.pixels(ids,None,mid,mid)==3).all())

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

    def test_reviewed_negative_patches(self):
        suggested=dict(box_xywh=[9,8,30,30],suggested=True,proposal_xywh=[8,8,30,30])
        manual=dict(box_xywh=[90,8,30,30],suggested=False)
        self.save("a",[],rejected=[suggested])
        self.save("b",[die(mark_xywh=[12,12,8,8])],roll="mixed",shade=5,rejected=[manual])
        self.save("c",[],roll="skip",rejected=[])
        self.save("d",[],roll="demo",rejected=[suggested],synthetic=True,camera=None)
        self.save("e",[],roll="held",rejected=[manual],name="reserve")
        self.save("f",[die(x=32)],roll="touch",rejected=[suggested])
        rows,skips=collect(self.root,["session-a"],["reserve"],no_die=True)
        self.assertEqual({r["frame_id"] for r in rows},{"a","b"})
        self.assertEqual(skips["no-die box intersects a die"],1)
        self.assertEqual(len(self.gather()[0]),1)
        out=self.root/"negative"
        write(out,rows)
        data=Dice(out,"negative",True)
        self.assertEqual(data.y[:,:2].tolist(),[[0,21],[0,21]])
        x,y,coords=data.hard_examples(np.random.default_rng(4),4)
        self.assertTrue(np.isfinite(x).all() and not y.any() and not coords.any())
        sources=json.loads((out/"sources.json").read_text())
        self.assertEqual({s["no_die_boxes"][0]["suggested"] for s in sources},{False,True})

    def test_review_changes_class(self):
        label=dict(box_xywh=[8,8,30,30],suggested=False)
        d=die(mark_xywh=[12,12,8,8])
        self.save("a",[],rejected=[label],time=200)
        self.save("b",[d],rejected=[],time=100)
        self.assertFalse(self.gather()[0])
        self.assertEqual(len(collect(self.root,["session-a"],[],no_die=True)[0]),1)
        self.save("c",[d],rejected=[],time=300)
        self.assertFalse(collect(self.root,["session-a"],[],no_die=True)[0])
        self.assertEqual(self.gather()[0][0]["frame_id"],"c")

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
