@echo off
title Star Citizen AI Co-Pilot
echo ========================================
echo   Star Citizen AI Co-Pilot Launcher
echo ========================================
echo.

REM Change to the folder where this bat file lives
cd /d "%~dp0"

REM Check for Python
python --version >nul 2>&1
if errorlevel 1 (
    echo Python not found. Please install Python 3.10+ and add it to PATH.
    pause
    exit /b 1
)

echo Starting background service and overlay...
start "SC AI Overlay" python sc_ai_overlay.py
timeout /t 2 /nobreak >nul
start "SC AI Tailer" python sc_ai_ws_integration.py --tail

echo.
echo Overlay should be at http://localhost:5001
echo.
echo Starting All-in-One mode...
python sc_ai_all_in_one.py

echo.
echo Co-pilot closed.
pause
