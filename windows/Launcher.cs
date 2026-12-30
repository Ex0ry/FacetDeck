using System;
using System.IO;
using System.Diagnostics;
using System.Windows.Forms;
using System.Reflection;

[assembly: AssemblyTitle("FacetDeck")]
[assembly: AssemblyProduct("FacetDeck")]
[assembly: AssemblyDescription("FacetDeck")]
[assembly: AssemblyVersion("0.5.0.0")]

class Launcher {
    [STAThread]
    static void Main(string[] args) {
        string root = AppDomain.CurrentDomain.BaseDirectory;
        try {
            var start = new ProcessStartInfo(Path.Combine(root, @".venv\Scripts\pythonw.exe"));
            start.WorkingDirectory = root;
            start.UseShellExecute = false;
            start.CreateNoWindow = true;
            start.WindowStyle = ProcessWindowStyle.Hidden;
            start.Arguments = "-E -s -B -m facetdeck.viewer";
            using (Process child = OpenRequest.Start(start, args)) {
                if (child != null && child.HasExited && child.ExitCode != 0) {
                    MessageBox.Show("FacetDeck could not start. Check the installation and %LOCALAPPDATA%\\FacetDeck\\error.log. Exit code: " + child.ExitCode, "FacetDeck");
                }
            }
        } catch (Exception ex) {
            MessageBox.Show(ex.Message, "FacetDeck");
        }
    }
}
