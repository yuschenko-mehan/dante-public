@echo off
chcp 65001 >nul
cd /d "%~dp0"
python -m dante ping --timeout 60 --provider deepseek --model deepseek-reasoner > ping.txt 2>&1
type ping.txt
echo.
pause
