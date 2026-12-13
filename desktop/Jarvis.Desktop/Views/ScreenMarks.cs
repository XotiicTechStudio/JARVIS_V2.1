using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Interop;
using System.Windows.Media;
using System.Windows.Media.Animation;
using System.Windows.Shapes;
using System.Windows.Threading;
using Jarvis.Desktop.Services;

namespace Jarvis.Desktop.Views;

/// <summary>JARVIS pointing on the real screen (the engine's screen.mark / screen.clear events).
/// Each mark is its own small window placed in physical screen pixels (the engine reads controls
/// with UI Automation in those), so it lands exactly on any monitor at any scaling. The windows
/// never take the mouse or focus: clicks go through to the app underneath. A mark with the same
/// id moves (it follows its control); each one closes after its time or on screen.clear.</summary>
public static class ScreenMarks
{
    private const int Pad = 46;       // room round the target for the ring and arrow, in pixels
    private const int LabelRoom = 46; // under it, for the label
    private static readonly Dictionary<string, MarkWindow> Open = new();
    private static readonly Color Crimson = Color.FromRgb(0xff, 0x3b, 0x5c);

    public static void OnEvent(string name, JsonNode? data)
    {
        if (name == "screen.clear")
        {
            var id = data?["id"]?.ToString() ?? "";
            foreach (var k in new List<string>(Open.Keys))
                if (id.Length == 0 || k == id) Close(k);
            return;
        }
        if (name != "screen.mark" || data is null) return;
        try
        {
            var m = new Mark(
                data["id"]?.ToString() ?? Guid.NewGuid().ToString("N"),
                data["x"]!.GetValue<int>(), data["y"]!.GetValue<int>(),
                Math.Max(4, data["w"]!.GetValue<int>()), Math.Max(4, data["h"]!.GetValue<int>()),
                data["label"]?.ToString() ?? "", data["shape"]?.ToString() ?? "ring",
                Math.Clamp(data["secs"]?.GetValue<int>() ?? 12, 1, 120),
                data["step"]?.GetValue<int>() ?? 0, data["steps"]?.GetValue<int>() ?? 0);
            Show(m);
        }
        catch (Exception) { /* a bad mark is skipped, never crashes the app */ }
    }

    public sealed record Mark(string Id, int X, int Y, int W, int H, string Label, string Shape,
                              int Secs, int Step, int Steps);

    /// <summary>--snapshot: each shape drawn on a dark backdrop round a stand-in button, as it
    /// would look on screen (animations at their end state).</summary>
    public static async System.Threading.Tasks.Task SnapshotScene(Action<FrameworkElement, string> save)
    {
        if (Snapshot.Folder is null) return;
        var row = new StackPanel { Orientation = Orientation.Horizontal,
                                   Background = new SolidColorBrush(Color.FromRgb(0x20, 0x22, 0x28)) };
        foreach (var (shape, label, step) in new[] { ("ring", "Click Save", 0), ("arrow", "Settings", 0), ("box", "Open File", 2) })
        {
            var m = new Mark("snap", Pad, Pad, 90, 30, label, shape, 10, step, step > 0 ? 3 : 0);
            var cell = new Grid { Width = 90 + Pad * 2 + 30, Height = 30 + Pad * 2 + LabelRoom };
            var button = new Border { Width = 90, Height = 30, Background = new SolidColorBrush(Color.FromRgb(0x3a, 0x3d, 0x45)),
                                      CornerRadius = new CornerRadius(4), HorizontalAlignment = HorizontalAlignment.Left,
                                      VerticalAlignment = VerticalAlignment.Top, Margin = new Thickness(Pad, Pad, 0, 0),
                                      Child = new TextBlock { Text = label, Foreground = Brushes.White, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center } };
            cell.Children.Add(button);
            cell.Children.Add(MarkWindow.Build(m, 1.0, animate: false));
            row.Children.Add(cell);
        }
        var host = new Window { Content = row, SizeToContent = SizeToContent.WidthAndHeight, WindowStyle = WindowStyle.None,
                                ShowInTaskbar = false, ShowActivated = false, Left = -30000 };
        host.Show();
        await System.Threading.Tasks.Task.Delay(300);
        host.UpdateLayout();
        save(row, "screen-marks");
        host.Close();
    }

