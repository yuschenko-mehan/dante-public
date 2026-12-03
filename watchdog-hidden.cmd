@echo off
rem DANTE watchdog without a window / Сторож Данте без вікна
cd /d C:\DANTE\dante
start "" pythonw -m dante.watchdog
