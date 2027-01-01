"""Private intake fixtures with drawn dice. No personal images or model files."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image, ImageDraw
from capture_loop import refresh
from review_decisions import approve
from review_captures import read_json
from review_jobs import save_json
from test_review_captures import sample


def add_photo(root,name,printed="1",typ="d6",session="ocean",copies=1,angle=None):
    p,_ = sample(name,name,reads=[],total=None)
    width = copies*140
    p.update(width=width,height=140,collection="pool",session=session)
    if angle is not None:
        p.update(sensor_wh=[1000,800],tray_xywh=[angle,330,width,140],camera_lens=dict(
            source="driver_frame",focal_length_px=[500,500],principal_point_px=[500,400],
            horizontal_fov_deg=90,vertical_fov_deg=77.32,diagonal_fov_deg=104.03))
    path=root/"captures"/session/name
    path.mkdir(parents=True)
    im=Image.new("RGB",(width,140),"#142023")
    draw=ImageDraw.Draw(im)
    draw.text((0,0),name,fill="white")
    dice=[]
    for i in range(copies):
        x=i*140
        draw.rounded_rectangle((x+10,10,x+129,129),radius=12,fill="#126a70")
        if printed=="1":
            draw.rectangle((x+66,48,x+73,91),fill="#eeecd9")
        else:
            draw.rectangle((x+52,51,x+87,87),outline="#eeecd9",width=5)
        dice.append(dict(type=typ,die_id="teal-"+str(i),text=printed,box=[x+10,10,120,120],mark=[x+61,46,18,48] if printed=="1" else [x+46,46,48,48]))
    im.save(path/"frame.png")
    save_json(path/"prediction.json",p)
    return dict(set=session,dice=dice,no_die=[])


def report(root):
    refresh(root)
    return read_json(root/"review/intake.json")


def fixture(root):
    labels={name:add_photo(root,name,value,angle=x) for name,value,x in
            [("one","1",420),("six","6",350),("tilted","1",760)]}
    labels["other"]=add_photo(root,"other","1","d12","lagoon")
    labels["pair"]=add_photo(root,"pair",copies=2)
    cards=refresh(root)
    approve(root,[dict(id=c["id"],labels=labels[c["frame"]]) for c in cards if c["frame"]!="pair"])
    pair=next(c for c in cards if c["frame"]=="pair")
    save_json(root/"review"/pair["id"]/"draft.json",dict(id=pair["id"],agent="fixture",complete=False,
              notes="Two similar dice",labels=dict(labels["pair"],set="")))
    return report(root)


class Intake(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)

    def test_empty_and_incremental_batches(self):
        self.assertFalse(report(self.root)["active"])
        for i in range(6):
            add_photo(self.root,str(i))
        r=report(self.root)
        self.assertEqual(list(map(len,r["batches"]["draft"])),[4,2])
        job=r["batches"]["draft"][0][0]
        path=self.root/"review"/job/"draft.json"
        save_json(path,dict(id=job,agent="fixture",complete=True,notes="unclear",labels=dict(set="",dice=[],no_die=[])))
        r=report(self.root)
        self.assertEqual(r["batches"]["check"],[[job]])
        self.assertEqual(r,report(self.root))
        self.assertNotIn(job,sum(r["batches"]["draft"],[]))
        save_json(path,dict(id="stale"))
        r=report(self.root)
        self.assertIn(job,r["blocked"])
        self.assertNotIn(job,sum(r["batches"]["draft"],[]))

    def test_faces_angles_and_lookalikes(self):
        r=fixture(self.root)
        self.assertEqual((r["active"],r["approved"]),(5,4))
        self.assertEqual(len(r["candidates"]),2)
        c=r["candidates"][0]
        self.assertEqual(c["action"],"Inspect for matching")
        self.assertEqual([x["text"] for x in c["selection"]],["6","1"])
        self.assertTrue(all(x["fit_args"][0]=="--photo" and x["revision"] for x in c["selection"]))
        self.assertEqual(r["breakdown"]["Angle"]["20–35°"]["missed"],1)
        self.assertEqual(r["breakdown"]["Angle"]["Unknown"]["missed"],1)
        self.assertTrue(any(f["together"] and len(f["types"])==2 and f["pending"]==2 for f in r["finishes"]))
        self.assertFalse(r["finishes"][0]["possible_same_die"])
        self.assertEqual(len(r["batches"]["check"]),1)
        save_json(self.root/"splits.json",dict(reserved_sessions=["ocean"],reserved_sets=["ocean"]))
        r=report(self.root)
        self.assertEqual(r["active"],1)
        self.assertFalse(r["finishes"])
        self.assertNotIn("approved/ocean/",(self.root/"intake.html").read_text(encoding="utf8"))

    def test_background_observations_follow_approval_and_reservation(self):
        r=fixture(self.root)
        self.assertEqual(len(r["backgrounds"]),4)
        row=next(b for b in r["backgrounds"] if b["session"]=="ocean")
        self.assertEqual(row["missed"],1)
        note=dict(job=row["job"],revision=row["revision"],surface="knotted wood",status="new",
                  evidence="Dark rings",next_step="Capture an empty tray")
        save_json(self.root/row["note_file"],note)
        self.assertIn(note,[b["note"] for b in report(self.root)["backgrounds"]])
        decision=read_json(self.root/"review"/row["job"]/"approved.json")
        approve(self.root,[dict(id=row["job"],revision=row["revision"],labels=dict(decision["labels"],lighting="side"))])
        self.assertFalse(any(b["note"] for b in report(self.root)["backgrounds"]))
        save_json(self.root/"splits.json",dict(reserved_sessions=["ocean"],reserved_sets=["ocean"]))
        self.assertEqual([b["session"] for b in report(self.root)["backgrounds"]],["lagoon"])

    def test_unknown_dice_can_be_compared_without_merging_them(self):
        labels={n:add_photo(self.root,n,n) for n in ["1","6"]}
        for c in refresh(self.root):
            save_json(self.root/"review"/c["id"]/"draft.json",dict(id=c["id"],agent="fixture",
                      complete=True,notes="",labels=dict(labels[c["frame"]],set="")))
        r=report(self.root)
        self.assertEqual(r["finishes"][0]["possible_same_die"],["d6"])
        self.assertEqual(r["candidates"],[])
        self.assertFalse(list(self.root.glob("review/*/approved.json")))
        self.assertEqual(len(read_json(self.root/"dice/index.json")),2)

    def test_duplicates_are_blocked_without_deleting_a_view(self):
        for name in ["a","b"]:
            add_photo(self.root,name)
        paths=sorted((self.root/"captures").glob("*/*/frame.png"))
        paths[1].write_bytes(paths[0].read_bytes())
        r=report(self.root)
        self.assertEqual(len(r["blocked"]),2)
        self.assertFalse(r["batches"]["draft"])
        self.assertTrue(all(p.is_file() for p in paths))

    def test_apex_and_literal_ten_are_not_automatic_font_inputs(self):
        names={"tip":("1","d4"),"side":("2","d4"),"ten":("10","d10")}
        labels={k:add_photo(self.root,k,*v) for k,v in names.items()}
        cards=refresh(self.root)
        approve(self.root,[dict(id=c["id"],labels=labels[c["frame"]]) for c in cards])
        items={c["type"]:c for c in report(self.root)["candidates"]}
        self.assertEqual(items["d4"]["action"],"Box one apex numeral")
        self.assertFalse(any(v["fit_args"] for v in items["d4"]["selection"]))
        self.assertFalse(items["d10"]["selection"])


if __name__=="__main__":
    unittest.main()
