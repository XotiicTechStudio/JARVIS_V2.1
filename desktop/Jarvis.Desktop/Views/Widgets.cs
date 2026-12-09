using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Effects;
using System.Windows.Threading;
using Jarvis.Desktop.Controls;
using Jarvis.Desktop.Services;

namespace Jarvis.Desktop.Views;

/// <summary>
/// Base for see-through desktop widgets: frameless, draggable anywhere, kept on a screen,
/// position remembered in data/ui.json; right-click for always-on-top and close.
/// </summary>
public abstract class DesktopWidget : Window
{
    private readonly string _prefix;
    private readonly string _enabledKey;

    protected DesktopWidget(string prefix, string enabledKey, double width, double height)
    {
        _prefix = prefix;
        _enabledKey = enabledKey;
        WindowStyle = WindowStyle.None;
        AllowsTransparency = true;
        Background = Brushes.Transparent;
        ResizeMode = ResizeMode.NoResize;
        ShowInTaskbar = false;
        Width = width;
        Height = height;
        Topmost = PrefsStore.Bool(prefix + "_on_top", false);
        FontFamily = (FontFamily)FindResource("Ui");
        WindowStartupLocation = WindowStartupLocation.Manual;
        var area = SystemParameters.WorkArea;
        int x = PrefsStore.Int(prefix + "_x", -1), y = PrefsStore.Int(prefix + "_y", -1);
        Left = x >= 0 ? Math.Min(x, SystemParameters.VirtualScreenWidth - width) : area.Right - width - 24;
        Top = y >= 0 ? Math.Min(y, SystemParameters.VirtualScreenHeight - height) : area.Bottom - height - 24;
        MouseLeftButtonDown += (_, e) =>
        {
            if (e.OriginalSource is TextBox or Button) return;
            try { DragMove(); } catch (InvalidOperationException) { }
            PrefsStore.Write(_prefix + "_x", (int)Left);
            PrefsStore.Write(_prefix + "_y", (int)Top);
        };
        var menu = new ContextMenu();
        var top = new MenuItem { Header = "Always on top", IsCheckable = true, IsChecked = Topmost };
        top.Click += (_, _) => { Topmost = top.IsChecked; PrefsStore.Write(_prefix + "_on_top", Topmost); };
        var open = new MenuItem { Header = "Open JARVIS" };
        open.Click += (_, _) => Shell.Open("home");
        var close = new MenuItem { Header = "Close widget" };
        close.Click += (_, _) => { PrefsStore.Write(_enabledKey, false); Close(); };
        menu.Items.Add(open);
        menu.Items.Add(top);
        menu.Items.Add(new Separator());
        menu.Items.Add(close);
        ContextMenu = menu;
    }

    protected static Button CaptionButton(string glyph, string tip, RoutedEventHandler click, bool close = false)
    {
        var b = new Button { Content = glyph, ToolTip = tip, Style = (Style)Application.Current.FindResource(close ? "CloseButton" : "CaptionButton"), Width = 34, Height = 28 };
        b.Click += click;
        return b;
    }

    protected void CloseWidget()
    {
        PrefsStore.Write(_enabledKey, false);
        Close();
    }
}

/// <summary>System Overview widget (the user's favourite design): CPU/GPU/RAM sparklines, disk, network, latest notification.</summary>
public sealed class SystemOverviewWidget : DesktopWidget
{
    private sealed record Row(TextBlock Value, Sparkline Line);

    private readonly Dictionary<string, Row> _rows = new();
    private readonly TextBlock _disk = Ui.Text("", "Body");
    private readonly Grid _diskBar = new() { Height = 5, Margin = new Thickness(0, 6, 0, 0) };
    private readonly TextBlock _down = Ui.Text("", "Body", 12.5);
    private readonly TextBlock _up = Ui.Text("", "Body", 12.5);
    private readonly Sparkline _net = new() { LineColor = Th.T(Color.FromRgb(0x4F, 0xC3, 0xFF)), Height = 34, Max = 0, Capacity = 60 };
    private readonly TextBlock _noteTitle = Ui.Text("No notifications", "Body", 12.5, weight: FontWeights.SemiBold);
    private readonly TextBlock _noteBody = Ui.Text("", "Small", 11.5, wrap: true);
    private readonly TextBlock _noteWhen = Ui.Text("", "Small", 11);
    private readonly DispatcherTimer _timer = new() { Interval = TimeSpan.FromSeconds(20) };

