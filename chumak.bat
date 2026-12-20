@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem EN: DANTE Chumak: where to realise a project and how to earn from it. Report: C:\DANTE\outbox\chumak-report.md
rem UA: Чумак Данте: де реалізувати проєкт і як на ньому заробити. Звіт: C:\DANTE\outbox\chumak-report.md
rem Запуск: chumak.bat               (сам Данте)
rem         chumak.bat назва-проєкту (тека C:\DANTE\projects\назва-проєкту)
rem         chumak.bat назва --about "що це і для кого"
python -m dante.chumak %*
if exist "C:\DANTE\outbox\chumak-report.md" start "" notepad "C:\DANTE\outbox\chumak-report.md"
pause
