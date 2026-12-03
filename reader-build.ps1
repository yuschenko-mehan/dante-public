# DANTE writes its own Reader (vision). Tests in proby\reader\tests are the specification (written by Claude).
param([string]$only = "")
$ErrorActionPreference = "Continue"
Set-Location $PSScriptRoot
$log = Join-Path $PSScriptRoot "reader-build.txt"
"=== DANTE builds its Reader $(Get-Date -Format s) ===" | Out-File $log -Encoding utf8
$proj = "..\proby\reader"
$tasks = @(
  @{ name = "codeblocks"; test = "python -m unittest discover -s tests -p test_codeblocks.py";
     task = "Create codeblocks.py in the project root exactly as specified in the docstring of tests/test_codeblocks.py (Block dataclass, extract_blocks, name_from_context, collect). Python standard library only. Do not edit tests." },
  @{ name = "wsclient+cdp"; test = "python -m unittest discover -s tests -p test_cdp.py";
     task = "Create wsclient.py and cdp.py in the project root exactly as specified in the docstring of tests/test_cdp.py (RFC 6455 WebSocket client with masking, fragments, 16/64-bit lengths, ping->pong, Sec-WebSocket-Accept check; CDP list_tabs without any proxy, CDP.call skipping events, CDP.evaluate). tests/fake_cdp.py shows the server side. Python standard library only. Do not edit tests." },
  @{ name = "reader"; extra = @("--protect","cdp.py","--protect","codeblocks.py","--protect","wsclient.py","--protect","reader_js.py","--file","reader_js.py","--file","codeblocks.py","--file","cdp.py"); test = "python -m unittest discover -s tests -p test_reader.py";
     task = "Create reader.py in the project root exactly as specified in the docstring of tests/test_reader.py (CHAT_SITES, pick_tab, read_tab, save_files, main with argparse). Use the existing modules cdp.py, codeblocks.py and reader_js.py (do not change them; reader_js.py has the ready JavaScript). Python standard library only. Do not edit tests." }
)
foreach ($t in $tasks) {
  if ($only -and $t.name -ne $only) { continue }
  "`n--- task: $($t.name) ---" | Tee-Object -FilePath $log -Append
  $extra = @(); if ($t.extra) { $extra = $t.extra }
  python -m dante run --project $proj --protect tests --file README.md @extra --test $t.test --task $t.task 2>&1 | Out-File $log -Append -Encoding utf8
}
"`n--- all reader tests ---" | Out-File $log -Append -Encoding utf8
Push-Location $proj
python -m unittest discover -s tests 2>&1 | Out-File $log -Append -Encoding utf8
Pop-Location
"DONE" | Tee-Object -FilePath $log -Append
