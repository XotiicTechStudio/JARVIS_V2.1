@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo JARVIS is not installed yet. Run install.bat first.
  exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" -m xprint %*
endlocal
