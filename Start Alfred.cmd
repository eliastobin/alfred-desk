@echo off
rem Opens Alfred in its own window (no console). Logs: %USERPROFILE%\.openjarvis\desktop.log
cd /d "%~dp0"
start "" ".venv\Scripts\pythonw.exe" -m ultron.ultron_desktop --open
