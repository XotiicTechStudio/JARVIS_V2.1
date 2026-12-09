using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;

namespace Jarvis.Desktop.Controls;

/// <summary>
/// HUD panel: chamfered corners, translucent navy glass, a bright electric-blue edge with
/// brighter corner brackets, a lit top edge and an outer glow. Use like a Border.
/// </summary>
public sealed class HudPanel : Decorator
{
    public static readonly DependencyProperty PaddingProperty = DependencyProperty.Register(
        nameof(Padding), typeof(Thickness), typeof(HudPanel),
        new FrameworkPropertyMetadata(new Thickness(18, 14, 18, 14), FrameworkPropertyMetadataOptions.AffectsMeasure));
    public static readonly DependencyProperty CutProperty = DependencyProperty.Register(
        nameof(Cut), typeof(double), typeof(HudPanel), new FrameworkPropertyMetadata(12.0, FrameworkPropertyMetadataOptions.AffectsRender));
    public static readonly DependencyProperty IntensityProperty = DependencyProperty.Register(
        nameof(Intensity), typeof(double), typeof(HudPanel), new FrameworkPropertyMetadata(1.0, FrameworkPropertyMetadataOptions.AffectsRender));

    public Thickness Padding { get => (Thickness)GetValue(PaddingProperty); set => SetValue(PaddingProperty, value); }
    public double Cut { get => (double)GetValue(CutProperty); set => SetValue(CutProperty, value); }
    public double Intensity { get => (double)GetValue(IntensityProperty); set => SetValue(IntensityProperty, value); }

    public HudPanel()
    {
        Effect = new System.Windows.Media.Effects.DropShadowEffect
        {
            Color = Th.T(Color.FromRgb(0x1E, 0x8C, 0xFF)), BlurRadius = 28, ShadowDepth = 0, Opacity = 0.85,
        };
        SnapsToDevicePixels = true;
    }

    protected override Size MeasureOverride(Size c)
    {
        var p = Padding;
        if (Child is null) return new Size(p.Left + p.Right, p.Top + p.Bottom);
        Child.Measure(new Size(Math.Max(0, c.Width - p.Left - p.Right), Math.Max(0, c.Height - p.Top - p.Bottom)));
        return new Size(Child.DesiredSize.Width + p.Left + p.Right, Child.DesiredSize.Height + p.Top + p.Bottom);
    }

    protected override Size ArrangeOverride(Size s)
    {
        var p = Padding;
        Child?.Arrange(new Rect(p.Left, p.Top, Math.Max(0, s.Width - p.Left - p.Right), Math.Max(0, s.Height - p.Top - p.Bottom)));
        return s;
    }

    private static Color C(byte a, byte r, byte g, byte b) => Th.T(Color.FromArgb(a, r, g, b));

