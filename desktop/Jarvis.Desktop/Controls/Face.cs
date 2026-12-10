using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Effects;
using System.Windows.Media.Imaging;
using System.Windows.Media.Media3D;

namespace Jarvis.Desktop.Controls;

/// <summary>
/// JARVIS's talking face: an original holographic wireframe head. Its jaw and mouth follow his
/// real voice loudness (Level), it blinks, sways, glances aside while thinking (Think) and lifts
/// its brows when woken (Flash). Same design as the web command center's avatar.js.
/// </summary>
public sealed class Face : FrameworkElement
{
    public Color Color { get; set; } = Color.FromRgb(0x45, 0xC8, 0xFF);
    public double Power { get; set; } = 1;
    /// <summary>0..1 his real voice loudness.</summary>
    public double Level { get; set; }
    /// <summary>0..1 thinking.</summary>
    public double Think { get; set; }
    /// <summary>0..1 just woken (fades out).</summary>
    public double Flash { get; set; }


    private const double Hinge = 0.345;
    private readonly Random _rnd = new(7); // same seed: the bloom copy blinks in step
    private double _t, _blinkAt = 2.5, _blink, _gazeX, _gazeY, _gazeTX, _gazeTY, _nextGaze = 1, _jaw;
    private TimeSpan _last;
    // per frame
    private double _cy, _sy, _cp, _sp, _s, _cx0, _cy00, _jawOpen;
    private bool _rigid;

    public Face()
    {
        _model = new GeometryModel3D { Geometry = _mesh };
        var scene = new Model3DGroup();
        scene.Children.Add(new AmbientLight(Color.FromRgb(128, 128, 128)));
        scene.Children.Add(new DirectionalLight(Color.FromRgb(128, 128, 128), new Vector3D(0, 0, -1)));
        scene.Children.Add(_model);
        _vp.Camera = _cam;
        _vp.Children.Add(new ModelVisual3D { Content = scene });
        _vp.OpacityMask = Scanlines; // hologram scanlines, only over the picture
        AddVisualChild(_vp);
        AddVisualChild(_overlay);
        Loaded += (_, _) => CompositionTarget.Rendering += Tick;
        Unloaded += (_, _) => CompositionTarget.Rendering -= Tick;
    }

    private void Tick(object? sender, EventArgs e)
    {
        var now = ((RenderingEventArgs)e).RenderingTime;
        var dt = _last == TimeSpan.Zero ? 0 : Math.Min(0.1, (now - _last).TotalSeconds);
        _last = now;
        if (!IsVisible) return;
        if (!Reactor.ReducedMotion) Live(dt);
        InvalidateVisual();
    }

    private void Live(double dt)
    {
        _t += dt;
        _blinkAt -= dt;
        if (_blinkAt <= 0) { _blink = 1; _blinkAt = 2.2 + _rnd.NextDouble() * 4; }
        _blink = Math.Max(0, _blink - dt * 7);
        _nextGaze -= dt;
        if (_nextGaze <= 0)
        {
            bool thinking = Think > 0.5;
            _nextGaze = thinking ? 0.7 + _rnd.NextDouble() : 1.5 + _rnd.NextDouble() * 3;
            _gazeTX = thinking ? (_rnd.NextDouble() < 0.5 ? -1 : 1) * (0.5 + _rnd.NextDouble() * 0.4) : (_rnd.NextDouble() - 0.5) * 0.6;
            _gazeTY = thinking ? -0.4 - _rnd.NextDouble() * 0.3 : (_rnd.NextDouble() - 0.5) * 0.3;
        }
        _gazeX += (_gazeTX - _gazeX) * Math.Min(1, dt * 10);
        _gazeY += (_gazeTY - _gazeY) * Math.Min(1, dt * 10);
        _jaw += (Level - _jaw) * Math.Min(1, dt * 18);
        if (_photo is not null)
            _pose = _motion.Update(dt, _t, Think, Flash, _jaw, Flash > 0.05 || Level > 0.05, PointerDirection());
    }

