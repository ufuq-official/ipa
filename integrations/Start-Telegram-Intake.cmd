@echo off
setlocal
cd /d "%~dp0"
title Ufuq Telegram Manager v1.4.1
echo Ufuq Telegram Manager v1.4.1 - Starting
set "PYTHONUTF8=1"
set "PYTHONUNBUFFERED=1"
set "VENV=%LOCALAPPDATA%\UfuqIPA\Telegram\venv"
if exist "%VENV%\Scripts\python.exe" goto ready
where py >nul 2>nul
if errorlevel 1 (
 echo Install Python 3.12 or newer from https://www.python.org/downloads/windows/
 goto failed
)
py -3 -m venv "%VENV%"
if errorlevel 1 goto failed
:ready
"%VENV%\Scripts\python.exe" -c "import sys,telethon,PIL,python_socks; assert sys.version_info >= (3,12)" >nul 2>nul
if not errorlevel 1 goto launch
echo Installing required Python packages...
"%VENV%\Scripts\python.exe" -m pip install --disable-pip-version-check -r "%~dp0requirements-telegram.txt"
if errorlevel 1 goto failed
:launch
"%VENV%\Scripts\python.exe" -c "import python_socks.async_.asyncio" >nul 2>nul
if errorlevel 1 goto failed
"%VENV%\Scripts\python.exe" -u "%~dp0telegram_intake.py"
if errorlevel 1 goto failed
echo Manager stopped.
pause
exit /b 0
:failed
echo.
echo Manager stopped with an error. Read the last stage before closing.
pause
exit /b 1
