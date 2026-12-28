using System;
using System.IO;
using System.Diagnostics;
using System.Windows.Forms;
using System.Reflection;

[assembly: AssemblyTitle("FacetDeck")]
[assembly: AssemblyProduct("FacetDeck")]
[assembly: AssemblyDescription("FacetDeck")]
[assembly: AssemblyVersion("1.0.0.0")]

class Launcher {
    [STAThread]
    static void Main(string[] args) {
        string root = AppDomain.CurrentDomain.BaseDirectory;
        string model = args.Length > 0 ? Path.GetFullPath(args[0]) : "";
        try {
            var start = new ProcessStartInfo(Path.Combine(root, @".venv\Scripts\pythonw.exe"));
            start.WorkingDirectory = root;
            start.UseShellExecute = false;
            start.Arguments = "-E -s \"" + Path.Combine(root, "viewer.py") + "\" \"" + model + "\"";
            Process.Start(start);
        } catch (Exception ex) {
            MessageBox.Show(ex.Message, "FacetDeck");
        }
    }
}
