using System.Reflection;
using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using Jarvis.Desktop.Controls;
using Jarvis.Desktop.Services;

namespace Jarvis.Desktop.Views;

/// <summary>Updates: checks the public JARVIS releases on GitHub, shows what's new, downloads the
/// setup only when you click (its SHA-256 is checked), then Install runs it and JARVIS closes.</summary>
public sealed class UpdatesView : UserControl
{
    public static string Version =>
        Assembly.GetExecutingAssembly().GetName().Version is { } v ? $"{v.Major}.{v.Minor}.{v.Build}" : "0.0.0";

    private readonly TextBlock _status = Ui.Text("", "Body", 15, wrap: true);
    private readonly TextBlock _notes = Ui.Text("", "Small", 12.5, wrap: true);
    private readonly ProgressBar _bar = new() { Height = 6, Minimum = 0, Maximum = 1, Visibility = Visibility.Collapsed, Margin = new Thickness(0, 10, 0, 0) };
    private readonly Button _check, _download, _install;
    private readonly CheckBox _auto = new() { Content = "Check for updates when JARVIS starts" };

    public UpdatesView()
    {
        var g = PageGrid.Make("Updates", $"You have J.A.R.V.I.S. {Version}. New versions come from GitHub (XotiicTechStudio/JARVIS-Releases).");
        _check = Ui.Button("Check for updates", "\uE72C", primary: true, click: async (_, _) => await Check());
        _download = Ui.Button("Download", "\uE896", click: async (_, _) => await Download());
        _install = Ui.Button("Install and restart", "\uE7F8", primary: true, click: async (_, _) => await Install());
        _download.Visibility = _install.Visibility = Visibility.Collapsed;

        var buttons = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 12, 0, 0) };
        foreach (var b in new[] { _check, _download, _install }) { b.Margin = new Thickness(0, 0, 8, 0); buttons.Children.Add(b); }

        var top = new StackPanel();
        top.Children.Add(_status);
        top.Children.Add(_bar);
        top.Children.Add(buttons);
        _auto.IsChecked = PrefsStore.Bool("updates_auto", true);
        _auto.Margin = new Thickness(0, 14, 0, 0);
        _auto.Click += (_, _) => PrefsStore.Write("updates_auto", _auto.IsChecked == true);
        top.Children.Add(_auto);
        top.Children.Add(Ui.Text("Nothing about you is sent: JARVIS only asks GitHub for the latest release. Downloads go to D:\\JARVIS Files\\Updates and must match the SHA-256 published with the release, or they are deleted. Your chats, memory, settings and keys stay as they are when you update.", "Small", 11.5, "Muted", wrap: true));
        ((TextBlock)top.Children[^1]).Margin = new Thickness(0, 10, 0, 0);

        var body = new Grid();
        body.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        body.RowDefinitions.Add(new RowDefinition());
        body.Children.Add(Ui.Section("Version", top, glyph: "\uE895"));
        var notes = Ui.Section("What's new", Ui.Scroll(_notes), glyph: "\uE8A5");
        notes.Margin = new Thickness(0, 12, 0, 0);
        Grid.SetRow(notes, 1);
        body.Children.Add(notes);
        PageGrid.Put(g, body, 2);
        Content = g;
        _status.Text = "Click Check for updates.";
        App.Engine.EventReceived += OnEvent;
        Unloaded += (_, _) => App.Engine.EventReceived -= OnEvent;
        Loaded += async (_, _) =>
        {
            App.Engine.EventReceived -= OnEvent;
            App.Engine.EventReceived += OnEvent;
            if (_auto.IsChecked == true) await Check();
        };
    }

    private async Task Check()
    {
        _check.IsEnabled = false;
        _status.Text = "Checking GitHub…";
        _download.Visibility = _install.Visibility = Visibility.Collapsed;
        try
        {
            var r = await App.Engine.Call("updates.check", new { current = Version });
            if (r?["error"] is { } err)
            {
                var none = err.ToString().StartsWith("No releases");
                _status.Text = none ? $"You have {Version}. No releases are published on GitHub yet." : $"Couldn't check: {err}";
                _status.Foreground = Ui.B(none ? "Ok" : "Warn");
                _notes.Text = "";
                return;
            }
            var rel = r?["release"];
            var latest = r?["latest"]?.ToString() ?? "?";
            _notes.Text = string.IsNullOrWhiteSpace(rel?["notes"]?.ToString()) ? "(no notes)" : rel!["notes"]!.ToString();
            if (r?["newer"]?.GetValue<bool>() == true)
            {
                var size = rel?["size"]?.GetValue<double>() ?? 0;
                _status.Text = $"Version {latest} is out ({Ui.Bytes(size)}). You have {Version}.";
                _status.Foreground = Ui.B("Accent");
                _download.Visibility = Visibility.Visible;
                if (string.IsNullOrEmpty(rel?["sha256"]?.ToString()))
                {
                    _download.IsEnabled = false;
                    _status.Text += " It has no SHA-256 published, so JARVIS won't download it.";
                }
            }
            else
            {
                _status.Text = $"You're up to date ({Version}; latest is {latest}).";
                _status.Foreground = Ui.B("Ok");
            }
        }
        catch (EngineException ex) { _status.Text = "Couldn't check: " + ex.Message; }
        finally { _check.IsEnabled = true; }
    }

    private async Task Download()
    {
        _download.IsEnabled = _check.IsEnabled = false;
        _bar.Value = 0;
        _bar.Visibility = Visibility.Visible;
        _status.Text = "Downloading…";
        try
        {
            await App.Engine.Call("updates.download");
        }
        catch (EngineException ex)
        {
            _status.Text = "Download failed: " + ex.Message;
            _download.IsEnabled = _check.IsEnabled = true;
        }
    }

    private void OnEvent(string name, JsonNode? d)
    {
        if (name != "updates.download") return;
        Dispatcher.Invoke(() =>
        {
            if (d?["error"] is { } err)
            {
                _status.Text = "Download failed: " + err;
                _bar.Visibility = Visibility.Collapsed;
                _download.IsEnabled = _check.IsEnabled = true;
            }
            else if (d?["finished"]?.GetValue<bool>() == true)
            {
                _bar.Value = 1;
                _status.Text = "Downloaded and checked (SHA-256 matches). Ready to install.";
                _download.Visibility = Visibility.Collapsed;
                _install.Visibility = Visibility.Visible;
                _check.IsEnabled = true;
            }
            else
            {
                double done = d?["done"]?.GetValue<double>() ?? 0, total = d?["total"]?.GetValue<double>() ?? 1;
                _bar.Value = total > 0 ? done / total : 0;
                _status.Text = $"Downloading… {Ui.Bytes(done)} of {Ui.Bytes(total)}";
            }
        });
    }

    private async Task Install()
    {
        if (MessageBox.Show(Window.GetWindow(this)!, "JARVIS will close and the installer will start. Your data stays as it is.\n\nInstall now?",
                "J.A.R.V.I.S. update", MessageBoxButton.YesNo, MessageBoxImage.Question) != MessageBoxResult.Yes) return;
        try
        {
            await App.Engine.Call("updates.install");
            Shell.Exit();
        }
        catch (EngineException ex) { _status.Text = "Couldn't start the installer: " + ex.Message; }
    }
}
