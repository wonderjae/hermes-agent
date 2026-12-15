# Compile scripts/windows/hermes-launcher.cs into dist/windows/hermes.exe.
# The result is a shim that runs python -m hermes_cli.main. It does not freeze
# the agent. scripts/install.ps1 remains the full Windows install.
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$source = Join-Path $PSScriptRoot 'hermes-launcher.cs'
$outDir = Join-Path $root 'dist\windows'
New-Item -ItemType Directory -Force -Path $outDir | Out-Null
$out = Join-Path $outDir 'hermes.exe'

$candidates = @(
    "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe",
    "$env:WINDIR\Microsoft.NET\Framework\v4.0.30319\csc.exe"
)
$csc = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $csc) {
    $found = Get-ChildItem -Path "$env:WINDIR\Microsoft.NET" -Filter csc.exe -Recurse -ErrorAction SilentlyContinue |
        Select-Object -First 1
    if ($found) { $csc = $found.FullName }
}
if (-not $csc) {
    Write-Error "csc.exe was not found under $env:WINDIR\Microsoft.NET. Install the .NET Framework developer pack, or build this file on windows-latest."
}

& $csc /nologo /target:exe /out:$out $source
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Host "built $out"
Write-Host "This exe finds Python and the checkout. It does not replace scripts\install.ps1."
