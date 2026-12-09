using System.Globalization;
using System.Windows;
using System.Windows.Media;

namespace Jarvis.Desktop.Controls;

/// <summary>Small glowing ring: label above, arc around, percentage below (like the reference).</summary>
public sealed class RingGauge : FrameworkElement
{
    public static readonly DependencyProperty ValueProperty = DependencyProperty.Register(
        nameof(Value), typeof(double?), typeof(RingGauge),
        new FrameworkPropertyMetadata(null, FrameworkPropertyMetadataOptions.AffectsRender));
    public static readonly DependencyProperty LabelProperty = DependencyProperty.Register(
        nameof(Label), typeof(string), typeof(RingGauge),
        new FrameworkPropertyMetadata("", FrameworkPropertyMetadataOptions.AffectsRender));
    public static readonly DependencyProperty RingBrushProperty = DependencyProperty.Register(
        nameof(RingBrush), typeof(Brush), typeof(RingGauge),
        new FrameworkPropertyMetadata(new SolidColorBrush(Th.T(Color.FromRgb(0x2E, 0xE0, 0x8A))), FrameworkPropertyMetadataOptions.AffectsRender));

    /// <summary>0-100, or null when not available (shown as "n/a", never a made-up number).</summary>
    public double? Value { get => (double?)GetValue(ValueProperty); set => SetValue(ValueProperty, value); }
    public string Label { get => (string)GetValue(LabelProperty); set => SetValue(LabelProperty, value); }
    public Brush RingBrush { get => (Brush)GetValue(RingBrushProperty); set => SetValue(RingBrushProperty, value); }

    private static readonly Typeface Face = new(new FontFamily("Segoe UI Variable Text, Segoe UI"), FontStyles.Normal, FontWeights.SemiBold, FontStretches.Normal);
    private static readonly Typeface Small = new(new FontFamily("Segoe UI Variable Text, Segoe UI"), FontStyles.Normal, FontWeights.Normal, FontStretches.Normal);

    protected override Size MeasureOverride(Size available) => new(64, 92);

    protected override void OnRender(DrawingContext dc)
    {
        double dpi = VisualTreeHelper.GetDpi(this).PixelsPerDip;
        double w = ActualWidth;
        var label = new FormattedText(Label.ToUpperInvariant(), CultureInfo.InvariantCulture, FlowDirection.LeftToRight, Small, 9, new SolidColorBrush(Th.T(Color.FromRgb(0x8F, 0xA8, 0xCC))), dpi);
        dc.DrawText(label, new Point((w - label.Width) / 2, 0));

        var c = new Point(w / 2, 34);
        double r = 17;
        var track = new Pen(new SolidColorBrush(Th.T(Color.FromArgb(0x55, 0x2E, 0x6B, 0xC0))), 3);
        dc.DrawEllipse(null, track, c, r, r);
        var v = Value;
        if (v is double val)
        {
            var color = (RingBrush as SolidColorBrush)?.Color ?? Colors.White;
            var glow = new Pen(new SolidColorBrush(Th.T(Color.FromArgb(0x50, color.R, color.G, color.B))), 7);
            var pen = new Pen(RingBrush, 3) { StartLineCap = PenLineCap.Round, EndLineCap = PenLineCap.Round };
            double sweep = Math.Clamp(val, 0.5, 99.9) / 100 * 360;
            var arc = ArcGeo(c, r, -90, sweep);
            dc.DrawGeometry(null, glow, arc);
            dc.DrawGeometry(null, pen, arc);
            var inner = new FormattedText($"{val:0}", CultureInfo.InvariantCulture, FlowDirection.LeftToRight, Small, 8.5, new SolidColorBrush(Th.T(Color.FromRgb(0xC8, 0xD8, 0xF0))), dpi);
            dc.DrawText(inner, new Point(c.X - inner.Width / 2, c.Y - inner.Height / 2));
        }
        string text = v is double x ? $"{x:0}%" : "n/a";
        var big = new FormattedText(text, CultureInfo.InvariantCulture, FlowDirection.LeftToRight, Face, 15, Brushes.White, dpi);
        dc.DrawText(big, new Point((w - big.Width) / 2, 58));
    }

