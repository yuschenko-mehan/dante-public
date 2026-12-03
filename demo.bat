@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo === DANTE: self-check ===
python -m dante check
echo.
echo === DANTE: tests ===
python -m unittest discover -s tests
echo.
echo === DANTE: demo run (no AI model, free) ===
python -m dante run --dry-run
echo.
pause
