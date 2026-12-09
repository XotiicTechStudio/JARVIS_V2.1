using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using Jarvis.Desktop.Controls;
using Jarvis.Desktop.Services;

namespace Jarvis.Desktop.Views;

/// <summary>
/// Friends: pair with a friend code, chat together, ask either JARVIS (both of you see the answer)
/// or let the two JARVISes talk. Messages are end-to-end encrypted by the engine.
/// </summary>
public sealed class FriendsView : UserControl
{
    private readonly StackPanel _list = new();
    private readonly StackPanel _thread = new();
    private readonly ScrollViewer _scroll;
    private readonly ContentControl _right = new();
    private readonly Border _relay = Ui.Tag("OFFLINE", "Muted");
    private readonly TextBox _myName = Ui.Input("Your name (friends see it)", 40);
    private long? _fid;
    private string _friendName = "";
    private JsonNode? _friend;

    // chat panel parts
    private readonly TextBlock _title = Ui.Text("", "PanelTitle", 16);
    private readonly TextBlock _sub = Ui.Text("", "Small", brush: "Muted");
    private readonly CheckBox _auto = new() { Content = "Auto-replies", ToolTip = "Your JARVIS answers when your friend asks him, and joins JARVIS chats. Text only: no tools, no access to your memories." };
    private readonly Button _talk;
    private readonly Button _stop;
    private readonly TextBox _input = Ui.Input("Message… (Enter to send)", 1000);
    private readonly ComboBox _ask = new() { Width = 150, Margin = new Thickness(8, 0, 0, 0) };
    private readonly FrameworkElement _chat;

