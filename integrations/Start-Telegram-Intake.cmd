@echo off
setlocal
where py >nul 2>nul
if errorlevel 1 (
 echo Install Python 3.12 or newer from https://www.python.org/downloads/windows/ then retry.
 pause
 exit /b 1
)
set "VENV=%LOCALAPPDATA%\UfuqIPA\Telegram\venv"
if not exist "%VENV%\Scripts\python.exe" (
 py -3 -m venv "%VENV%"
 if errorlevel 1 goto failed
)
"%VENV%\Scripts\python.exe" -m pip install -r "%~dp0requirements-telegram.txt"
if errorlevel 1 goto failed
"%VENV%\Scripts\python.exe" "%~dp0telegram_intake.py"
if errorlevel 1 goto failed
pause
exit /b 0
:failed
echo Setup or execution failed. Read the error above.
pause
exit /b 1
