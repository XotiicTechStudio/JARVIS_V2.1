using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using Jarvis.Desktop.Controls;
using Jarvis.Desktop.Services;

namespace Jarvis.Desktop.Views;

/// <summary>Settings > Camera: the webcam is off until you turn it on. Everything runs on this PC: pictures are never
/// saved or uploaded; only your face's numbers are kept so he knows you (Forget my face deletes them).</summary>
public sealed class CameraPanel : StackPanel
{
    private readonly CheckBox _on = new() { Content = "Use the webcam" };
    private readonly TextBlock _light = Ui.Text("", "Body", 13, "Accent");
    private readonly TextBlock _state = Ui.Text("", "Small", 12, "Muted", wrap: true);
    private readonly ComboBox _index = new() { Width = 150, Margin = new Thickness(0, 6, 0, 0), HorizontalAlignment = HorizontalAlignment.Left };
    private readonly CheckBox _mood = new() { Content = "Read my expressions (tired, stressed, focused, happy...)", Margin = new Thickness(0, 8, 0, 0) };
    private readonly CheckBox _signs = new() { Content = "Hand signs: thumbs up = yes, down = no, palm = stop", Margin = new Thickness(0, 4, 0, 0) };
    private readonly CheckBox _presence = new() { Content = "Notice when I leave and come back", Margin = new Thickness(0, 4, 0, 0) };
    private readonly CheckBox _clap = new() { Content = "Double clap when I'm back: \"Welcome back, boss\" + news", Margin = new Thickness(0, 4, 0, 0) };
    private readonly CheckBox _printer = new() { Content = "Watch my 3D printer: warn me if a print fails", Margin = new Thickness(0, 4, 0, 0) };
    private readonly TextBlock _face = Ui.Text("", "Small", 12, "Muted", wrap: true);
    private bool _loading = true;

    public CameraPanel()
    {
        Children.Add(_on);
        Children.Add(_light);
        Children.Add(_state);
        for (var i = 0; i < 4; i++) _index.Items.Add($"Camera {i + 1}");
        _index.SelectedIndex = 0;
        Children.Add(_index);
        foreach (var c in new[] { _mood, _signs, _presence, _clap, _printer }) Children.Add(c);
        var faceRow = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 10, 0, 0) };
        faceRow.Children.Add(Ui.Button("Learn my face", "", primary: true, click: async (_, _) => await Learn(),
            tip: "Look at the camera for about 6 seconds. Learn again in a different outfit or light to help him."));
        faceRow.Children.Add(new Border { Width = 8 });
        faceRow.Children.Add(Ui.Button("Forget my face", "", click: async (_, _) => await Forget()));
        Children.Add(faceRow);
        Children.Add(_face);
        Children.Add(Ui.Text("Everything stays on this PC: pictures are never saved or sent anywhere, only your face's numbers (so he knows you in any outfit). The double clap tells you what NEXORA (weekdays), the agents and JARVIS did while you were gone, and also works without a webcam, after you've been quiet for 10 minutes. Thumbs up never okays a risky action: those still need a click in Approvals.", "Small", 11.5, "Muted", wrap: true));

        _on.Click += async (_, _) => await Set(new JsonObject { ["camera_on"] = _on.IsChecked == true });
        _index.SelectionChanged += async (_, _) => await Set(new JsonObject { ["camera_index"] = _index.SelectedIndex });
        void Bind(CheckBox box, string key) => box.Click += async (_, _) => await Set(new JsonObject { [key] = box.IsChecked == true });
        Bind(_mood, "camera_mood");
        Bind(_signs, "camera_signs");
        Bind(_presence, "camera_presence");
        Bind(_clap, "clap_welcome");
        Bind(_printer, "camera_printer_watch");

        void On(string name, JsonNode? data)
        {
            if (name == "camera.status") Dispatcher.BeginInvoke(() => Show(data));
        }
        Loaded += async (_, _) =>
        {
            App.Engine.EventReceived -= On;
            App.Engine.EventReceived += On;
            try { Show(await App.Engine.Call("camera.status")); }
            catch (Exception ex) { _state.Text = "Engine not ready: " + ex.Message; }
        };
        Unloaded += (_, _) => App.Engine.EventReceived -= On;
    }

    private async Task Set(JsonObject changes)
    {
        if (_loading) return;
        try { Show(await App.Engine.Call("camera.set", changes)); }
        catch (Exception ex) { _state.Text = "Couldn't change that: " + ex.Message; }
    }

    private async Task Learn()
    {
        _face.Text = "Look at the camera... (about 6 seconds)";
        try
        {
            var r = await App.Engine.Call("camera.learn_face");
            _face.Text = $"Got it: learned {r?["looks"]} looks of your face.";
        }
        catch (Exception ex) { _face.Text = ex.Message; }
    }

    private async Task Forget()
    {
        try { Show(await App.Engine.Call("camera.forget_face")); _face.Text = "Your face numbers are deleted."; }
        catch (Exception ex) { _face.Text = ex.Message; }
    }

    private void Show(JsonNode? v)
    {
        if (v is null) return;
        _loading = true;
        try
        {
            var s = v["settings"];
            bool B(string k, bool d) => s?[k]?.GetValue<bool>() ?? d;
            _on.IsChecked = B("camera_on", false);
            _index.SelectedIndex = Math.Clamp(s?["camera_index"]?.GetValue<int>() ?? 0, 0, 3);
            _mood.IsChecked = B("camera_mood", true);
            _signs.IsChecked = B("camera_signs", true);
            _presence.IsChecked = B("camera_presence", true);
            _clap.IsChecked = B("clap_welcome", true);
            _printer.IsChecked = B("camera_printer_watch", false);
            var on = v["on"]?.GetValue<bool>() == true;
            _light.Text = on ? "● CAMERA ON" : "";
            _light.Foreground = new SolidColorBrush(Color.FromRgb(0xFF, 0x4D, 0x4D));
            var err = v["error"]?.ToString() ?? "";
            var mood = v["mood"]?.ToString() ?? "";
            _state.Text = err.Length > 0 ? err
                : !on ? (_on.IsChecked == true ? "Starting the camera..." : "Off.")
                : v["owner_here"]?.GetValue<bool>() == true ? "You're in view" + (mood.Length > 0 && mood != "neutral" ? $" and look {mood}." : ".")
                : (v["faces"]?.GetValue<int>() ?? 0) > 0 ? "Someone is in view (not you)." : "Nobody in view.";
            var enrolled = v["enrolled"]?.GetValue<bool>() == true;
            if (_face.Text.Length == 0 || _face.Text.StartsWith("Not learned") || _face.Text.StartsWith("Knows"))
                _face.Text = enrolled ? "Knows your face." : "Not learned yet: turn the camera on, then Learn my face.";
        }
        finally { _loading = false; }
    }
}
