# Live test of DANTE's Reader in a real browser (separate DANTE profile, your normal Chrome is not touched).
# DANTE_ROOT: the Dante folder (today C:\DANTE); default = the folder above this script's repo.
# DANTE_ROOT: тека Данте (зараз C:\DANTE); типово — тека над репозиторієм цього скрипта.
$DR = if ($env:DANTE_ROOT) { $env:DANTE_ROOT.Trim('"') } else { Split-Path $PSScriptRoot -Parent }
$ErrorActionPreference = "Continue"
Set-Location $PSScriptRoot
$log = Join-Path $PSScriptRoot "reader-live-test.txt"
"=== Reader live test $(Get-Date -Format s) ===" | Out-File $log -Encoding utf8
function W($m) { $m | Out-File $log -Append -Encoding utf8; Write-Host $m }
$reader = (Resolve-Path "..\proby\reader").Path
$profile = Join-Path $DR "chrome-dante"
$port = 9333
$browser = @("$env:ProgramFiles\Google\Chrome\Application\chrome.exe", "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe",
             "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe", "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe") |
           Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $browser) { W "NO BROWSER FOUND"; exit 1 }
W "browser: $browser"
$page = "file:///" + ($reader -replace '\\','/') + "/live/chat.html"
$docs = "https://docs.python.org/3/tutorial/introduction.html"
$p = Start-Process $browser -ArgumentList "--remote-debugging-port=$port","--user-data-dir=$profile","--no-first-run","--no-default-browser-check","--new-window",$page,$docs -PassThru
Start-Sleep 8
Push-Location $reader
W "`n--- test 1: fake chat with lazy history (needs scrolling up) ---"
Remove-Item -Recurse -Force "live\out" -ErrorAction SilentlyContinue
python reader.py --port $port --tab "DANTE test chat" --out live\out 2>&1 | ForEach-Object { W $_ }
$exp = @{ "old.py" = 'def old():'; "calc.py" = 'return a + b'; "run.bat" = 'python calc.py'; "block_01.sh" = 'DANTE reads this' }
$ok = $true
foreach ($k in $exp.Keys) {
  $f = Join-Path "live\out" $k
  if ((Test-Path $f) -and ((Get-Content $f -Raw -Encoding utf8) -match [regex]::Escape($exp[$k]))) { W "  PASS $k" } else { W "  FAIL $k"; $ok = $false }
}
if ((Test-Path "live\out\run.bat") -and ((Get-Content "live\out\run.bat" -Raw) -match "file:")) { W "  FAIL run.bat still has the file: line"; $ok = $false }
W ("TEST 1: " + $(if ($ok) { "PASSED" } else { "FAILED" }))
W "`n--- test 2: real web page (Python tutorial) ---"
Remove-Item -Recurse -Force "live\out_docs" -ErrorAction SilentlyContinue
python reader.py --port $port --tab "introduction" --out live\out_docs --no-scroll 2>&1 | Select-Object -Last 3 | ForEach-Object { W $_ }
$n = (Get-ChildItem "live\out_docs" -File -ErrorAction SilentlyContinue | Measure-Object).Count
W ("TEST 2: " + $(if ($n -ge 5) { "PASSED ($n code blocks saved)" } else { "FAILED ($n)" }))
Pop-Location
Stop-Process -Id $p.Id -ErrorAction SilentlyContinue
W "DONE"