    private static void Show(Mark m)
    {
        if (Open.TryGetValue(m.Id, out var old)) { old.Place(m); return; }
        var w = new MarkWindow(m);
        Open[m.Id] = w;
        w.Closed += (_, _) => Open.Remove(m.Id);
        w.Show();
        w.Place(m);
    }

    private static void Close(string id)
    {
        if (Open.TryGetValue(id, out var w)) w.FadeOut();
    }

    private sealed class MarkWindow : Window
    {
        private readonly Canvas _canvas = new();
        private readonly DispatcherTimer _timer = new();
        private Mark _m;

        public MarkWindow(Mark m)
        {
            _m = m;
            Title = "JARVIS mark";
            WindowStyle = WindowStyle.None; AllowsTransparency = true;
            Background = Brushes.Transparent; Topmost = true; ShowInTaskbar = false;
            ShowActivated = false; ResizeMode = ResizeMode.NoResize; Focusable = false;
            IsHitTestVisible = false;
            Content = _canvas;
            SourceInitialized += (_, _) => ClickThrough();
            _timer.Tick += (_, _) => FadeOut();
        }

        private void ClickThrough()
        {
            var h = new WindowInteropHelper(this).Handle;
            const int GWL_EXSTYLE = -20;
            const long WS_EX_TRANSPARENT = 0x20, WS_EX_LAYERED = 0x80000, WS_EX_TOOLWINDOW = 0x80,
                       WS_EX_NOACTIVATE = 0x08000000;
            long ex = GetWindowLongPtr(h, GWL_EXSTYLE).ToInt64();
            SetWindowLongPtr(h, GWL_EXSTYLE, new IntPtr(ex | WS_EX_TRANSPARENT | WS_EX_LAYERED
                                                        | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE));
        }

        /// <summary>Put the window round the target in real pixels, then draw in this monitor's
        /// scale (DIPs = pixels / scale).</summary>
        public void Place(Mark m)
        {
            _m = m;
            int px = m.X - Pad, py = m.Y - Pad, pw = m.W + Pad * 2, ph = m.H + Pad * 2 + LabelRoom;
            double scale = MonitorScale(m.X + m.W / 2, m.Y + m.H / 2);
            Width = pw / scale; Height = ph / scale;
            var h = new WindowInteropHelper(this).Handle;
            const uint SWP_NOACTIVATE = 0x10, SWP_SHOWWINDOW = 0x40;
            SetWindowPos(h, new IntPtr(-1), px, py, pw, ph, SWP_NOACTIVATE | SWP_SHOWWINDOW);
            _canvas.Children.Clear();
            _canvas.Children.Add(Build(m, scale, animate: true));
            _timer.Stop();
            _timer.Interval = TimeSpan.FromSeconds(m.Secs);
            _timer.Start();
        }

