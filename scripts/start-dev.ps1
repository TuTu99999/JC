$ErrorActionPreference = 'Stop'
$releaseRoot = Split-Path $PSScriptRoot
Push-Location -LiteralPath $releaseRoot
try {
    & (Join-Path $releaseRoot '.venv\Scripts\python.exe') -m releasepass.dev
    if ($LASTEXITCODE -ne 0) {
        throw 'ReleasePass development services could not start.'
    }
} finally { Pop-Location }
