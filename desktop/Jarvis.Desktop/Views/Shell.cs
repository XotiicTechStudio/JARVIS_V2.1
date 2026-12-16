using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Effects;
using Jarvis.Desktop.Controls;
using Jarvis.Desktop.Services;

namespace Jarvis.Desktop.Views;

/// <summary>
/// The open desktop: a floating dock plus every page as its own movable, resizable module window.
/// Which modules are open, where and how big is remembered in data/ui.json.
/// </summary>
public static class Shell
{
    public sealed record Module(string Key, string Title, string Glyph, double W, double H);

    public static readonly Module[] Modules = MainWindow.Sections.Select(s => new Module(s.Key, s.Title, s.Glyph,
        s.Key switch
        {
            "home" => 1040, "chat" => 900, "system" => 960, "settings" => 1060, "approvals" or "memory" or "activity" => 820, _ => 900,
        },
        s.Key switch
        {
            "home" => 680, "chat" => 640, "system" => 700, "settings" => 740, _ => 600,
        })).ToArray();

    private static readonly Dictionary<string, ModuleWindow> Open_ = new();
    private static SystemOverviewWidget? _overview;
    private static AssistantWidget? _assistant;

    public static DockWindow? Dock { get; private set; }
    public static bool Exiting { get; private set; }

    /// <summary>Raised when a module or widget opens or closes (key, open).</summary>
    public static event Action<string, bool>? Changed;
    public static event Action<bool, string>? OnlineChanged;

    public static FrameworkElement Create(string key, bool compact)
    {
        PageGrid.Compact = compact;
        try { return Create(key); }
        finally { PageGrid.Compact = false; }
    }

    public static FrameworkElement Create(string key) => key switch
    {
        "home" => new HomeView(),
        "chat" => new ChatView(),
        "approvals" => new ApprovalsView(),
        "memory" => new MemoryView(),
        "activity" => new ActivityView(),
        "system" => new SystemView(),
        "settings" => new SettingsView(),
        "updates" => new UpdatesView(),
        "printer" => new PrinterView(),
        "stockworld" => new WorldsView(WorldsView.Stock),
        "agentworld" => new WorldsView(WorldsView.Agents),
        "logs" => new LogsView(),
        "learn" => new LearnView(),
        "discord" => new DiscordView(),
        "economy" => FuturePages.Economy(),
        "tasks" => FuturePages.Tasks(),
        "research" => FuturePages.Research(),
        "bots" => FuturePages.Bots(),
        "automations" => FuturePages.Automations(),
        "files" => FuturePages.Files(),
        _ => new PlaceholderView(key),
    };

    public static Tray? Tray { get; private set; }

    /// <summary>Brings the reactor back (from the tray, or when JARVIS is launched again).</summary>
    public static void ShowReactor()
    {
        if (Dock is null) return;
        Dock.Show();
        if (Dock.WindowState == WindowState.Minimized) Dock.WindowState = WindowState.Normal;
        Dock.Activate();
        PrefsStore.Write("reactor_hidden", false);
        SyncOrb();
    }

    public static void HideReactor()
    {
        Dock?.Hide();
        PrefsStore.Write("reactor_hidden", true);
        SyncOrb();
        if (Orb is null || !Orb.IsVisible)
            Tray?.Notify("JARVIS is still here", "Click the reactor icon by the clock to bring him back.");
    }

    public static void Start()
    {
        Tray = new Tray();
        Dock = new DockWindow();
        Application.Current.MainWindow = Dock;
        // how JARVIS shows up (Settings > How JARVIS shows up): the hub (reactor or hologram face),
        // only the floating orb, or one web app with everything (the web command center)
        var style = AppStyle;
        if (style == "hologram") Dock.SetFace(true, save: false);
        if (style is "hub" or "hologram" && !PrefsStore.Bool("reactor_hidden", false)) Dock.Show();
        if (style == "web" && Snapshot.Folder is null) OpenWeb();
        // JARVIS starts as just the arc reactor: modules open from its right-click menu or ring
        if (Snapshot.Folder is not null) Open("home", save: false);
        ApplyWidgetPrefs();
        SyncOrb();
        if (!PrefsStore.Bool("setup_done", false)) OpenSetupGuide();
        if (PrefsStore.Bool("updates_auto", true) && Snapshot.Folder is null) _ = CheckUpdatesQuietly();
    }

    /// <summary>At start: a newer JARVIS on GitHub shows a tray notice (nothing downloads).</summary>
    private static async Task CheckUpdatesQuietly()
    {
        await Task.Delay(TimeSpan.FromSeconds(20)); // let the engine and brains warm up first
        try
        {
            var r = await App.Engine.Call("updates.check", new { current = UpdatesView.Version });
            if (r?["newer"]?.GetValue<bool>() == true)
                Tray?.Notify("J.A.R.V.I.S. update", $"Version {r["latest"]} is out. Open Updates to get it.");
        }
        catch (EngineException) { }
    }

    public static OrbWindow? Orb { get; private set; }

    /// <summary>Turns the floating orb on or off (remembered). Only one JARVIS shows at a time:
    /// the orb takes over while the reactor hub is hidden.</summary>
    public static void SetOrb(bool on)
    {
        PrefsStore.Write("pet_enabled", on);
        if (on && Dock is not null && Dock.IsVisible) { HideReactor(); return; }  // swap to the orb
        SyncOrb();
    }

    /// <summary>The orb is shown only when it's enabled and the hub is hidden (never two orbs).</summary>
    public static void SyncOrb()
    {
        var want = (AppStyle == "orb" || (AppStyle != "web" && PrefsStore.Bool("pet_enabled", true)))
                   && !WebHidden && (Dock is null || !Dock.IsVisible);
        if (want)
        {
            Orb ??= new OrbWindow();
            Orb.Show();
        }
        else
        {
            Orb?.Close();
            Orb = null;
        }
    }

    /// <summary>"hub" (reactor/face as before), "hologram", "orb" or "web" (one app: the web panel).</summary>
    public static string AppStyle
    {
        get
        {
            // Nothing chosen yet: the blue hologram face (it ships with every install), unless the
            // user turned the face off before this choice existed.
            var prefs = PrefsStore.Read();
            var fallback = prefs.ContainsKey("dock_face") && !PrefsStore.Bool("dock_face", true) ? "hub" : "hologram";
            var v = PrefsStore.Str("app_style", fallback);
            return v is "hub" or "hologram" or "orb" or "web" ? v : fallback;
        }
    }

