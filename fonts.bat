@echo off
cd /d "%~dp0"
python -m dante fonts > fonts.txt 2>&1
type fonts.txt
timeout /t 15 >nul
