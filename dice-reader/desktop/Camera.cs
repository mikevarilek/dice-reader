using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices.WindowsRuntime;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using Windows.Devices.Enumeration;
using Windows.Media.Capture;
using Windows.Media.Capture.Frames;
using Windows.Media.MediaProperties;

namespace Dice {
    sealed class VideoMode {
        public int Width,Height;
        public uint Numerator,Denominator;
        public string Codec,Stream;
        public MediaFrameSource Source;
        public MediaFrameFormat Format;
        public double Fps => Denominator==0 ? 0 : (double)Numerator/Denominator;
        public string Key => $"{Width}x{Height}/{Numerator}/{Denominator}/{Codec}/{Stream}";
        public override string ToString() {
            string rate=Fps>0 ? Fps.ToString("0.##")+" fps" : "variable";
            return $"{Width} x {Height}   /   {rate}   /   {Codec}   /   {Stream}";
        }

        public static VideoMode[] Order(IEnumerable<VideoMode> modes,string saved) {
            // Keep low-rate and larger modes selectable, but start with a usable
            // live feed. Prefer a 4K/30 feed to a higher-bandwidth 4K/60 one.
            return modes.Where(m=>m.Width>0 && m.Height>0)
                .GroupBy(m=>m.Key).Select(g=>g.First())
                .OrderByDescending(m=>m.Key==saved)
                .ThenByDescending(m=>m.Fps>=14.9)
                .ThenByDescending(m=>m.Width<=3840 && m.Height<=2160)
                .ThenByDescending(m=>(long)m.Width*m.Height)
                .ThenBy(m=>Math.Abs(m.Fps-30))
                .ThenByDescending(m=>m.Stream=="Preview").ToArray();
        }
        public static IEnumerable<VideoMode> Startup(VideoMode[] modes) {
            // Don't walk dozens of slow driver modes if one negotiation fails.
            return modes.Take(1).Concat(modes.Where(m=>m.Fps>=14.9).Take(2))
                .Concat(new[]{3840,1920,1280,640}.Select(w=>modes.Where(m=>m.Width==w)
                    .OrderByDescending(m=>m.Fps>=14.9).ThenByDescending(m=>m.Stream=="Preview").FirstOrDefault()))
                .Concat(modes.OrderBy(m=>Math.Abs(m.Width-1280)).Take(1))
                .Where(m=>m!=null).Distinct();
        }
    }

    interface ICameraSettings {
        VideoMode[] Modes {get;}
        VideoMode Active {get;}
        Task Switch(VideoMode requested);
        List<CameraAdjustment> Adjustments();
        Frame Latest();
        bool Streaming {get;}
    }

    sealed class Camera : IDisposable, ICameraSettings {
        MediaCapture device;
        MediaFrameReader reader;
        TimeSpan? stamp;
        string cameraId;
        readonly string preferences;
        bool disposed;
        public VideoMode[] Modes {get;private set;}
        public VideoMode Active {get;private set;}
        public bool Streaming => reader!=null;
        public string Notice {get;private set;}
        public Camera(string folder) { preferences=Path.Combine(folder,"camera-formats.json"); }

        public static async Task<DeviceInformation[]> List() {
            var devices=await DeviceInformation.FindAllAsync(DeviceClass.VideoCapture);
            return devices.ToArray();
        }
        Dictionary<string,string> Preferences() {
            if(File.Exists(preferences)) {
                try {
                    return new JavaScriptSerializer().Deserialize<Dictionary<string,string>>(File.ReadAllText(preferences))
                        ??new Dictionary<string,string>();
                } catch(Exception ex) { Notice="Could not load camera preferences. "+ex.Message; }
            }
            return new Dictionary<string,string>();
        }
        public List<CameraAdjustment> Adjustments() {
            if(!Streaming) return new List<CameraAdjustment>();
            try {return CameraAdjustment.Discover(device.VideoDeviceController);}
            catch(System.Runtime.InteropServices.COMException) {return new List<CameraAdjustment>();}
        }

