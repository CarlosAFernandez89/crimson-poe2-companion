@echo off
title Item filter in the Ritual window
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0ritual-filter.ps1" %*
echo.
pause
