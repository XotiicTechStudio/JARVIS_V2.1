using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using Jarvis.Desktop.Services;

namespace Jarvis.Desktop.Views;

/// <summary>
/// The floating JARVIS orb (ported from the user's earlier "JARVIS AI" orb): a glowing, pulsing
/// sphere with a rotating arc and a status line, always on top. Colour follows his state.
/// Click while he talks = interrupt him. Double-click = the reactor hub. Wheel = size.
/// Drag = move. Right-click = menu.
/// </summary>
public sealed class OrbWindow : Window
{
    private readonly OrbVisual _orb = new();
    private string _state = "idle";

    public OrbWindow()
    {
        WindowStyle = WindowStyle.None;
        AllowsTransparency = true;
        Background = Brushes.Transparent;
        ShowInTaskbar = false;
        Topmost = true;
        ResizeMode = ResizeMode.NoResize;
        Title = "J.A.R.V.I.S. orb";
        Content = _orb;
        ApplySize(PrefsStore.Int("pet_size", 150));
        var x = PrefsStore.Int("pet_x", -1);
        var y = PrefsStore.Int("pet_y", -1);
        var wa = SystemParameters.WorkArea;
        if (x < 0 || y < 0 || x > SystemParameters.VirtualScreenWidth - 40 || y > SystemParameters.VirtualScreenHeight - 40)
        {
            x = (int)(wa.Right - Width - 20);
            y = (int)(wa.Bottom - Height - 10);
        }
        Left = x;
        Top = y;
        SetState("idle");

        MouseLeftButtonDown += OnLeftDown;
        MouseRightButtonUp += (_, _) => ShowMenu();
        MouseWheel += (_, e) =>
        {
            var size = Math.Clamp(PrefsStore.Int("pet_size", 150) + (e.Delta > 0 ? 15 : -15), 90, 260);
            PrefsStore.Write("pet_size", size);
            var cx = Left + Width / 2;
            var cy = Top + Height / 2;
            ApplySize(size);
            Left = cx - Width / 2;
            Top = cy - Height / 2;
            SavePos();
        };
        App.Engine.EventReceived += OnEvent;
        Closed += (_, _) => App.Engine.EventReceived -= OnEvent;
    }

    private void ApplySize(int size)
    {
        _orb.Radius = size * 0.4;
        Width = size * 1.7;
        Height = size * 1.7 + 34;
    }

    private void SavePos()
    {
        PrefsStore.Write("pet_x", (int)Left);
        PrefsStore.Write("pet_y", (int)Top);
    }

    private async void OnLeftDown(object sender, MouseButtonEventArgs e)
    {
        if (e.ClickCount == 2) { Shell.ShowReactor(); return; }
        double l = Left, t = Top;
        try { DragMove(); } catch (InvalidOperationException) { }
        if (Math.Abs(Left - l) > 3 || Math.Abs(Top - t) > 3) { SavePos(); return; }
        // a click, not a drag
        if (_state is "speaking" or "thinking") await Interrupt();
        else _orb.Status = "Say \"Jarvis\" or double-click";
    }

    public async Task Interrupt()
    {
        try { await App.Engine.Call("voice.stop"); } catch (EngineException) { }
        _orb.Status = "Stopped";
    }

    private void ShowMenu()
    {
        var menu = new ContextMenu();
        void Add(string text, Action act) { var i = new MenuItem { Header = text }; i.Click += (_, _) => act(); menu.Items.Add(i); }
        Add("Stop talking", () => _ = Interrupt());
        Add("Open chat", () => Shell.Open("chat"));
        Add("Assistant", () => Shell.Open("assistant"));
        Add("Show reactor hub", Shell.ShowReactor);
        menu.Items.Add(new Separator());
        Add("Small", () => Resize(110));
        Add("Medium", () => Resize(150));
        Add("Large", () => Resize(210));
        menu.Items.Add(new Separator());
        Add("Hide orb (Settings or tray brings it back)", () => Shell.SetOrb(false));
        menu.IsOpen = true;
    }

    private void Resize(int size)
    {
        PrefsStore.Write("pet_size", size);
        ApplySize(size);
    }

