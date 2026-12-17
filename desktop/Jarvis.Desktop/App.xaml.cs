using System.IO;
using System.Text.Json.Nodes;
using System.Windows;
using Jarvis.Desktop.Controls;
using Jarvis.Desktop.Services;
using Jarvis.Desktop.Views;

namespace Jarvis.Desktop;

public partial class App : Application
{
    public static EngineClient Engine { get; private set; } = null!;
    public static string Home { get; private set; } = "";
    public static Prefs Prefs { get; private set; } = new();
    /// <summary>Last "hello" from the engine (name, version, maker, website).</summary>
    public static JsonNode? Info { get; private set; }

    private BootWindow? _boot;
    private bool _started;
    private bool _cameraOn;

    protected override void OnStartup(StartupEventArgs e)
    {
        base.OnStartup(e);
        DispatcherUnhandledException += (_, ex) =>
        {
            Log("UI error: " + ex.Exception);
            ex.Handled = true;
        };
        var waitFor = Array.IndexOf(e.Args, "--after");  // a restart: let the old copy close first
        if (waitFor >= 0 && waitFor + 1 < e.Args.Length && int.TryParse(e.Args[waitFor + 1], out var oldPid))
        {
            try { System.Diagnostics.Process.GetProcessById(oldPid).WaitForExit(20000); } catch (ArgumentException) { }
        }
        if (!e.Args.Contains("--snapshot") && !ClaimSingleInstance())
        {
            Shutdown(); // JARVIS already runs: it was asked to show the reactor
            return;
        }
        var home = EngineClient.FindHome();
        if (home is null)
        {
            MessageBox.Show("JARVIS could not find its engine (the project folder with .venv and src\\jarvis).\n\n" +
                            "Run install.bat first, or set JARVIS_HOME to the JARVIS folder.", "J.A.R.V.I.S.",
                MessageBoxButton.OK, MessageBoxImage.Error);
            Shutdown(1);
            return;
        }
        Home = home;
        var snap = Array.IndexOf(e.Args, "--snapshot");
        if (snap >= 0 && snap + 1 < e.Args.Length) Snapshot.Folder = e.Args[snap + 1];
        Prefs = Prefs.Load(home);
        Brand.Load();             // the assistant's name (J.A.R.V.I.S. unless the user chose another)
        Brand.Hook();
        Th.Load();                // the colour theme (crimson by default), before any window
        Th.ApplyThemeFile(Resources);
        Reactor.ReducedMotion = Prefs.ReducedMotion;
        Engine = new EngineClient(home) { Quiet = Snapshot.Folder is not null };
        Engine.EventReceived += OnEngineEvent;
        Engine.Exited += _ => { if (!_started) _boot?.Fail("The engine stopped during start-up. See data\\logs\\jarvis.log."); };

        if (Snapshot.Folder is not null) _boot = new BootWindow(); // rendered off-screen, never shown
        else if (Prefs.BootEnabled)
        {
            _boot = new BootWindow();
            _boot.Show();
        }
        try
        {
            Engine.Start();
            if (Snapshot.Folder is null) _ = Views.WorldsView.AutoStartStockAsync(); // NEXORA paper trades at the open
        }
        catch (Exception ex) when (ex is System.ComponentModel.Win32Exception or InvalidOperationException)
        {
            MessageBox.Show("Could not start the JARVIS engine: " + ex.Message, "J.A.R.V.I.S.", MessageBoxButton.OK, MessageBoxImage.Error);
            Shutdown(1);
        }
    }

