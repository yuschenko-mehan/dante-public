@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0reader-live-test.ps1"
echo Result: reader-live-test.txt
timeout /t 20 >nul
