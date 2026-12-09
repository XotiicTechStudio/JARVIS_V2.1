using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using Jarvis.Desktop.Controls;
using Jarvis.Desktop.Services;

namespace Jarvis.Desktop.Views;

/// <summary>Voice controls (Settings and the Setup Guide): files, speak, wake word, volume, speed, test.</summary>
public sealed class VoicePanel : StackPanel
{
    private readonly TextBlock _state = Ui.Text("Checking voice…", "Body", 13.5);
    private readonly StackPanel _earBox = new() { Margin = new Thickness(0, 6, 0, 6), Visibility = Visibility.Collapsed };
    private readonly TextBlock _earText = Ui.Text("", "Small", 11.5, "Ok");
    private readonly ProgressBar _earBar = new() { Height = 6, Maximum = 1, Margin = new Thickness(0, 4, 0, 4) };
    private readonly TextBlock _earLog = Ui.Text("", "Small", 11, "Muted", wrap: true);
    private readonly List<string> _heard = new();
    private readonly StackPanel _files = new();
    private readonly CheckBox _speak = new() { Content = "JARVIS speaks (welcome and voice answers)", Margin = new Thickness(0, 4, 0, 4) };
    private readonly CheckBox _wake = new() { Content = "Always listen for “Jarvis”", Margin = new Thickness(0, 4, 0, 4), ToolTip = "Uses your microphone. Listening happens on this PC only; audio is never saved or sent anywhere." };
    private readonly CheckBox _chat = new() { Content = "Also read typed chat replies aloud", Margin = new Thickness(0, 4, 0, 4) };
    private readonly CheckBox _interrupt = new() { Content = "Say “Jarvis” to interrupt him while he talks", Margin = new Thickness(0, 4, 0, 4), ToolTip = "Works best with headphones. You can also click the orb, or press the stop button." };
    private readonly CheckBox _guestTools = new() { Content = "Let people in the call use his PC tools", Margin = new Thickness(24, 0, 0, 4), ToolTip = "Open apps, type, click, notes, Discord messages, code… for anyone he hears in the call. Never: Windows system files, shutdown, deleting, running scripts or changing JARVIS himself (those need your click)." };
    private readonly CheckBox _pc = new() { Content = "Also hear PC audio (Discord calls)", Margin = new Thickness(0, 4, 0, 4), ToolTip = "Friends in a call can say “Jarvis, …” and he answers out loud. They can't change his memory; PC tools only if you allow it below. Let your friends know he's listening." };
    private readonly Slider _volume = new() { Minimum = 0, Maximum = 100, VerticalAlignment = VerticalAlignment.Center };
    private readonly Slider _speed = new() { Minimum = 70, Maximum = 140, VerticalAlignment = VerticalAlignment.Center };
    private readonly Slider _micGain = new() { Minimum = 0, Maximum = 8, IsSnapToTickEnabled = true, TickFrequency = 1, VerticalAlignment = VerticalAlignment.Center, ToolTip = "If he's hard of hearing, raise this. Auto follows how loud you talk." };
    private readonly ProgressBarLite _bar = new() { Height = 6, Margin = new Thickness(0, 8, 0, 2), Visibility = Visibility.Collapsed };
    private readonly TextBlock _barText = Ui.Text("", "Small");
    private long _dlReq;
    private bool _loading;