    // head surface: y -1 (crown) .. 1 (chin)
    private static double HeadWidth(double y)
    {
        var round = Math.Sqrt(Math.Max(0, 1 - y * y));
        var jaw = y > 0 ? 1 - 0.26 * Math.Pow(y, 2.2) : 1 - 0.06 * y * y;
        return 0.72 * Math.Pow(round, 0.8) * jaw;
    }

    private static double SurfaceZ(double x, double y)
    {
        var w = Math.Max(HeadWidth(y), 1e-6);
        var k = Math.Min(1, Math.Abs(x) / w);
        var z = w * 0.92 * Math.Sqrt(1 - k * k);
        z += 0.05 * Math.Exp(-Math.Pow(y + 0.18, 2) / 0.004) * Math.Exp(-x * x / 0.12);
        z += 0.13 * Math.Exp(-Math.Pow(y - 0.12, 2) / 0.02) * Math.Exp(-x * x / 0.006);
        z += 0.05 * Math.Exp(-Math.Pow(y - 0.78, 2) / 0.01) * Math.Exp(-x * x / 0.05);
        return z;
    }

    private (Point P, double Z) Project(double x, double y, double z)
    {
        if (y > Hinge && !_rigid)
        {
            var k = Math.Min(1, (y - Hinge) / 0.035);
            var e = k * k * (3 - 2 * k);
            y += _jawOpen * 0.15 * e;
            z -= _jawOpen * 0.03 * e;
        }
        double x1 = x * _cy + z * _sy, z1 = -x * _sy + z * _cy;
        double y2 = y * _cp - z1 * _sp, z2 = y * _sp + z1 * _cp;
        var f = 3.2 / (3.2 - z2);
        return (new Point(_cx0 + x1 * f * _s, _cy00 + y2 * f * _s), z2);
    }

    private Color A(double alpha, double light = 0)
    {
        var c = Color;
        byte L(byte v) => (byte)Math.Clamp(v + (255 - v) * light * 0.7, 0, 255);
        return Color.FromArgb((byte)Math.Clamp(alpha * Power * 255, 0, 255), L(c.R), L(c.G), L(c.B));
    }

    private Pen P(double alpha, double width, double light = 0)
    {
        var p = new Pen(new SolidColorBrush(A(alpha, light)), width) { LineJoin = PenLineJoin.Round };
        p.Freeze();
        return p;
    }

    private void Poly(DrawingContext dc, IList<Point> pts, Pen? pen, Brush? fill = null, bool closed = false)
    {
        if (pts.Count < 2) return;
        var g = new StreamGeometry();
        using (var ctx = g.Open())
        {
            ctx.BeginFigure(pts[0], fill is not null, closed);
            ctx.PolyLineTo(pts.Skip(1).ToList(), true, true);
        }
        g.Freeze();
        dc.DrawGeometry(fill, pen, g);
    }

    private void SurfaceLine(DrawingContext dc, (double X, double Y)[] pts, Pen pen) =>
        Poly(dc, pts.Select(q => Project(q.X, q.Y, SurfaceZ(q.X, q.Y) + 0.012).P).ToList(), pen);

