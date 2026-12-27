@echo off
rem Start DANTE at Windows boot, before sign-in (asks for admin once) / Запуск Данте зі стартом Windows, до входу
rem DANTE_ROOT: the Dante folder (today C:\DANTE). Set it, or it is found next to this file.
rem DANTE_ROOT: тека Данте (зараз C:\DANTE). Задайте її, або її знайде поруч із цим файлом.
if not defined DANTE_ROOT if exist "%~dp0dante\__init__.py" for %%I in ("%~dp0..") do set "DANTE_ROOT=%%~fI"
if not defined DANTE_ROOT if exist "%~dp0dante\dante\__init__.py" for %%I in ("%~dp0.") do set "DANTE_ROOT=%%~fI"
if not defined DANTE_ROOT set "DANTE_ROOT=C:\DANTE"
powershell -NoProfile -Command "Start-Process powershell -Verb RunAs -ArgumentList '-NoProfile -ExecutionPolicy Bypass -File %DANTE_ROOT%\proby\boot_tasks.ps1'"
