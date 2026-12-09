using System.IO;
using System.Text.Json.Nodes;
using System.Windows.Media;

namespace Jarvis.Desktop.Services;

/// <summary>Reads data/ui.json (shared with the engine and Settings). Missing or bad values fall back to defaults.</summary>
public sealed class Prefs
{
    public bool BootEnabled { get; init; } = true;
    public bool BootSound { get; init; } = true;
    public bool ReadySound { get; init; } = true;
    public bool StepSound { get; init; }
    public int Volume { get; init; } = 60;
    public bool ReducedMotion { get; init; }
    public string PowerChoice { get; init; } = "jarvis";
    public string TickChoice { get; init; } = "select";
    public string ReadyChoice { get; init; } = "warm";

    public static Prefs Load(string home)
    {
        try
        {
            var j = JsonNode.Parse(File.ReadAllText(Path.Combine(home, "data", "ui.json"))) as JsonObject;
            if (j is null) return new Prefs();
            bool B(string k, bool d) => j[k] is JsonValue v && v.TryGetValue<bool>(out var b) ? b : d;
            int I(string k, int d) => j[k] is JsonValue v && v.TryGetValue<int>(out var i) ? i : d;
            string S(string k, string d) => j[k] is JsonValue v && v.TryGetValue<string>(out var s) && s.Length <= 30 ? s : d;
            return new Prefs
            {
                BootEnabled = B("boot_enabled", true), BootSound = B("boot_sound", true),
                ReadySound = B("ready_sound", true), StepSound = B("step_sound", false),
                Volume = Math.Clamp(I("volume", 60), 0, 100), ReducedMotion = B("reduced_motion", false),
                PowerChoice = S("power_choice", "jarvis"), TickChoice = S("tick_choice", "select"),
                ReadyChoice = S("ready_choice", "warm"),
            };
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException or System.Text.Json.JsonException)
        {
            return new Prefs();
        }
    }
}

/// <summary>Plays the same sounds as ui/sounds.py; data/sounds/*.wav override them.</summary>
public static class Sounds
{
    private static readonly Dictionary<string, Dictionary<string, string>> Choices = new()
    {
        ["power"] = new() { ["jarvis"] = "kenney/power_jarvis", ["forcefield"] = "kenney/power_forcefield", ["rise"] = "kenney/power_rise", ["soft"] = "power_on" },
        ["tick"] = new() { ["select"] = "kenney/tick_select", ["toggle"] = "kenney/tick_toggle", ["glass"] = "kenney/tick_glass", ["soft"] = "tick" },
        ["ready"] = new() { ["warm"] = "kenney/ready_warm", ["bright"] = "kenney/ready_bright", ["double"] = "kenney/ready_double", ["soft"] = "ready" },
    };
    private static readonly Dictionary<string, string> UserFile = new() { ["power"] = "power_on", ["tick"] = "tick", ["ready"] = "ready" };
    private static readonly List<MediaPlayer> Playing = new();

    public static void Play(string home, string slot, string choice, int volume)
    {
        var mine = Path.Combine(home, "data", "sounds", UserFile[slot] + ".wav");
        string path;
        if (File.Exists(mine)) path = mine;
        else
        {
            var opts = Choices[slot];
            var rel = opts.TryGetValue(choice, out var r) ? r : opts.Values.First();
            path = Path.Combine(home, "src", "jarvis", "assets", "sounds", rel.Replace('/', Path.DirectorySeparatorChar) + ".wav");
            if (!File.Exists(path)) // installed: the sounds ship next to the app
                path = Path.Combine(AppContext.BaseDirectory, "assets", "sounds", rel.Replace('/', Path.DirectorySeparatorChar) + ".wav");
        }
        if (!File.Exists(path)) return;
        var p = new MediaPlayer { Volume = volume / 100.0 };
        p.MediaEnded += (_, _) => { p.Close(); Playing.Remove(p); };
        Playing.Add(p); // keep a reference so it is not collected mid-sound
        p.Open(new Uri(path));
        p.Play();
    }
}
