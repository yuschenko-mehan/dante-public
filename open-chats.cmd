@echo off
rem Chrome profile DANTE: every AI chat in its OWN window (Qwen/DeepSeek work only in an active, visible tab).
rem Профіль Chrome DANTE: кожен чат ШІ в ОКРЕМОМУ вікні (Qwen і DeepSeek працюють лише в активній вкладці).
rem Background windows keep working; the real mouse is not used (CDP). / Фонові вікна не засинають; миша не потрібна.
rem DANTE_ROOT: the Dante folder (today C:\DANTE). Set it, or it is found next to this file.
rem DANTE_ROOT: тека Данте (зараз C:\DANTE). Задайте її, або її знайде поруч із цим файлом.
if not defined DANTE_ROOT if exist "%~dp0dante\__init__.py" for %%I in ("%~dp0..") do set "DANTE_ROOT=%%~fI"
if not defined DANTE_ROOT if exist "%~dp0dante\dante\__init__.py" for %%I in ("%~dp0.") do set "DANTE_ROOT=%%~fI"
if not defined DANTE_ROOT set "DANTE_ROOT=C:\DANTE"
if /i "%~1"=="boot" timeout /t 40 /nobreak >nul
start "" "C:\Program Files\Google\Chrome\Application\chrome.exe" --remote-debugging-port=9333 --user-data-dir="%DANTE_ROOT%\chrome-dante" --no-first-run --no-default-browser-check --disable-background-timer-throttling --disable-backgrounding-occluded-windows --disable-renderer-backgrounding --new-window https://chatgpt.com
timeout /t 6 /nobreak >nul
start "" "C:\Program Files\Google\Chrome\Application\chrome.exe" --remote-debugging-port=9333 --user-data-dir="%DANTE_ROOT%\chrome-dante" --no-first-run --no-default-browser-check --disable-background-timer-throttling --disable-backgrounding-occluded-windows --disable-renderer-backgrounding --new-window https://gemini.google.com
timeout /t 2 /nobreak >nul
start "" "C:\Program Files\Google\Chrome\Application\chrome.exe" --remote-debugging-port=9333 --user-data-dir="%DANTE_ROOT%\chrome-dante" --no-first-run --no-default-browser-check --disable-background-timer-throttling --disable-backgrounding-occluded-windows --disable-renderer-backgrounding --new-window https://chat.qwen.ai
timeout /t 2 /nobreak >nul
start "" "C:\Program Files\Google\Chrome\Application\chrome.exe" --remote-debugging-port=9333 --user-data-dir="%DANTE_ROOT%\chrome-dante" --no-first-run --no-default-browser-check --disable-background-timer-throttling --disable-backgrounding-occluded-windows --disable-renderer-backgrounding --new-window https://chat.deepseek.com
timeout /t 2 /nobreak >nul
start "" "C:\Program Files\Google\Chrome\Application\chrome.exe" --remote-debugging-port=9333 --user-data-dir="%DANTE_ROOT%\chrome-dante" --no-first-run --no-default-browser-check --disable-background-timer-throttling --disable-backgrounding-occluded-windows --disable-renderer-backgrounding --new-window https://chat.mistral.ai
timeout /t 2 /nobreak >nul
