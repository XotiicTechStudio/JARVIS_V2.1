using System;
using System.Runtime.InteropServices;
using System.Windows.Interop;

namespace Jarvis.Desktop.Services;

/// <summary>System-wide shortcuts (work from any app), like Roamies':
/// Ctrl+Alt+Space talk to JARVIS (or stop him while he speaks); Ctrl+Alt+J a type box at the
/// cursor. A shortcut another app already owns is skipped, never forced.</summary>
public sealed class Hotkeys : IDisposable
{
    private const int WM_HOTKEY = 0x0312;
    private const uint MOD_ALT = 0x1, MOD_CONTROL = 0x2, MOD_NOREPEAT = 0x4000;
    private const uint VK_SPACE = 0x20, VK_J = 0x4A;
    public const int Talk = 1, Type = 2;
    private readonly HwndSource _src;
    private readonly Action<int> _on;
    public bool TalkOk { get; }
    public bool TypeOk { get; }

    public Hotkeys(Action<int> on)
    {
        _on = on;
        _src = new HwndSource(new HwndSourceParameters("JARVIS hotkeys") { Width = 0, Height = 0,
            WindowStyle = 0, ParentWindow = new IntPtr(-3) });   // message-only window
        _src.AddHook(Hook);
        TalkOk = RegisterHotKey(_src.Handle, Talk, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, VK_SPACE);
        TypeOk = RegisterHotKey(_src.Handle, Type, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, VK_J);
    }

    private IntPtr Hook(IntPtr h, int msg, IntPtr w, IntPtr l, ref bool handled)
    {
        if (msg == WM_HOTKEY) { handled = true; _on(w.ToInt32()); }
        return IntPtr.Zero;
    }

    public void Dispose()
    {
        UnregisterHotKey(_src.Handle, Talk);
        UnregisterHotKey(_src.Handle, Type);
        _src.Dispose();
    }

    [DllImport("user32.dll")] private static extern bool RegisterHotKey(IntPtr h, int id, uint mods, uint vk);
    [DllImport("user32.dll")] private static extern bool UnregisterHotKey(IntPtr h, int id);
}
