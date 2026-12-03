@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PATH=%PATH%;%APPDATA%\npm
echo Codex sign-in by code. Keep this window open...
call codex login --device-auth > codex-login.txt 2>&1
call codex login status >> codex-login.txt 2>&1
echo DONE >> codex-login.txt
type codex-login.txt
echo.
pause
