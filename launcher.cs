using System;
using System.IO;
using System.Windows.Forms;
using System.Diagnostics;
using System.Reflection;
using System.Web.Script.Serialization;
using System.Collections.Generic;
[assembly: AssemblyTitle("光选 · 本地选片")]
[assembly: AssemblyProduct("光选")]
[assembly: AssemblyVersion("2.3.0.0")]
class Launcher {
    [STAThread] static int Main() {
        try {
            string root=AppDomain.CurrentDomain.BaseDirectory;
            // Older shortcuts follow a successfully prepared newer sibling installation.
            string pointer=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"GuangXuan","Portable","current-install.json");
            try {
                if(File.Exists(pointer) && new FileInfo(pointer).Length<8192) {
                    var info=new JavaScriptSerializer().Deserialize<Dictionary<string,string>>(File.ReadAllText(pointer));
                    Version next;
                    string exe=Path.GetFullPath(info["exe"]);
                    string destination=Path.GetDirectoryName(exe);
                    string parent=Directory.GetParent(root.TrimEnd(Path.DirectorySeparatorChar)).FullName;
                    var own=Assembly.GetExecutingAssembly().GetName().Version;
                    if(Version.TryParse(info["version"],out next) && next>new Version(own.Major,own.Minor,own.Build)
                        && String.Equals(Path.GetFileName(exe),"光选.exe",StringComparison.OrdinalIgnoreCase)
                        && String.Equals(Directory.GetParent(destination).FullName,parent,StringComparison.OrdinalIgnoreCase)
                        && !String.Equals(destination,root.TrimEnd(Path.DirectorySeparatorChar),StringComparison.OrdinalIgnoreCase)
                        && (File.GetAttributes(destination)&FileAttributes.ReparsePoint)==0
                        && File.Exists(exe) && File.Exists(Path.Combine(destination,"runtime","pythonw.exe"))
                        && File.Exists(Path.Combine(destination,"app","desktop.py"))) {
                        Process.Start(new ProcessStartInfo(exe){UseShellExecute=false,WorkingDirectory=destination});
                        return 0;
                    }
                }
            } catch { /* A stale pointer must never prevent the original installation opening. */ }
            string runtime=Path.Combine(root,"runtime","pythonw.exe");
            string entry=Path.Combine(root,"app","desktop.py");
            if(!File.Exists(runtime)||!File.Exists(entry)) throw new Exception("请先完整解压，再从解压后的文件夹启动光选。");
            var start=new ProcessStartInfo(runtime,"-I -B -X utf8 \""+entry+"\"");
            start.WorkingDirectory=root;
            start.UseShellExecute=false;
            start.EnvironmentVariables["PATH"]=Path.Combine(root,"runtime")+";"+Environment.SystemDirectory+";"+Environment.GetFolderPath(Environment.SpecialFolder.Windows);
            foreach(string key in new[]{"TCL_LIBRARY","TK_LIBRARY","PYTHONHOME","PYTHONPATH"}) start.EnvironmentVariables.Remove(key);
            using(var p=Process.Start(start)) {
                p.WaitForExit();
                if(p.ExitCode!=0) throw new Exception("运行环境异常（"+p.ExitCode+"）。请检查解压是否完整，或安装 Microsoft Visual C++ 2015–2022 x64 运行库后重试。");
            }
            return 0;
        } catch(Exception e) {MessageBox.Show(e.Message,"光选 · 启动失败",MessageBoxButtons.OK,MessageBoxIcon.Error);return 1;}
    }
}
