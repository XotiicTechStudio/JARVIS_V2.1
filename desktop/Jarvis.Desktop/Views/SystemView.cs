using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Media;
using System.Windows.Threading;
using Jarvis.Desktop.Controls;
using Jarvis.Desktop.Services;

namespace Jarvis.Desktop.Views;

/// <summary>Live CPU, GPU, memory, disks, network and top processes. Real readings only.</summary>
public sealed class SystemView : UserControl
{
    private sealed record Meter(TextBlock Value, TextBlock Note, Sparkline Line);

    private readonly Dictionary<string, Meter> _m = new();
    private readonly StackPanel _disks = new();
    private readonly StackPanel _procs = new();
    private readonly StackPanel _gpu = new();
    private readonly DispatcherTimer _timer = new() { Interval = TimeSpan.FromSeconds(3) };

    public SystemView()
    {
        var g = PageGrid.Make("System Monitor", "Live readings from this PC. Nothing here is simulated.");
        var meters = new UniformGrid { Columns = 5 };
        foreach (var (key, label, color, max) in new[]
                 {
                     ("cpu", "CPU", "#3DA5FF", 100.0), ("gpu", "GPU", "#33E07A", 100.0), ("ram", "RAM", "#B266FF", 100.0),
                     ("vram", "VRAM", "#38D8F0", 100.0), ("net", "Network", "#4FC3FF", 0.0),
                 })
            meters.Children.Add(MakeMeter(key, label, Th.T((Color)ColorConverter.ConvertFromString(color)), max));
        PageGrid.Put(g, meters, 1);

        var body = new Grid();
        body.ColumnDefinitions.Add(new ColumnDefinition());
        body.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1.3, GridUnitType.Star) });
        var left = new Grid();
        left.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        left.RowDefinitions.Add(new RowDefinition());
        left.Children.Add(Ui.Section("Graphics card", _gpu, glyph: ""));
        var disks = Ui.Section("Disks", Ui.Scroll(_disks), glyph: "");
        Grid.SetRow(disks, 1);
        left.Children.Add(disks);
        body.Children.Add(left);
        var procs = Ui.Section("Top processes", Ui.Scroll(_procs), glyph: "");
        Grid.SetColumn(procs, 1);
        body.Children.Add(procs);
        PageGrid.Put(g, body, 2);
        Content = g;

        App.Engine.EventReceived += (n, d) => { if (n == "metrics" && IsVisible) Push(d); };
        _timer.Tick += async (_, _) => await LoadFull();
        Loaded += async (_, _) => { _timer.Start(); await LoadHistory(); await LoadFull(); };
        Unloaded += (_, _) => _timer.Stop();
    }

    private HudPanel MakeMeter(string key, string label, Color color, double max)
    {
        var st = new StackPanel();
        var top = new Grid();
        top.Children.Add(Ui.Text(label, "Body", 14, weight: FontWeights.SemiBold));
        var value = new TextBlock { FontSize = 20, FontWeight = FontWeights.SemiBold, Foreground = new SolidColorBrush(color), HorizontalAlignment = HorizontalAlignment.Right, Effect = (System.Windows.Media.Effects.Effect)FindResource("SoftGlow") };
        top.Children.Add(value);
        st.Children.Add(top);
        var line = new Sparkline { LineColor = color, Height = 56, Max = max, Capacity = 90, Margin = new Thickness(0, 6, 0, 4) };
        st.Children.Add(line);
        var note = Ui.Text("", "Small", 11);
        st.Children.Add(note);
        _m[key] = new Meter(value, note, line);
        return new HudPanel { Child = st, Margin = new Thickness(0, 0, 10, 10), Padding = new Thickness(14, 10, 14, 10) };
    }

    private static double? Num(JsonNode? n) => n is JsonValue v && v.TryGetValue<double>(out var d) ? d : null;

    private void Push(JsonNode? m)
    {
        if (m is null) return;
        void Pct(string key, double? v, string note)
        {
            _m[key].Value.Text = v is double x ? $"{x:0}%" : "n/a";
            _m[key].Line.Push(v);
            _m[key].Note.Text = note;
        }
        Pct("cpu", Num(m["cpu"]), "");
        Pct("gpu", Num(m["gpu"]), m["gpu_temp"] is JsonNode t && Num(t) is double tc ? $"{tc:0} °C" : "");
        Pct("ram", Num(m["ram"]), $"{Ui.Bytes(Num(m["ram_used"]))} of {Ui.Bytes(Num(m["ram_total"]))}");
        Pct("vram", Num(m["vram"]), "");
        var down = Num(m["net_down"]);
        var up = Num(m["net_up"]);
        _m["net"].Value.Text = down is double d ? Ui.Bytes(d) + "/s" : "n/a";
        _m["net"].Line.Push(down);
        _m["net"].Note.Text = $"↓ {Ui.Bytes(down)}/s   ↑ {Ui.Bytes(up)}/s";
    }

    private bool _seeded;

    private async Task LoadHistory()
    {
        if (_seeded) return;
        try
        {
            var h = await App.Engine.Call("metrics.history");
            foreach (var m in h?.AsArray() ?? new JsonArray()) Push(m);
            _seeded = true;
        }
        catch (EngineException) { }
    }

    private async Task LoadFull()
    {
        if (!IsVisible) return;
        JsonNode? m;
        try { m = await App.Engine.Call("metrics.full"); }
        catch (EngineException) { return; }
        if (m is null) return;
        if (_m["cpu"].Line.ActualWidth > 0 && Num(m["cpu"]) is not null && _m["cpu"].Value.Text.Length == 0) Push(m);
        if (Num(m["cpu_freq"]) is double f) _m["cpu"].Note.Text = $"{m["cores"]?.AsArray().Count} threads · {f / 1000:0.0} GHz";

        _gpu.Children.Clear();
        var gpus = m["gpus"]?.AsArray() ?? new JsonArray();
        if (gpus.Count == 0) _gpu.Children.Add(Ui.Text(m["gpu_note"]?.ToString() is { Length: > 0 } n ? n : "No supported GPU found.", "Small", wrap: true));
        foreach (var gp in gpus)
        {
            if (gp is null) continue;
            _gpu.Children.Add(Ui.Text(gp["name"]?.ToString() ?? "GPU", "Body", 14, weight: FontWeights.SemiBold));
            var w = new double[] { 0, 0 };
            _gpu.Children.Add(Ui.Row(w, Ui.Text("Load", "Small"), Ui.Text(Num(gp["util_percent"]) is double u ? $"{u:0}%" : "n/a")));
            _gpu.Children.Add(Ui.Row(w, Ui.Text("Video memory", "Small"), Ui.Text($"{Ui.Bytes(Num(gp["mem_used"]))} of {Ui.Bytes(Num(gp["mem_total"]))}")));
            _gpu.Children.Add(Ui.Row(w, Ui.Text("Temperature", "Small"), Ui.Text(Num(gp["temp_c"]) is double t ? $"{t:0} °C" : "n/a")));
            _gpu.Children.Add(Ui.Row(w, Ui.Text("Power", "Small"), Ui.Text(Num(gp["power_w"]) is double p ? $"{p:0} W" : "n/a")));
        }

        _disks.Children.Clear();
        foreach (var d in m["disks"]?.AsArray() ?? new JsonArray())
        {
            if (d is null) continue;
            double used = Num(d["used"]) ?? 0, total = Num(d["total"]) ?? 1;
            var top = new Grid();
            top.Children.Add(Ui.Text(d["mount"]?.ToString() ?? "", "Body", weight: FontWeights.SemiBold));
            var r = Ui.Text($"{Ui.Bytes(used)} / {Ui.Bytes(total)}", "Small");
            r.HorizontalAlignment = HorizontalAlignment.Right;
            top.Children.Add(r);
            _disks.Children.Add(top);
            var frac = total > 0 ? used / total : 0;
            var bar = new Grid { Height = 8, Margin = new Thickness(0, 5, 0, 12) };
            bar.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(Math.Max(0.001, frac), GridUnitType.Star) });
            bar.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(Math.Max(0.001, 1 - frac), GridUnitType.Star) });
            var fill = new Border { CornerRadius = new CornerRadius(4), Background = frac > 0.9 ? Ui.B("Bad") : (Brush)FindResource("PrimaryFill"), Effect = (System.Windows.Media.Effects.Effect)FindResource("SoftGlow") };
            var rest = new Border { CornerRadius = new CornerRadius(4), Background = new SolidColorBrush(Th.T(Color.FromArgb(0x33, 0x20, 0x4A, 0x80))) };
            Grid.SetColumn(rest, 1);
            bar.Children.Add(fill);
            bar.Children.Add(rest);
            _disks.Children.Add(bar);
        }

        _procs.Children.Clear();
        var widths = new double[] { 0, 80, 90, 100 };
        _procs.Children.Add(Ui.HeaderRow(widths, "Process", "PID", "CPU", "Memory"));
        foreach (var p in m["procs"]?.AsArray() ?? new JsonArray())
        {
            if (p is null) continue;
            _procs.Children.Add(Ui.Row(widths,
                Ui.Text(p["name"]?.ToString() ?? ""),
                Ui.Text(p["pid"]?.ToString() ?? "", "Small"),
                Ui.Text(Num(p["cpu_percent"]) is double c ? $"{c:0.0}%" : "", brush: "Accent"),
                Ui.Text(Ui.Bytes(Num(p["mem_bytes"])), "Small")));
        }
    }
}
