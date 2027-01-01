using System;
using System.Collections.Concurrent;
using System.Diagnostics;
using System.Runtime.InteropServices.WindowsRuntime;
using System.Threading;
using Windows.Media.Capture.Frames;

namespace Dice {
    sealed partial class Camera {
        internal RecordingFeed StartFeed(VideoRecording clip) {
            return new RecordingFeed(clip,reader,reference=>{
                stamp=reference.SystemRelativeTime;
                ObserveLens(reference);
                return FrameLens;
            });
        }
    }

    // MediaFrameReader has a single consumer during recording. Its callback
    // supplies the encoder, and the UI takes only the freshest sample each poll.
    sealed class RecordingFeed : IDisposable {
        readonly object gate=new object();
        readonly VideoRecording clip;
        readonly MediaFrameReader source;
        readonly Func<MediaFrameReference,AngleGuide> lens;
        readonly Stopwatch elapsed=Stopwatch.StartNew();
        readonly ConcurrentBag<byte[]> buffers=new ConcurrentBag<byte[]>();
        bool stopped,paused;
        double origin=double.NaN,last=-1;
        long offset;
        Sample latest;
        internal volatile Exception Failure;

        // The encoder and the preview have independent lifetimes. Return large
        // buffers to the pool only after both have finished using the pixels.
        sealed class Sample {
            readonly ConcurrentBag<byte[]> pool;
            int owners=2;
            internal readonly Frame Image;
            internal long? Position;
            internal Sample(ConcurrentBag<byte[]> pool,int w,int h) {
                this.pool=pool;
                Image=new Frame(w,h,pool.TryTake(out var data)?data:new byte[checked(w*h*4)]);
            }
            internal void Release() {
                if(Interlocked.Decrement(ref owners)==0)pool.Add(Image.Data);
            }
        }

        internal RecordingFeed(VideoRecording clip,MediaFrameReader source=null,Func<MediaFrameReference,AngleGuide> lens=null) {
            this.clip=clip;
            this.source=source;
            this.lens=lens;
            if(source!=null)source.FrameArrived+=Arrived;
        }

        void Arrived(MediaFrameReader sender,MediaFrameArrivedEventArgs args) {
            lock(gate) {
                if(stopped || paused || Failure!=null)return;
                try {
                    using(var frame=sender.TryAcquireLatestFrame())
                    using(var image=frame?.VideoMediaFrame?.SoftwareBitmap) {
                        if(image==null)return;
                        Push(frame.SystemRelativeTime?.TotalMilliseconds??elapsed.Elapsed.TotalMilliseconds,
                            image.PixelWidth,image.PixelHeight,dest=>{
                                image.CopyToBuffer(dest.Data.AsBuffer());
                                dest.CaptureLens=lens(frame);
                            });
                    }
                } catch(Exception ex) {Failure=ex;}
            }
        }

        internal void Push(double timestamp,int w,int h,Action<Frame> fill) {
            if(paused || stopped || clip.Ended || clip.LowSpace)return;
            if(w!=clip.Width || h!=clip.Height)throw new InvalidOperationException("Camera resolution changed.");
            if(double.IsNaN(origin))origin=timestamp;
            double ms=timestamp-origin;
            if(ms<=last)return;
            // Select one actual exposure per 30 Hz interval on faster cameras.
            // Keep the camera timestamp, including gaps and fractional frame rates.
            if(clip.LimitRate && last>=0 && Math.Floor(ms*VideoRecording.TargetFps/1000+.25)
                ==Math.Floor(last*VideoRecording.TargetFps/1000+.25))return;
            last=ms;
            var sample=new Sample(buffers,w,h);
            fill(sample.Image);
            long at=offset+(long)Math.Round(ms);
            if(clip.Offer(sample.Image,at,sample.Release))sample.Position=at;
            else sample.Release();
            Interlocked.Exchange(ref latest,sample)?.Release();
        }

        internal Frame Take() {
            var sample=Interlocked.Exchange(ref latest,null);
            if(sample==null)return null;
            try {
                // A selected exposure can outlive both the encoder and this clip.
                var src=sample.Image;
                var copy=new Frame(src.W,src.H,(byte[])src.Data.Clone()){CaptureLens=src.CaptureLens};
                if(sample.Position.HasValue)clip.Link(copy,sample.Position.Value);
                return copy;
            } finally {sample.Release();}
        }

        internal void Pause(bool value) {
            lock(gate) {
                if(paused==value)return;
                paused=value;
                Interlocked.Exchange(ref latest,null)?.Release();
                if(!paused && last>=0) {
                    origin=double.NaN;
                    offset=clip.Elapsed+clip.Period;
                    last=-1;
                }
            }
        }

        public void Dispose() {
            lock(gate) {
                if(stopped)return;
                stopped=true;
                Interlocked.Exchange(ref latest,null)?.Release();
            }
            if(source!=null)source.FrameArrived-=Arrived;
        }
    }
}
