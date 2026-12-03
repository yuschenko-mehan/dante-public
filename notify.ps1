# DANTE notification: a Windows pop-up with sound / Сповіщення Данте: спливаюче вікно Windows зі звуком
param(
    [string]$Text = "Данте завершив завдання",   # message / повідомлення
    [string]$ResultFile = ""                      # job result whose first line is shown / файл результату
)
$line = ""
if ($ResultFile -and (Test-Path $ResultFile)) {
    $line = (Get-Content -Path $ResultFile -TotalCount 1 -Encoding UTF8)
}
$msg = $Text
if ($line) { $msg = "$Text`n$line" }
# Remember for Claude: one line per notification / Запис для Claude: один рядок на сповіщення
Add-Content -Path "C:\DANTE\outbox\notifications.log" -Value ((Get-Date -Format s) + "  " + ($msg -replace "`n", " | ")) -Encoding UTF8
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
