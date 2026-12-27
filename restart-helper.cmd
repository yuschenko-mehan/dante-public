@echo off
rem Restart the hidden DANTE pult outside any job / Перезапуск прихованого пульта Данте
rem DANTE_ROOT: the Dante folder (today C:\DANTE). Set it, or it is found next to this file.
rem DANTE_ROOT: тека Данте (зараз C:\DANTE). Задайте її, або її знайде поруч із цим файлом.
if not defined DANTE_ROOT if exist "%~dp0dante\__init__.py" for %%I in ("%~dp0..") do set "DANTE_ROOT=%%~fI"
if not defined DANTE_ROOT if exist "%~dp0dante\dante\__init__.py" for %%I in ("%~dp0.") do set "DANTE_ROOT=%%~fI"
if not defined DANTE_ROOT set "DANTE_ROOT=C:\DANTE"
ping -n 4 127.0.0.1 >nul
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*-m dante.pult*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"
ping -n 3 127.0.0.1 >nul
cd /d "%DANTE_ROOT%\dante"
start "" pythonw -m dante.pult
powershell -NoProfile -Command "Add-Content -Path '%DANTE_ROOT%\outbox\pult.log' -Value ((Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + ' restarted on new code') -Encoding UTF8"
