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
        "agents" => FuturePages.Agents(),
        "economy" => FuturePages.Economy(),
        "tasks" => FuturePages.Tasks(),
        "research" => FuturePages.Research(),
        "bots" => FuturePages.Bots(),
        "stocks" => FuturePages.Stocks(),
        "automations" => FuturePages.Automations(),
        "files" => FuturePages.Files(),
        _ => new PlaceholderView(key),
    };

    public static void Start()
    {
        Dock = new DockWindow();
        Application.Current.MainWindow = Dock;
        Dock.Show();
        var saved = PrefsStore.Read()["modules_open"] as JsonArray;
        var keys = saved?.Select(n => n?.ToString() ?? "").Where(k => Modules.Any(m => m.Key == k)).ToList()
                   ?? new List<string> { "home" };
        foreach (var k in keys) Open(k, save: false);
        ApplyWidgetPrefs();
        if (!PrefsStore.Bool("setup_done", false)) OpenSetupGuide();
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

    public static void SetOnline(bool online, string text) => OnlineChanged?.Invoke(online, text);

    public static void Exit()
    {
        Exiting = true;
        SaveOpen();
        foreach (var w in Open_.Values.ToList()) w.Close();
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

/// <summary>The floating launcher: reactor, one button per module (lit when open), and the menu.</summary>
public sealed class DockWindow : Window
{
    private readonly Dictionary<string, Button> _buttons = new();
    private readonly System.Windows.Shapes.Ellipse _dot = new() { Width = 8, Height = 8, Fill = Ui.B("Ok"), HorizontalAlignment = HorizontalAlignment.Center, Margin = new Thickness(0, 4, 0, 6) };

    public DockWindow()
    {
        Title = "J.A.R.V.I.S.";
        WindowStyle = WindowStyle.None;
        AllowsTransparency = true;
        Background = Brushes.Transparent;
        ResizeMode = ResizeMode.NoResize;
        SizeToContent = SizeToContent.WidthAndHeight;
        FontFamily = (FontFamily)FindResource("Ui");
        Topmost = PrefsStore.Bool("dock_on_top", true);
        WindowStartupLocation = WindowStartupLocation.Manual;
        var area = SystemParameters.WorkArea;
        int x = PrefsStore.Int("dock_x", -1), y = PrefsStore.Int("dock_y", -1);
        Left = x >= 0 && x < SystemParameters.VirtualScreenWidth - 40 ? x : area.Left + 12;
        Top = y >= 0 && y < SystemParameters.VirtualScreenHeight - 80 ? y : area.Top + 40;

        var st = new StackPanel();
        var grip = new Border { Height = 14, Background = Brushes.Transparent, Cursor = Cursors.SizeAll, ToolTip = "Drag to move", Child = Ui.Text("• • •", "Small", 9, "Muted") };
        ((TextBlock)grip.Child).HorizontalAlignment = HorizontalAlignment.Center;
        st.Children.Add(grip);
        var core = new Button { Style = (Style)FindResource("CaptionButton"), Width = 56, Height = 56, ToolTip = "JARVIS Assistant", Content = new Reactor { Width = 46, Height = 46, Speed = 0.7 } };
        core.Click += (_, _) => Shell.Toggle("assistant");
        st.Children.Add(core);
        st.Children.Add(_dot);
        foreach (var m in Shell.Modules) st.Children.Add(Item(m.Key, m.Glyph, m.Title));
        st.Children.Add(new Border { Height = 1, Background = Ui.B("EdgeSoft"), Margin = new Thickness(6, 6, 6, 6) });
        st.Children.Add(Item("overview", "", "System Overview widget"));
        var more = Item("menu", "", "More");
        more.Click -= ItemClick;
        more.Click += (_, _) => { more.ContextMenu!.PlacementTarget = more; more.ContextMenu.Placement = PlacementMode.Right; more.ContextMenu.IsOpen = true; };
        more.ContextMenu = Menu();
        st.Children.Add(more);
        Content = new HudPanel { Child = st, Margin = new Thickness(10), Padding = new Thickness(6, 4, 6, 8), Cut = 10 };
        ContextMenu = Menu();

        MouseLeftButtonDown += (_, e) =>
        {
            if (e.OriginalSource is DependencyObject d && FindButton(d) is not null) return;
            try { DragMove(); } catch (InvalidOperationException) { }
            PrefsStore.Write("dock_x", (int)Left);
            PrefsStore.Write("dock_y", (int)Top);
        };
        Shell.Changed += (key, open) => { if (_buttons.TryGetValue(key, out var b)) Light(b, open); };
        Shell.OnlineChanged += (online, text) => { _dot.Fill = Ui.B(online ? "Ok" : "Bad"); _dot.ToolTip = text; };
        App.Engine.Exited += _ => Dispatcher.Invoke(() => { _dot.Fill = Ui.B("Bad"); _dot.ToolTip = "Engine stopped"; });
    }

    private static Button? FindButton(DependencyObject d)
    {
        for (var x = d; x is not null; x = x is Visual or System.Windows.Media.Media3D.Visual3D ? VisualTreeHelper.GetParent(x) : LogicalTreeHelper.GetParent(x))
            if (x is Button b) return b;
        return null;
    }

    private Button Item(string key, string glyph, string title)
    {
        var b = new Button
        {
            Tag = key, ToolTip = title, Width = 44, Height = 40, Margin = new Thickness(0, 1, 0, 1),
            Style = (Style)FindResource("CaptionButton"), FontFamily = (FontFamily)FindResource("Icons"), FontSize = 17,
            Content = glyph, Foreground = new SolidColorBrush(Color.FromRgb(0x7F, 0xC8, 0xFF)),
        };
        b.Click += ItemClick;
        _buttons[key] = b;
        Light(b, Shell.IsOpen(key));
        return b;
    }

    private static void ItemClick(object sender, RoutedEventArgs e) => Shell.Toggle((string)((Button)sender).Tag);

    private static void Light(Button b, bool open)
    {
        b.Background = open ? new SolidColorBrush(Color.FromArgb(0x66, 0x1F, 0x8C, 0xFF)) : Brushes.Transparent;
        b.Foreground = open ? Brushes.White : new SolidColorBrush(Color.FromRgb(0x7F, 0xC8, 0xFF));
        b.Effect = open ? (Effect)Application.Current.FindResource("SoftGlow") : null;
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
        Add("Assistant widget", () => Shell.Toggle("assistant"));
        Add("Open Home, Chat and System", () => { Shell.Open("home"); Shell.Open("chat"); Shell.Open("system"); });
        Add("Close all modules", Shell.CloseAll);
        Add("Setup Guide", Shell.OpenSetupGuide);
        var top = new MenuItem { Header = "Dock always on top", IsCheckable = true, IsChecked = Topmost };
        top.Click += (_, _) => { Topmost = top.IsChecked; PrefsStore.Write("dock_on_top", Topmost); };
        menu.Items.Add(top);
        menu.Items.Add(new Separator());
        Add("Exit JARVIS", Shell.Exit);
        return menu;
    }
}
