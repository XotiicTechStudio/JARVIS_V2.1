using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using Jarvis.Desktop.Controls;
using Jarvis.Desktop.Services;

namespace Jarvis.Desktop.Views;

/// <summary>Chat with JARVIS: conversations on the left, the thread and composer on the right.</summary>
public sealed class ChatView : UserControl
{
    private readonly StackPanel _convs = new();
    private readonly StackPanel _thread = new();
    private readonly ScrollViewer _scroll;
    private readonly TextBox _input;
    private readonly Button _send;
    private byte[]? _pic;                       // a picture added to the next message
    private string _picName = "";
    private readonly DockPanel _picChip = new() { Visibility = Visibility.Collapsed, Margin = new Thickness(0, 0, 0, 8) };
    private readonly Image _picThumb = new() { Height = 48, Width = 48, Stretch = Stretch.UniformToFill };
    private readonly TextBlock _picLabel = new() { VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(10, 0, 0, 0), Foreground = Brushes.LightGray, TextWrapping = TextWrapping.Wrap };
    private const long MaxPictureBytes = 10_000_000;
    private readonly TextBlock _title = Ui.Text("New conversation", "PanelTitle", 16);
    private readonly TextBlock _brain = Ui.Text("", "Small");
    private readonly CheckBox _unfiltered = new() { Content = "Unfiltered" };
    private readonly CheckBox _funny = new() { Content = "Funny" };
    private long? _cid;
    private long _streamId;
    private TextBlock? _streaming;
    private bool _loadingStyles;

