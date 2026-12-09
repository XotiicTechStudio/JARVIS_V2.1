using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using Jarvis.Desktop.Controls;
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
        var root = new DockPanel { LastChildFill = true };
        var bar = Buttons();
        DockPanel.SetDock(bar, Dock.Bottom);
        root.Children.Add(bar);
        root.Children.Add(_orb);
        Content = root;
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
        Width = size * 1.45;
        Height = size * 1.45 + 48 + 34;
    }

    /// <summary>Always-visible buttons under the orb (no right-click needed).</summary>
    private StackPanel Buttons()
    {
        var bar = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Center, Height = 34 };
        void Add(string glyph, string tip, Action act)
        {
            var b = new Button
            {
                Content = new TextBlock { Text = glyph, FontFamily = new FontFamily("Segoe MDL2 Assets"), FontSize = 13, Foreground = new SolidColorBrush(Th.T(Color.FromRgb(0x9F, 0xDD, 0xFF))) },
                ToolTip = tip, Width = 28, Height = 28, Margin = new Thickness(2, 3, 2, 3), Cursor = Cursors.Hand,
                Background = new SolidColorBrush(Th.T(Color.FromArgb(190, 4, 16, 34))),
                BorderBrush = new SolidColorBrush(Th.T(Color.FromArgb(0x90, 0x38, 0xB6, 0xFF))), BorderThickness = new Thickness(1),
            };
            b.Template = RoundTemplate();
            b.Click += (_, _) => act();
            bar.Children.Add(b);
        }
        Add("", "Stop talking", () => _ = Interrupt());
        Add("", "Open chat", () => Shell.Open("chat"));
        Add("", "Assistant", () => Shell.Open("assistant"));
        Add("", "Reactor hub", Shell.ShowReactor);
        Add("", "More (size, hide…)", ShowMenu);
        return bar;
    }

    private static ControlTemplate RoundTemplate()
    {
        var t = new ControlTemplate(typeof(Button));
        var border = new FrameworkElementFactory(typeof(Border));
        border.SetValue(Border.CornerRadiusProperty, new CornerRadius(14));
        border.SetBinding(Border.BackgroundProperty, new System.Windows.Data.Binding("Background") { RelativeSource = System.Windows.Data.RelativeSource.TemplatedParent });
        border.SetBinding(Border.BorderBrushProperty, new System.Windows.Data.Binding("BorderBrush") { RelativeSource = System.Windows.Data.RelativeSource.TemplatedParent });
        border.SetBinding(Border.BorderThicknessProperty, new System.Windows.Data.Binding("BorderThickness") { RelativeSource = System.Windows.Data.RelativeSource.TemplatedParent });
        var cp = new FrameworkElementFactory(typeof(ContentPresenter));
        cp.SetValue(HorizontalAlignmentProperty, HorizontalAlignment.Center);
        cp.SetValue(VerticalAlignmentProperty, VerticalAlignment.Center);
        border.AppendChild(cp);
        t.VisualTree = border;
        return t;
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
        if (_state is "speaking" or "thinking" or "awake") await Interrupt();
        else
        {
            _orb.Status = "Listening… go ahead";
            try { await App.Engine.Call("voice.listen"); } catch (EngineException) { }
        }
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
            case "voice.pc":
                _orb.SetEar(data?["on"]?.GetValue<bool>() == true, data?["level"]?.GetValue<double>() ?? 0, data?["device"]?.ToString() ?? "");
                break;
        }
    }

    public void SetState(string state, string? error = null)
    {
        _state = state;
        _orb.State = state;
        _orb.Problem = state == "error";
        _orb.Off = state == "off";
        if (state == "awake") _orb.Flash();
        _orb.Status = state switch
        {
            "listening" or "idle" => "Standby: say “Jarvis”",
            "follow" => "Still listening (5 s)…",
            "awake" => "Yes, sir?",
            "hearing" => "Hearing you…",
            "thinking" => "Thinking…",
            "speaking" => "Speaking (click to stop)",
            "error" => "Mic problem" + (error is null ? "" : ": " + error),
            "off" => "Voice off",
            _ => "Online",
        };
    }
}

/// <summary>The orb's look: a small copy of the hub's living arc reactor (halo, glowing
/// rings, breathing when idle, fast spin when thinking, pulsing when he talks).</summary>
public sealed class OrbVisual : Grid
{
    public double Radius { get => _radius; set { _radius = value; Layout(); } }
    public string Status { get => _status.Text; set { _status.Text = value; _statusBox.Visibility = value.Length > 0 ? Visibility.Visible : Visibility.Collapsed; } }
    public string State = "idle";
    public bool Problem, Off;

    private double _radius = 60, _t, _flash;
    private TimeSpan _last;
    private readonly GlowReactor _core = new() { IsHitTestVisible = false };
    private readonly System.Windows.Shapes.Ellipse _halo = new() { IsHitTestVisible = false };
    private readonly System.Windows.Shapes.Ellipse _hit = new() { Fill = new SolidColorBrush(Th.T(Color.FromArgb(1, 0, 0, 0))) };
    private readonly ScaleTransform _haloScale = new(1, 1);
    private readonly TextBlock _status = new() { Foreground = Brushes.White, FontSize = 11.5, FontWeight = FontWeights.SemiBold, TextTrimming = TextTrimming.CharacterEllipsis, HorizontalAlignment = HorizontalAlignment.Center };
    private readonly Border _statusBox;
    private readonly TextBlock _ear = new() { Foreground = new SolidColorBrush(Th.T(Color.FromRgb(0x9F, 0xE8, 0xB0))), FontSize = 10.5, HorizontalAlignment = HorizontalAlignment.Center, Margin = new Thickness(0, 2, 0, 0), Visibility = Visibility.Collapsed, IsHitTestVisible = false };

