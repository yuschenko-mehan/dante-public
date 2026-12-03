@echo off
chcp 65001 >nul
rem === Vstanovlennia Dante-Kniazia na tsei PK. Pravyi klik -> Run as administrator. ===
net session >nul 2>&1
if %errorlevel% NEQ 0 (
  echo Potribni prava administratora - perevidkryi vid imeni administratora.
  powershell -NoProfile -Command "Start-Process '%~f0' -Verb RunAs"
  exit /b
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install_knyaz.ps1"
echo.
echo Log: C:\DANTE\knyaz-install.log
pause