        internal static Canvas Build(Mark m, double scale, bool animate)
        {
            var _canvas = new Canvas();
            double pad = Pad / scale, w = m.W / scale, h = m.H / scale;
            var ink = new SolidColorBrush(Crimson);
            var glow = new System.Windows.Media.Effects.DropShadowEffect
                { Color = Crimson, BlurRadius = 14, ShadowDepth = 0, Opacity = 0.9 };
            Shape outline;
            if (m.Shape == "box")
                outline = new Rectangle { Width = w + 12, Height = h + 12, RadiusX = 6, RadiusY = 6 };
            else
                outline = new Ellipse { Width = w * 1.25 + 22, Height = h * 1.35 + 22 };
            outline.Stroke = ink; outline.StrokeThickness = 3.2; outline.Effect = glow;
            outline.StrokeDashArray = new DoubleCollection { 200, 200 };
            Canvas.SetLeft(outline, pad + w / 2 - outline.Width / 2);
            Canvas.SetTop(outline, pad + h / 2 - outline.Height / 2);
            _canvas.Children.Add(outline);
            // drawn on like a pen stroke, then it breathes so the eye finds it
            var draw = new DoubleAnimation(200, 0, TimeSpan.FromMilliseconds(520))
                { EasingFunction = new CubicEase { EasingMode = EasingMode.EaseOut } };
            if (animate) outline.BeginAnimation(Shape.StrokeDashOffsetProperty, draw);
            else outline.StrokeDashOffset = 0;
            var pulse = new DoubleAnimation(1, 0.55, TimeSpan.FromMilliseconds(900))
                { AutoReverse = true, RepeatBehavior = RepeatBehavior.Forever,
                  BeginTime = TimeSpan.FromMilliseconds(600) };
            if (animate) outline.BeginAnimation(OpacityProperty, pulse);

            if (m.Shape == "arrow")
            {
                // from the top left corner of the window to the target's top left
                double tx = pad - 4, ty = pad - 4;
                var line = new Line { X1 = 4, Y1 = 4, X2 = tx, Y2 = ty, Stroke = ink,
                                      StrokeThickness = 3.5, Effect = glow };
                var head = new Polygon { Fill = ink, Effect = glow, Points = new PointCollection {
                    new(tx, ty), new(tx - 14, ty - 4), new(tx - 4, ty - 14) } };
                _canvas.Children.Add(line);
                _canvas.Children.Add(head);
                var nudge = new DoubleAnimation(0, 6, TimeSpan.FromMilliseconds(450))
                    { AutoReverse = true, RepeatBehavior = RepeatBehavior.Forever };
                var shift = new TranslateTransform();
                line.RenderTransform = shift; head.RenderTransform = shift;
                if (animate)
                {
                    shift.BeginAnimation(TranslateTransform.XProperty, nudge);
                    shift.BeginAnimation(TranslateTransform.YProperty, nudge);
                }
            }

            var text = m.Steps > 0 ? $"{m.Step}/{m.Steps}  {m.Label}" : m.Label;
            if (text.Length > 0)
            {
                var pill = new Border
                {
                    Background = new SolidColorBrush(Color.FromArgb(0xee, 0x1a, 0x07, 0x0c)),
                    BorderBrush = ink, BorderThickness = new Thickness(1.2),
                    CornerRadius = new CornerRadius(9), Padding = new Thickness(9, 3, 9, 4),
                    Child = new TextBlock { Text = text, Foreground = Brushes.White, FontSize = 13,
                                            FontWeight = FontWeights.SemiBold },
                };
                pill.Measure(new Size(double.PositiveInfinity, double.PositiveInfinity));
                double lx = Math.Max(0, pad + w / 2 - pill.DesiredSize.Width / 2);
                Canvas.SetLeft(pill, lx);
                Canvas.SetTop(pill, pad + h + h * 0.18 + 16);
                if (animate) pill.Opacity = 0;
                if (animate) pill.BeginAnimation(OpacityProperty, new DoubleAnimation(0, 1, TimeSpan.FromMilliseconds(300))
                    { BeginTime = TimeSpan.FromMilliseconds(350) });
                _canvas.Children.Add(pill);
            }
            return _canvas;
        }

        private bool _closing;
        public void FadeOut()
        {
            if (_closing) return;
            _closing = true;
            _timer.Stop();
            var fade = new DoubleAnimation(Opacity, 0, TimeSpan.FromMilliseconds(220));
            fade.Completed += (_, _) => Close();
            BeginAnimation(OpacityProperty, fade);
        }
    }

    private static double MonitorScale(int x, int y)
    {
        try
        {
            var mon = MonitorFromPoint(new POINT { X = x, Y = y }, 2);
            if (GetDpiForMonitor(mon, 0, out uint dx, out _) == 0 && dx > 0) return dx / 96.0;
        }
        catch (Exception) { }
        return 1.0;
    }

    [StructLayout(LayoutKind.Sequential)] private struct POINT { public int X, Y; }
    [DllImport("user32.dll")] private static extern IntPtr MonitorFromPoint(POINT pt, uint flags);
    [DllImport("shcore.dll")] private static extern int GetDpiForMonitor(IntPtr mon, int type, out uint x, out uint y);
    [DllImport("user32.dll")] private static extern bool SetWindowPos(IntPtr h, IntPtr after, int x, int y, int w, int cy, uint flags);
    [DllImport("user32.dll")] private static extern IntPtr GetWindowLongPtr(IntPtr h, int i);
    [DllImport("user32.dll")] private static extern IntPtr SetWindowLongPtr(IntPtr h, int i, IntPtr v);
}
