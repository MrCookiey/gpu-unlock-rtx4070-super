@echo off
setlocal
title RTX 4070 SUPER - Launcher Checks
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0gpu_modes.ps1" -CheckOnly
echo.
pause
