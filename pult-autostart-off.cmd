@echo off
chcp 65001 >nul
rem Turn off DANTE pult autostart / Вимкнути автозапуск пульта Данте
del "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\DANTE-pult.cmd" 2>nul
echo [OK] Автозапуск вимкнено. Пульт, що працює зараз, зупиниться після перезавантаження.
pause
