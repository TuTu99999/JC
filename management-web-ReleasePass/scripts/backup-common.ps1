$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$script:ReleasePassRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$script:ReleasePassBackend = Join-Path $script:ReleasePassRoot 'backend'

function Get-RepositoryPath {
    param([Parameter(Mandatory)][string]$Path)

    if (-not [IO.Path]::IsPathRooted($Path)) {
        $Path = Join-Path $script:ReleasePassRoot $Path
    }
    $fullPath = [IO.Path]::GetFullPath($Path)
    $prefix = $script:ReleasePassRoot.TrimEnd('\', '/') + [IO.Path]::DirectorySeparatorChar
    if (-not $fullPath.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase)) {
        throw "Path must be inside the ReleasePass repository: $fullPath"
    }
    $current = $fullPath
    while ($current.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase)) {
        if (Test-Path -LiteralPath $current) {
            $item = Get-Item -LiteralPath $current -Force
            if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) {
                throw "Backup and restore paths cannot use symbolic links or junctions: $current"
            }
        }
        $current = Split-Path -Parent $current
    }
    return $fullPath
}

function Invoke-ReleasePassCli {
    param([Parameter(Mandatory)][string[]]$Arguments)
    Push-Location $script:ReleasePassBackend
    try {
        uv run --locked --no-python-downloads python -m app.cli @Arguments
        if ($LASTEXITCODE -ne 0) {
            throw "ReleasePass CLI failed: $($Arguments[0])"
        }
    } finally {
        Pop-Location
    }
}

function Invoke-ReleasePassCompose {
    param([Parameter(Mandatory)][string[]]$Arguments)
    Push-Location $script:ReleasePassRoot
    try {
        docker compose @Arguments
        if ($LASTEXITCODE -ne 0) {
            throw "Docker Compose failed: $($Arguments[0])"
        }
    } finally {
        Pop-Location
    }
}

function Open-ReleasePassBackupLock {
    $directory = Get-RepositoryPath '.backups'
    [IO.Directory]::CreateDirectory($directory) | Out-Null
    $path = Get-RepositoryPath (Join-Path $directory '.lock')
    return [IO.File]::Open($path, [IO.FileMode]::OpenOrCreate, [IO.FileAccess]::ReadWrite,
        [IO.FileShare]::None)
}

function Get-LocalBackupInfo {
    return (Invoke-ReleasePassCli -Arguments @('backup-info') | Out-String | ConvertFrom-Json)
}

function Copy-ReleasePassApks {
    param([Parameter(Mandatory)][string]$Source, [Parameter(Mandatory)][string]$Destination)
    $sourcePath = Get-RepositoryPath $Source
    $destinationPath = Get-RepositoryPath $Destination
    [IO.Directory]::CreateDirectory($destinationPath) | Out-Null
    if (-not (Test-Path -LiteralPath $sourcePath -PathType Container)) {
        return
    }
    foreach ($apk in Get-ChildItem -LiteralPath $sourcePath -Filter '*.apk' -File) {
        if ($apk.Name -cnotmatch '^([0-9a-f]{64})\.apk$') {
            throw "Unexpected file in APK storage: $($apk.Name)"
        }
        $expected = $Matches[1]
        $checked = Get-RepositoryPath $apk.FullName
        if ((Get-FileHash -LiteralPath $checked -Algorithm SHA256).Hash.ToLowerInvariant() -ne $expected) {
            throw "APK contents do not match the storage name: $($apk.Name)"
        }
        $target = Get-RepositoryPath (Join-Path $destinationPath $apk.Name)
        Copy-Item -LiteralPath $checked -Destination $target
        $apk.Name
    }
}
