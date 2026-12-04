@echo off
cd /d "%~dp0"
call "%~dp0integrations\Start-Telegram-Intake.cmd"
exit /b %errorlevel%