    /// <summary>Saves and applies the choice right away.</summary>
    public static void SetAppStyle(string style)
    {
        if (style is not ("hub" or "hologram" or "orb" or "web")) return;
        PrefsStore.Write("app_style", style);
        switch (style)
        {
            case "hub":
            case "hologram":
                if (style == "hologram") Dock?.SetFace(true);
                ShowReactor();
                break;
            case "orb":
                Dock?.Hide();
                PrefsStore.Write("reactor_hidden", true);
                SyncOrb();
                break;
            case "web":
                Dock?.Hide();
                PrefsStore.Write("reactor_hidden", true);
                SyncOrb();
                OpenWeb();
                break;
        }
    }

    // --- the web panel in use: hide the hologram/orb until its last page closes ---------------
    public static bool WebHidden { get; private set; }
    private static bool _dockBeforeWeb;
    private static int _webPages;

    public static async void WebClients(int count)
    {
        _webPages = Math.Max(0, count);
        if (_webPages > 0 && !WebHidden)
        {
            WebHidden = true;
            _dockBeforeWeb = Dock?.IsVisible == true;
            Dock?.Hide();
            SyncOrb();
            return;
        }
        if (_webPages == 0 && WebHidden)
        {
            await Task.Delay(4000);  // a page reload reconnects within a moment: don't flicker
            if (_webPages > 0 || !WebHidden) return;
            WebHidden = false;
            if (_dockBeforeWeb && AppStyle is "hub" or "hologram") Dock?.Show();
            SyncOrb();
        }
    }

    public static bool IsOpen(string key) => key switch
    {
        "overview" => _overview is not null,
        "assistant" => _assistant is not null,
        _ => Open_.ContainsKey(key),
    };

    /// <summary>Opens (or brings forward) a module. "overview" and "assistant" are the desktop widgets.</summary>
    public static void Open(string key, bool save = true)
    {
        if (key is "overview" or "assistant")
        {
            PrefsStore.Write(key + "_widget", true);
            ApplyWidgetPrefs();
            return;
        }
        if (Open_.TryGetValue(key, out var w))
        {
            if (w.WindowState == WindowState.Minimized) w.WindowState = WindowState.Normal;
            w.Activate();
            return;
        }
        var m = Modules.FirstOrDefault(x => x.Key == key);
        if (m is null) return;
        w = new ModuleWindow(m, Open_.Count);
        Open_[key] = w;
        w.Closed += (_, _) =>
        {
            Open_.Remove(key);
            Changed?.Invoke(key, false);
            if (!Exiting) SaveOpen();
        };
        w.Show();
        w.Activate();
        Changed?.Invoke(key, true);
        if (save) SaveOpen();
    }

    public static void Close(string key)
    {
        if (key is "overview" or "assistant")
        {
            PrefsStore.Write(key + "_widget", false);
            ApplyWidgetPrefs();
            return;
        }
        if (Open_.TryGetValue(key, out var w)) w.Close();
    }

    public static void Toggle(string key)
    {
        if (IsOpen(key)) Close(key);
        else Open(key);
    }

    public static void CloseAll()
    {
        foreach (var w in Open_.Values.ToList()) w.Close();
    }

    private static void SaveOpen() =>
        PrefsStore.Write("modules_open", new JsonArray(Open_.Keys.Select(k => (JsonNode)JsonValue.Create(k)!).ToArray()));

    /// <summary>Opens or closes the desktop widgets to match data/ui.json.</summary>
    public static void ApplyWidgetPrefs()
    {
        if (PrefsStore.Bool("overview_widget", true))
        {
            if (_overview is null)
            {
                _overview = new SystemOverviewWidget();
                _overview.Closed += (_, _) => { _overview = null; Changed?.Invoke("overview", false); };
                _overview.Show();
                Changed?.Invoke("overview", true);
            }
        }
        else _overview?.Close();
        if (PrefsStore.Bool("assistant_widget", false))
        {
            if (_assistant is null)
            {
                _assistant = new AssistantWidget();
                _assistant.Closed += (_, _) => { _assistant = null; Changed?.Invoke("assistant", false); };
                _assistant.Show();
                Changed?.Invoke("assistant", true);
            }
        }
        else _assistant?.Close();
    }

    public static void OpenSetupGuide() => new SetupGuide().Show();

    /// <summary>Opens the web command center (web view) in the browser, on this running JARVIS.</summary>
    public static async void OpenWeb()
    {
        try { await App.Engine.Call("web.open"); }
        catch (Exception e) when (e is EngineException or InvalidOperationException or System.IO.IOException)
        {
            MessageBox.Show("Couldn't open the web command center: " + e.Message, "J.A.R.V.I.S.");
        }
    }

    public static void SetOnline(bool online, string text) => OnlineChanged?.Invoke(online, text);

    /// <summary>Closes JARVIS and starts it again (to apply a new theme).</summary>
    public static void Restart()
    {
        var exe = Environment.ProcessPath;
        if (exe is null) return;
        System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(exe, $"--after {Environment.ProcessId}") { UseShellExecute = false });
        Exit();
    }

    public static void Exit()
    {
        Exiting = true;
        SaveOpen();
        foreach (var w in Open_.Values.ToList()) w.Close();
        Tray?.Dispose();
        Application.Current.Shutdown();
    }
}

/// <summary>One page in its own see-through, movable, resizable window.</summary>
public sealed class ModuleWindow : Window
{
    private readonly string _key;

