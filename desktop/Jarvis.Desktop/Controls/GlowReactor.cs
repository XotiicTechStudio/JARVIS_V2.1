using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Effects;

namespace Jarvis.Desktop.Controls;

/// <summary>Reactor with bloom: a blurred copy behind the sharp one, like a real light source.</summary>
public sealed class GlowReactor : Grid
{
    public Reactor Bloom { get; } = new() { Effect = new BlurEffect { Radius = 22, RenderingBias = RenderingBias.Performance }, Opacity = 0.95 };
    public Reactor Core { get; } = new();

    public GlowReactor()
    {
        Children.Add(Bloom);
        Children.Add(Core);
        IsHitTestVisible = false;
    }

    public double Speed { set { Bloom.Speed = value; Core.Speed = value; } }
    public Color Color { set { Bloom.Color = value; Core.Color = value; } }
    public double Progress { set { Bloom.Progress = value; Core.Progress = value; } }
    public double Power { set { Bloom.Power = value; Core.Power = value; } }
    public double Level { set { Bloom.Level = value; Core.Level = value; } }
    public double Think { set { Bloom.Think = value; Core.Think = value; } }
    public double Wave { set { Bloom.Wave = value; Core.Wave = value; } }
    public bool Sparks { set { Bloom.Sparks = value; Core.Sparks = value; } }
}
