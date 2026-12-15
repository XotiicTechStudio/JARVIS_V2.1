using System.Diagnostics;
using System.IO;
using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Threading;
using Jarvis.Desktop.Controls;
using Jarvis.Desktop.Services;

namespace Jarvis.Desktop.Views;

/// <summary>Learn: lets JARVIS study topics on the web for a time you pick (5 min to all night, or until
/// you stop him). He writes short notes with sources in JARVIS Files\Knowledge and uses them when
/// answering. Hard storage limit; he never changes his own code or permissions.</summary>
public sealed class LearnView : UserControl
{
    private static readonly (string Key, string Label)[] Times =
    {
        ("5m", "5 minutes"), ("10m", "10 minutes"), ("30m", "30 minutes"), ("1h", "1 hour"),
        ("2h", "2 hours"), ("night", "All night (8 hours)"), ("stop", "Until I stop him"),
    };

    private readonly TextBlock _status = Ui.Text("", "Body", 14.5, wrap: true);
    private readonly TextBlock _doing = Ui.Text("", "Small", 12.5, "Accent", wrap: true);
    private readonly TextBlock _storage = Ui.Text("", "Small", 12, "Muted", wrap: true);
    private readonly ComboBox _time = new() { Height = 32, Width = 220, Margin = new Thickness(0, 0, 8, 0) };
    private readonly StackPanel _topics = new();
    private readonly TextBox _custom = Ui.Input("Add your own topic (e.g. 'Blender sculpting basics')", 150);
    private readonly Button _start, _stop;
    private readonly StackPanel _activity = new();
    private readonly StackPanel _notes = new();
    private readonly DispatcherTimer _timer = new() { Interval = TimeSpan.FromSeconds(2) };
    private string _folder = "";
    private bool _filled;

