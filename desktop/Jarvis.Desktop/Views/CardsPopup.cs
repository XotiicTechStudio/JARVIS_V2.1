using System.IO;
using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Animation;
using System.Windows.Media.Imaging;
using System.Windows.Threading;
using Jarvis.Desktop.Services;

namespace Jarvis.Desktop.Views;

/// <summary>
/// Cards JARVIS draws beside his reply (the draw tool, ported from Roamies): timelines, charts,
/// tables, flows ... The engine renders each card to a picture and sends it as `visual.card`.
/// They stack in the top-right corner, newest on top, and fade when they've had time to be read
/// (longer while the mouse is on them); a kept card stays until its × is clicked.
/// </summary>
public sealed class CardsPopup : Window
{
    private const int MaxCards = 4;
    private static CardsPopup? _one;
    private readonly StackPanel _stack = new();
    private readonly ScrollViewer _scroll;

    private CardsPopup()
    {
        Title = "JARVIS cards";
        WindowStyle = WindowStyle.None; AllowsTransparency = true; Background = Brushes.Transparent;
        Topmost = true; ShowInTaskbar = false; ShowActivated = false; ResizeMode = ResizeMode.NoResize;
        SizeToContent = SizeToContent.WidthAndHeight;
        _scroll = new ScrollViewer
        {
            Content = _stack, VerticalScrollBarVisibility = ScrollBarVisibility.Auto,
            HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled,
            MaxHeight = SystemParameters.WorkArea.Height - 40,
        };
        Content = _scroll;
    }

    private static CardsPopup Get() => _one ??= new CardsPopup();

    public static void OnEvent(string name, JsonNode? data)
    {
        if (name != "visual.card" || Snapshot.Folder is not null) return;
        var bmp = Decode(data?["image"]?.ToString());
        if (bmp is null) return;
        double w = data?["w"]?.GetValue<double>() ?? bmp.PixelWidth / 2.0;
        double h = data?["h"]?.GetValue<double>() ?? bmp.PixelHeight / 2.0;
        int secs = data?["secs"]?.GetValue<int>() ?? 8;
        bool keep = data?["keep"]?.GetValue<bool>() ?? false;
        var p = Get();
        var strokes = new List<Rect>();
        if (data?["strokes"] is JsonArray arr)
            foreach (var b in arr)
                if (b is JsonArray q && q.Count == 4)
                {
                    double x0 = q[0]!.GetValue<double>(), y0 = q[1]!.GetValue<double>(), x1 = q[2]!.GetValue<double>(), y1 = q[3]!.GetValue<double>();
                    if (x1 > x0 && y1 > y0) strokes.Add(new Rect(x0, y0, x1 - x0, y1 - y0));
                }
        p.Add(bmp, Decode(data?["base"]?.ToString()), strokes, w, h, data?["say"]?.ToString() ?? "", data?["title"]?.ToString() ?? "card", keep ? 0 : secs);
        if (!p.IsVisible) p.Show();
        p.Place();
    }

    private static BitmapSource? Decode(string? img)
    {
        const string pre = "data:image/png;base64,";
        if (img is null || !img.StartsWith(pre)) return null;
        try
        {
            var bmp = new BitmapImage();
            bmp.BeginInit();
            bmp.CacheOption = BitmapCacheOption.OnLoad;
            bmp.StreamSource = new MemoryStream(Convert.FromBase64String(img[pre.Length..]));
            bmp.EndInit();
            bmp.Freeze();
            return bmp;
        }
        catch (Exception ex) when (ex is FormatException or NotSupportedException or IOException) { return null; }
    }

    /// <summary>The card drawn out live, as Roamies does: the empty glass card, then each mark
    /// (title, lines, bars, boxes, text) sweeping on in the order the engine drew it. The boxes
    /// come from the engine (0-1 of the picture); nothing is invented here.</summary>
    private static FrameworkElement DrawLive(Image full, BitmapSource baseBmp, List<Rect> strokes, double w, double h)
    {
        var host = new Grid { Width = w, Height = h };
        var under = new Image { Source = baseBmp, Width = w, Height = h, Stretch = Stretch.Uniform };
        RenderOptions.SetBitmapScalingMode(under, BitmapScalingMode.HighQuality);
        var shown = new GeometryGroup();
        full.Clip = shown;
        host.Children.Add(under);
        host.Children.Add(full);
        double per = Math.Clamp(2200.0 / strokes.Count, 35, 140);
        var clock = System.Diagnostics.Stopwatch.StartNew();
        RectangleGeometry? pen = null;
        int done = 0;
        EventHandler? frame = null;
        frame = (_, _) =>
        {
            double at = clock.Elapsed.TotalMilliseconds / per;
            while (done < strokes.Count && done + 1 <= at)
            {
                var r = strokes[done++];
                if (pen is not null) { shown.Children.Remove(pen); pen = null; }
                shown.Children.Add(new RectangleGeometry(new Rect(r.X * w, r.Y * h, r.Width * w, r.Height * h)));
            }
            if (done < strokes.Count)
            {
                var r = strokes[done];   // the mark being drawn: a sweep left to right, like a pen
                var now = new Rect(r.X * w, r.Y * h, Math.Max(0.1, r.Width * w * (at - done)), r.Height * h);
                if (pen is null) { pen = new RectangleGeometry(now); shown.Children.Add(pen); }
                else pen.Rect = now;
                return;
            }
            full.Clip = null;   // all drawn: the finished card (its soft glow too)
            CompositionTarget.Rendering -= frame;
        };
        CompositionTarget.Rendering += frame;
        full.Unloaded += (_, _) => CompositionTarget.Rendering -= frame;
        return host;
    }

