using System.IO;

namespace Dice {
    sealed partial class ReaderForm {
        // Tests and copies launched outside a checkout retain their isolated or
        // per-user storage. The working directory of a Windows shortcut can vary.
        string captureRoot;
        string DataRoot => captureRoot==null ? Local : Path.GetDirectoryName(captureRoot);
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

        internal void ConfigureStorage() { captureRoot=CheckoutCaptures(Root); }
    }
}
