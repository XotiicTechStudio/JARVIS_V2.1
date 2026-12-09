using System.IO;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace Jarvis.Desktop.Services;

/// <summary>Reads and updates single keys in data/ui.json (shared with the engine), atomically.</summary>
public static class PrefsStore
{
    private static string PathOf => System.IO.Path.Combine(App.Home, "data", "ui.json");
    private static readonly object Lock = new();

    public static JsonObject Read()
    {
        lock (Lock)
        {
            try { return JsonNode.Parse(File.ReadAllText(PathOf)) as JsonObject ?? new JsonObject(); }
            catch (Exception ex) when (ex is IOException or JsonException or UnauthorizedAccessException) { return new JsonObject(); }
        }
    }

    public static bool Bool(string key, bool fallback) =>
        Read()[key] is JsonValue v && v.TryGetValue<bool>(out var b) ? b : fallback;

    public static int Int(string key, int fallback) =>
        Read()[key] is JsonValue v && v.TryGetValue<int>(out var i) ? i : fallback;

    public static string Str(string key, string fallback) =>
        Read()[key] is JsonValue v && v.TryGetValue<string>(out var s) ? s : fallback;

    public static double Dbl(string key, double fallback)
    {
        if (Read()[key] is not JsonValue v) return fallback;
        if (v.TryGetValue<double>(out var d)) return d;
        return v.TryGetValue<int>(out var i) ? i : fallback;
    }

    public static void Remove(string key)
    {
        lock (Lock)
        {
            var o = Read();
            if (o.Remove(key)) Save(o);
        }
    }

    private static void Save(JsonObject j)
    {
        lock (Lock)
        {
            Directory.CreateDirectory(System.IO.Path.GetDirectoryName(PathOf)!);
            var tmp = PathOf + ".tmp";
            File.WriteAllText(tmp, j.ToJsonString(new JsonSerializerOptions { WriteIndented = true }));
            File.Move(tmp, PathOf, overwrite: true);
        }
    }

    public static void Write(string key, JsonNode value)
    {
        lock (Lock)
        {
            var j = Read();
            j[key] = value;
            Save(j);
        }
    }
}
