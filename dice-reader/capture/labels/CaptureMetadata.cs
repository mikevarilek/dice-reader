using System;
using System.Collections.Generic;
using System.IO;
using System.Drawing;
using System.Linq;
using System.Reflection;
using System.Web.Script.Serialization;
using System.Security.Cryptography;
using Windows.Media.Devices;

[assembly:AssemblyVersion("1.0.0.0")]

namespace Dice {
    // Keep a single immutable projection for the saved image and all subsequent edits.
    readonly struct LensSnapshot {
        readonly AngleGuide lens;
        readonly Point origin;
        internal LensSnapshot(AngleGuide lens,Point origin) {this.lens=lens;this.origin=origin;}
        internal object Metadata => lens?.Metadata;
        internal double? Angle(Rectangle box) => lens?.Angle(box,origin);
    }

    sealed partial class ReaderForm {
        PendingSnapshot PrepareSnapshot() {
            var saved=confirmed??current;
            if(saved==null)throw new InvalidOperationException("No current image");
            var id=Guid.NewGuid().ToString("N");
            var lens=SnapshotLens(saved);
            var data=new {
                session,roll_id=rollId,frame_id=id,source,mode=mode.Text,expected=(int)count.Value,
                manual_boxes=cropped && selections.Count>0,
                sensor_wh=camera==null?null:new[]{cameraSize.Width,cameraSize.Height},
                tray_xywh=trayArea.IsEmpty?null:new[]{trayArea.X,trayArea.Y,trayArea.Width,trayArea.Height},
                camera=camera==null?null:devices.Text,camera_settings=CameraSettings(camera),
                camera_fps=camera?.Active.Fps>0?camera.Active.Fps:(double?)null,
                collection=camera==null?null:"pool",set=camera==null?null:setName,
                reader_version=app.GetName().Version.ToString(),reader_sha256=readerHash,model_sha256=modelHashes,
                format=camera?.Active.Key,width=saved.W,height=saved.H,synthetic=demo,confirmed_frame=confirmed!=null,
                camera_lens=lens.Metadata,live_decision=LiveDecision(lens),
                time=DateTime.UtcNow,total=shown?.Total,decision=shown?.Status,predictions=shown?.Dice.Select(d=>new {
                    box=new[]{d.Box.X,d.Box.Y,d.Box.Width,d.Box.Height},d.Accepted,d.Sides,d.Guess,d.Score,d.Reason,
                    point=new[]{d.Center.X,d.Center.Y},view_angle_deg=lens.Angle(d.Box),evidence=d.Evidence})};
            return new PendingSnapshot(saved,Path.Combine(CaptureRoot,session,id),id,
                new JavaScriptSerializer().Serialize(data),cropped?null:empty,lens,camera!=null);
        }

        // Studio's standalone raw-frame export has no label editor.
        string WriteSnapshot(out Frame saved,out string id) {
            var snapshot=PrepareSnapshot();
            saved=snapshot.Image;
            id=snapshot.Id;
            snapshot.Publish(null);
            return snapshot.Folder;
        }

        LensSnapshot SnapshotLens(Frame image) {
            if(camera==null || image==null || cameraSize.IsEmpty ||
               image.Full.Size!=(trayArea.IsEmpty?cameraSize:trayArea.Size))return default;
            // A measured or entered correction applies even with the rings hidden.
            // Prefer intrinsics attached to the chosen exposure over a newer preview.
            var lens=SameView && guideChoice!=GuideMethod.Camera ? guide :
                image.CaptureLens ?? camera.FindLens(out _) ?? (SameView?guide:null);
            return lens?.Sensor==cameraSize ? new LensSnapshot(lens,GuideOffset) : default;
        }

        readonly Dictionary<string,string> modelHashes;
        static readonly Assembly app=typeof(ReaderForm).Assembly;
        static readonly string readerHash=HashFile(app.Location);

        internal static string HashFile(string path) {
            using(var hash=SHA256.Create())
            using(var stream=File.OpenRead(path))
                return BitConverter.ToString(hash.ComputeHash(stream)).Replace("-","").ToLowerInvariant();
        }
        static Dictionary<string,string> ModelHashes(string folder) =>
            PolyReader.RequiredFiles.Concat(new[]{"marks.onnx","locator.onnx"})
                .ToDictionary(name=>name,name=>HashFile(Path.Combine(folder,name)));

        internal static Dictionary<string,object> CameraSettings(ICameraSettings device) {
            if(device==null)return null;
            var values=new Dictionary<string,object>();
            try {
                foreach(var setting in device.Adjustments())
                    values[setting.Name]=new {value=setting.Value,automatic=setting.Automatic};
                if(device is Camera camera) {
                    var gain=camera.Gain();
                    if(gain!=null)values["Gain"]=gain;
                }
            } catch(Exception) {
                // Controls vary by driver and stream. Missing data is unknown.
            }
            return values;
        }

        // WinRT has no named gain control. Request the optional read-only
        // KSPROPERTY_VIDEOPROCAMP_GAIN defined in the Windows SDK ksmedia.h.
        internal static object Gain(VideoDeviceController driver) {
            var property=new byte[24];
            new Guid("C6E13360-30AC-11d0-A18C-00A0C9118956").ToByteArray().CopyTo(property,0);
            property[16]=9; // KSPROPERTY_VIDEOPROCAMP_GAIN
            property[20]=1; // KSPROPERTY_TYPE_GET
            var result=driver.GetDevicePropertyByExtendedId(property,36);
            if(result.Status!=VideoDeviceControllerGetDevicePropertyStatus.Success ||
               !(result.Value is byte[] bytes) || bytes.Length<36)return null;
            int flags=BitConverter.ToInt32(bytes,28);
            return new {value=BitConverter.ToInt32(bytes,24),automatic=flags==1?(bool?)true:flags==2?false:(bool?)null};
        }
    }
}
