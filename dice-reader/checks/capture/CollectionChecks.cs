using System;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Web.Script.Serialization;

namespace Dice {
    sealed partial class Camera {
        internal static Camera FixtureCamera(string folder,VideoMode mode) => new Camera(folder){Active=mode};
    }

    sealed partial class ReaderForm {
        // Route Space through the live camera branch without opening a real webcam.
        internal void PressWithCamera(VideoMode mode,long now,Action press) {
            var previousPause=pausedDuration;
            var sensor=cameraSize;
            using(var simulated=Camera.FixtureCamera(CaptureRoot,mode)) {
                try {
                    camera=simulated;
                    cameraSize=current.Full.Size;
                    pausedDuration=clock.ElapsedMilliseconds-now;
                    press();
                } finally {camera=null;cameraSize=sensor;pausedDuration=previousPause;}
            }
        }
    }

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
            string root=Directory.CreateDirectory(Path.Combine(fixtureRoot,"partition")).FullName;
            string old=Directory.CreateDirectory(Path.Combine(root,"duplicate")).FullName;
            void Decline(Action conflict,string name) {
                bool blocked=false;
                try {conflict();}
                catch(ArgumentException) {blocked=true;}
                Expect(blocked && !File.Exists(Path.Combine(old,"annotation.json")),name);
            }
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
            var unnamed=new LabelSession(pixels,Directory.CreateDirectory(Path.Combine(root,"pool")).FullName,
                "s","r","first",false,new[]{guess},"","",6);
            unnamed.DieSet="bad name";
            Decline(()=>unnamed.Add(),"invalid optional set ID rejected");
            unnamed.DieSet="";
            unnamed.Add();
            unnamed.Save();
            Expect(File.Exists(Path.Combine(unnamed.Folder,"annotation.json")) &&
                !File.Exists(Path.Combine(root,"splits.json")),"save without set, die ID or split policy");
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
