@echo off
title NovaMetrics Defense Demo - Stopping...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0stop_demo.ps1"
echo.
pause
