using System.Windows;
using System.Windows.Media;

namespace Jarvis.Desktop.Controls;

/// <summary>
/// The JARVIS reactor, drawn in code so it stays sharp at any size: glow halo, tick ring,
/// counter-rotating segments, dashed ring, coils and a pulsing core. Original design.
/// </summary>
public sealed class Reactor : FrameworkElement
{
    public static readonly DependencyProperty ColorProperty = DependencyProperty.Register(
        nameof(Color), typeof(Color), typeof(Reactor),
        new FrameworkPropertyMetadata(Th.T(Color.FromRgb(0x45, 0xC8, 0xFF)), FrameworkPropertyMetadataOptions.AffectsRender));
    public static readonly DependencyProperty SpeedProperty = DependencyProperty.Register(
        nameof(Speed), typeof(double), typeof(Reactor), new PropertyMetadata(1.0));
    public static readonly DependencyProperty ProgressProperty = DependencyProperty.Register(
        nameof(Progress), typeof(double), typeof(Reactor),
        new FrameworkPropertyMetadata(-1.0, FrameworkPropertyMetadataOptions.AffectsRender));
    public static readonly DependencyProperty PowerProperty = DependencyProperty.Register(
        nameof(Power), typeof(double), typeof(Reactor),
        new FrameworkPropertyMetadata(1.0, FrameworkPropertyMetadataOptions.AffectsRender));

    public Color Color { get => (Color)GetValue(ColorProperty); set => SetValue(ColorProperty, value); }
    public double Speed { get => (double)GetValue(SpeedProperty); set => SetValue(SpeedProperty, value); }
    /// <summary>0..1 draws a progress arc (boot screen); negative hides it.</summary>
    public double Progress { get => (double)GetValue(ProgressProperty); set => SetValue(ProgressProperty, value); }
    public double Power { get => (double)GetValue(PowerProperty); set => SetValue(PowerProperty, value); }
    public static bool ReducedMotion { get; set; }

    private double _t;
    private TimeSpan _last;

    public Reactor()
    {
        Loaded += (_, _) => CompositionTarget.Rendering += Tick;
        Unloaded += (_, _) => CompositionTarget.Rendering -= Tick;
    }

    private void Tick(object? sender, EventArgs e)
    {
        var now = ((RenderingEventArgs)e).RenderingTime;
        if (_last != TimeSpan.Zero && !ReducedMotion) _t += (now - _last).TotalSeconds * Speed;
        _last = now;
        if (IsVisible) InvalidateVisual();
    }

    private Color A(double alpha)
    {
        var c = Color;
        return Color.FromArgb((byte)Math.Clamp(alpha * Power * 255, 0, 255), c.R, c.G, c.B);
    }

    private Pen P(double alpha, double width, PenLineCap cap = PenLineCap.Flat)
    {
        var p = new Pen(new SolidColorBrush(A(alpha)), width) { StartLineCap = cap, EndLineCap = cap };
        p.Freeze();
        return p;
    }

    private static Geometry Arc(Point c, double r, double startDeg, double sweepDeg)
    {
        double a0 = startDeg * Math.PI / 180, a1 = (startDeg + sweepDeg) * Math.PI / 180;
        var p0 = new Point(c.X + r * Math.Cos(a0), c.Y + r * Math.Sin(a0));
        var p1 = new Point(c.X + r * Math.Cos(a1), c.Y + r * Math.Sin(a1));
        var g = new StreamGeometry();
        using (var ctx = g.Open())
        {
            ctx.BeginFigure(p0, false, false);
            ctx.ArcTo(p1, new Size(r, r), 0, Math.Abs(sweepDeg) > 180, sweepDeg > 0 ? SweepDirection.Clockwise : SweepDirection.Counterclockwise, true, false);
        }
        g.Freeze();
        return g;
    }

