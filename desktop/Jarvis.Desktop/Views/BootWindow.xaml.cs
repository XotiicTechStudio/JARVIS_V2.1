using Jarvis.Desktop.Controls;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Animation;

namespace Jarvis.Desktop.Views;

/// <summary>
/// See-through start-up screen. Each checklist line ticks only when the engine reports that
/// real start-up step (boot events); unreported steps end as "not reported", never a fake tick.
/// </summary>
public partial class BootWindow : Window
{
    private static readonly (string Key, string Label)[] Steps =
    {
        ("core", "Initializing core systems"), ("audit", "Verifying audit chain"),
        ("ai", "Loading AI model"), ("memory", "Connecting to memory"),
        ("agents", "Starting agent network"), ("monitor", "System monitor"),
        ("health", "Health checks"),
    };

    private readonly Dictionary<string, (TextBlock Icon, TextBlock Text)> _rows = new();
    private int _done;
    private bool _fast;

    public BootWindow()
    {
        InitializeComponent();
        Th.TintTree(this);  // the colours written in the XAML follow the theme
        foreach (var (key, label) in Steps)
        {
            var icon = new TextBlock { Text = "", Style = (Style)FindResource("Icon"), FontSize = 14, Foreground = (Brush)FindResource("Muted"), Width = 24 };
            var text = new TextBlock { Text = label + "…", Style = (Style)FindResource("Body"), Foreground = (Brush)FindResource("Muted"), FontSize = 13.5 };
            var row = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 4, 0, 4), Opacity = 0.55 };
            row.Children.Add(icon);
            row.Children.Add(text);
            Checklist.Children.Add(row);
            _rows[key] = (icon, text);
        }
        var v = App.Info?["version"]?.ToString();
        Version.Text = $"v{(string.IsNullOrEmpty(v) ? "0.2" : v)} · runs locally";
        MouseDown += (_, _) => _fast = true;
        KeyDown += (_, e) => { if (e.Key is Key.Escape or Key.Space or Key.Enter) _fast = true; };
        Loaded += (_, _) => Intro();
    }

    private void Intro()
    {
        var fade = new DoubleAnimation(0, 1, TimeSpan.FromMilliseconds(App.Prefs.ReducedMotion ? 150 : 600));
        Root.BeginAnimation(OpacityProperty, fade);
        if (!App.Prefs.ReducedMotion)
        {
            var ease = new CubicEase { EasingMode = EasingMode.EaseOut };
            TitleScale.BeginAnimation(ScaleTransform.ScaleXProperty, new DoubleAnimation(1.08, 1, TimeSpan.FromMilliseconds(1400)) { EasingFunction = ease });
            TitleScale.BeginAnimation(ScaleTransform.ScaleYProperty, new DoubleAnimation(1.08, 1, TimeSpan.FromMilliseconds(1400)) { EasingFunction = ease });
            Core.BeginAnimation(Controls.Reactor.PowerProperty, new DoubleAnimation(0.2, 1, TimeSpan.FromMilliseconds(1500)) { EasingFunction = ease });
            CoreBloom.BeginAnimation(Controls.Reactor.PowerProperty, new DoubleAnimation(0.2, 1, TimeSpan.FromMilliseconds(1500)) { EasingFunction = ease });
        }
        else { Core.Power = 1; CoreBloom.Power = 1; }
        if (App.Prefs.BootSound) Services.Sounds.Play(App.Home, "power", App.Prefs.PowerChoice, App.Prefs.Volume);
    }

    public void Step(string key, string text, bool ok)
    {
        if (!_rows.TryGetValue(key, out var row)) return;
        row.Icon.Text = ok ? "" : "";               // check / warning
        row.Icon.Foreground = (Brush)FindResource(ok ? "Accent" : "Warn");
        row.Text.Text = text;
        row.Text.Foreground = (Brush)FindResource(ok ? "Text" : "Warn");
        ((FrameworkElement)row.Icon.Parent).Opacity = 1;
        _done++;
        SetProgress((double)_done / Steps.Length);
        Status.Text = text;
        if (App.Prefs.StepSound) Services.Sounds.Play(App.Home, "tick", App.Prefs.TickChoice, App.Prefs.Volume * 8 / 10);
    }

    private void SetProgress(double p)
    {
        var width = ((FrameworkElement)Bar.Parent).ActualWidth * Math.Clamp(p, 0, 1);
        Bar.BeginAnimation(WidthProperty, new DoubleAnimation(width, TimeSpan.FromMilliseconds(350)));
        Core.Progress = p;
        CoreBloom.Progress = p;
        Percent.Text = $"{p * 100:0}%";
    }

    public void Fail(string message)
    {
        Status.Text = message;
        Status.Foreground = (Brush)FindResource("Bad");
        Core.Color = CoreBloom.Color = Th.T(Color.FromRgb(0xFF, 0x5A, 0x6E));
        MouseDown += (_, _) => Application.Current.Shutdown(1);
    }

    public async Task FinishAsync()
    {
        foreach (var (key, _) in Steps)
            if (_rows[key].Icon.Text == "")
            {
                _rows[key].Text.Text += " (not reported)";
                ((FrameworkElement)_rows[key].Icon.Parent).Opacity = 0.8;
            }
        SetProgress(1);
        Status.Text = "Welcome back, sir.";
        if (App.Prefs.ReadySound) Services.Sounds.Play(App.Home, "ready", App.Prefs.ReadyChoice, App.Prefs.Volume);
        await Task.Delay(_fast || App.Prefs.ReducedMotion ? 250 : 1300);
        var fade = new DoubleAnimation(0, TimeSpan.FromMilliseconds(450));
        var done = new TaskCompletionSource();
        fade.Completed += (_, _) => done.TrySetResult();
        Root.BeginAnimation(OpacityProperty, fade);
        await done.Task;
        Close();
    }
}
