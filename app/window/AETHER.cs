// AETHER as a program of its own: one dark window with its own icon, no browser and no console around it.
// It starts app/server.py unseen, shows its page and closes it again together with the window.
//
//     AETHER.exe [--port N] [--root FOLDER]      build it with: python app/window/build.py
//
// C# 5 on purpose: the compiler that is part of Windows builds it, so nothing has to be installed.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

[assembly: AssemblyTitle("AETHER")]
[assembly: AssemblyProduct("AETHER")]
[assembly: AssemblyDescription("AETHER")]
[assembly: AssemblyVersion("1.0.0.0")]

static class Program {
    public static readonly string Home = AppDomain.CurrentDomain.BaseDirectory;
    public static readonly string Lib = Path.Combine(Home, "app", "window", "lib");

    [STAThread]
    static int Main(string[] words) {
        AppDomain.CurrentDomain.AssemblyResolve += delegate(object s, ResolveEventArgs e) {
            string file = Path.Combine(Lib, new AssemblyName(e.Name).Name + ".dll");
            return File.Exists(file) ? Assembly.LoadFrom(file) : null;
        };
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        return Run(words);
    }

    static int Run(string[] words) {
        int at = Array.IndexOf(words, "--port"), port;
        if (at < 0 || at + 1 >= words.Length || !int.TryParse(words[at + 1], out port)) port = 47700;
        if (!File.Exists(Path.Combine(Home, "app", "server.py"))) return Fail("app\\server.py tapılmadı. AETHER.exe AETHER qovluğunun içində qalmalıdır.");
        bool first;
        // A second start only brings the first window forward.
        using (var show = new EventWaitHandle(false, EventResetMode.AutoReset, "Local\\AETHER-" + port, out first)) {
            if (!first) { Native.AllowSetForegroundWindow(-1); show.Set(); return 0; }
            using (var window = new MainWindow(words, port, show)) Application.Run(window);
        }
        return 0;
    }

    public static int Fail(string text) {
        MessageBox.Show(text, "AETHER", MessageBoxButtons.OK, MessageBoxIcon.Warning);
        return 1;
    }

    /// Only web addresses leave AETHER, and they open in the person's own browser.
    public static void Outside(string address) {
        Uri uri;
        if (!Uri.TryCreate(address, UriKind.Absolute, out uri) || uri.Scheme != "http" && uri.Scheme != "https") return;
        try { Process.Start(new ProcessStartInfo(uri.AbsoluteUri) { UseShellExecute = true }); } catch (Exception) { /* no browser: nothing to show it in */ }
    }

    /// One argument quoted the way Windows programs read it back.
    public static string Quote(string word) {
        var text = new StringBuilder("\"");
        int slashes = 0;
        foreach (char c in word) {
            if (c == '\\') { slashes++; continue; }
            text.Append('\\', c == '"' ? slashes * 2 + 1 : slashes).Append(c);
            slashes = 0;
        }
        return text.Append('\\', slashes * 2).Append('"').ToString();
    }
}

static class Native {
    [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr window, int what, ref int value, int size);
    [DllImport("user32.dll")] public static extern bool AllowSetForegroundWindow(int process);
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr window);

    /// The title bar takes the page's own colours (Windows 11; older ones keep a plain dark bar).
    public static void Dark(IntPtr window) {
        Set(window, 20, 1);
        Set(window, 35, Color(Look.Back));
        Set(window, 34, 0x25211e);
        Set(window, 36, Color(Look.Soft));
    }

    static void Set(IntPtr window, int what, int value) { try { DwmSetWindowAttribute(window, what, ref value, 4); } catch (DllNotFoundException) { } }
    static int Color(System.Drawing.Color c) { return c.R | c.G << 8 | c.B << 16; }
}

static class Look {
    public static readonly Color Back = Color.FromArgb(3, 4, 5), Soft = Color.FromArgb(147, 164, 159);
    public static readonly Icon Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
}

/// A dark window with a page in it.
class PageWindow : Form {
    protected readonly WebView2 view = new WebView2 { Dock = DockStyle.Fill, DefaultBackgroundColor = Look.Back };
    protected readonly string origin;
    bool full;
    FormWindowState before;

    protected PageWindow(string origin) {
        this.origin = origin;
        Text = "AETHER";
        Icon = Look.Icon;
        BackColor = Look.Back;
        AutoScaleMode = AutoScaleMode.None;
        Controls.Add(view);
        view.KeyDown += Keys_;
    }

    protected override void OnHandleCreated(EventArgs e) { base.OnHandleCreated(e); Native.Dark(Handle); }

