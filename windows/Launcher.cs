using System;
using System.IO;
using System.Diagnostics;
using System.Windows.Forms;
using System.Reflection;

[assembly: AssemblyTitle("FacetDeck")]
[assembly: AssemblyProduct("FacetDeck")]
[assembly: AssemblyDescription("FacetDeck")]
[assembly: AssemblyVersion("0.1.1.0")]

class Launcher {
    [STAThread]
    static void Main(string[] args) {
        string root = AppDomain.CurrentDomain.BaseDirectory;
        string model = args.Length > 0 ? Path.GetFullPath(args[0]) : "";
        try {
            var start = new ProcessStartInfo(Path.Combine(root, @".venv\Scripts\pythonw.exe"));
            start.WorkingDirectory = root;
            start.UseShellExecute = false;
            start.CreateNoWindow = true;
            start.WindowStyle = ProcessWindowStyle.Hidden;
            start.Arguments = "-E -s -B -m facetdeck.viewer \"" + model + "\"";
            using (Process child = Process.Start(start)) {
                if (child.WaitForExit(4000) && child.ExitCode != 0) {
                    MessageBox.Show("FacetDeck could not start. Check the installation and %LOCALAPPDATA%\\FacetDeck\\error.log. Exit code: " + child.ExitCode, "FacetDeck");
                }
            }
        } catch (Exception ex) {
            MessageBox.Show(ex.Message, "FacetDeck");
        }
    }
}
