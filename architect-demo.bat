@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PATH=%PATH%;%LOCALAPPDATA%\Programs\Git\cmd;%ProgramFiles%\Git\cmd
(echo === PLAN ===) > architect-run.txt
python -m dante plan --project ..\proby\p4 --yes --check "python -m unittest discover -s tests" --goal "Зроби на Python модуль-конвертер температур (Цельсій, Фаренгейт, Кельвін) у файлі temperature.py з перевіркою неможливих значень нижче абсолютного нуля, і тести до нього в папці tests" >> architect-run.txt 2>&1
(echo === DO ===) >> architect-run.txt
python -m dante do --project ..\proby\p4 >> architect-run.txt 2>&1
(echo === HISTORY ===) >> architect-run.txt
python -m dante history --project ..\proby\p4 >> architect-run.txt 2>&1
type architect-run.txt
echo.
pause
