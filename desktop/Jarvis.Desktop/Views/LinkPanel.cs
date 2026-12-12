using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using Jarvis.Desktop.Controls;
using Jarvis.Desktop.Services;

namespace Jarvis.Desktop.Views;

/// <summary>Linked PCs (Settings): pair this PC with your other PCs over home Wi-Fi (or Tailscale). Off by default; a
/// one-time code pairs them; each PC keeps its own permissions and a linked PC can never approve
/// anything here.</summary>
public sealed class LinkPanel : StackPanel
{
    private readonly CheckBox _on = new() { Content = "Link this PC with my other PCs (home Wi-Fi or Tailscale)" };
    private readonly CheckBox _tools = new() { Content = "Linked PCs may use safe tools here (never ones needing approval)", Margin = new Thickness(0, 8, 0, 0) };
    private readonly TextBlock _state = Ui.Text("", "Small", 12, "Muted", wrap: true);
    private readonly TextBlock _code = Ui.Text("", "Body", 22, "Accent");
    private readonly TextBox _addr = Ui.Input("Other PC's address (leave empty on the same Wi-Fi)", 100);
    private readonly TextBox _pcode = Ui.Input("Code shown on the other PC", 20);
    private readonly TextBlock _note = Ui.Text("", "Small", 11.5, "Muted", wrap: true);
    private readonly StackPanel _peers = new() { Margin = new Thickness(0, 8, 0, 0) };
    private readonly TextBlock _face = Ui.Text("", "Small", 12, "Muted", wrap: true);
    private readonly StackPanel _away = new() { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 6, 0, 0), Visibility = Visibility.Collapsed };
    private readonly TextBlock _awayText = Ui.Text("", "Body", 13.5, "Accent");

    public LinkPanel()
    {
        _on.Click += async (_, _) => await Do("link.enable", new JsonObject { ["on"] = _on.IsChecked == true });
        _tools.Click += async (_, _) => await Do("link.tools", new JsonObject { ["on"] = _tools.IsChecked == true });
        Children.Add(_on);
        _state.Margin = new Thickness(0, 6, 0, 4);
        Children.Add(_state);
        _code.Visibility = Visibility.Collapsed;
        Children.Add(_code);
        var show = Ui.Button("Show a pairing code", click: async (_, _) => await Do("link.pair_start"),
            tip: "Shows a one-time code (10 minutes) to type on your other PC");
        show.Margin = new Thickness(0, 4, 0, 8);
        show.HorizontalAlignment = HorizontalAlignment.Left;
        Children.Add(show);
        _addr.Margin = _pcode.Margin = new Thickness(0, 0, 0, 6);
        Children.Add(_addr);
        Children.Add(_pcode);
        var join = Ui.Button("Link", primary: true, click: async (_, _) => await Join());
        join.HorizontalAlignment = HorizontalAlignment.Left;
        Children.Add(join);
        Children.Add(_tools);
        _away.Children.Add(_awayText);
        var back = Ui.Button("Call him back here", primary: true, click: async (_, _) => { await Transfer.Recall(); await Load(); });
        back.Margin = new Thickness(12, 0, 0, 0);
        _away.Children.Add(back);
        Children.Add(_away);
        Children.Add(_peers);
        Children.Add(_note);
        var help = Ui.Text("On the same Wi-Fi nothing else is needed: turn this on on both PCs, show a code on one and type only the code on the other " +
            "(it finds the PC by itself; Windows may ask once to allow JARVIS on private networks). Everything between them is encrypted. " +
            "For PCs in different places, install Tailscale on both and type the 100.x.y.z address. " +
            "A linked PC can ask him things, hand over a chat and copy his face; it can never approve anything here.",
            "Small", 11.5, "Muted", wrap: true);
        help.Margin = new Thickness(0, 8, 0, 0);
        Children.Add(help);

        // His face (the picture hologram) is personal art: it is never in the installer, so a new
        // PC shows the wireframe face until the picture is copied over (from a linked PC or a file).
        var faceTitle = Ui.Text("His face", "PanelTitle", 14);
        faceTitle.Margin = new Thickness(0, 14, 0, 2);
        Children.Add(faceTitle);
        Children.Add(_face);
        var pick = Ui.Button("Load face from a file…", click: async (_, _) => await PickFace(),
            tip: "Pick face.png (face.json must be next to it). On your main PC they are in D:\\JARVIS Files\\App\\data\\avatar");
        pick.Margin = new Thickness(0, 6, 0, 0);
        pick.HorizontalAlignment = HorizontalAlignment.Left;
        Children.Add(pick);
        Loaded += async (_, _) => { await Load(); await LoadFaceState(); };
        Action<string, JsonNode?> moved = (n, _) => { if (n.StartsWith("presence.")) Dispatcher.InvokeAsync(Load); };
        Loaded += (_, _) => App.Engine.EventReceived += moved;
        Unloaded += (_, _) => App.Engine.EventReceived -= moved;
    }

    private async Task LoadFaceState()
    {
        try
        {
            var a = await App.Engine.Call("avatar.info");
            _face.Text = a?["available"]?.GetValue<bool>() == true
                ? "This PC has his picture face."
                : "This PC has no picture face yet, so he shows the wireframe face. Copy it from a linked PC (Copy face, below " +
                  "each linked PC) or load face.png + face.json from your main PC's D:\\JARVIS Files\\App\\data\\avatar folder.";
        }
        catch (EngineException ex) { _face.Text = ex.Message; }
    }

    private async Task PickFace()
    {
        var dlg = new Microsoft.Win32.OpenFileDialog { Title = "Pick face.png (face.json must be next to it)", Filter = "face.png|face.png" };
        if (dlg.ShowDialog() != true) return;
        await Face("avatar.import", new JsonObject { ["path"] = dlg.FileName });
    }

    private async Task Face(string method, JsonObject body)
    {
        try { await App.Engine.Call(method, body); _note.Text = "Face loaded. The hologram uses it now."; }
        catch (EngineException ex) { _note.Text = ex.Message; }
        await LoadFaceState();
    }

    private async Task Do(string method, JsonObject? body = null)
    {
        try { Show(await App.Engine.Call(method, body)); _note.Text = ""; }
        catch (EngineException ex) { _note.Text = ex.Message; await Load(); }
    }

    private async Task Join()
    {
        try
        {
            Show(await App.Engine.Call("link.pair_join", new JsonObject { ["address"] = _addr.Text.Trim(), ["code"] = _pcode.Text.Trim() }));
            _pcode.Text = "";
            _note.Text = "Linked.";
        }
        catch (EngineException ex) { _note.Text = ex.Message; }
    }

    private async Task Load()
    {
        try { Show(await App.Engine.Call("link.status")); }
        catch (EngineException ex) { _note.Text = ex.Message; }
    }

    private void Show(JsonNode? r)
    {
        if (r is null) return;
        bool on = r["on"]?.GetValue<bool>() == true;
        _on.IsChecked = on;
        _tools.IsChecked = r["tools"]?.GetValue<bool>() == true;
        _state.Text = on ? $"On. This PC ({r["name"]}) is at {r["address"]}." : (r["error"]?.ToString() is { Length: > 0 } err ? err : "Off.");
        var p = r["pairing"];
        if (p is JsonObject)
        {
            var c = p["code"]?.ToString() ?? "";
            int left = (p["expires_in"]?.GetValue<int>() ?? 0) / 60;
            _code.Text = c.Length == 12 ? $"{c[..4]}-{c[4..8]}-{c[8..]}   ({left} min left)" : c;
            _code.Visibility = Visibility.Visible;
        }
        else _code.Visibility = Visibility.Collapsed;
        var away = r["away"];
        _away.Visibility = away is JsonObject ? Visibility.Visible : Visibility.Collapsed;
        _awayText.Text = away is JsonObject ? $"JARVIS is on {away["to"]} right now." : "";
        _peers.Children.Clear();
        foreach (var peer in r["peers"]?.AsArray() ?? new JsonArray())
        {
            if (peer is null) continue;
            string id = peer["id"]?.ToString() ?? "", name = peer["name"]?.ToString() ?? "";
            var row = new DockPanel { Margin = new Thickness(0, 0, 0, 6) };
            var unlink = Ui.Button("Unlink", click: async (_, _) =>
            {
                if (MessageBox.Show($"Unlink {name}? It won't be able to reach this PC any more.", "JARVIS",
                        MessageBoxButton.YesNo) == MessageBoxResult.Yes)
                    await Do("link.forget", new JsonObject { ["id"] = id });
            });
            DockPanel.SetDock(unlink, Dock.Right);
            row.Children.Add(unlink);
            var copy = Ui.Button("Copy face", click: async (_, _) => await Face("link.get_face", new JsonObject { ["id"] = id }),
                tip: $"Copies his picture face from {name} to this PC");
            copy.Margin = new Thickness(0, 0, 6, 0);
            DockPanel.SetDock(copy, Dock.Right);
            row.Children.Add(copy);
            var go = Ui.Button("Send JARVIS", primary: true, click: async (_, _) => { await Transfer.Send(id, name); await Load(); },
                tip: $"He leaves this PC and appears on {name}");
            go.Margin = new Thickness(0, 0, 6, 0);
            DockPanel.SetDock(go, Dock.Right);
            row.Children.Add(go);
            row.Children.Add(Ui.Text($"{name} ({peer["os"]})", "Body", 13.5));
            _peers.Children.Add(row);
        }
    }
}
