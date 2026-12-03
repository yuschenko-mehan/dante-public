@echo off
rem Keep the PC awake until 08:00 tomorrow / Не засинати до 08:00
cd /d C:\DANTE\dante
start "" pythonw keep_awake.py --until 2026-11-20T08:00
