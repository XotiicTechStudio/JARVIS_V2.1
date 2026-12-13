using System.Diagnostics;
using System.IO;
using System.Net.Http;
using System.Net.Http.Headers;
using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Threading;
using Jarvis.Desktop.Controls;
using Jarvis.Desktop.Services;

namespace Jarvis.Desktop.Views;

/// <summary>
/// Agent HQ: where the builders are. The project factory (a warehouse with a conveyor per row:
/// video, coding, Roblox, 3D, music, general) runs in the Worlds server, on its own page apart
/// from the Stock Market World. This page shows the real state of the floor and opens the 3D
/// warehouse in the browser. Cards move only on a real agent run that passed review, or by you.
/// </summary>
public sealed class AgentsPage : UserControl
{
    private const int Port = 8765;
    private static readonly string Origin = $"http://127.0.0.1:{Port}";
    private static readonly HttpClient Http = new() { Timeout = TimeSpan.FromSeconds(4) };

    private readonly HudPanel _cards = Ui.Stat("Projects on the floor", "…", "");
    private readonly HudPanel _working = Ui.Stat("Agents working", "…", "");
    private readonly HudPanel _you = Ui.Stat("Waiting for you", "…", "");
    private readonly HudPanel _stuck = Ui.Stat("Stuck", "…", "need a look");
    private readonly TextBlock _status = Ui.Text("", "Small", 12, "Muted", wrap: true);
    private readonly StackPanel _list = new();
    private readonly Button _start;
    private readonly DispatcherTimer _timer = new() { Interval = TimeSpan.FromSeconds(5) };

