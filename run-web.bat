@echo off
rem J.A.R.V.I.S. web command center: opens in your browser (only on this PC, 127.0.0.1)
cd /d "%~dp0"
".venv\Scripts\python.exe" -m jarvis.web --browser
