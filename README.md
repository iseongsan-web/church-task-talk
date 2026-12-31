# 인천성산교회 업무지시 (교회 카톡형 업무지시 앱)

인천성산교회 교역자·직원(사무직원·관리직원)용 **모바일 카톡형 업무지시 메신저(PWA)** 입니다.
«교회 행정 도우미»(`iseongsan-web/church-admin-helper`)와는 **완전히 분리된** 새 저장소·새 시트 DB·새 Apps Script 프로젝트로 동작하며, 기존 행정 도우미는 건드리지 않습니다.

- **화면(공개 저장소)**: https://iseongsan-web.github.io/church-task-talk/
- **저장소**: https://github.com/iseongsan-web/church-task-talk (공개)
- **백엔드(Apps Script)**: 교회 Workspace 계정 `iseongsan@i-seongsan.or.kr` 프로젝트 「교회 업무지시 API」, 웹앱 `…/exec` 주소는 `app.js` 의 `DEFAULT_API_URL` 에 내장(공개 엔드포인트)
- **구성**: GitHub Pages 정적 PWA + Apps Script JSON API + Google 스프레드시트 DB(「교회 업무지시 DB」) + 교회 공유드라이브 첨부파일 폴더(`업무지시_자료`)
- 공개 저장소에는 **비밀 토큰·교역자·직원 실명·시트 ID·폴더 ID·관리자 토큰이 들어 있지 않습니다.**
- 운영 데이터(관리자 초대 링크·DB ID·폴더 ID·VAPID 키)는 저장소가 아닌 Apps Script ScriptProperties 와 `work/church-task-talk-deployment-2026-12-21.md` 에만 있습니다.

---

## 1. 기능

| 기능 | 내용 |
| --- | --- |
| **초대 링크 자동 로그인** | 교역자별 개인 초대 링크 `https://…#token=…` 를 한 번 열면 자동 로그인되고 기기에 유지됩니다. 주소의 `#token=…` 해시는 검증 전에 `history.replaceState` 로 지웁니다. **v1.7.2**: 토큰을 `localStorage` + `IndexedDB(wt_app_v1/auth)` + `Cache Storage(wt-auth-v1)` 삼중 미러로 보관하고, 부팅 때 가장 먼저 살아 있는 저장소에서 복구합니다. 일시적 오류로는 토큰을 지우지 않습니다(직접 로그아웃 또는 서버 `AUTH` 2회 확인 때만 삭제). |
| **카톡형 업무 목록** | 말풍선 대화 스레드(업무별), 안 읽음 배지, 첨부파일 주고받기(파일 카드·다운로드). **v1.7.3**: 사진 첨부는 말풍선 안에 **카톡형 사진 그리드**(1장: 큰 사진 · 2~4장: 2열 · 5장+: 3열)로 바로 보이고, 탭하면 **전체 화면 라이트박스**(1/4 카운터·이전/다음·원본 저장/열기)가 열립니다 |
| **대상자별 상태 추적** | 업무 지시 시 대상자 **다중 선택**. 대상자마다 `미확인 → 확인(읽음) → 진행중 → 완료`. 대상자가 업무를 열면 **자동으로 확인 처리**되고 읽은 시각이 남습니다. |
| **상태 이력** | 확인·진행·완료 시각, 시스템 메시지("김은혜 님이 업무를 완료했습니다.")가 대화방에 남습니다. 지시자/관리자는 다른 교역자의 상태를 되돌리거나 바꿀 수 있습니다. |
| **직군·업무 분류 (v1.2.0)** | 직군 `교역자(pastor)` · `사무직원(office)` · `관리직원(facility)`. 업무 분류는 `교역자` · `사무직원` · `관리직원` · `공통(common)`(분류를 고르지 않으면 대상자 직군에 맞춰 자동, 섞이면 공통). 기존에 등록된 교역자(`group` 빈 값)·기존 업무(`category` 빈 값)는 각각 교역자·공통으로 자동 호환 |
| **필터·조회** | `전체` · `내게 온 업무` · `내가 지시한 업무` · `미확인만 보기`, **직군 필터**(`전체` · `교역자` · `사무직원` · `관리직원`, 공통 업무는 모든 직군에 함께 표시), **대상자별 현황 탭**(교역자·직원별 상태 카운트 + 받은 업무 모아보기) |
| **재알림** | 미확인 대상자에게 한 명씩 또는 모두에게 다시 알림(`task.nudge`) |
| **파일 저장·NAS 백업 연계** | 첨부파일을 교회 공유드라이브 「인천성산교회 행정 파일 공용」 아래 `업무지시_자료/YYYY/MM/YYYY-MM-DD_<업무ID>_<제목>/파일명` 으로 저장. **모든 첨부는 예외 없이 `업무지시_자료` 공유드라이브에 저장** |
| **이중 파일 업로드 (v1.4.0)** | 한 번에 최대 **100개**, 파일당 최대 **1GB**. **10MB 이하**는 기존처럼 Apps Script 경유(`upload.simple`, 파일마다 요청 1개로 순차 전송 → 50MB 요청 한도 회피), **10MB 초과~1GB**는 Apps Script가 만든 **Google Drive API v3 Resumable Upload 세션 URL**에 브라우저가 **8MB 청크**를 공유드라이브로 **직접 PUT**(일시 오류 최대 3회 재시도) 후 `upload.complete` 가 폴더·세션 일치를 검증하고 첨부로 연결합니다. 파일 목록 스크롤·총 N개/용량 요약·전체 비우기, 진행률(`파일 3/12 · 42% · 공유드라이브 직접 업로드 중`), `beforeunload` 경고 |
| **채팅방 (v1.6.0 다중 방)** | 첫 번째 탭 「채팅방」이 기본 착지 화면. 카톡형 방 목록(전체 채팅방 고정 + 최근순, 아바타 전체·단체·1:1, 인원·미리보기·시각·안 읽음 배지). **＋ 채팅방**(교역자 이상만)으로 단체방(이름 + `부교역자`·`사무직원`·`관리직원` 원터치 프리셋 + 멤버 선택)과 **1:1 개인방**(정규 id `dm:{작은id}_{큰id}` 중복 불가)을 만든다. 방 안: `‹` 목록으로, 방 이름·인원 헤더, 멤버 ⋯ 설정(이름·멤버 추가/제외·보관/복원). 모든 방의 메시지·첨부·읽음은 기존 `메시지`·`첨부파일`·`읽음` 시트의 `taskId` 열에 roomId 를 넣어 재사용(다른 시트 스키마 변경 없음). 'group' = 전체 채팅방(기존 단체창 100% 호환), 첨부는 전체 `단체창/월/` · 그 밖의 방 `채팅방/{roomId}/월/`. **권한 규칙(Code.gs 실제 동작)**: ① 방 내용(`group.get/poll/post/read`·`file.get`·`file.thumbs`·업로드·`task.assign`·`notice.list`)은 **그 방 멤버만** 가능(관리자라도 비회원 방은 FORBIDDEN, `rooms.list` 에도 보이지 않음). ② 방 설정 변경(`room.update` — 이름·멤버·보관/복원)은 **관리자(isAdmin)·만든 사람·그 방에 속한 교역자 이상**(관리자는 비회원 방이어도 변경 가능). ③ 공지 작성·수정·고정 해제·삭제(`notice.create/update/unpin/delete`)는 **관리자(isAdmin)만** — 서버가 방 멤버 여부를 따로 확인하지 않으므로 관리자는 비회원 방 공지도 쓸 수 있지만, 읽기(`notice.list`)와 화면은 그 방 멤버만 볼 수 있음. ④ 채팅방 만들기(`room.create`)는 교역자 이상. 푸시는 그 방의 다른 활성 멤버에게만(roomId 딥링크). |
| **일정 (v1.6.0)** | `일정` 탭 — 월간 달력(이전/다음 달·오늘·요일 행) + 선택한 날의 일정 카드 + 다가오는 주요일정. 교회 통합 캘린더(`CalendarApp`, 설정 `calendarId` — 기본값은 교회 통합 캘린더 ID) 주요일정(주황 점)과 내가 볼 수 있는 **업무 마감일**(파랑 점, 누르면 업무 대화방)을 함께 표시. Calendar 권한이 아직 없거나 캘린더를 찾지 못해도 오류 없이 `connected:false` + 「교회 통합 캘린더 연동 전에는 업무 마감 일정만 표시돼요」로 부드럽게 폴백. 일정 결과는 `CacheService` 5분 캐시, `calendar.list` 는 읽기 전용(락 없음). |
| **행정도우미 바로가기 (v1.6.0)** | 일정 헤더의 **「행정도우미 ↗」** 버튼과 설정 탭 「바로가기」가 교회 행정 도우미(`https://iseongsan-web.github.io/church-admin-helper/`, 설정 `adminHelperUrl` 로 관리자 수정 가능)를 새 창(`target=_blank rel=noopener noreferrer`)으로 연다. 토큰·비밀값은 저장소에 없다. |
| **업무로 배정 (v1.6.0)** | 채팅방 메시지에서 바텀 시트로 제목(본문 앞 40자 자동)·지시 내용·대상자(그 방 멤버를 미리 선택 — 1:1방은 상대 1명)·분류(대상자 직군 자동)·마감일을 정해 **파생 업무**(`업무.originMessageId` = 원본 메시지)를 만듭니다. 원본 메시지 아래 **진행 배지**(대상자별 상태·모두 완료·「대화방 열기」)는 읽을 때마다 서버가 살아있는 상태로 집계하며, 열람 권한(`canOpen`: 관리자·작성자·대상자)도 서버가 정합니다. 파생 업무 대화방에는 「채팅방에서 배정」 표시와 「채팅방 원본 보기」 링크(`originRoomId`)가 있습니다. 보관·삭제된 파생 업무는 배지에서 빠집니다 |
| **교역자 이상 작성·배정 (v1.6.0)** | `isLeader_ = isAdmin || group==='pastor'`. `task.create`·`task.assign` 은 교역자 이상만(사무·관리직원은 FORBIDDEN), 사무·관리직원도 단체창 글쓰기(`group.post`)·대상 업무 댓글(`task.comment`)·본인 상태 변경(`task.status`)은 할 수 있습니다(＋ 버튼은 교역자 이상에게만) |
| **유동 근무 (v1.6.0)** | 업무 시간 **화~토 09:30~17:30 · 주일 08:00~20:00 (월 휴무)**. 관리직원은 기본 **유동**(`설정.facilityFlexHours='Y'` — 업무 시간과 무관하게 언제든 사용, 알림도 즉시), 교역자·사무직원은 공통 시간. 직원 정보 수정에서 개인별 `교역자.flexHours`(`''` 자동 / `'Y'` 유동 / `'N'` 공통)로 따로 정할 수 있고, 유동 근무자는 설정 화면에 「유동 근무시간」 배지가 붙습니다 |
| **속도·동시성 (v1.6.0)** | 캐시 최우선 렌더링 + **낙관적 UI**(`메시지.clientMsgId` 멱등: 임시 말풍선 → 서버 ID 교체, 실패 시 빨간 말풍선 + 「다시 보내기」/아웃박스). 폴링은 `document.hasFocus()` 기준 **포커스 4초 / 비포커스 8초 / 숨김 60초**. 읽기 API(`group.poll`·`task.poll`·`upload.list`·`upload.resume`·`sync`)는 `LockService` 없이 동작(`task.poll` 은 쓰기 0 — 열람 확인 처리 없음), `CacheService` 90KB 청크 스냅샷 캐시(`cachePutBig_`/`cacheGetBig_`), 웹 푸시 발송은 락 **밖**으로 옮기고 상태 기록만 짧게 다시 잠급니다 |
| **백그라운드 업로드 큐 (v1.6.0)** | 대화방·단체창에서는 전송 버튼을 누르면 메시지가 먼저 나가고 파일은 큐로 올라갑니다 — 업로드 중에도 계속 채팅·다른 메시지 전송 가능, 상단 전역 배지 `📎 업로드 N건 · P%`, 실패한 파일만 「남은 파일 다시 시도」. 50MB 이하 파일은 IndexedDB(`wt_uploads_v1`)에 Blob 을 저장해 새로고침 후 자동 복원, 큰 파일은 `upload.list`/`upload.resume` 으로 재선택 안내 배너. 7일 지난 pending 세션은 자동 `expired` 정리(정원 누수 방지) |
| **자동 업데이트·버전 표시 (v1.5.0)** | Service Worker `church-task-talk-v18`(v1.8.0) — 앱 핵심 파일(HTML·JS·CSS·manifest)은 **network-first**(오프라인일 때만 캐시)라 배포 즉시 최신 화면을 받습니다. `register('./sw.js', {updateViaCache:'none'})`, 페이지 진입·화면 복귀(`visibilitychange`)마다 `reg.update()`, 새 워커 활성화(`controllerchange`) 시 **한 번 자동 새로고침**(30초 가드·업로드 중 보류). 자산 URL `?v=1.8.0`, 상단·설정·새 업무 화면·관리자 시스템 정보에 `v1.8.0` 표시. v1.6.0 알림(`view:'group'`) 클릭은 `?view=group&roomId=<방 id>` 로 그 채팅방을 바로 엽니다(`sw.js` `notificationclick` → `openGroup` + `roomId`) |
| **빠른 지시 보내기 (v1.5.0)** | `task.create` 가 시트별 **한 번의 setValues**(대상자·메시지·알림 배치)로 쓰고, 응답에 목록 요약(`task`)과 대화방 상세(`detail`)를 함께 돌려줍니다 → 프런트가 `task.get`·전체 `sync` 재호출 없이 대화방을 바로 열고 목록에 끼워 넣습니다. 버튼 즉시 「지시 보내는 중…」·비활성(중복 클릭 1회), 실패 시 작성 화면 유지 |
| **경량 동기화 (v1.5.0)** | `CacheService`+ScriptProperties `WT_DATA_VERSION` — 모든 쓰기 성공 시 버전을 올리고, `sync` 에 `since=<버전>` 을 보내면 바뀐 게 없을 때 시트를 읽지 않고 `{unchanged:true, dataVersion}` 만 즉시 돌려줍니다. 폴링 간격은 `document.hasFocus()` 기준 **포커스 4초 / 비포커스 8초 / 숨김 60초**(v1.7.9: 같은 폴링이 진행 중이면 새 요청 없이 그 응답을 기다리고, 업무 대화방·채팅방을 보고 있지 않을 때는 그 폴링을 하지 않음), 창 포커스·인터넷 복귀·화면 복귀 시 즉시 동기화, 상단 **↻ 새로고침** 버튼 |
| **계정 전환 가드 (v1.5.0)** | 이미 다른 계정으로 로그인된 기기에서 `#token=` 초대 링크를 열면 **「지금 [김은혜] 계정으로 로그인되어 있습니다. [박준호] 계정으로 전환할까요?」** 확인 창을 띄우고, 취소하면 기존 세션 유지(잘못된 링크도 로그아웃하지 않음) |
| **PC·모바일 초대 보내기 (v1.5.0)** | 교역자·직원 관리에서 **💬 카톡용 문구 복사**(이름·직분+링크+앱 주소+순수 초대 코드), **🔗 초대 링크 복사**, **# 초대 코드 복사**, **📤 공유하기**(Web Share), **보기·직접 복사** 창. 클립보드 API → textarea+execCommand 폴백 → 둘 다 막히면 수동 복사 창. 다른 사람 초대는 `<a href>` 링크를 쓰지 않습니다 |
| **웹 푸시(PWA)** | Service Worker + `PushManager` 구독, Apps Script가 **VAPID(ES256) 서명 + RFC 8291 aes128gcm 암호화**를 직접 계산해 발송 |
| **방해금지 시간** | 교역자별 야간 억제(기본 22:00~07:00) + 예배 시간 억제(주일 낮·저녁, 수요, 금요 — 관리자가 편집). 억제 중 알림은 대기했다가 시간이 끝나면 5분 주기 트리거가 모아서 발송 |
| **업무 시간 제한** | `Asia/Seoul` 기준 **화~토 09:30~17:30 · 주일 08:00~20:00 · 월요일 휴무**. 관리자·**유동 근무자**(관리직원 기본, 또는 개인 `flexHours='Y'`)·직군이 아닌 일반 교역자·직원은 업무 시간에만 업무·알림을 보고(시간 밖에는 「지금은 업무 시간이 아니에요」 안내 화면 + 다음 시작 시각), 비업무 시간에 쌓인 알림은 5분 트리거가 업무 시간이 열리면 발송합니다. **관리자(isAdmin)는 업무 시간과 무관하게** 항상 작성·열람 가능(시간 밖에는 상단 안내 배지) |
| **복수 관리자** | `isAdmin` 교역자는 여러 명일 수 있습니다(관리자 추가·해제, 활성 관리자 최소 1명 보장). 관리자 전원이 전체 업무 작성·열람·상태 변경·관리 기능을 같게 가집니다. |
| **알림함** | 앱 안 알림 목록(읽음 처리), 앱을 열고 있을 때도 새 알림을 로컬 알림으로 표시(웹 푸시 미지원 브라우저의 대체) |
| **관리자** | 교역자·직원 추가(이름·직군·직분·관리자 권한)·초대 링크 복사·카톡용 문구·링크 재발급·정보(이름/직군/직분) 수정·비활성화·완전 삭제, 예배 시간 억제 구간 편집, 자료 폴더 이름 변경, VAPID/릴레이 상태 보기 |

