param(
    [string]$BackupRoot = '.backups'
)

. (Join-Path $PSScriptRoot 'backup-common.ps1')

$lock = Open-ReleasePassBackupLock
$maintenanceChanged = $false
$remoteDump = $null
try {
    $info = Get-LocalBackupInfo
    if ($info.maintenance) {
        throw 'Maintenance is already enabled. Finish that operation before starting a backup.'
    }
    $storagePath = Get-RepositoryPath $info.apk_storage_dir
    $outputRoot = Get-RepositoryPath $BackupRoot
    $runId = [Guid]::NewGuid().ToString('N')
    $label = 'releasepass-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '-' + $runId
    $destination = Get-RepositoryPath (Join-Path $outputRoot $label)
    $archive = Join-Path $destination 'releasepass.dump'
    $storage = Join-Path $destination 'apk'
    $configuration = Join-Path $destination 'config'
    [IO.Directory]::CreateDirectory($configuration) | Out-Null

    Invoke-ReleasePassCli -Arguments @('maintenance', 'on')
    $maintenanceChanged = $true
    $remoteDump = "/tmp/releasepass-backup-$runId.dump"
    Invoke-ReleasePassCompose -Arguments @(
        'exec', '-T', 'db', 'pg_dump', '-U', 'releasepass', '-d', 'releasepass',
        '--format=custom', '--no-owner', '--no-privileges', '--file', $remoteDump
    )
    Invoke-ReleasePassCompose -Arguments @('exec', '-T', 'db', 'pg_restore', '--list', $remoteDump) | Out-Null
    Invoke-ReleasePassCompose -Arguments @('cp', "db:$remoteDump", $archive)
    $apks = @(Copy-ReleasePassApks -Source $storagePath -Destination $storage)
    Copy-Item -LiteralPath (Join-Path $script:ReleasePassRoot 'docker-compose.yml') -Destination $configuration
    Copy-Item -LiteralPath (Join-Path $script:ReleasePassBackend '.env.example') -Destination $configuration
    [ordered]@{
        format = 'releasepass.backup.v1'
        created_at = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
        alembic_revision = $info.alembic_revision
        audit_key_fingerprint = $info.audit_key_fingerprint
        archive_sha256 = (Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash.ToLowerInvariant()
        apk_files = $apks
        settings = [ordered]@{
            app_env = $info.app_env
            token_ttl_seconds = $info.token_ttl_seconds
            approval_ttl_seconds = $info.approval_ttl_seconds
            deployment_timeout_seconds = $info.deployment_timeout_seconds
            max_apk_bytes = $info.max_apk_bytes
        }
    } | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $destination 'manifest.json') -Encoding UTF8
    Write-Output $destination
} finally {
    try {
        if ($remoteDump) {
            Invoke-ReleasePassCompose -Arguments @('exec', '-T', 'db', 'rm', '-f', $remoteDump)
        }
    } finally {
        try {
            if ($maintenanceChanged) {
                Invoke-ReleasePassCli -Arguments @('maintenance', 'off')
            }
        } finally {
            $lock.Dispose()
        }
    }
}
