// Compile as a .NET Framework x64 winexe. Keep the two managed WebView2
// assemblies and the x64 WebView2Loader.dll alongside this executable.
using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Threading.Tasks;
using System.Windows.Forms;
using EventWaitHandle = System.Threading.EventWaitHandle;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

[assembly: AssemblyTitle("光选 · 本地选片")]
[assembly: AssemblyProduct("光选")]

internal static class Program {
    [DllImport("user32.dll")] static extern bool SetProcessDpiAwarenessContext(IntPtr awareness);
    [DllImport("user32.dll")] static extern bool SetProcessDPIAware();

    // window.exe http://127.0.0.1:<port> [launcher-pid [close-event-name]]
    // 0: closed; 2: arguments; 3: WebView2 unavailable; 4: load/runtime failure.
    [STAThread] static int Main(string[] args) {
        Uri home;
        int pid = 0;
        if (args.Length < 1 || args.Length > 3 ||
            !Uri.TryCreate(args[0], UriKind.Absolute, out home) ||
            home.Scheme != "http" || home.Host != "127.0.0.1" || home.Port < 1 ||
            home.UserInfo.Length != 0 || home.PathAndQuery != "/" || home.Fragment.Length != 0 ||
            (args.Length >= 2 && (!int.TryParse(args[1], out pid) || pid <= 0))) return 2;
        try {
            try {
                if (!SetProcessDpiAwarenessContext(new IntPtr(-4))) SetProcessDPIAware();
            } catch (EntryPointNotFoundException) { SetProcessDPIAware(); }
            Application.SetUnhandledExceptionMode(UnhandledExceptionMode.ThrowException);
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            using (var parent = pid == 0 ? null : Process.GetProcessById(pid))
            using (var stop = args.Length == 3 ? EventWaitHandle.OpenExisting(args[2]) : null)
            using (var form = new GalleryWindow(home, parent, stop)) {
                Application.Run(form);
                return form.ExitCode;
            }
        } catch (Exception) { return 3; }
    }
}

internal sealed class GalleryWindow : Form {
    readonly Uri home;
    readonly Process parent;
    readonly Timer watch = new Timer { Interval = 750 };
    readonly Stopwatch startup = new Stopwatch();
    readonly WebView2 view = new WebView2();
    bool loaded, checking, closing;
    internal int ExitCode { get; private set; }

    internal GalleryWindow(Uri home, Process parent, EventWaitHandle stop) {
        this.home = home;
        this.parent = parent;
        Text = "光选 · 正在打开图库…";
        Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        BackColor = Color.FromArgb(25, 28, 32);
        AutoScaleMode = AutoScaleMode.None;
        var area = Screen.FromPoint(Cursor.Position).WorkingArea;
        MinimumSize = new Size(Math.Min(800, area.Width), Math.Min(540, area.Height));
        StartPosition = FormStartPosition.Manual;
        Bounds = Rectangle.Inflate(area, -area.Width / 20, -area.Height / 20);
        WindowState = FormWindowState.Maximized;
        view.Dock = DockStyle.Fill;
        view.DefaultBackgroundColor = BackColor;
        view.CreationProperties = new CoreWebView2CreationProperties {
            UserDataFolder = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                                          "GuangXuan", "Portable", "WebView2"),
            Language = "zh-CN",
            IsInPrivateModeEnabled = true
        };
        Controls.Add(view);
        Shown += Start;
        watch.Tick += delegate {
            if ((parent != null && parent.HasExited) || (stop != null && stop.WaitOne(0))) Finish(0);
            else if (!loaded && startup.Elapsed.TotalSeconds > 30) Finish(4);
        };
        FormClosed += delegate { watch.Dispose(); };
    }

    async void Start(object sender, EventArgs e) {
        startup.Start();
        watch.Start();
        try {
            await view.EnsureCoreWebView2Async(null);
            if (closing || IsDisposed) return;
            view.AllowExternalDrop = false;
            var core = view.CoreWebView2;
            var settings = core.Settings;
            settings.AreDevToolsEnabled = false;
            settings.AreDefaultContextMenusEnabled = false;
            settings.AreBrowserAcceleratorKeysEnabled = false;
            settings.AreDefaultScriptDialogsEnabled = true;
            settings.AreHostObjectsAllowed = false;
            settings.IsWebMessageEnabled = false;
            settings.IsStatusBarEnabled = false;
            settings.IsBuiltInErrorPageEnabled = false;
            settings.IsPasswordAutosaveEnabled = false;
            settings.IsGeneralAutofillEnabled = false;
            core.NewWindowRequested += (s, a) => a.Handled = true;
            core.PermissionRequested += (s, a) => a.State = CoreWebView2PermissionState.Deny;
            core.NavigationStarting += (s, a) => {
                Uri target;
                a.Cancel = !Uri.TryCreate(a.Uri, UriKind.Absolute, out target) || target != home;
            };
            core.NavigationCompleted += (s, a) => {
                if (closing || IsDisposed) return;
                if (!a.IsSuccess || a.HttpStatusCode != 200) { Finish(4); return; }
                loaded = true;
                Text = "光选 · 本地选片";
                view.Focus();
            };
            core.ProcessFailed += (s, a) => {
                if (a.ProcessFailedKind == CoreWebView2ProcessFailedKind.BrowserProcessExited ||
                    a.ProcessFailedKind == CoreWebView2ProcessFailedKind.RenderProcessExited) Finish(4);
            };
            core.WindowCloseRequested += delegate { if (!closing) BeginInvoke(new Action(Close)); };
            core.Navigate(home.AbsoluteUri);
        } catch (Exception) { Finish(3); }
    }

    // Never dispose the control from inside a WebView2 callback.
    void Finish(int code) {
        if (closing || IsDisposed) return;
        closing = true;
        ExitCode = code;
        BeginInvoke(new Action(Close));
    }

    protected override void OnFormClosing(FormClosingEventArgs e) {
        base.OnFormClosing(e);
        if (closing || !loaded || e.CloseReason != CloseReason.UserClosing) {
            closing = true;
            return;
        }
        e.Cancel = true;
        if (!checking) {
            checking = true;
            BeginInvoke(new Action(CheckBeforeClose));
        }
    }

    // Disposing a WebView bypasses 'beforeunload'. Ask the gallery's own
    // listener about pending saves/copies without navigating away from it.
    async void CheckBeforeClose() {
        string result = null;
        try {
            var check = view.ExecuteScriptAsync("window.dispatchEvent(new Event('beforeunload',{cancelable:true}))");
            if (await Task.WhenAny(check, Task.Delay(3000)) == check) result = await check;
        } catch (Exception) { /* If the page is unresponsive, ask before closing. */ }
        if (closing || IsDisposed) return;
        if (result == "true") Finish(0);
        else if (result == "false") {
            MessageBox.Show(this, "正在保存标记或处理文件，请等操作结束后再关闭窗口。",
                            "光选", MessageBoxButtons.OK, MessageBoxIcon.Information);
        } else if (MessageBox.Show(this, "选片页未响应。未保存的标记可能丢失，仍要关闭窗口吗？",
                   "光选", MessageBoxButtons.YesNo, MessageBoxIcon.Warning,
                   MessageBoxDefaultButton.Button2) == DialogResult.Yes) Finish(0);
        checking = false;
    }
}