        public async Task Start(string id) {
            cameraId=id;
            device=new MediaCapture();
            await device.InitializeAsync(new MediaCaptureInitializationSettings {
                VideoDeviceId=id, StreamingCaptureMode=StreamingCaptureMode.Video,
                MemoryPreference=MediaCaptureMemoryPreference.Cpu
            });
            var modes=new List<VideoMode>();
            foreach(var source in device.FrameSources.Values) {
                var stream=source.Info.MediaStreamType;
                if(source.Info.SourceKind!=MediaFrameSourceKind.Color ||
                   (stream!=MediaStreamType.VideoPreview && stream!=MediaStreamType.VideoRecord)) continue;
                foreach(var f in source.SupportedFormats) {
                    if(f.VideoFormat==null) continue;
                    modes.Add(new VideoMode {
                        Source=source,Format=f,Width=(int)f.VideoFormat.Width,Height=(int)f.VideoFormat.Height,
                        Numerator=f.FrameRate?.Numerator??0,Denominator=f.FrameRate?.Denominator??0,
                        Codec=f.Subtype,Stream=stream==MediaStreamType.VideoPreview?"Preview":"Record"
                    });
                }
            }
            Preferences().TryGetValue(id,out string saved);
            Modes=VideoMode.Order(modes,saved);
            if(Modes.Length==0) throw new InvalidOperationException("No supported color camera modes.");
            Exception last=null;
            foreach(var mode in VideoMode.Startup(Modes)) {
                try {
                    await Open(mode);
                    if(last!=null || (saved!=null && saved!=mode.Key))
                        Notice="Preferred format unavailable. Check Camera settings.";
                    return;
                } catch(Exception e) { last=e; }
            }
            throw new InvalidOperationException("No usable camera stream. "+last?.Message);
        }

        async Task Open(VideoMode mode) {
            if(disposed) throw new ObjectDisposedException("Camera");
            await mode.Source.SetFormatAsync(mode.Format);
            var candidate=await device.CreateFrameReaderAsync(mode.Source,MediaEncodingSubtypes.Bgra8);
            try {
                var status=await candidate.StartAsync();
                if(status!=MediaFrameReaderStartStatus.Success)
                    throw new InvalidOperationException("Camera refused the format ("+status+").");
                // Some drivers accept a format but deliver another size or no video.
                for(int tries=0;tries<60;tries++) {
                    if(disposed) throw new ObjectDisposedException("Camera");
                    using(var frame=candidate.TryAcquireLatestFrame())
                    using(var image=frame?.VideoMediaFrame?.SoftwareBitmap) {
                        if(image!=null) {
                            if(image.PixelWidth!=mode.Width || image.PixelHeight!=mode.Height)
                                throw new InvalidOperationException($"Received {image.PixelWidth} x {image.PixelHeight} instead.");
                            reader=candidate;
                            Active=mode;
                            stamp=null;
                            return;
                        }
                    }
                    await Task.Delay(60);
                }
                throw new TimeoutException("No image arrived in this mode.");
            } finally { if(reader!=candidate) candidate.Dispose(); }
        }

        public async Task Switch(VideoMode requested) {
            if(requested==Active) return;
            var old=Active;
            var previous=reader;
            reader=null;
            try {
                try { await previous.StopAsync(); }
                finally { previous.Dispose(); }
                await Open(requested);
            } catch(Exception e) {
                try { await Open(old); }
                catch {throw new InvalidOperationException("Camera stopped. Restart it with another mode. "+e.Message);}
                throw new InvalidOperationException("Restored the previous format. "+e.Message);
            }
            var prefs=Preferences();
            prefs[cameraId]=requested.Key;
            try {
                Directory.CreateDirectory(Path.GetDirectoryName(preferences));
                File.WriteAllText(preferences,new JavaScriptSerializer().Serialize(prefs));
                Notice=null;
            } catch(Exception ex) {
                Notice="Mode changed but could not be saved. "+ex.Message;
                throw new InvalidOperationException(Notice,ex);
            }
        }

        public Frame Latest() {
            using(var frame=reader.TryAcquireLatestFrame())
            using(var image=frame?.VideoMediaFrame?.SoftwareBitmap) {
                if(image==null || (stamp.HasValue && frame.SystemRelativeTime==stamp)) return null;
                stamp=frame.SystemRelativeTime;
                int w=image.PixelWidth,h=image.PixelHeight;
                var buffer=new byte[checked(w*h*4)];
                image.CopyToBuffer(buffer.AsBuffer());
                return new Frame(w,h,buffer);
            }
        }
        public void Dispose() { disposed=true;reader?.Dispose();device?.Dispose(); }
    }
}
