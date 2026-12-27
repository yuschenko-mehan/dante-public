# DANTE "Князь" installer for a second PC (AutoCAD workstation). Robust + fully logged.
# Встановлення Данте-"Князя" на другий ПК. Стійке, з повним логом для розбору помилок.
$ErrorActionPreference = "Continue"
# DANTE_ROOT: where to install (default C:\DANTE) / куди встановлювати (типово C:\DANTE)
$BASE = if ($env:DANTE_ROOT) { $env:DANTE_ROOT.Trim('"') } else { "C:\DANTE" }
$PKG  = Join-Path $BASE "dante"            # repo clones here (package is $PKG\dante)
$REPO = "https://github.com/yuschenko-mehan/dante-public"
New-Item -ItemType Directory -Force -Path $BASE | Out-Null
$LOG  = Join-Path $BASE "knyaz-install.log"
"KNYAZ install $(Get-Date -Format s)" | Out-File $LOG -Encoding utf8
$script:FAIL = @()
function W($m){ $m | Out-File $LOG -Append -Encoding utf8; Write-Host $m }
function Bad($m){ $script:FAIL += $m; W "FAIL: $m" }
function RefreshPath { $env:Path = [Environment]::GetEnvironmentVariable("Path","Machine")+";"+[Environment]::GetEnvironmentVariable("Path","User") }
$wg = "--accept-package-agreements --accept-source-agreements --silent --disable-interactivity"

W "=== winget ==="
if (-not (Get-Command winget -ErrorAction SilentlyContinue)) { Bad "winget missing - install 'App Installer' from Microsoft Store, then re-run" ; }

function Ensure($cmd,$id,$extra=""){
  if (Get-Command $cmd -ErrorAction SilentlyContinue){ W "$cmd already installed"; return }
  W "installing $id ..."
  cmd /c "winget install --id $id -e --source winget --scope user $wg $extra" 2>&1 | Select-Object -Last 4 | % { W $_ }
  RefreshPath
  if (-not (Get-Command $cmd -ErrorAction SilentlyContinue)){
    W "$cmd user-scope failed -> machine scope"
    cmd /c "winget install --id $id -e --source winget $wg $extra" 2>&1 | Select-Object -Last 4 | % { W $_ }
    RefreshPath
  }
  if (Get-Command $cmd -ErrorAction SilentlyContinue){ W "$cmd OK" } else { Bad "$cmd not installed" }
}

W "=== Git ==="     ; Ensure "git"    "Git.Git"
W "=== Python ==="  ; Ensure "python" "Python.Python.3.12"
# Python from Store sometimes shadows real python; verify it actually runs
try { $pv = (python --version) 2>&1; W "python: $pv" } catch { Bad "python not runnable" }
W "=== Ollama ==="  ; Ensure "ollama" "Ollama.Ollama"

