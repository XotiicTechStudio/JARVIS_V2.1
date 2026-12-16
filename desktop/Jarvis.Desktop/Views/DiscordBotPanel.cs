using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using Jarvis.Desktop.Controls;
using Jarvis.Desktop.Services;

namespace Jarvis.Desktop.Views;

/// <summary>The Discord bot's control panel (on the Discord page): is it online, which call is it
/// in, who's there and what it heard; join your call, leave, stop talking, reply style, test mode,
/// setup, the AI friend and deleting Discord data.</summary>
public sealed class DiscordBotPanel : StackPanel
{
    private readonly TextBlock _state = Ui.Text("", "Body", 13.5, wrap: true);
    private readonly TextBlock _detail = Ui.Text("", "Small", 12, wrap: true);
    private readonly TextBlock _heard = Ui.Text("", "Small", 12, "Muted", wrap: true);
    // Ignore buttons for people in the call, and the ignored list with Unignore
    private readonly WrapPanel _ignore = new() { Margin = new Thickness(0, 6, 0, 0) };
    private readonly Button _leave, _join, _stop, _mute;
    private readonly StackPanel _modes = new() { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 4, 0, 2) };
    private readonly TextBlock _modeNote = Ui.Text("", "Small", 11, "Muted", wrap: true);
    private readonly TextBlock _setup = Ui.Text(
        "Setup guide (once):" + Environment.NewLine +
        "1. Open discord.com/developers/applications → New Application (name it what you named JARVIS) → Bot → Reset Token → Copy." + Environment.NewLine +
        "2. Paste the token below. It's saved in JARVIS's .env file on this PC, never shown again and never sent anywhere but Discord." + Environment.NewLine +
        "3. In Discord: Settings → Advanced → Developer Mode on. Right-click your own name → Copy User ID. Paste it below (only you can ignore people and use owner commands)." + Environment.NewLine +
        "4. Developer Portal → OAuth2 → URL Generator: tick bot + applications.commands, then Connect, Speak, Use Voice Activity. Open the link it makes and add the bot to your server." + Environment.NewLine +
        "5. Press Save. Join a voice channel, then press Join my call (or type /jarvis-join). He never joins on his own.",
        "Small", 11.5, "Muted", wrap: true);
    private readonly PasswordBox _token = new()
    {
        Height = 34, MaxLength = 100, Margin = new Thickness(0, 2, 0, 6), ToolTip = "Bot token (hidden)",
        Padding = new Thickness(10, 6, 10, 6), BorderThickness = new Thickness(1), VerticalContentAlignment = VerticalAlignment.Center,
        Background = new System.Windows.Media.SolidColorBrush(System.Windows.Media.Color.FromArgb(0x70, 0, 0, 0)),
    };
    private readonly TextBox _owner = Ui.Input("Your Discord user ID (numbers)", 21);
    private readonly TextBlock _saveNote = Ui.Text("", "Small", 11.5, "Muted", wrap: true);
    private readonly TextBox _friendId = Ui.Input("AI friend's bot ID (numbers)", 21);
    private readonly TextBox _friendName = Ui.Input("AI friend's name, e.g. Friday", 40);
    private readonly TextBlock _friendNote = Ui.Text("", "Small", 11.5, "Muted", wrap: true);
    private readonly CheckBox _name = new() { Content = "Answer when someone just says \"jarvis\" (not only @mentions)", Margin = new Thickness(0, 10, 0, 0) };
    private readonly CheckBox _test = new() { Content = "Test mode: the bot hears me too", Margin = new Thickness(0, 10, 0, 0) };

    public DiscordBotPanel()
    {
        _token.Foreground = Ui.B("Text");
        _token.CaretBrush = Ui.B("Text");
        _token.BorderBrush = Ui.B("Edge");
        _join = Ui.Button("Join my call", primary: true, click: async (_, _) => await Do("discord.join", "Joining your call…"),
            tip: "The bot joins the voice channel you are in right now");
        _leave = Ui.Button("Leave call", click: async (_, _) => await Do("discord.leave", "Left. Nothing from the call is kept."),
            tip: "The bot leaves; the call's conversation is deleted");
        _stop = Ui.Button("Stop talking", click: async (_, _) => await Do("discord.stop", ""), tip: "Stops what the bot is saying");
        _mute = Ui.Button("Mute in Discord", click: async (_, _) => await Do("discord.mute", ""),
            tip: "He stays in the call but says nothing out loud there (your PC voice is separate)");
        _join.Margin = _leave.Margin = _stop.Margin = _mute.Margin = new Thickness(0, 0, 8, 6);
        Children.Add(_state);
        Children.Add(new WrapPanel { Margin = new Thickness(0, 8, 0, 6), Children = { _join, _leave, _stop, _mute } });
        Children.Add(_detail);
        Children.Add(_heard);
        Children.Add(_ignore);
        Children.Add(new DiscordServerSetup());

        var styleHead = Ui.Text("How he talks", "Body", 13.5);
        styleHead.Margin = new Thickness(0, 12, 0, 0);
        Children.Add(styleHead);
        foreach (var (key, label) in new[] { ("normal", "Normal"), ("funny", "Funny"), ("naughty", "Unfiltered") })
        {
            var b = Ui.Button(label, click: async (_, _) => await SetMode(key),
                tip: key == "naughty" ? "Unfiltered replies. Permissions and approvals still apply." : null);
            b.Tag = key;
            b.Margin = new Thickness(0, 0, 6, 0);
            _modes.Children.Add(b);
        }
        Children.Add(_modes);
        _modeNote.Text = "Applies to the bot and to JARVIS everywhere. Unfiltered never skips a permission or an approval.";
        Children.Add(_modeNote);
        _setup.Margin = new Thickness(0, 10, 0, 0);
        Children.Add(_setup);
        Children.Add(Ui.Text("Bot token (leave empty to keep the saved one)", "Small", 12));
        Children.Add(_token);
        Children.Add(Ui.Text("Your Discord user ID", "Small", 12));
        Children.Add(_owner);
        var save = Ui.Button("Save and connect", primary: true, click: async (_, _) => await SaveConfig(false));
        var remove = Ui.Button("Remove bot", click: async (_, _) =>
        {
            if (MessageBox.Show("Remove the bot token and user ID from JARVIS?", "Discord bot", MessageBoxButton.YesNo) == MessageBoxResult.Yes)
                await SaveConfig(true);
        });
        var wipe = Ui.Button("Delete Discord data", click: async (_, _) =>
        {
            try
            {
                var r = await App.Engine.Call("discord.forget");
                _saveNote.Text = r?["message"]?.ToString() ?? "Deleted.";
                await Load();
            }
            catch (EngineException ex) { _saveNote.Text = ex.Message; }
        }, tip: "Deletes every Discord chat, call conversation and anything heard. Also: say or type \"delete Discord data\".");
        save.Margin = remove.Margin = wipe.Margin = new Thickness(0, 0, 8, 8);
        Children.Add(new WrapPanel { Margin = new Thickness(0, 8, 0, 0), Children = { save, remove, wipe } });
        Children.Add(_saveNote);
        _test.Click += async (_, _) =>
        {
            try { await App.Engine.Call("discord.test_mode", new JsonObject { ["on"] = _test.IsChecked == true }); }
            catch (EngineException ex) { _saveNote.Text = ex.Message; }
        };
        Children.Add(_test);
        _name.Click += async (_, _) =>
        {
            try { await App.Engine.Call("discord.name_trigger", new JsonObject { ["on"] = _name.IsChecked == true }); }
            catch (EngineException ex) { _saveNote.Text = ex.Message; }
        };
        Children.Add(_name);
        Children.Add(Ui.Text("Needs \"Message Content Intent\" switched on for your bot in the Discord Developer Portal (Bot page) first, or Discord refuses to connect. Same cooldown, ignore list and no-pings rules as @mentions.", "Small", 11, "Muted", wrap: true));
        Children.Add(Ui.Text("For testing alone: join a voice channel and say \"Jarvis, …\"; the bot answers in the call, and your PC mic waits while it's in the call. Turn it off for normal use.", "Small", 11, "Muted", wrap: true));

        var head = Ui.Text("AI friend (another AI bot to chat with)", "Body", 13.5);
        head.Margin = new Thickness(0, 14, 0, 2);
        Children.Add(head);
        Children.Add(Ui.Text("In Discord, right-click your friend's bot → Copy User ID (Developer Mode on). Then in a channel both bots can see, type /jarvis-friend with a topic. They keep talking (JARVIS waits while the other bot is typing and picks the chat back up if it goes quiet), up to 30 replies; /jarvis-friend-stop or \"jarvis stop\" ends it. Only you can start or stop it.", "Small", 11, "Muted", wrap: true));
        Children.Add(Ui.Text("Bot ID", "Small", 12));
        Children.Add(_friendId);
        Children.Add(Ui.Text("Name", "Small", 12));
        Children.Add(_friendName);
        var setFriend = Ui.Button("Save AI friend", primary: true, click: async (_, _) => await SaveFriend(_friendId.Text, _friendName.Text));
        var clearFriend = Ui.Button("Remove", click: async (_, _) => { _friendId.Text = ""; _friendName.Text = ""; await SaveFriend("", ""); });
        clearFriend.Margin = new Thickness(8, 0, 0, 0);
        Children.Add(new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 8, 0, 4), Children = { setFriend, clearFriend } });
        Children.Add(_friendNote);
        Children.Add(Ui.Text("Text: @mention the bot, reply to it, or use /jarvis. In Discord, everyone (you included) can only ask questions and search the web: nobody can use this PC from Discord. Nothing from Discord goes into his memory, and chats are deleted after 5 quiet minutes.", "Small", 11, "Muted", wrap: true));
        Children.Add(Ui.Text("Each person is heard separately, so people talking at once don't get mixed up. Your own voice is skipped (your mic already reaches JARVIS). Saying only \"Jarvis Jarvis…\" is ignored; anyone who calls him too often is ignored for a minute; if too much comes at once he says so and takes a short break. The token stays in .env and is never shown here.", "Small", 11, "Muted", wrap: true));
        App.Engine.EventReceived += OnEvent;
        Unloaded += (_, _) => App.Engine.EventReceived -= OnEvent;
        Loaded += async (_, _) => { App.Engine.EventReceived -= OnEvent; App.Engine.EventReceived += OnEvent; await Load(); };
    }

    private async Task Do(string method, string note)
    {
        try
        {
            await App.Engine.Call(method);
            if (note.Length > 0) _saveNote.Text = note;
        }
        catch (EngineException ex) { _saveNote.Text = ex.Message; }
        await Load();
    }

    private async Task SetMode(string mode)
    {
        try
        {
            var r = await App.Engine.Call("discord.mode", new JsonObject { ["mode"] = mode });
            ShowMode(r?["mode"]?.ToString() ?? mode);
            _modeNote.Text = r?["message"]?.ToString() ?? "";
        }
        catch (EngineException ex) { _modeNote.Text = ex.Message; }
    }

    private void ShowMode(string mode)
    {
        foreach (var b in _modes.Children.OfType<Button>())
        {
            bool on = (string)b.Tag == mode;
            b.Opacity = on ? 1 : 0.55;
            b.BorderBrush = on ? Ui.B("Accent") : Ui.B("Edge");
            b.FontWeight = on ? FontWeights.SemiBold : FontWeights.Normal;
        }
    }

    private async Task SaveConfig(bool clear)
    {
        var body = clear ? new JsonObject { ["clear"] = true }
                         : new JsonObject { ["token"] = _token.Password, ["owner_id"] = _owner.Text.Trim() };
        try
        {
            await App.Engine.Call("discord.configure", body);
            _token.Clear();
            _saveNote.Text = clear ? "Removed." : "Saved. Connecting…";
            await Load();
        }
        catch (EngineException ex) { _saveNote.Text = "Not saved: " + ex.Message; }
    }

    private async Task SaveFriend(string id, string name)
    {
        try
        {
            var r = await App.Engine.Call("discord.friend", new JsonObject { ["id"] = id.Trim(), ["name"] = name.Trim() });
            _friendNote.Text = r?["friend"] is null ? "AI friend removed." : $"Saved: {r["friend"]?["name"]}. Use /jarvis-friend in Discord to start.";
        }
        catch (EngineException ex) { _friendNote.Text = "Not saved: " + ex.Message; }
    }

    private void OnEvent(string name, JsonNode? d)
    {
        if (name is "discord.bot" or "discord.heard") Dispatcher.Invoke(async () => await Load());
    }

    private async Task Load()
    {
        JsonNode? r;
        try { r = await App.Engine.Call("discord.status"); }
        catch (EngineException ex) { _state.Text = "Engine offline: " + ex.Message; return; }
        var state = r?["state"]?.ToString() ?? "off";
        var configured = r?["configured"]?.GetValue<bool>() ?? false;
        var error = r?["error"]?.ToString() ?? "";
        _setup.Visibility = configured && state != "error" ? Visibility.Collapsed : Visibility.Visible;
        if (r?["owner_id"]?.ToString() is { Length: > 0 } oid && _owner.Text.Length == 0) _owner.Text = oid;
        _test.IsChecked = r?["test_mode"]?.GetValue<bool>() == true;
        _name.IsChecked = r?["name_trigger"]?.GetValue<bool>() == true;
        if (r?["friend"] is JsonObject fr && _friendId.Text.Length == 0)
        {
            _friendId.Text = fr["id"]?.ToString() ?? "";
            _friendName.Text = fr["name"]?.ToString() ?? "";
        }
        if (r?["friend_chat"]?.GetValue<bool>() == true) _friendNote.Text = "Chatting with your AI friend right now.";
        bool live = state is "online" or "in-call";
        _join.IsEnabled = live && state != "in-call";
        _leave.IsEnabled = _stop.IsEnabled = state == "in-call";
        _mute.Content = r?["muted"]?.GetValue<bool>() == true ? "Unmute in Discord" : "Mute in Discord";
        try { ShowMode((await App.Engine.Call("discord.mode"))?["mode"]?.ToString() ?? "normal"); }
        catch (EngineException) { }
        (_state.Text, _state.Foreground) = state switch
        {
            "in-call" => ($"In the call: {r?["channel"]}", Ui.B("Ok")),
            "online" => ($"Online as {r?["bot"]}. Press Join my call (or /jarvis-join) to bring him into your call.", Ui.B("Ok")),
            "connecting" => ("Connecting to Discord…", Ui.B("Accent")),
            "error" => ("Problem: " + error, Ui.B("Warn")),
            _ => (configured ? "Off" : "Not set up yet (no DISCORD_TOKEN in .env).", Ui.B("Muted")),
        };
        var people = r?["people"]?.AsArray().Select(p => p?.ToString()).Where(p => !string.IsNullOrEmpty(p)).ToList() ?? new();
        _detail.Text = state == "in-call"
            ? (people.Count > 0 ? "Hearing: " + string.Join(", ", people) : "Nobody else in the channel yet.") +
              $"   ·   encrypted frames read: {r?["decrypted"]}" + ((r?["decrypt_failed"]?.GetValue<int>() ?? 0) > 0 ? $", failed: {r?["decrypt_failed"]}" : "")
            : "";
        var heard = r?["heard"]?.AsArray().Select(h => h?.ToString()).ToList() ?? new();
        _heard.Text = heard.Count > 0 ? "Last heard:" + Environment.NewLine + string.Join(Environment.NewLine, heard.TakeLast(5)) : "";
        ShowIgnore(r);
    }

    private void ShowIgnore(JsonNode? r)
    {
        _ignore.Children.Clear();
        foreach (var m in r?["members"]?.AsArray() ?? new JsonArray())
        {
            string id = m?["id"]?.ToString() ?? "", name = m?["name"]?.ToString() ?? "";
            if (id.Length == 0) continue;
            var b = Ui.Button("Ignore " + name, click: async (_, _) =>
            {
                if (MessageBox.Show($"Ignore {name}? He won't hear or answer them until you unignore them.", "JARVIS",
                        MessageBoxButton.YesNo) == MessageBoxResult.Yes) await SetIgnored(id, name, true);
            }, tip: "He stops hearing and answering this person (voice and messages)");
            b.Margin = new Thickness(0, 0, 6, 6);
            _ignore.Children.Add(b);
        }
        foreach (var m in r?["ignored"]?.AsArray() ?? new JsonArray())
        {
            string id = m?["id"]?.ToString() ?? "", name = m?["name"]?.ToString() ?? "";
            if (id.Length == 0) continue;
            var b = Ui.Button("Unignore " + name, click: async (_, _) => await SetIgnored(id, name, false),
                tip: "He listens to this person again");
            b.Margin = new Thickness(0, 0, 6, 6);
            _ignore.Children.Add(b);
        }
    }

    private async Task SetIgnored(string id, string name, bool on)
    {
        try { await App.Engine.Call("discord.ignore", new JsonObject { ["id"] = id, ["name"] = name, ["on"] = on }); await Load(); }
        catch (EngineException ex) { _saveNote.Text = ex.Message; }
    }
}
