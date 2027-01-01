"""Paired replay selection and scoring using temporary fixtures only."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compare_capture as replay
from model_files import MODELS
import trial_changes
import compare_webcams
from review_jobs import save_json
from review_captures import read_json
from trial_split import plan
from prepare_captures import export_training_examples
from review_decisions import approve, load_reviews
from test_review_captures import sample, die, read


def result(predictions, total=None, latency=3):
    return dict(latency_ms=latency,predictions=predictions,total=total,
                decision="Check dice" if total is None else f"Total   {total}")


class CompareCapture(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.manifest = self.root/"assisted.json"
        self.output = self.root/"results"
        self.runner = self.root/"runner.exe"
        self.runner.write_bytes(b"mock")
        self.rules = dict(comparison_sessions=["session-a"], comparison_sets=["sample"],
                          reserved_sessions=["final"], reserved_sets=["reserved"])
        self.training = dict(schema=2, session="train", set="train", id="training", image_sha256="4"*64)
        self.configure()

    def test_comparison_requires_the_detector_and_records_its_hash(self):
        for name in MODELS:
            (self.root/name).write_bytes(b"model")
        with self.assertRaises(FileNotFoundError):
            replay.model_hashes(self.root)
        path = self.root/"locator.onnx"
        path.write_bytes(b"detector")
        hashes = replay.model_hashes(self.root)
        self.assertEqual(hashes[path.name], replay.digest(path))
        self.assertEqual(len(hashes), len(MODELS)+1)

    def configure(self):
        save_json(self.root/"splits.json",self.rules)
        save_json(self.manifest,[self.training])

    def frame(self, labeled=True, name="sample", color="red", **kwargs):
        p,a = sample(**kwargs)
        folder = self.root/"captures"/p["session"]/p["frame_id"]
        folder.mkdir(parents=True)
        Image.new("RGB",(160,80),color).save(folder/"frame.png")
        save_json(folder/"prediction.json",p)
        if labeled:
            save_json(folder/"annotation.json",dict(a,set=name))
        return folder

    def pooled(self, session, color, frame="first", time=100, name="", labeled=True):
        p,a = sample(frame=frame,time=time)
        p.update(session=session, collection="pool",set="")
        a.update(session=session,set=name)
        folder = self.root/"captures"/session/frame
        folder.mkdir(parents=True)
        Image.new("RGB",(160,80),color).save(folder/"frame.png")
        save_json(folder/"prediction.json",p)
        if labeled:
            save_json(folder/"annotation.json",a)
        return folder

    def approve_pool(self, names):
        records, _ = load_reviews(self.root)
        labels = [dict(id=key, labels=dict(set=names[p["session"]],no_die=[],
            dice=[dict(type="d6", text="3", box=[8,8,30,30], mark=[14,14,10,12],die_id="mint")]))
            for key, (_,p,_,_,_) in records.items()]
        approve(self.root, labels)

    def test_pooled_split_uses_review_for_identity_and_original_for_score(self):
        self.rules.update(comparison_sessions=[],comparison_sets=[])
        self.configure()
        for session, color in [("east","red"),("west","blue")]:
            self.pooled(session,color)
            self.pooled(session,color,"second",200)
        self.approve_pool(dict(east="copper",west="silver"))
        links = {}
        records,_ = load_reviews(self.root,links=links)
        train, held = plan(records,links,self.rules)
        self.assertEqual(len(train),1)
        self.assertEqual(held,plan(records,dict(reversed(list(links.items()))),self.rules)[1])
        self.assertEqual(plan(records,links,dict(self.rules,comparison_sessions=["a"],comparison_sets=["b"])),(records,None))
        cache = self.root/"cache"
        export_training_examples(self.root,cache,records=train)
        held["policy_sha256"]=replay.digest(self.root/"splits.json")
        save_json(cache/"comparison.json",held)
        rows, _ = replay.select(self.root,cache/"assisted.json")
        row, = rows
        self.assertEqual(row["frame_id"],"first")
        self.assertEqual(row["truth"]["set"],"")
        self.assertIn(row["set"], held["comparison_sets"])
        self.assertNotEqual(row["session"],next(iter(train.values()))[1]["session"])
        self.assertEqual(read_json(self.root/"splits.json"),self.rules)
        save_json(self.root/"splits.json",dict(self.rules,reserved_sets=[row["set"]]))
        with self.assertRaisesRegex(ValueError,"policy changed"):
            replay.select(self.root,cache/"assisted.json")

    def test_one_group_cannot_be_split_even_through_an_earlier_view(self):
        self.rules.update(comparison_sessions=[],comparison_sets=[])
        self.configure()
        self.pooled("east","red",name="silver")
        self.pooled("east","green","second",200)
        self.pooled("west","blue")
        self.pooled("extra","green")
        self.approve_pool(dict(east="copper",west="silver",extra="ruby"))
        links = {}
        records,_ = load_reviews(self.root,links=links)
        with self.assertRaisesRegex(ValueError,"separate sessions"):
            plan(records,links,self.rules)

    def test_unlabeled_first_frame_does_not_promote_a_retry(self):
        self.rules.update(comparison_sessions=[],comparison_sets=[])
        self.configure()
        self.pooled("fresh","red",labeled=False)
        self.pooled("fresh","blue","second",200)
        self.pooled("old","green")
        self.approve_pool(dict(fresh="copper",old="jade"))
        links = {}
        records,_ = load_reviews(self.root,links=links)
        _,held = plan(records,links,self.rules)
        self.assertEqual(held["comparison_sessions"],["old"])
        self.rules["training_sets"]=["jade"]
        with self.assertRaisesRegex(ValueError,"separate sessions"):
            plan(records,links,self.rules)

    def test_profile_replay_uses_sensor_size_for_both_views(self):
        folder = self.frame()
        p = read_json(folder/"prediction.json")
        p.update(sensor_wh=[3840,2160],tray_xywh=[500,600,160,80])
        save_json(folder/"prediction.json",p)
        Image.new("RGB",(160,80),"gray").save(folder/"empty.png")
        rows,_ = replay.select(self.root,self.manifest)
        row, = rows
        paths = replay.replay_input(folder,row,self.root,0,"1080p")
        for name in ("frame","empty"):
            with Image.open(paths[name]) as im:
                self.assertEqual(im.size,(80,40))
            self.assertEqual(replay.digest(folder/(name+".png")),row["hashes"][name+".png"])
        pair = {key:result([dict(read(),box=[4,4,15,15],evidence=dict(X=11,Y=10,Span=4))])
                for key in replay.ROLES}
        replay.restore_coordinates(row,pair)
        for key in replay.ROLES:
            pred, = pair[key]["predictions"]
            self.assertEqual(pred["box"],[8,8,30,30])
            self.assertEqual(pred["evidence"],dict(X=22,Y=20,Span=8))
        self.assertEqual(row["truth"]["dice"][0]["die_xywh"],[8,8,30,30])

    def test_first_frame_before_labels(self):
        self.frame(labeled=False)
        self.frame(time=101,frame="retry")
        self.frame(time=102,frame="new",roll="ii")
        self.frame(time=103,frame="other",roll="iii",name="reserved")
        # Invalid files elsewhere must remain outside this comparison.
        unrelated = self.root/"captures/final/unrelated"
        unrelated.mkdir(parents=True)
        (unrelated/"prediction.json").write_text("Invalid")
        rows,skips = replay.select(self.root,self.manifest)
        self.assertEqual([r["frame_id"] for r in rows],["new"])
        self.assertEqual(sum(skips.values()),3)

    def test_reserved_replay_keeps_development_separate_and_checks_duplicates(self):
        self.frame()
        path=self.pooled("final","black",name="reserved")
        rows,_=replay.select(self.root,self.manifest,reserved=True)
        self.assertEqual([r["session"] for r in rows],["final"])
        rows,_=replay.select(self.root,self.manifest)
        self.assertEqual([r["session"] for r in rows],["session-a"])
        Image.new("RGB",(160,80),"red").save(path/"frame.png")
        with self.assertRaisesRegex(ValueError,"overlaps"):
            replay.select(self.root,self.manifest,reserved=True)

    def test_final_replay_checks_frozen_trial_before_scoring(self):
        self.frame()
        self.pooled("final","black",name="reserved")
        frozen=dict(installed={"model":"old"},candidate={"model":"new"},
                    splits_sha256=replay.split_digest(self.root,self.manifest),
                    training_manifest_sha256=replay.digest(self.manifest))
        save_json(self.root/"trial.json",frozen)
        results=[dict(index=0,installed=result([]),candidate=result([read()],3))]
        with patch.object(replay,"RUNNER",self.runner), patch.object(replay,"replay",return_value=results) as run, \
                patch.object(replay,"model_hashes",side_effect=lambda path:frozen["installed" if path==replay.INSTALLED else "candidate"]):
            with self.assertRaisesRegex(ValueError,"sealed benchmark"):
                replay.compare(self.root,self.root,self.manifest,self.output,reserved=True)
            for key in ("candidate","installed","splits_sha256","training_manifest_sha256"):
                save_json(self.root/"trial.json",dict(frozen,**{key:"changed"}))
                with self.assertRaisesRegex(ValueError,"frozen trial"):
                    replay.compare(self.root,self.root,self.manifest,self.output/"changed",reserved=True)
            self.assertEqual(run.call_count,0)

    def test_incomplete_first_photo_cannot_be_replaced_by_retry(self):
        folder = self.frame()
        label = folder/"annotation.json"
        save_json(label, dict(read_json(label), complete=False, skipped_boxes=[[50,8,30,30]]))
        self.frame(time=101,frame="retry",color="gray")
        self.frame(time=102,frame="new",roll="ii",color="blue")
        other = self.frame(time=103,frame="train",roll="iii",color="green")/"prediction.json"
        save_json(other, dict(read_json(other), collection="training"))
        rows, skipped = replay.select(self.root, self.manifest)
        self.assertEqual([r["frame_id"] for r in rows], ["new"])
        self.assertEqual(skipped["incomplete first label"], 1)
        self.assertEqual(skipped["outside declared comparison group"], 1)

    def test_physical_camera_pairs(self):
        for name, size, color, stamp in (("basic",[1920,1080],"blue",1), ("pro",[3840,2160],"green",2)):
            path = self.frame(frame=name, roll=name, color=color, time=stamp)/"prediction.json"
            save_json(path, dict(read_json(path), sensor_wh=size, camera=name, camera_fps=15,
                                 tray_xywh=[0,0,160,80], collection="comparison"))
        rows, _ = replay.select(self.root, self.manifest)
        results = [dict(index=i, installed=result([read(score=n)],n), candidate=result([]))
                   for i,n in enumerate((4,3))]
        replay.summarize(rows, results)
        report = dict(provenance={}, frames=rows)
        pairs = [["session-a/basic","session-a/pro"]]
        data = compare_webcams.paired(report, pairs)
        self.assertEqual(data["physical_rolls"], 1)
        self.assertEqual(data["outcomes_1080p_then_4K"], {"Wrong roll / Exact":1})
        band = data["cameras"]["1080p"]["by_size"]["under_100"]
        self.assertEqual((band["wrong_value"], band["warning_size"]), (1, 1))
        self.assertEqual(len(data["missing_types"]), 5)
        with self.assertRaisesRegex(ValueError,"Repeated"):
            compare_webcams.paired(report, pairs*2)
        with self.assertRaisesRegex(ValueError,"native"):
            compare_webcams.paired(dict(report, provenance=dict(webcam_profile="1080p")), pairs)
        with self.assertRaisesRegex(ValueError,"sensor"):
            compare_webcams.paired(report, [pairs[0][::-1]])
        rows[0]["truth"]["dice"][0]["value"] = 2
        with self.assertRaisesRegex(ValueError,"scores"):
            compare_webcams.paired(report, pairs)
        rows[0]["truth"]["dice"][0] = die(score=None)
        compare_webcams.paired(report, pairs)

    def test_explicit_comparison_required_and_disjoint(self):
        for key,values in [("comparison_sets",[]),("comparison_sessions",[]),
                           ("reserved_sessions",["SESSION-A"]),("reserved_sets",[" Sample "])]:
            with self.subTest(key):
                save_json(self.root/"splits.json",dict(self.rules,**{key:values}))
                with self.assertRaises(ValueError):
                    replay.split(self.root,self.manifest)

    def test_skip_damage_preserves_first_view_selection(self):
        bad=self.frame()
        (bad/"annotation.json").write_text("{")
        self.frame(frame="retry",time=200,color="green")
        self.frame(frame="second",roll="ii",color="blue")
        with self.assertRaisesRegex(ValueError,"skip-corrupt"):
            replay.select(self.root,self.manifest)
        rows,skips=replay.select(self.root,self.manifest,skip_corrupt=True)
        self.assertEqual([r["frame_id"] for r in rows],["second"])
        self.assertEqual(skips["damaged record"],1)

    def test_training_overlap(self):
        folder = self.frame()
        for change in [dict(session="SESSION-A"),dict(set="Sample"),dict(dice=[dict(set="sample")]),
                       dict(image_sha256=replay.digest(folder/"frame.png"))]:
            save_json(self.manifest,[dict(self.training,**change)])
            with self.assertRaisesRegex(ValueError,"training"):
                replay.select(self.root,self.manifest)
        Image.new("RGB",(160,80),"blue").save(folder/"empty.png")
        save_json(self.manifest,[dict(self.training,image_sha256=replay.digest(folder/"empty.png"))])
        with self.assertRaisesRegex(ValueError,"training"):
            replay.select(self.root,self.manifest)

    def test_reject_duplicates_assisted_and_bad_reference(self):
        folder = self.frame()
        label = folder/"annotation.json"
        a = read_json(label)
        save_json(label,dict(a,assisted=True))
        with self.assertRaisesRegex(ValueError,"No eligible"):
            replay.select(self.root,self.manifest)
        save_json(label,a)
        other = self.frame(frame="two",roll="two")
        with self.assertRaisesRegex(ValueError,"Duplicate"):
            replay.select(self.root,self.manifest)
        Image.new("RGB",(160,80),"blue").save(other/"frame.png")
        Image.new("RGB",(80,80)).save(other/"empty.png")
        with self.assertRaisesRegex(ValueError,"dimensions"):
            replay.select(self.root,self.manifest)

    def test_errors_misses_withheld_and_false_totals(self):
        self.frame(truth=[die(),die(x=50)])
        self.frame(frame="ii",roll="ii",truth=[],color="green",time=200)
        self.frame(frame="iii",roll="iii",truth=[die(score=None)],color="blue",time=300)
        results = [
            dict(index=0,installed=result([read(score=4),read(110)],7),
                 candidate=result([read(),read(50,accepted=False)])),
            dict(index=1,installed=result([read()],3),candidate=result([])),
            dict(index=2,installed=result([read()],3),candidate=result([]))]
        with patch.object(replay,"RUNNER",self.runner), patch.object(replay,"model_hashes",return_value={}), \
                patch.object(replay,"replay",return_value=results), \
                patch("benchmarks.load",return_value=dict(frames=replay.select(self.root,self.manifest)[0],excluded=[])):
            replay.compare(self.root,self.root,self.manifest,self.output,benchmark=self.runner)
            with self.assertRaisesRegex(ValueError,"fresh"):
                replay.compare(self.root,self.root,self.manifest,self.output)
        report = read_json(self.output/"report.json")
        page = (self.output/"index.html").read_text(encoding="utf8")
        self.assertIn("Wrong roll &rarr; Withheld",page)
        self.assertIn("False total &rarr; Empty tray",page)
        self.assertIn("Total on unreadable roll &rarr; Unreadable",page)
        self.assertIn("../captures/session-a/first/frame.png",page)
        installed, candidate = [report[role]["counts"] for role in replay.ROLES]
        self.assertEqual((installed["wrong"],installed["extra"],installed["missed"]),(1,2,1))
        self.assertEqual((installed["accepted_errors"],installed["empty_sent"],installed["unreadable_sent"]),(4,1,1))
        self.assertEqual((candidate["right"],candidate["abstentions"],candidate["withheld"]),(1,1,1))
        self.assertEqual(report["installed"]["latency_ms"]["observations"],3)
        self.assertEqual(report["frames"][0]["installed"]["matches"],{"0":0})
        self.assertEqual(report["provenance"]["training_manifest_sha256"],replay.digest(self.manifest))
        changes=trial_changes.write(self.output/"report.json")
        self.assertIn("1/2 (50.0%)",changes.read_text(encoding="utf8"))

    def test_same_sum_does_not_hide_wrong_dice(self):
        self.frame(truth=[die(),die(x=50)])
        frames,_ = replay.select(self.root,self.manifest)
        results = [dict(index=0,installed=result([read(),read(50)],6),
                        candidate=result([read(score=2),read(50,score=4)],6))]
        report = replay.summarize(frames,results)
        self.assertEqual(report["installed"]["counts"]["exact"],1)
        self.assertEqual(report["candidate"]["counts"]["exact"],0)
        self.assertEqual(report["candidate"]["counts"]["wrong_roll"],1)
        self.assertEqual(report["candidate"]["counts"]["incorrect_sum"],0)


if __name__ == "__main__":
    unittest.main()