    public bool Ours(string address) { return address.StartsWith(origin + "/", StringComparison.OrdinalIgnoreCase); }

    protected async Task Ready(CoreWebView2Environment environment) {
        await view.EnsureCoreWebView2Async(environment);
        CoreWebView2 core = view.CoreWebView2;
        core.Settings.AreDevToolsEnabled = false;
        core.Settings.AreBrowserAcceleratorKeysEnabled = false;
        core.Settings.IsStatusBarEnabled = false;
        core.Settings.IsPasswordAutosaveEnabled = false;
        core.Settings.IsGeneralAutofillEnabled = false;
        core.PermissionRequested += delegate(object s, CoreWebView2PermissionRequestedEventArgs e) {
            // The page asks for the microphone only when its button is pressed.
            e.State = Ours(e.Uri) && e.PermissionKind == CoreWebView2PermissionKind.Microphone ? CoreWebView2PermissionState.Allow : CoreWebView2PermissionState.Deny;
            e.Handled = true;
        };
        core.NavigationStarting += delegate(object s, CoreWebView2NavigationStartingEventArgs e) {
            if (Ours(e.Uri) || e.Uri == "about:blank") return;
            e.Cancel = true;
            Program.Outside(e.Uri);
        };
        core.NewWindowRequested += async delegate(object s, CoreWebView2NewWindowRequestedEventArgs e) {
            e.Handled = true;
            if (!Ours(e.Uri)) { Program.Outside(e.Uri); return; }
            using (e.GetDeferral()) {
                var file = new FileWindow(origin, Title(e.Uri));
                file.Show();
                await file.Start(environment);
                e.NewWindow = file.Core;
            }
        };
        core.ContainsFullScreenElementChanged += delegate { Full(core.ContainsFullScreenElement); }; // the player's own button
        core.ContextMenuRequested += delegate(object s, CoreWebView2ContextMenuRequestedEventArgs e) {
            // Only what belongs to text; "Reload", "Save as" and the like are a browser's.
            var keep = new HashSet<string> { "undo", "redo", "cut", "copy", "paste", "pasteAndMatchStyle", "selectAll", "copyImage" };
            for (int k = e.MenuItems.Count - 1; k >= 0; k--) if (!keep.Contains(e.MenuItems[k].Name)) e.MenuItems.RemoveAt(k);
            if (e.MenuItems.Count == 0) e.Handled = true;
        };
    }

    static string Title(string address) {
        string path = new Uri(address).AbsolutePath;
        return Uri.UnescapeDataString(path.Substring(path.LastIndexOf('/') + 1));
    }

    void Keys_(object s, KeyEventArgs e) {
        if (e.KeyCode == Keys.F11) Full(!full);
        else if (e.KeyCode == Keys.F5 && !e.Control) Again();
        else if (e.Control && !e.Alt && (e.KeyCode == Keys.Oemplus || e.KeyCode == Keys.Add)) view.ZoomFactor = Math.Min(3, view.ZoomFactor + 0.1);
        else if (e.Control && !e.Alt && (e.KeyCode == Keys.OemMinus || e.KeyCode == Keys.Subtract)) view.ZoomFactor = Math.Max(0.5, view.ZoomFactor - 0.1);
        else if (e.Control && !e.Alt && (e.KeyCode == Keys.D0 || e.KeyCode == Keys.NumPad0)) view.ZoomFactor = 1;
        else return;
        e.Handled = true;
    }

    protected virtual void Again() { if (view.CoreWebView2 != null) view.CoreWebView2.Reload(); }
    protected bool IsFull { get { return full; } }

    protected void Full(bool on) {
        if (on == full) return;
        full = on;
        if (on) { before = WindowState; WindowState = FormWindowState.Normal; FormBorderStyle = FormBorderStyle.None; WindowState = FormWindowState.Maximized; }
        else { WindowState = FormWindowState.Normal; FormBorderStyle = FormBorderStyle.Sizable; WindowState = before; }
    }
}

/// A file opened from the map or the file panel.
class FileWindow : PageWindow {
    public FileWindow(string origin, string name) : base(origin) {
        Text = name.Length > 0 ? name + " · AETHER" : "AETHER";
        Rectangle area = Screen.FromPoint(Cursor.Position).WorkingArea;
        Size = new Size(area.Width * 6 / 10, area.Height * 8 / 10);
        StartPosition = FormStartPosition.CenterScreen;
    }
    public CoreWebView2 Core { get { return view.CoreWebView2; } }
    public async Task Start(CoreWebView2Environment environment) {
        await Ready(environment);
        Core.DocumentTitleChanged += delegate { string now = Core.DocumentTitle; if (now.Length > 0 && !now.StartsWith("http", StringComparison.OrdinalIgnoreCase)) Text = now + " · AETHER"; };
    }
}

