@echo off
chcp 65001 >nul
rem === Vstanovlennia Dante-Kniazia na tsei PK. Pravyi klik -> Run as administrator. ===
rem DANTE_ROOT: the Dante folder (today C:\DANTE). Set it, or it is found next to this file.
rem DANTE_ROOT: тека Данте (зараз C:\DANTE). Задайте її, або її знайде поруч із цим файлом.
if not defined DANTE_ROOT if exist "%~dp0dante\__init__.py" for %%I in ("%~dp0..") do set "DANTE_ROOT=%%~fI"
if not defined DANTE_ROOT if exist "%~dp0dante\dante\__init__.py" for %%I in ("%~dp0.") do set "DANTE_ROOT=%%~fI"
if not defined DANTE_ROOT set "DANTE_ROOT=C:\DANTE"
net session >nul 2>&1
if %errorlevel% NEQ 0 (
  echo Potribni prava administratora - perevidkryi vid imeni administratora.
  powershell -NoProfile -Command "Start-Process '%~f0' -Verb RunAs"
  exit /b
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install_knyaz.ps1"
echo.
echo Log: %DANTE_ROOT%\knyaz-install.log
pause
