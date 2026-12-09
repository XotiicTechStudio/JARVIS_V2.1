using System.Windows;
using System.Windows.Media;
using System.Windows.Media.Effects;
using Jarvis.Desktop.Services;

namespace Jarvis.Desktop.Controls;

/// <summary>A colour theme. The app is drawn in "arc blue"; a theme moves every blue to its own
/// hue (status colours like green OK and orange warnings are left alone), sets how strong the
/// colour is, how black the backgrounds are and how much things glow.</summary>
public sealed record ThemeSpec(string Key, string Name, double Hue, double Sat, double Bg, double Glow, string Swatch);

public static class Th
{
    public const string Default = "crimson";

    /// <summary>Built-in templates (hue in degrees; sat/bg/glow are 0-2 multipliers).</summary>
    public static readonly ThemeSpec[] Templates =
    {
        new("crimson", "Crimson", 352, 1.05, 0.12, 1.0, "#E0203A"),
        new("arc", "Arc Blue", 205, 1.0, 1.0, 1.0, "#38B6FF"),
        new("emerald", "Emerald", 148, 0.95, 0.4, 1.0, "#22D88A"),
        new("gold", "Gold", 40, 1.0, 0.3, 1.0, "#FFB52E"),
        new("violet", "Violet", 278, 1.0, 0.6, 1.0, "#A866FF"),
        new("ember", "Ember", 18, 1.1, 0.3, 1.1, "#FF6A2A"),
        new("stealth", "Stealth", 205, 0.12, 0.2, 0.5, "#B8C0CC"),
    };

    public static double Hue { get; private set; } = 205;
    public static double Sat { get; private set; } = 1;
    public static double Bg { get; private set; } = 1;
    public static double Glow { get; private set; } = 1;
    public static bool Identity => Math.Abs(Hue - 205) < 0.5 && Math.Abs(Sat - 1) < 0.01 && Math.Abs(Bg - 1) < 0.01;

    /// <summary>Reads the theme from ui.json (template, then any custom tweaks).</summary>
    public static void Load()
    {
        var key = PrefsStore.Str("theme", Default);
        var t = Templates.FirstOrDefault(x => x.Key == key) ?? Templates[0];
        Hue = PrefsStore.Dbl("theme_hue", t.Hue);
        Sat = Math.Clamp(PrefsStore.Dbl("theme_sat", t.Sat), 0, 2);
        Bg = Math.Clamp(PrefsStore.Dbl("theme_bg", t.Bg), 0, 2);
        Glow = Math.Clamp(PrefsStore.Dbl("theme_glow", t.Glow), 0, 2);
    }

    /// <summary>The theme's version of an arc-blue colour (other colours unchanged).</summary>
    public static Color T(Color c)
    {
        if (Identity) return c;
        RgbToHsv(c, out var h, out var s, out var v);
        if (h < 178 || h > 252 || s < 0.08) return c;               // not one of the blues
        var nh = (Hue + (h - 205) * 0.4 + 360) % 360;               // keep small variations
        var ns = Math.Clamp(s * (v < 0.32 ? Bg : Sat), 0, 1);      // backgrounds: Bg sets how black
        return HsvToRgb(c.A, nh, ns, v);
    }

    public static Color T(byte r, byte g, byte b) => T(Color.FromRgb(r, g, b));

    /// <summary>Reloads the theme file with every colour in it recoloured (styles and templates
    /// included), replacing the built-in copy. Falls back to the plain file on any problem.</summary>
    public static void ApplyThemeFile(ResourceDictionary app)
    {
        if (Identity) return;
        try
        {
            using var s = typeof(Th).Assembly.GetManifestResourceStream("Theme.xaml.txt");
            if (s is null) return;
            var xaml = new System.IO.StreamReader(s).ReadToEnd();
            xaml = System.Text.RegularExpressions.Regex.Replace(xaml, @"#([0-9A-Fa-f]{8}|[0-9A-Fa-f]{6})\b", m =>
            {
                var c = (Color)ColorConverter.ConvertFromString(m.Value);
                var t = T(c);
                return $"#{t.A:X2}{t.R:X2}{t.G:X2}{t.B:X2}";
            });
            // loose XAML must name the assembly of our own controls
            var asm = typeof(Th).Assembly.GetName().Name;
            xaml = System.Text.RegularExpressions.Regex.Replace(xaml, "clr-namespace:([\\w.]+)\"", $"clr-namespace:$1;assembly={asm}\"");
            var dict = (ResourceDictionary)System.Windows.Markup.XamlReader.Parse(xaml);
            foreach (var k in dict.Keys.Cast<object>().ToList())
                if (dict[k] is DropShadowEffect e)
                    dict[k] = new DropShadowEffect { Color = e.Color, BlurRadius = e.BlurRadius, ShadowDepth = e.ShadowDepth, Opacity = Math.Clamp(e.Opacity * Glow, 0, 1) };
            app.MergedDictionaries.Clear();
            app.MergedDictionaries.Add(dict);
        }
        catch (Exception ex) { App.Log("theme: " + ex.Message); }
    }

