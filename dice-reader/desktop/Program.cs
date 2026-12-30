using System;
using System.IO;
using System.Drawing;
using System.Drawing.Imaging;
using System.Windows.Forms;

namespace Dice {
    static class Program {
        [STAThread]
        public static int Main(string[] args) {
            bool smoke=args.Length==2 && args[0]=="--preview";
            bool read=args.Length>0 && args[0]=="--read";
            try {
                if(read)return FileReader.Run(AppDomain.CurrentDomain.BaseDirectory,args);
                Application.EnableVisualStyles();
                Application.SetCompatibleTextRenderingDefault(false);
                using(var form=new ReaderForm(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"marks.onnx"))) {
                    if(smoke) {
                        form.ShowInTaskbar=false;
                        form.StartPosition=FormStartPosition.Manual;
                        form.Location=new Point(-10000,-10000);
                        form.Show();
                        form.PerformLayout();
                        Application.DoEvents();
                        using(var b=new Bitmap(form.Width,form.Height)) {
                            form.DrawToBitmap(b,new Rectangle(Point.Empty,b.Size));
                            b.Save(args[1],ImageFormat.Png);
                        }
                    } else Application.Run(form);
                }
                return 0;
            } catch(Exception e) {
                if(read) Console.Error.WriteLine(e.Message);
                else if(smoke) File.WriteAllText(args[1]+".log",e.ToString());
                else MessageBox.Show("Dice Reader could not start.\n\n"+e.Message,"Dice Reader");
                return 1;
            }
        }
    }
}