## v1.8.0 변경 사항

| 기능 | 내용 |
| --- | --- |
| **업무일지·교적 연동 1차 MVP (v1.8.0)** | 상단 바 **「일지」**(`#topBarWorklog`) · `설정 → 바로가기 → 📝 업무일지`(`#settingsWorklogLink`)에서 업무일지 목록·작성(임시저장·제출)·상세·수정·취소·성도 정정·성도별 목회 이력을 씁니다. 업무일지·교적·목회이력·상담 상세는 브라우저 저장소가 아닌 `state.worklog` 메모리에만 둡니다. 하단 6탭과 `NAS ↗`·`행정도우미 ↗` 는 그대로입니다. 스키마·API·정책은 아래 「v1.8.0 업무일지·교적 연동 1차 MVP」 절 참고 |
| **격리된 새 시트 10개 (v1.8.0)** | 기존 12개 시트(`SHEETS`)는 0열 변경. `WORKLOG_SHEETS`(교적·업무일지·업무일지항목·일지교적연결·목회이력·감사로그·일지권한·일지버전·일지요청키·결재)는 처음 쓰일 때 지연 생성되고 `CacheService` 스냅샷 캐시에 넣지 않습니다. `교적` 시트는 배포 시점에 비어 있습니다(실제 교우명부 이관은 별도 승인 후) |
| **상담 상세 제한 저장소 (v1.8.0)** | 상담 상세는 메인 DB 에 넣지 않고 ScriptProperty `WORKLOG_RESTRICTED_DB_ID` 가 가리키는 **별도 스프레드시트**의 「상담상세보안」 시트에만 저장합니다. 편집기에서 `setupWorklogRestrictedDb()` 를 한 번 실행해 만들며, 미설정·열람 불가 시 fail-closed(`DETAIL_UNAVAILABLE` · `NOT_FOUND_OR_DENIED`)입니다 |
| **정책 4가지 (v1.8.0)** | ① 교구·속회 이동 전(과거) 목회이력은 담임목사·행정목사만 ② 결재 완료된 일지 수정 시 기존 결재 유지(`approval_preserved: true`) · `version` +1 · 사유 필수 ③ 감사로그·백업 보존 3년(1095일) ④ `member_id` 불변 PK — 이름으로 대체·자동 매칭하지 않음 |
| **배포 (v1.8.0)** | `gas-backend/Code.gs` 서버 1.8.0 → **Apps Script 새 버전(16) 재배포 필요** + GitHub Pages `main`. `app.js` `APP_VERSION 1.8.0` · `index.html` `?v=1.8.0` · `sw.js` `SW_VERSION 1.8.0` · `CACHE_NAME church-task-talk-v18`(`wt-auth-v1` · `wt-thumb-v1` 보존). 새 시트는 지연 생성(기존 12개 시트 스키마 0열 변경). 전체 시험 **2,245/2,245 통과**(v180 93 + v180 UI 29 포함) |

## v1.8.1 변경 사항 (draft · `feat/worklog-scope-admin` — 아직 배포 안 함)

> 사용자 요청: **「담당 부서 교구는 수정이 가능하도록 설정할 수 있게해줘」** · **「내 정보에서 담당 부서 교구 를 입력하도록 해줘」**

| 기능 | 내용 |
| --- | --- |
| **관리자: 일지 담당 부서·교구 설정 (`worklog.scopes.list` · `worklog.scopes.update`)** | `설정 → 관리자 → 📋 일지 담당 부서·교구 설정`(`data-action="wl-scopes-open"` · 업무일지 목록의 `⚙ 일지 담당 부서·교구 설정`) — **관리자(isAdmin='Y')에게만 보입니다.** 활성 교역자·직원마다 현재 `일지권한`(SCOPES) 배지(전체 열람·과거이력·대교구·교구·속회·부서·미설정=본인만)를 보여 주고, 탭하면 **대교구·교구·속회·담당 부서**(쉼표 구분 + 교적의 서로 다른 값 선택 칩)와 **전체 교적 열람(view_all)** · **과거(이동 전) 목회이력 열람(view_past_history)** 토글을 편집합니다. 저장 결과는 서버가 확인한 뒤에만 화면에 반영하고, 실패하면 오류 문구·토스트를 보여 줍니다. 가상 교적이 비어 있으면 선택 칩 없이 자유 입력만 보입니다. |
| **권한·검증 규칙** | 두 엔드포인트 모두 `isAdmin='Y'` 만 통과(`wlRequireScopeAdmin_` — 비관리자는 `FORBIDDEN`). 대상 `user_id` 는 `MEMBERS` 에 있어야 합니다(`NOT_FOUND`). 목록 입력은 쉼표(전각 쉼표·줄바꿈 포함)·배열을 받아 앞뒤 공백 제거·중복 제거 후 쉼표로 저장하고, **제어문자 및 수식 주입(`=`, `+`, `-`, `@` 로 시작)**·항목 40자 초과·40개 초과는 `BAD_REQUEST` 로 거부하며 부분 저장은 트랜잭션 보상 롤백합니다. `delegated_member_ids` 는 영문·숫자·`_`·`-` 형식만(생략하면 기존 값 유지). `view_all`·`view_past_history` 부여는 관리자만 가능하고 `SCOPE_UPDATE` 감사로그에 **before/after JSON diff**(`meta_json`: before·after·changed)를 남깁니다. `일지권한`·`일지표시설정` 은 `CacheService` 스냅샷 캐시에 넣지 않습니다(요청 안 `_wlTableCache` 만). `depts` 에 `교역자`·`사무직원`·`관리직원` 같은 직군 공통 라벨이 들어 있으면 저장은 하되 `warnings`(`DEPT_BROAD_GROUP`)로 「교구별로 나누려면 ‘교역자’ 같은 공통 라벨은 비워 두세요」를 안내합니다. |
| **본인: 설정 → 내 정보 `담당 부서 · 교구` (`profile.assignment.get` · `profile.assignment.update`)** | 로그인한 누구나 `내 정보` 바로 아래 카드(`#myAssignmentCard` · `#myDeptInput` · `#myParishInput`)에서 **업무일지에 표시될 담당 부서·교구 이름**을 저장합니다. 새 격리 시트 **`일지표시설정`**(WORKLOG_SHEETS.PROFILE: user_id·display_dept·display_parish·updated_at·updated_by)에만 저장하며 기존 12개 시트(교역자 17열 포함)는 그대로입니다. 비워 두면 일지권한의 첫 값(또는 직군)으로 보입니다. 안내 문구: `성도 검색·열람 권한은 관리자가 「일지 담당 부서·교구 설정」에서 확정합니다.` |
| **표시 이름은 권한이 아니다(중요)** | `profile.assignment.update` 는 **본인 행의 표시 이름 두 개만** 바꿉니다. 요청에 권한 필드(`view_all`·`view_past_history`·`grand_parishes`·`parishes`·`cells`·`depts`·`delegated_member_ids`·`scope` 등)나 다른 사람 지정(`userId`·`memberId`·`user_id`·`member_id`·`targetId`·`id`)이 하나라도 있으면 `FORBIDDEN` 으로 거부하고 `DENY` 감사로그를 남깁니다. 일지권한(SCOPES) 행은 만들지도 바꾸지도 않으며, 성도 검색·열람 범위(`wlCanViewMember_`·`wlCanViewWorklog_`)는 일지권한만 봅니다. 표시 이름은 `wlResolveOrg_` 가 `+ 새 일지` 의 담당 부서·교구 제목줄에만 먼저 쓰고(없으면 일지권한 → 직군 기본값), `PROFILE_UPDATE` 감사로그가 남습니다. |
| **관리자 본인 표시** | 관리자가 `내 정보` 에서 자기 담당 부서·교구를 바꾸면 `일지권한 목록`의 `표시 담당` 줄에도 함께 보이고, `일지 담당 부서·교구 설정` 편집 카드의 「내 정보의 담당 부서·교구(표시) 고치기」로 바로 이동할 수 있습니다. |
| **배포 (v1.8.1 예정 — 아직 안 함)** | 이 브랜치는 로컬 전용입니다. 배포에는 **`gas-backend/Code.gs` 서버 1.8.0 → 1.8.1 · Apps Script 버전 17 재배포** + GitHub Pages `main` 반영이 필요합니다. 배포 때 `app.js APP_VERSION 1.8.1` · `index.html ?v=1.8.1` · `sw.js SW_VERSION 1.8.1 · CACHE_NAME church-task-talk-v19` · `APP.VERSION 1.8.1` 로 올립니다(지금 브랜치는 1.8.0 유지). 새 시트 `일지표시설정` 은 지연 생성. 시험: `tests/v181_scope_admin_test.py` · `tests/v181_scope_admin_ui_test.py` — 전체 **2,361/2,361 통과**(v181 72 + v181 UI 44 포함) |

## v1.7.9 변경 사항

| 기능 | 내용 |
| --- | --- |
| **폴링 중복 요청 방지 (v1.7.9)** | `syncNow` · `pollGroup` · `pollTaskDetail` · `pollRooms` · `loadRooms` 가 진행 중인 약속(`state.syncPromise` · `groupPollPromise` · `taskPollPromise` · `roomsPollPromise` · `roomsLoadPromise`)을 기억해, 같은 폴링이 겹치면 **새 요청을 만들지 않고 그 약속을 그대로 돌려줍니다**(다음 타이머도 응답 뒤로 미뤄짐). `pollTaskDetail` 은 업무 대화방을 보고 있을 때(`overlayMode==='task'` + `openTaskId`)만, `pollGroup` 은 채팅방을 보고 있을 때만, `pollRooms` 는 채팅방 목록을 보고 있을 때만 요청합니다 — 닫힌 업무·안 보는 방·다른 탭에서는 요청이 0건입니다. 숨김 탭은 60초 간격 그대로이며, 응답 뒤 갱신된 마지막 동기화 시각과 비교해 한 번을 거르고 120초로 밀리던 문제를 고쳐 **숨김 타이머가 울리면 바로 한 번 동기화**합니다. 화면으로 돌아오면 즉시 폴링(`afterSeq` 증분)으로 밀린 메시지를 받습니다. 삼중 토큰 저장(`persistToken`/`hydrateToken`/`confirmAuthOnce`)과 `isgnas://` 도우미는 그대로입니다 |
| **썸네일 묶음·캐시 점검 (v1.7.9)** | `hydrateAttImages` 가 **지금 화면(스크롤 영역 ∩ 뷰포트)에 보이는 사진**(`attImgInView`)을 묶음 맨 앞으로 보내 `file.thumbs` 10장 묶음을 채웁니다(위쪽 옛 메시지 사진은 뒤로). `ensureAttThumbs` 는 동시에 겹치는 같은 첨부 id 를 한 번만 요청하고, 다른 호출(단건 `ensureAttThumb`·앞선 묶음)이 이미 진행 중인 사진은 새 요청 없이 그 약속에 붙어 **대기자에게도 결과를 알립니다**. 묶음 요청도 썸네일 동시 수(`THUMB_CONCURRENCY = 4`)를 지키고(`enqueueThumbTask`), 한 장이 `NOT_FOUND`·`FORBIDDEN`·`NO_THUMB` 로 실패해도 나머지 사진은 그대로 표시됩니다(`NO_THUMB` 는 `file.get` 원본 폴백). `wt-thumb-v1` 캐시는 `sw.js` activate 정리에서 보존(v16 → v17 올릴 때 v16 만 삭제). 접근 권한·캐시 격리 규칙 변경 없음 |
| **요청 시간 계측 `meta.timings` (v1.7.9)** | 모든 API 응답에 `meta.timings = { lockWaitMs, readMs, writeMs, postLockMs, totalMs }` (**숫자 5개만** — 토큰·메시지 본문·이름·주소 없음)가 붙습니다. `handleApiRequest_` 가 락 대기(쓰기 요청만)·시트 읽기/쓰기 누적 시간·락 해제 뒤 미뤄 둔 푸시 처리 시간·요청 전체 시간을 잽니다. 오류 응답에도 같은 `meta.timings` 가 붙습니다 |
| **`task.create` 시트 호출 절감 (v1.7.9)** | `taskIdTakenAndNextRow_` 가 업무 ID 충돌 확인(업무 시트 ID 열)과 다음 빈 행(`last+1`)을 한 번에 돌려줘, 새 업무를 쓸 때 시트를 다시 열거나 `getLastRow()` 를 또 부르지 않습니다(`appendRows_` → `writeRowsAt_`, 동작 동일). 한 요청 안에서 연 시트 객체를 `_sheetCache` 로 재사용해 `getSheetByName` 반복 호출을 줄였습니다 |
| **`file.thumbs` 항목 격리 (v1.7.9)** | `apiFileThumbs_` 가 항목별로 예상 못 한 예외도 그 항목만 `ok:false` 로 돌려줘 나머지 사진의 썸네일은 정상 반환합니다 |
| **문서 정리 (v1.7.9)** | 1장 표의 구버전 표기(`church-task-talk-v7`→`v17`, `?v=1.6.0`→`?v=1.7.9`, `v1.6.0`→`v1.7.9`, 8초 고정 폴링→포커스 4초/비포커스 8초/숨김 60초) 수정 · `\\192.168.x.x\공유폴더` 백슬래시 보정 · 채팅방 권한 설명(관리자 vs 비회원)을 `Code.gs` 실제 규칙과 일치 · 평문 HTTP/FTP NAS 주의와 관리자 확인 2가지 체크리스트(§11) 추가 |
| **배포 (v1.7.9)** | `gas-backend/Code.gs` 서버 1.7.9 → **Apps Script 새 버전(15) 재배포 필요** + GitHub Pages `main`. `app.js` `APP_VERSION 1.7.9` · `index.html` `?v=1.7.9` · `sw.js` `SW_VERSION 1.7.9` · `CACHE_NAME church-task-talk-v17`(`wt-auth-v1` · `wt-thumb-v1` 보존). 시트 스키마 변경 없음(0열). 전체 시험 **2,028/2,028 통과**(v179 77 + v179 UI 16 포함) |