    protected override void OnRender(DrawingContext dc)
    {
        double w = ActualWidth, h = ActualHeight, k = Math.Min(Cut, Math.Min(w, h) / 4);
        if (w < 4 || h < 4) return;
        double i = Intensity;
        var shape = new StreamGeometry();
        using (var g = shape.Open())
        {
            g.BeginFigure(new Point(k, 0.5), true, true);
            g.PolyLineTo(new[]
            {
                new Point(w - 0.5, 0.5), new Point(w - 0.5, h - k), new Point(w - k, h - 0.5),
                new Point(0.5, h - 0.5), new Point(0.5, k),
            }, true, true);
        }
        shape.Freeze();

        var fill = new LinearGradientBrush { StartPoint = new Point(0, 0), EndPoint = new Point(0.3, 1) };
        fill.GradientStops.Add(new GradientStop(C(0xB4, 0x08, 0x1A, 0x38), 0));
        fill.GradientStops.Add(new GradientStop(C(0xC4, 0x04, 0x0B, 0x1C), 0.55));
        fill.GradientStops.Add(new GradientStop(C(0xD2, 0x03, 0x08, 0x16), 1));
        var edge = new LinearGradientBrush { StartPoint = new Point(0, 0), EndPoint = new Point(1, 1) };
        edge.GradientStops.Add(new GradientStop(C((byte)(255 * i), 0x4F, 0xC3, 0xFF), 0));
        edge.GradientStops.Add(new GradientStop(C((byte)(200 * i), 0x1F, 0x6F, 0xE0), 0.5));
        edge.GradientStops.Add(new GradientStop(C((byte)(255 * i), 0x4F, 0xC3, 0xFF), 1));
        dc.DrawGeometry(fill, new Pen(edge, 1.2), shape);

        // inner sheen along the top
        var sheen = new LinearGradientBrush(C(0x30, 0x4F, 0xA8, 0xFF), C(0, 0x4F, 0xA8, 0xFF), 90);
        dc.DrawRectangle(sheen, null, new Rect(k, 1.5, Math.Max(0, w - k - 2), Math.Min(40, h / 3)));
        var top = new LinearGradientBrush { StartPoint = new Point(0, 0), EndPoint = new Point(1, 0) };
        top.GradientStops.Add(new GradientStop(C(0, 0x9F, 0xE4, 0xFF), 0));
        top.GradientStops.Add(new GradientStop(C((byte)(230 * i), 0x9F, 0xE4, 0xFF), 0.25));
        top.GradientStops.Add(new GradientStop(C(0, 0x9F, 0xE4, 0xFF), 0.7));
        dc.DrawLine(new Pen(top, 1.4), new Point(k + 4, 1.5), new Point(w - 10, 1.5));

        // bright corner brackets
        var br = new Pen(new SolidColorBrush(C((byte)(255 * i), 0x7F, 0xD8, 0xFF)), 2.2) { StartLineCap = PenLineCap.Square, EndLineCap = PenLineCap.Square };
        double L = Math.Min(26, w / 6);
        dc.DrawGeometry(null, br, Geo(new Point(0.5, k + L), new Point(0.5, k), new Point(k, 0.5), new Point(k + L, 0.5)));
        dc.DrawGeometry(null, br, Geo(new Point(w - 0.5 - L, h - 0.5), new Point(w - k, h - 0.5), new Point(w - 0.5, h - k), new Point(w - 0.5, h - k - L)));
        dc.DrawGeometry(null, br, Geo(new Point(w - L, 0.5), new Point(w - 0.5, 0.5), new Point(w - 0.5, L)));
        dc.DrawGeometry(null, br, Geo(new Point(0.5, h - L), new Point(0.5, h - 0.5), new Point(L, h - 0.5)));
    }

    private static Geometry Geo(params Point[] pts)
    {
        var g = new StreamGeometry();
        using (var c = g.Open())
        {
            c.BeginFigure(pts[0], false, false);
            c.PolyLineTo(pts.Skip(1).ToList(), true, true);
        }
        g.Freeze();
        return g;
    }
}

/// <summary>
/// Futuristic backdrop: deep navy, a glowing perspective grid floor, diagonal light beams,
/// light pools and slowly drifting light specks. Drawn once per size; specks animate cheaply.
/// </summary>
public sealed class HudBackdrop : FrameworkElement
{
    private readonly Random _rng = new(7);
    private (double X, double Y, double R, double Speed, double Phase)[] _specks = Array.Empty<(double, double, double, double, double)>();
    private double _t;
    private TimeSpan _last;
    public bool Portal { get; set; }

    public HudBackdrop()
    {
        IsHitTestVisible = false;
        Loaded += (_, _) => CompositionTarget.Rendering += Tick;
        Unloaded += (_, _) => CompositionTarget.Rendering -= Tick;
    }

    private void Tick(object? s, EventArgs e)
    {
        var now = ((RenderingEventArgs)e).RenderingTime;
        var dt = _last == TimeSpan.Zero ? 0 : (now - _last).TotalSeconds;
        _last = now;
        _t += dt;
        if (Reactor.ReducedMotion || !IsVisible) return;
        // ~20 fps is plenty for drifting specks
        if ((int)(_t * 20) != (int)((_t - dt) * 20)) InvalidateVisual();
    }

    private static Color C(byte a, byte r, byte g, byte b) => Th.T(Color.FromArgb(a, r, g, b));

