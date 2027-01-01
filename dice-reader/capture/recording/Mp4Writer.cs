using System;
using System.Runtime.InteropServices;
using System.Threading.Tasks;

namespace Dice {
    // Windows Media Foundation sink writer. One video stream, no audio device.
    // Slot numbers follow the Windows SDK interfaces in mfobjects.h and mfreadwrite.h.
    sealed class Mp4Writer : IDisposable {
        [DllImport("mfplat.dll")] static extern int MFStartup(int version,int flags);
        [DllImport("mfplat.dll")] static extern int MFShutdown();
        [DllImport("mfplat.dll")] static extern int MFCreateMediaType(out IntPtr type);
        [DllImport("mfplat.dll")] static extern int MFCreateMemoryBuffer(int size,out IntPtr buffer);
        [DllImport("mfplat.dll")] static extern int MFCreateSample(out IntPtr sample);
        [DllImport("mfreadwrite.dll",CharSet=CharSet.Unicode,ExactSpelling=true)]
        static extern int MFCreateSinkWriterFromURL(string url,IntPtr stream,IntPtr attributes,out IntPtr writer);

        delegate int Method(IntPtr self);
        delegate int SetGuid(IntPtr self,ref Guid name,ref Guid value);
        delegate int SetNumber(IntPtr self,ref Guid name,int value);
        delegate int SetPair(IntPtr self,ref Guid name,long pair);
        delegate int AddStream(IntPtr self,IntPtr media,out int stream);
        delegate int SetInput(IntPtr self,int stream,IntPtr media,IntPtr attributes);
        delegate int WriteSample(IntPtr self,int stream,IntPtr sample);
        delegate int Lock(IntPtr self,out IntPtr bytes,IntPtr capacity,IntPtr length);
        delegate int SetLength(IntPtr self,int length);
        delegate int SetTime(IntPtr self,long ticks);
        delegate int AddBuffer(IntPtr self,IntPtr buffer);
        static T Slot<T>(IntPtr obj,int slot) where T:Delegate =>
            Marshal.GetDelegateForFunctionPointer<T>(Marshal.ReadIntPtr(Marshal.ReadIntPtr(obj),slot*IntPtr.Size));
        static void Check(int hr) {if(hr<0)Marshal.ThrowExceptionForHR(hr);}
        static void Release(ref IntPtr p) {if(p!=IntPtr.Zero){Marshal.Release(p);p=IntPtr.Zero;}}

        IntPtr writer;
        int stream;
        bool active;
        readonly int width,height,fps;
        readonly byte[] nv12;

        public Mp4Writer(string path,int w,int h,int fps) {
            this.fps=fps;
            if((w|h)%2!=0)throw new ArgumentException("Choose a camera mode with even dimensions.");
            width=w;height=h;
            nv12=new byte[checked(w*h*3/2)];
            Check(MFStartup(0x20070,0));
            active=true;
            try {
                Check(MFCreateSinkWriterFromURL(path,IntPtr.Zero,IntPtr.Zero,out writer));
                MediaType(true);
                MediaType(false);
                Check(Slot<Method>(writer,5)(writer)); // BeginWriting
            } catch {Dispose();throw;}
        }

        void MediaType(bool output) {
            Check(MFCreateMediaType(out var type));
            try {
                // IMFAttributes::SetGUID, SetUINT32, SetUINT64.
                void Id(Guid key,Guid value) => Check(Slot<SetGuid>(type,24)(type,ref key,ref value));
                void Number(Guid key,int value) => Check(Slot<SetNumber>(type,21)(type,ref key,value));
                void Pair(Guid key,int a,int b) => Check(Slot<SetPair>(type,22)(type,ref key,((long)a<<32)|(uint)b));
                Id(new Guid("48eba18e-f8c9-4687-bf11-0a74c9f96a8f"),new Guid("73646976-0000-0010-8000-00aa00389b71"));
                Id(new Guid("f7e34c9a-42e8-4714-b74b-cb29d72c35e5"),
                    new Guid((output?"34363248":"3231564e")+"-0000-0010-8000-00aa00389b71")); // H264 / NV12
                Pair(new Guid("1652c33d-d6b2-4012-b834-72030849a37d"),width,height);
                Pair(new Guid("c459a2e8-3d2c-4e44-b132-fee5156c7bb0"),fps,1);
                Pair(new Guid("c6376a1e-8d0a-4027-be45-6d9a0ad39bb6"),1,1);
                Number(new Guid("e2724bb8-e676-4806-b4b2-a8d6efb44ccd"),2); // progressive
                Number(new Guid("3e23d450-2c75-4d25-a00e-b91670d12327"),1); // BT.709
                Number(new Guid("c21b8ee5-b956-4071-8daf-325edf5cab11"),2); // studio range
                if(output) {
                    Number(new Guid("20332624-fb0d-4d9e-bd0d-cbf6786c102e"),Math.Max(4000000,width*height*5));
                    Check(Slot<AddStream>(writer,3)(writer,type,out stream));
                } else Check(Slot<SetInput>(writer,4)(writer,stream,type,IntPtr.Zero));
            } finally {Release(ref type);}
        }

        // Match the limited-range BT.709 decoder in VideoReplay. Average chroma
        // over each 2x2 block and leave the original BGRA sensor bytes untouched.
        void ConvertPixels(byte[] src) {
            int w=width,h=height;
            Parallel.For(0,h/2,new ParallelOptions {MaxDegreeOfParallelism=4},row=>{
                int chroma=w*h+row*w;
                for(int i=row*2*w,end=i+w;i<end;i+=2) {
                    int red=0,green=0,blue=0;
                    for(int dy=0;dy<=w;dy+=w)
                        for(int j=i+dy;j<=i+dy+1;j++) {
                            int b=src[j*4],g=src[j*4+1],r=src[j*4+2];
                            nv12[j]=(byte)(16+((47*r+157*g+16*b+128)>>8));
                            red+=r;green+=g;blue+=b;
                        }
                    nv12[chroma++]=(byte)(128+((-26*red-87*green+113*blue+512)>>10));
                    nv12[chroma++]=(byte)(128+((112*red-102*green-10*blue+512)>>10));
                }
            });
        }

        internal void Write(Frame image,long ms,long durationMs) {
            if(image.W!=width || image.H!=height)throw new InvalidOperationException("Camera resolution changed.");
            ConvertPixels(image.Data);
            IntPtr buffer=IntPtr.Zero,sample=IntPtr.Zero;
            try {
                Check(MFCreateMemoryBuffer(nv12.Length,out buffer));
                Check(Slot<Lock>(buffer,3)(buffer,out var address,IntPtr.Zero,IntPtr.Zero));
                try {Marshal.Copy(nv12,0,address,nv12.Length);}
                finally {Check(Slot<Method>(buffer,4)(buffer));}
                Check(Slot<SetLength>(buffer,6)(buffer,nv12.Length));
                Check(MFCreateSample(out sample));
                Check(Slot<AddBuffer>(sample,42)(sample,buffer));
                Check(Slot<SetTime>(sample,36)(sample,ms*10000));
                Check(Slot<SetTime>(sample,38)(sample,durationMs*10000));
                Check(Slot<WriteSample>(writer,6)(writer,stream,sample));
            } finally {Release(ref sample);Release(ref buffer);}
        }

        internal void Finish() => Check(Slot<Method>(writer,11)(writer)); // IMFSinkWriter::Finalize
        public void Dispose() {
            Release(ref writer);
            if(active){MFShutdown();active=false;}
        }
    }
}
