@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem EN: DANTE quality bench: check the 25 tasks, then run them with free models. Results: C:\DANTE\bench\quality-results
rem UA: вимірювання якості Данте: перевірити 25 задач, потім прогнати з безкоштовними моделями.
python -m dante.quality_bench check || goto :end
if "%~1"=="" (
  echo Usage / Запуск: quality-bench.bat "groq,gemini" [--tier easy]
  goto :end
)
python -m dante.quality_bench run --models "%~1" %2 %3 %4 %5
:end
pause
