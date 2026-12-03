# DANTE: Gemini CLI as an external agent (free AI Studio key from keys.txt). Log: gemini-run.txt
$ErrorActionPreference = "Continue"
Set-Location $PSScriptRoot
$log = Join-Path $PSScriptRoot "gemini-run.txt"
"=== $(Get-Date) ===" | Out-File $log -Encoding utf8
if (-not (Get-Command gemini -ErrorAction SilentlyContinue)) {
    "Installing Gemini CLI (npm, free)..." | Tee-Object -FilePath $log -Append
    npm install -g @google/gemini-cli 2>&1 | Out-File $log -Append -Encoding utf8
    $env:Path = [Environment]::GetEnvironmentVariable("Path","User") + ";" + [Environment]::GetEnvironmentVariable("Path","Machine")
}
"gemini version:" | Out-File $log -Append -Encoding utf8
gemini --version 2>&1 | Out-File $log -Append -Encoding utf8
"--- DANTE run with agent gemini on proby\p5 ---" | Tee-Object -FilePath $log -Append
python -m dante run --agent gemini --project ..\proby\p5 --protect tests --test "python -m unittest discover -s tests" --task "Create roman.py with functions to_roman(n) and from_roman(s) for 1..3999 so that the tests in tests/ pass. Do not edit tests." 2>&1 | Out-File $log -Append -Encoding utf8
"DONE" | Tee-Object -FilePath $log -Append
