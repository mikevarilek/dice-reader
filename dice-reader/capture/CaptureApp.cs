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
                    return Path.Combine(root.FullName,"local-data","captures");
            }
            return null;
        }

        internal void ConfigureStorage() { captureRoot=CheckoutCaptures(Root); }
    }

    static class CaptureApp {
        [STAThread]
        static int Main(string[] args) {
            if(args.Length>0 && args[0]=="--read")return Program.Main(args);
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            try {
                using(var form=new ReaderForm(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"marks.onnx"))) {
                    form.ConfigureStorage();
                    bool preview=args.Length==2 && args[0]=="--preview";
                    form.EnableCapture(preview);
                    if(preview) {
                        form.ShowInTaskbar=false;
                        form.StartPosition=FormStartPosition.Manual;
                        form.Location=new Point(-10000,-10000);
                        form.Show();Application.DoEvents();
                        using(var bmp=new Bitmap(form.Width,form.Height)) {
                            form.DrawToBitmap(bmp,new Rectangle(Point.Empty,bmp.Size));
                            bmp.Save(args[1],System.Drawing.Imaging.ImageFormat.Png);
                        }
                    } else Application.Run(form);
                }
                return 0;
            } catch(Exception ex) {
                if(args.Length==2 && args[0]=="--preview")File.WriteAllText(args[1]+".log",ex.ToString());
                else MessageBox.Show(ex.Message,"Dice Reader");
                return 1;
            }
        }
    }

}
