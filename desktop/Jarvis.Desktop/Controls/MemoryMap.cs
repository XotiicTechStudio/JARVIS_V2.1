using System.Globalization;
using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Threading;

namespace Jarvis.Desktop.Controls;

/// <summary>
/// The memory map (same as the Mac app's): his core in the middle, the topics his memories share
/// around it, every memory a dot linked to its topics. Data comes from memory.map; nothing is made up.
/// </summary>
public sealed class MemoryMap : FrameworkElement
{
    private sealed record Topic(string Key, string Name, int Count);
    private sealed record Mem(long Id, string Text, string Kind, string Source, bool Pinned, string[] Topics);

    public static readonly Dictionary<string, Color> KindColors = new()
    {
        ["fact"] = Color.FromRgb(0x4F, 0xC3, 0xFF), ["preference"] = Color.FromRgb(0x2E, 0xE0, 0x8A),
        ["person"] = Color.FromRgb(0xFF, 0xB3, 0x47), ["note"] = Color.FromRgb(0xC7, 0x92, 0xEA),
    };

    private List<Topic> _topics = new();
    private List<Mem> _mems = new();
    private readonly Dictionary<string, Point> _posT = new();
    private readonly Dictionary<long, Point> _posM = new();
    private readonly DispatcherTimer _tick = new() { Interval = TimeSpan.FromMilliseconds(33) };
    private readonly DateTime _t0 = DateTime.Now;
    private long? _hover, _sel;
    private string? _hoverTopic;

    /// <summary>A memory was clicked (null = empty space).</summary>
    public event Action<JsonObject?>? Picked;

    public MemoryMap()
    {
        ClipToBounds = true;
        _tick.Tick += (_, _) => InvalidateVisual();
        IsVisibleChanged += (_, _) => { if (IsVisible) _tick.Start(); else _tick.Stop(); };
        Unloaded += (_, _) => _tick.Stop();
    }

    public void SetData(JsonNode? data)
    {
        _topics = (data?["topics"]?.AsArray() ?? new JsonArray()).OfType<JsonNode>()
            .Select(t => new Topic(t["key"]?.ToString() ?? "", t["name"]?.ToString() ?? "", t["count"]?.GetValue<int>() ?? 1)).ToList();
        _mems = (data?["memories"]?.AsArray() ?? new JsonArray()).OfType<JsonNode>().Take(300)
            .Select(m => new Mem(m["id"]!.GetValue<long>(), m["text"]?.ToString() ?? "", m["kind"]?.ToString() ?? "fact",
                m["source"]?.ToString() ?? "", m["pinned"]?.GetValue<bool>() ?? false,
                (m["topics"]?.AsArray() ?? new JsonArray()).Select(x => x?.ToString() ?? "").ToArray())).ToList();
        var rnd = new Random(7);
        _posT.Clear();
        int n = Math.Max(1, _topics.Count);
        for (int i = 0; i < _topics.Count; i++)
        {
            double a = 2 * Math.PI * i / n - Math.PI / 2, r = i % 2 == 0 ? 0.42 : 0.55;
            _posT[_topics[i].Key] = new Point(Math.Cos(a) * r, Math.Sin(a) * r);
        }
        _posM.Clear();
        var loose = _mems.Where(m => !m.Topics.Any(_posT.ContainsKey)).Select(m => m.Id).ToList();
        foreach (var m in _mems)
        {
            var ts = m.Topics.Where(_posT.ContainsKey).Select(k => _posT[k]).ToList();
            Point p;
            if (ts.Count > 0)
            {
                double cx = ts.Average(q => q.X), cy = ts.Average(q => q.Y), d = Math.Max(1e-6, Math.Sqrt(cx * cx + cy * cy));
                double k = Math.Min(0.95, d * (1 + 0.45 / ts.Count));
                p = new Point(cx / d * k + (rnd.NextDouble() - .5) * .18, cy / d * k + (rnd.NextDouble() - .5) * .18);
            }
            else
            {
                double a = 2 * Math.PI * loose.IndexOf(m.Id) / Math.Max(1, loose.Count) + (rnd.NextDouble() - .5) * .1;
                double r = 0.8 + rnd.NextDouble() * 0.16;
                p = new Point(Math.Cos(a) * r, Math.Sin(a) * r);
            }
            _posM[m.Id] = p;
        }
        Relax();
        _sel = null;
        InvalidateVisual();
    }

