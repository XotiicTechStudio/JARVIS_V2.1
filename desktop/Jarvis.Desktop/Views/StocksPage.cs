using System.Diagnostics;
using System.IO;
using System.Net.Http;
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Threading;
using Jarvis.Desktop.Controls;
using Jarvis.Desktop.Services;

namespace Jarvis.Desktop.Views;

/// <summary>
/// Stock Lab: the Stock Market World inside JARVIS. Paper trading only, with simulated money. The
/// bots, risk limits and records live in the Worlds server (`python -m worlds`, or
/// `jarvis-engine.exe --worlds` when installed). This page starts it, shows its real numbers and
/// opens the full dashboard (the 3D trading city) in the browser. It keeps running when JARVIS closes.
/// </summary>
public sealed class StocksPage : UserControl
{
    private const int Port = 8765;
    private static readonly string Origin = $"http://127.0.0.1:{Port}";
    private static readonly HttpClient Http = new() { Timeout = TimeSpan.FromSeconds(4) };

    private readonly HudPanel _equity = Ui.Stat("Paper equity", "…", "simulated money");
    private readonly HudPanel _today = Ui.Stat("Today (closed trades)", "…", "");
    private readonly HudPanel _bots = Ui.Stat("Bots running", "…", "");
    private readonly HudPanel _feed = Ui.Stat("Market data", "…", "");
    private readonly TextBlock _status = Ui.Text("", "Small", 12, "Muted", wrap: true);
    private readonly StackPanel _list = new();
    private readonly Button _start;
    private readonly Button _kill;
    private readonly DispatcherTimer _timer = new() { Interval = TimeSpan.FromSeconds(5) };
    private bool _killOn;

