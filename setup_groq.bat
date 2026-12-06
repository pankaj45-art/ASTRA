@echo off
title Astra Agent - Free GPT-4-class brain (Groq)
chcp 65001 >nul
echo ============================================================
echo    GPT-4-CLASS BRAIN FOR FREE - Groq setup
echo ============================================================
echo.
echo   1. Open  https://console.groq.com  and sign up (free, no card)
echo   2. Click "API Keys" then "Create API Key" and copy it
echo      (it starts with  gsk_)
echo.
set /p GROQKEY=Paste your Groq API key here and press Enter: 
if "%GROQKEY%"=="" (
    echo.
    echo [X] No key entered - run setup_groq.bat again when you have one.
    pause
    exit /b 1
)
setx ASTRA_GROQ_API_KEY "%GROQKEY%" >nul
echo [OK] Key saved!

rem Turn ON the CPU fast lane: EVERY question goes to the cloud brain
rem so answers come in 1-2 seconds even without a GPU.
python -c "import json; p='config.json'; c=json.load(open(p)); c.setdefault('cloud',{})['auto_use_all']=True; json.dump(c, open(p,'w'), indent=2); print('[OK] Fast lane ON: all questions will use the cloud brain')"

echo.
echo  Verifying your key with a real question to the cloud brain...
set ASTRA_GROQ_API_KEY=%GROQKEY%
python scripts\check_cloud.py

echo.
echo    Done! Close the Astra black window, double-click start.bat again,
echo    and ask anything - answers now come in 1-2 seconds.
echo    (You can re-check the cloud brain anytime with check_cloud.bat)
echo.
pause
