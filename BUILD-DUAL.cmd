@echo off
setlocal
cd /d "%~dp0"
echo GPU Unlock -- DUAL MONITOR BUILD ONLY -- no installation or reboot
where py >nul 2>&1
if not errorlevel 1 (
  py -3 "%~dp0dual_build.py"
  goto finish
)
where python >nul 2>&1
if not errorlevel 1 (
  python "%~dp0dual_build.py"
  goto finish
)
echo Python 3.11 or newer is required. Install Python from python.org, then retry.
exit /b 1
:finish
set "RESULT=%ERRORLEVEL%"
echo.
pause
exit /b %RESULT%