    internal static Geometry ArcGeo(Point c, double r, double startDeg, double sweepDeg)
    {
        double a0 = startDeg * Math.PI / 180, a1 = (startDeg + sweepDeg) * Math.PI / 180;
        var g = new StreamGeometry();
        using (var ctx = g.Open())
        {
            ctx.BeginFigure(new Point(c.X + r * Math.Cos(a0), c.Y + r * Math.Sin(a0)), false, false);
            ctx.ArcTo(new Point(c.X + r * Math.Cos(a1), c.Y + r * Math.Sin(a1)), new Size(r, r), 0, sweepDeg > 180, SweepDirection.Clockwise, true, false);
        }
        g.Freeze();
        return g;
    }
}

/// <summary>Filled sparkline with a bright top line and a soft glow, newest value on the right.</summary>
public sealed class Sparkline : FrameworkElement
{
    public static readonly DependencyProperty LineColorProperty = DependencyProperty.Register(
        nameof(LineColor), typeof(Color), typeof(Sparkline),
        new FrameworkPropertyMetadata(Th.T(Color.FromRgb(0x3D, 0xA5, 0xFF)), FrameworkPropertyMetadataOptions.AffectsRender));

    public Color LineColor { get => (Color)GetValue(LineColorProperty); set => SetValue(LineColorProperty, value); }
    public int Capacity { get; set; } = 60;
    /// <summary>Fixed top of the scale (100 for percentages); 0 = scale to the largest value.</summary>
    public double Max { get; set; } = 100;

    private readonly List<double> _values = new();

    public void Push(double? value)
    {
        if (value is not double v) return;
        _values.Add(v);
        if (_values.Count > Capacity) _values.RemoveAt(0);
        InvalidateVisual();
    }

    public void Clear() { _values.Clear(); InvalidateVisual(); }

    protected override void OnRender(DrawingContext dc)
    {
        double w = ActualWidth, h = ActualHeight;
        dc.DrawRectangle(Brushes.Transparent, null, new Rect(0, 0, w, h));
        if (_values.Count < 2 || w <= 0 || h <= 0) return;
        double max = Max > 0 ? Max : Math.Max(1, _values.Max() * 1.15);
        double step = w / (Capacity - 1);
        double x0 = w - (_values.Count - 1) * step;
        var pts = _values.Select((v, i) => new Point(x0 + i * step, h - 2 - Math.Clamp(v / max, 0, 1) * (h - 4))).ToList();

        var line = new StreamGeometry();
        using (var ctx = line.Open())
        {
            ctx.BeginFigure(pts[0], false, false);
            ctx.PolyLineTo(pts.Skip(1).ToList(), true, true);
        }
        line.Freeze();
        var area = new StreamGeometry();
        using (var ctx = area.Open())
        {
            ctx.BeginFigure(new Point(pts[0].X, h), true, true);
            ctx.PolyLineTo(pts.Append(new Point(pts[^1].X, h)).ToList(), false, false);
        }
        area.Freeze();
        var c = LineColor;
        var fill = new LinearGradientBrush(Th.T(Color.FromArgb(0x70, c.R, c.G, c.B)), Th.T(Color.FromArgb(0x00, c.R, c.G, c.B)), 90);
        dc.DrawGeometry(fill, null, area);
        dc.DrawGeometry(null, new Pen(new SolidColorBrush(Th.T(Color.FromArgb(0x55, c.R, c.G, c.B))), 4) { LineJoin = PenLineJoin.Round }, line);
        dc.DrawGeometry(null, new Pen(new SolidColorBrush(c), 1.6) { LineJoin = PenLineJoin.Round }, line);
    }
}
