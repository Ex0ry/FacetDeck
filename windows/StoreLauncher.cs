using System;
using System.IO;
using System.Diagnostics;
using System.Windows.Forms;
using System.Reflection;

[assembly: AssemblyTitle("FacetDeck")]
[assembly: AssemblyProduct("FacetDeck")]
[assembly: AssemblyVersion("0.2.1.0")]

class StoreLauncher {
    [STAThread]
    static int Main(string[] args) {
        try {
            string root = AppDomain.CurrentDomain.BaseDirectory;
            string python = Path.Combine(root, @"runtime\pythonw.exe");
            var start = new ProcessStartInfo(python, "-I -B -m facetdeck.viewer");
            start.WorkingDirectory = root;
            start.UseShellExecute = false;
            if (args.Length > 0) {
                start.Arguments += " \"" + Path.GetFullPath(args[0]) + "\"";
            }
            using (Process child = Process.Start(start)) {
                child.WaitForExit();
                if (child.ExitCode != 0) {
                    MessageBox.Show("FacetDeck exited with code " + child.ExitCode, "FacetDeck");
                }
                return child.ExitCode;
            }
        } catch (Exception ex) {
            MessageBox.Show(ex.Message, "FacetDeck");
            return 1;
        }
    }
}
