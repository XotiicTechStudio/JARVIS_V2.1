using System.IO;
using System.Text.Json;
using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Documents;
using System.Windows.Media;
using Jarvis.Desktop.Controls;
using Jarvis.Desktop.Services;

namespace Jarvis.Desktop.Views;

/// <summary>AI brain, chat style, start-up and sounds, about.</summary>
public sealed class SettingsView : UserControl
{
    private readonly StackPanel _models = new();
    private readonly TextBlock _modelStatus = Ui.Text("", "Small", wrap: true);
    private readonly CheckBox _unfiltered = new() { Content = "Unfiltered mode", Margin = new Thickness(0, 0, 0, 4) };
    private readonly CheckBox _funny = new() { Content = "Funny mode", Margin = new Thickness(0, 8, 0, 4) };
    private bool _loading;

    private static readonly (string Key, string Label, string Hint)[] Switches =
    {
        ("boot_enabled", "Show the startup sequence", "The see-through boot screen with the reactor."),
        ("boot_sound", "Power-on sound", "Plays when JARVIS starts."),
        ("step_sound", "Step tick", "A quiet tap as each start-up step finishes."),
        ("ready_sound", "Ready chime", "Plays when JARVIS is ready."),
        ("reduced_motion", "Reduced motion", "No spinning, short fades."),
    };

