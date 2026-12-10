using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Animation;
using Jarvis.Desktop.Controls;
using Jarvis.Desktop.Services;

namespace Jarvis.Desktop.Views;

/// <summary>Discord: what the bot is doing right now. Stats on top (online, call, people,
/// messages in/out, AI-friend replies, encrypted frames read), then a live feed of everything it
/// got and said, with tabs for text, the AI friend and the voice call. A pulsing "thinking" line
/// shows while he works on an answer. The feed lives only in memory (Delete Discord data clears it).</summary>
public sealed class DiscordView : UserControl
{
    private readonly HudPanel _state = Ui.Stat("Bot", "…", "", glyph: "");
    private readonly HudPanel _call = Ui.Stat("Voice call", "…", "", glyph: "");
    private readonly HudPanel _text = Ui.Stat("Text", "0 / 0", "messages in / answers", glyph: "");
    private readonly HudPanel _friend = Ui.Stat("AI friend", "0 / 0", "messages in / replies", glyph: "");
    private readonly HudPanel _voice = Ui.Stat("Call requests", "0 / 0", "heard / answered", glyph: "");
    private readonly TextBlock _detail = Ui.Text("", "Small", 12, "Muted", wrap: true);
    private readonly StackPanel _feed = new();
    private readonly StackPanel _tabs = new() { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 0, 0, 10) };
    private readonly List<JsonNode> _items = new();
    private string _tab = "all";

    public DiscordView()
    {
        var g = PageGrid.Make("Discord", "Run the bot from here: put it in your call, change how it talks, set it up. The live feed is kept in memory only.");
        var stats = Ui.Columns(5, _state, _call, _text, _friend, _voice);

        foreach (var (key, label) in new[] { ("all", "All"), ("text", "Text"), ("friend", "AI friend"), ("call", "Voice call") })
        {
            var b = Ui.Button(label, click: (_, _) => { _tab = key; Redraw(); });
            b.Tag = key;
            b.Margin = new Thickness(0, 0, 8, 0);
            _tabs.Children.Add(b);
        }
        var refresh = Ui.Button("Refresh", "", click: async (_, _) => await Load());
        refresh.Margin = new Thickness(16, 0, 0, 0);
        _tabs.Children.Add(refresh);

        var feedBox = new DockPanel();
        DockPanel.SetDock(_tabs, Dock.Top);
        feedBox.Children.Add(_tabs);
        DockPanel.SetDock(_detail, Dock.Top);
        _detail.Margin = new Thickness(0, 0, 0, 8);
        feedBox.Children.Add(_detail);
        feedBox.Children.Add(Ui.Scroll(_feed));

        var body = new Grid();
        body.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        body.RowDefinitions.Add(new RowDefinition());
        body.Children.Add(stats);
        // the bot's controls on the left, the live feed on the right
        var split = new Grid { Margin = new Thickness(0, 12, 0, 0) };
        split.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(420) });
        split.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(12) });
        split.ColumnDefinitions.Add(new ColumnDefinition());
        var control = Ui.Section("Bot control", Ui.Scroll(new DiscordBotPanel()), glyph: "");
        split.Children.Add(control);
        var live = Ui.Section("Live feed", feedBox, glyph: "");
        Grid.SetColumn(live, 2);
        split.Children.Add(live);
        Grid.SetRow(split, 1);
        body.Children.Add(split);
        PageGrid.Put(g, body, 2);
        Content = g;

        App.Engine.EventReceived += OnEvent;
        Unloaded += (_, _) => App.Engine.EventReceived -= OnEvent;
        Loaded += async (_, _) => { App.Engine.EventReceived -= OnEvent; App.Engine.EventReceived += OnEvent; await Load(); };
    }

    private void OnEvent(string name, JsonNode? d)
    {
        if (name == "discord.activity" && d is not null)
            Dispatcher.Invoke(() =>
            {
                _items.Add(d.DeepClone());
                if (_items.Count > 300) _items.RemoveAt(0);
                Count(d);
                Redraw();
            });
        else if (name is "discord.bot") Dispatcher.Invoke(async () => await LoadStatus());
    }

    private readonly Dictionary<string, int> _counts = new();

    private void Count(JsonNode d)
    {
        var step = d["step"]?.ToString();
        if (step is not ("in" or "out")) return;
        var key = $"{d["kind"]}_{step}";
        _counts[key] = _counts.GetValueOrDefault(key) + 1;
        ShowCounts();
    }

    private void ShowCounts()
    {
        int C(string k) => _counts.GetValueOrDefault(k);
        Ui.SetStat(_text, $"{C("text_in")} / {C("text_out")}");
        Ui.SetStat(_friend, $"{C("friend_in")} / {C("friend_out")}");
        Ui.SetStat(_voice, $"{C("call_in")} / {C("call_out")}");
    }

    private async Task Load()
    {
        try
        {
            var r = await App.Engine.Call("discord.activity");
            _items.Clear();
            foreach (var i in r?["items"]?.AsArray() ?? new JsonArray()) if (i is not null) _items.Add(i.DeepClone());
            _counts.Clear();
            foreach (var (k, v) in r?["counts"]?.AsObject() ?? new JsonObject()) _counts[k] = v?.GetValue<int>() ?? 0;
            ShowCounts();
            Redraw();
        }
        catch (EngineException ex) { _detail.Text = "Engine offline: " + ex.Message; }
        await LoadStatus();
    }

    private async Task LoadStatus()
    {
        try
        {
            var s = await App.Engine.Call("discord.status");
            var state = s?["state"]?.ToString() ?? "off";
            Ui.SetStat(_state, state switch { "in-call" => "In a call", "online" => "Online", "connecting" => "Connecting", "error" => "Problem", _ => "Off" });
            Ui.SetStat(_call, s?["channel"]?.ToString() is { Length: > 0 } ch ? ch.Split(" / ").Last() : "Not in a call");
            var people = s?["people"]?.AsArray().Select(p => p?.ToString()).Where(p => !string.IsNullOrEmpty(p)).ToList() ?? new();
            var friend = s?["friend"] is JsonObject f ? $"AI friend: {f["name"]}{(s?["friend_chat"]?.GetValue<bool>() == true ? " (chatting now)" : "")}" : "No AI friend set";
            _detail.Text = state == "error" ? "Problem: " + s?["error"]
                : $"{(s?["bot"]?.ToString() is { Length: > 0 } b ? b + "  ·  " : "")}{(people.Count > 0 ? "In the call: " + string.Join(", ", people) + "  ·  " : "")}{friend}"
                  + ((s?["decrypted"]?.GetValue<int>() ?? 0) > 0 ? $"  ·  encrypted voice frames read: {s?["decrypted"]}" : "");
        }
        catch (EngineException) { }
    }

    private void Redraw()
    {
        foreach (Button b in _tabs.Children.OfType<Button>())
            if (b.Tag is string k) b.Opacity = k == _tab ? 1.0 : 0.55;
        _feed.Children.Clear();
        var shown = _items.Where(i => _tab == "all" || i["kind"]?.ToString() == _tab).ToList();
        // a "thinking" line only while it's the latest step of its kind
        var lastByKind = shown.GroupBy(i => i["kind"]?.ToString()).ToDictionary(g => g.Key ?? "", g => g.Last());
        if (shown.Count == 0)
        {
            _feed.Children.Add(Ui.Text(_tab == "all" ? "Nothing yet. When someone talks to the bot, it shows up here." : "Nothing here yet.", "Small", 12, "Muted", wrap: true));
            return;
        }
        foreach (var i in Enumerable.Reverse(shown).Take(150))
        {
            var step = i["step"]?.ToString();
            if (step == "thinking" && !ReferenceEquals(lastByKind.GetValueOrDefault(i["kind"]?.ToString() ?? ""), i)) continue;
            _feed.Children.Add(Row(i, step));
        }
    }

    private static UIElement Row(JsonNode i, string? step)
    {
        var kind = i["kind"]?.ToString() ?? "";
        var (tag, brush) = kind switch { "text" => ("TEXT", "Accent"), "friend" => ("AI FRIEND", "Warn"), "call" => ("CALL", "Ok"), _ => (kind.ToUpperInvariant(), "Muted") };
        var when = DateTimeOffset.FromUnixTimeMilliseconds((long)((i["ts"]?.GetValue<double>() ?? 0) * 1000)).LocalDateTime;
        var head = new StackPanel { Orientation = Orientation.Horizontal };
        head.Children.Add(Ui.Tag(tag, brush));
        var arrow = step switch { "in" => "  received from  ", "out" => "  replied  ", "thinking" => "  ", _ => "  " };
        head.Children.Add(Ui.Text(arrow, "Small", 11.5, "Muted"));
        head.Children.Add(Ui.Text(i["who"]?.ToString() ?? "", "Body", 13, weight: FontWeights.SemiBold));
        if (i["where"]?.ToString() is { Length: > 0 } w) head.Children.Add(Ui.Text("   " + w, "Small", 11, "Muted"));
        head.Children.Add(Ui.Text($"   {when:HH:mm:ss}", "Small", 11, "Muted"));
        foreach (var c in head.Children.OfType<FrameworkElement>()) c.VerticalAlignment = VerticalAlignment.Center;

        var box = new StackPanel { Margin = new Thickness(0, 0, 0, 10) };
        box.Children.Add(head);
        if (step == "thinking")
        {
            var t = Ui.Text("thinking…" + (i["text"]?.ToString() is { Length: > 0 } why ? $" ({why})" : ""), "Body", 13, "Accent");
            t.Margin = new Thickness(4, 4, 0, 0);
            var pulse = new DoubleAnimation(1, 0.3, TimeSpan.FromSeconds(0.8)) { AutoReverse = true, RepeatBehavior = RepeatBehavior.Forever };
            t.BeginAnimation(OpacityProperty, pulse);
            box.Children.Add(t);
        }
        else if (i["text"]?.ToString() is { Length: > 0 } text)
        {
            var body = Ui.Text(text, "Body", 13, step == "out" ? "Text" : "Text", wrap: true);
            var card = new Border
            {
                Child = body, Padding = new Thickness(10, 6, 10, 6), Margin = new Thickness(step == "out" ? 24 : 4, 4, 0, 0),
                CornerRadius = new CornerRadius(6), BorderThickness = new Thickness(step == "out" ? 0 : 1, 0, 0, 0),
                BorderBrush = Ui.B(brush),
                Background = new SolidColorBrush(step == "out" ? Th.T(Color.FromArgb(0x30, 0xE8, 0x10, 0x2C)) : Color.FromArgb(0x22, 0xFF, 0xFF, 0xFF)),
            };
            box.Children.Add(card);
        }
        // a short fade-in for new rows
        box.BeginAnimation(OpacityProperty, new DoubleAnimation(0, 1, TimeSpan.FromMilliseconds(250)));
        return box;
    }
}
