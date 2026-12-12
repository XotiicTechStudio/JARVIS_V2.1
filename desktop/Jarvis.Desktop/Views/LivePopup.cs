using System.IO;
using System.Text.Json.Nodes;
using System.Text.RegularExpressions;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Animation;
using System.Windows.Media.Imaging;
using System.Windows.Shapes;
using System.Windows.Threading;
using Jarvis.Desktop.Controls;
using Jarvis.Desktop.Services;

namespace Jarvis.Desktop.Views;

/// <summary>
/// "JARVIS Live": a small live stream in the bottom-right corner while JARVIS works. Every real
/// step is a scene on a 16:9 screen: the search typed into a search bar, the real results, real
/// screenshots of the pages he opens scrolling like video (headless Edge/Chrome: live.shot), and
/// any other tool he uses. Captions show what he is saying. Nothing is staged: no events, no
/// scenes. It hides itself a few seconds after he finishes; × hides it until JARVIS restarts.
/// </summary>
public sealed class LivePopup : Window
{
    private const double ScreenW = 496, ScreenH = 279;
    private static LivePopup? _one;
    private static bool _snoozed;
    private static JsonObject? _lastArgs;
    private readonly Color _accent = Th.T(Color.FromRgb(0x4F, 0xC3, 0xFF));
    private readonly Grid _screen = new() { Width = ScreenW, Height = ScreenH, ClipToBounds = true };
    private readonly TextBlock _url = new() { Foreground = new SolidColorBrush(Color.FromRgb(0xC8, 0xD0, 0xDC)), FontSize = 11, TextTrimming = TextTrimming.CharacterEllipsis, VerticalAlignment = VerticalAlignment.Center };
    private readonly TextBlock _now = new() { Foreground = Brushes.White, FontSize = 13, FontWeight = FontWeights.SemiBold, TextTrimming = TextTrimming.CharacterEllipsis, VerticalAlignment = VerticalAlignment.Center };
    private readonly TextBlock _clock = new() { Foreground = Brushes.White, FontSize = 11, FontFamily = new FontFamily("Consolas"), VerticalAlignment = VerticalAlignment.Center };
    private readonly TextBlock _caption = new() { Foreground = Brushes.White, FontSize = 12.5, TextWrapping = TextWrapping.Wrap, MaxHeight = 38, TextTrimming = TextTrimming.CharacterEllipsis };
    private readonly Border _captionBox;
    private readonly StackPanel _steps = new();
    private readonly DispatcherTimer _hide = new() { Interval = TimeSpan.FromSeconds(8) };
    private readonly DispatcherTimer _tick = new() { Interval = TimeSpan.FromMilliseconds(500) };
    private DateTime _recStart = DateTime.Now;
    private DispatcherTimer? _typing;
    private string _said = "";
    private TextBlock? _typed;

    private LivePopup()
    {
        Title = "JARVIS Live";
        Width = ScreenW + 24; SizeToContent = SizeToContent.Height;
        WindowStyle = WindowStyle.None; AllowsTransparency = true; Background = Brushes.Transparent;
        Topmost = true; ShowInTaskbar = false; ShowActivated = false; ResizeMode = ResizeMode.NoResize;
        var root = new Border
        {
            CornerRadius = new CornerRadius(12), Padding = new Thickness(12, 9, 12, 10),
            Background = new SolidColorBrush(Color.FromArgb(0xF4, 0x06, 0x09, 0x12)),
            BorderBrush = new SolidColorBrush(Color.FromArgb(0xC0, _accent.R, _accent.G, _accent.B)), BorderThickness = new Thickness(1.2),
            Effect = new System.Windows.Media.Effects.DropShadowEffect { Color = _accent, BlurRadius = 24, ShadowDepth = 0, Opacity = 0.55 },
        };
        var stack = new StackPanel();

        // header: LIVE pill, what he's doing, REC clock, close
        var head = new DockPanel { Margin = new Thickness(0, 0, 0, 7) };
        var close = new Button { Content = "×", Width = 22, Height = 22, Padding = new Thickness(0), Foreground = Brushes.White, Background = Brushes.Transparent, BorderThickness = new Thickness(0), Cursor = System.Windows.Input.Cursors.Hand, ToolTip = "Hide until JARVIS restarts" };
        close.Click += (_, _) => { _snoozed = true; Hide(); };
        DockPanel.SetDock(close, Dock.Right);
        head.Children.Add(close);
        var rec = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(8, 0, 6, 0), VerticalAlignment = VerticalAlignment.Center };
        rec.Children.Add(new TextBlock { Text = "REC ", Foreground = new SolidColorBrush(Color.FromRgb(0xFF, 0x4D, 0x5E)), FontSize = 11, FontWeight = FontWeights.Bold, VerticalAlignment = VerticalAlignment.Center });
        rec.Children.Add(_clock);
        DockPanel.SetDock(rec, Dock.Right);
        head.Children.Add(rec);
        var live = new Border { CornerRadius = new CornerRadius(4), Padding = new Thickness(7, 1, 7, 2), Background = new SolidColorBrush(Color.FromRgb(0xE8, 0x10, 0x2C)), VerticalAlignment = VerticalAlignment.Center, Child = new TextBlock { Text = "● LIVE", Foreground = Brushes.White, FontSize = 10.5, FontWeight = FontWeights.Bold } };
        DockPanel.SetDock(live, Dock.Left);
        head.Children.Add(live);
        _now.Margin = new Thickness(9, 0, 0, 0);
        head.Children.Add(_now);
        stack.Children.Add(head);

