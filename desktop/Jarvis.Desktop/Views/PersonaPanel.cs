using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using Jarvis.Desktop.Controls;
using Jarvis.Desktop.Services;

namespace Jarvis.Desktop.Views;

/// <summary>Settings → Assistant: pick a template (J.A.R.V.I.S. is one) or make him fully custom:
/// name, the name people say, what he calls you, personality and voice. Saved by the engine
/// (validated there); only you can change it, never the AI.</summary>
public sealed class PersonaPanel : StackPanel
{
    private readonly ComboBox _template = new() { Height = 30, Margin = new Thickness(0, 4, 0, 8) };
    private readonly TextBox _name = Ui.Input("Name shown, e.g. J.A.R.V.I.S.", 30);
    private readonly TextBox _call = Ui.Input("Name you say to wake him, one word, e.g. Jarvis", 20);
    private readonly TextBox _address = Ui.Input("What he calls you, e.g. sir", 30);
    private readonly TextBox _manner = Ui.Input("Personality: how he talks and behaves", 2000);
    private readonly ComboBox _voice = new() { Height = 30, Margin = new Thickness(0, 4, 0, 4) };
    private readonly Button _download;
    private readonly TextBlock _status = Ui.Text("", "Small", 11.5, "Muted", wrap: true);
    private JsonNode? _data;
    private bool _loading;
    private static bool _pending;
    private static event Action? RevealAsked;

    /// <summary>Opens Settings scrolled to this section (right-click menu, ring, tray).</summary>
    public static void Open()
    {
        _pending = true;
        Shell.Open("settings");
        RevealAsked?.Invoke();
    }

    private void Reveal()
    {
        if (!_pending) return;
        _pending = false;
        Dispatcher.BeginInvoke(() =>
        {
            (Parent as FrameworkElement ?? this).BringIntoView();
            _name.Focus();
        }, System.Windows.Threading.DispatcherPriority.Loaded);
    }

    public PersonaPanel()
    {
        _manner.AcceptsReturn = true;
        _manner.TextWrapping = TextWrapping.Wrap;
        _manner.Height = 110;
        _manner.VerticalScrollBarVisibility = ScrollBarVisibility.Auto;
        _manner.VerticalContentAlignment = VerticalAlignment.Top;
        Children.Add(Ui.Text("Start from a template, or change anything to make him your own.", "Small", 11.5, "Muted", wrap: true));
        Children.Add(_template);
        Children.Add(Label("Name"));
        Children.Add(_name);
        Children.Add(Label("Wake word (what you say to talk to him)"));
        Children.Add(_call);
        Children.Add(Label("What he calls you"));
        Children.Add(_address);
        Children.Add(Label("Personality (use {address} for what he calls you)"));
        Children.Add(_manner);
        Children.Add(Label("Voice"));
        Children.Add(_voice);
        _download = Ui.Button("Download this voice (63 MB)", click: async (_, _) => await Download());
        _download.HorizontalAlignment = HorizontalAlignment.Left;
        Children.Add(_download);
        var save = Ui.Button("Save", primary: true, click: async (_, _) => await Save());
        save.HorizontalAlignment = HorizontalAlignment.Left;
        save.Margin = new Thickness(0, 10, 0, 4);
        Children.Add(save);
        Children.Add(_status);
        Children.Add(Ui.Text("Wake word \"Jarvis\" uses the instant wake-word detector. Any other name works too: he reads what you say to find it (slightly slower, a bit more CPU). Safety rules and permissions don't change with the personality.", "Small", 11, "Muted", wrap: true));

        _template.SelectionChanged += (_, _) => { if (!_loading) FillFromTemplate(); };
        _voice.SelectionChanged += (_, _) => ShowVoice();
        App.Engine.EventReceived += OnEvent;
        Unloaded += (_, _) => { App.Engine.EventReceived -= OnEvent; RevealAsked -= Reveal; };
        Loaded += async (_, _) =>
        {
            App.Engine.EventReceived -= OnEvent; App.Engine.EventReceived += OnEvent;
            RevealAsked -= Reveal; RevealAsked += Reveal;
            await Load();
            Reveal();
        };
    }

    private static TextBlock Label(string t)
    {
        var l = Ui.Text(t, "Small", 12);
        l.Margin = new Thickness(0, 6, 0, 2);
        return l;
    }