    public LearnView()
    {
        var g = PageGrid.Make("Learn", "Let JARVIS study on the internet and get better. He saves short notes with sources and uses them in his answers. He never changes his own code or permissions.");
        foreach (var (key, label) in Times) _time.Items.Add(new ComboBoxItem { Content = label, Tag = key });
        _time.SelectedIndex = 1;
        _start = Ui.Button("Start learning", "", primary: true, click: async (_, _) => await Start());
        _stop = Ui.Button("Stop", "", click: async (_, _) => await Call("learn.stop", new { }));
        var open = Ui.Button("Open notes folder", "", click: (_, _) =>
        {
            Directory.CreateDirectory(_folder);
            if (Directory.Exists(_folder)) Process.Start(new ProcessStartInfo("explorer.exe", $"\"{_folder}\"") { UseShellExecute = true });
        });

        var row = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 10, 0, 0) };
        row.Children.Add(_time);
        foreach (var b in new[] { _start, _stop, open }) { b.Margin = new Thickness(0, 0, 8, 0); row.Children.Add(b); }
        var top = new StackPanel();
        top.Children.Add(_status);
        top.Children.Add(_doing);
        top.Children.Add(row);
        top.Children.Add(_storage);
        _storage.Margin = new Thickness(0, 8, 0, 0);

        var topicBox = new StackPanel();
        topicBox.Children.Add(_topics);
        _custom.Margin = new Thickness(0, 8, 0, 0);
        topicBox.Children.Add(_custom);
        topicBox.Children.Add(Ui.Text("Pick what he studies. Rounds take about a minute, with a 20 s rest between them so your PC stays smooth.", "Small", 11.5, "Muted", wrap: true));

        var cols = new Grid { Margin = new Thickness(0, 12, 0, 0) };
        for (var i = 0; i < 3; i++) cols.ColumnDefinitions.Add(new ColumnDefinition());
        var s1 = Ui.Section("Topics", Ui.Scroll(topicBox), glyph: "");
        var s2 = Ui.Section("What he's doing", Ui.Scroll(_activity), glyph: "");
        var s3 = Ui.Section("Notes he made", Ui.Scroll(_notes), glyph: "");
        s2.Margin = s3.Margin = new Thickness(12, 0, 0, 0);
        Grid.SetColumn(s2, 1);
        Grid.SetColumn(s3, 2);
        cols.Children.Add(s1);
        cols.Children.Add(s2);
        cols.Children.Add(s3);

        var body = new Grid();
        body.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        body.RowDefinitions.Add(new RowDefinition());
        body.Children.Add(Ui.Section("Learn mode", top, glyph: ""));
        Grid.SetRow(cols, 1);
        body.Children.Add(cols);
        PageGrid.Put(g, body, 2);
        Content = g;

        _timer.Tick += async (_, _) => await Refresh(false);
        Loaded += async (_, _) => { _timer.Start(); await Refresh(true); };
        Unloaded += (_, _) => _timer.Stop();
    }

    private async Task Start()
    {
        var topics = _topics.Children.OfType<CheckBox>().Where(c => c.IsChecked == true).Select(c => c.Content?.ToString() ?? "").ToList();
        if (!string.IsNullOrWhiteSpace(_custom.Text)) topics.Add(_custom.Text.Trim());
        if (topics.Count == 0) { _doing.Text = "Pick at least one topic."; return; }
        await Call("learn.start", new { duration = (_time.SelectedItem as ComboBoxItem)?.Tag as string ?? "10m", topics });
    }

    private async Task Call(string method, object args)
    {
        try { await App.Engine.Call(method, args); }
        catch (EngineException ex) { _doing.Text = ex.Message; }
        await Refresh(true);
    }

    private async Task Refresh(bool notes)
    {
        try
        {
            var r = await App.Engine.Call("learn.status", new { });
            if (r is null) return;
            _folder = r["folder"]?.ToString() ?? "";
            if (!_filled && r["suggested"] is JsonArray sug)
            {
                _filled = true;
                foreach (var t in sug) _topics.Children.Add(new CheckBox { Content = t?.ToString(), IsChecked = true, Margin = new Thickness(0, 3, 0, 3) });
            }
            var running = r["running"]?.GetValue<bool>() == true;
            var made = r["made"]?.GetValue<int>() ?? 0;
            if (running)
            {
                var left = r["left_s"]?.GetValue<int?>();
                _status.Text = left is null ? $"Learning until you stop him. Notes this session: {made}." : $"Learning: {left / 60} min {left % 60} s left. Notes this session: {made}.";
                _status.Foreground = Ui.B("Ok");
            }
            else
            {
                var why = r["stopped_why"]?.ToString();
                _status.Text = string.IsNullOrEmpty(why) ? "Not learning. Pick a time and topics, then Start." : $"Not learning ({why}). Notes last session: {made}.";
                _status.Foreground = Ui.B("Text");
            }
            _doing.Text = r["doing"]?.ToString() ?? "";
            _start.IsEnabled = !running;
            _stop.IsEnabled = running;
            _time.IsEnabled = !running;
            var used = r["used"]?.GetValue<double>() ?? 0;
            var cap = r["cap"]?.GetValue<double>() ?? 1;
            _storage.Text = $"Notes use {Ui.Bytes(used)} of the {Ui.Bytes(cap)} limit, in {_folder}. He stops when it's full.";
            _activity.Children.Clear();
            if (r["activity"] is JsonArray act)
                foreach (var a in act.Reverse()) _activity.Children.Add(Ui.Text(a?.ToString() ?? "", "Small", 12, wrap: true));
            if (notes || running) await LoadNotes();
        }
        catch (EngineException ex) { _status.Text = "Couldn't read learn mode: " + ex.Message; }
    }

    private async Task LoadNotes()
    {
        var r = await App.Engine.Call("learn.notes", new { });
        _notes.Children.Clear();
        var list = r?["notes"] as JsonArray ?? new JsonArray();
        if (list.Count == 0) _notes.Children.Add(Ui.Text("No notes yet.", "Small", 12, "Muted"));
        foreach (var n in list.Take(150))
        {
            var path = n?["path"]?.ToString() ?? "";
            var line = new DockPanel { Margin = new Thickness(0, 2, 0, 2) };
            var del = Ui.Button("", "", click: async (_, _) =>
            {
                if (MessageBox.Show($"Delete the note '{n?["title"]}'?", "JARVIS", MessageBoxButton.YesNo) == MessageBoxResult.Yes)
                    await Call("learn.delete", new { path });
            }, tip: "Delete this note");
            DockPanel.SetDock(del, Dock.Right);
            line.Children.Add(del);
            var title = Ui.Text($"{n?["title"]}  ·  {n?["topic"]}", "Small", 12, wrap: true);
            title.Cursor = System.Windows.Input.Cursors.Hand;
            title.ToolTip = "Open";
            title.MouseLeftButtonUp += (_, _) => { if (File.Exists(path)) Process.Start(new ProcessStartInfo(path) { UseShellExecute = true }); };
            line.Children.Add(title);
            _notes.Children.Add(line);
        }
    }
}
