using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using Jarvis.Desktop.Services;

namespace Jarvis.Desktop.Views;

/// <summary>Moving JARVIS between linked PCs (Windows or Mac): he leaves this PC with an
/// animation and appears on the other one. The engine does the work (link.send_jarvis,
/// link.recall); the dock plays "presence.left" / "presence.arrived".</summary>
public static class Transfer
{
    public static async Task Send(string id, string name)
    {
        try { await App.Engine.Call("link.send_jarvis", new JsonObject { ["id"] = id }); }
        catch (EngineException ex) { MessageBox.Show($"Couldn't send JARVIS to {name}: {ex.Message}", "JARVIS"); }
    }

    public static async Task Recall()
    {
        try { await App.Engine.Call("link.recall"); }
        catch (EngineException ex) { MessageBox.Show(ex.Message, "JARVIS"); }
    }

    /// <summary>Fills a menu with "Send to (PC)" items for every linked PC.</summary>
    public static async Task FillMenu(MenuItem menu)
    {
        menu.Items.Clear();
        JsonNode? st = null;
        try { st = await App.Engine.Call("link.status"); }
        catch (EngineException) { }
        var peers = st?["peers"]?.AsArray() ?? new JsonArray();
        if (st?["on"]?.GetValue<bool>() != true || peers.Count == 0)
        {
            var none = new MenuItem { Header = "No linked PCs yet (Settings > Linked PCs)" };
            none.Click += (_, _) => Shell.Open("settings");
            menu.Items.Add(none);
            return;
        }
        foreach (var p in peers)
        {
            if (p is null) continue;
            string id = p["id"]?.ToString() ?? "", name = p["name"]?.ToString() ?? "other PC";
            var item = new MenuItem { Header = $"{name} ({p["os"]})" };
            item.Click += async (_, _) => await Send(id, name);
            menu.Items.Add(item);
        }
    }
}
