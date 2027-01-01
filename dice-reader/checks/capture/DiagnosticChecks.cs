using System;
using System.IO;
using System.Linq;
using System.Web.Script.Serialization;
using System.Collections.Generic;

namespace Dice {
    sealed partial class ReaderForm {
        internal void SimulatePollGap(Frame image) {
            CountPoll(image,100,5);
            CountPoll(null,200,0);
            CountPoll(image,650,12);
            FlushPolls(650);
        }
    }

    static partial class Check {
        static void DiagnosticChecks(string root) {
            string path=Directory.CreateDirectory(Path.Combine(root,"test-logs")).FullName;
            string other=Path.Combine(path,"reader-mine.jsonl");
            File.WriteAllText(other,"keep");
            using(var log=new ReaderLog(path,Guid.NewGuid().ToString("N"),null,1,2)) {
                log.Event("one");
                log.Event("two");
                log.Error("forced",new IOException("private-name"));
            }
            var files=Directory.GetFiles(path,"reader-*.jsonl").Where(p=>p!=other).ToArray();
            Expect(File.ReadAllText(other)=="keep" && files.Length==2 &&
                files.All(p=>File.ReadLines(p).First().Contains("\"header\"")),"rotate only reader diagnostic files");
            var text=string.Join("",files.Select(File.ReadAllText));
            Expect(!text.Contains("private-name") && text.Contains("IOException") && !text.Contains("\"one\""),
                "diagnostics retain error type without exception contents");
            var blocked=new ReaderLog(other,Guid.NewGuid().ToString("N"),null);
            blocked.Event("start");
            blocked.Dispose();
            blocked.Event("late");
            Expect(blocked.Failed && File.ReadAllText(other)=="keep","unwritable logs leave reader running");
        }

        static void VerifyDiagnostics(string root) {
            var codec=new JavaScriptSerializer();
            var events=Directory.GetFiles(Path.Combine(root,"diagnostics"),"reader-*.jsonl")
                .SelectMany(File.ReadLines).Select(line=>codec.Deserialize<Dictionary<string,object>>(line)).ToArray();
            Dictionary<string,object> Data(Dictionary<string,object> row) => (Dictionary<string,object>)row["data"];
            var kinds=events.Select(e=>(string)e["kind"]).ToArray();
            Expect(kinds.First()=="header" && kinds.Contains("decision") && kinds.Contains("inference") &&
                kinds.Contains("flag") && kinds.Contains("vote") && kinds.Contains("release") && kinds.Contains("discarded") &&
                !kinds.Contains("dropped"),"trace capture through decision, release and editing");
            foreach(var discard in events.Where(e=>(string)e["kind"]=="discarded")) {
                string discardedId=(string)Data(discard)["frame_id"];
                Expect(!Directory.Exists(Path.Combine(root,"captures",(string)discard["session"],discardedId)) &&
                    !events.Any(e=>(string)e["kind"]=="snapshot" && (string)Data(e)["frame_id"]==discardedId),
                    "a discarded review creates no snapshot on disk or in the save metrics");
            }
            var window=Data(events.Single(e=>(string)e["kind"]=="polls"));
            var format=Data(events.Single(e=>(string)e["kind"]=="camera"));
            Expect((int)window["polls"]==3 && (int)window["missing"]==1 &&
                (int)window["max_gap_ms"]==450 && (int)window["max_camera_ms"]==12 &&
                (int)format["requested_width"]==1920 && (int)format["width"]==1200,
                "separate camera gaps, missing frames, acquisition time and delivered format");
            var labels=events.First(e=>(string)e["kind"]=="labels" && (bool)Data(e)["quick"]);
            string id=(string)Data(labels)["frame_id"];
            var photo=events.Single(e=>(string)e["kind"]=="snapshot" && (string)Data(e)["frame_id"]==id);
            string folder=Path.Combine(root,"captures",(string)photo["session"],id);
            var prediction=codec.Deserialize<Dictionary<string,object>>(File.ReadAllText(Path.Combine(folder,"prediction.json")));
            Expect(Equals(prediction["roll_id"],labels["roll_id"]) && Equals(prediction["session"],labels["session"]) &&
                Equals(prediction["frame_id"],id) && Equals(prediction["reader_sha256"],Data(events[0])["reader_sha256"]),
                "join logged quick save to exact prediction and reader");
            Expect(events.Any(e=>(string)e["kind"]=="labels" && (int)Data(e)["no_die"]>0)
                && events.Any(e=>(string)e["kind"]=="inference" && Data(e)["scan"]!=null),
                "no-die corrections and detector measurements survive serialization");
        }
    }
}
