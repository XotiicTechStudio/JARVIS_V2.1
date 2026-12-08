@echo off
setlocal
cd /d "%~dp0"
echo === JARVIS installer ===

rem 1. Python 3.11
set "PY="
where py >nul 2>nul && py -3.11 --version >nul 2>nul && set "PY=py -3.11"
if not defined PY (
  if exist "%LOCALAPPDATA%\Programs\Python\Python311\python.exe" set "PY=%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
)
if not defined PY (
  echo [X] Python 3.11 not found. Install it from https://www.python.org/downloads/ and tick "Add python.exe to PATH".
  exit /b 1
)
echo [OK] Python: & %PY% --version

rem 2. Ollama (optional for install, needed for chat)
set "OLLAMA="
where ollama >nul 2>nul && set "OLLAMA=ollama"
if not defined OLLAMA if exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" set "OLLAMA=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
if defined OLLAMA (
  echo [OK] Ollama found. Installed models:
  "%OLLAMA%" list
) else (
  echo [!] Ollama not found. Chat needs it: https://ollama.com/download
)

rem 3. Virtual environment + dependencies
if not exist ".venv\Scripts\python.exe" (
  echo Creating virtual environment...
  %PY% -m venv .venv || exit /b 1
)
".venv\Scripts\python.exe" -m pip install --upgrade pip || exit /b 1
".venv\Scripts\python.exe" -m pip install -e ".[dev]" || exit /b 1

rem 4. Folders and config template
for %%D in (data logs reports) do if not exist "%%D" mkdir "%%D"
if not exist ".env" copy ".env.example" ".env" >nul && echo Created .env from .env.example

rem 5. Verify
".venv\Scripts\python.exe" -c "import PySide6, qasync, pyqtgraph; print('[OK] UI libraries import')" || exit /b 1
echo.
echo Done. Start JARVIS with run.bat
endlocal