    public SystemOverviewWidget() : base("overview", "overview_widget", 330, 440)
    {
        Title = "JARVIS System Overview";
        var st = new StackPanel();
        var head = new Grid { Margin = new Thickness(0, 0, 0, 12) };
        var titleRow = new StackPanel { Orientation = Orientation.Horizontal };
        titleRow.Children.Add(Ui.Text("SYSTEM OVERVIEW", "PanelTitle", 15));
        titleRow.Children.Add(new Border { Width = 34, Height = 4, CornerRadius = new CornerRadius(2), Background = (Brush)FindResource("PrimaryFill"), Margin = new Thickness(10, 0, 0, 0), VerticalAlignment = VerticalAlignment.Center, Effect = (Effect)FindResource("SoftGlow") });
        head.Children.Add(titleRow);
        var go = CaptionButton("", "Open System Monitor", (_, _) => Shell.Open("system"));
        go.HorizontalAlignment = HorizontalAlignment.Right;
        go.Height = 24;
        head.Children.Add(go);
        st.Children.Add(head);

        foreach (var (key, label, color) in new[] { ("cpu", "CPU Usage", "#3DA5FF"), ("gpu", "GPU Usage", "#33E07A"), ("ram", "RAM Usage", "#B266FF") })
            st.Children.Add(MeterRow(key, label, Th.T((Color)ColorConverter.ConvertFromString(color))));

        var disk = new Grid { Margin = new Thickness(0, 4, 0, 0) };
        disk.Children.Add(Ui.Text("Disk Space", "Body", 14, "DiskBrush", weight: FontWeights.SemiBold));
        _disk.HorizontalAlignment = HorizontalAlignment.Right;
        disk.Children.Add(_disk);
        st.Children.Add(disk);
        st.Children.Add(_diskBar);

        st.Children.Add(Ui.Line());
        var netHead = Ui.Text("NETWORK", "Small", 12, "Text", weight: FontWeights.SemiBold);
        netHead.Margin = new Thickness(0, 6, 0, 6);
        st.Children.Add(netHead);
        var net = new Grid { Height = 44 };
        net.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(92) });
        net.ColumnDefinitions.Add(new ColumnDefinition());
        net.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(80) });
        var labels = new StackPanel();
        labels.Children.Add(Ui.Text("↓ Download", "Small", 12));
        labels.Children.Add(Ui.Text("↑ Upload", "Small", 12));
        net.Children.Add(labels);
        Grid.SetColumn(_net, 1);
        net.Children.Add(_net);
        var vals = new StackPanel { HorizontalAlignment = HorizontalAlignment.Right };
        _down.HorizontalAlignment = _up.HorizontalAlignment = HorizontalAlignment.Right;
        vals.Children.Add(_down);
        vals.Children.Add(_up);
        Grid.SetColumn(vals, 2);
        net.Children.Add(vals);
        st.Children.Add(net);

        var note = new Grid();
        note.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
        note.ColumnDefinitions.Add(new ColumnDefinition());
        var ic = new Border { Width = 30, Height = 30, CornerRadius = new CornerRadius(6), Background = (Brush)FindResource("PrimaryFill"), VerticalAlignment = VerticalAlignment.Top, Child = Ui.Icon("", 15, "Text", false) };
        ((TextBlock)ic.Child).HorizontalAlignment = HorizontalAlignment.Center;
        note.Children.Add(ic);
        var nt = new StackPanel { Margin = new Thickness(10, 0, 0, 0) };
        var ntTop = new Grid();
        ntTop.Children.Add(_noteTitle);
        _noteWhen.HorizontalAlignment = HorizontalAlignment.Right;
        ntTop.Children.Add(_noteWhen);
        nt.Children.Add(ntTop);
        nt.Children.Add(_noteBody);
        Grid.SetColumn(nt, 1);
        note.Children.Add(nt);
        st.Children.Add(new HudPanel { Child = note, Padding = new Thickness(12, 10, 12, 10), Cut = 8, Intensity = 0.7, Margin = new Thickness(0, 14, 0, 0) });

        Content = new HudPanel { Child = st, Margin = new Thickness(14), Padding = new Thickness(18, 14, 18, 16) };

        App.Engine.EventReceived += OnEvent;
        Closed += (_, _) => { App.Engine.EventReceived -= OnEvent; _timer.Stop(); };
        _timer.Tick += async (_, _) => await LoadNotification();
        Loaded += async (_, _) => { _timer.Start(); await Seed(); };
    }

    private UIElement MeterRow(string key, string label, Color color)
    {
        var g = new Grid { Margin = new Thickness(0, 0, 0, 8), Height = 34 };
        g.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(96) });
        g.ColumnDefinitions.Add(new ColumnDefinition());
        g.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(52) });
        var name = Ui.Text(label, "Body", 14, weight: FontWeights.SemiBold);
        name.Foreground = new SolidColorBrush(color);
        g.Children.Add(name);
        var line = new Sparkline { LineColor = color, Max = 100, Capacity = 60 };
        Grid.SetColumn(line, 1);
        g.Children.Add(line);
        var val = new TextBlock { FontSize = 15, FontWeight = FontWeights.SemiBold, Foreground = new SolidColorBrush(color), HorizontalAlignment = HorizontalAlignment.Right, VerticalAlignment = VerticalAlignment.Center, Effect = (Effect)FindResource("SoftGlow") };
        Grid.SetColumn(val, 2);
        g.Children.Add(val);
        _rows[key] = new Row(val, line);
        return g;
    }

    private static double? Num(JsonNode? n) => n is JsonValue v && v.TryGetValue<double>(out var d) ? d : null;

    private async Task Seed()
    {
        try
        {
            foreach (var m in (await App.Engine.Call("metrics.history"))?.AsArray() ?? new JsonArray()) Apply(m);
        }
        catch (EngineException) { }
        await LoadNotification();
    }

    private void OnEvent(string name, JsonNode? data)
    {
        if (name == "metrics") Apply(data);
        else if (name == "notification") _ = LoadNotification();
    }

    private void Apply(JsonNode? m)
    {
        if (m is null) return;
        foreach (var key in new[] { "cpu", "gpu", "ram" })
        {
            var v = Num(m[key]);
            _rows[key].Value.Text = v is double x ? $"{x:0}%" : "n/a";
            _rows[key].Line.Push(v);
        }
        double used = Num(m["disk_used"]) ?? 0, total = Num(m["disk_total"]) ?? 0;
        _disk.Text = total > 0 ? $"{Ui.Bytes(used)} / {Ui.Bytes(total)}" : "n/a";
        if (total > 0)
        {
            _diskBar.Children.Clear();
            _diskBar.ColumnDefinitions.Clear();
            _diskBar.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(used / total, GridUnitType.Star) });
            _diskBar.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1 - used / total, GridUnitType.Star) });
            _diskBar.Children.Add(new Border { CornerRadius = new CornerRadius(3), Background = Ui.B("DiskBrush"), Effect = (Effect)FindResource("SoftGlow") });
            var rest = new Border { CornerRadius = new CornerRadius(3), Background = new SolidColorBrush(Th.T(Color.FromArgb(0x33, 0x20, 0x4A, 0x80))) };
            Grid.SetColumn(rest, 1);
            _diskBar.Children.Add(rest);
        }
        _down.Text = Ui.Bytes(Num(m["net_down"])) + "/s";
        _up.Text = Ui.Bytes(Num(m["net_up"])) + "/s";
        _net.Push(Num(m["net_down"]));
    }

    private async Task LoadNotification()
    {
        try
        {
            var list = await App.Engine.Call("notifications.recent", new { limit = 1 });
            var n = list?.AsArray().FirstOrDefault();
            if (n is null) { _noteTitle.Text = "No notifications"; _noteBody.Text = "Alerts from JARVIS and your agents show up here."; _noteWhen.Text = ""; return; }
            _noteTitle.Text = n["title"]?.ToString() ?? "";
            _noteBody.Text = n["body"]?.ToString() ?? "";
            _noteWhen.Text = Ui.Ago(n["ts"]?.ToString());
        }
        catch (EngineException) { }
    }
}

