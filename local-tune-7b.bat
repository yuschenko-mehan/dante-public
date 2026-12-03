@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Stronger local model (7B, ~5 GB download) - best run in the evening. Do not close this window...
powershell -NoProfile -ExecutionPolicy Bypass -File local-tune-7b.ps1
echo.
pause
