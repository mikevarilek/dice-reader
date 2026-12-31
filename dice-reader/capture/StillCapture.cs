using System;

namespace Dice {
    // Timestamp fresh exposures after acquisition. Never accept the last preview
    // just because time passed while the driver or the UI was blocked.
    sealed class StillCapture {
        readonly long requested;
        long last, since;
        int samples;
        Frame anchor;
        TrayDetail detail;
        System.Drawing.Size size;
        public StillCapture(long now) { requested=now; }
        public bool Expired(long now) => now-requested>=8000;

        public bool Ready(Frame frame,long now) {
            if(frame==null || Expired(now) || now-requested<800) return false;
            var thumb=frame.Sample(frame.Full,240,160);
            if(anchor==null || now<=last || now-last>400 || size!=frame.Full.Size || Changed(anchor,thumb) || detail.Changed(frame)) {
                detail=new TrayDetail(frame);
                anchor=thumb;size=frame.Full.Size;since=now;samples=0;
            }
            last=now;
            return ++samples>=4 && now-since>=500;
        }

        internal static bool Changed(Frame a,Frame b) {
            // Local tiles catch a moving die even on a largely blank desk.
            int[] changed=new int[15*10];
            int total=0;
            int floor=TrayDetail.NoiseFloor(a.Data,b.Data,4,45,out int blue,out int green,out int red);
            for(int y=0;y<a.H;y++) for(int x=0;x<a.W;x++) {
                int i=(y*a.W+x)*4;
                int delta=Math.Abs(b.Data[i]-a.Data[i]-blue)+Math.Abs(b.Data[i+1]-a.Data[i+1]-green)
                          +Math.Abs(b.Data[i+2]-a.Data[i+2]-red);
                if(delta>floor && (++total>260 || ++changed[(y/16)*15+x/16]>18))return true;
            }
            return false;
        }
    }
}