    protected override void OnRender(DrawingContext dc)
    {
        double size = Math.Min(ActualWidth, ActualHeight);
        if (size <= 0) return;
        if (Photo is not null) { RenderPhoto(dc, size, Photo); return; }
        double lv = Level, think = Think;
        _jawOpen = Math.Min(1, _jaw * 1.4);
        double yaw = 0.22 * Math.Sin(_t * 0.37) + 0.12 * _gazeX + 0.05 * Math.Sin(_t * 1.3) * think;
        double pitch = 0.06 * Math.Sin(_t * 0.29) - 0.05 * _jaw + 0.04 * _gazeY;
        _cy = Math.Cos(yaw); _sy = Math.Sin(yaw); _cp = Math.Cos(pitch); _sp = Math.Sin(pitch);
        _s = size * 0.36; _cx0 = ActualWidth / 2; _cy00 = ActualHeight / 2 - size * 0.04;
        _rigid = false;

        // contour rings with a bright scan band sweeping down
        double scan = (_t * 0.55 % 1.6) * 2 - 1.3;
        const int lat = 24;
        for (int i = 1; i < lat; i++)
        {
            double y = -1 + 2.0 * i / lat, w = HeadWidth(y);
            if (w < 0.02) continue;
            double band = Math.Exp(-Math.Pow(y - scan, 2) / 0.012);
            var front = new List<Point>();
            var back = new List<Point>();
            for (int j = 0; j <= 48; j++)
            {
                double u = j / 48.0 * Math.PI * 2, x = w * Math.Cos(u);
                bool isFront = Math.Sin(u) >= 0;
                var (p, _) = Project(x, y, isFront ? SurfaceZ(x, y) : -SurfaceZ(x, y) * 0.95);
                (isFront ? front : back).Add(p);
            }
            Poly(dc, back, P(0.08, 0.6));
            Poly(dc, front, P(0.45 + band * 0.55, 1.1, band * 0.5));
        }
        for (int j = 0; j < 24; j++)
        {
            double u = j / 24.0 * Math.PI * 2;
            if (Math.Sin(u) < 0.05) continue;
            var pts = new List<Point>();
            for (int i = 1; i < 32; i++)
            {
                double y = -0.98 + 1.96 * i / 32, x = HeadWidth(y) * Math.Cos(u);
                pts.Add(Project(x, y, SurfaceZ(x, y)).P);
            }
            Poly(dc, pts, P(0.16, 0.7));
        }

        // nose
        var nose = P(0.7, 1.3);
        SurfaceLine(dc, new[] { (0.0, -0.08), (0.008, 0.02), (0.02, 0.12), (0.03, 0.17) }, nose);
        SurfaceLine(dc, new[] { (-0.08, 0.18), (-0.04, 0.2), (0.0, 0.205), (0.04, 0.2), (0.08, 0.18) }, P(0.6, 1.2));

        // neck (does not move with the jaw)
        _rigid = true;
        for (int i = 0; i <= 4; i++)
        {
            double y = 0.86 + i * 0.09, w = 0.27 + i * 0.012;
            var pts = new List<Point>();
            for (int j = 0; j <= 24; j++)
            {
                double u = j / 24.0 * Math.PI, x = w * Math.Cos(u);
                pts.Add(Project(x, y, w * 0.9 * Math.Sin(u) - 0.08).P);
            }
            Poly(dc, pts, P(0.5 - i * 0.08, 1));
        }
        _rigid = false;

        // eyes, irises, brows
        double open = _blink > 0 ? (_blink > 0.5 ? (1 - _blink) * 2 : _blink * 2) : 1;
        double lid = Math.Max(0.08, open) * (Flash > 0.3 ? 1.25 : 1);
        foreach (var side in new[] { -1.0, 1.0 })
        {
            double ex = side * 0.27, ey = -0.06, ew = 0.13, eh = 0.055 * lid;
            var ring = new List<Point>();
            for (int k = 0; k <= 20; k++)
            {
                double a = k / 20.0 * Math.PI * 2, sa = Math.Sin(a);
                double x = ex + ew * Math.Cos(a), y = ey + eh * sa * (sa < 0 ? 1.1 : 0.8);
                ring.Add(Project(x, y, SurfaceZ(x, y) + 0.01).P);
            }
            var fill = new SolidColorBrush(A(0.25 + 0.3 * Flash)); fill.Freeze();
            Poly(dc, ring, P(0.95, 1.4, 0.2), fill, closed: true);
            if (lid > 0.3)
            {
                double ix = ex + _gazeX * 0.05, iy = ey + _gazeY * 0.025;
                var p = Project(ix, iy, SurfaceZ(ix, iy) + 0.02).P;
                double r = _s * 0.05;
                var glow = new RadialGradientBrush();
                glow.GradientStops.Add(new GradientStop(Color.FromArgb(255, 255, 240, 240), 0));
                glow.GradientStops.Add(new GradientStop(A(0.95, 0.4), 0.35));
                glow.GradientStops.Add(new GradientStop(A(0), 1));
                glow.Freeze();
                dc.DrawEllipse(glow, null, p, r * 2.2, r * 2.2);
            }
            double lift = 0.03 * Flash + 0.025 * lv;
            var brow = new (double, double)[11];
            for (int k = 0; k <= 10; k++)
                brow[k] = (ex - 0.15 + 0.3 * k / 10, ey - 0.11 - lift - 0.03 * Math.Sin(k / 10.0 * Math.PI));
            SurfaceLine(dc, brow, P(0.8, 1.8));
        }

        // mouth: the lower lip rides the jaw, so it opens with his voice
        double mw = 0.19 + 0.03 * lv, my = 0.33, gap = 0.03;
        var upper = new List<Point>();
        var lower = new List<Point>();
        for (int k = 0; k <= 14; k++)
        {
            double f = k / 14.0, x = -mw + 2 * mw * f, bow = Math.Sin(f * Math.PI);
            double yu = my - 0.012 * bow, yl = my + gap * bow * (0.6 + 0.4 * bow);
            upper.Add(Project(x, yu, SurfaceZ(x, yu) + 0.01).P);
            lower.Add(Project(x, yl, SurfaceZ(x, Math.Min(yl, 0.95)) + 0.01).P);
        }
        lower.Reverse();
        var mouthFill = new SolidColorBrush(A(0.18 + _jawOpen * 0.5, 0.15)); mouthFill.Freeze();
        Poly(dc, upper.Concat(lower).ToList(), P(0.95, 1.6, 0.15), mouthFill, closed: true);

        DrawThinking(dc, think);
    }

