@echo off
chcp 65001 >nul
cd /d "%~dp0"
python -m dante run --project ..\proby\p2 --task "Create duration.py with parse_duration(text) -> int seconds and format_duration(seconds) -> str. Units d, h, m, s (case-insensitive), optional spaces between parts, each unit at most once and in order d,h,m,s. Raise ValueError for empty, unknown units, missing unit, repeated or out-of-order units, negative numbers. format_duration omits zero parts, joins with single spaces, returns 0s for 0." --test "python -m unittest discover -s tests" --protect tests > second-run.txt 2>&1
type second-run.txt
echo.
pause