    private void OnEvent(string name, JsonNode? data)
    {
        switch (name)
        {
            case "voice.state":
                SetState(data?["state"]?.ToString() ?? "idle", data?["error"]?.ToString());
                break;
            case "presence":
                var p = data?["state"]?.ToString();
                if (p is "thinking" or "working" or "delegating") { if (_state is "idle" or "listening" or "off") SetState("thinking"); }
                else if (_state == "thinking") SetState("listening");
                break;
            case "gamemode":
                _orb.Status = data?["active"]?.GetValue<bool>() == true ? "Game mode" : "Listening…";
                break;
        }
    }

    public void SetState(string state, string? error = null)
    {
        _state = state;
        (_orb.Core, _orb.Glow, _orb.Status, _orb.Energy) = state switch
        {
            "listening" or "idle" => (Color.FromRgb(0, 150, 255), Color.FromRgb(100, 200, 255), "Listening…", 0.35),
            "awake" => (Color.FromRgb(50, 255, 150), Color.FromRgb(100, 255, 200), "Yes, sir?", 0.8),
            "thinking" => (Color.FromRgb(0, 200, 255), Color.FromRgb(150, 230, 255), "Thinking…", 0.7),
            "speaking" => (Color.FromRgb(255, 100, 255), Color.FromRgb(255, 150, 255), "Speaking (click to stop)", 1.0),
            "error" => (Color.FromRgb(255, 50, 50), Color.FromRgb(255, 100, 100), "Mic problem" + (error is null ? "" : ": " + error), 0.4),
            "off" => (Color.FromRgb(150, 150, 150), Color.FromRgb(200, 200, 200), "Voice off", 0.2),
            _ => (Color.FromRgb(0, 150, 255), Color.FromRgb(100, 200, 255), "Online", 0.35),
        };
    }
}

/// <summary>Draws the orb every frame (about 30 fps).</summary>
public sealed class OrbVisual : FrameworkElement
{
    public double Radius = 60;
    public Color Core = Color.FromRgb(0, 150, 255);
    public Color Glow = Color.FromRgb(100, 200, 255);
    public string Status = "";
    public double Energy = 0.35;
    private double _phase, _rotation, _energy = 0.35, _last;
    private readonly Typeface _font = new(new FontFamily("Segoe UI"), FontStyles.Normal, FontWeights.Bold, FontStretches.Normal);

    public OrbVisual()
    {
        IsHitTestVisible = true;
        CompositionTarget.Rendering += OnFrame;
        Unloaded += (_, _) => CompositionTarget.Rendering -= OnFrame;
    }

    private void OnFrame(object? sender, EventArgs e)
    {
        var t = ((RenderingEventArgs)e).RenderingTime.TotalSeconds;
        if (t - _last < 0.03) return;
        var dt = Math.Min(0.1, t - _last);
        _last = t;
        _energy += (Energy - _energy) * Math.Min(1, dt * 4);
        _phase += dt * (1.6 + _energy * 5);
        _rotation += dt * (60 + _energy * 260);
        InvalidateVisual();
    }

    private static Color A(Color c, double a) => Color.FromArgb((byte)Math.Clamp(a, 0, 255), c.R, c.G, c.B);