    private void OnEvent(string name, JsonNode? d)
    {
        if (name != "voice.download") return;
        Dispatcher.Invoke(async () =>
        {
            if (d?["error"] is { } err) _status.Text = "Download failed: " + err;
            else if (d?["finished"] is not null) { _status.Text = "Voice downloaded."; await Load(); }
            else if (d?["total"]?.GetValue<long>() is long total && total > 0)
                _status.Text = $"Downloading voice… {100 * (d["done"]?.GetValue<long>() ?? 0) / total}%";
        });
    }

    private async Task Load()
    {
        try { _data = await App.Engine.Call("persona.get"); }
        catch (EngineException ex) { _status.Text = "Engine offline: " + ex.Message; return; }
        _loading = true;
        var p = _data?["persona"];
        _template.Items.Clear();
        foreach (var (key, t) in _data?["templates"]?.AsObject() ?? new JsonObject())
            _template.Items.Add(new ComboBoxItem { Content = t?["label"]?.ToString(), Tag = key });
        _template.Items.Add(new ComboBoxItem { Content = "Custom (my own)", Tag = "custom" });
        var cur = p?["template"]?.ToString() ?? "jarvis";
        _template.SelectedItem = _template.Items.Cast<ComboBoxItem>().FirstOrDefault(i => (string)i.Tag == cur)
                                 ?? _template.Items[^1];
        _voice.Items.Clear();
        foreach (var v in _data?["voices"]?.AsArray() ?? new JsonArray())
            _voice.Items.Add(new ComboBoxItem
            {
                Content = v?["label"] + (v?["installed"]?.GetValue<bool>() == true ? "" : "  (not downloaded)"),
                Tag = v?["id"]?.ToString(),
            });
        Fill(p);
        _loading = false;
    }

    private void Fill(JsonNode? p)
    {
        _name.Text = p?["name"]?.ToString() ?? "";
        _call.Text = p?["call_name"]?.ToString() ?? "";
        _address.Text = p?["address"]?.ToString() ?? "";
        _manner.Text = p?["manner"]?.ToString() ?? "";
        var voice = p?["voice"]?.ToString();
        _voice.SelectedItem = _voice.Items.Cast<ComboBoxItem>().FirstOrDefault(i => (string?)i.Tag == voice);
        ShowVoice();
    }

    private void FillFromTemplate()
    {
        var key = (_template.SelectedItem as ComboBoxItem)?.Tag as string;
        if (key is null or "custom") return;
        Fill(_data?["templates"]?[key]);
        _status.Text = "Template loaded. Change anything you like, then Save.";
    }

    private bool VoiceInstalled(string? id) =>
        _data?["voices"]?.AsArray().FirstOrDefault(v => v?["id"]?.ToString() == id)?["installed"]?.GetValue<bool>() ?? false;

    private void ShowVoice()
    {
        var id = (_voice.SelectedItem as ComboBoxItem)?.Tag as string;
        _download.Visibility = id is not null && !VoiceInstalled(id) ? Visibility.Visible : Visibility.Collapsed;
    }

    private async Task Download()
    {
        if ((_voice.SelectedItem as ComboBoxItem)?.Tag is not string id) return;
        try
        {
            var r = await App.Engine.Call("voice.get_voice", new JsonObject { ["voice"] = id });
            _status.Text = r?["started"]?.GetValue<bool>() == true ? "Downloading voice…" : "Already downloaded.";
        }
        catch (EngineException ex) { _status.Text = ex.Message; }
    }

    private async Task Save()
    {
        var key = (_template.SelectedItem as ComboBoxItem)?.Tag as string ?? "custom";
        var tpl = key == "custom" ? null : _data?["templates"]?[key];
        var voice = (_voice.SelectedItem as ComboBoxItem)?.Tag as string ?? "en_GB-alan-medium";
        // unchanged template → save as that template; anything edited → custom
        var edited = tpl is null || _name.Text != tpl["name"]?.ToString() || _call.Text != tpl["call_name"]?.ToString()
                     || _address.Text != tpl["address"]?.ToString() || _manner.Text != tpl["manner"]?.ToString()
                     || voice != tpl["voice"]?.ToString();
        var body = edited
            ? new JsonObject
            {
                ["custom"] = true, ["name"] = _name.Text, ["call_name"] = _call.Text,
                ["address"] = _address.Text, ["manner"] = _manner.Text, ["voice"] = voice,
            }
            : new JsonObject { ["template"] = key };
        try
        {
            await App.Engine.Call("persona.set", body);
            _status.Text = VoiceInstalled(voice)
                ? "Saved. He uses it from his next reply."
                : "Saved. Download the voice to hear it; until then he keeps his current voice.";
            await Load();
        }
        catch (EngineException ex) { _status.Text = "Not saved: " + ex.Message; }
    }
}
