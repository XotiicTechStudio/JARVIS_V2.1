# Draws the JARVIS arc-reactor icon (transparent background) and writes jarvis.ico with
# 256/128/64/48/32/24/16 px images (PNG inside the .ico). Run: powershell -File packaging\make_icon.ps1
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Drawing
$out = Join-Path $PSScriptRoot "jarvis.ico"
$preview = Join-Path $PSScriptRoot "jarvis-icon.png"

function New-Reactor([int]$S) {
    $bmp = New-Object System.Drawing.Bitmap($S, $S, [System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.SmoothingMode = "AntiAlias"; $g.Clear([System.Drawing.Color]::Transparent)
    $c = $S / 2.0
    $red = [System.Drawing.Color]::FromArgb(255, 255, 40, 60)
    $deep = [System.Drawing.Color]::FromArgb(255, 150, 10, 30)
    $hot = [System.Drawing.Color]::FromArgb(255, 255, 215, 220)

    # soft outer glow (fades to fully transparent at the edge)
    $glow = New-Object System.Drawing.Drawing2D.GraphicsPath
    $glow.AddEllipse([float]0, [float]0, [float]$S, [float]$S)
    $gb = New-Object System.Drawing.Drawing2D.PathGradientBrush($glow)
    $gb.CenterColor = [System.Drawing.Color]::FromArgb(110, 255, 30, 50)
    $gb.SurroundColors = @([System.Drawing.Color]::FromArgb(0, 255, 30, 50))
    $g.FillEllipse($gb, 0, 0, $S, $S)

    function Ring([double]$r, [double]$w, $col) {
        $p = New-Object System.Drawing.Pen($col, [float]([Math]::Max(1, $w)))
        $g.DrawEllipse($p, [float]($c - $r), [float]($c - $r), [float](2 * $r), [float](2 * $r))
        $p.Dispose()
    }
    Ring ($S * 0.44) ($S * 0.035) $red                     # outer ring
    # segmented ring: 10 blocks
    $r1 = $S * 0.27; $r2 = $S * 0.38
    $segBrush = New-Object System.Drawing.SolidBrush($red)
    for ($i = 0; $i -lt 10; $i++) {
        $a0 = ($i * 36 + 5) * [Math]::PI / 180; $a1 = ($i * 36 + 31) * [Math]::PI / 180
        $pts = @(
            (New-Object System.Drawing.PointF([float]($c + $r1 * [Math]::Cos($a0)), [float]($c + $r1 * [Math]::Sin($a0)))),
            (New-Object System.Drawing.PointF([float]($c + $r2 * [Math]::Cos($a0)), [float]($c + $r2 * [Math]::Sin($a0)))),
            (New-Object System.Drawing.PointF([float]($c + $r2 * [Math]::Cos($a1)), [float]($c + $r2 * [Math]::Sin($a1)))),
            (New-Object System.Drawing.PointF([float]($c + $r1 * [Math]::Cos($a1)), [float]($c + $r1 * [Math]::Sin($a1)))))
        $g.FillPolygon($segBrush, $pts)
    }
    Ring ($S * 0.235) ($S * 0.02) $deep                    # inner ring
    # glowing core
    $core = New-Object System.Drawing.Drawing2D.GraphicsPath
    $cr = $S * 0.19
    $core.AddEllipse([float]($c - $cr), [float]($c - $cr), [float](2 * $cr), [float](2 * $cr))
    $cb = New-Object System.Drawing.Drawing2D.PathGradientBrush($core)
    $cb.CenterColor = $hot
    $cb.SurroundColors = @($red)
    $g.FillEllipse($cb, [float]($c - $cr), [float]($c - $cr), [float](2 * $cr), [float](2 * $cr))
    $g.Dispose()
    return $bmp
}

$sizes = 256, 128, 64, 48, 32, 24, 16
$pngs = foreach ($s in $sizes) {
    # draw big and scale down, so small sizes stay smooth
    $big = New-Reactor 512
    $bmp = New-Object System.Drawing.Bitmap($s, $s, [System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.InterpolationMode = "HighQualityBicubic"; $g.Clear([System.Drawing.Color]::Transparent)
    $g.DrawImage($big, 0, 0, $s, $s); $g.Dispose(); $big.Dispose()
    if ($s -eq 256) { $bmp.Save($preview, [System.Drawing.Imaging.ImageFormat]::Png) }
    $ms = New-Object System.IO.MemoryStream
    $bmp.Save($ms, [System.Drawing.Imaging.ImageFormat]::Png); $bmp.Dispose()
    , $ms.ToArray()
}

# .ico: header, one directory entry per image, then the PNG data
$fs = [System.IO.File]::Create($out)
$w = New-Object System.IO.BinaryWriter($fs)
$w.Write([uint16]0); $w.Write([uint16]1); $w.Write([uint16]$sizes.Count)
$offset = 6 + 16 * $sizes.Count
for ($i = 0; $i -lt $sizes.Count; $i++) {
    $s = $sizes[$i]; $d = if ($s -ge 256) { 0 } else { $s }
    $w.Write([byte]$d); $w.Write([byte]$d); $w.Write([byte]0); $w.Write([byte]0)
    $w.Write([uint16]1); $w.Write([uint16]32)
    $w.Write([uint32]$pngs[$i].Length); $w.Write([uint32]$offset)
    $offset += $pngs[$i].Length
}
foreach ($p in $pngs) { $w.Write($p) }
$w.Close()
"wrote $out ($((Get-Item $out).Length) bytes)"
