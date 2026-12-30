@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem EN: DANTE Chumak: where to realise a project and how to earn from it. Report: <Dante root>\outbox\chumak-report.md
rem UA: Чумак Данте: де реалізувати проєкт і як на ньому заробити. Звіт: <корінь Данте>\outbox\chumak-report.md
rem Запуск: chumak.bat               (сам Данте)
rem         chumak.bat назва-проєкту (тека C:\DANTE\projects\назва-проєкту)
rem         chumak.bat назва --about "що це і для кого"
rem         chumak.bat --play назва  (готовність пакета Google Play, docs/play-store-template/README.md)
python -m dante.chumak %*
rem EN/UA: the Play check prints its own report (outbox\chumak\play-<project>.md) / перевірка Play друкує свій звіт
if /i "%~1"=="--play" goto :done
rem EN: the Dante root is not always C:\DANTE (dante\paths.py), so ask Python where the report is.
rem UA: корінь Данте не завжди C:\DANTE (dante\paths.py), тож питаємо в Python, де звіт.
set "CHUMAK_REPORT="
for /f "usebackq delims=" %%R in (`python -c "from dante.paths import ROOT; print(ROOT / 'outbox' / 'chumak-report.md')"`) do set "CHUMAK_REPORT=%%R"
if defined CHUMAK_REPORT if exist "%CHUMAK_REPORT%" start "" notepad "%CHUMAK_REPORT%"
:done
pause
