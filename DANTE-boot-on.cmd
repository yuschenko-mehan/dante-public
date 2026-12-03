@echo off
rem Start DANTE at Windows boot, before sign-in (asks for admin once) / Запуск Данте зі стартом Windows, до входу
powershell -NoProfile -Command "Start-Process powershell -Verb RunAs -ArgumentList '-NoProfile -ExecutionPolicy Bypass -File C:\DANTE\proby\boot_tasks.ps1'"
