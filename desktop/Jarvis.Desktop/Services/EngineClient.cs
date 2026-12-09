using System.Diagnostics;
using System.IO;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace Jarvis.Desktop.Services;

/// <summary>
/// Starts the Python engine (python -m jarvis.engine) as a child process and talks to it over
/// its stdin/stdout, one JSON object per line. No network port is involved.
/// </summary>
public sealed class EngineClient : IDisposable
{
    private readonly Dictionary<long, TaskCompletionSource<JsonNode?>> _pending = new();
    private readonly object _lock = new();
    private Process? _proc;
    private long _nextId;

    /// <summary>Raised on the UI thread for every engine event: (name, data).</summary>
    public event Action<string, JsonNode?>? EventReceived;
    public event Action<string>? Exited;

    public string Home { get; }
    public bool Running => _proc is { HasExited: false };

    public EngineClient(string home) => Home = home;

    /// <summary>The project folder: JARVIS_HOME, else the first parent folder holding .venv + src/jarvis.</summary>
    /// <summary>The packed engine of an installed JARVIS (engine\jarvis-engine.exe next to the
    /// app), or null when running from the source folder.</summary>
    public static string? PackedEngine
    {
        get
        {
            var exe = Path.Combine(AppContext.BaseDirectory, "engine", "jarvis-engine.exe");
            return File.Exists(exe) ? exe : null;
        }
    }

    /// <summary>Where an installed JARVIS keeps its data: D:\JARVIS Files\App (C: is for
    /// programs), or the user's AppData when the PC has no D: drive.</summary>
    public static string InstalledHome()
    {
        var env = Environment.GetEnvironmentVariable("JARVIS_HOME");
        if (!string.IsNullOrWhiteSpace(env)) return env;
        var d = new DriveInfo("D");
        var dir = d.IsReady && d.DriveType == DriveType.Fixed
            ? @"D:\JARVIS Files\App"
            : Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "JARVIS");
        Directory.CreateDirectory(Path.Combine(dir, "data"));
        return dir;
    }

    public static string? FindHome()
    {
        if (PackedEngine is not null) return InstalledHome();
        var env = Environment.GetEnvironmentVariable("JARVIS_HOME");
        if (!string.IsNullOrWhiteSpace(env) && IsHome(env)) return env;
        for (var dir = new DirectoryInfo(AppContext.BaseDirectory); dir != null; dir = dir.Parent)
            if (IsHome(dir.FullName)) return dir.FullName;
        return null;
    }

    private static bool IsHome(string dir) =>
        File.Exists(Path.Combine(dir, ".venv", "Scripts", "python.exe")) &&
        Directory.Exists(Path.Combine(dir, "src", "jarvis"));

    /// <summary>When true the engine skips the spoken welcome.</summary>
    public bool Quiet { get; set; }

    public void Start()
    {
        var psi = new ProcessStartInfo
        {
            FileName = PackedEngine ?? Path.Combine(Home, ".venv", "Scripts", "python.exe"),
            WorkingDirectory = Home,
            UseShellExecute = false,
            RedirectStandardInput = true,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            CreateNoWindow = true,
            StandardOutputEncoding = new UTF8Encoding(false),
            StandardErrorEncoding = new UTF8Encoding(false),
        };
        if (PackedEngine is null)
        {
            psi.ArgumentList.Add("-m");
            psi.ArgumentList.Add("jarvis.engine");
        }
        psi.Environment["JARVIS_HOME"] = Home;
        psi.Environment["PYTHONIOENCODING"] = "utf-8";
        psi.Environment["PYTHONUNBUFFERED"] = "1";
        if (Quiet) psi.Environment["JARVIS_QUIET"] = "1"; // snapshot runs: no spoken welcome
        _proc = Process.Start(psi) ?? throw new InvalidOperationException("could not start the engine");
        _proc.StandardInput.AutoFlush = true;
        _proc.StandardInput.NewLine = "\n";
        _ = Task.Run(ReadLoop);
        _ = Task.Run(async () =>
        {
            // Drain stderr so the child never blocks; the engine logs to data/logs itself.
            while (await _proc.StandardError.ReadLineAsync() is not null) { }
        });
    }

    private async Task ReadLoop()
    {
        var proc = _proc!;
        string? line;
        while ((line = await proc.StandardOutput.ReadLineAsync()) is not null)
        {
            JsonNode? msg;
            try { msg = JsonNode.Parse(line); }
            catch (JsonException) { continue; }
            if (msg is not JsonObject obj) continue;
            if (obj.TryGetPropertyValue("event", out var ev) && ev is not null)
            {
                var name = ev.GetValue<string>();
                var data = obj["data"];
                Dispatch(() => EventReceived?.Invoke(name, data));
                continue;
            }
            if (obj["id"] is JsonValue idv && idv.TryGetValue<long>(out var id))
            {
                TaskCompletionSource<JsonNode?>? tcs;
                lock (_lock) { _pending.Remove(id, out tcs); }
                if (tcs is null) continue;
                if (obj["error"] is JsonObject err)
                    tcs.TrySetException(new EngineException(
                        err["type"]?.ToString() ?? "Error", err["message"]?.ToString() ?? ""));
                else
                    tcs.TrySetResult(obj["result"]?.DeepClone());
            }
        }
        lock (_lock)
        {
            foreach (var t in _pending.Values) t.TrySetException(new EngineException("Exited", "engine stopped"));
            _pending.Clear();
        }
        Dispatch(() => Exited?.Invoke("engine stopped"));
    }

    private static void Dispatch(Action a)
    {
        var app = System.Windows.Application.Current;
        if (app is null) return;
        app.Dispatcher.BeginInvoke(a);
    }

    /// <summary>Sends a request; returns its id (so streamed events can be matched) and the reply task.</summary>
    public (long Id, Task<JsonNode?> Reply) Send(string method, object? parameters = null)
    {
        if (!Running) return (0, Task.FromException<JsonNode?>(new EngineException("Offline", "engine is not running")));
        var id = Interlocked.Increment(ref _nextId);
        var tcs = new TaskCompletionSource<JsonNode?>(TaskCreationOptions.RunContinuationsAsynchronously);
        lock (_lock) { _pending[id] = tcs; }
        var line = JsonSerializer.Serialize(new { id, method, @params = parameters ?? new { } });
        try
        {
            lock (_proc!.StandardInput) { _proc.StandardInput.WriteLine(line); }
        }
        catch (IOException ex)
        {
            lock (_lock) { _pending.Remove(id); }
            tcs.TrySetException(new EngineException("Offline", ex.Message));
        }
        return (id, tcs.Task);
    }

    public Task<JsonNode?> Call(string method, object? parameters = null) => Send(method, parameters).Reply;

    public void Dispose()
    {
        if (_proc is null) return;
        try
        {
            // Closing stdin tells the engine to shut down cleanly (finish replies, stop services).
            _proc.StandardInput.Close();
            if (!_proc.WaitForExit(6000)) _proc.Kill(entireProcessTree: true);
        }
        catch (InvalidOperationException) { }
        catch (System.ComponentModel.Win32Exception) { }
        _proc.Dispose();
        _proc = null;
    }
}

public sealed class EngineException(string type, string message) : Exception(message)
{
    public string Type { get; } = type;
}
