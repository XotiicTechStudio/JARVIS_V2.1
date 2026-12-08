@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo JARVIS is not installed yet. Run install.bat first.
  exit /b 1
)
".venv\Scripts\python.exe" -m jarvis.app %*
if errorlevel 1 (
  echo.
  echo JARVIS exited with an error. See the message above and the logs folder.
  pause
)
endlocal