/// <summary>Bars that ripple while JARVIS thinks or speaks and settle to a calm line when idle.</summary>
public sealed class VoiceWave : FrameworkElement
{
    public bool Active { get; set; }
    private double _t, _energy;
    private TimeSpan _last;

    public VoiceWave()
    {
        Loaded += (_, _) => CompositionTarget.Rendering += Tick;
        Unloaded += (_, _) => CompositionTarget.Rendering -= Tick;
    }

    private void Tick(object? s, EventArgs e)
    {
        var now = ((RenderingEventArgs)e).RenderingTime;
        var dt = _last == TimeSpan.Zero ? 0 : (now - _last).TotalSeconds;
        _last = now;
        _t += dt;
        _energy += ((Active ? 1 : 0.08) - _energy) * Math.Min(1, dt * 3);
        if (IsVisible && !Reactor.ReducedMotion) InvalidateVisual();
    }

    protected override void OnRender(DrawingContext dc)
    {
        double w = ActualWidth, h = ActualHeight, mid = h / 2;
        int n = (int)(w / 5);
        var color = Th.T(Color.FromRgb(0x4F, 0xC3, 0xFF));
        for (int i = 0; i < n; i++)
        {
            double x = i * 5 + 2, f = i / (double)n;
            double env = Math.Sin(f * Math.PI);
            double amp = (0.12 + 0.88 * _energy) * env * (0.55 + 0.45 * Math.Sin(_t * 6 + i * 0.55) * Math.Sin(_t * 2.3 + i * 0.17));
            double bh = Math.Max(2, Math.Abs(amp) * h * 0.9);
            var a = (byte)(90 + 165 * env);
            dc.DrawRoundedRectangle(new SolidColorBrush(Th.T(Color.FromArgb(a, color.R, color.G, color.B))), null, new Rect(x, mid - bh / 2, 2.4, bh), 1.2, 1.2);
        }
    }
}

