"""Only generated images. No tests touch personal captures or the installed models."""
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np
from PIL import Image

from capture_loop import refresh
from prepare_captures import export_training_examples
from review_decisions import approve
from review_jobs import import_legacy, save_json
from review_captures import read_json
from prepare_captures import collect
from review_labels import annotation
from test_review_captures import sample, die, read


class Loop(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.data = self.root/"local-data"
        self.legacy = self.root/"old"
        self.labels = dict(set="jade", dice=[dict(type="d6", text="3", box=[8,8,30,30],
                           mark=[14,14,10,12], die_id="mint")], no_die=[[70,8,30,30]])

    def capture(self, frame="frame", roll="r1", time=10, labeled=True, color="navy", demo=False):
        p,a = sample(frame,roll,time,truth=[die(suggested=True)],reads=[read(),read(70)])
        a.update(set="jade", lighting="daylight")
        if demo:
            p.update(synthetic=True, camera=None)
            a.update(synthetic=True)
        folder = self.legacy/p["session"]/frame
        folder.mkdir(parents=True)
        Image.new("RGB", (160,80), color).save(folder/"frame.png")
        save_json(folder/"prediction.json",p)
        if labeled:
            save_json(folder/"annotation.json",a)
        return folder

    def queue(self):
        import_legacy(self.data, self.legacy)
        return refresh(self.data)

    def test_restore_old_policy_still_respects_embedded_group_and_mixed_sets(self):
        first = self.capture("earlier",color="black")
        old = first/"annotation.json"
        save_json(old,dict(read_json(old),set="copper"))
        path = self.capture("held","separate",labeled=False)/"prediction.json"
        held = self.legacy/"session-held"/path.parent.name
        held.parent.mkdir()
        path.parent.rename(held)
        path = held/path.name
        save_json(path,dict(read_json(path),session="session-held",collection="reserved",
                            set="jade",session_sets=["jade","copper"]))
        self.assertEqual(self.queue(),[])
        self.assertEqual(collect(self.data/"captures",["session-a"],[])[0],[])
        self.assertEqual(collect(self.data/"captures",["session-held"],[])[0],[])

    def test_skips_need_explicit_completion_in_review(self):
        folder = self.capture()
        path = folder/"annotation.json"
        skipped = [[70,8,30,30]]
        save_json(path,dict(read_json(path),complete=False,skipped_boxes=skipped,no_die_boxes=[]))
        row, = self.queue()
        self.assertEqual(row["skipped_boxes"],skipped)
        self.assertIn("skipped", " ".join(row["reasons"]))
        for no_die in (True, False):
            rows,counts = collect(self.data/"captures",["session-a"],[],no_die=no_die)
            self.assertFalse(rows)
            self.assertEqual(counts["incomplete labels"],1)
        with self.assertRaisesRegex(ValueError,"skipped"):
            approve(self.data,[dict(id=row["id"],labels=self.labels)])
        approve(self.data,[dict(id=row["id"],labels=dict(self.labels,reviewed_skips=True))])
        self.assertEqual(refresh(self.data)[0]["status"],"approved")
        self.assertFalse(read_json(path)["complete"])

    def test_captured_id_survives_reordered_agent_boxes(self):
        path = self.capture()/"annotation.json"
        a=read_json(path)
        a["dice"]=[dict(a["dice"][0],die_id="mint"),die(70,die_id="cobalt",set="sea")]
        save_json(path,a)
        row,=self.queue()
        self.assertEqual(row["labels"]["dice"][0]["die_id"],"mint")
        draft = dict(self.labels,dice=[dict(self.labels["dice"][0],box=[70,8,30,30],
                     mark=[74,14,10,12],die_id=""),dict(self.labels["dice"][0],die_id="")],no_die=[])
        save_json(self.data/"review"/row["id"]/"draft.json",
                  dict(id=row["id"],labels=draft,complete=True,agent="a",notes=""))
        updated,=refresh(self.data)
        self.assertEqual([(d.get("set"),d["die_id"]) for d in updated["labels"]["dice"]],
                         [("sea","cobalt"),(None,"mint")])

    def test_copy_once_deduplicate_and_protect_original(self):
        self.capture("a",time=1)
        self.capture("b",time=20)
        self.capture("c",time=30,labeled=False)
        self.capture("demo","demo",demo=True)
        rows = self.queue()
        self.assertEqual([r["frame"] for r in rows],["b"])
        self.assertEqual(import_legacy(self.data,self.legacy)["already copied"],4)
        original = self.legacy/"session-a/b/annotation.json"
        copied = self.data/"captures/session-a/b/annotation.json"
        self.assertEqual(original.read_bytes(),copied.read_bytes())
        original.write_text("{}")
        with self.assertRaisesRegex(ValueError,"Different snapshot"):
            import_legacy(self.data, self.legacy)
        self.assertIn("lighting",read_json(copied))

    def test_camera_angles_follow_reviewed_boxes_through_export(self):
        folder = self.capture(labeled=False)
        prediction = read_json(folder/"prediction.json")
        lens = dict(source="driver_frame",focal_length_px=[160,160],principal_point_px=[160,80],
                    horizontal_fov_deg=90, vertical_fov_deg=53.13010235415598,diagonal_fov_deg=96.37937020844281)
        prediction.update(camera_lens=lens,sensor_wh=[320,160],tray_xywh=[100,57,160,80])
        for item in prediction["predictions"]:
            item["view_angle_deg"] = math.degrees(math.atan(abs(item["box"][0]+15-60)/160))
        save_json(folder/"prediction.json",prediction)
        row, = self.queue()
        moved = dict(self.labels["dice"][0],box=[45,8,30,30],mark=[51,14,10,12])
        approve(self.data,[dict(id=row["id"],labels=dict(self.labels,dice=[moved],no_die=[]))])
        decision = read_json(self.data/"review"/row["id"]/"approved.json")
        self.assertEqual(decision["annotation"]["dice"][0]["view_angle_deg"],0)
        self.assertGreater(prediction["predictions"][0]["view_angle_deg"],10)
        export_training_examples(self.data,self.root/"packed")
        entry, = json.loads((self.root/"packed/assisted.json").read_text(encoding="utf8"))
        self.assertEqual(entry["camera_lens"],lens)
        self.assertEqual(entry["tray_xywh"],prediction["tray_xywh"])
        self.assertEqual(entry["dice"][0]["view_angle_deg"],0)
        prediction["predictions"][0]["view_angle_deg"]=0
        save_json(self.data/"captures/session-a/frame/prediction.json",prediction)
        with self.assertRaisesRegex(ValueError,"viewing angle"):
            refresh(self.data)
        self.assertEqual(refresh(self.data,skip_corrupt=True),[])

    def test_missing_lens_preserves_unknown_angle_and_legacy_approvals(self):
        p,_=sample()
        legacy=annotation(p,self.labels,approved=True)
        self.assertNotIn("view_angle_deg",legacy["dice"][0])
        p.update(camera_lens=None)
        self.assertIsNone(annotation(p,self.labels,approved=True)["dice"][0]["view_angle_deg"])
        p.update(camera_lens=dict(source="measured",focal_length_px=[0,1],principal_point_px=[1,1]))
        with self.assertRaisesRegex(ValueError,"intrinsics"):
            annotation(p,self.labels,approved=True)

    def test_blind_task_review_and_approval(self):
        self.capture(labeled=False)
        row, = self.queue()
        job = self.data/"review"/row["id"]
        self.assertTrue((job/"overview.jpg").exists())
        task = read_json(job/"task.json")
        self.assertNotIn("Guess",json.dumps(task))
        self.assertEqual(row["stage"],"draft")
        data = dict(id=row["id"], labels=self.labels, complete=True, agent="first", notes="</script>")
        save_json(job/"draft.json",data)
        row, = refresh(self.data)
        self.assertEqual(row["stage"],"check")
        self.assertIn(r"\u003c/script>",(self.data/"index.html").read_text(encoding="utf8"))
        save_json(job/"check.json",dict(data,agent="second"))
        self.assertEqual(refresh(self.data)[0]["stage"],"human")
        with self.assertRaisesRegex(ValueError,"No approved"):
            export_training_examples(self.data,self.root/"unapproved")
        approve(self.data,[data])
        approve(self.data,[data])
        self.assertEqual(refresh(self.data)[0]["status"],"approved")
        self.assertFalse((self.data/"captures/session-a/frame/annotation.json").exists())
        stats = read_json(self.data/"review/agent-stats.json")
        self.assertEqual(stats["draft / first"]["approved_comparisons"],1)
        self.assertEqual(stats["check / second"]["rolls_with_differences"],0)
        export_training_examples(self.data,self.root/"out")
        for kind,target in [("photos",[2,3]), ("no-die",[0,21])]:
            self.assertEqual(np.load(self.root/"out"/kind/"targets.npy")[0,:2].tolist(),target)
            for view in ("rgb","rgb-1080p","rgb-1440p"):
                self.assertEqual(np.load(self.root/"out"/kind/(view+".npy")).shape,(1,320,320,3))
        self.assertTrue(json.loads((self.root/"out/assisted.json").read_text())[0]["assisted"])
        with self.assertRaises(FileExistsError):
            export_training_examples(self.data,self.root/"out")

    def test_group_same_physical_die_and_filter_holdout(self):
        self.capture()
        self.capture("two","r2",color="black")
        rows = self.queue()
        decisions = [dict(id=r["id"],labels=self.labels) for r in rows]
        approve(self.data,decisions)
        refresh(self.data)
        views = read_json(self.data/"dice/index.json")["approved/jade/d6/mint"]
        self.assertEqual(len(views),2)
        self.assertEqual(views[0]["mark"],[9,9,10,12])
        self.assertEqual(views[0]["fit_args"][0],"--photo")
        self.assertTrue((self.data/views[0]["image"]).is_file())
        save_json(self.data/"splits.json",dict(reserved_sessions=[],reserved_sets=[" JADE "]))
        self.assertEqual(refresh(self.data),[])
        self.assertEqual(read_json(self.data/"dice/index.json"),{})
        with self.assertRaises(ValueError):
            export_training_examples(self.data,self.root/"held")

    def test_session_reservation_and_changed_file_invalidate_task(self):
        self.capture()
        row, = self.queue()
        data = [dict(id=row["id"],labels=self.labels)]
        save_json(self.data/"splits.json",dict(reserved_sessions=["session-a"],reserved_sets=[]))
        with self.assertRaises(ValueError):
            approve(self.data,data)
        with self.assertRaisesRegex(ValueError,"Reserved session"):
            collect(self.data/"captures",["session-a"],[])
        save_json(self.data/"splits.json",dict(reserved_sessions=[],reserved_sets=[]))
        Image.new("RGB",(160,80),"red").save(self.data/row["image"])
        with self.assertRaisesRegex(ValueError,"stale"):
            approve(self.data,data)

    def test_decline_bad_ids_geometry_and_stale_responses(self):
        self.capture()
        row, = self.queue()
        job = self.data/"review"/row["id"]
        save_json(job/"draft.json",dict(id="old",labels=self.labels,complete=True,agent="a",notes=""))
        self.assertIn("Invalid draft",refresh(self.data)[0]["reasons"][0])
        die1 = self.labels["dice"][0]
        for patch in (dict(set="../x"),dict(set="aux"),dict(no_die=[[37,7,30,30]]),
                      dict(dice=[dict(die1,mark=None)]),dict(dice=[dict(die1,mark=[8,1,9,8])]),
                      dict(dice=[dict(die1,text="7")]),dict(dice=[dict(die1,die_id="..")])):
            with self.assertRaises(ValueError):
                approve(self.data,[dict(id=row["id"], labels=dict(self.labels,**patch))])
        self.assertFalse((job/"approved.json").exists())

    def test_duplicate_of_reserved_input_excluded(self):
        self.capture()
        other = self.capture("different-id","r2")
        label = read_json(other/"annotation.json")
        save_json(other/"annotation.json",dict(label,set="held"))
        self.data.mkdir()
        save_json(self.data/"splits.json",dict(reserved_sessions=[],reserved_sets=["held"]))
        self.assertEqual(self.queue(),[])

    def test_d10_zero_and_empty_negative_only(self):
        self.capture()
        row, = self.queue()
        p = read_json((self.data/row["image"]).with_name("prediction.json"))
        d = dict(self.labels["dice"][0],type="d10",text="0")
        a = annotation(p,dict(self.labels,dice=[d]),approved=True)
        self.assertEqual(a["dice"][0]["value"],10)
        approve(self.data,[dict(id=row["id"],labels=dict(self.labels,dice=[]))])
        export_training_examples(self.data,self.root/"negative")
        self.assertTrue((self.root/"negative/no-die/targets.npy").exists())
        self.assertFalse((self.root/"negative/photos").exists())


if __name__ == "__main__":
    unittest.main()