    public VoicePanel()
    {
        Children.Add(_state);
        _earBox.Children.Add(_earText);
        _earBox.Children.Add(_earBar);
        _earBox.Children.Add(_earLog);
        Children.Add(_earBox);
        _files.Margin = new Thickness(0, 6, 0, 6);
        Children.Add(_files);
        Children.Add(_bar);
        Children.Add(_barText);
        Children.Add(_speak);
        Children.Add(_wake);
        Children.Add(_chat);
        Children.Add(_interrupt);
        Children.Add(_pc);
        Children.Add(_guestTools);
        Children.Add(SliderRow("Volume", _volume, v => $"{v}%"));
        Children.Add(SliderRow("Speed", _speed, v => $"{v}%"));
        Children.Add(SliderRow("Mic boost", _micGain, v => v == 0 ? "Auto" : $"{v}x"));
        var buttons = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 10, 0, 0) };
        buttons.Children.Add(Ui.Button("Test voice", "", click: async (_, _) => await Call("voice.say", new { text = "Good evening, sir. This is how I sound. Shall I run a systems check?" })));
        buttons.Children.Add(Ui.Button("Stop", "", click: async (_, _) => await Call("voice.stop")));
        Children.Add(buttons);
        var n = Ui.Text("Everything runs on this PC: the British voice (Piper “Alan”), the wake word (openWakeWord) and speech recognition (Whisper). Microphone audio is never saved or uploaded.", "Small", 11, "Muted", wrap: true);
        n.Margin = new Thickness(0, 10, 0, 0);
        Children.Add(n);

        _speak.Click += async (_, _) => await Set(new JsonObject { ["voice_enabled"] = _speak.IsChecked == true });
        _wake.Click += async (_, _) => await Set(new JsonObject { ["wake_enabled"] = _wake.IsChecked == true });
        _chat.Click += async (_, _) => await Set(new JsonObject { ["speak_chat"] = _chat.IsChecked == true });
        _interrupt.Click += async (_, _) => await Set(new JsonObject { ["interrupt_enabled"] = _interrupt.IsChecked == true });
        _pc.Click += async (_, _) => await Set(new JsonObject { ["hear_pc_audio"] = _pc.IsChecked == true });
        _guestTools.Click += async (_, _) => await Set(new JsonObject { ["pc_guest_tools"] = _guestTools.IsChecked == true });
        _volume.PreviewMouseUp += async (_, _) => await Set(new JsonObject { ["voice_volume"] = (int)_volume.Value });
        _speed.PreviewMouseUp += async (_, _) => await Set(new JsonObject { ["voice_speed"] = (int)_speed.Value });
        _micGain.PreviewMouseUp += async (_, _) => await Set(new JsonObject { ["mic_gain"] = (int)_micGain.Value });

        App.Engine.EventReceived += OnEvent;
        Unloaded += (_, _) => App.Engine.EventReceived -= OnEvent;
        Loaded += async (_, _) => { App.Engine.EventReceived -= OnEvent; App.Engine.EventReceived += OnEvent; await Load(); };
        Ui.Refresh(this, Load, "voice");
    }

    private static UIElement SliderRow(string label, Slider slider, Func<int, string> fmt)
    {
        var row = new DockPanel { Margin = new Thickness(0, 6, 0, 0) };
        var l = Ui.Text(label, "Small");
        l.Width = 72;
        DockPanel.SetDock(l, Dock.Left);
        var v = Ui.Text("", "Small");
        v.Width = 44;
        DockPanel.SetDock(v, Dock.Right);
        slider.ValueChanged += (_, e) => v.Text = fmt((int)e.NewValue);
        row.Children.Add(l);
        row.Children.Add(v);
        row.Children.Add(slider);
        return row;
    }

    private static async Task Call(string method, object? args = null)
    {
        try { await App.Engine.Call(method, args); }
        catch (EngineException ex) { MessageBox.Show(ex.Message, "Voice"); }
    }

    private async Task Set(JsonObject changes)
    {
        if (_loading) return;
        try { Show(await App.Engine.Call("voice.set", changes)); }
        catch (EngineException ex) { MessageBox.Show(ex.Message, "Voice"); await Load(); }
    }

    private async Task Load()
    {
        try { Show(await App.Engine.Call("voice.status")); }
        catch (EngineException ex) { _state.Text = "Voice unavailable: " + ex.Message; }
    }

    private static bool B(JsonNode? n) => n is JsonValue v && v.TryGetValue<bool>(out var b) && b;

    private void Show(JsonNode? s)
    {
        if (s is null) return;
        _loading = true;
        _speak.IsChecked = B(s["voice_enabled"]);
        _wake.IsChecked = B(s["wake_enabled"]);
        _chat.IsChecked = B(s["speak_chat"]);
        _interrupt.IsChecked = B(s["interrupt_enabled"]);
        _pc.IsChecked = B(s["hear_pc_audio"]);
        _guestTools.IsChecked = B(s["pc_guest_tools"]);
        _guestTools.IsEnabled = _pc.IsChecked == true;
        _volume.Value = s["voice_volume"]?.GetValue<int>() ?? 80;
        _speed.Value = s["voice_speed"]?.GetValue<int>() ?? 100;
        _micGain.Value = s["mic_gain"]?.GetValue<int>() ?? 0;
        _loading = false;
        var f = s["files"];
        bool tts = B(f?["tts"]), wake = B(f?["wake"]), stt = B(f?["stt"]);
        _files.Children.Clear();
        if (!(tts && wake && stt))
        {
            var row = new StackPanel { Orientation = Orientation.Horizontal };
            row.Children.Add(Ui.Text("Voice files are not downloaded yet (about 210 MB).", "Small", 12, "Warn"));
            var b = Ui.Button("Download", "", click: async (_, _) => await Download());
            b.Margin = new Thickness(10, 0, 0, 0);
            b.Padding = new Thickness(10, 3, 10, 3);
            row.Children.Add(b);
            _files.Children.Add(row);
        }
        _speak.IsEnabled = _chat.IsEnabled = tts;
        _wake.IsEnabled = wake && stt;
        ShowState(s["state"]?.ToString(), s["error"]?.ToString());
    }

    private void ShowState(string? state, string? error)
    {
        (_state.Text, _state.Foreground) = state switch
        {
            "listening" => ("Standby: listening for “Jarvis” in a sentence", Ui.B("Ok")),
            "follow" => ("Still listening for 10 s (no name needed), then standby", Ui.B("Accent")),
            "awake" => ("Yes, sir? (listening to your request)", Ui.B("Accent")),
            "hearing" => ("Hearing you… (he waits for a short pause before answering)", Ui.B("Accent")),
            "thinking" => ("Thinking…", Ui.B("Accent")),
            "speaking" => ("Speaking…", Ui.B("Accent")),
            "error" => ("Microphone problem: " + error, Ui.B("Bad")),
            _ => (_wake.IsChecked == true ? "Starting the microphone…" : "Wake word is off. JARVIS can still speak.", Ui.B("Text2")),
        };
    }

    private async Task Download()
    {
        if (MessageBox.Show("Download the voice files (about 210 MB) from Hugging Face and GitHub?\n\n• British voice “Alan” (Piper, 63 MB)\n• “Hey Jarvis” wake word (openWakeWord, 4 MB)\n• Speech recognition (Whisper base.en, 145 MB)\n\nThey are saved in data\\voice.", "Voice files", MessageBoxButton.YesNo, MessageBoxImage.Question) != MessageBoxResult.Yes) return;
        try
        {
            var (rid, reply) = App.Engine.Send("voice.download");
            _dlReq = rid;
            _bar.Visibility = Visibility.Visible;
            _bar.Value = 0;
            _barText.Text = "Starting download…";
            await reply;
        }
        catch (EngineException ex) { MessageBox.Show(ex.Message, "Voice"); }
    }

    private void OnEvent(string name, JsonNode? data)
    {
        if (name == "voice.pc")
        {
            var on = data?["on"]?.GetValue<bool>() == true;
            _earBox.Visibility = on ? Visibility.Visible : Visibility.Collapsed;
            _earBar.Value = data?["level"]?.GetValue<double>() ?? 0;
            _earText.Text = "🎧 Discord ear ON: " + data?["device"] + " (bar = voices only, game sound ignored)";
            return;
        }
        if (name == "voice.heard" && data?["source"]?.ToString() == "pc")
        {
            _heard.Insert(0, $"{DateTime.Now:HH:mm} “{data?["text"]}”" + (data?["skipped"]?.GetValue<bool>() == true ? " (busy, skipped)" : ""));
            if (_heard.Count > 5) _heard.RemoveAt(5);
            _earLog.Text = "Heard from the call:" + Environment.NewLine + string.Join(Environment.NewLine, _heard);
        }
        if (name == "voice.state") ShowState(data?["state"]?.ToString(), data?["error"]?.ToString());
        if (name != "voice.download" || data?["request"] is not JsonValue v || !v.TryGetValue<long>(out var rid) || rid != _dlReq) return;
        if (data["error"] is { } err) { _barText.Text = "Download failed: " + err; _barText.Foreground = Ui.B("Bad"); return; }
        if (B(data["finished"])) { _barText.Text = "Voice files installed."; _bar.Value = 1; _ = Load(); return; }
        double done = data["done"]?.GetValue<double>() ?? 0, total = data["total"]?.GetValue<double>() ?? 0;
        if (total > 0) _bar.Value = done / total;
        _barText.Text = $"{data["file"]}: {Ui.Bytes(done)} of {Ui.Bytes(total)}";
    }
}
