using System;
using System.IO;
using System.Windows.Forms;
using System.Diagnostics;
using System.Reflection;
[assembly: AssemblyTitle("光选 · 本地选片")]
[assembly: AssemblyProduct("光选")]
[assembly: AssemblyVersion("2.2.0.2")]
class Launcher {
    [STAThread] static int Main() {
        try {
            string root=AppDomain.CurrentDomain.BaseDirectory;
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
