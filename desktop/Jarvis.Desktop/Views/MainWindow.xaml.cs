using Jarvis.Desktop.Services;
using Jarvis.Desktop.Controls;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;

namespace Jarvis.Desktop.Views;

public partial class MainWindow : Window
{
    // Economy, Bot Lab and Stock Lab were taken out (2026-12-09, the user: "too much"). Their pages
    // still exist (FuturePages); see docs/ideas/READD_ECONOMY_BOTS_STOCKS.md to put them back.
    public static readonly (string Key, string Title, string Glyph)[] Sections =
    {
        ("home", "Home", ""), ("chat", "Chat", ""), ("approvals", "Approvals", ""),
        ("tasks", "Tasks", ""), ("stockworld", "NEXORA", "\uE9D2"), ("agentworld", "Agent World", "\uE909"),
        ("research", "Research", ""), ("discord", "Discord", ""),
        ("automations", "Automations", ""), ("system", "System Monitor", ""),
        ("files", "File Manager", ""), ("printer", "Printer", ""), ("memory", "Memory", ""), ("learn", "Learn", ""),
        ("activity", "Activity Log", ""), ("logs", "Logs", ""), ("settings", "Settings", ""), ("updates", "Updates", ""),
    };

    private readonly Dictionary<string, RadioButton> _nav = new();
    private readonly Dictionary<string, FrameworkElement> _pages = new();

    public MainWindow()
    {
        InitializeComponent();
        Th.TintTree(this);  // the colours written in the XAML follow the theme
        foreach (var (key, title, glyph) in Sections)
        {
            var rb = new RadioButton { Content = title, Tag = glyph, Style = (Style)FindResource("NavItem"), GroupName = "nav" };
            rb.Checked += (_, _) => ShowPage(key);
            Nav.Children.Add(rb);
            _nav[key] = rb;
        }
        StateChanged += (_, _) =>
        {
            // A maximized borderless window overhangs the screen by the resize border; pad it back.
            Frame.Margin = WindowState == WindowState.Maximized ? new Thickness(7) : new Thickness(0);
            MaxBtn.Content = WindowState == WindowState.Maximized ? "" : "";
        };
        App.Engine.Exited += _ => SetOnline(false, "Engine stopped");
        Shell.OnlineChanged += SetOnline;
        Closed += (_, _) => Shell.OnlineChanged -= SetOnline;
        // Closing the window quits JARVIS completely (engine, voice, hub, orb), so nothing keeps
        // running in the background, unless "keep running in the tray" is on in Settings.
        Closing += (_, _) =>
        {
            if (!Shell.Exiting && !PrefsStore.Bool("keep_in_tray", false))
                Dispatcher.BeginInvoke(Shell.Exit);
        };
        SetMode(false);
        App.Engine.EventReceived += OnModeEvent;
        Closed += (_, _) => App.Engine.EventReceived -= OnModeEvent;
        Loaded += async (_, _) =>
        {
            try { SetMode((await App.Engine.Call("chat.styles"))?["unfiltered"]?.GetValue<bool>() == true); }
            catch (EngineException) { }
        };
        Navigate("home");
    }

    public void BringToFront(string section)
    {
        if (WindowState == WindowState.Minimized) WindowState = WindowState.Normal;
        Show();
        Activate();
        Navigate(section);
    }

    public HomeView Home => (HomeView)_pages["home"];

    public void Navigate(string key)
    {
        if (_nav.TryGetValue(key, out var rb)) rb.IsChecked = true;
    }

    private void ShowPage(string key)
    {
        if (!_pages.TryGetValue(key, out var page))
        {
            page = Shell.Create(key);
            _pages[key] = page;
        }
        Page.Content = page;
    }

    public void SetOnline(bool online, string text)
    {
        var brush = (Brush)FindResource(online ? "Ok" : "Bad");
        OnlineDot.Fill = brush;
        OnlineText.Foreground = brush;
        OnlineText.Text = text;
    }

    // ---- Good / Bad mode: one click here, or by voice; every window follows at once ----------
    private bool _bad;

    private void SetMode(bool bad)
    {
        _bad = bad;
        var color = bad ? Color.FromRgb(0xFF, 0x5A, 0x6E) : Color.FromRgb(0x2E, 0xE0, 0x8A);
        var brush = new SolidColorBrush(color);
        var row = new StackPanel { Orientation = Orientation.Horizontal };
        row.Children.Add(new TextBlock { Text = bad ? "\uE7BA" : "\uE76E", FontFamily = (FontFamily)FindResource("Icons"), FontSize = 12, Foreground = brush, VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(0, 0, 6, 0) });
        row.Children.Add(new TextBlock { Text = bad ? "Bad mode" : "Good mode", FontWeight = FontWeights.SemiBold, Foreground = brush, VerticalAlignment = VerticalAlignment.Center });
        ModeBtn.Content = row;
        ModeBtn.BorderBrush = brush;
    }

    private async void ToggleMode(object sender, RoutedEventArgs e)
    {
        var bad = !_bad;
        SetMode(bad);
        try { SetMode((await App.Engine.Call("chat.set_style", new { name = "unfiltered", on = bad }))?["unfiltered"]?.GetValue<bool>() == true); }
        catch (EngineException ex) { SetMode(!bad); MessageBox.Show(ex.Message, "J.A.R.V.I.S."); }
    }

    private void OnModeEvent(string name, System.Text.Json.Nodes.JsonNode? data)
    {
        if (name == "chat.style" && data?["name"]?.ToString() == "unfiltered")
            Dispatcher.Invoke(() => SetMode(data["on"]?.GetValue<bool>() == true));
    }

    private void Minimize(object sender, RoutedEventArgs e) => WindowState = WindowState.Minimized;
    private void Maximize(object sender, RoutedEventArgs e) =>
        WindowState = WindowState == WindowState.Maximized ? WindowState.Normal : WindowState.Maximized;
    private void CloseWindow(object sender, RoutedEventArgs e) => Close();
}
