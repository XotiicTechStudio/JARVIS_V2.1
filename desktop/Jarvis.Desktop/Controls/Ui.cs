using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Effects;
using System.Windows.Shapes;
using System.Windows.Controls.Primitives;

namespace Jarvis.Desktop.Controls;

/// <summary>Small builders so every page shares the same HUD look.</summary>
public static class Ui
{
    private static T R<T>(string key) => (T)Application.Current.FindResource(key);
    public static Brush B(string key) => R<Brush>(key);

    /// <summary>Reloads <paramref name="owner"/> whenever the engine says something it shows
    /// changed (by voice, chat or another window). No areas = reload on every change.</summary>
    public static void Refresh(FrameworkElement owner, Func<Task> reload, params string[] areas)
    {
        void On(string name, JsonNode? data)
        {
            if (name != "changed" || !owner.IsLoaded) return;
            var area = data?["area"]?.ToString() ?? "";
            if (areas.Length > 0 && !areas.Contains(area)) return;
            owner.Dispatcher.BeginInvoke(async () => { try { await reload(); } catch (Exception) { } });
        }
        owner.Loaded += (_, _) => { App.Engine.EventReceived -= On; App.Engine.EventReceived += On; };
        owner.Unloaded += (_, _) => App.Engine.EventReceived -= On;
    }

    public static TextBlock Text(string text, string style = "Body", double? size = null, string? brush = null, bool wrap = false, FontWeight? weight = null)
    {
        var t = new TextBlock { Text = Services.Brand.Say(text), Style = R<Style>(style) };
        if (size is double s) t.FontSize = s;
        if (brush is not null) t.Foreground = B(brush);
        if (wrap) { t.TextWrapping = TextWrapping.Wrap; t.TextTrimming = TextTrimming.None; }
        if (weight is FontWeight w) t.FontWeight = w;
        return t;
    }

    public static TextBlock Icon(string glyph, double size = 16, string brush = "Accent", bool glow = true)
    {
        var t = new TextBlock { Text = glyph, Style = R<Style>("Icon"), FontSize = size, Foreground = B(brush) };
        if (glow) t.Effect = R<Effect>("SoftGlow");
        return t;
    }

    /// <summary>Big chrome page title with a subtitle and optional right-side content.</summary>
    public static FrameworkElement Header(string title, string subtitle, UIElement? right = null)
    {
        var g = new Grid { Margin = new Thickness(4, 0, 0, 12) };
        var st = new StackPanel();
        st.Children.Add(new TextBlock { Text = title, FontFamily = R<FontFamily>("Display"), FontSize = 28, FontWeight = FontWeights.SemiBold, Foreground = B("Chrome"), Effect = R<Effect>("TextGlow") });
        st.Children.Add(Text(subtitle, "Small", 13, "Text2"));
        g.Children.Add(st);
        if (right is not null)
        {
            if (right is FrameworkElement fe) { fe.HorizontalAlignment = HorizontalAlignment.Right; fe.VerticalAlignment = VerticalAlignment.Center; }
            g.Children.Add(right);
        }
        return g;
    }

    /// <summary>HUD panel with a title row (optional right-side element) and content.</summary>
    public static HudPanel Section(string title, UIElement content, UIElement? right = null, string? glyph = null)
    {
        var dock = new DockPanel();
        var head = new Grid { Margin = new Thickness(0, 0, 0, 10) };
        var left = new StackPanel { Orientation = Orientation.Horizontal };
        if (glyph is not null) { var i = Icon(glyph, 15); i.Margin = new Thickness(0, 0, 8, 0); left.Children.Add(i); }
        left.Children.Add(Text(title, "PanelTitle"));
        head.Children.Add(left);
        if (right is FrameworkElement fe) { fe.HorizontalAlignment = HorizontalAlignment.Right; fe.VerticalAlignment = VerticalAlignment.Center; head.Children.Add(fe); }
        DockPanel.SetDock(head, Dock.Top);
        dock.Children.Add(head);
        dock.Children.Add(content);
        return new HudPanel { Child = dock, Margin = new Thickness(0, 0, 10, 10) };
    }

    /// <summary>Honest empty state: what will appear here and when.</summary>
    public static FrameworkElement Empty(string glyph, string title, string text, string? tag = null)
    {
        var st = new StackPanel { HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center, MaxWidth = 420, Margin = new Thickness(10, 18, 10, 18) };
        var ring = new Grid { Width = 74, Height = 74, HorizontalAlignment = HorizontalAlignment.Center };
        ring.Children.Add(new Ellipse { Stroke = B("Edge"), StrokeThickness = 1.5, Fill = new SolidColorBrush(Th.T(Color.FromArgb(0x40, 0x1F, 0x6F, 0xE0))), Effect = R<Effect>("SoftGlow") });
        var ic = Icon(glyph, 30);
        ic.HorizontalAlignment = HorizontalAlignment.Center;
        ring.Children.Add(ic);
        st.Children.Add(ring);
        var t = Text(title, "PanelTitle", 16);
        t.HorizontalAlignment = HorizontalAlignment.Center;
        t.Margin = new Thickness(0, 12, 0, 4);
        st.Children.Add(t);
        var body = Text(text, "Small", 12.5, "Text2", wrap: true);
        body.TextAlignment = TextAlignment.Center;
        st.Children.Add(body);
        if (tag is not null)
        {
            var p = Tag(tag, "Accent");
            p.HorizontalAlignment = HorizontalAlignment.Center;
            p.Margin = new Thickness(0, 12, 0, 0);
            st.Children.Add(p);
        }
        return st;
    }

