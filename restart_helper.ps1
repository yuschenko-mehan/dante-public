
Start-Sleep -Seconds 3
Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*-m dante.pult*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
Start-Sleep -Seconds 2
Start-Process -FilePath pythonw -ArgumentList '-m','dante.pult' -WorkingDirectory 'C:\DANTE\dante' -WindowStyle Hidden
Add-Content -Path 'C:\DANTE\outbox\pult.log' -Value ((Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + ' restarted on new code / перезапущено на новій версії') -Encoding UTF8
