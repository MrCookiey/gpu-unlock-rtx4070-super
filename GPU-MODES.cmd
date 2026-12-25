@echo off
setlocal
title RTX 4070 SUPER - Gaming / AI Mode
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0gpu_modes.ps1"
echo.
pause
