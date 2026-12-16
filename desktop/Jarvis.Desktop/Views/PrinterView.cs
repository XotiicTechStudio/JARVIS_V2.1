using System.IO;
using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media.Imaging;
using Jarvis.Desktop.Controls;
using Jarvis.Desktop.Services;

namespace Jarvis.Desktop.Views;

/// <summary>Printer: JARVIS's own screen for the AnkerMake M5, on the PC. It never touches the
/// printer's firmware or the eufyMake app's files, so Anker's updates and the printer's own AI
/// features keep working. Models, a preview, your eufyMake presets, Slice and Print (you confirm
/// every print).</summary>
public sealed class PrinterView : UserControl
{
    private readonly TextBlock _status = Ui.Text("Loading…", "Body", 14, wrap: true);
    private readonly ListBox _models = new() { MinHeight = 260, Background = null, BorderThickness = new Thickness(0) };
    private readonly Image _preview = new() { Height = 260, Stretch = System.Windows.Media.Stretch.Uniform };
    private readonly TextBlock _info = Ui.Text("", "Small", 12.5, wrap: true);
    private readonly ComboBox _printer = Combo(), _print = Combo(), _filament = Combo();
    private readonly ComboBox _supports = Choice(), _brim = Choice();
    private readonly TextBlock _result = Ui.Text("", "Small", 12.5, wrap: true);
    private readonly Button _slice, _send, _connect;
    private JsonArray _data = new();

    private static ComboBox Combo() => new() { Height = 32, Margin = new Thickness(0, 2, 0, 8) };

    private static ComboBox Choice()
    {
        var c = new ComboBox { Height = 32, Width = 190, Margin = new Thickness(0, 2, 12, 8) };
        foreach (var (label, tag) in new[] { ("Auto (from the model)", "auto"), ("On", "on"), ("Off", "off") })
            c.Items.Add(new ComboBoxItem { Content = label, Tag = tag });
        c.SelectedIndex = 0;
        return c;
    }

    private JsonObject PresetsBody() => new()
    {
        ["printer"] = _printer.SelectedItem as string ?? "",
        ["print"] = _print.SelectedItem as string ?? "",
        ["filament"] = _filament.SelectedItem as string ?? "",
    };

