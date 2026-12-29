@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem EN: DANTE Kharakternyk: places a finished project, watches it, keeps the books, FOP and taxes.
rem     Anything paid asks you twice; accounts, terms, signatures and tax filing are always yours.
rem UA: Характерник Данте: розміщує готовий проєкт, стежить, веде облік, ФОП і податки.
rem     Усе платне питає тебе двічі; акаунти, умови, підписи й подачу звітів робиш завжди ти.
rem Запуск: kharakternyk.bat [проєкт]                    звіт: outbox\kharakternyk-report.md
rem         kharakternyk.bat publish проєкт github        реліз на GitHub (спитає твого так)
rem         kharakternyk.bat watch [проєкт]               супровід і пропозиції
rem         kharakternyk.bat дохід 100 USD itch.io --project назва
rem         kharakternyk.bat витрата 300 UAH домен
rem         kharakternyk.bat гроші [рік] [квартал]        облік і оцінка податків
rem         kharakternyk.bat ціна 10 gumroad --costs 50 --tax 6
rem         kharakternyk.bat fop | календар | декларація [рік] [квартал] | податки-стеження
rem         kharakternyk.bat ставки 2027                   переглянути й підтвердити ставки ФОП на рік
rem         kharakternyk.bat симулятор подати [рік] [квартал] [--нова]   навчальне подання в СИМУЛЯТОР кабінету
rem         kharakternyk.bat симулятор                     журнал симулятора (до податкової нічого не йде)
python -m dante.kharakternyk %*
rem EN/UA: the report lies in the DANTE root (DANTE_ROOT or the folder above this repository), not always C:\DANTE
set "KH_ROOT=%DANTE_ROOT%"
if "%KH_ROOT%"=="" set "KH_ROOT=%~dp0.."
if "%~1"=="" if exist "%KH_ROOT%\outbox\kharakternyk-report.md" start "" notepad "%KH_ROOT%\outbox\kharakternyk-report.md"
pause
