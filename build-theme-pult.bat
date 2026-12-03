@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0build-theme-pult.ps1"
echo Result: build-theme-pult.txt
timeout /t 20 >nul
