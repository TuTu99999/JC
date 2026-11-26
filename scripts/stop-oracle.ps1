$ErrorActionPreference = 'Stop'
$releaseRoot = Split-Path $PSScriptRoot
Push-Location -LiteralPath $releaseRoot
try {
    & (Join-Path $releaseRoot '.venv\Scripts\python.exe') -m releasepass.oracle_runtime stop
    if ($LASTEXITCODE -ne 0) {
        throw 'Oracle card could not stop cleanly. Disconnect active card clients and try again.'
    }
} finally {
    Pop-Location
}
