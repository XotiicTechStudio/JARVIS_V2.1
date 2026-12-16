using System.IO;
using System.Windows;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using Jarvis.Desktop.Controls;
using Jarvis.Desktop.Views;
using Forms = System.Windows.Forms;

namespace Jarvis.Desktop.Services;

/// <summary>
/// The always-there way back: a reactor icon next to the clock. Click it to bring the reactor
/// back; right-click for modules and Exit. Also writes data\jarvis.ico for shortcuts.
/// </summary>
public sealed class Tray : IDisposable
{
    private readonly Forms.NotifyIcon _icon;
    private readonly System.Drawing.Icon _image;

    public Tray()
    {
        _image = MakeIcon(64);
        SaveIconFile();
        _icon = new Forms.NotifyIcon { Icon = _image, Text = Brand.Say("J.A.R.V.I.S. (click to show the reactor)"), Visible = true };
        _icon.MouseClick += (_, e) =>
        {
            if (e.Button == Forms.MouseButtons.Left) Application.Current.Dispatcher.Invoke(Shell.ShowReactor);
        };
        var menu = new Forms.ContextMenuStrip();
        void Add(string text, Action a) => menu.Items.Add(Brand.Say(text), null, (_, _) => Application.Current.Dispatcher.Invoke(a));
        Add("Show JARVIS reactor", Shell.ShowReactor);
        Add("Show floating orb", () => Shell.SetOrb(true));
        Add("Call JARVIS back to this PC", () => _ = Views.Transfer.Recall());
        Add("Show modules", () => { Shell.ShowReactor(); Shell.Dock?.SetRing(true); });
        Add("Chat", () => Shell.Open("chat"));
        Add("Assistant", () => Shell.Open("assistant"));
        Add("Settings", () => Shell.Open("settings"));
        Add("Customize assistant", Views.PersonaPanel.Open);
        Add("Mute / unmute my mic", () => _ = Views.DockWindow.ToggleMute());
        Add("Mute / unmute his voice on this PC", () => _ = Quiet("voice.speaker_mute"));
        Add("Mute / unmute him in Discord", () => _ = Quiet("discord.mute"));
        Add("Open web command center", Shell.OpenWeb);
        Add("Use JARVIS as one web app", () => Shell.SetAppStyle("web"));
        Add("Use the hologram", () => Shell.SetAppStyle("hologram"));
        Add("Use just the orb", () => Shell.SetAppStyle("orb"));
        Add("Switch reactor / talking face", () => { Shell.ShowReactor(); Shell.Dock?.ToggleFace(); });
        menu.Items.Add(new Forms.ToolStripSeparator());
        Add("Exit JARVIS", Shell.Exit);
        _icon.ContextMenuStrip = menu;
    }

    public void Notify(string title, string text) => _icon.ShowBalloonTip(3000, title, text, Forms.ToolTipIcon.None);

    /// <summary>Renders the reactor into a Windows icon.</summary>
    private static async Task Quiet(string method)
    {
        try { await App.Engine.Call(method); }
        catch (EngineException) { }
    }

    private static System.Drawing.Icon MakeIcon(int size)
    {
        // the app's own icon (the XotiicTech X, built into JARVIS.exe); the reactor if missing
        var exe = Environment.ProcessPath;
        if (exe is not null)
        {
            try
            {
                using var own = System.Drawing.Icon.ExtractAssociatedIcon(exe);
                if (own is not null) return new System.Drawing.Icon(own, size, size);
            }
            catch (Exception ex) when (ex is ArgumentException or IOException) { App.Log("icon: " + ex.Message); }
        }
        var png = RenderPng(size);
        using var ms = new MemoryStream(png);
        using var bmp = new System.Drawing.Bitmap(ms);
        return System.Drawing.Icon.FromHandle(bmp.GetHicon());
    }

    private static byte[] RenderPng(int size)
    {
        var r = new Reactor { Width = size, Height = size, Speed = 0, Power = 1 };
        r.Measure(new Size(size, size));
        r.Arrange(new Rect(0, 0, size, size));
        var bmp = new RenderTargetBitmap(size, size, 96, 96, PixelFormats.Pbgra32);
        bmp.Render(r);
        var enc = new PngBitmapEncoder();
        enc.Frames.Add(BitmapFrame.Create(bmp));
        using var ms = new MemoryStream();
        enc.Save(ms);
        return ms.ToArray();
    }

    /// <summary>A real multi-size .ico (PNG entries) in data\, for the desktop shortcut.</summary>
    private static void SaveIconFile()
    {
        try
        {
            var path = Path.Combine(App.Home, "data", "jarvis.ico");
            var exe = Environment.ProcessPath;
            if (exe is not null && File.Exists(exe))   // same icon as JARVIS.exe
            {
                using var own = System.Drawing.Icon.ExtractAssociatedIcon(exe);
                if (own is not null)
                {
                    using var fs = File.Create(path);
                    own.Save(fs);
                    return;
                }
            }
            if (File.Exists(path)) return;
            var sizes = new[] { 16, 32, 48, 256 };
            var images = sizes.Select(RenderPng).ToArray();
            using var f = new BinaryWriter(File.Create(path));
            f.Write((short)0); f.Write((short)1); f.Write((short)sizes.Length);
            int offset = 6 + 16 * sizes.Length;
            for (int i = 0; i < sizes.Length; i++)
            {
                f.Write((byte)(sizes[i] >= 256 ? 0 : sizes[i])); f.Write((byte)(sizes[i] >= 256 ? 0 : sizes[i]));
                f.Write((byte)0); f.Write((byte)0); f.Write((short)1); f.Write((short)32);
                f.Write(images[i].Length); f.Write(offset);
                offset += images[i].Length;
            }
            foreach (var img in images) f.Write(img);
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException) { App.Log("icon: " + ex.Message); }
    }

    public void Dispose()
    {
        _icon.Visible = false;
        _icon.Dispose();
        _image.Dispose();
    }
}
