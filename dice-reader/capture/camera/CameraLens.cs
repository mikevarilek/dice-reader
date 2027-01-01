using System;
using System.Drawing;
using Windows.Media.Capture.Frames;
using Windows.Media.Devices;
using Windows.Media.Devices.Core;

namespace Dice {
    sealed partial class Camera {
        internal AngleGuide FrameLens {get;private set;}
        int attempts;

        internal void ResetLens() {
            FrameLens=null;
            attempts=0;
        }

        // Some drivers start attaching calibration only after video has settled.
        // Never request another frame or run a device control query on a video tick.
        void ObserveLens(MediaFrameReference frame) {
            if(attempts>=32)return;
            attempts++;
            try {
                var lens=DriverLens.Intrinsics(Active,frame.VideoMediaFrame.CameraIntrinsics,"driver_frame");
                if(lens!=null) {FrameLens=lens;attempts=0;}
            } catch(Exception) { /* Lens metadata is optional. */ }
        }

        internal AngleGuide FindLens(out bool estimated) {
            if(FrameLens==null)attempts=0;
            return DriverLens.Find(new Size(Active.Width,Active.Height),FrameLens,
                ()=>DriverLens.Intrinsics(Active,Active.Source.TryGetCameraIntrinsics(Active.Format),"driver_format"),
                (id,size)=>DriverLens.Get(device.VideoDeviceController,id,size),out estimated);
        }
    }

    static class DriverLens {
        // ksmedia.h, KSPROPERTY_CAMERACONTROL_EXTENDED_FIELDOFVIEW2 and FIELDOFVIEW.
        internal const uint DiagonalId=46, FocalId=15;
        const int Header=32;
        static readonly Guid ExtendedCamera=new Guid("1CB79112-C0D2-4213-9CA6-CD4FDB927972");

        internal static AngleGuide Intrinsics(VideoMode mode,CameraIntrinsics lens,string source) {
            if(lens==null || lens.ImageWidth!=mode.Width || lens.ImageHeight!=mode.Height)return null;
            var f=lens.FocalLength;
            var c=lens.PrincipalPoint;
            return AngleGuide.Calibrated(new Size(mode.Width,mode.Height),f.X,f.Y,c.X,c.Y,source);
        }

        internal static byte[] Get(VideoDeviceController controller,uint id,uint size) {
            // Read-only KSPROPERTY. Ask for the current value, never the list of
            // supported stops or the manufacturer's default.
            var request=new byte[24];
            ExtendedCamera.ToByteArray().CopyTo(request,0);
            BitConverter.GetBytes(id).CopyTo(request,16);
            request[20]=1; // KSPROPERTY_TYPE_GET
            var result=controller.GetDevicePropertyByExtendedId(request,null);
            if(result.Status==VideoDeviceControllerGetDevicePropertyStatus.MaxPropertyValueSizeRequired)
                result=controller.GetDevicePropertyByExtendedId(request,size);
            return result.Value as byte[];
        }

        internal static AngleGuide Find(Size sensor,AngleGuide frame,Func<AngleGuide> format,
                                        Func<uint,uint,byte[]> read,out bool estimated) {
            estimated=false;
            if(frame?.Sensor==sensor)return frame;
            try {
                var mode=format();
                if(mode?.Sensor==sensor)return mode;
            } catch(Exception) { /* Older drivers may expose only a filter control. */ }
            foreach(uint id in new[]{DiagonalId,FocalId}) {
                try {
                    uint size=id==DiagonalId?Header+8u:Header+16u;
                    var bytes=read(id,size);
                    // KSCAMERA_EXTENDEDPROP_HEADER, version 1, filter scope, success.
                    if(bytes==null || bytes.Length<size || BitConverter.ToUInt32(bytes,0)!=1 ||
                        BitConverter.ToUInt32(bytes,4)!=uint.MaxValue || BitConverter.ToUInt32(bytes,8)!=size ||
                        BitConverter.ToUInt32(bytes,12)!=0)continue;
                    double value=BitConverter.ToUInt32(bytes,Header);
                    // The newer control gives a native diagonal. The older control
                    // gives 35 mm equivalents for a 36 x 24 mm aperture.
                    var lens=id==DiagonalId ? AngleGuide.FromField(sensor,value,true,"driver_diagonal_estimate") :
                        AngleGuide.Calibrated(sensor,sensor.Width*value/36,
                            sensor.Height*(double)BitConverter.ToUInt32(bytes,Header+4)/24,
                            sensor.Width*.5,sensor.Height*.5,"driver_35mm_estimate");
                    if(lens!=null) {estimated=true;return lens;}
                } catch(Exception) { /* Unsupported controls can fail independently. */ }
            }
            return null;
        }
    }
}
