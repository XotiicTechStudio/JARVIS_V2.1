using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using Jarvis.Desktop.Controls;
using Jarvis.Desktop.Services;

namespace Jarvis.Desktop.Views;

/// <summary>Settings → Discord bot: is it online, which call is it in, who's there and what it
/// heard; plus the setup steps when there's no token yet.</summary>
public sealed class DiscordBotPanel : StackPanel
{
    private readonly TextBlock _state = Ui.Text("", "Body", 13.5, wrap: true);
    private readonly TextBlock _detail = Ui.Text("", "Small", 12, wrap: true);
    private readonly TextBlock _heard = Ui.Text("", "Small", 12, "Muted", wrap: true);
    private readonly Button _leave;
    private readonly TextBlock _setup = Ui.Text(
        "Setup guide (once):" + Environment.NewLine +
        "1. Open discord.com/developers/applications → New Application (name it what you named JARVIS) → Bot → Reset Token → Copy." + Environment.NewLine +
        "2. Paste the token below. It's saved in JARVIS's .env file on this PC, never shown again and never sent anywhere but Discord." + Environment.NewLine +
        "3. In Discord: Settings → Advanced → Developer Mode on. Right-click your own name → Copy User ID. Paste it below (the bot follows you)." + Environment.NewLine +
        "4. Developer Portal → OAuth2 → URL Generator: tick bot + applications.commands, then Connect, Speak, Use Voice Activity. Open the link it makes and add the bot to your server." + Environment.NewLine +
        "5. Press Save. When you join a voice channel, the bot joins too (or type /jarvis-join).",
        "Small", 11.5, "Muted", wrap: true);
    private readonly PasswordBox _token = new() { Height = 30, MaxLength = 100, Margin = new Thickness(0, 2, 0, 6), ToolTip = "Bot token (hidden)" };
    private readonly TextBox _owner = Ui.Input("Your Discord user ID (numbers)", 21);
    private readonly TextBlock _saveNote = Ui.Text("", "Small", 11.5, "Muted", wrap: true);

    public DiscordBotPanel()
    {
        _leave = Ui.Button("Leave the call", click: async (_, _) => { try { await App.Engine.Call("discord.leave"); } catch (EngineException) { } });
        _leave.HorizontalAlignment = HorizontalAlignment.Left;
        _leave.Margin = new Thickness(0, 8, 0, 0);
        Children.Add(_state);
        Children.Add(_detail);
        Children.Add(_heard);
        Children.Add(_leave);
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
        remove.Margin = new Thickness(8, 0, 0, 0);
        Children.Add(new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 8, 0, 4), Children = { save, remove } });
        Children.Add(_saveNote);
        Children.Add(Ui.Text("Each person is heard separately, so people talking at once don't get mixed up. Your own voice is skipped (your mic already reaches JARVIS). The token stays in .env and is never shown here.", "Small", 11, "Muted", wrap: true));
        App.Engine.EventReceived += OnEvent;
        Unloaded += (_, _) => App.Engine.EventReceived -= OnEvent;
        Loaded += async (_, _) => { App.Engine.EventReceived -= OnEvent; App.Engine.EventReceived += OnEvent; await Load(); };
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
        _leave.Visibility = state == "in-call" ? Visibility.Visible : Visibility.Collapsed;
        (_state.Text, _state.Foreground) = state switch
        {
            "in-call" => ($"In the call: {r?["channel"]}", Ui.B("Ok")),
            "online" => ($"Online as {r?["bot"]}. It joins when you join a voice channel (or use /jarvis-join).", Ui.B("Ok")),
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
    }
}