    private void Relax()
    {
        var ids = _posM.Keys.ToList();
        for (int it = 0; it < 30; it++)
            for (int i = 0; i < ids.Count; i++)
            {
                var pa = _posM[ids[i]];
                double dx = 0, dy = 0;
                for (int j = i + 1; j < ids.Count; j++)
                {
                    var pb = _posM[ids[j]];
                    double vx = pa.X - pb.X, vy = pa.Y - pb.Y, d2 = vx * vx + vy * vy;
                    if (d2 >= 0.006) continue;
                    double f = (0.006 - d2) * 4;
                    dx += vx * f + 0.001; dy += vy * f;
                    _posM[ids[j]] = new Point(pb.X - vx * f, pb.Y - vy * f);
                }
                double x = pa.X + dx, y = pa.Y + dy, r = Math.Sqrt(x * x + y * y);
                if (r > 0.97) { x = x / r * 0.97; y = y / r * 0.97; }
                _posM[ids[i]] = new Point(x, y);
            }
    }

    private Point Px(Point p)
    {
        double w = ActualWidth, h = ActualHeight - 22, sy = h * 0.46, sx = Math.Min(w * 0.47, sy * 2.1);
        return new Point(w / 2 + p.X * sx, h / 2 + p.Y * sy);
    }

    private (long?, string?) Hit(Point pt)
    {
        long? best = null;
        double bd = 14 * 14;
        foreach (var (id, p) in _posM)
        {
            var c = Px(p);
            double d = (c - pt).LengthSquared;
            if (d < bd) { best = id; bd = d; }
        }
        if (best is not null) return (best, null);
        foreach (var (k, p) in _posT)
            if ((Px(p) - pt).LengthSquared < 22 * 22) return (null, k);
        return (null, null);
    }

    protected override void OnMouseMove(MouseEventArgs e)
    {
        (_hover, _hoverTopic) = Hit(e.GetPosition(this));
        Cursor = _hover is null ? Cursors.Arrow : Cursors.Hand;
        ToolTip = _mems.FirstOrDefault(m => m.Id == _hover)?.Text;
    }

    protected override void OnMouseLeftButtonDown(MouseButtonEventArgs e)
    {
        var (id, _) = Hit(e.GetPosition(this));
        _sel = id;
        var m = _mems.FirstOrDefault(x => x.Id == id);
        Picked?.Invoke(m is null ? null : new JsonObject
        {
            ["id"] = m.Id, ["text"] = m.Text, ["kind"] = m.Kind, ["source"] = m.Source, ["pinned"] = m.Pinned,
        });
    }

