using System.Windows.Controls;

namespace Jarvis.Desktop.Views;

/// <summary>Honest stand-in for a page that has not been rebuilt in the new UI yet.</summary>
public partial class PlaceholderView : UserControl
{
    public PlaceholderView(string title)
    {
        InitializeComponent();
        TitleText.Text = title;
        Note.Text = $"{title} is being rebuilt in the new interface. Until then it works in the classic app (run.bat).";
    }
}
