@echo off
chcp 65001 >nul
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File env-check.ps1 > env.txt 2>&1
type env.txt
echo.
pause
