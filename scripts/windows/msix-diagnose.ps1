# Explain an MSIX / App Installer failure of 0x80070490 and point at the source installer.
# 0x80070490 is ERROR_NOT_FOUND: a package, a dependency, or the App Installer
# itself was not found. This script does not sign or repair the Store package.
$ErrorActionPreference = 'Continue'
Write-Host "MSIX 0x80070490 means Windows could not find a package or a dependency (ERROR_NOT_FOUND)."
Write-Host ""

$build = [Environment]::OSVersion.Version
Write-Host "Windows build: $($build.Major).$($build.Minor).$($build.Build)"
if ($build.Build -lt 22621) {
    Write-Host "The desktop package targets Windows 11 22H2 (build 22621) or newer."
}

$installer = Get-AppxPackage -Name Microsoft.DesktopAppInstaller -ErrorAction SilentlyContinue
if ($installer) {
    Write-Host "App Installer: $($installer.PackageFullName)"
} else {
    Write-Host "Microsoft.DesktopAppInstaller is missing. Repair 'App Installer' from the Microsoft Store, then retry."
}

Write-Host ""
Write-Host "If Add-AppxPackage still fails, install from source instead:"
Write-Host "  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\install.ps1"
Write-Host "Then open a new terminal. hermes is published under %LOCALAPPDATA%\hermes\bin."
Write-Host "A zip checkout can also run activate.cmd in the extracted folder."
