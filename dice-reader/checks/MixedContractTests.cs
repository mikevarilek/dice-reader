using System;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Web.Script.Serialization;

namespace Dice {
    static partial class Check {
        static void ConsensusTests() {
            FaceVote Mark(int n,double score) => new FaceVote{Token=n,Score=score,Span=35};
            PolyEvidence Printed(int s,int n) => new PolyEvidence{
                PrimaryToken=n,PrimaryScore=.98,Face=Mark(n,.95),Alternate=Mark(n,.92),
                TypeScore=.95,LocalType=s,LocalScore=.99,Sides=s,Span=32
            };
            bool Accepted(PolyEvidence e) {
                PolyReader.Reconcile(e);
                PolyReader.VerifyFacets(e,110);
                return PolyReader.Rejection(e,.80,.80,true)=="";
            }
            var a=Printed(10,0);
            Expect(Accepted(a) && a.Value==10,"three views agree on printed zero");
            a=Printed(20,16);a.Face=Mark(6,.90);
            Expect(!Accepted(a),"partial reading of a two-digit face blocks the total");
            a=Printed(12,6);a.Alternate=Mark(9,.15);
            Expect(!Accepted(a),"confusable digits require all three readers");
            a=Printed(12,9);a.Alternate.Score=a.Face.Score=.61;
            Expect(!Accepted(a),"weak 6 or 9 cue");
            a=Printed(6,9);a.GuardType=6;a.GuardScore=.95;a.Upright=Mark(9,.97);
            Expect(!Accepted(a) && a.Value==0,"four nines never become a six");
            a=Printed(6,9);a.GuardType=6;a.GuardScore=.95;
            a.PrimaryScore=.4;a.Alternate.Score=.45;a.Face=Mark(6,.7);a.Upright=Mark(6,.72);
            Expect(Accepted(a) && a.Value==6,"two explicit six votes on a confirmed cube");
            a=Printed(6,9);a.GuardType=6;a.GuardScore=.95;
            a.PrimaryScore=.4;a.Alternate.Score=.45;a.Face=Mark(6,.7);a.Upright=Mark(9,.72);
            Expect(!Accepted(a),"one six vote cannot rescue an uncertain symbol");
            a=Printed(12,9);a.GuardType=12;a.GuardScore=.95;
            a.PrimaryScore=.4;a.Alternate.Score=.45;a.Face=Mark(6,.7);a.Upright=Mark(6,.72);
            Expect(!Accepted(a),"conflicting 6 and 9 on a die with both symbols");
            a=Printed(12,11);a.PrimaryScore=.55;a.Face.Score=.58;a.Alternate.Score=.56;
            a.Upright=Mark(11,.77);
            Expect(Accepted(a),"unanimous vote with upright verification");
            a=Printed(8,11);
            Expect(!Accepted(a) && a.Value==0,"agreement never legalizes an impossible number");
            a=Printed(6,3);a.Alternate=Mark(21,.9);a.Face=Mark(21,.82);
            Expect(!Accepted(a),"one high score cannot outweigh two abstentions");
            a=Printed(6,3);a.PrimaryToken=21;a.Face.Score=.72;
            Expect(Accepted(a) && a.Value==3,"two clear views can rescue an abstention");
            a=Printed(6,3);a.BackgroundScore=.91;
            Expect(!Accepted(a),"non-die veto applies after agreement");
            a=Printed(6,2);a.BackgroundScore=.36;
            Expect(!Accepted(a),"printed object veto despite a narrow majority for a cube");
            a=Printed(4,23);a.Apex=Mark(23,.95);a.Arms=Mark(23,.87);
            Expect(Accepted(a) && a.Value==2,"apex score from upright marks");
            a=Printed(4,23);a.Apex=Mark(23,.95);a.Arms=Mark(25,.87);
            Expect(!Accepted(a),"strong conflicting evidence at the d4 tip");
            PolyEvidence WeakOutline() {
                var e=Printed(20,5);
                e.TypeScore=.62;e.LocalType=e.InnerType=8;e.InnerScore=.8;
                return e;
            }
            a=WeakOutline();
            Expect(Accepted(a) && a.Sides==8,"two matching facet views and a broad digit");
            a=WeakOutline();a.Face.Span=22;
            Expect(!Accepted(a),"both mark size estimates must support the shape");
            a=WeakOutline();a.InnerType=20;
            Expect(!Accepted(a),"conflicting facets do not establish type");
            a=WeakOutline();a.BackgroundScore=.39;
            Expect(!Accepted(a),"weak silhouette with background evidence");
            a=WeakOutline();a.TypeScore=.98;
            Expect(Accepted(a) && a.Sides==20,"keep confident silhouette");
        }
        static void MixedContractTests() {
            foreach(int s in Personal.Types) {
                bool roundTrip=true;
                for(int i=1;i<=s;i++) {
                    int token=s==4?21+i:s==10 && i==10?0:i;
                    roundTrip&=PolyEvidence.Decode(s,token)==i;
                }
                Expect(roundTrip,"all scoring tokens d"+s);
                Expect(PolyEvidence.Decode(s,21)==0 && PolyEvidence.Decode(s,-1)==0 &&
                       PolyEvidence.Decode(s,26)==0,"rejection d"+s);
            }
            Expect(PolyEvidence.Decode(10,10)==0,"zero-based d10 excludes a printed ten");
            Expect(PolyEvidence.Decode(4,1)==0 && PolyEvidence.Decode(20,22)==0 &&
                   PolyEvidence.Decode(8,9)==0 && PolyEvidence.Decode(12,0)==0,"no clamping");
            var vote=new PolyEvidence{Sides=8,Token=3,TypeScore=.74,TokenScore=.67,Span=24,LocalType=8,LocalScore=.96};
            string CheckVote() => PolyReader.Rejection(vote,.80,.80,true);
            Expect(CheckVote()=="","agreement between shape and close-up");
            vote.LocalType=20;
            Expect(CheckVote()=="Uncertain shape","do not boost conflicting views");
            vote.LocalType=8;vote.LocalScore=.51;
            Expect(CheckVote()=="Uncertain shape","weak local agreement");
            vote.LocalScore=.93;vote.TokenScore=.62;
            Expect(CheckVote()=="Unclear numeral","weak token even with agreement");
            vote.TokenScore=vote.TypeScore=.999;vote.BackgroundScore=.65;
            Expect(CheckVote()=="Possible non-die","printed object veto");
            vote.BackgroundScore=0;vote.Span=8;
            Expect(CheckVote()=="Move the camera closer","tiny mark");
            ConsensusTests();
            var large=new Frame(1280,720,new byte[1280*720*4]);
            var small=new Frame(640,360,new byte[640*360*4]);
            Expect(Tray.Analyze(large,small,1,(f,b)=>throw new Exception()).Problem.StartsWith("Frame changed"),
                "reject mismatched references even with equal preview dimensions");
            var area=new Size(800,600);
            var im=new Size(3840,2160);
            Expect(ReaderForm.ToSource(new Point(400,300),area,im)==new Point(1920,1080) &&
                   ReaderForm.ToSource(new Point(800,590),area,im)==new Point(3840,2160) &&
                   ReaderForm.ToSource(new Point(200,75),area,im)==new Point(960,0),"letterbox coordinates");
            var full=new Rectangle(0,0,960,640);
            var box=new Rectangle(12,24,105,112);
            var ink=new Rectangle(38,66,24,34);
            var zero=Observation.Create(full,box,ink,10,10,true);
            var serializer=new JavaScriptSerializer();
            var saved=serializer.Deserialize<Observation>(serializer.Serialize(zero));
            Expect(saved.Box()==box && saved.mark_xywh.SequenceEqual(new[]{38,66,24,34}) &&
                saved.text=="0" && saved.value==10 && saved.readable,"preserve mark and score in labels");
            var unread=Observation.Create(full,box,ink,4,null,false);
            Expect(unread.text==null && unread.value==null && unread.mark_xywh==null &&
                !unread.readable && unread.convention=="apex","unknown mark");
            bool Reject(Rectangle r,int sides,int? value,bool printed) {
                try {Observation.Create(full,box,r,sides,value,printed);return false;}
                catch(ArgumentException) {return true;}
            }
            Expect(Reject(full,8,3,false) && Reject(ink,6,7,false) && Reject(ink,6,6,true) &&
                   Reject(ink,10,null,true) && Reject(ink,5,2,false),"reject impossible annotation");
            string path=Path.Combine(fixtureRoot,"recovery-"+Guid.NewGuid().ToString("N")+".json");
            File.WriteAllText(path,"{");
            var personal=Personal.Recover(path,out string notice);
            Expect(personal.Count==0 && notice.Length>0 && File.ReadAllText(path)=="{","damaged profile does not block startup");
            File.WriteAllText(path+".bak","[]");
            personal=Personal.Recover(path,out notice);
            Expect(notice.Contains("backup"),"recover from an intact backup");
            personal.Save(path);
            Expect(File.ReadAllText(path+".bak")=="[]" && Directory.GetFiles(fixtureRoot,Path.GetFileName(path)+".*.invalid").Length==1,
                "a new example preserves both the damaged file and its backup");
            var b=new Burst();
            var a=new Roll{Dice={new Read{Box=box,Sides=8,Guess=5,Accepted=true}}};
            var c=new Roll{Dice={new Read{Box=box,Sides=20,Guess=5,Accepted=true}}};
            for(int i=0;i<7;i++)b.Confirm((i%2)==0?a:c);
            Expect(b.Decision!=null && b.Decision.Total==null,"same numeral different dice must not agree");
        }
    }
}
