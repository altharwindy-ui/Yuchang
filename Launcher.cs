using System;
using System.IO;
using System.IO.Compression;
using System.Diagnostics;
using System.Reflection;
using System.Windows.Forms;

class Launcher {
    [STAThread]
    static int Main() {
        try {
            var app = Assembly.GetExecutingAssembly();
            var root = Path.GetDirectoryName(app.Location);
            var folder = Path.Combine(root, ".yuchang", app.ManifestModule.ModuleVersionId.ToString("N"));
            Directory.CreateDirectory(folder);
            using (var zip = new ZipArchive(app.GetManifestResourceStream("pond.zip"))) {
                foreach (var entry in zip.Entries) {
                    if (entry.Name != entry.FullName || entry.Name.Length == 0) throw new InvalidDataException();
                    var target = Path.Combine(folder, entry.Name);
                    using (var input = entry.Open())
                    using (var buffer = new MemoryStream()) {
                        input.CopyTo(buffer);
                        var data=buffer.ToArray();
                        if (!File.Exists(target) || !System.Linq.Enumerable.SequenceEqual(File.ReadAllBytes(target),data))
                            File.WriteAllBytes(target,data);
                    }
                }
            }
            var python = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                @"Programs\CodexPythonRuntime\python.exe");
            var args = "-B \"" + Path.Combine(folder,"console.py") + "\"";
            if (!File.Exists(python)) {
                python=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Windows),"py.exe");
                args="-3.12 "+args;
            }
            var start=new ProcessStartInfo(python,args) {
                UseShellExecute=false, CreateNoWindow=true, WorkingDirectory=root,
                RedirectStandardError=true, StandardErrorEncoding=System.Text.Encoding.UTF8
            };
            start.EnvironmentVariables["PYTHONIOENCODING"]="utf-8";
            using (var process=Process.Start(start)) {
                var message=process.StandardError.ReadToEnd();
                process.WaitForExit();
                if (process.ExitCode!=0) throw new Exception(message);
            }
            return 0;
        } catch (Exception e) {
            MessageBox.Show(e.Message,"Yuchang",MessageBoxButtons.OK,MessageBoxIcon.Error);
            return 1;
        }
    }
}
