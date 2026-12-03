$ErrorActionPreference = "Continue"
$log = Join-Path $PSScriptRoot "local-tune-7b.txt"
"DANTE local model tuning $(Get-Date -Format s)" | Out-File $log -Encoding utf8
function W($m) { $m | Out-File $log -Append -Encoding utf8; Write-Host $m }
# Keep the PC awake only while this script runs (no system setting is changed; ends with the script).
try {
  Add-Type -Namespace Dante -Name Power -MemberDefinition '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint f);'
  [Dante.Power]::SetThreadExecutionState([uint32]"0x80000001") | Out-Null  # ES_CONTINUOUS | ES_SYSTEM_REQUIRED
  W "keep-awake: on (only while downloading)"
} catch { W "keep-awake: not available" }
$env:Path = [Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [Environment]::GetEnvironmentVariable("Path","User") + ";$env:LOCALAPPDATA\Programs\Ollama"
if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) { W "OLLAMA NOT INSTALLED"; exit 1 }
try { Invoke-RestMethod http://127.0.0.1:11434/api/version -TimeoutSec 3 | Out-Null } catch { Start-Process ollama -ArgumentList "serve" -WindowStyle Hidden; Start-Sleep 8 }

# CPU + RAM + GPU together: Ollama puts as many model layers as fit into the 2 GB video memory,
# the rest runs on the processor from RAM. num_thread = physical cores.
$cores = (Get-CimInstance Win32_Processor | Select-Object -First 1).NumberOfCores
W "physical cores: $cores"
$models = @( @{ base = "qwen2.5-coder:7b"; name = "dante-coder-7b" } )
foreach ($m in $models) {
  W "=== $($m.base) ==="
  if (-not ((ollama list 2>&1 | Out-String) -match [regex]::Escape($m.base))) {
    W "pulling $($m.base) ..."
    cmd /c "ollama pull $($m.base)" 2>&1 | Select-Object -Last 1 | ForEach-Object { W $_ }
  }
  $mf = Join-Path $env:TEMP "Modelfile-$($m.name)"
  "FROM $($m.base)`nPARAMETER num_thread $cores`nPARAMETER num_ctx 8192`nPARAMETER temperature 0.2" | Out-File $mf -Encoding ascii
  cmd /c "ollama create $($m.name) -f `"$mf`"" 2>&1 | Select-Object -Last 1 | ForEach-Object { W $_ }

  $body = @{ model = $m.name; prompt = "Write a Python function is_prime(n) with a docstring."; stream = $false } | ConvertTo-Json
  try {
    $r = Invoke-RestMethod http://127.0.0.1:11434/api/generate -Method Post -Body $body -ContentType "application/json" -TimeoutSec 600
    $tps = [math]::Round($r.eval_count / ($r.eval_duration / 1e9), 1)
    $load = [math]::Round($r.load_duration / 1e9, 1)
    W "speed_tokens_per_s=$tps  load_s=$load  answer_tokens=$($r.eval_count)"
  } catch { W "generate FAILED: $_" }
  W ("placement (CPU/GPU split):`n" + (ollama ps 2>&1 | Out-String))
}
W "=== RAM / pagefile ==="
$os = Get-CimInstance Win32_OperatingSystem
W "RAM free_GB=$([math]::Round($os.FreePhysicalMemory/1MB,1)) of $([math]::Round($os.TotalVisibleMemorySize/1MB,1))"
Get-CimInstance Win32_PageFileUsage | ForEach-Object { W "pagefile $($_.Name) allocated_MB=$($_.AllocatedBaseSize) used_MB=$($_.CurrentUsage)" }
W "DONE"
