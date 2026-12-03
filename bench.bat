@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo DANTE benchmark: 8 tasks x (3 models + team). Takes several minutes...
python -m dante bench --models gemini,groq,qwen-groq > bench-log.txt 2>&1
type bench-log.txt
echo.
pause
