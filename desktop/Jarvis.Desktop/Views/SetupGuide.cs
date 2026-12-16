using System.Diagnostics;
using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Effects;
using System.Windows.Shapes;
using Jarvis.Desktop.Controls;
using Jarvis.Desktop.Services;

namespace Jarvis.Desktop.Views;

/// <summary>First-run Setup Guide: Welcome, AI setup (real scan + downloads), Voice, Agents, Finish.</summary>
public sealed class SetupGuide : Window
{
    private static readonly string[] StepNames = { "Welcome", "Name", "AI Setup", "Voice", "Agents", "Finish" };
    private readonly ContentControl _body = new();
    private readonly StackPanel _stepper = new() { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Center };
    private readonly Button _back;
    private readonly Button _next;
    private int _step;
    private long _pullReq;
    private ProgressBarLite? _pullBar;
    private TextBlock? _pullText;

    public SetupGuide()
    {
        Title = "JARVIS Setup Guide";
        Width = 1040;
        Height = 640;
        WindowStyle = WindowStyle.None;
        ResizeMode = ResizeMode.NoResize;
        WindowStartupLocation = WindowStartupLocation.CenterScreen;
        Background = (Brush)FindResource("Bg");
        FontFamily = (FontFamily)FindResource("Ui");
        MouseLeftButtonDown += (_, e) => { if (e.OriginalSource is Grid or Border or TextBlock) try { DragMove(); } catch (InvalidOperationException) { } };

        var root = new Grid();
        root.Children.Add(new HudBackdrop());
        var frame = new Border { BorderBrush = Ui.B("Edge"), BorderThickness = new Thickness(1) };
        root.Children.Add(frame);
        var layout = new Grid { Margin = new Thickness(16, 10, 16, 16) };
        layout.RowDefinitions.Add(new RowDefinition { Height = new GridLength(40) });
        layout.RowDefinitions.Add(new RowDefinition());
        root.Children.Add(layout);

        var title = new Grid();
        var tl = new StackPanel { Orientation = Orientation.Horizontal, VerticalAlignment = VerticalAlignment.Center };
        tl.Children.Add(new Reactor { Width = 22, Height = 22, Speed = 0.6 });
        var tt = Ui.Text("JARVIS Setup Guide", "PanelTitle", 15);
        tt.Margin = new Thickness(10, 0, 0, 0);
        tl.Children.Add(tt);
        title.Children.Add(tl);
        var close = new Button { Content = "", Style = (Style)FindResource("CloseButton"), HorizontalAlignment = HorizontalAlignment.Right, ToolTip = "Close (you can reopen it from Settings)" };
        close.Click += (_, _) => Close();
        title.Children.Add(close);
        layout.Children.Add(title);

        var main = new Grid { Margin = new Thickness(0, 8, 0, 0) };
        main.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(300) });
        main.ColumnDefinitions.Add(new ColumnDefinition());
        Grid.SetRow(main, 1);
        layout.Children.Add(main);

        // original art panel: the reactor, glowing, with the name under it
        var art = new Grid();
        var glow = new Ellipse { Width = 300, Height = 300, Fill = new RadialGradientBrush(Th.T(Color.FromArgb(0x55, 0x1E, 0x8C, 0xFF)), Th.T(Color.FromArgb(0, 0x1E, 0x8C, 0xFF))) };
        art.Children.Add(glow);
        var artStack = new StackPanel { VerticalAlignment = VerticalAlignment.Center };
        artStack.Children.Add(new GlowReactor { Width = 220, Height = 220 });
        artStack.Children.Add(new TextBlock { Text = "J.A.R.V.I.S.", FontFamily = (FontFamily)FindResource("Display"), FontSize = 30, FontWeight = FontWeights.SemiBold, Foreground = (Brush)FindResource("Chrome"), Effect = (Effect)FindResource("TextGlow"), HorizontalAlignment = HorizontalAlignment.Center, Margin = new Thickness(0, 26, 0, 0) });
        art.Children.Add(artStack);
        main.Children.Add(new HudPanel { Child = art, Margin = new Thickness(0, 0, 12, 0), Padding = new Thickness(0) });

        var right = new DockPanel();
        _stepper.Margin = new Thickness(0, 0, 0, 14);
        DockPanel.SetDock(_stepper, Dock.Top);
        right.Children.Add(_stepper);
        var nav = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right, Margin = new Thickness(0, 12, 0, 0) };
        _back = Ui.Button("Back", "", click: (_, _) => Go(_step - 1));
        _next = Ui.Button("Let's Begin", "", true, (_, _) => { if (_step == StepNames.Length - 1) Finish(); else Go(_step + 1); });
        _next.Padding = new Thickness(22, 9, 22, 9);
        nav.Children.Add(_back);
        nav.Children.Add(_next);
        DockPanel.SetDock(nav, Dock.Bottom);
        right.Children.Add(nav);
        right.Children.Add(_body);
        var rp = new HudPanel { Child = right, Padding = new Thickness(28, 18, 28, 18) };
        Grid.SetColumn(rp, 1);
        main.Children.Add(rp);
        Content = root;

        App.Engine.EventReceived += OnEvent;
        Closed += (_, _) => App.Engine.EventReceived -= OnEvent;
        KeyDown += (_, e) => { if (e.Key == Key.Escape) Close(); };
        Go(0);
    }

    private void Go(int step)
    {
        _step = Math.Clamp(step, 0, StepNames.Length - 1);
        _stepper.Children.Clear();
        for (int i = 0; i < StepNames.Length; i++)
        {
            bool on = i == _step, done = i < _step;
            var dot = new Grid { Width = 30, Height = 30 };
            dot.Children.Add(new Ellipse
            {
                Stroke = Ui.B(on || done ? "Accent" : "Muted"), StrokeThickness = 1.5,
                Fill = on ? (Brush)FindResource("PrimaryFill") : new SolidColorBrush(Th.T(Color.FromArgb(0x40, 0x1F, 0x6F, 0xE0))),
                Effect = on ? (Effect)FindResource("SoftGlow") : null,
            });
            var num = Ui.Text(done ? "" : (i + 1).ToString(), done ? "Icon" : "Body", 13, on ? "Text" : done ? "Accent" : "Text2");
            num.HorizontalAlignment = HorizontalAlignment.Center;
            num.VerticalAlignment = VerticalAlignment.Center;
            dot.Children.Add(num);
            var col = new StackPanel { Width = 92 };
            dot.HorizontalAlignment = HorizontalAlignment.Center;
            col.Children.Add(dot);
            var label = Ui.Text(StepNames[i], "Small", 12.5, on ? "Text" : "Text2", weight: on ? FontWeights.SemiBold : null);
            label.HorizontalAlignment = HorizontalAlignment.Center;
            label.Margin = new Thickness(0, 6, 0, 0);
            col.Children.Add(label);
            _stepper.Children.Add(col);
            if (i < StepNames.Length - 1)
                _stepper.Children.Add(new Rectangle { Width = 26, Height = 1.5, Fill = Ui.B(done ? "Accent" : "EdgeSoft"), VerticalAlignment = VerticalAlignment.Top, Margin = new Thickness(0, 15, 0, 0) });
        }
        _back.Visibility = _step == 0 ? Visibility.Collapsed : Visibility.Visible;
        ((TextBlock)((StackPanel)_next.Content).Children[1]).Text = _step == 0 ? "Let's Begin" : _step == StepNames.Length - 1 ? "Finish" : "Next";
        _body.Content = _step switch
        {
            0 => Welcome(),
            1 => NameStep(),
            2 => AiSetup(),
            3 => Voice(),
            4 => Agents(),
            _ => FinishStep(),
        };
    }

    private static StackPanel Page(string title, string intro)
    {
        var st = new StackPanel();
        st.Children.Add(new TextBlock { Text = title, FontFamily = (FontFamily)Application.Current.FindResource("Display"), FontSize = 26, FontWeight = FontWeights.SemiBold, Foreground = Brushes.White });
        var t = Ui.Text(intro, "Body", 13.5, "Text2", wrap: true);
        t.Margin = new Thickness(0, 6, 0, 16);
        st.Children.Add(t);
        return st;
    }

    private static FrameworkElement Check(string text, string state, string detail = "")
    {
        var (glyph, brush) = state switch
        {
            "ok" => ("", "Ok"), "bad" => ("", "Bad"), "later" => ("", "Muted"), _ => ("", "Warn"),
        };
        var row = new Grid { Margin = new Thickness(0, 5, 0, 5) };
        row.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(32) });
        row.ColumnDefinitions.Add(new ColumnDefinition());
        var badge = new Border { Width = 22, Height = 22, CornerRadius = new CornerRadius(11), Background = new SolidColorBrush(Color.FromArgb(0x30, ((SolidColorBrush)Ui.B(brush)).Color.R, ((SolidColorBrush)Ui.B(brush)).Color.G, ((SolidColorBrush)Ui.B(brush)).Color.B)), Child = Ui.Icon(glyph, 12, brush, false), HorizontalAlignment = HorizontalAlignment.Left };
        ((TextBlock)badge.Child).HorizontalAlignment = HorizontalAlignment.Center;
        row.Children.Add(badge);
        var t = new StackPanel();
        t.Children.Add(Ui.Text(text, "Body", 14));
        if (detail.Length > 0) t.Children.Add(Ui.Text(detail, "Small", 11.5, wrap: true));
        Grid.SetColumn(t, 1);
        row.Children.Add(t);
        return row;
    }

    // ---- 1. welcome (live checks) -------------------------------------------------------------
    private UIElement Welcome()
    {
        var st = Page("Welcome to JARVIS", "Let's get you set up. This guide checks your PC and helps you configure the AI, voice, agents and more in a few minutes.");
        var checks = new StackPanel();
        st.Children.Add(checks);
        _ = FillWelcome(checks);
        return st;
    }

    private static async Task FillWelcome(StackPanel checks)
    {
        checks.Children.Add(Check("Python engine", "ok", "Running locally."));
        try
        {
            var s = await App.Engine.Call("status");
            var model = s?["model"];
            bool online = model?["online"]?.GetValue<bool>() ?? false, ready = model?["ready"]?.GetValue<bool>() ?? false;
            checks.Children.Add(Check("Connect to Ollama", online ? "ok" : "bad", online ? "Ollama is running." : "Not running: set it up in the next step."));
            checks.Children.Add(Check("AI model", ready ? "ok" : "warn", ready ? $"{s?["brain"]} is ready." : $"{model?["error"]}"));
            checks.Children.Add(Check("Audit log", s?["audit_ok"]?.GetValue<bool>() == true ? "ok" : "bad", "Every action is recorded and tamper-checked."));
        }
        catch (EngineException ex) { checks.Children.Add(Check("Engine", "bad", ex.Message)); }
        try
        {
            var v = await App.Engine.Call("voice.status");
            bool files = v?["files"]?["tts"]?.GetValue<bool>() == true && v?["files"]?["stt"]?.GetValue<bool>() == true;
            checks.Children.Add(Check("Voice and wake word", files ? "ok" : "warn", files ? "British voice installed. Wake word: " + (v?["wake_enabled"]?.GetValue<bool>() == true ? "on." : "off (turn it on in the Voice step).") : "Voice files not downloaded yet: Voice step."));
        }
        catch (EngineException) { }
        checks.Children.Add(Check("Agent permissions", "later", "Arrives with Agent HQ in M6. JARVIS already asks you before anything sensitive."));
        checks.Children.Add(Check("Customize your experience", "warn", "Start-up, sounds and desktop widgets: last step."));
    }

    // ---- 1b. the assistant's name: keep J.A.R.V.I.S. (default) or choose your own ------------
    private static UIElement NameStep()
    {
        var st = Page("Name your assistant", "Keep J.A.R.V.I.S., pick another ready-made assistant, or give him a name of your own. The name shows everywhere in the app and is the word you say to talk to him. You can change it any time in Settings.");
        var status = Ui.Text("", "Small", 12, "Muted", wrap: true);
        var own = Ui.Input("Your assistant's name, e.g. Friday", 20);
        own.IsEnabled = false;
        own.Margin = new Thickness(26, 2, 0, 6);
        own.Width = 260;
        own.HorizontalAlignment = HorizontalAlignment.Left;
        async Task Save(JsonObject body)
        {
            try
            {
                var r = await App.Engine.Call("persona.set", body);
                var name = r?["persona"]?["name"]?.ToString() ?? "";
                Brand.Set(name);
                status.Text = $"Saved: he is {name}. Say \"{r?["persona"]?["call_name"]}\" to talk to him.";
            }
            catch (EngineException ex) { status.Text = ex.Message; }
        }
        string current = Brand.Display;
        var choices = new (string key, string label)[]
        {
            ("jarvis", "Keep J.A.R.V.I.S. (default)"),
            ("friendly", "Nova: a friendly buddy"),
            ("pro", "Atlas: straight to the point"),
            ("chill", "Echo: a chill gamer"),
        };
        foreach (var (key, label) in choices)
        {
            var rb = new RadioButton { Content = label, GroupName = "assistant_name", Margin = new Thickness(0, 4, 0, 4), FontSize = 14,
                                       IsChecked = key == "jarvis" ? Brand.IsDefault : current == label.Split(':')[0] };
            rb.Checked += async (_, _) => { own.IsEnabled = false; await Save(new JsonObject { ["template"] = key }); };
            st.Children.Add(rb);
        }
        bool custom = !Brand.IsDefault && choices.All(c => c.label.Split(':')[0] != current);
        var mine = new RadioButton { Content = "My own name:", GroupName = "assistant_name", Margin = new Thickness(0, 4, 0, 0), FontSize = 14, IsChecked = custom };
        if (custom) { own.Text = current; own.IsEnabled = true; }
        mine.Checked += (_, _) => { own.IsEnabled = true; own.Focus(); };
        st.Children.Add(mine);
        st.Children.Add(own);
        var use = Ui.Button("Use this name", "", click: async (_, _) =>
        {
            var name = own.Text.Trim();
            if (!System.Text.RegularExpressions.Regex.IsMatch(name, "^[A-Za-z][A-Za-z'-]{1,19}$"))
            {
                status.Text = "Use one word of 2-20 letters, like Friday.";
                return;
            }
            await Save(new JsonObject { ["custom"] = true, ["name"] = name, ["call_name"] = name });
        });
        use.HorizontalAlignment = HorizontalAlignment.Left;
        use.Margin = new Thickness(26, 0, 0, 8);
        use.SetBinding(UIElement.IsEnabledProperty, new System.Windows.Data.Binding("IsEnabled") { Source = own });
        st.Children.Add(use);
        st.Children.Add(status);
        return st;
    }

    // ---- 2. AI setup (real scan, downloads ask first) -----------------------------------------
    private UIElement AiSetup()
    {
        var st = Page("AI Setup", "JARVIS runs AI models on your own PC with Ollama. Here is what your hardware can run, smartest first.");
        var area = new StackPanel();
        area.Children.Add(Ui.Text("Scanning your PC…", "Small"));
        var scroll = Ui.Scroll(area);
        scroll.MaxHeight = 330;
        st.Children.Add(scroll);
        _ = FillScan(area);
        return st;
    }

    private async Task FillScan(StackPanel area)
    {
        JsonNode? r;
        try { r = await App.Engine.Call("setup.scan"); }
        catch (EngineException ex) { area.Children.Clear(); area.Children.Add(Ui.Text("Scan failed: " + ex.Message, brush: "Bad", wrap: true)); return; }
        area.Children.Clear();
        var o = r?["ollama"];
        bool installed = o?["installed"]?.GetValue<bool>() ?? false, online = o?["online"]?.GetValue<bool>() ?? false;
        var ol = new StackPanel { Orientation = Orientation.Horizontal };
        ol.Children.Add(Check(online ? $"Ollama {o?["version"]} is running" : installed ? "Ollama is installed but not running" : "Ollama is not installed", online ? "ok" : "bad"));
        if (!online && installed) ol.Children.Add(Ui.Button("Start Ollama", "", click: async (_, _) => { try { await App.Engine.Call("ollama.start"); await Task.Delay(3000); Go(2); } catch (EngineException ex) { MessageBox.Show(ex.Message); } }));
        if (!installed) ol.Children.Add(Ui.Button("Get Ollama", "", click: (_, _) => Process.Start(new ProcessStartInfo("https://ollama.com/download") { UseShellExecute = true })));
        area.Children.Add(ol);
        var hw = r?["hardware"];
        double? vram = hw?["vram_gb"]?.GetValue<double>(), ram = hw?["ram_gb"]?.GetValue<double>(), free = hw?["disk_free_gb"]?.GetValue<double>();
        area.Children.Add(Check($"{hw?["gpu"] ?? "No NVIDIA GPU"} · {vram:0} GB VRAM · {ram:0} GB RAM", "ok", $"Models folder: {hw?["models_dir"]} ({free:0} GB free)"));
        if (free is < 15) area.Children.Add(Check("Low disk space for models", "warn", "Free some space on that drive, or move models with the OLLAMA_MODELS setting."));

        foreach (var (label, key) in new[] { ("Smartest it can run", "best"), ("Smartest uncensored (fun brain)", "best_fun") })
        {
            var m = r?[key];
            if (m is null) continue;
            var line = new Grid { Margin = new Thickness(0, 8, 0, 0) };
            var left = new StackPanel();
            left.Children.Add(Ui.Text(label.ToUpperInvariant(), "Small", 10.5, "Accent", weight: FontWeights.SemiBold));
            left.Children.Add(Ui.Text($"{m["name"]}  ·  {Size(m)}  ·  smarts {m["smarts"]}", "Body", 14, weight: FontWeights.SemiBold));
            line.Children.Add(left);
            line.Children.Add(DownloadButton(m, free));
            area.Children.Add(line);
        }
        _pullBar = new ProgressBarLite { Height = 6, Margin = new Thickness(0, 12, 0, 2), Visibility = Visibility.Collapsed };
        _pullText = Ui.Text("", "Small");
        area.Children.Add(_pullBar);
        area.Children.Add(_pullText);

        var more = Ui.Text("OTHER MODELS THIS PC CAN RUN", "Small", 10.5, "Accent", weight: FontWeights.SemiBold);
        more.Margin = new Thickness(0, 14, 0, 4);
        area.Children.Add(more);
        var widths = new double[] { 0, 80, 70, 90, 110 };
        area.Children.Add(Ui.HeaderRow(widths, "Model", "Size", "Smarts", "Runs on", ""));
        foreach (var m in (r?["models"]?.AsArray() ?? new JsonArray()).Take(15))
        {
            if (m is null) continue;
            area.Children.Add(Ui.Row(widths, Ui.Text(m["name"]?.ToString() ?? ""), Ui.Text(Size(m), "Small"), Ui.Text(m["smarts"]?.ToString() ?? "", brush: "Accent"),
                Ui.Text(m["fit"]?.ToString() switch { "gpu" => "GPU", "split" => "GPU + RAM", "cpu" => "CPU", var f => f ?? "" }, "Small"), DownloadButton(m, free)));
        }
    }

    private static string Size(JsonNode m) => m["size_gb"] is JsonValue v && v.TryGetValue<double>(out var g) ? $"{(m["exact"]?.GetValue<bool>() == true ? "" : "≈")}{g:0.0} GB" : "?";

    private FrameworkElement DownloadButton(JsonNode m, double? free)
    {
        var name = m["name"]?.ToString() ?? "";
        if (m["installed"]?.GetValue<bool>() == true)
        {
            var tag = Ui.Tag("Installed", "Ok");
            tag.HorizontalAlignment = HorizontalAlignment.Right;
            tag.VerticalAlignment = VerticalAlignment.Center;
            return tag;
        }
        var b = Ui.Button("Download", "", click: async (_, _) => await Pull(name, Size(m), free));
        b.HorizontalAlignment = HorizontalAlignment.Right;
        b.Padding = new Thickness(10, 4, 10, 4);
        return b;
    }

    private async Task Pull(string name, string size, double? free)
    {
        var msg = $"Download {name} ({size}) from Ollama?\n\nFree space on the models drive: {free:0} GB.";
        if (MessageBox.Show(msg, "Download model", MessageBoxButton.YesNo, MessageBoxImage.Question) != MessageBoxResult.Yes) return;
        try
        {
            var (rid, reply) = App.Engine.Send("models.pull", new { name });
            _pullReq = rid;
            if (_pullBar is not null) { _pullBar.Visibility = Visibility.Visible; _pullBar.Value = 0; }
            if (_pullText is not null) _pullText.Text = $"Downloading {name}…";
            await reply;
        }
        catch (EngineException ex) { MessageBox.Show(ex.Message, "Download"); }
    }

    private void OnEvent(string name, JsonNode? data)
    {
        if (!name.StartsWith("pull.") || data?["request"] is not JsonValue v || !v.TryGetValue<long>(out var rid) || rid != _pullReq) return;
        if (name == "pull.progress")
        {
            var f = data["fraction"] is JsonValue fv && fv.TryGetValue<double>(out var x) ? x : (double?)null;
            if (_pullBar is not null && f is double ff) _pullBar.Value = ff;
            if (_pullText is not null) _pullText.Text = $"{data["status"]}{(f is double p ? $" · {p:P0}" : "")}";
        }
        else if (name == "pull.done") { if (_pullText is not null) _pullText.Text = $"{data["name"]} is installed. Choose it as a brain in Settings."; Go(2); }
        else if (name == "pull.error" && _pullText is not null) { _pullText.Text = "Download failed: " + data["message"]; _pullText.Foreground = Ui.B("Bad"); }
    }

    // ---- 3. voice ------------------------------------------------------------------------------
    private static UIElement Voice()
    {
        var st = Page("Voice", "Talk to JARVIS hands-free and hear him answer in a British voice. Download the voice files, test the voice, then turn on the wake word if you like.");
        var scroll = Ui.Scroll(new VoicePanel());
        scroll.MaxHeight = 340;
        st.Children.Add(scroll);
        return st;
    }

    // ---- 4. agents & permissions ---------------------------------------------------------------
    private static UIElement Agents()
    {
        var st = Page("Agents and permissions", "You are the only administrator. JARVIS and his agents always stop and ask you before they:");
        foreach (var x in new[] { "Delete files", "Install software or change system settings", "Run unknown scripts", "Send messages or upload private files", "Do anything financially sensitive (trading is paper-only, J-COINS are simulated)" })
            st.Children.Add(Check(x, "ok"));
        var n = Ui.Text("Agents can never give themselves new permissions, and JARVIS can never approve his own requests. Web pages and other agents can't change these rules.", "Small", 12, "Text2", wrap: true);
        n.Margin = new Thickness(0, 10, 0, 0);
        st.Children.Add(n);
        return st;
    }

    // ---- 5. finish -----------------------------------------------------------------------------
    private static UIElement FinishStep()
    {
        var st = Page("You're all set", "A few last choices. You can change any of them later in Settings.");
        foreach (var (key, label, fallback) in new[]
                 {
                     ("boot_enabled", "Show the startup sequence", true), ("overview_widget", "System Overview widget on the desktop", true),
                     ("assistant_widget", "JARVIS Assistant widget on the desktop", false), ("reduced_motion", "Reduced motion", false),
                 })
        {
            var cb = new CheckBox { Content = label, IsChecked = PrefsStore.Bool(key, fallback), Margin = new Thickness(0, 6, 0, 6) };
            cb.Click += (_, _) => PrefsStore.Write(key, cb.IsChecked == true);
            st.Children.Add(cb);
        }
        var tip = Ui.Text("Tip: right-click a desktop widget to keep it on top or close it. Drag it anywhere.", "Small", 12, "Muted", wrap: true);
        tip.Margin = new Thickness(0, 12, 0, 0);
        st.Children.Add(tip);
        return st;
    }

    private void Finish()
    {
        PrefsStore.Write("setup_done", true);
        Shell.ApplyWidgetPrefs();
        Close();
    }
}

/// <summary>Thin glowing progress bar (0..1).</summary>
public sealed class ProgressBarLite : FrameworkElement
{
    private double _value;
    public double Value { get => _value; set { _value = Math.Clamp(value, 0, 1); InvalidateVisual(); } }

    protected override void OnRender(DrawingContext dc)
    {
        double w = ActualWidth, h = ActualHeight;
        dc.DrawRoundedRectangle(new SolidColorBrush(Th.T(Color.FromArgb(0x33, 0x20, 0x4A, 0x80))), null, new Rect(0, 0, w, h), h / 2, h / 2);
        if (_value > 0) dc.DrawRoundedRectangle((Brush)Application.Current.FindResource("PrimaryFill"), null, new Rect(0, 0, w * _value, h), h / 2, h / 2);
    }
}