    public FriendsView()
    {
        var root = new Grid();
        root.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        root.RowDefinitions.Add(new RowDefinition());
        if (!PageGrid.Compact) root.Children.Add(Ui.Header("Friends", "Chat with friends and their JARVIS. Encrypted end to end."));
        var body = new Grid();
        body.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(260) });
        body.ColumnDefinitions.Add(new ColumnDefinition());
        Grid.SetRow(body, 1);
        root.Children.Add(body);

        var left = new DockPanel();
        var add = Ui.Button("Add a friend", "", primary: true, click: (_, _) => ShowPairing());
        add.Margin = new Thickness(0, 0, 0, 10);
        DockPanel.SetDock(add, Dock.Top);
        left.Children.Add(add);
        left.Children.Add(Ui.Scroll(_list));
        body.Children.Add(Ui.Section("Friends", left, _relay, ""));

        _talk = Ui.Button("Let the JARVISes chat", "", click: async (_, _) => await Talk(),
            tip: "Type a topic in the box first (or leave it empty). They take up to 8 turns each.");
        _stop = Ui.Button("Stop", "", click: async (_, _) => await Call("friends.stop", new { id = _fid }));
        _chat = BuildChat();
        _scroll = (ScrollViewer)((DockPanel)_chat).Children[^1];
        var rp = new HudPanel { Child = _right, Margin = new Thickness(0, 0, 0, 10) };
        Grid.SetColumn(rp, 1);
        body.Children.Add(rp);
        Content = root;

        App.Engine.EventReceived += OnEvent;
        Loaded += async (_, _) => await LoadFriends();
        Ui.Refresh(this, LoadFriends, "friends");
        ShowPairing();
    }

    private FrameworkElement BuildChat()
    {
        var dock = new DockPanel();
        var head = new Grid { Margin = new Thickness(0, 0, 0, 8) };
        var ts = new StackPanel();
        ts.Children.Add(_title);
        ts.Children.Add(_sub);
        head.Children.Add(ts);
        var tools = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right, VerticalAlignment = VerticalAlignment.Center };
        _auto.Margin = new Thickness(0, 0, 14, 0);
        _auto.VerticalAlignment = VerticalAlignment.Center;
        _auto.Click += async (_, _) =>
        {
            var r = await Call("friends.auto", new { id = _fid, on = _auto.IsChecked == true });
            if (r is null) _auto.IsChecked = !_auto.IsChecked;
        };
        tools.Children.Add(_auto);
        tools.Children.Add(Ui.Button("Memory", "", click: async (_, _) => await ShowMemory(), tip: "What your JARVIS remembers about this friend"));
        tools.Children.Add(Ui.Button("Remove", "", click: async (_, _) => await Remove()));
        head.Children.Add(tools);
        DockPanel.SetDock(head, Dock.Top);
        dock.Children.Add(head);

        var talkRow = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 0, 0, 8) };
        talkRow.Children.Add(_talk);
        talkRow.Children.Add(_stop);
        DockPanel.SetDock(talkRow, Dock.Top);
        dock.Children.Add(talkRow);

        var composer = new DockPanel { Margin = new Thickness(0, 10, 0, 0) };
        var send = Ui.Button("Send", "", primary: true, click: async (_, _) => await Send());
        send.Margin = new Thickness(8, 0, 0, 0);
        DockPanel.SetDock(send, Dock.Right);
        composer.Children.Add(send);
        _ask.Items.Add(new ComboBoxItem { Content = "Just chat", Tag = "" });
        _ask.Items.Add(new ComboBoxItem { Content = "Ask my JARVIS", Tag = "mine" });
        _ask.Items.Add(new ComboBoxItem { Content = "Ask their JARVIS", Tag = "theirs" });
        _ask.SelectedIndex = 0;
        DockPanel.SetDock(_ask, Dock.Right);
        composer.Children.Add(_ask);
        _input.PreviewKeyDown += async (_, e) => { if (e.Key == Key.Enter) { e.Handled = true; await Send(); } };
        composer.Children.Add(_input);
        DockPanel.SetDock(composer, Dock.Bottom);
        dock.Children.Add(composer);

        _thread.Margin = new Thickness(0, 0, 8, 0);
        dock.Children.Add(Ui.Scroll(_thread));
        return dock;
    }

    // --- pairing --------------------------------------------------------------------------
    private void ShowPairing()
    {
        _fid = null;
        _friend = null;
        HighlightList();
        var sp = new StackPanel { MaxWidth = 620, HorizontalAlignment = HorizontalAlignment.Left };
        sp.Children.Add(Ui.Text("Add a friend", "PanelTitle", 16));
        sp.Children.Add(Ui.Text("One of you makes a code and sends it to the other (Discord, text…). Only share it with that friend: whoever has the code can read and write your chat.", "Small", brush: "Muted", wrap: true));

        sp.Children.Add(Gap(14));
        sp.Children.Add(Ui.Text("1. Your name", "Body", weight: FontWeights.SemiBold));
        var meRow = new DockPanel { Margin = new Thickness(0, 6, 0, 0) };
        var saveMe = Ui.Button("Save", click: async (_, _) =>
        {
            var r = await Call("friends.me", new { name = _myName.Text.Trim() });
            if (r is not null) _myName.Text = r["me"]?.ToString() ?? _myName.Text;
        });
        saveMe.Margin = new Thickness(8, 0, 0, 0);
        DockPanel.SetDock(saveMe, Dock.Right);
        meRow.Children.Add(saveMe);
        meRow.Children.Add(_myName);
        sp.Children.Add(meRow);

        sp.Children.Add(Gap(16));
        sp.Children.Add(Ui.Text("2a. Make a code for a friend", "Body", weight: FontWeights.SemiBold));
        var forName = Ui.Input("Friend's name, e.g. Sam", 40);
        var codeBox = new TextBox { Style = (Style)FindResource("GlowInput"), IsReadOnly = true, Visibility = Visibility.Collapsed, FontFamily = new FontFamily("Consolas"), FontSize = 15, Margin = new Thickness(0, 8, 0, 0) };
        var copy = Ui.Button("Copy code", "", click: (_, _) => { try { Clipboard.SetText(codeBox.Text); } catch { } });
        copy.Visibility = Visibility.Collapsed;
        copy.Margin = new Thickness(0, 8, 0, 0);
        copy.HorizontalAlignment = HorizontalAlignment.Left;
        var make = Ui.Button("Make code", click: async (_, _) =>
        {
            var r = await Call("friends.code", new { name = forName.Text.Trim() });
            if (r is null) return;
            codeBox.Text = r["code"]?.ToString() ?? "";
            codeBox.Visibility = copy.Visibility = Visibility.Visible;
            await LoadFriends();
        });
        sp.Children.Add(InputRow(forName, make));
        sp.Children.Add(codeBox);
        sp.Children.Add(copy);

        sp.Children.Add(Gap(16));
        sp.Children.Add(Ui.Text("2b. Or enter the code a friend gave you", "Body", weight: FontWeights.SemiBold));
        var code = Ui.Input("JRV-XXXX-XXXX-…", 80);
        code.Margin = new Thickness(0, 6, 0, 0);
        sp.Children.Add(code);
        var theirName = Ui.Input("Their name, e.g. Sam", 40);
        var join = Ui.Button("Add friend", primary: true, click: async (_, _) =>
        {
            var r = await Call("friends.join", new { code = code.Text.Trim(), name = theirName.Text.Trim() });
            if (r is null) return;
            await LoadFriends();
            await Open(r["id"]!.GetValue<long>());
        });
        sp.Children.Add(InputRow(theirName, join));
        sp.Children.Add(Gap(14));
        sp.Children.Add(Ui.Text("Messages go through the free ntfy.sh relay, encrypted with a key from the code, so the relay only sees scrambled text. A friend's messages can never run tools or read your memories.", "Small", brush: "Muted", wrap: true));
        _right.Content = Ui.Scroll(sp);
    }

    private static FrameworkElement Gap(double h) => new Border { Height = h };

    private static DockPanel InputRow(TextBox box, Button button)
    {
        var row = new DockPanel { Margin = new Thickness(0, 6, 0, 0) };
        button.Margin = new Thickness(8, 0, 0, 0);
        DockPanel.SetDock(button, Dock.Right);
        row.Children.Add(button);
        row.Children.Add(box);
        return row;
    }

    // --- list -----------------------------------------------------------------------------
    private async Task LoadFriends()
    {
        var r = await Call("friends.list", null, quiet: true);
        if (r is null) return;
        if (string.IsNullOrEmpty(_myName.Text)) _myName.Text = r["me"]?.ToString() == "Me" ? "" : r["me"]?.ToString() ?? "";
        SetRelay(r["online"]?.GetValue<bool>() ?? false, (r["friends"]?.AsArray().Count ?? 0) > 0);
        _list.Children.Clear();
        var items = r["friends"]?.AsArray() ?? new JsonArray();
        if (items.Count == 0) _list.Children.Add(Ui.Text("No friends yet. Add one with a friend code.", "Small", brush: "Muted", wrap: true));
        foreach (var f in items)
        {
            if (f is null) continue;
            long id = f["id"]!.GetValue<long>();
            var st = new StackPanel();
            var name = f["name"]?.ToString() ?? "Friend";
            st.Children.Add(Ui.Text(name, "Body"));
            var their = f["their_name"]?.ToString();
            var note = string.IsNullOrEmpty(their) ? "Waiting for them to join…" : (f["talking"]?.GetValue<bool>() == true ? "JARVISes are chatting" : "Last: " + Ui.Ago(f["last_at"]?.ToString()));
            st.Children.Add(Ui.Text(note, "Small", 11, "Muted"));
            var b = new Button
            {
                Content = st, Style = (Style)FindResource("GlowButton"), HorizontalContentAlignment = HorizontalAlignment.Left,
                Margin = new Thickness(0, 0, 4, 6), Padding = new Thickness(12, 8, 12, 8), Tag = id,
            };
            b.Click += async (_, _) => await Open(id);
            _list.Children.Add(b);
            if (id == _fid) { _friend = f; UpdateHeader(); }
        }
        HighlightList();
    }

    private void HighlightList()
    {
        foreach (var c in _list.Children)
            if (c is Button b)
                b.Background = b.Tag is long id && id == _fid ? new SolidColorBrush(Color.FromArgb(0xCC, 0x15, 0x50, 0xB8)) : (Brush)FindResource("Panel");
    }

    private void SetRelay(bool online, bool any)
    {
        var t = (TextBlock)_relay.Child;
        t.Text = !any ? "NO FRIENDS" : online ? "ONLINE" : "CONNECTING";
        _relay.BorderBrush = (Brush)FindResource(online ? "Ok" : "Muted");
        t.Foreground = _relay.BorderBrush;
    }

    // --- chat -----------------------------------------------------------------------------
    private async Task Open(long id)
    {
        _fid = id;
        _right.Content = _chat;
        _thread.Children.Clear();
        await LoadFriends();
        var msgs = await Call("friends.messages", new { id });
        foreach (var m in msgs?.AsArray() ?? new JsonArray()) if (m is not null) AddMessage(m);
        if (_thread.Children.Count == 0) _thread.Children.Add(Ui.Empty("", "Say hi", "Pick “Ask my JARVIS” or “Ask their JARVIS” and both of you see the answer."));
        ScrollDown();
        _input.Focus();
    }

    private void UpdateHeader()
    {
        if (_friend is null) return;
        _friendName = _friend["name"]?.ToString() ?? "Friend";
        var their = _friend["their_name"]?.ToString();
        _title.Text = _friendName;
        _sub.Text = string.IsNullOrEmpty(their) ? "Waiting for them to add your code." : $"They call themselves {their}.";
        _auto.IsChecked = _friend["auto_reply"]?.GetValue<bool>() ?? true;
        var talking = _friend["talking"]?.GetValue<bool>() == true;
        _talk.IsEnabled = !talking;
        _stop.Visibility = talking ? Visibility.Visible : Visibility.Collapsed;
        ((ComboBoxItem)_ask.Items[2]).Content = $"Ask {_friendName}'s JARVIS";
    }

    private void AddMessage(JsonNode m)
    {
        if (_thread.Children.Count == 1 && _thread.Children[0] is not Border && _thread.Children[0] is not StackPanel { Tag: "msg" }) _thread.Children.Clear();
        var author = m["author"]?.ToString() ?? "";
        var text = m["text"]?.ToString() ?? "";
        if (author == "info")
        {
            _thread.Children.Add(new TextBlock { Text = text, Foreground = (Brush)FindResource("Muted"), FontSize = 11.5, HorizontalAlignment = HorizontalAlignment.Center, Margin = new Thickness(0, 6, 0, 6) });
            return;
        }
        bool mine = author == "me";
        string who = author switch { "me" => "You", "my_jarvis" => "My JARVIS", _ => m["name"]?.ToString() ?? "" };
        Color fill = author switch
        {
            "me" => Color.FromArgb(0xD0, 0x15, 0x50, 0xB8),
            "my_jarvis" => Color.FromArgb(0xD0, 0x0A, 0x1A, 0x36),
            "their_jarvis" => Color.FromArgb(0xD0, 0x3A, 0x22, 0x08),
            _ => Color.FromArgb(0xD0, 0x1C, 0x22, 0x2E),
        };
        Color edge = author == "their_jarvis" ? Color.FromArgb(0xA0, 0xFF, 0xA5, 0x3A) : Color.FromArgb(0x90, 0x4F, 0xC3, 0xFF);
        var stack = new StackPanel();
        stack.Children.Add(new TextBlock { Text = who, FontSize = 11, Foreground = new SolidColorBrush(edge), Margin = new Thickness(0, 0, 0, 3) });
        stack.Children.Add(new TextBlock { Text = text, TextWrapping = TextWrapping.Wrap, Foreground = Brushes.White, FontSize = 13.5, FontFamily = (FontFamily)FindResource("Ui") });
        var bubble = new Border
        {
            Child = stack, Padding = new Thickness(14, 8, 14, 10), MaxWidth = 600,
            CornerRadius = mine ? new CornerRadius(12, 12, 2, 12) : new CornerRadius(12, 12, 12, 2),
            Background = new SolidColorBrush(fill), BorderBrush = new SolidColorBrush(edge), BorderThickness = new Thickness(1),
            HorizontalAlignment = mine ? HorizontalAlignment.Right : HorizontalAlignment.Left,
            Margin = new Thickness(mine ? 80 : 0, 5, mine ? 0 : 80, 5),
        };
        if (author.EndsWith("jarvis"))
        {
            var row = new StackPanel { Orientation = Orientation.Horizontal, Tag = "msg" };
            row.Children.Add(new Reactor { Width = 26, Height = 26, Speed = 0.5, VerticalAlignment = VerticalAlignment.Top, Margin = new Thickness(0, 8, 8, 0) });
            row.Children.Add(bubble);
            _thread.Children.Add(row);
        }
        else _thread.Children.Add(bubble);
    }

    private void ScrollDown() => Dispatcher.BeginInvoke(() => _scroll.ScrollToEnd(), System.Windows.Threading.DispatcherPriority.Background);

    private async Task Send()
    {
        var text = _input.Text.Trim();
        if (text.Length == 0 || _fid is null) return;
        var ask = (_ask.SelectedItem as ComboBoxItem)?.Tag?.ToString() ?? "";
        _input.Clear();
        if (await Call("friends.send", new { id = _fid, text, ask }) is null) _input.Text = text;
    }

    private async Task Talk()
    {
        if (_fid is null) return;
        var topic = _input.Text.Trim();
        if (topic.Length == 0) topic = "anything fun: games, your owners, being an AI butler";
        _input.Clear();
        await Call("friends.talk", new { id = _fid, topic });
    }

    private async Task ShowMemory()
    {
        var r = await Call("friends.memory", new { id = _fid });
        var items = r?.AsArray().Select(x => "• " + x).ToList() ?? new();
        if (items.Count == 0) { MessageBox.Show($"Nothing remembered about {_friendName} yet.", "J.A.R.V.I.S."); return; }
        var text = $"What JARVIS remembers about {_friendName} (separate from your own memories):\n\n" + string.Join("\n", items) + "\n\nForget all of it?";
        if (MessageBox.Show(text, "J.A.R.V.I.S.", MessageBoxButton.YesNo, MessageBoxImage.Information, MessageBoxResult.No) == MessageBoxResult.Yes)
            await Call("friends.forget", new { id = _fid });
    }

    private async Task Remove()
    {
        if (_fid is null) return;
        var ok = MessageBox.Show($"Remove {_friendName}?\n\nThis deletes the code, the chat and what JARVIS remembers about them on this PC. It can't be undone; you'd need a new code to chat again.",
            "J.A.R.V.I.S.", MessageBoxButton.YesNo, MessageBoxImage.Warning, MessageBoxResult.No);
        if (ok != MessageBoxResult.Yes) return;
        if (await Call("friends.remove", new { id = _fid }) is not null)
        {
            ShowPairing();
            await LoadFriends();
        }
    }

    private async Task<JsonNode?> Call(string method, object? args, bool quiet = false)
    {
        try { return await App.Engine.Call(method, args) ?? new JsonObject(); }
        catch (EngineException ex) { if (!quiet) MessageBox.Show(ex.Message, "J.A.R.V.I.S."); return null; }
    }

    private async void OnEvent(string name, JsonNode? data)
    {
        if (!name.StartsWith("friends.")) return;
        long? fid = data is JsonObject o && o["friend_id"] is JsonValue v && v.TryGetValue<long>(out var x) ? x : null;
        bool here = fid is not null && fid == _fid;
        switch (name)
        {
            case "friends.message":
                if (here && data is not null) { AddMessage(data); ScrollDown(); }
                else await LoadFriends();
                break;
            case "friends.changed":
                await LoadFriends();
                break;
            case "friends.status":
                SetRelay(data?["online"]?.GetValue<bool>() ?? false, _list.Children.OfType<Button>().Any());
                break;
            case "friends.error":
                if (here) _thread.Children.Add(new TextBlock { Text = data?["message"]?.ToString(), Foreground = (Brush)FindResource("Warn"), FontSize = 11.5, HorizontalAlignment = HorizontalAlignment.Center, Margin = new Thickness(0, 6, 0, 6) });
                break;
        }
    }
}
