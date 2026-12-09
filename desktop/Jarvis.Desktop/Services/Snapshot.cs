using System.IO;
using System.Windows;
using System.Windows.Media;
using System.Windows.Media.Imaging;

namespace Jarvis.Desktop.Services;

/// <summary>
/// Developer screenshots of JARVIS's own windows only (never the screen): renders a window's
/// content off-screen to a PNG. Used with: JARVIS.exe --snapshot &lt;folder&gt;.
/// </summary>
public static class Snapshot
{
    public static string? Folder { get; set; }

    public static void Save(FrameworkElement root, double width, double height, string name)
    {
        if (Folder is null) return;
        root.Measure(new Size(width, height));
        root.Arrange(new Rect(0, 0, width, height));
        root.UpdateLayout();
        var bmp = new RenderTargetBitmap((int)width, (int)height, 96, 96, PixelFormats.Pbgra32);
        var bg = new DrawingVisual();
        using (var dc = bg.RenderOpen()) dc.DrawRectangle(new SolidColorBrush(Color.FromRgb(0x24, 0x2C, 0x38)), null, new Rect(0, 0, width, height));
        bmp.Render(bg); // neutral grey behind see-through windows
        bmp.Render(root);
        var enc = new PngBitmapEncoder();
        enc.Frames.Add(BitmapFrame.Create(bmp));
        Directory.CreateDirectory(Folder);
        using var f = File.Create(Path.Combine(Folder, name + ".png"));
        enc.Save(f);
    }
}
