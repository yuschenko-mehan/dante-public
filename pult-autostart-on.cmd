@echo off
chcp 65001 >nul
rem Turn on DANTE pult autostart / Увімкнути автозапуск пульта Данте
set "STARTUP=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
copy /y "%~dp0pult-hidden.cmd" "%STARTUP%\DANTE-pult.cmd" >nul
if not exist "%STARTUP%\DANTE-pult.cmd" goto failed
echo [OK] Автозапуск увімкнено: пульт стартуватиме з Windows без вікна.
goto start
:failed
echo [ПОМИЛКА] Не вдалося створити файл автозапуску.
:start
call "%~dp0pult-hidden.cmd"
echo [OK] Пульт запущено зараз, без вікна. Журнал: C:\DANTE\outbox\pult.log
echo Вимкнути автозапуск: pult-autostart-off.cmd
echo.
pause
