@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Installing Git and Ollama + local model. This can take 10-30 minutes...
powershell -NoProfile -ExecutionPolicy Bypass -File install.ps1
echo.
pause
