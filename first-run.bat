@echo off
chcp 65001 >nul
cd /d "%~dp0"
python -m dante run --project ..\proby\p1 --task "Create text_stats.py with word_count(text) returning the number of words, and top_words(text, n) returning the n most common words as (word, count) tuples: words are lowercase, punctuation ignored, Unicode letters supported, sorted by count descending then alphabetically." --test "python -m unittest discover -s tests" --protect tests > first-run.txt 2>&1
type first-run.txt
echo.
pause