    public ModuleWindow(Shell.Module m, int index)
    {
        _key = m.Key;
        Title = "JARVIS · " + m.Title;
        WindowStyle = WindowStyle.None;
        AllowsTransparency = true;
        Background = Brushes.Transparent;
        ResizeMode = ResizeMode.CanResizeWithGrip;
        FontFamily = (FontFamily)FindResource("Ui");
        MinWidth = 380;
        MinHeight = 280;
        WindowStartupLocation = WindowStartupLocation.Manual;
        var area = SystemParameters.WorkArea;
        int x = PrefsStore.Int($"mod_{m.Key}_x", -1), y = PrefsStore.Int($"mod_{m.Key}_y", -1);
        int w = PrefsStore.Int($"mod_{m.Key}_w", -1), h = PrefsStore.Int($"mod_{m.Key}_h", -1);
        Width = w > 0 ? w : Math.Min(m.W, area.Width - 140);
        Height = h > 0 ? h : Math.Min(m.H, area.Height - 60);
        Left = x > -20000 && x >= SystemParameters.VirtualScreenLeft - Width + 80 && x < SystemParameters.VirtualScreenLeft + SystemParameters.VirtualScreenWidth - 80
            ? x : area.Left + 120 + index * 36;
        Top = y > -20000 && y >= SystemParameters.VirtualScreenTop && y < SystemParameters.VirtualScreenTop + SystemParameters.VirtualScreenHeight - 60
            ? y : area.Top + 40 + index * 36;
        Topmost = PrefsStore.Bool($"mod_{m.Key}_top", false);

        var dock = new DockPanel();
        var head = new Grid { Height = 34, Background = Brushes.Transparent, Margin = new Thickness(0, 0, 0, 6) };
        var t = new StackPanel { Orientation = Orientation.Horizontal, VerticalAlignment = VerticalAlignment.Center };
        t.Children.Add(Ui.Icon(m.Glyph, 15, "Accent"));
        var tt = Ui.Text(m.Title.ToUpperInvariant(), "PanelTitle", 13);
        tt.Margin = new Thickness(10, 0, 0, 0);
        t.Children.Add(tt);
        head.Children.Add(t);
        var caps = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right };
        var pin = Cap(Topmost ? "" : "", Topmost ? "Pinned on top (click to unpin)" : "Keep on top");
        pin.Click += (_, _) =>
        {
            Topmost = !Topmost;
            PrefsStore.Write($"mod_{_key}_top", Topmost);
            pin.Content = Topmost ? "" : "";
            pin.ToolTip = Topmost ? "Pinned on top (click to unpin)" : "Keep on top";
        };
        caps.Children.Add(pin);
        var min = Cap("", "Minimize");
        min.Click += (_, _) => WindowState = WindowState.Minimized;
        caps.Children.Add(min);
        var close = Cap("", "Close module", true);
        close.Click += (_, _) => Close();
        caps.Children.Add(close);
        head.Children.Add(caps);
        head.MouseLeftButtonDown += (_, e) =>
        {
            if (e.ClickCount == 2) { WindowState = WindowState == WindowState.Maximized ? WindowState.Normal : WindowState.Maximized; return; }
            try { DragMove(); } catch (InvalidOperationException) { }
        };
        DockPanel.SetDock(head, Dock.Top);
        dock.Children.Add(head);
        dock.Children.Add(Shell.Create(m.Key, compact: true));
        Content = new HudPanel { Child = dock, Margin = new Thickness(12), Padding = new Thickness(16, 8, 16, 14) };

        LocationChanged += (_, _) => SaveSoon();
        SizeChanged += (_, _) => SaveSoon();
        Closing += (_, _) => SaveGeometry();
        KeyDown += (_, e) => { if (e.Key == Key.Escape && Keyboard.Modifiers == ModifierKeys.Control) Close(); };
    }

    private static Button Cap(string glyph, string tip, bool close = false) =>
        new() { Content = glyph, ToolTip = tip, Style = (Style)Application.Current.FindResource(close ? "CloseButton" : "CaptionButton"), Width = 34, Height = 28 };

    private System.Windows.Threading.DispatcherTimer? _saveTimer;

    private void SaveSoon()
    {
        _saveTimer ??= new System.Windows.Threading.DispatcherTimer(TimeSpan.FromSeconds(0.8), System.Windows.Threading.DispatcherPriority.Background, (_, _) => { _saveTimer!.Stop(); SaveGeometry(); }, Dispatcher);
        _saveTimer.Stop();
        _saveTimer.Start();
    }

    private void SaveGeometry()
    {
        if (WindowState != WindowState.Normal || Left < -20000) return; // snapshot / minimized: keep the last real spot
        PrefsStore.Write($"mod_{_key}_x", (int)Left);
        PrefsStore.Write($"mod_{_key}_y", (int)Top);
        PrefsStore.Write($"mod_{_key}_w", (int)Width);
        PrefsStore.Write($"mod_{_key}_h", (int)Height);
    }
}

/// <summary>
/// JARVIS on the desktop: a living arc reactor (no box). It breathes while listening, flashes
/// when it hears its name, spins up while thinking and pulses while speaking. Click it to fan the
/// modules out in a ring around it; drag it anywhere. Everything else is see-through.
/// </summary>
public sealed class DockWindow : Window
{
    private const double Size = 480, Center = Size / 2, CoreSize = 176, RingRadius = 196, IconSize = 46;
    private readonly Canvas _canvas = new() { Width = Size, Height = Size };
    private readonly GlowReactor _core = new() { Width = CoreSize, Height = CoreSize, Sparks = true };
    private const double FaceSize = 300;
    private readonly GlowFace _face = new() { Width = FaceSize, Height = FaceSize };
    private bool _showFace = PrefsStore.Bool("dock_face", true); // the blue face by default
    private readonly System.Windows.Shapes.Ellipse _halo = new() { Width = 250, Height = 250, IsHitTestVisible = false };
    private readonly ScaleTransform _haloScale = new(1, 1, 125, 125);
    private readonly TextBlock _status = new() { FontSize = 12.5, Foreground = Brushes.White, Opacity = 0, IsHitTestVisible = false, TextAlignment = TextAlignment.Center, Width = 220 };
    private readonly Dictionary<string, Button> _buttons = new();
    private readonly ScaleTransform _zoom = new(1, 1);
    private readonly System.Windows.Shapes.Rectangle _beam = new() { Width = 14, Height = Size, Opacity = 0, IsHitTestVisible = false, HorizontalAlignment = HorizontalAlignment.Center };
    private readonly ScaleTransform _beamScale = new(1, 0);
    private readonly List<(Button B, double X, double Y)> _ring = new();
    private string _state = "idle";
    private bool _online = true, _ringOpen, _dragging;
    private Point _down;
    private double _t, _flash, _statusUntil;
    private TimeSpan _last;

