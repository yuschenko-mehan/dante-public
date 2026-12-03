@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PATH=%PATH%;%APPDATA%\npm
echo Codex is writing code, DANTE checks it. Takes 1-5 minutes...
python -m dante run --agent codex --project ..\proby\p5 --protect tests --test "python -m unittest discover -s tests" --task "Create roman.py with to_roman(n) for 1..3999 (standard subtractive notation) and from_roman(s) that converts back, accepts lowercase, and raises ValueError for invalid or non-canonical numerals; to_roman raises ValueError outside 1..3999." > codex-run.txt 2>&1
type codex-run.txt
echo.
pause
