@echo off
title Astra Agent - Setup
chcp 65001 >nul
echo ============================================================
echo    Astra Agent - one-time setup (Windows)
echo ============================================================
echo.

REM ---- Step 1: check Python ----
where python >nul 2>nul
if %errorlevel% neq 0 (
    echo [X] Python is not installed.
    echo     1. Open https://www.python.org/downloads/
    echo     2. Click "Download Python 3.12" and run the installer
    echo     3. IMPORTANT: tick the checkbox "Add python.exe to PATH"
    echo     4. After it finishes, run this setup.bat again.
    echo.
    pause
    exit /b 1
)
echo [OK] Python found:
python --version

REM ---- Step 2: install Python packages ----
echo.
echo [..] Installing Python packages (fastapi, httpx, search tools)...
python -m pip install --upgrade pip >nul 2>nul
python -m pip install -r requirements.txt
if %errorlevel% neq 0 (
    echo [X] Package install failed. Check your internet connection and retry.
    pause
    exit /b 1
)
echo [OK] Packages installed.

REM ---- Step 3: check Ollama ----
where ollama >nul 2>nul
if %errorlevel% neq 0 (
    echo.
    echo [..] Ollama is not installed - it runs the local AI models.
    echo      Trying to install it automatically with winget...
    winget install Ollama.Ollama --accept-source-agreements --accept-package-agreements
    if %errorlevel% neq 0 (
        echo      Automatic install failed. Download it manually:
        echo      https://ollama.com/download  - Windows installer
        echo      After installing, open the Ollama app once, then re-run setup.bat.
        pause
        exit /b 1
    )
)
echo [OK] Ollama found.

REM ---- Step 4: download models (fits in ~9 GB of your 20 GB budget) ----
echo.
echo [..] Downloading AI models. This is the big step - it may take
echo      15-45 minutes depending on your internet speed. One time only.
echo.
python scripts\setup_models.py
if %errorlevel% neq 0 (
    echo [X] Model setup had a problem. Fix the message above and re-run setup.bat.
    pause
    exit /b 1
)

echo.
echo ============================================================
echo    SETUP COMPLETE!
echo    Next time, just double-click  start.bat  to use Astra.
echo ============================================================
pause
