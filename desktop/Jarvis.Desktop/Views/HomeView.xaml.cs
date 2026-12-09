using Jarvis.Desktop.Controls;
using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Threading;
using Jarvis.Desktop.Services;

namespace Jarvis.Desktop.Views;

public partial class HomeView : UserControl
{
    private static readonly Dictionary<string, (string Text, string Brush, double Speed)> States = new()
    {
        ["idle"] = ("System Online", "Ok", 1.0), ["listening"] = ("Listening", "Accent", 2.0),
        ["thinking"] = ("Thinking", "Accent", 3.2), ["speaking"] = ("Speaking", "Accent", 2.2),
        ["working"] = ("Working", "Accent", 2.6), ["delegating"] = ("Delegating", "Accent", 2.6),
        ["warning"] = ("Attention needed", "Warn", 1.4), ["error"] = ("Error", "Bad", 0.8),
    };

    private readonly DispatcherTimer _timer = new() { Interval = TimeSpan.FromSeconds(10) };

    public HomeView()
    {
        InitializeComponent();
        Th.TintTree(this);  // the colours written in the XAML follow the theme
        foreach (var (glyph, title, sub, key) in new[]
                 {
                     ("", "Open Chat", "Talk to JARVIS", "chat"), ("", "Agent HQ", "Manage agents", "agents"),
                     ("", "Bot Lab", "Run bots", "bots"), ("", "Stock Lab", "Paper trading", "stocks"),
                     ("", "Settings", "Customize", "settings"),
                 })
            Quick.Children.Add(Tile(glyph, title, sub, key));
        Quote.Text = Greeting() + "\nEverything is running smoothly.";
        App.Engine.EventReceived += OnEvent;
        _timer.Tick += async (_, _) => await LoadActivity();
        Loaded += async (_, _) => { _timer.Start(); await LoadAsync(); };
        Controls.Ui.Refresh(this, LoadActivity);
        Unloaded += (_, _) => _timer.Stop();
    }

    private Button Tile(string glyph, string title, string sub, string key)
    {
        var icon = new TextBlock { Text = glyph, Style = (Style)FindResource("Icon"), FontSize = 26, Foreground = (Brush)FindResource("Accent"), Effect = (System.Windows.Media.Effects.Effect)FindResource("SoftGlow") };
        var texts = new StackPanel { Margin = new Thickness(12, 0, 0, 0), VerticalAlignment = VerticalAlignment.Center };
        texts.Children.Add(new TextBlock { Text = title, Style = (Style)FindResource("Body"), FontWeight = FontWeights.SemiBold });
        texts.Children.Add(new TextBlock { Text = sub, Style = (Style)FindResource("Small") });
        var row = new StackPanel { Orientation = Orientation.Horizontal };
        row.Children.Add(icon);
        row.Children.Add(texts);
        var b = new Button { Content = row, Style = (Style)FindResource("QuickTile"), Margin = new Thickness(0, 0, key == "settings" ? 0 : 10, 0), Height = 64 };
        b.Click += (_, _) => Shell.Open(key);
        return b;
    }

    private static string Greeting()
    {
        var h = DateTime.Now.Hour;
        var part = h < 5 ? "Working late" : h < 12 ? "Good morning" : h < 18 ? "Good afternoon" : "Good evening";
        return $"“{part}, sir.";
    }

    public async Task LoadAsync()
    {
        try
        {
            var st = await App.Engine.Call("status");
            ApplyPresence(st?["presence"]?["state"]?.ToString() ?? "idle", st?["presence"]?["reason"]?.ToString() ?? "");
            var model = st?["model"];
            BrainText.Text = st?["brain"]?.ToString() ?? "none";
            MemText.Text = $"{st?["memories"]} notes";
            ApprText.Text = st?["approvals"]?.ToString() == "0" ? "none waiting" : $"{st?["approvals"]} waiting";
            AuditText.Text = st?["audit_ok"]?.GetValue<bool>() == true ? "verified" : "CHECK FAILED";
            AuditText.Foreground = (Brush)FindResource(st?["audit_ok"]?.GetValue<bool>() == true ? "Ok" : "Bad");
            bool ready = model?["ready"]?.GetValue<bool>() ?? false;
            Quote.Text = Greeting() + (ready
                ? $" Everything is running smoothly.”"
                : $" The AI brain is not ready: {model?["error"]}”");
            ApplyMetrics(await App.Engine.Call("metrics"));
        }
        catch (EngineException ex)
        {
            Shell.SetOnline(false, "Offline");
            Quote.Text = "The engine is not answering: " + ex.Message;
        }
        await LoadActivity();
    }