    public DockWindow()
    {
        Title = "J.A.R.V.I.S.";
        WindowStyle = WindowStyle.None;
        AllowsTransparency = true;
        Background = Brushes.Transparent;
        ResizeMode = ResizeMode.NoResize;
        Width = Height = Size;
        FontFamily = (FontFamily)FindResource("Ui");
        Topmost = PrefsStore.Bool("dock_on_top", true);
        WindowStartupLocation = WindowStartupLocation.Manual;
        var area = SystemParameters.WorkArea;
        int x = PrefsStore.Int("hub_x", int.MinValue), y = PrefsStore.Int("hub_y", int.MinValue);
        Left = x > int.MinValue && x > SystemParameters.VirtualScreenLeft - Size / 2 && x < SystemParameters.VirtualScreenLeft + SystemParameters.VirtualScreenWidth - Size / 2 ? x : area.Right - Size + 40;
        Top = y > int.MinValue && y > SystemParameters.VirtualScreenTop - Size / 2 && y < SystemParameters.VirtualScreenTop + SystemParameters.VirtualScreenHeight - Size / 2 ? y : area.Top + 20;

        var glow = new RadialGradientBrush();
        glow.GradientStops.Add(new GradientStop(Th.T(Color.FromArgb(0x70, 0x2A, 0xA8, 0xFF)), 0));
        glow.GradientStops.Add(new GradientStop(Th.T(Color.FromArgb(0x28, 0x1E, 0x7C, 0xFF)), 0.55));
        glow.GradientStops.Add(new GradientStop(Th.T(Color.FromArgb(0x00, 0x1E, 0x7C, 0xFF)), 1));
        _halo.Fill = glow;
        _halo.RenderTransform = _haloScale;
        Place(_halo, Center - 125, Center - 125);

        foreach (var m in Shell.Modules) AddRingItem(m.Key, m.Glyph, m.Title);
        var custom = AddRingItem("customize", "", "Customize assistant: name, personality, voice");
        custom.Click -= RingClick;
        custom.Click += (_, _) => PersonaPanel.Open();
        _mute = AddRingItem("mute", "\uEC54", "Mute my mic (Discord still heard)");
        _mute.Click -= RingClick;
        _mute.Click += async (_, _) => await ToggleMute();
        _mute.MouseEnter += (_, _) => ShowTitle(_mute, _muteTitle);
        AddRingItem("assistant", "", "Assistant (talk or type)");
        AddRingItem("overview", "", "System Overview widget");
        var more = AddRingItem("menu", "", "More: Setup Guide, close all, exit");
        more.Click -= RingClick;
        more.ContextMenu = Menu();
        more.Click += (_, _) => { more.ContextMenu.PlacementTarget = more; more.ContextMenu.IsOpen = true; };
        LayoutRing();

        // the reactor and an invisible disc behind it that catches clicks between its rings
        var hit = new System.Windows.Shapes.Ellipse { Width = CoreSize - 16, Height = CoreSize - 16, Fill = new SolidColorBrush(Th.T(Color.FromArgb(1, 0, 0, 0))), Cursor = Cursors.Hand };
        Place(hit, Center - (CoreSize - 16) / 2, Center - (CoreSize - 16) / 2);
        _core.IsHitTestVisible = false;
        Place(_core, Center - CoreSize / 2, Center - CoreSize / 2);
        Place(_face, Center - FaceSize / 2, Center - FaceSize / 2);
        hit.ToolTip = "JARVIS: click to talk (or to stop him), drag to move";
        hit.MouseLeftButtonDown += (_, e) => { _down = e.GetPosition(this); _dragging = false; hit.CaptureMouse(); e.Handled = true; };
        hit.MouseMove += (_, e) =>
        {
            if (e.LeftButton != MouseButtonState.Pressed || _dragging) return;
            var p = e.GetPosition(this);
            if (Math.Abs(p.X - _down.X) + Math.Abs(p.Y - _down.Y) < 6) return;
            _dragging = true;
            hit.ReleaseMouseCapture();
            try { DragMove(); } catch (InvalidOperationException) { }
            PrefsStore.Write("hub_x", (int)Left);
            PrefsStore.Write("hub_y", (int)Top);
        };
        hit.MouseLeftButtonUp += (_, _) =>
        {
            hit.ReleaseMouseCapture();
            if (!_dragging) ClickCore();
            _dragging = false;
        };
        // right-click: fan the module ring out (or fold it back); the text menu lives on its "..." button
        hit.MouseRightButtonUp += (_, e) =>
        {
            SetRing(!_ringOpen);
            PrefsStore.Write("hub_ring_open", _ringOpen);
            e.Handled = true;
        };
        _status.Effect = (Effect)FindResource("TextGlow");
        Place(_status, Center - 110, Center + CoreSize / 2 + 2);
        SetFace(_showFace, save: false);
        // the whole dock scales for his leave/arrive animation; the light beam sits on top unscaled
        _canvas.RenderTransformOrigin = new Point(0.5, 0.5);
        _canvas.RenderTransform = _zoom;
        var beamFill = new LinearGradientBrush { StartPoint = new Point(0, 0), EndPoint = new Point(0, 1) };
        beamFill.GradientStops.Add(new GradientStop(Th.T(Color.FromArgb(0x00, 0x6F, 0xC8, 0xFF)), 0));
        beamFill.GradientStops.Add(new GradientStop(Th.T(Color.FromArgb(0xF0, 0xBF, 0xE6, 0xFF)), 0.5));
        beamFill.GradientStops.Add(new GradientStop(Th.T(Color.FromArgb(0x00, 0x6F, 0xC8, 0xFF)), 1));
        _beam.Fill = beamFill;
        _beam.Effect = new BlurEffect { Radius = 10 };
        _beam.RenderTransformOrigin = new Point(0.5, 0.5);
        _beam.RenderTransform = _beamScale;
        var root = new Grid();
        root.Children.Add(_canvas);
        root.Children.Add(_beam);
        Content = root;

        Shell.Changed += (key, open) => { if (_buttons.TryGetValue(key, out var b)) Light(b, open); };
        Shell.OnlineChanged += (online, text) => { _online = online; if (!online) Say(text); };
        App.Engine.Exited += _ => Dispatcher.Invoke(() => { _online = false; Say("Engine stopped"); });
        App.Engine.EventReceived += OnEvent;
        Loaded += (_, _) =>
        {
            CompositionTarget.Rendering += Tick;
            _ = LoadVoiceState();
            _ = LoadFace();
            if (PrefsStore.Bool("hub_ring_open", false)) SetRing(true, focus: false);
        };
        Closed += (_, _) => { CompositionTarget.Rendering -= Tick; App.Engine.EventReceived -= OnEvent; };

        Closing += (_, e) => { if (!Shell.Exiting) { e.Cancel = true; Shell.HideReactor(); } };
    }

