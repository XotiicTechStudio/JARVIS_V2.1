using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Threading;
using Jarvis.Desktop.Controls;
using Jarvis.Desktop.Services;

namespace Jarvis.Desktop.Views;

internal static class PageGrid
{
    /// <summary>True while building a page for a module window: its title bar already names it.</summary>
    public static bool Compact { get; set; }

    public static Grid Make(string title, string subtitle, UIElement? right = null)
    {
        var g = new Grid();
        g.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        g.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        g.RowDefinitions.Add(new RowDefinition());
        if (!Compact) g.Children.Add(Ui.Header(title, subtitle, right));
        else if (right is FrameworkElement r)
        {
            r.HorizontalAlignment = HorizontalAlignment.Right;
            r.Margin = new Thickness(0, 0, 0, 8);
            g.Children.Add(r);
        }
        return g;
    }

    public static void Put(Grid g, UIElement e, int row)
    {
        Grid.SetRow(e, row);
        g.Children.Add(e);
    }
}

/// <summary>Sensitive actions waiting for the user's yes or no. Only the user decides.</summary>
public sealed class ApprovalsView : UserControl
{
    private readonly StackPanel _list = new();

    public ApprovalsView()
    {
        var g = PageGrid.Make("Approvals", "Sensitive actions wait here for your yes or no. JARVIS can never approve his own.",
            Ui.Button("Refresh", "", click: async (_, _) => await Load()));
        PageGrid.Put(g, Ui.Section("Waiting for you", Ui.Scroll(_list), glyph: ""), 2);
        Content = g;
        App.Engine.EventReceived += (n, _d) => { if (n == "approvals") _ = Load(); };
        Loaded += async (_, _) => await Load();
    }

    private async Task Load()
    {
        JsonNode? rows;
        try { rows = await App.Engine.Call("approvals.pending"); }
        catch (EngineException ex) { _list.Children.Clear(); _list.Children.Add(Ui.Text("Engine offline: " + ex.Message, brush: "Warn")); return; }
        _list.Children.Clear();
        var items = rows?.AsArray() ?? new JsonArray();
        if (items.Count == 0)
        {
            _list.Children.Add(Ui.Empty("", "Nothing waiting", "When an agent or tool wants to do something sensitive (delete files, install software, send messages), it stops and asks you here."));
            return;
        }
        foreach (var a in items)
        {
            if (a is null) continue;
            var id = a["id"]!.ToString();
            var risk = a["risk"]?.ToString() ?? "";
            var card = new StackPanel();
            var top = new StackPanel { Orientation = Orientation.Horizontal };
            top.Children.Add(Ui.Tag(risk.ToUpperInvariant(), risk is "high" or "critical" ? "Bad" : "Warn"));
            var act = Ui.Text(a["action"]?.ToString() ?? "", "PanelTitle", 14);
            act.Margin = new Thickness(10, 0, 0, 0);
            top.Children.Add(act);
            card.Children.Add(top);
            var sum = Ui.Text(a["summary"]?.ToString() ?? "", "Body", wrap: true);
            sum.Margin = new Thickness(0, 8, 0, 4);
            card.Children.Add(sum);
            card.Children.Add(Ui.Text($"Requested by {a["requester"]} · {Ui.Ago(a["created_at"]?.ToString())}", "Small"));
            var buttons = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 10, 0, 0) };
            buttons.Children.Add(Ui.Button("Approve", "", true, async (_, _) => await Decide(id, true)));
            buttons.Children.Add(Ui.Button("Deny", "", false, async (_, _) => await Decide(id, false)));
            card.Children.Add(buttons);
            _list.Children.Add(new HudPanel { Child = card, Margin = new Thickness(0, 0, 6, 10), Intensity = 0.8 });
        }
    }

    private async Task Decide(string id, bool approve)
    {
        try { await App.Engine.Call("approvals.decide", new { approval_id = id, approve }); }
        catch (EngineException ex) { MessageBox.Show(ex.Message, "J.A.R.V.I.S."); }
        await Load();
    }
}

/// <summary>What JARVIS remembers: add, search, forget.</summary>
public sealed class MemoryView : UserControl
{
    private readonly StackPanel _list = new();
    private readonly TextBox _search = Ui.Input("Search memories…", 200);
    private readonly TextBox _new = Ui.Input("Something JARVIS should remember…", 500);
    private readonly CheckBox _pin = new() { Content = "Pin (always remembered)", Margin = new Thickness(12, 0, 12, 0), VerticalAlignment = VerticalAlignment.Center };
    private readonly DispatcherTimer _debounce = new() { Interval = TimeSpan.FromMilliseconds(300) };
    private readonly MemoryMap _map = new() { MinHeight = 360 };
    private readonly TextBlock _detail = Ui.Text("Click a dot to see that memory. Lines join memories to the topics they share.", "Small", brush: "Muted");
    private readonly Button _forget;
    private readonly Button _listBtn, _mapBtn;
    private readonly FrameworkElement _listView, _mapView;
    private bool _showMap;
    private long? _picked;

