using System;
using System.Runtime.InteropServices;
using System.Text.Json.Nodes;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using Jarvis.Desktop.Services;

namespace Jarvis.Desktop.Views;

/// <summary>Ctrl+Alt+J: a small type box beside the mouse (after Roamies' ask bar). Type, press
/// Enter; his reply streams in under it. Esc or clicking elsewhere closes it (not mid-reply).
/// It keeps one conversation of its own while the app runs.</summary>
public sealed class AskBar : Window
{
    private static AskBar? _one;
    private static long? _cid;
    private readonly TextBox _input = new();
    private readonly TextBlock _reply = new();
    private readonly ScrollViewer _scroll;
    private long _req = -1;
    private bool _busy;

    private static readonly Color Crimson = Color.FromRgb(0xff, 0x3b, 0x5c);

    private AskBar()
    {
        Title = "Ask JARVIS";
        WindowStyle = WindowStyle.None; AllowsTransparency = true; Background = Brushes.Transparent;
        Topmost = true; ShowInTaskbar = false; ResizeMode = ResizeMode.NoResize;
        SizeToContent = SizeToContent.Height; Width = 420;
        _input.FontSize = 15; _input.Foreground = Brushes.White; _input.CaretBrush = new SolidColorBrush(Crimson);
        _input.Background = Brushes.Transparent; _input.BorderThickness = new Thickness(0);
        _input.Padding = new Thickness(2, 4, 2, 4);
        _reply.TextWrapping = TextWrapping.Wrap; _reply.FontSize = 13.5;
        _reply.Foreground = new SolidColorBrush(Color.FromRgb(0xf3, 0xe6, 0xe9));
        _reply.Margin = new Thickness(0, 6, 0, 0);
        _scroll = new ScrollViewer { Content = _reply, MaxHeight = 260, VerticalScrollBarVisibility = ScrollBarVisibility.Auto,
                                     Visibility = Visibility.Collapsed };
        var hint = new TextBlock { Text = "Ask JARVIS · Enter to send · Esc to close", FontSize = 10.5,
                                   Foreground = new SolidColorBrush(Color.FromRgb(0xa8, 0x8a, 0x90)) };
        var stack = new StackPanel();
        stack.Children.Add(hint);
        stack.Children.Add(_input);
        stack.Children.Add(_scroll);
        Content = new Border
        {
            Background = new SolidColorBrush(Color.FromArgb(0xf2, 0x14, 0x06, 0x0a)),
            BorderBrush = new SolidColorBrush(Crimson), BorderThickness = new Thickness(1.3),
            CornerRadius = new CornerRadius(12), Padding = new Thickness(12, 8, 12, 10),
            Effect = new System.Windows.Media.Effects.DropShadowEffect { Color = Crimson, BlurRadius = 18, ShadowDepth = 0, Opacity = 0.45 },
            Child = stack,
        };
        _input.KeyDown += async (_, e) =>
        {
            if (e.Key == Key.Enter) { e.Handled = true; await Ask(); }
        };
        PreviewKeyDown += (_, e) => { if (e.Key == Key.Escape) { e.Handled = true; Hide(); } };
        Deactivated += (_, _) => { if (!_busy) Hide(); };
        if (Snapshot.Folder is null)
            App.Engine.EventReceived += (n, d) => Dispatcher.BeginInvoke(() => OnEvent(n, d));
    }

    /// <summary>--snapshot: the box with a question and part of a reply, as it looks.</summary>
    public static async Task SnapshotScene(Action<FrameworkElement, string> save)
    {
        if (Snapshot.Folder is null) return;
        var w = new AskBar { Left = -30000, Top = -30000, ShowActivated = false };
        w._input.Text = "where is the save button?";
        w._reply.Text = "It's in the top left, sir. I've put a ring round it on your screen.";
        w._scroll.Visibility = Visibility.Visible;
        w.Show();
        await Task.Delay(300);
        w.UpdateLayout();
        save((FrameworkElement)w.Content, "ask-bar");
        w.Close();
    }

    /// <summary>Open it beside the mouse (on whichever monitor the mouse is).</summary>
    public static void Open()
    {
        var w = _one ??= new AskBar();
        GetCursorPos(out var p);
        var src = PresentationSource.FromVisual(Application.Current.MainWindow ?? w);
        double sx = 1, sy = 1;
        if (src?.CompositionTarget is not null) { sx = src.CompositionTarget.TransformFromDevice.M11; sy = src.CompositionTarget.TransformFromDevice.M22; }
        double x = p.X * sx + 16, y = p.Y * sy + 18;
        var wa = SystemParameters.VirtualScreenWidth + SystemParameters.VirtualScreenLeft;
        if (x + w.Width > wa) x = wa - w.Width - 8;
        w.Left = x; w.Top = y;
        w.Show();
        w.Activate();
        w._input.Focus();
        w._input.SelectAll();
    }

    private async Task Ask()
    {
        var text = _input.Text.Trim();
        if (text.Length == 0 || _busy) return;
        _busy = true;
        _reply.Text = "…";
        _scroll.Visibility = Visibility.Visible;
        try
        {
            _cid ??= (await App.Engine.Call("chat.new"))!.GetValue<long>();
            var (rid, reply) = App.Engine.Send("chat.send", new { conversation_id = _cid, text });
            _req = rid;
            _input.Clear();
            await reply;
        }
        catch (EngineException ex) { _reply.Text = "I couldn't answer: " + ex.Message; _busy = false; }
    }

    private void OnEvent(string name, JsonNode? data)
    {
        if (!_busy || !name.StartsWith("chat.")) return;
        if (data?["request"] is not JsonValue v || !v.TryGetValue<long>(out var rid) || rid != _req) return;
        if (name == "chat.chunk")
        {
            _reply.Text = (_reply.Text == "…" ? "" : _reply.Text) + data["text"];
            _scroll.ScrollToEnd();
        }
        else if (name == "chat.done") _busy = false;
        else if (name == "chat.error") { _reply.Text = "I couldn't answer: " + data["message"]; _busy = false; }
    }

    [StructLayout(LayoutKind.Sequential)] private struct POINT { public int X, Y; }
    [DllImport("user32.dll")] private static extern bool GetCursorPos(out POINT p);
}
