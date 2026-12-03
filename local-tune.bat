@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Fast local model (3B, ~2 GB download). Do not close this window...
powershell -NoProfile -ExecutionPolicy Bypass -File local-tune.ps1
echo.
pause
