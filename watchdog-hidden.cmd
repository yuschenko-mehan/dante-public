@echo off
rem DANTE watchdog without a window / Сторож Данте без вікна
rem DANTE_ROOT: the Dante folder (today C:\DANTE). Set it, or it is found next to this file.
rem DANTE_ROOT: тека Данте (зараз C:\DANTE). Задайте її, або її знайде поруч із цим файлом.
if not defined DANTE_ROOT if exist "%~dp0dante\__init__.py" for %%I in ("%~dp0..") do set "DANTE_ROOT=%%~fI"
if not defined DANTE_ROOT if exist "%~dp0dante\dante\__init__.py" for %%I in ("%~dp0.") do set "DANTE_ROOT=%%~fI"
if not defined DANTE_ROOT set "DANTE_ROOT=C:\DANTE"
cd /d "%DANTE_ROOT%\dante"
start "" pythonw -m dante.watchdog
