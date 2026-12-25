@echo off
setlocal
cd /d "%~dp0"
set "PYTHON=.venv\Scripts\python.exe"
if not exist "%PYTHON%" set "PYTHON=python"
"%PYTHON%" setup_openrouter.py --change
if errorlevel 1 (
    pause
    exit /b 1
)
"%PYTHON%" validate_openrouter.py
if errorlevel 1 (
    echo.
    echo OpenRouter rejected the key or model. Check the message above, then try again.
    pause
    exit /b 1
)
"%PYTHON%" start.py --port 7100
pause
