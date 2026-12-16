using System.Text.RegularExpressions;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;

namespace Jarvis.Desktop.Services;

/// <summary>The assistant's name as the user chose it (Settings → Assistant, or the first setup).
/// J.A.R.V.I.S. is the default: with it nothing changes. With another name, every "JARVIS" and
/// "J.A.R.V.I.S." the user sees becomes that name. Program names (JARVIS.exe, the "JARVIS Files"
/// folder, the installer) stay as they are, so paths and updates keep working.</summary>
public static class Brand
{
    public const string DefaultDisplay = "J.A.R.V.I.S.";

    /// <summary>The full name, e.g. "J.A.R.V.I.S." or "Nova".</summary>
    public static string Display { get; private set; } = DefaultDisplay;

    /// <summary>The short name used in sentences, e.g. "JARVIS" or "Nova".</summary>
    public static string Name => Short(Display);

    public static bool IsDefault => Display == DefaultDisplay;

    public static event Action? Changed;

    // "JARVIS" as a word, but not in program names, paths or file names.
    private static readonly Regex Word = new(
        @"(?<![\w\\/.-])JARVIS(?![\w\\/]|\.exe|\.ico|-Setup| Files| Build| Code|_V2| Desktop\b)",
        RegexOptions.Compiled);

    public static string Short(string display)
    {
        var s = display.Trim();
        // An acronym with dots (J.A.R.V.I.S.) becomes JARVIS; a normal name stays as typed.
        return Regex.IsMatch(s, @"^([A-Za-z]\.)+[A-Za-z]?\.?$") ? s.Replace(".", "").ToUpperInvariant() : s;
    }

    public static void Load()
    {
        var saved = PrefsStore.Str("assistant_name", DefaultDisplay);
        Display = Valid(saved) ? saved : DefaultDisplay;
    }

    private static bool Valid(string s) => s.Length is >= 1 and <= 30 && Regex.IsMatch(s, @"^[\w .'-]+$");

    /// <summary>Saves the new name and renames what is already on screen.</summary>
    public static void Set(string display)
    {
        display = (display ?? "").Trim();
        if (!Valid(display) || display == Display) return;
        string oldDisplay = Display, oldName = Name;
        Display = display;
        PrefsStore.Write("assistant_name", display);
        foreach (Window w in Application.Current.Windows) Rename(w, oldDisplay, oldName);
        Changed?.Invoke();
    }

    /// <summary>The text with the default name swapped for the chosen one.</summary>
    public static string Say(string text)
    {
        if (IsDefault || string.IsNullOrEmpty(text) || IsChoiceLabel(text)) return text;
        return Word.Replace(text.Replace(DefaultDisplay, Display), Name);
    }

    /// <summary>Labels that name the original J.A.R.V.I.S. as a choice ("Keep J.A.R.V.I.S.
    /// (default)", "J.A.R.V.I.S. (the original)") stay as they are.</summary>
    private static bool IsChoiceLabel(string text) => text.Contains("J.A.R.V.I.S. (") || text.StartsWith("Keep J.A.R.V.I.S.");

    private static string Swap(string text, string oldDisplay, string oldName)
    {
        if (string.IsNullOrEmpty(text) || IsChoiceLabel(text)) return text;
        if (oldDisplay == DefaultDisplay) return Say(text);
        var t = text.Replace(oldDisplay, Display);
        return oldName.Length > 1 ? Regex.Replace(t, $@"\b{Regex.Escape(oldName)}\b", Name) : t;
    }

    /// <summary>Every text in the app passes through here when it appears or changes size (hooked
    /// once at start; "Loaded" can't be used: WPF doesn't send it to class-wide listeners).</summary>
    public static void Hook()
    {
        EventManager.RegisterClassHandler(typeof(TextBlock), FrameworkElement.SizeChangedEvent, new SizeChangedEventHandler((s, _) =>
        {
            if (!IsDefault && s is TextBlock t && t.Inlines.Count <= 1 && !t.Text.Contains('\\')) t.Text = Say(t.Text);
        }));
        EventManager.RegisterClassHandler(typeof(ContentControl), FrameworkElement.SizeChangedEvent, new SizeChangedEventHandler((s, _) =>
        {
            if (IsDefault || s is not ContentControl c) return;
            if (c.Content is string str) c.Content = Say(str);
            if (c.ToolTip is string tip) c.ToolTip = Say(tip);
        }));
        EventManager.RegisterClassHandler(typeof(Window), FrameworkElement.SizeChangedEvent, new SizeChangedEventHandler((s, _) =>
        {
            if (!IsDefault && s is Window w && w.Title is { } title) w.Title = Say(title);
        }));
    }

    private static void Rename(DependencyObject root, string oldDisplay, string oldName)
    {
        switch (root)
        {
            case Window w: w.Title = Swap(w.Title, oldDisplay, oldName); break;
            case TextBlock t when t.Inlines.Count <= 1 && !t.Text.Contains('\\'): t.Text = Swap(t.Text, oldDisplay, oldName); break;
            case TextBox: return; // what the user is typing is theirs
            case ContentControl c when c.Content is string s: c.Content = Swap(s, oldDisplay, oldName); break;
        }
        int n = root is Visual or System.Windows.Media.Media3D.Visual3D ? VisualTreeHelper.GetChildrenCount(root) : 0;
        for (int i = 0; i < n; i++) Rename(VisualTreeHelper.GetChild(root, i), oldDisplay, oldName);
        if (root is ContentControl { Content: DependencyObject inner } && n == 0) Rename(inner, oldDisplay, oldName);
    }
}
