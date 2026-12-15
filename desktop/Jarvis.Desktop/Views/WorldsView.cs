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
        string[] Exes, string DataDir, Func<string, Task<bool>> IsUp, string[] Facts);

    private static string Local => Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
    private static string Docs => Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments);
    private static readonly HttpClient Http = new(new HttpClientHandler { UseProxy = false }) { Timeout = TimeSpan.FromSeconds(1.5) };

    public static World Stock => new(
        "Stock World", "NEXORA: the trading desk, its seven workers, the globe city and Boss Man.",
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
            "Starts on recorded SPY history (replay), so it works offline. Alpaca paper is optional and needs your own keys, entered in NEXORA's Broker setup.",
            "Live trading has its own manual switch inside NEXORA. JARVIS never turns it on.",
            "Closing the NEXORA window keeps its workers running: use Exit NEXORA in its menu to stop them.",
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
    private readonly TextBlock _where = Ui.Text("", "Small", 11.5, "Muted", wrap: true);
    private readonly Button _open;
    private readonly DispatcherTimer _timer = new() { Interval = TimeSpan.FromSeconds(4) };

    public WorldsView(World w)
    {
        _w = w;
        var g = PageGrid.Make(w.Title, w.Subtitle, Ui.Tag(w.Tag, w.TagBrush));
        _open = Ui.Button("Open " + w.Title, "", primary: true, click: (_, _) => Open());
        var top = new StackPanel();
        top.Children.Add(_status);
        _open.Margin = new Thickness(0, 12, 0, 0);
        _open.HorizontalAlignment = HorizontalAlignment.Left;
        top.Children.Add(_open);
        _where.Margin = new Thickness(0, 10, 0, 0);
        top.Children.Add(_where);

        var facts = new StackPanel();
        foreach (var f in w.Facts)
        {
            var t = Ui.Text("•  " + f, "Body", 13, wrap: true);
            t.Margin = new Thickness(0, 0, 0, 8);
            facts.Children.Add(t);
        }

        var body = new Grid();
        body.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        body.RowDefinitions.Add(new RowDefinition());
        body.Children.Add(Ui.Section("Status", top, glyph: ""));
        var about = Ui.Section("How it works", Ui.Scroll(facts), glyph: "");
        about.Margin = new Thickness(0, 12, 0, 0);
        Grid.SetRow(about, 1);
        body.Children.Add(about);
        PageGrid.Put(g, body, 2);
        Content = g;

        _timer.Tick += async (_, _) => await Refresh();
        Loaded += async (_, _) => { _timer.Start(); await Refresh(); };
        Unloaded += (_, _) => _timer.Stop();
    }

    private string? Exe => _w.Exes.FirstOrDefault(File.Exists);

    private async Task<bool> Up()
    {
        try { return await _w.IsUp(_w.DataDir); }
        catch (Exception) { return false; }   // not running, no info file yet, or not answering
    }

    private async Task Refresh()
    {
        var exe = Exe;
        var up = await Up();
        _status.Text = up ? $"{_w.Title} is running. Open brings its window to the front."
            : exe is null ? $"{_w.Title} isn't on this PC yet. Install it, then come back here."
            : $"{_w.Title} is not running. Open starts it.";
        _open.IsEnabled = exe is not null;
        _where.Text = exe is null ? "Looked in:\n" + string.Join("\n", _w.Exes) : "App: " + exe;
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
