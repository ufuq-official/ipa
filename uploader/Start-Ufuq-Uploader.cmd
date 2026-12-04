@echo off
setlocal
powershell.exe -NoProfile -STA -ExecutionPolicy RemoteSigned -File "%~dp0Ufuq-IPA-Uploader.ps1" %*
set "rc=%errorlevel%"
echo.
pause
exit /b %rc%
