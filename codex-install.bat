@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PATH=%PATH%;%APPDATA%\npm
echo === Installing Codex (OpenAI) === > codex-install.txt
echo Installing Codex, please wait...
call npm install -g @openai/codex >> codex-install.txt 2>&1
echo === version === >> codex-install.txt
call codex --version >> codex-install.txt 2>&1
echo.
echo ============================================================
echo  A browser window will open: sign in to ChatGPT there.
echo  After you sign in, come back to this window.
echo ============================================================
call codex login
echo === login status === >> codex-install.txt
call codex login status >> codex-install.txt 2>&1
echo DONE >> codex-install.txt
type codex-install.txt
echo.
pause
