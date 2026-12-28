#requires -Version 5.1
<#
  인천성산교회 업무지시 — 주 1회 전체 첨부파일 NAS 백업 (Windows Task Scheduler 용)
  ============================================================================
  · 공유드라이브 「업무지시_자료」의 모든 첨부파일(전체 채팅방 · 직군/단체방 · 1:1 개인방 · 업무 첨부)을
    교회 NAS 의 단일 폴더로 복사합니다.
  · 원본(Google Drive)이 지워져도 NAS 파일은 절대 지우지 않습니다(추가 전용 · append-only).
  · 폴더 구조: [NAS_ROOT]\연-월\[방구분_방이름 또는 업무명]\[원본파일명]_[파일ID].[확장자]
  · 같은 파일이 바뀌면 기존 파일을 덮어쓰지 않고 ..._파일ID__v2.ext 처럼 새 버전으로 보관합니다.
  · 실행 로그: [logDir]\YYYYMMDD_HHMMSS.csv + 같은 이름의 .summary.txt
  · 관리자 토큰(manifestUrl)을 넣으면 backup.manifest 로 이번 주 첨부파일 목록과 대조해
    빠진 파일 0건을 검증하고, 빠진 파일이 있으면 종료 코드 2 로 끝냅니다.

  실행 예:
    powershell -NoProfile -ExecutionPolicy Bypass -File .\sync_to_nas.ps1 -ConfigPath .\config.json
    powershell -NoProfile -ExecutionPolicy Bypass -File .\sync_to_nas.ps1 -ConfigPath .\config.json -DryRun
#>
[CmdletBinding()]
param(
  [string]$ConfigPath = (Join-Path $PSScriptRoot 'config.json'),
  [switch]$DryRun
)

$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }

# ---------------------------------------------------------------------------
# 설정
# ---------------------------------------------------------------------------
if (-not (Test-Path -LiteralPath $ConfigPath)) {
  Write-Host "설정 파일이 없습니다: $ConfigPath"
  Write-Host "config.example.json 을 config.json 으로 복사한 뒤 값을 채워 주세요. (config.json 은 git 에 올리지 않습니다)"
  exit 3
}
try {
  $config = Get-Content -LiteralPath $ConfigPath -Raw -Encoding UTF8 | ConvertFrom-Json
} catch {
  Write-Host "설정 파일(JSON)을 읽지 못했습니다: $($_.Exception.Message)"
  exit 3
}

$isDryRun = [bool]$DryRun -or ($config.dryRun -eq $true)
$mode = if ($config.mode) { [string]$config.mode } else { 'local' }
$nasRoot = [string]$config.nasRoot
if ([string]::IsNullOrWhiteSpace($nasRoot) -or $nasRoot -match 'NAS-IP') {
  Write-Host "config.json 의 nasRoot 를 실제 NAS 폴더로 채워 주세요. (예: \\\\NAS이름\\backup\\업무지시_자료)"
  exit 3
}
$stagingDir = if ($config.stagingDir) { [string]$config.stagingDir } else { Join-Path $env:TEMP 'church-task-talk-nas-staging' }
$logDir = if ($config.logDir) { [string]$config.logDir } else { Join-Path $PSScriptRoot 'logs' }
if (-not (Test-Path -LiteralPath $logDir)) { New-Item -ItemType Directory -Path $logDir -Force | Out-Null }

$stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
$logCsv = Join-Path $logDir ("$stamp.csv")
$logSummary = Join-Path $logDir ("$stamp.summary.txt")
$logRows = New-Object System.Collections.Generic.List[object]

function Add-Log {
  param([string]$Action, [string]$RelativePath, [string]$TargetPath, [long]$Size = 0, [string]$Sha256 = '', [string]$Note = '')
  $logRows.Add([pscustomobject]@{
    timestamp    = (Get-Date).ToString('yyyy-MM-dd HH:mm:ss')
    action       = $Action
    source       = $RelativePath
    target       = $TargetPath
    sizeBytes    = $Size
    sha256       = $Sha256
    note         = $Note
  })
}