## v1.7.8 변경 사항

| 기능 | 내용 |
| --- | --- |
| **isgnas://open/?path= 슬래시 정규형 (v1.7.8)** | 실제 Windows 브라우저에서 「윈도우 탐색기로 열기 ↗」 를 누르면 사용자 정의 스킴 주소가 **`isgnas://open/?path=…`**(open 뒤에 `/`)로 정규화되어 전달되는데, v1.7.7 `open_nas.ps1` 은 `isgnas://open?path=` 접두사만 허용해 「This is not an isgnas:// link…」 오류가 났습니다. 앱이 처음부터 정규형 **`isgnas://open/?path=<encodeURIComponent(UNC)>`** 를 만들고(`nasIsgnasUri` · 클릭 핸들러 `data-uri` 검사도 같이), `open_nas.ps1` 은 **`^isgnas://open/?\?([^#]*&)?path=`** 정규식으로 슬래시 있음/없음 둘 다(대소문자 무시) 받습니다. 예: `\\192.168.0.43\교회자료` → `isgnas://open/?path=%5C%5C192.168.0.43%5C%EA%B5%90%ED%9A%8C%EC%9E%90%EB%A3%8C` |
| **open_nas.ps1 견고화 (v1.7.8)** | path 값은 부분 문자열 자르기 대신 **`(?:\?|&)path=([^&#]+)`** 로 뽑아 `[System.Uri]::UnescapeDataString` 로 디코드합니다(다른 쿼리 파라미터가 앞에 있어도 동작). 앞뒤 공백·따옴표(`" … "` · `' … '`) 제거, `$Uri` 가 비면 `$args[0]` 도 수용, 끝 `\`·`/` 정리 · 제어문자·`..`·비-UNC 거부 규칙은 그대로입니다. 거부·오류 때는 **받은 원문(raw · 최대 300자)을 `%LOCALAPPDATA%\SeongsanNAS\last_error.txt`** 에 남겨 다음에 무엇이 오든 1초 안에 원인을 볼 수 있습니다 |
| **도우미 한 번 더 실행 안내 (v1.7.8)** | v1.7.7 도우미를 이미 설치한 PC 는 `%LOCALAPPDATA%\SeongsanNAS\open_nas.ps1` 이 예전 것이라, PC `NAS ↗` 시트에 「이전 버전에서 도우미를 이미 받았다면, 이번 버전에서 「⬇ 1회 연결 도우미 다운로드」를 한 번 더 받아 실행해 주세요」 안내를 추가했습니다(레지스트리 등록은 그대로, 파일만 새 버전으로 덮어씀) |
| **화면만 배포 (v1.7.8)** | `app.js` `APP_VERSION 1.7.8` · `index.html` `?v=1.7.8` · `sw.js` `SW_VERSION 1.7.8` · `CACHE_NAME church-task-talk-v16`(`wt-auth-v1` · `wt-thumb-v1` 보존). **`gas-backend/Code.gs` 변경 없음 — 서버 1.7.6(Apps Script 버전 14) 그대로**, GitHub Pages `main` 만 배포. 전체 시험 **2,030/2,030 통과**(v178 81 + v177 86 + v177 UI 39 포함) |

## v1.7.7 변경 사항

| 기능 | 내용 |
| --- | --- |
| **윈도우 탐색기 1클릭 열기 (v1.7.7)** | PC `NAS ↗` 시트(PC 내부 접속망)의 UNC 경로(`\\192.168.0.43` · `\\192.168.0.43\공유폴더[\하위]`)에 **「윈도우 탐색기로 열기 ↗」** 큰 노란 버튼을 둡니다. 이 버튼은 `<a href="isgnas://open?path=<encodeURIComponent(UNC)>">` 앵커라 누르면 등록된 연결 도우미가 사용자의 설정 경로를 Windows 탐색기로 바로 엽니다(한글 공유폴더·공백은 UTF-8 %인코딩 — `\\192.168.0.43\교회자료` → `isgnas://open?path=%5C%5C192.168.0.43%5C%EA%B5%90%ED%9A%8C%EC%9E%90%EB%A3%8C`). `http(s)` PC 주소는 기존 `열기 ↗`(`window.open`) 그대로이고, 휴대폰(http/FTP) 시트는 바뀌지 않습니다 |
| **1회 연결 도우미 (v1.7.7)** | 버튼 아래 **「⬇ 1회 연결 도우미 다운로드」** → 브라우저에서 `SeongsanNAS_Setup.cmd`(순수 ASCII · CRLF)를 만들어 내려받습니다. 더블클릭 1번으로 `%LOCALAPPDATA%\SeongsanNAS\open_nas.ps1` 을 쓰고 **`HKCU\Software\Classes\isgnas`**(사용자 단위 — 관리자 권한·UAC 불필요)에 `URL Protocol` 과 `shell\open\command` = `powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "<확장된 절대경로>\open_nas.ps1" "%1"` 을 등록한 뒤 `OK! Setup complete.` 를 보여 줍니다. 교회 IP·경로·비밀번호는 파일에 넣지 않습니다(설정 경로는 URI 로만 전달). 같은 자리의 **「연결 해제」** → `SeongsanNAS_Uninstall.cmd`(HKCU 키 삭제 + `%LOCALAPPDATA%\SeongsanNAS` 삭제) |
| **open_nas.ps1 안전 규칙 (v1.7.7)** | PowerShell 5.1 호환. `isgnas://open?path=` 만 허용(대소문자 무시) → `[System.Uri]::UnescapeDataString` → 제어문자 거부 → 끝 `\` 정리 → `..` 거부 → **UNC 허용 정규식**(`\\서버` · `\\서버\공유폴더[\하위]` 만, `& ; $ ( ) ' { }` 등 거부) → `System.Diagnostics.ProcessStartInfo`(UseShellExecute=false, Arguments = `"` + 경로 + `"`)로 `explorer.exe` 실행. `http://`·로컬 드라이브·기타 스킴은 거부하고 `%LOCALAPPDATA%\SeongsanNAS\last_error.txt` + 메시지 상자. 문자열 보간·Invoke-Expression 없음 |
| **안내·보조 수단 (v1.7.7)** | 시트 안에 「처음 딱 1번만 … (관리자 권한 불필요 · 비밀번호 저장 없음)」 2줄 안내와 「처음 클릭할 때 뜨는 브라우저 창에서 **「항상 허용」**을 체크하면 다음부터 묻지도 않고 바로 열려요」 안내. 그 아래 **연결 도우미 없이 여는 방법** 상자에 `경로 복사` · `.bat 연결 명령 복사` · `Win + R` 안내 유지 |
| **화면만 배포 (v1.7.7)** | `app.js` `APP_VERSION 1.7.7` · `index.html` `?v=1.7.7` · `sw.js` `SW_VERSION 1.7.7` · `CACHE_NAME church-task-talk-v15`(`wt-auth-v1` · `wt-thumb-v1` 보존). **`gas-backend/Code.gs` 변경 없음 — 서버 1.7.6(Apps Script 버전 14) 그대로**, GitHub Pages `main` 만 배포. 전체 시험 **1,949/1,949 통과**(v177 86 + v177 UI 39 포함) |

## v1.7.6 변경 사항

