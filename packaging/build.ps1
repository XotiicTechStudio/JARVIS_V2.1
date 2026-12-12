# Builds JARVIS-Setup-<version>.exe and SHA256SUMS.txt in D:\JARVIS Build\release.
# Run from the project folder:  powershell -ExecutionPolicy Bypass -File packaging\build.ps1
# Only program files go in; data\, logs\, .env and models never do (checked at the end).
# -Test builds a test installer in D:\JARVIS Build\test (JARVIS-Setup-<version>-test.exe), so a
# real release in D:\JARVIS Build\release is never overwritten.
param([switch]$Test)
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
$out = if ($Test) { "D:\JARVIS Build\test" } else { "D:\JARVIS Build" }
$stage = "$out\stage"
$version = ([xml](Get-Content "$root\desktop\Jarvis.Desktop\Jarvis.Desktop.csproj")).Project.PropertyGroup.Version | Where-Object { $_ } | Select-Object -First 1
$iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "C:\Program Files (x86)\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "Inno Setup 6 is not installed" }
Write-Host "== JARVIS $version =="

Write-Host "1/4 engine (PyInstaller)"
Push-Location "$root\packaging"
& "$root\.venv\Scripts\python.exe" -m PyInstaller jarvis-engine.spec --noconfirm --log-level WARN --distpath "$out\dist" --workpath "$out\work"
if ($LASTEXITCODE) { throw "engine build failed" }
Pop-Location

Write-Host "2/4 app (self-contained .NET)"
if (Test-Path $stage) { Remove-Item $stage -Recurse -Force }
dotnet publish "$root\desktop\Jarvis.Desktop" -c Release -r win-x64 --self-contained true -nologo -v q -o $stage
if ($LASTEXITCODE) { throw "app build failed" }
Remove-Item "$stage\*.pdb" -ErrorAction SilentlyContinue

Write-Host "3/4 staging"
Copy-Item "$out\dist\jarvis-engine" "$stage\engine" -Recurse
New-Item -ItemType Directory -Force "$stage\assets" | Out-Null
Copy-Item "$root\src\jarvis\assets\sounds" "$stage\assets\sounds" -Recurse
$bad = Get-ChildItem $stage -Recurse -File | Where-Object { $_.Name -in @(".env", "jarvis.db", "ui.json") -or $_.Extension -in @(".db", ".onnx.json") -and $_.FullName -notmatch "\engine\_internal\\" }
if ($bad) { throw "user data found in the package: $($bad.FullName -join ', ')" }

Write-Host "4/4 installer (Inno Setup)"
$name = if ($Test) { "JARVIS-Setup-$version-test" } else { "JARVIS-Setup-$version" }
& $iscc "/DAppVersion=$version" "/DStage=$stage" "/O$out\release" "/F$name" /Q "$root\packaging\jarvis.iss"
if ($LASTEXITCODE) { throw "installer build failed" }
$setup = "$out\release\$name.exe"
$hash = (Get-FileHash $setup -Algorithm SHA256).Hash.ToLower()
"$hash  $name.exe" | Set-Content "$out\release\SHA256SUMS.txt" -Encoding ascii
$size = [math]::Round((Get-Item $setup).Length / 1MB)
Write-Host "Done: $setup ($size MB)"
Write-Host "SHA-256: $hash"