/// <summary>Compact JARVIS assistant for the desktop: ask, get a streamed answer, quick jumps.</summary>
public sealed class AssistantWidget : DesktopWidget
{
    private readonly TextBlock _reply = new() { Text = "How can I help you, sir?", FontSize = 19, Foreground = Brushes.White, TextWrapping = TextWrapping.Wrap };
    private readonly ScrollViewer _replyScroll;
    private readonly TextBox _input = Ui.Input("Ask JARVIS…  (Enter)");
    private readonly VoiceWave _wave = new() { Height = 44, Margin = new Thickness(0, 6, 0, 6) };
    private readonly GlowReactor _core = new() { Width = 120, Height = 120 };
    private long? _cid;
    private long _req;
    private bool _busy;
    private Button _mic = null!;
    private bool _wakeOn;
    private bool _voiceReply;

    public AssistantWidget() : base("assistant", "assistant_widget", 540, 380)
    {
        Title = "JARVIS Assistant";
        var dock = new DockPanel();
        var head = new Grid { Margin = new Thickness(0, 0, 0, 8) };
        var t = new StackPanel { Orientation = Orientation.Horizontal };
        t.Children.Add(new Reactor { Width = 22, Height = 22, Speed = 0.6 });
        var tt = Ui.Text("JARVIS Assistant", "PanelTitle", 15);
        tt.Margin = new Thickness(10, 0, 0, 0);
        t.Children.Add(tt);
        head.Children.Add(t);
        var caps = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right };
        _mic = CaptionButton("", "Always listen for “Jarvis”", async (_, _) => await ToggleWake());
        caps.Children.Add(_mic);
        caps.Children.Add(CaptionButton("", "Stop talking", async (_, _) => { try { await App.Engine.Call("voice.stop"); } catch (EngineException) { } }));
        caps.Children.Add(CaptionButton("", "Minimize", (_, _) => WindowState = WindowState.Minimized));
        caps.Children.Add(CaptionButton("", "Close", (_, _) => CloseWidget(), close: true));
        head.Children.Add(caps);
        DockPanel.SetDock(head, Dock.Top);
        dock.Children.Add(head);

        var quick = new UniformGrid { Columns = 3, Margin = new Thickness(0, 8, 0, 0) };
        foreach (var (glyph, label, key) in new[]
                 {
                     ("", "Full chat", "chat"), ("", "Settings", "settings"), ("", "Activity", "activity"),
                     ("", "Show agents", "agents"), ("", "System info", "system"), ("", "Memory", "memory"),
                 })
        {
            var b = Ui.Button(label, glyph, click: (_, _) => Shell.Open(key));
            b.Margin = new Thickness(0, 0, 8, 8);
            quick.Children.Add(b);
        }
        DockPanel.SetDock(quick, Dock.Bottom);
        dock.Children.Add(quick);
        _input.KeyDown += async (_, e) => { if (e.Key == Key.Enter) await Ask(); };
        DockPanel.SetDock(_input, Dock.Bottom);
        dock.Children.Add(_input);
        DockPanel.SetDock(_wave, Dock.Bottom);
        dock.Children.Add(_wave);

        var mid = new Grid();
        mid.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
        mid.ColumnDefinitions.Add(new ColumnDefinition());
        mid.Children.Add(_core);
        _replyScroll = Ui.Scroll(_reply);
        _replyScroll.Margin = new Thickness(18, 6, 0, 0);
        _replyScroll.VerticalAlignment = VerticalAlignment.Center;
        _replyScroll.MaxHeight = 130;
        Grid.SetColumn(_replyScroll, 1);
        mid.Children.Add(_replyScroll);
        dock.Children.Add(mid);

