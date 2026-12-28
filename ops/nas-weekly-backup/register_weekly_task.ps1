#requires -Version 5.1
<#
  인천성산교회 업무지시 — NAS 주간 백업을 Windows 작업 스케줄러에 등록(또는 해제)
  ============================================================================
  사용:
    powershell -NoProfile -ExecutionPolicy Bypass -File .\register_weekly_task.ps1 -ConfigPath .\config.json
    powershell -NoProfile -ExecutionPolicy Bypass -File .\register_weekly_task.ps1 -Unregister

  기본값: 매주 주일 02:00(교회 예배·업무 밖 시간), 로그인한 사용자 권한으로 실행.
  등록 후 확인: Get-ScheduledTask -TaskName 'ChurchTaskTalk-NAS-WeeklyBackup' | Get-ScheduledTaskInfo
  수동 시험:    Start-ScheduledTask -TaskName 'ChurchTaskTalk-NAS-WeeklyBackup'
#>
[CmdletBinding()]
param(
  [string]$TaskName = 'ChurchTaskTalk-NAS-WeeklyBackup',
  [string]$ConfigPath = (Join-Path $PSScriptRoot 'config.json'),
  [ValidateSet('Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday')]
  [string]$DayOfWeek = 'Sunday',
  [string]$At = '02:00',
  [switch]$Unregister,
  [switch]$RunAsSystem
)

$ErrorActionPreference = 'Stop'

if ($Unregister) {
  $existing = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
  if ($existing) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-Host "작업이 해제되었습니다: $TaskName"
  } else {
    Write-Host "등록된 작업이 없습니다: $TaskName"
  }
  exit 0
}

$sync = Join-Path $PSScriptRoot 'sync_to_nas.ps1'
if (-not (Test-Path -LiteralPath $sync)) { Write-Host "sync_to_nas.ps1 을 찾지 못했습니다: $sync"; exit 3 }
if (-not (Test-Path -LiteralPath $ConfigPath)) {
  Write-Host "config.json 이 없습니다: $ConfigPath"
  Write-Host "config.example.json 을 config.json 으로 복사한 뒤 값을 채워 주세요."
  exit 3
}
$ConfigPath = (Resolve-Path -LiteralPath $ConfigPath).Path

$argLine = "-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$sync`" -ConfigPath `"$ConfigPath`""
$action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $argLine -WorkingDirectory $PSScriptRoot
$trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek $DayOfWeek -At $At
$settings = New-ScheduledTaskSettingsSet `
  -StartWhenAvailable `
  -AllowStartIfOnBatteries `
  -DontStopIfGoingOnBatteries `
  -ExecutionTimeLimit (New-TimeSpan -Hours 6) `
  -MultipleInstances IgnoreNew

$existing = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($existing) { Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false }

if ($RunAsSystem) {
  $principal = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
  Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings -Principal $principal `
    -Description '인천성산교회 업무지시 첨부파일 주 1회 NAS 백업(추가 전용)' | Out-Null
} else {
  Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings `
    -Description '인천성산교회 업무지시 첨부파일 주 1회 NAS 백업(추가 전용)' | Out-Null
}

Write-Host "등록 완료: $TaskName"
Write-Host "  실행: 매주 $DayOfWeek $At"
Write-Host "  스크립트: $sync"
Write-Host "  설정: $ConfigPath"
Write-Host "확인: Get-ScheduledTask -TaskName '$TaskName' | Get-ScheduledTaskInfo"