    public StocksPage()
    {
        var g = PageGrid.Make("Stock Lab", "Paper-trading bots on real market data. The money is simulated: no broker, no real orders.",
            Ui.Tag("Paper trading only: never real money", "Warn"));
        var open = Ui.Button("Open Stock Market World", primary: true, click: async (_, _) => await OpenDashboard(),
            tip: "Opens the dashboard and 3D trading city in your browser");
        _start = Ui.Button("Start the server", click: async (_, _) => { await EnsureServer(); await Load(); },
            tip: "Starts the Worlds server on this PC (127.0.0.1 only)");
        _kill = Ui.Button("Kill switch", click: async (_, _) => await ToggleKill(),
            tip: "Stops every new order at once; open positions close at the next bar's open");
        var buttons = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 0, 0, 10) };
        buttons.Children.Add(open);
        buttons.Children.Add(_start);
        buttons.Children.Add(_kill);

        var top = new StackPanel();
        top.Children.Add(Ui.Columns(4, _equity, _today, _bots, _feed));
        top.Children.Add(buttons);
        top.Children.Add(_status);

        var body = new Grid();
        body.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        body.RowDefinitions.Add(new RowDefinition());
        body.Children.Add(top);
        var bots = Ui.Section("Bots", Ui.Scroll(_list));
        bots.Margin = new Thickness(0, 10, 0, 0);
        Grid.SetRow(bots, 1);
        body.Children.Add(bots);
        PageGrid.Put(g, body, 2);
        Content = g;

        _timer.Tick += async (_, _) => await Load();
        Loaded += async (_, _) => { _timer.Start(); await Load(); };
        Unloaded += (_, _) => _timer.Stop();
    }

    // --- the Worlds server ------------------------------------------------------------------------

    /// <summary>Same folder as worlds.store.data_dir(): WORLDS_DATA, else D:\JARVIS Files\Worlds.</summary>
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

    private static async Task<JsonNode?> Call(HttpMethod method, string path, string? json = null)
    {
        var token = Token() ?? throw new InvalidOperationException("the Worlds server has no sign-in key yet");
        using var req = new HttpRequestMessage(method, Origin + path);
        req.Headers.Authorization = new AuthenticationHeaderValue("Bearer", token);
        if (json is not null) req.Content = new StringContent(json, Encoding.UTF8, "application/json");
        using var res = await Http.SendAsync(req);
        var text = await res.Content.ReadAsStringAsync();
        var node = text.Length > 0 ? JsonNode.Parse(text) : null;
        if (!res.IsSuccessStatusCode) throw new InvalidOperationException(node?["error"]?.ToString() ?? res.ReasonPhrase);
        return node;
    }

    /// <summary>Starts the server if it isn't running (the packed engine when installed, else the
    /// project's Python), then waits for it to answer.</summary>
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

    private async Task OpenDashboard()
    {
        if (!await EnsureServer()) return;
        var token = Token();
        if (token is null) { _status.Text = "The Worlds server has no sign-in key yet."; return; }
        // the key goes only to this PC's own server; it swaps it for a cookie and drops it from the address
        Process.Start(new ProcessStartInfo($"{Origin}/open?key={Uri.EscapeDataString(token)}") { UseShellExecute = true });
    }

    private async Task ToggleKill()
    {
        var on = !_killOn;
        var ask = on
            ? "Turn the kill switch ON? Every bot stops placing orders at once; open positions close at the next bar's open."
            : "Turn the kill switch OFF? Bots can place paper orders again.";
        if (MessageBox.Show(ask, "Stock Lab", MessageBoxButton.YesNo, MessageBoxImage.Warning) != MessageBoxResult.Yes) return;
        try { await Call(HttpMethod.Post, "/api/kill", on ? "{\"on\":true}" : "{\"on\":false}"); }
        catch (Exception e) { _status.Text = e.Message; }
        await Load();
    }

    // --- numbers ------------------------------------------------------------------------------------

    private static string Money(double v, bool sign = false) =>
        (v < 0 ? "-$" : sign ? "+$" : "$") + Math.Abs(v).ToString("#,0.00");

    private async Task Load()
    {
        if (!await Up())
        {
            foreach (var s in new[] { _equity, _today, _bots, _feed }) Ui.SetStat(s, "—");
            _start.Visibility = Visibility.Visible;
            _kill.IsEnabled = false;
            _list.Children.Clear();
            _list.Children.Add(Ui.Empty("", "The Worlds server is off",
                "Press Start the server, or Open Stock Market World. It runs on this PC only and keeps running when JARVIS closes."));
            return;
        }
        _start.Visibility = Visibility.Collapsed;
        _kill.IsEnabled = true;
        try
        {
            var s = await Call(HttpMethod.Get, "/api/state");
            if (s is null) return;
            var acct = s["account"]!;
            Ui.SetStat(_equity, Money((double)acct["equity"]!));
            var today = (double)acct["realized_today"]!;
            Ui.SetStat(_today, Money(today, true));
            var bots = s["bots"]!.AsArray();
            Ui.SetStat(_bots, $"{bots.Count(b => (string?)b!["status"] is not ("stopped" or "error"))} / {bots.Count}");
            var feed = s["feed"];
            Ui.SetStat(_feed, feed is null ? "none" : (bool)feed["realtime"]! ? "live (delayed)" : "replay");
            _killOn = (bool?)s["global_kill"] == true;
            _kill.Content = _killOn ? "Kill switch is ON: turn off" : "Kill switch";
            var halt = (string?)s["halt"];
            _status.Text = _killOn ? "Kill switch is ON: no new orders." : !string.IsNullOrEmpty(halt) ? "Trading halted: " + halt
                : feed is null ? "" : $"Data: {feed["provider"]} · {feed["source"]}";
            _list.Children.Clear();
            if (bots.Count == 0)
            {
                _list.Children.Add(Ui.Empty("", "No bots yet", "Open Stock Market World and make one on the Setup Card (QQQ, QQQ OG and QQQ TREND templates are there)."));
                return;
            }
            var widths = new double[] { 0, 130, 110, 110, 90 };
            _list.Children.Add(Ui.HeaderRow(widths, "Bot", "Status", "Today", "Trades today", "Auto"));
            foreach (var b in bots)
            {
                var cfg = b!["config"]!;
                var pnl = (double)b["today"]!["pnl"]!;
                var status = (bool?)b["killed"] == true ? "killed" : ((string?)b["status"] ?? "").Replace('_', ' ');
                _list.Children.Add(Ui.Row(widths,
                    Ui.Text($"{cfg["name"]}  ·  {cfg["symbol"]} · {cfg["strategy"]?["kind"]}", "Body"),
                    Ui.Text(status, "Small", 12, status is "stopped" ? "Muted" : status is "killed" or "error" ? "Bad" : "Ok"),
                    Ui.Text(Money(pnl, true), "Small", 12, pnl > 0 ? "Ok" : pnl < 0 ? "Bad" : "Muted"),
                    Ui.Text(((int)b["today"]!["trades"]!).ToString(), "Small", 12),
                    Ui.Text((bool)cfg["auto_trade"]! ? "paper" : "watch only", "Small", 12, "Muted")));
            }
        }
        catch (Exception e) { _status.Text = "Couldn't read the Worlds server: " + e.Message; }
    }
}
