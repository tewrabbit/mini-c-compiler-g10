@echo off
cd /d "%~dp0.."
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -X utf8 demo/server.py
) else (
  python -X utf8 demo/server.py
)
if errorlevel 1 pause
