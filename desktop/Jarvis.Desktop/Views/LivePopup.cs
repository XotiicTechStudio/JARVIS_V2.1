using System.IO;
using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Threading;
using Jarvis.Desktop.Controls;
using Jarvis.Desktop.Services;

namespace Jarvis.Desktop.Views;

/// <summary>
/// "JARVIS Live": a small window in the bottom-right corner that pops up while JARVIS works
/// (searching, reading a page, using a tool) and shows the real step, plus a live picture of the
/// page he is on. It hides itself a few seconds after he finishes. Click × to hide it for now.
/// </summary>
public sealed class LivePopup : Window
{
    private static LivePopup? _one;
    private static bool _snoozed;
    private readonly TextBlock _what = new() { Foreground = Brushes.White, FontSize = 14, FontWeight = FontWeights.SemiBold, TextTrimming = TextTrimming.CharacterEllipsis };
    private readonly TextBlock _arg = new() { Foreground = new SolidColorBrush(Color.FromRgb(0xC8, 0xD0, 0xDC)), FontSize = 12, TextTrimming = TextTrimming.CharacterEllipsis, Margin = new Thickness(0, 2, 0, 8) };
    private readonly Image _shot = new() { Stretch = Stretch.UniformToFill, VerticalAlignment = VerticalAlignment.Top };
    private readonly Border _shotBox;
    private readonly ListBox _steps = new() { Background = Brushes.Transparent, BorderThickness = new Thickness(0), Foreground = Brushes.White, FontSize = 11.5, MaxHeight = 90 };
    private readonly DispatcherTimer _hide = new() { Interval = TimeSpan.FromSeconds(8) };

    private LivePopup()
    {
        Title = "JARVIS Live";
        Width = 380; SizeToContent = SizeToContent.Height;
        WindowStyle = WindowStyle.None; AllowsTransparency = true; Background = Brushes.Transparent;
        Topmost = true; ShowInTaskbar = false; ShowActivated = false; ResizeMode = ResizeMode.NoResize;
        var accent = Th.T(Color.FromRgb(0x4F, 0xC3, 0xFF));
        var root = new Border
        {
            CornerRadius = new CornerRadius(12), Padding = new Thickness(14, 10, 14, 12),
            Background = new SolidColorBrush(Color.FromArgb(0xF0, 0x08, 0x0C, 0x16)),
            BorderBrush = new SolidColorBrush(Color.FromArgb(0xC0, accent.R, accent.G, accent.B)), BorderThickness = new Thickness(1.2),
            Effect = new System.Windows.Media.Effects.DropShadowEffect { Color = accent, BlurRadius = 22, ShadowDepth = 0, Opacity = 0.55 },
        };
        var stack = new StackPanel();
        var head = new DockPanel { Margin = new Thickness(0, 0, 0, 6) };
        var close = new Button { Content = "×", Width = 22, Height = 22, Padding = new Thickness(0), Foreground = Brushes.White, Background = Brushes.Transparent, BorderThickness = new Thickness(0), Cursor = System.Windows.Input.Cursors.Hand, ToolTip = "Hide until JARVIS restarts" };
        close.Click += (_, _) => { _snoozed = true; Hide(); };
        DockPanel.SetDock(close, Dock.Right);
        head.Children.Add(close);
        var live = new Border { CornerRadius = new CornerRadius(8), Padding = new Thickness(7, 1, 7, 1), Background = new SolidColorBrush(Color.FromRgb(0xE8, 0x10, 0x2C)), VerticalAlignment = VerticalAlignment.Center, Child = new TextBlock { Text = "● LIVE", Foreground = Brushes.White, FontSize = 10, FontWeight = FontWeights.Bold } };
        head.Children.Add(live);
        head.Children.Add(new TextBlock { Text = "  JARVIS is working", Foreground = new SolidColorBrush(accent), FontWeight = FontWeights.SemiBold, VerticalAlignment = VerticalAlignment.Center });
        stack.Children.Add(head);
        stack.Children.Add(_what);
        stack.Children.Add(_arg);
        _shotBox = new Border { Height = 200, CornerRadius = new CornerRadius(8), ClipToBounds = true, BorderBrush = new SolidColorBrush(Color.FromArgb(0x80, accent.R, accent.G, accent.B)), BorderThickness = new Thickness(1), Child = _shot, Visibility = Visibility.Collapsed, Margin = new Thickness(0, 0, 0, 8) };
        stack.Children.Add(_shotBox);
        stack.Children.Add(_steps);
        root.Child = stack;
        Content = root;
        _hide.Tick += (_, _) => { _hide.Stop(); Hide(); };
        // blink the LIVE tag
        var blink = new System.Windows.Media.Animation.DoubleAnimation(1, 0.35, TimeSpan.FromSeconds(0.8)) { AutoReverse = true, RepeatBehavior = System.Windows.Media.Animation.RepeatBehavior.Forever };
        live.BeginAnimation(OpacityProperty, blink);
    }