    protected override void OnRender(DrawingContext dc)
    {
        double size = Math.Min(ActualWidth, ActualHeight);
        if (size <= 0) return;
        var c = new Point(ActualWidth / 2, ActualHeight / 2);
        double s = size / 2 / 170.0; // design radius 170
        double spin = _t;

        // halo
        var halo = new RadialGradientBrush();
        halo.GradientStops.Add(new GradientStop(A(0.42), 0));
        halo.GradientStops.Add(new GradientStop(A(0.12), 0.55));
        halo.GradientStops.Add(new GradientStop(Th.T(Color.FromArgb(0, Color.R, Color.G, Color.B)), 1));
        dc.DrawEllipse(halo, null, c, 170 * s, 170 * s);

        // outer tick ring
        for (int i = 0; i < 90; i++)
        {
            double a = (i * 4 + spin * 6) * Math.PI / 180;
            bool major = i % 5 == 0;
            double r1 = (major ? 148 : 152) * s, r2 = 160 * s;
            dc.DrawLine(P(major ? 0.7 : 0.3, Math.Max(1, 1.4 * s)),
                new Point(c.X + r1 * Math.Cos(a), c.Y + r1 * Math.Sin(a)),
                new Point(c.X + r2 * Math.Cos(a), c.Y + r2 * Math.Sin(a)));
        }
        // outer thin ring
        dc.DrawEllipse(null, P(0.35, Math.Max(0.8, 1 * s)), c, 140 * s, 140 * s);
        if (Progress >= 0)
            dc.DrawGeometry(null, P(1.0, Math.Max(1.5, 3 * s), PenLineCap.Round), Arc(c, 140 * s, -90, Math.Max(0.5, Progress * 359.9)));

        // segmented arcs, counter-rotating
        var seg = P(0.95, Math.Max(2, 7 * s));
        for (int k = 0; k < 3; k++)
            dc.DrawGeometry(null, seg, Arc(c, 124 * s, k * 120 - spin * 14, 70));
        var seg2 = P(0.5, Math.Max(1, 3 * s));
        for (int k = 0; k < 6; k++)
            dc.DrawGeometry(null, seg2, Arc(c, 110 * s, k * 60 + spin * 22, 34));

        // dashed ring
        var dash = new Pen(new SolidColorBrush(A(0.55)), Math.Max(0.8, 1.3 * s)) { DashStyle = new DashStyle(new double[] { 3, 4 }, 0) };
        dash.Freeze();
        dc.DrawEllipse(null, dash, c, 96 * s, 96 * s);

        // coils
        var coil = P(0.95, Math.Max(1, 1.8 * s));
        var coilFill = new SolidColorBrush(A(0.18));
        for (int i = 0; i < 10; i++)
        {
            double a = i * 36 + spin * 9;
            dc.PushTransform(new RotateTransform(a, c.X, c.Y));
            dc.DrawRoundedRectangle(coilFill, coil, new Rect(c.X + 64 * s, c.Y - 8 * s, 18 * s, 16 * s), 2.5 * s, 2.5 * s);
            dc.Pop();
        }

        // iris: radial spokes around the core
        var spoke = P(0.85, Math.Max(1, 2.2 * s));
        for (int i = 0; i < 48; i++)
        {
            double a = (i * 7.5 - spin * 4) * Math.PI / 180;
            double r1 = 40 * s, r2 = (i % 2 == 0 ? 56 : 51) * s;
            dc.DrawLine(spoke, new Point(c.X + r1 * Math.Cos(a), c.Y + r1 * Math.Sin(a)),
                new Point(c.X + r2 * Math.Cos(a), c.Y + r2 * Math.Sin(a)));
        }
        dc.DrawEllipse(null, P(0.9, Math.Max(1.5, 4 * s)), c, 132 * s, 132 * s);

        // core
        double pulse = ReducedMotion ? 1 : 0.86 + 0.14 * Math.Sin(_t * 2.4 / Math.Max(0.3, Speed));
        var core = new RadialGradientBrush();
        core.GradientStops.Add(new GradientStop(Color.FromArgb((byte)(255 * Power), 255, 255, 255), 0));
        core.GradientStops.Add(new GradientStop(Color.FromArgb((byte)(230 * Power * pulse), 170, 235, 255), 0.3));
        core.GradientStops.Add(new GradientStop(A(0.75 * pulse), 0.6));
        core.GradientStops.Add(new GradientStop(Th.T(Color.FromArgb(0, Color.R, Color.G, Color.B)), 1));
        dc.DrawEllipse(core, null, c, 54 * s, 54 * s);
        dc.DrawEllipse(null, P(0.95, Math.Max(1, 2 * s)), c, 34 * s, 34 * s);
        dc.DrawEllipse(null, P(0.5, Math.Max(0.8, 1 * s)), c, 44 * s, 44 * s);
    }
}
