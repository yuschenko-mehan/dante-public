@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0reader-build.ps1" -only codeblocks
echo Result: reader-build.txt
timeout /t 20 >nul
