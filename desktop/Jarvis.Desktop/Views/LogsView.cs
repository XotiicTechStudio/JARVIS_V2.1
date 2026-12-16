using System.Diagnostics;
using System.IO;
using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Threading;
using Jarvis.Desktop.Controls;
using Jarvis.Desktop.Services;

namespace Jarvis.Desktop.Views;

/// <summary>Logs: JARVIS's own log (what he heard, did, and what went wrong), newest at the bottom,
/// with a level filter, search and live refresh. Secrets are already removed when lines are written.</summary>
public sealed class LogsView : UserControl
{
    private readonly ComboBox _level = new() { Width = 130, Height = 32, Margin = new Thickness(0, 0, 8, 0) };
    private readonly TextBox _search = Ui.Input("Search the log…", 100);
    private readonly CheckBox _live = new() { Content = "Live", IsChecked = true, VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(8, 0, 8, 0) };
    private readonly StackPanel _rows = new();
    private readonly ScrollViewer _scroll;
    private readonly TextBlock _file = Ui.Text("", "Small", 11.5, "Muted", wrap: true);
    private readonly DispatcherTimer _timer = new() { Interval = TimeSpan.FromSeconds(3) };
    private string _path = "";
    private string _last = "";

    public LogsView()
    {
        var g = PageGrid.Make("Logs", "Everything JARVIS logs: what he heard, the tools he ran, and errors. Passwords and keys are removed before anything is written.");
        foreach (var (label, tag) in new[] { ("Everything", "all"), ("Info and up", "info"), ("Warnings", "warnings"), ("Errors", "errors") })
            _level.Items.Add(new ComboBoxItem { Content = label, Tag = tag });
        _level.SelectedIndex = 1;
        _level.SelectionChanged += async (_, _) => await Load(true);
        _search.Width = 260;
        _search.TextChanged += async (_, _) => await Load(true);
        var refresh = Ui.Button("Refresh", "", click: async (_, _) => await Load(true));
        var open = Ui.Button("Open folder", "", click: (_, _) =>
        {
            var dir = Path.GetDirectoryName(_path);
            if (!string.IsNullOrEmpty(dir) && Directory.Exists(dir))
                Process.Start(new ProcessStartInfo("explorer.exe", $"\"{dir}\"") { UseShellExecute = true });
        });
        var copy = Ui.Button("Copy", "", click: (_, _) =>
        {
            var lines = _rows.Children.OfType<FrameworkElement>().Select(r => r.Tag as string).Where(t => t is not null);
            try { Clipboard.SetText(string.Join(Environment.NewLine, lines)); } catch (System.Runtime.InteropServices.ExternalException) { }
        }, tip: "Copy the shown lines (to paste them to Claude or a friend)");

        var bar = new StackPanel { Orientation = Orientation.Horizontal };
        bar.Children.Add(_level);
        bar.Children.Add(_search);
        bar.Children.Add(_live);
        foreach (var b in new[] { refresh, copy, open }) { b.Margin = new Thickness(0, 0, 8, 0); bar.Children.Add(b); }

        _scroll = Ui.Scroll(_rows);
        var body = new Grid();
        body.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        body.RowDefinitions.Add(new RowDefinition());
        body.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        body.Children.Add(bar);
        var sec = Ui.Section("Log", _scroll, glyph: "");
        sec.Margin = new Thickness(0, 10, 0, 6);
        Grid.SetRow(sec, 1);
        body.Children.Add(sec);
        Grid.SetRow(_file, 2);
        body.Children.Add(_file);
        PageGrid.Put(g, body, 2);
        Content = g;

        _timer.Tick += async (_, _) => { if (_live.IsChecked == true) await Load(false); };
        Loaded += async (_, _) => { _timer.Start(); await Load(true); };
        Unloaded += (_, _) => _timer.Stop();
    }

    private async Task Load(bool force)
    {
        try
        {
            var r = await App.Engine.Call("logs.recent", new
            {
                level = (_level.SelectedItem as ComboBoxItem)?.Tag as string ?? "info",
                search = _search.Text.Trim(),
                limit = 400,
            });
            _path = r?["file"]?.ToString() ?? "";
            var lines = r?["lines"] as JsonArray ?? new JsonArray();
            var key = $"{lines.Count}|{(lines.Count > 0 ? lines[^1]?["ts"] : "")}";
            if (!force && key == _last) return;
            _last = key;
            var atBottom = _scroll.VerticalOffset >= _scroll.ScrollableHeight - 20;
            _rows.Children.Clear();
            foreach (var l in lines)
            {
                var lv = l?["level"]?.ToString() ?? "";
                var ts = l?["ts"]?.ToString() ?? "";
                var when = DateTime.TryParse(ts, out var t) ? t.ToLocalTime().ToString("MMM d HH:mm:ss") : ts;
                var src = (l?["source"]?.ToString() ?? "").Replace("jarvis.", "");
                var text = l?["text"]?.ToString() ?? "";
                var row = new TextBlock
                {
                    TextWrapping = TextWrapping.Wrap, FontFamily = new FontFamily("Consolas"), FontSize = 12,
                    Margin = new Thickness(0, 1, 0, 1), Tag = $"{when} {lv} {src}: {text}",
                };
                row.Inlines.Add(new System.Windows.Documents.Run(when + "  ") { Foreground = Ui.B("Muted") });
                row.Inlines.Add(new System.Windows.Documents.Run(lv.PadRight(8)) { Foreground = Ui.B(lv switch { "ERROR" or "CRITICAL" => "Bad", "WARNING" => "Warn", "INFO" => "Ok", _ => "Muted" }) });
                row.Inlines.Add(new System.Windows.Documents.Run(src + "  ") { Foreground = Ui.B("Accent") });
                row.Inlines.Add(new System.Windows.Documents.Run(text) { Foreground = Ui.B("Text") });
                _rows.Children.Add(row);
            }
            if (lines.Count == 0) _rows.Children.Add(Ui.Text("No log lines match.", "Small", 12.5, "Muted"));
            var size = r?["size"]?.GetValue<double>() ?? 0;
            _file.Text = string.IsNullOrEmpty(_path) ? "No log file yet." : $"{_path}  ({Ui.Bytes(size)}; old logs rotate at 5 MB, 5 kept)";
            if (atBottom || force) _scroll.ScrollToEnd();
        }
        catch (EngineException ex) { _file.Text = "Couldn't read the log: " + ex.Message; }
    }
}