# ---------------------------------------------------------------------------
# 안전한 이름 만들기 (Windows/SMB 금지 문자 \ / : * ? " < > | 제거)
# ---------------------------------------------------------------------------
function ConvertTo-SafeSegment {
  param([string]$Text, [int]$MaxLength = 60, [string]$Fallback = '이름없음')
  if ([string]::IsNullOrWhiteSpace($Text)) { return $Fallback }
  $s = $Text
  $s = $s -replace '[\x00-\x1f\x7f]', ''
  $s = $s -replace '[\\/:*?"<>|]', '_'
  $s = $s -replace '\s+', ' '
  $s = $s.Trim().TrimEnd('.')
  if ($s -eq '') { $s = $Fallback }
  if ($s -match '^(?i)(con|prn|aux|nul|com[1-9]|lpt[1-9])$') { $s = '_' + $s }
  if ($s.Length -gt $MaxLength) { $s = $s.Substring(0, $MaxLength).Trim() }
  if ($s -eq '') { $s = $Fallback }
  return $s
}

function Split-FileName {
  param([string]$Name)
  $n = if ($Name) { $Name } else { 'file' }
  $dot = $n.LastIndexOf('.')
  if ($dot -gt 0 -and $n.Length - $dot -le 12) {
    return @{ Base = $n.Substring(0, $dot); Ext = $n.Substring($dot) }
  }
  return @{ Base = $n; Ext = '' }
}

function Get-Sha1Short {
  param([string]$Text)
  $sha1 = [System.Security.Cryptography.SHA1]::Create()
  try {
    $bytes = [System.Text.Encoding]::UTF8.GetBytes($Text)
    $hash = $sha1.ComputeHash($bytes)
    return (($hash | ForEach-Object { $_.ToString('x2') }) -join '').Substring(0, 10)
  } finally { $sha1.Dispose() }
}

function Get-Sha256File {
  param([string]$Path)
  try { return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() } catch { return '' }
}

function Ensure-Dir {
  param([string]$Path)
  if ($isDryRun) { return }
  if (-not (Test-Path -LiteralPath $Path)) { New-Item -ItemType Directory -Path $Path -Force | Out-Null }
}

# ---------------------------------------------------------------------------
# 관리자 백업 매니페스트(선택) — 첨부파일 메타데이터로 방 이름·파일ID·빠진 파일 대조
# ---------------------------------------------------------------------------
function Get-Manifest {
  param($cfg)
  if ([string]::IsNullOrWhiteSpace([string]$cfg.manifestUrl) -or [string]::IsNullOrWhiteSpace([string]$cfg.adminToken)) { return $null }
  if ([string]$cfg.manifestUrl -match '배포된_웹앱_ID' -or [string]$cfg.adminToken -match '여기에_') { return $null }
  $body = @{ action = 'backup.manifest'; token = [string]$cfg.adminToken } | ConvertTo-Json -Compress
  $res = Invoke-RestMethod -Method Post -Uri ([string]$cfg.manifestUrl) -ContentType 'text/plain;charset=utf-8' -Body $body -TimeoutSec 90
  if (-not $res.ok) { throw "backup.manifest 오류: $($res.code) / $($res.error)" }
  return $res.data
}

$manifest = $null
$manifestError = ''
try { $manifest = Get-Manifest $config } catch { $manifestError = $_.Exception.Message }

$manifestByDriveId = @{}
$manifestByRelPath = @{}
$manifestByNameSize = @{}
$manifestIds = New-Object System.Collections.Generic.HashSet[string]
if ($manifest -and $manifest.files) {
  foreach ($mf in $manifest.files) {
    if ($mf.driveFileId) { $manifestByDriveId[[string]$mf.driveFileId] = $mf }
    if ($mf.drivePath) {
      $dp = ([string]$mf.drivePath) -replace '/', '\'
      $dp = $dp -replace '^\s*[^\\]+\\', ''      # 맨 앞 '업무지시_자료\' 같은 루트 폴더 이름 제거
      $manifestByRelPath[$dp.ToLowerInvariant()] = $mf
    }
    $key = ([string]$mf.fileName) + '|' + [string]$mf.size
    if (-not $manifestByNameSize.ContainsKey($key)) { $manifestByNameSize[$key] = New-Object System.Collections.Generic.List[object] }
    $manifestByNameSize[$key].Add($mf)
    if ($mf.driveFileId) { [void]$manifestIds.Add([string]$mf.driveFileId) }
  }
}