    private void Place(UIElement e, double x, double y)
    {
        Canvas.SetLeft(e, x);
        Canvas.SetTop(e, y);
        _canvas.Children.Add(e);
    }

    private Button AddRingItem(string key, string glyph, string title)
    {
        var b = new Button
        {
            Tag = key, ToolTip = title, Width = IconSize, Height = IconSize, Content = glyph,
            Template = RoundTemplate(), FontFamily = (FontFamily)FindResource("Icons"), FontSize = 18,
            Opacity = 0, IsHitTestVisible = false, RenderTransform = new TranslateTransform(),
        };
        b.Click += RingClick;
        b.ToolTip = null; // our own label instead (tooltips are slow and can hide behind the hub)
        b.MouseEnter += (_, _) => ShowTitle(b, title);
        b.MouseLeave += (_, _) => _title.Visibility = Visibility.Collapsed;
        _buttons[key] = b;
        Light(b, Shell.IsOpen(key));
        Place(b, Center - IconSize / 2, Center - IconSize / 2);
        _ring.Add((b, 0, 0));
        return b;
    }

    private readonly Border _title = new()
    {
        Background = new SolidColorBrush(Color.FromArgb(0xE6, 0x0A, 0x0A, 0x0E)), CornerRadius = new CornerRadius(6),
        Padding = new Thickness(8, 3, 8, 3), IsHitTestVisible = false, Visibility = Visibility.Collapsed,
        Child = new TextBlock { Foreground = Brushes.White, FontSize = 12.5 },
    };

    /// <summary>For snapshots: shows one button's title as if hovered.</summary>
    public void PreviewTitle(string key)
    {
        if (_buttons.TryGetValue(key, out var b)) ShowTitle(b, Shell.Modules.FirstOrDefault(m => m.Key == key)?.Title ?? key);
    }

    /// <summary>The button's name, just inside the ring (between it and the reactor).</summary>
    private void ShowTitle(Button b, string title)
    {
        var (_, x, y) = _ring.First(r => r.B == b);
        ((TextBlock)_title.Child).Text = title;
        _title.BorderBrush = Th.Tint(new SolidColorBrush(Color.FromRgb(0x38, 0xB6, 0xFF)));
        _title.BorderThickness = new Thickness(1);
        _title.Measure(new Size(double.PositiveInfinity, double.PositiveInfinity));
        var d = Math.Sqrt(x * x + y * y);
        var k = d > 0 ? 132 / d : 0;
        Canvas.SetLeft(_title, Center + x * k - _title.DesiredSize.Width / 2);
        Canvas.SetTop(_title, Center + y * k - _title.DesiredSize.Height / 2);
        if (!_canvas.Children.Contains(_title)) _canvas.Children.Add(_title);
        Panel.SetZIndex(_title, 1000);
        _title.Visibility = Visibility.Visible;
    }

    private void LayoutRing()
    {
        for (int i = 0; i < _ring.Count; i++)
        {
            var a = -Math.PI / 2 + i * 2 * Math.PI / _ring.Count;
            _ring[i] = (_ring[i].B, RingRadius * Math.Cos(a), RingRadius * Math.Sin(a));
        }
    }

    private static ControlTemplate RoundTemplate()
    {
        var t = new ControlTemplate(typeof(Button));
        var grid = new FrameworkElementFactory(typeof(Grid));
        var disc = new FrameworkElementFactory(typeof(System.Windows.Shapes.Ellipse));
        disc.SetValue(System.Windows.Shapes.Shape.FillProperty, new TemplateBindingExtension(Control.BackgroundProperty));
        disc.SetValue(System.Windows.Shapes.Shape.StrokeProperty, new TemplateBindingExtension(Control.BorderBrushProperty));
        disc.SetValue(System.Windows.Shapes.Shape.StrokeThicknessProperty, 1.5);
        grid.AppendChild(disc);
        var cp = new FrameworkElementFactory(typeof(ContentPresenter));
        cp.SetValue(HorizontalAlignmentProperty, HorizontalAlignment.Center);
        cp.SetValue(VerticalAlignmentProperty, VerticalAlignment.Center);
        grid.AppendChild(cp);
        t.VisualTree = grid;
        var hover = new Trigger { Property = IsMouseOverProperty, Value = true };
        hover.Setters.Add(new Setter(RenderTransformOriginProperty, new Point(0.5, 0.5)));
        hover.Setters.Add(new Setter(BorderBrushProperty, Brushes.White));
        t.Triggers.Add(hover);
        return t;
    }

    private static void RingClick(object sender, RoutedEventArgs e) => Shell.Toggle((string)((Button)sender).Tag);

    private static void Light(Button b, bool open)
    {
        b.Background = new SolidColorBrush(open ? Th.T(Color.FromArgb(0xE0, 0x1F, 0x8C, 0xFF)) : Th.T(Color.FromArgb(0xD8, 0x07, 0x16, 0x30)));
        b.BorderBrush = new SolidColorBrush(open ? Th.T(Color.FromRgb(0xBF, 0xE8, 0xFF)) : Th.T(Color.FromArgb(0xC0, 0x38, 0xB6, 0xFF)));
        b.Foreground = open ? Brushes.White : new SolidColorBrush(Th.T(Color.FromRgb(0x7F, 0xC8, 0xFF)));
        b.Effect = new DropShadowEffect { Color = Th.T(Color.FromRgb(0x38, 0xB6, 0xFF)), BlurRadius = open ? 18 : 10, ShadowDepth = 0, Opacity = open ? 0.95 : 0.6 };
    }

    /// <summary>Fans the module ring out of the reactor (or folds it back in).</summary>
    public void SetRing(bool open, bool focus = true)
    {
        _ringOpen = open;
        if (!open) _title.Visibility = Visibility.Collapsed; // no button name left over the face
        for (int i = 0; i < _ring.Count; i++)
        {
            var (b, x, y) = _ring[i];
            var delay = TimeSpan.FromMilliseconds((open ? i : _ring.Count - i) * 14);
            var dur = new Duration(TimeSpan.FromMilliseconds(open ? 300 : 180));
            var ease = new System.Windows.Media.Animation.BackEase { Amplitude = 0.35, EasingMode = open ? System.Windows.Media.Animation.EasingMode.EaseOut : System.Windows.Media.Animation.EasingMode.EaseIn };
            var tr = (TranslateTransform)b.RenderTransform;
            tr.BeginAnimation(TranslateTransform.XProperty, new System.Windows.Media.Animation.DoubleAnimation(open ? x : 0, dur) { BeginTime = delay, EasingFunction = ease });
            tr.BeginAnimation(TranslateTransform.YProperty, new System.Windows.Media.Animation.DoubleAnimation(open ? y : 0, dur) { BeginTime = delay, EasingFunction = ease });
            b.BeginAnimation(OpacityProperty, new System.Windows.Media.Animation.DoubleAnimation(open ? 1 : 0, dur) { BeginTime = delay });
            b.IsHitTestVisible = open;
        }
        if (open && focus) Activate();
    }

