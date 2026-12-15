using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using Jarvis.Desktop.Controls;
using Jarvis.Desktop.Services;

namespace Jarvis.Desktop.Views;

/// <summary>Server setup on the Discord page: whoever installs JARVIS picks their own server
/// (or lets auto setup find it), says per channel where he may talk, joins any active call and
/// switches his Discord features on or off. Nothing is tied to one person's server.</summary>
public sealed class DiscordServerSetup : StackPanel
{
    private readonly WrapPanel _servers = new() { Margin = new Thickness(0, 4, 0, 4) };
    private readonly ComboBox _call = new() { MinWidth = 260, Margin = new Thickness(0, 4, 8, 4) };
    private readonly StackPanel _flags = new();
    private readonly StackPanel _channels = new();
    private readonly TextBox _filter = Ui.Input("Find a channel", 60);
    private readonly TextBlock _note = Ui.Text("", "Small", 11.5, "Muted", wrap: true);
    private JsonNode? _last;

    private static readonly (string Key, string Label, string Tip)[] Modes =
    {
        ("talk", "Free", "He may post here by himself (pictures, answers)"),
        ("asked", "When told", "Only when you tell him to, or someone @mentions him"),
        ("never", "Never", "He never posts or answers here, even if told"),
    };

    public DiscordServerSetup()
    {
        Margin = new Thickness(0, 14, 0, 0);
        Children.Add(Ui.Text("Server setup", "Body", 13.5));
        Children.Add(Ui.Text("Your own servers and rules. Tick the servers he works in: every server the bot was added to is listed, even ones where you have no roles. He has no main chat: you say where he talks (\"say hi to Kaiden in the dummies chat\").", "Small", 11, "Muted", wrap: true));

        var auto = Ui.Button("Auto setup", click: async (_, _) => await Run("discord.auto_setup", null, "Ticked every server you manage."),
            tip: "Ticks every server the bot is in that you're in too. Channel choices stay.");
        var add = Ui.Button("Add to a server", click: (_, _) =>
        {
            var url = _last?["invite"]?.ToString() ?? "";
            if (!url.StartsWith("https://discord.com/oauth2/")) { _note.Text = "Start the bot first."; return; }
            System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(url) { UseShellExecute = true });
            Clipboard.SetText(url);
            _note.Text = "Opened Discord's page and copied the link: send it to another server's admin if you can't add it yourself. Then press Refresh and tick the server.";
        }, tip: "Opens Discord's page for adding the bot and copies the link for other servers' admins");
        auto.Margin = add.Margin = new Thickness(0, 0, 8, 0);
        Children.Add(Ui.Text("Servers", "Small", 12));
        Children.Add(_servers);
        Children.Add(new WrapPanel { Margin = new Thickness(0, 0, 0, 6), Children = { auto, add } });

        var join = Ui.Button("Join this call", primary: true, click: async (_, _) =>
        {
            if (_call.SelectedItem is ComboBoxItem it && it.Tag is not null)
                await Run("discord.join", new JsonObject { ["channel_id"] = it.Tag.ToString() }, "Joining…");
        }, tip: "You don't have to be in the call");
        var refresh = Ui.Button("Refresh", click: async (_, _) => await Load());
        Children.Add(Ui.Text("Active calls (anyone in them)", "Small", 12));
        Children.Add(new WrapPanel { Children = { _call, join, refresh } });

        Children.Add(Ui.Text("What he may do", "Small", 12, weight: FontWeights.SemiBold));
        Children.Add(_flags);

        Children.Add(Ui.Text("Where he talks", "Small", 12, weight: FontWeights.SemiBold));
        _filter.Margin = new Thickness(0, 4, 0, 6);
        _filter.Width = 300;
        _filter.Height = 32;
        _filter.HorizontalAlignment = HorizontalAlignment.Left;
        _filter.TextChanged += (_, _) => ShowChannels();
        Children.Add(_filter);
        Children.Add(_channels);
        Children.Add(_note);

