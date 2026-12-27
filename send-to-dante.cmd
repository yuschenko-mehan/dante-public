@echo off
rem "Send to -> DANTE": copy the chosen files to <Dante folder>\drop and ask the pult to read them.
rem «Надіслати -> Данте»: копіює вибрані файли в <тека Данте>\drop і дає пульту завдання їх прочитати.
rem DANTE_ROOT: the Dante folder (today C:\DANTE). Set it, or it is found next to this file.
rem DANTE_ROOT: тека Данте (зараз C:\DANTE). Задайте її, або її знайде поруч із цим файлом.
if not defined DANTE_ROOT if exist "%~dp0dante\__init__.py" for %%I in ("%~dp0..") do set "DANTE_ROOT=%%~fI"
if not defined DANTE_ROOT if exist "%~dp0dante\dante\__init__.py" for %%I in ("%~dp0.") do set "DANTE_ROOT=%%~fI"
if not defined DANTE_ROOT set "DANTE_ROOT=C:\DANTE"
set "DR2=%DANTE_ROOT:\=\\%"
if not exist "%DANTE_ROOT%\drop" mkdir "%DANTE_ROOT%\drop"
:next
if "%~1"=="" goto job
copy /y "%~1" "%DANTE_ROOT%\drop\" >nul
shift
goto next
:job
set T=%date:~-4%%date:~3,2%%date:~0,2%-%time:~0,2%%time:~3,2%%time:~6,2%
set T=%T: =0%
> "%DANTE_ROOT%\inbox\zz-drop-%T%.json" echo {"kind":"cmd","lane":"drop","owner":"author-sendto","command":"cd /d %DR2%\\dante ^& python %DR2%\\proby\\intake\\drop_run.py","timeout":3600}
echo DANTE: files are in the queue, reports in %DANTE_ROOT%\drop\out / файли в черзі, звіти в %DANTE_ROOT%\drop\out
timeout /t 3 >nul