        Content = new HudPanel { Child = dock, Margin = new Thickness(14), Padding = new Thickness(18, 12, 18, 10) };
        App.Engine.EventReceived += OnEvent;
        Closed += (_, _) => App.Engine.EventReceived -= OnEvent;
        Loaded += async (_, _) => { _input.Focus(); await LoadVoice(); };
        Ui.Refresh(this, LoadVoice, "voice");
    }

    private async Task LoadVoice()
    {
        try
        {
            var s = await App.Engine.Call("voice.status");
            _wakeOn = s?["wake_enabled"]?.GetValue<bool>() == true;
            ShowMic(s?["state"]?.ToString());
        }
        catch (EngineException) { }
    }

    private async Task ToggleWake()
    {
        try
        {
            var s = await App.Engine.Call("voice.set", new { wake_enabled = !_wakeOn });
            _wakeOn = s?["wake_enabled"]?.GetValue<bool>() == true;
            bool files = s?["files"]?["wake"]?.GetValue<bool>() == true && s?["files"]?["stt"]?.GetValue<bool>() == true;
            if (_wakeOn && !files) _reply.Text = "The voice files aren't downloaded yet, sir. Settings → Voice.";
            ShowMic(s?["state"]?.ToString());
        }
        catch (EngineException ex) { _reply.Text = ex.Message; }
    }

    private void ShowMic(string? state)
    {
        _mic.Foreground = _wakeOn ? Ui.B(state == "error" ? "Bad" : "Ok") : Ui.B("Text2");
        _mic.ToolTip = _wakeOn ? "Listening for “Jarvis” (click to stop)" : "Always listen for “Jarvis”";
    }

    private void OnVoice(string name, JsonNode? data)
    {
        switch (name)
        {
            case "voice.state":
                var st = data?["state"]?.ToString();
                ShowMic(st);
                _wave.Active = st is "awake" or "hearing" or "thinking" or "speaking";
                _core.Speed = st is "awake" or "hearing" or "thinking" or "speaking" ? 3 : 1;
                if (st == "awake") { _reply.FontSize = 19; _reply.Text = "Yes, sir?"; }
                if (st == "hearing") { _reply.FontSize = 19; _reply.Text = "Hearing you…"; }
                if (st == "error") _reply.Text = "I can't reach the microphone, sir: " + data?["error"];
                break;
            case "voice.heard":
                _reply.FontSize = 14;
                if (data?["skipped"]?.GetValue<bool>() == true) break;
                _reply.Text = (data?["source"]?.ToString() == "pc" ? "🎧 From the call: " : "") + "“" + data?["text"] + "”" + Environment.NewLine + Environment.NewLine;
                _voiceReply = true;
                break;
            case "voice.chunk" when _voiceReply:
                _reply.Text += data?["text"];
                _replyScroll.ScrollToEnd();
                break;
            case "voice.done":
                _voiceReply = false;
                break;
        }
    }

    private async Task Ask()
    {
        var text = _input.Text.Trim();
        if (text.Length == 0 || _busy) return;
        _busy = true;
        _input.Clear();
        _reply.FontSize = 14;
        _reply.Text = "…";
        _wave.Active = true;
        _core.Speed = 3;
        try
        {
            _cid ??= (await App.Engine.Call("chat.new"))!.GetValue<long>();
            var (rid, reply) = App.Engine.Send("chat.send", new { conversation_id = _cid, text });
            _req = rid;
            await reply;
        }
        catch (EngineException ex) { Done("I couldn't answer: " + ex.Message); }
    }

    private void Done(string? text = null)
    {
        if (text is not null) _reply.Text = text;
        _busy = false;
        _wave.Active = false;
        _core.Speed = 1;
    }

    private void OnEvent(string name, JsonNode? data)
    {
        if (name.StartsWith("voice.")) { OnVoice(name, data); return; }
        if (!_busy || !name.StartsWith("chat.")) return;
        if (data?["request"] is not JsonValue v || !v.TryGetValue<long>(out var rid) || rid != _req) return;
        if (name == "chat.chunk")
        {
            _reply.Text = (_reply.Text == "…" ? "" : _reply.Text) + data["text"];
            _replyScroll.ScrollToEnd();
        }
        else if (name == "chat.done") Done();
        else if (name == "chat.error") Done("I couldn't answer: " + data["message"]);
    }
}