# ---------------------------------------------------------------------------
# 원본 파일 목록 (local = Google 드라이브 데스크톱/RaiDrive 로 동기화된 폴더, rclone = 원격 목록+임시 다운로드)
# ---------------------------------------------------------------------------
$files = New-Object System.Collections.Generic.List[object]

if ($mode -eq 'rclone') {
  $rclone = if ($config.rcloneExe) { [string]$config.rcloneExe } else { 'rclone' }
  $remote = ([string]$config.rcloneRemote).TrimEnd('/')
  if ([string]::IsNullOrWhiteSpace($remote)) { Write-Host "rclone 모드에는 rcloneRemote 가 필요합니다."; exit 3 }
  $raw = & $rclone lsjson -R --files-only $remote 2>&1 | Out-String
  if ($LASTEXITCODE -ne 0) { Write-Host "rclone 목록 조회 실패: $raw"; exit 1 }
  $items = $raw | ConvertFrom-Json
  foreach ($it in $items) {
    if ($it.IsDir -eq $true) { continue }
    $rel = ([string]$it.Path) -replace '/', '\'
    $local = Join-Path $stagingDir $rel
    Ensure-Dir (Split-Path -LiteralPath $local -Parent)
    $remoteFile = $remote + '/' + ([string]$it.Path)
    if (-not $isDryRun) {
      & $rclone copyto $remoteFile $local 2>&1 | Out-Null
      if ($LASTEXITCODE -ne 0) { Add-Log 'error' $rel $local 0 '' 'rclone copyto 실패'; continue }
    }
    $mod = [DateTime]::UtcNow
    if ($it.ModTime) { try { $mod = [DateTimeOffset]::Parse([string]$it.ModTime).UtcDateTime } catch { } }
    $files.Add([pscustomobject]@{
      LocalPath  = $local
      Relative   = $rel
      Name       = if ($it.Name) { [string]$it.Name } else { Split-Path -Leaf $rel }
      Size       = [long]($it.Size)
      ModifiedUtc = $mod
      DriveId    = [string]$it.ID
      CreatedUtc = $mod
    })
  }
} else {
  $srcRoot = [string]$config.sourceRoot
  if ([string]::IsNullOrWhiteSpace($srcRoot) -or -not (Test-Path -LiteralPath $srcRoot)) {
    Write-Host "sourceRoot 폴더를 찾을 수 없습니다: $srcRoot"
    exit 3
  }
  $resolved = (Resolve-Path -LiteralPath $srcRoot).Path.TrimEnd('\', '/')
  $all = Get-ChildItem -LiteralPath $resolved -Recurse -File
  foreach ($f in $all) {
    $rel = $f.FullName.Substring($resolved.Length).TrimStart('\', '/')
    $files.Add([pscustomobject]@{
      LocalPath  = $f.FullName
      Relative   = $rel
      Name       = $f.Name
      Size       = [long]$f.Length
      ModifiedUtc = $f.LastWriteTimeUtc
      DriveId    = ''
      CreatedUtc = $f.CreationTimeUtc
    })
  }
}

# ---------------------------------------------------------------------------
# 경로 → 월 키 / 방·업무 폴더 이름
# ---------------------------------------------------------------------------
function Get-KstMonthKey {
  param([datetime]$Utc, [string]$FallbackMonth)
  try {
    $kst = $Utc.AddHours(9)
    return $kst.ToString('yyyy-MM')
  } catch {
    if ($FallbackMonth) { return (Get-Date).ToString('yyyy') + '-' + $FallbackMonth }
    return (Get-Date).ToString('yyyy-MM')
  }
}

function Resolve-TargetGroup {
  param([string]$Relative, [object]$File, [object]$Mf)
  $segs = $Relative -split '[\\/]'
  $monthKey = ''
  $group = ''

  if ($segs.Count -ge 3 -and $segs[0] -eq '단체창') {
    $mm = if ($segs[1] -match '^\d{1,2}$') { $segs[1].PadLeft(2, '0') } else { '' }
    if ($Mf -and $Mf.createdAt) { try { $monthKey = ([DateTimeOffset]::Parse([string]$Mf.createdAt)).UtcDateTime.AddHours(9).ToString('yyyy-MM') } catch { } }
    if (-not $monthKey) { $monthKey = Get-KstMonthKey $File.ModifiedUtc $mm }
    if ($mm -and $monthKey.Length -eq 7) { $monthKey = $monthKey.Substring(0, 5) + $mm }
    $group = '전체방_전체채팅방'
    return @{ MonthKey = $monthKey; Group = $group }
  }

  if ($segs.Count -ge 4 -and $segs[0] -eq '채팅방') {
    $roomKey = $segs[1]
    $mm = if ($segs[2] -match '^\d{1,2}$') { $segs[2].PadLeft(2, '0') } else { '' }
    if ($Mf -and $Mf.createdAt) { try { $monthKey = ([DateTimeOffset]::Parse([string]$Mf.createdAt)).UtcDateTime.AddHours(9).ToString('yyyy-MM') } catch { } }
    if (-not $monthKey) { $monthKey = Get-KstMonthKey $File.ModifiedUtc $mm }
    if ($mm -and $monthKey.Length -eq 7) { $monthKey = $monthKey.Substring(0, 5) + $mm }
    $prefix = '채팅방'
    $name = $roomKey
    if ($Mf) {
      if ([string]$Mf.roomType -eq 'direct') { $prefix = '1:1방' }
      elseif ([string]$Mf.roomType -eq 'group') { $prefix = '단체방' }
      elseif ([string]$Mf.roomType -eq 'all') { $prefix = '전체방' }
      if ($Mf.roomTitle) { $name = [string]$Mf.roomTitle }
    }
    if ($roomKey -match '^dm') { $prefix = '1:1방' }
    $group = (ConvertTo-SafeSegment $prefix 10 '채팅방') + '_' + (ConvertTo-SafeSegment $name 50 $roomKey)
    return @{ MonthKey = $monthKey; Group = $group }
  }

  if ($segs.Count -ge 4 -and $segs[0] -match '^\d{4}$' -and $segs[1] -match '^\d{2}$') {
    $monthKey = $segs[0] + '-' + $segs[1]
    $folder = $segs[2]
    $taskId = ''
    $title = ''
    if ($folder -match '^\d{4}-\d{2}-\d{2}_(t[0-9a-z]+)_?(.*)$') {
      $taskId = $Matches[1]
      $title = $Matches[2]
    } elseif ($folder -match '^\d{4}-\d{2}-\d{2}_(.+)$') {
      $title = $Matches[1]
    }
    if ($Mf) {
      if ($Mf.taskId) { $taskId = [string]$Mf.taskId }
      if ($Mf.taskTitle) { $title = [string]$Mf.taskTitle }
    }
    if ([string]::IsNullOrWhiteSpace($title)) { $title = $folder }
    $group = '업무_' + (ConvertTo-SafeSegment $title 45 '제목없음')
    if ($taskId) { $group = $group + '_' + (ConvertTo-SafeSegment $taskId 20 '') }
    return @{ MonthKey = $monthKey; Group = $group }
  }

  # 예상 밖 경로 — 날짜 폴더 기준 월 키, '기타_폴더' 로 모은다(빠지지 않게)
  $monthKey = Get-KstMonthKey $File.ModifiedUtc ''
  $firstDir = if ($segs.Count -ge 2) { $segs[0] } else { '기타' }
  $group = '기타_' + (ConvertTo-SafeSegment $firstDir 40 '자료')
  return @{ MonthKey = $monthKey; Group = $group }
}

function Find-ManifestRow {
  param([object]$File, [string]$Relative, [string]$Name, [long]$Size)
  if (-not $manifest) { return $null }
  if ($File.DriveId -and $manifestByDriveId.ContainsKey([string]$File.DriveId)) { return $manifestByDriveId[[string]$File.DriveId] }
  $norm = ($Relative -replace '/', '\').ToLowerInvariant()
  if ($manifestByRelPath.ContainsKey($norm)) { return $manifestByRelPath[$norm] }
  $key = $Name + '|' + [string]$Size
  if ($manifestByNameSize.ContainsKey($key) -and $manifestByNameSize[$key].Count -ge 1) { return $manifestByNameSize[$key][0] }
  return $null
}

# ---------------------------------------------------------------------------
# 복사 (추가 전용 · 덮어쓰기 금지 · 바뀐 파일은 새 버전으로 보존)
# ---------------------------------------------------------------------------
$countCopied = 0
$countVersioned = 0
$countSkipped = 0
$countErrors = 0
$bytesCopied = [long]0
$seenManifestIds = New-Object System.Collections.Generic.HashSet[string]
$seenTargets = New-Object System.Collections.Generic.HashSet[string]

foreach ($file in $files) {
  try {
    $mf = Find-ManifestRow -File $file -Relative $file.Relative -Name $file.Name -Size $file.Size
    if ($mf -and $mf.fileId) { [void]$seenManifestIds.Add([string]$mf.fileId) }
    if ($mf -and $mf.driveFileId) { [void]$seenManifestIds.Add([string]$mf.driveFileId) }

    $info = Resolve-TargetGroup -Relative $file.Relative -File $file -Mf $mf
    $monthKey = if ($info.MonthKey) { $info.MonthKey } else { (Get-Date).ToString('yyyy-MM') }
    $groupSeg = ConvertTo-SafeSegment ([string]$info.Group) 70 '기타'

    $fileId = ''
    if ($mf -and $mf.driveFileId) { $fileId = [string]$mf.driveFileId }
    elseif ($file.DriveId) { $fileId = [string]$file.DriveId }
    else { $fileId = 'local-' + (Get-Sha1Short ($file.Relative.ToLowerInvariant())) }
    $fileId = ConvertTo-SafeSegment $fileId 80 'id'

    $sp = Split-FileName $file.Name
    $baseName = ConvertTo-SafeSegment $sp.Base 100 'file'
    $ext = $sp.Ext
    if ($ext) { $ext = ($ext -replace '[\\/:*?"<>|]', '_') }
    $leaf = $baseName + '_' + $fileId + $ext
    if ($leaf.Length -gt 180) {
      $keep = [Math]::Max(10, 180 - ($fileId.Length + $ext.Length + 2))
      $leaf = $baseName.Substring(0, [Math]::Min($baseName.Length, $keep)) + '_' + $fileId + $ext
    }

    $targetDir = Join-Path (Join-Path $nasRoot $monthKey) $groupSeg
    $targetPath = Join-Path $targetDir $leaf
    $relTarget = $monthKey + '\' + $groupSeg + '\' + $leaf

    $srcHash = Get-Sha256File $file.LocalPath
    $action = 'copied'
    $note = ''
    if (Test-Path -LiteralPath $targetPath) {
      $same = $false
      try {
        $existing = Get-Item -LiteralPath $targetPath
        if ([long]$existing.Length -eq [long]$file.Size) {
          $existingHash = Get-Sha256File $targetPath
          if ($existingHash -and $srcHash -and $existingHash -eq $srcHash) { $same = $true }
        }
      } catch { $same = $false }
      if ($same) {
        $countSkipped++
        Add-Log 'skipped' $file.Relative $relTarget $file.Size $srcHash '이미 같은 파일이 있음'
        continue
      }
      # 가장 최근 버전(__vN) 찾기 — 그 버전과 같은 내용이면 건너뜀(변경 없을 때 매번 새 버전을 만들지 않게)
      $latestV = 1
      $latestPath = $targetPath
      $probe = 2
      while (Test-Path -LiteralPath (Join-Path $targetDir ($baseName + '_' + $fileId + '__v' + $probe + $ext))) {
        $latestPath = Join-Path $targetDir ($baseName + '_' + $fileId + '__v' + $probe + $ext)
        $latestV = $probe
        $probe++
      }
      if ($latestV -gt 1) {
        $latestSame = $false
        try {
          if ([long](Get-Item -LiteralPath $latestPath).Length -eq [long]$file.Size) {
            $latestHash = Get-Sha256File $latestPath
            if ($latestHash -and $srcHash -and $latestHash -eq $srcHash) { $latestSame = $true }
          }
        } catch { $latestSame = $false }
        if ($latestSame) {
          $countSkipped++
          Add-Log 'skipped' $file.Relative ($monthKey + '\' + $groupSeg + '\' + (Split-Path -Leaf $latestPath)) $file.Size $srcHash '이미 최신 버전과 같은 파일이 있음'
          continue
        }
      }
      # 바뀐 내용 — 기존 파일(과 이전 버전)은 그대로 두고 새 버전 파일명으로 보존
      $newV = $latestV + 1
      $vLeaf = $baseName + '_' + $fileId + '__v' + $newV + $ext
      $targetPath = Join-Path $targetDir $vLeaf
      $relTarget = $monthKey + '\' + $groupSeg + '\' + $vLeaf
      $action = 'versioned'
      $note = '원본이 바뀌어 기존 버전을 보존하고 새 버전으로 저장'
    }

    if (-not $isDryRun) {
      Ensure-Dir $targetDir
      [System.IO.File]::Copy($file.LocalPath, $targetPath, $false)   # overwrite=false: 덮어쓰지 않는다
      $copiedItem = Get-Item -LiteralPath $targetPath
      $copiedSize = [long]$copiedItem.Length
      if ($srcHash -eq '') { $srcHash = Get-Sha256File $targetPath }
    } else {
      $copiedSize = [long]$file.Size
    }

    if ($seenTargets.Contains($relTarget.ToLowerInvariant())) {
      Add-Log 'warning' $file.Relative $relTarget $copiedSize $srcHash '같은 대상 이름이 이번 실행에서 중복됨'
    }
    [void]$seenTargets.Add($relTarget.ToLowerInvariant())

    if ($action -eq 'versioned') { $countVersioned++ } else { $countCopied++ }
    $bytesCopied += $copiedSize
    Add-Log $action $file.Relative $relTarget $copiedSize $srcHash $note
  } catch {
    $countErrors++
    Add-Log 'error' ([string]$file.Relative) '' ([long]$file.Size) '' ([string]$_.Exception.Message)
  }
}

# ---------------------------------------------------------------------------
# 빠진 파일 대조(매니페스트가 있을 때) · 요약 · 로그 저장
# ---------------------------------------------------------------------------
$missing = New-Object System.Collections.Generic.List[object]
if ($manifest -and $manifest.files) {
  foreach ($mf in $manifest.files) {
    $id = if ($mf.driveFileId) { [string]$mf.driveFileId } else { [string]$mf.fileId }
    if ($id -and -not $seenManifestIds.Contains($id)) {
      $missing.Add([pscustomobject]@{ fileId = [string]$mf.fileId; driveFileId = [string]$mf.driveFileId; fileName = [string]$mf.fileName; roomTitle = [string]$mf.roomTitle; taskTitle = [string]$mf.taskTitle; roomType = [string]$mf.roomType; size = $mf.size })
    }
  }
}

$summaryLines = New-Object System.Collections.Generic.List[string]
$summaryLines.Add("실행 시각: " + (Get-Date).ToString('yyyy-MM-dd HH:mm:ss'))
$summaryLines.Add("모드: $mode" + $(if ($isDryRun) { ' (DRY-RUN — NAS 에 쓰지 않음)' } else { '' }))
$summaryLines.Add("NAS 루트: $nasRoot")
$summaryLines.Add("원본 파일: $($files.Count)개")
$summaryLines.Add("복사: $countCopied개 · 새 버전 보존: $countVersioned개 · 건너뜀(동일): $countSkipped개 · 오류: $countErrors개")
$summaryLines.Add("복사한 용량: $bytesCopied bytes ($([Math]::Round($bytesCopied / 1MB, 2)) MB)")
if ($manifest) {
  $summaryLines.Add("매니페스트: 첨부 $($manifest.count)개 (서버 기준) · 빠진 파일 $($missing.Count)개")
  if ($missing.Count -gt 0) {
    foreach ($m in $missing) { $summaryLines.Add("  - 빠짐: $($m.fileName) / 방: $($m.roomTitle) $($m.taskTitle) / fileId=$($m.fileId) driveId=$($m.driveFileId)") }
  }
} elseif ($manifestError) {
  $summaryLines.Add("매니페스트 오류: $manifestError")
} else {
  $summaryLines.Add('매니페스트: 설정 안 함 (개수 대조 생략)')
}
if ($isDryRun) {
  foreach ($row in $logRows) { Write-Host ("[DRY-RUN] {0,-9} {1} -> {2}" -f $row.action, $row.source, $row.target) }
}

try {
  $logRows | Export-Csv -LiteralPath $logCsv -NoTypeInformation -Encoding UTF8
  $summaryLines | Set-Content -LiteralPath $logSummary -Encoding UTF8
} catch { Write-Host "로그 저장 실패: $($_.Exception.Message)" }
foreach ($line in $summaryLines) { Write-Host $line }
Write-Host "로그: $logCsv"

if ($countErrors -gt 0) { exit 1 }
if ($missing.Count -gt 0) { exit 2 }
exit 0