    private async void OnEngineEvent(string name, JsonNode? data)
    {
        if (_started) Views.LivePopup.OnEvent(name, data);  // the little "JARVIS Live" pop-up
        if (_started) Views.CardsPopup.OnEvent(name, data); // cards he draws beside his reply
        if (_started) Views.ScreenMarks.OnEvent(name, data); // pointing on the real screen
        switch (name)
        {
            case "boot":
                _boot?.Step(data?["step"]?.ToString() ?? "", data?["text"]?.ToString() ?? "", data?["ok"]?.GetValue<bool>() ?? false);
                break;
            case "ready" when Snapshot.Folder is not null:
                Info = data?.DeepClone();
                await SyncName();
                await TakeSnapshots();
                break;
            case "approval.needed" when _started:
                Shell.Open("approvals"); // JARVIS asked to do something risky: put the decision in front
                Shell.Tray?.Notify("Approval needed", data?["summary"]?.ToString() ?? "JARVIS is waiting for your OK.");
                break;
            case "camera.status" when _started:
                var camOn = data?["on"]?.GetValue<bool>() == true;
                if (camOn != _cameraOn) Shell.Tray?.Notify(camOn ? "Camera on" : "Camera off", camOn ? "JARVIS is using the webcam (Settings > Camera)." : "JARVIS stopped using the webcam.");
                _cameraOn = camOn;
                break;
            case "camera.welcome" when _started:
                Shell.Tray?.Notify("Welcome back", data?["text"]?.ToString() ?? "");
                break;
            case "web.clients" when _started:
                Shell.WebClients(data?["count"]?.GetValue<int>() ?? 0);
                break;
            case "link.handoff" when _started:
                Shell.Tray?.Notify($"Chat from {data?["from"]}", $"\"{data?["title"]}\" is waiting in Chat.");
                break;
            case "changed" when (data?["method"]?.ToString() == "persona.set"):
                _ = SyncName();
                break;
            case "ready":
                Info = data?.DeepClone();
                _ = SyncName();
                if (_boot is not null) await _boot.FinishAsync();
                _boot = null;
                ShowMain();
                break;
        }
    }

    /// <summary>Takes the assistant's name from the engine (it may change in the web panel too).</summary>
    private static async Task SyncName()
    {
        try
        {
            var p = await Engine.Call("persona.get");
            if (p?["persona"]?["name"]?.ToString() is { Length: > 0 } name) Brand.Set(name);
        }
        catch (Exception) { }
    }