    public SettingsView()
    {
        var g = PageGrid.Make("Settings", "Brains, chat style, start-up and sounds.");
        var cols = new Grid();
        cols.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1.3, GridUnitType.Star) });
        cols.ColumnDefinitions.Add(new ColumnDefinition());

        var brain = new DockPanel();
        DockPanel.SetDock(_modelStatus, Dock.Top);
        _modelStatus.Margin = new Thickness(0, 0, 0, 10);
        brain.Children.Add(_modelStatus);
        DockPanel.SetDock(_roles, Dock.Top);
        _roles.Margin = new Thickness(0, 0, 0, 14);
        brain.Children.Add(_roles);
        var tip = Ui.Text("Pick which installed model does each job. To download more models, open the Setup Guide (Desktop widgets section) and go to AI Setup.", "Small", 11.5, "Muted", wrap: true);
        DockPanel.SetDock(tip, Dock.Bottom);
        tip.Margin = new Thickness(0, 10, 0, 0);
        brain.Children.Add(tip);
        brain.Children.Add(Ui.Scroll(_models));
        cols.Children.Add(Ui.Section("AI brain", brain, Ui.Button("Refresh", "", click: async (_, _) => await LoadModels(true)), ""));

        var right = new StackPanel();
        var style = new StackPanel();
        style.Children.Add(_unfiltered);
        style.Children.Add(Ui.Text("Frank talk, cussing, mature and dark topics without lectures.", "Small", wrap: true));
        style.Children.Add(_funny);
        style.Children.Add(Ui.Text("Sarcasm, roasts and jokes with every answer.", "Small", wrap: true));
        var note = Ui.Text("Both only change how JARVIS talks, never what he is allowed to do.", "Small", 11.5, "Muted", wrap: true);
        note.Margin = new Thickness(0, 10, 0, 0);
        style.Children.Add(note);
        _unfiltered.Click += async (_, _) => await SetStyle("unfiltered", _unfiltered);
        _funny.Click += async (_, _) => await SetStyle("funny", _funny);
        right.Children.Add(Ui.Section("Assistant: name, personality, voice", new PersonaPanel(), glyph: ""));
        right.Children.Add(Ui.Section("Appearance", AppearancePanel(), glyph: ""));
        right.Children.Add(Ui.Section("Voice", new VoicePanel(), glyph: ""));
        right.Children.Add(Ui.Section("PC control", ControlPanel(), glyph: ""));
        right.Children.Add(Ui.Section("Camera", new CameraPanel(), glyph: "\uE722"));
        right.Children.Add(Ui.Section("Discord bot", Ui.Text("The bot’s controls and setup are on the Discord page (in the menu).", "Small", 12, "Muted", wrap: true), glyph: ""));
        right.Children.Add(Ui.Section("Cloud brains (your own account)", new CloudPanel(), glyph: ""));
        right.Children.Add(Ui.Section("Linked PCs (Windows + Mac)", new LinkPanel(), glyph: ""));
        right.Children.Add(Ui.Section("Game mode", GamePanel(), glyph: ""));
        right.Children.Add(Ui.Section("Chat style", style, glyph: ""));
        right.Children.Add(Ui.Section("Desktop widgets", WidgetsPanel(), glyph: ""));
        right.Children.Add(Ui.Section("Startup and sounds", StartupPanel(), glyph: ""));
        right.Children.Add(Ui.Section("About", About(), glyph: ""));
        var rs = Ui.Scroll(right);
        Grid.SetColumn(rs, 1);
        cols.Children.Add(rs);
        PageGrid.Put(g, cols, 2);
        Content = g;
        Loaded += async (_, _) => { await LoadModels(false); await LoadStyles(); };
        Ui.Refresh(this, () => LoadModels(false), "models");
        Ui.Refresh(this, LoadStyles, "chat");
    }

    // ---- AI brain -------------------------------------------------------------------------
    private async Task LoadModels(bool refresh)
    {
        JsonNode? info;
        try { info = await App.Engine.Call(refresh ? "models.refresh" : "models.list"); }
        catch (EngineException ex) { _modelStatus.Text = "Engine offline: " + ex.Message; return; }
        bool online = info?["online"]?.GetValue<bool>() ?? false;
        var main = info?["main"]?.ToString();
        var fun = info?["fun"]?.ToString();
        _modelStatus.Text = online ? $"Ollama {info?["version"]} online" : $"Ollama offline: {info?["error"]}";
        ShowRoles(info);
        _modelStatus.Foreground = Ui.B(online ? "Ok" : "Warn");
        _models.Children.Clear();
        var widths = new double[] { 0, 90, 220 };
        _models.Children.Add(Ui.HeaderRow(widths, "Installed model", "Size", ""));
        foreach (var m in info?["installed"]?.AsArray() ?? new JsonArray())
        {
            if (m is null) continue;
            var name = m["name"]!.ToString();
            var nameStack = new StackPanel { Orientation = Orientation.Horizontal };
            nameStack.Children.Add(Ui.Text(name));
            if (name == main) { var t = Ui.Tag("MAIN"); t.Margin = new Thickness(8, 0, 0, 0); nameStack.Children.Add(t); }
            if (name == fun) { var t = Ui.Tag("FUN", "Warn"); t.Margin = new Thickness(8, 0, 0, 0); nameStack.Children.Add(t); }
            var buttons = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right };
            var asMain = Ui.Button("Main", click: async (_, _) => await Set("models.set", name));
            asMain.IsEnabled = name != main;
            var asFun = Ui.Button(name == fun ? "Clear fun" : "Fun", click: async (_, _) => await Set("models.set_fun", name == fun ? null : name));
            buttons.Children.Add(asMain);
            buttons.Children.Add(asFun);
            _models.Children.Add(Ui.Row(widths, nameStack, Ui.Text(Ui.Bytes(m["size"]?.GetValue<double>()), "Small"), buttons));
            _models.Children.Add(Ui.Line());
        }
    }

    // ---- active brains: one row per job, pick any installed model --------------------------
    private readonly StackPanel _roles = new();
    private bool _rolesLoading;

    private void ShowRoles(JsonNode? info)
    {
        _rolesLoading = true;
        _roles.Children.Clear();
        _roles.Children.Add(Ui.Text("ACTIVE BRAINS", "Small", 11.5, "Accent"));
        var names = (info?["installed"]?.AsArray() ?? new JsonArray()).Select(m => m?["name"]?.ToString() ?? "").Where(n => n.Length > 0).ToList();
        names.AddRange((info?["cloud"]?.AsArray() ?? new JsonArray()).Select(m => m?.ToString() ?? "").Where(n => n.Length > 0)); // cloud brains with a saved key
        void Row(string title, string what, string? current, bool canClear, Func<string?, Task> set)
        {
            var row = new Grid { Margin = new Thickness(0, 8, 0, 0) };
            row.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
            row.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(250) });
            var left = new StackPanel();
            left.Children.Add(Ui.Text(title, "Body", 14));
            left.Children.Add(Ui.Text(what, "Small", 11.5, "Muted", wrap: true));
            row.Children.Add(left);
            var box = new ComboBox { Height = 30, VerticalAlignment = VerticalAlignment.Center };
            if (canClear) box.Items.Add("(none)");
            foreach (var n in names) box.Items.Add(n);
            var missing = current is not null && !names.Contains(current) ? current + " (not installed)" : null;
            if (missing is not null) box.Items.Add(missing);
            box.SelectedItem = current is null ? (canClear ? "(none)" : null) : missing ?? current;
            box.SelectionChanged += async (_, _) =>
            {
                if (_rolesLoading || box.SelectedItem is not string pick || pick.EndsWith("(not installed)")) return;
                await set(pick == "(none)" ? null : pick);
            };
            Grid.SetColumn(box, 1);
            row.Children.Add(box);
            _roles.Children.Add(row);
        }
        Row("Main brain", "Answers you normally (typed and spoken).", info?["main"]?.ToString(), false, n => Set("models.set", n));
        Row("Fun brain", "Used when Unfiltered or Funny is on.", info?["fun"]?.ToString(), true, n => Set("models.set_fun", n));
        Row("Coder", "Writes code, and fixes for JARVIS himself.", info?["coder"]?.ToString(), false, n => SetRole("coder", n));
        Row("Eyes (vision)", "Looks at your screen when you ask.", info?["vision"]?.ToString(), false, n => SetRole("vision", n));
        _rolesLoading = false;
    }

    private async Task SetRole(string role, string? name)
    {
        try { await App.Engine.Call("models.set_role", new { role, name }); }
        catch (EngineException ex) { MessageBox.Show(ex.Message, "J.A.R.V.I.S."); }
        await LoadModels(false);
    }

    // ---- appearance: theme templates + custom colour --------------------------------------
    private static FrameworkElement AppearancePanel()
    {
        var sp = new StackPanel();
        sp.Children.Add(Ui.Text("Templates", "Small", 11.5, "Muted"));
        var swatches = new WrapPanel { Margin = new Thickness(0, 4, 0, 8) };
        sp.Children.Add(swatches);
        var hue = new Slider { Minimum = 0, Maximum = 359, Value = Th.Hue };
        var sat = new Slider { Minimum = 0, Maximum = 2, Value = Th.Sat };
        var bg = new Slider { Minimum = 0, Maximum = 1.5, Value = Th.Bg };
        var glow = new Slider { Minimum = 0, Maximum = 2, Value = Th.Glow };
        var preview = new Border { Height = 10, CornerRadius = new CornerRadius(5), Margin = new Thickness(0, 6, 0, 6) };
        void Paint() => preview.Background = new SolidColorBrush(HsvPreview(hue.Value, Math.Min(1, 0.85 * sat.Value)));
        var current = PrefsStore.Str("theme", Th.Default);
        foreach (var t in Th.Templates)
        {
            var c = (Color)ColorConverter.ConvertFromString(t.Swatch);
            var b = new Button
            {
                Width = 92, Height = 34, Margin = new Thickness(0, 0, 6, 6), Cursor = System.Windows.Input.Cursors.Hand, ToolTip = t.Name,
                Content = new TextBlock { Text = t.Name, Foreground = Brushes.White, FontSize = 12 },
                Background = new LinearGradientBrush(Color.FromRgb(8, 8, 10), c, 0), BorderBrush = new SolidColorBrush(c),
                BorderThickness = new Thickness(current == t.Key ? 2 : 1),
            };
            b.Click += (_, _) =>
            {
                PrefsStore.Write("theme", t.Key);
                foreach (var k in new[] { "theme_hue", "theme_sat", "theme_bg", "theme_glow" }) PrefsStore.Remove(k);
                hue.Value = t.Hue; sat.Value = t.Sat; bg.Value = t.Bg; glow.Value = t.Glow;
                foreach (var o in swatches.Children.OfType<Button>()) o.BorderThickness = new Thickness(o == b ? 2 : 1);
            };
            swatches.Children.Add(b);
        }
        UIElement Line(string label, Slider s, string key)
        {
            var row = new DockPanel { Margin = new Thickness(0, 4, 0, 0) };
            var l = Ui.Text(label, "Small");
            l.Width = 120;
            DockPanel.SetDock(l, Dock.Left);
            row.Children.Add(l);
            s.VerticalAlignment = VerticalAlignment.Center;
            s.ValueChanged += (_, _) => Paint();
            s.PreviewMouseUp += (_, _) => PrefsStore.Write(key, Math.Round(s.Value, 2));
            row.Children.Add(s);
            return row;
        }
        sp.Children.Add(Line("Colour", hue, "theme_hue"));
        sp.Children.Add(preview);
        sp.Children.Add(Line("Intensity", sat, "theme_sat"));
        sp.Children.Add(Line("Background tint", bg, "theme_bg"));
        sp.Children.Add(Line("Glow", glow, "theme_glow"));
        Paint();
        var apply = Ui.Button("Apply (restarts JARVIS)", click: (_, _) => Shell.Restart());
        apply.Margin = new Thickness(0, 10, 0, 4);
        apply.HorizontalAlignment = HorizontalAlignment.Left;
        sp.Children.Add(apply);
        sp.Children.Add(Ui.Text("Background tint at 0 = pure black. The new look loads when JARVIS restarts (about 20 seconds).", "Small", 11, "Muted", wrap: true));
        return sp;
    }

    private static Color HsvPreview(double h, double s)
    {
        double c = s, x = c * (1 - Math.Abs(h / 60 % 2 - 1)), m = 1 - c;
        var (r, g, b) = (h / 60) switch { < 1 => (c, x, 0.0), < 2 => (x, c, 0.0), < 3 => (0.0, c, x), < 4 => (0.0, x, c), < 5 => (x, 0.0, c), _ => (c, 0.0, x) };
        return Color.FromRgb((byte)((r + m) * 255), (byte)((g + m) * 255), (byte)((b + m) * 255));
    }

    private async Task Set(string method, string? name)
    {
        try { await App.Engine.Call(method, new { name }); }
        catch (EngineException ex) { MessageBox.Show(ex.Message, "J.A.R.V.I.S."); }
        await LoadModels(false);
    }

    private async Task LoadStyles()
    {
        _loading = true;
        try
        {
            var s = await App.Engine.Call("chat.styles");
            _unfiltered.IsChecked = s?["unfiltered"]?.GetValue<bool>() ?? false;
            _funny.IsChecked = s?["funny"]?.GetValue<bool>() ?? false;
        }
        catch (EngineException) { }
        finally { _loading = false; }
    }

    private async Task SetStyle(string name, CheckBox box)
    {
        if (_loading) return;
        try { await App.Engine.Call("chat.set_style", new { name, on = box.IsChecked == true }); }
        catch (EngineException ex) { box.IsChecked = !box.IsChecked; MessageBox.Show(ex.Message, "J.A.R.V.I.S."); }
    }

    // ---- start-up & sounds (data/ui.json, shared with the engine) ---------------------------
    private static void WritePref(string key, JsonNode value) => PrefsStore.Write(key, value);

    private static UIElement WidgetsPanel()
    {
        var st = new StackPanel();
        foreach (var (key, label, fallback) in new[] { ("overview_widget", "System Overview", true), ("assistant_widget", "JARVIS Assistant", false), ("pet_enabled", "Floating orb when the hub is hidden", true) })
        {
            var cb = new CheckBox { Content = label, IsChecked = PrefsStore.Bool(key, fallback), Margin = new Thickness(0, 4, 0, 4) };
            cb.Click += (_, _) =>
            {
                if (key == "pet_enabled") { PrefsStore.Write("pet_enabled", cb.IsChecked == true); Shell.SyncOrb(); return; }
                PrefsStore.Write(key, cb.IsChecked == true);
                Shell.ApplyWidgetPrefs();
            };
            st.Children.Add(cb);
        }
        var tray = new CheckBox { Content = "Keep JARVIS running in the tray when I close the window", IsChecked = PrefsStore.Bool("keep_in_tray", false), Margin = new Thickness(0, 4, 0, 4) };
        tray.Click += (_, _) => PrefsStore.Write("keep_in_tray", tray.IsChecked == true);
        st.Children.Add(tray);
        st.Children.Add(Ui.Text("Off: closing the window quits JARVIS completely (voice, hub, orb and engine), so nothing runs in the background.", "Small", 11.5, "Muted", wrap: true));
        st.Children.Add(Ui.Text("How JARVIS shows up", "Body", 13.5, wrap: true));
        var styles = new[]
        {
            ("hub", "Reactor hub"),
            ("hologram", "Blue hologram face (default)"),
            ("orb", "Just the floating orb"),
            ("web", "One app with everything (the web panel)"),
        };
        foreach (var (key, label) in styles)
        {
            var rb = new RadioButton { Content = label, GroupName = "app_style", IsChecked = Shell.AppStyle == key, Margin = new Thickness(0, 3, 0, 3) };
            rb.Checked += (_, _) => Shell.SetAppStyle(key);
            st.Children.Add(rb);
        }
        st.Children.Add(Ui.Text("While the web panel is open, the hologram and orb hide; they come back when you close it.", "Small", 11.5, "Muted", wrap: true));
        var guide = Ui.Button("Open Setup Guide", "", click: (_, _) => Shell.OpenSetupGuide());
        guide.HorizontalAlignment = HorizontalAlignment.Left;
        guide.Margin = new Thickness(0, 10, 0, 0);
        st.Children.Add(guide);
        return st;
    }

    private UIElement StartupPanel()
    {
        var p = App.Prefs;
        var current = new Dictionary<string, bool>
        {
            ["boot_enabled"] = p.BootEnabled, ["boot_sound"] = p.BootSound, ["step_sound"] = p.StepSound,
            ["ready_sound"] = p.ReadySound, ["reduced_motion"] = p.ReducedMotion,
        };
        var st = new StackPanel();
        foreach (var (key, label, hint) in Switches)
        {
            var cb = new CheckBox { Content = label, IsChecked = current[key], ToolTip = hint, Margin = new Thickness(0, 4, 0, 4) };
            cb.Click += (_, _) =>
            {
                WritePref(key, cb.IsChecked == true);
                if (key == "reduced_motion") Reactor.ReducedMotion = cb.IsChecked == true;
            };
            st.Children.Add(cb);
        }
        var vol = new DockPanel { Margin = new Thickness(0, 10, 0, 0) };
        var label2 = Ui.Text("Volume", "Small");
        label2.Width = 60;
        DockPanel.SetDock(label2, Dock.Left);
        var val = Ui.Text($"{p.Volume}%", "Small");
        val.Width = 44;
        DockPanel.SetDock(val, Dock.Right);
        var slider = new Slider { Minimum = 0, Maximum = 100, Value = p.Volume, VerticalAlignment = VerticalAlignment.Center };
        slider.ValueChanged += (_, e) => val.Text = $"{(int)e.NewValue}%";
        slider.PreviewMouseUp += (_, _) => WritePref("volume", (int)slider.Value);
        vol.Children.Add(label2);
        vol.Children.Add(val);
        vol.Children.Add(slider);
        st.Children.Add(vol);
        var preview = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 10, 0, 0) };
        preview.Children.Add(Ui.Button("Power-on", "", click: (_, _) => Sounds.Play(App.Home, "power", p.PowerChoice, (int)slider.Value)));
        preview.Children.Add(Ui.Button("Ready", "", click: (_, _) => Sounds.Play(App.Home, "ready", p.ReadyChoice, (int)slider.Value)));
        st.Children.Add(preview);
        var n = Ui.Text("Sound effects: built-in, or CC0 sounds by Kenney (kenney.nl). Your own power_on.wav, tick.wav or ready.wav in data\\sounds replace them.", "Small", 11, "Muted", wrap: true);
        n.Margin = new Thickness(0, 10, 0, 0);
        st.Children.Add(n);
        return st;
    }

    private static UIElement About()
    {
        var st = new StackPanel();
        st.Children.Add(Ui.Text($"J.A.R.V.I.S. {App.Info?["version"] ?? ""}", "PanelTitle", 15));
        var link = new Hyperlink(new Run("xotiictech.net")) { NavigateUri = new Uri("https://xotiictech.net"), Foreground = Ui.B("Accent") };
        link.RequestNavigate += (_, e) => System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(e.Uri.AbsoluteUri) { UseShellExecute = true });
        var maker = new TextBlock { Style = (Style)Application.Current.FindResource("Body"), Margin = new Thickness(0, 6, 0, 0) };
        maker.Inlines.Add(new Run("Made by XotiicTech · "));
        maker.Inlines.Add(link);
        st.Children.Add(maker);
        var n = Ui.Text("Runs locally. Paper trading only; J-COINS are simulated.", "Small", wrap: true);
        n.Margin = new Thickness(0, 6, 0, 0);
        st.Children.Add(n);
        return st;
    }

    private static FrameworkElement GamePanel()
    {
        var sp = new StackPanel();
        var box = new CheckBox { Content = "Free the GPU while a full-screen game is in front", IsChecked = true };
        sp.Children.Add(box);
        sp.Children.Add(Ui.Text("JARVIS unloads his AI from video memory so it can't cost you FPS, and loads it again when you leave the game. He still hears \"Jarvis\" (answers take a few seconds longer mid-game).", "Small", brush: "Muted", wrap: true));
        var state = Ui.Text("", "Small", brush: "Accent");
        sp.Children.Add(state);
        bool loading = true;
        box.Click += async (_, _) =>
        {
            if (loading) return;
            try
            {
                var r = await App.Engine.Call("game.set", new { enabled = box.IsChecked == true });
                state.Text = r?["active"]?.GetValue<bool>() == true ? "Active now: " + r?["app"] : "";
            }
            catch (EngineException ex) { box.IsChecked = !box.IsChecked; MessageBox.Show(ex.Message, "J.A.R.V.I.S."); }
        };
        async Task Reload()
        {
            loading = true;
            try
            {
                var r = await App.Engine.Call("game.status");
                box.IsChecked = r?["enabled"]?.GetValue<bool>() ?? true;
                state.Text = r?["active"]?.GetValue<bool>() == true ? "Active now: " + r?["app"] : "";
            }
            catch (EngineException) { }
            finally { loading = false; }
        }
        sp.Loaded += async (_, _) => await Reload();
        Ui.Refresh(sp, Reload, "game");
        return sp;
    }

    private static FrameworkElement ControlPanel()
    {
        var sp = new StackPanel();
        var box = new CheckBox { Content = "Full PC control (keyboard, mouse, apps, Discord)" };
        sp.Children.Add(box);
        var pcState = Ui.Text("", "Small", brush: "Accent");
        sp.Children.Add(pcState);
        sp.Children.Add(Ui.Text("When on, JARVIS does these without asking (all logged in Activity). Only your own voice and typed chat can use them; people in a Discord call never can. Emergency stop: say “Jarvis”, click the orb, or push the mouse into the top-left corner of the screen. Shutdown/restart still need your click. Files he makes go on D: (folders JARVIS Files and JARVIS Code).", "Small", brush: "Muted", wrap: true));
        bool loading = true;
        async Task Reload()
        {
            loading = true;
            try
            {
                box.IsChecked = (await App.Engine.Call("pc.full_control"))?["on"]?.GetValue<bool>() == true;
                pcState.Text = box.IsChecked == true ? "ON: JARVIS can use the keyboard, mouse, apps and Discord." : "Off.";
            }
            catch (Exception ex) { pcState.Text = "Engine not ready: " + ex.Message; }
            finally { loading = false; }
        }
        box.Click += async (_, _) =>
        {
            if (loading) return;
            try
            {
                var r = await App.Engine.Call("pc.full_control", new { on = box.IsChecked == true });
                var on = r?["on"]?.GetValue<bool>() == true;
                box.IsChecked = on;
                pcState.Text = on ? "ON: JARVIS can use the keyboard, mouse, apps and Discord." : "Off.";
            }
            catch (Exception ex) { box.IsChecked = !box.IsChecked; pcState.Text = "Couldn't switch: " + ex.Message; }
        };
        sp.Loaded += async (_, _) => await Reload();
        Ui.Refresh(sp, Reload, "pc");
        return sp;
    }
}
