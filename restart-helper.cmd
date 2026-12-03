@echo off
rem Restart the hidden DANTE pult outside any job / Перезапуск прихованого пульта Данте
ping -n 4 127.0.0.1 >nul
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*-m dante.pult*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"
ping -n 3 127.0.0.1 >nul
cd /d C:\DANTE\dante
start "" pythonw -m dante.pult
powershell -NoProfile -Command "Add-Content -Path 'C:\DANTE\outbox\pult.log' -Value ((Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + ' restarted on new code') -Encoding UTF8"