        // the screen, with a browser-style address bar on top
        var frame = new Border { CornerRadius = new CornerRadius(8), ClipToBounds = true, Background = new SolidColorBrush(Color.FromRgb(0x0B, 0x10, 0x1C)), BorderBrush = new SolidColorBrush(Color.FromArgb(0x90, _accent.R, _accent.G, _accent.B)), BorderThickness = new Thickness(1) };
        var screenStack = new StackPanel();
        var bar = new DockPanel { Background = new SolidColorBrush(Color.FromRgb(0x12, 0x18, 0x26)), Height = 24 };
        var dots = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(8, 0, 6, 0), VerticalAlignment = VerticalAlignment.Center };
        foreach (var c in new[] { Color.FromRgb(0xFF, 0x5F, 0x57), Color.FromRgb(0xFE, 0xBC, 0x2E), Color.FromRgb(0x28, 0xC8, 0x40) })
            dots.Children.Add(new Ellipse { Width = 8, Height = 8, Margin = new Thickness(0, 0, 4, 0), Fill = new SolidColorBrush(c) });
        DockPanel.SetDock(dots, Dock.Left);
        bar.Children.Add(dots);
        var urlBox = new Border { CornerRadius = new CornerRadius(9), Background = new SolidColorBrush(Color.FromRgb(0x1C, 0x24, 0x36)), Margin = new Thickness(0, 3, 8, 3), Padding = new Thickness(9, 0, 9, 0), Child = _url };
        bar.Children.Add(urlBox);
        screenStack.Children.Add(bar);
        screenStack.Children.Add(_screen);
        frame.Child = screenStack;
        stack.Children.Add(frame);

        // captions (what he's saying), then the latest steps
        _captionBox = new Border { Margin = new Thickness(0, 7, 0, 0), Padding = new Thickness(8, 4, 8, 5), CornerRadius = new CornerRadius(6), Background = new SolidColorBrush(Color.FromArgb(0xB0, 0, 0, 0)), Child = _caption, Visibility = Visibility.Collapsed };
        stack.Children.Add(_captionBox);
        _steps.Margin = new Thickness(0, 6, 0, 0);
        stack.Children.Add(_steps);
        root.Child = stack;
        Content = root;

        _hide.Tick += (_, _) => { _hide.Stop(); _tick.Stop(); Hide(); };
        _tick.Tick += (_, _) => { var s = (int)(DateTime.Now - _recStart).TotalSeconds; _clock.Text = $"{s / 60:00}:{s % 60:00}"; };
        live.BeginAnimation(OpacityProperty, new DoubleAnimation(1, 0.35, TimeSpan.FromSeconds(0.8)) { AutoReverse = true, RepeatBehavior = RepeatBehavior.Forever });
        Standby();
    }

    // --- scenes ---------------------------------------------------------------------------------
    private void SetScene(UIElement scene, string url)
    {
        _typing?.Stop();
        _screen.Children.Clear();
        _screen.Children.Add(scene);
        _url.Text = url;
        // a quick flash, like a cut in a stream
        var flash = new Rectangle { Fill = new SolidColorBrush(Color.FromArgb(0x50, _accent.R, _accent.G, _accent.B)), IsHitTestVisible = false };
        _screen.Children.Add(flash);
        var fade = new DoubleAnimation(1, 0, TimeSpan.FromMilliseconds(260));
        fade.Completed += (_, _) => _screen.Children.Remove(flash);
        flash.BeginAnimation(OpacityProperty, fade);
    }

    private void Standby()
    {
        var g = new Grid();
        g.Children.Add(new TextBlock { Text = "Standing by", Foreground = new SolidColorBrush(Color.FromRgb(0x8A, 0x96, 0xAA)), FontSize = 14, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center });
        SetScene(g, "jarvis://standby");
    }

    private Border ScanBar()
    {
        var track = new Border { Height = 3, Width = 300, Background = new SolidColorBrush(Color.FromArgb(0x30, _accent.R, _accent.G, _accent.B)), CornerRadius = new CornerRadius(2), ClipToBounds = true, Margin = new Thickness(0, 14, 0, 0) };
        var dot = new Border { Width = 70, Height = 3, CornerRadius = new CornerRadius(2), Background = new SolidColorBrush(_accent), HorizontalAlignment = HorizontalAlignment.Left, RenderTransform = new TranslateTransform() };
        ((TranslateTransform)dot.RenderTransform).BeginAnimation(TranslateTransform.XProperty, new DoubleAnimation(-70, 300, TimeSpan.FromSeconds(1.1)) { RepeatBehavior = RepeatBehavior.Forever });
        track.Child = dot;
        return track;
    }

    private void SearchScene(string query)
    {
        var box = new StackPanel { VerticalAlignment = VerticalAlignment.Center, HorizontalAlignment = HorizontalAlignment.Center };
        box.Children.Add(new TextBlock { Text = "Search", Foreground = new SolidColorBrush(Color.FromRgb(0x20, 0x21, 0x24)), FontSize = 26, FontWeight = FontWeights.Light, HorizontalAlignment = HorizontalAlignment.Center, Margin = new Thickness(0, 0, 0, 12) });
        var typed = _typed = new TextBlock { Foreground = new SolidColorBrush(Color.FromRgb(0x20, 0x21, 0x24)), FontSize = 15, VerticalAlignment = VerticalAlignment.Center };
        var caret = new Rectangle { Width = 2, Height = 18, Fill = new SolidColorBrush(_accent), Margin = new Thickness(2, 0, 0, 0), VerticalAlignment = VerticalAlignment.Center };
        caret.BeginAnimation(OpacityProperty, new DoubleAnimation(1, 0, TimeSpan.FromSeconds(0.5)) { AutoReverse = true, RepeatBehavior = RepeatBehavior.Forever });
        var line = new StackPanel { Orientation = Orientation.Horizontal };
        line.Children.Add(new TextBlock { Text = "⌕  ", Foreground = new SolidColorBrush(_accent), FontSize = 16, VerticalAlignment = VerticalAlignment.Center });
        line.Children.Add(typed);
        line.Children.Add(caret);
        box.Children.Add(new Border { Width = 400, Padding = new Thickness(14, 9, 14, 9), CornerRadius = new CornerRadius(20), Background = Brushes.White, BorderBrush = new SolidColorBrush(Color.FromRgb(0xDF, 0xE1, 0xE5)), BorderThickness = new Thickness(1), Effect = new System.Windows.Media.Effects.DropShadowEffect { BlurRadius = 8, ShadowDepth = 1, Opacity = 0.18 }, Child = line });
        box.Children.Add(ScanBar());
        SetScene(new Grid { Background = Brushes.White, Children = { box } }, "https://html.duckduckgo.com/html/?q=" + Uri.EscapeDataString(query));
        int i = 0;
        _typing = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(35) };
        _typing.Tick += (_, _) => { typed.Text = query[..Math.Min(query.Length, ++i)]; if (i >= query.Length) _typing.Stop(); };
        _typing.Start();
    }

    private static readonly Regex ResultRe = new(@"^\s*(\d+)\.\s+(.+)\n\s+(\S+)\n\s+(.*)$", RegexOptions.Multiline);

    private void ResultsScene(string query, string text)
    {
        var list = new StackPanel { Margin = new Thickness(14, 8, 14, 10) };
        var qbar = new Border { CornerRadius = new CornerRadius(14), BorderBrush = new SolidColorBrush(Color.FromRgb(0xDF, 0xE1, 0xE5)), BorderThickness = new Thickness(1), Padding = new Thickness(12, 4, 12, 4), Margin = new Thickness(0, 0, 0, 4), HorizontalAlignment = HorizontalAlignment.Left, MinWidth = 300, Child = new TextBlock { Text = "⌕  " + query, Foreground = new SolidColorBrush(Color.FromRgb(0x20, 0x21, 0x24)), FontSize = 12 } };
        list.Children.Add(qbar);
        list.Children.Add(new TextBlock { Text = "All     News     Images     Videos", Foreground = new SolidColorBrush(Color.FromRgb(0x5F, 0x63, 0x68)), FontSize = 10.5, Margin = new Thickness(4, 0, 0, 8) });
        int n = 0;
        foreach (Match m in ResultRe.Matches(text.Replace("\r\n", "\n")))
        {
            if (n >= 6) break;
            var card = new StackPanel { Margin = new Thickness(0, 0, 0, 7), Opacity = 0, RenderTransform = new TranslateTransform(0, 8) };
            card.Children.Add(new TextBlock { Text = m.Groups[2].Value, Foreground = new SolidColorBrush(Color.FromRgb(0x1A, 0x0D, 0xAB)), FontSize = 13, TextTrimming = TextTrimming.CharacterEllipsis });
            card.Children.Add(new TextBlock { Text = m.Groups[3].Value, Foreground = new SolidColorBrush(Color.FromRgb(0x0D, 0x65, 0x2D)), FontSize = 10.5, TextTrimming = TextTrimming.CharacterEllipsis });
            if (m.Groups[4].Value.Length > 0)
                card.Children.Add(new TextBlock { Text = m.Groups[4].Value, Foreground = new SolidColorBrush(Color.FromRgb(0x4D, 0x51, 0x56)), FontSize = 11, TextTrimming = TextTrimming.CharacterEllipsis });
            var delay = TimeSpan.FromMilliseconds(90 * n);
            card.BeginAnimation(OpacityProperty, new DoubleAnimation(0, 1, TimeSpan.FromMilliseconds(260)) { BeginTime = delay });
            ((TranslateTransform)card.RenderTransform).BeginAnimation(TranslateTransform.YProperty, new DoubleAnimation(8, 0, TimeSpan.FromMilliseconds(260)) { BeginTime = delay });
            list.Children.Add(card);
            n++;
        }
        if (n == 0)
            list.Children.Add(new TextBlock { Text = text.Length > 400 ? text[..400] : text, Foreground = new SolidColorBrush(Color.FromRgb(0x4D, 0x51, 0x56)), FontSize = 11.5, TextWrapping = TextWrapping.Wrap });
        SetScene(new Grid { Background = Brushes.White, Children = { list } }, "https://html.duckduckgo.com/html/?q=" + Uri.EscapeDataString(query));
    }

    /// <summary>A real screenshot of the page as video: a short look, then it scrolls down at
    /// reading speed with a reading line and a cursor drifting across the text.</summary>
    private void ShotScene(BitmapSource bmp, string url, string tag)
    {
        var g = new Grid();
        var img = new Image { Source = bmp, Stretch = Stretch.Uniform, Width = ScreenW, VerticalAlignment = VerticalAlignment.Top, RenderTransform = new TranslateTransform() };
        g.Children.Add(img);
        double h = ScreenW * bmp.PixelHeight / Math.Max(1, bmp.PixelWidth), travel = Math.Max(0, h - ScreenH);
        ((TranslateTransform)img.RenderTransform).BeginAnimation(TranslateTransform.YProperty,
            new DoubleAnimation(0, -travel, TimeSpan.FromSeconds(Math.Max(4, travel / 40))) { BeginTime = TimeSpan.FromSeconds(0.9) });
        var reader = new Rectangle { Height = 22, VerticalAlignment = VerticalAlignment.Top, Margin = new Thickness(0, ScreenH * 0.42, 0, 0), Fill = new SolidColorBrush(Color.FromArgb(0x22, _accent.R, _accent.G, _accent.B)), IsHitTestVisible = false };
        g.Children.Add(reader);
        var cursor = new System.Windows.Shapes.Path
        {
            Data = Geometry.Parse("M0,0 L0,16 L4,12 L7,19 L9.5,18 L6.5,11 L12,11 Z"), Fill = Brushes.White, Stroke = Brushes.Black, StrokeThickness = 1,
            HorizontalAlignment = HorizontalAlignment.Left, VerticalAlignment = VerticalAlignment.Top, RenderTransform = new TranslateTransform(ScreenW * 0.3, ScreenH * 0.45),
        };
        var ct = (TranslateTransform)cursor.RenderTransform;
        ct.BeginAnimation(TranslateTransform.XProperty, new DoubleAnimation(ScreenW * 0.12, ScreenW * 0.78, TimeSpan.FromSeconds(1.9)) { AutoReverse = true, RepeatBehavior = RepeatBehavior.Forever, EasingFunction = new SineEase() });
        ct.BeginAnimation(TranslateTransform.YProperty, new DoubleAnimation(ScreenH * 0.38, ScreenH * 0.5, TimeSpan.FromSeconds(3.3)) { AutoReverse = true, RepeatBehavior = RepeatBehavior.Forever, EasingFunction = new SineEase() });
        g.Children.Add(cursor);
        var badge = new Border { CornerRadius = new CornerRadius(4), Padding = new Thickness(6, 1, 6, 2), Margin = new Thickness(8), HorizontalAlignment = HorizontalAlignment.Left, VerticalAlignment = VerticalAlignment.Bottom, Background = new SolidColorBrush(Color.FromArgb(0xC8, 0, 0, 0)), Child = new TextBlock { Text = tag, Foreground = Brushes.White, FontSize = 10 } };
        g.Children.Add(badge);
        SetScene(g, url);
    }

    private void ToolScene(string label, string arg, string? result)
    {
        var box = new StackPanel { VerticalAlignment = VerticalAlignment.Center, HorizontalAlignment = HorizontalAlignment.Center, Width = ScreenW - 40 };
        var ring = new Ellipse { Width = 46, Height = 46, StrokeThickness = 3, Stroke = new SolidColorBrush(_accent), StrokeDashArray = new DoubleCollection { 6, 4 }, RenderTransformOrigin = new Point(0.5, 0.5), RenderTransform = new RotateTransform(), HorizontalAlignment = HorizontalAlignment.Center };
        if (result is null) ((RotateTransform)ring.RenderTransform).BeginAnimation(RotateTransform.AngleProperty, new DoubleAnimation(0, 360, TimeSpan.FromSeconds(2)) { RepeatBehavior = RepeatBehavior.Forever });
        box.Children.Add(ring);
        box.Children.Add(new TextBlock { Text = label, Foreground = Brushes.White, FontSize = 15, FontWeight = FontWeights.SemiBold, HorizontalAlignment = HorizontalAlignment.Center, Margin = new Thickness(0, 10, 0, 2) });
        if (arg.Length > 0) box.Children.Add(new TextBlock { Text = arg, Foreground = new SolidColorBrush(Color.FromRgb(0x8A, 0x96, 0xAA)), FontSize = 11.5, HorizontalAlignment = HorizontalAlignment.Center, TextTrimming = TextTrimming.CharacterEllipsis });
        if (result is { Length: > 0 })
            box.Children.Add(new TextBlock { Text = result.Length > 500 ? result[..500] + "…" : result, Foreground = new SolidColorBrush(Color.FromRgb(0xB8, 0xC0, 0xCC)), FontSize = 11, FontFamily = new FontFamily("Consolas"), TextWrapping = TextWrapping.Wrap, MaxHeight = 120, Margin = new Thickness(0, 8, 0, 0) });
        SetScene(box, "tool: " + label);
    }

    private void Step(string text)
    {
        _steps.Children.Insert(0, new TextBlock { Text = $"{DateTime.Now:HH:mm:ss}  {text}", Foreground = new SolidColorBrush(Color.FromRgb(0xB8, 0xC0, 0xCC)), FontSize = 11, TextTrimming = TextTrimming.CharacterEllipsis });
        while (_steps.Children.Count > 4) _steps.Children.RemoveAt(_steps.Children.Count - 1);
        for (int i = 0; i < _steps.Children.Count; i++) _steps.Children[i].Opacity = 1 - i * 0.22;
    }

    private void Place()
    {
        var wa = SystemParameters.WorkArea;
        UpdateLayout();
        Left = wa.Right - Width - 16;
        Top = wa.Bottom - Math.Max(ActualHeight, 200) - 16;
    }

    private void Wake()
    {
        _hide.Stop();
        if (!IsVisible)
        {
            _recStart = DateTime.Now;
            _steps.Children.Clear();
            _said = "";
            _captionBox.Visibility = Visibility.Collapsed;
            _tick.Start();
            Show();
        }
        Place();
    }

    private static LivePopup Get() => _one ??= new LivePopup();

    private static BitmapSource? Decode(string? img)
    {
        const string pre = "data:image/png;base64,";
        if (img is null || !img.StartsWith(pre)) return null;
        try
        {
            var bmp = new BitmapImage();
            bmp.BeginInit();
            bmp.CacheOption = BitmapCacheOption.OnLoad;
            bmp.DecodePixelWidth = 1000; // enough for a 496 px screen, less memory
            bmp.StreamSource = new MemoryStream(Convert.FromBase64String(img[pre.Length..]));
            bmp.EndInit();
            bmp.Freeze();
            return bmp;
        }
        catch (Exception ex) when (ex is FormatException or NotSupportedException or IOException) { return null; }
    }

    private static string ArgOf(JsonObject? args) =>
        args?["query"]?.ToString() ?? args?["url"]?.ToString() ?? args?.FirstOrDefault().Value?.ToString() ?? "";

    /// <summary>Engine events: chat.tool / voice.tool (steps and results), live.shot (a real
    /// picture of the page), chat.chunk / voice.chunk (captions), *.done.</summary>
    public static void OnEvent(string name, JsonNode? data)
    {
        if (_snoozed || Snapshot.Folder is not null) return;
        switch (name)
        {
            case "chat.tool" or "voice.tool":
            {
                var tool = data?["tool"]?.ToString() ?? "";
                var state = data?["state"]?.ToString();
                var p = Get();
                if (state == "running")
                {
                    var args = data?["args"] as JsonObject;
                    _lastArgs = args;
                    var arg = ArgOf(args);
                    p._now.Text = ChatView.ToolLabel(tool) + "…";
                    p.Step(ChatView.ToolLabel(tool) + (arg.Length > 0 ? ": " + arg : ""));
                    if (tool == "web_search") p.SearchScene(arg);
                    else if (tool is "read_webpage" or "open_website") p.ToolScene("Opening the page", arg, null);
                    else p.ToolScene(ChatView.ToolLabel(tool), arg, null);
                    p.Wake();
                }
                else if (state == "done" && p.IsVisible)
                {
                    var result = data?["result"]?.ToString() ?? "";
                    var arg = ArgOf(_lastArgs);
                    if (tool == "web_search") p.ResultsScene(arg, result);
                    else if (tool is not ("read_webpage" or "open_website")) p.ToolScene(ChatView.ToolLabel(tool), arg, result);
                    p._now.Text = "Thinking…";
                }
                break;
            }
            case "live.shot":
            {
                if (_one is not { IsVisible: true }) return;
                var bmp = Decode(data?["image"]?.ToString());
                if (bmp is null) return;
                var url = data?["url"]?.ToString() ?? "";
                bool search = data?["kind"]?.ToString() == "search";
                _one.ShotScene(bmp, url, search ? "LIVE · search results" : "LIVE · " + url);
                _one.Step(search ? "Looking at the results" : "Reading " + url);
                _one.Place();
                break;
            }
            case "chat.chunk" or "voice.chunk":
            {
                if (_one is not { IsVisible: true }) return;
                _one._said += data?["text"]?.ToString() ?? "";
                var s = _one._said.Replace("\n", " ").Trim();
                _one._caption.Text = s.Length > 150 ? "…" + s[^150..] : s;
                _one._captionBox.Visibility = s.Length > 0 ? Visibility.Visible : Visibility.Collapsed;
                break;
            }
            case "chat.done" or "chat.error" or "voice.done":
                if (_one is { IsVisible: true })
                {
                    _one._now.Text = "Done";
                    _one._hide.Start();
                }
                break;
        }
    }

    /// <summary>Snapshots only: renders the stream with a search, its results and a page picture
    /// (sample text, never shown to the user) so the look can be checked.</summary>
    public static async Task SnapshotScenes(Action<FrameworkElement, string> save)
    {
        var p = new LivePopup();
        p.Show();
        p.Left = -30000;
        p._now.Text = "Searching the web…";
        p._clock.Text = "00:07";
        p.Step("Searching the web: best budget 3d printer 2026");
        p.SearchScene("best budget 3d printer 2026");
        await Task.Delay(1500); // let the query type itself in
        p.UpdateLayout();
        save((FrameworkElement)p.Content, "live-search");
        p.ResultsScene("best budget 3d printer 2026", "1. Example result one\n   https://example.com/one\n   A sample line of text for the snapshot.\n2. Example result two\n   https://example.org/two\n   Another sample line.\n");
        p._caption.Text = "Sample caption: what he is saying appears here.";
        p._captionBox.Visibility = Visibility.Visible;
        await Task.Delay(1000); // the result cards fade in
        p.UpdateLayout();
        save((FrameworkElement)p.Content, "live-results");
        p.Close();
    }
}