    public static Border Tag(string text, string brush = "Accent")
    {
        var b = (SolidColorBrush)B(brush);
        return new Border
        {
            CornerRadius = new CornerRadius(10), Padding = new Thickness(10, 3, 10, 3),
            Background = new SolidColorBrush(Th.T(Color.FromArgb(0x30, b.Color.R, b.Color.G, b.Color.B))),
            BorderBrush = new SolidColorBrush(Th.T(Color.FromArgb(0x90, b.Color.R, b.Color.G, b.Color.B))), BorderThickness = new Thickness(1),
            Child = Text(text, "Small", 11, brush), HorizontalAlignment = HorizontalAlignment.Left,
        };
    }

    /// <summary>Stat tile: label, big glowing value, small note.</summary>
    public static HudPanel Stat(string label, string value, string note = "", string brush = "Text", string? glyph = null)
    {
        var st = new StackPanel();
        var top = new StackPanel { Orientation = Orientation.Horizontal };
        if (glyph is not null) { var i = Icon(glyph, 14); i.Margin = new Thickness(0, 0, 6, 0); top.Children.Add(i); }
        top.Children.Add(Text(label.ToUpperInvariant(), "Small", 11, "Text2"));
        st.Children.Add(top);
        var v = new TextBlock { Text = value, FontFamily = R<FontFamily>("Display"), FontSize = 26, FontWeight = FontWeights.SemiBold, Foreground = B(brush), Effect = R<Effect>("SoftGlow"), Margin = new Thickness(0, 4, 0, 0) };
        st.Children.Add(v);
        if (note.Length > 0) st.Children.Add(Text(note, "Small", 11.5, "Muted"));
        return new HudPanel { Child = st, Margin = new Thickness(0, 0, 10, 10), Padding = new Thickness(16, 12, 16, 12), Tag = v };
    }

    public static void SetStat(HudPanel stat, string value) => ((TextBlock)stat.Tag).Text = value;

    public static Button Button(string text, string? glyph = null, bool primary = false, RoutedEventHandler? click = null, string? tip = null)
    {
        object content = text;
        if (glyph is not null)
        {
            var sp = new StackPanel { Orientation = Orientation.Horizontal };
            var i = Icon(glyph, 13, primary ? "Text" : "Accent", glow: false);
            i.Margin = new Thickness(0, 0, 8, 0);
            sp.Children.Add(i);
            sp.Children.Add(new TextBlock { Text = text, VerticalAlignment = VerticalAlignment.Center });
            content = sp;
        }
        var b = new Button { Content = content, Style = R<Style>(primary ? "PrimaryButton" : "GlowButton"), Margin = new Thickness(0, 0, 8, 0) };
        if (click is not null) b.Click += click;
        if (tip is not null) { b.ToolTip = tip; ToolTipService.SetShowOnDisabled(b, true); }
        return b;
    }

    public static TextBox Input(string placeholder, int maxLength = 2000)
    {
        var t = new TextBox { Style = R<Style>("GlowInput"), MaxLength = maxLength, Tag = placeholder };
        t.ToolTip = placeholder;
        return t;
    }

    /// <summary>Table header row with fixed column widths (0 = star).</summary>
    public static Grid Row(double[] widths, params UIElement[] cells)
    {
        var g = new Grid { Margin = new Thickness(0, 3, 0, 3) };
        foreach (var w in widths)
            g.ColumnDefinitions.Add(new ColumnDefinition { Width = w <= 0 ? new GridLength(1, GridUnitType.Star) : new GridLength(w) });
        for (int i = 0; i < cells.Length && i < widths.Length; i++)
        {
            Grid.SetColumn(cells[i], i);
            if (cells[i] is FrameworkElement fe) fe.VerticalAlignment = VerticalAlignment.Center;
            g.Children.Add(cells[i]);
        }
        return g;
    }

    public static Grid HeaderRow(double[] widths, params string[] titles) =>
        Row(widths, titles.Select(t => (UIElement)Text(t.ToUpperInvariant(), "Small", 10.5, "Accent", weight: FontWeights.SemiBold)).ToArray());

    public static Rectangle Line() => new() { Height = 1, Fill = new SolidColorBrush(Th.T(Color.FromArgb(0x40, 0x2E, 0x8B, 0xFF))), Margin = new Thickness(0, 4, 0, 4) };

    public static ScrollViewer Scroll(UIElement content) => new() { Content = content, VerticalScrollBarVisibility = ScrollBarVisibility.Auto, HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled };

    /// <summary>Lays children out as a grid of equal columns.</summary>
    public static UniformGrid Columns(int n, params UIElement[] children)
    {
        var u = new UniformGrid { Columns = n, Rows = 0 };
        foreach (var c in children) u.Children.Add(c);
        return u;
    }

    public static string Bytes(double? b)
    {
        if (b is not double v) return "n/a";
        string[] u = { "B", "KB", "MB", "GB", "TB" };
        int i = 0;
        while (v >= 1024 && i < u.Length - 1) { v /= 1024; i++; }
        return $"{v:0.#} {u[i]}";
    }

    public static string Ago(string? iso)
    {
        if (!DateTime.TryParse(iso, null, System.Globalization.DateTimeStyles.AssumeUniversal | System.Globalization.DateTimeStyles.AdjustToUniversal, out var t)) return "";
        var d = DateTime.UtcNow - t;
        if (d.TotalSeconds < 60) return "just now";
        if (d.TotalMinutes < 60) return $"{(int)d.TotalMinutes}m ago";
        if (d.TotalHours < 24) return $"{(int)d.TotalHours}h ago";
        return $"{(int)d.TotalDays}d ago";
    }
}