    /// <summary>Recolours a resource dictionary (and the ones merged into it) once at start.</summary>
    public static void Apply(ResourceDictionary d)
    {
        foreach (var m in d.MergedDictionaries) Apply(m);
        foreach (var k in d.Keys.Cast<object>().ToList())
        {
            var v = d[k];
            object? n = v switch
            {
                Color c => T(c),
                Brush b => Tint(b),
                DropShadowEffect e => new DropShadowEffect { Color = T(e.Color), BlurRadius = e.BlurRadius, ShadowDepth = e.ShadowDepth, Opacity = Math.Clamp(e.Opacity * Glow, 0, 1), Direction = e.Direction },
                _ => null,
            };
            if (n is not null) d[k] = n;
        }
    }

    /// <summary>The theme's copy of a brush (solid or gradient).</summary>
    public static Brush Tint(Brush b)
    {
        switch (b)
        {
            case SolidColorBrush s:
                return Freeze(new SolidColorBrush(T(s.Color)) { Opacity = s.Opacity });
            case GradientBrush g:
                var copy = g.CloneCurrentValue();
                foreach (var stop in copy.GradientStops) stop.Color = T(stop.Color);
                return Freeze(copy);
            default:
                return b;
        }
    }

    /// <summary>Recolours the colours written in a window's XAML. Call right after
    /// InitializeComponent (before code adds its own, already themed, colours).</summary>
    public static void TintTree(DependencyObject root)
    {
        if (Identity) return;
        Visit(root);
        static void Visit(object o)
        {
            if (o is FrameworkElement fe)
            {
                foreach (var p in new[] { System.Windows.Controls.Control.BackgroundProperty, System.Windows.Controls.Control.ForegroundProperty, System.Windows.Controls.Control.BorderBrushProperty,
                                          System.Windows.Controls.Border.BackgroundProperty, System.Windows.Controls.Border.BorderBrushProperty,
                                          System.Windows.Controls.TextBlock.ForegroundProperty, System.Windows.Controls.Panel.BackgroundProperty,
                                          System.Windows.Shapes.Shape.FillProperty, System.Windows.Shapes.Shape.StrokeProperty })
                {
                    if (p.OwnerType.IsInstanceOfType(fe) || fe.GetType().IsSubclassOf(p.OwnerType))
                    {
                        var src = DependencyPropertyHelper.GetValueSource(fe, p).BaseValueSource;
                        if (src == BaseValueSource.Local && fe.GetValue(p) is Brush b) fe.SetValue(p, Tint(b));
                    }
                }
                if (fe.Effect is DropShadowEffect e && DependencyPropertyHelper.GetValueSource(fe, UIElement.EffectProperty).BaseValueSource == BaseValueSource.Local)
                    fe.Effect = new DropShadowEffect { Color = T(e.Color), BlurRadius = e.BlurRadius, ShadowDepth = e.ShadowDepth, Opacity = Math.Clamp(e.Opacity * Glow, 0, 1) };
            }
            if (o is DependencyObject d)
                foreach (var child in LogicalTreeHelper.GetChildren(d)) Visit(child);
        }
    }

    private static T2 Freeze<T2>(T2 f) where T2 : Freezable { if (f.CanFreeze) f.Freeze(); return f; }

    private static void RgbToHsv(Color c, out double h, out double s, out double v)
    {
        double r = c.R / 255.0, g = c.G / 255.0, b = c.B / 255.0;
        double max = Math.Max(r, Math.Max(g, b)), min = Math.Min(r, Math.Min(g, b)), d = max - min;
        v = max;
        s = max <= 0 ? 0 : d / max;
        if (d <= 0) { h = 0; return; }
        h = max == r ? 60 * (((g - b) / d) % 6) : max == g ? 60 * ((b - r) / d + 2) : 60 * ((r - g) / d + 4);
        if (h < 0) h += 360;
    }

    private static Color HsvToRgb(byte a, double h, double s, double v)
    {
        double c = v * s, x = c * (1 - Math.Abs(h / 60 % 2 - 1)), m = v - c;
        (double r, double g, double b) = (h / 60) switch
        {
            < 1 => (c, x, 0.0), < 2 => (x, c, 0.0), < 3 => (0.0, c, x),
            < 4 => (0.0, x, c), < 5 => (x, 0.0, c), _ => (c, 0.0, x),
        };
        return Color.FromArgb(a, (byte)Math.Round((r + m) * 255), (byte)Math.Round((g + m) * 255), (byte)Math.Round((b + m) * 255));
    }
}
