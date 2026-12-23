@echo off
cd /d "%~dp0"
python -c "import sys;sys.exit(sys.version_info < (3,11))" >nul 2>&1
if errorlevel 1 (
  py -3.11 studio.py
) else (
  python studio.py
)
if errorlevel 1 pause
