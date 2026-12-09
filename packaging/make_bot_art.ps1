# Discord bot art: avatar 512x512 and profile banner 680x240 (PNG) in docs/release/bot-art.
# Run: powershell -File packaging\make_bot_art.ps1
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Drawing
$dir = Join-Path (Split-Path $PSScriptRoot -Parent) "docs/release/bot-art"
New-Item -ItemType Directory -Force $dir | Out-Null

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


function Fill-Back($g, [int]$W, [int]$H) {
    $rect = New-Object System.Drawing.Rectangle(0, 0, $W, $H)
    $lb = New-Object System.Drawing.Drawing2D.LinearGradientBrush($rect,
        [System.Drawing.Color]::FromArgb(255, 32, 4, 10), [System.Drawing.Color]::FromArgb(255, 8, 2, 4), [float]35)
    $g.FillRectangle($lb, $rect)
    # faint HUD grid
    $pen = New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(28, 255, 40, 60), [float]1)
    for ($x = 0; $x -lt $W; $x += 24) { $g.DrawLine($pen, $x, 0, $x, $H) }
    for ($y = 0; $y -lt $H; $y += 24) { $g.DrawLine($pen, 0, $y, $W, $y) }
}

# avatar
$A = 512
$av = New-Object System.Drawing.Bitmap($A, $A)
$g = [System.Drawing.Graphics]::FromImage($av); $g.SmoothingMode = "AntiAlias"; $g.InterpolationMode = "HighQualityBicubic"
Fill-Back $g $A $A
$r = New-Reactor 512
$g.DrawImage($r, 46, 46, 420, 420); $g.Dispose()
$av.Save((Join-Path $dir "bot-avatar.png"), [System.Drawing.Imaging.ImageFormat]::Png)

# banner
$W = 680; $H = 240
$bn = New-Object System.Drawing.Bitmap($W, $H)
$g = [System.Drawing.Graphics]::FromImage($bn); $g.SmoothingMode = "AntiAlias"; $g.InterpolationMode = "HighQualityBicubic"
$g.TextRenderingHint = "AntiAliasGridFit"
Fill-Back $g $W $H
$g.DrawImage($r, 455, -10, 260, 260)
$title = New-Object System.Drawing.Font("Segoe UI", [float]40, [System.Drawing.FontStyle]::Bold, [System.Drawing.GraphicsUnit]::Pixel)
$sub = New-Object System.Drawing.Font("Segoe UI", [float]17, [System.Drawing.FontStyle]::Regular, [System.Drawing.GraphicsUnit]::Pixel)
$small = New-Object System.Drawing.Font("Segoe UI", [float]14, [System.Drawing.FontStyle]::Regular, [System.Drawing.GraphicsUnit]::Pixel)
$glow = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(90, 255, 30, 50))
foreach ($o in @(@(-2,0),@(2,0),@(0,-2),@(0,2))) { $g.DrawString("J.A.R.V.I.S.", $title, $glow, [float](36 + $o[0]), [float](62 + $o[1])) }
$g.DrawString("J.A.R.V.I.S.", $title, [System.Drawing.Brushes]::White, [float]36, [float]62)
$g.DrawString("Your AI in the call. Just say ""Jarvis"".", $sub, (New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(255, 255, 120, 135))), [float]40, [float]118)
$line = New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(200, 255, 40, 60), [float]2)
$g.DrawLine($line, 40, 152, 330, 152)
$g.DrawString("XotiicTech  ·  xotiictech.net", $small, (New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(200, 230, 200, 205))), [float]40, [float]162)
$g.Dispose()
$bn.Save((Join-Path $dir "bot-banner.png"), [System.Drawing.Imaging.ImageFormat]::Png)
"saved to $dir"