    /// <summary>The Discord ear readout under the status: device and a words-only level.</summary>
    public void SetEar(bool on, double level, string device)
    {
        _ear.Visibility = on ? Visibility.Visible : Visibility.Collapsed;
        var bars = (int)Math.Round(Math.Clamp(level, 0, 1) * 5);
        _ear.Text = "🎧 " + (device.Length > 18 ? device[..18] + "…" : device) + "  " + new string('▮', bars) + new string('▯', 5 - bars);
    }
    private readonly Grid _stage = new();

    public OrbVisual()
    {
        RowDefinitions.Add(new RowDefinition());
        RowDefinitions.Add(new RowDefinition { Height = new GridLength(48) });
        var glow = new RadialGradientBrush();
        glow.GradientStops.Add(new GradientStop(Th.T(Color.FromArgb(0x70, 0x2A, 0xA8, 0xFF)), 0));
        glow.GradientStops.Add(new GradientStop(Th.T(Color.FromArgb(0x28, 0x1E, 0x7C, 0xFF)), 0.55));
        glow.GradientStops.Add(new GradientStop(Th.T(Color.FromArgb(0x00, 0x1E, 0x7C, 0xFF)), 1));
        _halo.Fill = glow;
        _halo.RenderTransform = _haloScale;
        _halo.RenderTransformOrigin = new Point(0.5, 0.5);
        foreach (var e in new FrameworkElement[] { _halo, _core, _hit })
        {
            e.HorizontalAlignment = HorizontalAlignment.Center;
            e.VerticalAlignment = VerticalAlignment.Center;
            _stage.Children.Add(e);
        }
        Children.Add(_stage);
        _statusBox = new Border
        {
            Child = _status, Background = new SolidColorBrush(Th.T(Color.FromArgb(160, 2, 10, 24))), CornerRadius = new CornerRadius(9),
            Padding = new Thickness(9, 2, 9, 3), HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Top,
            BorderBrush = new SolidColorBrush(Th.T(Color.FromArgb(0x60, 0x38, 0xB6, 0xFF))), BorderThickness = new Thickness(1), IsHitTestVisible = false,
        };
        var under = new StackPanel { HorizontalAlignment = HorizontalAlignment.Center };
        under.Children.Add(_statusBox);
        under.Children.Add(_ear);
        SetRow(under, 1);
        Children.Add(under);
        Layout();
        CompositionTarget.Rendering += Tick;
        Unloaded += (_, _) => CompositionTarget.Rendering -= Tick;
    }

    public void Flash() => _flash = 1;

    private void Layout()
    {
        _core.Width = _core.Height = _radius * 2.4;
        _halo.Width = _halo.Height = _radius * 3.3;
        _hit.Width = _hit.Height = _radius * 2.4;
        _statusBox.MaxWidth = _radius * 4;
    }

    private void Tick(object? s, EventArgs e)
    {
        var now = ((RenderingEventArgs)e).RenderingTime;
        var dt = _last == TimeSpan.Zero ? 0 : Math.Min(0.1, (now - _last).TotalSeconds);
        _last = now;
        _t += dt;
        _flash = Math.Max(0, _flash - dt * 1.4);
        double speed, power, halo;
        switch (State)
        {
            case "thinking":
                speed = 3.4; power = 0.95 + 0.05 * Math.Sin(_t * 7); halo = 1.08 + 0.04 * Math.Sin(_t * 7);
                break;
            case "speaking":
                var talk = Math.Abs(Math.Sin(_t * 8.3) * Math.Sin(_t * 3.1 + 1));
                speed = 1.7; power = 0.82 + 0.18 * talk; halo = 1.0 + 0.12 * talk;
                break;
            case "hearing": // you are talking to him: bright, steady, quick ripple
                speed = 1.8; power = 0.97 + 0.05 * Math.Sin(_t * 10); halo = 1.13 + 0.03 * Math.Sin(_t * 10);
                break;
            case "awake":
                speed = 2.2; power = 1; halo = 1.1;
                break;
            default:
                var breath = (Math.Sin(_t * 1.5) + 1) / 2;
                speed = State is "listening" or "follow" ? 0.9 : 0.7; power = 0.78 + 0.17 * breath; halo = 0.95 + 0.07 * breath;
                break;
        }
        power = Math.Min(1.2, power + 0.35 * _flash);
        halo += 0.25 * _flash;
        if (Off) { speed = 0.3; power = 0.5; halo = 0.85; }
        if (Reactor.ReducedMotion) { power = Math.Max(power, 0.85); halo = 1; }
        _core.Speed = speed;
        _core.Power = power;
        _core.Color = Problem ? Th.T(Color.FromRgb(0xFF, 0x6A, 0x6A)) : Th.T(Color.FromRgb(0x45, 0xC8, 0xFF));
        _haloScale.ScaleX = _haloScale.ScaleY = halo;
        _halo.Opacity = Math.Clamp(0.55 + 0.45 * (power - 0.75) / 0.45, 0.3, 1);
    }
}