    protected override void OnRender(DrawingContext dc)
    {
        dc.DrawRectangle(Brushes.Transparent, null, new Rect(RenderSize)); // clickable everywhere
        if (ActualWidth < 50 || ActualHeight < 50) return;
        double t = (DateTime.Now - _t0).TotalSeconds;
        var acc = Th.T(Color.FromRgb(0x4F, 0xC3, 0xFF));
        Color A(Color c, byte a) => Color.FromArgb(a, c.R, c.G, c.B);
        Pen P(Color c, double w, bool dash = false)
        {
            var p = new Pen(new SolidColorBrush(c), w);
            if (dash) p.DashStyle = DashStyles.Dash;
            return p;
        }
        var center = Px(new Point(0, 0));
        long? focus = _hover ?? _sel;
        var lit = new HashSet<string>(_mems.FirstOrDefault(m => m.Id == focus)?.Topics ?? Array.Empty<string>());
        if (_hoverTopic is not null) lit.Add(_hoverTopic);

        foreach (var r in new[] { 0.42, 0.55, 0.86 })
        {
            var e = Px(new Point(r, r));
            dc.DrawEllipse(null, P(A(acc, 26), 1, true), center, e.X - center.X, e.Y - center.Y);
        }
        foreach (var (k, p) in _posT)
            dc.DrawLine(P(A(acc, lit.Contains(k) ? (byte)120 : (byte)45), lit.Contains(k) ? 1.6 : 1), center, Px(p));

        foreach (var m in _mems)
        {
            var mp = Px(_posM[m.Id]);
            var col = KindColors.GetValueOrDefault(m.Kind, KindColors["fact"]);
            foreach (var k in m.Topics)
            {
                if (!_posT.TryGetValue(k, out var tpn)) continue;
                var tp = Px(tpn);
                bool on = m.Id == focus || k == _hoverTopic;
                dc.DrawLine(P(A(col, on ? (byte)170 : (byte)40), on ? 1.4 : 0.8), mp, tp);
                double ph = (t * 0.35 + m.Id * 0.137 % 1.0) % 1.0;
                dc.DrawEllipse(new SolidColorBrush(A(col, on ? (byte)200 : (byte)90)), null,
                    new Point(tp.X + (mp.X - tp.X) * ph, tp.Y + (mp.Y - tp.Y) * ph), 1.6, 1.6);
            }
        }

        double pulse = 0.5 + 0.5 * Math.Sin(t * 2), cr = 46 + 6 * pulse;
        var core = new RadialGradientBrush();
        core.GradientStops.Add(new GradientStop(Color.FromArgb(230, 255, 255, 255), 0));
        core.GradientStops.Add(new GradientStop(A(acc, 220), 0.25));
        core.GradientStops.Add(new GradientStop(A(acc, 0), 1));
        dc.DrawEllipse(core, null, center, cr, cr);
        dc.DrawEllipse(null, P(A(acc, 200), 1.5), center, 22, 22);
        var face = new Typeface(new FontFamily("Segoe UI"), FontStyles.Normal, FontWeights.SemiBold, FontStretches.Normal);
        double dpi = VisualTreeHelper.GetDpi(this).PixelsPerDip;
        FormattedText Txt(string s, double size, Brush b) => new(s, CultureInfo.CurrentUICulture, FlowDirection.LeftToRight, face, size, b, dpi);
        var j = Txt("JARVIS", 10, Brushes.White);
        dc.DrawText(j, new Point(center.X - j.Width / 2, center.Y - j.Height / 2));

        foreach (var tp in _topics)
        {
            var c = Px(_posT[tp.Key]);
            bool on = lit.Contains(tp.Key);
            double rr = 5 + Math.Min(7, tp.Count);
            dc.DrawEllipse(new SolidColorBrush(Color.FromArgb(230, 10, 14, 24)), P(A(acc, on ? (byte)255 : (byte)170), 1.4), c, rr, rr);
            var ft = Txt(tp.Name, 11, new SolidColorBrush(Color.FromArgb(on ? (byte)255 : (byte)190, 255, 255, 255)));
            var box = new Rect(c.X - ft.Width / 2 - 6, c.Y + rr + 3, ft.Width + 12, 16);
            dc.DrawRoundedRectangle(new SolidColorBrush(Color.FromArgb(on ? (byte)150 : (byte)110, 0, 0, 0)), null, box, 8, 8);
            dc.DrawText(ft, new Point(box.X + 6, box.Y + (16 - ft.Height) / 2));
        }

        foreach (var m in _mems)
        {
            var c = Px(_posM[m.Id]);
            var col = KindColors.GetValueOrDefault(m.Kind, KindColors["fact"]);
            bool big = m.Id == focus;
            double r = big ? 6.5 : 4.2;
            if (big || m.Pinned) dc.DrawEllipse(new SolidColorBrush(A(col, 70)), null, c, r + 5, r + 5);
            dc.DrawEllipse(new SolidColorBrush(col), P(Color.FromArgb(big ? (byte)220 : (byte)90, 255, 255, 255), 1), c, r, r);
        }

        double x = 10;
        foreach (var (k, col) in KindColors)
        {
            dc.DrawEllipse(new SolidColorBrush(col), null, new Point(x + 5, ActualHeight - 12), 4, 4);
            var ft = Txt(k, 11, new SolidColorBrush(Color.FromArgb(170, 255, 255, 255)));
            dc.DrawText(ft, new Point(x + 13, ActualHeight - 12 - ft.Height / 2));
            x += 26 + ft.Width;
        }
    }
}
