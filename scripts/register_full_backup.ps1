param([switch]$RunNow)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$pythonWindowless = Join-Path $projectRoot '.venv\Scripts\pythonw.exe'
$backupModule = Join-Path $projectRoot 'releasepass\full_backup.py'
if (-not (Test-Path -LiteralPath $pythonWindowless) -or -not (Test-Path -LiteralPath $backupModule)) {
    throw 'ReleasePass backup executable is missing.'
}
$account = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$taskName = 'ReleasePass-Full-Backup-21h'
$action = New-ScheduledTaskAction -Execute $pythonWindowless -Argument '-E -m releasepass.full_backup run --due' -WorkingDirectory $projectRoot
$dailyTrigger = New-ScheduledTaskTrigger -Daily -At '21:00'
$loginTrigger = New-ScheduledTaskTrigger -AtLogOn -User $account
$loginTrigger.Delay = 'PT1M'
$principal = New-ScheduledTaskPrincipal -UserId $account -LogonType Interactive -RunLevel Highest
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -WakeToRun -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 2) `
    -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 10) -Hidden
$description = 'Encrypted full ReleasePass backup at 21:00 daily. DB, Oracle NVM, APKs, runner, keys/config/source; verified restore and D/E copies. Runs as the signed-in Windows user without Codex.'
$existing = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
if ($existing -and $existing.Description -notlike '*ReleasePass*') {
    throw 'Refusing to replace an unrelated scheduled task.'
}
Register-ScheduledTask -TaskName $taskName -Action $action -Trigger @($dailyTrigger,$loginTrigger) `
    -Principal $principal -Settings $settings -Description $description -Force | Out-Null
Export-ScheduledTask -TaskName $taskName | Set-Content -LiteralPath (Join-Path $projectRoot 'data\full-backup-task.xml') -Encoding UTF8
if ($RunNow) { Start-ScheduledTask -TaskName $taskName }
$task = Get-ScheduledTask -TaskName $taskName
$info = Get-ScheduledTaskInfo -TaskName $taskName
[pscustomobject]@{TaskName=$task.TaskName;State=[string]$task.State;User=$task.Principal.UserId;LogonType=[string]$task.Principal.LogonType;NextRunTime=$info.NextRunTime.ToString('o')} | ConvertTo-Json -Compress
