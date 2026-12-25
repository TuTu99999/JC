param(
    [switch]$RestartBackend,
    # Graceful: the bridge drains requests and powers down every virtual card (flushes NVM).
    # Killing it instead orphans card simulators that keep their ports.
    [switch]$RestartBridge,
    [string]$CardRoot = 'D:\JavaCard',
    [string]$PgBin = 'D:\DevTools\PostgreSQL17\pgsql\bin'
)
$ErrorActionPreference = 'Stop'
$repo = Split-Path $PSScriptRoot -Parent
$runtime = Join-Path $repo '.runtime'
$python = Join-Path $repo 'backend\.venv\Scripts\python.exe'
$pythonw = Join-Path $repo 'backend\.venv\Scripts\pythonw.exe'
$statePath = Join-Path $runtime 'stack.json'
$originalMode = Test-Path -LiteralPath (Join-Path $runtime 'cutover.json')
if (-not (Test-Path -LiteralPath $python)) { throw 'Prepare backend dependencies first.' }
if (-not (Test-Path -LiteralPath (Join-Path $runtime 'integration.json'))) {
    throw 'Missing local configuration; follow docs/ORACLE_INTEGRATION.md.'
}
$owned = @{}
if (Test-Path -LiteralPath $statePath) {
    $saved = Get-Content -LiteralPath $statePath -Raw | ConvertFrom-Json
    foreach ($property in $saved.PSObject.Properties) { $owned[$property.Name] = $property.Value }
}
function Start-Owned([string]$Name, [string]$Executable, [string[]]$Arguments, [string]$WorkingDir) {
    $port = switch ($Name) { 'backend' {8001} 'bridge' {8766} 'web' {5173} }
    $marker = switch ($Name) {
        'backend' {'uvicorn app.main:app'}
        'bridge' {(Join-Path $repo 'tools\oracle_bridge')}
        'web' {(Join-Path $repo 'web\node_modules\vite\bin\vite.js')}
    }
    $listener = Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($listener) {
        $actual = Get-CimInstance Win32_Process -Filter "ProcessId = $($listener.OwningProcess)"
        $parent = if ($actual) { Get-CimInstance Win32_Process -Filter "ProcessId = $($actual.ParentProcessId)" }
        $registered = $owned.ContainsKey($Name) -and $actual -and (
            $actual.ProcessId -eq $owned[$Name] -or $actual.ParentProcessId -eq $owned[$Name])
        $fromLauncher = $parent -and $parent.ExecutablePath -eq $Executable
        if (-not $actual -or -not $actual.CommandLine.Contains($marker) -or -not ($registered -or $fromLauncher)) {
            throw "Port $port is owned by an unrecognized process. No process was stopped."
        }
        # Python venv pythonw.exe is a launcher; persist the real listener PID.
        $owned[$Name] = $actual.ProcessId
        $owned | ConvertTo-Json | Set-Content -LiteralPath $statePath -Encoding utf8
        $restart = ($Name -eq 'backend' -and $RestartBackend) -or ($Name -eq 'bridge' -and $RestartBridge)
        if (-not $restart) { return }
        if ($Name -eq 'bridge') {
            Set-Content -LiteralPath (Join-Path $runtime 'bridge.stop.request') -Value 'restart' -Encoding ascii
            $wait = 310  # matches the bridge's graceful-shutdown window
        } else {
            Stop-Process -Id $actual.ProcessId -ErrorAction Stop
            $wait = 10
        }
        $deadline = [DateTime]::UtcNow.AddSeconds($wait)
        do {
            $still = Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue
            if (-not $still) { break }
            Start-Sleep -Milliseconds 200
        } while ([DateTime]::UtcNow -lt $deadline)
        if ($still) { throw "$Name port did not close." }
        # The bridge exits only after its card runtimes stop; wait for the process too.
        Wait-Process -Id $actual.ProcessId -Timeout 30 -ErrorAction SilentlyContinue
    }
    $taskProcess = Start-Process -FilePath $Executable -ArgumentList $Arguments -WorkingDirectory $WorkingDir `
        -WindowStyle Hidden -RedirectStandardOutput (Join-Path $runtime "$Name.stdout.log") `
        -RedirectStandardError (Join-Path $runtime "$Name.stderr.log") -PassThru
    $deadline = [DateTime]::UtcNow.AddSeconds(45)
    do {
        $listener = Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($listener) {
            $actual = Get-CimInstance Win32_Process -Filter "ProcessId = $($listener.OwningProcess)"
            if ($actual -and ($actual.ProcessId -eq $taskProcess.Id -or $actual.ParentProcessId -eq $taskProcess.Id) -and $actual.CommandLine.Contains($marker)) {
                $owned[$Name] = $actual.ProcessId
                $owned | ConvertTo-Json | Set-Content -LiteralPath $statePath -Encoding utf8
                return
            }
            throw "Port $port was taken by another process during startup."
        }
        if ($taskProcess.HasExited) { throw "Service $Name exited before binding port $port. See .runtime logs." }
        Start-Sleep -Milliseconds 200
    } while ([DateTime]::UtcNow -lt $deadline)
    throw "Service $Name did not bind port $port."
}
function Wait-Health([string]$Url) {
    $deadline = [DateTime]::UtcNow.AddSeconds(45)
    do {
        try { Invoke-RestMethod -Uri $Url -TimeoutSec 2 | Out-Null; return } catch { }
        Start-Sleep -Milliseconds 300
    } while ([DateTime]::UtcNow -lt $deadline)
    throw "Service did not start: $Url. See .runtime logs."
}
function Start-DiagnosticProcess([string]$Component) {
    $name = "diagnostic-$Component"
    $entry = Join-Path $repo 'scripts\run_diagnostics.py'
    $matches = @(Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" | Where-Object {
        $_.CommandLine -and $_.CommandLine.Contains($entry) -and $_.CommandLine -match "(?:\s)$Component(?:\s|$)"
    })
    if ($matches.Count -and -not $RestartBackend) {
        $owned[$name] = $matches[-1].ProcessId
        return
    }
    if ($RestartBackend) {
        foreach ($candidate in $matches) {
            # Only processes running this checkout's exact entrypoint and component.
            Stop-Process -Id $candidate.ProcessId -ErrorAction SilentlyContinue
        }
    }
    $arguments = @('-B','-E',('"' + $entry + '"'),$Component,'--card-root',('"' + $CardRoot + '"'))
    $workerProcess = Start-Process -FilePath $pythonw -ArgumentList $arguments -WorkingDirectory (Join-Path $repo 'backend') `
        -WindowStyle Hidden -RedirectStandardOutput (Join-Path $runtime "$name.stdout.log") `
        -RedirectStandardError (Join-Path $runtime "$name.stderr.log") -PassThru
    $owned[$name] = $workerProcess.Id
}
& (Join-Path $PSScriptRoot 'dev-db.ps1') start -Port 55433 -PgBin $PgBin `
    -DataDir (Join-Path $runtime 'postgres\pgdata')
if ($LASTEXITCODE -ne 0) { throw 'Private PostgreSQL failed.' }
Push-Location (Join-Path $repo 'backend')
try {
    & $python -B -E -m alembic upgrade head
    if ($LASTEXITCODE -ne 0) { throw 'Migration failed.' }
    if (-not $originalMode) {
        & $python -B -E -m app.cli seed-dev
        if ($LASTEXITCODE -ne 0) { throw 'Seed failed.' }
    }
} finally { Pop-Location }
Start-Owned 'backend' $pythonw @('-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8001') `
    (Join-Path $repo 'backend')