        App.Engine.EventReceived += OnEvent;
        Unloaded += (_, _) => App.Engine.EventReceived -= OnEvent;
        Loaded += async (_, _) => { App.Engine.EventReceived -= OnEvent; App.Engine.EventReceived += OnEvent; await Load(); };
    }

    private void OnEvent(string name, JsonNode? d)
    {
        if (name == "discord.server") Dispatcher.Invoke(() => Show(d));
        else if (name == "discord.bot") Dispatcher.Invoke(async () => await Load());
    }

    private async Task Load()
    {
        try { Show(await App.Engine.Call("discord.server")); }
        catch (EngineException ex) { _note.Text = ex.Message; }
    }

    private async Task Set(JsonObject change) =>
        await Run("discord.server_set", new JsonObject { ["settings"] = change }, "Saved.");

    private async Task Run(string method, JsonObject? body, string ok)
    {
        try { Show(await App.Engine.Call(method, body)); _note.Text = ok; }
        catch (EngineException ex) { _note.Text = ex.Message; }
    }

    private void Show(JsonNode? r)
    {
        if (r is null) return;
        _last = r;
        var s = r["settings"];
        var running = r["running"]?.GetValue<bool>() == true;
        IsEnabled = running;
        if (!running) _note.Text = "Start the bot (Save and connect) to set up your server.";

        _servers.Children.Clear();
        var chosen = (s?["servers"]?.AsArray() ?? new JsonArray()).Select(x => x?.ToString()).ToList();
        foreach (var g in r["servers"]?.AsArray() ?? new JsonArray())
        {
            var id = g?["id"]?.ToString() ?? "";
            var box = new CheckBox
            {
                Content = $"{g?["name"]}  ({g?["members"]})",
                IsChecked = chosen.Contains(id),
                Margin = new Thickness(0, 0, 16, 4),
            };
            box.Click += async (_, _) =>
            {
                var now = chosen.Where(x => x != id).ToList();
                if (box.IsChecked == true) now.Add(id);
                var arr = new JsonArray();
                foreach (var x in now) arr.Add(x);
                await Set(new JsonObject { ["servers"] = arr });
            };
            _servers.Children.Add(box);
        }
        if (_servers.Children.Count == 0 && running)
            _servers.Children.Add(Ui.Text("The bot isn't in any server yet: press Add to a server.", "Small", 11, "Muted"));

        _call.Items.Clear();
        foreach (var c in r["calls"]?.AsArray() ?? new JsonArray())
        {
            var people = string.Join(", ", (c?["people"]?.AsArray() ?? new JsonArray()).Select(p => p?.ToString()));
            _call.Items.Add(new ComboBoxItem
            {
                Content = $"{c?["guild"]} / {c?["name"]}  ({people})" + (c?["here"]?.GetValue<bool>() == true ? "  · he's here" : ""),
                Tag = c?["id"]?.ToString(),
            });
        }
        if (_call.Items.Count == 0) _call.Items.Add(new ComboBoxItem { Content = "Nobody is in a call right now", IsEnabled = false });
        _call.SelectedIndex = 0;

        _flags.Children.Clear();
        foreach (var f in r["flags"]?.AsArray() ?? new JsonArray())
        {
            var key = f?["key"]?.ToString() ?? "";
            var box = new CheckBox
            {
                Content = f?["label"]?.ToString(),
                IsChecked = s?[key]?.GetValue<bool>() != false,
                Margin = new Thickness(0, 4, 0, 0),
            };
            box.Click += async (_, _) => await Set(new JsonObject { [key] = box.IsChecked == true });
            _flags.Children.Add(box);
        }
        ShowChannels();
    }

    private void ShowChannels()
    {
        _channels.Children.Clear();
        var want = _filter.Text.Trim().ToLowerInvariant();
        var shown = 0;
        string? lastCat = null;
        var list = (_last?["channels"]?.AsArray() ?? new JsonArray())
            .Where(c => c?["voice"]?.GetValue<bool>() != true)
            .OrderBy(c => c?["category"]?.ToString()).ThenBy(c => c?["position"]?.GetValue<int>() ?? 0);
        foreach (var c in list)
        {
            var name = c?["name"]?.ToString() ?? "";
            var cat = c?["category"]?.ToString() ?? "";
            if (want.Length > 0 && !name.ToLowerInvariant().Contains(want) && !cat.ToLowerInvariant().Contains(want)) continue;
            if (++shown > 120) break;
            if (cat != lastCat)
            {
                _channels.Children.Add(Ui.Text(cat.Length > 0 ? cat.ToUpperInvariant() : "NO CATEGORY", "Small", 10.5, "Muted"));
                lastCat = cat;
            }
            var id = c?["id"]?.ToString() ?? "";
            var mode = c?["mode"]?.ToString() ?? "asked";
            var row = new WrapPanel { Margin = new Thickness(8, 2, 0, 2) };
            row.Children.Add(new TextBlock { Text = "#" + name, Width = 220, Foreground = Ui.B("Text"), VerticalAlignment = VerticalAlignment.Center, TextTrimming = TextTrimming.CharacterEllipsis });
            foreach (var (key, label, tip) in Modes)
            {
                var b = Ui.Button(label, primary: key == mode, tip: tip, click: async (_, _) =>
                    await Set(new JsonObject { ["channels"] = new JsonObject { [id] = key } }));
                b.Margin = new Thickness(0, 0, 6, 0);
                b.Padding = new Thickness(8, 2, 8, 2);
                row.Children.Add(b);
            }
            _channels.Children.Add(row);
        }
        if (shown == 0)
            _channels.Children.Add(Ui.Text(IsEnabled ? "No text channels found (is the bot in your server?)." : "", "Small", 11, "Muted"));
    }
}
