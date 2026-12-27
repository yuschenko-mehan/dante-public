@echo off
chcp 65001 >nul
rem Turn on DANTE pult autostart / Увімкнути автозапуск пульта Данте
rem DANTE_ROOT: the Dante folder (today C:\DANTE). Set it, or it is found next to this file.
rem DANTE_ROOT: тека Данте (зараз C:\DANTE). Задайте її, або її знайде поруч із цим файлом.
if not defined DANTE_ROOT if exist "%~dp0dante\__init__.py" for %%I in ("%~dp0..") do set "DANTE_ROOT=%%~fI"
if not defined DANTE_ROOT if exist "%~dp0dante\dante\__init__.py" for %%I in ("%~dp0.") do set "DANTE_ROOT=%%~fI"
if not defined DANTE_ROOT set "DANTE_ROOT=C:\DANTE"
set "STARTUP=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
copy /y "%~dp0pult-hidden.cmd" "%STARTUP%\DANTE-pult.cmd" >nul
if not exist "%STARTUP%\DANTE-pult.cmd" goto failed
echo [OK] Автозапуск увімкнено: пульт стартуватиме з Windows без вікна.
goto start
:failed
echo [ПОМИЛКА] Не вдалося створити файл автозапуску.
:start
call "%~dp0pult-hidden.cmd"
echo [OK] Пульт запущено зараз, без вікна. Журнал: %DANTE_ROOT%\outbox\pult.log
echo Вимкнути автозапуск: pult-autostart-off.cmd
echo.
pause