W "=== Ollama server + model ==="
$up=$false; try { Invoke-RestMethod http://127.0.0.1:11434/api/version -TimeoutSec 3 | Out-Null; $up=$true } catch {}
if (-not $up -and (Get-Command ollama -ErrorAction SilentlyContinue)) { Start-Process ollama -ArgumentList "serve" -WindowStyle Hidden; Start-Sleep 8 }
$model=$null
foreach($m in "qwen2.5-coder:3b","qwen2.5-coder:1.5b"){ W "pulling $m"; cmd /c "ollama pull $m" 2>&1 | Select-Object -Last 2 | % { W $_ }; if((ollama list 2>&1|Out-String) -match [regex]::Escape($m)){ $model=$m; break } }
if($model){ W "MODEL OK: $model" } else { Bad "no local model" }

W "=== Clone / update repo ==="
if (Get-Command git -ErrorAction SilentlyContinue){
  if (Test-Path (Join-Path $PKG ".git")) { W "repo exists -> git pull"; cmd /c "git -C `"$PKG`" pull" 2>&1 | Select-Object -Last 3 | % { W $_ } }
  else { W "cloning $REPO -> $PKG"; cmd /c "git clone `"$REPO`" `"$PKG`"" 2>&1 | Select-Object -Last 3 | % { W $_ } }
}
# EN: ZIP fallback when git is missing or https via git is broken (seen on a laptop 13.12).
# UA: запасний шлях ZIP, коли git нема або git по https зламаний (було на ноуті 13.12).
if (-not (Test-Path (Join-Path $PKG "dante\__main__.py"))) {
  W "git failed -> ZIP fallback"
  $zip = Join-Path $env:TEMP "dante-public.zip"; $ex = Join-Path $env:TEMP "dante-public-zip"
  foreach($br in "main","master"){
    try { Invoke-WebRequest "$REPO/archive/refs/heads/$br.zip" -OutFile $zip -UseBasicParsing; W "zip $br OK"; break } catch { W "zip $br: $($_.Exception.Message)" }
  }
  if (Test-Path $zip) {
    Remove-Item $ex -Recurse -Force -ErrorAction SilentlyContinue
    Expand-Archive $zip $ex -Force
    $top = Get-ChildItem $ex -Directory | Select-Object -First 1
    if ($top) { New-Item -ItemType Directory -Force -Path $PKG | Out-Null; robocopy $top.FullName $PKG /E /XF keys.txt instance.txt /NFL /NDL /NJH /NJS /NP | Out-Null; W "ZIP copied to $PKG" }
  }
}
if (-not (Test-Path (Join-Path $PKG "dante\__main__.py"))) { Bad "repo package missing at $PKG\dante" }

W "=== Python deps ==="
if (Test-Path (Join-Path $PKG "requirements.txt")) { cmd /c "python -m pip install --user -r `"$PKG\requirements.txt`"" 2>&1 | Select-Object -Last 4 | % { W $_ } }
elseif (Test-Path (Join-Path $PKG "pyproject.toml")) { cmd /c "python -m pip install --user `"$PKG`"" 2>&1 | Select-Object -Last 4 | % { W $_ } }
else { W "no requirements.txt/pyproject - installing common deps"; cmd /c "python -m pip install --user requests" 2>&1 | Select-Object -Last 2 | % { W $_ } }

W "=== Identity: Князь ==="
[IO.File]::WriteAllText((Join-Path $PKG "instance.txt"), "Князь", (New-Object Text.UTF8Encoding($false)))
W "instance = Князь"

W "=== AutoCAD detect ==="
$acad = Get-ChildItem "C:\Program Files\Autodesk" -Recurse -Filter accoreconsole.exe -ErrorAction SilentlyContinue | Select-Object -First 1
if ($acad) { [IO.File]::WriteAllText((Join-Path $PKG "acad.txt"), $acad.FullName, (New-Object Text.UTF8Encoding($false))); W ("accoreconsole: " + $acad.FullName) }
else { W "accoreconsole.exe not found (AutoCAD CAD scripting path unknown) - edits will fall back to GUI" }

W "=== Self-test ==="
try { $v = (cmd /c "python -m dante --version" 2>&1 | Out-String).Trim(); W ("dante: " + $v) } catch { Bad "python -m dante failed" }

W "=== Self-heal + autostart (needs admin) ==="
$pd = "C:\ProgramData\DANTE"
try {
  New-Item -ItemType Directory -Force -Path "$pd\shortcuts" | Out-Null
  if (Test-Path (Join-Path $PKG "selfheal.ps1")) { Copy-Item (Join-Path $PKG "selfheal.ps1") "$pd\selfheal.ps1" -Force }
  if (Test-Path (Join-Path $PKG "scan_all.py")) { Copy-Item (Join-Path $PKG "scan_all.py") "$pd\scan_all.py" -Force }
  if (Test-Path (Join-Path $PKG "github_update.py")) { Copy-Item (Join-Path $PKG "github_update.py") "$pd\github_update.py" -Force }
  "@echo off`r`npowershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$pd\selfheal.ps1`"" | Out-File "$pd\dante.cmd" -Encoding ascii
  schtasks /create /tn "DANTE-selfheal-logon" /tr "`"$pd\dante.cmd`"" /sc onlogon /rl highest /f 2>&1 | % { W $_ }
  if ($LASTEXITCODE -eq 0) { W "autostart task OK" } else { W "autostart task NOT set (run as admin to enable)" }
} catch { W "self-heal setup skipped: $($_.Exception.Message)" }

W "=== Knyaz guard (pult + web self-heal, every 15 min, no windows) ==="
try {
  Copy-Item (Join-Path $PKG "knyaz_guard.py") (Join-Path $BASE "knyaz_guard.py") -Force
  Copy-Item (Join-Path $PKG "knyaz_update4.py") (Join-Path $BASE "knyaz_update4.py") -Force   # the guard starts it from $BASE
  $pyw = (Get-Command pythonw -ErrorAction SilentlyContinue).Source; if (-not $pyw) { $pyw = "pythonw" }
  schtasks /create /tn "DANTE-Knyaz-guard" /tr "`"$pyw`" `"$BASE\knyaz_guard.py`"" /sc minute /mo 15 /f 2>&1 | % { W $_ }
  $su = [Environment]::GetFolderPath("Startup")
  "@echo off`r`nstart `"`" `"$pyw`" `"$BASE\knyaz_guard.py`"" | Out-File (Join-Path $su "dante-knyaz.cmd") -Encoding ascii
  W "guard task + startup OK"
  Start-Process $pyw -ArgumentList "`"$BASE\knyaz_guard.py`"" -WindowStyle Hidden
} catch { W "guard setup: $($_.Exception.Message)" }

W "=== SUMMARY ==="
if ($script:FAIL.Count -eq 0) { W "ALL OK - Князь готовий. Пульт і веб http://127.0.0.1:48100 піднімає сторож DANTE-Knyaz-guard" }
else { W ("ПРОБЛЕМИ (" + $script:FAIL.Count + "): " + ($script:FAIL -join "; ")); W "Надішли Claude файл $LOG - розберемо." }
W "LOG: $LOG"
W "DONE"