    private static Color Blue(double a, double light = 0) =>
        Color.FromArgb((byte)Math.Clamp(a * 255, 0, 255), (byte)(60 + 175 * light), (byte)(180 + 70 * light), 255);

    // ------------------------------------------------------------ moving picture face
    // The picture is laid over a 3D head shape (HeadMesh) and drawn with WPF 3D, so he turns his
    // head, nods and tilts. Under it (this element's own drawing) is the open mouth that shows
    // through the cut along the lips; over it (_overlay) are the eye and chest lights.

    private PhotoFace? _photo;
    /// <summary>The user's own face picture (from `python -m jarvis.avatar`); null = wireframe.</summary>
    public PhotoFace? Photo
    {
        get => _photo;
        set
        {
            _photo = value;
            _vp.Visibility = value is null ? Visibility.Collapsed : Visibility.Visible;
            if (value is null) using (_overlay.RenderOpen()) { }
        }
    }

    /// <summary>A fixed head pose (for snapshots); null = he looks around by himself.</summary>
    public HeadPose? Hold { get; set; }

    private readonly Viewport3D _vp = new() { IsHitTestVisible = false, Visibility = Visibility.Collapsed };
    private readonly MeshGeometry3D _mesh = new();
    private readonly GeometryModel3D _model;
    private readonly OrthographicCamera _cam = new()
    {
        LookDirection = new Vector3D(0, 0, -1), UpDirection = new Vector3D(0, 1, 0),
        NearPlaneDistance = 0, FarPlaneDistance = 4000,
    };
    private readonly DrawingVisual _overlay = new();
    private readonly HeadMotion _motion = new(11);
    private HeadMesh? _head;
    private PhotoFace? _headFor;
    private (double X, double Y, double Z, double Shade)[] _pts = Array.Empty<(double, double, double, double)>();
    private HeadPose _pose;
    private Point _cursor;
    private bool _cursorKnown;
    private double _cursorAt = -99;

    private static readonly Brush Scanlines = MakeScanlines();

    private static Brush MakeScanlines()
    {
        var b = new LinearGradientBrush
        {
            MappingMode = BrushMappingMode.Absolute, StartPoint = new Point(0, 0), EndPoint = new Point(0, 3),
            SpreadMethod = GradientSpreadMethod.Repeat,
        };
        b.GradientStops.Add(new GradientStop(Colors.Black, 0));
        b.GradientStops.Add(new GradientStop(Colors.Black, 0.666));
        b.GradientStops.Add(new GradientStop(Color.FromArgb(214, 0, 0, 0), 0.667));
        b.GradientStops.Add(new GradientStop(Color.FromArgb(214, 0, 0, 0), 1));
        b.Freeze();
        return b;
    }

