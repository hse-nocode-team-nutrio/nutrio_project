@echo off
setlocal
cd /d "%~dp0"
set "PYTHON=.venv\Scripts\python.exe"
if not exist "%PYTHON%" set "PYTHON=python"
"%PYTHON%" setup_openrouter.py
if errorlevel 1 (
    pause
    exit /b 1
)
"%PYTHON%" start.py --port 7100
pause
