using System.Diagnostics;
using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using Jarvis.Desktop.Controls;
using Jarvis.Desktop.Services;

namespace Jarvis.Desktop.Views;

/// <summary>Cloud brains (Settings): Claude, ChatGPT, DeepSeek or any OpenAI-compatible service.
/// Each person uses their own account and key (saved in .env, never shown again); nothing goes to
/// the cloud until a key is added and a cloud brain is picked for a job.</summary>
public sealed class CloudPanel : StackPanel
{
    private readonly ComboBox _provider = new() { Height = 32, Margin = new Thickness(0, 0, 0, 6) };
    private readonly TextBlock _info = Ui.Text("", "Small", 11.5, "Muted", wrap: true);
    private readonly PasswordBox _key = new()
    {
        Height = 34, MaxLength = 300, Margin = new Thickness(0, 6, 0, 6), ToolTip = "Your API key (hidden, never shown again)",
        Padding = new Thickness(10, 6, 10, 6), BorderThickness = new Thickness(1), VerticalContentAlignment = VerticalAlignment.Center,
        Background = new System.Windows.Media.SolidColorBrush(System.Windows.Media.Color.FromArgb(0x70, 0, 0, 0)),
    };
    private readonly TextBox _url = Ui.Input("Service address, e.g. https://openrouter.ai/api/v1", 300);
    private readonly ComboBox _brain = new() { Height = 32, Margin = new Thickness(0, 8, 0, 6) };
    private readonly TextBlock _note = Ui.Text("", "Small", 11.5, "Muted", wrap: true);
    private readonly TextBlock _notice = Ui.Text("", "Small", 11.5, "Muted", wrap: true);
    private JsonArray _providers = new();

    public CloudPanel()
    {
        Children.Add(Ui.Text("Use your own account with Claude, ChatGPT, DeepSeek and others. You pay them directly; JARVIS never sees your bill.",
            "Small", 12, "Muted", wrap: true));
        _provider.Margin = new Thickness(0, 8, 0, 6);
        _provider.SelectionChanged += (_, _) => ShowProvider();
        Children.Add(_provider);
        Children.Add(_info);
        var page = Ui.Button("Get a key (opens their website)", click: (_, _) => OpenKeyPage());
        page.HorizontalAlignment = HorizontalAlignment.Left;
        page.Margin = new Thickness(0, 6, 0, 0);
        Children.Add(page);
        Children.Add(_key);
        _url.Margin = new Thickness(0, 0, 0, 6);
        Children.Add(_url);
        var buttons = new StackPanel { Orientation = Orientation.Horizontal };
        buttons.Children.Add(Ui.Button("Save key", primary: true, click: async (_, _) => await Save(),
            tip: "Checks the key with the company first; saved in .env on this PC only"));
        var remove = Ui.Button("Remove key", click: async (_, _) => await Remove());
        remove.Margin = new Thickness(8, 0, 0, 0);
        buttons.Children.Add(remove);
        Children.Add(buttons);
        Children.Add(Ui.Text("Pick a cloud brain:", "Small", 12, "Muted"));
        Children.Add(_brain);
        var use = new WrapPanel();
        foreach (var (label, method, role) in new[] {
            ("Main brain", "models.set", ""), ("Fun brain", "models.set_fun", ""),
            ("Coder", "models.set_role", "coder"), ("Vision", "models.set_role", "vision") })
        {
            var b = Ui.Button("Use as " + label, click: async (_, _) => await Use(method, role, label));
            b.Margin = new Thickness(0, 0, 8, 6);
            use.Children.Add(b);
        }
        Children.Add(use);
        Children.Add(_note);
        _notice.Margin = new Thickness(0, 8, 0, 0);
        Children.Add(_notice);
        Loaded += async (_, _) => await Load();
    }

    private string ProviderId => (_provider.SelectedItem as ComboBoxItem)?.Tag as string ?? "claude";

    private JsonNode? Current() => _providers.FirstOrDefault(p => p?["id"]?.GetValue<string>() == ProviderId);

    private async Task Load()
    {
        try { Show(await App.Engine.Call("cloud.status")); }
        catch (EngineException ex) { _note.Text = ex.Message; }
    }

    private void Show(JsonNode? r)
    {
        if (r is null) return;
        var keep = ProviderId;
        _providers = r["providers"]?.AsArray() ?? new JsonArray();
        _notice.Text = r["notice"]?.GetValue<string>() ?? "";
        _provider.Items.Clear();
        _brain.Items.Clear();
        foreach (var p in _providers)
        {
            if (p is null) continue;
            var id = p["id"]!.GetValue<string>();
            var on = p["configured"]?.GetValue<bool>() == true;
            var item = new ComboBoxItem { Content = p["label"]!.GetValue<string>() + (on ? "  (key saved)" : ""), Tag = id };
            _provider.Items.Add(item);
            if (id == keep) _provider.SelectedItem = item;
            foreach (var m in p["models"]?.AsArray() ?? new JsonArray())
                if (m is not null) _brain.Items.Add(m.GetValue<string>());
        }
        if (_provider.SelectedItem is null && _provider.Items.Count > 0) _provider.SelectedIndex = 0;
        if (_brain.Items.Count > 0) _brain.SelectedIndex = 0;
        ShowProvider();
    }

    private void ShowProvider()
    {
        var p = Current();
        if (p is null) return;
        var on = p["configured"]?.GetValue<bool>() == true;
        _info.Text = (p["note"]?.GetValue<string>() ?? "") + (on ? "\nKey saved (hidden)." : "\nNo key yet.");
        _url.Visibility = ProviderId == "custom" ? Visibility.Visible : Visibility.Collapsed;
        if (ProviderId == "custom") _url.Text = p["base_url"]?.GetValue<string>() ?? "";
    }

    private void OpenKeyPage()
    {
        var url = Current()?["key_page"]?.GetValue<string>() ?? "";
        if (!url.StartsWith("https://")) { _note.Text = "Get the key from that service's own website."; return; }
        Process.Start(new ProcessStartInfo(url) { UseShellExecute = true });
    }

    private async Task Save()
    {
        if (_key.Password.Trim().Length == 0) { _note.Text = "Paste your API key first."; return; }
        _note.Text = "Checking the key with the company...";
        try
        {
            Show(await App.Engine.Call("cloud.set_key", new JsonObject
            {
                ["provider"] = ProviderId, ["key"] = _key.Password.Trim(), ["base_url"] = _url.Text.Trim(),
            }));
            _note.Text = "Saved. Pick a brain below.";
        }
        catch (EngineException ex) { _note.Text = ex.Message; }
        finally { _key.Clear(); }
    }

    private async Task Remove()
    {
        if (MessageBox.Show("Remove the saved key for this service? Brains that use it will stop working until you add one again.",
                "JARVIS", MessageBoxButton.YesNo, MessageBoxImage.Question) != MessageBoxResult.Yes) return;
        try { Show(await App.Engine.Call("cloud.remove", new JsonObject { ["provider"] = ProviderId })); _note.Text = "Key removed."; }
        catch (EngineException ex) { _note.Text = ex.Message; }
    }

    private async Task Use(string method, string role, string label)
    {
        if (_brain.SelectedItem is not string name) { _note.Text = "Save a key first, then pick a brain."; return; }
        var body = new JsonObject { ["name"] = name };
        if (role.Length > 0) body["role"] = role;
        try { await App.Engine.Call(method, body); _note.Text = $"{label}: {name.Split('/').Last()}. Your chats for that job now go to this service."; }
        catch (EngineException ex) { _note.Text = ex.Message; }
    }
}
