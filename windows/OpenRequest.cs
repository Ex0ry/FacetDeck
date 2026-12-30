using System;
using System.Diagnostics;
using System.IO;
using System.IO.Pipes;
using System.Security.Principal;
using System.Text;
using System.Threading;

// Explorer may invoke the file association once per selected model. Keep the
// startup marker alive until the first viewer has had time to bind its pipe.
internal static class OpenRequest {
    internal static Process Start(ProcessStartInfo start, string[] args) {
        string[] paths = Array.ConvertAll(args, Path.GetFullPath);
        string name = "FacetDeck-" + Environment.GetEnvironmentVariable("USERNAME");
        bool first;
        using (var marker = new Mutex(false, @"Local\" + name + "-starting", out first)) {
            if (Forward(name, paths, first ? 0 : 10000)) return null;
            foreach (string path in paths) start.Arguments += " \"" + path + "\"";
            Process child = Process.Start(start);
            // Keep the marker while Python starts. The viewer owns its own
            // single-instance lock for direct launches and slower cold starts.
            child.WaitForExit(4000);
            return child;
        }
    }

    private static bool Forward(string name, string[] paths, int timeout) {
        using (var pipe = new NamedPipeClientStream(".", name, PipeDirection.InOut,
                PipeOptions.Asynchronous, TokenImpersonationLevel.Identification)) {
            try {
                pipe.Connect(timeout);
            } catch (TimeoutException) {
                return false;
            } catch (IOException) {
                return false;
            }
            byte[] request = Encoding.UTF8.GetBytes(string.Join("\0", paths) + "\n");
            pipe.Write(request, 0, request.Length);
            // Once sent, never start another viewer for the same request.
            byte[] response = new byte[2];
            int offset = 0;
            while (offset < response.Length) {
                var read = pipe.ReadAsync(response, offset, response.Length - offset);
                if (!read.Wait(10000) || read.Result == 0)
                    throw new IOException("FacetDeck did not confirm the open request.");
                offset += read.Result;
            }
            if (Encoding.ASCII.GetString(response) != "OK")
                throw new IOException("Unexpected reply from FacetDeck.");
            return true;
        }
    }
}
