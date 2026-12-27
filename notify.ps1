# DANTE notification: a Windows pop-up with sound / Сповіщення Данте: спливаюче вікно Windows зі звуком
param(
    [string]$Text = "Данте завершив завдання",   # message / повідомлення
    [string]$ResultFile = ""                      # job result whose first line is shown / файл результату
)
# DANTE_ROOT: the Dante folder (today C:\DANTE); default = the folder above this script's repo.
# DANTE_ROOT: тека Данте (зараз C:\DANTE); типово — тека над репозиторієм цього скрипта.
$DR = if ($env:DANTE_ROOT) { $env:DANTE_ROOT.Trim('"') } else { Split-Path $PSScriptRoot -Parent }
$line = ""
if ($ResultFile -and (Test-Path $ResultFile)) {
    $line = (Get-Content -Path $ResultFile -TotalCount 1 -Encoding UTF8)
}
$msg = $Text
if ($line) { $msg = "$Text`n$line" }
# Remember for Claude: one line per notification / Запис для Claude: один рядок на сповіщення
Add-Content -Path (Join-Path $DR "outbox\notifications.log") -Value ((Get-Date -Format s) + "  " + ($msg -replace "`n", " | ")) -Encoding UTF8
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[System.Media.SystemSounds]::Asterisk.Play()
$n = New-Object System.Windows.Forms.NotifyIcon
$n.Icon = [System.Drawing.SystemIcons]::Information
$n.BalloonTipTitle = "DANTE"
$n.BalloonTipText = $msg
$n.Visible = $true
$n.ShowBalloonTip(30000)
Start-Sleep -Seconds 30
$n.Dispose()
