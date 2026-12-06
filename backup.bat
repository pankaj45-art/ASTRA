@echo off
title Astra Agent - Backup
echo Backing up Astra (chats, memories, files, task reports)...
python scripts\backup.py
echo.
echo Tip: schedule this daily with Windows Task Scheduler
echo       (run: python scripts\backup.py  in the astra-agent folder)
pause
