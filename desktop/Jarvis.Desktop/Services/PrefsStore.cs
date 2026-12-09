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

    public static void Write(string key, JsonNode value)
    {
        lock (Lock)
        {
            var j = Read();
            j[key] = value;
            Directory.CreateDirectory(System.IO.Path.GetDirectoryName(PathOf)!);
            var tmp = PathOf + ".tmp";
            File.WriteAllText(tmp, j.ToJsonString(new JsonSerializerOptions { WriteIndented = true }));
            File.Move(tmp, PathOf, overwrite: true);
        }
    }
}