    private async Task LoadActivity()
    {
        JsonNode? rows;
        try { rows = await App.Engine.Call("activity.recent", new { limit = 30 }); }
        catch (EngineException) { return; }
        ActivityList.Children.Clear();
        foreach (var r in rows?.AsArray() ?? new JsonArray())
        {
            if (r is null) continue;
            var outcome = r["outcome"]?.ToString() ?? "";
            var g = new Grid { Margin = new Thickness(0, 4, 0, 4) };
            g.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
            g.ColumnDefinitions.Add(new ColumnDefinition());
            g.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
            var badge = new Border
            {
                Width = 26, Height = 26, CornerRadius = new CornerRadius(6),
                Background = new SolidColorBrush(Th.T(Color.FromArgb(0x55, 0x1F, 0x78, 0xF0))),
                Child = new TextBlock { Text = Glyph(r["action"]?.ToString() ?? ""), Style = (Style)FindResource("Icon"), FontSize = 13, Foreground = Brushes.White, HorizontalAlignment = HorizontalAlignment.Center },
            };
            var text = new TextBlock { Text = Describe(r), Style = (Style)FindResource("Body"), Margin = new Thickness(12, 0, 8, 0), VerticalAlignment = VerticalAlignment.Center };
            if (outcome is "denied" or "error") text.Foreground = (Brush)FindResource("Warn");
            var when = new TextBlock { Text = Ago(r["ts"]?.ToString()), Style = (Style)FindResource("Small"), VerticalAlignment = VerticalAlignment.Center };
            Grid.SetColumn(text, 1);
            Grid.SetColumn(when, 2);
            g.Children.Add(badge);
            g.Children.Add(text);
            g.Children.Add(when);
            ActivityList.Children.Add(g);
        }
    }

    private static string Glyph(string action) => action.Split('.')[0] switch
    {
        "chat" => "", "memory" => "", "model" => "", "approval" => "",
        "app" => "", "permission" => "", _ => "",
    };

    private static string Describe(JsonNode r)
    {
        var action = r["action"]?.ToString() ?? "";
        var actor = r["actor"]?.ToString() ?? "";
        var who = actor.StartsWith("user") ? "You" : actor.StartsWith("agent:") ? actor[6..].ToUpperInvariant() : "JARVIS";
        var friendly = action switch
        {
            "app.start" => "JARVIS started", "app.stop" => "JARVIS shut down",
            "memory.add" => "saved a memory", "memory.delete" => "forgot a memory", "memory.update" => "edited a memory",
            "model.set" => "changed the main brain", "model.pull" => "downloaded a model",
            "approval.request" => "asked for approval", "approval.decide" => "answered an approval",
            _ => null,
        };
        if (friendly is not null && action.StartsWith("app.")) return friendly;
        if (friendly is not null) return $"{who} {friendly}";
        var words = action.Replace('_', ' ').Split('.');
        var what = string.Join(" ", words.Reverse());
        var outcome = r["outcome"]?.ToString();
        return $"{who}: {what}{(outcome is null or "ok" or "info" ? "" : $" ({outcome})")}";
    }

    private static string Ago(string? iso)
    {
        if (!DateTime.TryParse(iso, null, System.Globalization.DateTimeStyles.AssumeUniversal | System.Globalization.DateTimeStyles.AdjustToUniversal, out var t)) return "";
        var d = DateTime.UtcNow - t;
        if (d.TotalSeconds < 60) return "just now";
        if (d.TotalMinutes < 60) return $"{(int)d.TotalMinutes}m ago";
        if (d.TotalHours < 24) return $"{(int)d.TotalHours}h ago";
        return $"{(int)d.TotalDays}d ago";
    }

    private void OnEvent(string name, JsonNode? data)
    {
        if (name == "metrics") ApplyMetrics(data);
        else if (name == "presence") ApplyPresence(data?["state"]?.ToString() ?? "idle", data?["reason"]?.ToString() ?? "");
        else if (name == "notification") _ = LoadActivity();
    }

    private static double? Num(JsonNode? n) => n is JsonValue v && v.TryGetValue<double>(out var d) ? d : null;

    private void ApplyMetrics(JsonNode? m)
    {
        if (m is null) return;
        CpuRing.Value = Num(m["cpu"]);
        GpuRing.Value = Num(m["gpu"]);
        RamRing.Value = Num(m["ram"]);
        VramRing.Value = Num(m["vram"]);
        var gpu = m["gpu_name"]?.ToString() ?? "";
        GpuText.Text = gpu.Length == 0 ? "not found" : gpu.Replace("NVIDIA GeForce ", "");
        if (Num(m["uptime"]) is double up)
        {
            var t = TimeSpan.FromSeconds(up);
            UptimeText.Text = t.TotalDays >= 1 ? $"{(int)t.TotalDays}d {t.Hours}h" : $"{t.Hours}h {t.Minutes}m";
        }
    }

    private void ApplyPresence(string state, string reason)
    {
        var (text, brushKey, speed) = States.TryGetValue(state, out var s) ? s : States["idle"];
        var brush = (SolidColorBrush)FindResource(brushKey);
        StateText.Text = text;
        Core.Speed = speed;
        Core.Color = state is "warning" or "error" ? brush.Color : Th.T(Color.FromRgb(0x38, 0xB6, 0xFF));
        JarvisState.Text = state == "idle" ? "Online" : text;
        JarvisState.Foreground = brush;
        JarvisDot.Fill = brush;
        JarvisReason.Text = reason;
        Shell.SetOnline(state != "error", state == "error" ? "Error" : "Online");
    }

    private void OpenAgents(object sender, RoutedEventArgs e) => Shell.Open("agents");
    private void OpenActivity(object sender, RoutedEventArgs e) => Shell.Open("activity");
}
