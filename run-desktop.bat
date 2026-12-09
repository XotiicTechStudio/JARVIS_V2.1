@echo off
rem Starts the new JARVIS desktop app (WPF). Builds it first if needed.
cd /d "%~dp0"
set EXE=desktop\Jarvis.Desktop\bin\Release\net8.0-windows\JARVIS.exe
if not exist "%EXE%" (
  echo Building the JARVIS desktop app...
  dotnet build desktop\Jarvis.Desktop -c Release -nologo -v q || (echo Build failed. Is the .NET 8 SDK installed? & pause & exit /b 1)
)
start "" "%EXE%"
