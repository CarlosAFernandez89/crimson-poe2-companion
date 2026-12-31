@echo off
title Copy the campaign log
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0campaign-log.ps1" %*
echo.
pause