    private async Task TakeSnapshots()
    {
        _boot!.Root.Opacity = 1;
        _boot.Core.Power = 1;
        _boot.CoreBloom.Power = 1;
        Snapshot.Save((FrameworkElement)_boot.Content, _boot.Width, _boot.Height, "boot");
        // The window is placed far off-screen so pages load normally; only its own content is rendered.
        var main = new MainWindow { Left = -30000, Top = -30000, ShowInTaskbar = false, ShowActivated = false, WindowStartupLocation = WindowStartupLocation.Manual };
        main.Show();
        await Task.Delay(4000); // a few live metric updates
        Snapshot.Save((FrameworkElement)main.Content, main.Width, main.Height, "main");
        foreach (var (key, _, _) in Views.MainWindow.Sections)
        {
            if (key == "home") continue;
            main.Navigate(key);
            await Task.Delay(key is "system" or "printer" ? 6000 : 1200);
            Snapshot.Save((FrameworkElement)main.Content, main.Width, main.Height, key);
            if (key == "settings" && FindChild<Views.CameraPanel>((DependencyObject)main.Content) is { } cam)
            {   // the camera settings, lower down the page
                cam.BringIntoView();
                await Task.Delay(1500);
                Snapshot.Save((FrameworkElement)main.Content, main.Width, main.Height, "settings-camera");
            }
            if (key == "printer" && FindButton((DependencyObject)main.Content, "Slicer settings") is { } open)
            {   // the printer page's second view: every slicer setting
                open.RaiseEvent(new RoutedEventArgs(System.Windows.Controls.Primitives.ButtonBase.ClickEvent));
                await Task.Delay(5000);
                Snapshot.Save((FrameworkElement)main.Content, main.Width, main.Height, "printer-settings");
            }
        }
        var ov = new SystemOverviewWidget { Left = -30000, Top = -30000 };
        ov.Show();
        await Task.Delay(2500);
        Snapshot.Save((FrameworkElement)ov.Content, ov.Width, ov.Height, "widget-overview");
        ov.Close();
        var asst = new AssistantWidget { Left = -30000, Top = -30000 };
        asst.Show();
        await Task.Delay(800);
        Snapshot.Save((FrameworkElement)asst.Content, asst.Width, asst.Height, "widget-assistant");
        asst.Close();
        var guide = new SetupGuide { Left = -30000, Top = -30000, WindowStartupLocation = WindowStartupLocation.Manual };
        guide.Show();
        await Task.Delay(1500);
        Snapshot.Save((FrameworkElement)guide.Content, guide.Width, guide.Height, "setup-1");
        guide.Close();
        var dock = new DockWindow { Left = -30000, Top = -30000 };
        dock.Show();
        dock.SetRing(true);
        await Task.Delay(1200);
        Snapshot.Save((FrameworkElement)dock.Content, dock.ActualWidth, dock.ActualHeight, "dock");
        dock.PreviewTitle("settings");
        await Task.Delay(200);
        Snapshot.Save((FrameworkElement)dock.Content, dock.ActualWidth, dock.ActualHeight, "dock-title");
        dock.SetRing(false);
        dock.SetFace(true, save: false);
        dock.HoldBuild(0.45);
        await Task.Delay(300);
        Snapshot.Save((FrameworkElement)dock.Content, dock.ActualWidth, dock.ActualHeight, "dock-face-building");
        dock.HoldBuild(null);
        dock.HoldTransfer(1.25, 0.04, 1);   // mid-move: folded into a line of light, beam on
        await Task.Delay(200);
        Snapshot.Save((FrameworkElement)dock.Content, dock.ActualWidth, dock.ActualHeight, "dock-transfer-beam");
        dock.HoldTransfer(0.9, 0.55, 0.6);  // unfolding on arrival
        await Task.Delay(200);
        Snapshot.Save((FrameworkElement)dock.Content, dock.ActualWidth, dock.ActualHeight, "dock-transfer-unfold");
        await Views.LivePopup.SnapshotScenes((root, name) =>
        {
            root.Measure(new Size(root.ActualWidth, double.PositiveInfinity));
            Snapshot.Save(root, root.ActualWidth, root.DesiredSize.Height, name);
        });
        await Views.CardsPopup.SnapshotScene((root, name) =>
        {
            root.Measure(new Size(double.PositiveInfinity, double.PositiveInfinity));
            Snapshot.Save(root, root.DesiredSize.Width, root.DesiredSize.Height, name);
        });
        await Views.AskBar.SnapshotScene((root, name) =>
        {
            root.Measure(new Size(420, double.PositiveInfinity));
            Snapshot.Save(root, 420, root.DesiredSize.Height, name);
        });
        await Views.ScreenMarks.SnapshotScene((root, name) =>
        {
            root.Measure(new Size(double.PositiveInfinity, double.PositiveInfinity));
            Snapshot.Save(root, root.DesiredSize.Width, root.DesiredSize.Height, name);
        });
        dock.HoldTransfer(null);
        await Task.Delay(3200);
        Snapshot.Save((FrameworkElement)dock.Content, dock.ActualWidth, dock.ActualHeight, "dock-face");
        dock.SimulateTalk();
        await Task.Delay(400);
        Snapshot.Save((FrameworkElement)dock.Content, dock.ActualWidth, dock.ActualHeight, "dock-face-talking");
        dock.HoldPose(new Controls.HeadPose(0.42, 0.08, -0.07, 1, 0));
        await Task.Delay(300);
        Snapshot.Save((FrameworkElement)dock.Content, dock.ActualWidth, dock.ActualHeight, "dock-face-turned");
        dock.HoldPose(new Controls.HeadPose(-0.4, -0.18, 0.07, -1, -1));
        await Task.Delay(300);
        Snapshot.Save((FrameworkElement)dock.Content, dock.ActualWidth, dock.ActualHeight, "dock-face-looking-up");
        dock.HoldPose(null);
        foreach (var mood in new[] { "happy", "concerned" })
        {
            dock.SetMood(mood);
            await Task.Delay(1600);
            Snapshot.Save((FrameworkElement)dock.Content, dock.ActualWidth, dock.ActualHeight, "dock-face-" + mood);
        }
        dock.Close();
        var mod = new ModuleWindow(Shell.Modules.First(m => m.Key == "chat"), 0) { Left = -30000, Top = -30000, Width = 900, Height = 640 };
        mod.Show();
        await Task.Delay(1500);
        Snapshot.Save((FrameworkElement)mod.Content, mod.Width, mod.Height, "module-chat");
        mod.Close();
        var orb = new OrbWindow { Left = -30000, Top = -30000 };
        orb.Show();
        orb.SetState("speaking");
        await Task.Delay(900);
        Snapshot.Save((FrameworkElement)orb.Content, orb.Width, orb.Height, "orb");
        orb.Close();
        main.Close();
        Shutdown();
    }