    protected override int VisualChildrenCount => 2;
    protected override Visual GetVisualChild(int index) => index == 0 ? _vp : _overlay;

    protected override Size MeasureOverride(Size availableSize)
    {
        _vp.Measure(availableSize);
        return base.MeasureOverride(availableSize);
    }

    protected override Size ArrangeOverride(Size finalSize)
    {
        _vp.Arrange(new Rect(finalSize));
        return finalSize;
    }

    [System.Runtime.InteropServices.DllImport("user32.dll")]
    private static extern bool GetCursorPos(out CursorPoint p);
    private struct CursorPoint { public int X, Y; }

    /// <summary>Which way the mouse pointer is from his face (-1..1), only while it moves.</summary>
    private Vector? PointerDirection()
    {
        try
        {
            if (!GetCursorPos(out var c) || PresentationSource.FromVisual(this) is null) return null;
            var now = new Point(c.X, c.Y);
            if (!_cursorKnown) { _cursor = now; _cursorKnown = true; }
            if ((now - _cursor).Length > 3) { _cursor = now; _cursorAt = _t; }
            if (_t - _cursorAt > 3.5) return null;
            var me = PointToScreen(new Point(ActualWidth / 2, ActualHeight * 0.38));
            double dpi = VisualTreeHelper.GetDpi(this).DpiScaleX;
            double sw = Math.Max(500, SystemParameters.PrimaryScreenWidth * 0.45 * dpi);
            double sh = Math.Max(400, SystemParameters.PrimaryScreenHeight * 0.5 * dpi);
            return new Vector((now.X - me.X) / sw, (now.Y - me.Y) / sh);
        }
        catch (InvalidOperationException)
        {
            return null; // not on screen yet
        }
    }

    private void BuildMesh(PhotoFace f)
    {
        _head = new HeadMesh(f);
        _headFor = f;
        _pts = new (double, double, double, double)[_head.Count];
        var tc = new PointCollection(_head.Uv); tc.Freeze();
        var ti = new Int32Collection(_head.Triangles); ti.Freeze();
        _mesh.TextureCoordinates = tc;
        _mesh.TriangleIndices = ti;
        var brush = new ImageBrush(f.Image) { ViewportUnits = BrushMappingMode.Absolute, Viewport = new Rect(0, 0, 1, 1) };
        brush.Freeze();
        _model.Material = new DiffuseMaterial(brush);
    }

