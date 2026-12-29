@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem EN: DANTE Illustrator: drop a Word book (.docx) on this file. The original is not changed; a copy with new
rem     figures (Word tracked changes) and report.md appear in C:\DANTE\outbox\illustrator\<name>\
rem UA: Ілюстратор Данте: перетягніть Word-книгу (.docx) на цей файл. Оригінал не змінюється; копія з новими
rem     рисунками (виправлення Word) і звіт report.md з'являться в C:\DANTE\outbox\illustrator\<назва>\
rem Запуск: illustrator.bat "книга.docx"            (схеми з тексту, без інтернету)
rem         illustrator.bat "книга.docx" --photos   (+ вільні фото з Wikimedia Commons)
if "%~1"=="" (
  echo Перетягніть .docx на illustrator.bat або: illustrator.bat "книга.docx" [--photos]
  pause
  exit /b 1
)
python -m dante.illustrator run %*
if exist "C:\DANTE\outbox\illustrator\%~n1\report.md" start "" notepad "C:\DANTE\outbox\illustrator\%~n1\report.md"
pause
