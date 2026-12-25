# Chạy một prompt trong CODEX_PROMPTS_3_ROLES.md bằng `codex exec` với cấu hình sandbox phù hợp repo.
# Dùng:  powershell -ExecutionPolicy Bypass -File scripts/codex-prompt.ps1 -Name BE1
#        powershell -ExecutionPolicy Bypass -File scripts/codex-prompt.ps1 -Name BE2 -Effort high
#        powershell -ExecutionPolicy Bypass -File scripts/codex-prompt.ps1 -Name FIX -PromptFile review-BE1.md
param(
    [Parameter(Mandatory = $true)][string]$Name,
    [string]$PromptFile,
    [ValidateSet('low','medium','high','xhigh')][string]$Effort = 'low'
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$logDir = Join-Path $root '.cache/codex'
New-Item -ItemType Directory -Force $logDir, (Join-Path $root '.cache/uv'), (Join-Path $root '.cache/npm') | Out-Null

if ($PromptFile) {
    $prompt = Get-Content -Raw -Encoding UTF8 $PromptFile
} else {
    $lines = Get-Content -Encoding UTF8 (Join-Path $root 'CODEX_PROMPTS_3_ROLES.md')
    $start = ($lines | Select-String -Pattern "^## $([regex]::Escape($Name)) " | Select-Object -First 1).LineNumber
    if (-not $start) { throw "Không tìm thấy prompt '## $Name' trong CODEX_PROMPTS_3_ROLES.md" }
    $body = @(); $fences = 0
    foreach ($line in $lines[$start..($lines.Count - 1)]) {
        if ($line -eq '```') { $fences++; if ($fences -eq 2) { break }; continue }
        if ($fences -eq 1) { $body += $line }
    }
    $prompt = $body -join "`n"
}

$env:UV_CACHE_DIR = Join-Path $root '.cache/uv'
$env:npm_config_cache = Join-Path $root '.cache/npm'
$env:PLAYWRIGHT_BROWSER_CHANNEL = 'msedge'
$uvPython = (Join-Path $env:APPDATA 'uv/python') -replace '\\', '/'
$toolsDir = (Join-Path $root 'tools') -replace '\\', '/'
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$log = Join-Path $logDir "$Name-$stamp.log"
$last = Join-Path $logDir "$Name-$stamp-last.md"

$promptPath = Join-Path $logDir "$Name-$stamp-prompt.md"
[IO.File]::WriteAllText($promptPath, $prompt, (New-Object Text.UTF8Encoding($false)))

# Gọi qua cmd để stdin/stdout/stderr chuyển hướng thuần (PowerShell 5.1 biến stderr của exe thành lỗi).
# Đường dẫn repo và uv python không có khoảng trắng nên không cần nháy bên trong lệnh.
if ("$root$uvPython$toolsDir" -match '\s') { throw 'Đường dẫn chứa khoảng trắng, cần sửa cách gọi cmd.' }
$ErrorActionPreference = 'Continue'
$cmdLine = "codex exec -c model_reasoning_effort=$Effort -s workspace-write -c sandbox_workspace_write.network_access=true " +
    "-c sandbox_workspace_write.writable_roots=['$uvPython','$toolsDir'] -C $root -o $last - < $promptPath > $log 2>&1"
cmd /c $cmdLine
Write-Output "Exit: $LASTEXITCODE"
Write-Output "Log: $log"
Write-Output "Kết luận của Codex: $last"
