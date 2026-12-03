$ErrorActionPreference = "SilentlyContinue"
"=== OS ==="
$os = Get-CimInstance Win32_OperatingSystem
"$($os.Caption) $($os.Version) $($os.OSArchitecture)"
"=== CPU / RAM ==="
$c = Get-CimInstance Win32_Processor | Select-Object -First 1
$m = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB, 1)
"$($c.Name) cores=$($c.NumberOfCores) threads=$($c.NumberOfLogicalProcessors) RAM_GB=$m"
"=== GPU ==="
Get-CimInstance Win32_VideoController | ForEach-Object { "$($_.Name) driver=$($_.DriverVersion)" }
if (Get-Command nvidia-smi) { nvidia-smi --query-gpu=name,memory.total,memory.free,driver_version --format=csv }
"=== DISK C ==="
"free_GB=$([math]::Round((Get-PSDrive C).Free / 1GB, 1))"
"=== TOOLS ==="
foreach ($t in "python","git","node","npm","cargo","rustc","gcc","clang","cl","cmake","java","ollama","docker") {
  $cmd = Get-Command $t
  if ($cmd) { "${t}: FOUND $($cmd.Source)" } else { "${t}: missing" }
}
foreach ($t in @(@("python","--version"),@("node","--version"),@("cargo","--version"),@("rustc","--version"),@("git","--version"))) {
  if (Get-Command $t[0]) { & $t[0] $t[1] 2>&1 | Select-Object -First 1 }
}
"=== VISUAL STUDIO ==="
$vswhere = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
if (Test-Path $vswhere) { & $vswhere -latest -property displayName; & $vswhere -latest -property installationPath } else { "vswhere: missing" }
"=== ANDROID ==="
"ANDROID_HOME=$env:ANDROID_HOME"
"JAVA_HOME=$env:JAVA_HOME"
