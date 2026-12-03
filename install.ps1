$ErrorActionPreference = "Continue"
$log = Join-Path $PSScriptRoot "install.txt"
"DANTE install $(Get-Date -Format s)" | Out-File $log -Encoding utf8
function W($m) { $m | Out-File $log -Append -Encoding utf8; Write-Host $m }
function RefreshPath { $env:Path = [Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [Environment]::GetEnvironmentVariable("Path","User") }
$wg = "--accept-package-agreements --accept-source-agreements --silent --disable-interactivity"

W "=== winget ==="
if (-not (Get-Command winget -ErrorAction SilentlyContinue)) { W "winget: MISSING - cannot install automatically"; exit 1 }
W (winget --version)

W "=== Git ==="
if (Get-Command git -ErrorAction SilentlyContinue) { W "git already installed" } else {
  W "installing Git (user scope)..."
  cmd /c "winget install --id Git.Git -e --source winget --scope user $wg" 2>&1 | Select-Object -Last 5 | ForEach-Object { W $_ }
  RefreshPath
  if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    W "user scope failed -> machine scope (Windows may ask for permission)"
    cmd /c "winget install --id Git.Git -e --source winget $wg" 2>&1 | Select-Object -Last 5 | ForEach-Object { W $_ }
    RefreshPath
  }
  if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    foreach ($p in "$env:LOCALAPPDATA\Programs\Git\cmd", "$env:ProgramFiles\Git\cmd") { if (Test-Path "$p\git.exe") { $env:Path += ";$p" } }
  }
}
if (Get-Command git -ErrorAction SilentlyContinue) { W ("GIT OK: " + (git --version)) } else { W "GIT FAILED" }

W "=== Ollama ==="
if (Get-Command ollama -ErrorAction SilentlyContinue) { W "ollama already installed" } else {
  W "installing Ollama..."
  cmd /c "winget install --id Ollama.Ollama -e --source winget $wg" 2>&1 | Select-Object -Last 5 | ForEach-Object { W $_ }
  RefreshPath
  $op = "$env:LOCALAPPDATA\Programs\Ollama"
  if (-not (Get-Command ollama -ErrorAction SilentlyContinue) -and (Test-Path "$op\ollama.exe")) { $env:Path += ";$op" }
}
if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) { W "OLLAMA FAILED"; exit 1 }
W ("OLLAMA OK: " + (ollama --version 2>&1 | Select-Object -Last 1))

W "=== Ollama server ==="
$up = $false
try { Invoke-RestMethod http://127.0.0.1:11434/api/version -TimeoutSec 3 | Out-Null; $up = $true } catch {}
if (-not $up) { Start-Process ollama -ArgumentList "serve" -WindowStyle Hidden; Start-Sleep 8 }
try { $v = Invoke-RestMethod http://127.0.0.1:11434/api/version -TimeoutSec 5; W "server OK, version $($v.version)" } catch { W "server NOT running" }

W "=== Model ==="
$model = $null
foreach ($m in "qwen2.5-coder:3b", "qwen2.5-coder:1.5b") {
  W "pulling $m ..."
  cmd /c "ollama pull $m" 2>&1 | Select-Object -Last 2 | ForEach-Object { W $_ }
  if ((ollama list 2>&1 | Out-String) -match [regex]::Escape($m)) { $model = $m; break }
}
W ("installed models:`n" + (ollama list 2>&1 | Out-String))
if ($model) { W "MODEL OK: $model" } else { W "MODEL FAILED" }

W "=== Quick test (local, offline) ==="
if ($model) {
  $body = @{ model = $model; messages = @(@{ role = "user"; content = "Reply with the single word OK." }); max_tokens = 10 } | ConvertTo-Json -Depth 4
  $t = Measure-Command { try { $r = Invoke-RestMethod http://127.0.0.1:11434/v1/chat/completions -Method Post -Body $body -ContentType "application/json" -TimeoutSec 300 } catch { $r = $null } }
  if ($r) { W ("answer: " + $r.choices[0].message.content + "  time_s=" + [math]::Round($t.TotalSeconds,1)) } else { W "local answer FAILED" }
}
W "=== Disk C after ==="
W "free_GB=$([math]::Round((Get-PSDrive C).Free / 1GB, 1))"
W "DONE"
