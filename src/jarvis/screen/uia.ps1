# Lists the controls of one window (the one in front, or a handle) through Windows UI Automation:
# name, control type and its rectangle in physical screen pixels. JSON on stdout. Read-only.
param([long]$Handle = 0, [int]$Max = 400)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
Add-Type @'
using System; using System.Runtime.InteropServices;
public static class JW {
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] public static extern bool SetProcessDpiAwarenessContext(IntPtr v);
}
'@
[void][JW]::SetProcessDpiAwarenessContext([IntPtr]-4)   # per-monitor v2: real pixels
if ($Handle -eq 0) { $Handle = [JW]::GetForegroundWindow().ToInt64() }
$root = [System.Windows.Automation.AutomationElement]::FromHandle([IntPtr]$Handle)
$out = New-Object System.Collections.Generic.List[object]
$walker = [System.Windows.Automation.TreeWalker]::ControlViewWalker
$stack = New-Object System.Collections.Generic.Stack[object]
$stack.Push($root)
while ($stack.Count -gt 0 -and $out.Count -lt $Max) {
  $e = $stack.Pop()
  try {
    $c = $e.Current
    $r = $c.BoundingRectangle
    if (-not $r.IsEmpty -and $r.Width -gt 1 -and $r.Height -gt 1 -and -not $c.IsOffscreen) {
      $kind = ($c.ControlType.ProgrammaticName -replace 'ControlType\.', '')
      $out.Add(@{ n = $c.Name; t = $kind; a = $c.AutomationId;
                  r = @([int]$r.X, [int]$r.Y, [int]$r.Width, [int]$r.Height) })
    }
    $kids = New-Object System.Collections.Generic.List[object]
    $k = $walker.GetFirstChild($e)
    while ($k -ne $null) { $kids.Add($k); $k = $walker.GetNextSibling($k) }
    for ($i = $kids.Count - 1; $i -ge 0; $i--) { $stack.Push($kids[$i]) }
  } catch { }
}
$title = $root.Current.Name
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
[Console]::Out.Write((@{ title = $title; controls = $out } | ConvertTo-Json -Depth 4 -Compress))
