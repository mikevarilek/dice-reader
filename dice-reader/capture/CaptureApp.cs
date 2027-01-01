using System;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Windows.Forms;

namespace Dice {
    sealed partial class ReaderForm {
        // Tests and copies launched outside a checkout retain their isolated or
        // per-user storage. The working directory of a Windows shortcut can vary.
        string captureRoot;
        internal string CaptureRoot => captureRoot ?? Path.Combine(Local,"captures");

        internal static string CheckoutCaptures(string applicationFolder) {
            var root = new DirectoryInfo(applicationFolder);
            for(; root!=null; root=root.Parent) {
                if(File.Exists(Path.Combine(root.FullName,"dice-reader","learning","capture_loop.py")) &&
                   File.Exists(Path.Combine(root.FullName,"dice-reader","release","build_capture.py")))
                    return Path.Combine(root.FullName,"local-data","incoming");
            }
            return null;
        }

        // A reviewer can run while the editor is open. Pin the folder until Save or Cancel.
        bool editingSnapshot;
        FileStream editLease;
        void PublishPrediction(string path,string json) {
            if(editingSnapshot)
                editLease=new FileStream(Path.Combine(Path.GetDirectoryName(path),"editing"),
                    FileMode.CreateNew,FileAccess.Write,FileShare.None,1,FileOptions.DeleteOnClose);
            string tmp=path+".tmp";
            File.WriteAllText(tmp,json);
            File.Move(tmp,path);
        }

        internal void ConfigureStorage() { captureRoot=CheckoutCaptures(Root); }
    }

    static class CaptureApp {
        static int ReadAutomatic(string[] args) {
            if(args.Length!=3)return 1;
            var image=Frame.Load(args[1]);
            using(var detector=DieLocator.Bundled(AppDomain.CurrentDomain.BaseDirectory))
            using(var reader=new PolyReader(AppDomain.CurrentDomain.BaseDirectory)) {
                var roll=AutomaticReader.Single(image,null,reader.PredictLocated,detector.Locate);
                var result=new {total=roll.Total,dice=roll.Dice.Select(d=>new {
                    dice_type=d.Accepted?"d"+d.Sides:null,value=d.Accepted?(int?)d.Guess:null})};
                using(var file=new StreamWriter(new FileStream(args[2],FileMode.CreateNew,FileAccess.Write)))
                    file.Write(new System.Web.Script.Serialization.JavaScriptSerializer().Serialize(result));
                return roll.Total.HasValue?0:2;
            }
        }

        [STAThread]
        static int Main(string[] args) {
            if(args.Length>0 && args[0]=="--read")return Program.Main(args);
            var startup=System.Diagnostics.Stopwatch.StartNew();
            ReaderLog log=null;
            bool preview=args.Length==2 && args[0]=="--preview";
            bool interactive=!preview && !(args.Length>0 && args[0]=="--auto-read");
            bool enabled=interactive && Environment.GetEnvironmentVariable("DICE_READER_DIAGNOSTICS")!="0";
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            try {
                if(args.Length>0 && args[0]=="--auto-read")return ReadAutomatic(args);
                using(var form=new ReaderForm(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"marks.onnx"))) {
                    form.ConfigureStorage();
                    if(enabled) {
                        log=form.StartDiagnostics(startup.ElapsedMilliseconds);
                        AppDomain.CurrentDomain.UnhandledException+=(s,e)=>{
                            if(e.ExceptionObject is Exception failure)log.Error("unhandled",failure);
                            log.Dispose();
                        };
                    }
                    form.EnableCapture(preview);
                    if(log!=null) {
                        var health=new Timer {Interval=5000};
                        health.Tick+=(s,e)=>{
                            if(!log.Failed)return;
                            form.Text="Dice Reader | Local diagnostics unavailable";
                            health.Stop();
                        };
                        form.Disposed+=(s,e)=>health.Dispose();
                        health.Start();
                    }
                    if(preview) {
                        form.ShowInTaskbar=false;
                        form.StartPosition=FormStartPosition.Manual;
                        form.Location=new Point(-10000,-10000);
                        form.Show();Application.DoEvents();
                        using(var bmp=new Bitmap(form.Width,form.Height)) {
                            form.DrawToBitmap(bmp,new Rectangle(Point.Empty,bmp.Size));
                            bmp.Save(args[1],System.Drawing.Imaging.ImageFormat.Png);
                        }
                    } else {
                        log?.Event("ready",data:new {startup_ms=startup.ElapsedMilliseconds});
                        Application.Run(form);
                        log?.Event("closed");
                    }
                }
                return 0;
            } catch(Exception ex) {
                if(args.Length>0 && args[0]=="--auto-read")return 1;
                if(args.Length==2 && args[0]=="--preview")File.WriteAllText(args[1]+".log",ex.ToString());
                else {
                    if(enabled && log==null) {
                        var incoming=ReaderForm.CheckoutCaptures(AppDomain.CurrentDomain.BaseDirectory);
                        var root=incoming==null ? Path.Combine(Environment.GetFolderPath(
                            Environment.SpecialFolder.LocalApplicationData),"DiceReader") : Path.GetDirectoryName(incoming);
                        log=new ReaderLog(Path.Combine(root,"diagnostics"),Guid.NewGuid().ToString("N"),null);
                    }
                    log?.Error("application",ex);
                    MessageBox.Show(ex.Message,"Dice Reader");
                }
                return 1;
            } finally {log?.Dispose();}
        }
    }

}
