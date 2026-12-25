[CmdletBinding(SupportsShouldProcess = $true, ConfirmImpact = 'High')]
param(
    [Parameter(Mandatory)][string]$BackupPath
)

. (Join-Path $PSScriptRoot 'backup-common.ps1')

$backup = Get-RepositoryPath $BackupPath
$manifestPath = Get-RepositoryPath (Join-Path $backup 'manifest.json')
$manifest = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
if ($manifest.format -ne 'releasepass.backup.v1') {
    throw 'Unsupported ReleasePass backup format.'
}
$archive = Get-RepositoryPath (Join-Path $backup 'releasepass.dump')
if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash.ToLowerInvariant() -ne $manifest.archive_sha256) {
    throw 'Database archive SHA-256 differs from the manifest.'
}
if (-not $PSCmdlet.ShouldProcess('local ReleasePass database and APK storage', "Restore $backup")) {
    return
}
$lock = Open-ReleasePassBackupLock
$remoteDump = $null
$maintenanceChanged = $false
$restoreStarted = $false
$completed = $false
try {
    if (Get-NetTCPConnection -State Listen -LocalPort 8000 -ErrorAction SilentlyContinue) {
        throw 'Stop the ReleasePass API on port 8000 before restoring.'
    }
    $info = Get-LocalBackupInfo
    if ($info.alembic_revision -ne $manifest.alembic_revision) {
        throw 'The backup and target must use the same Alembic revision.'
    }
    if ($info.audit_key_fingerprint -ne $manifest.audit_key_fingerprint) {
        throw 'The configured AUDIT_KEY does not match the backup.'
    }
    $storage = Get-RepositoryPath $info.apk_storage_dir
    $runId = [Guid]::NewGuid().ToString('N')
    $stage = Get-RepositoryPath "$storage.restore-$runId"
    $old = Get-RepositoryPath "$storage.before-$runId"
    $expectedApks = @($manifest.apk_files)
    $stagedApks = @(Copy-ReleasePassApks -Source (Join-Path $backup 'apk') -Destination $stage)
    if (($expectedApks.Count -ne $stagedApks.Count) -or
        ((@($expectedApks | Sort-Object) -join ',') -cne (@($stagedApks | Sort-Object) -join ','))) {
        throw 'APK list differs from the backup manifest.'
    }
    if (-not $info.maintenance) {
        Invoke-ReleasePassCli -Arguments @('maintenance', 'on')
        $maintenanceChanged = $true
    }
    $remoteDump = "/tmp/releasepass-restore-$runId.dump"
    Invoke-ReleasePassCompose -Arguments @('cp', $archive, "db:$remoteDump")
    $restoreStarted = $true
    Invoke-ReleasePassCompose -Arguments @(
        'exec', '-T', 'db', 'pg_restore', '-U', 'releasepass', '-d', 'releasepass',
        '--clean', '--if-exists', '--single-transaction', '--no-owner', '--no-privileges', $remoteDump
    )
    if (Test-Path -LiteralPath $storage) {
        Move-Item -LiteralPath $storage -Destination $old
    }
    try {
        Move-Item -LiteralPath $stage -Destination $storage
    } catch {
        if ((Test-Path -LiteralPath $old) -and -not (Test-Path -LiteralPath $storage)) {
            Move-Item -LiteralPath $old -Destination $storage
        }
        throw
    }
    Invoke-ReleasePassCli -Arguments @('require-reconciliation')
    $completed = $true
    Write-Output 'Restore complete. A ReleasePass administrator must confirm quota and counter reconciliation.'
    if (Test-Path -LiteralPath $old) {
        Write-Output "Previous APK storage: $old"
    }
} finally {
    try {
        if ($remoteDump) {
            Invoke-ReleasePassCompose -Arguments @('exec', '-T', 'db', 'rm', '-f', $remoteDump)
        }
    } finally {
        try {
            if ($maintenanceChanged -and ($completed -or -not $restoreStarted)) {
                Invoke-ReleasePassCli -Arguments @('maintenance', 'off')
            }
        } finally {
            if ($restoreStarted -and -not $completed) {
                Write-Warning 'Restore did not complete. Maintenance remains enabled.'
            }
            $lock.Dispose()
        }
    }
}
