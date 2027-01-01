using System;
using System.Collections.Concurrent;
using System.IO;
using System.Runtime.CompilerServices;
using System.Text;
using System.Threading.Tasks;
using System.Web.Script.Serialization;

namespace Dice {
    // The camera hands us immutable BGRA frames. Never wait for encoding on
    // the polling thread. A missed sample leaves a real gap in the timeline.
    sealed class VideoRecording {
        sealed class Item {
            internal Frame Image;
            internal Action Release;
            internal long Ms;
            internal object Entry;
        }
        sealed class Position {internal long Ms;}
        readonly ConditionalWeakTable<Frame,Position> positions=new ConditionalWeakTable<Frame,Position>();
        readonly BlockingCollection<Item> queue=new BlockingCollection<Item>(16);
        readonly object header;
        readonly Task worker;
        readonly int width,height;
        readonly string folder;
        internal const int TargetFps=30;
        internal readonly int Fps;
        internal readonly bool LimitRate;
        internal int Period => (int)Math.Round(1000.0/Fps);
        internal int Width => width;
        internal int Height => height;
        int queued;
        volatile int accepted;
        internal double Rate => Elapsed>0 ? (accepted-1)*1000.0/Elapsed : 0;
        internal long Elapsed {get;private set;}
        internal int Dropped {get;private set;}
        internal int Written {get;private set;}
        internal volatile bool LowSpace;
        internal string Name {get;}
        internal string Video => Path.Combine(folder,"roll.mp4");
        internal bool Ended => worker.IsCompleted;
        internal Task Completion => worker;

        internal VideoRecording(string root,int width,int height,double cameraFps,object header) {
            this.width=width;
            this.height=height;
            this.header=header;
            Fps=cameraFps>0?Math.Max(1,(int)Math.Round(Math.Min(cameraFps,TargetFps))):TargetFps;
            LimitRate=cameraFps>TargetFps || cameraFps<=0;
            Name=DateTime.UtcNow.ToString("yyyy-MM-dd_HH-mm-ss")+"_UTC_"+Guid.NewGuid().ToString("N").Substring(0,10);
            folder=Path.Combine(root,Name);
            worker=Task.Run(Encode);
        }

        internal bool Offer(Frame raw,long ms,Action release) {
            if(System.Threading.Volatile.Read(ref queued)>=4 || (accepted>0 && ms<=Elapsed)) {
                Dropped++;
                return false;
            }
            System.Threading.Interlocked.Increment(ref queued);
            if(!queue.TryAdd(new Item{Image=raw,Ms=ms,Release=release,Entry=new {kind="frame",ms}})) {
                System.Threading.Interlocked.Decrement(ref queued);
                Dropped++;
                return false;
            }
            Elapsed=ms;
            accepted++;
            return true;
        }

        internal void Link(Frame frame,long ms) => positions.Add(frame,new Position{Ms=ms});

        internal void Observe(Frame raw,Frame view,string roll) {
            if(!ReferenceEquals(raw,view) && positions.TryGetValue(raw,out var pos))Link(view,pos.Ms);
            Mark("sample",roll,view);
        }

        internal bool Mark(string kind,string roll,Frame image,string frameId=null,Roll result=null) {
            long? selected=image!=null && positions.TryGetValue(image,out var pos)?pos.Ms:(long?)null;
            return !Ended && accepted>0 && queue.TryAdd(new Item{Entry=new {
                kind,ms=Elapsed,roll_id=roll,frame_id=frameId,image_ms=selected,
                prediction=ReaderLog.Reading(result)}});
        }

        internal void Stop() => queue.CompleteAdding();

        void Encode() {
            if(!queue.TryTake(out Item pending,System.Threading.Timeout.Infinite))return;
            // Leave room to drain the queue and finalize the MP4 index.
            var drive=new DriveInfo(Path.GetPathRoot(folder));
            const long reserve=256L*1024*1024;
            if(drive.AvailableFreeSpace<reserve)throw new IOException("Free at least 256 MiB before recording.");
            Directory.CreateDirectory(folder);
            string temp=Path.Combine(folder,"roll.partial.mp4");
            var json=new JavaScriptSerializer();
            using(var log=new StreamWriter(new FileStream(Path.Combine(folder,"events.jsonl"),
                FileMode.CreateNew,FileAccess.Write,FileShare.Read),new UTF8Encoding(false)){AutoFlush=true}) {
                log.WriteLine(json.Serialize(new {kind="start",schema=1,width,height,target_fps=TargetFps,nominal_fps=Fps,header}));
                using(var video=new Mp4Writer(temp,width,height,Fps)) {
                    log.WriteLine(json.Serialize(pending.Entry));
                    foreach(var item in queue.GetConsumingEnumerable()) {
                        if(item.Image!=null) {
                            video.Write(pending.Image,pending.Ms,item.Ms-pending.Ms);
                            pending.Release();
                            System.Threading.Interlocked.Decrement(ref queued);
                            Written++;
                            if(Written%50==0 && drive.AvailableFreeSpace<reserve)LowSpace=true;
                            pending=item;
                        }
                        log.WriteLine(json.Serialize(item.Entry));
                    }
                    video.Write(pending.Image,pending.Ms,Period);
                    pending.Release();
                    Written++;
                    video.Finish();
                }
                log.WriteLine(json.Serialize(new {kind="end",frames=Written,dropped=Dropped,last_ms=Elapsed,actual_fps=Math.Round(Rate,2)}));
            }
            File.Move(temp,Video);
        }
    }
}
