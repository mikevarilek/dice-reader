using System;
using System.IO;
using System.Drawing;

namespace Dice {
    sealed partial class ReaderForm {
        ReaderLog diagnostics;
        internal ReaderLog StartDiagnostics(long startupMs) {
            var folder=Path.Combine(DataRoot,"diagnostics");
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