class MainWindow : PageWindow {
    readonly string[] words;
    readonly int port;
    readonly string key = Key(), data;
    readonly RegisteredWaitHandle shown;
    readonly Label wait = new Label { Dock = DockStyle.Fill, TextAlign = ContentAlignment.MiddleCenter, ForeColor = Look.Soft, Font = new Font("Consolas", 11), Text = "AETHER açılır…" };
    readonly StringBuilder said = new StringBuilder();
    Process server;
    bool leaving, up;

    public MainWindow(string[] words, int port, EventWaitHandle show) : base("http://127.0.0.1:" + port) {
        this.words = words;
        this.port = port;
        // Outside AETHER's own folder: AuditPulse watches that one, and the page's cache changes all the time.
        data = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "AETHER", port == 47700 ? "window" : "window-" + port);
        MinimumSize = new Size(760, 520);
        view.Visible = false;
        Controls.Add(wait);
        Place();
        shown = ThreadPool.RegisterWaitForSingleObject(show, delegate { try { BeginInvoke((Action)Front); } catch (InvalidOperationException) { } }, null, -1, false);
    }

    static string Key() {
        var bytes = new byte[24];
        using (var random = RandomNumberGenerator.Create()) random.GetBytes(bytes);
        return Convert.ToBase64String(bytes).Replace('+', '-').Replace('/', '_');
    }

    void Front() {
        if (WindowState == FormWindowState.Minimized) WindowState = FormWindowState.Normal;
        Activate();
        Native.SetForegroundWindow(Handle);
    }

    protected override async void OnShown(EventArgs e) {
        base.OnShown(e);
        try {
            Task<string> address = Serve();
            CoreWebView2Environment.SetLoaderDllFolderPath(Program.Lib);
            Directory.CreateDirectory(data);
            CoreWebView2Environment environment = await CoreWebView2Environment.CreateAsync(null, data, new CoreWebView2EnvironmentOptions { Language = "az", AdditionalBrowserArguments = "--autoplay-policy=no-user-gesture-required" });
            await Ready(environment);
            view.CoreWebView2.ProcessFailed += Failed;
            view.CoreWebView2.NavigationCompleted += delegate { wait.Visible = false; view.Visible = true; if (ContainsFocus || ActiveForm == this) view.Focus(); };
            string open = await address;
            if (open == null || leaving) return; // the end of the server is told by Ended
            view.CoreWebView2.Navigate(open);
        } catch (Exception x) {
            if (leaving) return;
            if (x is WebView2RuntimeNotFoundException) Quit("Pəncərə açılmadı: Microsoft Edge WebView2 Runtime tapılmadı.");
            else if (x is FileNotFoundException || x is DllNotFoundException) Quit("app\\window\\lib qovluğunda WebView2 faylları çatışmır. README-dəki addımla yenidən qurun.");
            else Quit("Pəncərə açılmadı: " + x.Message);
        }
    }

    /// Starts the server without a console and gives its address once it answers, or null when it ended.
    Task<string> Serve() {
        var ready = new TaskCompletionSource<string>();
        var start = new ProcessStartInfo("python", "-B " + Program.Quote(Path.Combine(Program.Home, "app", "server.py")) + " --no-open " + string.Join(" ", words.Select(Program.Quote))) {
            WorkingDirectory = Program.Home, UseShellExecute = false, CreateNoWindow = true, RedirectStandardInput = true,
            RedirectStandardOutput = true, RedirectStandardError = true, StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8,
        };
        start.EnvironmentVariables["AETHER_TOKEN"] = key;
        start.EnvironmentVariables["AETHER_WINDOW"] = Process.GetCurrentProcess().Id.ToString(CultureInfo.InvariantCulture);
        foreach (string old in new[] { "AETHER_KEEPER", "AETHER_AGAIN" }) start.EnvironmentVariables.Remove(old);
        server = new Process { StartInfo = start, EnableRaisingEvents = true };
        server.OutputDataReceived += delegate(object s, DataReceivedEventArgs e) { if (e.Data != null && e.Data.StartsWith(origin + "/?t=", StringComparison.Ordinal)) { up = true; ready.TrySetResult(e.Data.Trim()); } };
        server.ErrorDataReceived += delegate(object s, DataReceivedEventArgs e) { if (!string.IsNullOrWhiteSpace(e.Data)) lock (said) { if (said.Length > 4000) said.Remove(0, 2000); said.AppendLine(e.Data); } };
        server.Exited += delegate {
            server.WaitForExit(); // also the last words
            ready.TrySetResult(null);
            try { BeginInvoke((Action)Ended); } catch (InvalidOperationException) { }
        };
        try { server.Start(); }
        catch (System.ComponentModel.Win32Exception) { server = null; ready.SetResult(null); Quit("Python tapılmadı. AETHER üçün Python 3.13 lazımdır."); return ready.Task; }
        server.BeginOutputReadLine();
        server.BeginErrorReadLine();
        return ready.Task;
    }

    void Ended() {
        if (leaving) return;
        string last;
        lock (said) last = said.ToString().Trim();
        last = last.Split('\n').Last().Trim();
        Quit((up ? "AETHER-in serveri dayandı, pəncərə bağlanır." : "AETHER başlamadı.") + (last.Length > 0 ? "\n\n" + last : ""));
    }

    void Quit(string why) {
        if (leaving) return;
        leaving = true;
        MessageBox.Show(this, why, "AETHER", MessageBoxButtons.OK, MessageBoxIcon.Warning);
        Close();
    }

    void Failed(object s, CoreWebView2ProcessFailedEventArgs e) {
        if (leaving) return;
        if (e.ProcessFailedKind == CoreWebView2ProcessFailedKind.BrowserProcessExited) BeginInvoke((Action)delegate { Quit("Pəncərənin mühərriki dayandı. AETHER-i yenidən açın."); });
        else if (e.ProcessFailedKind == CoreWebView2ProcessFailedKind.RenderProcessExited) BeginInvoke((Action)delegate { view.CoreWebView2.Reload(); });
    }

    protected override async void OnFormClosing(FormClosingEventArgs e) {
        base.OnFormClosing(e);
        bool person = e.CloseReason != CloseReason.WindowsShutDown; // the ✕, Alt+F4, the taskbar and other programs
        if (!leaving && person && up && view.CoreWebView2 != null) {
            e.Cancel = true;
            string left = "";
            try { // a page that does not answer must not keep the window open
                Task<string> ask = view.CoreWebView2.ExecuteScriptAsync("window.aetherLeave ? aetherLeave() : ''");
                if (await Task.WhenAny(ask, Task.Delay(1500)) == ask) left = ask.Result.Trim('"');
            } catch (Exception) { }
            if (leaving) return;
            string lost = left == "agent" ? "Agent hələ işləyir. AETHER bağlansa, onun işi dayanacaq." : left == "text" ? "Redaktorda yadda saxlanmamış mətn var. AETHER bağlansa, o itəcək." : "";
            if (lost.Length > 0 && MessageBox.Show(this, lost + "\n\nBağlansın?", "AETHER", MessageBoxButtons.YesNo, MessageBoxIcon.Warning, MessageBoxDefaultButton.Button2) != DialogResult.Yes) return;
            leaving = true;
            Close();
            return;
        }
        if (e.Cancel) return;
        leaving = true;
        shown.Unregister(null);
        Remember();
    }

    /* ---------- where the window was ---------- */
    string Spot { get { return Path.Combine(data, "window.txt"); } }

    void Place() {
        StartPosition = FormStartPosition.Manual;
        Rectangle area = Screen.PrimaryScreen.WorkingArea;
        Bounds = new Rectangle(area.X + area.Width / 10, area.Y + area.Height / 12, area.Width * 8 / 10, area.Height * 10 / 12);
        WindowState = FormWindowState.Maximized;
        try {
            int[] n = File.ReadAllText(Spot).Split(' ').Select(int.Parse).ToArray();
            var last = new Rectangle(n[0], n[1], n[2], n[3]);
            if (Screen.AllScreens.Any(s => Rectangle.Intersect(s.WorkingArea, last).Width > 200 && s.WorkingArea.Top <= last.Top + 8 && last.Top < s.WorkingArea.Bottom - 80)) Bounds = last;
            WindowState = n[4] == 1 ? FormWindowState.Maximized : FormWindowState.Normal;
        } catch (Exception) { /* the first start */ }
    }

    void Remember() {
        Rectangle b = WindowState == FormWindowState.Normal && !IsFull ? Bounds : RestoreBounds;
        try { File.WriteAllText(Spot, string.Join(" ", new[] { b.X, b.Y, b.Width, b.Height, WindowState == FormWindowState.Maximized ? 1 : 0 })); } catch (Exception) { }
    }
}