    public PrinterView()
    {
        var g = PageGrid.Make("Printer", "AnkerMake M5: your models, your eufyMake presets, slice and print. The printer's own screen, firmware and Anker updates stay untouched.");
        _connect = Ui.Button("Connect printer", "", click: async (_, _) => await Run("printer.connect", new { }));
        var reload = Ui.Button("Refresh", "", click: async (_, _) => await Load());
        _slice = Ui.Button("Slice", "", primary: true, click: async (_, _) => await Slice());
        _send = Ui.Button("Print…", "", click: async (_, _) => await Print());

        var top = new StackPanel();
        top.Children.Add(_status);
        var row = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 10, 0, 0) };
        foreach (var b in new[] { _connect, reload }) { b.Margin = new Thickness(0, 0, 8, 0); row.Children.Add(b); }
        top.Children.Add(row);

        _models.SelectionChanged += (_, _) => ShowModel();
        var left = Ui.Section("Models", Ui.Scroll(_models), glyph: "");

        var right = new StackPanel();
        right.Children.Add(_preview);
        right.Children.Add(_info);
        foreach (var (label, box) in new[] { ("Printer preset", _printer), ("Print preset", _print), ("Filament preset", _filament) })
        {
            var t = Ui.Text(label, "Small", 12, "Muted");
            t.Margin = new Thickness(0, 8, 0, 0);
            right.Children.Add(t);
            right.Children.Add(box);
        }
        var sb = new WrapPanel();
        foreach (var (label, box) in new[] { ("Supports", _supports), ("Brim", _brim) })
            sb.Children.Add(new StackPanel { Children = { Ui.Text(label, "Small", 12, "Muted"), box } });
        right.Children.Add(sb);
        right.Children.Add(Ui.Text("Auto: supports only for real overhangs, a brim only for small or tall bases; both set to come off by hand. Too-big models aren't sliced.", "Small", 11, "Muted", wrap: true));
        var actions = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 4, 0, 8) };
        foreach (var b in new[] { _slice, _send }) { b.Margin = new Thickness(0, 0, 8, 0); actions.Children.Add(b); }
        right.Children.Add(actions);
        right.Children.Add(_result);
        var settings = new SlicerSettingsPanel(PresetsBody);
        var modelView = Ui.Scroll(right);
        var settingsView = Ui.Scroll(settings);
        var holder = new Grid();
        holder.Children.Add(modelView);
        holder.Children.Add(settingsView);
        settingsView.Visibility = Visibility.Collapsed;
        Button? toggle = null;
        toggle = Ui.Button("Slicer settings", click: (_, _) =>
        {
            var show = settingsView.Visibility != Visibility.Visible;
            settingsView.Visibility = show ? Visibility.Visible : Visibility.Collapsed;
            modelView.Visibility = show ? Visibility.Collapsed : Visibility.Visible;
            toggle!.Content = show ? "Back to model" : "Slicer settings";
            if (show) _ = settings.Load();
        }, tip: "Every setting of your eufyMake presets; your own values are used for every slice");
        var job = Ui.Section("Model", holder, toggle, glyph: "");
        job.Margin = new Thickness(12, 0, 0, 0);

        var cols = new Grid();
        cols.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
        cols.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1.4, GridUnitType.Star) });
        cols.Children.Add(left);
        Grid.SetColumn(job, 1);
        cols.Children.Add(job);

        var body = new Grid();
        body.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        body.RowDefinitions.Add(new RowDefinition());
        body.Children.Add(Ui.Section("M5", top, glyph: ""));
        cols.Margin = new Thickness(0, 12, 0, 0);
        Grid.SetRow(cols, 1);
        body.Children.Add(cols);
        PageGrid.Put(g, body, 2);
        Content = g;
        Loaded += async (_, _) => await Load();
    }

    private async Task Load()
    {
        _status.Text = "Checking the printer and your presets…";
        try
        {
            var r = await App.Engine.Call("printer.screen", new { });
            _status.Text = $"{r?["status"]}  Slicer: {(r?["engine"]?.ToString() is { Length: > 0 } e ? e : "none found")}.";
            _data = r?["models"] as JsonArray ?? new JsonArray();
            var keep = (_models.SelectedItem as ListBoxItem)?.Tag as string;
            _models.Items.Clear();
            foreach (var m in _data)
            {
                var name = m?["name"]?.ToString() ?? "";
                var sliced = m?["sliced"]?.GetValue<bool>() == true;
                var item = new ListBoxItem { Content = sliced ? $"{name}   ✓ sliced" : name, Tag = name };
                _models.Items.Add(item);
                if (name == keep) _models.SelectedItem = item;
            }
            if (_models.SelectedItem is null && _models.Items.Count > 0) _models.SelectedIndex = 0;
            if (_models.Items.Count == 0) _info.Text = $"No models yet. Ask JARVIS to make one; they're saved in {r?["folder"]}.";
            Fill(_printer, r?["presets"]?["printer"], r?["selected"]?["printer"]);
            Fill(_print, r?["presets"]?["print"], r?["selected"]?["print"]);
            Fill(_filament, r?["presets"]?["filament"], r?["selected"]?["filament"]);
        }
        catch (EngineException ex) { _status.Text = $"Couldn't load: {ex.Message}"; }
    }

    private static void Fill(ComboBox box, JsonNode? names, JsonNode? pick)
    {
        var keep = box.SelectedItem as string ?? pick?.ToString();
        box.Items.Clear();
        if (names is JsonArray a) foreach (var n in a) box.Items.Add(n?.ToString() ?? "");
        box.SelectedItem = keep;
        if (box.SelectedItem is null && box.Items.Count > 0) box.SelectedIndex = 0;
    }

    private string? Selected => (_models.SelectedItem as ListBoxItem)?.Tag as string;

    private void ShowModel()
    {
        var m = _data.FirstOrDefault(x => x?["name"]?.ToString() == Selected);
        _preview.Source = null;
        if (m is null) { _info.Text = ""; return; }
        var pv = m["preview"]?.ToString();
        if (!string.IsNullOrEmpty(pv) && File.Exists(pv))
        {
            var bmp = new BitmapImage();
            bmp.BeginInit();
            bmp.CacheOption = BitmapCacheOption.OnLoad;  // don't keep the file locked
            bmp.UriSource = new Uri(pv);
            bmp.EndInit();
            _preview.Source = bmp;
        }
        _info.Text = m["sliced"]?.GetValue<bool>() == true
            ? $"Sliced: about {m["time"]}, {m["grams"]} g."
            : "Not sliced yet: pick presets and press Slice.";
        _send.IsEnabled = m["sliced"]?.GetValue<bool>() == true;
    }

    private async Task Slice()
    {
        if (Selected is not { } name) return;
        await Run("printer.slice", new
        {
            model = name,
            printer = _printer.SelectedItem as string ?? "",
            print = _print.SelectedItem as string ?? "",
            filament = _filament.SelectedItem as string ?? "",
            supports = (_supports.SelectedItem as ComboBoxItem)?.Tag?.ToString() ?? "auto",
            brim = (_brim.SelectedItem as ComboBoxItem)?.Tag?.ToString() ?? "auto",
        });
    }

    private async Task Print()
    {
        if (Selected is not { } name) return;
        var ok = MessageBox.Show($"Start printing '{name}' on the AnkerMake M5?\n\nThe printer keeps one file: this replaces the last upload. Make sure the bed is clear.",
            "JARVIS: print", MessageBoxButton.YesNo, MessageBoxImage.Question);
        if (ok == MessageBoxResult.Yes) await Run("printer.print", new { model = name });
    }

    private async Task Run(string method, object args)
    {
        foreach (var b in new[] { _slice, _send, _connect }) b.IsEnabled = false;
        _result.Text = "Working…";
        try
        {
            var r = await App.Engine.Call(method, args);
            _result.Text = r?["text"]?.ToString() ?? "";
        }
        catch (EngineException ex) { _result.Text = ex.Message; }
        finally
        {
            _slice.IsEnabled = _connect.IsEnabled = true;
            await Load();
        }
    }
}