| 기능 | 내용 |
| --- | --- |
| **NAS 루트 UNC 허용 (v1.7.6)** | PC 내부 접속망 주소에 공유폴더 없이 **서버만 적은 루트 UNC `\\192.168.0.43`**(끝 `\` 선택 — 떼고 `\\192.168.0.43` 로 정리)을 바로 입력·저장할 수 있습니다(`\\서버\공유폴더[\하위]` 도 그대로). 예전에는 `\\서버\공유폴더` 2단계만 통과해서 루트 UNC 가 「PC 내부 접속망 주소는 … 형식만 쓸 수 있습니다」로 조용히 거부되던 문제를 고쳤습니다(프런트 `safePcPath` · 서버 `normalizeNasPcPath_` 둘 다). `NAS ↗` PC 시트는 루트 UNC 도 경로 복사·`.bat` 연결 명령(`net use "\\192.168.0.43" *`)·Win+R → Enter(서버의 **공유 폴더 목록**이 열림) 안내를 그대로 보여 줍니다 |
| **휴대폰 http(s) 주소 허용 (v1.7.6)** | 휴대폰 접속 주소에 **`http://` · `https://`**(예: `http://iseongsan7.ipdisk.co.kr` — ipDISK 웹)를 입력·저장할 수 있습니다(그대로 저장, `nasUrl` 과 같은 자격증명 거부 규칙). 모바일 `NAS ↗` 시트는 http(s) 값이면 주소를 깔끔히 보여 주고 **`주소 복사`** + **`열기 ↗`**(`window.open(url, '_blank', 'noopener,noreferrer')` — 휴대폰 브라우저·ipDISK 웹) 버튼을 띄워요. 같은 호스트의 **`ftp://<호스트>` (포트 21)** FTP 앱 참고 안내도 함께 보여 줍니다. `ftp://`·`ftps://`·`sftp://` 값은 기존 4행 복사 + `FTP 앱으로 열기` 그대로입니다 |
| **인라인 오류 메시지 (v1.7.6)** | `설정 → 내 NAS 접속 설정`·`관리자 → 멤버별 NAS 권한·기본값 관리`·`자료 폴더 · 시스템 정보` 에서 잘못된 주소를 넣으면 저장 버튼 위에 **빨간 오류 상자**(`.form-error` · `#myNasError` · `.admin-nas-error` · `#systemFormError`)로 이유를 보여 줍니다(토스트만 보이고 끝나지 않음). 입력칸은 모두 그대로 편집 가능하고 각 폼에 `저장` 버튼이 있습니다 |
| **보안 (v1.7.6)** | `javascript:` · `data:` · `vbscript:` · `file:` · `gopher:` · `user:pass@` 자격증명 URL · `http://user@host` · 공백 포함 주소 · 비밀번호 필드(어떤 이름이든)는 계속 거부합니다. 앱 코드에 교회 IP·NAS 주소를 하드코딩하지 않으며, 기본값은 `설정` 시트(`nasDefaultPcPath` · `nasDefaultMobileFtpUrl`)에만 저장됩니다 |
| **백엔드 변경 있음 (v1.7.6)** | `gas-backend/Code.gs`: 서버 버전 `1.7.6`, `normalizeNasPcPath_` 루트 UNC 허용·`normalizeNasMobileFtpUrl_` http(s) 허용·오류 문구 갱신 → **Apps Script 새 버전(14) 재배포 필요**. `app.js` `APP_VERSION 1.7.6` · `index.html` `?v=1.7.6` · `sw.js` `SW_VERSION 1.7.6` · `CACHE_NAME church-task-talk-v14`(`wt-auth-v1` · `wt-thumb-v1` 보존). 시트 스키마 변경 없음(17열 그대로). 전체 시험 **1,729/1,729 통과** |

## v1.7.5 변경 사항

| 기능 | 내용 |
| --- | --- |
| **🖥️ PC 내부 접속망 · 📱 휴대폰 FTP 분리 (v1.7.5)** | 상단 **`NAS ↗`** 버튼이 서버 호출 없이 **기기별 NAS 시트**를 엽니다(실측 PC 1.0ms · 모바일 0.9ms). **PC(넓은 화면·데스크톱)**: `\\192.168.x.x\공유폴더`·`smb://` 같은 내부 접속망 경로는 브라우저 보안상 바로 열 수 없어 정확한 경로 **원클릭 복사**·**`.bat` 연결 명령 복사**(`net use ... *` 비밀번호 프롬프트, 비밀번호 하드코딩 없음)·**Win+R / 탐색기 주소창 2줄 안내**를 보여 줍니다. `http://`·`https://` 경로면 **`열기 ↗`** 버튼으로 새 창에서 엽니다. **휴대폰(390px·모바일 UA)**: **FTP 주소 · 포트 · 폴더 경로 · 아이디**를 4행으로 나눠 각각 **1탭 복사** + **`FTP 앱으로 열기`**(`ftp://…`, Cx 파일 탐색기·Solid Explorer·ipDISK 안내) + **비밀번호는 앱에 저장되지 않음** 안내. 시트 안 토글(**`PC 내부 접속망 보기` / `휴대폰 FTP 보기`**)로 다른 기기 안내도 볼 수 있습니다 |
| **내 NAS 접속 설정 두 칸 (v1.7.5)** | `설정 → 내 NAS 접속 설정` 카드를 **🖥️ PC (내부 접속망)**·**📱 휴대폰 (FTP)** 두 칸으로 나누고(기존 웹 주소는 하위 호환으로 유지), 저장 즉시 낙관 반영·클라이언트 검증(스킴·자격증명 포함 URL 거부)·모바일 FTP는 `호스트[:포트][/경로]`를 `ftp://…`로 정규화합니다. 관리자 「멤버별 NAS 권한·기본값 관리」와 「자료 폴더 · 시스템 정보」에서 멤버별 PC/FTP 주소·공통 기본값을 편집합니다 |
| **검증·스키마 (v1.7.5)** | `교역자` 시트 끝에 **`nasPcPath`**(UNC `\\서버\공유폴더`·`smb://`·`http(s)://`) · **`nasMobileFtpUrl`**(`ftp://`·`ftps://`·`sftp://`, 비우면 `ftp://` 정규화) **2열만 추가**(기존 15열·값 그대로, 없던 헤더는 머리글만 자동 보충). `설정` 시트 선택 기본값 `nasDefaultPcPath`·`nasDefaultMobileFtpUrl`(없으면 빈 값 폴백). PC 경로 폴백: 개인 `nasPcPath` → 공통 PC 기본값 → 개인 `nasUrl` → 공통 `nasPortalUrl`; 휴대폰: 개인 `nasMobileFtpUrl` → 공통 FTP 기본값. `javascript:`·`data:`·`vbscript:`·`file:`·`user:pass@` 자격증명 URL·비밀번호 필드(어떤 이름이든)는 서버에서 **BAD_REQUEST**로 거부하며 비밀번호는 저장하지 않습니다 |
| **백엔드 변경 있음 (v1.7.5)** | `gas-backend/Code.gs`: 서버 버전 `1.7.5`, `교역자` 2열·`설정` 기본값·검증·`myNas` 응답 확장(`pcPath`·`pcPathOwn`·`pcPathSource`·`mobileFtpUrl`·`mobileFtpUrlOwn`·`mobileFtpSource`·`globalPcPath`·`globalMobileFtpUrl`) → **Apps Script 새 버전(13) 재배포 필요**. 화면만 먼저 올리면 새 필드가 없어 기존 `nasUrl`·`nasPortalUrl` 폴백으로 동작합니다. `sw.js` `SW_VERSION 1.7.5`·`CACHE_NAME church-task-talk-v13`·`wt-auth-v1`·`wt-thumb-v1` 캐시 보존·자산 `?v=1.7.5`. 전체 시험 **1,661/1,661 통과** |

## v1.7.4 변경 사항

| 기능 | 내용 |
| --- | --- |
| **⚡ 초고속 `업무로 배정` — 낙관 UI (v1.7.4)** | 배정하기를 누르는 **순간(실측 27~43ms)** 바텀시트가 닫히고, 원본 메시지 말풍선에 **「📌 업무 배정됨 · 제목」 낙관 배지**(대상자 칩·「저장 중…」)가 붙고, 업무 목록 맨 앞에 임시 항목(`tmp-assign-…`)이 들어가며 **「… 배정 저장 중…」 토스트**가 뜹니다. 서버(Apps Script, 평소 ~2초) 응답을 기다리지 않습니다(시험: 서버 2,500ms 인위 지연에서도 <150ms). 성공하면 낙관 배지·항목을 서버 값(진짜 task id·「대화방 열기 ›」)으로 조용히 바꿔 끼우고 채팅방 시스템 메시지를 더하며 **전체 sync 없이 스크롤 위치 그대로** 「배정 완료」 토스트를 띄웁니다. 실패하면 배지·항목을 깨끗이 롤백하고 입력값을 보존한 **「다시 시도」 1탭 버튼 토스트**(같은 `clientMsgId` → 서버 멱등). 같은 메시지 배정이 진행 중이면 중복 요청을 막습니다(더블탭 가드) |
| **사진 썸네일 영구 캐시 `wt-thumb-v1` (v1.7.4)** | 받은 썸네일(512px 말풍선·1600px 라이트박스)을 **Cache Storage `wt-thumb-v1`** 에 `attId_크기` 키의 바이너리 blob 으로 보관합니다(오래된 것부터 150장·25MB 상한 정리, `sw.js activate` 가 `wt-auth-v1` 과 함께 보존). 앱 시작 때 메모리(`thumbCache`)로 복원해 **재렌더·방 전환은 동기 0ms**, 새로고침 뒤에도 **네트워크 썸네일 요청 0건**으로 첫 렌더부터 표시합니다(스켈레톤 깜빡임 없음). **내가 올린 사진은 업로드 직후 512px JPEG 썸네일을 브라우저에서 바로 만들어 `wt-thumb-v1` 에 넣어** 내 사진은 다시 받지 않습니다 |
| **묶음 썸네일 `file.thumbs` (v1.7.4)** | 빈 기기(캐시 없음)에서는 현재 방 화면의 안 받은 사진들을 **한 번의 GAS 요청으로 최대 10장씩** 받습니다(사진당 ~2초 왕복 N번 → 1번). 읽기 전용(락 없음·시트 쓰기 0), `CacheService`(`WT_TH_`)를 단건 `file.thumb` 와 공유. 없는 파일·권한 없음·문서·썸네일 없음은 **그 항목만 `ok:false`** 로 돌려주고 나머지는 정상 반환(부분 실패 허용). 구 백엔드(`UNKNOWN_ACTION`)면 자동으로 `file.thumb` 단건 폴백 |
| **`task.assign` 백엔드 슬림화 (v1.7.4)** | `MESSAGES` 시트를 요청당 **1번만 읽고**(멱등 확인·원본 찾기·방 마지막 seq 를 모두 그 목록에서) 지시 메시지+채팅방 시스템 메시지를 **한 번의 배치 쓰기**로 넣습니다(이전: 전체 읽기 3회·쓰기 2회 → 1회·1회). 응답에 **`originMessage { id, seq, roomId, assignment }`** 를 함께 돌려줘 클라이언트가 후속 sync 없이 원본 말풍선 배지를 서버 값으로 바꿉니다. `originRoomId` 도 시트 재읽기 없이 임시 값으로 조립합니다 |
| **백엔드 변경 있음 (v1.7.4)** | `gas-backend/Code.gs`: 서버 버전 `1.7.4`, 읽기 전용 `file.thumbs` 추가·`task.assign` 응답 확장 → **Apps Script 재배포(새 버전) 필요**. 화면만 먼저 올려도 `file.thumbs` 가 없으면 `file.thumb` 단건으로 폴백해 동작합니다. `sw.js` `SW_VERSION 1.7.4`·`CACHE_NAME church-task-talk-v12`·`THUMB_CACHE_NAME wt-thumb-v1`·자산 `?v=1.7.4`. 시트 스키마 변경 없음 |

## v1.7.3 변경 사항

| 기능 | 내용 |
| --- | --- |
| **📸 카톡형 사진 말풍선 (v1.7.3)** | `image/*` 첨부는 말풍선 안에 **실제 사진**으로 표시합니다. 1장은 둥근 큰 사진(`.photo-grid.single`, 최대 244px 폭·320px 높이·비율 유지), 2~4장은 2열 그리드, 5장 이상은 3열 그리드(정사각 크롭)로 정리합니다. 로딩 중에는 카톡풍 스켈레톤(빛이 흐르는 회색 칸), PDF·HWP·DOCX·ZIP 등 문서는 기존 파일 카드(`.att-file`) 그대로입니다. 이미지 파일은 업무 대화방·전체 채팅방·1:1 방 모두 같은 규칙입니다 |
| **전체 화면 라이트박스 (v1.7.3)** | 사진 탭 → 어두운 전체 화면: 상단 **`3/5` 카운터**·파일명·✕, 양옆 이전/다음(‹ ›) 버튼, **좌우 스와이프**, 키보드 ←/→/Esc, 사진 바깥 어두운 곳 탭으로 닫기. 아래 버튼 **「원본 저장」**(다운로드)·**「원본 열기」**(새 탭)·**「닫기」**. 여러 장 메시지는 순환하며 보고, 큰 미리보기(1600px)를 백그라운드로 불러오고 이웃 사진을 미리 받아 둡니다 |
| **비공개 공유드라이브 사진 썸네일 `file.thumb` (v1.7.3)** | 교회 공유드라이브는 비공개라 폰에서 `drive.google.com` 링크가 로그인에 막힐 수 있어, **서버가 Drive API `thumbnailLink` 를 교회 계정 OAuth 토큰으로 받아 작은 JPEG(base64)로 내려줍니다**(말풍선 512px, 라이트박스 1600px, `sz` 상한 1600). 응답은 원본 수 MB 대신 수십 KB, `CacheService`(`WT_TH_<첨부>_<크기>`)에 6시간 캐시라 같은 사진을 여러 명이 봐도 Drive 를 다시 치지 않습니다. **읽기 전용(락 없음)·기존 접근 권한 검사 공유**(비회원 FORBIDDEN, 문서 NO_THUMB). 시트 스키마 변경 없음. **미리보기를 만들 수 없으면 앱이 자동으로 `file.get` 원본으로 폴백**하고, 10MB 초과 사진에 썸네일도 없으면 「Google 드라이브에서 보기」 링크로 안내합니다 |
| **고속 사진 업로드 — 자동 최적화 (v1.7.3)** | 사진을 고르면 기본으로 **긴 변 1600px·고화질 JPEG 품질 0.80** 으로 브라우저에서 다시 인코딩합니다(EXIF 회전은 `createImageBitmap(imageOrientation:'from-image')` 로 보정). 4MB 안팎 휴대폰 사진이 **200~300KB**로 줄어 실측 **15배**(3.79MB → 260KB) 작아지고, 업로드는 기존 `upload.simple` 경로 그대로 빠르게 끝납니다. 350KB 이하이면서 1600px 이하인 사진·GIF·SVG·문서 파일은 건드리지 않고, 최적화 결과가 10MB를 넘으면 기존 공유드라이브 직접 업로드를 씁니다. 사진 옆에 **「원본 화질로 올리기」** 토글이 있어 켜면 **압축 없이 원본 바이트 그대로** 올립니다(`localStorage wt_photo_orig_v1`, 기본 꺼짐 = 자동 최적화) |
| **즉시 낙관 사진 말풍선 (v1.7.3)** | 전송을 누른 **즉시(실측 25~40ms)** 로컬 `blob:` 미리보기로 사진 말풍선이 먼저 그려지고 사진 위에 「올리는 중」 스피너·진행률 바가 돕니다. 업로드가 끝나면 서버 첨부(id `att…`)로 바뀌지만 **같은 blob 미리보기를 그대로 이어 보여** 깜빡임이 없습니다. 입력창 첨부 칩도 사진은 동그란 미리보기+「자동 최적화」 표시이고, 실패하면 사진 칸에 빨간 「업로드 실패」 배지 + 진행 영역 「남은 파일 다시 시도 (N개)」로 다시 올립니다 |
| **사진 묶음 병렬 업로드 (v1.7.3)** | 메시지에 사진만 여러 장(2장 이상)이면 최대 **3장 동시 업로드**(`PHOTO_UPLOAD_CONCURRENCY = 3`)로 올립니다 — 지연 500ms×3장 시험에서 3요청이 첫 응답 전에 모두 in-flight, 업로드 구간 <1.5초(순차 지연 하한보다 짧음). 문서·일반 파일은 기존 1장씩 순차(100개·1GB·`upload.simple`/직접 업로드 이중 경로 유지), 서버 `LockService`·한도 검증은 그대로입니다 |
| **백엔드 변경 있음 (v1.7.3)** | `gas-backend/Code.gs`: 서버 버전 `1.7.3`, 읽기 전용 `file.thumb` 추가 → **Apps Script 재배포(새 버전) 필요**. 먼저 화면(GitHub Pages)만 올려도 `file.thumb`가 없으면 앱이 자동으로 기존 `file.get`(원본 base64)으로 폴백해 동작합니다(느리지만 정상 표시). `sw.js` `SW_VERSION 1.7.3`·`CACHE_NAME church-task-talk-v11`·자산 `?v=1.7.3` |

## v1.7.2 변경 사항

| 기능 | 내용 |
| --- | --- |
| **초대코드 재입력 버그 수정 (v1.7.2)** | 원인: ① 로그인 화면에서 직접 입력한 초대 코드도 `attemptLogin(tok, true)`(초대 링크 모드)로 들어가 **일시적 timeout·네트워크·GAS HTML 오류(PARSE)** 때도 `localStorage` 토큰을 지웠고, 성공 경로의 화면 예외도 같은 catch 로 떨어져 방금 저장한 토큰을 지웠습니다. ② 부팅 시 캐시가 없으면 일시 오류에서도 로그인 화면을 보여 줬습니다. ③ `#token=` 해시를 검증 전에 지워, 검증 중 새로고침(SW `controllerchange` 자동 새로고침 등)이 오면 토큰이 사라졌습니다. ④ 토큰이 `localStorage` 한 곳에만 있었습니다. **수정**: 토큰을 `localStorage` + `IndexedDB(wt_app_v1/auth)` + `Cache Storage(wt-auth-v1, sw.js activate 정리에서 보존)`에 삼중 미러 · 부팅 때 localStorage → IndexedDB → Cache 순 복구 · 검증 전 토큰 24시간 pending 보관(검증 중 새로고침·앱 종료 뒤에도 이어서 로그인) · 일시 오류 시 토큰 유지 + 저장된 화면 + 「다시 시도」 연결 배너(캐시가 없으면 초대코드 화면 대신 `#bootView` 재시도 화면) · `AUTH` 는 한 번 더 확인(`confirmAuthOnce`)해서 두 번 다 `AUTH` 일 때만 만료 처리 · `navigator.storage.persist()` 조용히 요청 · `attemptLogin`·`handleAuthError`·`finishLogin` 로 안전하게 분리 |
| **알림 소리 · 진동 설정 (v1.7.2)** | `설정 → 「알림 소리 · 진동」` 카드. **알림 소리** 켜기/끄기 + 4종(`기본 차임`·`부드러운 종소리`·`짧은 띵동`·`무음`) + 「미리 듣기」 — 외부 MP3 없이 **Web Audio API 로 즉시 합성**(오프라인 OK). **진동** 켜기/끄기 + 3패턴(`기본 [180,80,180]`·`짧게 1번 [120]`·`길게 2번 [400,150,400]`) + 「진동 테스트」(`navigator.vibrate`, 미지원 기기는 안내). 설정은 `localStorage` + `IndexedDB(wt_app_v1/prefs·notify, vibratePattern 포함)` 미러(새로고침·localStorage 삭제에도 복구) |
| **알림 소리·진동 동작 (v1.7.2)** | **백그라운드 웹 푸시(`sw.js` push)**: IndexedDB 에서 설정을 읽어 `silent: !soundEnabled`·`vibrate: vibrateEnabled ? 패턴 : []` 로 `showNotification`. **포그라운드**: 새 알림이 도착하면 고른 소리(Web Audio)+진동, 채팅방 폴링의 새 메시지도 3분 이내 새것만 소리·진동 — 초기 콜드 스타트 기준선(`baselineOnly`)은 조용합니다. 첫 사용자 제스처에서 AudioContext 잠금을 해제합니다. 안내 문구: 안드로이드 크롬(홈 화면 앱)은 백그라운드 알림 소리·진동에 이 설정을 따르고, 아이폰은 아이폰 알림 설정을 따르며 앱 열고 있을 때는 이 설정대로 울립니다 |
| **백엔드 변경 없음 (v1.7.2)** | `gas-backend/Code.gs` 는 v1.7.1 그대로(서버 버전 1.7.1). Apps Script 재배포 불필요 — GitHub Pages `main` 만 올리면 됩니다. `sw.js` `SW_VERSION 1.7.2`·`CACHE_NAME church-task-talk-v10`·자산 `?v=1.7.2` |

## v1.7.1 변경 사항

| 기능 | 내용 |
| --- | --- |
| **개인별 NAS 설정 (v1.7.1)** | NAS 접근 권한이 교역자·직원마다 달라, **관리자가 멤버별 기본값을 지정하고 각자 설정에서 주소·메모를 바꿀 수 있게** 했습니다. 시트 「교역자」 끝에 `nasEnabled`(Y·N·빈 값 자동) · `nasUrl`(개인 주소, 비우면 공통 기본값 `설정.nasPortalUrl` 로 폴백) · `nasFolderHint`(폴더/권한 메모) · `nasUserHint`(아이디 메모) 4열만 추가하며 빈 값 기존 행과 100% 호환됩니다. **비밀번호는 받지도 저장하지도 않습니다**(비밀번호 필드 전송 시 `BAD_REQUEST`, 아이디 메모만 저장 — 브라우저/휴대폰 자동완성 사용 안내). 서버·클라이언트 모두 `http://`·`https://` 만 허용(`javascript:`·`data:`·`file:` 등 거부) |
| **본인 수정 (`settings.myNas.update`)** | 모든 로그인 멤버가 `설정 → 「내 NAS 접속 설정」` 카드에서 자기 개인 주소·폴더/권한 메모·아이디 메모를 수정하고 **「기본값으로 되돌리기」**로 공통 주소로 되돌릴 수 있습니다. 자기 자신만 수정 가능(다른 `memberId` 지정 시 `FORBIDDEN`), `nasEnabled` 변경은 관리자 전용(`FORBIDDEN`). 저장은 **낙관적 UI**(서버 실패 시 롤백+토스트). 관리자가 `nasEnabled='N'` 으로 꺼 두면 「관리자가 이 계정의 NAS 접근을 꺼 두었어요.」 안내만 보이고 저장이 차단됩니다 |
| **관리자 지정 (`admin.member.nas.update`·`admin.members.list`)** | 설정 → 관리자 → **「멤버별 NAS 권한·기본값 관리」**에서 멤버별 `NAS 허용` 토글과 개인 주소·폴더/권한 메모·아이디 메모를 관리합니다(관리자만, 비관리자 `FORBIDDEN`). 390px 모바일에서 가로 넘침 없는 목록·펼침 편집 폼 |
| **헤더 `NAS ↗` 버튼** | 로그인한 본인의 해석된 `myNas.effectiveUrl`(개인 주소 우선, 없으면 공통 기본값)로 엽니다. `!myNas.enabled || !myNas.effectiveUrl` 이면 헤더·일정·설정 바로가기에서 숨깁니다. `sync`/`me` 응답에는 **본인 `myNas` 만** 내려가며 다른 멤버의 NAS 주소·메모는 비관리자에게 절대 노출하지 않습니다. |
| **캐시·성능 (v1.7.1)** | NAS 저장 시 `MEMBERS` 스냅샷을 즉시 무효화하고 `dataVersion` 을 올려 다음 `sync` 에 바로 반영합니다. 초기 로드 추가 왕복 0회(`sync` 번들). 390px·1280px UI 반응 측정값은 `tests/v171_ui_report.json` 의 `timings_ms` (모두 1,000ms 미만) |

## v1.7.0 변경 사항

| 기능 | 내용 |
| --- | --- |
| **채팅방 공지 (v1.7.0)** | 모든 채팅방 상단에 **📌 고정 공지 바**(접힘: 제목+1줄 미리보기 → 탭하면 본문 펼침, HTML 은 `esc()` 로 글자 그대로 표시) · **📋 이전 공지**(현재 고정 + 지난 공지 목록). **공지 등록·수정·고정 해제·삭제는 관리자(`isAdmin`)만** — 서버가 `FORBIDDEN`(한국어 안내)으로 막고 화면에서도 비관리자에게 버튼을 숨깁니다. 공지는 그 방 멤버만 읽을 수 있고 다른 방 공지는 새지 않습니다. 수정은 `version` 낙관적 검사(`CONFLICT`), 삭제는 `status='deleted'` 소프트 삭제로 이력을 남깁니다. 새 공지를 고정하면 이전 공지는 자동 `archived`. 채팅방 시트에 `activeNoticeId` 열 1개 추가(빈 값=공지 없음, v1.6.0 이하 행 100% 호환) + 새 시트 「공지」 12열 |
| **NAS 바로가기 (v1.7.0)** | 상단 헤더 **`NAS ↗`** 버튼(모바일·데스크톱), 일정 헤더 「행정도우미 ↗」 옆, 설정 바로가기에도 표시. 주소는 관리자 설정(`설정` 시트 `nasPortalUrl`·`nasSmbHint`, `settings.update`)에만 저장하며 **코드·저장소에 IP·주소·계정을 하드코딩하지 않습니다**. 서버·클라이언트 모두 `http://`·`https://` 만 허용(`javascript:`·`file:`·`data:` 거부). 설정이 비어 있으면 관리자 설정 위치와 PC 탐색기(SMB) 주소 안내 시트를 보여줍니다. 설정된 경우 클릭 핸들러 안에서 **동기 `window.open`**(await 없음)으로 즉시 엽니다 |
| **NAS 주간 백업(`ops/nas-weekly-backup/`)** | 주 1회 전체 첨부파일(전체 채팅방·직군/단체방·1:1 개인방·업무 첨부)을 NAS 단일 폴더로 복사하는 Windows 작업 스케줄러 패키지(`sync_to_nas.ps1`·`register_weekly_task.ps1`·`config.example.json`·`README.md`). 구조 `[NAS_ROOT]\연-월\[방구분_방이름|업무명]\[원본]_[파일ID][확장자]`, 금지 문자 치환, `__v2` 버전 보존, **추가 전용(절대 삭제·덮어쓰기 안 함)**, CSV 로그, 관리자 전용 `backup.manifest` 와 대조한 **빠진 파일 0건 검증** |
| **속도 예산 < 1,000ms (v1.7.0)** | `nasPortalUrl`·방별 `activeNotice` 를 `sync`·`rooms.list`·`group.get`·`group.poll` 응답에 **번들**해 방 전환·첫 화면에서 별도 `notice.list` 호출 없음. 공지·설정은 서버 `CacheService`(`WT_NTA_`·`WT_NTL_` + 세대 `WT_NOTICE_GEN`, `WT_SETTINGS_MAP`) 캐시, 읽기 API 는 락 없음. 프런트는 `localStorage` 캐시 먼저 그리고 조용히 갱신. 공지 등록·수정·고정 해제·삭제는 **낙관적 UI**(서버 실패·충돌 시 롤백+토스트). 측정값은 `tests/v170_ui_report.json` 의 `timings_ms` (모두 1,000ms 미만) |

## 2. 폴더 구조

| 경로 | 설명 |
| --- | --- |
| `index.html` · `styles.css` · `app.js` | 모바일 카톡형 PWA 화면(바닐라 JS, 외부 라이브러리 없음) |
| `manifest.json` · `sw.js` · `icons/` | PWA 설치 매니페스트, 서비스 워커(오프라인 셸 + `push`/`notificationclick`), 아이콘 |
| `gas-backend/Code.gs` | Apps Script 백엔드 단일 파일(DB·인증·업무·파일·웹 푸시 암호화·알림 큐·트리거·초기 설정) |
| `gas-backend/appsscript.json` | Apps Script 매니페스트(Asia/Seoul, V8, 웹앱 `ANYONE_ANONYMOUS` / `USER_DEPLOYING`) |
| `tests/` | QuickJS 모의 Google 환경 백엔드 테스트(`run_tests.py`·`v*_test.py`) + Playwright 390×844 모바일 UI 테스트(`ui_test.py`·`v*_ui_test.py`). v1.7.3: `v173_test.py`(정적·`file.thumb`) · `v173_ui_test.py`(사진 말풍선·라이트박스·자동 최적화·병렬 업로드). v1.7.4: `v174_test.py`(정적·`file.thumbs`·`task.assign` 슬림화) · `v174_ui_test.py`(낙관 배정·`wt-thumb-v1` 0ms 캐시·묶음 로딩). v1.7.9: `v179_test.py`(폴링 중복 방지·썸네일 묶음·`meta.timings`·시트 호출 절감) · `v179_ui_test.py`(브라우저 폴링 중복 0·보이는 사진 우선) |
| `ops/nas-weekly-backup/` | 주 1회 NAS 백업(Windows PowerShell 스크립트·설정 예시·작업 스케줄러 등록·설명서). `config.json`·`logs/` 는 git 제외 |

## 3. 백엔드(Apps Script) 준비

> 교회 Workspace 계정 **`iseongsan@i-seongsan.or.kr`** 로 로그인한 브라우저에서 진행합니다. (기존 「교회 행정 도우미 API」 프로젝트는 새로 만들지 말고 그대로 두세요.)

1. https://script.google.com → **새 프로젝트** → 프로젝트 이름 `교회 업무지시 API`
2. 기본 `Code.gs` 를 지우고 이 저장소의 **`gas-backend/Code.gs` 전체**를 붙여넣고 저장
3. ⚙ 프로젝트 설정 → **`appsscript.json` 매니페스트 파일 표시** 켜고 `gas-backend/appsscript.json` 내용으로 교체
4. 함수 목록에서 **`firstSetup`** 실행 → 권한 승인
   - 새 스프레드시트 「교회 업무지시 DB」 생성(시트 11종 — `채팅방` 포함), VAPID 키 생성, 공유드라이브 「인천성산교회 행정 파일 공용」 아래 `업무지시_자료` 폴더 연결, 관리자 계정 1명 생성
   - 실행 로그에 초기 설정 정보(`showSetupInfo()` 결과)와 **관리자 초대 링크**가 출력됩니다
5. 함수 목록에서 **`installTriggers`** 실행 → 5분마다 `flushNotificationQueue`(방해금지 후 대기 알림 발송) 트리거 등록
6. **배포 → 새 배포 → 웹 앱**
   - 실행 계정: **나** (`iseongsan@i-seongsan.or.kr`)
   - 액세스 권한: **모든 사용자**
   - 배포 후 나오는 **웹 앱 URL(`…/exec`)** 을 복사해 `app.js` 의 `DEFAULT_API_URL` 에 넣고 커밋(공개 저장소에는 `/exec` 주소만 들어가며 비밀값은 없습니다)
7. 편집기에서 **`selfTestCrypto`** 를 한 번 실행해 보면 RFC 8291 시험벡터 일치·ECDSA 자체검증 결과(`{"rfc8291Vector":true,"ecdsaSelfVerify":true,…}`)를 확인할 수 있습니다

### 편집기에서 쓰는 관리 함수

| 함수 | 하는 일 |
| --- | --- |
| `firstSetup()` | 최초 1회 초기 설정 (이미 설정되면 오류) |
| `showSetupInfo()` | DB·폴더·관리자 초대 링크·푸시 상태 출력 |
| `resetAdminToken()` | 관리자 초대 링크 재발급 (이전 링크 무효화) |
| `installTriggers()` / `removeTriggers()` | 5분 알림 큐 트리거 등록/해제 |
| `setRootFolder(folderId)` | 공유드라이브 폴더를 이름 검색 대신 ID로 직접 지정 |
| `selfTestCrypto()` | Web Push 암호화 자가진단 |

### ScriptProperties

| 속성 | 설명 |
| --- | --- |
| `WT_DB_ID` | 「교회 업무지시 DB」 스프레드시트 ID (firstSetup이 기록) |
| `WT_ROOT_FOLDER_ID` | `업무지시_자료` 폴더 ID (이름으로 찾지 못하면 `setRootFolder` 로 지정) |
| `WT_VAPID_KEYS` | VAPID P-256 키 쌍 JSON (`d`, `x`, `y`, `sub`) — firstSetup이 생성 |
| `WT_PUSH_RELAY_URL` / `WT_PUSH_RELAY_KEY` | (선택) 외부 푸시 릴레이를 쓸 때만 설정 |

> `firstSetup` 은 새 DB를 만들고 다시 실행할 수 없습니다. 초기화하려면 스프레드시트·스크립트 속성(`WT_DB_ID`, `WT_ROOT_FOLDER_ID`, `WT_VAPID_KEYS`)을 직접 지운 뒤 다시 실행하세요.

## 4. 초대 링크와 관리자

- 관리자로 로그인하면 **설정 → 관리자 → 교역자 관리**에서 교역자를 추가하고 **「초대 링크 복사」** 또는 **「카톡용 문구」** 로 링크를 보냅니다.
- 링크 예: `https://iseongsan-web.github.io/church-task-talk/#token=<교역자 토큰>`
- 받은 사람은 링크를 한 번 누르면 자동 로그인되고, 브라우저 메뉴에서 **「홈 화면에 추가」** 를 누르면 카톡처럼 아이콘으로 쓸 수 있습니다.
- **링크 재발급**을 누르면 이전 링크는 즉시 무효가 됩니다. **비활성화**된 교역자는 앱에 들어올 수 없고, 비활성 상태에서만 **완전 삭제**가 됩니다.

## 5. 파일 저장과 NAS 백업 연계

- 업로드한 파일은 교회 계정 권한으로 공유드라이브에 저장됩니다.
  ```
  인천성산교회 행정 파일 공용/
    업무지시_자료/
      2026/
        12/
          2026-12-21_t20261221-a1b2_주일 2부 예배 안내문 제작/
            예시_안내문.txt
  ```
- 업무가 삭제되면 해당 드라이브 파일은 휴지통으로 이동합니다(시트 행도 함께 정리).
- **NAS 자동 백업**은 앱 서버(Apps Script)가 NAS에 직접 접근하지 않고, 이 폴더를 동기화하는 방식으로 붙입니다.
  - **Windows PC(공유 PC)에서**: Google Drive for desktop 설치 → 교회 계정 로그인 → 공유드라이브 「인천성산교회 행정 파일 공용」을 스트리밍/미러링 → 생긴 드라이브 경로의 `업무지시_자료` 폴더를 NAS로 주기 복사
    - 예(로보카피, 작업 스케줄러 매일 새벽): `robocopy "G:\공유 드라이브\인천성산교회 행정 파일 공용\업무지시_자료" "\\192.168.0.43\backup\업무지시_자료" /MIR /Z /R:2 /W:5 /LOG+:C:\logs\wt_backup.log`
    - 예(rclone, Google Drive 원격을 `churchdrive:` 로 등록한 경우): `rclone sync "churchdrive:인천성산교회 행정 파일 공용/업무지시_자료" "/mnt/nas/backup/업무지시_자료" --drive-shared-with-me` 대신 공유드라이브는 `--drive-team-drive` ID 지정 또는 `rclone config` 의 `team_drive` 로 선택
  - **Synology NAS에서**: Cloud Sync(Google Drive) 또는 rclone 패키지로 같은 공유드라이브의 `업무지시_자료` 폴더만 동기화(단방향 다운로드로 두면 실수 삭제로부터 원본을 보호)
  - 공유드라이브에는 기존 `일정관리` 폴더도 있으니 반드시 **`업무지시_자료` 하위만** 동기화하면 됩니다.
  - 앱에서 **업무를 삭제**하면 드라이브 파일이 휴지통으로 이동하므로 NAS 백업본이 휴지통 이동 전 상태를 지켜 줍니다(미러가 아니라 `복사` 모드 권장).
- 앱에서의 파일 다운로드는 교역자 토큰으로 인증된 API(`file.get`)를 거치므로 교역자가 Google Workspace 계정이 없어도 받을 수 있습니다. 파일 1개 최대 **10MB**, 한 메시지에 **100개**까지.
  - **10MB 초과 파일**은 앱이 base64로 내려받지 않고(Apps Script 응답 한도) 「Google 드라이브에서 열기」 링크(`drive.google.com/file/d/<파일ID>/view`)로 엽니다. 이 파일을 열려면 교회 공유드라이브 접근 권한이 있는 Google 계정으로 로그인해야 할 수 있습니다.
- **이중 업로드 저장 위치**: 두 경로 모두 같은 업무 폴더(`업무지시_자료/연도/월/날짜_업무ID_제목/`)에 저장됩니다. 단체창 첨부는 `업무지시_자료/단체창/월/` 에 모입니다.
  - 소용량(≤10MB): 브라우저 → Apps Script `upload.simple` → `DriveApp` 폴더 생성·파일 저장
  - 대용량(10MB 초과~1GB): Apps Script `upload.session` 이 `ScriptApp.getOAuthToken()`(서버에서만 사용, 브라우저에 절대 미전달)으로 Drive API v3 Resumable 세션을 만들고(`Origin: https://iseongsan-web.github.io` 로 CORS 응답 헤더 활성화, 메타데이터에 `parents:[업무폴더]`, `appProperties:{wtupload:<세션ID>}`) **세션 URI만** 브라우저에 돌려줍니다. 브라우저는 `Content-Range: bytes start-end/total` 로 8MB(256KB 배수) 청크를 PUT → 308(Range)/200(파일 JSON) → `upload.complete` 가 Drive API로 ① 파일이 정말 그 업무 폴더(업무지시_자료 아래)에 있고 ② `appProperties.wtupload` 가 이 세션이며 ③ 크기가 맞는지 확인한 뒤 첨부(`첨부파일` 시트)로 연결합니다.
  - 세션 기록은 `업로드세션` 시트에 남고, 업무를 삭제하면 행과 함께 드라이브 파일도 휴지통으로 갑니다.

## 6. 웹 푸시 구현과 제약

### Apps Script에서 웹 푸시가 되나요? → **네, 내장 구현으로 됩니다.**

Apps Script V8 에는 WebCrypto·Node crypto 가 없지만, `Code.gs` 안에 **순수 JavaScript(BigInt) 구현**을 넣어 Apps Script가 직접 계산·발송합니다.

- P-256 ECDSA(ES256) **VAPID JWT** 서명 (RFC 8292) — RFC 6979 결정적 서명
- P-256 ECDH + HKDF-SHA256 + **AES-128-GCM** (RFC 8291 `aes128gcm` 본문 암호화, RFC 8188 헤더: salt·rs·keyid)
- `UrlFetchApp` 으로 `Authorization: vapid t=…, k=…`, `Content-Encoding: aes128gcm`, `TTL`, `Urgency` 헤더와 함께 푸시 서비스(FCM·Mozilla 등)로 POST

검증 방법:

1. `tests/run_tests.py` — 서버가 만든 푸시를 **파이썬 `cryptography` 로 실제 복호화**(구독 개인키로 ECDH→HKDF→AESGCM)하고 VAPID JWT 서명을 검증하며, **RFC 8291 §5 공식 시험벡터**와 바이트 단위 일치를 확인합니다.
2. Apps Script 편집기의 `selfTestCrypto()` — 실제 GAS 런타임에서 같은 시험벡터·자체서명을 확인합니다.
3. `push.test` API(설정 → 「테스트 알림 보내기」)로 실제 발송을 시험할 수 있습니다.

### 알림 흐름과 방해금지

1. 새 업무·댓글·상태 변경·재알림이 생기면 대상자별로 `알림` 시트에 기록합니다.
2. 각 교역자의 **방해금지(야간) / 예배 시간 억제** 설정과 **업무 시간**(화~토 09:30~17:30 · 주일 08:00~20:00 · 월 휴무)을 계산해, 지금이 억제·비업무 시간이면 `status=pending`, `deliverAfter=둘 중 더 늦은 시각`으로 대기시킵니다. 아니면 즉시 발송합니다. (관리자·유동 근무자 대상 알림은 업무 시간 제한을 받지 않습니다.)
3. **5분마다 도는 트리거**(`flushNotificationQueue`)가 시간이 지난 대기 알림을 보냅니다. 비업무 시간에는 일반 교역자 대상 알림을 보내지 않고 큐에 남겨 두었다가, 업무 시간이 열린 뒤 첫 트리거에서 발송합니다. 억제 구간이 바뀌거나 꺼지면 다음 트리거에서 바로 내보냅니다.
4. 교역자의 기기 구독이 없으면 `inapp`(앱 알림함에만 표시)으로 기록하고, 앱을 열고 있을 때의 폴링으로도 새 알림을 로컬 알림으로 띄웁니다.

### 추후 확장 포인트 (푸시 릴레이 / Google Chat)

- **외부 푸시 릴레이**: ScriptProperties `WT_PUSH_RELAY_URL`·`WT_PUSH_RELAY_KEY` 를 설정하면 서버가 내장 전송보다 먼저 릴레이로 POST 합니다.
  요청 JSON: `{ subscription:{endpoint, keys:{p256dh, auth}}, payload:{id, tag, title, body, url, taskId}, vapid:{subject, publicKey} }`
  (Cloudflare Worker + `web-push`, NAS의 Node 서버, Google Cloud Function 어디든 같은 모양으로 받으면 됩니다.)
- **Google Chat/앱 알림**: 같은 `알림` 큐에서 Chat incoming webhook 또는 Chat API 로 분기하는 함수를 `deliverNotification_` 에 추가하면 됩니다.
- **알려진 제약**: iOS Safari 는 **홈 화면에 추가한 웹앱(iOS 16.4+)** 에서만 웹 푸시를 허용합니다. 알림음·진동 여부는 기기·OS 설정을 따릅니다. Apps Script는 백그라운드 트리거 주기가 5분이라 완전한 실시간은 아니며, 즉시 발송은 요청 처리 중에 바로 이뤄집니다.

## 7. 데이터 구조 (스프레드시트)

| 시트 | 열 |
| --- | --- |
| `교역자` | id, token, name, role, isAdmin, active, createdAt, lastAccessAt, notifyJson, group(pastor·office·facility — 빈 값은 교역자), flexHours(빈 값 자동 · Y 유동 · N 공통 — v1.6.0), nasEnabled(빈 값 자동 · Y 허용 · N 관리자 차단 — v1.7.1), nasUrl(개인 NAS 주소 — 비우면 공통 기본값), nasFolderHint(폴더/권한 메모), nasUserHint(아이디 메모 — 비밀번호 저장 안 함) |
| `업무` | id, title, content, createdBy, createdAt, updatedAt, dueDate, archived, archivedAt, category(pastor·office·facility·common — 빈 값은 공통), originMessageId(파생 업무의 원본 단체창 메시지 — v1.6.0) |
| `대상자` | id, taskId, memberId, status, assignedAt, readAt, startedAt, doneAt |
| `메시지` | id, taskId, seq, senderId, kind(instruction·comment·system), body, createdAt, clientMsgId(중복 전송 방지 멱등 키 — v1.6.0. `taskId='group'` 이면 단체창) |
| `첨부파일` | id, taskId, messageId, name, mime, size, driveId, drivePath, uploaderId, createdAt |
| `읽음` | taskId, memberId, lastReadSeq, updatedAt |
| `설정` | key, value (`appName`, `driveFolderName`, `sharedDriveName`, `defaultNotify`, `worshipWindows`, `facilityFlexHours` 기본 `Y`, `groupNotify` 기본 `Y` — v1.6.0) |
| `알림` | id, memberId, type(task·comment·status·nudge·test·group), taskId, title, body, createdAt, deliverAfter, status(pending·sent·failed·inapp·muted·skipped), channel(webpush·relay·inapp), sentAt, readAt, error, actorId |
| `푸시구독` | id, memberId, endpoint, p256dh, auth, ua, createdAt, updatedAt, active, failCount |
| `업로드세션` | id, memberId, taskId, messageId, name, mime, size, folderId, drivePath, sessionUri, status(pending·done), fileId, createdAt, completedAt — 대용량 직접 업로드 세션(서버 전용, 브라우저에 반환하지 않는 값은 sessionUri뿐 아니라 모든 열이 비공개 스프레드시트에만 있음) |
| `채팅방` (v1.6.0) | id, name, type(`all`·`group`·`direct`), memberIdsJson, createdBy, createdAt, active, archived — `id='group'` 은 전체 채팅방(type=`all`, 활성 교역자·직원 자동 포함, name `전체 채팅방`), 단체방은 `r…`, 1:1방은 `dm:{작은id}_{큰id}` |

## 8. API (모두 `POST …/exec`, 본문 JSON `{action, token, …}`)

`ping` · `sync` · `settings.myNas.update` · `admin.member.nas.update` · `admin.members.list` · `task.create` · `task.get` · `task.poll` · `task.comment` · `task.status` · `task.nudge` · `task.archive` · `task.delete` · `task.assign` · `group.get` · `group.poll` · `group.post` · `group.read` · `rooms.list` · `room.create` · `room.update` · `calendar.list` · `member.add` · `member.update` · `member.reissue` · `member.delete` · `me.update` · `push.subscribe` · `push.unsubscribe` · `push.test` · `settings.update` · `file.get` · `upload.simple` · `upload.session` · `upload.complete` · `upload.list` · `upload.resume` · `upload.discard` · `notif.readAll`

- **이중 업로드(v1.4.0)**: `task.create`·`task.comment` 는 `attachmentCount`(0~100)를 받아, 파일은 나중에 하나씩 올린다고 알려 줍니다(내용이 비어도 파일이 있으면 허용). `upload.simple` `{taskId, messageId, file:{name, mime, data}}`(10MB 이하, 1요청 1파일) · `upload.session` `{taskId, messageId, name, mime, size}`(10MB 초과~1GB → `{uploadId, uploadUrl, chunkSize, name, size}`) · `upload.complete` `{uploadId, fileId}`. 첨부는 그 메시지를 보낸 사람 또는 관리자만 그 메시지에 붙일 수 있고, 메시지당 100개까지입니다. `sync.settings` 에 `maxFileMB:1024`, `maxFiles:100`, `directThresholdMB:10`, `chunkSizeBytes:8388608` 이 포함됩니다. 10MB 초과 첨부 메타에는 `direct:true` 와 `driveUrl` 이 붙습니다.

- 응답: `{ok:true, data:{…}}` 또는 `{ok:false, code, error}`
- 인증: 교역자·직원별 토큰. 관리자 전용 API는 `isAdmin` 교역자·직원만.
- 직군·분류 필드: `member.add`·`member.update` 는 `group`(`pastor`·`office`·`facility`, 한글 이름 허용, 생략 시 교역자)을 받고 멤버 응답에는 `group`·`groupLabel` 이 있습니다. `task.create` 는 `category`(`pastor`·`office`·`facility`·`common`, 생략/알 수 없는 값이면 대상자 직군에서 자동 결정)를 받으며, `sync` 목록·`task.get` 응답에 `category`·`categoryLabel` 과 대상자별 `group`·`groupLabel` 이 들어갑니다.
- 기존 시트에 새 열(`교역자.group`, `업무.category`)이 없으면 서버가 머리글만 자동으로 덧붙이며 기존 행·토큰은 바뀌지 않습니다.
- 업무 시간 밖 일반 교역자·직원: `sync` 는 `{outsideWorkHours:true, workHoursLabel, nextOpenAt}` 안내 메타와 빈 목록(`tasks:[]`, `notifications:[]`, `members:[]`)을 돌려주고, `task.*`·`file.get` 은 `code: OUTSIDE_WORK_HOURS` (+ `info:{outsideWorkHours, workHoursLabel, nextOpenAt}`)로 막습니다. 관리자는 항상 통과하며 `outsideWorkHours` 는 지금 시각이 업무 시간 밖인지만 알려 줍니다(배지 표시용).
- **v1.5.0 API**: `task.create` 응답 `{taskId, messageId, attachments, attachmentPending, category, categoryLabel, task(목록 요약), detail(task.get 과 같은 상세), dataVersion}`. `task.comment` 응답에도 `dataVersion`. `sync` 는 `dataVersion` 을 돌려주고 `since=<dataVersion>` 이면 `{unchanged:true, dataVersion, outsideWorkHours, workHoursLabel, nextOpenAt, serverTime, version}` 만 반환(시트를 읽지 않음). 비업무 시간 차단 응답의 `dataVersion` 은 `blocked:<버전>` 표식이라 업무 시간이 열린 첫 sync 는 항상 전체를 받습니다. `task.get` 은 실제 변화(`addedSystem`: 미확인→확인)가 있을 때만 데이터 버전을 올립니다. 다른 교역자의 `token` 은 관리자 `sync`·`member.add`·`member.reissue`(관리자 전용) 외에는 어떤 응답에도 포함되지 않습니다.
- **v1.6.0 API**: `group.get {limit, aroundMessageId, markRead}` → `{channel:{id,title,lastSeq,readSeq,memberCount}, messages[{id,seq,senderId,senderName,kind,body,createdAt,clientMsgId,attachments,assignments:[{taskId,title,dueDate,archived,statusCounts,total,allDone,canOpen,createdBy,createdByName,targets:[{memberId,name,status}]}]}], me:{id,isAdmin,isLeader,canCreate,flexHours}, dataVersion, serverTime}`. `group.poll {afterSeq, sinceData}` → 변동 없으면 `{unchanged:true,lastSeq,readSeq,dataVersion,serverTime,outsideWorkHours,nextOpenAt}`(시트 읽기 0, 락 없음), 변동 있으면 `{unchanged:false, messages, lastSeq, readSeq, badgeUpdates:{msgId:[배지…]}, dataVersion, …}`. `group.post {body, attachments?, attachmentCount?, clientMsgId}` → `{messageId, seq, message, clientMsgId, dataVersion, duplicate?}` (`groupNotify='N'` 이면 알림 생략). `group.read {seq}` → `{readSeq}`(줄지 않음). `task.assign {messageId, title?, content?, targetIds, dueDate?, category?, clientMsgId}` → `task.create` 와 같은 모양 + `originMessageId`, `groupSystemSeq`. `task.poll {taskId, afterSeq?, sinceData}` → 변동 없으면 `{unchanged:true,lastSeq,archived,dataVersion}`, 변동 있으면 `task.get` 과 같은 상세 + `addedSystem:false`(쓰기 0). `upload.list` → `{uploads:[{uploadId,taskId,target,messageId,name,mime,size,createdAt}]}`(본인 것만, 세션 URI 없음). `upload.resume {uploadId}` → `{uploadId, uploadUrl, chunkSize, name, mime, size, taskId, messageId}`(본인 것만, 7일 지났거나 버려진 세션은 `SESSION_EXPIRED`/`BAD_REQUEST`). `upload.discard {uploadId}` → `{discarded:true}`. `clientMsgId` 는 `group.post`·`task.comment`·`task.create`·`task.assign` 모두에서 멱등(같은 발신자·같은 키 → 기존 결과 + `duplicate:true`). `sync` 응답에 `group` 요약(`{id,title,lastSeq,readSeq,unreadCount,lastMessage}`)과 `me.isLeader`·`me.canCreate`·`me.flexHours` 가 추가되고, 비업무 시간 차단 응답에는 `group:null` 이 들어갑니다. `settings.update`·`member.update` 는 `facilityFlexHours`/`groupNotify`/`flexHours` 를 받습니다. `알림` 행 type `group` 은 `view:'group'`, `url:…?group=1` 로 발송됩니다.
- **다중 채팅방 · 일정 API (v1.6.0)**: `rooms.list` → `{rooms:[{id,name,type,members,memberIds,memberCount,lastSeq,readSeq,unreadCount,lastAt,lastMessage,canManage,archived}], me, outsideWorkHours, workHoursLabel, nextOpenAt, dataVersion}` (전체 채팅방 맨 위 + 나머지 lastAt 내림차순, 읽기 전용·락 없음). `room.create {type:'group'|'direct', name?, memberIds?, memberId?}` → `{room, existing, restored}` — 교역자 이상만(비교역자 `FORBIDDEN`), 만든 사람 자동 포함, 1:1 은 `dm:{작은id}_{큰id}` 로 중복 불가(보관된 방은 되살림). `room.update {roomId, name?, memberIds?/addMemberIds?/removeMemberIds?, archived?}` — 만든 사람·관리자·방에 속한 교역자 이상만, `all`(전체 채팅방)·`direct` 멤버 변경 불가. `group.get/poll/post/read`·`file.get`·`upload.*`·`task.assign` 은 선택적 `roomId`(기본 `group`)를 받아 **초대된 멤버만** 허용(관리자도 비회원 방은 FORBIDDEN) — 방 내용 관련 API 전부(`notice.list` 포함). 단 `room.update` 는 관리자·만든 사람·방에 속한 교역자 이상, 공지 쓰기(`notice.create/update/unpin/delete`)는 관리자만으로 서버가 방 멤버 여부를 따로 확인하지 않음, `group.post` 푸시는 그 방의 다른 활성 멤버에게만 `taskId=roomId` 로 발송. `calendar.list {year?, month?}` → `{connected, calendarConfigured, events:[{id,title,start,end,allDay,location,description}], tasks:[{id,title,dueDate,categoryLabel,createdByName,total,statusCounts,allDone,my}], year, month, ym, rangeStart, rangeEnd, calendarNote?, calendarId?(관리자만)}` (CalendarApp 권한/캘린더 없음 → 오류 없이 `connected:false`, 일정 5분 CacheService 캐시). `settings.update` 는 `adminHelperUrl`(기본 `https://iseongsan-web.github.io/church-admin-helper/`)과 `calendarId`를 받습니다.
- **개인별 NAS API (v1.7.1)**: `sync`·`me.update` 응답에 본인 `myNas:{enabled, disabledByAdmin, enabledRaw, url, effectiveUrl, isCustomUrl, folderHint, userHint, globalPortalUrl}` 가 포함됩니다(관리자 `sync`·`admin.members.list` 의 각 멤버에는 `nas` 가 함께 내려가고, 비관리자 응답의 다른 멤버에는 `nas`·`token` 이 전혀 없습니다). `settings.myNas.update {nasUrl?, nasFolderHint?, nasUserHint?}`(본인만, 비우면 공통 폴백, `nasEnabled` 지정 시 `FORBIDDEN`, 관리자 차단 상태면 `FORBIDDEN`). `admin.member.nas.update {memberId, nasEnabled?, nasUrl?, nasFolderHint?, nasUserHint?}` · `admin.members.list`(관리자 전용). 비밀번호 필드(`password`·`nasPassword` 등)가 비어 있지 않으면 `BAD_REQUEST` 로 거부하며 응답·시트 어디에도 비밀번호를 저장하지 않습니다. 성공 시 `dataVersion` 이 갱신되고 `MEMBERS` 스냅샷 캐시가 즉시 무효화됩니다.
- **PC 내부망·모바일 FTP API (v1.7.5)**: `myNas` 응답에 `pcPath`(적용 PC 경로)·`pcPathOwn`(개인 입력값)·`pcPathSource`(`own`·`default`·`ownUrl`·`portal`)·`mobileFtpUrl`·`mobileFtpUrlOwn`·`mobileFtpSource`(`own`·`default`)·`globalPcPath`·`globalMobileFtpUrl` 이 추가됩니다. `settings.myNas.update`·`admin.member.nas.update` 는 `nasPcPath`·`nasMobileFtpUrl` 을 추가로 받고, `설정` 시트 기본값 `nasDefaultPcPath`·`nasDefaultMobileFtpUrl` 은 `settings.update`(관리자)로 저장하며 `settings` 응답에 함께 내려갑니다(값이 없으면 빈 문자열).
- **읽기/쓰기 락 분리(v1.6.0)**: 쓰기 API만 `LockService` 로 직렬화합니다. `sync`·`file.get`·`ping`·`group.poll`·`task.poll`·`upload.list`·`upload.resume` 은 락을 잡지 않으며, `task.poll`·`group.poll` 은 시트에 쓰지 않습니다. `task.create`·`task.comment`·`task.assign`·`group.post` 의 웹 푸시 발송은 락을 놓은 뒤에 하고, 발송 상태(`sent`/`failed`/`pending`) 기록만 짧게 다시 잠급니다. 스냅샷 캐시는 `CacheService` 90KB 청크(`WT_SNAP_<dataVersion>_<시트>`)이고, 쓰기 요청 처리 중에는 스냅샷을 읽지 않고(`__dirtyExec`) 버전이 바뀌면 새 키가 됩니다. 7일 지난 `pending` 업로드 세션은 `upload.list`/`upload.session`/`upload.complete` 때 `expired` 로 정리됩니다.

## 9. 검증

```bash
python3 tests/run_tests.py          # 백엔드 95개 확인 (QuickJS 모의 Google 환경)
python3 tests/workhours_test.py     # 업무 시간 경계값(17:30)·차단·알림 큐·방해금지 결합 85개 확인
python3 tests/groups_test.py        # 직군(교역자·사무직원·관리직원)·업무 분류·기존 데이터 호환·직군별 업무 시간·관리직원 유동 기본 47개 확인
python3 tests/ui_test.py            # 모바일 390×844 Playwright UI 44개 확인
python3 tests/workhours_ui_test.py  # 업무 시간 밖 안내 화면·관리자 배지 UI 17개 확인
python3 tests/groups_ui_test.py     # 직군 필터·직군별 전체 선택·업무 분류·관리자 직군 수정 UI 37개 확인
python3 tests/dragdrop_ui_test.py   # 업무지시 바로 아래 파일 첨부 드롭존·드래그 앤 드롭·누적/중복/삭제·최대 100개·모바일·데스크톱 UI 32개 확인
python3 tests/upload_test.py        # 이중 업로드 백엔드 58개 확인(세션·Origin 헤더·폴더/세션/크기 검증·정원 100개·중복 이름·시트 자동 생성)
python3 tests/upload_ui_test.py     # 이중 업로드 UI 30개 확인(100개 순차 전송·진행률·beforeunload·11MB 직접 2청크 PUT·청크 500 재시도·댓글 첨부·데스크톱)
python3 tests/v150_test.py          # v1.5.0 백엔드 36개 확인(배치 쓰기·응답 task/detail·경량 sync·스냅샷 캐시·토큰 비노출)
python3 tests/v150_ui_test.py       # v1.5.0 UI 52개 확인(SW network-first·자동 새로고침·버전 표시·빠른 지시·경량 sync·계정 전환 가드·PC/모바일 초대·수동 복사 창·데스크톱 1280)
python3 tests/v160_test.py          # v1.6.0 백엔드 152개 확인(17:30 경계·유동 근무·권한·단체창·업무로 배정·배지·멱등·무락 폴링·스냅샷 캐시·업로드 복구·하위 호환)
python3 tests/v160_ui_test.py       # v1.6.0 UI 79개 확인(6탭·채팅방·낙관 말풍선·실패 재보내기·배정 시트·배지·task.poll/group.poll 4/8/60초·백그라운드 업로드·재시도·IndexedDB 복원·배너·17:30 안내·유동 근무·관리자 설정·데스크톱 1280)
python3 tests/v170_test.py          # v1.7.0 백엔드 93개 확인(공지 RBAC·방 격리·버전 충돌·소프트 삭제·하위 호환·NAS 스킴 검증·backup.manifest·캐시 무효화)
python3 tests/v170_ui_test.py       # v1.7.0 UI 52개 확인(공지 바 접기/펼치기·이전 공지·관리자 낙관 CRUD·비관리자 읽기 전용·공통 NAS 열기·<1,000ms 타이밍)
python3 tests/v171_test.py          # v1.7.1 백엔드 80개 확인(개인별 NAS 4열 스키마·본인 수정·관리자 지정·비노출·스킴/비밀번호 거부·차단·캐시 무효화)
python3 tests/v171_ui_test.py       # v1.7.1 UI 44개 확인(내 NAS 카드 낙관 저장/롤백/되돌리기·관리자 멤버 목록 9명 390px·차단 숨김·XSS·<1,000ms)
python3 tests/v175_test.py          # v1.7.5 백엔드 131개 확인(PC/FTP 2열 스키마·검증·자격증명/비밀번호 거부·기본값 폴백·격리·캐시 무효화)
python3 tests/v175_ui_test.py       # v1.7.5 UI 46개 확인(PC·모바일 기기별 NAS 시트·4행 복사·토글·설정 두 칸·관리자 편집·<100ms)
python3 tests/v176_test.py          # v1.7.6 백엔드 122개 확인(루트 UNC \\192.168.0.43 · 휴대폰 http(s) 주소 · 거부 규칙 · 비밀번호 거부 · 기본값 · 덮어쓰기 · 격리 · 캐시)
python3 tests/v176_ui_test.py       # v1.7.6 UI 40개 확인(PC 루트 UNC 시트 · 모바일 http 시트 「열기 ↗」 · 설정 덮어쓰기 · 인라인 오류 · 관리자 편집 · <100ms)
python3 tests/v177_test.py          # v1.7.7 검증 86개 확인(isgnas:// URI · SeongsanNAS_Setup.cmd ASCII·HKCU·base64→open_nas.ps1 · PS 5.1·UNC 허용/거부 규칙 재현 · Uninstall.cmd · 서버 1.7.6 유지)
python3 tests/v177_ui_test.py       # v1.7.7 UI 39개 확인(PC 1클릭 버튼·도우미 다운로드 2종·한글/공백 폴더 URI·http 열기 유지·모바일 그대로·오류 0)
python3 tests/v178_test.py          # v1.7.8 검증 81개 확인(isgnas://open/?path= 슬래시 정규형 · path 파라미터 추출 · 따옴표/공백 정리 · $args[0] · 거부 raw 로그 · 필수 허용 5사례·허용 11·거부 19 재현)
python3 tests/v179_test.py          # v1.7.9 검증 77개 확인(진행 중 폴링 중복 방지·닫힌 화면 폴링 0·숨김/복귀 · 썸네일 중복 제거·10장 묶음·부분 실패 격리 · meta.timings 숫자 5개·PII 0 · task.create 시트 호출 절감 · 채팅방 권한·버전/README 정합성)
python3 tests/v179_ui_test.py       # v1.7.9 UI 16개 확인(Playwright: rooms.list·task.poll·group.poll 진행 중 중복 0 · 닫힌 업무 폴링 0 · 화면 보이는 사진 우선 10+4 묶음 · 재진입/새로고침 0요청 · meta.timings)
python3 tests/v180_worklog_test.py  # v1.8.0 업무일지·교적 백엔드 93개 확인(교적 member_id 불변 PK·격리 시트 10개·상담 상세 제한 저장소 fail-closed·정책 4가지·5대 엣지·보상 롤백)
python3 tests/v180_worklog_ui_test.py  # v1.8.0 업무일지 UI 29개 확인(상단 일지·하단 6탭 불변·작성/상세/수정/취소/성도 정정·상세 클릭 전 요청 0·브라우저 저장소 저장 0·콘솔 오류 0)
python3 tests/v181_scope_admin_test.py  # v1.8.1 일지권한·표시 담당 백엔드 72개 확인(관리자 전용 scopes.list/update·비관리자 FORBIDDEN·정규화·수식 주입 거부·SCOPE_UPDATE before/after·교역자 공통 라벨 경고·CacheService 미사용·profile.assignment 본인 표시 이름만·권한 필드/타인 FORBIDDEN·SCOPES 불변)
python3 tests/v181_scope_admin_ui_test.py  # v1.8.1 UI 44개 확인(Playwright 390×844: 내 정보 담당 부서·교구 입력/저장/즉시 반영·비관리자 관리자 메뉴 없음·관리자 일지권한 목록/편집/칩/경고/저장 잠금/오류·토스트·저장소 위생·오류 0, 스크린샷 v181-*.png 3장)
python3 tests/backup_test.py        # NAS 백업 스크립트 38개 확인(정적 검사 + 규칙 미러 시뮬레이션)
python3 tests/rooms_test.py         # 다중 채팅방 백엔드 97개 확인(채팅방 시트·rooms.list/create/update·1:1 중복 방지·멤버 전용 격리·푸시 수신자·task.assign·보관·정렬·안 읽음·근무시간)
python3 tests/rooms_ui_test.py      # 다중 채팅방·일정·행정도우미 UI 58개 확인(6탭 390px·목록·만들기 시트 프리셋·1:1·방 설정·배정 미리 선택·알림 딥링크·월간 달력·흰색 불투명 시트·데스크톱 1280, 스크린샷 rooms-01~05)
python3 tests/calendar_test.py      # 일정·행정도우미 백엔드 29개 확인(calendar.list 연결/폴백·5분 캐시·업무 마감 권한·adminHelperUrl 설정)
```

`ui_test.py` 는 같은 백엔드(`Code.gs`)를 QuickJS로 돌려 API 응답을 만들고, Playwright Chromium(390×844)으로 실제 화면을 조작해 검증합니다. 스크린샷은 `downloads/church-task-talk/` 에 저장됩니다(v1.7.1: `v171-member-nas-settings.png`, `v171-admin-member-nas-list.png`).

## 10. 파일 첨부(새 업무 작성)

- 새 업무 작성 폼은 **제목 → 지시 내용 → 파일 첨부 → 대상자 → 업무 분류 → 마감일** 순서이며, 파일 첨부 영역(`#composeDropzone`, 점선 드롭존)은 지시 내용 입력 바로 아래에 있습니다.
- 드롭존에 데스크톱에서 파일을 끌어다 놓으면 여러 번 나누어 놓아도 기존 목록에 누적됩니다(이름·크기·형식이 같은 파일은 건너뜀, 최대 **100개**·파일당 최대 **1GB**). 모바일에서는 드롭존을 눌러 파일을 선택합니다.
- 선택된 파일 목록은 `max-height` 스크롤 영역에 **총 N개 · 용량** 요약과 **전체 비우기** 버튼과 함께 표시됩니다. 10MB를 넘는 파일은 칩에 **드라이브 직접** 배지가 붙고, 전송 시 브라우저가 공유드라이브로 직접 청크 업로드합니다.
- 전송 중에는 진행 바와 `파일 3/12 · 42% · 공유드라이브 직접 업로드 중` 상태가 표시되고, 업로드 중 탭을 닫으려 하면 브라우저가 이탈 경고(`beforeunload`)를 띄웁니다. 중간에 실패하면 「남은 파일 다시 시도」 버튼으로 멈춘 파일부터 이어서 올립니다(이미 만들어진 업무·메시지에 그대로 붙음).
- 업무 상세 대화방의 댓글 입력 영역(`.composer`)에도 파일을 끌어다 놓을 수 있습니다.
- v1.5.0 부터 앱 핵심 파일은 **network-first** 라 새 배포가 바로 반영됩니다. 그래도 `index.html` 의 자산 쿼리(`?v=1.8.0`)와 `sw.js` 의 `CACHE_NAME`(`church-task-talk-v18`), `app.js` 의 `APP_VERSION` 은 함께 올립니다. `gas-backend/Code.gs` 의 `APP.VERSION` 은 서버 변경이 있을 때만 올립니다 — v1.8.0 은 서버 1.8.0(업무일지·교적 연동 1차 MVP)이라 **Apps Script 새 버전 배포가 필요**하고, v1.7.7·v1.7.8 은 화면만 배포(서버 1.7.6 유지)였습니다.

## 11. 배포 후 관리자 확인 2가지 (코드 아님)

배포(Apps Script 새 버전 16 + GitHub Pages `main`) 뒤에 손으로 한 번만 해 주면 되는 두 가지입니다.

- [ ] **① 교회 통합 캘린더 `calendar.readonly` 승인** — `일정` 탭에 교회 일정(주황 점)이 보이게
  1. 교회 Workspace 계정(`iseongsan@i-seongsan.or.kr`)으로 Apps Script 프로젝트 「교회 업무지시 API」 편집기를 엽니다.
  2. `appsscript.json` 의 `oauthScopes` 에 `https://www.googleapis.com/auth/calendar.readonly` 가 없으면 추가하고(있으면 그대로), 편집기에서 아무 함수(예: `showSetupInfo`)를 한 번 실행해 권한 승인 창에서 **Google 캘린더 보기**를 허용합니다.
  3. 앱 `일정` 탭에서 교회 통합 캘린더 일정이 보이고 `calendar.list` 응답이 `connected:true` 이면 완료입니다. 승인 전까지는 업무 마감 일정만 표시되고 오류는 나지 않습니다.
- [ ] **② 교회 PC 에서 `ops/nas-weekly-backup/` 첫 시험 실행 + `backup.manifest` 대조** — 주간 NAS 백업
  1. `ops/nas-weekly-backup/README.md` 순서대로 `config.example.json` 을 `config.json` 으로 복사해 값을 채웁니다(`adminToken` 은 그 PC 의 `config.json` 에만 저장).
  2. `sync_to_nas.ps1 -DryRun` 으로 무엇을 복사할지·빠진 파일을 먼저 확인합니다.
  3. `-DryRun` 없이 한 번 실행한 뒤 `logs\*.summary.txt` 에서 **`빠진 파일 0개`**(서버 `backup.manifest` 와 대조)와 NAS 폴더의 `연-월\방구분_이름\파일_파일ID.ext` 를 확인합니다. 다시 실행했을 때 `건너뜀(동일)` 로만 끝나면 정상입니다.
  4. `register_weekly_task.ps1` 로 주간 예약(기본 일요일 02:00)을 등록합니다(등록 뒤 `Start-ScheduledTask` 로 한 번 더 확인).

### 평문 HTTP/FTP NAS 사용 시 주의 (보안 거래 조건)

교회 NAS 는 HTTPS 443 이 응답하지 않아 `nasPortalUrl` 이 **HTTP 평문 주소**(`http://…ipdisk.co.kr`)이고, 휴대폰 FTP(`ftp://…`)도 암호화되지 않는 평문 통신입니다. 그래서:

- 앱과 서버는 NAS 주소에 **자격증명(`user:pass@` · 아이디 · 비밀번호)이 들어간 것을 거부**하고 비밀번호를 저장하지 않습니다. 비밀번호는 NAS 관리 화면·휴대폰 FTP 앱의 로그인 창에서만 입력하고 앱에는 저장하지 마세요.
- **HTTP/FTP 주소로는 교인 개인정보·주민번호·연락처 명단·계약서·재정 문서 같은 민감한 파일을 주고받지 마세요.** 첨부와 민감 자료는 앱 안(비공개 공유드라이브 `업무지시_자료`, 로그인 토큰 인증)과 교회 PC 내부망(SMB `\\192.168.x.x\공유폴더`, `isgnas://` 1클릭 열기)으로만 다룹니다.
- 공용 Wi-Fi 에서 HTTP/FTP NAS 주소를 열지 말고, 가능하면 NAS 에서 HTTPS 인증서나 WireGuard VPN 을 켜세요.

## v1.8.0 업무일지·교적 연동 1차 MVP (상세 설계)

> **2026-12-31 라이브 배포(v1.8.0 · Apps Script 버전 16).** 앱 버전 표시 `APP_VERSION 1.8.0` · `CACHE_NAME` `church-task-talk-v18` · 자산 쿼리 `?v=1.8.0` · 서버 `APP.VERSION` 1.8.0 · 모듈 표시 `WORKLOG_VERSION` = `1.8.0` · `APP.WORKLOG_VERSION` = `1.8.0`. 실제 교적(`교우명부`)은 아직 이관하지 않아 `교적` 시트가 비어 있고, 코드·시험은 가상(더미) 성도 데이터로만 검증합니다.

### 1차 MVP 범위 (구현됨)
- **진입점**: 상단 바 `일지` 버튼(`#topBarWorklog`)과 `설정 → 바로가기 → 📝 업무일지`(`#settingsWorklogLink`). 기존 `채팅방·업무·일정·대상자별·알림·설정` 6탭과 `NAS ↗`·`행정도우미 ↗` 는 그대로입니다(하단 탭은 6개 고정 회귀 테스트를 깨지 않도록 늘리지 않았습니다).
- **화면**: 업무일지 목록(임시저장·제출됨·취소됨 배지, 버전 칩) / 작성(작성일·작성자·담당 부서·교구 자동 입력, 오늘 한 일·업무 유형·진행 상태·미완료·다음 일정·협조 요청, 성도 검색 후 **명시적 선택 chip**(`이름 [member_id] · 교구/속회`), 선택적 `상담 상세(지정 권한자 전용)` 토글) / 상세(항목·연결 성도·공개 목회이력, `상담 상세 보기` 버튼을 누를 때만 `pastoral.detail.get` 호출 — 미리 불러오지 않음) / 성도별 목회 이력(날짜순) / 수정(변경 사유 필수) / 일지 취소(사유 입력, 소프트 삭제) / 성도 오선택 정정(reassign).
- **메모리 전용**: 업무일지·교적·목회이력·상담 상세는 브라우저 `state.worklog` 메모리에만 둡니다. `localStorage`·`IndexedDB`·Cache Storage·Service Worker 캐시·`sync` 폴링·푸시 알림 어디에도 저장/전송하지 않습니다.

### 새 시트 (기존 12개 시트 스키마 0열 변경 · `WORKLOG_SHEETS` 로 격리, 지연 생성)
| 키 | 시트 | 열 |
|---|---|---|
| `CRM` | 교적 | `member_id`(PK·서버 발급 불변 `M-000001…`) · `name` · `gender` · `relation` · `member_type` · `age` · `title` · `title_raw` · `title_tags` · `grand_parish`(대교구) · `parish`(교구) · `cell`(속회) · `affiliation_year`(예: 2026/2027) · `household_head`(신앙세대주) · `status` · `updated_at` |
| `WORKLOGS` | 업무일지 | `worklog_id` · `author_id` · `work_date` · `dept` · `parish` · `status`(DRAFT/SUBMITTED/DELETED) · `version` · `created_at` · `submitted_at` · `deleted_at` · `delete_reason` · `idempotency_key` |
| `ITEMS` | 업무일지항목 | `item_id` · `worklog_id` · `work_type` · `content` · `progress_status` · `is_incomplete` · `next_schedule` · `coop_request` · `updated_at` |
| `LINKS` | 일지교적연결 | `link_id` · `worklog_id` · `item_id` · `member_id` · `history_id` · `record_type` · `status`(ACTIVE/CANCELLED) · `created_at` |
| `HISTORY` | 목회이력 | `history_id` · `member_id` · `item_id` · `occurred_date` · `pastor_id` · `category`(심방/전화/상담/입원·회복/경조사/새가족) · `public_summary` · `follow_up_date` · `org_grand_parish_snapshot` · `org_parish_snapshot` · `org_cell_snapshot` · `org_year_snapshot` · `status` · `version` · `updated_at` — **상담 상세는 저장하지 않음** |
| `AUDIT` | 감사로그 | `audit_id` · `actor_id` · `action`(CREATE/READ/READ_DETAIL/UPDATE/DELETE/REASSIGN_MEMBER/DENY) · `target_type` · `target_id` · `result` · `reason` · `meta_json`(식별자·개수만 — 상세·성도 이름 금지) · `created_at` |
| `SCOPES` | 일지권한 | `user_id` · `grand_parishes` · `parishes` · `cells` · `depts` · `view_all` · `view_past_history` · `delegated_member_ids` · `updated_at` · `updated_by` |
| `REVISIONS` | 일지버전 | `revision_id` · `worklog_id` · `version` · `reason` · `author_id` · `snapshot_json`(되돌리기용 일반 스냅샷 — 상세·성도 이름 없음) · `created_at` |
| `IDEMPOTENCY` | 일지요청키 | `idempotency_key` + `user_id` 기준 · `action` · `payload_hash` · `worklog_id` · `result_json` · `created_at` |
| `APPROVALS` | 결재 | `approval_id` · `target_type` · `target_id` · `approver_id` · `status` · `reason` · `decided_at` · `updated_at` (2차 결재 연동 훅 — 1차는 읽기만 하고 수정하지 않음) |

- **상담 상세 제한 저장소**: ScriptProperty `WORKLOG_RESTRICTED_DB_ID` 가 가리키는 **별도 스프레드시트**의 「상담상세보안」 시트(`history_id`, `detail_text`, `allowed_user_ids`(JSON 배열), `updated_at`, `updated_by`)에만 저장합니다. 편집기에서 `setupWorklogRestrictedDb()` 를 한 번 실행해 만듭니다.
- **fail-closed**: `WORKLOG_RESTRICTED_DB_ID` 가 없으면 상세가 포함된 제출·임시저장은 `DETAIL_UNAVAILABLE` 로 거절하고(메인 시트로 대체 저장 금지), `pastoral.detail.get` 은 권한자에게도 `NOT_FOUND_OR_DENIED` 만 돌려줍니다.
- **CacheService 미사용**: 업무일지·교적·목회이력·감사로그 표는 `wlRead_` 로 요청 안에서만 읽습니다(`snapshotPut_`/`cachePutBig_` 미호출 — 평문 캐시 금지).

### 새 API (모두 기존 토큰 인증 · 쓰기는 기존 `LockService` 공통 경로 + 보상 롤백 `_wlTx`)
`worklog.list` · `worklog.get` · `worklog.saveDraft` · `worklog.submit` · `worklog.update` · `worklog.delete` · `worklog.reassignMember` · `worklog.member.add`(관리자) · `worklog.audit.list`(관리자) · `member.search` · `pastoral.history` · `pastoral.detail.get`
(편집기 직접 실행: `setupWorklogRestrictedDb()`, `worklogImportMembers(rows)` — 교적 일괄 등록, 고유번호는 서버가 발급)

### 2026-12-31 사용자 확정 정책 4가지
1. **교구·속회 이동 전(과거) 목회이력**: 조직 스냅샷(`org_grand_parish_snapshot`·`org_parish_snapshot`·`org_cell_snapshot`·`org_year_snapshot`)은 이동 후에도 보존하고, 현재 조직과 다른 스냅샷의 이력은 **담임목사(`role` 에 '담임목사')·행정목사(`role` 에 '행정목사')만** 열람합니다. 이전 교구 담당자·현재 담당 일반 교역자·관리자(isAdmin 이어도 역할이 '목사'이면)·일반 직원은 목록에서 제외되고 상세도 `NOT_FOUND_OR_DENIED` 입니다. 명시 위임(`delegated_member_ids`)은 현재 조직 접근만 열고 이동 전 이력은 열지 않습니다.
2. **결재 완료 일지 수정**: 결재를 무효화하지 않습니다. 응답에 `approval_preserved: true` 와 `approval_status` 를 담고, `결재` 시트 행은 글자 하나 바꾸지 않습니다. 수정은 `version` +1 · 변경 사유 필수 · `일지버전` 스냅샷 · 감사 `UPDATE` 로 남깁니다.
3. **보존 기간**: `WORKLOG_POLICY.RETENTION_YEARS = 3`, `RETENTION_DAYS = 1095` (감사로그·백업 보존 3년). `worklog.list`·`worklog.audit.list` 응답에도 함께 내려줍니다. (실제 파기·백업은 2차 운영 작업)
4. **교적 고유번호**: `member_id` 는 서버가 발급하는 불변 PK(`M-000001` 형식)이며 이름은 키가 아닙니다. `worklogImportMembers`·`worklog.member.add` 는 `member_id` 가 없으면 이름이 같아도 새 번호를 발급하고, 같은 `member_id` 가 있으면 번호를 바꾸지 않고 내용만 갱신합니다. `member.search` 는 항상 목록(`members[]` · `auto_matched: false`)만 돌려주며 이름만으로 자동 매칭하지 않습니다.

### 5대 엣지 케이스 처리 (1차 MVP)
1. **동명이인 오선택·수정**: `member.search` 결과에 `member_id`·교구·속회를 함께 표시해 명시적으로 선택. 오선택은 `worklog.reassignMember`(사유 필수)로 옛 연결·이력을 `CANCELLED` 보존하고 새 연결·이력을 만들며 상담 상세는 새 `history_id` 로 옮기고 옛 행을 지웁니다. 감사 `REASSIGN_MEMBER`.
2. **제출 일지 수정·삭제**: `worklog.update` 는 변경 사유 필수, `version` +1, 변경 전 스냅샷을 `일지버전`에 보존(제출된 항목 행 삭제 금지). `worklog.delete` 는 소프트 삭제(`DELETED`·`deleted_at`·`delete_reason`)이고 연결 `LINKS`·`HISTORY` 를 같은 트랜잭션에서 `CANCELLED` 로 바꾸며 어떤 행도 물리 삭제하지 않습니다.
3. **중복 제출 멱등성**: 클라이언트가 제출 의도마다 `idempotencyKey` 를 만들고 버튼을 잠급니다. 서버는 사용자+키로 최초 결과를 재생(`idempotent: true`), 같은 키에 다른 내용은 `IDEMPOTENCY_CONFLICT`, 한 항목에 같은 성도는 `DUPLICATE_MEMBER`, `(item_id, member_id)` ACTIVE 유일 유지. 중간 쓰기 실패 시 `_wlTx` 보상 롤백(추가 행 삭제·수정 행 복원·제한 저장소 상세 삭제)으로 고아 이력 0.
4. **교구·속회 이동**: 스냅샷 보존 · 열람은 현재 조직 기준 · 이전 담당자 거부 · 이동 전 이력은 정책 1(담임·행정목사만).
5. **상담 상세 비공개**: 분리 저장 + 별도 권한(`allowed_user_ids`) + 추가로 현재 성도 범위·과거 이력 역할 재검증. 응답·목록·검색·이력·`sync`·감사 `meta_json`·`일지버전`·CacheService·메인 DB 어디에도 상세 원문이 없습니다. 권한 없는 `pastoral.detail.get` 은 존재 여부와 무관하게 같은 `NOT_FOUND_OR_DENIED` 를 돌려주고 `DENY` 감사만 남깁니다.

### 검증
- `python3 tests/v180_worklog_test.py` — 위 5대 엣지·정책 4가지를 가상 성도 데이터로 검증(상세 원문이 새는지 메인 DB 전 셀·CacheService·감사로그·응답 전수 검사 포함).
- 같은 기능은 `python3 tests/v180_worklog_ui_test.py`(Playwright 390×844)와 기존 회귀 테스트 전체로도 확인합니다.

### 배포 후 남은 운영 작업 (2026-12-31 v1.8.0 배포 기준)
- 실제 교적 이관(교우명부 → `교적` 시트, 2026 속회 기준 `affiliation_year=2026`, 2027 개편 시 같은 `member_id` 로 조직만 갱신), `일지권한` 범위 행 등록.
- `WORKLOG_RESTRICTED_DB_ID` 전용 스프레드시트 공유 범위(교회 계정만 · 제한됨) 확인과 3년 백업·파기 절차 확정.
- 앱 버전 상향(`APP_VERSION` 1.8.0 · `sw.js` 캐시 이름 `church-task-talk-v18` · 자산 쿼리 `?v=1.8.0` · 서버 `APP.VERSION` 1.8.0)과 Apps Script 새 버전(16)·GitHub Pages `main` 배포 완료.

### 2차·3차로 남긴 것 (1차는 확장 훅만)
- **2차**: 미완료 업무 이월·반복 업무, 확인·결재·반려·재제출 흐름(`결재` 시트 활용), 교적 변경 요청 큐, 필요한 대상만 알림(상담 내용 제외), 일지권한 관리 화면.
- **3차**: 권한별 대시보드, 주간·월간 집계, PDF·엑셀 출력(상담 상세 제외), 성도별 날짜순 검색 고도화.
