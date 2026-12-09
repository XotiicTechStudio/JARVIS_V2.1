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
        ("agents", "Agent HQ", ""), ("tasks", "Tasks", ""),
        ("research", "Research", ""), ("discord", "Discord", ""),
        ("automations", "Automations", ""), ("system", "System Monitor", ""),
        ("files", "File Manager", ""), ("memory", "Memory", ""),
        ("activity", "Activity Log", ""), ("settings", "Settings", ""), ("updates", "Updates", ""),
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

    private void Minimize(object sender, RoutedEventArgs e) => WindowState = WindowState.Minimized;
    private void Maximize(object sender, RoutedEventArgs e) =>
        WindowState = WindowState == WindowState.Maximized ? WindowState.Normal : WindowState.Maximized;
    private void CloseWindow(object sender, RoutedEventArgs e) => Close();
}
