@echo off
title Astra Agent - Telegram bridge
echo ============================================================
echo    Astra Telegram bridge - chat with Astra from your phone
echo ============================================================
echo.
echo  Setup (once):
echo    1. In Telegram, message @BotFather, send /newbot, copy the token
echo    2. Run: setx TELEGRAM_BOT_TOKEN "your-token-here"
echo       and:  setx ASTRA_TELEGRAM_USERNAME "your-astra-username"
echo       and:  setx ASTRA_TELEGRAM_PASSWORD "your-astra-password"
echo    3. Close this window, reopen it, run this file again.
echo.
python scripts\telegram_bridge.py
pause