    private void RenderPhoto(DrawingContext dc, double size, PhotoFace f)
    {
        if (!ReferenceEquals(_headFor, f)) BuildMesh(f);
        var head = _head!;
        var pose = Hold ?? _pose;
        double lv = Level;
        double breath = 1 + 0.008 * Math.Sin(_t * 1.3);
        double h = size * 0.98 * breath, w = h * f.Aspect;
        double x0 = (ActualWidth - w) / 2, y0 = (ActualHeight - h) / 2 + 1.5 * Math.Sin(_t * 1.3);
        Point S(double x, double y) => new(x0 + x * h, y0 + y * h);
        double power = Math.Min(1, Power * (0.9 + 0.1 * Math.Sin(_t * 1.3)) + 0.2 * lv);
        double drop = _jaw * 0.032;

        // the turned head
        head.Deform(pose, drop, _pts);
        var pos = new Point3DCollection(_pts.Length);
        var nor = new Vector3DCollection(_pts.Length);
        foreach (var p in _pts)
        {
            pos.Add(new Point3D(x0 + p.X * h, -(y0 + p.Y * h), p.Z * h));
            double s = Math.Min(1, p.Shade);
            nor.Add(new Vector3D(Math.Sqrt(1 - s * s), 0, s)); // lit by how much it faces you
        }
        pos.Freeze(); nor.Freeze();
        _mesh.Positions = pos;
        _mesh.Normals = nor;
        _cam.Position = new Point3D(ActualWidth / 2, -ActualHeight / 2, 2000);
        _cam.Width = ActualWidth;
        _vp.Opacity = power;

        // the open mouth (under the picture, seen through the cut along the lips)
        if (drop > 0.0012)
        {
            var lip = head.UpperLip.Select(k => S(_pts[k].X, _pts[k].Y))
                .Concat(head.LowerLip.Reverse().Select(k => S(_pts[k].X, _pts[k].Y))).ToList();
            var g = new StreamGeometry();
            using (var ctx = g.Open())
            {
                ctx.BeginFigure(lip[0], true, true);
                ctx.PolyLineTo(lip.Skip(1).ToList(), true, true);
            }
            g.Freeze();
            var dark = new SolidColorBrush(Color.FromArgb(245, 2, 6, 14)); dark.Freeze();
            dc.DrawGeometry(dark, null, g);
            dc.PushClip(g);
            var mid = lip[head.UpperLip.Length / 2];
            var inner = new RadialGradientBrush();
            inner.GradientStops.Add(new GradientStop(Blue(0.4 * _jaw), 0));
            inner.GradientStops.Add(new GradientStop(Blue(0), 1));
            inner.Freeze();
            dc.DrawEllipse(inner, null, new Point(mid.X, mid.Y + drop * h * 0.5), head.MouthW * h * 0.5, head.MouthW * h * 0.5);
            dc.Pop();
        }

        using var o = _overlay.RenderOpen();
        o.PushOpacity(Math.Max(0.4, power));

        // eyes: lids when blinking, glow with his voice; the bright core moves where he looks
        double lid = _blink > 0 ? Math.Abs(_blink * 2 - 1) : 1;
        double eyeW = w * 0.055;
        foreach (var e in f.Eyes)
        {
            var (ex, ey) = head.Feature(pose, e.X * f.Aspect, e.Y);
            var c = S(ex, ey);
            if (lid < 0.95)
            {
                var lidBrush = new SolidColorBrush(Color.FromArgb(235, 8, 22, 44)); lidBrush.Freeze();
                o.PushTransform(new RotateTransform(-pose.Roll * 180 / Math.PI, c.X, c.Y));
                o.DrawEllipse(lidBrush, null, c, eyeW, eyeW * 0.42 * (1 - lid) + 0.4);
                o.Pop();
            }
            double a = Math.Min(1, (0.3 + 0.45 * lv + 0.6 * Flash + 0.12 * Math.Sin(_t * 2.1)) * lid);
            var glow = new RadialGradientBrush();
            glow.GradientStops.Add(new GradientStop(Blue(a * 0.8, 0.6), 0));
            glow.GradientStops.Add(new GradientStop(Blue(a * 0.5), 0.3));
            glow.GradientStops.Add(new GradientStop(Blue(0), 1));
            glow.Freeze();
            o.DrawEllipse(glow, null, c, eyeW * 1.8, eyeW * 1.8);
            if (lid > 0.4)
            {
                var pc = new Point(c.X + pose.EyeX * eyeW * 0.45, c.Y + pose.EyeY * eyeW * 0.18);
                var core = new RadialGradientBrush();
                core.GradientStops.Add(new GradientStop(Blue(Math.Min(1, a * 1.1), 1), 0));
                core.GradientStops.Add(new GradientStop(Blue(0, 0.5), 1));
                core.Freeze();
                o.DrawEllipse(core, null, pc, eyeW * 0.5, eyeW * 0.5);
            }
        }

        // chest light pulses with his voice
        if (f.Chest is Point cp)
        {
            var (px, py) = head.Feature(pose, cp.X * f.Aspect, cp.Y, 0);
            var c = S(px, py);
            double r = f.ChestR * w;
            double a = Math.Min(1, (0.45 + 0.55 * lv + 0.4 * Flash) * (0.85 + 0.15 * Math.Sin(_t * 2.4)));
            var glow = new RadialGradientBrush();
            glow.GradientStops.Add(new GradientStop(Blue(a, 1), 0));
            glow.GradientStops.Add(new GradientStop(Blue(a * 0.55), 0.35));
            glow.GradientStops.Add(new GradientStop(Blue(0), 1));
            glow.Freeze();
            o.DrawEllipse(glow, null, c, r * 2.6, r * 2.6);
        }

        // a soft band of light sweeping down the hologram
        double band = y0 + ((_t * 0.18) % 1.3) * h - h * 0.15;
        var bandBrush = new LinearGradientBrush { StartPoint = new Point(0, 0), EndPoint = new Point(0, 1) };
        bandBrush.GradientStops.Add(new GradientStop(Blue(0), 0));
        bandBrush.GradientStops.Add(new GradientStop(Blue(0.1 + 0.08 * lv), 0.5));
        bandBrush.GradientStops.Add(new GradientStop(Blue(0), 1));
        bandBrush.Freeze();
        var soft = new RadialGradientBrush { RadiusX = 0.5, RadiusY = 0.5 };
        soft.GradientStops.Add(new GradientStop(Colors.Black, 0.6));
        soft.GradientStops.Add(new GradientStop(Colors.Transparent, 1));
        soft.Freeze();
        var pictureRect = new Rect(x0, y0, w, h);
        o.PushOpacityMask(soft);
        o.DrawRectangle(Brushes.Transparent, null, pictureRect); // sets the mask's bounds
        o.DrawRectangle(bandBrush, null, new Rect(x0, band - h * 0.05, w, h * 0.1));
        o.Pop();

        // thinking: a ring of light circling the head (it turns with him)
        if (Think > 0.02)
        {
            var hd = head.Head;
            var (tx, ty) = head.Feature(pose, hd.Cx, hd.Cy - hd.Ry * 0.55, 0);
            var c = S(tx, ty);
            double a0 = _t * 2.2, rx = hd.Rx * h * 1.5, ry = hd.Rx * h * 0.25;
            var pts = new List<Point>();
            for (int k = 0; k <= 16; k++)
            {
                double a = a0 + 1.5 * k / 16;
                pts.Add(new Point(c.X + rx * Math.Cos(a), c.Y + ry * Math.Sin(a)));
            }
            var pen = new Pen(new SolidColorBrush(Blue(0.7 * Think)), 2.5); pen.Freeze();
            o.PushTransform(new RotateTransform(-pose.Roll * 180 / Math.PI, c.X, c.Y));
            Poly(o, pts, pen);
            o.Pop();
        }
        o.Pop();
    }

