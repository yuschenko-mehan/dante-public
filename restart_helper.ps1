
# DANTE_ROOT: the Dante folder (today C:\DANTE); default = the folder above this script's repo.
# DANTE_ROOT: тека Данте (зараз C:\DANTE); типово — тека над репозиторієм цього скрипта.
$DR = if ($env:DANTE_ROOT) { $env:DANTE_ROOT.Trim('"') } else { Split-Path $PSScriptRoot -Parent }
Start-Sleep -Seconds 3
Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*-m dante.pult*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
Start-Sleep -Seconds 2
Start-Process -FilePath pythonw -ArgumentList '-m','dante.pult' -WorkingDirectory (Join-Path $DR 'dante') -WindowStyle Hidden
Add-Content -Path (Join-Path $DR 'outbox\pult.log') -Value ((Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + ' restarted on new code / перезапущено на новій версії') -Encoding UTF8