Wait-Health 'http://127.0.0.1:8001/health'
Start-DiagnosticProcess 'worker'
Start-DiagnosticProcess 'collector'
$owned | ConvertTo-Json | Set-Content -LiteralPath $statePath -Encoding utf8
if ($originalMode) {
    Push-Location $CardRoot
    try {
        $slotCatalog = Join-Path $CardRoot 'data\oracle-cards\catalog.json'
        $originalSelected = -not (Test-Path -LiteralPath $slotCatalog)
        if (-not $originalSelected) {
            $originalSelected = (Get-Content -LiteralPath $slotCatalog -Raw | ConvertFrom-Json).active -eq 'original'
        }
        if ($originalSelected) {
            & (Join-Path $CardRoot '.venv\Scripts\python.exe') -B -E -m releasepass.oracle_runtime start
            if ($LASTEXITCODE -ne 0) { throw 'Original Oracle runtime failed.' }
        }
    } finally { Pop-Location }
    Start-Owned 'bridge' $pythonw @('-B','-E',(Join-Path $repo 'tools\oracle_bridge'),'--card-root',$CardRoot,'--transport','pcsc') $repo
} else {
    Start-Owned 'bridge' $pythonw @('-B','-E',(Join-Path $repo 'tools\oracle_bridge'),'--card-root',$CardRoot,'--create') $repo
}
Wait-Health 'http://127.0.0.1:8766/health'
if (-not $originalMode) {
    & $python -B -E (Join-Path $PSScriptRoot 'bootstrap_oracle_demo.py')
    if ($LASTEXITCODE -ne 0) { throw 'Card bootstrap failed.' }
}
$nodePath = (Get-Command node.exe -ErrorAction Stop).Source
Start-Owned 'web' $nodePath @((Join-Path $repo 'web\node_modules\vite\bin\vite.js'),'--port','5173','--strictPort') `
    (Join-Path $repo 'web')
Wait-Health 'http://127.0.0.1:5173'
Write-Output 'Web: http://127.0.0.1:5173'
Write-Output 'Backend: http://127.0.0.1:8001; Oracle bridge: http://127.0.0.1:8766'
Write-Output 'APDU monitor: http://127.0.0.1:8766/apdu-monitor (Admin login)'
Write-Output 'Approver card controls: http://127.0.0.1:5173/my-card'
Write-Output 'New accounts issue their own card at first login: http://127.0.0.1:5173'
Write-Output 'Approver deployment: http://127.0.0.1:5173/deployments'
Write-Output 'Local credentials and PIN: .runtime\DEMO_ACCESS.txt'
