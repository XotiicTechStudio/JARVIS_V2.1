using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;

namespace Jarvis.Desktop.Views;

public partial class MainWindow : Window
{
    public static readonly (string Key, string Title, string Glyph)[] Sections =
    {
        ("home", "Home", ""), ("chat", "Chat", ""), ("approvals", "Approvals", ""),
        ("agents", "Agent HQ", ""), ("economy", "Economy", ""), ("tasks", "Tasks", ""),
        ("research", "Research", ""), ("bots", "Bot Lab", ""), ("stocks", "Stock Lab", ""),
        ("automations", "Automations", ""), ("system", "System Monitor", ""),
        ("files", "File Manager", ""), ("memory", "Memory", ""),
        ("activity", "Activity Log", ""), ("settings", "Settings", ""),
    };

    private readonly Dictionary<string, RadioButton> _nav = new();
    private readonly Dictionary<string, FrameworkElement> _pages = new();

    public MainWindow()
    {
        InitializeComponent();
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
        Navigate("home");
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
            page = key switch
            {
                "home" => new HomeView(this),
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
                _ => new PlaceholderView(Sections.First(s => s.Key == key).Title),
            };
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