    protected override void OnRender(DrawingContext dc)
    {
        double w = ActualWidth, h = ActualHeight;
        if (w < 2 || h < 2) return;
        if (_specks.Length == 0)
            _specks = Enumerable.Range(0, 70).Select(_ => (_rng.NextDouble(), _rng.NextDouble(), 0.6 + _rng.NextDouble() * 1.6, 0.004 + _rng.NextDouble() * 0.012, _rng.NextDouble() * 6.28)).ToArray();

        dc.DrawRectangle(new SolidColorBrush(C(255, 0x01, 0x04, 0x0C)), null, new Rect(0, 0, w, h));
        Pool(dc, w * 0.72, h * 0.05, w * 0.6, h * 0.55, 0x3A);
        Pool(dc, w * 0.08, h * 0.95, w * 0.55, h * 0.45, 0x30);
        Pool(dc, w * 0.5, h * 0.5, w * 0.5, h * 0.5, 0x14);

        // perspective grid floor
        double horizon = h * 0.62;
        var gridPen = new Pen(new SolidColorBrush(C(0x26, 0x3A, 0x9C, 0xFF)), 1);
        gridPen.Freeze();
        for (int i = -24; i <= 24; i++)
        {
            double x0 = w / 2 + i * w * 0.012, x1 = w / 2 + i * w * 0.16;
            dc.DrawLine(gridPen, new Point(x0, horizon), new Point(x1, h));
        }
        for (int j = 1; j <= 14; j++)
        {
            double f = Math.Pow(j / 14.0, 2.2);
            var a = (byte)(0x10 + 0x30 * f);
            dc.DrawLine(new Pen(new SolidColorBrush(C(a, 0x3A, 0x9C, 0xFF)), 1), new Point(0, horizon + (h - horizon) * f), new Point(w, horizon + (h - horizon) * f));
        }
        var fadeFloor = new LinearGradientBrush(C(0xFF, 0x01, 0x04, 0x0C), C(0x00, 0x01, 0x04, 0x0C), 90);
        dc.DrawRectangle(fadeFloor, null, new Rect(0, horizon - 2, w, (h - horizon) * 0.35));

        // diagonal light beams
        Beam(dc, w * 0.62, -h * 0.1, w * 0.95, h * 0.55, 3.0, 0x70);
        Beam(dc, w * 0.80, -h * 0.1, w * 1.05, h * 0.30, 2.0, 0x50);
        Beam(dc, w * 0.02, h * 0.25, w * 0.30, h * 1.05, 2.5, 0x48);
        Beam(dc, w * 0.40, h * 1.05, w * 0.10, h * 0.55, 1.6, 0x38);
        Beam(dc, w * 0.97, h * 0.55, w * 0.70, h * 1.05, 2.2, 0x50);

        // drifting specks
        foreach (var (x, y, r, sp, ph) in _specks)
        {
            double yy = (y - _t * sp) % 1.0;
            if (yy < 0) yy += 1;
            double tw = 0.45 + 0.55 * Math.Abs(Math.Sin(_t * 0.8 + ph));
            dc.DrawEllipse(new SolidColorBrush(C((byte)(150 * tw), 0x7F, 0xD0, 0xFF)), null, new Point(x * w, yy * h), r, r);
        }

        // vignette
        var vig = new RadialGradientBrush { RadiusX = 0.75, RadiusY = 0.75 };
        vig.GradientStops.Add(new GradientStop(C(0, 0, 0, 0), 0.6));
        vig.GradientStops.Add(new GradientStop(C(0xB0, 0, 0x02, 0x06), 1));
        dc.DrawRectangle(vig, null, new Rect(0, 0, w, h));
    }

    private static void Pool(DrawingContext dc, double x, double y, double rx, double ry, byte alpha)
    {
        var b = new RadialGradientBrush();
        b.GradientStops.Add(new GradientStop(C(alpha, 0x1E, 0x6E, 0xF0), 0));
        b.GradientStops.Add(new GradientStop(C(0, 0x1E, 0x6E, 0xF0), 1));
        dc.DrawEllipse(b, null, new Point(x, y), rx, ry);
    }

    private static void Beam(DrawingContext dc, double x0, double y0, double x1, double y1, double width, byte alpha)
    {
        var dir = new Vector(x1 - x0, y1 - y0);
        var glow = new LinearGradientBrush { StartPoint = new Point(x0, y0), EndPoint = new Point(x1, y1), MappingMode = BrushMappingMode.Absolute };
        glow.GradientStops.Add(new GradientStop(C(0, 0x4F, 0xC3, 0xFF), 0));
        glow.GradientStops.Add(new GradientStop(C(alpha, 0x4F, 0xC3, 0xFF), 0.5));
        glow.GradientStops.Add(new GradientStop(C(0, 0x4F, 0xC3, 0xFF), 1));
        var wide = new Pen(glow, width * 7) { StartLineCap = PenLineCap.Round, EndLineCap = PenLineCap.Round };
        dc.PushOpacity(0.18);
        dc.DrawLine(wide, new Point(x0, y0), new Point(x1, y1));
        dc.Pop();
        dc.DrawLine(new Pen(glow, width), new Point(x0, y0), new Point(x1, y1));
        _ = dir;
    }
}