    /// <summary>The user's face picture, if they made one (python -m jarvis.avatar).</summary>
    private async Task LoadFace()
    {
        try
        {
            var a = await App.Engine.Call("avatar.info");
            if (a?["available"]?.GetValue<bool>() != true) { _face.Photo = null; return; }
            var path = a["path"]!.ToString();
            var bmp = new System.Windows.Media.Imaging.BitmapImage();
            bmp.BeginInit();
            bmp.CacheOption = System.Windows.Media.Imaging.BitmapCacheOption.OnLoad;
            bmp.CreateOptions = System.Windows.Media.Imaging.BitmapCreateOptions.IgnoreImageCache;
            bmp.DecodePixelHeight = 600; // the dock face is small: decode smaller, use less memory
            bmp.UriSource = new Uri(path);
            bmp.EndInit();
            bmp.Freeze();
            Point P(JsonNode? n) => new(n![0]!.GetValue<double>(), n[1]!.GetValue<double>());
            var eyes = a["eyes"]!.AsArray().Select(P).ToArray();
            var mouth = a["mouth"]!;
            var chest = a["chest"];
            _face.Photo = new Controls.PhotoFace(bmp, eyes,
                new Point(mouth["x"]!.GetValue<double>(), mouth["y"]!.GetValue<double>()), mouth["w"]!.GetValue<double>(),
                chest is null ? null : new Point(chest["x"]!.GetValue<double>(), chest["y"]!.GetValue<double>()),
                chest?["r"]?.GetValue<double>() ?? 0, a["aspect"]!.GetValue<double>());
        }
        catch (Exception ex) when (ex is EngineException or System.IO.IOException or NotSupportedException
                                   or InvalidOperationException or UriFormatException or NullReferenceException)
        {
            _face.Photo = null; // no picture (or a damaged one): the wireframe face is used
        }
    }

    private async Task LoadVoiceState()
    {
        try
        {
            var s = await App.Engine.Call("voice.status");
            SetState(s?["state"]?.ToString() ?? "idle", announce: false);
        }
        catch (EngineException) { }
    }

    private void OnEvent(string name, JsonNode? data)
    {
        switch (name)
        {
            case "presence.left":
                PlayLeave(data?["to"]?.ToString() ?? "your other PC");
                break;
            case "presence.arrived":
                PlayArrive(data?["from"]?.ToString() ?? "your other PC");
                break;
            case "ready":
            case "avatar.changed": // a face was loaded from a file or copied from a linked PC
                _ = LoadFace();
                break;
            case "voice.state":
                SetState(data?["state"]?.ToString() ?? "idle", announce: true, data?["error"]?.ToString());
                break;
            case "voice.heard":
                Say((data?["source"]?.ToString() == "pc" ? "🎧 " : "") + "“" + data?["text"] + "”" + (data?["skipped"]?.GetValue<bool>() == true ? " (busy, skipped)" : ""), 4);
                break;
            case "voice.level":
                if (data?["env"] is JsonArray env)
                {
                    _env = env.Select(v => v?.GetValue<float>() ?? 0f).ToArray();
                    _envStep = data?["step"]?.GetValue<double>() ?? 0.05;
                    _envStart = _t;
                }
                break;
            case "voice.chunk" or "chat.chunk":
                Feel(data?["text"]?.ToString());
                break;
            case "voice.done" or "chat.done" or "chat.error":
                Feel("", done: true);
                break;
            case "voice.mute":
                ShowMute(data?["muted"]?.GetValue<bool>() == true);
                break;
            case "gamemode":
                Say(data?["active"]?.GetValue<bool>() == true ? "Game mode: GPU freed for " + data?["app"] : "Game mode off: brain loading", 6);
                break;
            case "presence":
                var p = data?["state"]?.ToString();
                if (p is "thinking" or "working" or "delegating") { if (_state is "idle" or "listening" or "off") SetState("thinking", announce: false); }
                else if (_state == "thinking") SetState("listening", announce: false);
                break;
        }
    }

    /// <summary>Show the talking face instead of the reactor (remembered).</summary>
    public void SetFace(bool on, bool save = true)
    {
        _showFace = on;
        _face.Visibility = on ? Visibility.Visible : Visibility.Collapsed;
        _core.Visibility = on ? Visibility.Collapsed : Visibility.Visible;
        Canvas.SetTop(_status, Center + (on ? FaceSize : CoreSize) / 2 + 2); // under the face / reactor
        if (save) PrefsStore.Write("dock_face", on);
    }

    /// <summary>For snapshots: plays a loud test voice so the talking face can be checked.</summary>
    public void SimulateTalk()
    {
        _env = Enumerable.Repeat(0.9f, 100).ToArray();
        _envStep = 0.05;
        _envStart = _t;
        _state = "speaking";
    }

    public void ToggleFace() => SetFace(!_showFace);

    /// <summary>Holds the face in one pose (snapshots); null lets him look around again.</summary>
    public void HoldPose(Controls.HeadPose? pose) => _face.Hold = pose;

    // --- moving between linked PCs ------------------------------------------------------------
    private static System.Windows.Media.Animation.DoubleAnimation Anim(double to, double ms, double delay = 0) =>
        new(to, TimeSpan.FromMilliseconds(ms))
        {
            BeginTime = TimeSpan.FromMilliseconds(delay),
            EasingFunction = new System.Windows.Media.Animation.CubicEase { EasingMode = System.Windows.Media.Animation.EasingMode.EaseInOut },
        };