    public MemoryView()
    {
        var g = PageGrid.Make("Memory", "What JARVIS remembers about you. Pinned notes go into every conversation.");
        var add = new DockPanel { Margin = new Thickness(0, 0, 10, 10) };
        var save = Ui.Button("Remember", "", true, async (_, _) => await Add());
        DockPanel.SetDock(save, Dock.Right);
        DockPanel.SetDock(_pin, Dock.Right);
        add.Children.Add(save);
        add.Children.Add(_pin);
        add.Children.Add(_new);
        _new.KeyDown += async (_, e) => { if (e.Key == System.Windows.Input.Key.Enter) await Add(); };
        PageGrid.Put(g, add, 1);
        _search.Width = 260;
        _search.TextChanged += (_, _) => { _debounce.Stop(); _debounce.Start(); };
        _debounce.Tick += async (_, _) => { _debounce.Stop(); await Load(); };
        // List | Map switch (the map: his core, the topics memories share, every memory linked)
        _listBtn = Ui.Button("List", "\uE8FD", click: async (_, _) => await ShowMap(false));
        _mapBtn = Ui.Button("Map", "\uE909", click: async (_, _) => await ShowMap(true), tip: "See how what he knows connects");
        _listBtn.Margin = _mapBtn.Margin = new Thickness(0, 0, 8, 0);
        var right = new StackPanel { Orientation = Orientation.Horizontal };
        right.Children.Add(_listBtn);
        right.Children.Add(_mapBtn);
        right.Children.Add(_search);
        _forget = Ui.Button("Forget this", "\uE74D", click: async (_, _) => await Forget());
        _forget.Visibility = Visibility.Collapsed;
        var mapDock = new DockPanel();
        var bottom = new DockPanel { Margin = new Thickness(0, 6, 0, 0) };
        DockPanel.SetDock(_forget, Dock.Right);
        bottom.Children.Add(_forget);
        _detail.TextWrapping = TextWrapping.Wrap;
        bottom.Children.Add(_detail);
        DockPanel.SetDock(bottom, Dock.Bottom);
        mapDock.Children.Add(bottom);
        mapDock.Children.Add(_map);
        _map.Picked += m =>
        {
            _picked = m?["id"]?.GetValue<long>();
            _forget.Visibility = _picked is null ? Visibility.Collapsed : Visibility.Visible;
            if (m is null) return;
            var src = m["source"]?.ToString() switch { "auto" => "he learned it", "chat" => "you said “remember”", _ => "you added it" };
            _detail.Text = $"{m["text"]}\n{(m["pinned"]?.GetValue<bool>() == true ? "Pinned. " : "")}{Cap(m["kind"]?.ToString())}, {src}.";
        };
        _listView = Ui.Scroll(_list);
        _mapView = mapDock;
        _mapView.Visibility = Visibility.Collapsed;
        var views = new Grid();
        views.Children.Add(_listView);
        views.Children.Add(_mapView);
        PageGrid.Put(g, Ui.Section("Memories", views, right, ""), 2);
        Loaded += (_, _) => Mark();
        Content = g;
        Loaded += async (_, _) => await Load();
        Ui.Refresh(this, Load, "memory");
    }

    private static string Cap(string? s) => string.IsNullOrEmpty(s) ? "" : char.ToUpper(s[0]) + s[1..];

    private void Mark()
    {
        var on = new SolidColorBrush(Th.T(Color.FromArgb(0xCC, 0x15, 0x50, 0xB8)));
        _listBtn.Background = _showMap ? (Brush)FindResource("Panel") : on;
        _mapBtn.Background = _showMap ? on : (Brush)FindResource("Panel");
        _search.Visibility = _showMap ? Visibility.Collapsed : Visibility.Visible;
    }

    private async Task ShowMap(bool map)
    {
        _showMap = map;
        _listView.Visibility = map ? Visibility.Collapsed : Visibility.Visible;
        _mapView.Visibility = map ? Visibility.Visible : Visibility.Collapsed;
        Mark();
        await Load();
    }

    private async Task Forget()
    {
        if (_picked is not long id) return;
        if (MessageBox.Show("Forget this memory?", "J.A.R.V.I.S.", MessageBoxButton.YesNo) != MessageBoxResult.Yes) return;
        try { await App.Engine.Call("memory.delete", new { id }); } catch (EngineException ex) { MessageBox.Show(ex.Message); }
        _picked = null;
        _forget.Visibility = Visibility.Collapsed;
        await Load();
    }

    private async Task Add()
    {
        var text = _new.Text.Trim();
        if (text.Length == 0) return;
        try
        {
            await App.Engine.Call("memory.add", new { text, pinned = _pin.IsChecked == true });
            _new.Clear();
            _pin.IsChecked = false;
        }
        catch (EngineException ex) { MessageBox.Show(ex.Message, "J.A.R.V.I.S."); }
        await Load();
    }