    private void DrawThinking(DrawingContext dc, double think)
    {
        // thinking: a slow arc circling the head
        if (think > 0.02)
        {
            var c = new Point(_cx0, _cy00 - _s * 0.1);
            double a0 = _t * 2.4;
            var pts = new List<Point>();
            for (int k = 0; k <= 16; k++)
            {
                double a = a0 + 1.4 * k / 16;
                pts.Add(new Point(c.X + _s * 1.05 * Math.Cos(a), c.Y + _s * 0.22 * Math.Sin(a)));
            }
            Poly(dc, pts, P(think * 0.6, 2));
        }
    }
}

/// <summary>A prepared face picture and where its eyes, mouth and chest light are (0..1).</summary>
public sealed record PhotoFace(BitmapSource Image, Point[] Eyes, Point Mouth, double MouthW,
                               Point? Chest, double ChestR, double Aspect);

/// <summary>The face with bloom: a blurred copy behind the sharp one (like GlowReactor).</summary>
public sealed class GlowFace : Grid
{
    public Face Bloom { get; } = new() { Effect = new BlurEffect { Radius = 12, RenderingBias = RenderingBias.Performance }, Opacity = 0.9 };
    public Face Core { get; } = new();

    public GlowFace()
    {
        Children.Add(Bloom);
        Children.Add(Core);
        IsHitTestVisible = false;
    }

    public Color Color { set { Bloom.Color = value; Core.Color = value; } }
    public double Power { set { Bloom.Power = value; Core.Power = value; } }
    public double Level { set { Bloom.Level = value; Core.Level = value; } }
    public double Think { set { Bloom.Think = value; Core.Think = value; } }
    public double Flash { set { Bloom.Flash = value; Core.Flash = value; } }
    public HeadPose? Hold { set { Bloom.Hold = value; Core.Hold = value; } }
    public PhotoFace? Photo
    {
        set
        {
            Bloom.Photo = value; Core.Photo = value;
            Bloom.Opacity = value is null ? 0.9 : 0.45; // a picture needs only a soft glow
        }
    }
}
