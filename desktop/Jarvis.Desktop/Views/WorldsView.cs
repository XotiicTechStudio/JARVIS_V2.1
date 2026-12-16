using System.Diagnostics;
using System.IO;
using System.Net.Http;
using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Threading;
using Jarvis.Desktop.Controls;

namespace Jarvis.Desktop.Views;

/// <summary>
/// The two worlds are their own apps now (2026-12-15): NEXORA is the Stock World (paper trading
/// desk, globe city, Boss Man) and Agent World Globe is the agents' planet. This page finds the
/// app on this PC, shows whether it is running (it asks the app itself on 127.0.0.1) and opens it.
/// JARVIS never sends orders or changes broker settings from here.
/// </summary>
public sealed class WorldsView : UserControl
{
    public sealed record World(string Title, string Subtitle, string Tag, string TagBrush,
        string[] Exes, string DataDir, Func<string, Task<bool>> IsUp, string[] Facts,
        Func<string, Task<string>>? Live = null);

    private static string Local => Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
    private static string Docs => Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments);
    private static readonly HttpClient Http = new(new HttpClientHandler { UseProxy = false }) { Timeout = TimeSpan.FromSeconds(1.5) };

    public static World Stock => new(
        "NEXORA", "Your paper-trading app: the bots, the watchlist, past days, All charts, the globe city and Boss Man.",
        "Paper trading by default: real money stays locked", "Warn",
        new[]
        {
            Path.Combine(Local, "Programs", "NexoraGlobe", "NEXORA.exe"),
            Path.Combine(Docs, "NexoraGlobe", "Windows", "NEXORA", "NEXORA.exe"),
            Path.Combine(Docs, "NEXORA-Source", "dist", "NEXORA", "NEXORA.exe"),
        },
        Path.Combine(Local, "NEXORA"),
        async dir =>
        {
            // NEXORA writes service.json {port, token}; /api/ping answers {"product": "NEXORA"}
            var info = JsonNode.Parse(await File.ReadAllTextAsync(Path.Combine(dir, "service.json")));
            var req = new HttpRequestMessage(HttpMethod.Get, $"http://127.0.0.1:{(int)info!["port"]!}/api/ping");
            req.Headers.Add("X-Nexora", (string)info["token"]!);
            using var r = await Http.SendAsync(req);
            return (string?)JsonNode.Parse(await r.Content.ReadAsStringAsync())?["product"] == "NEXORA";
        },
        new[]
        {
            "Seven Python workers trade SPY with fixed, tested rules; Scout studies them and suggests changes you approve or undo.",
            "Auto paper: at every market open the bots trade the Alpaca PAPER account by themselves and close everything before the bell. Paper money only.",
            "Live trading has its own manual switch inside NEXORA. JARVIS never turns it on.",
            "Watchlist: 6 bots per symbol (the two that failed the exam are benched) paper trade QQQ, AAPL, MSFT, NVDA, AMZN, META, TSLA, BTC, ETH, SOL (crypto during 9:30-16:00 ET) plus the 5 most-traded stocks of the day, each with its own budget and ledger. All charts shows every one live.",
            "Ask JARVIS \"how did the bots do today?\" or \"show past days\": he reads NEXORA (he can't trade).",
        },
        async dir =>
        {
            var info = JsonNode.Parse(await File.ReadAllTextAsync(Path.Combine(dir, "service.json")));
            var req = new HttpRequestMessage(HttpMethod.Get, $"http://127.0.0.1:{(int)info!["port"]!}/api/watchlist");
            req.Headers.Add("X-Nexora", (string)info["token"]!);
            using var r = await Http.SendAsync(req);
            var js = JsonNode.Parse(await r.Content.ReadAsStringAsync());
            var rows = js?["symbols"]?.AsArray();
            if (rows is null || rows.Count == 0) return "The watchlist isn't running. Start it in NEXORA (POST /api/watchlist/start).";
            var sb = new System.Text.StringBuilder();
            foreach (var x in rows)
            {
                var net = (double?)x?["net"] ?? 0;
                sb.AppendLine($"{(string?)x?["symbol"],-8}  {((bool?)x?["holding"] == true ? "HOLDING" : "flat   ")}  trades {(int?)x?["trades"] ?? 0,2}  net {net,8:+0.000;-0.000}   {(string?)x?["note"]}");
            }
            sb.AppendLine($"Total paper net today: {(double?)js?["net"] ?? 0:+0.000;-0.000}");
            // past days: realized results per day from NEXORA's ledgers (GET /api/history)
            try
            {
                var hreq = new HttpRequestMessage(HttpMethod.Get, $"http://127.0.0.1:{(int)info["port"]!}/api/history");
                hreq.Headers.Add("X-Nexora", (string)info["token"]!);
                using var hr = await Http.SendAsync(hreq);
                var days = JsonNode.Parse(await hr.Content.ReadAsStringAsync())?["days"]?.AsArray();
                sb.AppendLine();
                sb.AppendLine("PAST DAYS (closed trades, paper)");
                if (days is null || days.Count == 0) sb.AppendLine("No finished paper days yet.");
                else foreach (var d in days.Take(10))
                    sb.AppendLine($"{(string?)d?["day"]}  net {(double?)d?["net"] ?? 0,8:+0.000;-0.000}  sells {(int?)d?["trades"] ?? 0,3}{((bool?)d?["open"] == true ? "  (positions still open)" : "")}");
            }
            catch (Exception) { sb.AppendLine("Past days need NEXORA 1.4.1 or newer."); }
            return sb.ToString().TrimEnd();
        });

    public static World Agents => new(
        "Agent World", "The agents' planet: eight robots with homes, a shared factory and the Mind Sphere.",
        "Runs on your local models (Ollama)", "Accent",
        new[]
        {
            Path.Combine(Docs, "AgentWorld", "Release", "Globe-Smart", "AgentWorldGlobe", "AgentWorldGlobe.exe"),
            Path.Combine(Docs, "AgentWorld", "Release", "Globe", "AgentWorldGlobe", "AgentWorldGlobe.exe"),
        },
        Path.Combine(Local, "XotiicTech", "AgentWorldGlobe"),
        async dir =>
        {
            // Agent World writes its port to <profile>\port; /api/agents/ping answers {"app": "Agent World"}
            var port = int.Parse((await File.ReadAllTextAsync(Path.Combine(dir, "port"))).Trim());
            var req = new HttpRequestMessage(HttpMethod.Get, $"http://127.0.0.1:{port}/api/agents/ping");
            req.Headers.Add("X-Worlds", "1");
            using var r = await Http.SendAsync(req);
            return r.IsSuccessStatusCode && (string?)JsonNode.Parse(await r.Content.ReadAsStringAsync())?["app"] == "Agent World";
        },
        new[]
        {
            "Give the team a job: Atlas splits it, Nova plans, Scout researches, Byte codes, Ledger checks numbers and Judge reviews.",
            "Each robot gets the best model you have installed for its job: a code model for Byte, the strongest general model for the thinking roles.",
            "Robots remember what went wrong on earlier tasks and are reminded of it on similar work.",
            "Closing the window keeps jobs running: use the Settings gear in Agent World to shut it down.",
        });

    private readonly World _w;
    private readonly TextBlock _status = Ui.Text("Checking…", "Body", 15, wrap: true);
    private readonly TextBlock _hours = Ui.Text("", "Body", 14, "Accent", wrap: true);
    private readonly TextBlock _where = Ui.Text("", "Small", 11.5, "Muted", wrap: true);
    private readonly Button _open;
    private readonly TextBlock _live = new() { FontFamily = new System.Windows.Media.FontFamily("Consolas"), FontSize = 12.5, TextWrapping = TextWrapping.NoWrap };
    private readonly DispatcherTimer _timer = new() { Interval = TimeSpan.FromSeconds(4) };

    public WorldsView(World w)
    {
        _w = w;
        var g = PageGrid.Make(w.Title, w.Subtitle, Ui.Tag(w.Tag, w.TagBrush));
        _open = Ui.Button("Open " + w.Title, "", primary: true, click: (_, _) => Open());
        var top = new StackPanel();
        if (w.Live is not null)
        {
            _hours.Margin = new Thickness(0, 0, 0, 8);
            top.Children.Add(_hours);
        }
        top.Children.Add(_status);
        _open.Margin = new Thickness(0, 12, 0, 0);
        _open.HorizontalAlignment = HorizontalAlignment.Left;
        if (w.Live is not null)
        {
            var row = new StackPanel { Orientation = Orientation.Horizontal };
            top.Children.Add(row);
            top.Children.Remove(_open);
            row.Children.Add(_open);
            var charts = Ui.Button("All charts", "\uE9D9", click: async (_, _) => await OpenCharts());
            charts.Margin = new Thickness(8, 12, 0, 0);
            row.Children.Add(charts);
        }
        else top.Children.Add(_open);
        _where.Margin = new Thickness(0, 10, 0, 0);
        top.Children.Add(_where);
        if (w.Live is not null)
        {
            var auto = new CheckBox { Content = "Start NEXORA with JARVIS (it paper trades by itself when the market opens)", Margin = new Thickness(0, 10, 0, 0),
                                      IsChecked = Services.PrefsStore.Bool("nexora_autostart", true) };
            auto.Click += (_, _) => Services.PrefsStore.Write("nexora_autostart", auto.IsChecked == true);
            top.Children.Add(auto);
        }

        var facts = new StackPanel();
        foreach (var f in w.Facts)
        {
            var t = Ui.Text("•  " + f, "Body", 13, wrap: true);
            t.Margin = new Thickness(0, 0, 0, 8);
            facts.Children.Add(t);
        }

        var body = new Grid();
        body.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        body.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        body.RowDefinitions.Add(new RowDefinition());
        body.Children.Add(Ui.Section("Status", top, glyph: ""));
        if (w.Live is not null)
        {
            _live.Foreground = Ui.B("Text");
            var live = Ui.Section("Watchlist (paper money)", Ui.Scroll(_live), glyph: "\uE9D2");
            live.Margin = new Thickness(0, 12, 0, 0);
            Grid.SetRow(live, 1);
            body.Children.Add(live);
        }
        var about = Ui.Section("How it works", Ui.Scroll(facts), glyph: "");
        about.Margin = new Thickness(0, 12, 0, 0);
        Grid.SetRow(about, 2);
        body.Children.Add(about);
        PageGrid.Put(g, body, 2);
        Content = g;

        _timer.Tick += async (_, _) => await Refresh();
        Loaded += async (_, _) => { _timer.Start(); await Refresh(); };
        Unloaded += (_, _) => _timer.Stop();
    }

    private string? Exe => _w.Exes.FirstOrDefault(File.Exists);

    /// <summary>When JARVIS starts: start NEXORA in the background (no window) if it isn't running and
    /// "Start with JARVIS" is on. NEXORA's own Auto paper setting then starts the SPY paper session and
    /// the watchlist; they wait for the open and trade on the Alpaca PAPER account only. The updated
    /// source copy (NEXORA-Source) is preferred over the older installed exe.</summary>
    public static async Task AutoStartStockAsync()
    {
        if (!Services.PrefsStore.Bool("nexora_autostart", true)) return;
        var w = Stock;
        try { if (await w.IsUp(w.DataDir)) return; } catch (Exception) { }
        var src = Path.Combine(Docs, "NEXORA-Source");
        try
        {
            // the installed NEXORA first (it is rebuilt with each release); the source folder only as a fallback
            if (w.Exes.FirstOrDefault(File.Exists) is { } exe)
                Process.Start(new ProcessStartInfo(exe, "--no-browser") { WorkingDirectory = Path.GetDirectoryName(exe)!, UseShellExecute = false });
            else if (File.Exists(Path.Combine(src, "nexora", "__main__.py")))
                Process.Start(new ProcessStartInfo("python", "-m nexora --no-browser") { WorkingDirectory = src, CreateNoWindow = true, UseShellExecute = false });
        }
        catch (Exception) { }  // no Python / no NEXORA: the page says so
    }

    private async Task<bool> Up()
    {
        try { return await _w.IsUp(_w.DataDir); }
        catch (Exception) { return false; }   // not running, no info file yet, or not answering
    }

    /// <summary>US stock market hours (9:30-16:00 New York) in this PC's own time zone, whether it is open
    /// now, and how long until it opens or closes. Weekends are closed; exchange holidays aren't known here.</summary>
    public static string MarketHours(DateTime utcNow)
    {
        var ny = TimeZoneInfo.FindSystemTimeZoneById("Eastern Standard Time");
        var me = TimeZoneInfo.Local;
        var nyNow = TimeZoneInfo.ConvertTimeFromUtc(utcNow, ny);
        DateTime Local(DateTime nyDay, int h, int m) =>
            TimeZoneInfo.ConvertTimeToUtc(nyDay.Date.AddHours(h).AddMinutes(m), ny).ToLocalTime();
        var day = nyNow.Date;
        var open = Local(day, 9, 30);
        var close = Local(day, 16, 0);
        var nowLocal = utcNow.ToLocalTime();
        var zone = me.IsDaylightSavingTime(nowLocal) ? me.DaylightName : me.StandardName;
        var abbr = string.Concat(zone.Split(' ').Where(x => x.Length > 0).Select(x => x[0]));
        string T(DateTime t) => t.ToString("h:mm tt");
        string Left(TimeSpan d) => d.TotalHours >= 1 ? $"{(int)d.TotalHours}h {d.Minutes}m" : $"{Math.Max(0, d.Minutes)}m";
        bool weekday = nyNow.DayOfWeek is not (DayOfWeek.Saturday or DayOfWeek.Sunday);
        string state;
        if (weekday && nowLocal >= open && nowLocal < close) state = $"OPEN now: closes in {Left(close - nowLocal)}";
        else if (weekday && nowLocal < open) state = $"Closed: opens in {Left(open - nowLocal)}";
        else
        {
            var next = day.AddDays(1);
            while (next.DayOfWeek is DayOfWeek.Saturday or DayOfWeek.Sunday) next = next.AddDays(1);
            state = $"Closed: next open {Local(next, 9, 30):ddd} {T(Local(next, 9, 30))}";
        }
        return $"Market hours today: opens {T(open)}, closes {T(close)} ({abbr}, your time).   {state}";
    }

    private async Task Refresh()
    {
        if (_w.Live is not null) _hours.Text = MarketHours(DateTime.UtcNow);
        var exe = Exe;
        var up = await Up();
        _status.Text = up ? $"{_w.Title} is running. Open brings its window to the front."
            : exe is null ? $"{_w.Title} isn't on this PC yet. Install it, then come back here."
            : $"{_w.Title} is not running. Open starts it.";
        _open.IsEnabled = exe is not null;
        _where.Text = exe is null ? "Looked in:\n" + string.Join("\n", _w.Exes) : "App: " + exe;
        if (_w.Live is not null)
        {
            try { _live.Text = up ? await _w.Live(_w.DataDir) : $"Start {_w.Title} to see the watchlist."; }
            catch (Exception) { _live.Text = "The watchlist needs NEXORA 1.4.1 or newer."; }
        }
    }

    /// <summary>The big screen: every symbol's live chart and what each bot is doing (NEXORA's charts.html).</summary>
    private async Task OpenCharts()
    {
        try
        {
            var info = JsonNode.Parse(await File.ReadAllTextAsync(Path.Combine(_w.DataDir, "service.json")));
            var url = $"http://127.0.0.1:{(int)info!["port"]!}/charts.html#{(string)info["token"]!}";
            Process.Start(new ProcessStartInfo(url) { UseShellExecute = true });
        }
        catch (Exception) { _status.Text = "Start NEXORA first, then open All charts."; }
    }

    private void Open()
    {
        var exe = Exe;
        if (exe is null) return;
        try
        {
            // the app itself reuses a running copy and only opens a new window onto it
            Process.Start(new ProcessStartInfo(exe) { WorkingDirectory = Path.GetDirectoryName(exe)!, UseShellExecute = true });
            _status.Text = $"Opening {_w.Title}…";
        }
        catch (Exception e) { _status.Text = $"Couldn't open {_w.Title}: {e.Message}"; }
    }
}