    private void Place()
    {
        var wa = SystemParameters.WorkArea;
        UpdateLayout();
        Left = wa.Right - Width - 16;
        Top = wa.Bottom - Math.Max(ActualHeight, 120) - 16;
    }

    private static LivePopup Get() => _one ??= new LivePopup();

    /// <summary>Engine events: chat.tool / voice.tool (steps), live.shot (page picture), *.done.</summary>
    public static void OnEvent(string name, JsonNode? data)
    {
        if (_snoozed || Snapshot.Folder is not null) return;
        switch (name)
        {
            case "chat.tool" or "voice.tool":
            {
                if (data?["state"]?.ToString() != "running") return;
                var p = Get();
                var tool = data?["tool"]?.ToString();
                var args = data?["args"] as JsonObject;
                var arg = args?["query"]?.ToString() ?? args?["url"]?.ToString() ?? args?.FirstOrDefault().Value?.ToString() ?? "";
                p._what.Text = ChatView.ToolLabel(tool) + "…";
                p._arg.Text = arg;
                p._arg.Visibility = arg.Length > 0 ? Visibility.Visible : Visibility.Collapsed;
                if (tool is not ("read_webpage" or "open_website")) p._shotBox.Visibility = Visibility.Collapsed;
                p._steps.Items.Insert(0, $"{DateTime.Now:HH:mm:ss}  {ChatView.ToolLabel(tool)}{(arg.Length > 0 ? ": " + arg : "")}");
                while (p._steps.Items.Count > 6) p._steps.Items.RemoveAt(p._steps.Items.Count - 1);
                p._hide.Stop();
                if (!p.IsVisible) p.Show();
                p.Place();
                break;
            }
            case "live.shot":
            {
                var img = data?["image"]?.ToString() ?? "";
                const string pre = "data:image/png;base64,";
                if (!img.StartsWith(pre) || _one is null) return;
                try
                {
                    var bmp = new BitmapImage();
                    bmp.BeginInit();
                    bmp.CacheOption = BitmapCacheOption.OnLoad;
                    bmp.StreamSource = new MemoryStream(Convert.FromBase64String(img[pre.Length..]));
                    bmp.EndInit();
                    _one._shot.Source = bmp;
                    // scroll down the real page at reading speed, like live video
                    var tt = new TranslateTransform();
                    _one._shot.RenderTransform = tt;
                    double h = 350.0 * bmp.PixelHeight / Math.Max(1, bmp.PixelWidth), travel = Math.Max(0, h - 200);
                    tt.BeginAnimation(TranslateTransform.YProperty, new System.Windows.Media.Animation.DoubleAnimation(0, -travel, TimeSpan.FromSeconds(Math.Max(4, travel / 45)))
                        { BeginTime = TimeSpan.FromSeconds(0.8) });
                    _one._shotBox.Visibility = Visibility.Visible;
                    _one._arg.Text = data?["url"]?.ToString() ?? _one._arg.Text;
                    _one.Place();
                }
                catch (FormatException) { }
                catch (NotSupportedException) { }
                break;
            }
            case "chat.done" or "chat.error" or "voice.done":
                if (_one is { IsVisible: true })
                {
                    _one._what.Text = "Done";
                    _one._hide.Start();
                }
                break;
        }
    }
}
