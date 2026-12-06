@echo off
title Astra Agent - WhatsApp bridge
echo ============================================================
echo    Astra WhatsApp bridge - chat with Astra on WhatsApp
echo ============================================================
echo.
echo  Setup (once - full guide in INTEGRATIONS.md):
echo    1. developers.facebook.com - create app + WhatsApp product
echo    2. setx WHATSAPP_TOKEN "your-token"
echo       setx WHATSAPP_PHONE_NUMBER_ID "your-number-id"
echo       setx WHATSAPP_VERIFY_TOKEN "any-secret-you-choose"
echo       setx ASTRA_WHATSAPP_ASTRA_USER "your-astra-username"
echo       setx ASTRA_WHATSAPP_ASTRA_PASSWORD "your-astra-password"
echo    3. In another window run:
echo       cloudflared tunnel --url http://127.0.0.1:8081
echo    4. In the Meta app, set Callback URL to the cloudflared URL + /webhook
echo.
python scripts\whatsapp_bridge.py
pause