    protected override void OnRender(DrawingContext dc)
    {
        var cx = ActualWidth / 2;
        var cy = (ActualHeight - 34) / 2;
        var talk = Energy >= 1 ? Math.Sin(_last * 14) * 0.5 + 0.5 : 0;
        var r = Radius * (1 + Math.Sin(_phase) * 0.08 * (0.6 + _energy) + talk * 0.05);
        var center = new Point(cx, cy);

        // a transparent-but-hittable disc so the whole orb is clickable
        dc.DrawEllipse(new SolidColorBrush(Color.FromArgb(1, 0, 0, 0)), null, center, Radius * 1.15, Radius * 1.15);

        // outer glow
        for (int i = 7; i >= 0; i--)
        {
            var gr = r + i * Radius * 0.12 + Math.Sin(_phase) * 4;
            var alpha = Math.Max(0, 70 - i * 9) * (0.6 + _energy * 0.6);
            var g = new RadialGradientBrush { GradientOrigin = new Point(0.5, 0.5) };
            g.GradientStops.Add(new GradientStop(A(Glow, alpha), 0));
            g.GradientStops.Add(new GradientStop(A(Glow, alpha / 3), 0.7));
            g.GradientStops.Add(new GradientStop(A(Glow, 0), 1));
            dc.DrawEllipse(g, null, center, gr, gr);
        }

        // main sphere, lit from the top-left
        var body = new RadialGradientBrush { GradientOrigin = new Point(0.35, 0.32), Center = new Point(0.4, 0.38), RadiusX = 0.75, RadiusY = 0.75 };
        body.GradientStops.Add(new GradientStop(Color.FromArgb(250, 255, 255, 255), 0));
        body.GradientStops.Add(new GradientStop(Core, 0.3));
        body.GradientStops.Add(new GradientStop(Color.FromRgb((byte)(Core.R / 2), (byte)(Core.G / 2), (byte)(Core.B / 2)), 0.7));
        body.GradientStops.Add(new GradientStop(Color.FromRgb((byte)(Core.R / 3), (byte)(Core.G / 3), (byte)(Core.B / 3)), 1));
        dc.DrawEllipse(body, new Pen(new SolidColorBrush(Color.FromArgb(150, 255, 255, 255)), 2.5), center, r, r);

        // inner rim light
        var rim = new RadialGradientBrush();
        rim.GradientStops.Add(new GradientStop(Color.FromArgb(0, 255, 255, 255), 0));
        rim.GradientStops.Add(new GradientStop(Color.FromArgb(0, 255, 255, 255), 0.8));
        rim.GradientStops.Add(new GradientStop(Color.FromArgb(100, 255, 255, 255), 1));
        dc.DrawEllipse(rim, null, center, r - 8, r - 8);

        // two rotating arcs
        DrawArc(dc, center, r + 6, _rotation, 120, new Pen(new SolidColorBrush(A(Glow, 210)), 4) { StartLineCap = PenLineCap.Round, EndLineCap = PenLineCap.Round });
        DrawArc(dc, center, r + 13, -_rotation * 0.7 + 180, 70, new Pen(new SolidColorBrush(A(Glow, 120)), 2) { StartLineCap = PenLineCap.Round, EndLineCap = PenLineCap.Round });

        // status line
        if (Status.Length > 0)
        {
            var ft = new FormattedText(Status, System.Globalization.CultureInfo.CurrentUICulture, FlowDirection.LeftToRight, _font, 12, Brushes.White, VisualTreeHelper.GetDpi(this).PixelsPerDip)
            { MaxTextWidth = Math.Max(40, ActualWidth - 8), TextAlignment = TextAlignment.Center, MaxLineCount = 1, Trimming = TextTrimming.CharacterEllipsis };
            var y = cy + Radius * 1.25 + 6;
            var bg = new Rect(cx - Math.Min(ft.Width, ActualWidth - 8) / 2 - 8, y - 2, Math.Min(ft.Width, ActualWidth - 8) + 16, ft.Height + 4);
            dc.DrawRoundedRectangle(new SolidColorBrush(Color.FromArgb(150, 2, 10, 24)), null, bg, 9, 9);
            dc.DrawText(ft, new Point(4, y));
        }
    }

    private static void DrawArc(DrawingContext dc, Point c, double r, double startDeg, double sweepDeg, Pen pen)
    {
        double a0 = startDeg * Math.PI / 180, a1 = (startDeg + sweepDeg) * Math.PI / 180;
        var p0 = new Point(c.X + r * Math.Cos(a0), c.Y + r * Math.Sin(a0));
        var p1 = new Point(c.X + r * Math.Cos(a1), c.Y + r * Math.Sin(a1));
        var fig = new PathFigure { StartPoint = p0, IsClosed = false };
        fig.Segments.Add(new ArcSegment(p1, new Size(r, r), 0, sweepDeg > 180, SweepDirection.Clockwise, true));
        var geo = new PathGeometry();
        geo.Figures.Add(fig);
        dc.DrawGeometry(null, pen, geo);
    }
}
