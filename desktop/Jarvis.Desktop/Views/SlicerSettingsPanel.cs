using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using Jarvis.Desktop.Controls;
using Jarvis.Desktop.Services;

namespace Jarvis.Desktop.Views;

/// <summary>Every slicer setting of the chosen eufyMake presets, grouped and searchable. The
/// user's own values are saved by JARVIS (D:\JARVIS Files\Slicer) and used for every slice;
/// eufyMake's own files are never changed. Empty = use the preset (or JARVIS's automatic
/// choice for supports and brim).</summary>
public sealed class SlicerSettingsPanel : StackPanel
{
    private readonly Func<JsonObject> _presets;
    private readonly TextBox _search = Ui.Input("Search settings (e.g. brim, support, speed)", 60);
    private readonly ComboBox _group = new() { Height = 32, Width = 200, Margin = new Thickness(8, 0, 0, 0) };
    private readonly StackPanel _rows = new();
    private readonly TextBlock _note = Ui.Text("", "Small", 11.5, "Muted", wrap: true);
    private readonly Dictionary<string, TextBox> _edits = new();
    private JsonNode? _data;

    public SlicerSettingsPanel(Func<JsonObject> presets)
    {
        _presets = presets;
        Children.Add(Ui.Text("Your values win over the preset. Leave a box empty to use the preset (for supports and brim: JARVIS decides from the model). eufyMake's own files are never changed.", "Small", 11, "Muted", wrap: true));
        _search.Width = 260;
        _search.Height = 38;
        _search.TextChanged += (_, _) => Show();
        _group.SelectionChanged += (_, _) => Show();
        var save = Ui.Button("Save my values", primary: true, click: async (_, _) => await Save());
        var reload = Ui.Button("Reload", click: async (_, _) => await Load());
        save.Margin = reload.Margin = new Thickness(8, 0, 0, 0);
        Children.Add(new WrapPanel { Margin = new Thickness(0, 8, 0, 8), Children = { _search, _group, save, reload } });
        Children.Add(_note);
        Children.Add(_rows);
        Loaded += async (_, _) => { if (_data is null) await Load(); };
    }

    public async Task Load()
    {
        _note.Text = "Reading your presets…";
        try
        {
            _data = await App.Engine.Call("printer.settings", _presets());
            var keep = (_group.SelectedItem as ComboBoxItem)?.Content?.ToString();
            _group.Items.Clear();
            _group.Items.Add(new ComboBoxItem { Content = "All groups" });
            foreach (var g in _data?["groups"]?.AsArray() ?? new JsonArray())
                _group.Items.Add(new ComboBoxItem { Content = g?["name"]?.ToString() });
            _group.SelectedIndex = Math.Max(0, _group.Items.Cast<ComboBoxItem>().ToList().FindIndex(i => i.Content?.ToString() == keep));
            _note.Text = $"{_data?["saved"]} of your own values saved.";
            Show();
        }
        catch (EngineException ex) { _note.Text = ex.Message; }
    }

    private void Show()
    {
        _rows.Children.Clear();
        _edits.Clear();
        var want = _search.Text.Trim().ToLowerInvariant().Replace('_', ' ');
        var group = (_group.SelectedItem as ComboBoxItem)?.Content?.ToString() ?? "All groups";
        var shown = 0;
        foreach (var g in _data?["groups"]?.AsArray() ?? new JsonArray())
        {
            var gname = g?["name"]?.ToString() ?? "";
            if (group != "All groups" && gname != group) continue;
            var head = false;
            foreach (var it in g?["items"]?.AsArray() ?? new JsonArray())
            {
                var key = it?["key"]?.ToString() ?? "";
                var label = it?["label"]?.ToString() ?? key;
                if (want.Length > 0 && !label.Contains(want) && !gname.ToLowerInvariant().Contains(want)) continue;
                if (++shown > 150) break;
                if (!head)
                {
                    var h = Ui.Text(gname.ToUpperInvariant(), "Small", 10.5, "Accent");
                    h.Margin = new Thickness(0, 10, 0, 2);
                    _rows.Children.Add(h);
                    head = true;
                }
                var preset = it?["preset"]?.ToString() ?? "";
                var auto = it?["auto"]?.ToString() ?? "";
                var tip = it?["tip"]?.ToString() ?? "";
                var name = new TextBlock
                {
                    Text = label, Width = 250, Foreground = Ui.B("Text"), VerticalAlignment = VerticalAlignment.Center,
                    TextTrimming = TextTrimming.CharacterEllipsis,
                    ToolTip = (tip.Length > 0 ? tip + "\n" : "") + key,
                };
                var pre = new TextBlock
                {
                    Text = "preset: " + preset + (auto.Length > 0 ? "   ·   JARVIS: " + auto : ""),
                    Width = 230, Foreground = Ui.B("Muted"), VerticalAlignment = VerticalAlignment.Center,
                    TextTrimming = TextTrimming.CharacterEllipsis, FontSize = 11.5, ToolTip = preset,
                };
                var box = Ui.Input("my value", 120);
                box.Text = it?["mine"]?.ToString() ?? "";
                box.Width = 120;
                box.Height = 38;
                _edits[key] = box;
                var row = new WrapPanel { Margin = new Thickness(4, 1, 0, 1), Children = { name, pre, box } };
                _rows.Children.Add(row);
            }
        }
        if (shown == 0) _rows.Children.Add(Ui.Text("No setting matches.", "Small", 11, "Muted"));
        else if (shown > 150) _rows.Children.Add(Ui.Text("More match: search to narrow it down.", "Small", 11, "Muted"));
    }

    private async Task Save()
    {
        var values = new JsonObject();
        foreach (var g in _data?["groups"]?.AsArray() ?? new JsonArray())
            foreach (var it in g?["items"]?.AsArray() ?? new JsonArray())
            {
                var key = it?["key"]?.ToString() ?? "";
                if (!_edits.TryGetValue(key, out var box)) continue;
                var mine = it?["mine"]?.ToString() ?? "";
                if (box.Text.Trim() != mine) values[key] = box.Text.Trim();
            }
        if (values.Count == 0) { _note.Text = "Nothing changed."; return; }
        var body = _presets();
        body["values"] = values;
        try
        {
            _data = await App.Engine.Call("printer.settings_set", body);
            _note.Text = $"Saved {values.Count} change(s). They apply to every slice from now on.";
            Show();
        }
        catch (EngineException ex) { _note.Text = ex.Message; }
    }
}