    private void Beam(double delay)
    {
        _beamScale.BeginAnimation(ScaleTransform.ScaleYProperty, Anim(1, 260, delay));
        var op = new System.Windows.Media.Animation.DoubleAnimationUsingKeyFrames();
        op.KeyFrames.Add(new System.Windows.Media.Animation.LinearDoubleKeyFrame(0, TimeSpan.FromMilliseconds(delay)));
        op.KeyFrames.Add(new System.Windows.Media.Animation.LinearDoubleKeyFrame(1, TimeSpan.FromMilliseconds(delay + 180)));
        op.KeyFrames.Add(new System.Windows.Media.Animation.LinearDoubleKeyFrame(1, TimeSpan.FromMilliseconds(delay + 520)));
        op.KeyFrames.Add(new System.Windows.Media.Animation.LinearDoubleKeyFrame(0, TimeSpan.FromMilliseconds(delay + 900)));
        op.Completed += (_, _) => _beamScale.BeginAnimation(ScaleTransform.ScaleYProperty, null);
        _beam.BeginAnimation(OpacityProperty, op);
    }

    /// <summary>He beams out: powers up, folds into a line of light, shoots off, then the dock hides
    /// (the reactor_hidden setting is left alone: he comes back when called).</summary>
    public void PlayLeave(string to)
    {
        Say($"Heading over to {to}", 2);
        _face.SetMood("happy", 3);
        if (Controls.Reactor.ReducedMotion || !IsVisible) { Hide(); return; }
        _zoom.BeginAnimation(ScaleTransform.ScaleXProperty, Anim(1.08, 350, 700));
        _zoom.BeginAnimation(ScaleTransform.ScaleYProperty, Anim(1.08, 350, 700));
        var fold = Anim(0.02, 420, 1050);
        fold.Completed += (_, _) =>
        {
            var gone = Anim(0, 300);
            gone.Completed += (_, _) =>
            {
                Hide();
                _zoom.BeginAnimation(ScaleTransform.ScaleXProperty, null);
                _zoom.BeginAnimation(ScaleTransform.ScaleYProperty, null);
                _canvas.BeginAnimation(OpacityProperty, null);
                _zoom.ScaleX = _zoom.ScaleY = 1;
                _canvas.Opacity = 1;
            };
            _zoom.BeginAnimation(ScaleTransform.ScaleXProperty, gone);
            _canvas.BeginAnimation(OpacityProperty, Anim(0, 300));
        };
        _zoom.BeginAnimation(ScaleTransform.ScaleYProperty, fold);
        Beam(1150);
    }

    /// <summary>He beams in: a line of light, the dock unfolds out of it, then he rebuilds himself.</summary>
    public void PlayArrive(string from)
    {
        bool motion = !Controls.Reactor.ReducedMotion;
        if (motion)
        {
            _zoom.ScaleX = 0; _zoom.ScaleY = 0.02; _canvas.Opacity = 0;
        }
        ShowActivated = false;
        Show();
        if (WindowState == WindowState.Minimized) WindowState = WindowState.Normal;
        PrefsStore.Write("reactor_hidden", false);
        _face.Rebuild();
        _face.SetMood("happy", 4);
        Say($"Here from {from}", 3);
        if (!motion) return;
        Beam(0);
        _canvas.BeginAnimation(OpacityProperty, Anim(1, 250, 150));
        _zoom.BeginAnimation(ScaleTransform.ScaleXProperty, Anim(1, 380, 200));
        var open = Anim(1, 480, 520);
        open.Completed += (_, _) =>
        {
            _zoom.BeginAnimation(ScaleTransform.ScaleXProperty, null);
            _zoom.BeginAnimation(ScaleTransform.ScaleYProperty, null);
            _canvas.BeginAnimation(OpacityProperty, null);
            _zoom.ScaleX = _zoom.ScaleY = 1;
            _canvas.Opacity = 1;
        };
        _zoom.BeginAnimation(ScaleTransform.ScaleYProperty, open);
    }
    /// <summary>Snapshots: hold the build-up at one point; null lets it run.</summary>
    public void HoldBuild(double? at) => _face.HoldBuild = at;
    /// <summary>Snapshots: freeze the move-to-another-PC animation (null puts everything back).</summary>
    public void HoldTransfer(double? scaleX, double scaleY = 1, double beam = 0)
    {
        _zoom.BeginAnimation(ScaleTransform.ScaleXProperty, null);
        _zoom.BeginAnimation(ScaleTransform.ScaleYProperty, null);
        _beam.BeginAnimation(OpacityProperty, null);
        _beamScale.BeginAnimation(ScaleTransform.ScaleYProperty, null);
        _zoom.ScaleX = scaleX ?? 1;
        _zoom.ScaleY = scaleX is null ? 1 : scaleY;
        _beam.Opacity = scaleX is null ? 0 : beam;
        _beamScale.ScaleY = scaleX is null ? 0 : 1;
    }
    /// <summary>Snapshots: show one mood for a while.</summary>
    public void SetMood(string mood) => _face.SetMood(mood, 30);

    // his face shows a feeling from what he is saying (voice or chat), read as it streams
    private string _feelText = "";
    private void Feel(string? text, bool done = false)
    {
        _feelText = (_feelText + text);
        if (_feelText.Length > 400) _feelText = _feelText[^400..];
        if (done || System.Text.RegularExpressions.Regex.IsMatch(_feelText, @"[.!?]\s*$"))
        {
            _face.Feel(_feelText);
            _feelText = "";
        }
    }

    /// <summary>A click on the core: stop him if he's talking or thinking, else listen now.</summary>
    private async void ClickCore()
    {
        var busy = _state is "speaking" or "thinking" or "awake";
        Say(busy ? "Stopped" : "Listening… go ahead", busy ? 2 : 5);
        try { await App.Engine.Call(busy ? "voice.stop" : "voice.listen"); } catch (EngineException) { }
    }

    private void SetState(string state, bool announce, string? error = null)
    {
        if (state == "awake") { _flash = 1; _wave = 0; }
        _state = state;
        if (!announce) return;
        switch (state)
        {
            case "awake": Say("Yes, sir?"); break;
            case "hearing": Say("Hearing you…", 15); break;
            case "follow": Say("Still listening (5 s)…", 5); break;
            case "thinking": Say("Thinking…", 2); break;
            case "error": Say("Microphone problem: " + error, 6); break;
        }
    }

    private Button? _mute;
    // his real voice loudness (from the engine), played back in step with the audio
    private float[] _env = Array.Empty<float>();
    private double _envStep = 0.05, _envStart, _level, _think, _wave = -1;

