# 주 1회 전체 첨부파일 → NAS 자동 백업 (Windows)

「인천성산교회 업무지시」의 첨부파일은 모두 교회 Google 공유드라이브의 `업무지시_자료` 폴더에 저장됩니다.
Apps Script(Google 서버)는 교회 NAS 에 직접 쓸 수 없기 때문에, 교회 PC(Windows)에서 **매주 한 번** 공유드라이브의
`업무지시_자료` 전체를 NAS 의 한 폴더로 복사하는 스크립트를 돌립니다.

- **대상**: 전체 채팅방 · 직군/단체방 · 1:1 개인방(`dm:*`) · 업무 첨부 — **모든 첨부파일**
- **방식**: 추가 전용(append-only). Google Drive 에서 파일이 지워져도 **NAS 파일은 절대 지우거나 덮어쓰지 않습니다.**
- **구조**: `[NAS_ROOT]\연-월\[방구분_방이름 또는 업무명]\[원본파일명]_[파일ID].[확장자]`
  - 예: `\\NAS\backup\업무지시_자료\2026-12\전체방_전체채팅방\주보_att1a2b3c4d.pdf`
  - 예: `...\2026-12\단체방_교역자방\회의자료_att9f8e7d6c5b.hwp`
  - 예: `...\2026-12\1:1방_김사무\사진_att0011223344.jpg` (개인방 이름은 관리자 기준 상대 이름)
  - 예: `...\2026-12\업무_주보접기_t20261229-ab12\시안_att77aa66bb55.png`
  - 바뀐 내용이 다시 올라오면 기존 파일을 덮어쓰지 않고 `..._파일ID__v2.ext`, `__v3` 처럼 **새 버전**으로 보관합니다.
  - Windows/SMB 금지 문자(`\ / : * ? " < > |`)는 `_` 로 바꿔 저장합니다.

## 파일

| 파일 | 역할 |
|---|---|
| `sync_to_nas.ps1` | 실제 백업 실행(작업 스케줄러가 매주 부름) |
| `config.example.json` | 설정 예시(가짜 값만). `config.json` 으로 복사해 실제 값 입력 |
| `register_weekly_task.ps1` | Windows 작업 스케줄러에 매주 일요일 02:00 등록/해제 |

> `config.json`, `logs/` 는 `.gitignore` 로 제외됩니다. **실제 IP·NAS 주소·계정·관리자 토큰을 저장소(공개 GitHub)에 올리지 마세요.**

## 준비물

1. **Windows 10/11 PC** (교회 PC, NAS와 같은 네트워크 또는 VPN)
2. 교회 공유드라이브가 PC에 보이는 방법 하나:
   - **Google 드라이브 데스크톱** (또는 RaiDrive)으로 공유드라이브를 `G:\` 등에 동기화 → `mode: "local"`, `sourceRoot` 지정
   - 또는 **rclone** 설치·`rclone config` 로 공유드라이브 연결 → `mode: "rclone"`, `rcloneRemote` 지정
3. NAS 공유 폴더 쓰기 권한 (SMB 경로 예: `\\NAS이름\backup\업무지시_자료`)
4. (권장) 관리자 초대 토큰 — 첨부파일 목록 대조(빠진 파일 0건 검증)와 방 이름 매핑에 사용

## 설정

```powershell
cd <저장소>\ops\nas-weekly-backup
Copy-Item .\config.example.json .\config.json
notepad .\config.json
```

- `mode`: `local` 또는 `rclone`
- `sourceRoot`: Google 드라이브 데스크톱으로 동기화된 `업무지시_자료` 폴더 경로 (local 모드)
- `rcloneRemote`: `gdrive:인천성산교회 행정 파일 공용/업무지시_자료` 처럼 rclone 원격 경로 (rclone 모드)
- `nasRoot`: NAS의 대상 폴더 (SMB UNC 경로 또는 드라이브 문자 경로)
- `manifestUrl`: 배포된 웹앱 주소(`…/exec`) — 비워 두면 대조 생략
- `adminToken`: 정광연 목사님의 관리자 초대 토큰(`#token=…` 의 값). **이 PC의 config.json 에만** 저장
- `dryRun`: `true` 면 NAS에 쓰지 않고 무엇을 복사할지/빠진 파일이 무엇인지만 기록