    /// <summary>One card: its picture (drawn at 2x, shown at its size in points), the line he
    /// said with it, and a × in its top corner. secs 0: it stays until closed.</summary>
    private void Add(BitmapSource bmp, BitmapSource? baseBmp, List<Rect> strokes, double w, double h, string say, string title, int secs)
    {
        var grid = new Grid { Margin = new Thickness(0, 0, 0, 4), Opacity = 0 };
        var col = new StackPanel();
        var image = new Image { Source = bmp, Width = w, Height = h, Stretch = Stretch.Uniform, ToolTip = title };
        RenderOptions.SetBitmapScalingMode(image, BitmapScalingMode.HighQuality);
        if (baseBmp is not null && strokes.Count > 0 && SystemParameters.ClientAreaAnimation)
            col.Children.Add(DrawLive(image, baseBmp, strokes, w, h));
        else col.Children.Add(image);
        if (say.Trim().Length > 0)
        {
            col.Children.Add(new Border
            {
                Margin = new Thickness(12, -6, 12, 4), Padding = new Thickness(10, 5, 10, 6), CornerRadius = new CornerRadius(8),
                Background = new SolidColorBrush(Color.FromArgb(0xEB, 0x10, 0x05, 0x09)),
                BorderBrush = new SolidColorBrush(Color.FromArgb(0x73, 0xFF, 0x40, 0x58)), BorderThickness = new Thickness(1),
                MaxWidth = Math.Max(200, w - 24), HorizontalAlignment = HorizontalAlignment.Left,
                Child = new TextBlock { Text = say.Trim(), Foreground = new SolidColorBrush(Color.FromRgb(0xF4, 0xEE, 0xF0)), FontSize = 12.5, TextWrapping = TextWrapping.Wrap },
            });
        }
        grid.Children.Add(col);
        var close = new Button
        {
            Content = "×", Width = 22, Height = 22, Padding = new Thickness(0), FontSize = 14,
            Foreground = new SolidColorBrush(Color.FromRgb(0xB3, 0x9A, 0xA0)), Background = Brushes.Transparent, BorderThickness = new Thickness(0),
            HorizontalAlignment = HorizontalAlignment.Right, VerticalAlignment = VerticalAlignment.Top,
            Margin = new Thickness(0, 14, 16, 0), Cursor = Cursors.Hand, ToolTip = "Close",
        };
        close.Click += (_, _) => Remove(grid);
        grid.Children.Add(close);
        _stack.Children.Insert(0, grid);
        while (_stack.Children.Count > MaxCards) _stack.Children.RemoveAt(_stack.Children.Count - 1);
        grid.BeginAnimation(OpacityProperty, new DoubleAnimation(0, 1, TimeSpan.FromMilliseconds(220)));
        if (secs <= 0) return;
        // gone when it's had time to be read (plus a little), never while the mouse is on it
        var timer = new DispatcherTimer { Interval = TimeSpan.FromSeconds(secs + 6) };
        timer.Tick += (_, _) => { if (grid.IsMouseOver) return; timer.Stop(); Remove(grid); };
        grid.Unloaded += (_, _) => timer.Stop();
        timer.Start();
    }

    private void Remove(FrameworkElement card)
    {
        var fade = new DoubleAnimation(card.Opacity, 0, TimeSpan.FromMilliseconds(220));
        fade.Completed += (_, _) =>
        {
            _stack.Children.Remove(card);
            if (_stack.Children.Count == 0) Hide();
            else Place();
        };
        card.BeginAnimation(OpacityProperty, fade);
    }

    private void Place()
    {
        var wa = SystemParameters.WorkArea;
        UpdateLayout();
        Left = wa.Right - ActualWidth - 12;
        Top = wa.Top + 12;
    }

    /// <summary>--snapshot: a card picture from the snapshot folder (visual-card.png, drawn by
    /// the engine's own renderer), shown as it would be.</summary>
    public static async Task SnapshotScene(Action<FrameworkElement, string> save)
    {
        if (Snapshot.Folder is null) return;
        var file = Path.Combine(Snapshot.Folder, "visual-card.png");
        if (!File.Exists(file)) return;
        var bmp = Decode("data:image/png;base64," + Convert.ToBase64String(await File.ReadAllBytesAsync(file)));
        if (bmp is null) return;
        var p = new CardsPopup();
        p.Add(bmp, null, new List<Rect>(), bmp.PixelWidth / 2.0, bmp.PixelHeight / 2.0, "Here's how it went, from the first workshop to today.", "timeline", 0);
        p.Show();
        p.Left = -30000;
        await Task.Delay(400);
        p.UpdateLayout();
        save((FrameworkElement)p.Content, "visual-card-popup");
        p.Close();
    }
}
