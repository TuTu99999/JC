$ErrorActionPreference = 'Stop'
$releaseRoot = Split-Path $PSScriptRoot
Push-Location -LiteralPath $releaseRoot
try {
    & (Join-Path $releaseRoot '.venv\Scripts\python.exe') -m releasepass.oracle_runtime start --create
    if ($LASTEXITCODE -ne 0) {
        throw 'Oracle card runtime could not start. Check its local supervisor log.'
    }
} finally {
    Pop-Location
}