    public AgentsPage()
    {
        var g = PageGrid.Make("Agent HQ", "Agent World: your agents' planet. Jobs at the fountain, thoughts in the Brain, and projects on the warehouse conveyors.",
            Ui.Tag("Agents use your local AI (Ollama)", "Accent"));
        var open = Ui.Button("Open Agent World", primary: true, click: async (_, _) => await OpenHq(),
            tip: "Opens Agent World (the agents' planet and the project warehouse) in your browser");
        _start = Ui.Button("Start the server", click: async (_, _) => { await EnsureServer(); await Load(); },
            tip: "Starts the Worlds server on this PC (127.0.0.1 only)");
        var buttons = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 0, 0, 10) };
        buttons.Children.Add(open);
        buttons.Children.Add(_start);

        var top = new StackPanel();
        top.Children.Add(Ui.Columns(4, _cards, _working, _you, _stuck));
        top.Children.Add(buttons);
        top.Children.Add(_status);

        var body = new Grid();
        body.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        body.RowDefinitions.Add(new RowDefinition());
        body.Children.Add(top);
        var floor = Ui.Section("The floor right now", Ui.Scroll(_list));
        floor.Margin = new Thickness(0, 10, 0, 0);
        Grid.SetRow(floor, 1);
        body.Children.Add(floor);
        PageGrid.Put(g, body, 2);
        Content = g;

        _timer.Tick += async (_, _) => await Load();
        Loaded += async (_, _) => { _timer.Start(); await Load(); };
        Unloaded += (_, _) => _timer.Stop();
    }

    // --- the Worlds server (same one Stock Lab uses) ----------------------------------------------
    private static string DataDir()
    {
        var env = Environment.GetEnvironmentVariable("WORLDS_DATA");
        if (!string.IsNullOrWhiteSpace(env)) return env;
        return Directory.Exists(@"D:\")
            ? @"D:\JARVIS Files\Worlds"
            : Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), "JARVIS Worlds");
    }

    private static string? Token()
    {
        var env = Environment.GetEnvironmentVariable("WORLDS_TOKEN");
        if (!string.IsNullOrWhiteSpace(env) && env.Length >= 24) return env;
        var f = Path.Combine(DataDir(), "api_token");
        try { return File.Exists(f) ? File.ReadAllText(f).Trim() : null; } catch (IOException) { return null; }
    }

    private static async Task<bool> Up()
    {
        try { return (await Http.GetAsync(Origin + "/api/health")).IsSuccessStatusCode; }
        catch (Exception) { return false; }
    }

    private static async Task<JsonNode?> Get(string path)
    {
        var token = Token() ?? throw new InvalidOperationException("the Worlds server has no sign-in key yet");
        using var req = new HttpRequestMessage(HttpMethod.Get, Origin + path);
        req.Headers.Authorization = new AuthenticationHeaderValue("Bearer", token);
        using var res = await Http.SendAsync(req);
        if (res.StatusCode == System.Net.HttpStatusCode.NotFound)
            throw new InvalidOperationException("the Worlds server running on this PC is an older version without Agent World. Close it (or restart the PC) and press Start the server.");
        var text = await res.Content.ReadAsStringAsync();
        JsonNode? node;
        try { node = text.Length > 0 ? JsonNode.Parse(text) : null; }
        catch (System.Text.Json.JsonException) { throw new InvalidOperationException("the Worlds server gave an answer this page can't read (" + (int)res.StatusCode + ")"); }
        if (!res.IsSuccessStatusCode) throw new InvalidOperationException(node?["error"]?.ToString() ?? res.ReasonPhrase);
        return node;
    }

    private async Task<bool> EnsureServer()
    {
        if (await Up()) return true;
        var home = EngineClient.FindHome();
        var packed = EngineClient.PackedEngine;
        var psi = new ProcessStartInfo { UseShellExecute = false, CreateNoWindow = true };
        if (packed is not null)
        {
            psi.FileName = packed;
            psi.WorkingDirectory = Path.GetDirectoryName(packed)!;
            psi.ArgumentList.Add("--worlds");
        }
        else if (home is not null)
        {
            psi.FileName = Path.Combine(home, ".venv", "Scripts", "python.exe");
            psi.WorkingDirectory = Path.Combine(home, "src");
            psi.Environment["PYTHONPATH"] = Path.Combine(home, "src");
            psi.ArgumentList.Add("-m");
            psi.ArgumentList.Add("worlds");
        }
        else
        {
            _status.Text = "Can't find the Worlds program on this PC.";
            return false;
        }
        foreach (var a in new[] { "--no-browser", "--port", Port.ToString() }) psi.ArgumentList.Add(a);
        _status.Text = "Starting the Worlds server…";
        try { Process.Start(psi); }
        catch (Exception e) { _status.Text = "Could not start the Worlds server: " + e.Message; return false; }
        for (var i = 0; i < 40; i++)
        {
            await Task.Delay(500);
            if (await Up()) { _status.Text = ""; return true; }
        }
        _status.Text = "The Worlds server didn't answer. Is port 8765 used by another program?";
        return false;
    }

    private async Task OpenHq()
    {
        if (!await EnsureServer()) return;
        var token = Token();
        if (token is null) { _status.Text = "The Worlds server has no sign-in key yet."; return; }
        // the key goes only to this PC's own server; it swaps it for a cookie and opens Agent HQ
        Process.Start(new ProcessStartInfo($"{Origin}/open?key={Uri.EscapeDataString(token)}&to=agents") { UseShellExecute = true });
    }

    // --- the floor ----------------------------------------------------------------------------------
    private async Task Load()
    {
        if (!await Up())
        {
            foreach (var s in new[] { _cards, _working, _you, _stuck }) Ui.SetStat(s, "—");
            _start.Visibility = Visibility.Visible;
            _list.Children.Clear();
            _list.Children.Add(Ui.Empty("", "The Worlds server is off",
                "Press Start the server, or Open Agent World. It runs on this PC only and keeps running when JARVIS closes."));
            return;
        }
        _start.Visibility = Visibility.Collapsed;
        try
        {
            var b = await Get("/api/factory");
            if (b is null) return;
            var rows = b["rows"]!.AsArray();
            var cards = rows.SelectMany(r => r!["cards"]!.AsArray().Select(c => (row: (string?)r["name"] ?? "", c: c!))).ToList();
            int Count(string st) => cards.Count(x => (string?)x.c["state"] == st);
            Ui.SetStat(_cards, cards.Count.ToString());
            Ui.SetStat(_working, Count("working").ToString());
            Ui.SetStat(_you, Count("needs_you").ToString());
            Ui.SetStat(_stuck, Count("stuck").ToString());
            _status.Text = "";
            _list.Children.Clear();
            if (cards.Count == 0)
            {
                _list.Children.Add(Ui.Empty("", "The floor is empty",
                    "Open Agent World, go into the Builders warehouse and put a project on a conveyor (video, coding, Roblox, 3D, music or general), or put one of JARVIS's planned projects on the floor."));
                return;
            }
            var widths = new double[] { 0, 130, 150, 160 };
            _list.Children.Add(Ui.HeaderRow(widths, "Project", "Line", "Station", "State"));
            foreach (var (row, c) in cards)
            {
                var st = (string?)c["state"] ?? "";
                var label = st switch
                {
                    "working" => "agents working", "needs_you" => "your turn", "stuck" => "stuck: see report",
                    "queued" => "queued", "done" => "finished", _ => "waiting for agents",
                };
                _list.Children.Add(Ui.Row(widths,
                    Ui.Text((string?)c["title"] ?? "", "Body"),
                    Ui.Text(row, "Small", 12, "Muted"),
                    Ui.Text((string?)c["station_label"] ?? "", "Small", 12),
                    Ui.Text(label, "Small", 12, st is "stuck" ? "Bad" : st is "needs_you" ? "Warn" : st is "working" or "done" ? "Ok" : "Muted")));
            }
        }
        catch (Exception e) { _status.Text = "Couldn't read the Worlds server: " + e.Message; }
    }
}