## 첫 시험 (dry-run)

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\sync_to_nas.ps1 -ConfigPath .\config.json -DryRun
```

- 콘솔과 `logs\YYYYMMDD_HHMMSS.csv`·`.summary.txt` 에서 `원본 파일 N개`, `복사/버전/건너뜀/오류`, `빠진 파일 0개` 를 확인합니다.
- 그 다음 `-DryRun` 없이 한 번 실행해 NAS 폴더에 `연-월\방구분_이름\파일_파일ID.ext` 가 생기는지 봅니다.
- 다시 실행했을 때 `건너뜀(동일)` 로만 끝나면 정상입니다(같은 파일을 또 복사하지 않음).

## 매주 자동 실행 등록

```powershell
# 매주 일요일 02:00 (기본)
powershell -NoProfile -ExecutionPolicy Bypass -File .\register_weekly_task.ps1 -ConfigPath .\config.json

# 다른 요일/시각
powershell -NoProfile -ExecutionPolicy Bypass -File .\register_weekly_task.ps1 -ConfigPath .\config.json -DayOfWeek Wednesday -At '21:00'

# 해제
powershell -NoProfile -ExecutionPolicy Bypass -File .\register_weekly_task.ps1 -Unregister
```

등록 후 확인:

```powershell
Get-ScheduledTask -TaskName 'ChurchTaskTalk-NAS-WeeklyBackup' | Get-ScheduledTaskInfo
Start-ScheduledTask -TaskName 'ChurchTaskTalk-NAS-WeeklyBackup'   # 바로 한 번 시험
```

> PC가 꺼져 있었으면 `StartWhenAvailable` 설정으로 다음에 켜졌을 때 한 번 실행됩니다. Google 드라이브 데스크톱이
> `sourceRoot` 를 최신으로 동기화한 뒤 실행되도록, 작업을 등록하기 전에 Google 드라이브 데스크톱이 로그인 시 자동 시작인지 확인하세요.
> NAS가 잠들어 있으면 첫 접속이 실패할 수 있으니, 필요하면 NAS에 접속한 상태에서 시험 실행해 보세요.

## 실행 결과(종료 코드)와 알림 점검

| 종료 코드 | 의미 | 할 일 |
|---|---|---|
| 0 | 정상 (오류 0 · 빠진 파일 0) | 없음 |
| 1 | 복사 중 오류가 1건 이상 | `logs\*.csv` 의 `action=error` 행 확인 (NAS 연결·권한·파일 잠김 등) |
| 2 | 매니페스트 대조에서 NAS에 없는 첨부가 있음 | `logs\*.summary.txt` 의 `빠짐:` 목록 확인 — Google 드라이브 데스크톱 동기화 지연이면 잠시 뒤 다시 실행 |
| 3 | 설정 파일·경로 문제 | `config.json` 의 `sourceRoot`/`nasRoot` 경로 확인 |

**실패 알림 점검 체크리스트** (매주 월요일 아침에 한 번):

- [ ] 작업 스케줄러 `마지막 실행 결과` 가 `0` 인지 (`Get-ScheduledTaskInfo` 의 `LastTaskResult`)
- [ ] `logs\` 에 이번 주 `YYYYMMDD_HHMMSS.csv` 와 `.summary.txt` 가 새로 생겼는지
- [ ] `.summary.txt` 에 `오류: 0개`, `빠진 파일 0개` 인지
- [ ] NAS 폴더에 이번 주 `연-월` 폴더가 생겼는지
- [ ] 실패했다면 `.csv` 의 `action=error` / `.summary.txt` 의 `빠짐:` 을 보고 위 표대로 조치

## 참고: 백업 대조용 서버 API (`backup.manifest`)

관리자 토큰으로만 호출되는 읽기 전용 API 입니다(락 없음). 첨부파일 메타데이터 행을 돌려줍니다.

```json
POST {action:"backup.manifest", token:"..."}
→ { ok:true, data:{ generatedAt, count, totalSize,
     files:[{ fileId, roomId, roomTitle, roomType, taskId, taskTitle, fileName, driveFileId,
              drivePath, mimeType, size, createdAt, updatedAt }] } }
```

`roomType` 은 `all` · `group` · `direct` · `task`(업무 첨부) 중 하나입니다. 스크립트는 이 목록과 이번 실행에서
본 파일을 `driveFileId`/상대 경로/파일명+크기로 대조해 **빠진 파일 0건**을 검증합니다.

## 되돌리기(복원) 팁

NAS는 원본 Google Drive와 별개의 사본입니다. 파일을 되찾을 때는 `연-월\방/업무` 폴더에서 원본 파일명(`파일ID` 앞부분)으로
찾으면 되고, 바뀐 파일은 `__v2`, `__v3` 로 함께 남아 있습니다. NAS에 복사만 하고 Google Drive의 원본을 지우는 정리 작업은
이 스크립트가 하지 않습니다.
