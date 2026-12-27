@echo off
setlocal
cd /d "%~dp0"
title Planova - Local Server
echo Starting Planova on http://127.0.0.1:5000/
echo Startup and request log: %CD%\planova-startup.log
echo Keep this window open while using Planova.
echo.
if not exist "venv\Scripts\python.exe" (
    echo Python virtual environment is missing. > planova-startup.log
    type planova-startup.log
    pause
    exit /b 1
)
"venv\Scripts\python.exe" -u -m backend.launch > planova-startup.log 2>&1
set "RESULT=%ERRORLEVEL%"
type planova-startup.log
echo.
echo Planova stopped with exit code %RESULT%.
pause
exit /b %RESULT%
