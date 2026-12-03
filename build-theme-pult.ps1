# DANTE builds its new parts: theme.py (PowerShell-style colours + slider) and pult.py (inbox remote for Claude).
$ErrorActionPreference = "Continue"
Set-Location $PSScriptRoot
$log = Join-Path $PSScriptRoot "build-theme-pult.txt"
"=== DANTE builds theme + pult $(Get-Date -Format s) ===" | Out-File $log -Encoding utf8
$jobs = @(
  @{ name = "theme"; proj = "..\proby\theme";
     task = "Create theme.py in the project root exactly as specified in the docstring of tests/test_theme.py (PowerShell-style palette(level), WCAG luminance and contrast_ratio, slider helpers). Python standard library only. Do not edit tests." },
  @{ name = "pult"; proj = "..\proby\pult";
     task = "Create pult.py in the project root exactly as specified in the docstring of tests/test_pult.py (load_job, run_job, process_once, main with argparse). Python standard library only. Do not edit tests." }
)
foreach ($j in $jobs) {
  "`n--- $($j.name) ---" | Tee-Object -FilePath $log -Append
  python -m dante run --project $j.proj --protect tests --test "python -m unittest discover -s tests" --task $j.task 2>&1 | Out-File $log -Append -Encoding utf8
}
"DONE" | Tee-Object -FilePath $log -Append
