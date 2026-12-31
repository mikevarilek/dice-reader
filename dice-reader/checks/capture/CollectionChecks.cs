using System;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Web.Script.Serialization;

namespace Dice {
    static partial class Check {
        sealed class MetadataCamera : ICameraSettings {
            public VideoMode[] Modes=>Array.Empty<VideoMode>();
            public VideoMode Active=>null;
            public bool Streaming=>true;
            public bool NoControls;
            public System.Threading.Tasks.Task Switch(VideoMode mode)=>throw new NotSupportedException();
            public Frame Latest()=>throw new NotSupportedException();
            public System.Collections.Generic.List<CameraAdjustment> Adjustments() {
                var settings=new System.Collections.Generic.List<CameraAdjustment>();
                if(!NoControls)foreach(var name in new[]{"Exposure (ms)","Focus","White balance"})
                    settings.Add(new CameraAdjustment {Name=name,Value=8,Automatic=true});
                return settings;
            }
        }

        static void CollectionChecks() {
            string root=Path.Combine(fixtureRoot,"partition"), captures=Path.Combine(root,"captures");
            string file=Path.Combine(root,"splits.json");
            CaptureCollection Start(int group,string ids) {
                var current=new CaptureCollection(captures,group,ids);
                current.Register(true);
                return current;
            }
            void Decline(Action conflict,string name) {
                string before=File.ReadAllText(file);
                bool blocked=false;
                try {conflict();}
                catch(Exception e) when(e is ArgumentException || e is InvalidOperationException || e is InvalidDataException) {blocked=true;}
                Expect(blocked && File.ReadAllText(file)==before,name);
            }
            var training=Start(0,"Jade, blue-2");
            var comparison=Start(1,"purple");
            var final=Start(2,"orange");
            training.Register();comparison.Register();final.Register();
            Expect(training.Sets.SequenceEqual(new[]{"jade","blue-2"}) && comparison.Session!=training.Session &&
                Directory.Exists(Path.Combine(captures,final.Session)) &&
                File.ReadAllText(file).Contains("\"comparison_sessions\":[\""+comparison.Session+"\"]"),
                "sessions and all assigned sets persist before the first photo");
            Decline(()=>Start(0,"new, PuRple"),"mixed group rejected");
            Decline(()=>Start(1,"orange"),"final group stays separate");
            Decline(()=>Start(2,"jade"),"training set cannot become independent");
            Decline(()=>Start(0,"all"),"invalid review ID");
            Decline(()=>training.CheckSet("purple"),"per-die set belongs to current session");
            var old=Directory.CreateDirectory(Path.Combine(captures,"legacy","old")).FullName;
            File.WriteAllText(Path.Combine(old,"annotation.json"),"{\"set\":\"notes\"}");
            Decline(()=>Start(1,"notes"),"legacy notes guard");
            File.WriteAllText(Path.Combine(old,"annotation.json"),"{\"dice\":[{\"set\":\"per-die\"}]}");
            Decline(()=>Start(2,"per-die"),"legacy mixed roll guard");
            var review=Directory.CreateDirectory(Path.Combine(root,"review","id")).FullName;
            File.WriteAllText(Path.Combine(review,"approved.json"),"{\"labels\":{\"set\":\"later\"}}");
            Decline(()=>Start(1,"later"),"review assignments guard");
            File.WriteAllText(file,"{\"reserved_sets\":[],\"reserved_sessions\":[]}");
            Decline(()=>comparison.Register(),"refuse missing assignment on later frames");
            File.WriteAllText(file,"{\"reserved_sets\":true,\"reserved_sessions\":[]}");
            Decline(()=>Start(1,"another"),"damaged policy preserved");

            var pixels=new Frame(100,80,new byte[100*80*4]);
            var guess=new Read {Box=new Rectangle(3,4,30,30),Sides=6,Guess=2,Accepted=true};
            var session=new LabelSession(pixels,root,"s","r","f",false,new[]{guess},"jade","",6);
            session.Skip();
            Expect(!session.Complete && !session.Empty,"skipping last box cannot confirm empty");
            session.Undo();
            Expect(session.Body==guess.Box && session.Complete,"undo skip reopens candidate");
            session.Skip();
            session.Save();
            Expect(!session.Empty && File.ReadAllText(Path.Combine(root,"annotation.json")).Contains("\"skipped_boxes\":[[3,4,30,30]]"),
                "all skipped saved as a draft");
            var labels=new LabelSession(pixels,old,"s","r","f",false,
                new[]{guess,new Read {Box=new Rectangle(50,4,30,30),Sides=6,Guess=3,Accepted=true}},"jade","",6);
            labels.DieId="a";labels.Add();
            labels.DieId="a";labels.Add();
            Decline(()=>labels.Save(),"duplicate physical IDs rejected");
            var codec=new JavaScriptSerializer();
            var camera=new MetadataCamera();
            var settings=codec.Serialize(ReaderForm.CameraSettings(camera));
            Expect(settings.Contains("\"Exposure (ms)\":{\"value\":8,\"automatic\":true}") &&
                settings.Contains("\"Focus\"") && settings.Contains("\"White balance\""),
                "read supported controls without writes");
            camera.NoControls=true;
            Expect(ReaderForm.CameraSettings(camera).Count==0,"unknown settings omitted");
        }
    }
}