    private async Task Load()
    {
        if (_showMap)
        {
            try
            {
                var data = await App.Engine.Call("memory.map");
                _map.SetData(data);
                int n = data?["memories"]?.AsArray().Count ?? 0, t = data?["topics"]?.AsArray().Count ?? 0;
                _detail.Text = n == 0 ? "Nothing remembered yet: the map grows as he learns about you."
                    : $"{n} memories, {t} topics. Click a dot to see that memory.";
                _forget.Visibility = Visibility.Collapsed;
            }
            catch (EngineException ex) { _detail.Text = "Could not load the map: " + ex.Message; }
            return;
        }
        JsonNode? rows;
        try { rows = await App.Engine.Call("memory.search", new { query = _search.Text.Trim(), limit = 300 }); }
        catch (EngineException) { return; }
        _list.Children.Clear();
        var items = rows?.AsArray() ?? new JsonArray();
        if (items.Count == 0)
        {
            _list.Children.Add(Ui.Empty("", _search.Text.Length > 0 ? "No matches" : "Nothing remembered yet",
                "Add a note above, or tell JARVIS in chat: “remember that I prefer short answers”."));
            return;
        }
        var widths = new double[] { 30, 0, 90, 90, 40 };
        _list.Children.Add(Ui.HeaderRow(widths, "", "Memory", "Kind", "Added", ""));
        foreach (var m in items)
        {
            if (m is null) continue;
            long id = m["id"]!.GetValue<long>();
            bool pinned = m["pinned"]?.GetValue<bool>() ?? false;
            var del = new Button { Content = "", Style = (Style)FindResource("CaptionButton"), Width = 32, Height = 28, ToolTip = "Forget" };
            del.Click += async (_, _) =>
            {
                if (MessageBox.Show("Forget this memory?", "J.A.R.V.I.S.", MessageBoxButton.YesNo) != MessageBoxResult.Yes) return;
                try { await App.Engine.Call("memory.delete", new { id }); } catch (EngineException ex) { MessageBox.Show(ex.Message); }
                await Load();
            };
            _list.Children.Add(Ui.Row(widths,
                pinned ? Ui.Icon("", 13) : new TextBlock(),
                Ui.Text(m["text"]?.ToString() ?? "", wrap: true),
                Ui.Tag(m["kind"]?.ToString() ?? "fact"),
                Ui.Text(Ui.Ago(m["created_at"]?.ToString()), "Small"),
                del));
            _list.Children.Add(Ui.Line());
        }
    }
}

/// <summary>The audit trail: everything that happened, newest first, searchable.</summary>
public sealed class ActivityView : UserControl
{
    private readonly StackPanel _list = new();
    private readonly TextBox _search = Ui.Input("Search actor, action or details…", 200);
    private readonly DispatcherTimer _debounce = new() { Interval = TimeSpan.FromMilliseconds(300) };

    public ActivityView()
    {
        var g = PageGrid.Make("Activity Log", "Every action, by you, JARVIS or an agent. Hash-chained; nothing can be edited.",
            Ui.Button("Refresh", "", click: async (_, _) => await Load()));
        _search.Width = 300;
        _search.TextChanged += (_, _) => { _debounce.Stop(); _debounce.Start(); };
        _debounce.Tick += async (_, _) => { _debounce.Stop(); await Load(); };
        PageGrid.Put(g, Ui.Section("Audit trail", Ui.Scroll(_list), _search, ""), 2);
        Content = g;
        Loaded += async (_, _) => await Load();
        Ui.Refresh(this, Load);
    }

    private async Task Load()
    {
        JsonNode? rows;
        try { rows = await App.Engine.Call("activity.recent", new { limit = 300, text = _search.Text.Trim() }); }
        catch (EngineException) { return; }
        _list.Children.Clear();
        var widths = new double[] { 150, 140, 0, 90 };
        _list.Children.Add(Ui.HeaderRow(widths, "When", "Who", "Action", "Outcome"));
        foreach (var r in rows?.AsArray() ?? new JsonArray())
        {
            if (r is null) continue;
            var outcome = r["outcome"]?.ToString() ?? "";
            var when = DateTime.TryParse(r["ts"]?.ToString(), null, System.Globalization.DateTimeStyles.AssumeUniversal, out var t) ? t.ToLocalTime().ToString("dd MMM HH:mm:ss") : "";
            var act = Ui.Text(r["action"]?.ToString() ?? "");
            act.ToolTip = r["details"]?.ToString();
            _list.Children.Add(Ui.Row(widths,
                Ui.Text(when, "Small"),
                Ui.Text(r["actor"]?.ToString() ?? "", "Small", brush: "Text2"),
                act,
                Ui.Tag(outcome, outcome switch { "ok" or "info" => "Ok", "denied" or "error" => "Bad", _ => "Warn" })));
        }
    }
}
