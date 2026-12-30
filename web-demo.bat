@echo off
chcp 65001 >nul
title DANTE demo
cd /d "%~dp0"
rem EN: self-running demo of the web dashboard in a sandbox (docs/DEMO.md)
rem UA: самостійне демо веб-панелі в пісочниці (docs/DEMO.md)
python -m dante web --demo
pause