    public ChatView()
    {
        var root = new Grid();
        root.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        root.RowDefinitions.Add(new RowDefinition());
        if (!PageGrid.Compact) root.Children.Add(Ui.Header("Chat", "Talk to JARVIS. He remembers what you ask him to."));
        var body = new Grid();
        body.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(270) });
        body.ColumnDefinitions.Add(new ColumnDefinition());
        Grid.SetRow(body, 1);
        root.Children.Add(body);

        var newBtn = Ui.Button("New", "", click: (_, _) => NewChat());
        var left = Ui.Section("Conversations", Ui.Scroll(_convs), newBtn, "");
        body.Children.Add(left);

        var right = new DockPanel();
        var head = new Grid { Margin = new Thickness(0, 0, 0, 10) };
        var titleStack = new StackPanel();
        titleStack.Children.Add(_title);
        titleStack.Children.Add(_brain);
        head.Children.Add(titleStack);
        var toggles = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right, VerticalAlignment = VerticalAlignment.Center };
        _unfiltered.Margin = new Thickness(0, 0, 18, 0);
        _unfiltered.ToolTip = "Frank talk, cussing, mature topics. Never changes what JARVIS is allowed to do.";
        _funny.ToolTip = "Sarcasm, roasts and jokes with every answer.";
        _unfiltered.Click += async (_, _) => await SetStyle("unfiltered", _unfiltered);
        _funny.Click += async (_, _) => await SetStyle("funny", _funny);
        var handoff = Ui.Button("Send to my other PC", click: async (b, _) => await Handoff((FrameworkElement)b),
            tip: "Carry on this chat on your linked PC (Settings > Linked PCs)");
        handoff.Margin = new Thickness(0, 0, 18, 0);
        toggles.Children.Add(handoff);
        toggles.Children.Add(_unfiltered);
        toggles.Children.Add(_funny);
        head.Children.Add(toggles);
        DockPanel.SetDock(head, Dock.Top);
        right.Children.Add(head);

        var composer = new DockPanel { Margin = new Thickness(0, 10, 0, 0) };
        _send = Ui.Button("Send", "", primary: true, click: async (_, _) => await Send());
        _send.Margin = new Thickness(10, 0, 0, 0);
        DockPanel.SetDock(_send, Dock.Right);
        composer.Children.Add(_send);
        var picBtn = Ui.Button("Picture", "", click: (_, _) => PickPicture());
        picBtn.Margin = new Thickness(10, 0, 0, 0);
        picBtn.ToolTip = "Add a photo so JARVIS can see it (or paste / drop one into the box). Ask him to 3D model it.";
        DockPanel.SetDock(picBtn, Dock.Right);
        composer.Children.Add(picBtn);
        var unpic = Ui.Button("Remove", "", click: (_, _) => ClearPicture());
        DockPanel.SetDock(unpic, Dock.Right);
        _picChip.Children.Add(unpic);
        _picChip.Children.Add(_picThumb);
        _picChip.Children.Add(_picLabel);
        DockPanel.SetDock(_picChip, Dock.Top);
        composer.Children.Add(_picChip);
        _input = Ui.Input("Message JARVIS… (Enter to send, Shift+Enter for a new line)", 8000);
        _input.AcceptsReturn = true;
        _input.TextWrapping = TextWrapping.Wrap;
        _input.MaxHeight = 140;
        _input.PreviewKeyDown += async (_, e) =>
        {
            if (e.Key == Key.Enter && (Keyboard.Modifiers & ModifierKeys.Shift) == 0) { e.Handled = true; await Send(); }
            else if (e.Key == Key.V && (Keyboard.Modifiers & ModifierKeys.Control) != 0 && PastePicture()) e.Handled = true;
        };
        _input.AllowDrop = true;
        _input.PreviewDragOver += (_, e) =>
        {
            if (DroppedFile(e.Data) is not null) { e.Effects = DragDropEffects.Copy; e.Handled = true; }
        };
        _input.PreviewDrop += (_, e) =>
        {
            var f = DroppedFile(e.Data);
            if (f is not null) { LoadPicture(f); e.Handled = true; }
        };
        composer.Children.Add(_input);
        DockPanel.SetDock(composer, Dock.Bottom);
        right.Children.Add(composer);

        _thread.Margin = new Thickness(0, 0, 8, 0);
        _scroll = Ui.Scroll(_thread);
        right.Children.Add(_scroll);
        var rp = new HudPanel { Child = right, Margin = new Thickness(0, 0, 0, 10) };
        Grid.SetColumn(rp, 1);
        body.Children.Add(rp);
        Content = root;

        App.Engine.EventReceived += OnEvent;
        Loaded += async (_, _) => await Load();
        Ui.Refresh(this, Load, "chat");
        ShowWelcome();
    }

    /// <summary>Sends this chat to a linked PC (JARVIS there gets it as a new chat).</summary>
    private async Task Handoff(FrameworkElement from)
    {
        if (_cid is null) { MessageBox.Show("Open or start a chat first.", "JARVIS"); return; }
        JsonNode? st;
        try { st = await App.Engine.Call("link.status"); }
        catch (EngineException ex) { MessageBox.Show(ex.Message, "JARVIS"); return; }
        var peers = st?["peers"]?.AsArray().Where(p => p is not null).ToList() ?? new();
        if (peers.Count == 0)
        {
            MessageBox.Show("No PC is linked yet. Link your Mac or other PC in Settings > Linked PCs.", "JARVIS");
            return;
        }
        async Task SendTo(JsonNode peer)
        {
            try
            {
                var r = await App.Engine.Call("link.handoff", new JsonObject { ["id"] = peer["id"]?.ToString(), ["conversation_id"] = _cid });
                MessageBox.Show($"Sent {r?["sent"]} messages to {peer["name"]}. The chat is waiting there in Chat.", "JARVIS");
            }
            catch (EngineException ex) { MessageBox.Show(ex.Message, "JARVIS"); }
        }
        if (peers.Count == 1) { await SendTo(peers[0]!); return; }
        var menu = new ContextMenu { PlacementTarget = from };
        foreach (var p in peers)
        {
            var item = new MenuItem { Header = $"{p!["name"]} ({p["os"]})" };
            item.Click += async (_, _) => await SendTo(p);
            menu.Items.Add(item);
        }
        menu.IsOpen = true;
    }

    private void ShowWelcome()
    {
        _thread.Children.Clear();
        _thread.Children.Add(Ui.Empty("", "How can I help you, sir?", "Ask anything. Say “remember that …” and JARVIS will keep it in Memory."));
    }

    private async Task Load()
    {
        try
        {
            var st = await App.Engine.Call("status");
            _brain.Text = $"Brain: {st?["brain"]}";
            _loadingStyles = true;
            var styles = await App.Engine.Call("chat.styles");
            _unfiltered.IsChecked = styles?["unfiltered"]?.GetValue<bool>() ?? false;
            _funny.IsChecked = styles?["funny"]?.GetValue<bool>() ?? false;
        }
        catch (EngineException ex) { _brain.Text = "Engine offline: " + ex.Message; }
        finally { _loadingStyles = false; }
        await LoadConversations();
    }

    private async Task SetStyle(string name, CheckBox box)
    {
        if (_loadingStyles) return;
        try { await App.Engine.Call("chat.set_style", new { name, on = box.IsChecked == true }); }
        catch (EngineException ex) { box.IsChecked = !box.IsChecked; MessageBox.Show(ex.Message, "J.A.R.V.I.S."); }
    }

    private async Task LoadConversations()
    {
        JsonNode? list;
        try { list = await App.Engine.Call("chat.conversations"); }
        catch (EngineException) { return; }
        _convs.Children.Clear();
        var items = list?.AsArray() ?? new JsonArray();
        if (items.Count == 0) _convs.Children.Add(Ui.Text("No conversations yet.", "Small", brush: "Muted"));
        foreach (var c in items)
        {
            if (c is null) continue;
            long id = c["id"]!.GetValue<long>();
            var title = c["title"]?.ToString() ?? "Conversation";
            var st = new StackPanel();
            st.Children.Add(Ui.Text(title, "Body"));
            st.Children.Add(Ui.Text(Ui.Ago(c["updated_at"]?.ToString()), "Small", 11, "Muted"));
            var b = new Button
            {
                Content = st, Style = (Style)FindResource("GlowButton"), HorizontalContentAlignment = HorizontalAlignment.Left,
                Margin = new Thickness(0, 0, 4, 6), Padding = new Thickness(12, 8, 12, 8),
                Background = id == _cid ? new SolidColorBrush(Th.T(Color.FromArgb(0xCC, 0x15, 0x50, 0xB8))) : (Brush)FindResource("Panel"),
            };
            b.Click += async (_, _) => await Open(id, title);
            _convs.Children.Add(b);
        }
    }

    private void NewChat()
    {
        _cid = null;
        _title.Text = "New conversation";
        ShowWelcome();
        _ = LoadConversations();
        _input.Focus();
    }

    private async Task Open(long id, string title)
    {
        _cid = id;
        _title.Text = title;
        _thread.Children.Clear();
        try
        {
            var msgs = await App.Engine.Call("chat.messages", new { conversation_id = id });
            foreach (var m in msgs?.AsArray() ?? new JsonArray())
                if (m is not null && m["role"]?.ToString() is "user" or "assistant")
                    AddBubble(m["role"]!.ToString() == "user", m["content"]?.ToString() ?? "");
        }
        catch (EngineException ex) { AddBubble(false, "Could not load this conversation: " + ex.Message); }
        await LoadConversations();
        ScrollDown();
    }

    private TextBlock AddBubble(bool mine, string text)
    {
        if (_thread.Children.Count == 1 && _thread.Children[0] is StackPanel sp && sp.Children.Count > 0 && sp.Children[0] is Grid) _thread.Children.Clear();
        var body = new TextBlock { Text = text, TextWrapping = TextWrapping.Wrap, Foreground = Brushes.White, FontSize = 13.5, FontFamily = (FontFamily)FindResource("Ui") };
        var bubble = new Border
        {
            Child = body, Padding = new Thickness(14, 10, 14, 10), MaxWidth = 640,
            CornerRadius = mine ? new CornerRadius(12, 12, 2, 12) : new CornerRadius(12, 12, 12, 2),
            Background = mine ? (Brush)FindResource("PrimaryFill") : new SolidColorBrush(Th.T(Color.FromArgb(0xD0, 0x0A, 0x1A, 0x36))),
            BorderBrush = mine ? new SolidColorBrush(Th.T(Color.FromArgb(0x90, 0x4F, 0xC3, 0xFF))) : (Brush)FindResource("Edge"),
            BorderThickness = new Thickness(1), HorizontalAlignment = mine ? HorizontalAlignment.Right : HorizontalAlignment.Left,
            Margin = new Thickness(mine ? 80 : 0, 6, mine ? 0 : 80, 6),
        };
        if (mine) { _thread.Children.Add(bubble); return body; }
        var row = new StackPanel { Orientation = Orientation.Horizontal };
        var mark = new Reactor { Width = 30, Height = 30, Speed = 0.5, VerticalAlignment = VerticalAlignment.Top, Margin = new Thickness(0, 8, 8, 0) };
        row.Children.Add(mark);
        row.Children.Add(bubble);
        _thread.Children.Add(row);
        return body;
    }

    private void ScrollDown() => Dispatcher.BeginInvoke(() => _scroll.ScrollToEnd(), System.Windows.Threading.DispatcherPriority.Background);

    private async Task Send()
    {
        var text = _input.Text.Trim();
        if ((text.Length == 0 && _pic is null) || _streaming is not null) return;
        var image = _pic is null ? null : Convert.ToBase64String(_pic);
        var shown = _pic is null ? text : (text.Length == 0 ? "" : text + "\n") + $"[picture: {_picName}]";
        _input.Clear();
        ClearPicture();
        _send.IsEnabled = false;
        try
        {
            if (_cid is null)
            {
                var id = await App.Engine.Call("chat.new");
                _cid = id!.GetValue<long>();
                _title.Text = "New conversation";
                _thread.Children.Clear();
            }
            AddBubble(true, shown);
            _streaming = AddBubble(false, "…");
            ScrollDown();
            var (rid, reply) = App.Engine.Send("chat.send", new { conversation_id = _cid, text, image });
            _streamId = rid;
            await reply;
        }
        catch (EngineException ex)
        {
            if (_streaming is not null) _streaming.Text = "I couldn't answer: " + ex.Message;
            Finish();
        }
    }

    private static readonly string[] PictureTypes = { ".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif" };

    private static string? DroppedFile(IDataObject data)
    {
        if (!data.GetDataPresent(DataFormats.FileDrop)) return null;
        var files = data.GetData(DataFormats.FileDrop) as string[];
        var f = files?.FirstOrDefault();
        return f is not null && PictureTypes.Contains(System.IO.Path.GetExtension(f).ToLowerInvariant()) ? f : null;
    }

    private void PickPicture()
    {
        var dlg = new Microsoft.Win32.OpenFileDialog
        {
            Title = "Show JARVIS a picture",
            Filter = "Pictures|*.png;*.jpg;*.jpeg;*.webp;*.bmp;*.gif",
        };
        if (dlg.ShowDialog() == true) LoadPicture(dlg.FileName);
    }

    private void LoadPicture(string path)
    {
        try
        {
            var info = new System.IO.FileInfo(path);
            if (info.Length > MaxPictureBytes) { Toast("That picture is over 10 MB."); return; }
            SetPicture(System.IO.File.ReadAllBytes(path), info.Name);
        }
        catch (Exception ex) when (ex is System.IO.IOException or UnauthorizedAccessException)
        {
            Toast("Couldn't open that picture: " + ex.Message);
        }
    }

    private bool PastePicture()
    {
        if (Clipboard.ContainsFileDropList())
        {
            var f = Clipboard.GetFileDropList().Cast<string>().FirstOrDefault(
                x => PictureTypes.Contains(System.IO.Path.GetExtension(x).ToLowerInvariant()));
            if (f is not null) { LoadPicture(f); return true; }
        }
        if (!Clipboard.ContainsImage()) return false;
        var bmp = Clipboard.GetImage();
        if (bmp is null) return false;
        var enc = new System.Windows.Media.Imaging.PngBitmapEncoder();
        enc.Frames.Add(System.Windows.Media.Imaging.BitmapFrame.Create(bmp));
        using var ms = new System.IO.MemoryStream();
        enc.Save(ms);
        if (ms.Length > MaxPictureBytes) { Toast("That picture is over 10 MB."); return true; }
        SetPicture(ms.ToArray(), "pasted picture");
        return true;
    }

    private void SetPicture(byte[] data, string name)
    {
        try
        {
            var img = new System.Windows.Media.Imaging.BitmapImage();
            img.BeginInit();
            img.CacheOption = System.Windows.Media.Imaging.BitmapCacheOption.OnLoad;
            img.DecodePixelWidth = 96;
            img.StreamSource = new System.IO.MemoryStream(data);
            img.EndInit();
            img.Freeze();
            _picThumb.Source = img;
        }
        catch (Exception ex) when (ex is NotSupportedException or System.IO.IOException or ArgumentException)
        {
            Toast("That file isn't a picture JARVIS can read.");
            return;
        }
        _pic = data;
        _picName = name;
        _picLabel.Text = $"{name} — JARVIS will look at it with your message";
        _picChip.Visibility = Visibility.Visible;
        _input.Focus();
    }

    private void ClearPicture()
    {
        _pic = null;
        _picName = "";
        _picThumb.Source = null;
        _picLabel.Text = "";
        _picChip.Visibility = Visibility.Collapsed;
    }

    private void Toast(string text)   // a problem with the picture, shown where the picture would be
    {
        ClearPicture();
        _picLabel.Text = text;
        _picChip.Visibility = Visibility.Visible;
    }

    private void Finish()
    {
        _streaming = null;
        _send.IsEnabled = true;
        _input.Focus();
        _ = LoadConversations();
    }

    /// <summary>What a tool call looks like in the thread while it runs.</summary>
    public static string ToolLabel(string? tool) => tool switch
    {
        "open_app" => "Opening the app", "open_website" => "Opening the website", "web_search" => "Searching the web",
        "set_volume" => "Changing the volume", "media_control" => "Media controls", "set_timer" => "Setting a timer",
        "get_time" => "Checking the time", "system_status" => "Reading system status", "lock_pc" => "Locking the PC",
        "power" => "Waiting for your approval", "cancel_shutdown" => "Cancelling the shutdown",
        "read_webpage" => "Reading a web page", "browser_search" => "Opening a search",
        "type_text" => "Typing", "press_keys" => "Pressing keys", "mouse_click" => "Clicking", "mouse_scroll" => "Scrolling",
        "screenshot" => "Taking a screenshot", "write_note" => "Writing a note", "open_any_app" => "Opening the app",
        "focus_window" => "Switching window", "discord_message" => "Messaging on Discord",
        "list_own_code" or "read_own_code" => "Reading my own code", "write_code" => "Writing code",
        "propose_self_fix" => "Working on a fix to myself", "apply_self_fix" or "run_code" => "Waiting for your approval",
        _ => "Working",
    };

    private void OnEvent(string name, JsonNode? data)
    {
        if (!name.StartsWith("chat.") || _streaming is null) return;
        if (data?["request"] is not JsonValue v || !v.TryGetValue<long>(out var rid) || rid != _streamId) return;
        switch (name)
        {
            case "chat.tool" when data["state"]?.ToString() == "running":
                _streaming.Text = (_streaming.Text == "…" ? "" : _streaming.Text) + "[" + ToolLabel(data["tool"]?.ToString()) + "…]" + Environment.NewLine;
                ScrollDown();
                break;
            case "chat.chunk":
                _streaming.Text = (_streaming.Text == "…" ? "" : _streaming.Text) + data["text"];
                ScrollDown();
                break;
            case "chat.done":
                Finish();
                break;
            case "chat.error":
                _streaming.Text = "I couldn't answer: " + data["message"];
                Finish();
                break;
        }
    }
}
