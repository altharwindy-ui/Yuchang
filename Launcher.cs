using System;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Diagnostics;
using System.Windows.Forms;
using System.Text;

class Launcher {
    static string Extract(Assembly app, string root) {
        var dest=Path.Combine(root,".yuchang",app.ManifestModule.ModuleVersionId.ToString("N"));
        if (File.Exists(Path.Combine(dest,".ready"))) return dest;
        var tmp=dest+"-"+Guid.NewGuid().ToString("N");
        Directory.CreateDirectory(tmp);
        using (var zip=new ZipArchive(app.GetManifestResourceStream("pond.zip"))) {
            foreach (var entry in zip.Entries) {
                var path=Path.GetFullPath(Path.Combine(tmp,entry.FullName));
                if (!path.StartsWith(tmp+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase))
                    throw new InvalidDataException(entry.FullName);
                Directory.CreateDirectory(Path.GetDirectoryName(path));
                using (var src=entry.Open())
                using (var output=new FileStream(path,FileMode.CreateNew,FileAccess.Write)) src.CopyTo(output);
            }
        }
        Directory.CreateDirectory(Path.Combine(tmp,"maafw","plugins"));
        File.WriteAllText(Path.Combine(tmp,".ready"),"Yuchang");
        try { Directory.Move(tmp,dest); }
        catch (IOException) { if (!File.Exists(Path.Combine(dest,".ready"))) throw; }
        return dest;
    }
    [STAThread]
    static int Main(string[] args) {
        var app=Assembly.GetExecutingAssembly();
        var root=Path.GetDirectoryName(app.Location);
        bool test=args.Length==1 && args[0]=="--self-test";
        string option=args.Length==1?args[0]:"";
        bool worker=option=="--run-walk" || option=="--run-fish" || option=="--run-check";
        try {
            if(option=="--request-walk" || option=="--request-fish" || option=="--request-check"){
                var request=new ProcessStartInfo(app.Location,option.Replace("--request-","--run-")){
                    WorkingDirectory=root,UseShellExecute=true,Verb="runas"
                };
                try {
                    using(var task=Process.Start(request)){
                        task.WaitForExit();
                        return task.ExitCode;
                    }
                } catch(System.ComponentModel.Win32Exception ex){
                    return ex.NativeErrorCode==1223?1223:1;
                }
            }
            var folder=Extract(app,root);
            var python=Path.Combine(folder,"python","python.exe");
            var command="-B -X utf8 \""+Path.Combine(folder,test?"selftest.py":"console.py")+"\"";
            var start=new ProcessStartInfo(python,command) {
                UseShellExecute=false,CreateNoWindow=true,WorkingDirectory=root,
                RedirectStandardError=true,StandardErrorEncoding=Encoding.UTF8,
                RedirectStandardOutput=test
            };
            if(worker){
                if(File.Exists(Path.Combine(root,"stop.flag")))return 0;
                string mode=option=="--run-check"?"walk 12":option.Substring(6);
                start.Arguments="-B -X utf8 \""+Path.Combine(folder,"pond.py")+"\" "+mode;
                start.RedirectStandardOutput=true;
            }
            var env=start.EnvironmentVariables;
            env["YUCHANG_EXE"]=app.Location;
            env["MAAPETIT_ROOT"]=folder;
            env["MAAFW_BINARY_PATH"]=Path.Combine(folder,"maafw");
            env["TCL_LIBRARY"]=Path.Combine(folder,"tcl","tcl8.6");
            env["TK_LIBRARY"]=Path.Combine(folder,"tcl","tk8.6");
            env["PATH"]=Path.Combine(folder,"python")+";"+env["MAAFW_BINARY_PATH"]+";"+Environment.SystemDirectory+";"+Environment.GetFolderPath(Environment.SpecialFolder.Windows);
            using(var process=Process.Start(start)){
                if(worker){process.BeginOutputReadLine();process.BeginErrorReadLine();process.WaitForExit();return process.ExitCode;}
                var stdout=test?process.StandardOutput.ReadToEndAsync():null;
                var stderr=process.StandardError.ReadToEnd();
                process.WaitForExit();

                if(test)File.WriteAllText(Path.Combine(root,"selftest.log"),stdout.Result+stderr);
                else if(process.ExitCode!=0)throw new Exception(stderr);
                return process.ExitCode;
            }
        } catch(Exception ex){
            if(test)File.WriteAllText(Path.Combine(root,"selftest.log"),ex.ToString());
            else MessageBox.Show(ex.Message,"Yuchang",MessageBoxButtons.OK,MessageBoxIcon.Error);
            return 1;
        }
    }
}
