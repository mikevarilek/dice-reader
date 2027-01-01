using System;
using System.Collections.Concurrent;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Web.Script.Serialization;

namespace Dice {
    // Only queue small, immutable measurements. Never retain a Frame, a Roll,
    // a device handle, a path supplied by the user, or an exception message.
    sealed class ReaderLog : IDisposable {
        readonly BlockingCollection<object> queue = new BlockingCollection<object>(256);
        readonly Stopwatch uptime = Stopwatch.StartNew();
        readonly Thread writer;
        readonly string folder,session;
        readonly object header;
        readonly int fileBytes,keep;
        int dropped,closed;
        internal volatile bool Failed;

        internal ReaderLog(string folder,string session,object header,int fileBytes=2*1024*1024,int keep=32) {
            this.folder=folder;
            this.session=session;
            this.header=header;
            this.fileBytes=fileBytes;
            this.keep=keep;
            writer=new Thread(Write){IsBackground=true,Name="Local reader log"};
            writer.Start();
        }

        object Entry(string name,string roll,object data) => new {
            v=1,session,utc=DateTime.UtcNow.ToString("O"),ms=uptime.ElapsedMilliseconds,
            kind=name,roll_id=roll,data
        };

        internal bool Event(string name,string roll=null,object data=null) {
            if(Failed || closed!=0)return false;
            try {
                if(queue.TryAdd(Entry(name,roll,data)))return true;
                Interlocked.Increment(ref dropped);
            } catch(InvalidOperationException) { /* Closing while a worker finishes. */ }
            return false;
        }

        internal void Error(string operation,Exception error,string roll=null) {
            var cause=error.GetBaseException();
            Event("error",roll,new {operation,type=cause.GetType().Name,hresult=cause.HResult,
                method=cause.TargetSite?.Name});
        }

        internal static int[] Box(Rectangle r) => new[]{r.X,r.Y,r.Width,r.Height};
        internal static object Reading(Roll roll) => roll==null?null:new {
            total=roll.Total,issue=roll.Problem,
            dice=roll.Dice.Select(d=>new {box=Box(d.Box),sides=d.Sides,guess=d.Guess,
                accepted=d.Accepted,score=Math.Round(d.Score,4),reason=d.Reason}).ToArray()
        };

        StreamWriter Open(int part) {
            Directory.CreateDirectory(folder);
            var path=Path.Combine(folder,$"reader-{session}-{part:D6}.jsonl");
            var output=new StreamWriter(new FileStream(path,FileMode.CreateNew,FileAccess.Write,FileShare.Read),
                new UTF8Encoding(false)){AutoFlush=true};
            // Never prune captures, other files, or logs still open by a writer.
            try {
                var old=new DirectoryInfo(folder).EnumerateFiles("reader-*.jsonl")
                    .Where(f=>Regex.IsMatch(f.Name,@"^reader-[0-9a-f]{32}-[0-9]{6}\.jsonl$") && f.FullName!=path)
                    .OrderByDescending(f=>f.LastWriteTimeUtc).ThenByDescending(f=>f.Name,StringComparer.Ordinal)
                    .Skip(keep-1).ToArray();
                foreach(var file in old) {
                    try { file.Delete(); }
                    catch(IOException) {}
                    catch(UnauthorizedAccessException) {}
                }
            } catch(Exception) { /* A locked directory must not block capture. */ }
            return output;
        }

        void Write() {
            StreamWriter file=null;
            try {
                var json=new JavaScriptSerializer();
                int part=0;
                foreach(var item in queue.GetConsumingEnumerable()) {
                    if(file==null || file.BaseStream.Position>=fileBytes) {
                        file?.Dispose();
                        file=Open(part++);
                        file.WriteLine(json.Serialize(new {v=1,session,kind="header",part, data=header}));
                    }
                    int lost=Interlocked.Exchange(ref dropped,0);
                    if(lost>0)file.WriteLine(json.Serialize(Entry("dropped",null,new {count=lost})));
                    file.WriteLine(json.Serialize(item));
                }
            } catch(Exception) { Failed=true; }
            finally {
                try {file?.Dispose();} catch(Exception) { Failed=true; }
            }
        }

        public void Dispose() {
            if(Interlocked.Exchange(ref closed,1)!=0)return;
            queue.CompleteAdding();
            writer.Join(1500);
        }
    }

    sealed partial class ReaderForm {
        ReaderLog diagnostics;
        internal ReaderLog StartDiagnostics(long startupMs) {
            var folder=Path.Combine(captureRoot==null ? Local : Path.GetDirectoryName(captureRoot),"diagnostics");
            diagnostics=new ReaderLog(folder,session,new {
                started=DateTime.UtcNow.ToString("O"),reader_sha256=readerHash,model_sha256=modelHashes,
                cpu_threads=Environment.ProcessorCount,os=Environment.OSVersion.VersionString
            });
            diagnostics.Event("start",data:new {startup_ms=startupMs});
            return diagnostics;
        }

        int polls,missing,waitingFrames,readingFrames,heldFrames;
        long windowStart,lastPoll,maxGap,maxPoll,maxCamera;
        Size sensor;
        Rectangle area;
        void CountPoll(Frame raw,long now,long cameraMs) {
            if(diagnostics==null)return;
            if(polls==0)windowStart=now;
            if(lastPoll>0)maxGap=Math.Max(maxGap,now-lastPoll);
            lastPoll=now;
            polls++;
            maxCamera=Math.Max(maxCamera,cameraMs);
            if(raw==null)missing++;
            else if(automatic.Decision!=null)heldFrames++;
            else if(automatic.Reading)readingFrames++;
            else waitingFrames++;
            if(raw!=null && (sensor!=raw.Full.Size || area!=trayArea)) {
                sensor=raw.Full.Size;
                area=trayArea;
                var mode=camera?.Active;
                diagnostics.Event("camera",rollId,new {width=raw.W,height=raw.H,
                    tray=ReaderLog.Box(area),fps=mode?.Fps,codec=mode?.Codec,
                    requested_width=mode?.Width,requested_height=mode?.Height,
                    notice=CameraSupport.FormatNotice(sensor,mode?.Fps??0),settings=CameraSettings(camera)});
            }
        }
        void FlushPolls(long now) {
            if(polls==0)return;
            diagnostics?.Event("polls",rollId,new {polls,missing,waiting=waitingFrames,reading=readingFrames,
                held=heldFrames,span_ms=now-windowStart,max_gap_ms=maxGap,max_poll_ms=maxPoll,max_camera_ms=maxCamera});
            polls=missing=waitingFrames=readingFrames=heldFrames=0;
            maxGap=maxPoll=maxCamera=0;
        }
    }
}
