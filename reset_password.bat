@echo off
title Astra Agent - Password reset
echo.
echo  ============================================================
echo    Astra Agent - forgot your password? No problem!
echo  ============================================================
echo.
echo  This tool lets you set a new password for your account.
echo  (Your chats and memories are kept safe.)
echo.
python scripts\reset_password.py
echo.
echo  --------------------------------------
echo  After the reset: close the Astra window, run start.bat
echo  again, and log in with your NEW password.
echo.
pause
