/**
 * 교회 업무지시 API — Apps Script 백엔드 (단일 파일, V8)
 *
 * 인천성산교회 교역자·직원용 「업무지시 메신저(PWA)」 백엔드입니다.
 *  · 새 스프레드시트 DB + 교회 공유드라이브 「업무지시_자료」 폴더 사용 (기존 행정 도우미와 완전 분리)
 *  · 직군: 교역자(pastor) · 사무직원(office) · 관리직원(facility). 업무 분류: 교역자·사무직원·관리직원·공통(common)
 *    - 기존 교역자 시트의 group 값이 비어 있으면 교역자(pastor)로 자동 호환, 기존 업무의 category 가 비어 있으면 공통(common)
 *  · 교역자·직원별 개인 토큰(초대 링크) 인증
 *  · 업무/대상자/메시지/첨부파일/읽음/알림/푸시구독 시트
 *  · Web Push(VAPID + RFC 8291 aes128gcm)를 순수 자바스크립트(BigInt)로 직접 암호화해 전송
 *  · 이중 파일 업로드(최대 100개 · 파일당 1GB):
 *      - 소용량(10MB 이하): 브라우저 → Apps Script(upload.simple) → 공유드라이브 「업무지시_자료」 (파일당 1요청)
 *      - 대용량(10MB 초과 ~ 1GB): Apps Script 가 만든 Drive API v3 Resumable Upload 세션 URL 로
 *        브라우저가 8MB 청크를 Google 공유드라이브에 직접 PUT → upload.complete 에서 폴더·세션 소유 검증 후 첨부로 연결
 *      - 브라우저에는 OAuth 토큰을 절대 내려주지 않고, 단일 파일 전용 1회성 세션 URI만 내려준다
 *  · 방해금지 시간(야간·예배 시간)에는 알림을 대기시켰다가 시간이 지나면 자동 발송(5분 트리거)
 *  · 업무 시간(Asia/Seoul): 화~토 09:30~17:30 · 주일 08:00~20:00 (월요일 휴무)
 *    - 일반 교역자·직원(non-admin)은 업무 시간에만 업무를 보고, 비업무 시간에는 알림도 대기시켰다가 업무 시간에 발송
 *    - 관리자(isAdmin: 'Y' — 복수 관리자 지원)는 업무 시간과 무관하게 항상 사용
 *    - 관리직원(관리권사)은 기본 유동 근무(설정 facilityFlexHours='Y', 멤버별 flexHours 로 개별 지정)로 업무 시간 예외
 *  · v1.6.0: 채팅방(taskId 고정값 'group' = 전체 채팅방) · 단체 메시지에서 파생 업무 배정(task.assign/originMessageId) ·
 *    읽기 전용 폴링(group.poll/task.poll)·clientMsgId 멱등·CacheService 90KB 청크 스냅샷 캐시·락 해제 후 푸시 발송
 *  · v1.6.0 다중 채팅방: 시트 「채팅방」(all·group·direct) · rooms.list / room.create / room.update ·
 *    모든 채팅방 메시지·첨부파일·읽음은 기존 taskId 열에 roomId 를 저장(다른 시트 스키마 변경 없음)
 *  · v1.7.0 공지(관리자 전용 작성·수정·고정 해제·삭제 — notice.list/create/update/unpin/delete) ·
 *    시트 「채팅방」에 activeNoticeId 열 1개 추가 · 새 시트 「공지」 · 공지 쓰기 즉시 CacheService 무효화 ·
 *    NAS 외부접속 주소 설정(nasPortalUrl·nasSmbHint — 주소는 시트 설정에만 저장, 코드에 하드코딩 금지) ·
 *    관리자 전용 백업 매니페스트(backup.manifest — 첨부파일 메타데이터만, 읽기 전용)
 *  · v1.7.1 개인별 NAS 설정: 시트 「교역자」 끝에 nasEnabled·nasUrl·nasFolderHint·nasUserHint 4열 추가(빈 값 하위 호환) ·
 *    관리자 지정(admin.member.nas.update·admin.members.list) + 본인 수정(settings.myNas.update — 자기 것만, 비밀번호 저장 금지) ·
 *    sync/myNas 응답에는 로그인한 본인의 해석된 myNas 만(다른 멤버 nas 값은 비관리자에게 절대 비노출)
 *  · v1.7.4: 사진 썸네일 묶음 file.thumbs(읽기 전용·최대 10장·항목별 부분 실패) · task.assign 슬림화(MESSAGES 1읽기·1배치 쓰기)
 *    + 응답 originMessage.assignment(클라이언트가 후속 sync 없이 원본 말풍선 배지를 서버 값으로 교체)
 *  · v1.7.5: PC 내부망·모바일 FTP 분리 — 시트 「교역자」 끝에 nasPcPath(UNC·smb://·http(s)://) · nasMobileFtpUrl(ftp·ftps·sftp 또는 호스트[:포트][/경로] → ftp://)
 *    2열 추가(빈 값 하위 호환) · 설정 시트 선택 기본값 nasDefaultPcPath · nasDefaultMobileFtpUrl(없으면 빈 값 폴백) ·
 *    URL 자격증명(user:pass@)·javascript:/data:/vbscript:/file: 거부 · 비밀번호 필드는 어떤 이름이든 거부
 *  · v1.7.6: NAS 루트 UNC(\\192.168.0.x — 공유폴더 없이 서버만, 끝 \\ 선택) 허용 · 휴대폰 접속 주소에 http:// · https:// 허용(ipDISK 웹 등)
 *    (루트 UNC \\서버 도 \\서버\공유폴더 와 같은 UNC 규칙으로 저장·표시, http(s) 는 nasUrl 과 같은 자격증명 거부 규칙)
 *  · v1.7.9: 요청별 시간 계측 meta.timings{lockWaitMs, readMs, writeMs, postLockMs, totalMs}(숫자만 — 토큰·본문·이름 없음) ·
 *    요청 안에서 연 시트 객체 재사용(_sheetCache) · task.create 의 업무 ID 확인과 다음 빈 행을 한 번에(taskIdTakenAndNextRow_) ·
 *    file.thumbs 항목별 예외 격리(한 장이 실패해도 나머지 썸네일은 정상 반환) · 시트 스키마 변경 없음
 *
 *  · v1.8.0 (2026-12-31 라이브 배포): 업무일지·교적 연동 1차 MVP — 새 격리 시트 WORKLOG_SHEETS(교적·업무일지·업무일지항목·일지교적연결·
 *    목회이력·감사로그·일지권한·일지버전·일지요청키·결재) · 상담 상세는 WORKLOG_RESTRICTED_DB_ID 별도 스프레드시트에만(fail-closed) ·
 *    API worklog.list/get/saveDraft/submit/update/delete/reassignMember/audit.list · member.search · pastoral.history/detail.get ·
 *    교적 member_id 서버 발급 불변 PK · 이동 전 과거 이력은 담임목사·행정목사만 · 결재 유지 · 보존 3년(1095일)
 *
 *  · v1.8.1 (2026-12-31 라이브 배포 · Apps Script 버전 17): 일지 담당 부서·교구 설정 — 관리자 일지권한(SCOPES) 편집 UI/API
 *    (worklog.scopes.list·update · SCOPE_UPDATE before/after 감사 · 수식 주입 거부 · 교역자 공통 라벨 경고) ·
 *    본인 표시 담당 부서·교구(profile.assignment.get·update · 일지표시설정 시트 · 권한 필드/타인 FORBIDDEN · SCOPES 불변) ·
 *    시트 스키마 변경 없음(새 시트 일지표시설정은 지연 생성)
 *
 * 공개 저장소에 비밀값(토큰·시트 ID)을 두지 않습니다. 모든 설정은 ScriptProperties 에 저장됩니다.
 */

var APP = {
  NAME: '인천성산교회 업무지시',
  CODE: 'church-task-talk',
  VERSION: '1.8.1',
  WORKLOG_VERSION: '1.8.0',   // v1.8.0 업무일지·교적 연동(1차 MVP · 라이브 배포 2026-12-31 · 모듈 버전 1.8.0 유지)
  TIME_ZONE: 'Asia/Seoul',
  PUBLIC_URL: 'https://iseongsan-web.github.io/church-task-talk/',
  PUBLIC_ORIGIN: 'https://iseongsan-web.github.io',
  WORK_HOURS_LABEL: '화~토 09:30~17:30 · 주일 08:00~20:00 (월요일 휴무)',
  MAX_FILE_MB: 1024,             // 파일당 최대 크기 (대용량 = 공유드라이브 직접 업로드)
  SMALL_FILE_MB: 10,             // Apps Script 경유(소용량 경로) 파일당 최대
  DIRECT_THRESHOLD_MB: 10,       // 이 크기 초과 파일은 브라우저가 공유드라이브로 직접 Resumable 업로드
  DIRECT_CHUNK_SIZE: 8 * 1024 * 1024, // 대용량 직접 업로드 청크 = 8MB (256KB 배수)
  MAX_FILES_PER_MESSAGE: 100,    // 한 번에(메시지 하나에) 첨부 가능한 최대 개수
  THUMB_BATCH_MAX: 10,           // v1.7.4: file.thumbs 한 번에 최대 첨부 수
  MAX_TITLE: 80,
  MAX_BODY: 5000
};

var UPLOAD = { PENDING: 'pending', DONE: 'done', FAILED: 'failed', EXPIRED: 'expired' };
var UPLOAD_PENDING_TTL_MS = 7 * 24 * 3600 * 1000;   // 대기 업로드 세션 유지 기간(7일) — 지난 pending 은 expired 처리

/* 채팅방은 업무 행(TASKS)을 만들지 않고 taskId 열에 roomId('group' = 전체 채팅방, r… = 단체방, dm:… = 1:1방)를
 * 그대로 저장해 메시지·첨부파일·읽음 시트를 재사용한다. */
var GROUP_ID = 'group';
var ROOM_TYPES = { ALL: 'all', GROUP: 'group', DIRECT: 'direct' };
var ALL_ROOM_NAME = '전체 채팅방';
var DEFAULT_ADMIN_HELPER_URL = 'https://iseongsan-web.github.io/church-admin-helper/';
var DEFAULT_CALENDAR_ID = 'c_9334207c24d6abe8a7bfdf25e53dba92bf387e39f7b3451d96959c5614712570@group.calendar.google.com';
var MAX_NOTICE_TITLE = 100;
var MAX_NOTICE_BODY = 3000;
var NOTICE_STATUS = { ACTIVE: 'active', ARCHIVED: 'archived', DELETED: 'deleted' };

/* URL 에 계정·비밀번호(user:pass@ 또는 user@)가 들어 있으면 거부한다. */
function hasUrlCredentials_(s) {
  var m = /^[a-z][a-z0-9+.\-]*:\/\/([^\/?#]*)/i.exec(String(s || ''));
  return !!(m && m[1].indexOf('@') >= 0);
}

/* NAS 외부접속 주소는 http:// 또는 https:// 만 허용(계정·비밀번호 포함 주소 거부). 빈 값은 '설정 안 함'. 잘못된 값이면 null. */
function normalizeNasUrl_(value) {
  var s = String(value == null ? '' : value).trim();
  if (!s) return '';
  if (s.length > 500) return null;
  if (/[\u0000-\u001f\u007f\s]/.test(s)) return null;
  if (!/^https?:\/\/[^\s]+$/i.test(s)) return null;
  if (hasUrlCredentials_(s)) return null;
  return s;
}
/* v1.7.5: PC 내부 접속망 주소 — UNC(\\서버 또는 \\서버\공유폴더[\하위]) · smb:// · http:// · https:// 만 허용. 자격증명 포함 주소·file:// 등 거부.
 * v1.7.6: 공유폴더 없는 루트 UNC(\\192.168.0.x · \\nas-host\)도 허용 — 끝 백슬래시만 있으면 떼고 \\서버 로 저장. */
function normalizeNasPcPath_(value) {
  var s = String(value == null ? '' : value).trim();
  if (!s) return '';
  if (s.length > NAS_LIMITS.PC_PATH) return null;
  if (/[\u0000-\u001f\u007f]/.test(s)) return null;
  if (hasUrlCredentials_(s)) return null;
  if (s.indexOf('\\\\') === 0) {
    // v1.7.6: \\서버 (루트 UNC) · \\서버\공유폴더 · \\서버\공유폴더\하위[\] 모두 허용
    if (!/^\\\\[A-Za-z0-9._-]+(?:\\[^\\/:*?"<>|\r\n]+)*\\?$/.test(s)) return null;
    if (/^\\\\[A-Za-z0-9._-]+\\$/.test(s)) s = s.slice(0, -1);   // \\서버\ → \\서버
    return s;
  }
  if (/^https?:\/\//i.test(s)) {
    if (/\s/.test(s)) return null;
    if (!/^https?:\/\/[^\s\/?#@]+(\/[^\s]*)?$/i.test(s)) return null;
    return s;
  }
  if (/^smb:\/\//i.test(s)) {
    if (/\s/.test(s)) return null;
    if (!/^smb:\/\/[A-Za-z0-9._-]+(?:\/[^\s]*)?$/i.test(s)) return null;
    return s;
  }
  return null;
}
/* v1.7.5: 휴대폰 FTP 주소 — ftp:// · ftps:// · sftp:// 또는 호스트[:포트][/경로] → ftp:// 로 정규화. 자격증명 포함 주소·타 스킴 거부.
 * v1.7.6: http:// · https:// 도 허용(ipDISK 웹 주소 등 — normalizeNasUrl_ 과 같은 규칙, 그대로 저장). */
function normalizeNasMobileFtpUrl_(value) {
  var s = String(value == null ? '' : value).trim();
  if (!s) return '';
  if (s.length > NAS_LIMITS.MOBILE_FTP_URL) return null;
  if (/[\u0000-\u001f\u007f\s]/.test(s)) return null;
  if (hasUrlCredentials_(s)) return null;
  var hasScheme = /^[a-z][a-z0-9+.\-]*:\/\//i.test(s) || (/^[a-z][a-z0-9+.\-]*:/i.test(s) && !/^[^\s\/:]+:\d{1,5}(?:\/|$)/.test(s));
  if (hasScheme) {
    if (/^https?:\/\//i.test(s)) return normalizeNasUrl_(s);   // v1.7.6: http(s) 휴대폰 접속 주소(자격증명·공백 있으면 null)
    if (!/^(?:ftp|ftps|sftp):\/\/[^\/@\s]+(?:\/[^\s]*)?$/i.test(s)) return null;
    var auth = /^(?:ftp|ftps|sftp):\/\/([^\/]+)/i.exec(s);
    var pm = auth ? /:(\d{1,5})$/.exec(auth[1]) : null;
    if (pm) {
      var pnum = Number(pm[1]);
      if (!(pnum >= 1 && pnum <= 65535)) return null;
    }
    return s;
  }
  if (s.indexOf('//') === 0) return null;
  if (!/^[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?(?::\d{1,5})?(?:\/[^\s]*)?$/.test(s)) return null;
  var hp = /^([^\/:]+)(?::(\d{1,5}))?/.exec(s);
  if (hp && hp[2]) {
    var bport = Number(hp[2]);
    if (!(bport >= 1 && bport <= 65535)) return null;
  }
  return 'ftp://' + s;
}
function nasPortalUrlSetting_() {
  var map = getSettingsMap_();
  var raw = Object.prototype.hasOwnProperty.call(map, 'nasPortalUrl') ? map['nasPortalUrl'] : '';
  var v = normalizeNasUrl_(raw);
  return v || '';
}
function nasSmbHintSetting_() {
  var map = getSettingsMap_();
  var raw = Object.prototype.hasOwnProperty.call(map, 'nasSmbHint') ? map['nasSmbHint'] : '';
  return cleanText_(raw, 200);
}
/* v1.7.5: 설정 시트 선택 기본값(없으면 빈 값으로 조용히 폴백). */
function nasDefaultPcPathSetting_() {
  var map = getSettingsMap_();
  var raw = Object.prototype.hasOwnProperty.call(map, 'nasDefaultPcPath') ? map['nasDefaultPcPath'] : '';
  var v = normalizeNasPcPath_(raw);
  return v || '';
}
function nasDefaultMobileFtpUrlSetting_() {
  var map = getSettingsMap_();
  var raw = Object.prototype.hasOwnProperty.call(map, 'nasDefaultMobileFtpUrl') ? map['nasDefaultMobileFtpUrl'] : '';
  var v = normalizeNasMobileFtpUrl_(raw);
  return v || '';
}

/* ---------- v1.7.1 개인별 NAS 설정 (관리자 지정 + 본인 수정) · v1.7.5 PC 내부망·모바일 FTP 분리 ----------
 * 「교역자」 시트 끝 6열: nasEnabled('Y'|'N'|'') · nasUrl · nasFolderHint · nasUserHint · nasPcPath · nasMobileFtpUrl
 *  · nasEnabled 빈 값: PC 경로·모바일 FTP·개인 주소·공통 기본값 중 하나라도 있으면 허용('Y'), 모두 없으면 꺼짐('N')
 *  · PC 내부 접속망 경로(pcPath): 개인 nasPcPath → 공통 nasDefaultPcPath → (하위 호환) 개인 nasUrl → 공통 nasPortalUrl
 *  · 휴대폰 FTP(mobileFtpUrl): 개인 nasMobileFtpUrl → 공통 nasDefaultMobileFtpUrl
 *  · 비밀번호는 절대 받거나 저장하지 않는다(아이디 메모만). */
var NAS_LIMITS = { URL: 500, FOLDER_HINT: 200, USER_HINT: 100, PC_PATH: 300, MOBILE_FTP_URL: 300 };

function memberNasEnabledRaw_(m) {
  var s = String(m && m.nasEnabled != null ? m.nasEnabled : '').trim().toUpperCase();
  return (s === 'Y' || s === 'N') ? s : '';
}
function memberNasUrlRaw_(m) {
  var v = normalizeNasUrl_(m && m.nasUrl);
  return v || '';
}
function memberNasPcPathRaw_(m) {
  var v = normalizeNasPcPath_(m && m.nasPcPath);
  return v || '';
}
function memberNasMobileFtpUrlRaw_(m) {
  var v = normalizeNasMobileFtpUrl_(m && m.nasMobileFtpUrl);
  return v || '';
}
function memberNasFolderHintRaw_(m) { return cleanText_(m && m.nasFolderHint, NAS_LIMITS.FOLDER_HINT); }
function memberNasUserHintRaw_(m) { return cleanText_(m && m.nasUserHint, NAS_LIMITS.USER_HINT); }

/** 로그인한 본인(또는 관리자가 보는 특정 멤버)의 NAS 설정을 해석한다. */
function resolveMyNas_(m) {
  var globalUrl = nasPortalUrlSetting_();
  var defaultPc = nasDefaultPcPathSetting_();
  var defaultMobile = nasDefaultMobileFtpUrlSetting_();
  var enabledRaw = memberNasEnabledRaw_(m);
  var ownUrl = memberNasUrlRaw_(m);
  var ownPc = memberNasPcPathRaw_(m);
  var ownMobile = memberNasMobileFtpUrlRaw_(m);
  var effectiveUrl = ownUrl || globalUrl;
  var pcPath = ownPc || defaultPc || effectiveUrl || '';
  var pcPathSource = ownPc ? 'own' : (defaultPc ? 'default' : (effectiveUrl ? (ownUrl ? 'ownUrl' : 'portal') : ''));
  var mobileFtpUrl = ownMobile || defaultMobile || '';
  var mobileFtpSource = ownMobile ? 'own' : (defaultMobile ? 'default' : '');
  var disabledByAdmin = enabledRaw === 'N';
  var enabled;
  if (disabledByAdmin) enabled = false;
  else if (enabledRaw === 'Y') enabled = true;
  else enabled = !!(pcPath || mobileFtpUrl);   // 빈 값: 주소가 있으면 허용, 모두 없으면 꺼짐
  return {
    enabled: enabled,
    disabledByAdmin: disabledByAdmin,
    enabledRaw: enabledRaw,
    url: ownUrl,
    effectiveUrl: effectiveUrl,
    isCustomUrl: !!ownUrl,
    folderHint: memberNasFolderHintRaw_(m),
    userHint: memberNasUserHintRaw_(m),
    pcPath: pcPath,
    pcPathOwn: ownPc,
    pcPathSource: pcPathSource,
    mobileFtpUrl: mobileFtpUrl,
    mobileFtpUrlOwn: ownMobile,
    mobileFtpSource: mobileFtpSource,
    globalPortalUrl: globalUrl,
    globalPcPath: defaultPc,
    globalMobileFtpUrl: defaultMobile
  };
}

/** 비밀번호 같은 비밀값이 요청에 실려 오면 받지 않는다(빈 값 키는 조용히 무시). 어떤 이름의 비밀번호 필드도 거부한다. */
function assertNoNasPassword_(req) {
  if (!req || typeof req !== 'object') return;
  var keys = Object.keys(req);
  for (var i = 0; i < keys.length; i++) {
    var low = String(keys[i] || '').toLowerCase();
    var k = low.replace(/[-_]/g, '');
    var isPw = k === 'password' || k === 'pass' || k === 'passwd' || k === 'pw' || k === 'pwd' ||
      /password|passwd|passphrase/.test(k) ||
      /(?:^|nas|ftp|pc|smb|mobile)(?:pass|pw|pwd)$/.test(k);
    if (isPw && String(req[keys[i]] == null ? '' : req[keys[i]]).trim() !== '') {
      throw appError_('비밀번호는 보안상 앱에 저장할 수 없습니다. NAS 아이디 메모만 남겨 주세요.', 'BAD_REQUEST');
    }
  }
}

function parseNasEnabledInput_(value) {
  var s = String(value == null ? '' : value).trim().toUpperCase();
  if (s === '') return '';
  if (s === 'Y' || s === 'TRUE' || s === '1' || s === 'YES') return 'Y';
  if (s === 'N' || s === 'FALSE' || s === '0' || s === 'NO') return 'N';
  throw appError_('NAS 허용 설정은 Y · N · 빈 값(자동) 중 하나만 쓸 수 있습니다.', 'BAD_REQUEST');
}

/** 요청에서 NAS 필드만 안전하게 패치로 뽑는다(비밀번호·자격증명 포함 주소 거부). */
function nasPatchFromRequest_(req) {
  var patch = {};
  if (req.nasUrl !== undefined) {
    var nurl = normalizeNasUrl_(req.nasUrl);
    if (nurl === null) throw appError_('NAS 주소는 http:// 또는 https:// 로 시작하는 웹 주소만 쓸 수 있습니다. (계정·비밀번호가 들어간 주소는 저장할 수 없어요)', 'BAD_REQUEST');
    patch.nasUrl = nurl;
  }
  if (req.nasPcPath !== undefined) {
    var pcp = normalizeNasPcPath_(req.nasPcPath);
    if (pcp === null) throw appError_('PC 내부 접속망 주소는 \\\\서버 · \\\\서버\\공유폴더(UNC) · smb:// · http:// · https:// 형식만 쓸 수 있습니다. (계정·비밀번호가 들어간 주소는 저장할 수 없어요)', 'BAD_REQUEST');
    patch.nasPcPath = pcp;
  }
  if (req.nasMobileFtpUrl !== undefined) {
    var mftp = normalizeNasMobileFtpUrl_(req.nasMobileFtpUrl);
    if (mftp === null) throw appError_('휴대폰 접속 주소는 http:// · https:// · ftp:// · ftps:// · sftp:// 또는 서버주소[:포트][/경로] 형식만 쓸 수 있습니다. (계정·비밀번호가 들어간 주소는 저장할 수 없어요)', 'BAD_REQUEST');
    patch.nasMobileFtpUrl = mftp;
  }
  if (req.nasFolderHint !== undefined) patch.nasFolderHint = cleanText_(req.nasFolderHint, NAS_LIMITS.FOLDER_HINT);
  if (req.nasUserHint !== undefined) patch.nasUserHint = cleanText_(req.nasUserHint, NAS_LIMITS.USER_HINT);
  return patch;
}

function adminHelperUrl_() {
  var v = cleanText_(getSetting_('adminHelperUrl', DEFAULT_ADMIN_HELPER_URL), 300);
  if (!/^https?:\/\//i.test(v)) return DEFAULT_ADMIN_HELPER_URL;
  return v;
}
function calendarIdSetting_() {
  // 빈 문자열도 '연동 끔' 으로 존중한다(getSetting_ 은 빈 값을 기본값으로 되돌리므로 설정 맵을 직접 본다).
  var map = getSettingsMap_();
  if (Object.prototype.hasOwnProperty.call(map, 'calendarId')) return cleanText_(map['calendarId'], 200);
  return DEFAULT_CALENDAR_ID;
}

var SHEETS = {
  MEMBERS: { name: '교역자', cols: ['id', 'token', 'name', 'role', 'isAdmin', 'active', 'createdAt', 'lastAccessAt', 'notifyJson', 'group', 'flexHours', 'nasEnabled', 'nasUrl', 'nasFolderHint', 'nasUserHint', 'nasPcPath', 'nasMobileFtpUrl'] },
  TASKS: { name: '업무', cols: ['id', 'title', 'content', 'createdBy', 'createdAt', 'updatedAt', 'dueDate', 'archived', 'archivedAt', 'category', 'originMessageId'] },
  TARGETS: { name: '대상자', cols: ['id', 'taskId', 'memberId', 'status', 'assignedAt', 'readAt', 'startedAt', 'doneAt'] },
  MESSAGES: { name: '메시지', cols: ['id', 'taskId', 'seq', 'senderId', 'kind', 'body', 'createdAt', 'clientMsgId'] },
  FILES: { name: '첨부파일', cols: ['id', 'taskId', 'messageId', 'name', 'mime', 'size', 'driveId', 'drivePath', 'uploaderId', 'createdAt'] },
  READS: { name: '읽음', cols: ['taskId', 'memberId', 'lastReadSeq', 'updatedAt'] },
  SETTINGS: { name: '설정', cols: ['key', 'value'] },
  NOTIFS: { name: '알림', cols: ['id', 'memberId', 'type', 'taskId', 'title', 'body', 'createdAt', 'deliverAfter', 'status', 'channel', 'sentAt', 'readAt', 'error', 'actorId'] },
  SUBS: { name: '푸시구독', cols: ['id', 'memberId', 'endpoint', 'p256dh', 'auth', 'ua', 'createdAt', 'updatedAt', 'active', 'failCount'] },
  UPLOADS: { name: '업로드세션', cols: ['id', 'memberId', 'taskId', 'messageId', 'name', 'mime', 'size', 'folderId', 'drivePath', 'sessionUri', 'status', 'fileId', 'createdAt', 'completedAt'] },
  ROOMS: { name: '채팅방', cols: ['id', 'name', 'type', 'memberIdsJson', 'createdBy', 'createdAt', 'active', 'archived', 'activeNoticeId'] },
  NOTICES: { name: '공지', cols: ['noticeId', 'roomId', 'title', 'body', 'authorId', 'authorName', 'version', 'status', 'createdAt', 'updatedAt', 'updatedBy', 'notifyPush'] }
};

var STATUS = { UNREAD: '미확인', READ: '확인', DOING: '진행중', DONE: '완료' };
var PENDING_STATUS = 'pending';

/* 직군(group)과 업무 분류(category). 기존 데이터 호환을 위해 빈 값은 기본값으로 읽습니다. */
var GROUPS = { PASTOR: 'pastor', OFFICE: 'office', FACILITY: 'facility', COMMON: 'common' };
var MEMBER_GROUPS = [GROUPS.PASTOR, GROUPS.OFFICE, GROUPS.FACILITY];
var TASK_CATEGORIES = [GROUPS.PASTOR, GROUPS.OFFICE, GROUPS.FACILITY, GROUPS.COMMON];
var GROUP_LABELS = { pastor: '교역자', office: '사무직원', facility: '관리직원', common: '공통' };

function parseGroupCode_(value) {
  var s = String(value == null ? '' : value).trim();
  if (!s) return '';
  var low = s.toLowerCase();
  var map = {
    'pastor': 'pastor', '교역자': 'pastor',
    'office': 'office', '사무직원': 'office',
    'facility': 'facility', '관리직원': 'facility',
    'common': 'common', '공통': 'common', '전체': 'common'
  };
  if (map[low]) return map[low];
  if (map[s]) return map[s];
  return '';
}

/** 교역자·직원의 직군. 값이 비어 있거나(기존 교역자) 알 수 없으면 교역자로 봅니다. */
function memberGroup_(m) {
  var g = parseGroupCode_(m && m.group);
  return (g === GROUPS.OFFICE || g === GROUPS.FACILITY) ? g : GROUPS.PASTOR;
}

/** 업무 분류. 값이 비어 있으면(기존 업무) 공통으로 봅니다. */
function taskCategory_(t) {
  var c = parseGroupCode_(t && t.category);
  return (c === GROUPS.PASTOR || c === GROUPS.OFFICE || c === GROUPS.FACILITY) ? c : GROUPS.COMMON;
}

function groupLabel_(code) { return GROUP_LABELS[code] || ''; }

/** 대상자들의 직군을 보고 업무 분류를 정합니다(한 직군이면 그 직군, 섞이면 공통). */
function deriveCategoryFromTargets_(targetIds) {
  var seen = {};
  for (var i = 0; i < targetIds.length; i++) {
    var m = getMemberById_(targetIds[i]);
    if (m) seen[memberGroup_(m)] = true;
  }
  var keys = Object.keys(seen);
  return keys.length === 1 ? keys[0] : GROUPS.COMMON;
}
var MAX_NOTIF_ROWS = 800;

/* =====================================================================
 * 1. 공통 유틸
 * ===================================================================== */

function appError_(message, code) {
  var e = new Error(message);
  e.code = code || 'ERROR';
  return e;
}

function isY_(v) {
  if (v === true) return true;
  var s = String(v == null ? '' : v).trim().toUpperCase();
  return s === 'Y' || s === 'TRUE' || s === '1' || s === 'YES';
}

function pad2_(n) { return (n < 10 ? '0' : '') + n; }

function toIsoKst_(d) {
  if (!(d instanceof Date)) d = new Date(d);
  var t = new Date(d.getTime() + 9 * 3600 * 1000);
  return t.getUTCFullYear() + '-' + pad2_(t.getUTCMonth() + 1) + '-' + pad2_(t.getUTCDate()) +
    'T' + pad2_(t.getUTCHours()) + ':' + pad2_(t.getUTCMinutes()) + ':' + pad2_(t.getUTCSeconds()) + '+09:00';
}

function nowIso_() { return toIsoKst_(new Date()); }

function parseIso_(value) {
  if (!value) return null;
  if (value instanceof Date) return value;
  var d = new Date(String(value));
  return isNaN(d.getTime()) ? null : d;
}

function kstInfo_(d) {
  if (!(d instanceof Date)) d = parseIso_(d) || new Date();
  var t = new Date(d.getTime() + 9 * 3600 * 1000);
  return {
    y: t.getUTCFullYear(), mo: t.getUTCMonth() + 1, d: t.getUTCDate(), dow: t.getUTCDay(),
    h: t.getUTCHours(), mi: t.getUTCMinutes(), s: t.getUTCSeconds(),
    mins: t.getUTCHours() * 60 + t.getUTCMinutes()
  };
}

function kstDateAt_(y, mo, d, h, mi) {
  return new Date(Date.UTC(y, mo - 1, d, h - 9, mi || 0, 0));
}

function cleanText_(value, max) {
  var s = String(value == null ? '' : value).replace(/\u0000/g, '').trim();
  if (max && s.length > max) s = s.slice(0, max);
  return s;
}

function randomHex_(byteLen) {
  var out = '';
  while (out.length < byteLen * 2) {
    out += Utilities.getUuid().replace(/-/g, '');
  }
  return out.slice(0, byteLen * 2);
}

function newToken_() { return randomHex_(20); }

function newId_(prefix, hexLen) { return prefix + randomHex_(hexLen || 4); }

function getProp_(key) {
  try { return PropertiesService.getScriptProperties().getProperty(key) || ''; } catch (e) { return ''; }
}
function setProp_(key, value) { PropertiesService.getScriptProperties().setProperty(key, String(value)); }
function delProp_(key) { PropertiesService.getScriptProperties().deleteProperty(key); }

/* ---------- 데이터 버전(경량 sync) ----------
 *  시트 데이터가 바뀔 때마다(모든 쓰기 API 성공·알림 트리거 발송) 숫자 문자열을 올리고
 *  CacheService 에도 함께 둔다. 프런트가 since=<버전> 으로 sync 를 부르면
 *  그동안 바뀐 게 없을 때 시트를 읽지 않고 { unchanged:true } 만 즉시 돌려준다. */
function getDataVersion_() {
  try {
    var c = CacheService.getScriptCache().get('WT_DATA_VERSION');
    if (c) return String(c);
  } catch (e) { /* CacheService 실패 시 속성으로 대체 */ }
  var v = getProp_('WT_DATA_VERSION') || '1';
  try { CacheService.getScriptCache().put('WT_DATA_VERSION', String(v), 21600); } catch (e2) { /* ignore */ }
  return String(v);
}

function bumpDataVersion_() {
  var prev = '';
  try { prev = CacheService.getScriptCache().get('WT_DATA_VERSION') || ''; } catch (e) { prev = ''; }
  if (!prev) { try { prev = getProp_('WT_DATA_VERSION') || ''; } catch (e2) { prev = ''; } }
  var next = String(Date.now());
  if (prev && next <= prev) next = String(Number(prev) + 1);
  try { setProp_('WT_DATA_VERSION', next); } catch (e3) { /* ignore */ }
  try { CacheService.getScriptCache().put('WT_DATA_VERSION', next, 21600); } catch (e4) { /* ignore */ }
  return next;
}

function todayKst_() {
  var i = kstInfo_(new Date());
  return i.y + '-' + pad2_(i.mo) + '-' + pad2_(i.d);
}

/* =====================================================================
 * 2. 순수 JS 암호화 (BigInt) — SHA-256 / HMAC / HKDF / P-256 / AES-128-GCM
 *    Apps Script V8 에는 WebCrypto 가 없어 Web Push 암호화를 직접 구현합니다.
 * ===================================================================== */

var CRYPTO = (function () {

  /* ---- 바이트 <-> 문자열 ---- */
  function utf8Encode(str) {
    var out = [];
    for (var i = 0; i < str.length; i++) {
      var c = str.charCodeAt(i);
      if (c >= 0xD800 && c <= 0xDBFF && i + 1 < str.length) {
        var c2 = str.charCodeAt(i + 1);
        if (c2 >= 0xDC00 && c2 <= 0xDFFF) {
          c = 0x10000 + ((c - 0xD800) << 10) + (c2 - 0xDC00);
          i++;
        }
      }
      if (c < 0x80) out.push(c);
      else if (c < 0x800) { out.push(0xC0 | (c >> 6), 0x80 | (c & 0x3F)); }
      else if (c < 0x10000) { out.push(0xE0 | (c >> 12), 0x80 | ((c >> 6) & 0x3F), 0x80 | (c & 0x3F)); }
      else { out.push(0xF0 | (c >> 18), 0x80 | ((c >> 12) & 0x3F), 0x80 | ((c >> 6) & 0x3F), 0x80 | (c & 0x3F)); }
    }
    return out;
  }

  function utf8Decode(bytes) {
    var out = '';
    for (var i = 0; i < bytes.length;) {
      var b = bytes[i++];
      if (b < 0x80) out += String.fromCharCode(b);
      else if (b < 0xE0) { out += String.fromCharCode(((b & 0x1F) << 6) | (bytes[i++] & 0x3F)); }
      else if (b < 0xF0) { out += String.fromCharCode(((b & 0x0F) << 12) | ((bytes[i++] & 0x3F) << 6) | (bytes[i++] & 0x3F)); }
      else {
        var cp = ((b & 0x07) << 18) | ((bytes[i++] & 0x3F) << 12) | ((bytes[i++] & 0x3F) << 6) | (bytes[i++] & 0x3F);
        cp -= 0x10000;
        out += String.fromCharCode(0xD800 + (cp >> 10), 0xDC00 + (cp & 0x3FF));
      }
    }
    return out;
  }

  var B64 = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/';
  function b64Encode(bytes) {
    var out = '';
    for (var i = 0; i < bytes.length; i += 3) {
      var b0 = bytes[i] & 0xFF, b1 = i + 1 < bytes.length ? bytes[i + 1] & 0xFF : 0, b2 = i + 2 < bytes.length ? bytes[i + 2] & 0xFF : 0;
      out += B64[b0 >> 2] + B64[((b0 & 3) << 4) | (b1 >> 4)];
      out += (i + 1 < bytes.length) ? B64[((b1 & 15) << 2) | (b2 >> 6)] : '=';
      out += (i + 2 < bytes.length) ? B64[b2 & 63] : '=';
    }
    return out;
  }
  function b64UrlEncode(bytes) { return b64Encode(bytes).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, ''); }
  function b64Decode(str) {
    var s = String(str || '').replace(/[\r\n\s]/g, '').replace(/-/g, '+').replace(/_/g, '/');
    var out = [];
    for (var i = 0; i < s.length; i += 4) {
      var c0 = B64.indexOf(s[i]), c1 = B64.indexOf(s[i + 1]);
      var c2 = i + 2 < s.length ? B64.indexOf(s[i + 2]) : -1;
      var c3 = i + 3 < s.length ? B64.indexOf(s[i + 3]) : -1;
      if (c0 < 0 || c1 < 0) continue;
      out.push((c0 << 2) | (c1 >> 4));
      if (c2 >= 0) out.push(((c1 & 15) << 4) | (c2 >> 2));
      if (c2 >= 0 && c3 >= 0) out.push(((c2 & 3) << 6) | c3);
    }
    return out;
  }
  function b64UrlDecode(str) { return b64Decode(str); }

  function bytesToBig(bytes) {
    var hex = '0x0';
    for (var i = 0; i < bytes.length; i++) hex += ('0' + (bytes[i] & 0xFF).toString(16)).slice(-2);
    return BigInt(hex);
  }
  function bigToBytes(bi, len) {
    var hex = bi.toString(16);
    while (hex.length < len * 2) hex = '0' + hex;
    var out = [];
    for (var i = 0; i < len * 2; i += 2) out.push(parseInt(hex.slice(i, i + 2), 16));
    return out;
  }
  function concatBytes() {
    var out = [];
    for (var i = 0; i < arguments.length; i++) {
      var a = arguments[i];
      for (var j = 0; j < a.length; j++) out.push(a[j] & 0xFF);
    }
    return out;
  }
  function xorBytes(a, b) {
    var out = [];
    for (var i = 0; i < a.length; i++) out.push((a[i] ^ b[i]) & 0xFF);
    return out;
  }

  /* ---- SHA-256 ---- */
  var K256 = [
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
    0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
    0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
    0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
    0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
    0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
    0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
    0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2
  ];
  function rotr(x, n) { return (x >>> n) | (x << (32 - n)); }
  function sha256(bytes) {
    var h = [0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19];
    var msg = bytes.slice();
    var bitLen = msg.length * 8;
    msg.push(0x80);
    while (msg.length % 64 !== 56) msg.push(0);
    var hi = Math.floor(bitLen / 4294967296), lo = bitLen % 4294967296;
    msg.push((hi >>> 24) & 255, (hi >>> 16) & 255, (hi >>> 8) & 255, hi & 255);
    msg.push((lo >>> 24) & 255, (lo >>> 16) & 255, (lo >>> 8) & 255, lo & 255);
    var w = new Array(64);
    for (var off = 0; off < msg.length; off += 64) {
      for (var t = 0; t < 16; t++) {
        w[t] = ((msg[off + t * 4] << 24) | (msg[off + t * 4 + 1] << 16) | (msg[off + t * 4 + 2] << 8) | msg[off + t * 4 + 3]) | 0;
      }
      for (t = 16; t < 64; t++) {
        var x = w[t - 15], y = w[t - 2];
        var s0 = rotr(x, 7) ^ rotr(x, 18) ^ (x >>> 3);
        var s1 = rotr(y, 17) ^ rotr(y, 19) ^ (y >>> 10);
        w[t] = (w[t - 16] + s0 + w[t - 7] + s1) | 0;
      }
      var a = h[0], b = h[1], c = h[2], d = h[3], e = h[4], f = h[5], g = h[6], hh = h[7];
      for (t = 0; t < 64; t++) {
        var S1 = rotr(e, 6) ^ rotr(e, 11) ^ rotr(e, 25);
        var ch = (e & f) ^ (~e & g);
        var t1 = (hh + S1 + ch + K256[t] + w[t]) | 0;
        var S0 = rotr(a, 2) ^ rotr(a, 13) ^ rotr(a, 22);
        var maj = (a & b) ^ (a & c) ^ (b & c);
        var t2 = (S0 + maj) | 0;
        hh = g; g = f; f = e; e = (d + t1) | 0; d = c; c = b; b = a; a = (t1 + t2) | 0;
      }
      h[0] = (h[0] + a) | 0; h[1] = (h[1] + b) | 0; h[2] = (h[2] + c) | 0; h[3] = (h[3] + d) | 0;
      h[4] = (h[4] + e) | 0; h[5] = (h[5] + f) | 0; h[6] = (h[6] + g) | 0; h[7] = (h[7] + hh) | 0;
    }
    var out = [];
    for (var i = 0; i < 8; i++) {
      out.push((h[i] >>> 24) & 255, (h[i] >>> 16) & 255, (h[i] >>> 8) & 255, h[i] & 255);
    }
    return out;
  }

  function hmacSha256(key, msg) {
    var k = key.slice();
    if (k.length > 64) k = sha256(k);
    while (k.length < 64) k.push(0);
    var o = [], inn = [];
    for (var i = 0; i < 64; i++) { o.push(k[i] ^ 0x5c); inn.push(k[i] ^ 0x36); }
    return sha256(concatBytes(o, sha256(concatBytes(inn, msg))));
  }
  function hkdfExtract(salt, ikm) {
    if (!salt || !salt.length) salt = new Array(32).fill(0);
    return hmacSha256(salt, ikm);
  }
  function hkdfExpand(prk, info, len) {
    var out = [], t = [], counter = 1;
    while (out.length < len) {
      t = hmacSha256(prk, concatBytes(t, info, [counter]));
      out = concatBytes(out, t);
      counter++;
    }
    return out.slice(0, len);
  }

  /* ---- AES-128 (암호화만) ---- */
  var SBOX = [
    0x63,0x7c,0x77,0x7b,0xf2,0x6b,0x6f,0xc5,0x30,0x01,0x67,0x2b,0xfe,0xd7,0xab,0x76,
    0xca,0x82,0xc9,0x7d,0xfa,0x59,0x47,0xf0,0xad,0xd4,0xa2,0xaf,0x9c,0xa4,0x72,0xc0,
    0xb7,0xfd,0x93,0x26,0x36,0x3f,0xf7,0xcc,0x34,0xa5,0xe5,0xf1,0x71,0xd8,0x31,0x15,
    0x04,0xc7,0x23,0xc3,0x18,0x96,0x05,0x9a,0x07,0x12,0x80,0xe2,0xeb,0x27,0xb2,0x75,
    0x09,0x83,0x2c,0x1a,0x1b,0x6e,0x5a,0xa0,0x52,0x3b,0xd6,0xb3,0x29,0xe3,0x2f,0x84,
    0x53,0xd1,0x00,0xed,0x20,0xfc,0xb1,0x5b,0x6a,0xcb,0xbe,0x39,0x4a,0x4c,0x58,0xcf,
    0xd0,0xef,0xaa,0xfb,0x43,0x4d,0x33,0x85,0x45,0xf9,0x02,0x7f,0x50,0x3c,0x9f,0xa8,
    0x51,0xa3,0x40,0x8f,0x92,0x9d,0x38,0xf5,0xbc,0xb6,0xda,0x21,0x10,0xff,0xf3,0xd2,
    0xcd,0x0c,0x13,0xec,0x5f,0x97,0x44,0x17,0xc4,0xa7,0x7e,0x3d,0x64,0x5d,0x19,0x73,
    0x60,0x81,0x4f,0xdc,0x22,0x2a,0x90,0x88,0x46,0xee,0xb8,0x14,0xde,0x5e,0x0b,0xdb,
    0xe0,0x32,0x3a,0x0a,0x49,0x06,0x24,0x5c,0xc2,0xd3,0xac,0x62,0x91,0x95,0xe4,0x79,
    0xe7,0xc8,0x37,0x6d,0x8d,0xd5,0x4e,0xa9,0x6c,0x56,0xf4,0xea,0x65,0x7a,0xae,0x08,
    0xba,0x78,0x25,0x2e,0x1c,0xa6,0xb4,0xc6,0xe8,0xdd,0x74,0x1f,0x4b,0xbd,0x8b,0x8a,
    0x70,0x3e,0xb5,0x66,0x48,0x03,0xf6,0x0e,0x61,0x35,0x57,0xb9,0x86,0xc1,0x1d,0x9e,
    0xe1,0xf8,0x98,0x11,0x69,0xd9,0x8e,0x94,0x9b,0x1e,0x87,0xe9,0xce,0x55,0x28,0xdf,
    0x8c,0xa1,0x89,0x0d,0xbf,0xe6,0x42,0x68,0x41,0x99,0x2d,0x0f,0xb0,0x54,0xbb,0x16
  ];
  function xtime(a) { return ((a << 1) ^ ((a & 0x80) ? 0x1b : 0)) & 0xFF; }
  function mul(a, b) {
    var p = 0;
    for (var i = 0; i < 8; i++) {
      if (b & 1) p ^= a;
      a = xtime(a);
      b >>= 1;
    }
    return p;
  }
  function aesExpandKey(key) {
    if (key.length !== 16) throw new Error('AES-128 키 길이 오류');
    var w = new Array(44);
    var rcon = [0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1b, 0x36];
    for (var i = 0; i < 4; i++) {
      w[i] = (key[i * 4] << 24) | (key[i * 4 + 1] << 16) | (key[i * 4 + 2] << 8) | key[i * 4 + 3];
    }
    for (i = 4; i < 44; i++) {
      var t = w[i - 1];
      if (i % 4 === 0) {
        t = ((SBOX[(t >>> 16) & 255] << 24) | (SBOX[(t >>> 8) & 255] << 16) | (SBOX[t & 255] << 8) | SBOX[(t >>> 24) & 255]);
        t ^= (rcon[i / 4 - 1] << 24);
      }
      w[i] = (w[i - 4] ^ t) | 0;
    }
    return w;
  }
  function aesBlock(input, w) {
    var s = input.slice(0, 16);
    var i, r, c;
    function addKey(round) {
      for (i = 0; i < 4; i++) {
        var kw = w[round * 4 + i];
        s[i * 4] ^= (kw >>> 24) & 255; s[i * 4 + 1] ^= (kw >>> 16) & 255;
        s[i * 4 + 2] ^= (kw >>> 8) & 255; s[i * 4 + 3] ^= kw & 255;
      }
    }
    function shiftRows() {
      var t = s.slice();
      for (r = 1; r < 4; r++) {
        for (c = 0; c < 4; c++) s[4 * c + r] = t[4 * ((c + r) % 4) + r];
      }
    }
    function mixCols() {
      for (c = 0; c < 4; c++) {
        var a0 = s[4 * c], a1 = s[4 * c + 1], a2 = s[4 * c + 2], a3 = s[4 * c + 3];
        s[4 * c] = mul(a0, 2) ^ mul(a1, 3) ^ a2 ^ a3;
        s[4 * c + 1] = a0 ^ mul(a1, 2) ^ mul(a2, 3) ^ a3;
        s[4 * c + 2] = a0 ^ a1 ^ mul(a2, 2) ^ mul(a3, 3);
        s[4 * c + 3] = mul(a0, 3) ^ a1 ^ a2 ^ mul(a3, 2);
      }
    }
    addKey(0);
    for (var round = 1; round <= 10; round++) {
      for (i = 0; i < 16; i++) s[i] = SBOX[s[i]];
      shiftRows();
      if (round < 10) mixCols();
      addKey(round);
    }
    return s;
  }

  function inc32(ctr) {
    var v = ((ctr[12] << 24) | (ctr[13] << 16) | (ctr[14] << 8) | ctr[15]) >>> 0;
    v = (v + 1) >>> 0;
    ctr[12] = (v >>> 24) & 255; ctr[13] = (v >>> 16) & 255; ctr[14] = (v >>> 8) & 255; ctr[15] = v & 255;
    return ctr;
  }
  function ghashMul(X, H) {
    var Z = new Array(16).fill(0), V = H.slice();
    for (var i = 0; i < 128; i++) {
      var bit = (X[i >> 3] >> (7 - (i & 7))) & 1;
      if (bit) for (var k = 0; k < 16; k++) Z[k] ^= V[k];
      var lsb = V[15] & 1;
      for (var j = 15; j > 0; j--) V[j] = ((V[j] >> 1) | ((V[j - 1] & 1) << 7)) & 255;
      V[0] = V[0] >> 1;
      if (lsb) V[0] ^= 0xe1;
    }
    return Z;
  }
  function aesGcmEncrypt(key, nonce, plaintext) {
    var w = aesExpandKey(key);
    var H = aesBlock(new Array(16).fill(0), w);
    var J0 = concatBytes(nonce, [0, 0, 0, 1]);
    var ctr = J0.slice();
    var ct = [];
    for (var off = 0; off < plaintext.length; off += 16) {
      inc32(ctr);
      var ks = aesBlock(ctr, w);
      var block = plaintext.slice(off, off + 16);
      for (var j = 0; j < block.length; j++) ct.push((block[j] ^ ks[j]) & 255);
    }
    var Y = new Array(16).fill(0);
    for (var o2 = 0; o2 < ct.length; o2 += 16) {
      var blk = ct.slice(o2, o2 + 16);
      while (blk.length < 16) blk.push(0);
      Y = ghashMul(xorBytes(Y, blk), H);
    }
    var lenBlock = [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0];
    var bits = ct.length * 8;
    lenBlock[12] = (bits >>> 24) & 255; lenBlock[13] = (bits >>> 16) & 255; lenBlock[14] = (bits >>> 8) & 255; lenBlock[15] = bits & 255;
    Y = ghashMul(xorBytes(Y, lenBlock), H);
    var tag = xorBytes(aesBlock(J0, w), Y);
    return { ciphertext: ct, tag: tag };
  }

  /* ---- P-256 ---- */
  var P = BigInt('0xffffffff00000001000000000000000000000000ffffffffffffffffffffffff');
  var N = BigInt('0xffffffff00000000ffffffffffffffffbce6faada7179e84f3b9cac2fc632551');
  var GX = BigInt('0x6b17d1f2e12c4247f8bce6e563a440f277037d812deb33a0f4a13945d898c296');
  var GY = BigInt('0x4fe342e2fe1a7f9b8ee7eb4a7c0f9e162bce33576b315ececbb6406837bf51f5');
  function mod(a) { a = a % P; return a < BigInt(0) ? a + P : a; }
  function modPow(base, exp) {
    var result = BigInt(1), b = mod(base), e = exp;
    while (e > BigInt(0)) {
      if (e & BigInt(1)) result = (result * b) % P;
      b = (b * b) % P;
      e >>= BigInt(1);
    }
    return result;
  }
  function modInv(a) { return modPow(a, P - BigInt(2)); }
  function modPowN(base, exp) {
    var result = BigInt(1), b = base % N, e = exp;
    if (b < BigInt(0)) b += N;
    while (e > BigInt(0)) {
      if (e & BigInt(1)) result = (result * b) % N;
      b = (b * b) % N;
      e >>= BigInt(1);
    }
    return result;
  }
  function modInvN(a) { return modPowN(a % N, N - BigInt(2)); }
  function jDouble(p) {
    if (!p) return null;
    var X = p[0], Y = p[1], Z = p[2];
    if (Y === BigInt(0)) return null;
    var delta = mod(Z * Z);
    var gamma = mod(Y * Y);
    var beta = mod(X * gamma);
    var alpha = mod(BigInt(3) * mod(X - delta) * mod(X + delta));
    var X3 = mod(alpha * alpha - BigInt(8) * beta);
    var Y3 = mod(alpha * (BigInt(4) * beta - X3) - BigInt(8) * gamma * gamma);
    var Z3 = mod(BigInt(2) * Y * Z);
    return [X3, Y3, Z3];
  }
  function jAdd(p, q) {
    if (!p) return q;
    if (!q) return p;
    var X1 = p[0], Y1 = p[1], Z1 = p[2], X2 = q[0], Y2 = q[1], Z2 = q[2];
    var Z1Z1 = mod(Z1 * Z1), Z2Z2 = mod(Z2 * Z2);
    var U1 = mod(X1 * Z2Z2), U2 = mod(X2 * Z1Z1);
    var S1 = mod(Y1 * Z2 * Z2Z2), S2 = mod(Y2 * Z1 * Z1Z1);
    var H = mod(U2 - U1), R = mod(S2 - S1);
    if (H === BigInt(0)) { if (R === BigInt(0)) return jDouble(p); return null; }
    var HH = mod(H * H), HHH = mod(H * HH);
    var V = mod(U1 * HH);
    var X3 = mod(R * R - HHH - BigInt(2) * V);
    var Y3 = mod(R * (V - X3) - S1 * HHH);
    var Z3 = mod(H * Z1 * Z2);
    return [X3, Y3, Z3];
  }
  function toAffine(p) {
    if (!p) return null;
    var zinv = modInv(p[2]);
    var zinv2 = mod(zinv * zinv);
    var zinv3 = mod(zinv2 * zinv);
    return [mod(p[0] * zinv2), mod(p[1] * zinv3)];
  }
  function scalarMult(k, point) {
    var kk = k % N;
    if (kk === BigInt(0)) return null;
    var bits = kk.toString(2);
    var r = null;
    var add = point ? [mod(point[0]), mod(point[1]), BigInt(1)] : [GX, GY, BigInt(1)];
    for (var i = 0; i < bits.length; i++) {
      r = jDouble(r);
      if (bits[i] === '1') r = jAdd(r, add);
    }
    return toAffine(r);
  }
  function getPublicKey(d) {
    var p = scalarMult(d, null);
    return [4].concat(bigToBytes(p[0], 32), bigToBytes(p[1], 32));
  }
  function randomScalar() {
    while (true) {
      var d = bytesToBig(randomBytes(32)) % (N - BigInt(1)) + BigInt(1);
      if (d > BigInt(1)) return d;
    }
  }
  function randomBytes(len) {
    var out = [];
    while (out.length < len) {
      var uuid = Utilities.getUuid().replace(/-/g, '');
      for (var i = 0; i < uuid.length && out.length < len; i += 2) out.push(parseInt(uuid.slice(i, i + 2), 16));
    }
    return out;
  }
  function sha256Int(bytes) { return bytesToBig(sha256(bytes)); }

  function ecdsaSign(d, msgBytes) {
    var z = sha256Int(msgBytes);
    var x = bigToBytes(d, 32);
    var h1 = bigToBytes(z % N, 32);
    var V = new Array(32).fill(1), Kk = new Array(32).fill(0);
    Kk = hmacSha256(Kk, concatBytes(V, [0], x, h1));
    V = hmacSha256(Kk, V);
    Kk = hmacSha256(Kk, concatBytes(V, [1], x, h1));
    V = hmacSha256(Kk, V);
    while (true) {
      V = hmacSha256(Kk, V);
      var k = bytesToBig(V) % N;
      if (k > BigInt(0)) {
        var R = scalarMult(k, null);
        var r = R[0] % N;
        var s = (modInvN(k) * (z + r * d)) % N;
        if (r !== BigInt(0) && s !== BigInt(0)) {
          if (s > N / BigInt(2)) s = N - s;
          return bigToBytes(r, 32).concat(bigToBytes(s, 32));
        }
      }
      Kk = hmacSha256(Kk, concatBytes(V, [0]));
      V = hmacSha256(Kk, V);
    }
  }

  function ecdhShared(privD, pubUncompressed) {
    var x = bytesToBig(pubUncompressed.slice(1, 33));
    var y = bytesToBig(pubUncompressed.slice(33, 65));
    var pt = scalarMult(privD, [x, y]);
    if (!pt) throw new Error('ECDH 공유키 계산 실패');
    return bigToBytes(pt[0], 32);
  }

  /**
   * RFC 8291 (aes128gcm) 암호화.
   * opts: { asPrivateD, asPublic, salt, rs } 를 주면 RFC 시험벡터 재현용 고정값 사용.
   */
  function encryptPush(uaPublicBytes, authSecretBytes, plaintextBytes, opts) {
    opts = opts || {};
    var asPriv = opts.asPrivateD || randomScalar();
    var asPub = opts.asPublic || getPublicKey(asPriv);
    var shared = ecdhShared(asPriv, uaPublicBytes);
    var prkKey = hkdfExtract(authSecretBytes, shared);
    var keyInfo = concatBytes(utf8Encode('WebPush: info'), [0], uaPublicBytes, asPub);
    var ikm = hkdfExpand(prkKey, keyInfo, 32);
    var salt = opts.salt || randomBytes(16);
    var prk = hkdfExtract(salt, ikm);
    var cek = hkdfExpand(prk, concatBytes(utf8Encode('Content-Encoding: aes128gcm'), [0]), 16);
    var nonce = hkdfExpand(prk, concatBytes(utf8Encode('Content-Encoding: nonce'), [0]), 12);
    var record = plaintextBytes.concat([2]);
    var enc = aesGcmEncrypt(cek, nonce, record);
    var rs = opts.rs || 4096;
    var header = concatBytes(salt, [(rs >>> 24) & 255, (rs >>> 16) & 255, (rs >>> 8) & 255, rs & 255], [asPub.length], asPub);
    return concatBytes(header, enc.ciphertext, enc.tag);
  }

  function makeVapidJwt(audience, subject, privD, pubBytes, nowSec, ttlSec) {
    var header = { typ: 'JWT', alg: 'ES256' };
    var claims = { aud: audience, exp: Math.floor(nowSec) + (ttlSec || 43200), sub: subject };
    var input = b64UrlEncode(utf8Encode(JSON.stringify(header))) + '.' + b64UrlEncode(utf8Encode(JSON.stringify(claims)));
    var sig = ecdsaSign(privD, utf8Encode(input));
    return input + '.' + b64UrlEncode(sig);
  }

  function verifyEcdsa(pubUncompressed, msgBytes, sigBytes) {
    var r = bytesToBig(sigBytes.slice(0, 32)), s = bytesToBig(sigBytes.slice(32, 64));
    var z = sha256Int(msgBytes);
    var w = modInvN(s);
    var u1 = (z * w) % N, u2 = (r * w) % N;
    var pt1 = scalarMult(u1, null);
    var pt2 = scalarMult(u2, [bytesToBig(pubUncompressed.slice(1, 33)), bytesToBig(pubUncompressed.slice(33, 65))]);
    var sum = jAdd(pt1 ? [pt1[0], pt1[1], BigInt(1)] : null, pt2 ? [pt2[0], pt2[1], BigInt(1)] : null);
    var aff = toAffine(sum);
    return (aff[0] % N) === r;
  }

  return {
    utf8Encode: utf8Encode, utf8Decode: utf8Decode,
    b64Encode: b64Encode, b64Decode: b64Decode, b64UrlEncode: b64UrlEncode, b64UrlDecode: b64UrlDecode,
    bytesToBig: bytesToBig, bigToBytes: bigToBytes, concatBytes: concatBytes, xorBytes: xorBytes,
    sha256: sha256, hmacSha256: hmacSha256, hkdfExtract: hkdfExtract, hkdfExpand: hkdfExpand,
    aesGcmEncrypt: aesGcmEncrypt, ecdsaSign: ecdsaSign, verifyEcdsa: verifyEcdsa,
    ecdhShared: ecdhShared, scalarMult: scalarMult, getPublicKey: getPublicKey, randomScalar: randomScalar,
    randomBytes: randomBytes, encryptPush: encryptPush, makeVapidJwt: makeVapidJwt
  };
})();

/* =====================================================================
 * 3. 스프레드시트 DB 접근
 * ===================================================================== */

var _ssCache = null;
var _tableCache = {};
var _sheetCache = {};     // v1.7.9: 이번 요청에서 연 시트 객체(이름→Sheet) — 같은 요청 안에서 getSheetByName 반복 호출을 막는다(handleApiRequest_ 에서 매 요청 비움)
var _sheetChecked = {};   // 한 실행 안에서 시트 머리글 열 검사를 한 번만 한다(Sheets 호출 절감)
var __dirtyExec = false;  // 이번 실행에서 이미 시트에 쓴 적이 있으면 스냅샷 캐시를 읽지/쓰지 않는다

/* ---------- v1.7.9: 요청별 시간 계측 (_reqTiming → 응답 meta.timings) ----------
 *  · 숫자만 담는다 — 토큰·메시지 본문·이름·주소 같은 개인정보는 하나도 넣지 않는다.
 *  · lockWaitMs: 쓰기 요청이 스크립트 락을 기다린 시간(읽기 요청은 0)
 *  · readMs / writeMs: 락을 잡고 본 작업을 하는 동안 시트에서 읽고 쓴 누적 시간(현재 실행 메모 캐시 적중은 0에 가깝다)
 *  · postLockMs: 락을 놓은 뒤 미뤄 둔 푸시 발송·상태 기록을 처리한 시간
 *  · totalMs: 요청이 들어와 응답을 만들기까지의 전체 시간 */
var _reqTiming = null;
function nowMs_() { return Date.now(); }
function timingAdd_(field, ms) {
  if (!_reqTiming || !(ms > 0)) return;
  if (_reqTiming.phase === 'post' && field !== 'postLockMs') return;   // 락 해제 뒤 푸시 구간의 시트 접근은 readMs/writeMs 에 섞지 않는다
  _reqTiming[field] = (_reqTiming[field] || 0) + ms;
}
function timingMeta_(tStart) {
  var t = _reqTiming || {};
  return { timings: {
    lockWaitMs: Math.round(t.lockWaitMs || 0), readMs: Math.round(t.readMs || 0), writeMs: Math.round(t.writeMs || 0),
    postLockMs: Math.round(t.postLockMs || 0), totalMs: Math.max(0, Math.round(nowMs_() - tStart))
  } };
}

/* ---------- CacheService 90KB 청크 스냅샷 캐시 (항목당 100KB 제한 회피) ----------
 * CacheService 는 한 항목에 100KB까지만 저장할 수 있어서, 큰 문자열은 90,000자씩 잘라
 * key#0, key#1, … 로 넣고 매니페스트 key#meta 에 조각 수를 적어 둔다.
 * 하나라도 빠지거나 CacheService 가 실패하면 null 을 돌려주고 호출부는 시트에서 다시 읽는다. */
var CACHE_CHUNK_CHARS = 90000;

function cachePutBig_(key, str, ttlSec) {
  try {
    str = String(str == null ? '' : str);
    var cache = CacheService.getScriptCache();
    var n = Math.max(1, Math.ceil(str.length / CACHE_CHUNK_CHARS));
    for (var i = 0; i < n; i++) {
      cache.put(key + '#' + i, str.slice(i * CACHE_CHUNK_CHARS, (i + 1) * CACHE_CHUNK_CHARS), ttlSec || 21600);
    }
    cache.put(key + '#meta', JSON.stringify({ n: n, len: str.length }), ttlSec || 21600);
    return true;
  } catch (e) { return false; }
}

function cacheGetBig_(key) {
  try {
    var cache = CacheService.getScriptCache();
    var metaRaw = cache.get(key + '#meta');
    if (!metaRaw) return null;
    var meta = JSON.parse(metaRaw);
    var n = Number(meta && meta.n) || 0;
    if (n <= 0) return null;
    var out = '';
    for (var i = 0; i < n; i++) {
      var part = cache.get(key + '#' + i);
      if (part === null || part === undefined) return null;
      out += part;
    }
    return out;
  } catch (e) { return null; }
}

function snapshotKey_(key) { return 'WT_SNAP_' + getDataVersion_() + '_' + key; }

function snapshotPut_(key, rows) {
  if (__dirtyExec) return;
  try { cachePutBig_(snapshotKey_(key), JSON.stringify(rows), 21600); } catch (e) { /* ignore */ }
}

function snapshotGet_(key) {
  if (__dirtyExec) return null;
  var raw = cacheGetBig_(snapshotKey_(key));
  if (!raw) return null;
  try {
    var rows = JSON.parse(raw);
    return Array.isArray(rows) ? rows : null;
  } catch (e) { return null; }
}

function dbId_() { return getProp_('WT_DB_ID'); }

function ss_() {
  if (!_ssCache) {
    var id = dbId_();
    if (!id) throw appError_('아직 초기 설정(firstSetup)이 끝나지 않았습니다.', 'SETUP');
    _ssCache = SpreadsheetApp.openById(id);
  }
  return _ssCache;
}

function invalidate_(key) {
  delete _tableCache[key];
  if (SHEETS[key]) delete _sheetChecked[SHEETS[key].name];
  snapshotClear_(key);
}

/** 현재 데이터 버전의 이 시트 스냅샷을 CacheService 에서 지운다(쓰기 직후·버전 유지 쓰기 보호). */
function snapshotClear_(key) {
  try {
    var cache = CacheService.getScriptCache();
    var base = snapshotKey_(key);
    var metaRaw = cache.get(base + '#meta');
    if (!metaRaw) return;
    var n = Number((JSON.parse(metaRaw) || {}).n) || 0;
    for (var i = 0; i < n; i++) cache.remove(base + '#' + i);
    cache.remove(base + '#meta');
  } catch (e) { /* ignore */ }
}

/** 시트를 가져오고, 없으면 머리글까지 새로 만듭니다(업로드세션 등 나중에 추가된 시트 호환). 없던 열은 머리글만 덧붙입니다. */
function sheetOf_(key) {
  var def = SHEETS[key];
  if (_sheetCache[def.name]) return _sheetCache[def.name];   // v1.7.9: 이번 요청에서 이미 연 시트는 다시 열지 않는다
  var ss = ss_();
  var sh = ss.getSheetByName(def.name);
  if (!sh) {
    sh = ss.insertSheet(def.name);
    sh.getRange(1, 1, 1, def.cols.length).setValues([def.cols]);
    try { sh.setFrozenRows(1); } catch (e) { /* ignore */ }
    _sheetChecked[def.name] = true;
    _sheetCache[def.name] = sh;
    return sh;
  }
  if (!_sheetChecked[def.name]) {
    ensureSheetColumns_(sh, def);
    _sheetChecked[def.name] = true;
  }
  _sheetCache[def.name] = sh;
  return sh;
}

/** 새로 추가된 열(group·category 등)이 기존 시트에 없으면 머리글만 덧붙입니다. 기존 행·값은 건드리지 않습니다. */
function ensureSheetColumns_(sh, def) {
  if (!sh) return;
  var lastCol = 0;
  try { lastCol = sh.getLastColumn(); } catch (e) { lastCol = def.cols.length; }
  if (lastCol >= def.cols.length) return;
  var header = lastCol > 0 ? sh.getRange(1, 1, 1, lastCol).getValues()[0] : [];
  for (var c = 0; c < def.cols.length; c++) {
    if (String(header[c] || '').trim() !== def.cols[c]) sh.getRange(1, c + 1).setValue(def.cols[c]);
  }
}

function readTable_(key) {
  if (_tableCache[key]) return _tableCache[key];
  var tRead = nowMs_();
  try {
    var snap = snapshotGet_(key);
    if (snap) { _tableCache[key] = snap; return snap; }
    var def = SHEETS[key];
    var sh = sheetOf_(key);
    var rows = [];
    if (sh && sh.getLastRow() >= 2) {
      var values = sh.getRange(2, 1, sh.getLastRow() - 1, def.cols.length).getValues();
      for (var i = 0; i < values.length; i++) {
        var o = { _row: i + 2 };
        var empty = true;
        for (var c = 0; c < def.cols.length; c++) {
          var v = values[i][c];
          if (v instanceof Date) v = toIsoKst_(v);
          if (v === null || v === undefined) v = '';
          if (typeof v === 'string' && /^\s|\s$/.test(v) === false) { /* 그대로 */ }
          o[def.cols[c]] = v;
          if (v !== '') empty = false;
        }
        if (!empty) rows.push(o);
      }
    }
    _tableCache[key] = rows;
    snapshotPut_(key, rows);
    return rows;
  } finally { timingAdd_('readMs', nowMs_() - tRead); }
}

function appendRow_(key, obj) {
  __dirtyExec = true;
  var tWrite = nowMs_();
  try {
    var def = SHEETS[key];
    var sh = sheetOf_(key);
    var row = def.cols.map(function (c) {
      var v = obj[c];
      return (v === undefined || v === null) ? '' : v;
    });
    sh.appendRow(row);
    invalidate_(key);
    try { obj._row = sh.getLastRow(); } catch (e) { /* ignore */ }
    return obj;
  } finally { timingAdd_('writeMs', nowMs_() - tWrite); }
}

/** 여러 행을 startRow 부터 한 번의 setValues 로 쓴다(개별 appendRow 반복 대신). */
function writeRowsAt_(key, startRow, objs) {
  if (!objs || !objs.length) return 0;
  __dirtyExec = true;
  var tWrite = nowMs_();
  try {
    var def = SHEETS[key];
    var sh = sheetOf_(key);
    var matrix = objs.map(function (obj) {
      return def.cols.map(function (c) {
        var v = obj[c];
        return (v === undefined || v === null) ? '' : v;
      });
    });
    sh.getRange(startRow, 1, matrix.length, def.cols.length).setValues(matrix);
    invalidate_(key);
    return objs.length;
  } finally { timingAdd_('writeMs', nowMs_() - tWrite); }
}

/** 여러 행을 한 번에 덧붙인다(업무 생성처럼 대상자·알림이 여러 행일 때 시트 호출을 크게 줄인다). */
function appendRows_(key, objs) {
  if (!objs || !objs.length) return [];
  var def = SHEETS[key];
  var sh = sheetOf_(key);
  var startRow = sh.getLastRow() + 1;
  writeRowsAt_(key, startRow, objs);
  for (var i = 0; i < objs.length; i++) { try { objs[i]._row = startRow + i; } catch (e) { /* ignore */ } }
  return objs;
}

/** 업무 ID 충돌 확인 + 다음 빈 행 — 업무 시트의 ID 열만 읽는다(전체 표 읽기보다 가볍다).
 *  v1.7.9: 마지막 행을 읽은 그 자리에서 다음 빈 행(last+1)을 함께 돌려줘, 새 업무를 쓸 때 시트를 다시 열거나 getLastRow 를 또 부르지 않는다. */
function taskIdTakenAndNextRow_(taskId) {
  var tRead = nowMs_();
  try {
    var sh = sheetOf_('TASKS');
    var last = sh.getLastRow();
    var taken = false;
    if (last >= 2) {
      var vals = sh.getRange(2, 1, last - 1, 1).getValues();
      for (var i = 0; i < vals.length; i++) if (String(vals[i][0]) === String(taskId)) { taken = true; break; }
    }
    return { taken: taken, nextRow: last + 1 };
  } finally { timingAdd_('readMs', nowMs_() - tRead); }
}
function taskIdTaken_(taskId) { return taskIdTakenAndNextRow_(taskId).taken; }

function updateRow_(key, rowIndex, patch) {
  __dirtyExec = true;
  var tWrite = nowMs_();
  try {
    var def = SHEETS[key];
    var sh = sheetOf_(key);
    var current = sh.getRange(rowIndex, 1, 1, def.cols.length).getValues()[0];
    var merged = [];
    for (var c = 0; c < def.cols.length; c++) {
      var name = def.cols[c];
      var v = Object.prototype.hasOwnProperty.call(patch, name) ? patch[name] : current[c];
      merged.push(v === undefined || v === null ? '' : v);
    }
    sh.getRange(rowIndex, 1, 1, def.cols.length).setValues([merged]);
    invalidate_(key);
    return merged;
  } finally { timingAdd_('writeMs', nowMs_() - tWrite); }
}

function deleteRowsWhere_(key, predicate) {
  var rows = readTable_(key).filter(predicate);
  if (!rows.length) return 0;
  __dirtyExec = true;
  var tWrite = nowMs_();
  try {
    var rowNums = rows.map(function (r) { return r._row; }).sort(function (a, b) { return b - a; });
    var sh = sheetOf_(key);
    for (var i = 0; i < rowNums.length; i++) sh.deleteRow(rowNums[i]);
    invalidate_(key);
    return rowNums.length;
  } finally { timingAdd_('writeMs', nowMs_() - tWrite); }
}

function ensureSheetsIn_(ss) {
  var keys = Object.keys(SHEETS);
  var existing = ss.getSheets();
  var defaultSheet = existing.length === 1 ? existing[0] : null;
  for (var i = 0; i < keys.length; i++) {
    var def = SHEETS[keys[i]];
    var sh = ss.getSheetByName(def.name);
    if (!sh) {
      if (i === 0 && defaultSheet && defaultSheet.getLastRow() === 0) {
        defaultSheet.setName(def.name);
        sh = defaultSheet;
      } else {
        sh = ss.insertSheet(def.name);
      }
    }
    if (sh.getLastRow() === 0) {
      sh.getRange(1, 1, 1, def.cols.length).setValues([def.cols]);
      sh.setFrozenRows(1);
    }
  }
}

/* =====================================================================
 * 4. 설정·교역자·읽음 도우미
 * ===================================================================== */

var DEFAULT_WORSHIP_WINDOWS = [
  { days: [0], start: '08:30', end: '12:30', label: '주일 낮예배' },
  { days: [0], start: '17:00', end: '19:30', label: '주일 저녁예배' },
  { days: [3], start: '18:30', end: '20:30', label: '수요예배' },
  { days: [5], start: '20:00', end: '22:00', label: '금요기도회' }
];

function getSettingsMap_() {
  // 설정은 거의 바뀌지 않으므로 CacheService 에 한 번 읽어 둔다(setSetting_ 에서 무효화).
  // group.poll·task.poll 처럼 읽기 전용 폴링이 시트를 읽지 않게 하기 위해서다.
  var ck = 'WT_SETTINGS_MAP';
  try {
    var cached = CacheService.getScriptCache().get(ck);
    if (cached) return JSON.parse(cached);
  } catch (e) { /* 캐시 실패 시 시트에서 읽는다 */ }
  var map = {};
  readTable_('SETTINGS').forEach(function (r) { if (r.key) map[String(r.key)] = String(r.value == null ? '' : r.value); });
  try { CacheService.getScriptCache().put(ck, JSON.stringify(map), 21600); } catch (e2) { /* ignore */ }
  return map;
}

function getSetting_(key, fallback) {
  var map = getSettingsMap_();
  return map[key] !== undefined && map[key] !== '' ? map[key] : (fallback || '');
}

function setSetting_(key, value) {
  var rows = readTable_('SETTINGS');
  for (var i = 0; i < rows.length; i++) {
    if (String(rows[i].key) === key) { updateRow_('SETTINGS', rows[i]._row, { key: key, value: value }); invalidateSettingsCache_(); return; }
  }
  appendRow_('SETTINGS', { key: key, value: value });
  invalidateSettingsCache_();
}

function invalidateSettingsCache_() {
  try { CacheService.getScriptCache().remove('WT_SETTINGS_MAP'); } catch (e) { /* ignore */ }
}

function getWorshipWindows_() {
  var raw = getSetting_('worshipWindows', '');
  if (!raw) return DEFAULT_WORSHIP_WINDOWS;
  try {
    var list = JSON.parse(raw);
    if (Array.isArray(list)) return list;
  } catch (e) { /* fallthrough */ }
  return DEFAULT_WORSHIP_WINDOWS;
}

function normalizeWorshipWindows_(list) {
  if (!Array.isArray(list)) throw appError_('예배 시간 설정 형식이 올바르지 않습니다.', 'BAD_REQUEST');
  var out = [];
  for (var i = 0; i < list.length; i++) {
    var w = list[i] || {};
    var start = String(w.start || ''), end = String(w.end || '');
    if (!/^\d{2}:\d{2}$/.test(start) || !/^\d{2}:\d{2}$/.test(end)) continue;
    var days = Array.isArray(w.days) ? w.days.map(Number).filter(function (d) { return d >= 0 && d <= 6; }) : [];
    if (!days.length) continue;
    out.push({ days: days, start: start, end: end, label: cleanText_(w.label || '예배', 30) });
  }
  return out;
}

function defaultNotify_() {
  var base = { quietEnabled: true, quietStart: '22:00', quietEnd: '07:00', skipWorship: true, pushEnabled: true };
  try {
    var raw = getSetting_('defaultNotify', '');
    if (raw) {
      var o = JSON.parse(raw);
      for (var k in base) if (Object.prototype.hasOwnProperty.call(o, k)) base[k] = o[k];
    }
  } catch (e) { /* ignore */ }
  return base;
}

function parseNotify_(m) {
  var base = defaultNotify_();
  try {
    var o = JSON.parse((m && m.notifyJson) || '{}');
    for (var k in base) if (Object.prototype.hasOwnProperty.call(o, k)) base[k] = o[k];
  } catch (e) { /* ignore */ }
  var out = {
    quietEnabled: !!base.quietEnabled,
    quietStart: /^\d{2}:\d{2}$/.test(String(base.quietStart)) ? String(base.quietStart) : '22:00',
    quietEnd: /^\d{2}:\d{2}$/.test(String(base.quietEnd)) ? String(base.quietEnd) : '07:00',
    skipWorship: !!base.skipWorship,
    pushEnabled: base.pushEnabled !== false
  };
  return out;
}

function getMemberById_(id) {
  var members = readTable_('MEMBERS');
  for (var i = 0; i < members.length; i++) if (String(members[i].id) === String(id)) return members[i];
  return null;
}

function isAdmin_(m) { return !!m && isY_(m.isAdmin); }
function isActive_(m) { return !!m && isY_(m.active); }

/* ---------- v1.6.0 권한·근무 시간 유동 ----------
 * 교역자 이상(isLeader_) = 관리자(isAdmin) 또는 교역자 직군(pastor). 업무 지시 작성(task.create)·단체창 배정(task.assign)은 이들만.
 * 유동 근무(flexHours): 멤버별 'Y'/'N' 값이 있으면 그 값, 빈 값이면 관리직원(facility)은 설정 facilityFlexHours(기본 Y)를 따른다. */
function isLeader_(m) { return isAdmin_(m) || (!!m && memberGroup_(m) === GROUPS.PASTOR); }

function normalizeFlexHoursRaw_(value) {
  var s = String(value == null ? '' : value).trim().toUpperCase();
  if (s === 'Y' || s === 'TRUE' || s === '1') return 'Y';
  if (s === 'N' || s === 'FALSE' || s === '0') return 'N';
  return '';
}

function memberFlexHoursRaw_(m) { return normalizeFlexHoursRaw_(m && m.flexHours); }

function memberFlexHours_(m) {
  if (!m) return false;
  var raw = memberFlexHoursRaw_(m);
  if (raw === 'Y') return true;
  if (raw === 'N') return false;
  return memberGroup_(m) === GROUPS.FACILITY && String(getSetting_('facilityFlexHours', 'Y')).toUpperCase() !== 'N';
}

function isWorkHoursExempt_(m) { return isAdmin_(m) || memberFlexHours_(m); }

function requireMember_(token) {
  token = String(token || '').trim();
  if (!token) throw appError_('로그인이 필요합니다. 교역자·직원 초대 링크로 다시 접속해 주세요.', 'AUTH');
  var members = readTable_('MEMBERS');
  for (var i = 0; i < members.length; i++) {
    if (String(members[i].token) === token) {
      if (!isActive_(members[i])) throw appError_('초대 링크가 비활성화되었습니다. 관리자에게 새 링크를 요청하세요.', 'AUTH');
      return members[i];
    }
  }
  throw appError_('초대 링크가 올바르지 않습니다. 관리자에게 새 링크를 요청하세요.', 'AUTH');
}

function requireAdmin_(m) {
  if (!isAdmin_(m)) throw appError_('관리자만 할 수 있는 작업입니다.', 'FORBIDDEN');
  return m;
}

function publicMember_(m, includeToken) {
  var g = memberGroup_(m);
  var o = { id: m.id, name: m.name, role: m.role, group: g, groupLabel: groupLabel_(g), isAdmin: isY_(m.isAdmin), active: isY_(m.active), createdAt: m.createdAt, lastAccessAt: m.lastAccessAt, flexHours: memberFlexHours_(m), flexHoursRaw: memberFlexHoursRaw_(m) };
  if (includeToken) {
    o.token = m.token;
    // v1.7.1: 관리자 전용(토큰 포함 응답)에서만 멤버별 NAS 설정을 함께 내려준다. 비관리자 응답에는 절대 넣지 않는다.
    o.nas = resolveMyNas_(m);
  }
  return o;
}

function readSeqFor_(taskId, memberId) {
  var rows = readTable_('READS');
  for (var i = 0; i < rows.length; i++) {
    if (String(rows[i].taskId) === String(taskId) && String(rows[i].memberId) === String(memberId)) return Number(rows[i].lastReadSeq || 0);
  }
  return 0;
}

function setReadSeq_(taskId, memberId, seq) {
  var rows = readTable_('READS');
  for (var i = 0; i < rows.length; i++) {
    if (String(rows[i].taskId) === String(taskId) && String(rows[i].memberId) === String(memberId)) {
      if (Number(rows[i].lastReadSeq || 0) < seq) updateRow_('READS', rows[i]._row, { taskId: taskId, memberId: memberId, lastReadSeq: seq, updatedAt: nowIso_() });
      if (isRoomTaskId_(taskId)) setGroupReadSeqCache_(memberId, Math.max(Number(rows[i].lastReadSeq || 0), seq), taskId);
      return;
    }
  }
  appendRow_('READS', { taskId: taskId, memberId: memberId, lastReadSeq: seq, updatedAt: nowIso_() });
  if (isRoomTaskId_(taskId)) setGroupReadSeqCache_(memberId, seq, taskId);
}

/* ---------- 채팅방 읽음 seq · 마지막 메시지 seq 캐시 (group.poll unchanged 빠른 경로용 — 시트를 읽지 않는다) ----------
 * 'group'(전체 채팅방)은 기존 키(WT_GROUP_SEQ · WT_GREAD_<memberId>)를 그대로 쓴다(하위 호환). */
function roomCacheSuffix_(roomId) {
  var id = String(roomId == null || roomId === '' ? GROUP_ID : roomId);
  return id === GROUP_ID ? '' : '_' + id;
}
function roomSeqCacheKey_(roomId) { return 'WT_GROUP_SEQ' + roomCacheSuffix_(roomId); }
function roomSeqPropKey_(roomId) { return 'WT_GROUP_SEQ' + roomCacheSuffix_(roomId).replace(/[^A-Za-z0-9_]/g, '_'); }
function groupReadCacheKey_(memberId, roomId) { return 'WT_GREAD_' + String(memberId) + roomCacheSuffix_(roomId); }
function getGroupReadSeqCached_(memberId, roomId) {
  try {
    var v = CacheService.getScriptCache().get(groupReadCacheKey_(memberId, roomId));
    if (v !== null && v !== '') return Number(v);
  } catch (e) { /* ignore */ }
  return -1;
}
function setGroupReadSeqCache_(memberId, seq, roomId) {
  try { CacheService.getScriptCache().put(groupReadCacheKey_(memberId, roomId), String(Number(seq || 0)), 21600); } catch (e) { /* ignore */ }
}
function getGroupSeq_(roomId) {
  var ck = roomSeqCacheKey_(roomId);
  try {
    var c = CacheService.getScriptCache().get(ck);
    if (c !== null && c !== '') return Number(c);
  } catch (e) { /* ignore */ }
  var p = getProp_(roomSeqPropKey_(roomId));
  if (p !== '') { try { return Number(p); } catch (e2) { /* ignore */ } }
  return -1;
}
function setGroupSeq_(seq, roomId) {
  try { setProp_(roomSeqPropKey_(roomId), String(Number(seq || 0))); } catch (e) { /* ignore */ }
  try { CacheService.getScriptCache().put(roomSeqCacheKey_(roomId), String(Number(seq || 0)), 21600); } catch (e2) { /* ignore */ }
}

/* ---------- 채팅방 도우미 (v1.6.0 다중 채팅방) ---------- */
function parseMemberIdsJson_(value) {
  if (Array.isArray(value)) return uniqueArr_(value.map(function (x) { return String(x); }).filter(Boolean));
  var arr = [];
  try { arr = JSON.parse(String(value || '[]')); } catch (e) { arr = []; }
  if (!Array.isArray(arr)) arr = [];
  return uniqueArr_(arr.map(function (x) { return String(x); }).filter(Boolean));
}
function virtualAllRoom_() {
  return { id: GROUP_ID, name: ALL_ROOM_NAME, type: ROOM_TYPES.ALL, memberIdsJson: '[]', createdBy: 'system', createdAt: '', active: 'Y', archived: 'N', _virtual: true };
}
/** 채팅방 행 조회. 'group'(전체 채팅방)은 행이 없어도 기본 행을 돌려준다(기존 DB 호환). */
function roomRowById_(roomId) {
  var id = String(roomId == null || roomId === '' ? GROUP_ID : roomId);
  var rows = readTable_('ROOMS');
  for (var i = 0; i < rows.length; i++) if (String(rows[i].id) === id) return rows[i];
  if (id === GROUP_ID) return virtualAllRoom_();
  return null;
}
/** 「채팅방」 시트에 전체 채팅방(id='group') 행을 보장한다(쓰기 API·초기 설정에서 호출). */
function ensureDefaultRoom_() {
  var rows = readTable_('ROOMS');
  for (var i = 0; i < rows.length; i++) if (String(rows[i].id) === GROUP_ID) return rows[i];
  var row = { id: GROUP_ID, name: ALL_ROOM_NAME, type: ROOM_TYPES.ALL, memberIdsJson: '[]', createdBy: 'system', createdAt: nowIso_(), active: 'Y', archived: 'N' };
  appendRow_('ROOMS', row);
  return row;
}
function isRoomTaskId_(taskId) {
  var id = String(taskId == null ? '' : taskId);
  if (!id) return false;
  if (id === GROUP_ID) return true;
  var rows = readTable_('ROOMS');
  for (var i = 0; i < rows.length; i++) if (String(rows[i].id) === id) return true;
  return false;
}
function roomMemberIds_(room) {
  if (!room) return [];
  if (String(room.type) === ROOM_TYPES.ALL || String(room.id) === GROUP_ID) {
    return readTable_('MEMBERS').filter(function (m) { return isActive_(m); }).map(function (m) { return String(m.id); });
  }
  return parseMemberIdsJson_(room.memberIdsJson);
}
function roomActiveMemberIds_(room) {
  var active = {};
  readTable_('MEMBERS').forEach(function (m) { if (isActive_(m)) active[String(m.id)] = m; });
  return roomMemberIds_(room).filter(function (id) { return !!active[String(id)]; });
}
function isMemberOfRoom_(me, room) {
  if (!me || !room) return false;
  if (String(room.type) === ROOM_TYPES.ALL || String(room.id) === GROUP_ID) return isActive_(me);
  return parseMemberIdsJson_(room.memberIdsJson).indexOf(String(me.id)) >= 0;
}
function canManageRoom_(me, room) {
  if (!me || !room) return false;
  if (String(room.type) === ROOM_TYPES.ALL || String(room.id) === GROUP_ID) return false;   // 전체 채팅방은 이름·멤버·보관 변경 불가
  if (isAdmin_(me)) return true;
  if (String(room.createdBy) === String(me.id)) return true;
  return isLeader_(me) && isMemberOfRoom_(me, room);
}
function roomDisplayName_(room, me, memberMap) {
  if (!room) return '채팅방';
  if (String(room.type) === ROOM_TYPES.ALL || String(room.id) === GROUP_ID) return cleanText_(room.name || ALL_ROOM_NAME, 40) || ALL_ROOM_NAME;
  if (String(room.type) === ROOM_TYPES.DIRECT) {
    var ids = parseMemberIdsJson_(room.memberIdsJson);
    for (var i = 0; i < ids.length; i++) if (String(ids[i]) !== String(me && me.id)) return nameOf_(memberMap || memberNameMap_(), ids[i]);
    return '1:1 채팅';
  }
  return cleanText_(room.name, 40) || '채팅방';
}
/** 채팅방 멤버 공개 정보(활성 멤버만, 방 멤버 순서 유지). */
function roomMembersPublic_(room, memberMap) {
  memberMap = memberMap || memberNameMap_();
  var ids = roomActiveMemberIds_(room);
  var out = [];
  for (var i = 0; i < ids.length; i++) {
    var m = memberMap[String(ids[i])];
    if (!m) continue;
    var g = memberGroup_(m);
    out.push({ id: m.id, name: m.name, role: m.role || '', group: g, groupLabel: groupLabel_(g), isAdmin: isAdmin_(m) });
  }
  return out;
}
/** 요청의 roomId 정규화(없으면 전체 채팅방 'group'). */
function normalizeRoomId_(value) {
  var s = String(value == null ? '' : value).trim();
  return s || GROUP_ID;
}
/** 채팅방 접근 확인 — 없는 방은 NOT_FOUND, 초대되지 않은 비회원은 FORBIDDEN(관리자도 예외 없음).
 *  'group'(전체 채팅방)은 활성 교역자·직원이면 누구나 멤버다. */
function requireGroupRoom_(me, roomId) {
  var id = normalizeRoomId_(roomId);
  if (id === GROUP_ID) {
    var all = roomRowById_(GROUP_ID);
    if (String(all.type) !== ROOM_TYPES.ALL) all = virtualAllRoom_();
    return all;
  }
  var room = roomRowById_(id);
  if (!room) throw appError_('채팅방을 찾을 수 없습니다.', 'NOT_FOUND');
  if (!isMemberOfRoom_(me, room)) throw appError_('이 채팅방의 멤버만 볼 수 있습니다.', 'FORBIDDEN');
  return room;
}
/** 접근 확인 빠른 경로 — 'group'(전체 채팅방)은 시트를 읽지 않고 통과(활성 멤버는 항상 멤버). */
function requireGroupRoomAccess_(me, roomId) {
  var id = normalizeRoomId_(roomId);
  if (id === GROUP_ID) return virtualAllRoom_();
  var room = roomRowById_(id);
  if (!room) throw appError_('채팅방을 찾을 수 없습니다.', 'NOT_FOUND');
  if (!isMemberOfRoom_(me, room)) throw appError_('이 채팅방의 멤버만 볼 수 있습니다.', 'FORBIDDEN');
  return room;
}
/** 다른 방 첨부 폴더 조각 — Drive·NAS(Windows)에서 안전한 문자만 남긴다. */
function roomFolderSegment_(roomId) { return String(roomId || GROUP_ID).replace(/[^A-Za-z0-9_-]/g, '_'); }

/* =====================================================================
 * 5. 업무 조회 도우미
 * ===================================================================== */

function getTaskRow_(taskId) {
  var rows = readTable_('TASKS');
  for (var i = 0; i < rows.length; i++) if (String(rows[i].id) === String(taskId)) return rows[i];
  return null;
}

function targetsOf_(taskId) {
  return readTable_('TARGETS').filter(function (t) { return String(t.taskId) === String(taskId); });
}

function messagesOf_(taskId) {
  return readTable_('MESSAGES').filter(function (m) { return String(m.taskId) === String(taskId); })
    .sort(function (a, b) { return Number(a.seq) - Number(b.seq); });
}

function filesOfTask_(taskId) {
  return readTable_('FILES').filter(function (f) { return String(f.taskId) === String(taskId); });
}

function memberNameMap_() {
  var map = {};
  readTable_('MEMBERS').forEach(function (m) { map[String(m.id)] = m; });
  return map;
}

function nameOf_(memberMap, id) {
  var m = memberMap[String(id)];
  return m ? m.name : '알 수 없음';
}

function canAccessTask_(me, task, targets) {
  if (isAdmin_(me)) return true;
  if (String(task.createdBy) === String(me.id)) return true;
  for (var i = 0; i < targets.length; i++) if (String(targets[i].memberId) === String(me.id)) return true;
  return false;
}

function sortNumberSeq_(a, b) { return Number(a.seq) - Number(b.seq); }

function normDate_(v) {
  if (!v) return '';
  if (v instanceof Date) return toIsoKst_(v).slice(0, 10);
  var m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(v).trim());
  return m ? (m[1] + '-' + m[2] + '-' + m[3]) : '';
}

function buildTaskSummary_(me, task, ctx) {
  var memberMap = ctx.memberMap;
  var targets = (ctx.targetsByTask[task.id] || []).slice().sort(function (a, b) { return String(a.assignedAt).localeCompare(String(b.assignedAt)); });
  var msgs = (ctx.msgsByTask[task.id] || []).slice().sort(sortNumberSeq_);
  var last = msgs.length ? msgs[msgs.length - 1] : null;
  var myRead = ctx.readByMe[task.id] || 0;
  var unread = 0;
  for (var i = 0; i < msgs.length; i++) {
    var msg = msgs[i];
    if (Number(msg.seq) > myRead && String(msg.senderId) !== String(me.id) && msg.kind !== 'system') unread++;
  }
  var counts = { '미확인': 0, '확인': 0, '진행중': 0, '완료': 0 };
  var myTarget = null;
  var targetList = [];
  for (var j = 0; j < targets.length; j++) {
    var t = targets[j];
    if (counts[t.status] === undefined) counts[t.status] = 0;
    counts[t.status]++;
    if (String(t.memberId) === String(me.id)) myTarget = t;
    var tm = memberMap[t.memberId] || {};
    var tg = memberGroup_(tm);
    targetList.push({
      memberId: t.memberId, name: nameOf_(memberMap, t.memberId), role: tm.role || '', group: tg, groupLabel: groupLabel_(tg),
      status: t.status, assignedAt: t.assignedAt, readAt: t.readAt, startedAt: t.startedAt, doneAt: t.doneAt
    });
  }
  var lastMessage = null;
  if (last) {
    var preview = String(last.body || '').replace(/\s+/g, ' ').trim();
    if (!preview) preview = ctx.fileMsgIds[last.id] ? '📎 파일' : '';
    if (preview.length > 90) preview = preview.slice(0, 90) + '…';
    lastMessage = {
      seq: Number(last.seq), senderId: last.senderId, senderName: last.kind === 'system' ? '' : nameOf_(memberMap, last.senderId),
      preview: preview, kind: last.kind, createdAt: last.createdAt, hasAttachments: !!ctx.fileMsgIds[last.id]
    };
  }
  var category = taskCategory_(task);
  return {
    id: task.id, title: task.title, createdBy: task.createdBy, createdByName: nameOf_(memberMap, task.createdBy),
    category: category, categoryLabel: groupLabel_(category),
    createdAt: task.createdAt, updatedAt: task.updatedAt, dueDate: normDate_(task.dueDate),
    archived: isY_(task.archived), archivedAt: task.archivedAt || '',
    originMessageId: task.originMessageId || '', originRoomId: task.originMessageId ? (task._originRoomId !== undefined ? task._originRoomId : originRoomIdOf_(task.originMessageId)) : '',
    targetCount: targets.length, targets: targetList, statusCounts: counts,
    lastMessage: lastMessage, unreadCount: unread, hasUnreadTarget: counts['미확인'] > 0,
    my: { isAuthor: String(task.createdBy) === String(me.id), isTarget: !!myTarget, status: myTarget ? myTarget.status : '' }
  };
}

function buildTaskContext_(me) {
  var memberMap = memberNameMap_();
  var tasks = readTable_('TASKS');
  var targets = readTable_('TARGETS');
  var msgs = readTable_('MESSAGES');
  var reads = readTable_('READS');
  var files = readTable_('FILES');
  var targetsByTask = {}, msgsByTask = {}, readByMe = {}, fileMsgIds = {};
  targets.forEach(function (t) { (targetsByTask[t.taskId] = targetsByTask[t.taskId] || []).push(t); });
  msgs.forEach(function (m) { (msgsByTask[m.taskId] = msgsByTask[m.taskId] || []).push(m); });
  reads.forEach(function (r) { if (String(r.memberId) === String(me.id)) readByMe[r.taskId] = Number(r.lastReadSeq || 0); });
  files.forEach(function (f) { if (f.messageId) fileMsgIds[f.messageId] = true; });
  return { memberMap: memberMap, tasks: tasks, targetsByTask: targetsByTask, msgsByTask: msgsByTask, readByMe: readByMe, fileMsgIds: fileMsgIds };
}

/* =====================================================================
 * 6. 방해금지 시간 계산
 * ===================================================================== */

function hhmmToMins_(s) {
  var m = /^(\d{1,2}):(\d{2})$/.exec(String(s || '').trim());
  if (!m) return -1;
  var h = Number(m[1]), mi = Number(m[2]);
  if (h > 23 || mi > 59) return -1;
  return h * 60 + mi;
}

/**
 * 지금이 이 교역자의 방해금지(야간 또는 예배 시간)에 해당하면 '알림을 보내도 되는 시각'(Date)을, 아니면 null 을 돌려줍니다.
 */
function computeQuietUntil_(member, now) {
  var n = parseNotify_(member);
  var info = kstInfo_(now);
  var mins = info.mins;
  var until = null;
  function consider(endMins) {
    var h = Math.floor(endMins / 60), mi = endMins % 60;
    var d = kstDateAt_(info.y, info.mo, info.d, h, mi);
    if (endMins <= mins) d = new Date(d.getTime() + 24 * 3600 * 1000);
    if (!until || d.getTime() > until.getTime()) until = d;
  }
  if (n.quietEnabled) {
    var sM = hhmmToMins_(n.quietStart), eM = hhmmToMins_(n.quietEnd);
    if (sM >= 0 && eM >= 0 && sM !== eM) {
      if (sM < eM) {
        if (mins >= sM && mins < eM) consider(eM);
      } else {
        if (mins >= sM || mins < eM) consider(eM);
      }
    }
  }
  if (n.skipWorship) {
    var wins = getWorshipWindows_();
    for (var i = 0; i < wins.length; i++) {
      var w = wins[i];
      if (!w || !Array.isArray(w.days) || w.days.indexOf(info.dow) < 0) continue;
      var ws = hhmmToMins_(w.start), we = hhmmToMins_(w.end);
      if (ws < 0 || we < 0 || ws === we) continue;
      if (ws < we) { if (mins >= ws && mins < we) consider(we); }
      else { if (mins >= ws || mins < we) consider(we); }
    }
  }
  return until;
}

/* =====================================================================
 * 6-B. 업무 시간 (교역자 업무 노출·알림 시간) — Asia/Seoul 기준
 *   · 월요일: 종일 휴무
 *   · 화~토: 09:30 이상 ~ 17:30 미만
 *   · 주일:   08:00 이상 ~ 20:00 미만
 *  관리자(isAdmin 'Y', 여러 명일 수 있음)는 업무 시간과 무관하게 항상 사용합니다.
 *  관리직원(관리권사)은 기본 유동 근무(업무 시간 예외)이며, 멤버별 flexHours 로 개별 지정합니다.
 * ===================================================================== */

var WORK_HOURS = {
  weekdayStart: 9 * 60 + 30,   // 화~토 09:30
  weekdayEnd: 17 * 60 + 30,    // 화~토 17:30 (미만)
  sundayStart: 8 * 60,         // 주일 08:00
  sundayEnd: 20 * 60           // 주일 20:00 (미만)
};

function workHoursLabel_() { return APP.WORK_HOURS_LABEL; }

/** 지금이 업무 시간 안인지 (KST). 월요일은 종일 아님. */
function isWithinWorkHours_(date) {
  var now = (date instanceof Date) ? date : (parseIso_(date) || new Date());
  var info = kstInfo_(now);
  var mins = info.mins;
  if (info.dow === 1) return false; // 월요일 휴무
  if (info.dow === 0) return mins >= WORK_HOURS.sundayStart && mins < WORK_HOURS.sundayEnd; // 주일
  return mins >= WORK_HOURS.weekdayStart && mins < WORK_HOURS.weekdayEnd; // 화~토
}

/**
 * 업무 시간이 아닐 때 '다음 업무 시간이 열리는 시각'(Date)을 돌려줍니다. 업무 시간 안이면 null.
 *  · 월: 항상 → 화 09:30
 *  · 화~토 09:30 전 → 당일 09:30 / 17:30 이후 → 다음 날(토 17:30 이후는 일 08:00, 나머지는 다음 날 09:30)
 *  · 일 08:00 전 → 당일 08:00 / 20:00 이후 → 화 09:30 (월요일 건너뜀)
 */
function nextWorkHourStart_(date) {
  var now = (date instanceof Date) ? date : (parseIso_(date) || new Date());
  if (isWithinWorkHours_(now)) return null;
  var info = kstInfo_(now);
  var mins = info.mins;
  // 오늘 시작 시각이 아직 남아 있으면 오늘 시작 시각 (월요일은 없음)
  var todayStart = null;
  if (info.dow === 0) todayStart = WORK_HOURS.sundayStart;
  else if (info.dow >= 2) todayStart = WORK_HOURS.weekdayStart;
  if (todayStart !== null && mins < todayStart) {
    return kstDateAt_(info.y, info.mo, info.d, Math.floor(todayStart / 60), todayStart % 60);
  }
  for (var add = 1; add <= 7; add++) {
    var cal = new Date(Date.UTC(info.y, info.mo - 1, info.d + add));
    var dow = cal.getUTCDay();
    if (dow === 1) continue; // 월요일 휴무 → 건너뜀
    var startMins = dow === 0 ? WORK_HOURS.sundayStart : WORK_HOURS.weekdayStart;
    return kstDateAt_(cal.getUTCFullYear(), cal.getUTCMonth() + 1, cal.getUTCDate(), Math.floor(startMins / 60), startMins % 60);
  }
  return null;
}

/**
 * 업무 시간 예외(관리자 · 유동 근무자)가 아니고 업무 시간 밖이면 안내 메타(객체)를, 아니면 null 을 돌려줍니다.
 *  { outsideWorkHours: true, workHoursLabel, nextOpenAt (ISO KST) }
 */
function outsideWorkHoursInfo_(me, now) {
  var at = now || new Date();
  if (isWorkHoursExempt_(me)) return null;
  if (isWithinWorkHours_(at)) return null;
  var next = nextWorkHourStart_(at);
  return {
    outsideWorkHours: true,
    workHoursLabel: workHoursLabel_(),
    nextOpenAt: next ? toIsoKst_(next) : ''
  };
}

/** 비업무 시간인 일반 교역자의 업무 관련 요청을 막습니다 (관리자는 통과). */
function requireWorkHoursFor_(me) {
  var info = outsideWorkHoursInfo_(me, new Date());
  if (!info) return null;
  var msg = '지금은 업무 시간이 아닙니다. ' + workHoursLabel_() + '에 다시 이용할 수 있습니다.';
  var e = appError_(msg, 'OUTSIDE_WORK_HOURS');
  e.info = info;
  throw e;
}

/* =====================================================================
 * 7. Web Push (VAPID + aes128gcm) 전송 및 알림 큐
 * ===================================================================== */

function getVapidKeys_() {
  var raw = getProp_('WT_VAPID_KEYS');
  if (!raw) return null;
  try { return JSON.parse(raw); } catch (e) { return null; }
}

function vapidPublicBytes_(keys) {
  return [4].concat(CRYPTO.b64UrlDecode(keys.x), CRYPTO.b64UrlDecode(keys.y));
}

function generateVapidKeys_(subject) {
  var d = CRYPTO.randomScalar();
  var pub = CRYPTO.getPublicKey(d);
  var keys = {
    d: CRYPTO.b64UrlEncode(CRYPTO.bigToBytes(d, 32)),
    x: CRYPTO.b64UrlEncode(pub.slice(1, 33)),
    y: CRYPTO.b64UrlEncode(pub.slice(33, 65)),
    sub: subject || 'mailto:admin@example.com'
  };
  setProp_('WT_VAPID_KEYS', JSON.stringify(keys));
  return keys;
}

function pushConfigured_() {
  var k = getVapidKeys_();
  return !!(k && k.d && k.x && k.y);
}

function sendWebPush_(keys, sub, payloadStr, urgency) {
  var endpoint = String(sub.endpoint || '');
  if (!/^https:\/\//.test(endpoint)) throw new Error('푸시 엔드포인트가 https 가 아닙니다.');
  var om = /^(https:\/\/[^\/]+)/.exec(endpoint);
  var origin = om ? om[1] : 'https://fcm.googleapis.com';
  var pub = vapidPublicBytes_(keys);
  var d = CRYPTO.bytesToBig(CRYPTO.b64UrlDecode(keys.d));
  var jwt = CRYPTO.makeVapidJwt(origin, keys.sub, d, pub, Math.floor(Date.now() / 1000), 43200);
  var uaPub = CRYPTO.b64UrlDecode(sub.p256dh);
  var auth = CRYPTO.b64UrlDecode(sub.auth);
  if (uaPub.length !== 65 || auth.length !== 16) throw new Error('푸시 구독 키 형식이 올바르지 않습니다.');
  var body = CRYPTO.encryptPush(uaPub, auth, CRYPTO.utf8Encode(payloadStr), {});
  var response = UrlFetchApp.fetch(endpoint, {
    method: 'post',
    payload: body,
    headers: {
      'Authorization': 'vapid t=' + jwt + ', k=' + CRYPTO.b64UrlEncode(pub),
      'TTL': '3600',
      'Urgency': urgency || 'normal',
      'Content-Encoding': 'aes128gcm',
      'Content-Type': 'application/octet-stream'
    },
    muteHttpExceptions: true,
    followRedirects: false
  });
  var code = response.getResponseCode();
  return { code: code, ok: code >= 200 && code < 300, text: String(response.getContentText() || '').slice(0, 300) };
}

function sendViaRelay_(keys, sub, payloadObj) {
  var relayUrl = getProp_('WT_PUSH_RELAY_URL');
  if (!relayUrl) return null;
  var body = {
    subscription: { endpoint: sub.endpoint, keys: { p256dh: sub.p256dh, auth: sub.auth } },
    payload: payloadObj,
    vapid: { subject: keys.sub, publicKey: CRYPTO.b64UrlEncode(vapidPublicBytes_(keys)) }
  };
  try {
    var res = UrlFetchApp.fetch(relayUrl, {
      method: 'post', contentType: 'application/json', payload: JSON.stringify(body),
      headers: { 'Authorization': 'Bearer ' + getProp_('WT_PUSH_RELAY_KEY') }, muteHttpExceptions: true
    });
    var code = res.getResponseCode();
    if (code >= 200 && code < 300) return { ok: true };
    return { ok: false, error: 'relay ' + code + ' ' + String(res.getContentText() || '').slice(0, 200) };
  } catch (e) {
    return { ok: false, error: 'relay error: ' + String(e && e.message || e) };
  }
}

function notifPayload_(notif) {
  var isGroup = notif.type === 'group';
  var isRoomLink = isGroup || notif.type === 'notice';
  // 채팅방·공지 알림은 누르면 그 채팅방(?view=group&roomId=…)으로 바로 연다.
  var roomId = isRoomLink ? normalizeRoomId_(notif.taskId) : '';
  var qs = isRoomLink ? ('?view=group&roomId=' + encodeURIComponent(roomId)) : (notif.taskId ? '?task=' + encodeURIComponent(notif.taskId) : '');
  var url = APP.PUBLIC_URL + qs;
  return { id: notif.id, tag: notif.id, title: notif.title, body: notif.body, url: url, taskId: notif.taskId || '', roomId: roomId, urlPath: qs || './', view: isRoomLink ? 'group' : '' };
}

/** 알림 한 건을 실제로 보낸다 — notif 객체에 상태 필드를 채우고, 구독 실패 수는 시트에 반영한다.
 *  읽기/쓰기(시트)는 호출하는 쪽에서 배치로 처리하도록 여기서는 네트워크 전송만 한다. */
function deliverNotificationFor_(notif, member, subs, keys, nowIso) {
  if (!member || !isActive_(member)) {
    notif.status = 'skipped'; notif.sentAt = nowIso; notif.error = 'inactive member';
    return { ok: false, status: 'skipped' };
  }
  if (!keys || !keys.d || !keys.x || !keys.y || !subs || !subs.length) {
    notif.status = 'inapp'; notif.channel = 'inapp'; notif.sentAt = nowIso;
    return { ok: true, status: 'inapp' };
  }
  var payload = notifPayload_(notif);
  var payloadStr = JSON.stringify(payload);
  var anyOk = false, lastError = '', channel = '';
  for (var s = 0; s < subs.length; s++) {
    var sub = subs[s];
    var result = sendViaRelay_(keys, sub, payload);
    if (result && result.ok) { anyOk = true; channel = 'relay'; continue; }
    try {
      var r = sendWebPush_(keys, sub, payloadStr, notif.type === 'task' ? 'high' : 'normal');
      if (r.ok) { anyOk = true; channel = 'webpush'; }
      else {
        lastError = 'HTTP ' + r.code + ' ' + r.text;
        var failCount = Number(sub.failCount || 0) + 1;
        if (r.code === 404 || r.code === 410) updateRow_('SUBS', sub._row, { active: 'N', failCount: failCount, updatedAt: nowIso });
        else updateRow_('SUBS', sub._row, { failCount: failCount, updatedAt: nowIso });
      }
    } catch (e) {
      lastError = String(e && e.message || e);
    }
  }
  if (anyOk) { notif.status = 'sent'; notif.channel = channel; notif.sentAt = nowIso; notif.error = ''; }
  else { notif.status = 'failed'; notif.channel = channel; notif.sentAt = nowIso; notif.error = String(lastError || '').slice(0, 300); }
  return { ok: anyOk, status: notif.status, error: lastError };
}

function deliverNotification_(notifId) {
  var rows = readTable_('NOTIFS');
  var notif = null;
  for (var i = 0; i < rows.length; i++) if (String(rows[i].id) === String(notifId)) { notif = rows[i]; break; }
  if (!notif) return { ok: false, error: 'notif not found' };
  var nowIso = nowIso_();
  var member = getMemberById_(notif.memberId);
  if (!member || !isActive_(member)) {
    updateRow_('NOTIFS', notif._row, { status: 'skipped', sentAt: nowIso, error: 'inactive member' });
    return { ok: false, status: 'skipped' };
  }
  var keys = pushConfigured_() ? getVapidKeys_() : null;
  var subs = readTable_('SUBS').filter(function (s) { return String(s.memberId) === String(member.id) && isY_(s.active); });
  var res = deliverNotificationFor_(notif, member, subs, keys, nowIso);
  updateRow_('NOTIFS', notif._row, { status: notif.status, channel: notif.channel || '', sentAt: notif.sentAt || nowIso, error: notif.error || '' });
  return res;
}

function pruneNotifs_() {
  // 800행 이하면 전체 표를 읽지 않고 넘어간다(시트 읽기 절감)
  try {
    var sh0 = sheetOf_('NOTIFS');
    if (sh0.getLastRow() - 1 <= MAX_NOTIF_ROWS) return 0;
  } catch (e) { /* 확인 실패 시 아래 전체 확인 진행 */ }
  var rows = readTable_('NOTIFS');
  if (rows.length <= MAX_NOTIF_ROWS) return 0;
  var sorted = rows.slice().sort(function (a, b) { return String(a.createdAt).localeCompare(String(b.createdAt)); });
  var remove = sorted.slice(0, rows.length - MAX_NOTIF_ROWS);
  var rowNums = remove.map(function (r) { return r._row; }).sort(function (a, b) { return b - a; });
  var sh = ss_().getSheetByName(SHEETS.NOTIFS.name);
  for (var i = 0; i < rowNums.length; i++) sh.deleteRow(rowNums[i]);
  invalidate_('NOTIFS');
  return rowNums.length;
}

/** 알림 여러 건을 한 번에 적재한다 — 알림 시트에 한 번만 쓰고(배치), 푸시 발송이 필요한 건만 바로 보낸다.
 *  구독이 없거나 알림이 꺼져 있거나 방해금지·비업무 시간이면 상태를 미리 정해 그대로 기록한다.
 *  v1.6.0: 쓰기 API 락 안에서 불리면 푸시 발송(네트워크)은 락을 돈 다음(_pushQueue)으로 미룬다. */
var _lockHeld = false;
var _pushQueue = [];

function notifyMembers_(memberIds, info) {
  var now = new Date();
  var nowIso = toIsoKst_(now);
  var inWorkHours = isWithinWorkHours_(now);
  var workOpenAt = inWorkHours ? null : nextWorkHourStart_(now);
  var memberMap = {};
  readTable_('MEMBERS').forEach(function (m) { memberMap[String(m.id)] = m; });
  var subsByMember = {};
  readTable_('SUBS').forEach(function (s) {
    if (!isY_(s.active)) return;
    var k = String(s.memberId);
    (subsByMember[k] = subsByMember[k] || []).push(s);
  });
  var keys = getVapidKeys_();
  var pushReady = !!(keys && keys.d && keys.x && keys.y);
  var seen = {};
  var created = [];
  var toDeliver = [];
  for (var i = 0; i < memberIds.length; i++) {
    var id = String(memberIds[i] || '');
    if (!id || seen[id]) continue;
    seen[id] = true;
    var member = memberMap[id];
    if (!member || !isActive_(member)) continue;
    var n = parseNotify_(member);
    var notif = {
      id: newId_('n', 5), memberId: id, type: info.type || 'info', taskId: info.taskId || '',
      title: cleanText_(info.title, 60), body: cleanText_(info.body, 200), createdAt: nowIso, deliverAfter: nowIso,
      status: 'pending', channel: '', sentAt: '', readAt: '', error: '', actorId: info.actorId || ''
    };
    created.push(notif);
    if (n.pushEnabled === false) { notif.status = 'muted'; continue; }
    // 방해금지(야간·예배) + 업무 시간 밖(업무 시간 예외가 아닌 교역자·직원) → 둘 중 더 늦은 시각까지 대기
    var until = computeQuietUntil_(member, now);
    if (until && until.getTime() <= now.getTime()) until = null;
    if (!isWorkHoursExempt_(member) && !inWorkHours && workOpenAt) {
      if (!until || workOpenAt.getTime() > until.getTime()) until = workOpenAt;
    }
    if (until) {
      notif.deliverAfter = toIsoKst_(until);
      continue;
    }
    var subs = subsByMember[id] || [];
    if (!pushReady || !subs.length) {
      notif.status = 'inapp'; notif.channel = 'inapp'; notif.sentAt = nowIso;
      continue;
    }
    toDeliver.push({ notif: notif, member: member, subs: subs });
  }
  if (!created.length) return created;
  appendRows_('NOTIFS', created);
  if (toDeliver.length) {
    if (_lockHeld) {
      // 락 안에서는 발송하지 않고, 락을 푼 뒤 handleApiRequest_ 에서 발송·상태 재기록한다.
      for (var q = 0; q < toDeliver.length; q++) _pushQueue.push({ block: created, notif: toDeliver[q].notif, member: toDeliver[q].member, subs: toDeliver[q].subs, keys: keys, nowIso: nowIso });
    } else {
      for (var j = 0; j < toDeliver.length; j++) {
        var item = toDeliver[j];
        deliverNotificationFor_(item.notif, item.member, item.subs, keys, nowIso);
      }
      // 발송 결과(상태·채널·시각·오류)를 방금 붙인 알림 행 블록에 한 번에 다시 쓴다
      writeRowsAt_('NOTIFS', created[0]._row, created);
    }
  }
  pruneNotifs_();
  return created;
}

/** 락을 푼 뒤 미뤄 둔 푸시들을 보낸다. 발송 결과는 짧은 재락 안에서 알림 행에 배치로 기록한다.
 *  발송에 실패한 건은 pending 으로 두어 5분 트리거(flushNotificationQueue)가 같은 tag 로 다시 보낸다. */
function drainPostLockPush_() {
  if (!_pushQueue.length) return 0;
  var queue = _pushQueue;
  _pushQueue = [];
  var blocks = {};
  var blockOrder = [];
  for (var i = 0; i < queue.length; i++) {
    var it = queue[i];
    var res = deliverNotificationFor_(it.notif, it.member, it.subs, it.keys, it.nowIso);
    if (!res.ok && res.status === 'failed') { it.notif.status = PENDING_STATUS; }
    if (!blocks[it.block[0]._row]) { blocks[it.block[0]._row] = it.block; blockOrder.push(it.block); }
  }
  var lock2 = null;
  try {
    lock2 = LockService.getScriptLock();
    try { lock2.waitLock(5000); } catch (e) { lock2 = null; }
    for (var b = 0; b < blockOrder.length; b++) {
      var block = blockOrder[b];
      writeRowsAt_('NOTIFS', block[0]._row, block);
    }
  } catch (e2) { /* ignore */ }
  finally { if (lock2) { try { lock2.releaseLock(); } catch (e3) { /* ignore */ } } }
  return queue.length;
}

/** 5분마다 실행되는 트리거: 방해금지 시간·비업무 시간이 끝난 대기 알림을 보냅니다. */
function flushNotificationQueue() {
  var now = new Date();
  var nowMs = now.getTime();
  var inWorkHours = isWithinWorkHours_(now);
  var rows = readTable_('NOTIFS');
  var count = 0;
  for (var i = 0; i < rows.length && count < 100; i++) {
    var r = rows[i];
    if (r.status !== PENDING_STATUS) continue;
    var member = getMemberById_(r.memberId);
    // 업무 시간 밖에는 업무 시간 예외가 아닌 교역자·직원 대상 알림을 발송하지 않고 큐에 남겨 둔다 (관리자·유동 근무자는 제외).
    if (member && !isWorkHoursExempt_(member) && !inWorkHours) continue;
    var due = parseIso_(r.deliverAfter);
    var deliverable = !!(due && due.getTime() <= nowMs);
    if (!deliverable) {
      // 방해금지 구간이 바뀌어 지금은 알림을 보내도 되는 상태인지 다시 확인한다.
      deliverable = !member || !computeQuietUntil_(member, now);
    }
    if (!deliverable) continue;
    deliverNotification_(r.id);
    count++;
  }
  if (count > 0) bumpDataVersion_();
  return count;
}

function installTriggers() {
  var triggers = ScriptApp.getProjectTriggers();
  for (var i = 0; i < triggers.length; i++) {
    if (triggers[i].getHandlerFunction() === 'flushNotificationQueue') ScriptApp.deleteTrigger(triggers[i]);
  }
  ScriptApp.newTrigger('flushNotificationQueue').timeBased().everyMinutes(5).create();
  return '5분마다 flushNotificationQueue 트리거를 등록했습니다.';
}

function removeTriggers() {
  var triggers = ScriptApp.getProjectTriggers();
  var n = 0;
  for (var i = 0; i < triggers.length; i++) {
    if (triggers[i].getHandlerFunction() === 'flushNotificationQueue') { ScriptApp.deleteTrigger(triggers[i]); n++; }
  }
  return '트리거 ' + n + '개를 제거했습니다.';
}

/* =====================================================================
 * 8. Google 드라이브 저장 (공유드라이브 > 업무지시_자료)
 * ===================================================================== */

function safeFileName_(name) {
  var s = String(name || 'file').replace(/[\\\/\r\n\t\u0000-\u001f]/g, '_').replace(/^\.+/, '_').trim();
  if (!s) s = 'file';
  if (s.length > 120) {
    var dot = s.lastIndexOf('.');
    var ext = dot > 0 && s.length - dot <= 10 ? s.slice(dot) : '';
    s = s.slice(0, 120 - ext.length) + ext;
  }
  return s;
}

function getOrCreateChildFolder_(parent, name) {
  var it = parent.getFoldersByName(name);
  if (it.hasNext()) return it.next();
  return parent.createFolder(name);
}

function ensureRootFolder_() {
  var id = getProp_('WT_ROOT_FOLDER_ID');
  if (id) {
    try { return DriveApp.getFolderById(id); } catch (e) { /* 설정된 ID가 사라졌으면 이름으로 다시 찾는다 */ }
  }
  var parentName = getSetting_('sharedDriveName', '인천성산교회 행정 파일 공용');
  var folderName = getSetting_('driveFolderName', '업무지시_자료');
  var parent = null;
  var it = DriveApp.searchFolders('title = "' + parentName.replace(/"/g, '') + '" and trashed = false');
  while (it.hasNext()) {
    var f = it.next();
    if (f.getName() === parentName) { parent = f; break; }
  }
  if (!parent) {
    throw appError_('공유드라이브 「' + parentName + '」 폴더를 찾지 못했습니다. 편집기에서 setRootFolder(폴더ID) 를 실행해 지정하세요.', 'DRIVE');
  }
  var root = getOrCreateChildFolder_(parent, folderName);
  setProp_('WT_ROOT_FOLDER_ID', root.getId());
  return root;
}

function setRootFolder(folderId) {
  var f = DriveApp.getFolderById(String(folderId).trim());
  setProp_('WT_ROOT_FOLDER_ID', f.getId());
  Logger.log('업무지시 자료 루트 폴더: ' + f.getName() + ' (' + f.getId() + ')');
  return f.getId();
}

function ensureTaskFolder_(task) {
  var root = ensureRootFolder_();
  var info = kstInfo_(task.createdAt || new Date());
  var mm = pad2_(info.mo);
  var datePart = info.y + '-' + mm + '-' + pad2_(info.d);
  var folderRootName = getSetting_('driveFolderName', '업무지시_자료');
  // 전체 채팅방(taskId='group') 첨부는 업무지시_자료/단체창/YYYY-MM/ 에 모은다(업무별 폴더 없음).
  if (String(task.id) === GROUP_ID) {
    var gYear = getOrCreateChildFolder_(root, '단체창');
    var gMonth = getOrCreateChildFolder_(gYear, mm);
    var gPath = folderRootName + '/단체창/' + mm;
    return { folder: gMonth, path: gPath, group: true };
  }
  // 그 밖의 채팅방(단체방·1:1방) 첨부는 업무지시_자료/채팅방/{roomId 안전 이름}/YYYY-MM/ 에 모은다.
  if (isRoomTaskId_(task.id)) {
    var roomsRoot = getOrCreateChildFolder_(root, '채팅방');
    var rFolder = getOrCreateChildFolder_(roomsRoot, roomFolderSegment_(task.id));
    var rMonth = getOrCreateChildFolder_(rFolder, mm);
    var rPath = folderRootName + '/채팅방/' + roomFolderSegment_(task.id) + '/' + mm;
    return { folder: rMonth, path: rPath, group: true };
  }
  var titlePart = safeFileName_(String(task.title || '업무')).replace(/ /g, ' ').slice(0, 40);
  var yearFolder = getOrCreateChildFolder_(root, String(info.y));
  var monthFolder = getOrCreateChildFolder_(yearFolder, mm);
  var taskFolderName = datePart + '_' + task.id + '_' + titlePart;
  return { folder: getOrCreateChildFolder_(monthFolder, taskFolderName), path: folderRootName + '/' + info.y + '/' + mm + '/' + taskFolderName };
}

/* ---------- 오래된 pending 업로드 세션 만료(7일) — 100개 정원 누수 방지 ---------- */
function isFreshPending_(u, nowMs) {
  if (!u || u.status !== UPLOAD.PENDING) return false;
  var created = parseIso_(u.createdAt);
  if (!created) return false;
  return (nowMs - created.getTime()) <= UPLOAD_PENDING_TTL_MS;
}

function expireStaleUploads_() {
  var nowMs = Date.now();
  var rows = readTable_('UPLOADS');
  var n = 0;
  for (var i = 0; i < rows.length; i++) {
    var u = rows[i];
    if (u.status === UPLOAD.PENDING && !isFreshPending_(u, nowMs)) {
      updateRow_('UPLOADS', u._row, { status: UPLOAD.EXPIRED });
      n++;
    }
  }
  return n;
}

/* ---------- 이름 중복 방지 (같은 메시지의 대기 중인 대용량 세션 이름까지 고려) ---------- */
function nameTakenInMessage_(folder, candidate, messageId) {
  if (folder.getFilesByName(candidate).hasNext()) return true;
  var nowMs = Date.now();
  var ups = readTable_('UPLOADS');
  for (var i = 0; i < ups.length; i++) {
    if (String(ups[i].messageId) === String(messageId) && isFreshPending_(ups[i], nowMs) && String(ups[i].name) === candidate) return true;
  }
  return false;
}

function uniqueNameInMessage_(folder, name, messageId) {
  if (!nameTakenInMessage_(folder, name, messageId)) return name;
  var dot = name.lastIndexOf('.');
  var base = dot > 0 ? name.slice(0, dot) : name;
  var ext = dot > 0 ? name.slice(dot) : '';
  var n = 2;
  while (nameTakenInMessage_(folder, base + ' (' + n + ')' + ext, messageId)) n++;
  return base + ' (' + n + ')' + ext;
}

function uploadAttachment_(task, messageId, uploaderId, file) {
  file = file || {};
  var name = safeFileName_(file.name || '첨부파일');
  var mime = cleanText_(file.mime || 'application/octet-stream', 100) || 'application/octet-stream';
  var b64 = String(file.data || '').replace(/^data:[^,]*,/, '');
  if (!b64) throw appError_('첨부파일 내용이 비어 있습니다: ' + name, 'BAD_REQUEST');
  var bytes = CRYPTO.b64Decode(b64);
  if (!bytes.length) throw appError_('첨부파일 내용이 비어 있습니다: ' + name, 'BAD_REQUEST');
  if (bytes.length > APP.SMALL_FILE_MB * 1024 * 1024) throw appError_('Apps Script 경유 업로드는 파일당 최대 ' + APP.SMALL_FILE_MB + 'MB입니다. 그보다 큰 파일은 공유드라이브 직접 업로드로 보내 주세요: ' + name, 'TOO_LARGE');
  var tf = ensureTaskFolder_(task);
  var finalName = uniqueNameInMessage_(tf.folder, name, messageId);
  var blob = Utilities.newBlob(bytes, mime, finalName);
  var created = tf.folder.createFile(blob);
  var row = {
    id: newId_('att', 5), taskId: task.id, messageId: messageId, name: finalName, mime: mime, size: bytes.length,
    driveId: created.getId(), drivePath: tf.path + '/' + finalName, uploaderId: uploaderId, createdAt: nowIso_()
  };
  appendRow_('FILES', row);
  return row;
}

/* ---------- Google Drive API v3 (공유드라이브 지원) — 대용량 직접 업로드 ----------
 * Apps Script 는 OAuth 토큰을 브라우저에 내려주지 않습니다.
 * 서버가 단일 파일 전용 Resumable Upload 세션 URI만 만들어 브라우저에 돌려주고,
 * 브라우저는 그 URI로 8MB 청크를 Google Drive에 직접 PUT 합니다.
 * 세션은 Origin(https://iseongsan-web.github.io)을 지정해 만들어 CORS 응답 헤더가 붙게 합니다.
 * 업로드가 끝나면 upload.complete 에서 fileId 가 정말 「업무지시_자료」 안의 그 업무 폴더에
 * 우리 세션이 만든 파일로 들어왔는지 Drive API로 되확인한 뒤에만 첨부로 연결합니다. */

function driveApiFetch_(method, url, opts) {
  opts = opts || {};
  var headers = { 'Authorization': 'Bearer ' + ScriptApp.getOAuthToken() };
  if (opts.headers) for (var k in opts.headers) if (Object.prototype.hasOwnProperty.call(opts.headers, k)) headers[k] = opts.headers[k];
  var params = { method: method, headers: headers, muteHttpExceptions: true, followRedirects: false };
  if (opts.payload !== undefined) { params.payload = opts.payload; params.contentType = opts.contentType || 'application/json; charset=UTF-8'; }
  return UrlFetchApp.fetch(url, params);
}

function headerValue_(headers, name) {
  if (!headers) return '';
  var want = String(name).toLowerCase();
  for (var k in headers) {
    if (String(k).toLowerCase() === want) {
      var v = headers[k];
      return Array.isArray(v) ? String(v[0] || '') : String(v || '');
    }
  }
  return '';
}

function createResumableSession_(meta) {
  var url = 'https://www.googleapis.com/upload/drive/v3/files?uploadType=resumable&supportsAllDrives=true&fields=' +
    encodeURIComponent('id,name,size,mimeType,webViewLink');
  var res = driveApiFetch_('post', url, {
    headers: {
      'Origin': APP.PUBLIC_ORIGIN,
      'X-Upload-Content-Type': meta.mime,
      'X-Upload-Content-Length': String(meta.size)
    },
    payload: JSON.stringify({ name: meta.name, parents: [meta.folderId], appProperties: { wtupload: meta.uploadId } })
  });
  var code = res.getResponseCode();
  var loc = headerValue_(res.getAllHeaders(), 'Location');
  if (code !== 200 || !loc) {
    var detail = String(res.getContentText() || '').slice(0, 300);
    throw appError_('공유드라이브 업로드 세션을 만들지 못했습니다. (' + code + ') ' + detail, 'DRIVE_SESSION');
  }
  return loc;
}

function driveFileMeta_(fileId) {
  var url = 'https://www.googleapis.com/drive/v3/files/' + encodeURIComponent(fileId) +
    '?fields=' + encodeURIComponent('id,name,size,mimeType,parents,trashed,appProperties,webViewLink') + '&supportsAllDrives=true';
  var res = driveApiFetch_('get', url);
  var code = res.getResponseCode();
  if (code < 200 || code >= 300) throw appError_('드라이브에 올라간 파일 정보를 확인하지 못했습니다. (' + code + ')', 'DRIVE');
  try { return JSON.parse(res.getContentText()); } catch (e) { throw appError_('드라이브 응답을 해석하지 못했습니다.', 'DRIVE'); }
}

function driveViewUrl_(driveId) { return 'https://drive.google.com/file/d/' + encodeURIComponent(driveId) + '/view'; }

/** 첨부 메타(공개용). 10MB 초과(직접 업로드) 파일은 앱이 base64로 내려주지 않고 드라이브 링크로 연다. */
function publicAttachment_(f) {
  var size = Number(f.size || 0);
  var direct = size > APP.DIRECT_THRESHOLD_MB * 1024 * 1024;
  var o = { id: f.id, name: f.name, mime: f.mime, size: size, direct: direct };
  if (direct) o.driveUrl = driveViewUrl_(f.driveId);
  return o;
}

function messageOfTask_(taskId, messageId) {
  var msgs = readTable_('MESSAGES');
  for (var i = 0; i < msgs.length; i++) {
    if (String(msgs[i].id) === String(messageId) && String(msgs[i].taskId) === String(taskId)) return msgs[i];
  }
  return null;
}

/** 첨부는 메시지를 보낸 사람(지시자) 또는 관리자만 그 메시지에 붙일 수 있습니다.
 *  채팅방(taskId = roomId)은 업무 행이 없으므로 그 채팅방 메시지 발신자 본인(또는 관리자)이면서
 *  그 방의 멤버여야 한다('group' 전체 채팅방은 활성 멤버 누구나). */
function verifyUploadTarget_(me, taskId, messageId, excludeUploadId) {
  if (isRoomTaskId_(taskId)) {
    var room = requireGroupRoom_(me, taskId);
    if (String(room.id) === GROUP_ID && String(taskId) !== GROUP_ID) throw appError_('채팅방을 찾을 수 없습니다.', 'NOT_FOUND');
    if (String(room.id) !== GROUP_ID && !isMemberOfRoom_(me, room)) throw appError_('이 채팅방의 멤버만 파일을 올릴 수 있습니다.', 'FORBIDDEN');
    if (isY_(room.archived)) throw appError_('보관된 채팅방에는 파일을 첨부할 수 없습니다.', 'BAD_REQUEST');
    var rid = String(taskId);
    var gmsg = messageOfTask_(rid, messageId);
    if (!gmsg) throw appError_('첨부할 메시지를 찾을 수 없습니다.', 'NOT_FOUND');
    if (gmsg.kind === 'system') throw appError_('시스템 메시지에는 파일을 첨부할 수 없습니다.', 'BAD_REQUEST');
    if (String(gmsg.senderId) !== String(me.id) && !isAdmin_(me)) throw appError_('내가 보낸 메시지에만 파일을 첨부할 수 있습니다.', 'FORBIDDEN');
    messageAttachmentCapacity_(gmsg.id, 1, excludeUploadId);
    return { task: { id: rid, title: roomDisplayName_(room, me, memberNameMap_()), createdAt: gmsg.createdAt || nowIso_() }, message: gmsg, group: true };
  }
  var task = getTaskRow_(taskId);
  if (!task) throw appError_('업무를 찾을 수 없습니다.', 'NOT_FOUND');
  if (!canAccessTask_(me, task, targetsOf_(task.id))) throw appError_('이 업무에 접근할 권한이 없습니다.', 'FORBIDDEN');
  if (isY_(task.archived)) throw appError_('보관된 업무에는 파일을 첨부할 수 없습니다.', 'BAD_REQUEST');
  var msg = messageOfTask_(task.id, messageId);
  if (!msg) throw appError_('첨부할 메시지를 찾을 수 없습니다.', 'NOT_FOUND');
  if (String(msg.senderId) !== String(me.id) && !isAdmin_(me)) throw appError_('내가 보낸 메시지에만 파일을 첨부할 수 있습니다.', 'FORBIDDEN');
  messageAttachmentCapacity_(msg.id, 1, excludeUploadId);
  return { task: task, message: msg };
}

function messageAttachmentCapacity_(messageId, adding, excludeUploadId) {
  // 7일이 지난 pending 세션은 expired 로 정리한 뒤 정원을 센다(오래된 pending 이 정원을 영구히 차지하지 않게).
  try { expireStaleUploads_(); } catch (e) { /* ignore */ }
  var files = readTable_('FILES').filter(function (f) { return String(f.messageId) === String(messageId); }).length;
  var nowMs = Date.now();
  var pending = readTable_('UPLOADS').filter(function (u) {
    return String(u.messageId) === String(messageId) && isFreshPending_(u, nowMs) && String(u.id) !== String(excludeUploadId || '');
  }).length;
  if (files + pending + adding > APP.MAX_FILES_PER_MESSAGE) {
    throw appError_('한 번에 첨부할 수 있는 파일은 최대 ' + APP.MAX_FILES_PER_MESSAGE + '개입니다.', 'BAD_REQUEST');
  }
  return true;
}

function findUploadRow_(uploadId) {
  var rows = readTable_('UPLOADS');
  for (var i = 0; i < rows.length; i++) if (String(rows[i].id) === String(uploadId)) return rows[i];
  return null;
}

function findFileRowByDriveId_(driveId) {
  if (!driveId) return null;
  var rows = readTable_('FILES');
  for (var i = 0; i < rows.length; i++) if (String(rows[i].driveId) === String(driveId)) return rows[i];
  return null;
}

/** 소용량(10MB 이하) 파일 하나를 Apps Script 경유로 저장합니다. 요청당 파일 1개(JSON 50MB 한도 회피). */
function apiUploadSimple_(me, req) {
  requireWorkHoursFor_(me);
  var ctx = verifyUploadTarget_(me, req.taskId, req.messageId, '');
  var file = req.file || {};
  var name = safeFileName_(file.name || '첨부파일');
  var mime = cleanText_(file.mime || 'application/octet-stream', 100) || 'application/octet-stream';
  var b64 = String(file.data || '').replace(/^data:[^,]*,/, '');
  if (!b64) throw appError_('첨부파일 내용이 비어 있습니다: ' + name, 'BAD_REQUEST');
  var bytes = CRYPTO.b64Decode(b64);
  if (!bytes.length) throw appError_('첨부파일 내용이 비어 있습니다: ' + name, 'BAD_REQUEST');
  if (bytes.length > APP.SMALL_FILE_MB * 1024 * 1024) throw appError_(APP.SMALL_FILE_MB + 'MB를 넘는 파일은 공유드라이브 직접 업로드(upload.session)로 보내 주세요: ' + name, 'TOO_LARGE');
  var row = uploadAttachment_(ctx.task, ctx.message.id, me.id, { name: name, mime: mime, data: file.data });
  return { attachment: publicAttachment_(row) };
}

/** 대용량(10MB 초과 ~ 1GB) 파일 전용 Resumable Upload 세션을 만들어 돌려줍니다. */
function apiUploadSession_(me, req) {
  requireWorkHoursFor_(me);
  var ctx = verifyUploadTarget_(me, req.taskId, req.messageId, '');
  var task = ctx.task;
  var msg = ctx.message;
  var rawName = safeFileName_(req.name || '첨부파일');
  var mime = cleanText_(req.mime || 'application/octet-stream', 100) || 'application/octet-stream';
  var size = Number(req.size);
  if (!isFinite(size) || Math.floor(size) !== size || size <= 0) throw appError_('파일 크기가 올바르지 않습니다.', 'BAD_REQUEST');
  var maxBytes = APP.MAX_FILE_MB * 1024 * 1024;
  var threshold = APP.DIRECT_THRESHOLD_MB * 1024 * 1024;
  if (size > maxBytes) throw appError_('파일이 너무 큽니다(최대 ' + APP.MAX_FILE_MB + 'MB): ' + rawName, 'TOO_LARGE');
  if (size <= threshold) throw appError_(APP.DIRECT_THRESHOLD_MB + 'MB 이하 파일은 일반 업로드(upload.simple)로 보내 주세요.', 'BAD_REQUEST');
  var tf = ensureTaskFolder_(task);
  var finalName = uniqueNameInMessage_(tf.folder, rawName, msg.id);
  var uploadId = newId_('up', 6);
  var sessionUri = createResumableSession_({ name: finalName, mime: mime, size: size, folderId: tf.folder.getId(), uploadId: uploadId });
  appendRow_('UPLOADS', {
    id: uploadId, memberId: me.id, taskId: task.id, messageId: msg.id, name: finalName, mime: mime, size: size,
    folderId: tf.folder.getId(), drivePath: tf.path + '/' + finalName, sessionUri: sessionUri, status: UPLOAD.PENDING,
    fileId: '', createdAt: nowIso_(), completedAt: ''
  });
  return { uploadId: uploadId, uploadUrl: sessionUri, chunkSize: APP.DIRECT_CHUNK_SIZE, name: finalName, mime: mime, size: size, mode: 'direct' };
}

/** 브라우저가 드라이브에 직접 올린 파일을 확인(폴더·세션·크기)한 뒤 첨부 메타로 연결합니다. */
function apiUploadComplete_(me, req) {
  requireWorkHoursFor_(me);
  var uploadId = cleanText_(req.uploadId, 60);
  var up = findUploadRow_(uploadId);
  if (!up) throw appError_('업로드 세션을 찾을 수 없습니다.', 'NOT_FOUND');
  if (String(up.memberId) !== String(me.id)) throw appError_('이 업로드 세션을 마칠 권한이 없습니다.', 'FORBIDDEN');
  if (up.status === UPLOAD.DONE) {
    var prev = findFileRowByDriveId_(up.fileId);
    if (prev) return { attachment: publicAttachment_(prev), duplicate: true };
  }
  if (up.status === UPLOAD.PENDING && !isFreshPending_(up, Date.now())) {
    updateRow_('UPLOADS', up._row, { status: UPLOAD.EXPIRED });
    throw appError_('업로드 세션이 만료되었습니다(7일). 파일을 다시 올려 주세요.', 'SESSION_EXPIRED');
  }
  if (up.status !== UPLOAD.PENDING) throw appError_('이미 끝난 업로드 세션입니다.', 'BAD_REQUEST');
  var ctx = verifyUploadTarget_(me, up.taskId, up.messageId, up.id);
  var task = ctx.task;
  var fileId = cleanText_(req.fileId, 200);
  if (!/^[A-Za-z0-9_-]{10,}$/.test(fileId)) throw appError_('드라이브 파일 ID가 올바르지 않습니다.', 'BAD_REQUEST');
  // 이 업무 폴더가 지금도 「업무지시_자료」 아래(공유드라이브)에 있는지 다시 확인한다.
  var tf = ensureTaskFolder_(task);
  if (String(tf.folder.getId()) !== String(up.folderId)) throw appError_('업무 자료 폴더가 바뀌어 업로드를 연결할 수 없습니다. 다시 올려 주세요.', 'DRIVE');
  var meta = driveFileMeta_(fileId);
  var parents = Array.isArray(meta.parents) ? meta.parents : [];
  if (meta.trashed === true) throw appError_('업로드한 파일이 휴지통에 있어 연결할 수 없습니다.', 'DRIVE');
  if (parents.indexOf(String(up.folderId)) < 0) throw appError_('업로드한 파일이 업무지시_자료 폴더 안에 있지 않아 연결하지 않았습니다.', 'FORBIDDEN');
  var props = meta.appProperties || {};
  if (String(props.wtupload || '') !== String(up.id)) throw appError_('업로드 세션과 파일이 일치하지 않아 연결하지 않았습니다.', 'FORBIDDEN');
  var actualSize = Number(meta.size || 0);
  if (actualSize !== Number(up.size)) throw appError_('파일 크기가 달라 연결하지 않았습니다. (' + actualSize + ' / ' + up.size + ')', 'BAD_REQUEST');
  var row = {
    id: newId_('att', 5), taskId: up.taskId, messageId: up.messageId, name: up.name, mime: up.mime, size: actualSize,
    driveId: fileId, drivePath: up.drivePath, uploaderId: me.id, createdAt: nowIso_()
  };
  appendRow_('FILES', row);
  updateRow_('UPLOADS', up._row, { status: UPLOAD.DONE, fileId: fileId, completedAt: nowIso_() });
  return { attachment: publicAttachment_(row) };
}

/* =====================================================================
 * 9. API 액션
 * ===================================================================== */

function uniqueArr_(list) {
  var out = [], seen = {};
  (Array.isArray(list) ? list : []).forEach(function (v) {
    var s = String(v == null ? '' : v).trim();
    if (s && !seen[s]) { seen[s] = true; out.push(s); }
  });
  return out;
}

function validateAttachments_(list) {
  if (!Array.isArray(list)) return [];
  if (list.length > APP.MAX_FILES_PER_MESSAGE) throw appError_('한 번에 첨부할 수 있는 파일은 최대 ' + APP.MAX_FILES_PER_MESSAGE + '개입니다.', 'BAD_REQUEST');
  for (var i = 0; i < list.length; i++) {
    var f = list[i] || {};
    var b64 = String(f.data || '').replace(/^data:[^,]*,/, '');
    if (!b64) throw appError_('첨부파일 내용이 비어 있습니다.', 'BAD_REQUEST');
    var size = CRYPTO.b64Decode(b64).length;
    if (size > APP.SMALL_FILE_MB * 1024 * 1024) throw appError_('Apps Script 경유 첨부는 파일당 최대 ' + APP.SMALL_FILE_MB + 'MB입니다. 그보다 큰 파일은 공유드라이브 직접 업로드로 보내 주세요: ' + (f.name || '파일'), 'TOO_LARGE');
  }
  return list;
}

/** task.create·task.comment 에서 나중에 파일을 하나씩 올릴 때의 개수(attachmentCount)를 검사한다. */
function parseAttachmentCount_(value) {
  if (value === undefined || value === null || value === '') return 0;
  var n = Number(value);
  if (!isFinite(n) || n < 0) throw appError_('첨부 개수가 올바르지 않습니다.', 'BAD_REQUEST');
  n = Math.floor(n);
  if (n > APP.MAX_FILES_PER_MESSAGE) throw appError_('한 번에 첨부할 수 있는 파일은 최대 ' + APP.MAX_FILES_PER_MESSAGE + '개입니다.', 'BAD_REQUEST');
  return n;
}

function publicSettings_(me) {
  var keys = getVapidKeys_();
  var o = {
    appName: getSetting_('appName', APP.NAME),
    driveFolderName: getSetting_('driveFolderName', '업무지시_자료'),
    worshipWindows: getWorshipWindows_(),
    defaultNotify: defaultNotify_(),
    facilityFlexHours: String(getSetting_('facilityFlexHours', 'Y')).toUpperCase() === 'N' ? 'N' : 'Y',
    groupNotify: String(getSetting_('groupNotify', 'Y')).toUpperCase() === 'N' ? 'N' : 'Y',
    adminHelperUrl: adminHelperUrl_(),
    nasPortalUrl: nasPortalUrlSetting_(),
    nasSmbHint: nasSmbHintSetting_(),
    nasDefaultPcPath: nasDefaultPcPathSetting_(),
    nasDefaultMobileFtpUrl: nasDefaultMobileFtpUrlSetting_(),
    vapidPublicKey: keys ? CRYPTO.b64UrlEncode(vapidPublicBytes_(keys)) : '',
    pushConfigured: pushConfigured_(),
    pushRelay: !!getProp_('WT_PUSH_RELAY_URL'),
    maxFileMB: APP.MAX_FILE_MB,
    maxFiles: APP.MAX_FILES_PER_MESSAGE,
    directThresholdMB: APP.DIRECT_THRESHOLD_MB,
    chunkSizeBytes: APP.DIRECT_CHUNK_SIZE,
    publicUrl: APP.PUBLIC_URL,
    workHoursLabel: workHoursLabel_()
  };
  // 캘린더 ID 는 관리자 설정 화면에서만 보이게 한다(비밀값은 아니지만 굳이 전원에게 내려줄 필요 없음).
  if (me && isAdmin_(me)) { o.calendarId = calendarIdSetting_(); o.calendarDefaultId = DEFAULT_CALENDAR_ID; o.adminHelperDefaultUrl = DEFAULT_ADMIN_HELPER_URL; }
  return o;
}

function apiSync_(me, req) {
  var nowDate = new Date();
  var dataVersion = getDataVersion_();
  // 일반 교역자는 업무 시간 밖에 업무·알림 데이터 없이 안내 메타만 받는다 (관리자는 항상 통과).
  var whInfo = outsideWorkHoursInfo_(me, nowDate);
  if (whInfo) {
    var blockedMe = publicMember_(me, false);
    blockedMe.notify = parseNotify_(me);
    blockedMe.isLeader = isLeader_(me);
    blockedMe.canCreate = isLeader_(me);
    var mySubs = readTable_('SUBS').filter(function (s) { return String(s.memberId) === String(me.id) && isY_(s.active); });
    blockedMe.hasPush = mySubs.length > 0;
    var myNasBlocked = resolveMyNas_(me);
    blockedMe.myNas = myNasBlocked;
    return {
      app: APP.CODE, version: APP.VERSION, serverTime: toIsoKst_(nowDate), me: blockedMe, myNas: myNasBlocked, members: [],
      settings: publicSettings_(me), tasks: [], notifications: [], unreadNotif: 0, group: null, rooms: null,
      outsideWorkHours: true, workHoursLabel: whInfo.workHoursLabel, nextOpenAt: whInfo.nextOpenAt,
      // 차단 중에는 실제 업무 데이터를 주지 않았으니 'blocked:' 표식을 돌려준다 → 업무 시간이 열린 첫 sync 는
      // since 가 실제 버전과 달라 경량(unchanged)을 건너뛰고 항상 전체를 받는다.
      dataVersion: 'blocked:' + dataVersion
    };
  }
  var nowInWork = isWithinWorkHours_(nowDate);
  var nextOpenIso = '';
  if (!nowInWork) { var nx0 = nextWorkHourStart_(nowDate); nextOpenIso = nx0 ? toIsoKst_(nx0) : ''; }
  // 경량 sync: 프런트가 가진 버전과 지금 데이터 버전이 같으면 시트를 읽지 않고 unchanged 만 돌려준다.
  //  (업무 시간·관리자 배지에 필요한 시간 정보는 함께 담아 준다)
  var since = String(req.since === undefined || req.since === null ? '' : req.since).trim();
  if (since && since === dataVersion) {
    return {
      app: APP.CODE, version: APP.VERSION, serverTime: toIsoKst_(nowDate), unchanged: true, dataVersion: dataVersion,
      outsideWorkHours: !nowInWork, workHoursLabel: workHoursLabel_(), nextOpenAt: nextOpenIso
    };
  }
  var members = readTable_('MEMBERS');
  var admin = isAdmin_(me);
  var memberList = members.filter(function (m) { return admin ? true : isActive_(m); }).map(function (m) { return publicMember_(m, admin); });
  var ctx = buildTaskContext_(me);
  var includeArchived = admin || !!req.includeArchived;
  var summaries = [];
  ctx.tasks.forEach(function (task) {
    var ts = ctx.targetsByTask[task.id] || [];
    var isAuthor = String(task.createdBy) === String(me.id);
    var isT = ts.some(function (t) { return String(t.memberId) === String(me.id); });
    if (!admin && !isAuthor && !isT) return;
    if (isY_(task.archived) && !includeArchived) return;
    summaries.push(buildTaskSummary_(me, task, ctx));
  });
  var orderMap = {};
  ctx.tasks.forEach(function (t, idx) { orderMap[t.id] = idx; });
  summaries.sort(function (a, b) {
    var c = String(b.updatedAt).localeCompare(String(a.updatedAt));
    if (c) return c;
    return (orderMap[b.id] || 0) - (orderMap[a.id] || 0);
  });
  var myNotifs = readTable_('NOTIFS').filter(function (n) { return String(n.memberId) === String(me.id); })
    .sort(function (a, b) { return String(b.createdAt).localeCompare(String(a.createdAt)); })
    .slice(0, 40)
    .map(function (n) {
      return { id: n.id, type: n.type, taskId: n.taskId, title: n.title, body: n.body, createdAt: n.createdAt, deliverAfter: n.deliverAfter, status: n.status, channel: n.channel, sentAt: n.sentAt, readAt: n.readAt };
    });
  var unreadNotif = 0;
  readTable_('NOTIFS').forEach(function (n) { if (String(n.memberId) === String(me.id) && !n.readAt) unreadNotif++; });
  var subs = readTable_('SUBS').filter(function (s) { return String(s.memberId) === String(me.id) && isY_(s.active); });
  var meOut = publicMember_(me, false);
  meOut.notify = parseNotify_(me);
  meOut.hasPush = subs.length > 0;
  meOut.isLeader = isLeader_(me);
  meOut.canCreate = isLeader_(me);
  var myNasOut = resolveMyNas_(me);
  meOut.myNas = myNasOut;
  var groupOut = buildGroupSummary_(me, ctx);
  var roomsOut = listRoomsFor_(me, false, ctx);
  // 마지막 접속 시각 (30분 이상 지난 경우에만 기록) — CacheService 로 먼저 확인해 4초 폴링마다 시트에 쓰지 않는다
  try {
    var accessKey = 'WT_ACCESS_' + me.id;
    var cachedAccess = 0;
    try { cachedAccess = Number(CacheService.getScriptCache().get(accessKey) || 0); } catch (eCache) { cachedAccess = 0; }
    var last = parseIso_(me.lastAccessAt);
    var refMs = cachedAccess || (last ? last.getTime() : 0);
    if (!refMs || Date.now() - refMs > 30 * 60 * 1000) {
      updateRow_('MEMBERS', me._row, { lastAccessAt: nowIso_() });
      try { CacheService.getScriptCache().put(accessKey, String(Date.now()), 21600); } catch (eCache2) { /* ignore */ }
    }
  } catch (e) { /* 기록 실패는 무시 */ }
  var nowInWorkEnd = isWithinWorkHours_(nowDate);
  var nextOpenIsoEnd = '';
  if (!nowInWorkEnd) { var nx = nextWorkHourStart_(nowDate); nextOpenIsoEnd = nx ? toIsoKst_(nx) : ''; }
  return {
    app: APP.CODE, version: APP.VERSION, serverTime: nowIso_(), me: meOut, myNas: myNasOut, members: memberList,
    settings: publicSettings_(me), tasks: summaries, notifications: myNotifs, unreadNotif: unreadNotif, group: groupOut, rooms: roomsOut,
    outsideWorkHours: !nowInWorkEnd, workHoursLabel: workHoursLabel_(), nextOpenAt: nextOpenIsoEnd, dataVersion: dataVersion
  };
}

/** 업무 상세 응답(task.get 과 같은 모양)을 시트를 다시 읽지 않고 조립한다. */
function buildTaskDetailFromParts_(me, task, targets, msgs, files, memberMap, maxSeqOverride) {
  memberMap = memberMap || memberNameMap_();
  var sorted = msgs.slice().sort(sortNumberSeq_);
  var maxSeq = (maxSeqOverride !== undefined && maxSeqOverride !== null) ? Number(maxSeqOverride) : (sorted.length ? Number(sorted[sorted.length - 1].seq) : 0);
  var filesByMsg = {};
  (files || []).forEach(function (f) { (filesByMsg[f.messageId] = filesByMsg[f.messageId] || []).push(f); });
  var outMsgs = sorted.map(function (m) {
    return {
      id: m.id, seq: Number(m.seq), senderId: m.senderId, senderName: m.kind === 'system' ? '' : nameOf_(memberMap, m.senderId),
      kind: m.kind, body: m.body, createdAt: m.createdAt,
      attachments: (filesByMsg[m.id] || []).map(publicAttachment_)
    };
  });
  var meTarget = null;
  var targetList = targets.map(function (t) {
    if (String(t.memberId) === String(me.id)) meTarget = t;
    var tm = memberMap[t.memberId] || {};
    var tg = memberGroup_(tm);
    return { id: t.id, memberId: t.memberId, name: nameOf_(memberMap, t.memberId), role: tm.role || '', group: tg, groupLabel: groupLabel_(tg), status: t.status, assignedAt: t.assignedAt, readAt: t.readAt || '', startedAt: t.startedAt || '', doneAt: t.doneAt || '' };
  });
  var author = memberMap[task.createdBy];
  var category = taskCategory_(task);
  return {
    task: { id: task.id, title: task.title, content: task.content, createdBy: task.createdBy, createdByName: author ? author.name : '', category: category, categoryLabel: groupLabel_(category), createdAt: task.createdAt, updatedAt: task.updatedAt, dueDate: normDate_(task.dueDate), archived: isY_(task.archived), originMessageId: task.originMessageId || '', originRoomId: task.originMessageId ? (task._originRoomId !== undefined ? task._originRoomId : originRoomIdOf_(task.originMessageId)) : '', lastSeq: maxSeq },
    targets: targetList, messages: outMsgs,
    me: { id: me.id, isAdmin: isAdmin_(me), isAuthor: String(task.createdBy) === String(me.id), isTarget: !!meTarget, myStatus: meTarget ? meTarget.status : '', myReadAt: meTarget ? (meTarget.readAt || '') : '' },
    addedSystem: false, serverTime: nowIso_()
  };
}

/** 업무 목록 요약(sync 목록과 같은 모양)을 새 업무 데이터로 바로 조립한다. */
function buildTaskSummaryFromParts_(me, task, targets, msgs, files, memberMap) {
  var fileMsgIds = {};
  (files || []).forEach(function (f) { if (f.messageId) fileMsgIds[f.messageId] = true; });
  var ctx = { memberMap: memberMap || memberNameMap_(), targetsByTask: {}, msgsByTask: {}, readByMe: {}, fileMsgIds: fileMsgIds };
  ctx.targetsByTask[task.id] = targets;
  ctx.msgsByTask[task.id] = msgs;
  return buildTaskSummary_(me, task, ctx);
}

function apiTaskCreate_(me, req) {
  requireWorkHoursFor_(me);
  if (!isLeader_(me)) throw appError_('업무 지시 작성·배정은 교역자 이상만 할 수 있습니다.', 'FORBIDDEN');
  var clientMsgId = cleanText_(req.clientMsgId, 64);
  if (clientMsgId) {
    var dup = findClientMessage_(clientMsgId, me.id, null);
    if (dup && dup.kind === 'instruction' && String(dup.taskId) !== GROUP_ID) {
      var dupTask = getTaskRow_(dup.taskId);
      if (dupTask) return buildTaskCreateResponse_(me, dupTask, dup.id, { duplicate: true, clientMsgId: clientMsgId });
    }
  }
  var title = cleanText_(req.title, APP.MAX_TITLE);
  var content = cleanText_(req.content, APP.MAX_BODY);
  var attachments = Array.isArray(req.attachments) ? req.attachments : [];
  if (attachments.length > APP.MAX_FILES_PER_MESSAGE) throw appError_('한 번에 첨부할 수 있는 파일은 최대 ' + APP.MAX_FILES_PER_MESSAGE + '개입니다.', 'BAD_REQUEST');
  var attachmentCount = parseAttachmentCount_(req.attachmentCount);
  if (attachments.length + attachmentCount > APP.MAX_FILES_PER_MESSAGE) throw appError_('한 번에 첨부할 수 있는 파일은 최대 ' + APP.MAX_FILES_PER_MESSAGE + '개입니다.', 'BAD_REQUEST');
  if (!title) throw appError_('업무 제목을 입력하세요.', 'BAD_REQUEST');
  if (!content && !attachments.length && !attachmentCount) throw appError_('지시 내용을 입력하세요.', 'BAD_REQUEST');
  validateAttachments_(attachments);
  var targetIds = uniqueArr_(req.targetIds);
  if (!targetIds.length) throw appError_('업무를 받을 교역자·직원을 한 명 이상 선택하세요.', 'BAD_REQUEST');
  var memberMap = memberNameMap_();
  targetIds.forEach(function (id) {
    if (!memberMap[id] || !isActive_(memberMap[id])) throw appError_('대상자에 비활성 교역자·직원이 포함되어 있습니다.', 'BAD_REQUEST');
  });
  // 업무 분류: 요청 값이 올바르면 그대로, 없거나 알 수 없으면 대상자 직군에서 정한다(한 직군 → 그 직군, 섞이면 공통).
  var category = parseGroupCode_(req.category);
  if (TASK_CATEGORIES.indexOf(category) < 0) category = deriveCategoryFromTargets_(targetIds);
  var dueDate = cleanText_(req.dueDate, 10);
  if (dueDate && !/^\d{4}-\d{2}-\d{2}$/.test(dueDate)) dueDate = '';
  var now = new Date();
  var nowIso = toIsoKst_(now);
  var info = kstInfo_(now);
  var stamp = 't' + info.y + pad2_(info.mo) + pad2_(info.d) + '-' + randomHex_(2);
  var stampRow = taskIdTakenAndNextRow_(stamp);
  while (stampRow.taken) { stamp = 't' + info.y + pad2_(info.mo) + pad2_(info.d) + '-' + randomHex_(2); stampRow = taskIdTakenAndNextRow_(stamp); }
  var task = { id: stamp, title: title, content: content, createdBy: me.id, createdAt: nowIso, updatedAt: nowIso, dueDate: dueDate, archived: 'N', archivedAt: '', category: category, originMessageId: '' };
  // 시트 쓰기는 시트마다 한 번의 setValues 로 묶는다(개별 appendRow 반복 제거 → 지시 보내기 속도 개선)
  // v1.7.9: ID 확인(taskIdTakenAndNextRow_)이 읽은 다음 빈 행에 바로 쓴다 — appendRows_ 의 getLastRow 재호출 제거(동작 동일)
  writeRowsAt_('TASKS', stampRow.nextRow, [task]);
  task._row = stampRow.nextRow;
  var targetRows = targetIds.map(function (tid) {
    return { id: newId_('a', 5), taskId: task.id, memberId: tid, status: STATUS.UNREAD, assignedAt: nowIso, readAt: '', startedAt: '', doneAt: '' };
  });
  appendRows_('TARGETS', targetRows);
  var msgId = newId_('m', 5);
  var msgRow = { id: msgId, taskId: task.id, seq: 1, senderId: me.id, kind: 'instruction', body: content, createdAt: nowIso, clientMsgId: clientMsgId };
  appendRows_('MESSAGES', [msgRow]);
  var uploaded = [];
  for (var i = 0; i < attachments.length; i++) uploaded.push(uploadAttachment_(task, msgId, me.id, attachments[i]));
  notifyMembers_(targetIds, { type: 'task', taskId: task.id, title: '📌 새 업무: ' + title, body: me.name + ' 님이 업무를 지시했습니다.', actorId: me.id });
  // 방금 만든 데이터로 목록 요약과 대화방 상세를 그대로 돌려준다 → 프런트가 task.get·전체 sync 를 다시 부르지 않아도 된다.
  return {
    taskId: task.id, messageId: msgId, attachments: uploaded.length, attachmentPending: attachmentCount,
    category: category, categoryLabel: groupLabel_(category), clientMsgId: clientMsgId,
    originMessageId: '',
    task: buildTaskSummaryFromParts_(me, task, targetRows, [msgRow], uploaded, memberMap),
    detail: buildTaskDetailFromParts_(me, task, targetRows, [msgRow], uploaded, memberMap)
  };
}

/** task.create/task.assign 멱등 응답용 — 이미 만든 업무를 task.create 응답 모양으로 다시 돌려준다. */
function buildTaskCreateResponse_(me, task, firstMessageId, extra) {
  extra = extra || {};
  var targets = targetsOf_(task.id);
  var msgs = messagesOf_(task.id);
  var files = filesOfTask_(task.id);
  var memberMap = memberNameMap_();
  var msgId = firstMessageId || (msgs.length ? msgs[0].id : '');
  var out = {
    taskId: task.id, messageId: msgId, attachments: files.length, attachmentPending: 0,
    category: taskCategory_(task), categoryLabel: groupLabel_(taskCategory_(task)),
    originMessageId: task.originMessageId || '',
    task: buildTaskSummaryFromParts_(me, task, targets, msgs, files, memberMap),
    detail: buildTaskDetailFromParts_(me, task, targets, msgs, files, memberMap)
  };
  if (extra.duplicate) out.duplicate = true;
  if (extra.clientMsgId !== undefined) out.clientMsgId = extra.clientMsgId;
  return out;
}

/** 원본 메시지 id 로 그 메시지가 속한 채팅방 id 를 찾는다(업무 스키마 변경 없이 원본 방 링크용). */
function originRoomIdOf_(originMessageId) {
  var id = String(originMessageId || '');
  if (!id) return '';
  var rows = readTable_('MESSAGES');
  for (var i = 0; i < rows.length; i++) if (String(rows[i].id) === id) return String(rows[i].taskId || '');
  return '';
}

/** clientMsgId 멱등 조회 — 같은 발신자가 같은 clientMsgId 로 보낸 메시지가 있으면 그 행. */
function findClientMessageInRows_(rows, clientMsgId, senderId, taskId) {
  var cid = String(clientMsgId == null ? '' : clientMsgId).trim();
  if (!cid) return null;
  for (var i = 0; i < (rows || []).length; i++) {
    var m = rows[i];
    if (String(m.clientMsgId || '') !== cid) continue;
    if (String(m.senderId) !== String(senderId)) continue;
    if (taskId !== null && taskId !== undefined && String(m.taskId) !== String(taskId)) continue;
    return m;
  }
  return null;
}
function findClientMessage_(clientMsgId, senderId, taskId) {
  var cid = String(clientMsgId == null ? '' : clientMsgId).trim();
  if (!cid) return null;
  return findClientMessageInRows_(readTable_('MESSAGES'), cid, senderId, taskId);
}

function apiTaskGet_(me, req) {
  requireWorkHoursFor_(me);
  if (isRoomTaskId_(req.taskId)) throw appError_('채팅방은 group.get 으로 불러옵니다.', 'BAD_REQUEST');
  var task = getTaskRow_(req.taskId);
  if (!task) throw appError_('업무를 찾을 수 없습니다.', 'NOT_FOUND');
  var targets = targetsOf_(task.id);
  if (!canAccessTask_(me, task, targets)) throw appError_('이 업무에 접근할 권한이 없습니다.', 'FORBIDDEN');
  var nowIso = nowIso_();
  var msgs = messagesOf_(task.id);
  var maxSeq = msgs.length ? Number(msgs[msgs.length - 1].seq) : 0;
  var meTarget = null;
  for (var i = 0; i < targets.length; i++) if (String(targets[i].memberId) === String(me.id)) meTarget = targets[i];
  var addedSystem = false;
  if (meTarget && meTarget.status === STATUS.UNREAD && req.markRead !== false) {
    updateRow_('TARGETS', meTarget._row, { status: STATUS.READ, readAt: nowIso });
    meTarget = { _row: meTarget._row, id: meTarget.id, taskId: meTarget.taskId, memberId: meTarget.memberId, status: STATUS.READ, assignedAt: meTarget.assignedAt, readAt: nowIso, startedAt: meTarget.startedAt || '', doneAt: meTarget.doneAt || '' };
    maxSeq = maxSeq + 1;
    var sysMsg = { id: newId_('m', 5), taskId: task.id, seq: maxSeq, senderId: '', kind: 'system', body: me.name + ' 님이 업무를 확인했습니다.', createdAt: nowIso };
    appendRow_('MESSAGES', sysMsg);
    msgs.push(sysMsg);
    updateRow_('TASKS', task._row, { updatedAt: nowIso });
    task.updatedAt = nowIso;
    addedSystem = true;
    targets = targetsOf_(task.id);
  }
  if (maxSeq > 0) setReadSeq_(task.id, me.id, maxSeq);
  var afterSeq = (req.afterSeq === undefined || req.afterSeq === null || req.afterSeq === '') ? null : Number(req.afterSeq);
  var filtered = afterSeq === null ? msgs : msgs.filter(function (m) { return Number(m.seq) > afterSeq; });
  var files = filesOfTask_(task.id);
  var memberMap = memberNameMap_();
  var detail = buildTaskDetailFromParts_(me, task, targets, filtered, files, memberMap, maxSeq);
  detail.addedSystem = addedSystem;
  detail.serverTime = nowIso_();
  return detail;
}

function apiTaskComment_(me, req) {
  requireWorkHoursFor_(me);
  if (isRoomTaskId_(req.taskId)) throw appError_('채팅방은 group.post 로 보냅니다.', 'BAD_REQUEST');
  var task = getTaskRow_(req.taskId);
  if (!task) throw appError_('업무를 찾을 수 없습니다.', 'NOT_FOUND');
  var targets = targetsOf_(task.id);
  if (!canAccessTask_(me, task, targets)) throw appError_('이 업무에 접근할 권한이 없습니다.', 'FORBIDDEN');
  if (isY_(task.archived)) throw appError_('보관된 업무에는 메시지를 보낼 수 없습니다.', 'BAD_REQUEST');
  var clientMsgId = cleanText_(req.clientMsgId, 64);
  if (clientMsgId) {
    var dup = findClientMessage_(clientMsgId, me.id, task.id);
    if (dup) return buildCommentResponse_(me, task.id, dup, { duplicate: true, clientMsgId: clientMsgId });
  }
  var body = cleanText_(req.body, APP.MAX_BODY);
  var attachments = Array.isArray(req.attachments) ? req.attachments : [];
  if (attachments.length > APP.MAX_FILES_PER_MESSAGE) throw appError_('한 번에 첨부할 수 있는 파일은 최대 ' + APP.MAX_FILES_PER_MESSAGE + '개입니다.', 'BAD_REQUEST');
  var attachmentCount = parseAttachmentCount_(req.attachmentCount);
  if (attachments.length + attachmentCount > APP.MAX_FILES_PER_MESSAGE) throw appError_('한 번에 첨부할 수 있는 파일은 최대 ' + APP.MAX_FILES_PER_MESSAGE + '개입니다.', 'BAD_REQUEST');
  if (!body && !attachments.length && !attachmentCount) throw appError_('메시지 내용을 입력하세요.', 'BAD_REQUEST');
  validateAttachments_(attachments);
  var msgs = messagesOf_(task.id);
  var seq = msgs.length ? Number(msgs[msgs.length - 1].seq) + 1 : 1;
  var nowIso = nowIso_();
  var msgId = newId_('m', 5);
  appendRow_('MESSAGES', { id: msgId, taskId: task.id, seq: seq, senderId: me.id, kind: 'comment', body: body, createdAt: nowIso, clientMsgId: clientMsgId });
  var uploaded = [];
  for (var i = 0; i < attachments.length; i++) uploaded.push(uploadAttachment_(task, msgId, me.id, attachments[i]));
  updateRow_('TASKS', task._row, { updatedAt: nowIso });
  setReadSeq_(task.id, me.id, seq);
  var recipients = [];
  if (String(task.createdBy) !== String(me.id)) recipients.push(task.createdBy);
  targets.forEach(function (t) { if (String(t.memberId) !== String(me.id)) recipients.push(t.memberId); });
  var preview = body ? (body.length > 60 ? body.slice(0, 60) + '…' : body) : '📎 ' + (uploaded[0] ? uploaded[0].name : '파일');
  notifyMembers_(recipients, { type: 'comment', taskId: task.id, title: me.name + ' · ' + task.title, body: preview, actorId: me.id });
  return {
    seq: seq, messageId: msgId, attachmentPending: attachmentCount, clientMsgId: clientMsgId,
    message: {
      id: msgId, seq: seq, senderId: me.id, senderName: me.name, kind: 'comment', body: body, createdAt: nowIso,
      attachments: uploaded.map(publicAttachment_)
    }
  };
}

/** 클라이언트 멱등 응답 — 이미 저장된 댓글을 task.comment 응답 모양으로 다시 돌려준다. */
function buildCommentResponse_(me, taskId, msgRow, extra) {
  extra = extra || {};
  var files = filesOfTask_(taskId).filter(function (f) { return String(f.messageId) === String(msgRow.id); });
  var memberMap = memberNameMap_();
  var out = {
    seq: Number(msgRow.seq), messageId: msgRow.id, attachmentPending: 0,
    clientMsgId: extra.clientMsgId !== undefined ? extra.clientMsgId : (msgRow.clientMsgId || ''),
    message: {
      id: msgRow.id, seq: Number(msgRow.seq), senderId: msgRow.senderId, senderName: nameOf_(memberMap, msgRow.senderId), kind: msgRow.kind,
      body: msgRow.body, createdAt: msgRow.createdAt, attachments: files.map(publicAttachment_)
    }
  };
  if (extra.duplicate) out.duplicate = true;
  return out;
}

function apiTaskStatus_(me, req) {
  requireWorkHoursFor_(me);
  if (isRoomTaskId_(req.taskId)) throw appError_('채팅방은 업무 상태가 없습니다.', 'BAD_REQUEST');
  var task = getTaskRow_(req.taskId);
  if (!task) throw appError_('업무를 찾을 수 없습니다.', 'NOT_FOUND');
  var targets = targetsOf_(task.id);
  if (!canAccessTask_(me, task, targets)) throw appError_('이 업무에 접근할 권한이 없습니다.', 'FORBIDDEN');
  if (isY_(task.archived)) throw appError_('보관된 업무입니다.', 'BAD_REQUEST');
  var status = String(req.status || '');
  if ([STATUS.READ, STATUS.DOING, STATUS.DONE].indexOf(status) < 0) throw appError_('상태 값이 올바르지 않습니다.', 'BAD_REQUEST');
  var memberId = req.memberId ? String(req.memberId) : String(me.id);
  var target = null;
  for (var i = 0; i < targets.length; i++) if (String(targets[i].memberId) === memberId) target = targets[i];
  if (!target) throw appError_('이 업무의 대상자가 아닙니다.', 'BAD_REQUEST');
  var self = memberId === String(me.id);
  var isAuthor = String(task.createdBy) === String(me.id);
  if (!self && !isAuthor && !isAdmin_(me)) throw appError_('다른 교역자·직원의 상태는 지시자나 관리자만 바꿀 수 있습니다.', 'FORBIDDEN');
  var from = target.status;
  if (from === status) return { unchanged: true, status: status };
  var nowIso = nowIso_();
  var patch = { status: status };
  if (!target.readAt) patch.readAt = nowIso;
  if (status === STATUS.DOING && !target.startedAt) patch.startedAt = nowIso;
  if (status === STATUS.DONE) patch.doneAt = nowIso; else patch.doneAt = '';
  updateRow_('TARGETS', target._row, patch);
  var memberMap = memberNameMap_();
  var targetName = nameOf_(memberMap, memberId);
  var statusText = status === STATUS.DONE ? '업무를 완료했습니다.' : (status === STATUS.DOING ? '업무를 진행 중으로 바꿨습니다.' : (status === STATUS.READ ? '업무를 확인 상태로 되돌렸습니다.' : '상태를 바꿨습니다.'));
  var sysBody = self ? (targetName + ' 님이 ' + statusText) : (me.name + ' 님이 ' + targetName + ' 님의 상태를 ‘' + status + '’(으)로 변경했습니다.');
  var msgs = messagesOf_(task.id);
  var seq = msgs.length ? Number(msgs[msgs.length - 1].seq) + 1 : 1;
  appendRow_('MESSAGES', { id: newId_('m', 5), taskId: task.id, seq: seq, senderId: '', kind: 'system', body: sysBody, createdAt: nowIso });
  updateRow_('TASKS', task._row, { updatedAt: nowIso });
  setReadSeq_(task.id, me.id, seq);
  var recipients = [];
  if (self) {
    if (String(task.createdBy) !== String(me.id)) recipients.push(task.createdBy);
    targets.forEach(function (t) { if (String(t.memberId) !== String(me.id)) recipients.push(t.memberId); });
  } else {
    recipients.push(memberId);
  }
  var nTitle = status === STATUS.DONE ? ('✅ 업무 완료: ' + task.title) : (status === STATUS.DOING ? ('🔄 진행 중: ' + task.title) : ('👀 상태 변경: ' + task.title));
  notifyMembers_(recipients, { type: 'status', taskId: task.id, title: nTitle, body: sysBody, actorId: me.id });
  return { status: status, target: { memberId: memberId, status: status, readAt: patch.readAt || target.readAt || '', startedAt: patch.startedAt || target.startedAt || '', doneAt: patch.doneAt || '' }, seq: seq, systemMessage: { id: '', seq: seq, senderId: '', senderName: '', kind: 'system', body: sysBody, createdAt: nowIso } };
}

function apiTaskNudge_(me, req) {
  requireWorkHoursFor_(me);
  if (isRoomTaskId_(req.taskId)) throw appError_('채팅방은 재알림 대상이 아닙니다.', 'BAD_REQUEST');
  var task = getTaskRow_(req.taskId);
  if (!task) throw appError_('업무를 찾을 수 없습니다.', 'NOT_FOUND');
  if (String(task.createdBy) !== String(me.id) && !isAdmin_(me)) throw appError_('지시자나 관리자만 다시 알릴 수 있습니다.', 'FORBIDDEN');
  var targets = targetsOf_(task.id);
  var recipients = [];
  if (req.memberId) {
    var found = null;
    targets.forEach(function (t) { if (String(t.memberId) === String(req.memberId)) found = t; });
    if (!found) throw appError_('대상자가 아닙니다.', 'BAD_REQUEST');
    recipients.push(found.memberId);
  } else {
    targets.forEach(function (t) { if (t.status === STATUS.UNREAD) recipients.push(t.memberId); });
  }
  if (!recipients.length) return { count: 0 };
  notifyMembers_(recipients, { type: 'nudge', taskId: task.id, title: '⏰ 업무 확인 알림: ' + task.title, body: '아직 확인하지 않은 업무가 있습니다. 눌러서 확인해 주세요.', actorId: me.id });
  return { count: recipients.length };
}

function apiTaskArchive_(me, req) {
  requireWorkHoursFor_(me);
  if (isRoomTaskId_(req.taskId)) throw appError_('채팅방은 업무로 보관할 수 없습니다.', 'BAD_REQUEST');
  var task = getTaskRow_(req.taskId);
  if (!task) throw appError_('업무를 찾을 수 없습니다.', 'NOT_FOUND');
  if (String(task.createdBy) !== String(me.id) && !isAdmin_(me)) throw appError_('지시자나 관리자만 보관할 수 있습니다.', 'FORBIDDEN');
  var archived = (req.archived === false || req.archived === 'N' || req.archived === 'false' || req.archived === 0) ? 'N' : 'Y';
  updateRow_('TASKS', task._row, { archived: archived, archivedAt: archived === 'Y' ? nowIso_() : '' });
  return { archived: archived === 'Y' };
}

function apiTaskDelete_(me, req) {
  requireWorkHoursFor_(me);
  if (isRoomTaskId_(req.taskId)) throw appError_('채팅방은 업무로 삭제할 수 없습니다.', 'BAD_REQUEST');
  var task = getTaskRow_(req.taskId);
  if (!task) throw appError_('업무를 찾을 수 없습니다.', 'NOT_FOUND');
  if (String(task.createdBy) !== String(me.id) && !isAdmin_(me)) throw appError_('지시자나 관리자만 삭제할 수 있습니다.', 'FORBIDDEN');
  var files = filesOfTask_(task.id);
  files.forEach(function (f) {
    try { DriveApp.getFileById(f.driveId).setTrashed(true); } catch (e) { /* 이미 지워졌을 수 있음 */ }
  });
  var tid = String(task.id);
  deleteRowsWhere_('FILES', function (r) { return String(r.taskId) === tid; });
  deleteRowsWhere_('MESSAGES', function (r) { return String(r.taskId) === tid; });
  deleteRowsWhere_('TARGETS', function (r) { return String(r.taskId) === tid; });
  deleteRowsWhere_('READS', function (r) { return String(r.taskId) === tid; });
  deleteRowsWhere_('NOTIFS', function (r) { return String(r.taskId) === tid; });
  deleteRowsWhere_('UPLOADS', function (r) { return String(r.taskId) === tid; });
  deleteRowsWhere_('TASKS', function (r) { return String(r.id) === tid; });
  return { deleted: true };
}

function parseMemberGroupInput_(value) {
  var raw = String(value == null ? '' : value).trim();
  if (!raw) return GROUPS.PASTOR; // 직군을 보내지 않으면 교역자(기존 호환)
  var g = parseGroupCode_(raw);
  if (MEMBER_GROUPS.indexOf(g) < 0) throw appError_('직군은 교역자·사무직원·관리직원 중에서 선택하세요.', 'BAD_REQUEST');
  return g;
}

function apiMemberAdd_(me, req) {
  requireAdmin_(me);
  var name = cleanText_(req.name, 20);
  var role = cleanText_(req.role, 20);
  if (!name) throw appError_('이름을 입력하세요.', 'BAD_REQUEST');
  var group = parseMemberGroupInput_(req.group);
  var flexRaw = normalizeFlexHoursRaw_(req.flexHours);
  var nowIso = nowIso_();
  var id;
  do { id = newId_('u', 4); } while (getMemberById_(id));
  var member = { id: id, token: newToken_(), name: name, role: role, isAdmin: isY_(req.isAdmin) ? 'Y' : 'N', active: 'Y', createdAt: nowIso, lastAccessAt: '', notifyJson: '', group: group, flexHours: flexRaw };
  appendRow_('MEMBERS', member);
  return { member: publicMember_(member, true) };
}

function countActiveAdmins_(members, excludeId) {
  var n = 0;
  members.forEach(function (m) { if (isAdmin_(m) && isActive_(m) && String(m.id) !== String(excludeId)) n++; });
  return n;
}

function apiMemberUpdate_(me, req) {
  requireAdmin_(me);
  var target = getMemberById_(req.memberId);
  if (!target) throw appError_('교역자·직원을 찾을 수 없습니다.', 'NOT_FOUND');
  var patch = {};
  if (req.name !== undefined) { var name = cleanText_(req.name, 20); if (!name) throw appError_('이름을 입력하세요.', 'BAD_REQUEST'); patch.name = name; }
  if (req.role !== undefined) patch.role = cleanText_(req.role, 20);
  if (req.group !== undefined) {
    var rawGroup = String(req.group == null ? '' : req.group).trim();
    if (!rawGroup) throw appError_('직군은 교역자·사무직원·관리직원 중에서 선택하세요.', 'BAD_REQUEST');
    patch.group = parseMemberGroupInput_(rawGroup);
  }
  if (req.isAdmin !== undefined) patch.isAdmin = isY_(req.isAdmin) ? 'Y' : 'N';
  if (req.active !== undefined) patch.active = isY_(req.active) ? 'Y' : 'N';
  if (req.flexHours !== undefined) patch.flexHours = normalizeFlexHoursRaw_(req.flexHours);
  var members = readTable_('MEMBERS');
  if (String(target.id) === String(me.id) && patch.active === 'N') throw appError_('자기 자신은 비활성화할 수 없습니다.', 'BAD_REQUEST');
  var willBeAdmin = patch.isAdmin !== undefined ? patch.isAdmin === 'Y' : isAdmin_(target);
  var willBeActive = patch.active !== undefined ? patch.active === 'Y' : isActive_(target);
  if (isAdmin_(target) && isActive_(target) && (!willBeAdmin || !willBeActive) && countActiveAdmins_(members, target.id) === 0) {
    throw appError_('활성 관리자가 최소 한 명은 남아야 합니다.', 'BAD_REQUEST');
  }
  updateRow_('MEMBERS', target._row, patch);
  var updated = getMemberById_(target.id);
  return { member: publicMember_(updated, false) };
}

/** v1.7.1 — 본인 NAS 설정 수정(로그인한 본인 것만). nasEnabled 는 관리자 전용이라 거부, 비밀번호는 저장하지 않는다. */
function apiSettingsMyNasUpdate_(me, req) {
  assertNoNasPassword_(req);
  if (req.memberId !== undefined && String(req.memberId) !== String(me.id)) {
    throw appError_('자기 자신의 NAS 설정만 바꿀 수 있습니다.', 'FORBIDDEN');
  }
  if (req.nasEnabled !== undefined) {
    throw appError_('NAS 접근 허용 여부는 관리자만 바꿀 수 있습니다.', 'FORBIDDEN');
  }
  var current = resolveMyNas_(me);
  if (current.disabledByAdmin) {
    throw appError_('관리자가 이 계정의 NAS 접근을 꺼 두었어요. 관리자에게 다시 허용을 요청하세요.', 'FORBIDDEN');
  }
  var patch = nasPatchFromRequest_(req);
  if (Object.keys(patch).length) updateRow_('MEMBERS', me._row, patch);
  try { snapshotClear_('MEMBERS'); } catch (e1) { /* ignore */ }
  var updated = getMemberById_(me.id);
  var myNas = resolveMyNas_(updated);
  return { myNas: myNas };
}

/** v1.7.1 — 관리자 전용: 멤버 한 명의 NAS 허용 여부·기본 주소·메모를 지정한다. */
function apiAdminMemberNasUpdate_(me, req) {
  requireAdmin_(me);
  assertNoNasPassword_(req);
  var target = getMemberById_(req.memberId);
  if (!target) throw appError_('교역자·직원을 찾을 수 없습니다.', 'NOT_FOUND');
  var patch = nasPatchFromRequest_(req);
  if (req.nasEnabled !== undefined) patch.nasEnabled = parseNasEnabledInput_(req.nasEnabled);
  if (Object.keys(patch).length) updateRow_('MEMBERS', target._row, patch);
  try { snapshotClear_('MEMBERS'); } catch (e2) { /* ignore */ }
  var updated = getMemberById_(target.id);
  var out = { member: publicMember_(updated, true) };
  if (String(target.id) === String(me.id)) out.myNas = resolveMyNas_(updated);
  return out;
}

/** v1.7.1 — 관리자 전용: 멤버별 NAS 설정이 포함된 전체 멤버 목록. */
function apiAdminMembersList_(me, req) {
  requireAdmin_(me);
  var rows = readTable_('MEMBERS');
  var list = rows.map(function (m) { return publicMember_(m, true); });
  return { members: list, globalPortalUrl: nasPortalUrlSetting_() };
}

function apiMemberReissue_(me, req) {
  requireAdmin_(me);
  var target = getMemberById_(req.memberId);
  if (!target) throw appError_('교역자·직원을 찾을 수 없습니다.', 'NOT_FOUND');
  var token = newToken_();
  updateRow_('MEMBERS', target._row, { token: token });
  var updated = getMemberById_(target.id);
  return { member: publicMember_(updated, true) };
}

function apiMemberDelete_(me, req) {
  requireAdmin_(me);
  var target = getMemberById_(req.memberId);
  if (!target) throw appError_('교역자·직원을 찾을 수 없습니다.', 'NOT_FOUND');
  if (String(target.id) === String(me.id)) throw appError_('자기 자신은 삭제할 수 없습니다.', 'BAD_REQUEST');
  if (isActive_(target)) throw appError_('먼저 비활성화한 뒤 삭제할 수 있습니다.', 'BAD_REQUEST');
  var id = String(target.id);
  deleteRowsWhere_('SUBS', function (r) { return String(r.memberId) === id; });
  deleteRowsWhere_('READS', function (r) { return String(r.memberId) === id; });
  deleteRowsWhere_('NOTIFS', function (r) { return String(r.memberId) === id; });
  deleteRowsWhere_('TARGETS', function (r) { return String(r.memberId) === id; });
  deleteRowsWhere_('MEMBERS', function (r) { return String(r.id) === id; });
  return { deleted: true };
}

function apiMeUpdate_(me, req) {
  var patch = {};
  if (req.name !== undefined) { var name = cleanText_(req.name, 20); if (!name) throw appError_('이름을 입력하세요.', 'BAD_REQUEST'); patch.name = name; }
  if (req.role !== undefined) patch.role = cleanText_(req.role, 20);
  if (req.notify !== undefined) {
    var n = req.notify || {};
    var out = {
      quietEnabled: !!n.quietEnabled,
      quietStart: /^\d{2}:\d{2}$/.test(String(n.quietStart)) ? String(n.quietStart) : '22:00',
      quietEnd: /^\d{2}:\d{2}$/.test(String(n.quietEnd)) ? String(n.quietEnd) : '07:00',
      skipWorship: !!n.skipWorship,
      pushEnabled: n.pushEnabled !== false
    };
    if (hhmmToMins_(out.quietStart) < 0 || hhmmToMins_(out.quietEnd) < 0) throw appError_('시간은 00:00 ~ 23:59 형식으로 입력하세요.', 'BAD_REQUEST');
    patch.notifyJson = JSON.stringify(out);
  }
  updateRow_('MEMBERS', me._row, patch);
  var updated = getMemberById_(me.id);
  // 방해금지가 풀렸으면 대기 중이던 내 알림을 바로 보낸다. (업무 시간 예외가 아닌 교역자·직원은 업무 시간 안일 때만)
  var checkNow = new Date();
  var quiet = computeQuietUntil_(updated, checkNow);
  if (!quiet && (isWorkHoursExempt_(updated) || isWithinWorkHours_(checkNow))) {
    var rows = readTable_('NOTIFS');
    for (var i = 0; i < rows.length; i++) {
      var r = rows[i];
      if (String(r.memberId) === String(me.id) && r.status === PENDING_STATUS) {
        updateRow_('NOTIFS', r._row, { deliverAfter: nowIso_() });
        deliverNotification_(r.id);
      }
    }
  }
  var outMe = publicMember_(updated, false);
  outMe.notify = parseNotify_(updated);
  var myNasMe = resolveMyNas_(updated);
  outMe.myNas = myNasMe;
  return { me: outMe, myNas: myNasMe };
}

function apiPushSubscribe_(me, req) {
  var sub = req.subscription || {};
  var endpoint = cleanText_(sub.endpoint, 800);
  var keys = sub.keys || {};
  var p256dh = cleanText_(keys.p256dh, 200);
  var auth = cleanText_(keys.auth, 100);
  if (!/^https:\/\//.test(endpoint) || !p256dh || !auth) throw appError_('푸시 구독 정보가 올바르지 않습니다.', 'BAD_REQUEST');
  var nowIso = nowIso_();
  var rows = readTable_('SUBS');
  for (var i = 0; i < rows.length; i++) {
    if (String(rows[i].endpoint) === endpoint) {
      updateRow_('SUBS', rows[i]._row, { memberId: me.id, p256dh: p256dh, auth: auth, ua: cleanText_(req.ua || rows[i].ua || '', 200), updatedAt: nowIso, active: 'Y', failCount: 0 });
      return { subscribed: true, updated: true };
    }
  }
  appendRow_('SUBS', { id: newId_('s', 5), memberId: me.id, endpoint: endpoint, p256dh: p256dh, auth: auth, ua: cleanText_(req.ua || '', 200), createdAt: nowIso, updatedAt: nowIso, active: 'Y', failCount: 0 });
  return { subscribed: true, updated: false };
}

function apiPushUnsubscribe_(me, req) {
  var endpoint = cleanText_(req.endpoint, 800);
  var n = 0;
  readTable_('SUBS').forEach(function (s) {
    if (String(s.memberId) === String(me.id) && (!endpoint || String(s.endpoint) === endpoint) && isY_(s.active)) {
      updateRow_('SUBS', s._row, { active: 'N', updatedAt: nowIso_() });
      n++;
    }
  });
  return { removed: n };
}

function apiPushTest_(me, req) {
  var nowIso = nowIso_();
  var notif = { id: newId_('n', 5), memberId: me.id, type: 'test', taskId: '', title: '🔔 알림 테스트', body: me.name + ' 님, 업무지시 알림이 이렇게 도착합니다.', createdAt: nowIso, deliverAfter: nowIso, status: 'pending', channel: '', sentAt: '', readAt: '', error: '', actorId: me.id };
  appendRow_('NOTIFS', notif);
  var r = deliverNotification_(notif.id);
  return { status: r.status, error: r.error || '', pushConfigured: pushConfigured_() };
}

function apiSettingsUpdate_(me, req) {
  requireAdmin_(me);
  if (req.appName !== undefined) {
    var appName = cleanText_(req.appName, 30);
    if (!appName) throw appError_('앱 이름을 입력하세요.', 'BAD_REQUEST');
    setSetting_('appName', appName);
  }
  if (req.driveFolderName !== undefined) {
    var fname = cleanText_(req.driveFolderName, 40);
    if (!fname) throw appError_('자료 폴더 이름을 입력하세요.', 'BAD_REQUEST');
    var prev = getSetting_('driveFolderName', '업무지시_자료');
    setSetting_('driveFolderName', fname);
    if (prev !== fname) {
      delProp_('WT_ROOT_FOLDER_ID');
      try { ensureRootFolder_(); } catch (e) { /* 폴더는 다음 업로드 때 다시 시도 */ }
    }
  }
  if (req.worshipWindows !== undefined) {
    var wins = normalizeWorshipWindows_(req.worshipWindows);
    setSetting_('worshipWindows', JSON.stringify(wins));
  }
  if (req.facilityFlexHours !== undefined) setSetting_('facilityFlexHours', isY_(req.facilityFlexHours) ? 'Y' : 'N');
  if (req.groupNotify !== undefined) setSetting_('groupNotify', isY_(req.groupNotify) ? 'Y' : 'N');
  if (req.adminHelperUrl !== undefined) {
    var hurl = cleanText_(req.adminHelperUrl, 300);
    if (!hurl) hurl = DEFAULT_ADMIN_HELPER_URL;
    if (!/^https?:\/\//i.test(hurl)) throw appError_('행정도우미 주소는 http:// 또는 https:// 로 시작해야 합니다.', 'BAD_REQUEST');
    setSetting_('adminHelperUrl', hurl);
  }
  if (req.nasPortalUrl !== undefined) {
    var nurl = normalizeNasUrl_(req.nasPortalUrl);
    if (nurl === null) throw appError_('NAS 주소는 http:// 또는 https:// 로 시작하는 웹 주소만 쓸 수 있습니다.', 'BAD_REQUEST');
    setSetting_('nasPortalUrl', nurl);
  }
  if (req.nasSmbHint !== undefined) {
    setSetting_('nasSmbHint', cleanText_(req.nasSmbHint, 200));
  }
  if (req.nasDefaultPcPath !== undefined) {
    var dpc = normalizeNasPcPath_(req.nasDefaultPcPath);
    if (dpc === null) throw appError_('공통 PC 내부 접속망 주소는 \\\\서버\\공유폴더(UNC) · smb:// · http:// · https:// 형식만 쓸 수 있습니다.', 'BAD_REQUEST');
    setSetting_('nasDefaultPcPath', dpc);
  }
  if (req.nasDefaultMobileFtpUrl !== undefined) {
    var dmf = normalizeNasMobileFtpUrl_(req.nasDefaultMobileFtpUrl);
    if (dmf === null) throw appError_('공통 휴대폰 FTP 주소는 ftp:// · ftps:// · sftp:// 또는 서버주소[:포트][/경로] 형식만 쓸 수 있습니다.', 'BAD_REQUEST');
    setSetting_('nasDefaultMobileFtpUrl', dmf);
  }
  if (req.calendarId !== undefined) {
    var cid = cleanText_(req.calendarId, 200);
    setSetting_('calendarId', cid);
  }
  return { settings: publicSettings_(me) };
}

/** 일정(월간 달력) — 읽기 전용·락 없음. 교회 통합 캘린더(CalendarApp) 주요일정 + 내가 볼 수 있는 업무 마감일.
 *  Calendar 권한이 아직 없거나 캘린더를 찾지 못하면 예외를 던지지 않고 connected:false 로 돕는다(업무 마감 일정은 항상 돌려줌).
 *  캘린더 일정 결과는 CacheService 에 5분(300초) 캐시한다. */
function hashKey_(s) {
  var h = 0, str = String(s || '');
  for (var i = 0; i < str.length; i++) h = ((h << 5) - h + str.charCodeAt(i)) | 0;
  return Math.abs(h).toString(36);
}
function apiCalendarList_(me, req) {
  requireWorkHoursFor_(me);
  var nowDate = new Date();
  var info = kstInfo_(nowDate);
  var year = Number(req && req.year);
  var month = Number(req && req.month);
  if (!isFinite(year) || year < 2000 || year > 2100) year = info.y;
  if (!isFinite(month) || month < 1 || month > 12) month = info.mo;
  year = Math.floor(year); month = Math.floor(month);
  var ym = year + '-' + pad2_(month);
  var rangeStart = kstDateAt_(year, month, 1, 0, 0);
  var nextY = year, nextM = month + 1;
  if (nextM > 12) { nextM = 1; nextY++; }
  var rangeEnd = kstDateAt_(nextY, nextM, 1, 0, 0);
  var calId = calendarIdSetting_();
  var connected = false;
  var events = [];
  var calendarError = '';
  if (calId) {
    var cacheKey = 'WT_CAL_' + ym + '_' + hashKey_(calId);
    var cachedRaw = '';
    try { cachedRaw = CacheService.getScriptCache().get(cacheKey) || ''; } catch (e0) { cachedRaw = ''; }
    var fromCache = false;
    if (cachedRaw) {
      try {
        var cp = JSON.parse(cachedRaw);
        connected = !!cp.connected;
        events = Array.isArray(cp.events) ? cp.events : [];
        fromCache = true;
      } catch (e1) { cachedRaw = ''; }
    }
    if (!fromCache) {
      var cal = null;
      try {
        if (typeof CalendarApp !== 'undefined') cal = CalendarApp.getCalendarById(calId);
      } catch (permErr) {
        cal = null;
        calendarError = String((permErr && permErr.message) || permErr);
      }
      if (cal) {
        try {
          var raw = cal.getEvents(rangeStart, rangeEnd) || [];
          for (var i = 0; i < raw.length; i++) {
            var ev = raw[i];
            var st = null, en = null, allDay = false, eid = '';
            try { st = ev.getStartTime ? ev.getStartTime() : null; } catch (e2) { st = null; }
            try { en = ev.getEndTime ? ev.getEndTime() : null; } catch (e3) { en = null; }
            try { allDay = !!(ev.isAllDayEvent && ev.isAllDayEvent()); } catch (e4) { allDay = false; }
            try { eid = ev.getId ? String(ev.getId()) : ''; } catch (e5) { eid = ''; }
            events.push({
              id: eid, title: cleanText_((ev.getTitle && ev.getTitle()) || '', 120),
              start: st ? toIsoKst_(st) : '', end: en ? toIsoKst_(en) : '', allDay: allDay,
              location: cleanText_((ev.getLocation && ev.getLocation()) || '', 120),
              description: cleanText_((ev.getDescription && ev.getDescription()) || '', 300)
            });
          }
          events.sort(function (a, b) { return String(a.start).localeCompare(String(b.start)); });
          connected = true;
          try { CacheService.getScriptCache().put(cacheKey, JSON.stringify({ connected: true, events: events }), 300); } catch (e6) { /* ignore */ }
        } catch (eRead) {
          connected = false;
          calendarError = String((eRead && eRead.message) || eRead);
        }
      } else {
        connected = false;
        // 실패는 짧게(60초)만 캐시해 매 요청마다 권한 예외를 반복하지 않게 한다.
        try { CacheService.getScriptCache().put(cacheKey, JSON.stringify({ connected: false, events: [] }), 60); } catch (e7) { /* ignore */ }
      }
    }
  }
  // 그 달의 업무 마감일 — 호출자가 볼 수 있는(관리자·작성자·대상자) 보관되지 않은 업무만
  var ctx = buildTaskContext_(me);
  var tasksOut = [];
  ctx.tasks.forEach(function (task) {
    if (isY_(task.archived)) return;
    var due = normDate_(task.dueDate);
    if (!due || due.slice(0, 7) !== ym) return;
    var ts = ctx.targetsByTask[task.id] || [];
    if (!canAccessTask_(me, task, ts)) return;
    var counts = { '미확인': 0, '확인': 0, '진행중': 0, '완료': 0 };
    var myTarget = null, mine = '';
    ts.forEach(function (t) {
      if (counts[t.status] === undefined) counts[t.status] = 0;
      counts[t.status]++;
      if (String(t.memberId) === String(me.id)) { myTarget = t; mine = t.status; }
    });
    var cat = taskCategory_(task);
    var author = ctx.memberMap[task.createdBy];
    tasksOut.push({
      id: task.id, title: task.title, dueDate: due, category: cat, categoryLabel: groupLabel_(cat),
      createdBy: task.createdBy, createdByName: author ? author.name : '',
      total: ts.length, statusCounts: counts, allDone: ts.length > 0 && Number(counts['완료'] || 0) === ts.length,
      my: { isAuthor: String(task.createdBy) === String(me.id), isTarget: !!myTarget, status: mine || '' }
    });
  });
  tasksOut.sort(function (a, b) {
    var c = String(a.dueDate).localeCompare(String(b.dueDate));
    if (c) return c;
    return String(a.title).localeCompare(String(b.title));
  });
  var wm = workWindowMeta_(nowDate);
  var out = {
    connected: connected, calendarConfigured: !!calId, events: events, tasks: tasksOut,
    year: year, month: month, ym: ym, rangeStart: toIsoKst_(rangeStart), rangeEnd: toIsoKst_(rangeEnd),
    outsideWorkHours: wm.outsideWorkHours, nextOpenAt: wm.nextOpenAt, workHoursLabel: workHoursLabel_(),
    dataVersion: getDataVersion_(), serverTime: toIsoKst_(nowDate)
  };
  if (!connected) out.calendarNote = '교회 통합 캘린더 연동 전에는 업무 마감 일정만 표시돼요';
  if (isAdmin_(me)) out.calendarId = calId;
  return out;
}

function fileRowById_(id) {
  var rows = readTable_('FILES');
  for (var i = 0; i < rows.length; i++) if (String(rows[i].id) === String(id)) return rows[i];
  return null;
}

/** 첨부 파일 접근 권한 — 채팅방 첨부는 그 방 멤버('group' 전체 채팅방은 활성 멤버 누구나),
 *  업무 첨부는 그 업무 참여자(대상자·지시자·관리자). 비회원은 FORBIDDEN. */
function assertFileAccess_(me, f) {
  if (isRoomTaskId_(f.taskId)) {
    var froom = roomRowById_(f.taskId);
    if (!froom) throw appError_('채팅방을 찾을 수 없습니다.', 'NOT_FOUND');
    if (String(f.taskId) !== GROUP_ID && !isMemberOfRoom_(me, froom)) throw appError_('이 파일에 접근할 권한이 없습니다.', 'FORBIDDEN');
  } else {
    var task = getTaskRow_(f.taskId);
    if (!task) throw appError_('업무를 찾을 수 없습니다.', 'NOT_FOUND');
    if (!canAccessTask_(me, task, targetsOf_(task.id))) throw appError_('이 파일에 접근할 권한이 없습니다.', 'FORBIDDEN');
  }
  return true;
}

function apiFileGet_(me, req) {
  requireWorkHoursFor_(me);
  var f = fileRowById_(req.fileId);
  if (!f) throw appError_('파일을 찾을 수 없습니다.', 'NOT_FOUND');
  assertFileAccess_(me, f);
  if (Number(f.size || 0) > APP.DIRECT_THRESHOLD_MB * 1024 * 1024) {
    var tooBig = appError_('이 파일은 ' + APP.DIRECT_THRESHOLD_MB + 'MB를 넘어 앱에서 바로 내려받을 수 없습니다. Google 드라이브에서 열어 주세요.', 'TOO_LARGE');
    tooBig.info = { driveUrl: driveViewUrl_(f.driveId), name: f.name, size: Number(f.size || 0) };
    throw tooBig;
  }
  var bytes = DriveApp.getFileById(f.driveId).getBlob().getBytes();
  return { id: f.id, name: f.name, mime: f.mime, size: bytes.length, data: CRYPTO.b64Encode(bytes) };
}

/* ---------- v1.7.3: 사진 썸네일(file.thumb) ----------
 * 공유드라이브의 비공개 사진도 교역자·직원 폰에서 로그인 없이 바로 보이도록, 서버가 Drive API 의
 * thumbnailLink 를 서버 OAuth 토큰으로 받아 작은 이미지(base64)로 내려줍니다.
 *  · 말풍선은 512px, 라이트박스는 1600px(sz) — 원본(수 MB) 대신 수십 KB만 주고받습니다.
 *  · CacheService(cachePutBig_)에 첨부·크기별 6시간 캐시 → 같은 사진을 여러 명이 봐도 Drive 를 다시 치지 않습니다.
 *  · 시트 스키마 변경 없음. 미리보기를 만들 수 없으면 NO_THUMB 를 돌려주고, 앱은 file.get(원본)로 폴백합니다. */
function driveThumbMeta_(fileId) {
  var url = 'https://www.googleapis.com/drive/v3/files/' + encodeURIComponent(fileId) +
    '?fields=' + encodeURIComponent('id,mimeType,thumbnailLink,imageMediaMetadata(width,height)') + '&supportsAllDrives=true';
  var res = driveApiFetch_('get', url);
  var code = res.getResponseCode();
  if (code < 200 || code >= 300) throw appError_('드라이브 사진 정보를 확인하지 못했습니다. (' + code + ')', 'NO_THUMB');
  try { return JSON.parse(res.getContentText()); } catch (e) { throw appError_('드라이브 응답을 해석하지 못했습니다.', 'NO_THUMB'); }
}

function thumbLinkWithSize_(link, sz) {
  var s = String(link || '');
  if (/[?&]sz=/.test(s)) return s.replace(/([?&]sz=)[^&]+/, '$1w' + sz);   // drive.google.com/thumbnail?id=…&sz=s220 → sz=w512
  if (/=s\d+(-c)?$/.test(s)) return s.replace(/=s\d+(-c)?$/, '=s' + sz);   // lh3.googleusercontent.com/…=s220 → =s512
  return s;
}

function normalizeThumbSize_(sz) {
  var s = Number(sz || 512);
  if (!isFinite(s) || s < 120) s = 512;
  if (s > 1600) s = 1600;
  return Math.round(s / 64) * 64 || 512;
}

/** 사진 1장의 썸네일 결과 — 성공 { id, ok:true, mime, data, sz, width, height } / 실패 { id, ok:false, code, error }.
 *  단건(file.thumb)과 묶음(file.thumbs)이 같은 CacheService 키(WT_TH_)를 공유한다. */
function buildFileThumbResult_(f, sz) {
  var id = String(f.id);
  var mime0 = String(f.mime || '').toLowerCase();
  if (mime0.indexOf('image/') !== 0 || mime0 === 'image/svg+xml') return { id: id, ok: false, code: 'NO_THUMB', error: '이미지 파일이 아닙니다.' };
  var cacheKey = 'WT_TH_' + id + '_' + sz;
  var cached = cacheGetBig_(cacheKey);
  if (cached) {
    var cut = cached.indexOf('\n');
    if (cut > 0) return { id: id, ok: true, mime: cached.slice(0, cut), data: cached.slice(cut + 1), sz: sz, cached: true };
  }
  try {
    var meta = driveThumbMeta_(f.driveId);
    var link = String(meta.thumbnailLink || '');
    if (!link) return { id: id, ok: false, code: 'NO_THUMB', error: '사진 미리보기를 만들 수 없습니다.' };
    var res = UrlFetchApp.fetch(thumbLinkWithSize_(link, sz), {
      method: 'get', headers: { 'Authorization': 'Bearer ' + ScriptApp.getOAuthToken() }, muteHttpExceptions: true, followRedirects: true
    });
    var code = res.getResponseCode();
    if (code < 200 || code >= 300) return { id: id, ok: false, code: 'NO_THUMB', error: '사진 미리보기를 불러오지 못했습니다. (' + code + ')' };
    var bytes = res.getBlob().getBytes();
    if (!bytes || !bytes.length) return { id: id, ok: false, code: 'NO_THUMB', error: '사진 미리보기가 비어 있습니다.' };
    var ctype = headerValue_(res.getAllHeaders(), 'Content-Type') || 'image/jpeg';
    if (ctype.indexOf('image/') !== 0) ctype = 'image/jpeg';
    var b64 = CRYPTO.b64Encode(bytes);
    var plain = ctype + '\n' + b64;
    if (plain.length <= 95000) { try { cachePutBig_(cacheKey, plain, 21600); } catch (eC) { /* 캐시 실패는 무시 */ } }
    var md = meta.imageMediaMetadata || {};
    return { id: id, ok: true, mime: ctype, data: b64, sz: sz, width: Number(md.width || 0) || 0, height: Number(md.height || 0) || 0 };
  } catch (e) {
    return { id: id, ok: false, code: (e && e.code) || 'NO_THUMB', error: (e && e.message) || '사진 미리보기를 불러오지 못했습니다.' };
  }
}

function apiFileThumb_(me, req) {
  requireWorkHoursFor_(me);
  var f = fileRowById_(req.fileId);
  if (!f) throw appError_('파일을 찾을 수 없습니다.', 'NOT_FOUND');
  assertFileAccess_(me, f);
  var sz = normalizeThumbSize_(req.sz);
  var result = buildFileThumbResult_(f, sz);
  if (!result.ok) throw appError_(result.error || '사진 미리보기를 불러오지 못했습니다.', result.code || 'NO_THUMB');
  delete result.ok;
  return result;
}

/* v1.7.4: 사진 썸네일 묶음(file.thumbs — 읽기 전용·락 없음).
 *  빈 기기(캐시 없음)에서 채팅방 사진 여러 장을 사진당 1요청(≈2초) 대신 한 번의 요청으로 받는다.
 *  · 요청 { attIds: [최대 10개], sz?: 512 } → 응답 { sz, count, thumbs: [ 항목별 결과 ] }
 *  · 없는 파일·권한 없음·이미지 아님·썸네일 없음은 그 항목만 ok:false 로 돌려주고 나머지는 정상 반환(부분 실패 허용).
 *  · 토큰 인증 실패는 전체 AUTH. 쓰기 락을 잡지 않고 시트에 쓰지 않는다. */
function apiFileThumbs_(me, req) {
  requireWorkHoursFor_(me);
  var raw = req && req.attIds;
  if (!Array.isArray(raw)) throw appError_('첨부 사진 목록(attIds)이 필요합니다.', 'BAD_REQUEST');
  var ids = [], seen = {};
  for (var i = 0; i < raw.length; i++) {
    var id = cleanText_(raw[i], 60);
    if (id && !seen[id]) { seen[id] = true; ids.push(id); }
  }
  if (ids.length > APP.THUMB_BATCH_MAX) throw appError_('한 번에 최대 ' + APP.THUMB_BATCH_MAX + '장까지 사진 미리보기를 받을 수 있습니다.', 'BAD_REQUEST');
  var sz = normalizeThumbSize_(req.sz);
  var out = [];
  var okCount = 0;
  for (var k = 0; k < ids.length; k++) {
    var fid = ids[k];
    var f = fileRowById_(fid);
    if (!f) { out.push({ id: fid, ok: false, code: 'NOT_FOUND', error: '파일을 찾을 수 없습니다.' }); continue; }
    try { assertFileAccess_(me, f); } catch (e) {
      out.push({ id: fid, ok: false, code: (e && e.code) || 'FORBIDDEN', error: (e && e.message) || '이 파일에 접근할 권한이 없습니다.' });
      continue;
    }
    var item;
    try { item = buildFileThumbResult_(f, sz); } catch (eItem) {
      // v1.7.9: 예상 못 한 예외도 그 항목만 실패로 돌리고 배치의 나머지 사진은 정상 반환한다
      item = { id: fid, ok: false, code: (eItem && eItem.code) || 'NO_THUMB', error: (eItem && eItem.message) || '사진 미리보기를 불러오지 못했습니다.' };
    }
    if (item.ok) okCount++;
    out.push(item);
  }
  return { sz: sz, count: okCount, thumbs: out };
}

function apiNotifReadAll_(me, req) {
  var nowIso = nowIso_();
  var n = 0;
  readTable_('NOTIFS').forEach(function (r) {
    if (String(r.memberId) === String(me.id) && !r.readAt) { updateRow_('NOTIFS', r._row, { readAt: nowIso }); n++; }
  });
  return { read: n };
}

/* =====================================================================
 * 9-B. v1.6.0 — 단체창(group) · 업무로 배정(task.assign) · 읽기 전용 폴링 · 업로드 목록/재개
 * ===================================================================== */

function groupChannelTitle_() {
  var room = roomRowById_(GROUP_ID);
  return roomDisplayName_(room, null, null) || ALL_ROOM_NAME;
}

/* ---------- v1.6.0 다중 채팅방: rooms.list / room.create / room.update ---------- */
/* ---------- v1.7.0 채팅방 공지 (관리자 전용 작성 · 읽기는 그 방 멤버만) ----------
 *  · 「공지」 시트: noticeId, roomId, title, body, authorId, authorName, version, status(active/archived/deleted), createdAt, updatedAt, updatedBy, notifyPush
 *  · 「채팅방」 시트의 activeNoticeId 열(1개)이 지금 고정된 공지를 가리킨다(빈 값 = 공지 없음, v1.6.0 이하 행과 100% 호환).
 *  · 읽기(active 공지·공지 목록)는 CacheService(WT_NTA_/WT_NTL_ + 세대 번호 WT_NOTICE_GEN)에 캐시하고,
 *    공지를 쓰면 bumpNoticeCache_ 로 세대를 올려 즉시 무효화한다. 읽기 API 는 락을 잡지 않는다. */
function noticeStatus_(n) { return String((n && n.status) || '').trim().toLowerCase(); }
function noticeRoomKeyPart_(roomId) { return String(roomId || GROUP_ID).replace(/[^A-Za-z0-9_]/g, '_'); }
function noticeCacheGen_() {
  try { var c = CacheService.getScriptCache().get('WT_NOTICE_GEN'); if (c) return String(c); } catch (e) { /* ignore */ }
  var p = getProp_('WT_NOTICE_GEN') || '1';
  try { CacheService.getScriptCache().put('WT_NOTICE_GEN', String(p), 21600); } catch (e2) { /* ignore */ }
  return String(p);
}
function bumpNoticeCache_() {
  // 같은 밀리초(또는 테스트 고정 시계)에 여러 번 써도 세대 번호가 반드시 올라가게 한다.
  var prev = '';
  try { prev = CacheService.getScriptCache().get('WT_NOTICE_GEN') || ''; } catch (e0) { prev = ''; }
  if (!prev) { try { prev = getProp_('WT_NOTICE_GEN') || ''; } catch (e1) { prev = ''; } }
  var next = String(Date.now());
  var prevNum = Number(prev);
  if (prev && isFinite(prevNum) && Number(next) <= prevNum) next = String(prevNum + 1);
  else if (prev && next === prev) next = next + '1';
  try { setProp_('WT_NOTICE_GEN', next); } catch (e2) { /* ignore */ }
  try { CacheService.getScriptCache().put('WT_NOTICE_GEN', next, 21600); } catch (e3) { /* ignore */ }
  return next;
}
function noticeActiveCacheKey_(roomId) { return 'WT_NTA_' + noticeRoomKeyPart_(roomId) + '_' + noticeCacheGen_(); }
function noticeListCacheKey_(roomId) { return 'WT_NTL_' + noticeRoomKeyPart_(roomId) + '_' + noticeCacheGen_(); }
function publicNotice_(n) {
  if (!n) return null;
  return {
    noticeId: n.noticeId, roomId: n.roomId, title: n.title, body: n.body,
    authorId: n.authorId || '', authorName: n.authorName || '', version: Number(n.version || 1), status: noticeStatus_(n),
    createdAt: n.createdAt || '', updatedAt: n.updatedAt || n.createdAt || '', updatedBy: n.updatedBy || '', notifyPush: isY_(n.notifyPush)
  };
}
function findNoticeRow_(noticeId, rows) {
  var id = String(noticeId || '');
  if (!id) return null;
  rows = rows || readTable_('NOTICES');
  for (var i = 0; i < rows.length; i++) if (String(rows[i].noticeId) === id) return rows[i];
  return null;
}
/** 지금 고정된(active) 공지 — CacheService 우선. 방 행의 activeNoticeId 가 비어 있으면 시트를 읽지 않고 null. */
function activeNoticeForRoom_(roomId) {
  var rid = normalizeRoomId_(roomId);
  var key = noticeActiveCacheKey_(rid);
  try {
    var cached = CacheService.getScriptCache().get(key);
    if (cached !== null && cached !== undefined) return cached === 'null' ? null : JSON.parse(cached);
  } catch (e) { /* 캐시 실패 시 아래에서 계산 */ }
  var out = null;
  var room = roomRowById_(rid);
  var aid = room && room.activeNoticeId ? String(room.activeNoticeId) : '';
  if (aid) {
    var row = findNoticeRow_(aid);
    if (row && noticeStatus_(row) === NOTICE_STATUS.ACTIVE && String(row.roomId) === rid) out = publicNotice_(row);
  }
  try { CacheService.getScriptCache().put(key, out ? JSON.stringify(out) : 'null', 21600); } catch (e2) { /* ignore */ }
  return out;
}
/** 그 방의 공지 목록(active + archived, 삭제 제외, 최근 수정순, 최대 50건) — CacheService 우선. */
function noticeListForRoom_(roomId) {
  var rid = normalizeRoomId_(roomId);
  var key = noticeListCacheKey_(rid);
  var cached = cacheGetBig_(key);
  if (cached) {
    try {
      var parsed = JSON.parse(cached);
      if (parsed && Array.isArray(parsed.notices)) return parsed;
    } catch (e) { /* 손상된 캐시는 다시 계산 */ }
  }
  var aid = '';
  var room = roomRowById_(rid);
  if (room && room.activeNoticeId) aid = String(room.activeNoticeId);
  var notices = readTable_('NOTICES').filter(function (n) {
    return String(n.roomId) === rid && noticeStatus_(n) !== NOTICE_STATUS.DELETED;
  }).sort(function (a, b) {
    var c = String(b.updatedAt || b.createdAt || '').localeCompare(String(a.updatedAt || a.createdAt || ''));
    if (c) return c;
    c = String(b.createdAt || '').localeCompare(String(a.createdAt || ''));
    if (c) return c;
    return Number(b._row || 0) - Number(a._row || 0);
  }).slice(0, 50).map(publicNotice_);
  var active = null;
  for (var i = 0; i < notices.length; i++) {
    if (aid && notices[i].noticeId === aid && notices[i].status === NOTICE_STATUS.ACTIVE) { active = notices[i]; break; }
  }
  var payload = { roomId: rid, active: active, notices: notices };
  cachePutBig_(key, JSON.stringify(payload), 21600);
  return payload;
}

function roomListData_(me) {
  var memberMap = memberNameMap_();
  var msgsByTask = {};
  readTable_('MESSAGES').forEach(function (m) { (msgsByTask[m.taskId] = msgsByTask[m.taskId] || []).push(m); });
  var readByMe = {};
  readTable_('READS').forEach(function (r) { if (String(r.memberId) === String(me.id)) readByMe[r.taskId] = Number(r.lastReadSeq || 0); });
  var fileMsgIds = {};
  readTable_('FILES').forEach(function (f) { if (f.messageId) fileMsgIds[f.messageId] = true; });
  return { memberMap: memberMap, msgsByTask: msgsByTask, readByMe: readByMe, fileMsgIds: fileMsgIds };
}

/** 채팅방 하나의 공개 요약(목록·방 헤더용). members 는 활성 멤버만. */
function roomPublicInfo_(me, room, data) {
  var memberMap = data.memberMap;
  var rid = String(room.id);
  var msgs = (data.msgsByTask[rid] || []).slice().sort(sortNumberSeq_);
  var lastSeq = msgs.length ? Number(msgs[msgs.length - 1].seq) : 0;
  var readSeq = Number(data.readByMe[rid] || 0);
  var unread = 0;
  var last = msgs.length ? msgs[msgs.length - 1] : null;
  for (var i = 0; i < msgs.length; i++) {
    var m = msgs[i];
    if (Number(m.seq) > readSeq && String(m.senderId) !== String(me.id) && m.kind !== 'system') unread++;
  }
  var lastMessage = null;
  if (last) {
    var preview = String(last.body || '').replace(/\s+/g, ' ').trim();
    if (!preview) preview = data.fileMsgIds[last.id] ? '📎 파일' : '';
    if (preview.length > 90) preview = preview.slice(0, 90) + '…';
    lastMessage = {
      seq: Number(last.seq), senderId: last.senderId, senderName: last.kind === 'system' ? '' : nameOf_(memberMap, last.senderId),
      kind: last.kind, preview: preview, createdAt: last.createdAt, hasAttachments: !!data.fileMsgIds[last.id]
    };
  }
  var members = roomMembersPublic_(room, memberMap);
  return {
    id: rid, name: roomDisplayName_(room, me, memberMap), type: String(room.type || ROOM_TYPES.ALL),
    archived: isY_(room.archived), createdBy: room.createdBy || '', createdAt: room.createdAt || '',
    members: members, memberIds: members.map(function (x) { return x.id; }), memberCount: members.length,
    lastSeq: lastSeq, readSeq: readSeq, unreadCount: unread,
    lastAt: last ? (last.createdAt || '') : (room.createdAt || ''),
    lastMessage: lastMessage, canManage: canManageRoom_(me, room),
    activeNotice: activeNoticeForRoom_(rid)
  };
}

function roomPublicSingle_(me, room) { return roomPublicInfo_(me, room, roomListData_(me)); }

/** 호출자(me)가 속한 채팅방 목록 — '전체 채팅방' 항상 맨 위, 나머지는 lastAt(최근 메시지 시각) 내림차순.
 *  비회원 방·보관된 방(includeArchived 아니면)은 포함하지 않는다. */
function listRoomsFor_(me, includeArchived, ctx) {
  var data = (ctx && ctx.memberMap && ctx.msgsByTask && ctx.readByMe) ? ctx : roomListData_(me);
  if (!data.fileMsgIds) data.fileMsgIds = {};
  var rows = readTable_('ROOMS');
  var allRow = null;
  var others = [];
  for (var i = 0; i < rows.length; i++) {
    var r = rows[i];
    if (String(r.id) === GROUP_ID) { allRow = r; continue; }
    if (String(r.type) === ROOM_TYPES.ALL) continue;
    if (!isMemberOfRoom_(me, r)) continue;
    if (isY_(r.archived) && !includeArchived) continue;
    others.push(roomPublicInfo_(me, r, data));
  }
  if (!allRow) allRow = virtualAllRoom_();
  var allInfo = roomPublicInfo_(me, allRow, data);
  others.sort(function (a, b) {
    var c = String(b.lastAt || '').localeCompare(String(a.lastAt || ''));
    if (c) return c;
    return String(b.createdAt || '').localeCompare(String(a.createdAt || ''));
  });
  return [allInfo].concat(others);
}

/** 채팅방 목록(읽기 전용·락 없음). 비업무 시간 비예외 교역자·직원은 OUTSIDE_WORK_HOURS. */
function apiRoomsList_(me, req) {
  requireWorkHoursFor_(me);
  var includeArchived = !!(req && (req.includeArchived === true || req.includeArchived === '1' || req.includeArchived === 'true' || req.includeArchived === 'Y'));
  var rooms = listRoomsFor_(me, includeArchived, null);
  var nowDate = new Date();
  var wm = workWindowMeta_(nowDate);
  return {
    rooms: rooms, me: { id: me.id, isLeader: isLeader_(me), canCreateRoom: isLeader_(me) },
    outsideWorkHours: wm.outsideWorkHours, workHoursLabel: workHoursLabel_(), nextOpenAt: wm.nextOpenAt,
    dataVersion: getDataVersion_(), serverTime: nowIso_()
  };
}

/** 채팅방 만들기 — 교역자 이상(담임목사·관리자 포함)만. 단체방(group)·1:1 개인방(direct).
 *  · 단체방: name 필수 + memberIds(활성 멤버) → 만든 사람을 항상 자동 포함, id = r+hex
 *  · 1:1방: memberId(상대) → id = dm:{작은 id}_{큰 id} 로 중복 불가, 이미 있으면 그 방을 돌려준다(보관됐으면 되살림) */
function apiRoomCreate_(me, req) {
  requireWorkHoursFor_(me);
  if (!isLeader_(me)) throw appError_('채팅방은 교역자 이상만 새로 만들 수 있습니다.', 'FORBIDDEN');
  ensureDefaultRoom_();
  var rawType = String((req && req.type) || ROOM_TYPES.GROUP).toLowerCase();
  var type = (rawType === 'dm' || rawType === 'direct') ? ROOM_TYPES.DIRECT : (rawType === 'group' ? ROOM_TYPES.GROUP : '');
  if (!type) throw appError_('채팅방 종류가 올바르지 않습니다.', 'BAD_REQUEST');
  var memberMap = memberNameMap_();
  var nowIso = nowIso_();
  if (type === ROOM_TYPES.DIRECT) {
    var otherId = '';
    if (req && req.memberId) otherId = String(req.memberId);
    else if (req && req.targetId) otherId = String(req.targetId);
    else if (req && Array.isArray(req.memberIds)) {
      for (var k = 0; k < req.memberIds.length; k++) if (String(req.memberIds[k]) !== String(me.id)) { otherId = String(req.memberIds[k]); break; }
    }
    otherId = cleanText_(otherId, 60);
    if (!otherId) throw appError_('1:1 대화할 상대를 선택하세요.', 'BAD_REQUEST');
    if (otherId === String(me.id)) throw appError_('자기 자신과는 1:1 채팅방을 만들 수 없습니다.', 'BAD_REQUEST');
    if (!memberMap[otherId] || !isActive_(memberMap[otherId])) throw appError_('대화 상대를 찾을 수 없습니다.', 'BAD_REQUEST');
    var lo = String(me.id), hi = otherId;
    if (lo > hi) { var sw = lo; lo = hi; hi = sw; }
    var dmId = 'dm:' + lo + '_' + hi;
    var existing = roomRowById_(dmId);
    if (existing) {
      var restored = false;
      if (isY_(existing.archived)) { updateRow_('ROOMS', existing._row, { archived: 'N' }); existing = roomRowById_(dmId); restored = true; }
      return { room: roomPublicSingle_(me, existing), existing: true, restored: restored, dataVersion: getDataVersion_() };
    }
    appendRow_('ROOMS', { id: dmId, name: '', type: ROOM_TYPES.DIRECT, memberIdsJson: JSON.stringify([lo, hi]), createdBy: me.id, createdAt: nowIso, active: 'Y', archived: 'N' });
    var madeDm = roomRowById_(dmId);
    return { room: roomPublicSingle_(me, madeDm), existing: false, restored: false, dataVersion: getDataVersion_() };
  }
  // 단체 채팅방(역할·사용자 지정)
  var name = cleanText_(req && req.name, 40);
  if (!name) throw appError_('채팅방 이름을 입력하세요.', 'BAD_REQUEST');
  var list = Array.isArray(req && req.memberIds) ? req.memberIds : [];
  var ids = uniqueArr_(list.map(function (x) { return String(x); }).filter(Boolean));
  for (var i = 0; i < ids.length; i++) {
    if (!memberMap[ids[i]] || !isActive_(memberMap[ids[i]])) throw appError_('채팅방 멤버에 비활성 교역자·직원이 포함되어 있습니다.', 'BAD_REQUEST');
  }
  if (ids.indexOf(String(me.id)) < 0) ids.unshift(String(me.id));   // 만든 사람은 항상 포함
  if (ids.length < 2) throw appError_('채팅방에 넣을 멤버를 한 명 이상 선택하세요.', 'BAD_REQUEST');
  var roomId = newId_('r', 5);
  while (roomRowById_(roomId)) roomId = newId_('r', 5);
  appendRow_('ROOMS', { id: roomId, name: name, type: ROOM_TYPES.GROUP, memberIdsJson: JSON.stringify(ids), createdBy: me.id, createdAt: nowIso, active: 'Y', archived: 'N' });
  var made = roomRowById_(roomId);
  return { room: roomPublicSingle_(me, made), existing: false, restored: false, dataVersion: getDataVersion_() };
}

/** 채팅방 수정 — 만든 사람 또는 관리자, 또는 그 방에 속한 교역자 이상.
 *  이름 변경, 멤버 추가/제외(group 만), 보관/복원. '전체 채팅방'(all)·1:1방 멤버 변경 불가. */
function apiRoomUpdate_(me, req) {
  requireWorkHoursFor_(me);
  var roomId = normalizeRoomId_(req && req.roomId);
  if (roomId === GROUP_ID) throw appError_('전체 채팅방은 이름·멤버·보관을 바꿀 수 없습니다.', 'BAD_REQUEST');
  var room = roomRowById_(roomId);
  if (!room) throw appError_('채팅방을 찾을 수 없습니다.', 'NOT_FOUND');
  if (String(room.type) === ROOM_TYPES.ALL) throw appError_('전체 채팅방은 이름·멤버·보관을 바꿀 수 없습니다.', 'BAD_REQUEST');
  if (!canManageRoom_(me, room)) throw appError_('채팅방을 관리할 권한이 없습니다.', 'FORBIDDEN');
  var patch = {};
  if (req.name !== undefined) {
    if (String(room.type) === ROOM_TYPES.DIRECT) throw appError_('1:1 채팅방은 이름을 바꿀 수 없습니다.', 'BAD_REQUEST');
    var nm = cleanText_(req.name, 40);
    if (!nm) throw appError_('채팅방 이름을 입력하세요.', 'BAD_REQUEST');
    patch.name = nm;
  }
  if (req.memberIds !== undefined || req.addMemberIds !== undefined || req.removeMemberIds !== undefined) {
    if (String(room.type) === ROOM_TYPES.DIRECT) throw appError_('1:1 채팅방은 멤버를 바꿀 수 없습니다.', 'BAD_REQUEST');
    var ids = parseMemberIdsJson_(room.memberIdsJson);
    if (req.memberIds !== undefined) ids = uniqueArr_((Array.isArray(req.memberIds) ? req.memberIds : []).map(function (x) { return String(x); }).filter(Boolean));
    if (Array.isArray(req.addMemberIds)) ids = uniqueArr_(ids.concat(req.addMemberIds.map(function (x) { return String(x); }).filter(Boolean)));
    if (Array.isArray(req.removeMemberIds)) { var rem = req.removeMemberIds.map(function (x) { return String(x); }); ids = ids.filter(function (id) { return rem.indexOf(id) < 0; }); }
    var memberMap = memberNameMap_();
    for (var i = 0; i < ids.length; i++) {
      if (!memberMap[ids[i]] || !isActive_(memberMap[ids[i]])) throw appError_('채팅방 멤버에 비활성 교역자·직원이 포함되어 있습니다.', 'BAD_REQUEST');
    }
    if (ids.indexOf(String(me.id)) < 0) throw appError_('멤버에서 본인은 뺄 수 없습니다.', 'BAD_REQUEST');
    var creator = String(room.createdBy || '');
    if (creator && ids.indexOf(creator) < 0 && !isAdmin_(me)) throw appError_('방을 만든 사람은 뺄 수 없습니다.', 'BAD_REQUEST');
    if (!ids.length) throw appError_('채팅방에는 한 명 이상의 멤버가 있어야 합니다.', 'BAD_REQUEST');
    patch.memberIdsJson = JSON.stringify(ids);
  }
  if (req.archived !== undefined) {
    var arch = (req.archived === false || req.archived === 'N' || req.archived === 'false' || req.archived === 0 || req.archived === '0') ? 'N' : 'Y';
    patch.archived = arch;
  }
  if (!Object.keys(patch).length) throw appError_('바꿀 내용이 없습니다.', 'BAD_REQUEST');
  updateRow_('ROOMS', room._row, patch);
  var updated = roomRowById_(roomId);
  return { room: roomPublicSingle_(me, updated), dataVersion: getDataVersion_() };
}


function filesByMessageMap_(taskId) {
  var map = {};
  readTable_('FILES').forEach(function (f) { if (String(f.taskId) === String(taskId)) (map[String(f.messageId)] = map[String(f.messageId)] || []).push(f); });
  return map;
}

function groupMessageView_(m, memberMap, filesByMsg, assignments) {
  var fs = filesByMsg[String(m.id)] || [];
  return {
    id: m.id, seq: Number(m.seq), senderId: m.senderId, senderName: m.kind === 'system' ? '' : nameOf_(memberMap, m.senderId),
    kind: m.kind, body: m.body, createdAt: m.createdAt, clientMsgId: m.clientMsgId || '',
    attachments: fs.map(publicAttachment_), assignments: assignments || []
  };
}

/** 단체창 요약(sync.group) — 메시지 시트에서 계산해 내려준다. */
function buildGroupSummary_(me, ctx) {
  var msgs = (ctx.msgsByTask && ctx.msgsByTask[GROUP_ID]) ? ctx.msgsByTask[GROUP_ID].slice().sort(sortNumberSeq_) : [];
  var lastSeq = msgs.length ? Number(msgs[msgs.length - 1].seq) : 0;
  var readSeq = (ctx.readByMe && ctx.readByMe[GROUP_ID]) ? Number(ctx.readByMe[GROUP_ID]) : 0;
  var unread = 0;
  var last = null;
  for (var i = 0; i < msgs.length; i++) {
    var m = msgs[i];
    if (Number(m.seq) > readSeq && String(m.senderId) !== String(me.id) && m.kind !== 'system') unread++;
    last = m;
  }
  var lastMessage = null;
  if (last) {
    var preview = String(last.body || '').replace(/\s+/g, ' ').trim();
    if (!preview) preview = (ctx.fileMsgIds && ctx.fileMsgIds[last.id]) ? '📎 파일' : '';
    if (preview.length > 90) preview = preview.slice(0, 90) + '…';
    lastMessage = {
      seq: Number(last.seq), senderId: last.senderId, senderName: last.kind === 'system' ? '' : nameOf_(ctx.memberMap, last.senderId),
      kind: last.kind, preview: preview, createdAt: last.createdAt, hasAttachments: !!(ctx.fileMsgIds && ctx.fileMsgIds[last.id])
    };
  }
  return { id: GROUP_ID, title: groupChannelTitle_(), lastSeq: lastSeq, readSeq: readSeq, unreadCount: unread, lastMessage: lastMessage };
}

/** 단체 메시지 id 목록에 연결된 파생 업무(originMessageId) 배지를 서버에서 집계한다.
 *  저장하지 않고 매번 TASKS/TARGETS 에서 계산 — 보관·삭제된 파생 업무는 자동으로 빠진다.
 *  badges: { messageId: [ { taskId, title, dueDate, statusCounts, total, allDone, canOpen, createdBy, createdByName, targets:[…] } ] }
 *  canOpen 은 기존 업무 접근 권한(canAccessTask_: 관리자·작성자·대상자)을 그대로 서버에서 계산한다. */
function buildGroupAssignments_(me, msgIds) {
  var out = {};
  if (!msgIds || !msgIds.length) return out;
  var want = {};
  msgIds.forEach(function (id) { if (id) want[String(id)] = true; });
  var tasks = readTable_('TASKS').filter(function (t) { return t.originMessageId && want[String(t.originMessageId)] && !isY_(t.archived); });
  if (!tasks.length) return out;
  var memberMap = memberNameMap_();
  var byTask = {};
  readTable_('TARGETS').forEach(function (t) { var k = String(t.taskId); (byTask[k] = byTask[k] || []).push(t); });
  tasks.forEach(function (task) {
    var ts = (byTask[String(task.id)] || []).slice().sort(function (a, b) { return String(a.assignedAt).localeCompare(String(b.assignedAt)); });
    var counts = { '미확인': 0, '확인': 0, '진행중': 0, '완료': 0 };
    var targetList = ts.map(function (t) {
      var tm = memberMap[t.memberId] || {};
      var tg = memberGroup_(tm);
      if (counts[t.status] === undefined) counts[t.status] = 0;
      counts[t.status]++;
      return { memberId: t.memberId, name: nameOf_(memberMap, t.memberId), role: tm.role || '', group: tg, groupLabel: groupLabel_(tg), status: t.status, readAt: t.readAt || '', startedAt: t.startedAt || '', doneAt: t.doneAt || '' };
    });
    var total = targetList.length;
    var allDone = total > 0 && Number(counts['완료'] || 0) === total;
    var key = String(task.originMessageId);
    (out[key] = out[key] || []).push({
      taskId: task.id, title: task.title, dueDate: normDate_(task.dueDate), archived: false,
      statusCounts: counts, total: total, allDone: allDone, canOpen: canAccessTask_(me, task, ts),
      createdBy: task.createdBy, createdByName: nameOf_(memberMap, task.createdBy), targets: targetList
    });
  });
  return out;
}

function groupMeInfo_(me) {
  return { id: me.id, isAdmin: isAdmin_(me), isLeader: isLeader_(me), canCreate: isLeader_(me), flexHours: memberFlexHours_(me) };
}

function workWindowMeta_(nowDate) {
  var inWork = isWithinWorkHours_(nowDate);
  var nextOpen = '';
  if (!inWork) { var nx = nextWorkHourStart_(nowDate); nextOpen = nx ? toIsoKst_(nx) : ''; }
  return { outsideWorkHours: !inWork, nextOpenAt: nextOpen };
}

/** 채팅방 처음 열기 — 최근 메시지(기본 60·최대 100) + 배지 + 첫 열람이면 읽음 처리.
 *  req.roomId 생략 시 전체 채팅방('group'). 비회원은 FORBIDDEN(관리자도 예외 없음). */
function apiGroupGet_(me, req) {
  requireWorkHoursFor_(me);
  var roomId = normalizeRoomId_(req && req.roomId);
  var room = requireGroupRoom_(me, roomId);
  var rid = String(roomId);
  var all = messagesOf_(rid);
  var lastSeq = all.length ? Number(all[all.length - 1].seq) : 0;
  var limit = Number(req.limit || 60);
  if (!isFinite(limit) || limit <= 0) limit = 60;
  if (limit > 100) limit = 100;
  var list;
  if (req.aroundMessageId) {
    var idx = -1;
    for (var i = 0; i < all.length; i++) if (String(all[i].id) === String(req.aroundMessageId)) { idx = i; break; }
    if (idx < 0) list = all.slice(-limit);
    else {
      var half = Math.floor(limit / 2);
      var start = Math.max(0, idx - half);
      var end = Math.min(all.length, start + limit);
      start = Math.max(0, end - limit);
      list = all.slice(start, end);
    }
  } else if (req.afterSeq !== undefined && req.afterSeq !== null && req.afterSeq !== '') {
    list = all.filter(function (m) { return Number(m.seq) > Number(req.afterSeq); });
    if (list.length > limit) list = list.slice(-limit);
  } else {
    list = all.slice(-limit);
  }
  var markRead = req.markRead !== false && !req.aroundMessageId;
  if (markRead && lastSeq > 0) setReadSeq_(rid, me.id, lastSeq);
  setGroupSeq_(lastSeq, rid);
  var readSeq = markRead ? Math.max(readSeqFor_(rid, me.id), lastSeq) : readSeqFor_(rid, me.id);
  if (markRead) setGroupReadSeqCache_(me.id, readSeq, rid);
  var memberMap = memberNameMap_();
  var filesByMsg = filesByMessageMap_(rid);
  var badges = buildGroupAssignments_(me, list.map(function (m) { return m.id; }));
  var outMsgs = list.map(function (m) { return groupMessageView_(m, memberMap, filesByMsg, badges[String(m.id)] || []); });
  var members = roomMembersPublic_(room, memberMap);
  return {
    channel: {
      id: rid, title: roomDisplayName_(room, me, memberMap), type: String(room.type || ROOM_TYPES.ALL),
      lastSeq: lastSeq, readSeq: readSeq, memberCount: members.length, members: members,
      canManage: canManageRoom_(me, room), archived: isY_(room.archived),
      activeNotice: activeNoticeForRoom_(rid)
    },
    activeNotice: activeNoticeForRoom_(rid),
    messages: outMsgs, me: groupMeInfo_(me),
    dataVersion: getDataVersion_(), serverTime: nowIso_()
  };
}

/** 채팅방 증분 폴링 — 읽기 전용(락 없음·시트 쓰기 없음). 변동이 없으면 시트를 읽지 않고 unchanged 만 돌려준다.
 *  (WT_GROUP_SEQ·WT_GREAD_<id> 캐시 + dataVersion 일치 시 시트 미읽음. 'group' 은 기존 캐시 키 그대로) */
function apiGroupPoll_(me, req) {
  requireWorkHoursFor_(me);
  var roomId = normalizeRoomId_(req && req.roomId);
  requireGroupRoomAccess_(me, roomId);
  var nowDate = new Date();
  var dataVersion = getDataVersion_();
  var afterSeq = Number(req.afterSeq || 0);
  if (!isFinite(afterSeq)) afterSeq = 0;
  var sinceData = String(req.sinceData || '');
  var cachedSeq = getGroupSeq_(roomId);
  var cachedRead = getGroupReadSeqCached_(me.id, roomId);
  if (cachedSeq >= 0 && cachedRead >= 0 && sinceData && sinceData === dataVersion && afterSeq >= cachedSeq) {
    var wm0 = workWindowMeta_(nowDate);
    return { unchanged: true, roomId: roomId, lastSeq: cachedSeq, readSeq: cachedRead, dataVersion: dataVersion, serverTime: toIsoKst_(nowDate), outsideWorkHours: wm0.outsideWorkHours, nextOpenAt: wm0.nextOpenAt };
  }
  var all = messagesOf_(roomId);
  var lastSeq = all.length ? Number(all[all.length - 1].seq) : 0;
  setGroupSeq_(lastSeq, roomId);
  var readSeq = readSeqFor_(roomId, me.id);
  setGroupReadSeqCache_(me.id, readSeq, roomId);
  var newMsgs = all.filter(function (m) { return Number(m.seq) > afterSeq; });
  var memberMap = memberNameMap_();
  var filesByMsg = filesByMessageMap_(roomId);
  // 배지 갱신 창: 최근 25개 + 새 메시지 전체 (다른 사람의 상태 변경이 배지에 바로 반영되게)
  var winSet = {};
  var winIds = [];
  var winStart = Math.max(0, all.length - 25);
  for (var i = winStart; i < all.length; i++) { var wid = String(all[i].id); if (!winSet[wid]) { winSet[wid] = true; winIds.push(wid); } }
  newMsgs.forEach(function (m) { var nid = String(m.id); if (!winSet[nid]) { winSet[nid] = true; winIds.push(nid); } });
  var badgeUpdates = buildGroupAssignments_(me, winIds);
  var outMsgs = newMsgs.map(function (m) { return groupMessageView_(m, memberMap, filesByMsg, badgeUpdates[String(m.id)] || []); });
  var wm = workWindowMeta_(nowDate);
  return {
    unchanged: false, roomId: roomId, messages: outMsgs, lastSeq: lastSeq, readSeq: readSeq, badgeUpdates: badgeUpdates,
    activeNotice: activeNoticeForRoom_(roomId),
    dataVersion: dataVersion, serverTime: toIsoKst_(nowDate), outsideWorkHours: wm.outsideWorkHours, nextOpenAt: wm.nextOpenAt
  };
}

/** 채팅방 메시지 보내기 — clientMsgId 멱등. 그 방 멤버만 쓸 수 있고, 보관된 방엔 못 쓴다.
 *  알림(groupNotify='Y')은 그 방의 다른 활성 멤버에게만 type='group', taskId=roomId 로 간다. */
function apiGroupPost_(me, req) {
  requireWorkHoursFor_(me);
  var roomId = normalizeRoomId_(req && req.roomId);
  var room = requireGroupRoom_(me, roomId);
  var rid = String(roomId);
  if (isY_(room.archived)) throw appError_('보관된 채팅방에는 메시지를 보낼 수 없습니다.', 'BAD_REQUEST');
  var clientMsgId = cleanText_(req.clientMsgId, 64);
  if (clientMsgId) {
    var dup = findClientMessage_(clientMsgId, me.id, rid);
    if (dup) {
      var memberMap0 = memberNameMap_();
      var filesByMsg0 = filesByMessageMap_(rid);
      var msgView0 = groupMessageView_(dup, memberMap0, filesByMsg0, []);
      return { roomId: rid, messageId: dup.id, seq: Number(dup.seq), message: msgView0, clientMsgId: clientMsgId, duplicate: true, dataVersion: getDataVersion_() };
    }
  }
  var body = cleanText_(req.body, APP.MAX_BODY);
  var attachments = Array.isArray(req.attachments) ? req.attachments : [];
  if (attachments.length > APP.MAX_FILES_PER_MESSAGE) throw appError_('한 번에 첨부할 수 있는 파일은 최대 ' + APP.MAX_FILES_PER_MESSAGE + '개입니다.', 'BAD_REQUEST');
  var attachmentCount = parseAttachmentCount_(req.attachmentCount);
  if (attachments.length + attachmentCount > APP.MAX_FILES_PER_MESSAGE) throw appError_('한 번에 첨부할 수 있는 파일은 최대 ' + APP.MAX_FILES_PER_MESSAGE + '개입니다.', 'BAD_REQUEST');
  if (!body && !attachments.length && !attachmentCount) throw appError_('메시지 내용을 입력하세요.', 'BAD_REQUEST');
  validateAttachments_(attachments);
  var all = messagesOf_(rid);
  var seq = all.length ? Number(all[all.length - 1].seq) + 1 : 1;
  var nowIso = nowIso_();
  var msgId = newId_('m', 5);
  appendRow_('MESSAGES', { id: msgId, taskId: rid, seq: seq, senderId: me.id, kind: 'comment', body: body, createdAt: nowIso, clientMsgId: clientMsgId });
  setGroupSeq_(seq, rid);
  setReadSeq_(rid, me.id, seq);
  var uploaded = [];
  if (attachments.length) {
    var pseudo = { id: rid, title: roomDisplayName_(room, me, memberNameMap_()), createdAt: nowIso };
    for (var i = 0; i < attachments.length; i++) uploaded.push(uploadAttachment_(pseudo, msgId, me.id, attachments[i]));
  }
  if (getSetting_('groupNotify', 'Y').toUpperCase() !== 'N') {
    // 그 방의 다른 활성 멤버에게만 — 초대되지 않은 사람에게 방 내용이 새지 않는다.
    var recipients = roomActiveMemberIds_(room).filter(function (id) { return String(id) !== String(me.id); });
    var preview = body ? (body.length > 60 ? body.slice(0, 60) + '…' : body) : ('📎 ' + (uploaded[0] ? uploaded[0].name : '파일'));
    var roomName = roomDisplayName_(room, me, memberNameMap_());
    var notifTitle = (String(room.type) === ROOM_TYPES.DIRECT) ? ('💬 ' + me.name) : ('💬 ' + roomName + ' · ' + me.name);
    notifyMembers_(recipients, { type: 'group', taskId: rid, title: notifTitle, body: preview, actorId: me.id });
  }
  var memberMap = memberNameMap_();
  var filesByMsg = {};
  filesByMsg[String(msgId)] = uploaded;
  return {
    roomId: rid, messageId: msgId, seq: seq, clientMsgId: clientMsgId,
    message: {
      id: msgId, seq: seq, senderId: me.id, senderName: me.name, kind: 'comment', body: body, createdAt: nowIso, clientMsgId: clientMsgId,
      attachments: uploaded.map(publicAttachment_), assignments: []
    },
    dataVersion: getDataVersion_()
  };
}

/** 채팅방 읽음 위치 저장(증가만). 포커스 중 새 메시지 수신·방 열기 뒤 디바운스로 부른다. */
function apiGroupRead_(me, req) {
  requireWorkHoursFor_(me);
  var roomId = normalizeRoomId_(req && req.roomId);
  requireGroupRoomAccess_(me, roomId);
  var seq = Number(req.seq || 0);
  if (!isFinite(seq) || seq < 0) seq = 0;
  seq = Math.floor(seq);
  var cached = getGroupSeq_(roomId);
  if (cached >= 0 && seq > cached) seq = cached;
  else if (cached < 0) {
    var all = messagesOf_(roomId);
    var lastSeq = all.length ? Number(all[all.length - 1].seq) : 0;
    if (seq > lastSeq) seq = lastSeq;
  }
  if (seq > 0) setReadSeq_(roomId, me.id, seq);
  return { roomId: roomId, readSeq: Math.max(readSeqFor_(roomId, me.id), seq) };
}

/** 단체창 메시지 → 파생 업무 배정(task.assign). 교역자 이상만.
 *  업무 행(originMessageId=원본 메시지 id) + 대상자 행 + 지시 메시지 + 단체창 시스템 메시지 + 알림. */
/** 채팅방 메시지 → 파생 업무 배정(task.assign). 교역자 이상만, 그 채팅방의 멤버만(비회원 FORBIDDEN).
 *  업무 행(originMessageId=원본 메시지 id) + 대상자 행 + 지시 메시지 + 그 채팅방 시스템 메시지 + 알림. */
/** 파생 업무 1건의 배지(그룹 메시지 아래 표시되는 상태 요약) — buildGroupAssignments_ 와 같은 모양. */
function buildAssignmentBadge_(me, task, targets, memberMap) {
  var ts = (targets || []).slice().sort(function (a, b) { return String(a.assignedAt).localeCompare(String(b.assignedAt)); });
  var counts = { '미확인': 0, '확인': 0, '진행중': 0, '완료': 0 };
  var targetList = ts.map(function (t) {
    var tm = memberMap[t.memberId] || {};
    var tg = memberGroup_(tm);
    if (counts[t.status] === undefined) counts[t.status] = 0;
    counts[t.status]++;
    return { memberId: t.memberId, name: nameOf_(memberMap, t.memberId), role: tm.role || '', group: tg, groupLabel: groupLabel_(tg), status: t.status, readAt: t.readAt || '', startedAt: t.startedAt || '', doneAt: t.doneAt || '' };
  });
  var total = targetList.length;
  return {
    taskId: task.id, title: task.title, dueDate: normDate_(task.dueDate), archived: false,
    statusCounts: counts, total: total, allDone: total > 0 && Number(counts['완료'] || 0) === total, canOpen: true,
    createdBy: task.createdBy, createdByName: nameOf_(memberMap, task.createdBy), targets: targetList
  };
}

/** 채팅방 메시지 → 파생 업무 배정(task.assign). 교역자 이상만, 그 채팅방의 멤버만(비회원 FORBIDDEN).
 *  v1.7.4 슬림화: MESSAGES 시트는 요청당 1번만 읽고(멱등 확인·원본 찾기·방 마지막 seq 를 모두 그 목록에서),
 *  지시 메시지+방 시스템 메시지는 한 번의 배치 쓰기(appendRows_)로 넣는다. 응답의 originMessage.assignment 로
 *  클라이언트가 전체 sync 없이 원본 말풍선 배지를 바로 서버 값으로 바꿀 수 있다. */
function apiTaskAssign_(me, req) {
  requireWorkHoursFor_(me);
  if (!isLeader_(me)) throw appError_('업무 지시 작성·배정은 교역자 이상만 할 수 있습니다.', 'FORBIDDEN');
  var roomId = normalizeRoomId_(req && req.roomId);
  requireGroupRoom_(me, roomId);   // 비회원은 메시지 존재 여부도 알 수 없게 FORBIDDEN
  var rid = String(roomId);
  var msgRows = readTable_('MESSAGES');   // 이 요청에서 MESSAGES 전체 읽기는 여기 한 번뿐
  var clientMsgId = cleanText_(req.clientMsgId, 64);
  if (clientMsgId) {
    var dup = findClientMessageInRows_(msgRows, clientMsgId, me.id, null);
    if (dup && dup.kind === 'instruction' && !isRoomTaskId_(dup.taskId)) {
      var dupTask = getTaskRow_(dup.taskId);
      if (dupTask && dupTask.originMessageId) {
        dupTask._originRoomId = rid;
        var rsp0 = buildTaskCreateResponse_(me, dupTask, dup.id, { duplicate: true, clientMsgId: clientMsgId });
        rsp0.groupSystemSeq = 0;
        rsp0.roomId = rid;
        var dupOrigin = null;
        for (var di = 0; di < msgRows.length; di++) if (String(msgRows[di].id) === String(dupTask.originMessageId)) { dupOrigin = msgRows[di]; break; }
        if (dupOrigin) rsp0.originMessage = { id: dupOrigin.id, seq: Number(dupOrigin.seq || 0), roomId: rid, assignment: buildAssignmentBadge_(me, dupTask, targetsOf_(dupTask.id), memberNameMap_()) };
        return rsp0;
      }
    }
  }
  var originId = cleanText_(req.messageId, 60);
  var origin = null;
  for (var oi = 0; oi < msgRows.length; oi++) if (String(msgRows[oi].id) === originId && String(msgRows[oi].taskId) === rid) { origin = msgRows[oi]; break; }
  if (!origin) throw appError_('배정할 채팅방 메시지를 찾을 수 없습니다.', 'NOT_FOUND');
  if (origin.kind === 'system') throw appError_('시스템 메시지는 업무로 배정할 수 없습니다.', 'BAD_REQUEST');
  var memberMap = memberNameMap_();
  var targetIds = uniqueArr_(req.targetIds);
  if (!targetIds.length) throw appError_('업무를 받을 교역자·직원을 한 명 이상 선택하세요.', 'BAD_REQUEST');
  targetIds.forEach(function (id) {
    if (!memberMap[id] || !isActive_(memberMap[id])) throw appError_('대상자에 비활성 교역자·직원이 포함되어 있습니다.', 'BAD_REQUEST');
  });
  var hasContentInput = req.content !== undefined && req.content !== null;
  var content = hasContentInput ? cleanText_(req.content, APP.MAX_BODY) : cleanText_(origin.body, APP.MAX_BODY);
  var title = cleanText_(req.title, APP.MAX_TITLE);
  if (!title) {
    title = cleanText_(origin.body, 80).replace(/\s+/g, ' ').trim();
    if (!title) {
      var fs = readTable_('FILES').filter(function (f) { return String(f.messageId) === String(origin.id); });
      title = fs.length ? cleanText_(fs[0].name, 80) : '채팅방 업무';
    }
  }
  if (!content && !title) throw appError_('지시 내용을 입력하세요.', 'BAD_REQUEST');
  var category = parseGroupCode_(req.category);
  if (TASK_CATEGORIES.indexOf(category) < 0) category = deriveCategoryFromTargets_(targetIds);
  var dueDate = cleanText_(req.dueDate, 10);
  if (dueDate && !/^\d{4}-\d{2}-\d{2}$/.test(dueDate)) dueDate = '';
  var now = new Date();
  var nowIso = toIsoKst_(now);
  var info = kstInfo_(now);
  var stamp = 't' + info.y + pad2_(info.mo) + pad2_(info.d) + '-' + randomHex_(2);
  while (taskIdTaken_(stamp)) stamp = 't' + info.y + pad2_(info.mo) + pad2_(info.d) + '-' + randomHex_(2);
  var task = { id: stamp, title: title, content: content, createdBy: me.id, createdAt: nowIso, updatedAt: nowIso, dueDate: dueDate, archived: 'N', archivedAt: '', category: category, originMessageId: origin.id };
  task._originRoomId = rid;   // 응답 조립 때 originRoomIdOf_ 로 MESSAGES 를 다시 읽지 않게(시트에 저장되지 않는 임시 값)
  appendRows_('TASKS', [task]);
  var targetRows = targetIds.map(function (tid) {
    return { id: newId_('a', 5), taskId: task.id, memberId: tid, status: STATUS.UNREAD, assignedAt: nowIso, readAt: '', startedAt: '', doneAt: '' };
  });
  appendRows_('TARGETS', targetRows);
  var msgId = newId_('m', 5);
  var msgRow = { id: msgId, taskId: task.id, seq: 1, senderId: me.id, kind: 'instruction', body: content, createdAt: nowIso, clientMsgId: clientMsgId };
  // 방 마지막 seq 는 위에서 한 번 읽은 msgRows 에서 계산 — 쓰기 뒤 MESSAGES 를 다시 읽지 않는다
  var gLastSeq = 0;
  for (var gi = 0; gi < msgRows.length; gi++) if (String(msgRows[gi].taskId) === rid) { var sq = Number(msgRows[gi].seq || 0); if (sq > gLastSeq) gLastSeq = sq; }
  var gSeq = gLastSeq + 1;
  var names = targetIds.map(function (id) { return nameOf_(memberMap, id); }).join(', ');
  var sysBody = '📌 ' + me.name + ' 님이 「' + title + '」 업무로 배정했습니다 · 대상: ' + names;
  var sysRow = { id: newId_('m', 5), taskId: rid, seq: gSeq, senderId: '', kind: 'system', body: sysBody, createdAt: nowIso, clientMsgId: '' };
  // 원본 업무의 지시 메시지 + 채팅방 시스템 메시지를 한 번의 setValues 로 함께 덧붙인다
  appendRows_('MESSAGES', [msgRow, sysRow]);
  setGroupSeq_(gSeq, rid);
  notifyMembers_(targetIds, { type: 'task', taskId: task.id, title: '📌 새 업무: ' + title, body: me.name + ' 님이 업무를 배정했습니다.', actorId: me.id });
  var summary = buildTaskSummaryFromParts_(me, task, targetRows, [msgRow], [], memberMap);
  var detail = buildTaskDetailFromParts_(me, task, targetRows, [msgRow], [], memberMap);
  return {
    taskId: task.id, messageId: msgId, roomId: rid, attachments: 0, attachmentPending: 0, originMessageId: origin.id, groupSystemSeq: gSeq,
    category: category, categoryLabel: groupLabel_(category), clientMsgId: clientMsgId,
    task: summary, detail: detail,
    originMessage: { id: origin.id, seq: Number(origin.seq || 0), roomId: rid, assignment: buildAssignmentBadge_(me, task, targetRows, memberMap) }
  };
}

/** 업무 대화방 증분 폴링 — 읽기 전용(락 없음·시트 쓰기 0). 확인 처리·시스템 메시지·READS 갱신을 하지 않는다. */
function apiTaskPoll_(me, req) {
  if (isRoomTaskId_(req.taskId)) throw appError_('채팅방은 group.poll 로 불러옵니다.', 'BAD_REQUEST');
  requireWorkHoursFor_(me);
  var task = getTaskRow_(req.taskId);
  if (!task) throw appError_('업무를 찾을 수 없습니다.', 'NOT_FOUND');
  var targets = targetsOf_(task.id);
  if (!canAccessTask_(me, task, targets)) throw appError_('이 업무에 접근할 권한이 없습니다.', 'FORBIDDEN');
  var dataVersion = getDataVersion_();
  var msgs = messagesOf_(task.id);
  var lastSeq = msgs.length ? Number(msgs[msgs.length - 1].seq) : 0;
  var afterSeq = Number(req.afterSeq || 0);
  if (!isFinite(afterSeq)) afterSeq = 0;
  var archived = isY_(task.archived);
  var sinceData = String(req.sinceData || '');
  if (sinceData && sinceData === dataVersion && afterSeq >= lastSeq) {
    return { unchanged: true, lastSeq: lastSeq, archived: archived, dataVersion: dataVersion, serverTime: nowIso_() };
  }
  var files = filesOfTask_(task.id);
  var memberMap = memberNameMap_();
  var filtered = msgs.filter(function (m) { return Number(m.seq) > afterSeq; });
  var detail = buildTaskDetailFromParts_(me, task, targets, filtered, files, memberMap, lastSeq);
  return {
    unchanged: false, task: detail.task, targets: detail.targets, me: detail.me, messages: detail.messages,
    addedSystem: false, dataVersion: dataVersion, serverTime: detail.serverTime
  };
}

/** 내 pending 업로드 세션 목록(7일 이내). sessionUri 는 내려주지 않는다. */
function apiUploadList_(me, req) {
  requireWorkHoursFor_(me);
  var nowMs = Date.now();
  var out = [];
  readTable_('UPLOADS').forEach(function (u) {
    if (String(u.memberId) !== String(me.id)) return;
    if (!isFreshPending_(u, nowMs)) return;
    out.push({ uploadId: u.id, taskId: u.taskId, target: u.taskId, messageId: u.messageId, name: u.name, mime: u.mime, size: Number(u.size || 0), createdAt: u.createdAt });
  });
  return { uploads: out };
}

/** 본인 소유 pending 세션의 재개 주소(세션 URI)를 돌려준다 — 소유·대상 메시지·7일 유효 확인 후에만. */
function apiUploadResume_(me, req) {
  requireWorkHoursFor_(me);
  var up = findUploadRow_(cleanText_(req.uploadId, 60));
  if (!up) throw appError_('업로드 세션을 찾을 수 없습니다.', 'NOT_FOUND');
  if (String(up.memberId) !== String(me.id)) throw appError_('이 업로드 세션을 이어올릴 권한이 없습니다.', 'FORBIDDEN');
  if (up.status !== UPLOAD.PENDING) throw appError_('이미 끝난 업로드 세션입니다.', 'BAD_REQUEST');
  if (!isFreshPending_(up, Date.now())) throw appError_('업로드 세션이 만료되었습니다(7일). 파일을 다시 올려 주세요.', 'SESSION_EXPIRED');
  if (!up.sessionUri) throw appError_('세션 주소가 없어 이어올릴 수 없습니다.', 'SESSION_EXPIRED');
  var msg = messageOfTask_(up.taskId, up.messageId);
  if (!msg) throw appError_('대상 메시지를 찾을 수 없습니다.', 'NOT_FOUND');
  return { uploadId: up.id, uploadUrl: up.sessionUri, chunkSize: APP.DIRECT_CHUNK_SIZE, name: up.name, mime: up.mime, size: Number(up.size || 0), taskId: up.taskId, messageId: up.messageId };
}

/** 본인 pending 세션 버리기(만료 처리 — 더 이상 정원에 안 잡힌다). */
function apiUploadDiscard_(me, req) {
  var up = findUploadRow_(cleanText_(req.uploadId, 60));
  if (!up) throw appError_('업로드 세션을 찾을 수 없습니다.', 'NOT_FOUND');
  if (String(up.memberId) !== String(me.id)) throw appError_('이 업로드 세션을 취소할 권한이 없습니다.', 'FORBIDDEN');
  if (up.status !== UPLOAD.PENDING) return { discarded: false };
  updateRow_('UPLOADS', up._row, { status: UPLOAD.EXPIRED });
  return { discarded: true };
}

/* =====================================================================
 * 9-C. v1.7.0 — 채팅방 공지 (관리자 전용) · NAS 설정 · 백업 매니페스트
 * ===================================================================== */

/** 그 방 공지 목록(읽기 전용·락 없음). 그 방 멤버만(비회원 FORBIDDEN). active + archived 만, 삭제 제외. */
function apiNoticeList_(me, req) {
  requireWorkHoursFor_(me);
  var roomId = normalizeRoomId_(req && req.roomId);
  requireGroupRoomAccess_(me, roomId);
  var payload = noticeListForRoom_(roomId);
  return {
    roomId: roomId, active: payload.active, notices: payload.notices, isAdmin: isAdmin_(me),
    dataVersion: getDataVersion_(), serverTime: nowIso_()
  };
}

/** 공지 등록 — 관리자만. 이전 active 공지는 archived 로 남기고, 채팅방.activeNoticeId 를 새 공지로 바꿀다. */
function apiNoticeCreate_(me, req) {
  requireWorkHoursFor_(me);
  if (!isAdmin_(me)) throw appError_('공지 등록은 관리자만 할 수 있습니다.', 'FORBIDDEN');
  var roomId = normalizeRoomId_(req && req.roomId);
  ensureDefaultRoom_();
  var room = roomRowById_(roomId);
  if (!room) throw appError_('채팅방을 찾을 수 없습니다.', 'NOT_FOUND');
  var title = cleanText_(req && req.title, MAX_NOTICE_TITLE);
  var body = cleanText_(req && req.body, MAX_NOTICE_BODY);
  if (!title) throw appError_('공지 제목을 입력하세요.', 'BAD_REQUEST');
  if (!body) throw appError_('공지 내용을 입력하세요.', 'BAD_REQUEST');
  var nowIso = nowIso_();
  var all = readTable_('NOTICES');
  for (var i = 0; i < all.length; i++) {
    if (String(all[i].roomId) === roomId && noticeStatus_(all[i]) === NOTICE_STATUS.ACTIVE) {
      updateRow_('NOTICES', all[i]._row, { status: NOTICE_STATUS.ARCHIVED, updatedAt: nowIso, updatedBy: me.id });
    }
  }
  var noticeId = newId_('nt', 5);
  while (findNoticeRow_(noticeId)) noticeId = newId_('nt', 5);
  var notifyPush = !(req && (req.notifyPush === false || req.notifyPush === 'N' || req.notifyPush === 'false' || req.notifyPush === 0 || req.notifyPush === '0'));
  var row = {
    noticeId: noticeId, roomId: roomId, title: title, body: body, authorId: me.id, authorName: me.name || '',
    version: 1, status: NOTICE_STATUS.ACTIVE, createdAt: nowIso, updatedAt: nowIso, updatedBy: me.id, notifyPush: notifyPush ? 'Y' : 'N'
  };
  appendRow_('NOTICES', row);
  updateRow_('ROOMS', room._row, { activeNoticeId: noticeId });
  bumpNoticeCache_();
  var recipients = roomActiveMemberIds_(room).filter(function (id) { return String(id) !== String(me.id); });
  if (notifyPush && recipients.length) {
    var roomName = roomDisplayName_(room, me, memberNameMap_());
    var preview = String(body).replace(/\s+/g, ' ').trim();
    if (preview.length > 80) preview = preview.slice(0, 80) + '…';
    notifyMembers_(recipients, { type: 'notice', taskId: roomId, title: '📌 공지 · ' + roomName, body: title + ' — ' + preview, actorId: me.id });
  }
  return { notice: publicNotice_(row), active: publicNotice_(row), roomId: roomId, dataVersion: getDataVersion_() };
}

/** 공지 수정 — 관리자만, version 낙관적 검사(CONFLICT). */
function apiNoticeUpdate_(me, req) {
  requireWorkHoursFor_(me);
  if (!isAdmin_(me)) throw appError_('공지 수정은 관리자만 할 수 있습니다.', 'FORBIDDEN');
  var noticeId = cleanText_(req && req.noticeId, 40);
  var row = findNoticeRow_(noticeId);
  if (!row) throw appError_('공지를 찾을 수 없습니다.', 'NOT_FOUND');
  if (noticeStatus_(row) === NOTICE_STATUS.DELETED) throw appError_('삭제된 공지는 수정할 수 없습니다.', 'BAD_REQUEST');
  var expVer = req && req.version;
  if (expVer === undefined || expVer === null || expVer === '') throw appError_('공지 버전 정보가 필요합니다. 새로고침 후 다시 시도해 주세요.', 'BAD_REQUEST');
  if (Number(expVer) !== Number(row.version || 1)) throw appError_('다른 곳에서 공지가 먼저 수정되었습니다. 새로고침 후 다시 시도해 주세요.', 'CONFLICT');
  var title = (req && req.title !== undefined) ? cleanText_(req.title, MAX_NOTICE_TITLE) : row.title;
  var body = (req && req.body !== undefined) ? cleanText_(req.body, MAX_NOTICE_BODY) : row.body;
  if (!title) throw appError_('공지 제목을 입력하세요.', 'BAD_REQUEST');
  if (!body) throw appError_('공지 내용을 입력하세요.', 'BAD_REQUEST');
  var nowIso = nowIso_();
  updateRow_('NOTICES', row._row, { title: title, body: body, version: Number(row.version || 1) + 1, updatedAt: nowIso, updatedBy: me.id });
  bumpNoticeCache_();
  var updated = findNoticeRow_(noticeId);
  return { notice: publicNotice_(updated), roomId: row.roomId, dataVersion: getDataVersion_() };
}

/** 공지 고정 해제 — 관리자만. active → archived(이력은 남김), 채팅방.activeNoticeId 를 비운다. */
function apiNoticeUnpin_(me, req) {
  requireWorkHoursFor_(me);
  if (!isAdmin_(me)) throw appError_('공지 고정 해제는 관리자만 할 수 있습니다.', 'FORBIDDEN');
  var noticeId = cleanText_(req && req.noticeId, 40);
  var row = findNoticeRow_(noticeId);
  if (!row) throw appError_('공지를 찾을 수 없습니다.', 'NOT_FOUND');
  if (noticeStatus_(row) === NOTICE_STATUS.DELETED) throw appError_('삭제된 공지입니다.', 'BAD_REQUEST');
  var nowIso = nowIso_();
  var changed = false;
  if (noticeStatus_(row) === NOTICE_STATUS.ACTIVE) {
    updateRow_('NOTICES', row._row, { status: NOTICE_STATUS.ARCHIVED, updatedAt: nowIso, updatedBy: me.id });
    changed = true;
  }
  ensureDefaultRoom_();
  var room = roomRowById_(row.roomId);
  if (room && room._row && String(room.activeNoticeId || '') === noticeId) {
    updateRow_('ROOMS', room._row, { activeNoticeId: '' });
    changed = true;
  }
  bumpNoticeCache_();
  return { notice: publicNotice_(findNoticeRow_(noticeId)), active: null, roomId: row.roomId, changed: changed, dataVersion: getDataVersion_() };
}

/** 공지 삭제 — 관리자만. 소프트 삭제(status='deleted')로 이력을 남기고, 고정 중이면 activeNoticeId 를 비운다. */
function apiNoticeDelete_(me, req) {
  requireWorkHoursFor_(me);
  if (!isAdmin_(me)) throw appError_('공지 삭제는 관리자만 할 수 있습니다.', 'FORBIDDEN');
  var noticeId = cleanText_(req && req.noticeId, 40);
  var row = findNoticeRow_(noticeId);
  if (!row) throw appError_('공지를 찾을 수 없습니다.', 'NOT_FOUND');
  var nowIso = nowIso_();
  var changed = false;
  if (noticeStatus_(row) !== NOTICE_STATUS.DELETED) {
    updateRow_('NOTICES', row._row, { status: NOTICE_STATUS.DELETED, updatedAt: nowIso, updatedBy: me.id });
    changed = true;
  }
  ensureDefaultRoom_();
  var room = roomRowById_(row.roomId);
  if (room && room._row && String(room.activeNoticeId || '') === noticeId) {
    updateRow_('ROOMS', room._row, { activeNoticeId: '' });
    changed = true;
  }
  bumpNoticeCache_();
  return { deleted: true, noticeId: noticeId, roomId: row.roomId, changed: changed, dataVersion: getDataVersion_() };
}

/** 주 1회 NAS 백업용 첨부파일 매니페스트 — 관리자 전용·읽기 전용(락 없음).
 *  모든 방(전체·직군·단체·1:1 개인방)과 업무 첨부의 메타데이터를 돌려줘 백업이 빠진 파일 0건을 검증하게 한다.
 *  파일 내용·드라이브 링크·토큰은 포함하지 않는다. */
function apiBackupManifest_(me, req) {
  requireAdmin_(me);
  var memberMap = memberNameMap_();
  var rooms = {};
  readTable_('ROOMS').forEach(function (r) { rooms[String(r.id)] = r; });
  var tasks = {};
  readTable_('TASKS').forEach(function (t) { tasks[String(t.id)] = t; });
  var files = [];
  var totalSize = 0;
  readTable_('FILES').forEach(function (f) {
    var tid = String(f.taskId || '');
    var roomId = '', roomTitle = '', roomType = '', taskId = '', taskTitle = '';
    var room = rooms[tid] || (tid === GROUP_ID ? virtualAllRoom_() : null);
    if (room) {
      roomId = tid;
      roomType = String(room.type || ROOM_TYPES.ALL);
      roomTitle = roomDisplayName_(room, me, memberMap);
    } else {
      taskId = tid;
      var t = tasks[tid];
      taskTitle = t ? String(t.title || '') : '';
      roomType = 'task';
      roomTitle = taskTitle ? ('업무: ' + taskTitle) : '업무';
    }
    var size = Number(f.size || 0);
    totalSize += size;
    files.push({
      fileId: f.id || '', messageId: f.messageId || '', roomId: roomId, roomTitle: roomTitle, roomType: roomType,
      taskId: taskId, taskTitle: taskTitle, fileName: f.name || '', driveFileId: f.driveId || '',
      drivePath: f.drivePath || '', mimeType: f.mime || '', size: size, uploaderId: f.uploaderId || '',
      createdAt: f.createdAt || '', updatedAt: f.updatedAt || f.createdAt || ''
    });
  });
  return {
    generatedAt: nowIso_(), app: APP.CODE, version: APP.VERSION, dataVersion: getDataVersion_(),
    count: files.length, totalSize: totalSize, files: files
  };
}

/* =====================================================================
 * 9.5 업무일지·교적 연동 v1.8.0 (1차 MVP) — 격리된 새 시트 + 새 API
 * ---------------------------------------------------------------------
 *  · 기존 12개 시트(SHEETS)는 열 하나도 바꾸지 않는다. 새 시트는 WORKLOG_SHEETS 로 따로 관리하며
 *    처음 쓰일 때 지연 생성된다. CacheService 스냅샷 캐시에 넣지 않는다(평문 캐시 금지 — 요청 안 메모리 캐시만).
 *  · 상담 상세는 메인 DB 에 절대 넣지 않는다 — ScriptProperty WORKLOG_RESTRICTED_DB_ID 로 지정한
 *    별도 스프레드시트의 「상담상세보안」 시트에만 저장한다. 설정이 없거나 권한이 없으면 fail-closed.
 *  · 감사로그 meta_json 에는 상담 상세·성도 이름 같은 자유 문자열을 넣지 않는다(식별자·개수만).
 *  · 2026-12-31 사용자 확정 정책 4가지:
 *      1) 교구·속회 이동 전(조직 스냅샷이 현재 조직과 다름) 과거 목회이력은 담임목사·행정목사만 열람.
 *         이전 교구 담당자·일반 교역자·직원은 거부(NOT_FOUND_OR_DENIED), 목록에서도 제외.
 *      2) 결재 완료된 일지를 수정해도 기존 결재 기록은 유지(approval_preserved: true) · version+1 · 사유 · 감사 UPDATE.
 *      3) 감사로그·백업 보존 기간 3년(1095일) — WORKLOG_POLICY.
 *      4) 교적 고유번호 member_id 는 서버가 발급하는 불변 PK(M-000001…) — 이름으로 대체·자동 매칭하지 않는다.
 * ===================================================================== */

var WORKLOG_VERSION = '1.8.0';
var WORKLOG_POLICY = {
  RETENTION_YEARS: 3,
  RETENTION_DAYS: 1095,
  PAST_HISTORY_ROLES: ['담임목사', '행정목사'],
  NAME_AS_KEY: false,
  APPROVED_EDIT_KEEPS_APPROVAL: true
};
var WORKLOG_STATUS = { DRAFT: 'DRAFT', SUBMITTED: 'SUBMITTED', DELETED: 'DELETED' };
var WORKLOG_ACTIVE = 'ACTIVE';
var WORKLOG_CANCELLED = 'CANCELLED';
var WORKLOG_PROGRESS = ['예정', '진행중', '완료', '보류'];
var WORKLOG_TYPES = ['일반업무', '심방', '전화', '상담', '입원·회복', '경조사', '새가족'];
var PASTORAL_CATEGORIES = ['심방', '전화', '상담', '입원·회복', '경조사', '새가족'];
var WORKLOG_LIMITS = {
  ITEMS: 20, CONTENT: 1000, SHORT: 200, SUMMARY: 500, DETAIL: 5000, REASON: 300,
  MEMBERS_PER_ITEM: 10, AUDIT_DEFAULT: 100, AUDIT_MAX: 300, SEARCH_MAX: 30
};
var WORKLOG_RESTRICTED_SHEET = '상담상세보안';
var WORKLOG_RESTRICTED_COLS = ['history_id', 'detail_text', 'allowed_user_ids', 'updated_at', 'updated_by'];

var WORKLOG_SHEETS = {
  CRM: { name: '교적', cols: ['member_id', 'name', 'gender', 'relation', 'member_type', 'age', 'title', 'title_raw', 'title_tags', 'grand_parish', 'parish', 'cell', 'affiliation_year', 'household_head', 'status', 'updated_at'] },
  WORKLOGS: { name: '업무일지', cols: ['worklog_id', 'author_id', 'work_date', 'dept', 'parish', 'status', 'version', 'created_at', 'submitted_at', 'deleted_at', 'delete_reason', 'idempotency_key'] },
  ITEMS: { name: '업무일지항목', cols: ['item_id', 'worklog_id', 'work_type', 'content', 'progress_status', 'is_incomplete', 'next_schedule', 'coop_request', 'updated_at'] },
  LINKS: { name: '일지교적연결', cols: ['link_id', 'worklog_id', 'item_id', 'member_id', 'history_id', 'record_type', 'status', 'created_at'] },
  HISTORY: { name: '목회이력', cols: ['history_id', 'member_id', 'item_id', 'occurred_date', 'pastor_id', 'category', 'public_summary', 'follow_up_date', 'org_grand_parish_snapshot', 'org_parish_snapshot', 'org_cell_snapshot', 'org_year_snapshot', 'status', 'version', 'updated_at'] },
  AUDIT: { name: '감사로그', cols: ['audit_id', 'actor_id', 'action', 'target_type', 'target_id', 'result', 'reason', 'meta_json', 'created_at'] },
  SCOPES: { name: '일지권한', cols: ['user_id', 'grand_parishes', 'parishes', 'cells', 'depts', 'view_all', 'view_past_history', 'delegated_member_ids', 'updated_at', 'updated_by'] },
  // v1.8.1: 본인 담당 부서·교구(표시 이름 전용 — 열람 권한과 무관 · 권한 필드는 거부)
  PROFILE: { name: '일지표시설정', cols: ['user_id', 'display_dept', 'display_parish', 'updated_at', 'updated_by'] },
  REVISIONS: { name: '일지버전', cols: ['revision_id', 'worklog_id', 'version', 'reason', 'author_id', 'snapshot_json', 'created_at'] },
  IDEMPOTENCY: { name: '일지요청키', cols: ['idempotency_key', 'user_id', 'action', 'payload_hash', 'worklog_id', 'result_json', 'created_at'] },
  APPROVALS: { name: '결재', cols: ['approval_id', 'target_type', 'target_id', 'approver_id', 'status', 'reason', 'decided_at', 'updated_at'] }
};

var _wlTableCache = {};   // 요청 안에서만 쓰는 메모리 캐시 — CacheService(스냅샷)에는 넣지 않는다
var _wlTx = null;         // 진행 중인 쓰기 트랜잭션(보상 롤백용 undo 목록)

/* ---------- 9.5.1 작은 도우미 ---------- */
function wlParseList_(value) {
  var s = String(value == null ? '' : value).trim();
  if (!s) return [];
  if (s.charAt(0) === '[') {
    try {
      var arr = JSON.parse(s);
      if (!Array.isArray(arr)) return [];
      var out0 = [];
      for (var i = 0; i < arr.length; i++) { var t0 = String(arr[i] == null ? '' : arr[i]).trim(); if (t0) out0.push(t0); }
      return out0;
    } catch (e) { return []; }
  }
  return s.split(',').map(function (x) { return String(x).trim(); }).filter(function (x) { return !!x; });
}

function wlListHas_(list, value) {
  var v = String(value == null ? '' : value).trim();
  if (!v) return false;
  for (var i = 0; i < (list || []).length; i++) if (String(list[i]).trim() === v) return true;
  return false;
}

function wlCleanDetail_(value, max) {
  var s = String(value == null ? '' : value).replace(/\u0000/g, '').trim();
  if (max && s.length > max) s = s.slice(0, max);
  return s;
}

function wlIsEmptyFlag_(v) {
  if (v === true) return true;
  var s = String(v == null ? '' : v).trim().toUpperCase();
  return s === 'Y' || s === 'TRUE' || s === '1' || s === 'YES' || s === 'ON';
}

function wlHash_(str) {
  var s = String(str == null ? '' : str);
  var h1 = 0x811c9dc5, h2 = 0x01000193;
  for (var i = 0; i < s.length; i++) {
    var c = s.charCodeAt(i);
    h1 = (h1 ^ c) >>> 0; h1 = Math.imul(h1, 0x01000193) >>> 0;
    h2 = (h2 + c * 31) >>> 0;
  }
  return ('00000000' + h1.toString(16)).slice(-8) + ('00000000' + h2.toString(16)).slice(-8) + '-' + s.length;
}

/* ---------- 9.5.2 격리된 새 시트 입출력 (CacheService 미사용 · 트랜잭션 보상 롤백) ---------- */
function wlSheetOf_(key) {
  var def = WORKLOG_SHEETS[key];
  if (_sheetCache[def.name]) return _sheetCache[def.name];
  var ss = ss_();
  var sh = ss.getSheetByName(def.name);
  if (!sh) {
    sh = ss.insertSheet(def.name);
    sh.getRange(1, 1, 1, def.cols.length).setValues([def.cols]);
    try { sh.setFrozenRows(1); } catch (e) { /* ignore */ }
    _sheetChecked[def.name] = true;
    _sheetCache[def.name] = sh;
    return sh;
  }
  if (_sheetChecked[def.name] !== true) {
    var lastCol = 0;
    try { lastCol = sh.getLastColumn(); } catch (e2) { lastCol = def.cols.length; }
    if (lastCol === 0) {
      sh.getRange(1, 1, 1, def.cols.length).setValues([def.cols]);
    } else if (lastCol < def.cols.length) {
      var header = sh.getRange(1, 1, 1, lastCol).getValues()[0];
      for (var c = 0; c < def.cols.length; c++) {
        if (String(header[c] || '').trim() !== def.cols[c]) sh.getRange(1, c + 1).setValue(def.cols[c]);
      }
    }
    _sheetChecked[def.name] = true;
  }
  _sheetCache[def.name] = sh;
  return sh;
}

function wlRead_(key) {
  if (_wlTableCache[key]) return _wlTableCache[key];
  var def = WORKLOG_SHEETS[key];
  var sh = wlSheetOf_(key);
  var rows = [];
  var last = 0;
  try { last = sh.getLastRow(); } catch (e0) { last = 0; }
  if (last >= 2) {
    var values = sh.getRange(2, 1, last - 1, def.cols.length).getValues();
    for (var i = 0; i < values.length; i++) {
      var o = { _row: i + 2 };
      var empty = true;
      for (var c = 0; c < def.cols.length; c++) {
        var v = values[i][c];
        if (v instanceof Date) v = toIsoKst_(v);
        if (v === null || v === undefined) v = '';
        o[def.cols[c]] = v;
        if (v !== '') empty = false;
      }
      if (!empty) rows.push(o);
    }
  }
  _wlTableCache[key] = rows;
  return rows;
}

function wlInvalidate_(key) { delete _wlTableCache[key]; }

function wlRowFromObj_(def, obj) {
  return def.cols.map(function (c) {
    var v = obj[c];
    return (v === undefined || v === null) ? '' : v;
  });
}

function wlWriteAppend_(key, obj) {
  __dirtyExec = true;
  var def = WORKLOG_SHEETS[key];
  var sh = wlSheetOf_(key);
  var row = wlRowFromObj_(def, obj);
  var nextRow = sh.getLastRow() + 1;
  sh.appendRow(row);
  obj._row = nextRow;
  wlInvalidate_(key);
  if (_wlTx) _wlTx.undo.push({ type: 'deleteRow', key: key, row: nextRow });
  return obj;
}

function wlWriteUpdate_(key, rowIndex, patch) {
  __dirtyExec = true;
  var def = WORKLOG_SHEETS[key];
  var sh = wlSheetOf_(key);
  var current = sh.getRange(rowIndex, 1, 1, def.cols.length).getValues()[0];
  var merged = [];
  for (var c = 0; c < def.cols.length; c++) {
    var name = def.cols[c];
    var v = Object.prototype.hasOwnProperty.call(patch, name) ? patch[name] : current[c];
    merged.push(v === undefined || v === null ? '' : v);
  }
  sh.getRange(rowIndex, 1, 1, def.cols.length).setValues([merged]);
  wlInvalidate_(key);
  if (_wlTx) _wlTx.undo.push({ type: 'restoreRow', key: key, row: rowIndex, values: current });
  return merged;
}

function wlWriteDeleteRow_(key, rowIndex) {
  __dirtyExec = true;
  var def = WORKLOG_SHEETS[key];
  var sh = wlSheetOf_(key);
  var current = sh.getRange(rowIndex, 1, 1, def.cols.length).getValues()[0];
  sh.deleteRow(rowIndex);
  wlInvalidate_(key);
  if (_wlTx) _wlTx.undo.push({ type: 'appendValues', key: key, values: current });
  return true;
}

function wlTxBegin_() { return { undo: [] }; }

function wlTxRollback_(tx) {
  if (!tx || !tx.undo) return;
  var items = tx.undo.splice(0).reverse();
  for (var i = 0; i < items.length; i++) {
    var u = items[i];
    try {
      if (u.type === 'deleteRow') {
        var sh = wlSheetOf_(u.key);
        if (u.row >= 2 && u.row <= sh.getLastRow()) sh.deleteRow(u.row);
        wlInvalidate_(u.key);
      } else if (u.type === 'restoreRow') {
        var sh2 = wlSheetOf_(u.key);
        sh2.getRange(u.row, 1, 1, u.values.length).setValues([u.values]);
        wlInvalidate_(u.key);
      } else if (u.type === 'appendValues') {
        var sh3 = wlSheetOf_(u.key);
        sh3.appendRow(u.values);
        wlInvalidate_(u.key);
      } else if (u.type === 'deleteRestrictedRow') {
        var rsh = wlRestrictedSheet_(wlRestrictedSs_());
        if (rsh && u.row >= 2 && u.row <= rsh.getLastRow()) rsh.deleteRow(u.row);
      } else if (u.type === 'restoreRestricted') {
        var rsh2 = wlRestrictedSheet_(wlRestrictedSs_());
        if (rsh2) rsh2.getRange(u.row, 1, 1, u.values.length).setValues([u.values]);
      } else if (u.type === 'appendRestricted') {
        var rsh3 = wlRestrictedSheet_(wlRestrictedSs_());
        if (rsh3) rsh3.appendRow(u.values);
      }
    } catch (eRollback) { /* 보상 실패는 무시하고 다음 항목 계속 */ }
  }
  _wlTableCache = {};
}

/* ---------- 9.5.3 상담 상세 제한 저장소(별도 스프레드시트 · fail-closed) ---------- */
function wlRestrictedSs_() {
  var id = getProp_('WORKLOG_RESTRICTED_DB_ID');
  if (!id) return null;
  try { return SpreadsheetApp.openById(id); } catch (e) { return null; }
}

function wlRestrictedSheet_(ss) {
  if (!ss) return null;
  var sh = ss.getSheetByName(WORKLOG_RESTRICTED_SHEET);
  if (!sh) {
    sh = ss.insertSheet(WORKLOG_RESTRICTED_SHEET);
    sh.getRange(1, 1, 1, WORKLOG_RESTRICTED_COLS.length).setValues([WORKLOG_RESTRICTED_COLS]);
    try { sh.setFrozenRows(1); } catch (e) { /* ignore */ }
  }
  return sh;
}

function wlReadRestricted_(historyId) {
  var ss = wlRestrictedSs_();
  if (!ss) return null;
  var sh = wlRestrictedSheet_(ss);
  if (!sh) return null;
  var last = 0;
  try { last = sh.getLastRow(); } catch (e0) { last = 0; }
  if (last < 2) return null;
  var vals = sh.getRange(2, 1, last - 1, WORKLOG_RESTRICTED_COLS.length).getValues();
  for (var i = 0; i < vals.length; i++) {
    if (String(vals[i][0]) === String(historyId)) {
      return {
        _row: i + 2, history_id: String(vals[i][0]),
        detail_text: String(vals[i][1] == null ? '' : vals[i][1]),
        allowed_user_ids: String(vals[i][2] == null ? '' : vals[i][2]),
        updated_at: String(vals[i][3] == null ? '' : vals[i][3]),
        updated_by: String(vals[i][4] == null ? '' : vals[i][4])
      };
    }
  }
  return null;
}

/** 상담 상세 저장 — 제한 저장소가 없으면 예외(fail-closed, 메인 시트로 절대 대체하지 않는다). */
function wlPutDetail_(historyId, detailText, allowedUserIds, actorId) {
  var ss = wlRestrictedSs_();
  if (!ss) throw appError_('상담 상세 저장소가 설정되지 않아 상담 상세를 저장할 수 없습니다.', 'DETAIL_UNAVAILABLE');
  var sh = wlRestrictedSheet_(ss);
  if (!sh) throw appError_('상담 상세 저장소를 열 수 없어 저장할 수 없습니다.', 'DETAIL_UNAVAILABLE');
  var text = wlCleanDetail_(detailText, WORKLOG_LIMITS.DETAIL);
  if (!text) return false;
  var nowIso = nowIso_();
  var allowedJson = JSON.stringify((allowedUserIds || []).map(String));
  var existing = wlReadRestricted_(historyId);
  if (existing) {
    var prev = [existing.history_id, existing.detail_text, existing.allowed_user_ids, existing.updated_at, existing.updated_by];
    if (_wlTx) _wlTx.undo.push({ type: 'restoreRestricted', row: existing._row, values: prev });
    sh.getRange(existing._row, 1, 1, WORKLOG_RESTRICTED_COLS.length).setValues([[historyId, text, allowedJson, nowIso, String(actorId)]]);
  } else {
    var rowNum = sh.getLastRow() + 1;
    sh.appendRow([historyId, text, allowedJson, nowIso, String(actorId)]);
    if (_wlTx) _wlTx.undo.push({ type: 'deleteRestrictedRow', row: rowNum });
  }
  return true;
}

function wlDeleteDetail_(historyId) {
  var ss = wlRestrictedSs_();
  if (!ss) return false;
  var sh = wlRestrictedSheet_(ss);
  if (!sh) return false;
  var ex = wlReadRestricted_(historyId);
  if (!ex) return false;
  if (_wlTx) _wlTx.undo.push({ type: 'appendRestricted', values: [ex.history_id, ex.detail_text, ex.allowed_user_ids, ex.updated_at, ex.updated_by] });
  sh.deleteRow(ex._row);
  return true;
}

/** 편집기에서 한 번 실행: 상담 상세 전용 스프레드시트를 만들고 WORKLOG_RESTRICTED_DB_ID 를 설정한다. */
function setupWorklogRestrictedDb() {
  var existing = getProp_('WORKLOG_RESTRICTED_DB_ID');
  if (existing) throw new Error('이미 상담 상세 제한 저장소가 설정되었습니다 (WORKLOG_RESTRICTED_DB_ID=' + existing + ').');
  var ss = SpreadsheetApp.create('업무일지 상담상세 보안 DB');
  wlRestrictedSheet_(ss);
  setProp_('WORKLOG_RESTRICTED_DB_ID', ss.getId());
  console.log('상담 상세 제한 저장소 생성: ' + ss.getId());
  return ss.getId();
}

/* ---------- 9.5.4 교적(가상 데이터·실데이터는 별도 승인 후 이관) ---------- */
function wlNormalizeTitleRaw_(raw) {
  var s = cleanText_(raw, 60);
  if (!s) return { title: '', tags: '' };
  var tags = [];
  var stripped = s.replace(/\(([^)]*)\)/g, function (_, inner) {
    String(inner).split(/[\/,·\s]+/).forEach(function (t) { if (t) tags.push(t); });
    return '';
  });
  var m = /^(.*?)(속장|반장|회장|부회장|총무|부장|팀장|구역장)$/.exec(stripped);
  var title = stripped;
  if (m && m[1]) { title = m[1]; tags.push(m[2]); }
  return { title: cleanText_(title, 40), tags: tags.join(',') };
}

function wlMembers_() { return wlRead_('CRM'); }

function wlFindMember_(memberId) {
  var id = String(memberId == null ? '' : memberId).trim();
  if (!id) return null;
  var rows = wlMembers_();
  for (var i = 0; i < rows.length; i++) if (String(rows[i].member_id).trim() === id) return rows[i];
  return null;
}

function wlMemberActive_(m) {
  if (!m) return false;
  var s = String(m.status == null ? '' : m.status).trim().toUpperCase();
  if (!s) return true;
  return !(s === 'INACTIVE' || s === 'N' || s === 'RETIRED' || s === '이명' || s === '이탈' || s === '제적' || s === '사망' || s === '퇴원');
}

/** 성도 검색·화면 표시용 최소 정보 — 민감 개인정보(생일·연락처·주소·가족관계 등)는 내보내지 않는다. */
function wlPublicMember_(m) {
  if (!m) return null;
  var norm = wlNormalizeTitleRaw_(m.title_raw || '');
  return {
    member_id: String(m.member_id),
    name: m.name || '',
    title: m.title || norm.title || '',
    title_tags: m.title_tags || norm.tags || '',
    grand_parish: m.grand_parish || '',
    parish: m.parish || '',
    cell: m.cell || '',
    affiliation_year: String(m.affiliation_year || ''),
    status: m.status || ''
  };
}

/** 서버가 순번 고유번호(M-000001…)를 발급한다. 이름은 절대 키로 쓰지 않는다. */
function wlNextMemberId_() {
  var rows = wlMembers_();
  var max = 0;
  for (var i = 0; i < rows.length; i++) {
    var mm = /^M-(\d{6,})$/.exec(String(rows[i].member_id || '').trim());
    if (mm) { var n = parseInt(mm[1], 10); if (n > max) max = n; }
  }
  return 'M-' + ('000000' + (max + 1)).slice(-6);
}

/** 교적 1건 등록/갱신. member_id 는 불변 PK — 이미 있으면 그 행의 내용만 갱신하고 번호는 바꾸지 않는다. */
function wlRegisterMember_(input, actorId) {
  input = input || {};
  var name = cleanText_(input.name, 40);
  if (!name) throw appError_('성도 이름(name)이 필요합니다.', 'BAD_REQUEST');
  var givenId = cleanText_(input.member_id || input.memberId, 40);
  var rows = wlMembers_();
  var existing = null;
  if (givenId) {
    for (var i = 0; i < rows.length; i++) if (String(rows[i].member_id).trim() === givenId) { existing = rows[i]; break; }
  } else {
    // member_id 가 없으면 이름이 같아도 새 고유번호를 발급한다(동명이인을 이름으로 합치지 않는다).
    givenId = wlNextMemberId_();
  }
  var titleRaw = cleanText_(input.title_raw || input.titleRaw || '', 60);
  var norm = wlNormalizeTitleRaw_(titleRaw);
  var title = cleanText_(input.title, 40) || norm.title;
  var titleTags = Array.isArray(input.title_tags) ? input.title_tags.join(',') : cleanText_(input.title_tags, 80);
  if (!titleTags) titleTags = norm.tags;
  var fields = {
    name: name,
    gender: cleanText_(input.gender, 10),
    relation: cleanText_(input.relation, 20),
    member_type: cleanText_(input.member_type || input.memberType, 20),
    age: cleanText_(input.age, 10),
    title: title,
    title_raw: titleRaw || title,
    title_tags: titleTags,
    grand_parish: cleanText_(input.grand_parish || input.grandParish, 40),
    parish: cleanText_(input.parish, 40),
    cell: cleanText_(input.cell, 40),
    affiliation_year: cleanText_(input.affiliation_year || input.affiliationYear, 10) || String(kstInfo_(new Date()).y),
    household_head: cleanText_(input.household_head || input.householdHead, 40),
    status: cleanText_(input.status, 20) || 'ACTIVE',
    updated_at: nowIso_()
  };
  if (existing) {
    wlWriteUpdate_('CRM', existing._row, fields);
    return wlFindMember_(existing.member_id);
  }
  var row = { member_id: givenId };
  for (var k in fields) if (Object.prototype.hasOwnProperty.call(fields, k)) row[k] = fields[k];
  wlWriteAppend_('CRM', row);
  return row;
}

/** 편집기에서 교적 JSON 배열 일괄 등록(가상 데이터 시험용). member_id 없는 행은 서버가 차례로 발급한다. */
function worklogImportMembers(rows) {
  if (typeof rows === 'string') rows = JSON.parse(rows);
  if (!Array.isArray(rows)) throw new Error('rows 배열이 필요합니다.');
  var created = [], updated = [];
  _wlTx = wlTxBegin_();
  try {
    for (var i = 0; i < rows.length; i++) {
      var before = wlRead_('CRM').length;
      var m = wlRegisterMember_(rows[i], 'import');
      if (wlRead_('CRM').length > before) created.push(m.member_id); else updated.push(m.member_id);
    }
    _wlTx = null;
  } catch (e) {
    wlTxRollback_(_wlTx); _wlTx = null; throw e;
  }
  return JSON.stringify({ created: created, updated: updated, total: wlRead_('CRM').length });
}

/* ---------- 9.5.5 권한 범위 · 정책 1(과거 이력) ---------- */
function wlScopeOf_(me) {
  var rows = wlRead_('SCOPES');
  var row = null;
  for (var i = 0; i < rows.length; i++) {
    if (String(rows[i].user_id) === String(me.id)) { row = rows[i]; break; }
  }
  var admin = isAdmin_(me);
  return {
    userId: String(me.id),
    admin: admin,
    viewAll: admin || (!!row && isY_(row.view_all)),
    viewPastHistory: !!row && isY_(row.view_past_history),
    grandParishes: row ? wlParseList_(row.grand_parishes) : [],
    parishes: row ? wlParseList_(row.parishes) : [],
    cells: row ? wlParseList_(row.cells) : [],
    depts: row ? wlParseList_(row.depts) : [],
    delegatedMemberIds: row ? wlParseList_(row.delegated_member_ids) : [],
    hasRow: !!row
  };
}

/** 담임목사·행정목사만 이동 전(이전 조직 스냅샷) 목회이력을 볼 수 있다(정책 1). */
function wlPastorRole_(me, scope) {
  var r = String((me && me.role) || '').replace(/\s+/g, '');
  if (r.indexOf('담임목사') >= 0) return '담임목사';
  if (r.indexOf('행정목사') >= 0) return '행정목사';
  if (scope && scope.viewPastHistory) return '위임';
  return '';
}

function wlCanViewPastHistory_(me, scope) { return !!wlPastorRole_(me, scope); }

function wlCanViewMember_(scope, member) {
  if (!member) return false;
  if (scope.viewAll) return true;
  if (wlListHas_(scope.delegatedMemberIds, member.member_id)) return true;
  if (wlListHas_(scope.grandParishes, member.grand_parish)) return true;
  if (wlListHas_(scope.parishes, member.parish)) return true;
  if (wlListHas_(scope.cells, member.cell)) return true;
  return false;
}

function wlCanViewWorklog_(scope, wl) {
  if (!wl) return false;
  if (String(wl.author_id) === scope.userId) return true;
  if (String(wl.status) === WORKLOG_STATUS.DRAFT) return false;   // 임시저장은 작성자만
  if (scope.viewAll) return true;
  if (wlListHas_(scope.depts, wl.dept)) return true;
  if (wlListHas_(scope.parishes, wl.parish)) return true;
  return false;
}

function wlHistoryIsPastOrg_(h, member) {
  if (!h || !member) return false;
  return String(h.org_grand_parish_snapshot || '') !== String(member.grand_parish || '') ||
    String(h.org_parish_snapshot || '') !== String(member.parish || '') ||
    String(h.org_cell_snapshot || '') !== String(member.cell || '') ||
    String(h.org_year_snapshot || '') !== String(member.affiliation_year || '');
}

function wlCanViewHistory_(me, scope, h, member) {
  if (!h || !member) return false;
  if (wlHistoryIsPastOrg_(h, member) && !wlCanViewPastHistory_(me, scope)) return false;
  return wlCanViewMember_(scope, member);
}

function wlResolveOrg_(me, scope, req) {
  var deptIn = cleanText_(req && req.dept, 60);
  var parishIn = cleanText_(req && req.parish, 60);
  var prof = wlProfileOf_(me && me.id);   // v1.8.1: 본인 표시 이름(권한 아님) — 비어 있으면 일지권한 값으로 대체
  var dept = '';
  if (deptIn && (scope.viewAll || wlListHas_(scope.depts, deptIn) || (prof.dept && deptIn === prof.dept))) dept = deptIn;
  else if (prof.dept) dept = prof.dept;
  else if (scope.depts.length) dept = scope.depts[0];
  else dept = groupLabel_(memberGroup_(me)) || '';
  var parish = '';
  if (parishIn && (scope.viewAll || wlListHas_(scope.parishes, parishIn) || (prof.parish && parishIn === prof.parish))) parish = parishIn;
  else if (prof.parish) parish = prof.parish;
  else if (scope.parishes.length) parish = scope.parishes[0];
  return { dept: dept, parish: parish };
}

function wlContext_(me, scope) {
  var org = wlResolveOrg_(me, scope, {});
  var prof = wlProfileOf_(me && me.id);
  return {
    today: todayKst_(),
    author_name: me.name || '',
    org: org,
    my_dept: prof.dept,
    my_parish: prof.parish,
    view_all: scope.viewAll,
    parishes: scope.parishes.slice(),
    depts: scope.depts.slice(),
    past_history_role: wlPastorRole_(me, scope),
    can_view_past_history: wlCanViewPastHistory_(me, scope),
    retention_years: WORKLOG_POLICY.RETENTION_YEARS,
    retention_days: WORKLOG_POLICY.RETENTION_DAYS
  };
}

/* ---------- 9.5.5-B v1.8.1 일지권한 관리자 편집 · 본인 담당 부서·교구(표시) ----------
 *  · 일지권한(SCOPES) 조회·수정은 관리자(isAdmin='Y')만 — worklog.scopes.list / worklog.scopes.update.
 *    view_all·view_past_history 부여도 관리자만 가능하고, 변경은 감사로그(SCOPE_UPDATE · before/after diff)에 남긴다.
 *  · 본인 담당 부서·교구(profile.assignment.get / profile.assignment.update)는 「표시 이름」만 바꾼다 —
 *    성도 검색·열람 범위(일지권한)는 넓히지 않는다(권한 필드를 보내면 FORBIDDEN).
 *  · SCOPES·PROFILE 모두 CacheService 스냅샷 캐시에 넣지 않는다(요청 안 _wlTableCache 만). */
var WL_SCOPE_LIMITS = { ITEMS: 40, ITEM_LEN: 40, PROFILE_LEN: 40 };
var WL_SCOPE_BROAD_DEPTS = ['교역자', '사무직원', '관리직원'];
var WL_SCOPE_FIELDS = ['grand_parishes', 'parishes', 'cells', 'depts', 'delegated_member_ids', 'view_all', 'view_past_history'];
var WL_PROFILE_FORBIDDEN_KEYS = ['view_all', 'viewAll', 'view_past_history', 'viewPastHistory', 'grand_parishes', 'grandParishes', 'parishes', 'cells', 'depts', 'delegated_member_ids', 'delegatedMemberIds', 'scope', 'scopes', 'memberId', 'member_id', 'userId', 'user_id', 'targetId', 'id'];

function wlRequireScopeAdmin_(me) {
  if (!isAdmin_(me)) throw appError_('관리자만 할 수 있는 작업입니다.', 'FORBIDDEN');
  return me;
}

/** 일지권한 목록 입력 정규화 — 쉼표(또는 배열) 구분 · 앞뒤 공백 제거 · 중복 제거 · 제어문자/수식 주입 거부. */
function wlScopeListInput_(raw, label) {
  var arr;
  if (Array.isArray(raw)) arr = raw;
  else arr = String(raw == null ? '' : raw).split(/[,，\n]/);
  var out = [], seen = {};
  for (var i = 0; i < arr.length; i++) {
    var rawS = String(arr[i] == null ? '' : arr[i]).trim();
    if (!rawS) continue;
    if (/[\u0000-\u001F\u007F]/.test(rawS)) throw appError_(label + '에 사용할 수 없는 제어문자가 들어 있습니다.', 'BAD_REQUEST');
    var s = rawS.replace(/[ \u00A0]+/g, ' ');
    if (/^[=+\-@]/.test(s)) throw appError_(label + '은(는) =, +, -, @ 로 시작할 수 없습니다.', 'BAD_REQUEST');
    if (s.length > WL_SCOPE_LIMITS.ITEM_LEN) throw appError_(label + ' 항목은 ' + WL_SCOPE_LIMITS.ITEM_LEN + '자까지입니다.', 'BAD_REQUEST');
    if (!seen[s]) { seen[s] = true; out.push(s); }
    if (out.length > WL_SCOPE_LIMITS.ITEMS) throw appError_(label + '은(는) 최대 ' + WL_SCOPE_LIMITS.ITEMS + '개까지입니다.', 'BAD_REQUEST');
  }
  return out.join(',');
}

/** 위임 성도 ID 목록 — 교적 고유번호 형식(영문·숫자·_·-)만. */
function wlScopeMemberIdsInput_(raw) {
  var list = wlScopeListInput_(raw, '위임 성도').split(',').filter(function (x) { return !!x; });
  for (var i = 0; i < list.length; i++) {
    if (!/^[A-Za-z0-9_-]{1,40}$/.test(list[i])) throw appError_('위임 성도 번호 형식이 올바르지 않습니다.', 'BAD_REQUEST');
  }
  return list.join(',');
}

function wlScopeFlagInput_(raw, cur) {
  if (raw === undefined) return cur;
  if (raw === null || raw === '') return 'N';
  return wlIsEmptyFlag_(raw) ? 'Y' : 'N';
}

function wlScopeNormalizeRow_(row) {
  return {
    grand_parishes: row ? wlParseList_(row.grand_parishes) : [],
    parishes: row ? wlParseList_(row.parishes) : [],
    cells: row ? wlParseList_(row.cells) : [],
    depts: row ? wlParseList_(row.depts) : [],
    delegated_member_ids: row ? wlParseList_(row.delegated_member_ids) : [],
    view_all: !!row && isY_(row.view_all),
    view_past_history: !!row && isY_(row.view_past_history),
    has_row: !!row,
    updated_at: row ? String(row.updated_at || '') : '',
    updated_by: row ? String(row.updated_by || '') : ''
  };
}

/** 담당 부서(depts)에 직군 공통 라벨(교역자·사무직원·관리직원)이 들어 있으면 안내 — 저장은 막지 않는다. */
function wlScopeWarnings_(scope) {
  var out = [];
  var broad = [];
  (scope.depts || []).forEach(function (d) {
    var s = String(d);
    if (WL_SCOPE_BROAD_DEPTS.indexOf(s) >= 0 && broad.indexOf(s) < 0) broad.push(s);
  });
  if (broad.length) {
    out.push({
      code: 'DEPT_BROAD_GROUP', field: 'depts', value: broad.join(','),
      message: '「' + broad.join('·') + '」는 직군 공통 라벨이라 그 직군의 일지 전체가 보입니다. 교구별로 나누려면 비워 두세요.'
    });
  }
  return out;
}

function wlScopeEntry_(m, row, prof) {
  var scope = wlScopeNormalizeRow_(row);
  return {
    user_id: String(m.id), name: m.name || '', role: m.role || '',
    dept: groupLabel_(memberGroup_(m)) || '', group: memberGroup_(m),
    is_admin: isAdmin_(m), active: isActive_(m),
    display_dept: prof ? String(prof.dept || '') : '', display_parish: prof ? String(prof.parish || '') : '',
    scope: scope, warnings: wlScopeWarnings_(scope)
  };
}

/** 교적에서 대교구·교구·속회 선택 칩 후보(서로 다른 값)를 뽑는다. 교적이 비어 있으면 빈 배열. */
function wlScopeOptionsFromCrm_() {
  var out = { grand_parishes: [], parishes: [], cells: [] };
  var seen = { grand_parishes: {}, parishes: {}, cells: {} };
  wlMembers_().forEach(function (m) {
    var pairs = [['grand_parishes', m.grand_parish], ['parishes', m.parish], ['cells', m.cell]];
    for (var i = 0; i < pairs.length; i++) {
      var k = pairs[i][0], v = String(pairs[i][1] == null ? '' : pairs[i][1]).trim();
      if (v && !seen[k][v]) { seen[k][v] = true; out[k].push(v); }
    }
  });
  out.grand_parishes.sort(); out.parishes.sort(); out.cells.sort();
  return out;
}

/* ----- 본인 담당 부서·교구(표시) 저장소 — 별도 시트(일지표시설정) · 읽기 경로에서는 시트를 만들지 않는다 ----- */
function wlProfileRows_() {
  if (_wlTableCache.PROFILE) return _wlTableCache.PROFILE;
  var def = WORKLOG_SHEETS.PROFILE;
  var sh = null;
  try { sh = ss_().getSheetByName(def.name); } catch (e0) { sh = null; }
  if (!sh) { _wlTableCache.PROFILE = []; return []; }
  var rows = [];
  var last = 0;
  try { last = sh.getLastRow(); } catch (e1) { last = 0; }
  if (last >= 2) {
    var values = sh.getRange(2, 1, last - 1, def.cols.length).getValues();
    for (var i = 0; i < values.length; i++) {
      var o = { _row: i + 2 };
      var empty = true;
      for (var c = 0; c < def.cols.length; c++) {
        var v = values[i][c];
        if (v instanceof Date) v = toIsoKst_(v);
        if (v === null || v === undefined) v = '';
        o[def.cols[c]] = v;
        if (v !== '') empty = false;
      }
      if (!empty) rows.push(o);
    }
  }
  _wlTableCache.PROFILE = rows;
  return rows;
}

function wlProfileOf_(userId) {
  var uid = String(userId == null ? '' : userId).trim();
  if (!uid) return { user_id: '', dept: '', parish: '', has_row: false, updated_at: '' };
  var rows = wlProfileRows_();
  for (var i = 0; i < rows.length; i++) {
    if (String(rows[i].user_id) === uid) {
      return { user_id: uid, dept: String(rows[i].display_dept || ''), parish: String(rows[i].display_parish || ''), has_row: true, updated_at: String(rows[i].updated_at || '') };
    }
  }
  return { user_id: uid, dept: '', parish: '', has_row: false, updated_at: '' };
}

function wlProfileLabelInput_(raw, label) {
  var rawS = String(raw == null ? '' : raw).trim();
  if (!rawS) return '';
  if (/[\u0000-\u001F\u007F]/.test(rawS)) throw appError_(label + '에 사용할 수 없는 제어문자가 들어 있습니다.', 'BAD_REQUEST');
  var s = rawS.replace(/[ \u00A0]+/g, ' ');
  if (/^[=+\-@]/.test(s)) throw appError_(label + '은(는) =, +, -, @ 로 시작할 수 없습니다.', 'BAD_REQUEST');
  if (s.length > WL_SCOPE_LIMITS.PROFILE_LEN) throw appError_(label + '은(는) ' + WL_SCOPE_LIMITS.PROFILE_LEN + '자까지입니다.', 'BAD_REQUEST');
  return s;
}

/** 감사로그 SCOPE_UPDATE — before/after JSON diff (성도 이름·상담 상세 없음 · 조직 라벨·플래그만). */
function wlAuditScopeUpdate_(actorId, targetId, before, after, changed) {
  var meta = { before: before, after: after, changed: changed || [] };
  var row = {
    audit_id: newId_('au_', 8), actor_id: String(actorId || ''), action: 'SCOPE_UPDATE', target_type: 'SCOPE',
    target_id: String(targetId || ''), result: 'OK', reason: '일지권한 변경',
    meta_json: JSON.stringify(meta), created_at: nowIso_()
  };
  wlWriteAppend_('AUDIT', row);
  return row;
}

function apiWorklogScopesList_(me, req) {
  wlRequireScopeAdmin_(me);
  var members = readTable_('MEMBERS').filter(function (m) { return isActive_(m); });
  var scopeByUser = {};
  wlRead_('SCOPES').forEach(function (r) {
    var u = String(r.user_id || '');
    if (u && !scopeByUser[u]) scopeByUser[u] = r;
  });
  members.sort(function (a, b) { return String(a.createdAt || '').localeCompare(String(b.createdAt || '')); });
  var list = members.map(function (m) {
    return wlScopeEntry_(m, scopeByUser[String(m.id)] || null, wlProfileOf_(m.id));
  });
  return {
    members: list, count: list.length, options: wlScopeOptionsFromCrm_(),
    policy: { admin_only_flags: ['view_all', 'view_past_history'], fail_closed: true },
    version: WORKLOG_VERSION
  };
}

function apiWorklogScopesUpdate_(me, req) {
  wlRequireScopeAdmin_(me);   // isAdmin='Y' 만 — view_all·view_past_history 부여도 이 문을 통해서만
  req = req || {};
  var targetId = cleanText_(req.userId !== undefined ? req.userId : req.user_id, 60);
  if (!targetId) throw appError_('대상 교역자·직원을 선택해 주세요.', 'BAD_REQUEST');
  var target = getMemberById_(targetId);
  if (!target) throw appError_('교역자·직원을 찾을 수 없습니다.', 'NOT_FOUND');

  var rows = wlRead_('SCOPES');
  var existing = null;
  for (var i = 0; i < rows.length; i++) { if (String(rows[i].user_id) === targetId) { existing = rows[i]; break; } }
  var before = wlScopeNormalizeRow_(existing);

  var inGrand = req.grand_parishes !== undefined ? req.grand_parishes : req.grandParishes;
  var inParish = req.parishes;
  var inCells = req.cells;
  var inDepts = req.depts;
  var inDeleg = req.delegated_member_ids !== undefined ? req.delegated_member_ids : req.delegatedMemberIds;
  var inViewAll = req.view_all !== undefined ? req.view_all : req.viewAll;
  var inPast = req.view_past_history !== undefined ? req.view_past_history : req.viewPastHistory;

  var patch = {};
  if (inGrand !== undefined) patch.grand_parishes = wlScopeListInput_(inGrand, '대교구');
  if (inParish !== undefined) patch.parishes = wlScopeListInput_(inParish, '교구');
  if (inCells !== undefined) patch.cells = wlScopeListInput_(inCells, '속회');
  if (inDepts !== undefined) patch.depts = wlScopeListInput_(inDepts, '담당 부서');
  if (inDeleg !== undefined) patch.delegated_member_ids = wlScopeMemberIdsInput_(inDeleg);
  if (inViewAll !== undefined) patch.view_all = wlScopeFlagInput_(inViewAll, isY_(existing && existing.view_all) ? 'Y' : 'N');
  if (inPast !== undefined) patch.view_past_history = wlScopeFlagInput_(inPast, isY_(existing && existing.view_past_history) ? 'Y' : 'N');
  patch.updated_at = nowIso_();
  patch.updated_by = String(me.id);

  var afterObj = wlScopeNormalizeRow_(existing);
  ['grand_parishes', 'parishes', 'cells', 'depts', 'delegated_member_ids'].forEach(function (k) {
    if (Object.prototype.hasOwnProperty.call(patch, k)) afterObj[k] = wlParseList_(patch[k]);
  });
  if (patch.view_all !== undefined) afterObj.view_all = patch.view_all === 'Y';
  if (patch.view_past_history !== undefined) afterObj.view_past_history = patch.view_past_history === 'Y';
  var changed = [];
  WL_SCOPE_FIELDS.forEach(function (k) {
    if (JSON.stringify(before[k]) !== JSON.stringify(afterObj[k])) changed.push(k);
  });
  var beforeOut = {}, afterOut = {};
  WL_SCOPE_FIELDS.forEach(function (k) { beforeOut[k] = before[k]; afterOut[k] = afterObj[k]; });

  _wlTx = wlTxBegin_();
  try {
    if (existing) {
      wlWriteUpdate_('SCOPES', existing._row, patch);
    } else {
      wlWriteAppend_('SCOPES', {
        user_id: targetId, grand_parishes: patch.grand_parishes || '', parishes: patch.parishes || '', cells: patch.cells || '',
        depts: patch.depts || '', view_all: patch.view_all || 'N', view_past_history: patch.view_past_history || 'N',
        delegated_member_ids: patch.delegated_member_ids || '', updated_at: patch.updated_at, updated_by: patch.updated_by
      });
    }
    wlAuditScopeUpdate_(me.id, targetId, beforeOut, afterOut, changed);
    _wlTx = null;
  } catch (err) {
    wlTxRollback_(_wlTx); _wlTx = null; throw err;
  }

  var freshRows = wlRead_('SCOPES');
  var freshRow = null;
  for (var j = 0; j < freshRows.length; j++) { if (String(freshRows[j].user_id) === targetId) { freshRow = freshRows[j]; break; } }
  var entry = wlScopeEntry_(target, freshRow, wlProfileOf_(targetId));
  var out = { member: entry, scope: entry.scope, warnings: entry.warnings, changed: changed, version: WORKLOG_VERSION };
  if (String(targetId) === String(me.id)) out.context = wlContext_(me, wlScopeOf_(me));
  return out;
}

/* ----- 본인 담당 부서·교구(표시 이름) — 누구나 자기 것만 · 열람 권한과 무관 ----- */
function apiProfileAssignmentGet_(me, req) {
  var prof = wlProfileOf_(me.id);
  var scope = wlScopeOf_(me);
  var ctx = wlContext_(me, scope);
  return {
    assignment: { dept: prof.dept, parish: prof.parish, has_row: prof.has_row, updated_at: prof.updated_at },
    org: ctx.org, context: ctx, version: WORKLOG_VERSION
  };
}

function apiProfileAssignmentUpdate_(me, req) {
  req = req || {};
  // 권한 필드·다른 사람 지정은 거부 — 담당 부서·교구는 표시 이름만 바꾼다.
  for (var i = 0; i < WL_PROFILE_FORBIDDEN_KEYS.length; i++) {
    var k = WL_PROFILE_FORBIDDEN_KEYS[i];
    if (Object.prototype.hasOwnProperty.call(req, k)) {
      wlAudit_(me.id, 'DENY', 'PROFILE', String(me.id), 'DENIED', '본인 담당 표시 외 필드 요청', { field: k });
      throw appError_('담당 부서·교구는 내 정보의 표시 이름만 바꿀 수 있습니다. 열람 권한은 관리자가 설정합니다.', 'FORBIDDEN');
    }
  }
  var before = wlProfileOf_(me.id);
  var deptRaw = req.dept !== undefined ? req.dept : req.myDept;
  var parishRaw = req.parish !== undefined ? req.parish : req.myParish;
  var dept = deptRaw !== undefined ? wlProfileLabelInput_(deptRaw, '담당 부서') : before.dept;
  var parish = parishRaw !== undefined ? wlProfileLabelInput_(parishRaw, '담당 교구') : before.parish;
  var nowIso = nowIso_();
  _wlTx = wlTxBegin_();
  try {
    var rows = wlRead_('PROFILE');   // 시트가 없으면 여기서 처음 만든다(지연 생성)
    var existing = null;
    for (var j = 0; j < rows.length; j++) { if (String(rows[j].user_id) === String(me.id)) { existing = rows[j]; break; } }
    if (existing) wlWriteUpdate_('PROFILE', existing._row, { display_dept: dept, display_parish: parish, updated_at: nowIso, updated_by: String(me.id) });
    else wlWriteAppend_('PROFILE', { user_id: String(me.id), display_dept: dept, display_parish: parish, updated_at: nowIso, updated_by: String(me.id) });
    wlAudit_(me.id, 'PROFILE_UPDATE', 'MEMBER', String(me.id), 'OK', '담당 부서·교구(표시) 변경', { before_dept: before.dept, before_parish: before.parish, after_dept: dept, after_parish: parish });
    _wlTx = null;
  } catch (err) {
    wlTxRollback_(_wlTx); _wlTx = null; throw err;
  }
  var scope = wlScopeOf_(me);
  var ctx = wlContext_(me, scope);
  return { assignment: { dept: dept, parish: parish, has_row: true, updated_at: nowIso }, org: ctx.org, context: ctx, version: WORKLOG_VERSION };
}

/* ---------- 9.5.6 감사 로그(상세·이름 없음) ---------- */
function wlAudit_(actorId, action, targetType, targetId, result, reason, meta) {
  var metaObj = {};
  if (meta && typeof meta === 'object') {
    for (var k in meta) {
      if (!Object.prototype.hasOwnProperty.call(meta, k)) continue;
      var v = meta[k];
      if (typeof v === 'number' || typeof v === 'boolean' || (typeof v === 'string' && v.length <= 120)) metaObj[k] = v;
    }
  }
  var metaJson = '{}';
  try { metaJson = JSON.stringify(metaObj); } catch (e) { metaJson = '{}'; }
  var row = {
    audit_id: newId_('au_', 8),
    actor_id: String(actorId || ''),
    action: action,
    target_type: targetType || '',
    target_id: String(targetId || ''),
    result: result || 'OK',
    reason: cleanText_(reason, WORKLOG_LIMITS.REASON),
    meta_json: metaJson,
    created_at: nowIso_()
  };
  wlWriteAppend_('AUDIT', row);
  return row;
}

/* ---------- 9.5.7 요청 정규화 · 멱등성 ---------- */
function wlCanonical_(action, req, org, workDate, items) {
  var its = (items || []).map(function (it) {
    return {
      i: it.item_id || '', t: it.work_type, c: it.content, p: it.progress_status, n: it.is_incomplete,
      ns: it.next_schedule, cr: it.coop_request,
      m: it.members.map(function (m) {
        return { id: m.member_id, r: m.record_type, s: m.public_summary, f: m.follow_up_date, d: m.detail_text, a: m.allowed_user_ids };
      })
    };
  });
  return {
    a: action, w: String((req && req.worklogId) || ''), d: workDate, dp: org.dept, pr: org.parish,
    rs: cleanText_(req && req.reason, WORKLOG_LIMITS.REASON),
    i: its
  };
}

function wlIdemCheck_(me, key, action, hash) {
  if (!key) throw appError_('요청 키(idempotencyKey)가 필요합니다.', 'BAD_REQUEST');
  var rows = wlRead_('IDEMPOTENCY');
  for (var i = 0; i < rows.length; i++) {
    var r = rows[i];
    if (String(r.idempotency_key) !== String(key)) continue;
    if (String(r.user_id) !== String(me.id)) continue;
    if (String(r.action) === String(action) && String(r.payload_hash) === String(hash)) {
      var result = null;
      try { result = JSON.parse(r.result_json || 'null'); } catch (e) { result = null; }
      if (result && typeof result === 'object') result.idempotent = true;
      return { hit: true, result: result, worklogId: String(r.worklog_id || '') };
    }
    throw appError_('같은 요청 키로 다른 내용을 보낼 수 없습니다. 새로 시도해 주세요.', 'IDEMPOTENCY_CONFLICT');
  }
  return { hit: false };
}

function wlIdemStore_(me, key, action, hash, worklogId, result) {
  wlWriteAppend_('IDEMPOTENCY', {
    idempotency_key: String(key), user_id: String(me.id), action: action, payload_hash: String(hash),
    worklog_id: String(worklogId || ''), result_json: JSON.stringify(result), created_at: nowIso_()
  });
}

function wlCleanItems_(me, scope, req, workDate) {
  var itemsIn = req && req.items;
  if (!Array.isArray(itemsIn) || !itemsIn.length) throw appError_('일지 항목(오늘 한 일)을 하나 이상 입력해 주세요.', 'BAD_REQUEST');
  if (itemsIn.length > WORKLOG_LIMITS.ITEMS) throw appError_('일지 항목은 최대 ' + WORKLOG_LIMITS.ITEMS + '개까지입니다.', 'BAD_REQUEST');
  var out = [];
  for (var i = 0; i < itemsIn.length; i++) {
    var it = itemsIn[i] || {};
    var content = cleanText_(it.content, WORKLOG_LIMITS.CONTENT);
    if (!content) throw appError_('오늘 한 일 내용을 입력해 주세요.', 'BAD_REQUEST');
    var workType = cleanText_(it.workType, 30) || '일반업무';
    if (WORKLOG_TYPES.indexOf(workType) < 0) throw appError_('업무 유형이 올바르지 않습니다.', 'BAD_REQUEST');
    var progress = cleanText_(it.progressStatus, 20) || '예정';
    if (WORKLOG_PROGRESS.indexOf(progress) < 0) progress = '예정';
    var item = {
      item_id: cleanText_(it.itemId, 60),
      work_type: workType,
      content: content,
      progress_status: progress,
      is_incomplete: wlIsEmptyFlag_(it.isIncomplete) ? 'Y' : 'N',
      next_schedule: cleanText_(it.nextSchedule, WORKLOG_LIMITS.SHORT),
      coop_request: cleanText_(it.coopRequest, WORKLOG_LIMITS.SHORT),
      members: []
    };
    var memsIn = Array.isArray(it.members) ? it.members : [];
    if (memsIn.length > WORKLOG_LIMITS.MEMBERS_PER_ITEM) throw appError_('한 항목에 연결할 수 있는 성도는 최대 ' + WORKLOG_LIMITS.MEMBERS_PER_ITEM + '명입니다.', 'BAD_REQUEST');
    var seenInItem = {};
    for (var j = 0; j < memsIn.length; j++) {
      var mIn = memsIn[j] || {};
      var memberId = cleanText_(mIn.memberId, 80);
      if (!memberId) throw appError_('연결할 성도의 교적 고유번호(member_id)가 입력되지 않았습니다.', 'BAD_REQUEST');
      if (seenInItem[memberId]) throw appError_('같은 항목에 같은 성도를 두 번 연결할 수 없습니다.', 'DUPLICATE_MEMBER');
      seenInItem[memberId] = true;
      var member = wlFindMember_(memberId);
      if (!member || !wlMemberActive_(member)) throw appError_('선택한 성도를 찾을 수 없습니다. 성도 검색에서 다시 선택해 주세요.', 'BAD_REQUEST');
      if (!wlCanViewMember_(scope, member)) throw appError_('이 성도에 대한 권한이 없습니다.', 'FORBIDDEN');
      var cat = cleanText_(mIn.recordType || mIn.category, 20);
      if (!cat && PASTORAL_CATEGORIES.indexOf(workType) >= 0) cat = workType;
      if (PASTORAL_CATEGORIES.indexOf(cat) < 0) throw appError_('목회 이력 유형(심방·전화·상담·입원·회복·경조사·새가족)을 선택해 주세요.', 'BAD_REQUEST');
      var summary = cleanText_(mIn.summary, WORKLOG_LIMITS.SUMMARY) || content.slice(0, WORKLOG_LIMITS.SUMMARY);
      var followUp = normDate_(mIn.followUpDate || '');
      var detailText = wlCleanDetail_(mIn.detailText, WORKLOG_LIMITS.DETAIL);
      if (detailText.length > WORKLOG_LIMITS.DETAIL) throw appError_('상담 상세는 ' + WORKLOG_LIMITS.DETAIL + '자까지입니다.', 'BAD_REQUEST');
      var allowed = [];
      var allowedIn = Array.isArray(mIn.allowedUserIds) ? mIn.allowedUserIds : [];
      for (var k = 0; k < allowedIn.length; k++) {
        var aid = String(allowedIn[k] == null ? '' : allowedIn[k]).trim();
        if (!aid || allowed.indexOf(aid) >= 0) continue;
        var am = getMemberById_(aid);
        if (!am || !isActive_(am)) throw appError_('상담 상세 열람 권한자로 지정한 사람을 찾을 수 없습니다.', 'BAD_REQUEST');
        allowed.push(aid);
      }
      if (detailText && allowed.indexOf(String(me.id)) < 0) allowed.unshift(String(me.id));
      if (!detailText) allowed = [];
      item.members.push({
        member_id: String(member.member_id), record_type: cat, public_summary: summary, follow_up_date: followUp,
        detail_text: detailText, allowed_user_ids: allowed
      });
    }
    out.push(item);
  }
  return out;
}

/* ---------- 9.5.8 목회이력 · 연결 · 응답 조립 ---------- */
function wlLinksOf_(worklogId) {
  return wlRead_('LINKS').filter(function (x) { return String(x.worklog_id) === String(worklogId); });
}

function wlItemsOf_(worklogId) {
  return wlRead_('ITEMS').filter(function (x) { return String(x.worklog_id) === String(worklogId); });
}

function wlHistoriesOf_(worklogId) {
  var links = wlLinksOf_(worklogId);
  var ids = {};
  links.forEach(function (l) { if (l.history_id) ids[String(l.history_id)] = true; });
  return wlRead_('HISTORY').filter(function (h) { return !!ids[String(h.history_id)]; });
}

function wlHistoryByHistoryId_(historyId) {
  var id = String(historyId || '');
  if (!id) return null;
  var rows = wlRead_('HISTORY');
  for (var i = 0; i < rows.length; i++) if (String(rows[i].history_id) === id) return rows[i];
  return null;
}

function wlCancelLinkAndHistory_(link, mode, nowIso) {
  wlWriteUpdate_('LINKS', link._row, { status: WORKLOG_CANCELLED });
  var h = wlHistoryByHistoryId_(link.history_id);
  if (h && String(h.status) === WORKLOG_ACTIVE) {
    wlWriteUpdate_('HISTORY', h._row, { status: WORKLOG_CANCELLED, version: Number(h.version || 1) + 1, updated_at: nowIso });
  }
  if (mode === 'draft' && link.history_id) wlDeleteDetail_(link.history_id);
}

function wlSyncItemsAndLinks_(me, scope, wl, workDate, items, mode) {
  // mode: 'draft' | 'submit' | 'update'
  var nowIso = nowIso_();
  var wlId = String(wl.worklog_id);
  var existingItems = wlItemsOf_(wlId);
  var itemById = {};
  existingItems.forEach(function (x) { itemById[String(x.item_id)] = x; });
  var existingLinks = wlLinksOf_(wlId);
  var activeLinks = existingLinks.filter(function (x) { return String(x.status) === WORKLOG_ACTIVE; });
  var linkByPair = {};
  activeLinks.forEach(function (x) { linkByPair[String(x.item_id) + '|' + String(x.member_id)] = x; });

  var incomingItemIds = {};
  var keepLinkIds = {};

  for (var i = 0; i < items.length; i++) {
    var it = items[i];
    var itemId = String(it.item_id || '');
    var existing = null;
    if (itemId) {
      existing = itemById[itemId];
      if (!existing) throw appError_('알 수 없는 일지 항목입니다.', 'BAD_REQUEST');
    }
    var fields = {
      worklog_id: wlId, work_type: it.work_type, content: it.content, progress_status: it.progress_status,
      is_incomplete: it.is_incomplete, next_schedule: it.next_schedule, coop_request: it.coop_request, updated_at: nowIso
    };
    if (existing) {
      wlWriteUpdate_('ITEMS', existing._row, fields);
      itemId = String(existing.item_id);
    } else {
      itemId = newId_('wi_', 8);
      fields.item_id = itemId;
      wlWriteAppend_('ITEMS', fields);
    }
    incomingItemIds[itemId] = true;
    it.item_id = itemId;

    for (var j = 0; j < it.members.length; j++) {
      var m = it.members[j];
      var pairKey = itemId + '|' + String(m.member_id);
      var link = linkByPair[pairKey] || null;
      var historyId = '';
      if (link) {
        keepLinkIds[String(link.link_id)] = true;
        historyId = String(link.history_id || '');
        if (!historyId) {
          historyId = newId_('ph_', 8);
          wlWriteUpdate_('LINKS', link._row, { history_id: historyId });
          link.history_id = historyId;
        }
        if (String(link.record_type || '') !== String(m.record_type)) {
          wlWriteUpdate_('LINKS', link._row, { record_type: m.record_type });
          link.record_type = m.record_type;
        }
        m._history_id = historyId;
        m._is_new = false;
        if (m.detail_text) wlPutDetail_(historyId, m.detail_text, m.allowed_user_ids, me.id);
      } else {
        historyId = newId_('ph_', 8);
        var newLink = {
          link_id: newId_('lk_', 8), worklog_id: wlId, item_id: itemId, member_id: String(m.member_id),
          history_id: historyId, record_type: m.record_type, status: WORKLOG_ACTIVE, created_at: nowIso
        };
        wlWriteAppend_('LINKS', newLink);
        m._history_id = historyId;
        m._is_new = true;
        if (m.detail_text) wlPutDetail_(historyId, m.detail_text, m.allowed_user_ids, me.id);
      }
    }
  }

  // 사라진 항목: 초안은 행 제거, 제출된 일지는 삭제 금지
  for (var k = 0; k < existingItems.length; k++) {
    var exIt = existingItems[k];
    if (incomingItemIds[String(exIt.item_id)]) continue;
    if (mode !== 'draft') throw appError_('제출된 일지의 항목은 삭제할 수 없습니다. 일지 취소는 일지 취소로 해 주세요.', 'BAD_REQUEST');
    for (var l = 0; l < existingLinks.length; l++) {
      var lk = existingLinks[l];
      if (String(lk.item_id) !== String(exIt.item_id)) continue;
      if (String(lk.status) === WORKLOG_ACTIVE) {
        if (lk.history_id) wlDeleteDetail_(lk.history_id);
        wlWriteUpdate_('LINKS', lk._row, { status: WORKLOG_CANCELLED });
      }
    }
    wlWriteDeleteRow_('ITEMS', exIt._row);
  }

  // 남은 항목에서 빠진 성도 연결 취소(+ 목회이력 CANCELLED)
  for (var a = 0; a < activeLinks.length; a++) {
    var al = activeLinks[a];
    if (keepLinkIds[String(al.link_id)]) continue;
    if (!incomingItemIds[String(al.item_id)]) continue;   // 이미 위에서 처리
    wlCancelLinkAndHistory_(al, mode, nowIso);
  }
}

function wlMaterializeHistories_(me, scope, wl, workDate, items, mode) {
  var nowIso = nowIso_();
  for (var i = 0; i < items.length; i++) {
    var it = items[i];
    for (var j = 0; j < it.members.length; j++) {
      var m = it.members[j];
      var historyId = String(m._history_id || '');
      if (!historyId) continue;
      var member = wlFindMember_(m.member_id);
      if (!member) throw appError_('선택한 성도를 찾을 수 없습니다.', 'BAD_REQUEST');
      var existing = wlHistoryByHistoryId_(historyId);
      if (!existing) {
        wlWriteAppend_('HISTORY', {
          history_id: historyId, member_id: String(member.member_id), item_id: String(it.item_id),
          occurred_date: workDate, pastor_id: String(me.id), category: m.record_type,
          public_summary: m.public_summary, follow_up_date: m.follow_up_date,
          org_grand_parish_snapshot: member.grand_parish || '', org_parish_snapshot: member.parish || '',
          org_cell_snapshot: member.cell || '', org_year_snapshot: String(member.affiliation_year || ''),
          status: WORKLOG_ACTIVE, version: 1, updated_at: nowIso
        });
      } else if (String(existing.status) === WORKLOG_ACTIVE) {
        // 정책 1: 수정자가 볼 수 없는(이동 전) 이력은 함부로 덮어쓰지 않고 그대로 보존한다.
        if (!wlCanViewHistory_(me, scope, existing, member)) continue;
        wlWriteUpdate_('HISTORY', existing._row, {
          occurred_date: workDate, category: m.record_type, public_summary: m.public_summary,
          follow_up_date: m.follow_up_date, version: Number(existing.version || 1) + (mode === 'update' ? 1 : 0),
          updated_at: nowIso
        });
      }
    }
  }
}

function wlBuildWorklogResponse_(me, scope, wl) {
  var worklogId = String(wl.worklog_id);
  var items = wlItemsOf_(worklogId);
  var links = wlLinksOf_(worklogId);
  var memberMap = {};
  wlMembers_().forEach(function (m) { memberMap[String(m.member_id)] = m; });
  var userMap = {};
  readTable_('MEMBERS').forEach(function (u) { userMap[String(u.id)] = u.name; });
  var histMap = {};
  wlRead_('HISTORY').forEach(function (h) { histMap[String(h.history_id)] = h; });

  var activeLinksByItem = {};
  links.forEach(function (l) {
    if (String(l.status) !== WORKLOG_ACTIVE) return;
    var k = String(l.item_id);
    (activeLinksByItem[k] = activeLinksByItem[k] || []).push(l);
  });

  var outItems = items.map(function (it) {
    var mems = (activeLinksByItem[String(it.item_id)] || []).map(function (l) {
      var mm = memberMap[String(l.member_id)] || null;
      return {
        link_id: l.link_id, member_id: l.member_id, history_id: l.history_id, record_type: l.record_type, link_status: l.status,
        member_name: mm ? mm.name : '', member_grand_parish: mm ? mm.grand_parish : '', member_parish: mm ? mm.parish : '',
        member_cell: mm ? mm.cell : '', member_title: mm ? (mm.title || wlNormalizeTitleRaw_(mm.title_raw).title) : '',
        member_status: mm ? mm.status : ''
      };
    });
    return {
      item_id: it.item_id, work_type: it.work_type, content: it.content, progress_status: it.progress_status,
      is_incomplete: it.is_incomplete, next_schedule: it.next_schedule, coop_request: it.coop_request, updated_at: it.updated_at,
      members: mems
    };
  });

  var linkByHistory = {};
  links.forEach(function (l) { if (l.history_id) linkByHistory[String(l.history_id)] = l; });

  var outHistories = [];
  var histIds = Object.keys(linkByHistory);
  for (var i = 0; i < histIds.length; i++) {
    var h = histMap[histIds[i]];
    if (!h) continue;
    var member2 = memberMap[String(h.member_id)] || null;
    if (!wlCanViewHistory_(me, scope, h, member2)) continue;   // 정책 1: 이동 전 이력은 담임·행정목사만
    var lk2 = linkByHistory[histIds[i]];
    outHistories.push({
      history_id: h.history_id, member_id: h.member_id, member_name: member2 ? member2.name : '',
      item_id: h.item_id, link_id: lk2 ? lk2.link_id : '', link_status: lk2 ? lk2.status : '',
      occurred_date: h.occurred_date, pastor_id: h.pastor_id, pastor_name: userMap[String(h.pastor_id)] || '',
      category: h.category, public_summary: h.public_summary, follow_up_date: h.follow_up_date,
      org_grand_parish_snapshot: h.org_grand_parish_snapshot, org_parish_snapshot: h.org_parish_snapshot,
      org_cell_snapshot: h.org_cell_snapshot, org_year_snapshot: h.org_year_snapshot,
      status: h.status, version: Number(h.version || 1), updated_at: h.updated_at,
      is_past_org: wlHistoryIsPastOrg_(h, member2)
    });
  }
  outHistories.sort(function (a, b) {
    var c = String(a.occurred_date || '').localeCompare(String(b.occurred_date || ''));
    if (c) return c;
    return String(a.history_id).localeCompare(String(b.history_id));
  });

  return {
    worklog_id: wl.worklog_id, author_id: wl.author_id, author_name: userMap[String(wl.author_id)] || '',
    work_date: wl.work_date, dept: wl.dept, parish: wl.parish, status: wl.status, version: Number(wl.version || 1),
    created_at: wl.created_at, submitted_at: wl.submitted_at, deleted_at: wl.deleted_at, delete_reason: wl.delete_reason,
    items: outItems, histories: outHistories
  };
}

function wlSummary_(wl, userMap, memberMap, links) {
  var its = wlItemsOf_(wl.worklog_id);
  var active = (links || wlLinksOf_(wl.worklog_id)).filter(function (l) { return String(l.status) === WORKLOG_ACTIVE; });
  var seen = {};
  var mems = [];
  for (var i = 0; i < active.length; i++) {
    var mid = String(active[i].member_id);
    if (seen[mid]) continue;
    seen[mid] = true;
    var mm = memberMap[mid] || null;
    mems.push({ member_id: mid, name: mm ? mm.name : '', parish: mm ? mm.parish : '', cell: mm ? mm.cell : '' });
  }
  return {
    worklog_id: wl.worklog_id, author_id: wl.author_id, author_name: userMap[String(wl.author_id)] || '',
    work_date: wl.work_date, dept: wl.dept, parish: wl.parish, status: wl.status, version: Number(wl.version || 1),
    created_at: wl.created_at, submitted_at: wl.submitted_at, deleted_at: wl.deleted_at, delete_reason: wl.delete_reason,
    item_count: its.length, preview: its.length ? String(its[0].content || '').slice(0, 120) : '',
    members: mems
  };
}

/** 일지 되돌리기용 스냅샷 — 식별자·일반 내용만(상담 상세 없음 · 성도 이름 없음). */
function wlRawSnapshot_(wl) {
  var worklogId = String(wl.worklog_id);
  var snap = {
    worklog: { worklog_id: wl.worklog_id, author_id: wl.author_id, work_date: wl.work_date, dept: wl.dept, parish: wl.parish, status: wl.status, version: wl.version, created_at: wl.created_at, submitted_at: wl.submitted_at },
    items: wlItemsOf_(worklogId).map(function (it) { var o = {}; for (var k in it) if (k !== '_row') o[k] = it[k]; return o; }),
    links: wlLinksOf_(worklogId).map(function (l) { var o = {}; for (var k in l) if (k !== '_row') o[k] = l[k]; return o; }),
    histories: wlHistoriesOf_(worklogId).map(function (h) { var o = {}; for (var k in h) if (k !== '_row') o[k] = h[k]; return o; })
  };
  return JSON.stringify(snap);
}

function wlFindWorklog_(worklogId) {
  var id = String(worklogId == null ? '' : worklogId).trim();
  if (!id) return null;
  var rows = wlRead_('WORKLOGS');
  for (var i = 0; i < rows.length; i++) if (String(rows[i].worklog_id) === id) return rows[i];
  return null;
}

function wlWorklogNotFound_() {
  return appError_('일지가 없거나 열람 권한이 없습니다.', 'NOT_FOUND_OR_DENIED');
}

/* =====================================================================
 * 9.5.9 API — 읽기
 * ===================================================================== */

function apiWorklogList_(me, req) {
  var scope = wlScopeOf_(me);
  req = req || {};
  var statusFilter = cleanText_(req.status, 20).toUpperCase();
  var from = normDate_(req.from || '');
  var to = normDate_(req.to || '');
  var userMap = {};
  readTable_('MEMBERS').forEach(function (u) { userMap[String(u.id)] = u.name; });
  var memberMap = {};
  wlMembers_().forEach(function (m) { memberMap[String(m.member_id)] = m; });
  var linksAll = wlRead_('LINKS');
  var linksByWl = {};
  linksAll.forEach(function (l) { (linksByWl[String(l.worklog_id)] = linksByWl[String(l.worklog_id)] || []).push(l); });

  var rows = wlRead_('WORKLOGS').slice();
  var visible = rows.filter(function (wl) {
    if (!wlCanViewWorklog_(scope, wl)) return false;
    if (statusFilter && String(wl.status) !== statusFilter) return false;
    if (from && String(wl.work_date) < from) return false;
    if (to && String(wl.work_date) > to) return false;
    return true;
  });
  visible.sort(function (a, b) {
    var c = String(b.work_date || '').localeCompare(String(a.work_date || ''));
    if (c) return c;
    c = String(b.created_at || '').localeCompare(String(a.created_at || ''));
    if (c) return c;
    return Number(b._row || 0) - Number(a._row || 0);
  });
  var out = visible.slice(0, 200).map(function (wl) {
    return wlSummary_(wl, userMap, memberMap, linksByWl[String(wl.worklog_id)] || []);
  });
  return {
    worklogs: out, count: out.length,
    context: wlContext_(me, scope),
    version: WORKLOG_VERSION,
    policy: { retention_years: WORKLOG_POLICY.RETENTION_YEARS, retention_days: WORKLOG_POLICY.RETENTION_DAYS }
  };
}

function apiWorklogGet_(me, req) {
  var scope = wlScopeOf_(me);
  var worklogId = cleanText_(req && req.worklogId, 80);
  var wl = wlFindWorklog_(worklogId);
  if (!wl) throw wlWorklogNotFound_();
  if (!wlCanViewWorklog_(scope, wl)) {
    wlAudit_(me.id, 'DENY', 'WORKLOG', worklogId, 'DENIED', '열람 권한 없음', { worklog_id: worklogId });
    throw wlWorklogNotFound_();
  }
  var data = wlBuildWorklogResponse_(me, scope, wl);
  wlAudit_(me.id, 'READ', 'WORKLOG', worklogId, 'OK', '', {
    worklog_id: worklogId, status: data.status, version: data.version,
    item_count: data.items.length, history_count: data.histories.length
  });
  return { worklog: data, version: WORKLOG_VERSION };
}

function apiMemberSearch_(me, req) {
  var scope = wlScopeOf_(me);
  req = req || {};
  var q = cleanText_(req.q, 80);
  var tokens = q ? q.split(/\s+/).filter(function (t) { return !!t; }) : [];
  var parish = cleanText_(req.parish, 40);
  var cell = cleanText_(req.cell, 40);
  var grand = cleanText_(req.grandParish || req.grand_parish, 40);
  var limit = Math.min(WORKLOG_LIMITS.SEARCH_MAX, Math.max(1, Number(req.limit) || WORKLOG_LIMITS.SEARCH_MAX));
  var rows = wlMembers_();
  var hits = [];
  for (var i = 0; i < rows.length; i++) {
    var m = rows[i];
    if (!wlMemberActive_(m)) continue;
    if (!wlCanViewMember_(scope, m)) continue;
    if (parish && String(m.parish || '') !== parish) continue;
    if (cell && String(m.cell || '') !== cell) continue;
    if (grand && String(m.grand_parish || '') !== grand) continue;
    if (tokens.length) {
      var hay = [m.member_id, m.name, m.grand_parish, m.parish, m.cell, m.title, m.title_raw, m.title_tags].join(' ').toLowerCase();
      var ok = true;
      for (var t = 0; t < tokens.length; t++) {
        if (hay.indexOf(tokens[t].toLowerCase()) < 0) { ok = false; break; }
      }
      if (!ok) continue;
    }
    hits.push(wlPublicMember_(m));
  }
  hits.sort(function (a, b) {
    var c = String(a.name).localeCompare(String(b.name));
    if (c) return c;
    return String(a.member_id).localeCompare(String(b.member_id));
  });
  // 이름만으로 자동 매칭하지 않는다 — 항상 명시적 목록(member_id 포함)만 돌려준다.
  return { members: hits.slice(0, limit), count: Math.min(hits.length, limit), total: hits.length, auto_matched: false, query: q };
}

function apiPastoralHistory_(me, req) {
  var scope = wlScopeOf_(me);
  var memberId = cleanText_(req && req.memberId, 80);
  var member = wlFindMember_(memberId);
  if (!member || !wlCanViewMember_(scope, member)) {
    wlAudit_(me.id, 'DENY', 'MEMBER', memberId, 'DENIED', '성도 열람 권한 없음', { member_id: memberId });
    throw appError_('성도 정보를 찾을 수 없거나 열람 권한이 없습니다.', 'NOT_FOUND_OR_DENIED');
  }
  var userMap = {};
  readTable_('MEMBERS').forEach(function (u) { userMap[String(u.id)] = u.name; });
  var all = wlRead_('HISTORY').filter(function (h) { return String(h.member_id) === String(member.member_id); });
  var canPast = wlCanViewPastHistory_(me, scope);
  var visible = all.filter(function (h) { return !wlHistoryIsPastOrg_(h, member) || canPast; });
  visible.sort(function (a, b) {
    var c = String(a.occurred_date || '').localeCompare(String(b.occurred_date || ''));
    if (c) return c;
    return Number(a._row || 0) - Number(b._row || 0);
  });
  var histories = visible.map(function (h) {
    return {
      history_id: h.history_id, member_id: h.member_id, item_id: h.item_id, occurred_date: h.occurred_date,
      pastor_id: h.pastor_id, pastor_name: userMap[String(h.pastor_id)] || '', category: h.category,
      public_summary: h.public_summary, follow_up_date: h.follow_up_date,
      org_grand_parish_snapshot: h.org_grand_parish_snapshot, org_parish_snapshot: h.org_parish_snapshot,
      org_cell_snapshot: h.org_cell_snapshot, org_year_snapshot: h.org_year_snapshot,
      status: h.status, version: Number(h.version || 1), updated_at: h.updated_at,
      is_past_org: wlHistoryIsPastOrg_(h, member)
    };
  });
  wlAudit_(me.id, 'READ', 'MEMBER', String(member.member_id), 'OK', '', {
    member_id: String(member.member_id), history_count: histories.length, hidden_past_count: all.length - visible.length
  });
  return {
    member: wlPublicMember_(member), histories: histories,
    hidden_past_count: all.length - visible.length,
    can_view_past_history: canPast
  };
}

function wlDenyDetail_(me, historyId, reason) {
  wlAudit_(me.id, 'DENY', 'PASTORAL_HISTORY', String(historyId || ''), 'DENIED', reason || '', { reason: reason || '' });
  throw appError_('상담 상세가 없거나 열람 권한이 없습니다.', 'NOT_FOUND_OR_DENIED');
}

function apiPastoralDetailGet_(me, req) {
  var historyId = cleanText_(req && req.historyId, 80);
  var scope = wlScopeOf_(me);
  // 존재 여부·사유와 무관하게 권한 없는 요청에는 똑같은 응답(NOT_FOUND_OR_DENIED)만 돌려준다.
  if (!historyId) wlDenyDetail_(me, '', 'BAD_ID');
  var ss = wlRestrictedSs_();
  if (!ss) wlDenyDetail_(me, historyId, 'RESTRICTED_DB_UNAVAILABLE');   // fail-closed
  var h = wlHistoryByHistoryId_(historyId);
  if (!h || String(h.status) !== WORKLOG_ACTIVE) wlDenyDetail_(me, historyId, 'HISTORY_NOT_ACTIVE');
  var member = wlFindMember_(h.member_id);
  if (!member || !wlCanViewMember_(scope, member)) wlDenyDetail_(me, historyId, 'MEMBER_OUT_OF_SCOPE');
  if (wlHistoryIsPastOrg_(h, member) && !wlCanViewPastHistory_(me, scope)) wlDenyDetail_(me, historyId, 'PAST_ORG_DENIED');
  var d = wlReadRestricted_(historyId);
  if (!d || !d.detail_text) wlDenyDetail_(me, historyId, 'DETAIL_NOT_FOUND');
  var allowed = [];
  try { allowed = JSON.parse(d.allowed_user_ids || '[]'); } catch (e) { allowed = []; }
  if (!Array.isArray(allowed) || !wlListHas_(allowed, me.id)) wlDenyDetail_(me, historyId, 'NOT_ALLOWED');
  wlAudit_(me.id, 'READ_DETAIL', 'PASTORAL_HISTORY', historyId, 'OK', '', {
    history_id: historyId, member_id: String(h.member_id), item_id: String(h.item_id)
  });
  return { history_id: historyId, detail_text: d.detail_text, updated_at: d.updated_at, updated_by: d.updated_by };
}

function apiWorklogAuditList_(me, req) {
  if (!isAdmin_(me)) {
    wlAudit_(me.id, 'DENY', 'AUDIT', '', 'DENIED', '감사로그 관리자 전용', {});
    throw appError_('관리자만 볼 수 있는 기록입니다.', 'FORBIDDEN');
  }
  req = req || {};
  var limit = Math.min(WORKLOG_LIMITS.AUDIT_MAX, Math.max(1, Number(req.limit) || WORKLOG_LIMITS.AUDIT_DEFAULT));
  var actionF = cleanText_(req.actionFilter || req.actionType, 30).toUpperCase();   // req.action 은 API 이름이므로 충돌 방지용 별도 필터 키
  var targetF = cleanText_(req.targetId, 80);
  var userMap = {};
  readTable_('MEMBERS').forEach(function (u) { userMap[String(u.id)] = u.name; });
  var rows = wlRead_('AUDIT').filter(function (a) {
    if (actionF && String(a.action).toUpperCase() !== actionF) return false;
    if (targetF && String(a.target_id) !== targetF) return false;
    return true;
  });
  rows.sort(function (a, b) {
    var c = String(b.created_at || '').localeCompare(String(a.created_at || ''));
    if (c) return c;
    return Number(b._row || 0) - Number(a._row || 0);
  });
  var out = rows.slice(0, limit).map(function (a) {
    var meta = {};
    try { meta = JSON.parse(a.meta_json || '{}') || {}; } catch (e) { meta = {}; }
    return {
      audit_id: a.audit_id, actor_id: a.actor_id, actor_name: userMap[String(a.actor_id)] || '',
      action: a.action, target_type: a.target_type, target_id: a.target_id, result: a.result,
      reason: a.reason, meta: meta, created_at: a.created_at
    };
  });
  return { audits: out, count: out.length, total: rows.length, retention_days: WORKLOG_POLICY.RETENTION_DAYS, retention_years: WORKLOG_POLICY.RETENTION_YEARS };
}

/* =====================================================================
 * 9.5.10 API — 쓰기 (LockService 는 handleApiRequest_ 의 write 공통 경로 · 보상 롤백은 _wlTx)
 * ===================================================================== */

function apiWorklogSaveDraft_(me, req) {
  req = req || {};
  var scope = wlScopeOf_(me);
  var key = cleanText_(req.idempotencyKey, 80);
  var workDate = normDate_(req.workDate) || todayKst_();
  var org = wlResolveOrg_(me, scope, req);
  var items = wlCleanItems_(me, scope, req, workDate);
  var hash = wlHash_(JSON.stringify(wlCanonical_('saveDraft', req, org, workDate, items)));
  var idem = wlIdemCheck_(me, key, 'saveDraft', hash);
  if (idem.hit && idem.result) return idem.result;

  var requestedId = cleanText_(req.worklogId, 80);
  var wl = null;
  if (requestedId) {
    wl = wlFindWorklog_(requestedId);
    if (!wl || String(wl.author_id) !== String(me.id)) throw wlWorklogNotFound_();
    if (String(wl.status) !== WORKLOG_STATUS.DRAFT) throw appError_('이미 제출된 일지는 「수정(변경 사유)」으로 고쳐 주세요.', 'NOT_DRAFT');
  }
  var nowIso = nowIso_();
  _wlTx = wlTxBegin_();
  var result;
  try {
    var wlId, nextVersion;
    if (!wl) {
      wlId = newId_('wl_', 8);
      nextVersion = 1;
      wl = {
        worklog_id: wlId, author_id: String(me.id), work_date: workDate, dept: org.dept, parish: org.parish,
        status: WORKLOG_STATUS.DRAFT, version: 1, created_at: nowIso, submitted_at: '', deleted_at: '',
        delete_reason: '', idempotency_key: key
      };
      wlWriteAppend_('WORKLOGS', wl);
    } else {
      wlId = String(wl.worklog_id);
      nextVersion = Number(wl.version || 1) + 1;
      wlWriteUpdate_('WORKLOGS', wl._row, {
        work_date: workDate, dept: org.dept, parish: org.parish, version: nextVersion, idempotency_key: key
      });
      wl.work_date = workDate; wl.dept = org.dept; wl.parish = org.parish; wl.version = nextVersion;
    }
    wlSyncItemsAndLinks_(me, scope, wl, workDate, items, 'draft');
    var links = wlLinksOf_(wlId).filter(function (l) { return String(l.status) === WORKLOG_ACTIVE; });
    wlAudit_(me.id, wl._row ? (nextVersion === 1 ? 'CREATE' : 'UPDATE') : 'CREATE', 'WORKLOG', wlId, 'OK', '임시저장', {
      worklog_id: wlId, status: WORKLOG_STATUS.DRAFT, version: nextVersion, item_count: items.length, link_count: links.length
    });
    var fresh = wlFindWorklog_(wlId);
    result = { worklog: wlBuildWorklogResponse_(me, scope, fresh), idempotent: false, version: WORKLOG_VERSION };
    wlIdemStore_(me, key, 'saveDraft', hash, wlId, result);
    _wlTx = null;
  } catch (err) {
    wlTxRollback_(_wlTx); _wlTx = null; throw err;
  }
  return result;
}

function apiWorklogSubmit_(me, req) {
  req = req || {};
  var scope = wlScopeOf_(me);
  var key = cleanText_(req.idempotencyKey, 80);
  var workDate = normDate_(req.workDate) || todayKst_();
  var org = wlResolveOrg_(me, scope, req);
  var items = wlCleanItems_(me, scope, req, workDate);
  var hash = wlHash_(JSON.stringify(wlCanonical_('submit', req, org, workDate, items)));
  var idem = wlIdemCheck_(me, key, 'submit', hash);
  if (idem.hit && idem.result) return idem.result;

  var requestedId = cleanText_(req.worklogId, 80);
  var wl = null;
  if (requestedId) {
    wl = wlFindWorklog_(requestedId);
    if (!wl || String(wl.author_id) !== String(me.id)) throw wlWorklogNotFound_();
    if (String(wl.status) === WORKLOG_STATUS.SUBMITTED) throw appError_('이미 제출된 일지입니다.', 'ALREADY_SUBMITTED');
    if (String(wl.status) === WORKLOG_STATUS.DELETED) throw appError_('취소된 일지는 제출할 수 없습니다.', 'DELETED_WORKLOG');
  }
  var nowIso = nowIso_();
  _wlTx = wlTxBegin_();
  var result;
  try {
    var wlId, nextVersion, wasDraft;
    if (!wl) {
      wlId = newId_('wl_', 8);
      nextVersion = 1; wasDraft = false;
      wl = {
        worklog_id: wlId, author_id: String(me.id), work_date: workDate, dept: org.dept, parish: org.parish,
        status: WORKLOG_STATUS.SUBMITTED, version: 1, created_at: nowIso, submitted_at: nowIso, deleted_at: '',
        delete_reason: '', idempotency_key: key
      };
      wlWriteAppend_('WORKLOGS', wl);
    } else {
      wlId = String(wl.worklog_id);
      nextVersion = Number(wl.version || 1) + 1; wasDraft = true;
      wlWriteUpdate_('WORKLOGS', wl._row, {
        work_date: workDate, dept: org.dept, parish: org.parish, status: WORKLOG_STATUS.SUBMITTED,
        version: nextVersion, submitted_at: nowIso, idempotency_key: key
      });
      wl.work_date = workDate; wl.dept = org.dept; wl.parish = org.parish; wl.status = WORKLOG_STATUS.SUBMITTED;
      wl.version = nextVersion; wl.submitted_at = nowIso;
    }
    wlSyncItemsAndLinks_(me, scope, wl, workDate, items, wasDraft ? 'draft' : 'submit');
    wlMaterializeHistories_(me, scope, wl, workDate, items, 'submit');
    var activeLinks = wlLinksOf_(wlId).filter(function (l) { return String(l.status) === WORKLOG_ACTIVE; });
    wlAudit_(me.id, wasDraft ? 'UPDATE' : 'CREATE', 'WORKLOG', wlId, 'OK', '제출', {
      worklog_id: wlId, status: WORKLOG_STATUS.SUBMITTED, version: nextVersion, item_count: items.length, history_count: activeLinks.length
    });
    var fresh = wlFindWorklog_(wlId);
    result = { worklog: wlBuildWorklogResponse_(me, scope, fresh), idempotent: false, version: WORKLOG_VERSION };
    wlIdemStore_(me, key, 'submit', hash, wlId, result);
    _wlTx = null;
  } catch (err) {
    wlTxRollback_(_wlTx); _wlTx = null; throw err;
  }
  return result;
}

function apiWorklogUpdate_(me, req) {
  req = req || {};
  var scope = wlScopeOf_(me);
  var worklogId = cleanText_(req.worklogId, 80);
  var wl = wlFindWorklog_(worklogId);
  if (!wl) throw wlWorklogNotFound_();
  if (String(wl.author_id) !== String(me.id)) {
    wlAudit_(me.id, 'DENY', 'WORKLOG', worklogId, 'DENIED', '수정 권한 없음', { worklog_id: worklogId });
    throw wlWorklogNotFound_();
  }
  if (String(wl.status) === WORKLOG_STATUS.DRAFT) throw appError_('임시저장 일지는 임시저장으로 고쳐 주세요.', 'IS_DRAFT');
  if (String(wl.status) === WORKLOG_STATUS.DELETED) throw appError_('취소된 일지는 수정할 수 없습니다.', 'DELETED_WORKLOG');
  var reason = cleanText_(req.reason, WORKLOG_LIMITS.REASON);
  if (!reason) throw appError_('변경 사유를 입력해 주세요.', 'BAD_REQUEST');
  var key = cleanText_(req.idempotencyKey, 80);
  var workDate = normDate_(req.workDate) || String(wl.work_date || todayKst_());
  var org = wlResolveOrg_(me, scope, req);
  var items = wlCleanItems_(me, scope, req, workDate);
  var hash = wlHash_(JSON.stringify(wlCanonical_('update', req, org, workDate, items)));
  var idem = wlIdemCheck_(me, key, 'update', hash);
  if (idem.hit && idem.result) return idem.result;

  var nowIso = nowIso_();
  _wlTx = wlTxBegin_();
  var result;
  try {
    // 변경 전 스냅샷(일반 내용만, 상담 상세 없음)을 새 버전으로 남긴다 — 원본 행을 조용히 덮어쓰지 않는다.
    wlWriteAppend_('REVISIONS', {
      revision_id: newId_('rv_', 8), worklog_id: worklogId, version: Number(wl.version || 1), reason: reason,
      author_id: String(me.id), snapshot_json: wlRawSnapshot_(wl), created_at: nowIso
    });
    var prevVersion = Number(wl.version || 1);
    var nextVersion = prevVersion + 1;
    wlWriteUpdate_('WORKLOGS', wl._row, {
      work_date: workDate, dept: org.dept, parish: org.parish, version: nextVersion, idempotency_key: key
    });
    wl.work_date = workDate; wl.dept = org.dept; wl.parish = org.parish; wl.version = nextVersion;
    wlSyncItemsAndLinks_(me, scope, wl, workDate, items, 'update');
    wlMaterializeHistories_(me, scope, wl, workDate, items, 'update');

    // 정책 2: 결재 완료된 일지 수정 — 결재 기록은 건드리지 않는다(무효화하지 않음).
    var approvals = wlRead_('APPROVALS').filter(function (a) {
      return String(a.target_type) === 'WORKLOG' && String(a.target_id) === worklogId;
    });
    var approvalStatus = '';
    for (var ai = 0; ai < approvals.length; ai++) {
      if (String(approvals[ai].status).toUpperCase() === 'APPROVED') { approvalStatus = approvals[ai].status; break; }
    }
    if (!approvalStatus && approvals.length) approvalStatus = approvals[approvals.length - 1].status;

    var activeLinks = wlLinksOf_(worklogId).filter(function (l) { return String(l.status) === WORKLOG_ACTIVE; });
    wlAudit_(me.id, 'UPDATE', 'WORKLOG', worklogId, 'OK', reason, {
      worklog_id: worklogId, previous_version: prevVersion, version: nextVersion,
      item_count: items.length, history_count: activeLinks.length, approval_preserved: true
    });
    var fresh = wlFindWorklog_(worklogId);
    result = {
      worklog: wlBuildWorklogResponse_(me, scope, fresh), idempotent: false, version: WORKLOG_VERSION,
      approval_preserved: true, approval_status: approvalStatus, previous_version: prevVersion
    };
    wlIdemStore_(me, key, 'update', hash, worklogId, result);
    _wlTx = null;
  } catch (err) {
    wlTxRollback_(_wlTx); _wlTx = null; throw err;
  }
  return result;
}

function apiWorklogDelete_(me, req) {
  req = req || {};
  var scope = wlScopeOf_(me);
  var worklogId = cleanText_(req.worklogId, 80);
  var wl = wlFindWorklog_(worklogId);
  if (!wl) throw wlWorklogNotFound_();
  if (String(wl.author_id) !== String(me.id)) {
    wlAudit_(me.id, 'DENY', 'WORKLOG', worklogId, 'DENIED', '취소 권한 없음', { worklog_id: worklogId });
    throw wlWorklogNotFound_();
  }
  var reason = cleanText_(req.reason, WORKLOG_LIMITS.REASON);
  var key = cleanText_(req.idempotencyKey, 80);
  var hash = wlHash_('delete|' + worklogId + '|' + reason);
  if (key) {
    var idem = wlIdemCheck_(me, key, 'delete', hash);
    if (idem.hit && idem.result) return idem.result;
  }
  if (String(wl.status) === WORKLOG_STATUS.DELETED) throw appError_('이미 취소된 일지입니다.', 'ALREADY_DELETED');

  var nowIso = nowIso_();
  _wlTx = wlTxBegin_();
  var result;
  try {
    var nextVersion = Number(wl.version || 1) + 1;
    // 소프트 삭제 — 어떤 행도 물리 삭제하지 않는다.
    wlWriteUpdate_('WORKLOGS', wl._row, {
      status: WORKLOG_STATUS.DELETED, deleted_at: nowIso, delete_reason: reason, version: nextVersion,
      idempotency_key: key || wl.idempotency_key
    });
    wl.status = WORKLOG_STATUS.DELETED; wl.version = nextVersion;
    var activeLinks = wlLinksOf_(worklogId).filter(function (l) { return String(l.status) === WORKLOG_ACTIVE; });
    var cancelledHistories = 0;
    for (var i = 0; i < activeLinks.length; i++) {
      var lk = activeLinks[i];
      wlWriteUpdate_('LINKS', lk._row, { status: WORKLOG_CANCELLED });
      var h = wlHistoryByHistoryId_(lk.history_id);
      if (h && String(h.status) === WORKLOG_ACTIVE) {
        wlWriteUpdate_('HISTORY', h._row, { status: WORKLOG_CANCELLED, version: Number(h.version || 1) + 1, updated_at: nowIso });
        cancelledHistories++;
      }
    }
    wlAudit_(me.id, 'DELETE', 'WORKLOG', worklogId, 'OK', reason, {
      worklog_id: worklogId, version: nextVersion, cancelled_links: activeLinks.length, cancelled_histories: cancelledHistories
    });
    var fresh = wlFindWorklog_(worklogId);
    result = { worklog: wlBuildWorklogResponse_(me, scope, fresh), idempotent: false, version: WORKLOG_VERSION };
    if (key) wlIdemStore_(me, key, 'delete', hash, worklogId, result);
    _wlTx = null;
  } catch (err) {
    wlTxRollback_(_wlTx); _wlTx = null; throw err;
  }
  return result;
}

function apiWorklogReassignMember_(me, req) {
  req = req || {};
  var scope = wlScopeOf_(me);
  var worklogId = cleanText_(req.worklogId, 80);
  var itemId = cleanText_(req.itemId, 60);
  var fromMemberId = cleanText_(req.fromMemberId, 80);
  var toMemberId = cleanText_(req.toMemberId, 80);
  var linkId = cleanText_(req.linkId, 60);
  var reason = cleanText_(req.reason, WORKLOG_LIMITS.REASON);
  var key = cleanText_(req.idempotencyKey, 80);

  var wl = wlFindWorklog_(worklogId);
  if (!wl) throw wlWorklogNotFound_();
  var allowedEdit = String(wl.author_id) === String(me.id) || isAdmin_(me);
  if (!allowedEdit) {
    wlAudit_(me.id, 'DENY', 'WORKLOG', worklogId, 'DENIED', '성도 정정 권한 없음', { worklog_id: worklogId });
    throw wlWorklogNotFound_();
  }
  if (String(wl.status) === WORKLOG_STATUS.DELETED) throw appError_('취소된 일지의 성도 연결은 정정할 수 없습니다.', 'DELETED_WORKLOG');
  if (!reason) throw appError_('정정 사유를 입력해 주세요.', 'BAD_REQUEST');
  if (!toMemberId) throw appError_('정정할 성도를 검색에서 선택해 주세요.', 'BAD_REQUEST');
  if (fromMemberId && toMemberId === fromMemberId) throw appError_('같은 성도로는 정정할 수 없습니다.', 'BAD_REQUEST');

  var hash = wlHash_('reassign|' + worklogId + '|' + itemId + '|' + fromMemberId + '|' + toMemberId + '|' + reason);
  if (key) {
    var idem0 = wlIdemCheck_(me, key, 'reassignMember', hash);
    if (idem0.hit && idem0.result) return idem0.result;
  }

  var links = wlLinksOf_(worklogId).filter(function (l) { return String(l.status) === WORKLOG_ACTIVE; });
  var oldLink = null;
  for (var i = 0; i < links.length; i++) {
    var l = links[i];
    if (linkId && String(l.link_id) !== linkId) continue;
    if (itemId && String(l.item_id) !== itemId) continue;
    if (fromMemberId && String(l.member_id) !== fromMemberId) continue;
    oldLink = l; break;
  }
  if (!oldLink) throw appError_('정정할 성도 연결을 찾을 수 없습니다.', 'BAD_REQUEST');
  if (String(oldLink.member_id) === String(toMemberId)) throw appError_('같은 성도로는 정정할 수 없습니다.', 'BAD_REQUEST');
  for (var j = 0; j < links.length; j++) {
    if (String(links[j].item_id) === String(oldLink.item_id) && String(links[j].member_id) === String(toMemberId)) {
      throw appError_('이 항목에 이미 연결된 성도입니다.', 'DUPLICATE_MEMBER');
    }
  }
  var newMember = wlFindMember_(toMemberId);
  if (!newMember || !wlMemberActive_(newMember)) throw appError_('정정할 성도를 찾을 수 없습니다.', 'BAD_REQUEST');
  if (!wlCanViewMember_(scope, newMember)) throw appError_('이 성도에 대한 권한이 없습니다.', 'FORBIDDEN');

  var oldHistory = wlHistoryByHistoryId_(oldLink.history_id);
  var oldDetail = oldLink.history_id ? wlReadRestricted_(oldLink.history_id) : null;
  if (oldDetail && oldDetail.detail_text && !wlRestrictedSs_()) {
    throw appError_('상담 상세 저장소를 열 수 없어 정정할 수 없습니다.', 'DETAIL_UNAVAILABLE');   // fail-closed
  }

  var nowIso = nowIso_();
  _wlTx = wlTxBegin_();
  var result;
  try {
    var oldItem = null;
    var items = wlItemsOf_(worklogId);
    for (var ii = 0; ii < items.length; ii++) if (String(items[ii].item_id) === String(oldLink.item_id)) { oldItem = items[ii]; break; }
    var nextVersion = Number(wl.version || 1) + 1;

    // 기존 연결·이력 취소(보존)
    wlWriteUpdate_('LINKS', oldLink._row, { status: WORKLOG_CANCELLED });
    if (oldHistory && String(oldHistory.status) === WORKLOG_ACTIVE) {
      wlWriteUpdate_('HISTORY', oldHistory._row, { status: WORKLOG_CANCELLED, version: Number(oldHistory.version || 1) + 1, updated_at: nowIso });
    }

    // 새 연결·이력 생성
    var newHistoryId = newId_('ph_', 8);
    var newLink = {
      link_id: newId_('lk_', 8), worklog_id: worklogId, item_id: String(oldLink.item_id), member_id: String(newMember.member_id),
      history_id: newHistoryId, record_type: oldLink.record_type || '심방', status: WORKLOG_ACTIVE, created_at: nowIso
    };
    wlWriteAppend_('LINKS', newLink);

    if (String(wl.status) === WORKLOG_STATUS.SUBMITTED) {
      wlWriteAppend_('HISTORY', {
        history_id: newHistoryId, member_id: String(newMember.member_id), item_id: String(oldLink.item_id),
        occurred_date: (oldHistory && oldHistory.occurred_date) || String(wl.work_date || todayKst_()),
        pastor_id: String((oldHistory && oldHistory.pastor_id) || wl.author_id),
        category: (oldHistory && oldHistory.category) || oldLink.record_type || '심방',
        public_summary: (oldHistory && oldHistory.public_summary) || (oldItem ? String(oldItem.content || '').slice(0, WORKLOG_LIMITS.SUMMARY) : ''),
        follow_up_date: (oldHistory && oldHistory.follow_up_date) || '',
        org_grand_parish_snapshot: newMember.grand_parish || '', org_parish_snapshot: newMember.parish || '',
        org_cell_snapshot: newMember.cell || '', org_year_snapshot: String(newMember.affiliation_year || ''),
        status: WORKLOG_ACTIVE, version: 1, updated_at: nowIso
      });
      // 상담 상세는 잘못 연결된 옛 이력에서 새 이력으로 옮긴다(옛 행 제거 · 새 행에만 보관).
      if (oldDetail && oldDetail.detail_text) {
        var allowed = [];
        try { allowed = JSON.parse(oldDetail.allowed_user_ids || '[]'); } catch (e) { allowed = []; }
        if (!Array.isArray(allowed)) allowed = [];
        if (!wlListHas_(allowed, me.id)) allowed.push(String(me.id));
        wlPutDetail_(newHistoryId, oldDetail.detail_text, allowed, me.id);
        wlDeleteDetail_(String(oldLink.history_id));
      }
    }
    wlWriteUpdate_('WORKLOGS', wl._row, { version: nextVersion, idempotency_key: key || wl.idempotency_key });
    wl.version = nextVersion;

    wlAudit_(me.id, 'REASSIGN_MEMBER', 'WORKLOG', worklogId, 'OK', reason, {
      worklog_id: worklogId, item_id: String(oldLink.item_id),
      from_link_id: String(oldLink.link_id), to_link_id: String(newLink.link_id),
      from_history_id: String(oldLink.history_id || ''), to_history_id: newHistoryId,
      from_member_id: String(oldLink.member_id), to_member_id: String(newMember.member_id), version: nextVersion
    });
    var fresh = wlFindWorklog_(worklogId);
    result = { worklog: wlBuildWorklogResponse_(me, scope, fresh), idempotent: false, version: WORKLOG_VERSION };
    if (key) wlIdemStore_(me, key, 'reassignMember', hash, worklogId, result);
    _wlTx = null;
  } catch (err) {
    wlTxRollback_(_wlTx); _wlTx = null; throw err;
  }
  return result;
}

/** 관리자 전용: 교적 1건 등록(고유번호는 서버가 발급 · 이름으로 기존 행을 찾지 않는다). */
function apiWorklogMemberAdd_(me, req) {
  requireAdmin_(me);
  var input = (req && req.member && typeof req.member === 'object') ? req.member : (req || {});
  var m = wlRegisterMember_(input, me.id);
  wlAudit_(me.id, 'CREATE', 'MEMBER', String(m.member_id), 'OK', '교적 등록', { member_id: String(m.member_id) });
  return { member: wlPublicMember_(m), version: WORKLOG_VERSION };
}

var API_ACTIONS = {
  'sync': { write: false, fn: apiSync_ },
  'task.create': { write: true, fn: apiTaskCreate_ },
  'task.get': { write: true, fn: apiTaskGet_ },
  'task.comment': { write: true, fn: apiTaskComment_ },
  'task.status': { write: true, fn: apiTaskStatus_ },
  'task.nudge': { write: true, fn: apiTaskNudge_ },
  'task.archive': { write: true, fn: apiTaskArchive_ },
  'task.delete': { write: true, fn: apiTaskDelete_ },
  'task.assign': { write: true, fn: apiTaskAssign_ },
  'task.poll': { write: false, fn: apiTaskPoll_ },
  'group.get': { write: true, fn: apiGroupGet_ },
  'group.poll': { write: false, fn: apiGroupPoll_ },
  'group.post': { write: true, fn: apiGroupPost_ },
  'group.read': { write: true, fn: apiGroupRead_ },
  'rooms.list': { write: false, fn: apiRoomsList_ },
  'room.create': { write: true, fn: apiRoomCreate_ },
  'room.update': { write: true, fn: apiRoomUpdate_ },
  'notice.list': { write: false, fn: apiNoticeList_ },
  'notice.create': { write: true, fn: apiNoticeCreate_ },
  'notice.update': { write: true, fn: apiNoticeUpdate_ },
  'notice.unpin': { write: true, fn: apiNoticeUnpin_ },
  'notice.delete': { write: true, fn: apiNoticeDelete_ },
  'backup.manifest': { write: false, fn: apiBackupManifest_ },
  'calendar.list': { write: false, fn: apiCalendarList_ },
  'settings.myNas.update': { write: true, fn: apiSettingsMyNasUpdate_ },
  'admin.member.nas.update': { write: true, fn: apiAdminMemberNasUpdate_ },
  'admin.members.list': { write: false, fn: apiAdminMembersList_ },
  'member.add': { write: true, fn: apiMemberAdd_ },
  'member.update': { write: true, fn: apiMemberUpdate_ },
  'member.reissue': { write: true, fn: apiMemberReissue_ },
  'member.delete': { write: true, fn: apiMemberDelete_ },
  'me.update': { write: true, fn: apiMeUpdate_ },
  'push.subscribe': { write: true, fn: apiPushSubscribe_ },
  'push.unsubscribe': { write: true, fn: apiPushUnsubscribe_ },
  'push.test': { write: true, fn: apiPushTest_ },
  'settings.update': { write: true, fn: apiSettingsUpdate_ },
  'file.get': { write: false, fn: apiFileGet_ },
  'file.thumb': { write: false, fn: apiFileThumb_ },   // v1.7.3: 사진 썸네일(비공개 공유드라이브 사진도 폰에서 바로)
  'file.thumbs': { write: false, fn: apiFileThumbs_ }, // v1.7.4: 사진 썸네일 묶음(최대 10장 · 빈 기기에서 한 번에)
  'upload.simple': { write: true, fn: apiUploadSimple_ },
  'upload.session': { write: true, fn: apiUploadSession_ },
  'upload.complete': { write: true, fn: apiUploadComplete_ },
  'upload.list': { write: false, fn: apiUploadList_ },
  'upload.resume': { write: false, fn: apiUploadResume_ },
  'upload.discard': { write: true, fn: apiUploadDiscard_ },
  'notif.readAll': { write: true, fn: apiNotifReadAll_ },
  /* v1.8.0 업무일지·교적 연동 (1차 MVP) */
  'worklog.list': { write: false, fn: apiWorklogList_ },
  'worklog.get': { write: true, fn: apiWorklogGet_ },
  'worklog.saveDraft': { write: true, fn: apiWorklogSaveDraft_ },
  'worklog.submit': { write: true, fn: apiWorklogSubmit_ },
  'worklog.update': { write: true, fn: apiWorklogUpdate_ },
  'worklog.delete': { write: true, fn: apiWorklogDelete_ },
  'worklog.reassignMember': { write: true, fn: apiWorklogReassignMember_ },
  'worklog.member.add': { write: true, fn: apiWorklogMemberAdd_ },
  'worklog.audit.list': { write: false, fn: apiWorklogAuditList_ },
  /* v1.8.1 일지권한(담당 부서·교구) 관리자 편집 · 본인 담당 부서·교구(표시) */
  'worklog.scopes.list': { write: false, fn: apiWorklogScopesList_ },
  'worklog.scopes.update': { write: true, fn: apiWorklogScopesUpdate_ },
  'profile.assignment.get': { write: false, fn: apiProfileAssignmentGet_ },
  'profile.assignment.update': { write: true, fn: apiProfileAssignmentUpdate_ },
  'member.search': { write: false, fn: apiMemberSearch_ },
  'pastoral.history': { write: true, fn: apiPastoralHistory_ },
  'pastoral.detail.get': { write: true, fn: apiPastoralDetailGet_ }
};

/* =====================================================================
 * 10. HTTP 진입점
 * ===================================================================== */

function jsonOutput_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}

function doGet(e) {
  var action = (e && e.parameter && e.parameter.action) || '';
  if (action === 'ping') {
    return jsonOutput_({ ok: true, data: { app: APP.CODE, name: APP.NAME, version: APP.VERSION, time: nowIso_(), timezone: APP.TIME_ZONE, setupDone: !!dbId_(), pushConfigured: pushConfigured_() } });
  }
  return jsonOutput_({ ok: true, data: { app: APP.CODE, name: APP.NAME, version: APP.VERSION, message: 'POST JSON API', setupDone: !!dbId_() } });
}

function doPost(e) {
  var request = {};
  try {
    var raw = (e && e.postData && e.postData.contents) || '{}';
    request = JSON.parse(raw);
  } catch (err) {
    return jsonOutput_({ ok: false, code: 'BAD_REQUEST', error: '요청 본문이 올바른 JSON이 아닙니다.' });
  }
  return handleApiRequest_(request);
}

function handleApiRequest_(request) {
  // 실행 단위 상태 초기화(테스트 환경은 한 컨텍스트에서 여러 요청을 연달아 실행하므로 매 요청 명시적으로 비운다)
  _tableCache = {};
  _sheetCache = {};
  _wlTableCache = {};
  _wlTx = null;
  __dirtyExec = false;
  _lockHeld = false;
  _pushQueue = [];
  // v1.7.9: 요청별 시간 계측 시작 — 응답의 meta.timings(숫자만)로 돌려준다
  _reqTiming = { phase: 'main', lockWaitMs: 0, readMs: 0, writeMs: 0, postLockMs: 0 };
  var tStart = nowMs_();
  var action = String((request && request.action) || '');
  if (action === 'ping') {
    var pingMeta = timingMeta_(tStart);
    _reqTiming = null;
    return jsonOutput_({ ok: true, data: { app: APP.CODE, name: APP.NAME, version: APP.VERSION, time: nowIso_(), timezone: APP.TIME_ZONE, setupDone: !!dbId_(), pushConfigured: pushConfigured_() }, meta: pingMeta });
  }
  var entry = API_ACTIONS[action];
  if (!entry) { _reqTiming = null; return jsonOutput_({ ok: false, code: 'UNKNOWN_ACTION', error: '알 수 없는 요청입니다: ' + action }); }
  var lock = null;
  var released = false;
  try {
    if (entry.write) {
      lock = LockService.getScriptLock();
      var tLock = nowMs_();
      try { lock.waitLock(20000); } catch (le) { _reqTiming.lockWaitMs += Math.max(0, nowMs_() - tLock); throw appError_('서버가 다른 요청을 처리 중입니다. 잠시 후 다시 시도하세요.', 'BUSY'); }
      _reqTiming.lockWaitMs += Math.max(0, nowMs_() - tLock);
      _lockHeld = true;
    }
    var me = requireMember_(request.token);
    var data = entry.fn(me, request);
    if (entry.write) {
      // 쓰기 요청이 성공하면 데이터 버전을 올린다(경량 sync 가 변경 없음을 알아챌 수 있도록).
      // task.get 은 실제 변화(addedSystem: 미확인→확인)가 있을 때만, group.get·group.read 는 개인 읽음 기록만 바뀌므로 올리지 않는다.
      var shouldBump = (action === 'task.get') ? !!(data && data.addedSystem) : !(action === 'group.read' || action === 'group.get');
      if (shouldBump) {
        var dvAfter = bumpDataVersion_();
        if (data && typeof data === 'object' && (action === 'task.create' || action === 'task.comment' || action === 'task.assign' || action === 'group.post' || action === 'room.create' || action === 'room.update' || action === 'notice.create' || action === 'notice.update' || action === 'notice.unpin' || action === 'notice.delete' || action === 'settings.myNas.update' || action === 'admin.member.nas.update')) data.dataVersion = dvAfter;
      }
    }
    // 락을 먼저 풀고(또는 읽기 요청이면 그대로) 미뤄 둔 푸시를 보낸다 — 푸시 네트워크가 다른 요청을 막지 않게.
    var tPost = nowMs_();
    if (lock) { try { lock.releaseLock(); } catch (e3) { /* ignore */ } lock = null; _lockHeld = false; released = true; }
    _lockHeld = false;
    _reqTiming.phase = 'post';   // 락을 놓은 뒤 구간 — 여기서의 시트 접근은 postLockMs 로 따로 잰다
    try { drainPostLockPush_(); } catch (e4) { /* 푸시 실패는 5분 트리거가 재시도 */ }
    _reqTiming.postLockMs += Math.max(0, nowMs_() - tPost);
    _reqTiming.phase = 'main';
    return jsonOutput_({ ok: true, data: data, meta: timingMeta_(tStart) });
  } catch (error) {
    // 오류 응답도 락을 푼 뒤 보낸다
    if (lock) { try { lock.releaseLock(); } catch (e3) { /* ignore */ } lock = null; }
    _lockHeld = false;
    _pushQueue = [];
    var code = (error && error.code) || 'ERROR';
    var message = (error && error.message) || String(error);
    try { console.log('API 오류 [' + action + '] ' + code + ': ' + ((error && error.stack) || message)); } catch (e2) { /* ignore */ }
    var errOut = { ok: false, code: code, error: message };
    if (error && error.info) errOut.info = error.info;
    errOut.meta = timingMeta_(tStart);
    return jsonOutput_(errOut);
  } finally {
    if (lock) { try { lock.releaseLock(); } catch (e3) { /* ignore */ } }
    _lockHeld = false;
    _reqTiming = null;
  }
}

/* =====================================================================
 * 11. 초기 설정·진단 (편집기에서 직접 실행)
 * ===================================================================== */

function firstSetup() {
  if (dbId_()) {
    throw new Error('이미 초기 설정이 끝났습니다 (WT_DB_ID=' + dbId_() + '). 다시 하려면 resetSetupForTest() 를 먼저 실행하세요.');
  }
  var ss = SpreadsheetApp.create('교회 업무지시 DB');
  ensureSheetsIn_(ss);
  setProp_('WT_DB_ID', ss.getId());
  _ssCache = ss;
  _tableCache = {};
  _sheetCache = {};
  setSetting_('appName', APP.NAME);
  setSetting_('sharedDriveName', '인천성산교회 행정 파일 공용');
  setSetting_('driveFolderName', '업무지시_자료');
  setSetting_('defaultNotify', JSON.stringify({ quietEnabled: true, quietStart: '22:00', quietEnd: '07:00', skipWorship: true, pushEnabled: true }));
  setSetting_('worshipWindows', JSON.stringify(DEFAULT_WORSHIP_WINDOWS));
  ensureDefaultRoom_();   // 「채팅방」 시트: 전체 채팅방(id='group', type='all') 행
  var email = '';
  try { email = Session.getEffectiveUser().getEmail(); } catch (e) { /* ignore */ }
  generateVapidKeys_(email ? ('mailto:' + email) : 'mailto:admin@example.com');
  var adminName = getProp_('WT_ADMIN_NAME') || '관리자';
  var adminRole = getProp_('WT_ADMIN_ROLE') || '관리자';
  var nowIso = nowIso_();
  var admin = { id: 'u' + randomHex_(4), token: newToken_(), name: adminName, role: adminRole, isAdmin: 'Y', active: 'Y', createdAt: nowIso, lastAccessAt: '', notifyJson: JSON.stringify(defaultNotify_()), group: GROUPS.PASTOR };
  appendRow_('MEMBERS', admin);
  var folderInfo = '';
  try { var root = ensureRootFolder_(); folderInfo = root.getName() + ' (' + root.getId() + ')'; } catch (e) { folderInfo = '폴더 연결 보류: ' + e.message; }
  console.log('=== 교회 업무지시 firstSetup 완료 ===');
  console.log(showSetupInfo());
  return { spreadsheetId: ss.getId(), spreadsheetUrl: ss.getUrl(), rootFolder: folderInfo, adminToken: admin.token };
}

function showSetupInfo() {
  var ss = SpreadsheetApp.openById(dbId_());
  var admin = null;
  readTable_('MEMBERS').forEach(function (m) { if (isAdmin_(m) && !admin) admin = m; });
  var info = {
    app: APP.NAME + ' ' + APP.VERSION,
    dbId: dbId_(),
    spreadsheetUrl: ss.getUrl(),
    rootFolderId: getProp_('WT_ROOT_FOLDER_ID'),
    pushConfigured: pushConfigured_(),
    relayConfigured: !!getProp_('WT_PUSH_RELAY_URL'),
    adminName: admin ? admin.name : '',
    adminInviteUrl: admin ? (APP.PUBLIC_URL + '#token=' + admin.token) : ''
  };
  var text = JSON.stringify(info, null, 2);
  console.log(text);
  return text;
}

function resetAdminToken() {
  var members = readTable_('MEMBERS');
  var admin = null;
  members.forEach(function (m) { if (isAdmin_(m) && !admin) admin = m; });
  if (!admin) throw new Error('관리자가 없습니다.');
  var token = newToken_();
  updateRow_('MEMBERS', admin._row, { token: token });
  var url = APP.PUBLIC_URL + '#token=' + token;
  console.log('새 관리자 초대 링크: ' + url);
  return url;
}

/** 편집기에서 직접 실행하는 암호화 자가진단 (RFC 8291 시험벡터 + ECDSA 자체검증) */
function selfTestCrypto() {
  var pt = CRYPTO.utf8Encode('When I grow up, I want to be a watermelon');
  var asPriv = CRYPTO.bytesToBig(CRYPTO.b64UrlDecode('yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw'));
  var asPub = CRYPTO.getPublicKey(asPriv);
  var uaPub = CRYPTO.b64UrlDecode('BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4');
  var auth = CRYPTO.b64UrlDecode('BTBZMqHH6r4Tts7J_aSIgg');
  var salt = CRYPTO.b64UrlDecode('DGv6ra1nlYgDCS1FRnbzlw');
  var body = CRYPTO.encryptPush(uaPub, auth, pt, { asPrivateD: asPriv, asPublic: asPub, salt: salt });
  var expected = 'DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN';
  var rfc = CRYPTO.b64UrlEncode(body) === expected;
  var priv = CRYPTO.randomScalar();
  var pub = CRYPTO.getPublicKey(priv);
  var msg = CRYPTO.utf8Encode('vapid self test');
  var okSig = CRYPTO.verifyEcdsa(pub, msg, CRYPTO.ecdsaSign(priv, msg));
  var keys = getVapidKeys_();
  var result = { rfc8291Vector: rfc, ecdsaSelfVerify: okSig, vapidPublicKey: keys ? CRYPTO.b64UrlEncode(vapidPublicBytes_(keys)) : '' };
  console.log(JSON.stringify(result));
  return JSON.stringify(result);
}

