# Update a Windows Hermes checkout and the portable desktop build.
# Fast-forwards the CLI git repo when the worktree is clean, then downloads the
# latest Hermes-desktop-*-win-unpacked.zip from that repo's GitHub Releases into
# %LOCALAPPDATA%\hermes\hermes-agent\apps\desktop\release\win-unpacked.
# The matching .sha256 asset is checked before the old folder is renamed.
# An existing folder is renamed to win-unpacked.bak-<timestamp>. Nothing under
# the Hermes config home (~/.hermes or HERMES_HOME) is read or deleted.

[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'

function Test-GitRepo([string]$Path) {
    return (Test-Path -LiteralPath (Join-Path $Path '.git'))
}

function Get-CliRepo {
    # scripts\windows is two directories under the repo root.
    $candidates = @()
    if ($env:HERMES_INSTALL) { $candidates += $env:HERMES_INSTALL }
    if ($env:LOCALAPPDATA) { $candidates += (Join-Path $env:LOCALAPPDATA 'hermes\hermes-agent') }
    if ($PSScriptRoot) { $candidates += (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)) }
    foreach ($candidate in $candidates) {
        if ($candidate -and (Test-GitRepo $candidate)) {
            return (Resolve-Path -LiteralPath $candidate).Path
        }
    }
    return $null
}

function Get-GitHubSlug([string]$Repo) {
    $url = git -C $Repo remote get-url origin 2>$null
    if ($url -match 'github\.com[:/]([^/]+)/([^/.\s]+)') {
        return "$($Matches[1])/$($Matches[2])"
    }
    return 'wonderjae/hermes-agent'
}

function Update-CliRepo([string]$Repo) {
    $dirty = git -C $Repo status --porcelain
    if ($dirty) {
        Write-Warning "CLI checkout has local changes. Skipping git pull (no reset, no clean): $Repo"
        return
    }
    Write-Host "Updating CLI checkout $Repo"
    git -C $Repo pull --ff-only
    if ($LASTEXITCODE -ne 0) {
        Write-Warning "git pull --ff-only failed. The desktop download still runs."
    }
}

function Get-LatestDesktopZip([string]$Slug, [string]$DestinationDir) {
    New-Item -ItemType Directory -Force -Path $DestinationDir | Out-Null
    Get-ChildItem -LiteralPath $DestinationDir -Filter 'Hermes-desktop-*-win-unpacked.zip*' -File -ErrorAction SilentlyContinue |
        Remove-Item -Force
    $gh = Get-Command gh -ErrorAction SilentlyContinue
    if ($gh) {
        & gh release download --repo $Slug --pattern 'Hermes-desktop-*-win-unpacked.zip' --pattern 'Hermes-desktop-*-win-unpacked.zip.sha256' --dir $DestinationDir --clobber
        if ($LASTEXITCODE -eq 0) {
            $found = Get-ChildItem -LiteralPath $DestinationDir -Filter 'Hermes-desktop-*-win-unpacked.zip' -File |
                Select-Object -First 1
            if ($found) { return $found.FullName }
        }
        Write-Warning "gh release download did not find the desktop zip. Trying the GitHub API."
    }
    $headers = @{ 'User-Agent' = 'hermes-windows-update'; 'Accept' = 'application/vnd.github+json' }
    $release = Invoke-RestMethod -Headers $headers -Uri "https://api.github.com/repos/$Slug/releases/latest"
    $asset = @($release.assets) | Where-Object { $_.name -like 'Hermes-desktop-*-win-unpacked.zip' } | Select-Object -First 1
    if (-not $asset) { throw "The latest release of $Slug has no Hermes-desktop-*-win-unpacked.zip asset." }
    $checksum = @($release.assets) | Where-Object { $_.name -eq ($asset.name + '.sha256') } | Select-Object -First 1
    if (-not $checksum) { throw "The latest release of $Slug has no SHA-256 checksum for $($asset.name)." }
    $out = Join-Path $DestinationDir $asset.name
    Invoke-WebRequest -Headers @{ 'User-Agent' = 'hermes-windows-update' } -Uri $asset.browser_download_url -OutFile $out
    Invoke-WebRequest -Headers @{ 'User-Agent' = 'hermes-windows-update' } -Uri $checksum.browser_download_url -OutFile ($out + '.sha256')
    return $out
}

function Assert-DesktopChecksum([string]$ZipPath) {
    $checksumPath = $ZipPath + '.sha256'
    if (-not (Test-Path -LiteralPath $checksumPath)) {
        throw "Refusing to replace the desktop folder: $checksumPath is missing."
    }
    $token = ((Get-Content -LiteralPath $checksumPath -Raw).Trim() -split '\s+')[0].ToLowerInvariant()
    if ($token -notmatch '^[0-9a-f]{64}$') {
        throw "Refusing to replace the desktop folder: $checksumPath is not a SHA-256 digest."
    }
    $actual = (Get-FileHash -Algorithm SHA256 -LiteralPath $ZipPath).Hash.ToLowerInvariant()
    if ($actual -ne $token) {
        throw "Refusing to replace the desktop folder: SHA-256 mismatch for $(Split-Path -Leaf $ZipPath)."
    }
}

function Install-DesktopZip([string]$ZipPath) {
    if (-not $env:LOCALAPPDATA) { throw 'LOCALAPPDATA is not set.' }
    $dest = Join-Path $env:LOCALAPPDATA 'hermes\hermes-agent\apps\desktop\release\win-unpacked'
    $parent = Split-Path -Parent $dest
    New-Item -ItemType Directory -Force -Path $parent | Out-Null
    if (Test-Path -LiteralPath $dest) {
        $item = Get-Item -LiteralPath $dest -Force
        if (-not $item.PSIsContainer) {
            throw "Refusing to replace ${dest}: it is a file, not the desktop folder."
        }
        $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
        $backupName = "win-unpacked.bak-$stamp"
        Rename-Item -LiteralPath $dest -NewName $backupName
        Write-Host "Renamed the previous desktop folder to $backupName"
    }
    New-Item -ItemType Directory -Force -Path $dest | Out-Null
    tar -xf $ZipPath -C $dest
    if ($LASTEXITCODE -ne 0) { throw "tar could not extract $ZipPath" }
    $exe = Join-Path $dest 'Hermes.exe'
    if (-not (Test-Path -LiteralPath $exe)) {
        throw "Extracted $ZipPath but Hermes.exe is not at the root of $dest"
    }
    Write-Host "Desktop build is at $dest"
}

$repo = Get-CliRepo
$slug = 'wonderjae/hermes-agent'
if ($repo) {
    Update-CliRepo $repo
    $slug = Get-GitHubSlug $repo
} else {
    Write-Warning "No git checkout found (HERMES_INSTALL, %LOCALAPPDATA%\hermes\hermes-agent, or this script's repo). Skipping git pull."
}

$temp = Join-Path ([System.IO.Path]::GetTempPath()) ("hermes-desktop-" + [guid]::NewGuid().ToString('n'))
try {
    $zip = Get-LatestDesktopZip $slug $temp
    Assert-DesktopChecksum $zip
    Install-DesktopZip $zip
} finally {
    if (Test-Path -LiteralPath $temp) {
        Remove-Item -LiteralPath $temp -Recurse -Force
    }
}