    /// <summary>Mute / unmute your mic (the ring's mic button, the tray, or click to talk).</summary>
    public static async Task ToggleMute()
    {
        try { await App.Engine.Call("voice.mute"); }
        catch (EngineException) { }
    }

    private void ShowMute(bool muted)
    {
        if (_mute is not null)
        {
            Light(_mute, muted);
            _mute.Content = "\uEC54";  // mic off (lit while muted)
        }
        _muteTitle = muted ? "Unmute my mic" : "Mute my mic (Discord still heard)";
        Say(muted ? "Mic muted: I only hear Discord" : "Mic on", 4);
    }

    private string _muteTitle = "Mute my mic (Discord still heard)";

    private void Say(string text, double seconds = 3)
    {
        _status.Text = text;
        _statusUntil = _t + seconds;
    }

    /// <summary>The heartbeat: speed, glow and halo follow what JARVIS is doing.</summary>
    private void Tick(object? s, EventArgs e)
    {
        var now = ((RenderingEventArgs)e).RenderingTime;
        var dt = _last == TimeSpan.Zero ? 0 : Math.Min(0.1, (now - _last).TotalSeconds);
        _last = now;
        _t += dt;
        _flash = Math.Max(0, _flash - dt * 1.4);
        double speed, power, halo;
        bool calm = Reactor.ReducedMotion;
        switch (_state)
        {
            case "thinking":
                speed = 3.4; power = 0.95 + 0.05 * Math.Sin(_t * 7); halo = 1.08 + 0.04 * Math.Sin(_t * 7);
                break;
            case "speaking":
                var talk = _level; // his real loudness
                speed = 1.7; power = 0.82 + 0.18 * talk; halo = 1.0 + 0.12 * talk;
                break;
            case "hearing": // you are talking to him: bright, steady, quick ripple
                speed = 1.8; power = 0.97 + 0.05 * Math.Sin(_t * 10); halo = 1.13 + 0.03 * Math.Sin(_t * 10);
                break;
            case "awake":
                speed = 2.2; power = 1; halo = 1.1;
                break;
            default: // idle / listening: slow breathing
                var breath = (Math.Sin(_t * 1.5) + 1) / 2;
                speed = _state == "listening" ? 0.9 : 0.7; power = 0.78 + 0.17 * breath; halo = 0.95 + 0.07 * breath;
                break;
        }
        power = Math.Min(1.2, power + 0.35 * _flash);
        halo += 0.25 * _flash;
        if (!_online) { speed = 0.25; power = 0.45; halo = 0.85; }
        if (calm) { power = Math.Max(power, 0.85); halo = 1; }
        // live voice level (smoothed), thinking sweep fade, wake shockwave
        var idx = (int)((_t - _envStart) / _envStep);
        var target = idx >= 0 && idx < _env.Length ? _env[idx] : 0.0;
        _level += (target - _level) * Math.Min(1, dt * (target > _level ? 25 : 8));
        _think += ((_state == "thinking" ? 1.0 : 0.0) - _think) * Math.Min(1, dt * 4);
        if (_wave >= 0) { _wave += dt * 1.1; if (_wave >= 1) _wave = -1; }
        if (_level > 0.05) { power = Math.Min(1.2, power + 0.25 * _level); halo += 0.18 * _level; }
        _core.Level = calm ? 0 : _level;
        _core.Think = calm ? 0 : _think;
        _core.Wave = calm ? -1 : _wave;
        _core.Speed = speed;
        _core.Power = power;
        _core.Color = _online ? Th.T(Color.FromRgb(0x45, 0xC8, 0xFF)) : Th.T(Color.FromRgb(0xFF, 0x6A, 0x6A));
        if (_showFace)
        {
            _face.Level = calm ? 0 : _level;
            _face.Think = calm ? 0 : _think;
            _face.Flash = _flash;
            _face.Power = power;
            _face.Color = _online ? Th.T(Color.FromRgb(0x45, 0xC8, 0xFF)) : Th.T(Color.FromRgb(0xFF, 0x6A, 0x6A));
        }
        _haloScale.ScaleX = _haloScale.ScaleY = halo;
        _halo.Opacity = Math.Clamp(0.55 + 0.45 * (power - 0.75) / 0.45, 0.3, 1);
        var show = _t < _statusUntil ? 1.0 : 0.0;
        _status.Opacity += (show - _status.Opacity) * Math.Min(1, dt * 6);
    }

    private ContextMenu Menu()
    {
        var menu = new ContextMenu();
        void Add(string text, Action a)
        {
            var i = new MenuItem { Header = text };
            i.Click += (_, _) => a();
            menu.Items.Add(i);
        }
        var ring = new MenuItem { Header = "Module ring (buttons around the reactor)", IsCheckable = true };
        ring.Click += (_, _) => { SetRing(ring.IsChecked); PrefsStore.Write("hub_ring_open", ring.IsChecked); };
        menu.Opened += (_, _) => ring.IsChecked = _ringOpen;
        menu.Items.Add(ring);
        var face = new MenuItem { Header = "Talking face instead of the reactor", IsCheckable = true };
        face.Click += (_, _) => SetFace(face.IsChecked);
        menu.Opened += (_, _) => face.IsChecked = _showFace;
        menu.Items.Add(face);
        Add("Home", () => Shell.Open("home"));
        Add("Chat", () => Shell.Open("chat"));
        Add("Settings", () => Shell.Open("settings"));
        Add("Customize assistant (name, personality, voice)", PersonaPanel.Open);
        var send = new MenuItem { Header = "Send JARVIS to another PC" };
        send.Items.Add(new MenuItem { Header = "Looking for linked PCs…" });
        menu.Opened += async (_, _) => await Transfer.FillMenu(send);
        menu.Items.Add(send);
        Add("Web command center (opens in your browser)", Shell.OpenWeb);
        Add("Close all modules", Shell.CloseAll);
        menu.Items.Add(new Separator());
        Add("Setup Guide", Shell.OpenSetupGuide);
        var top = new MenuItem { Header = "Reactor always on top", IsCheckable = true, IsChecked = Topmost };
        top.Click += (_, _) => { Topmost = top.IsChecked; PrefsStore.Write("dock_on_top", Topmost); };
        menu.Items.Add(top);
        Add("Hide reactor (icon stays by the clock)", Shell.HideReactor);
        menu.Items.Add(new Separator());
        Add("Exit JARVIS", Shell.Exit);
        return menu;
    }
}