    private Hotkeys? _keys;

    private void ShowMain()
    {
        _started = true;
        Shell.Start();
        // Ctrl+Alt+Space: talk (or stop him mid-reply); Ctrl+Alt+J: a type box at the mouse
        try { _keys = new Hotkeys(OnHotkey); } catch (Exception) { _keys = null; }
    }

    private async void OnHotkey(int which)
    {
        if (which == Hotkeys.Type) { Views.AskBar.Open(); return; }
        try
        {
            var st = await Engine.Call("voice.status");
            var state = st?["state"]?.ToString() ?? "";
            await Engine.Call(state is "speaking" or "thinking" ? "voice.stop" : "voice.listen");
        }
        catch (EngineException) { }
    }

    private static Mutex? _single;
    private const string InstanceName = "XotiicTech.JARVIS.Desktop";

    /// <summary>One JARVIS at a time. Launching it again just brings the reactor back.</summary>
    private bool ClaimSingleInstance()
    {
        _single = new Mutex(true, InstanceName, out var first);
        var show = new EventWaitHandle(false, EventResetMode.AutoReset, InstanceName + ".Show");
        if (!first)
        {
            show.Set();
            return false;
        }
        new Thread(() =>
        {
            while (show.WaitOne())
                Dispatcher.Invoke(() => { if (_started) Shell.ShowReactor(); });
        }) { IsBackground = true, Name = "jarvis-show" }.Start();
        return true;
    }

    protected override void OnExit(ExitEventArgs e)
    {
        Shell.Tray?.Dispose();
        Engine?.Dispose();
        base.OnExit(e);
    }

    public static void Log(string text)
    {
        try
        {
            var dir = Path.Combine(Home.Length > 0 ? Home : AppContext.BaseDirectory, "data", "logs");
            Directory.CreateDirectory(dir);
            File.AppendAllText(Path.Combine(dir, "desktop.log"), $"{DateTime.Now:s} {text}{Environment.NewLine}");
        }
        catch (IOException) { }
    }

    private static T? FindChild<T>(DependencyObject root) where T : DependencyObject
    {
        for (var i = 0; i < System.Windows.Media.VisualTreeHelper.GetChildrenCount(root); i++)
        {
            var c = System.Windows.Media.VisualTreeHelper.GetChild(root, i);
            if (c is T hit) return hit;
            if (FindChild<T>(c) is { } f) return f;
        }
        return null;
    }

    private static System.Windows.Controls.Button? FindButton(DependencyObject root, string text)
    {
        for (var i = 0; i < System.Windows.Media.VisualTreeHelper.GetChildrenCount(root); i++)
        {
            var c = System.Windows.Media.VisualTreeHelper.GetChild(root, i);
            if (c is System.Windows.Controls.Button b && b.Content?.ToString() == text) return b;
            if (FindButton(c, text) is { } f) return f;
        }
        return null;
    }
}
