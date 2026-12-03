@echo off
rem Start the Claude app after Windows sign-in (so Claude can reach DANTE) / Запуск Claude після входу у Windows
timeout /t 20 /nobreak >nul
start "" "shell:AppsFolder\Claude_pzs8sxrjxfjjc!Claude"
