@echo off
rem Keep the PC awake until 10:00 / Not sleeping until 10:00
cd /d C:\DANTE\dante
start "" pythonw keep_awake.py --until 2026-11-20T10:00
