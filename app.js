/* 인천성산교회 업무지시 — 프론트엔드 (바닐라 JS SPA, 카톡형 모바일 PWA) */
(function () {
  'use strict';

  /* =====================================================================
   * 0. 상수·상태
   * ===================================================================== */
  var APP_VERSION = '1.8.0';   // index.html 의 ?v=1.8.0 · sw.js CACHE_NAME v18 · gas-backend APP.VERSION 1.8.0(업무일지·교적 연동 1차 MVP 포함이라 함께 배포)
  var SW_RELOAD_KEY = 'wt_sw_reloaded_at';
  var DEFAULT_API_URL = 'https://script.google.com/macros/s/AKfycbyX6-iEgmtZHEd11DFt9N85uL4x3GZJ6kAoGBKR3BKiogp_vKVE998UaboAuPJOOhae/exec';
  var LS_TOKEN = 'wt_token_v1';
  /* v1.7.2: 로그인 토큰 영구 보관(삼중 미러) + 알림 소리·진동 설정 */
  var LS_PENDING_TOKEN = 'wt_pending_token_v1';   // 검증 전 초대 링크 토큰(새로고침·SW 갱신으로 로그인이 끊기지 않게 24시간 보관)
  var LS_NOTIFY_PREFS = 'wt_notify_prefs_v1';
  var APP_DB_NAME = 'wt_app_v1';                 // IndexedDB — auth(토큰) · prefs(알림 설정) 공용
  var APP_DB_VERSION = 1;
  var DB_AUTH_STORE = 'auth';
  var DB_PREFS_STORE = 'prefs';
  var AUTH_CACHE_NAME = 'wt-auth-v1';            // Cache Storage 비공개 미러 — sw.js activate 정리에서 보존
  var PENDING_TOKEN_TTL_MS = 24 * 3600 * 1000;
  var LS_API = 'wt_api_v1';
  var LS_CACHE_PREFIX = 'wt_cache_v1_';
  var LS_GROUP_CACHE_PREFIX = 'wt_group_v1_';
  var LS_ROOMS_CACHE_PREFIX = 'wt_rooms_v1_';
  var LS_OUTBOX_PREFIX = 'wt_outbox_v1_';
  var LS_NOTIF_SEEN = 'wt_notif_seen_v1';
  var GROUP_ID = 'group';            // 예약 taskId — 전체 채팅방(업무 행 없음)
  var ALL_ROOM_NAME = '전체 채팅방';
  var DEFAULT_ADMIN_HELPER = 'https://iseongsan-web.github.io/church-admin-helper/';
  var UPLOAD_IDB_NAME = 'wt_uploads_v1';
  var UPLOAD_IDB_STORE = 'jobs';
  var UPLOAD_IDB_MAX_BLOB = 50 * 1024 * 1024;   // IndexedDB 자동 저장 Blob 상한 50MB (초과는 파일 재선택 이어올리기)
  /* v1.7.3: 사진 카톡형 미리보기·고속 업로드 */
  var LS_PHOTO_ORIG = 'wt_photo_orig_v1';        // '원본 화질로 올리기' 토글(기본 꺼짐 = 자동 최적화)
  var PHOTO_MAX_DIM = 1600;                      // 자동 최적화 시 긴 변 최대 픽셀
  var PHOTO_JPEG_QUALITY = 0.80;                 // 자동 최적화 JPEG 품질
  var PHOTO_SKIP_BYTES = 350 * 1024;             // 이 이하이면서 1600px 이하인 사진은 재압축하지 않음
  var THUMB_SZ_SMALL = 512;                      // 말풍선 썸네일 크기
  var THUMB_SZ_LARGE = 1600;                     // 라이트박스 큰 미리보기 크기
  var THUMB_CONCURRENCY = 4;                     // 썸네일 동시 요청 수
  /* v1.7.4: 사진 썸네일 영구 캐시 — Cache Storage wt-thumb-v1 (sw.js activate 정리에서 보존) + 묶음 로딩 */
  var THUMB_CACHE_NAME = 'wt-thumb-v1';          // 첨부 id + 크기(att…_512 / att…_1600) 키로 보관
  var THUMB_CACHE_MAX_COUNT = 150;               // 최대 보관 장수(오래된 것부터 정리)
  var THUMB_CACHE_MAX_BYTES = 25 * 1024 * 1024;  // 최대 보관 용량 25MB
  var THUMB_BATCH_MAX = 10;                      // file.thumbs 한 번에 최대 첨부 수(서버 상한과 같음)
  var PHOTO_UPLOAD_CONCURRENCY = 3;              // 사진 묶음 업로드 동시 수(서버 락·한도는 그대로)
  var STATUS = { UNREAD: '미확인', READ: '확인', DOING: '진행중', DONE: '완료' };
  var STATUS_ORDER = ['미확인', '확인', '진행중', '완료'];
  /* 직군(group): 교역자(pastor) · 사무직원(office) · 관리직원(facility) / 업무 분류(category)는 여기에 공통(common)을 더합니다. */
  var GROUP_LABELS = { pastor: '교역자', office: '사무직원', facility: '관리직원', common: '공통' };
  var MEMBER_GROUPS = ['pastor', 'office', 'facility'];
  var TASK_CATEGORIES = ['pastor', 'office', 'facility', 'common'];
  var GROUP_FILTERS = [
    { key: 'all', label: '전체' },
    { key: 'pastor', label: '교역자' },
    { key: 'office', label: '사무직원' },
    { key: 'facility', label: '관리직원' }
  ];
  var ROLE_SUGGESTIONS = ['담임목사', '목사', '전도사', '사무직원', '관리직원', '권사', '집사', '간사']; 
  var DAY_NAMES = ['일', '월', '화', '수', '목', '금', '토'];
  var WEEKDAYS = ['일요일', '월요일', '화요일', '수요일', '목요일', '금요일', '토요일'];
  var AVATAR_COLORS = ['#5b8def', '#e6a23c', '#56b883', '#b37feb', '#f56c6c', '#3aa6b9', '#8a7ff0', '#d48a5f', '#6f9c5a', '#c75d9b'];

  function freshGroupState(roomId) {
    var rid = roomId || '';
    return { roomId: rid, messages: [], lastSeq: 0, readSeq: 0, summary: null, channel: { id: rid || GROUP_ID, title: '채팅방', type: '', lastSeq: 0, readSeq: 0, memberCount: 0, members: [], canManage: false, archived: false, activeNotice: null }, loading: false, loaded: false, pollVersion: '', badges: {}, draft: '', pendingFiles: [], sending: false, activeNotice: null, noticeExpanded: false };
  }

  var state = {
    token: '', me: null, myNas: null, members: [], settings: { worshipWindows: [], defaultNotify: {} }, tasks: [], notifications: [], unreadNotif: 0,
    serverTime: '', version: '', cachedAt: 0,
    outsideWorkHours: false, workHoursLabel: '', nextOpenAt: '',
    view: 'group', rooms: [], roomsLoaded: false, roomsLoading: false, activeRoomId: null, roomCreate: null, roomEdit: null,
    calendar: { year: 0, month: 0, selected: '', data: null, loading: false, error: '' },
    worklog: freshWorklogState(),   // v1.8.0 업무일지·교적 — 메모리 전용(로컬 저장 금지)
    filter: 'all', groupFilter: 'all', targetFilter: '', showArchived: false,
    memberDetailId: null, memberEditId: null, nasEditId: null,
    overlayMode: null, openTaskId: null, taskDetail: null, taskLastSeq: 0, taskReturnTo: null, loadingTask: false, pollingTask: false,
    compose: null, pendingFiles: [], msgPendingFiles: [], msgDraft: '', fileTarget: '',
    composeCreatedTaskId: '', composeResult: null, upload: null, uploadJob: null,
    uploadQueue: [], failedUploadJob: null, pendingUploads: [],
    group: freshGroupState(null), syncingGroup: false, syncingRooms: false,
    /* v1.7.9: 진행 중인 읽기 폴링의 약속 — 같은 폴링이 겹치면 새 요청을 만들지 않고 이 약속을 그대로 돌려준다 */
    syncPromise: null, taskPollPromise: null, groupPollPromise: null, roomsPollPromise: null, roomsLoadPromise: null,
    assign: null, assignBusy: false, optimisticAssigns: {}, assignInflight: {}, assignDrafts: {},
    notices: {}, noticeUi: { editor: null, historyRoomId: '', busy: false },
    outbox: [],
    swReg: null, swHadController: false,
    adminView: null, sheetOpen: false, sheetKind: '', nasSheetView: '',
    syncing: false, loggedIn: false, sendingMsg: false, sendingTask: false, statusBusy: false,
    dataVersion: '', lastSyncAt: 0, swPendingReload: false, manualCopyText: '', authChecking: false, notifyPrefs: null,
    uploadOriginalQuality: false, lightbox: null,
    installPrompt: null, pushStatus: null, pushBusy: false,
    taskTimer: null, syncTimer: null, toastTimer: null, groupReadTimer: null,
    pendingTaskFromUrl: '', pendingGroupFromUrl: false, pendingRoomFromUrl: ''
  };
  var attCache = {};      // fileId -> dataURL (원본 내려받기)
  var attMetaCache = {};  // fileId -> {name, mime, driveUrl}
  var thumbCache = {};    // cacheKey('attId_512' / 'attId_1600') -> dataURL — 세션 메모리 캐시(동기 0ms 표시)
  var thumbPending = {};  // 진행 중 Promise (재렌더 때 중복 요청 방지) — file.thumbs 묶음도 여기서 합침
  var localPreviewByAttId = {};  // 서버에 올라간 뒤에도 내가 보낸 사진은 로컬 blob 미리보기 유지(깜빡임 0)
  var attDims = {};       // attId -> {w, h} (썸네일 응답의 원본 비율 — 로딩 스켈레톤 크기)
  var thumbQueueState = { active: 0, queue: [] };
  var shownNotifIds = {};
  var notifSeenInitialized = false;

  /* =====================================================================
   * 1. 작은 유틸
   * ===================================================================== */
  function $(id) { return document.getElementById(id); }
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function pad2(n) { return (n < 10 ? '0' : '') + n; }
  function roParticle(word) {
    var w = String(word || '');
    if (!w) return '로';
    var c = w.charCodeAt(w.length - 1);
    if (c < 0xAC00 || c > 0xD7A3) return '로';
    return ((c - 0xAC00) % 28) > 0 ? '으로' : '로';
  }
  function toDate(iso) { var d = new Date(iso); return isNaN(d.getTime()) ? new Date() : d; }
  function kstParts(iso) {
    var d = toDate(iso);
    var t = new Date(d.getTime() + 9 * 3600 * 1000);
    return { y: t.getUTCFullYear(), mo: t.getUTCMonth() + 1, d: t.getUTCDate(), dow: t.getUTCDay(), h: t.getUTCHours(), mi: t.getUTCMinutes(), key: t.getUTCFullYear() + '-' + pad2(t.getUTCMonth() + 1) + '-' + pad2(t.getUTCDate()) };
  }
  function fmtClock(iso) {
    var p = kstParts(iso);
    var ampm = p.h < 12 ? '오전' : '오후';
    var h12 = p.h % 12; if (h12 === 0) h12 = 12;
    return ampm + ' ' + h12 + ':' + pad2(p.mi);
  }
  function fmtTime(iso) {
    var p = kstParts(iso);
    var now = kstParts(new Date().toISOString());
    if (p.key === now.key) return fmtClock(iso);
    var y = kstParts(new Date(Date.now() - 86400000).toISOString());
    if (p.key === y.key) return '어제';
    if (p.y === now.y) return p.mo + '월 ' + p.d + '일';
    return p.y + '. ' + p.mo + '. ' + p.d + '.';
  }
  function fmtDateDivider(iso) {
    var p = kstParts(iso);
    return p.y + '년 ' + p.mo + '월 ' + p.d + '일 ' + WEEKDAYS[p.dow];
  }
  function fmtDateShort(iso) {
    var p = kstParts(iso);
    return p.y + '.' + pad2(p.mo) + '.' + pad2(p.d);
  }
  function fmtDue(dateStr) {
    if (!dateStr) return '';
    dateStr = String(dateStr).slice(0, 10);
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(dateStr);
    if (!m) return dateStr;
    var d = new Date(Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3])));
    return m[2].replace(/^0/, '') + '월 ' + m[3].replace(/^0/, '') + '일(' + DAY_NAMES[d.getUTCDay()] + ')';
  }
  function fmtDueLeft(dateStr) {
    if (!dateStr) return '';
    dateStr = String(dateStr).slice(0, 10);
    var now = kstParts(new Date().toISOString());
    var today = Date.UTC(now.y, now.mo - 1, now.d);
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(dateStr);
    if (!m) return '';
    var due = Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
    var diff = Math.round((due - today) / 86400000);
    if (diff === 0) return '오늘 마감';
    if (diff === 1) return '내일 마감';
    if (diff > 1) return 'D-' + diff;
    return Math.abs(diff) + '일 지남';
  }
  function fmtSize(bytes) {
    var n = Number(bytes || 0);
    if (n < 1024) return n + 'B';
    if (n < 1024 * 1024) return (n / 1024).toFixed(n < 10240 ? 1 : 0) + 'KB';
    if (n < 1024 * 1024 * 1024) return (n / 1024 / 1024).toFixed(1) + 'MB';
    return (n / 1024 / 1024 / 1024).toFixed(2) + 'GB';
  }
  /* ---------- 첨부 한도(서버 설정값) : 최대 100개 · 파일당 1GB · 10MB 초과는 공유드라이브 직접 업로드 ---------- */
  function maxFileBytes() { return Number((state.settings && state.settings.maxFileMB) || 1024) * 1024 * 1024; }
  function maxFilesPerMessage() { return Number((state.settings && state.settings.maxFiles) || 100); }
  function directThresholdBytes() { return Number((state.settings && state.settings.directThresholdMB) || 10) * 1024 * 1024; }
  function uploadChunkBytes() { return Number((state.settings && state.settings.chunkSizeBytes) || (8 * 1024 * 1024)); }
  function maxMBLabel() {
    var mb = Number((state.settings && state.settings.maxFileMB) || 1024);
    if (mb >= 1024) return (mb % 1024 === 0 ? (mb / 1024) : (mb / 1024).toFixed(1)) + 'GB';
    return mb + 'MB';
  }
  function thresholdLabel() { return Number((state.settings && state.settings.directThresholdMB) || 10) + 'MB'; }
  function isDirectItem(f) {
    if (!f) return false;
    if (willAutoCompressItem(f)) return false;   // v1.7.3: 사진은 자동 최적화(≤1600px JPEG)로 작아져 소용량 경로로 빠르게 올라간다
    return !!(f.kind === 'direct' || Number(f.size || 0) > directThresholdBytes());
  }
  function pendingTotalSize(list) { var t = 0; (list || []).forEach(function (f) { t += Number(f.size || 0); }); return t; }
  function initialOf(name) {
    var s = String(name || '?').trim();
    if (!s) return '?';
    return s.slice(0, 1).toUpperCase();
  }
  function hashStr(s) { var h = 0; s = String(s || ''); for (var i = 0; i < s.length; i++) h = ((h << 5) - h + s.charCodeAt(i)) | 0; return Math.abs(h); }
  function avatarColor(id) { return AVATAR_COLORS[hashStr(id) % AVATAR_COLORS.length]; }
  function avatarHtml(name, id, cls) {
    return '<span class="avatar ' + (cls || '') + '" style="background:' + avatarColor(id || name) + '">' + esc(initialOf(name)) + '</span>';
  }
  function toast(msg, ms) {
    var t = $('toast'); if (!t) return;
    t.textContent = msg; t.classList.remove('hidden');
    clearTimeout(state.toastTimer);
    state.toastTimer = setTimeout(function () { t.classList.add('hidden'); }, ms || 2600);
  }
  /* v1.7.4: 한 번 누르면 바로 이어서 할 동작(예: 배정 다시 시도)이 있는 토스트 */
  function toastAction(msg, actionLabel, onAction, ms) {
    var t = $('toast'); if (!t) return;
    t.innerHTML = '';
    var span = document.createElement('span'); span.textContent = msg;
    var btn = document.createElement('button'); btn.type = 'button'; btn.className = 'toast-action'; btn.textContent = actionLabel;
    btn.addEventListener('click', function (ev) {
      ev.preventDefault(); ev.stopPropagation();
      t.classList.add('hidden'); clearTimeout(state.toastTimer);
      try { onAction(); } catch (e) { /* ignore */ }
    });
    t.appendChild(span); t.appendChild(btn);
    t.classList.remove('hidden');
    clearTimeout(state.toastTimer);
    state.toastTimer = setTimeout(function () { t.classList.add('hidden'); }, ms || 4000);
  }
  function setSyncBadge(text) {
    var b = $('syncBadge'); if (!b) return;
    if (text) { b.textContent = text; b.classList.remove('hidden'); } else { b.classList.add('hidden'); }
  }
  function memberById(id) { for (var i = 0; i < state.members.length; i++) if (String(state.members[i].id) === String(id)) return state.members[i]; return null; }
  function memberName(id) { var m = memberById(id); return m ? m.name : '알 수 없음'; }
  function activeMembers() { return state.members.filter(function (m) { return m.active; }); }
  function memberGroup(m) { var g = m && m.group; return (g === 'office' || g === 'facility') ? g : 'pastor'; }
  function taskCategory(t) { var c = t && t.category; return (c === 'pastor' || c === 'office' || c === 'facility') ? c : 'common'; }
  function groupLabel(g) { return GROUP_LABELS[g] || GROUP_LABELS.pastor; }
  function groupPillHtml(g, cls) { return '<span class="pill gpill gp-' + esc(g) + (cls ? ' ' + cls : '') + '">' + esc(groupLabel(g)) + '</span>'; }
  function roleDatalistHtml(id) {
    var opts = ROLE_SUGGESTIONS.map(function (r) { return '<option value="' + esc(r) + '"></option>'; }).join('');
    return '<datalist id="' + esc(id || 'roleOptions') + '">' + opts + '</datalist>';
  }
  function groupSelectOptions(selected) {
    return MEMBER_GROUPS.map(function (g) {
      return '<option value="' + g + '"' + (selected === g ? ' selected' : '') + '>' + esc(GROUP_LABELS[g]) + '</option>';
    }).join('');
  }
  function matchesGroup(t, g) {
    if (!g || g === 'all') return true;
    var c = taskCategory(t);
    return c === g || c === 'common';
  }
  /* 클립보드 복사 — navigator.clipboard → textarea+execCommand 폴백. 둘 다 실패하면 false 를 돌려주고 수동 복사 창을 연다 */
  function copyText(text) {
    text = String(text == null ? '' : text);
    return new Promise(function (resolve) {
      var fallback = function () {
        var ok = false;
        try {
          var ta = document.createElement('textarea');
          ta.value = text;
          ta.setAttribute('readonly', '');
          ta.style.position = 'fixed'; ta.style.top = '-1000px'; ta.style.opacity = '0';
          document.body.appendChild(ta);
          ta.focus(); ta.select();
          try { ta.setSelectionRange(0, text.length); } catch (e) { /* ignore */ }
          ok = !!document.execCommand('copy');
          document.body.removeChild(ta);
        } catch (e) { ok = false; }
        resolve(ok);
      };
      try {
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(text).then(function () { resolve(true); }, fallback);
        } else { fallback(); }
      } catch (e) { fallback(); }
    });
  }
  function inviteUrl(token) { return location.origin + location.pathname + '#token=' + token; }
  /* 카톡·문자·PC 메신저에 붙여넣을 초대 문구 — 링크·앱 주소·순수 초대 코드 모두 담는다 */
  function inviteMessage(m) {
    var rolePart = m.role ? ' ' + m.role : '';
    var base = location.origin + location.pathname;
    return '[인천성산교회 업무지시] ' + m.name + rolePart + ' 님 초대\n\n' +
      '아래 링크를 한 번 누르면 바로 로그인됩니다.\n' + inviteUrl(m.token) + '\n\n' +
      '· 링크가 안 열리면 앱 주소에서 초대 코드를 입력하세요.\n' +
      '  앱 주소: ' + base + '\n' +
      '  초대 코드: ' + m.token + '\n\n' +
      '· 처음 한 번만: 브라우저 메뉴 → 「홈 화면에 추가」, 설정 → 「알림 켜기」\n' +
      '· 이 링크와 코드는 ' + m.name + ' 님만 쓰는 개인 초대입니다.';
  }
  function openManualCopy(desc, text) {
    var w = $('copyModal'); if (!w) return;
    $('copyModalDesc').textContent = desc || '';
    var ta = $('copyModalText');
    ta.value = text || '';
    w.classList.remove('hidden');
    setTimeout(function () { try { ta.focus(); ta.select(); } catch (e) { /* ignore */ } }, 30);
  }
  function closeManualCopy() {
    var w = $('copyModal'); if (!w) return;
    w.classList.add('hidden');
  }
  /* 복사 성공 → 안내 토스트, 실패(차단된 브라우저) → 수동 복사 창 */
  function copyWithFallback(text, okMsg) {
    return copyText(text).then(function (ok) {
      if (ok) { toast(okMsg, 3600); return true; }
      openManualCopy('자동 복사가 막힌 브라우저예요.\n아래 상자를 길게 누르거나(PC는 Ctrl+C) 직접 복사해 주세요.', text);
      return false;
    });
  }

  /* =====================================================================
   * 2. API
   * ===================================================================== */
  function apiUrl() { return localStorage.getItem(LS_API) || DEFAULT_API_URL; }

  function api(action, payload, opts) {
    opts = opts || {};
    var body = { action: action };
    if (payload) for (var k in payload) if (Object.prototype.hasOwnProperty.call(payload, k)) body[k] = payload[k];
    if (!body.token) body.token = state.token;
    var controller = (typeof AbortController !== 'undefined') ? new AbortController() : null;
    var timeoutMs = opts.timeoutMs || 60000;
    var timer = controller ? setTimeout(function () { try { controller.abort(); } catch (e) { /* ignore */ } }, timeoutMs) : null;
    var options = {
      method: 'POST', redirect: 'follow', cache: 'no-store',
      headers: { 'Content-Type': 'text/plain;charset=utf-8' },
      body: JSON.stringify(body)
    };
    if (controller) options.signal = controller.signal;
    return fetch(apiUrl(), options).then(function (response) {
      if (timer) clearTimeout(timer);
      if (!response.ok) throw new Error('서버 응답 오류 (' + response.status + ')');
      return response.text();
    }, function (error) {
      if (timer) clearTimeout(timer);
      if (state.loggedIn) showConnBanner();
      if (error && error.name === 'AbortError') throw makeErr('서버 응답이 늦어 시간이 초과되었습니다. 잠시 후 다시 시도하세요.', 'TIMEOUT');
      throw makeErr('서버에 연결하지 못했습니다. 인터넷 연결을 확인하세요.', 'NETWORK');
    }).then(function (text) {
      var parsed;
      try { parsed = JSON.parse(text); } catch (e) { throw makeErr('서버 응답을 해석하지 못했습니다.', 'PARSE'); }
      if (!parsed.ok) {
        var err = makeErr(parsed.error || '요청을 처리하지 못했습니다.', parsed.code || 'ERROR');
        if (parsed.info) err.info = parsed.info;
        throw err;
      }
      // sync 가 아닌 쓰기 요청이 성공하면 데이터 버전이 바뀌었을 수 있으니 다음 sync 는 전체로 받는다(응답에 새 버전이 있으면 바로 쓴다)
      // 읽기 요청(폴링·업로드 목록)은 버전을 건드리지 않는다 — 호출부가 응답의 dataVersion 으로 갱신한다.
      var readOnly = (action === 'sync' || action === 'file.get' || action === 'file.thumb' || action === 'file.thumbs' || action === 'ping' || action === 'group.poll' || action === 'task.poll' || action === 'upload.list' || action === 'upload.resume' || action === 'worklog.list' || action === 'worklog.get' || action === 'member.search' || action === 'pastoral.history' || action === 'pastoral.detail.get' || action === 'worklog.audit.list' || action === 'worklog.scopes.list' || action === 'profile.assignment.get');
      if (!readOnly) {
        state.dataVersion = (parsed.data && parsed.data.dataVersion) ? String(parsed.data.dataVersion) : '';
      }
      hideConnBanner();
      return parsed.data;
    });
  }
  function makeErr(message, code) { var e = new Error(message); e.code = code || ''; return e; }

  /* =====================================================================
   * 3. 캐시
   * ===================================================================== */
  function cacheKey(token) { return LS_CACHE_PREFIX + hashStr(token); }
  function writeCache(token, data) {
    try {
      var copy = {
        me: data.me, members: data.members, settings: data.settings, tasks: data.tasks, notifications: data.notifications,
        unreadNotif: data.unreadNotif, serverTime: data.serverTime, version: data.version, __cachedAt: Date.now(),
        outsideWorkHours: data.outsideWorkHours, workHoursLabel: data.workHoursLabel, nextOpenAt: data.nextOpenAt,
        group: data.group || null, rooms: data.rooms || state.rooms || [],
        myNas: data.myNas || (data.me && data.me.myNas) || null,
        dataVersion: data.dataVersion || ''
      };
      localStorage.setItem(cacheKey(token), JSON.stringify(copy));
    } catch (e) { /* 용량 초과 등은 무시 */ }
  }
  function readCache(token) {
    try {
      var raw = localStorage.getItem(cacheKey(token));
      if (!raw) return null;
      return JSON.parse(raw);
    } catch (e) { return null; }
  }
  function applySnapshot(data) {
    state.me = data.me; state.members = data.members || []; state.settings = data.settings || state.settings;
    state.myNas = data.myNas || (data.me && data.me.myNas) || state.myNas || null;
    state.tasks = data.tasks || []; state.notifications = data.notifications || []; state.unreadNotif = Number(data.unreadNotif || 0);
    state.serverTime = data.serverTime || ''; state.version = data.version || ''; state.cachedAt = data.__cachedAt || 0;
    state.outsideWorkHours = !!data.outsideWorkHours;
    state.workHoursLabel = data.workHoursLabel || (state.settings && state.settings.workHoursLabel) || '';
    state.nextOpenAt = data.nextOpenAt || '';
    state.dataVersion = data.dataVersion || '';   // 경량 sync 용 — 비업무 시간 차단 응답에는 없으니 빈 값(=다음에 전체 받음)
    if (data.group !== undefined) {
      state.group.summary = data.group || null;
      if (data.group && data.group.title) state.group.channel.title = data.group.title;
    }
    if (data.rooms !== undefined) {
      state.rooms = data.rooms || [];
      state.roomsLoaded = !!data.rooms;
      syncNoticesFromRooms();
    }
  }

  /* ---------- 채팅방 캐시 · 아웃박스(전송 실패 메시지) ---------- */
  function groupCacheKey(token, roomId) {
    var rid = roomId || GROUP_ID;
    return LS_GROUP_CACHE_PREFIX + hashStr(token) + (rid === GROUP_ID ? '' : '_' + hashStr(rid));
  }
  function writeGroupCache() {
    try {
      var g = state.group;
      var rid = g.roomId || GROUP_ID;
      // v1.7.4: 아직 서버에 저장되지 않은 낙관 배정 배지는 기기 캐시에 남기지 않는다(새로고침 뒤 유령 배지 방지)
      var stripOpt = function (list) { return (list || []).filter(function (a) { return !(a && a.optimistic); }); };
      // v1.7.4: blob: 로컬 미리보기 주소(_localUrl·localUrl)는 새로고침 뒤 죽는 주소라 캐시에 남기지 않는다(영구 썸네일 캐시가 대신 표시)
      var stripAtt = function (list) {
        return (list || []).map(function (a) {
          if (!a || (!a._localUrl && !a.localUrl)) return a;
          var c = {}; for (var k in a) if (Object.prototype.hasOwnProperty.call(a, k)) c[k] = a[k];
          delete c._localUrl; delete c.localUrl;
          return c;
        });
      };
      var msgs = (g.messages || []).slice(-60).map(function (m) {
        if (!m) return m;
        var hasOpt = false;
        if (m.assignments && m.assignments.length) for (var i = 0; i < m.assignments.length; i++) if (m.assignments[i] && m.assignments[i].optimistic) { hasOpt = true; break; }
        var hasLocalAtt = false;
        if (m.attachments && m.attachments.length) for (var j = 0; j < m.attachments.length; j++) if (m.attachments[j] && (m.attachments[j]._localUrl || m.attachments[j].localUrl)) { hasLocalAtt = true; break; }
        if (!hasOpt && !hasLocalAtt) return m;
        var copy = {}; for (var k in m) if (Object.prototype.hasOwnProperty.call(m, k)) copy[k] = m[k];
        if (hasOpt) copy.assignments = stripOpt(m.assignments);
        if (hasLocalAtt) copy.attachments = stripAtt(m.attachments);
        return copy;
      });
      var badges = {};
      Object.keys(g.badges || {}).forEach(function (mid) { badges[mid] = stripOpt(g.badges[mid]); });
      var rec = { roomId: rid, channel: g.channel, messages: msgs, lastSeq: g.lastSeq, readSeq: g.readSeq, badges: badges, __cachedAt: Date.now() };
      localStorage.setItem(groupCacheKey(state.token, rid), JSON.stringify(rec));
    } catch (e) { /* ignore */ }
  }
  function readGroupCache(token, roomId) {
    try {
      var raw = localStorage.getItem(groupCacheKey(token, roomId));
      return raw ? JSON.parse(raw) : null;
    } catch (e) { return null; }
  }
  function roomsCacheKey(token) { return LS_ROOMS_CACHE_PREFIX + hashStr(token); }
  function writeRoomsCache() {
    try { localStorage.setItem(roomsCacheKey(state.token), JSON.stringify({ rooms: state.rooms || [], __cachedAt: Date.now() })); } catch (e) { /* ignore */ }
  }
  function readRoomsCache(token) {
    try {
      var raw = localStorage.getItem(roomsCacheKey(token));
      var d = raw ? JSON.parse(raw) : null;
      return d && Array.isArray(d.rooms) ? d.rooms : null;
    } catch (e) { return null; }
  }
  /* ---------- v1.7.0 NAS 바로가기 · v1.7.1 개인별 NAS 설정 · v1.7.5 PC 내부망·모바일 FTP 분리 (로컬 캐시 우선 + 서버 무효화) ---------- */
  function hasUrlCredsJs(u) {
    var m = /^[a-z][a-z0-9+.\-]*:\/\/([^\/?#]*)/i.exec(String(u || '').trim());
    return !!(m && m[1].indexOf('@') >= 0);
  }
  function safeHttpUrl(u, max) {
    u = String(u == null ? '' : u).trim();
    if (!u || u.length > (max || 500)) return '';
    if (/[\u0000-\u001f\u007f\s]/.test(u)) return '';
    if (!/^https?:\/\/[^\s]+$/i.test(u)) return '';
    if (hasUrlCredsJs(u)) return '';
    return u;
  }
  /* v1.7.5: PC 내부 접속망 주소 — UNC(\\서버 또는 \\서버\공유폴더[\하위]) · smb:// · http:// · https:// 만 허용(서버 normalizeNasPcPath_ 와 같은 규칙).
   * v1.7.6: 공유폴더 없는 루트 UNC(\\192.168.0.x · \\nas-host\)도 허용 — 끝 백슬래시만 있으면 떼고 \\서버 로 정리. */
  function safePcPath(u, max) {
    u = String(u == null ? '' : u).trim();
    if (!u || u.length > (max || 300)) return '';
    if (/[\u0000-\u001f\u007f]/.test(u)) return '';
    if (hasUrlCredsJs(u)) return '';
    if (u.indexOf('\\\\') === 0) {
      if (!/^\\\\[A-Za-z0-9._-]+(?:\\[^\\/:*?"<>|\r\n]+)*\\?$/.test(u)) return '';
      if (/^\\\\[A-Za-z0-9._-]+\\$/.test(u)) u = u.slice(0, -1);   // \\서버\ → \\서버
      return u;
    }
    if (/^https?:\/\//i.test(u)) {
      if (/\s/.test(u)) return '';
      if (!/^https?:\/\/[^\s\/?#@]+(\/[^\s]*)?$/i.test(u)) return '';
      return u;
    }
    if (/^smb:\/\//i.test(u)) {
      if (/\s/.test(u)) return '';
      if (!/^smb:\/\/[A-Za-z0-9._-]+(?:\/[^\s]*)?$/i.test(u)) return '';
      return u;
    }
    return '';
  }
  /* v1.7.5: 휴대폰 FTP 주소 — ftp:// · ftps:// · sftp:// 또는 호스트[:포트][/경로] → ftp:// 정규화(서버 규칙과 동일).
   * v1.7.6: http:// · https:// 도 허용(ipDISK 웹 주소 등 — safeHttpUrl 과 같은 규칙, 그대로 저장). */
  function safeMobileFtpUrl(u, max) {
    u = String(u == null ? '' : u).trim();
    if (!u || u.length > (max || 300)) return '';
    if (/[\u0000-\u001f\u007f\s]/.test(u)) return '';
    if (hasUrlCredsJs(u)) return '';
    var hasScheme = /^[a-z][a-z0-9+.\-]*:\/\//i.test(u) || (/^[a-z][a-z0-9+.\-]*:/i.test(u) && !/^[^\s\/:]+:\d{1,5}(?:\/|$)/.test(u));
    if (hasScheme) {
      if (/^https?:\/\//i.test(u)) return safeHttpUrl(u, max || 300);   // v1.7.6: http(s) 휴대폰 접속 주소
      if (!/^(?:ftp|ftps|sftp):\/\/[^\/@\s]+(?:\/[^\s]*)?$/i.test(u)) return '';
      var auth = /^(?:ftp|ftps|sftp):\/\/([^\/]+)/i.exec(u);
      var pm = auth ? /:(\d{1,5})$/.exec(auth[1]) : null;
      if (pm) { var pnum = Number(pm[1]); if (!(pnum >= 1 && pnum <= 65535)) return ''; }
      return u;
    }
    if (u.indexOf('//') === 0) return '';
    if (!/^[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?(?::\d{1,5})?(?:\/[^\s]*)?$/.test(u)) return '';
    var hp = /^([^\/:]+)(?::(\d{1,5}))?/.exec(u);
    if (hp && hp[2]) { var bport = Number(hp[2]); if (!(bport >= 1 && bport <= 65535)) return ''; }
    return 'ftp://' + u;
  }
  function emptyNasInfo() {
    var s = state.settings || {};
    return { enabled: false, disabledByAdmin: false, enabledRaw: '', url: '', effectiveUrl: '', isCustomUrl: false, folderHint: '', userHint: '',
      pcPath: '', pcPathOwn: '', pcPathSource: '', mobileFtpUrl: '', mobileFtpUrlOwn: '', mobileFtpSource: '',
      globalPortalUrl: s.nasPortalUrl || '', globalPcPath: s.nasDefaultPcPath || '', globalMobileFtpUrl: s.nasDefaultMobileFtpUrl || '' };
  }
  function myNasInfo() {
    var n = state.myNas || (state.me && state.me.myNas) || null;
    return n || emptyNasInfo();
  }
  function cloneNas(n) { return JSON.parse(JSON.stringify(n || {})); }
  /* 해석된 내 NAS 주소 — 관리자가 꺼 둔 경우(enabled=false)는 빈 값. */
  function nasUrlSafe() {
    var n = myNasInfo();
    if (!n.enabled) return '';
    return safeHttpUrl(n.effectiveUrl, 500);
  }
  /* v1.7.5: PC 내부 접속망 경로(PC 뷰) — 관리자가 꺼 둔 경우(enabled=false)는 빈 값. */
  function nasPcPathSafe() {
    var n = myNasInfo();
    if (!n.enabled) return '';
    return safePcPath(n.pcPath, 300) || '';
  }
  /* v1.7.5: 휴대폰 FTP 주소(모바일 뷰) — 관리자가 꺼 둔 경우는 빈 값. */
  function nasMobileFtpSafe() {
    var n = myNasInfo();
    if (!n.enabled) return '';
    return safeMobileFtpUrl(n.mobileFtpUrl, 300) || '';
  }
  function nasEnabledNow() { return !!(nasPcPathSafe() || nasMobileFtpSafe() || nasUrlSafe()); }
  /* v1.7.5: 기기 판별 — 좁은 화면(≤820px) 또는 모바일 UA 면 휴대폰(FTP) 뷰, 아니면 PC(내부 접속망) 뷰. 시트 안에서 수동 전환 가능. */
  function isMobileNasDevice() {
    try { if (window.matchMedia && window.matchMedia('(max-width: 820px)').matches) return true; } catch (e) { /* ignore */ }
    try { if (/Android|iPhone|iPad|iPod|Mobile|Windows Phone/i.test(navigator.userAgent || '')) return true; } catch (e2) { /* ignore */ }
    return false;
  }
  function nasSheetDeviceMode() {
    if (state.nasSheetView === 'pc' || state.nasSheetView === 'mobile') return state.nasSheetView;
    return isMobileNasDevice() ? 'mobile' : 'pc';
  }
  /* v1.7.1: 입력값으로 낙관적 myNas 객체를 조립한다(enabled 는 관리자 값·빈 값 규칙 유지). */
  function composeNas(nextValues) {
    var base = cloneNas(myNasInfo());
    var prevGlobal = base.globalPortalUrl || (state.settings && state.settings.nasPortalUrl) || '';
    base.globalPortalUrl = prevGlobal;
    base.globalPcPath = base.globalPcPath || (state.settings && state.settings.nasDefaultPcPath) || '';
    base.globalMobileFtpUrl = base.globalMobileFtpUrl || (state.settings && state.settings.nasDefaultMobileFtpUrl) || '';
    if (nextValues.url !== undefined) base.url = nextValues.url;
    if (nextValues.pcPath !== undefined) base.pcPathOwn = nextValues.pcPath;
    if (nextValues.mobileFtpUrl !== undefined) base.mobileFtpUrlOwn = nextValues.mobileFtpUrl;
    if (nextValues.folderHint !== undefined) base.folderHint = nextValues.folderHint;
    if (nextValues.userHint !== undefined) base.userHint = nextValues.userHint;
    base.url = safeHttpUrl(base.url, 500);
    base.isCustomUrl = !!base.url;
    var g = safeHttpUrl(prevGlobal, 500);
    base.effectiveUrl = base.url || g;
    base.pcPathOwn = safePcPath(base.pcPathOwn, 300);
    base.mobileFtpUrlOwn = safeMobileFtpUrl(base.mobileFtpUrlOwn, 300);
    var gpc = safePcPath(base.globalPcPath, 300);
    var gmf = safeMobileFtpUrl(base.globalMobileFtpUrl, 300);
    base.pcPath = base.pcPathOwn || gpc || base.effectiveUrl || '';
    base.pcPathSource = base.pcPathOwn ? 'own' : (gpc ? 'default' : (base.effectiveUrl ? (base.url ? 'ownUrl' : 'portal') : ''));
    base.mobileFtpUrl = base.mobileFtpUrlOwn || gmf || '';
    base.mobileFtpSource = base.mobileFtpUrlOwn ? 'own' : (gmf ? 'default' : '');
    var anyAddr = !!(base.pcPath || base.mobileFtpUrl || base.effectiveUrl);
    if (base.enabledRaw === 'Y') base.enabled = true;
    else if (base.enabledRaw === 'N' || base.disabledByAdmin) base.enabled = false;
    else base.enabled = anyAddr;
    return base;
  }
  function applyMyNasOptimistic(next) {
    state.myNas = next;
    if (state.me) state.me.myNas = next;
    renderChrome();
    if (state.view === 'settings' && !state.overlayMode) renderMain();
  }
  function nasSmbHintText() {
    var h = String((state.settings && state.settings.nasSmbHint) || '').trim();
    return h || '\\\\NAS주소\\backup\\업무지시_자료';
  }
  /* smb://host/share → UNC \\host\share (Windows 탐색기 주소창용) */
  function nasPcWindowsPath(pc) {
    pc = String(pc || '').trim();
    if (/^smb:\/\//i.test(pc)) {
      return '\\\\' + pc.replace(/^smb:\/\//i, '').replace(/\//g, '\\');
    }
    return pc;
  }
  function nasPcIsWebUrl(pc) { return /^https?:\/\//i.test(String(pc || '').trim()); }
  /* v1.7.6: 공유폴더 없이 서버만 있는 루트 UNC(\\192.168.0.x)인지 */
  function nasPcIsRootUnc(pc) { return /^\\\\[^\\]+$/.test(nasPcWindowsPath(pc)); }
  /* v1.7.6: 휴대폰 접속 주소가 http(s) 웹 주소인지 · 그 호스트만 뽑기(FTP 앱 안내용) */
  function nasMobileIsWebUrl(u) { return /^https?:\/\//i.test(String(u || '').trim()); }
  function nasUrlHost(u) {
    var m = /^https?:\/\/([^\/?#:]+)/i.exec(String(u || '').trim());
    return m ? m[1] : '';
  }
  /* Windows .bat 연결 조각 — 비밀번호는 절대 넣지 않는다(net use 뒤 * 는 입력 프롬프트). */
  function nasPcBatSnippet(pc, userHint) {
    var win = nasPcWindowsPath(pc);
    var lines = ['@echo off', 'chcp 65001>nul'];
    if (win.indexOf('\\\\') === 0) {
      var uh = String(userHint || '').trim();
      lines.push('net use "' + win + '"' + (uh ? ' /user:' + uh + ' *' : ' *'));
    }
    lines.push('start "" "' + win + '"');
    return lines.join('\r\n');
  }
  /* v1.7.8: isgnas:// 프로토콜 URI — UNC(\\서버 또는 \\서버\공유폴더)만 · path= 는 encodeURIComponent(경로)
   *  · 브라우저(Chromium)는 사용자 정의 스킴 주소를 정규화하며 open 뒤에 `/` 를 넣는다(v1.7.7 의 isgnas://open?path=
   *    은 실제 Windows 브라우저에서 isgnas://open/?path= 로 전달됨) → 처음부터 정규형인 isgnas://open/?path= 를 만든다. */
  function nasIsgnasUri(win) {
    var w = nasPcWindowsPath(win);
    if (w.indexOf('\\\\') !== 0 || w.length < 3) return '';
    return 'isgnas://open/?path=' + encodeURIComponent(w);
  }
  /* v1.7.8: 1회 연결 도우미가 설치하는 PowerShell 실행기(open_nas.ps1).
   *  · 순수 ASCII · PowerShell 5.1 호환 문법만 사용(?? · && · || · 삼항연산자 없음)
   *  · isgnas://open/?path= (브라우저 정규형) 과 isgnas://open?path= 둘 다 허용(대소문자 무시 · 앞뒤 공백·따옴표 제거)
   *  · path 값은 (?:\?|&)path=([^&#]+) 로 뽑아 UnescapeDataString 으로 디코드 → 제어문자 · .. · 비-UNC 거부
   *  · 거부·오류 때 받은 원문(raw, 최대 300자)을 %LOCALAPPDATA%\SeongsanNAS\last_error.txt 에 남긴다
   *  · 비밀번호·자격증명 저장 없음 · 관리자 권한 불필요 · 서버 주소 하드코딩 없음 */
  function nasOpenPs1Script() {
    var L = [
      '# Seongsan NAS Explorer launcher (isgnas://) - per-user helper.',
      '# No admin rights are needed and no password or credential is stored here.',
      'param([Parameter(Position=0)][string]$Uri = \'\')',
      '$ErrorActionPreference = \'Stop\'',
      '$dir = Join-Path $env:LOCALAPPDATA \'SeongsanNAS\'',
      '$raw = \'\'',
      '',
      'function Stop-WithMessage([string]$message) {',
      '    try {',
      '        if (-not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }',
      '        $lines = @((Get-Date -Format \'yyyy-MM-dd HH:mm:ss\') + \' \' + $message)',
      '        if ($raw) { $lines += (\'raw: \' + $raw) }',
      '        Set-Content -LiteralPath (Join-Path $dir \'last_error.txt\') -Value $lines -Encoding UTF8',
      '    } catch { }',
      '    try {',
      '        Add-Type -AssemblyName PresentationFramework',
      '        [System.Windows.MessageBox]::Show($message, \'Seongsan NAS\', [System.Windows.MessageBoxButton]::OK, [System.Windows.MessageBoxImage]::Warning) | Out-Null',
      '    } catch { }',
      '    exit 1',
      '}',
      '',
      'try {',
      '    $u = [string]$Uri',
      '    if ([string]::IsNullOrWhiteSpace($u) -and $args.Count -gt 0) { $u = [string]$args[0] }',
      '    $u = $u.Trim()',
      '    while ($u.Length -ge 2 -and (($u[0] -eq [char]34 -and $u[$u.Length - 1] -eq [char]34) -or ($u[0] -eq [char]39 -and $u[$u.Length - 1] -eq [char]39))) {',
      '        $u = $u.Substring(1, $u.Length - 2).Trim()',
      '    }',
      '    $raw = $u',
      '    if ($raw.Length -gt 300) { $raw = $raw.Substring(0, 300) + \'...\' }',
      '    if ($u -notmatch \'^isgnas://open/?\\?([^#]*&)?path=\') {',
      '        Stop-WithMessage \'This is not an isgnas:// link. Open the NAS with the Explorer button in the task app.\'',
      '    }',
      '    if ($u -notmatch \'(?:\\?|&)path=([^&#]+)\') { Stop-WithMessage \'The isgnas:// link has no path= value.\' }',
      '    $path = [System.Uri]::UnescapeDataString([string]$Matches[1])',
      '    if ($path -match \'[\\x00-\\x1f\\x7f]\') { Stop-WithMessage \'The NAS path contains control characters.\' }',
      '    $path = $path.TrimEnd([char[]]@([char]92, [char]47))',
      '    if ($path.Length -lt 3 -or $path -match \'\\\\\\.\\.(\\\\|$)\') { Stop-WithMessage \'The NAS path contains ".." and was rejected.\' }',
      '    $rx = \'^\\\\\\\\[A-Za-z0-9._-]+(?:\\\\[^\\\\/:*?"<>|&;$()`\'\'{}\\r\\n]+)*$\'',
      '    if ($path -notmatch $rx) { Stop-WithMessage \'Only a UNC path (\\\\server or \\\\server\\share) can be opened.\' }',
      '    $psi = New-Object System.Diagnostics.ProcessStartInfo',
      '    $psi.FileName = Join-Path $env:SystemRoot \'explorer.exe\'',
      '    $psi.Arguments = \'"\' + $path + \'"\'',
      '    $psi.UseShellExecute = $false',
      '    [System.Diagnostics.Process]::Start($psi) | Out-Null',
      '    exit 0',
      '} catch {',
      '    Stop-WithMessage (\'Could not open Windows Explorer: \' + $_.Exception.Message)',
      '}'
    ];
    return L.join('\r\n') + '\r\n';
  }
  /* v1.7.7: 1회 연결 도우미 — SeongsanNAS_Setup.cmd(순수 ASCII · cmd 코드페이지 문제 없음).
   *  · LOCALAPPDATA\SeongsanNAS\open_nas.ps1 작성(base64 → 바이트 그대로 기록, 인코딩 깨짐 없음)
   *  · HKCU\Software\Classes\isgnas 등록(사용자 단위 — 관리자 권한·UAC 없음) · 레지스트리에는 확장된 절대 경로 기록
   *  · shell\open\command = "%SystemRoot%\...\powershell.exe" -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "<절대경로>\open_nas.ps1" "%1"
   *  · 사용자 경로(%LOCALAPPDATA%)는 실행 시점에 cmd 가 확장 — 설치 파일 안에 교회 IP·경로를 넣지 않는다 */
  function buildNasSetupCmd() {
    var b64 = btoa(nasOpenPs1Script());
    var CR = '\r\n';
    var L = [];
    L.push('@echo off');
    L.push('setlocal EnableExtensions');
    L.push('title Seongsan NAS Explorer Setup');
    L.push('set "DIR=%LOCALAPPDATA%\\SeongsanNAS"');
    L.push('mkdir "%DIR%" >nul 2>&1');
    L.push('if not exist "%DIR%" goto fail');
    L.push('set "PS=%SystemRoot%\\System32\\WindowsPowerShell\\v1.0\\powershell.exe"');
    L.push('if not exist "%PS%" goto fail');
    L.push('(');
    for (var i = 0; i < b64.length; i += 512) L.push('echo ' + b64.slice(i, i + 512));
    L.push(') > "%DIR%\\payload.b64"');
    L.push('"%PS%" -NoProfile -ExecutionPolicy Bypass -Command "$d=Join-Path $env:LOCALAPPDATA \'SeongsanNAS\'; [IO.File]::WriteAllBytes((Join-Path $d \'open_nas.ps1\'),[Convert]::FromBase64String([IO.File]::ReadAllText((Join-Path $d \'payload.b64\')))); Remove-Item -LiteralPath (Join-Path $d \'payload.b64\') -Force -ErrorAction SilentlyContinue; exit 0" >nul 2>&1');
    L.push('if errorlevel 1 goto fail');
    L.push('if not exist "%DIR%\\open_nas.ps1" goto fail');
    L.push('reg add "HKCU\\Software\\Classes\\isgnas" /ve /t REG_SZ /d "URL:Seongsan NAS Explorer Launcher" /f >nul 2>&1');
    L.push('if errorlevel 1 goto fail');
    L.push('reg add "HKCU\\Software\\Classes\\isgnas" /v "URL Protocol" /t REG_SZ /d "" /f >nul 2>&1');
    L.push('if errorlevel 1 goto fail');
    L.push('reg add "HKCU\\Software\\Classes\\isgnas\\shell\\open\\command" /ve /t REG_SZ /d "\\"%PS%\\" -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File \\"%DIR%\\open_nas.ps1\\" \\"%%1\\"" /f >nul 2>&1');
    L.push('if errorlevel 1 goto fail');
    L.push('reg query "HKCU\\Software\\Classes\\isgnas\\shell\\open\\command" >nul 2>&1');
    L.push('if errorlevel 1 goto fail');
    L.push('echo.');
    L.push('echo  OK! Setup complete.');
    L.push('echo  Now go back to the task app and click [Open in Windows Explorer].');
    L.push('echo  No admin rights needed. No password is stored.');
    L.push('echo.');
    L.push('pause');
    L.push('exit /b 0');
    L.push(':fail');
    L.push('echo.');
    L.push('echo  Setup failed. Please try again, or ask the administrator for help.');
    L.push('echo.');
    L.push('pause');
    L.push('exit /b 1');
    return L.join(CR) + CR;
  }
  function buildNasUninstallCmd() {
    var L = [];
    L.push('@echo off');
    L.push('setlocal EnableExtensions');
    L.push('title Seongsan NAS Explorer Uninstall');
    L.push('reg delete "HKCU\\Software\\Classes\\isgnas" /f >nul 2>&1');
    L.push('if exist "%LOCALAPPDATA%\\SeongsanNAS" rmdir /s /q "%LOCALAPPDATA%\\SeongsanNAS"');
    L.push('echo.');
    L.push('echo  Removed the Seongsan NAS Explorer link (isgnas://).');
    L.push('echo.');
    L.push('pause');
    L.push('exit /b 0');
    return L.join('\r\n') + '\r\n';
  }
  /* v1.7.7: 텍스트 파일 내려받기(Blob URL · <a download>) */
  function downloadTextFile(filename, text, mime) {
    try {
      var blob = new Blob([text], { type: mime || 'application/octet-stream' });
      var url = URL.createObjectURL(blob);
      var a = document.createElement('a');
      a.href = url; a.download = filename; a.style.display = 'none';
      document.body.appendChild(a);
      a.click();
      setTimeout(function () { try { if (a.parentNode) a.parentNode.removeChild(a); } catch (e1) { } try { URL.revokeObjectURL(url); } catch (e2) { } }, 2000);
      return true;
    } catch (e) { return false; }
  }
  /* FTP URL 파싱 — FTP 주소(스킴+호스트) · 포트 · 폴더 경로로 나눈다. */
  function parseNasFtpUrl(url) {
    url = String(url || '').trim();
    var m = /^([a-z][a-z0-9+.\-]*):\/\/([^\/]+)(\/.*)?$/i.exec(url);
    if (!m) return null;
    var scheme = m[1].toLowerCase();
    var authority = m[2];
    var path = m[3] || '/';
    var host = authority;
    var port = '';
    var pm = /^(.*):(\d{1,5})$/.exec(authority);
    if (pm) { host = pm[1]; port = pm[2]; }
    var defPort = scheme === 'ftp' ? '21' : (scheme === 'ftps' ? '990' : '22');
    if (!port) port = defPort;
    var hostLower = host.toLowerCase();
    var baseHost = scheme + '://' + hostLower + (port !== defPort ? ':' + port : '');
    return { url: url, scheme: scheme, host: hostLower, port: port, path: path, baseHost: baseHost };
  }
  /* NAS ↗ 탭: 서버 호출 없이 캐시된 myNas 로 바로 기기별 NAS 시트를 연다(동기 렌더 · <50ms). */
  function openNasPortal() {
    state.nasSheetView = '';
    openSheet('nas');
  }
  function nasCopyRowHtml(label, value, copyTextValue, rowId, msg) {
    var val = String(value || '');
    var has = !!val;
    return '<div class="nas-info-row" id="' + esc(rowId || '') + '">' +
      '<div class="nas-info-k">' + esc(label) + '</div>' +
      '<div class="nas-info-v">' + (has ? '<span class="nas-info-text">' + esc(val) + '</span>' : '<span class="nas-info-empty">미설정</span>') + '</div>' +
      (has ? '<button type="button" class="btn btn-soft btn-sm nas-copy-btn" data-action="copy-nas-value" data-text="' + esc(copyTextValue != null ? copyTextValue : val) + '" data-msg="' + esc(msg || '복사했어요.') + '" aria-label="' + esc(label) + ' 복사">복사</button>' : '') +
      '</div>';
  }
  function renderNasEmptySheet(n) {
    var disabledMsg = n.disabledByAdmin ? '관리자가 이 계정의 NAS 접근을 꺼 두었어요.' : '';
    var smb = nasSmbHintText();
    return '<div class="sheet-grip"></div>' +
      '<div class="sheet-title">NAS 바로가기 <button type="button" class="btn btn-ghost btn-sm" data-action="close-sheet">닫기</button></div>' +
      '<div class="nas-empty-box">' +
        '<div class="nas-empty-icon" aria-hidden="true">🗂</div>' +
        '<div class="nas-empty-title">' + (disabledMsg || '아직 NAS 외부접속 주소가 설정되지 않았어요') + '</div>' +
        '<p class="card-sub">설정 → <b>내 NAS 접속 설정</b>에서 PC 내부 접속망 주소와 휴대폰 FTP 주소를 넣거나, 관리자에게 <b>공통 기본 주소</b>(<b>자료 폴더 · 시스템 정보</b>)를 요청하세요.<br>주소는 서버 설정에만 저장되고 앱 코드에는 들어가지 않습니다.</p>' +
        '<div class="nas-smb-box"><div class="field-label">PC 탐색기에서 열기 (같은 교회 네트워크)</div><div class="nas-smb-path" id="nasSmbPath">' + esc(smb) + '</div>' +
        '<button type="button" class="btn btn-soft btn-sm" data-action="copy-nas-smb" data-text="' + esc(smb) + '">주소 복사</button></div>' +
      '</div>';
  }
  function renderNasPcPanel(n, pc) {
    var folderHint = String(n.folderHint || '').trim();
    var userHint = String(n.userHint || '').trim();
    var srcPill = n.pcPathSource === 'own' && n.pcPathOwn ? '<span class="pill b">개인 지정</span>'
      : (n.pcPathSource === 'default' ? '<span class="pill g">공통 기본값</span>'
        : (n.pcPathSource ? '<span class="pill">기본값</span>' : ''));
    var html = '<div class="nas-panel" id="nasPcPanel" data-nas-view="pc">' +
      '<div class="nas-panel-head"><div class="nas-panel-title">🖥️ PC (내부 접속망)</div>' + srcPill + '</div>';
    if (!pc) {
      html += '<div class="nas-empty-box"><div class="nas-empty-title">아직 PC 내부 접속망 주소가 설정되지 않았어요</div>' +
        '<p class="card-sub">설정 → <b>내 NAS 접속 설정 → 🖥️ PC (내부 접속망)</b>에 <b>\\\\서버</b>(예: \\\\192.168.0.x) 또는 <b>\\\\서버\\공유폴더</b> · <b>http://내부주소</b>를 넣어 주세요.</p></div>';
    } else if (nasPcIsWebUrl(pc)) {
      html += '<div class="nas-conn-box">' +
        '<div class="field-label">PC 내부 접속망 주소</div>' +
        '<div class="nas-smb-path nas-pc-path" id="nasPcPathText">' + esc(pc) + '</div>' +
        '<div class="row nas-conn-actions">' +
        '<button type="button" class="btn btn-soft btn-sm" id="nasPcCopyBtn" data-action="copy-nas-value" data-text="' + esc(pc) + '" data-msg="PC 내부 접속망 주소를 복사했어요.">주소 복사</button>' +
        '<button type="button" class="btn btn-yellow btn-sm" id="nasPcOpenBtn" data-action="open-nas-pc-url" data-url="' + esc(pc) + '">열기 ↗</button>' +
        '</div></div>' +
        '<p class="card-sub nas-net-note">같은 교회 내부망(교회 PC)에서만 열려요. 외부에서는 열리지 않아요.</p>';
    } else {
      var win = nasPcWindowsPath(pc);
      var rootUnc = nasPcIsRootUnc(pc);
      var protoUri = nasIsgnasUri(win);
      html += '<div class="nas-conn-box nas-oneclick-box" id="nasPcConnBox">' +
        '<div class="field-label">PC 내부 접속망 경로 <span class="hint">Windows 탐색기에서 열 폴더</span></div>' +
        '<div class="nas-smb-path nas-pc-path" id="nasPcPathText">' + esc(win) + '</div>' +
        (protoUri ? '<a class="btn btn-yellow btn-block nas-oneclick-btn" id="nasPcOpenBtn" href="' + esc(protoUri) + '" data-action="open-nas-pc-proto" data-uri="' + esc(protoUri) + '" role="button">윈도우 탐색기로 열기 ↗</a>' : '') +
        '<p class="nas-oneclick-note" id="nasPcOneclickNote">처음 딱 1번만 <b>「1회 연결 도우미」</b>를 실행하면 그 다음부터 이 버튼으로 탐색기가 바로 열려요.<br><span class="nas-sec-tag">관리자 권한 불필요 · 비밀번호 저장 없음</span><br><span class="nas-rerun-hint" id="nasPcRerunHint">이전 버전에서 도우미를 이미 받았다면, 이번 버전에서 <b>「⬇ 1회 연결 도우미 다운로드」</b>를 한 번 더 받아 실행해 주세요. 설치된 실행기가 새 버전으로 바뀝니다.</span></p>' +
        '<div class="row nas-setup-row">' +
        '<button type="button" class="btn btn-soft btn-sm" id="nasSetupDownloadBtn" data-action="download-nas-setup">⬇ 1회 연결 도우미 다운로드</button>' +
        '<button type="button" class="btn btn-ghost btn-sm nas-uninstall-link" id="nasUninstallDownloadBtn" data-action="download-nas-uninstall">연결 해제</button>' +
        '</div>' +
        '<p class="card-sub nas-allow-note" id="nasProtoAllowNote">처음 클릭할 때 뜨는 브라우저 창에서 <b>「항상 허용」</b>을 체크하면 다음부터 묻지도 않고 바로 열려요.</p>' +
        '</div>' +
        '<div class="nas-guide-box nas-guide-compact" id="nasPcFallbackBox">' +
        '<div class="field-label">연결 도우미 없이 여는 방법</div>' +
        '<div class="row nas-conn-actions">' +
        '<button type="button" class="btn btn-soft btn-sm" id="nasPcCopyBtn" data-action="copy-nas-value" data-text="' + esc(win) + '" data-msg="PC 내부 접속망 경로를 복사했어요.">경로 복사</button>' +
        '<button type="button" class="btn btn-soft btn-sm" id="nasPcBatCopyBtn" data-action="copy-nas-pc-bat" data-msg="Windows 연결 명령을 복사했어요.">.bat 연결 명령 복사</button>' +
        '</div>' +
        '<ol class="nas-guide"><li><b>Win + R</b> 을 누르거나 파일 탐색기 주소창을 클릭해요.</li><li>위 경로를 붙여넣고 <b>Enter</b> 를 누르면 ' + (rootUnc ? 'NAS 서버의 <b>공유 폴더 목록</b>이 열려요.' : '폴더가 열려요.') + '</li></ol></div>' +
        (rootUnc ? '<p class="card-sub nas-net-note" id="nasPcRootNote">서버 주소만 넣은 경우예요. 폴더를 바로 열고 싶으면 <b>\\\\서버\\공유폴더</b> 처럼 공유 폴더까지 적어 주세요.</p>' : '') +
        '<p class="card-sub nas-net-note">같은 교회 내부망(교회 PC)에서만 열려요. 「1회 연결 도우미」는 처음 1번만 실행하면 되고, 그 다음부터는 위 <b>「윈도우 탐색기로 열기 ↗」</b> 버튼으로 바로 열려요.</p>';
    }
    if (folderHint || userHint) {
      html += '<div class="nas-memo-view nas-sheet-memo">' +
        (folderHint ? '<div class="nas-memo-row"><span class="nas-memo-k">폴더/권한 메모</span><span class="nas-memo-v">' + esc(folderHint) + '</span></div>' : '') +
        (userHint ? '<div class="nas-memo-row"><span class="nas-memo-k">아이디 메모</span><span class="nas-memo-v">' + esc(userHint) + '</span></div>' : '') +
        '</div>';
    }
    html += '<button type="button" class="btn btn-ghost btn-block nas-view-toggle" id="nasViewToggle" data-action="nas-switch-view" data-view="mobile">📱 휴대폰 FTP 보기</button>' +
      '</div>';
    return html;
  }
  function renderNasMobilePanel(n, ftpUrl) {
    var folderHint = String(n.folderHint || '').trim();
    var userHint = String(n.userHint || '').trim();
    var isWeb = nasMobileIsWebUrl(ftpUrl);
    var srcPill = n.mobileFtpSource === 'own' && n.mobileFtpUrlOwn ? '<span class="pill b">개인 지정</span>'
      : (n.mobileFtpSource === 'default' ? '<span class="pill g">공통 기본값</span>'
        : (n.mobileFtpSource ? '<span class="pill">기본값</span>' : ''));
    var html = '<div class="nas-panel" id="nasMobilePanel" data-nas-view="mobile">' +
      '<div class="nas-panel-head"><div class="nas-panel-title">' + (isWeb ? '📱 휴대폰 접속' : '📱 휴대폰 (FTP)') + '</div>' + srcPill + '</div>';
    if (!ftpUrl) {
      html += '<div class="nas-empty-box"><div class="nas-empty-title">아직 휴대폰 FTP 주소가 설정되지 않았어요</div>' +
        '<p class="card-sub">설정 → <b>내 NAS 접속 설정 → 📱 휴대폰 (FTP)</b>에 <b>http://주소</b> 또는 <b>ftp://주소:포트/폴더</b>를 넣어 주세요.<br>같은 NAS라도 휴대폰은 웹 주소(ipDISK)나 FTP로 연결해요.</p></div>';
    } else if (isWeb) {
      // v1.7.6: http(s) 휴대폰 접속 주소 — 주소 복사 + 「열기 ↗」(휴대폰 브라우저·ipDISK 웹) + FTP 앱 참고 안내
      var mhost = nasUrlHost(ftpUrl);
      html += '<div class="nas-conn-box">' +
        '<div class="field-label">휴대폰 접속 주소 <span class="hint">휴대폰 브라우저에서 바로 열기</span></div>' +
        '<div class="nas-smb-path nas-pc-path" id="nasMobileUrlText">' + esc(ftpUrl) + '</div>' +
        '<div class="row nas-conn-actions">' +
        '<button type="button" class="btn btn-soft btn-sm" id="nasMobileCopyBtn" data-action="copy-nas-value" data-text="' + esc(ftpUrl) + '" data-msg="휴대폰 접속 주소를 복사했어요.">주소 복사</button>' +
        '<button type="button" class="btn btn-yellow btn-sm" id="nasMobileOpenBtn" data-action="open-nas-mobile-url" data-url="' + esc(ftpUrl) + '">열기 ↗</button>' +
        '</div></div>' +
        '<p class="card-sub nas-net-note">「열기 ↗」를 누르면 휴대폰 브라우저에서 NAS 접속 페이지(ipDISK 등)가 바로 열려요. 로그인은 직접 해 주세요.</p>' +
        (mhost ? '<p class="card-sub nas-net-note" id="nasMobileFtpNote">FTP 앱을 쓸 때는 <b>ftp://' + esc(mhost) + '</b> (포트 21) 로 연결해요.</p>' : '') +
        (folderHint || userHint ? '<div class="nas-memo-view nas-sheet-memo">' +
          (folderHint ? '<div class="nas-memo-row"><span class="nas-memo-k">폴더/권한 메모</span><span class="nas-memo-v">' + esc(folderHint) + '</span></div>' : '') +
          (userHint ? '<div class="nas-memo-row"><span class="nas-memo-k">아이디 메모</span><span class="nas-memo-v">' + esc(userHint) + '</span></div>' : '') +
          '</div>' : '') +
        '<p class="card-sub nas-pw-note" id="nasFtpPasswordNote">비밀번호는 보안상 앱에 저장되지 않아요. 브라우저·FTP 앱에서 직접 입력해 주세요.</p>';
    } else {
      var info = parseNasFtpUrl(ftpUrl) || { url: ftpUrl, baseHost: ftpUrl, host: '', port: '', path: '/' };
      var pathCopy = info.path || '/';
      html += '<div class="nas-ftp-card">' +
        nasCopyRowHtml('FTP 주소', info.baseHost, info.baseHost, 'nasFtpHost', 'FTP 주소를 복사했어요.') +
        nasCopyRowHtml('포트', info.port, info.port, 'nasFtpPort', '포트를 복사했어요.') +
        nasCopyRowHtml('폴더 경로', pathCopy, pathCopy, 'nasFtpPath', '폴더 경로를 복사했어요.') +
        nasCopyRowHtml('아이디', userHint, userHint, 'nasFtpUser', '아이디를 복사했어요.') +
        '</div>' +
        '<a class="btn btn-yellow btn-block nas-ftp-open" id="nasFtpOpenBtn" href="' + esc(ftpUrl) + '" target="_blank" rel="noopener noreferrer">FTP 앱으로 열기</a>' +
        '<ol class="nas-guide nas-ftp-guide"><li>「FTP 앱으로 열기」를 누르면 FTP·파일 관리 앱(<b>Cx 파일 탐색기</b> · <b>Solid Explorer</b> · <b>ipDISK</b> 등)으로 연결돼요.</li><li>브라우저가 <b>ftp://</b> 를 무시하면 위 주소·포트·폴더 경로·아이디를 복사해 FTP 앱에 새 연결로 넣어 주세요.</li></ol>' +
        '<p class="card-sub nas-pw-note" id="nasFtpPasswordNote">비밀번호는 보안상 앱에 저장되지 않아요. FTP 앱에서 직접 입력해 주세요.</p>';
      if (folderHint) html += '<div class="nas-memo-view nas-sheet-memo"><div class="nas-memo-row"><span class="nas-memo-k">폴더/권한 메모</span><span class="nas-memo-v">' + esc(folderHint) + '</span></div></div>';
    }
    html += '<button type="button" class="btn btn-ghost btn-block nas-view-toggle" id="nasViewToggle" data-action="nas-switch-view" data-view="pc">🖥️ PC 내부 접속망 보기</button>' +
      '</div>';
    return html;
  }
  function renderNasSheet(sheet) {
    var n = myNasInfo();
    if (!n.enabled || !nasEnabledNow()) { sheet.innerHTML = renderNasEmptySheet(n); return; }
    var mode = nasSheetDeviceMode();
    var pc = nasPcPathSafe();
    var ftpUrl = nasMobileFtpSafe();
    var tabPc = mode === 'pc', tabMobile = mode === 'mobile';
    sheet.innerHTML = '<div class="sheet-grip"></div>' +
      '<div class="sheet-title">NAS 바로가기 <button type="button" class="btn btn-ghost btn-sm" data-action="close-sheet">닫기</button></div>' +
      '<div class="nas-device-tabs" role="tablist">' +
        '<button type="button" class="nas-device-tab' + (tabPc ? ' active' : '') + '" id="nasTabPc" role="tab" aria-selected="' + (tabPc ? 'true' : 'false') + '" data-action="nas-switch-view" data-view="pc">🖥️ PC (내부 접속망)</button>' +
        '<button type="button" class="nas-device-tab' + (tabMobile ? ' active' : '') + '" id="nasTabMobile" role="tab" aria-selected="' + (tabMobile ? 'true' : 'false') + '" data-action="nas-switch-view" data-view="mobile">📱 휴대폰 (FTP)</button>' +
      '</div>' +
      (mode === 'mobile' ? renderNasMobilePanel(n, ftpUrl) : renderNasPcPanel(n, pc));
  }
  function noticeCacheKey(token, roomId) { return 'wt_notice_v1_' + hashStr(token) + '_' + hashStr(roomId || GROUP_ID); }
  function noticeState(roomId) {
    var rid = String(roomId || GROUP_ID);
    state.notices = state.notices || {};
    if (!state.notices[rid]) state.notices[rid] = { active: null, hasActive: false, list: null, loadedAt: 0, loading: false, optimistic: false, hydrated: false };
    return state.notices[rid];
  }
  function hydrateNoticeState(roomId) {
    var st = noticeState(roomId);
    if (!st.hydrated) {
      st.hydrated = true;
      var c = null;
      try { var raw = localStorage.getItem(noticeCacheKey(state.token, roomId)); c = raw ? JSON.parse(raw) : null; } catch (e) { c = null; }
      if (c) {
        if (!st.hasActive && c.active !== undefined) { st.active = c.active || null; st.hasActive = true; }
        if (st.list === null && Array.isArray(c.notices)) st.list = c.notices;
      }
    }
    return st;
  }
  function writeNoticeCache(roomId) {
    var rid = String(roomId || GROUP_ID);
    var st = state.notices && state.notices[rid];
    if (!st || state.notices[rid].optimistic) return;
    try { localStorage.setItem(noticeCacheKey(state.token, rid), JSON.stringify({ active: st.hasActive ? st.active : null, notices: st.list || null, __cachedAt: Date.now() })); } catch (e) { /* ignore */ }
  }
  function currentActiveNotice(roomId) {
    var rid = String(roomId || GROUP_ID);
    hydrateNoticeState(rid);
    var st = noticeState(rid);
    if (st.hasActive) return st.active || null;
    var r = roomById(rid);
    if (r && r.activeNotice !== undefined) return r.activeNotice || null;
    if (state.group && String(state.group.roomId || state.activeRoomId || '') === rid && state.group.activeNotice !== undefined) return state.group.activeNotice || null;
    return null;
  }
  /* 방의 지금 공지를 모든 캐시(방·로컬·공지 캐시)에 반영한다. persist=false 면 화면만 바꿔고 저장은 호출부가 한다. */
  function applyActiveNotice(roomId, notice, persist) {
    var rid = String(roomId || GROUP_ID);
    var st = noticeState(rid);
    st.active = notice || null; st.hasActive = true; st.hydrated = true;
    var r = roomById(rid);
    if (r) r.activeNotice = notice || null;
    var g = state.group;
    if (g && String(g.roomId || state.activeRoomId || '') === rid) { g.activeNotice = notice || null; g.channel.activeNotice = notice || null; }
    if (persist !== false) { writeNoticeCache(rid); if (r) writeRoomsCache(); }
  }
  function syncNoticesFromRooms() {
    (state.rooms || []).forEach(function (r) {
      if (!r || r.activeNotice === undefined) return;
      var st = noticeState(r.id);
      if (st.optimistic) return;
      st.active = r.activeNotice || null; st.hasActive = true;
    });
  }
  function replaceNoticeInList(roomId, notice) {
    var st = noticeState(roomId);
    if (!st.list) return;
    var found = false;
    st.list = st.list.map(function (n) { if (n.noticeId === notice.noticeId) { found = true; return notice; } return n; });
    if (!found) st.list.unshift(notice);
  }

  function outboxKey(token) { return LS_OUTBOX_PREFIX + hashStr(token); }
  function loadOutbox() {
    try { var raw = localStorage.getItem(outboxKey(state.token)); state.outbox = raw ? (JSON.parse(raw) || []) : []; } catch (e) { state.outbox = []; }
    return state.outbox;
  }
  function saveOutbox() {
    try { localStorage.setItem(outboxKey(state.token), JSON.stringify((state.outbox || []).slice(-30))); } catch (e) { /* ignore */ }
  }
  function addOutbox(entry) {
    state.outbox = state.outbox || [];
    for (var i = 0; i < state.outbox.length; i++) if (state.outbox[i].clientMsgId === entry.clientMsgId) { state.outbox[i] = entry; saveOutbox(); return; }
    state.outbox.push(entry); saveOutbox();
  }
  function removeOutbox(clientMsgId) {
    state.outbox = (state.outbox || []).filter(function (o) { return o.clientMsgId !== clientMsgId; });
    saveOutbox();
  }

  /* ---------- 업무 시간 밖 안내 (일반 교역자 차단 / 관리자 배지) ---------- */
  function isWorkHoursBlocked() {
    var me = state.me;
    if (!state.outsideWorkHours || !me) return false;
    if (me.isAdmin) return false;
    if (me.flexHours === true) return false;   // 유동 근무(관리직원 기본 등)는 업무 시간 예외
    return true;
  }

  /* 업무 지시 작성·배정 권한(교역자 이상 — 관리자 포함). 서버 me.isLeader/canCreate 를 우선하고, 옛 캐시에는 직군으로 추정 */
  function isLeaderUser() {
    var me = state.me;
    if (!me) return false;
    if (me.isAdmin === true) return true;
    if (me.isLeader === true || me.canCreate === true) return true;
    if (me.isLeader === false || me.canCreate === false) return false;
    return memberGroup(me) === 'pastor';
  }

  function fmtNextOpenLabel(iso) {
    if (!iso) return '';
    var p = kstParts(iso);
    var hhmm = pad2(p.h) + ':' + pad2(p.mi);
    var s = kstParts(state.serverTime || new Date().toISOString());
    if (p.key === s.key) return '오늘 ' + hhmm;
    var diff = Math.round((Date.UTC(p.y, p.mo - 1, p.d) - Date.UTC(s.y, s.mo - 1, s.d)) / 86400000);
    if (diff === 1) return '내일(' + WEEKDAYS[p.dow] + ') ' + hhmm;
    return WEEKDAYS[p.dow] + ' ' + hhmm + ' (' + p.mo + '월 ' + p.d + '일)';
  }

  function renderWorkHoursNotice() {
    var label = state.workHoursLabel || '화~토 09:30~17:30 · 주일 08:00~20:00 (월요일 휴무)';
    var parts = label.split(' · ');
    var lines = '';
    for (var i = 0; i < parts.length; i++) lines += '<div>' + esc(parts[i]) + '</div>';
    var next = fmtNextOpenLabel(state.nextOpenAt);
    return '<div class="wh-block">' +
      '<div class="wh-icon" aria-hidden="true">🕐</div>' +
      '<h2 class="wh-title">지금은 업무 시간이 아니에요</h2>' +
      '<p class="wh-sub">업무지시는 아래 업무 시간에만 볼 수 있어요.</p>' +
      '<div class="wh-hours">' + lines + '</div>' +
      (next ? '<div class="wh-next">다음 업무 시작 <b>' + esc(next) + '</b></div>' : '') +
      '<p class="wh-note">업무 시간이 되면 이 화면이 자동으로 열리고,<br>받은 업무와 알림을 확인할 수 있어요.</p>' +
      '</div>';
  }

  function renderWorkBanner() {
    var el = $('workBanner'); if (!el) return;
    var show = !!(state.me && state.me.isAdmin && state.outsideWorkHours);
    if (!show) { el.classList.add('hidden'); el.innerHTML = ''; return; }
    var next = fmtNextOpenLabel(state.nextOpenAt);
    el.innerHTML = '<span class="wb-dot" aria-hidden="true"></span><span>현재 교역자·직원 비업무 시간' + (next ? ' (다음 시작 ' + esc(next) + ')' : '') + ' · 저장된 지시는 다음 업무 시간에 노출·알림 발송</span>';
    el.classList.remove('hidden');
  }

  function enforceWorkHoursUi() {
    if (!isWorkHoursBlocked()) return;
    if (state.overlayMode) {
      stopRoomPolling();
      state.overlayMode = null; state.openTaskId = null; state.taskDetail = null;
      state.msgDraft = ''; state.msgPendingFiles = []; state.pendingFiles = [];
      state.compose = null; state.composeCreatedTaskId = ''; state.upload = null; state.uploadJob = null; state.sendingTask = false; state.sendingMsg = false;
      closeSheet(); renderOverlay();
    }
  }

  /* =====================================================================
   * 3.5 v1.7.2: 로그인 토큰 영구 저장소(삼중 미러) · 알림 소리·진동 설정
   * =====================================================================
   *  · 토큰은 localStorage · IndexedDB(wt_app_v1/auth) · Cache Storage(wt-auth-v1, 비공개 합성 주소)에
   *    모두 미러링한다. 부팅 때 localStorage → IndexedDB → Cache 순으로 찾아 살아 있는 저장소에 다시 채운다.
   *  · 일시적 오류(네트워크·시간초과·5xx·HTML 오류 페이지)로는 절대 토큰을 지우지 않는다.
   *    지우는 것은 (1) 사용자가 직접 로그아웃/계정 전환을 누를 때, (2) 서버가 AUTH 를 두 번 확인해 줄 때뿐이다.
   */
  function openAppDb() {
    return new Promise(function (resolve, reject) {
      if (typeof indexedDB === 'undefined') { reject(new Error('no indexedDB')); return; }
      var req;
      try { req = indexedDB.open(APP_DB_NAME, APP_DB_VERSION); } catch (e) { reject(e); return; }
      req.onupgradeneeded = function () {
        try {
          var db = req.result;
          if (!db.objectStoreNames.contains(DB_AUTH_STORE)) db.createObjectStore(DB_AUTH_STORE, { keyPath: 'k' });
          if (!db.objectStoreNames.contains(DB_PREFS_STORE)) db.createObjectStore(DB_PREFS_STORE, { keyPath: 'k' });
        } catch (e) { /* ignore */ }
      };
      req.onerror = function () { reject(req.error || new Error('idb open error')); };
      req.onsuccess = function () { resolve(req.result); };
    });
  }
  function dbGet(store, key) {
    return openAppDb().then(function (db) {
      return new Promise(function (resolve) {
        function done(v) { try { db.close(); } catch (e) { /* ignore */ } resolve(v); }
        try {
          var tx = db.transaction(store, 'readonly');
          var rq = tx.objectStore(store).get(key);
          rq.onerror = function () { done(null); };
          rq.onsuccess = function () { done(rq.result || null); };
        } catch (e) { done(null); }
      });
    });
  }
  function dbPut(store, rec) {
    return openAppDb().then(function (db) {
      return new Promise(function (resolve, reject) {
        function done(ok, err) { try { db.close(); } catch (e) { /* ignore */ } if (ok) resolve(true); else reject(err); }
        try {
          var tx = db.transaction(store, 'readwrite');
          tx.objectStore(store).put(rec);
          tx.oncomplete = function () { done(true); };
          tx.onerror = function () { done(false, tx.error || new Error('idb put error')); };
          tx.onabort = function () { done(false, tx.error || new Error('idb put abort')); };
        } catch (e) { done(false, e); }
      });
    });
  }
  function dbDelete(store, key) {
    return openAppDb().then(function (db) {
      return new Promise(function (resolve) {
        function done(v) { try { db.close(); } catch (e) { /* ignore */ } resolve(v); }
        try {
          var tx = db.transaction(store, 'readwrite');
          tx.objectStore(store).delete(key);
          tx.oncomplete = function () { done(true); };
          tx.onerror = function () { done(false); };
        } catch (e) { done(false); }
      });
    });
  }

  /* 합성 주소 — 실제로 요청하지 않는다. SW 의 오프라인 navigate 매칭(ignoreSearch)과 겹치지 않게 경로가 '__wt_auth__' 로 끝난다. */
  function authCacheUrl() { return location.origin + location.pathname + '__wt_auth__'; }

  function readTokenLocal() { try { return localStorage.getItem(LS_TOKEN) || ''; } catch (e) { return ''; } }
  function readTokenIdb() { return dbGet(DB_AUTH_STORE, 'token').then(function (r) { return (r && r.value) ? String(r.value) : ''; }).catch(function () { return ''; }); }
  function readTokenCache() {
    try {
      if (typeof caches === 'undefined') return Promise.resolve('');
      return caches.open(AUTH_CACHE_NAME).then(function (c) { return c.match(authCacheUrl()); })
        .then(function (res) { return res ? res.json() : null; })
        .then(function (o) { return (o && o.token) ? String(o.token) : ''; })
        .catch(function () { return ''; });
    } catch (e) { return Promise.resolve(''); }
  }

  /* 검증된 토큰을 모든 저장소에 미러링한다. 개별 저장소 실패는 조용히 넘어간다(하나만 살아 있어도 로그인이 유지된다). */
  function persistToken(token) {
    if (!token) return;
    try { localStorage.setItem(LS_TOKEN, token); } catch (e) { /* ignore */ }
    try { dbPut(DB_AUTH_STORE, { k: 'token', value: token, savedAt: Date.now() }).catch(function () { /* ignore */ }); } catch (e2) { /* ignore */ }
    try {
      if (typeof caches !== 'undefined' && caches && caches.open) {
        caches.open(AUTH_CACHE_NAME).then(function (c) {
          return c.put(new Request(authCacheUrl()), new Response(JSON.stringify({ token: token, savedAt: Date.now() }), { headers: { 'Content-Type': 'application/json' } }));
        }).catch(function () { /* ignore */ });
      }
    } catch (e3) { /* ignore */ }
  }

  /* 부팅 때 토큰 찾기 — localStorage → IndexedDB → Cache Storage. 찾으면 나머지 저장소에도 다시 미러링한다. */
  function hydrateToken() {
    var t = readTokenLocal();
    if (t) { persistToken(t); return Promise.resolve(t); }
    return readTokenIdb().then(function (t2) {
      if (t2) { persistToken(t2); return t2; }
      return readTokenCache().then(function (t3) { if (t3) persistToken(t3); return t3 || ''; });
    });
  }

  /* 검증 전 초대 링크 토큰 보관 — 검증 중 새로고침(SW 갱신의 controllerchange 등)이 일어나도 로그인이 끊기지 않게. 24시간 뒤 만료. */
  function setPendingToken(token) {
    try {
      if (token) localStorage.setItem(LS_PENDING_TOKEN, JSON.stringify({ token: token, at: Date.now() }));
      else localStorage.removeItem(LS_PENDING_TOKEN);
    } catch (e) { /* ignore */ }
  }
  function getPendingToken() {
    try {
      var raw = localStorage.getItem(LS_PENDING_TOKEN);
      if (!raw) return '';
      var o = JSON.parse(raw);
      if (!o || !o.token) return '';
      if (Date.now() - Number(o.at || 0) > PENDING_TOKEN_TTL_MS) { localStorage.removeItem(LS_PENDING_TOKEN); return ''; }
      return String(o.token);
    } catch (e) { return ''; }
  }

  /* 토큰을 모든 저장소에서 지운다 — 사용자가 직접 로그아웃/계정 전환할 때, 또는 서버가 AUTH 를 두 번 확인해 줬을 때만 호출한다. */
  function clearTokenEverywhere() {
    var prev = state.token || readTokenLocal();
    try { localStorage.removeItem(LS_TOKEN); } catch (e) { /* ignore */ }
    try { localStorage.removeItem(LS_PENDING_TOKEN); } catch (e2) { /* ignore */ }
    try { dbDelete(DB_AUTH_STORE, 'token'); } catch (e3) { /* ignore */ }
    try {
      if (typeof caches !== 'undefined' && caches && caches.open) {
        caches.open(AUTH_CACHE_NAME).then(function (c) { return c.delete(authCacheUrl()); }).catch(function () { /* ignore */ });
      }
    } catch (e4) { /* ignore */ }
    if (prev) { try { localStorage.removeItem(cacheKey(prev)); } catch (e5) { /* ignore */ } }
  }

  function requestPersistentStorage() {
    try {
      if (navigator.storage && navigator.storage.persist) navigator.storage.persist().catch(function () { /* ignore */ });
    } catch (e) { /* ignore */ }
  }

  /* ---------- v1.7.2: 알림 소리·진동 설정 (기기별 · 서버 저장 없음) ---------- */
  var NOTIFY_SOUND_STYLES = [
    { id: 'chime', label: '기본 차임' },
    { id: 'bell', label: '부드러운 종소리' },
    { id: 'ding', label: '짧은 띵동' },
    { id: 'silent', label: '무음' }
  ];
  var NOTIFY_VIBRATE_STYLES = [
    { id: 'default', label: '기본', pattern: [180, 80, 180] },
    { id: 'once', label: '짧게 1번', pattern: [120] },
    { id: 'long', label: '길게 2번', pattern: [400, 150, 400] }
  ];
  var DEFAULT_NOTIFY_PREFS = { soundEnabled: true, soundStyle: 'chime', vibrateEnabled: true, vibrateStyle: 'default' };

  function normalizeNotifyPrefs(raw) {
    var o = (raw && typeof raw === 'object') ? raw : {};
    var soundStyle = DEFAULT_NOTIFY_PREFS.soundStyle;
    var vibrateStyle = DEFAULT_NOTIFY_PREFS.vibrateStyle;
    for (var i = 0; i < NOTIFY_SOUND_STYLES.length; i++) if (NOTIFY_SOUND_STYLES[i].id === o.soundStyle) soundStyle = o.soundStyle;
    for (var j = 0; j < NOTIFY_VIBRATE_STYLES.length; j++) if (NOTIFY_VIBRATE_STYLES[j].id === o.vibrateStyle) vibrateStyle = o.vibrateStyle;
    return { soundEnabled: o.soundEnabled !== false, soundStyle: soundStyle, vibrateEnabled: o.vibrateEnabled !== false, vibrateStyle: vibrateStyle };
  }
  function vibratePatternFor(prefs) {
    var p = prefs || state.notifyPrefs || DEFAULT_NOTIFY_PREFS;
    for (var i = 0; i < NOTIFY_VIBRATE_STYLES.length; i++) if (NOTIFY_VIBRATE_STYLES[i].id === p.vibrateStyle) return NOTIFY_VIBRATE_STYLES[i].pattern.slice();
    return NOTIFY_VIBRATE_STYLES[0].pattern.slice();
  }
  function readNotifyPrefsLocal() {
    try { var raw = localStorage.getItem(LS_NOTIFY_PREFS); return raw ? JSON.parse(raw) : null; } catch (e) { return null; }
  }
  /* 부팅 때: localStorage(동기) 우선, 없으면 IndexedDB 미러에서 복원. */
  function loadNotifyPrefs() {
    var local = readNotifyPrefsLocal();
    state.notifyPrefs = normalizeNotifyPrefs(local);
    if (!local) {
      dbGet(DB_PREFS_STORE, 'notify').then(function (rec) {
        if (rec && rec.value) {
          state.notifyPrefs = normalizeNotifyPrefs(rec.value);
          try { localStorage.setItem(LS_NOTIFY_PREFS, JSON.stringify(state.notifyPrefs)); } catch (e) { /* ignore */ }
          syncNotifyFeedbackDom();
        }
      }).catch(function () { /* ignore */ });
    }
    return state.notifyPrefs;
  }
  function saveNotifyPrefs(patch) {
    var base = state.notifyPrefs || DEFAULT_NOTIFY_PREFS;
    var merged = { soundEnabled: base.soundEnabled, soundStyle: base.soundStyle, vibrateEnabled: base.vibrateEnabled, vibrateStyle: base.vibrateStyle };
    if (patch) for (var k in patch) if (Object.prototype.hasOwnProperty.call(patch, k)) merged[k] = patch[k];
    var next = normalizeNotifyPrefs(merged);
    state.notifyPrefs = next;
    try { localStorage.setItem(LS_NOTIFY_PREFS, JSON.stringify(next)); } catch (e) { /* ignore */ }
    /* sw.js(백그라운드 푸시) 가 읽는 IndexedDB 미러 — 해석된 진동 패턴도 함께 넣는다 */
    var mirror = { soundEnabled: next.soundEnabled, soundStyle: next.soundStyle, vibrateEnabled: next.vibrateEnabled, vibrateStyle: next.vibrateStyle, vibratePattern: vibratePatternFor(next), savedAt: Date.now() };
    try { dbPut(DB_PREFS_STORE, { k: 'notify', value: mirror, savedAt: Date.now() }).catch(function () { /* ignore */ }); } catch (e2) { /* ignore */ }
    syncNotifyFeedbackDom();
    return next;
  }
  function notifySoundLabel(id) { for (var i = 0; i < NOTIFY_SOUND_STYLES.length; i++) if (NOTIFY_SOUND_STYLES[i].id === id) return NOTIFY_SOUND_STYLES[i].label; return NOTIFY_SOUND_STYLES[0].label; }
  function notifyVibrateLabel(id) { for (var i = 0; i < NOTIFY_VIBRATE_STYLES.length; i++) if (NOTIFY_VIBRATE_STYLES[i].id === id) return NOTIFY_VIBRATE_STYLES[i].label; return NOTIFY_VIBRATE_STYLES[0].label; }
  function notifyFeedbackPillText(p) {
    var s = (p.soundEnabled && p.soundStyle !== 'silent') ? '소리 켜짐' : '소리 꺼짐';
    var v = p.vibrateEnabled ? '진동 켜짐' : '진동 꺼짐';
    return s + ' · ' + v;
  }

  /* Web Audio 로 그 자리에서 합성하는 알림음(외부 MP3 없음 · 오프라인·즉시 재생) */
  var audioCtx = null;
  function getAudioCtx() {
    try {
      var Ctor = window.AudioContext || window.webkitAudioContext;
      if (!Ctor) return null;
      if (!audioCtx) audioCtx = new Ctor();
      return audioCtx;
    } catch (e) { return null; }
  }
  function unlockAudio() {
    try {
      var ctx = getAudioCtx();
      if (!ctx) return;
      if (ctx.state === 'suspended' && ctx.resume) { var pr = ctx.resume(); if (pr && pr.catch) pr.catch(function () { /* ignore */ }); }
    } catch (e) { /* ignore */ }
  }
  function chimeNotes(style) {
    if (style === 'bell') return [
      { f: 523.25, t: 0, d: 0.9, type: 'triangle', v: 0.16 },
      { f: 659.25, t: 0.05, d: 0.9, type: 'triangle', v: 0.13 },
      { f: 783.99, t: 0.10, d: 1.0, type: 'triangle', v: 0.11 }
    ];
    if (style === 'ding') return [
      { f: 1046.5, t: 0, d: 0.22, type: 'sine', v: 0.2 },
      { f: 783.99, t: 0.14, d: 0.3, type: 'sine', v: 0.16 }
    ];
    if (style === 'silent') return [];
    return [
      { f: 880, t: 0, d: 0.18, type: 'sine', v: 0.2 },
      { f: 1318.51, t: 0.11, d: 0.34, type: 'sine', v: 0.18 }
    ];
  }
  function playChime(style) {
    var notes = chimeNotes(style || (state.notifyPrefs || DEFAULT_NOTIFY_PREFS).soundStyle);
    if (!notes.length) return false;
    var ctx = getAudioCtx();
    if (!ctx) return false;
    try { if (ctx.state === 'suspended' && ctx.resume) { var pr = ctx.resume(); if (pr && pr.catch) pr.catch(function () { /* ignore */ }); } } catch (e) { /* ignore */ }
    try {
      var t0 = ctx.currentTime + 0.01;
      notes.forEach(function (n) {
        var osc = ctx.createOscillator();
        var g = ctx.createGain();
        osc.type = n.type || 'sine';
        osc.frequency.setValueAtTime(n.f, t0 + n.t);
        g.gain.setValueAtTime(0.0001, t0 + n.t);
        g.gain.exponentialRampToValueAtTime(n.v || 0.15, t0 + n.t + 0.015);
        g.gain.exponentialRampToValueAtTime(0.0001, t0 + n.t + n.d);
        osc.connect(g); g.connect(ctx.destination);
        osc.start(t0 + n.t); osc.stop(t0 + n.t + n.d + 0.03);
      });
      return true;
    } catch (e2) { return false; }
  }
  function vibrateDevice(pattern) {
    try {
      if (typeof navigator.vibrate !== 'function') return false;
      return navigator.vibrate(pattern && pattern.length ? pattern : vibratePatternFor());
    } catch (e) { return false; }
  }
  /* 새 알림(포그라운드) — 설정에 따라 소리 + 진동 */
  function notifyFeedback() {
    var p = state.notifyPrefs || DEFAULT_NOTIFY_PREFS;
    if (p.soundEnabled && p.soundStyle !== 'silent') playChime(p.soundStyle);
    if (p.vibrateEnabled) vibrateDevice(vibratePatternFor(p));
  }
  /* 폴링으로 새 메시지가 들어왔을 때 — 내가 보낸 것·시스템·오래된 메시지는 조용히, 진짜 새 메시지만 소리·진동 */
  function messageFeedbackIfNeeded(msgs) {
    if (!msgs || !msgs.length) return false;
    try { if (document.hidden) return false; } catch (e) { /* ignore */ }
    var meId = state.me ? String(state.me.id) : '';
    var now = Date.now();
    for (var i = 0; i < msgs.length; i++) {
      var m = msgs[i];
      if (!m || m.kind === 'system') continue;
      if (meId && String(m.senderId) === meId) continue;
      var ts = toDate(m.createdAt).getTime();
      if (now - ts > 3 * 60 * 1000) continue;
      notifyFeedback();
      return true;
    }
    return false;
  }

  function renderNotifyFeedbackCard() {
    var p = state.notifyPrefs || DEFAULT_NOTIFY_PREFS;
    var canVibrate = (typeof navigator.vibrate === 'function');
    var soundOpts = NOTIFY_SOUND_STYLES.map(function (s) { return '<option value="' + s.id + '"' + (p.soundStyle === s.id ? ' selected' : '') + '>' + esc(s.label) + '</option>'; }).join('');
    var vibOpts = NOTIFY_VIBRATE_STYLES.map(function (s) { return '<option value="' + s.id + '"' + (p.vibrateStyle === s.id ? ' selected' : '') + '>' + esc(s.label) + '</option>'; }).join('');
    return '<div class="card notify-feedback-card" id="notifyFeedbackCard">' +
      '<div class="card-title"><span>알림 소리 · 진동</span><span class="pill" id="notifyFeedbackPill">' + esc(notifyFeedbackPillText(p)) + '</span></div>' +
      '<div class="switch-row"><div><div class="switch-label">알림 소리</div><div class="switch-desc">새 메시지·업무가 오면 소리로 알려요.</div></div>' +
      '<label class="switch"><input type="checkbox" id="soundEnabled" aria-label="알림 소리"' + (p.soundEnabled ? ' checked' : '') + '><span class="slider"></span></label></div>' +
      '<div class="field-row notify-fb-row"><label class="field-label" for="soundStyle">소리 종류</label>' +
      '<div class="notify-fb-ctrl"><select id="soundStyle" class="select notify-fb-select" aria-label="소리 종류"' + (p.soundEnabled ? '' : ' disabled') + '>' + soundOpts + '</select>' +
      '<button type="button" class="btn btn-soft btn-sm" id="soundPreviewBtn" data-action="preview-sound"' + (p.soundEnabled ? '' : ' disabled') + '>미리 듣기</button></div></div>' +
      '<div class="switch-row" style="margin-top:12px"><div><div class="switch-label">진동</div><div class="switch-desc">알림이 오면 진동으로도 알려요.</div></div>' +
      '<label class="switch"><input type="checkbox" id="vibrateEnabled" aria-label="진동"' + (p.vibrateEnabled ? ' checked' : '') + '><span class="slider"></span></label></div>' +
      '<div class="field-row notify-fb-row"><label class="field-label" for="vibrateStyle">진동 패턴</label>' +
      '<div class="notify-fb-ctrl"><select id="vibrateStyle" class="select notify-fb-select" aria-label="진동 패턴"' + (p.vibrateEnabled ? '' : ' disabled') + '>' + vibOpts + '</select>' +
      '<button type="button" class="btn btn-soft btn-sm" id="vibrateTestBtn" data-action="test-vibrate"' + (p.vibrateEnabled ? '' : ' disabled') + '>진동 테스트</button></div></div>' +
      '<p class="card-sub notify-feedback-note" id="notifyFeedbackNote">안드로이드 크롬(홈 화면 앱)은 백그라운드 알림의 소리·진동에 이 설정을 따릅니다. 아이폰은 백그라운드 알림 소리·진동이 아이폰 알림 설정을 따르고, 앱을 열고 있을 때의 소리·진동은 이 설정대로 울려요.' +
      (canVibrate ? '' : '<br>이 브라우저는 진동(vibrate)을 지원하지 않아요.') + '</p>' +
      '</div>';
  }
  function syncNotifyFeedbackDom() {
    var p = state.notifyPrefs || DEFAULT_NOTIFY_PREFS;
    var pill = $('notifyFeedbackPill'); if (pill) pill.textContent = notifyFeedbackPillText(p);
    var se = $('soundEnabled'); if (se) se.checked = !!p.soundEnabled;
    var ss = $('soundStyle'); if (ss) { ss.disabled = !p.soundEnabled; ss.value = p.soundStyle; }
    var sp = $('soundPreviewBtn'); if (sp) sp.disabled = !p.soundEnabled;
    var ve = $('vibrateEnabled'); if (ve) ve.checked = !!p.vibrateEnabled;
    var vs = $('vibrateStyle'); if (vs) { vs.disabled = !p.vibrateEnabled; vs.value = p.vibrateStyle; }
    var vt = $('vibrateTestBtn'); if (vt) vt.disabled = !p.vibrateEnabled;
  }
  function previewSound() {
    var p = state.notifyPrefs || DEFAULT_NOTIFY_PREFS;
    if (!p.soundEnabled) { toast('알림 소리가 꺼져 있어요. 위의 알림 소리를 먼저 켜 주세요.'); return; }
    if (p.soundStyle === 'silent') { toast('소리 종류가 「무음」이에요. 다른 소리를 골라 미리 들어 보세요.'); return; }
    unlockAudio();
    var ok = playChime(p.soundStyle);
    toast(ok ? ('미리 듣기 · ' + notifySoundLabel(p.soundStyle)) : '이 브라우저에서는 소리를 재생할 수 없어요.', 2200);
  }
  function testVibrate() {
    var p = state.notifyPrefs || DEFAULT_NOTIFY_PREFS;
    if (!p.vibrateEnabled) { toast('진동이 꺼져 있어요. 위의 진동을 먼저 켜 주세요.'); return; }
    if (typeof navigator.vibrate !== 'function') { toast('이 브라우저/기기는 진동을 지원하지 않아요. (아이폰 Safari 는 진동 API 가 없어요)', 3200); return; }
    var ok = vibrateDevice(vibratePatternFor(p));
    toast(ok ? ('진동 테스트 · ' + notifyVibrateLabel(p.vibrateStyle)) : '진동을 울리지 못했어요. (휴대폰 진동 설정을 확인해 주세요)', 2400);
  }

  /* =====================================================================
   * 4. 부팅·로그인
   * ===================================================================== */
  function parseLocation() {
    var out = { token: '', api: '', task: '', group: false, roomId: '' };
    try {
      var qs = new URLSearchParams(location.search);
      if (qs.get('task')) out.task = qs.get('task');
      if (qs.get('group') === '1' || qs.get('view') === 'group') out.group = true;
      if (qs.get('roomId')) out.roomId = qs.get('roomId');
      var h = location.hash ? location.hash.slice(1) : '';
      if (h) {
        h.split('&').forEach(function (pair) {
          var idx = pair.indexOf('=');
          var k = idx >= 0 ? pair.slice(0, idx) : pair;
          var v = idx >= 0 ? pair.slice(idx + 1) : '';
          try { k = decodeURIComponent(k); v = decodeURIComponent(v); } catch (e) { /* ignore */ }
          if (k === 'token') out.token = v; else if (k === 'api') out.api = v; else if (k === 'task') out.task = v;
          else if (k === 'roomId') out.roomId = v; else if (k === 'view' && v === 'group') out.group = true;
        });
      }
    } catch (e) { /* ignore */ }
    return out;
  }

  function showLogin(errorMsg) {
    $('appView').classList.add('hidden');
    $('bootView').classList.add('hidden');
    $('overlay').classList.add('hidden');
    $('loginView').classList.remove('hidden');
    var err = $('loginError');
    if (errorMsg) { err.textContent = errorMsg; err.classList.remove('hidden'); } else { err.classList.add('hidden'); }
    $('loginApiUrl').value = localStorage.getItem(LS_API) || '';
    $('loginBtn').disabled = false;
    $('loginBtn').textContent = '접속하기';
  }

  /* v1.7.2: 저장된 로그인은 있는데 캐시가 없어 서버 응답을 기다리는 동안 보여 주는 화면 — 초대 코드 로그인 화면이 아니다 */
  function showBoot(message) {
    $('loginView').classList.add('hidden');
    $('appView').classList.add('hidden');
    $('overlay').classList.add('hidden');
    $('bootView').classList.remove('hidden');
    var msg = $('bootMsg');
    if (msg) msg.textContent = message || '저장된 로그인으로 연결하는 중…';
    var b = $('bootRetryBtn'); if (b) b.disabled = false;
  }
  function hideBoot() { var v = $('bootView'); if (v) v.classList.add('hidden'); }
  function isBootVisible() { var v = $('bootView'); return !!(v && !v.classList.contains('hidden')); }

  /* v1.7.2: 연결 배너 — 일시적 네트워크/서버 오류를 알리고 '다시 시도'를 제공한다(로그인은 절대 풀지 않는다) */
  function showConnBanner(msg) {
    var el = $('connBanner'); if (!el) return;
    var text = msg || '서버에 연결하지 못했어요. 저장된 화면을 보여 드리는 중이에요.';
    el.innerHTML = '<span class="conn-banner-text">' + esc(text) + '</span><button type="button" class="conn-banner-retry" data-action="retry-conn">다시 시도</button>';
    el.classList.remove('hidden');
  }
  function hideConnBanner() {
    var el = $('connBanner'); if (el && !el.classList.contains('hidden')) el.classList.add('hidden');
  }
  function retryConnection() {
    if (isBootVisible()) {
      if (state.token) { showBoot('저장된 로그인으로 연결하는 중…'); attemptLogin(state.token, 'boot'); }
      return;
    }
    if (!state.loggedIn) return;
    syncNow({ silent: true, badge: false });
    if (state.overlayMode === 'task' && state.openTaskId) pollTaskDetail();
    else if (state.view === 'group' && !state.overlayMode) { if (state.activeRoomId) pollGroup(); else loadRooms({ silent: true }); }
  }

  /* 서버의 AUTH 응답이 진짜 만료인지 한 번 더 확인한다 — GAS 일시 장애·빈 응답을 '만료'로 오인해 토큰을 지우지 않기 위해서. */
  function confirmAuthOnce(token) {
    return new Promise(function (resolve) {
      setTimeout(function () {
        api('sync', { token: token }, { timeoutMs: 20000 }).then(function (data) {
          resolve({ data: data });
        }).catch(function (e2) {
          if (e2 && e2.code === 'AUTH') resolve({ definitive: true });
          else resolve({ transient: true, error: e2 });
        });
      }, 400);
    });
  }

  /* 로그인 성공 마무리 — 토큰을 모든 저장소에 저장하고 화면을 켠다. 여기서 UI 예외가 나도 토큰은 절대 지우지 않는다. */
  function finishLogin(token, data) {
    persistToken(token);
    setPendingToken('');
    state.token = token;
    try { resetUiForSwitch(); } catch (e0) { /* ignore */ }
    try { applySnapshot(data); } catch (e1) { /* ignore */ }
    try { writeCache(token, data); } catch (e2) { /* ignore */ }
    try { maybeForegroundNotify(data.notifications || [], { baselineOnly: true }); } catch (eNF) { /* ignore */ }   // 콜드 스타트 기준선(소리 없음)
    state.loggedIn = true;
    hideConnBanner();
    hideBoot();
    showApp();
    try { afterLogin(); } catch (e3) { try { if (window.console && console.warn) console.warn('로그인 후 준비 오류', e3); } catch (e4) { /* ignore */ } }
    return true;
  }

  /* 일시적 오류(네트워크·시간초과·5xx·HTML 오류 페이지·PARSE) — 토큰을 절대 지우지 않는다. */
  function handleLoginTransient(token, source, e) {
    var msg = (e && e.message) ? e.message : '서버에 연결하지 못했어요.';
    if (state.me && state.loggedIn) {
      showConnBanner('서버에 연결하지 못했어요. 저장된 화면을 보여 드리는 중이에요.');
      // 캐시 화면으로 부팅했는데 첫 sync 가 실패한 경우 — 자동 재시도(폴링)를 켜 두어 연결이 돌아오면 스스로 복구되게 한다
      if (!state.syncTimer) { try { startSyncTimer(); } catch (e0) { /* ignore */ } }
      return;
    }
    if (source === 'boot') {
      state.token = token;
      showBoot('서버에 연결하지 못했어요.\n' + msg + '\n저장된 로그인은 그대로예요. 잠시 후 「다시 시도」를 눌러 주세요.');
      return;
    }
    showLogin((source === 'invite' ? '초대 링크를 확인하지 못했습니다.\n' : '') + msg + '\n잠시 후 다시 시도해 주세요.');
  }

  /* v1.7.2: 공통 로그인 진입점. source: 'invite'(초대 링크·코드) | 'manual'(로그인 화면 코드 입력) | 'boot'(저장된 토큰으로 부팅) */
  function attemptLogin(token, source) {
    source = source || 'manual';
    state.token = token;
    if (source === 'boot') {
      if (!state.me) showBoot('저장된 로그인으로 연결하는 중…');
    } else if (!state.me) {
      $('loginBtn').disabled = true; $('loginBtn').textContent = '연결 중…';
    }
    setSyncBadge('연결 중…');
    return api('sync', { token: token }).then(function (data) {
      return finishLogin(token, data);
    }).catch(function (e) {
      if (e && e.code === 'AUTH') {
        return confirmAuthOnce(token).then(function (res) {
          if (res && res.data) return finishLogin(token, res.data);
          if (res && res.definitive) {
            clearTokenEverywhere();   // 서버가 두 번 다 AUTH → 진짜 만료
            state.token = ''; state.loggedIn = false; state.me = null;
            showLogin(source === 'invite'
              ? ('초대 링크를 확인하지 못했습니다.\n' + (e.message || ''))
              : (source === 'boot' ? '로그인이 만료되었습니다. 초대 링크로 다시 접속해 주세요.' : ('초대 링크를 확인하지 못했습니다.\n' + (e.message || ''))));
            return false;
          }
          handleLoginTransient(token, source, e);
          return false;
        });
      }
      handleLoginTransient(token, source, e);
      return false;
    }).then(function (ok) { setSyncBadge(''); return ok; });
  }

  /* 백그라운드 요청(sync·poll 등)이 AUTH 를 받았을 때 — 한 번 더 확인하고 진짜일 때만 로그아웃한다. */
  function handleAuthError(e) {
    var token = state.token;
    if (!token) return;
    if (state.authChecking) return;
    state.authChecking = true;
    confirmAuthOnce(token).then(function (res) {
      state.authChecking = false;
      if (state.token !== token) return;
      if (res && res.data) { hideConnBanner(); return; }   // 일시 장애였음 — 그대로 유지
      if (res && res.definitive) {
        toast('로그인이 만료되었습니다. 초대 링크로 다시 접속해 주세요.', 3600);
        logout('로그인이 만료되었습니다. 초대 링크로 다시 접속해 주세요.');
      }
    });
  }

  /* 계정이 바뀔 때 이전 계정 화면(대화방·작성 중·관리자 화면)이 남지 않게 초기화한다 */
  function resetUiForSwitch() {
    stopRoomPolling();
    if (state.groupReadTimer) { clearTimeout(state.groupReadTimer); state.groupReadTimer = null; }
    state.overlayMode = null; state.openTaskId = null; state.taskDetail = null; state.taskLastSeq = 0; state.taskReturnTo = null;
    state.compose = null; state.pendingFiles = []; state.msgPendingFiles = []; state.msgDraft = '';
    state.composeCreatedTaskId = ''; state.composeResult = null; state.upload = null; state.uploadJob = null;
    state.uploadQueue = []; state.failedUploadJob = null; state.pendingUploads = [];
    state.group = freshGroupState(null); state.syncingGroup = false; state.assign = null; state.assignBusy = false;
    state.rooms = []; state.roomsLoaded = false; state.roomsLoading = false; state.activeRoomId = null; state.roomCreate = null; state.roomEdit = null; state.syncingRooms = false;
    state.syncing = false; state.pollingTask = false;
    state.syncPromise = null; state.taskPollPromise = null; state.groupPollPromise = null; state.roomsPollPromise = null; state.roomsLoadPromise = null;
    state.calendar = { year: 0, month: 0, selected: '', data: null, loading: false, error: '' };
    state.worklog = freshWorklogState();   // v1.8.0: 계정 전환·로그아웃 시 업무일지 메모리도 비운다
    state.outbox = [];
    state.adminView = null; state.memberDetailId = null; state.memberEditId = null;
    state.filter = 'all'; state.groupFilter = 'all'; state.targetFilter = ''; state.showArchived = false;
    state.sendingTask = false; state.sendingMsg = false; state.statusBusy = false;
    state.view = 'group';
    closeSheet();
    renderOverlay();
  }

  /* 초대 링크(#token=...)로 들어올 때 — 이미 다른 계정으로 로그인되어 있으면 조용히 덮어쓰지 않고 전환 여부를 묻는다.
   * (같은 휴대폰에서 다른 사람의 초대 링크를 누르면 그 계정으로 바뀌어 버리던 문제 방지) */
  function acceptInviteToken(token) {
    token = String(token || '').trim();
    if (!token) return;
    hydrateToken().then(function (saved) {
      if (!saved || saved === token) { attemptLogin(token, 'invite'); return; }
      var cur = readCache(saved);
      var curName = (cur && cur.me && cur.me.name) ? cur.me.name : '';
      api('sync', { token: token }).then(function (data) {
        var newName = (data.me && data.me.name) ? data.me.name : '';
        var msg = '지금 [' + (curName || '현재 로그인된') + '] 계정으로 로그인되어 있습니다.\n\n[' + (newName || '다른') + '] 계정으로 전환할까요?\n\n· 확인: ' + (newName || '그') + ' 계정으로 전환\n· 취소: 지금 계정 그대로 유지';
        if (window.confirm(msg)) attemptLogin(token, 'invite');
        else { setPendingToken(''); toast('지금 계정을 그대로 유지했어요.'); }
      }).catch(function (e) {
        setPendingToken('');
        toast('초대 링크를 확인하지 못해 지금 계정을 유지했어요. (' + e.message + ')', 4000);
      });
    });
  }

  /* 로그아웃/계정 전환 — 토큰을 모든 저장소에서 지운다. message 가 있으면(서버가 만료를 확인해 준 경우) 로그인 화면에 안내한다. */
  function logout(message) {
    clearTokenEverywhere();
    state.token = ''; state.me = null; state.loggedIn = false; state.tasks = []; state.notifications = [];
    state.overlayMode = null; state.openTaskId = null; state.taskDetail = null; state.memberDetailId = null;
    state.uploadQueue = []; state.uploadJob = null; state.upload = null; state.failedUploadJob = null; state.pendingUploads = [];
    state.group = freshGroupState(null); state.rooms = []; state.roomsLoaded = false; state.activeRoomId = null;
    state.roomCreate = null; state.roomEdit = null;
    state.syncing = false; state.pollingTask = false; state.syncingGroup = false; state.syncingRooms = false; state.roomsLoading = false;
    state.syncPromise = null; state.taskPollPromise = null; state.groupPollPromise = null; state.roomsPollPromise = null; state.roomsLoadPromise = null;
    state.calendar = { year: 0, month: 0, selected: '', data: null, loading: false, error: '' };
    state.worklog = freshWorklogState();   // v1.8.0: 계정 전환·로그아웃 시 업무일지 메모리도 비운다
    state.outbox = [];
    stopRoomPolling();
    if (state.syncTimer) { clearTimeout(state.syncTimer); state.syncTimer = null; }
    hideConnBanner(); hideBoot();
    closeSheet();
    showLogin(typeof message === 'string' ? message : '');
  }

  function showApp() {
    $('loginView').classList.add('hidden');
    $('bootView').classList.add('hidden');
    $('appView').classList.remove('hidden');
    renderChrome();
    renderMain();
    if (state.overlayMode) renderOverlay();
  }

  function afterLogin() {
    ensurePushRegistered();
    startSyncTimer();
    loadOutbox();
    // 중단된 업로드 복원 — IndexedDB 의 Blob 은 자동 이어올리기, 큰 파일은 upload.list 배너로 재선택 안내
    try { restoreUploadsFromIdb(); } catch (e) { /* ignore */ }
    try { syncPendingUploads(); } catch (e2) { /* ignore */ }
    if (state.pendingRoomFromUrl || state.pendingGroupFromUrl) {
      var rid = state.pendingRoomFromUrl || GROUP_ID;
      state.pendingRoomFromUrl = ''; state.pendingGroupFromUrl = false;
      try { history.replaceState(null, '', location.pathname); } catch (e) { /* ignore */ }
      enterRoom(rid);
    } else if (state.pendingTaskFromUrl) {
      var id = state.pendingTaskFromUrl; state.pendingTaskFromUrl = '';
      try { history.replaceState(null, '', location.pathname); } catch (e) { /* ignore */ }
      openTask(id);
    } else {
      loadRooms();
    }
    refreshPushStatus();
  }

  /* =====================================================================
   * 5. 동기화·폴링
   * ===================================================================== */
  var SYNC_FOCUSED_MS = 4000;       // 앱 창에 포커스가 있을 때 (document.hasFocus())
  var SYNC_UNFOCUSED_MS = 8000;     // 보이지만 포커스가 없을 때
  var SYNC_HIDDEN_MS = 60000;       // 화면이 숨겨졌을 때(다른 앱·화면 꺼짐)에는 60초에 한 번만

  function currentPollDelay() {
    try { if (document.hidden) return SYNC_HIDDEN_MS; } catch (e) { /* ignore */ }
    try { if (document.hasFocus && document.hasFocus()) return SYNC_FOCUSED_MS; } catch (e2) { /* ignore */ }
    return SYNC_UNFOCUSED_MS;
  }

  /* setTimeout 체인 폴링 — 포커스/비포커스/숨김 상태가 바뀌면(reschedulePoll) 간격을 다시 계산한다 */
  function startSyncTimer() {
    if (state.syncTimer) clearTimeout(state.syncTimer);
    state.syncTimer = null;
    scheduleNextTick();
  }
  function reschedulePoll() {
    if (!state.loggedIn) return;
    scheduleNextTick();
    scheduleRoomPoll();
  }
  function scheduleNextTick() {
    if (state.syncTimer) { clearTimeout(state.syncTimer); state.syncTimer = null; }
    if (!state.loggedIn) return;
    state.syncTimer = setTimeout(function () { state.syncTimer = null; pollTick(); }, currentPollDelay());
  }
  function pollTick() {
    if (!state.loggedIn) { return; }
    if (document.hidden) {
      // v1.7.9: 숨김 상태의 타이머는 이미 60초 간격(currentPollDelay)으로 잡혀 있다 — 직전 동기화 뒤 경과를 다시 재지 않고 그대로 한 번 동기화한다
      // (응답이 끝난 뒤 마지막 동기화 시각이 갱신되어 60초가 몇 ms 모자라면 한 번을 거르고 120초 간격으로 밀리던 문제 수정)
      syncNow({ silent: true, badge: false, noRender: true }).then(scheduleNextTick, scheduleNextTick);
      return;
    }
    if (state.overlayMode === 'task' && state.openTaskId) {
      // 업무 대화방 열림: 읽기 전용 task.poll 이 sync 를 대신한다
      pollTaskDetail().then(scheduleNextTick, scheduleNextTick);
      return;
    }
    if (state.view === 'group' && !state.overlayMode) {
      // 채팅방 탭: 방 안이면 group.poll, 목록이면 rooms.list 가 sync 를 대신한다
      if (state.activeRoomId) pollGroup().then(scheduleNextTick, scheduleNextTick);
      else pollRooms().then(scheduleNextTick, scheduleNextTick);
      return;
    }
    syncNow({ silent: true, badge: false }).then(scheduleNextTick, scheduleNextTick);
  }

  function startRoomPolling() {
    scheduleRoomPoll();
  }
  function scheduleRoomPoll() {
    if (state.taskTimer) { clearTimeout(state.taskTimer); state.taskTimer = null; }
    if (!state.loggedIn || state.overlayMode !== 'task' || !state.openTaskId) return;
    state.taskTimer = setTimeout(function () {
      state.taskTimer = null;
      if (!state.loggedIn || state.overlayMode !== 'task' || !state.openTaskId) return;
      if (document.hidden) { scheduleRoomPoll(); return; }
      pollTaskDetail().then(scheduleRoomPoll, scheduleRoomPoll);
    }, currentPollDelay());
  }
  function stopRoomPolling() { if (state.taskTimer) { clearTimeout(state.taskTimer); state.taskTimer = null; } }

  /* 업무 대화방 증분 폴링 — 읽기 전용 task.poll (서버는 락·시트 쓰기 없이 응답)
   * v1.7.9: ① 업무 대화방을 보고 있을 때만(닫힌 업무·다른 화면에서는 요청 0)
   *          ② 같은 폴링이 진행 중이면 새 요청을 만들지 않고 그 약속을 그대로 돌려준다(중복 요청 0 · 다음 타이머는 응답 뒤로) */
  function pollTaskDetail() {
    var taskId = state.openTaskId;
    if (state.overlayMode !== 'task' || !taskId || state.loadingTask || !state.taskDetail) return Promise.resolve();
    if (state.taskPollPromise) return state.taskPollPromise;
    state.pollingTask = true;
    var p = api('task.poll', { taskId: taskId, afterSeq: state.taskLastSeq, sinceData: state.dataVersion || '' }, { timeoutMs: 30000 }).then(function (data) {
      state.lastSyncAt = Date.now();
      if (data && data.dataVersion) state.dataVersion = String(data.dataVersion);
      if (state.overlayMode !== 'task' || state.openTaskId !== taskId || !state.taskDetail) return;
      if (!data || data.unchanged) return;
      applyTaskPollData(state.taskDetail, data);
    }).catch(function (e) {
      if (e && e.code === 'OUTSIDE_WORK_HOURS' && e.info) {
        state.outsideWorkHours = true; state.workHoursLabel = e.info.workHoursLabel || state.workHoursLabel; state.nextOpenAt = e.info.nextOpenAt || '';
        state.tasks = []; state.notifications = []; state.unreadNotif = 0;
        closeOverlay(); renderChrome(); renderMain();
      }
    }).then(function () {
      state.pollingTask = false;
      if (state.taskPollPromise === p) state.taskPollPromise = null;
    });
    state.taskPollPromise = p;
    return p;
  }

  function applyTaskPollData(d, data) {
    if (!d || !data) return;
    var added = 0;
    d.task = data.task || d.task;
    d.targets = data.targets || d.targets;
    d.me = data.me || d.me;
    var existing = {};
    var addedMsgs = [];
    (d.messages || []).forEach(function (m) { existing[String(m.id)] = true; });
    (data.messages || []).forEach(function (m) {
      if (!existing[String(m.id)]) { d.messages.push(m); existing[String(m.id)] = true; added++; addedMsgs.push(m); }
    });
    if (added > 0) messageFeedbackIfNeeded(addedMsgs);   // v1.7.2: 새 메시지 소리·진동(설정에 따름)
    d.messages.sort(function (a, b) { return Number(a.seq) - Number(b.seq); });
    state.taskLastSeq = Math.max(state.taskLastSeq, Number((data.task && data.task.lastSeq) || 0));
    var scroller = $('chatScroll');
    var nearBottom = !scroller || (scroller.scrollHeight - scroller.scrollTop - scroller.clientHeight < 140);
    updateRoomDynamic();
    if (added > 0 && nearBottom) scrollRoomToBottom(true);
    if (state.sheetOpen) renderSheet();
  }

  /* 채팅방 증분 폴링 — group.poll(roomId) (읽기 전용·변경 없으면 시트 미읽음)
   * v1.7.9: 채팅방을 보고 있을 때만 폴링 · 진행 중이면 새 요청 없이 같은 약속을 돌려준다 */
  function pollGroup() {
    if (!state.loggedIn) return Promise.resolve();
    if (state.view !== 'group' || state.overlayMode || !state.activeRoomId) return Promise.resolve();
    var rid = state.group.roomId || state.activeRoomId || GROUP_ID;
    if (!state.group.loaded) return syncNow({ silent: true, badge: false });
    if (state.groupPollPromise) return state.groupPollPromise;
    state.syncingGroup = true;
    var p = api('group.poll', { roomId: rid, afterSeq: state.group.lastSeq, sinceData: state.dataVersion || '' }, { timeoutMs: 30000 }).then(function (data) {
      state.lastSyncAt = Date.now();
      if (!data || state.activeRoomId !== rid) return;
      applyGroupPollData(data);
    }).catch(function (e) {
      if (e && e.code === 'OUTSIDE_WORK_HOURS' && e.info) {
        state.outsideWorkHours = true; state.workHoursLabel = e.info.workHoursLabel || state.workHoursLabel; state.nextOpenAt = e.info.nextOpenAt || '';
        state.tasks = []; state.notifications = []; state.unreadNotif = 0; state.group = freshGroupState(null); state.rooms = []; state.roomsLoaded = false; state.activeRoomId = null;
        renderChrome(); renderMain();
      } else if (e && e.code === 'AUTH') { handleAuthError(e); }
      else if (e && e.code === 'FORBIDDEN') { toast('이 채팅방에 접근할 수 없어요.'); leaveRoom(); }
    }).then(function () {
      state.syncingGroup = false;
      if (state.groupPollPromise === p) state.groupPollPromise = null;
    });
    state.groupPollPromise = p;
    return p;
  }

  function applyGroupPollData(data) {
    var g = state.group;
    var rid = g.roomId || state.activeRoomId || GROUP_ID;
    if (data.outsideWorkHours !== undefined) { state.outsideWorkHours = !!data.outsideWorkHours; state.nextOpenAt = data.nextOpenAt || ''; }
    if (data.dataVersion) state.dataVersion = String(data.dataVersion);
    if (data.dataVersion) g.pollVersion = String(data.dataVersion);
    if (data.unchanged) {
      if (data.readSeq !== undefined) g.readSeq = Math.max(g.readSeq || 0, Number(data.readSeq || 0));
      return;
    }
    if (data.activeNotice !== undefined) {
      var curN = currentActiveNotice(rid);
      var nextN = data.activeNotice || null;
      if (JSON.stringify(curN) !== JSON.stringify(nextN)) {
        g.activeNotice = nextN;
        applyActiveNotice(rid, nextN, true);
        if (state.view === 'group' && state.activeRoomId === rid && !state.overlayMode) renderNoticeBarOnly();
      }
    }
    if (data.readSeq !== undefined) g.readSeq = Math.max(g.readSeq || 0, Number(data.readSeq || 0));
    if (data.lastSeq !== undefined) g.lastSeq = Math.max(g.lastSeq || 0, Number(data.lastSeq || 0));
    if (data.badgeUpdates) {
      g.badges = g.badges || {};
      Object.keys(data.badgeUpdates).forEach(function (mid) {
        g.badges[mid] = mergeOptimisticAssignments(rid, mid, data.badgeUpdates[mid] || []);
        for (var i = 0; i < g.messages.length; i++) if (String(g.messages[i].id) === String(mid)) g.messages[i].assignments = g.badges[mid];
      });
    }
    var added = mergeGroupMessages(data.messages || []);
    if (added > 0 && data.messages && data.messages.length) messageFeedbackIfNeeded(data.messages);   // v1.7.2: 새 메시지 소리·진동(설정에 따름)
    if (g.summary) {
      g.summary.lastSeq = Math.max(Number(g.summary.lastSeq || 0), g.lastSeq);
      if (added > 0 && !(state.view === 'group' && state.activeRoomId && !document.hidden)) g.summary.unreadCount = Number(g.summary.unreadCount || 0) + added;
    }
    if (added > 0 && data.messages && data.messages.length) {
      var lastNew = data.messages[data.messages.length - 1];
      touchRoomSummary(rid, { lastSeq: g.lastSeq, lastAt: lastNew.createdAt || '', lastMessage: { seq: Number(lastNew.seq), senderId: lastNew.senderId, senderName: lastNew.senderName || '', kind: lastNew.kind, preview: String(lastNew.body || '').replace(/\s+/g, ' ').trim().slice(0, 90), createdAt: lastNew.createdAt, hasAttachments: !!(lastNew.attachments && lastNew.attachments.length) }, bumpUnread: !(state.view === 'group' && state.activeRoomId === rid && !document.hidden) });
    }
    writeGroupCache();
    writeRoomsCache();
    if (state.view === 'group' && !state.overlayMode && state.activeRoomId === rid) {
      if (added > 0) {
        renderGroupMessagesOnly(true);
        if (!document.hidden) scheduleGroupRead();
      } else {
        renderGroupMessagesOnly(false);
      }
    }
    updateTabBarOnly();
  }

  /* 채팅방을 보고 있는 동안 새 메시지가 오면 읽음 위치를 디바운스로 서버에 올린다(4초 폴링마다 쓰지 않음) */
  function scheduleGroupRead(delay) {
    if (state.groupReadTimer) clearTimeout(state.groupReadTimer);
    var g = state.group;
    var rid = g.roomId || state.activeRoomId || GROUP_ID;
    if (g.summary) { g.summary.readSeq = g.lastSeq; g.summary.unreadCount = 0; }
    touchRoomSummary(rid, { lastSeq: g.lastSeq, unreadCount: 0 });
    // 내 화면이므로 탭 배지에서 그 방 안 읽음은 바로 지운다(서버 기록은 아래 디바운스)
    state.groupReadTimer = setTimeout(function () {
      state.groupReadTimer = null;
      if (!state.loggedIn || !g.loaded || !g.lastSeq) return;
      api('group.read', { roomId: rid, seq: g.lastSeq }).then(function (res) {
        if (res && res.readSeq !== undefined) g.readSeq = Math.max(g.readSeq || 0, Number(res.readSeq || 0));
        writeGroupCache();
      }).catch(function () { /* ignore */ });
    }, (delay === 0 ? 0 : (delay || 1200)));
  }

  function updateTabBarOnly() {
    renderTabBar();
    updateDocumentTitle();
  }

  function syncNow(opts) {
    opts = opts || {};
    if (!state.token || !state.loggedIn) return Promise.resolve();
    if (state.syncing) return state.syncPromise || Promise.resolve();   // v1.7.9: 진행 중인 sync 가 있으면 새 요청 없이 같은 약속을 돌려준다
    state.syncing = true;
    if (opts.badge !== false) setSyncBadge('동기화 중…');
    var payload = {};
    if (state.dataVersion) payload.since = state.dataVersion;   // 경량 sync — 바뀐 게 없으면 서버가 unchanged 만 돌려준다
    var p = api('sync', payload).then(function (data) {
      state.lastSyncAt = Date.now();
      if (data && data.unchanged) {
        // 바뀐 데이터 없음(시트를 읽지 않은 경량 응답) — 시간 정보·업무 시간 안내만 갱신
        var wasBlocked = isWorkHoursBlocked();
        state.serverTime = data.serverTime || state.serverTime;
        state.version = data.version || state.version;
        state.outsideWorkHours = !!data.outsideWorkHours;
        state.workHoursLabel = data.workHoursLabel || state.workHoursLabel || (state.settings && state.settings.workHoursLabel) || '';
        state.nextOpenAt = data.nextOpenAt || '';
        if (wasBlocked !== isWorkHoursBlocked()) {
          renderChrome(); renderMain();
        } else if (state.me && state.me.isAdmin) {
          renderWorkBanner();
        }
        return;
      }
      applySnapshot(data);
      writeCache(state.token, data);
      maybeForegroundNotify(data.notifications);
      if (state.group.loaded && state.view === 'group' && state.activeRoomId) {
        // 채팅방을 보는 중에 전체 sync 가 돌면 요약(안 읽음)이 더해진다 — 이미 열려 있으면 읽음 처리
        if (state.group.summary && !document.hidden) scheduleGroupRead();
      }
      if (!(opts.noRender)) {
        renderChrome();
        if (isWorkHoursBlocked() || (state.view !== 'settings' && state.overlayMode !== 'compose' && state.overlayMode !== 'admin')) renderMain();
        if (state.overlayMode === 'member') renderOverlay();
      }
    }).catch(function (e) {
      state.lastSyncAt = Date.now();
      if (e && e.code === 'AUTH') { handleAuthError(e); }
      else if (e.code === 'OUTSIDE_WORK_HOURS' && e.info) {
        state.outsideWorkHours = true; state.workHoursLabel = e.info.workHoursLabel || state.workHoursLabel; state.nextOpenAt = e.info.nextOpenAt || '';
        state.tasks = []; state.notifications = []; state.unreadNotif = 0; state.dataVersion = ''; state.group = freshGroupState(null); state.rooms = []; state.roomsLoaded = false; state.activeRoomId = null;
        renderChrome(); renderMain();
      }
      else if (!opts.silent) toast('동기화 실패: ' + e.message);
    }).then(function () {
      state.syncing = false; setSyncBadge('');
      if (state.syncPromise === p) state.syncPromise = null;
    });
    state.syncPromise = p;
    return p;
  }

  /* 상단 새로고침 버튼 — 전체 sync 를 바로 받아 온다 */
  function refreshNow() {
    if (!state.loggedIn) return;
    if (state.syncing) { toast('지금 동기화 중이에요…'); return; }
    state.dataVersion = '';   // 경량(unchanged) 건너뛰고 전체 받기
    var btn = document.querySelector('[data-action="refresh-now"]');
    if (btn && btn.classList) btn.classList.add('spin');
    var done = function () {
      if (state.view === 'group' && !state.overlayMode) { if (state.activeRoomId) loadGroup(); else loadRooms(); }
      if (state.view === 'calendar') loadCalendar();
      if (state.view === 'worklog' && state.worklog.view === 'list') loadWorklogList({ silent: true });
      var b2 = document.querySelector('[data-action="refresh-now"]');
      if (b2 && b2.classList) b2.classList.remove('spin');
      toast('최신 상태로 새로고침했어요.');
    };
    syncNow({ badge: true }).then(done, done);
  }

  function updateDocumentTitle() {
    var total = 0;
    (state.tasks || []).forEach(function (t) { if (!t.archived) total += Number(t.unreadCount || 0); });
    document.title = (total > 0 ? '(' + total + ') ' : '') + (state.settings.appName || '인천성산교회 업무지시');
  }

  /* =====================================================================
   * 6. 메인 화면 렌더링
   * ===================================================================== */
  function renderChrome() {
    if (!state.loggedIn) return;
    enforceWorkHoursUi();
    renderTopBar();
    renderWorkBanner();
    renderTabBar();
    renderFab();
    updateDocumentTitle();
    renderGlobalUploadBadge();
  }

  function renderTopBar() {
    var titles = { group: '채팅방', tasks: state.settings.appName || '인천성산교회 업무지시', calendar: '일정', members: '대상자별 현황', notifs: '알림', worklog: '업무일지', settings: '내 설정' };
    var pageTitle = isWorkHoursBlocked() ? (state.settings.appName || '인천성산교회 업무지시') : (titles[state.view] || '');
    var me = state.me || { name: '', id: '' };
    $('topBar').innerHTML =
      '<div class="topbar-title">' + esc(pageTitle) + '<span class="topbar-ver" id="topbarVer" title="앱 버전">v' + esc(APP_VERSION) + '</span></div>' +
      '<button type="button" class="topbar-icon topbar-log" id="topBarWorklog" data-action="switch-tab" data-view="worklog" aria-label="업무일지" title="업무일지">일지</button>' +
      (nasEnabledNow() ? '<button type="button" class="topbar-icon topbar-nas" id="topBarNas" data-action="open-nas" aria-label="NAS 바로가기" title="NAS 바로가기">NAS ↗</button>' : '') +
      '<button type="button" class="topbar-icon" data-action="refresh-now" aria-label="새로고침" title="새로고침">↻</button>' +
      '<button type="button" class="topbar-me" data-action="switch-tab" data-view="settings" aria-label="내 설정">' +
      avatarHtml(me.name, me.id) + '<span class="name">' + esc(me.name) + '</span></button>';
  }

  function renderTabBar() {
    if (isWorkHoursBlocked()) { $('tabBar').innerHTML = ''; $('tabBar').classList.add('hidden'); return; }
    $('tabBar').classList.remove('hidden');
    var tabs = [
      { view: 'group', label: '채팅방', icon: '<svg viewBox="0 0 24 24"><path d="M20.5 11.5c0 4.1-3.8 7.4-8.5 7.4-1 0-2-.2-2.9-.5L4 20l1.4-3.5C4.2 15.2 3.5 13.4 3.5 11.5c0-4.1 3.8-7.4 8.5-7.4s8.5 3.3 8.5 7.4z"/><circle cx="8.6" cy="11.5" r="0.9" fill="currentColor"/><circle cx="12" cy="11.5" r="0.9" fill="currentColor"/><circle cx="15.4" cy="11.5" r="0.9" fill="currentColor"/></svg>' },
      { view: 'tasks', label: '업무', icon: '<svg viewBox="0 0 24 24"><path d="M21 12a8.5 8.5 0 0 1-12.6 7.4L4 21l1.6-4.1A8.5 8.5 0 1 1 21 12z"/></svg>' },
      { view: 'calendar', label: '일정', icon: '<svg viewBox="0 0 24 24"><rect x="3.5" y="5" width="17" height="15.5" rx="2.5"/><path d="M3.5 9.5h17M8 3.5v3M16 3.5v3"/></svg>' },
      { view: 'members', label: '대상자별', icon: '<svg viewBox="0 0 24 24"><circle cx="9" cy="8" r="3.2"/><path d="M3 19.5c0-3.2 2.7-5.3 6-5.3s6 2.1 6 5.3"/><circle cx="17" cy="9" r="2.6"/><path d="M15.5 14.4c2.9-.2 5.5 1.7 5.5 5.1"/></svg>' },
      { view: 'notifs', label: '알림', icon: '<svg viewBox="0 0 24 24"><path d="M18 16H6l1.4-1.9c.4-.6.6-1.3.6-2V10a6 6 0 1 1 12 0v2.1c0 .7.2 1.4.6 2L18 16z"/><path d="M10 19.5a2 2 0 0 0 4 0"/></svg>' },
      { view: 'settings', label: '설정', icon: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="3.2"/><path d="M19.4 13.5l1.5 1.1-1.7 3-1.8-.6a6.9 6.9 0 0 1-1.9 1.1L15 20h-6l-.5-1.9a6.9 6.9 0 0 1-1.9-1.1l-1.8.6-1.7-3 1.5-1.1a7 7 0 0 1 0-1.1l-1.5-1.1 1.7-3 1.8.6c.6-.5 1.2-.9 1.9-1.1L9 4h6l.5 1.9c.7.3 1.3.6 1.9 1.1l1.8-.6 1.7 3-1.5 1.1c0 .4 0 .7 0 1.1z"/></svg>' }
    ];
    var html = '';
    var unreadMsgs = 0;
    (state.tasks || []).forEach(function (t) { if (!t.archived) unreadMsgs += Number(t.unreadCount || 0); });
    var groupUnread = 0;
    if (state.rooms && state.rooms.length) {
      state.rooms.forEach(function (r) {
        if (state.view === 'group' && state.activeRoomId === r.id && state.group.loaded && !document.hidden) return;
        groupUnread += Number(r.unreadCount || 0);
      });
    } else if (state.group && state.group.summary) {
      groupUnread = Number(state.group.summary.unreadCount || 0);
      if (state.view === 'group' && state.activeRoomId === GROUP_ID && state.group.loaded && !document.hidden) groupUnread = 0;
    }
    tabs.forEach(function (t) {
      var badge = '';
      if (t.view === 'notifs' && state.unreadNotif > 0) badge = '<span class="tab-badge">' + (state.unreadNotif > 99 ? '99+' : state.unreadNotif) + '</span>';
      if (t.view === 'tasks' && unreadMsgs > 0) badge = '<span class="tab-badge yellow">' + (unreadMsgs > 99 ? '99+' : unreadMsgs) + '</span>';
      if (t.view === 'group' && groupUnread > 0) badge = '<span class="tab-badge" data-badge="group">' + (groupUnread > 99 ? '99+' : groupUnread) + '</span>';
      html += '<button type="button" class="' + (state.view === t.view ? 'active' : '') + '" data-action="switch-tab" data-view="' + t.view + '">' + t.icon + badge + '<span>' + t.label + '</span></button>';
    });
    $('tabBar').innerHTML = html;
  }

  function renderFab() {
    var fab = $('fab');
    if (state.view === 'tasks' && !isWorkHoursBlocked() && isLeaderUser()) fab.classList.remove('hidden'); else fab.classList.add('hidden');
  }

  function renderMain() {
    if (!state.loggedIn) return;
    var main = $('main');
    var wasGroupRoom = (state.view === 'group' && !!state.activeRoomId);
    if (isWorkHoursBlocked()) {
      main.classList.remove('main-group');
      main.innerHTML = renderWorkHoursNotice();
      main.scrollTop = 0;
      return;
    }
    var keepScroll = main.scrollTop;
    if (state.view === 'group') {
      if (state.activeRoomId) { main.classList.add('main-group'); main.innerHTML = renderGroupView(); }
      else { main.classList.remove('main-group'); main.innerHTML = renderRoomsListView(); }
    }
    else if (state.view === 'tasks') { main.classList.remove('main-group'); main.innerHTML = renderTasksView(); }
    else if (state.view === 'calendar') { main.classList.remove('main-group'); main.innerHTML = renderCalendarView(); }
    else if (state.view === 'members') { main.classList.remove('main-group'); main.innerHTML = renderMembersTab(); }
    else if (state.view === 'notifs') { main.classList.remove('main-group'); main.innerHTML = renderNotifsTab(); }
    else if (state.view === 'worklog') { main.classList.remove('main-group'); main.innerHTML = renderWorklogView(); }
    else { main.classList.remove('main-group'); main.innerHTML = renderSettingsTab(); }
    if (state.view === 'tasks' || state.view === 'calendar' || state.view === 'worklog' || (state.view === 'group' && !state.activeRoomId)) main.scrollTop = keepScroll;
    if (state.view === 'group' && state.activeRoomId) {
      renderGroupFoot();
      autoGrow($('groupInput'));
      if (wasGroupRoom) {
        // v1.7.9: 새로 그린 방은 먼저 맨 아래로 옮긴 뒤 썸네일을 받는다 — hydrateAttImages 의 화면 보이는 사진 우선(attImgInView)이 맨 아래(지금 보는) 사진부터 담는다
        var __roomSc = $('groupScroll');
        if (__roomSc) { try { __roomSc.scrollTop = __roomSc.scrollHeight; } catch (eSc) { /* ignore */ } }
        hydrateAttImages();   // v1.7.4: 방을 그리자마자 썸네일(캐시 즉시·빈 캐시는 묶음 1회) — 폴링을 기다리지 않는다
      }
    }
    if (state.view === 'group' || state.view === 'tasks') renderUploadProgress();
    if (state.view === 'settings') refreshPushStatus();
    // v1.8.1: 설정 → 내 정보의 담당 부서·교구(표시)를 한 번 불러온다(메모리 전용)
    if (state.view === 'settings' && state.loggedIn && !state.worklog.profile.loaded && !state.worklog.profile.loading) loadMyAssignment();
  }

  function taskBaseMatch(t) {
    if (t.archived && !state.showArchived) return false;
    if (state.targetFilter) {
      var has = (t.targets || []).some(function (x) { return String(x.memberId) === String(state.targetFilter); });
      if (!has) return false;
    }
    if (state.filter === 'mine') return t.my.isTarget;
    if (state.filter === 'sent') return t.my.isAuthor;
    if (state.filter === 'unread') return t.hasUnreadTarget;
    return true;
  }

  function filteredTasks() {
    return state.tasks.filter(function (t) { return taskBaseMatch(t) && matchesGroup(t, state.groupFilter); });
  }

  function renderTaskItem(t) {
    var meId = state.me ? state.me.id : '';
    var myUnreadTarget = t.my.isTarget && t.my.status === '미확인';
    var isUnread = Number(t.unreadCount || 0) > 0 || myUnreadTarget;
    var firstTarget = (t.targets && t.targets[0]) || null;
    var avatarLabel = firstTarget ? initialOf(firstTarget.name) : '📋';
    var avatarBg = t.my.isAuthor ? '#3d4045' : (firstTarget ? avatarColor(firstTarget.memberId) : '#8fa3b5');
    var chips = '';
    var shown = (t.targets || []).slice(0, 4);
    shown.forEach(function (x) {
      chips += '<span class="target-chip" data-status="' + esc(x.status) + '"><span class="dot"></span>' + esc(x.name) + ' ' + esc(x.status) + '</span>';
    });
    if ((t.targets || []).length > 4) chips += '<span class="target-chip"><span class="dot"></span>+' + ((t.targets || []).length - 4) + '명</span>';
    var lm = t.lastMessage;
    var preview = lm ? ((lm.kind === 'system' ? '' : (lm.senderId === meId ? '나: ' : (lm.senderName ? lm.senderName + ': ' : ''))) + (lm.preview || '')) : '';
    if (lm && lm.hasAttachments && lm.preview === '📎 파일') preview = (lm.senderId === meId ? '나: ' : (lm.senderName ? lm.senderName + ': ' : '')) + '📎 파일';
    var due = '';
    if (t.dueDate && !t.archived) due = '<span class="task-due">' + esc(fmtDueLeft(t.dueDate)) + '</span>';
    var badges = '';
    var cat = taskCategory(t);
    if (cat !== 'common') badges += groupPillHtml(cat);
    if (t.originMessageId) badges += '<span class="pill">채팅방</span>';
    if (t.my.isTarget && t.my.status === '미확인') badges += '<span class="pill r">내게 미확인</span>';
    if (t.archived) badges += '<span class="pill">보관됨</span>';
    if (t.my.isAuthor && !t.archived) badges += '<span class="pill">내가 지시</span>';
    return '<button type="button" class="task-item' + (isUnread ? ' is-unread' : '') + (t.archived ? ' archived' : '') + '" data-action="open-task" data-id="' + esc(t.id) + '">' +
      '<span class="avatar" style="background:' + avatarBg + '">' + esc(avatarLabel) + '</span>' +
      '<div class="task-main">' +
        '<div class="task-row1"><span class="task-title">' + esc(t.title) + '</span><span class="task-time">' + esc(fmtTime(t.updatedAt)) + '</span></div>' +
        '<div class="task-row2"><span class="task-preview">' + esc(preview || '메시지가 없습니다') + '</span>' + (Number(t.unreadCount || 0) > 0 ? '<span class="badge-unread">' + Math.min(99, Number(t.unreadCount)) + '</span>' : '') + '</div>' +
        '<div class="task-meta">' + chips + due + badges + '</div>' +
      '</div></button>';
  }

  function renderTasksView() {
    var me = state.me || { id: '' };
    var all = state.tasks.filter(function (t) { return !t.archived; });
    var cntAll = all.length;
    var cntMine = all.filter(function (t) { return t.my.isTarget; }).length;
    var cntSent = all.filter(function (t) { return t.my.isAuthor; }).length;
    var cntUnread = all.filter(function (t) { return t.hasUnreadTarget; }).length;
    var archivedCount = state.tasks.filter(function (t) { return t.archived; }).length;
    var filters = [
      { key: 'all', label: '전체', full: '전체 업무', cnt: cntAll },
      { key: 'mine', label: '내게 온', full: '내게 온 업무', cnt: cntMine },
      { key: 'sent', label: '내가 지시한', full: '내가 지시한 업무', cnt: cntSent },
      { key: 'unread', label: '미확인만', full: '미확인만 보기', cnt: cntUnread }
    ];
    var html = renderResumeBannerHtml() + '<div class="filter-bar" role="tablist">';
    filters.forEach(function (f) {
      html += '<button type="button" class="chip' + (state.filter === f.key ? ' active' : '') + '" data-action="set-filter" data-filter="' + f.key + '" title="' + esc(f.full) + '" aria-label="' + esc(f.full) + '">' + esc(f.label) + ' <span class="cnt">' + f.cnt + '</span></button>';
    });
    html += '</div>';
    // 직군별 보기 (공통 업무는 모든 직군에 함께 보입니다)
    var baseForGroup = state.tasks.filter(taskBaseMatch);
    html += '<div class="filter-bar group-bar" role="tablist" aria-label="직군별 필터">';
    GROUP_FILTERS.forEach(function (g) {
      var cnt = baseForGroup.filter(function (t) { return matchesGroup(t, g.key); }).length;
      html += '<button type="button" class="gchip' + (state.groupFilter === g.key ? ' active' : '') + '" data-action="set-group-filter" data-group="' + g.key + '" aria-label="' + esc(g.label) + ' 업무만 보기">' + esc(g.label) + ' <span class="cnt">' + cnt + '</span></button>';
    });
    html += '</div>';
    if (state.targetFilter) {
      var tm = memberById(state.targetFilter);
      html += '<div class="filter-summary"><span>대상자: <b>' + esc(tm ? tm.name : state.targetFilter) + '</b> 님의 업무만 보는 중</span><button type="button" class="link-btn" data-action="clear-target-filter">필터 해제</button></div>';
    }
    if (archivedCount > 0) {
      html += '<div class="filter-summary"><span>' + (state.showArchived ? '보관된 업무를 함께 보는 중' : '보관된 업무 ' + archivedCount + '건') + '</span><button type="button" class="link-btn" data-action="toggle-archived">' + (state.showArchived ? '보관 업무 숨기기' : '보관된 업무 보기') + '</button></div>';
    }
    var list = filteredTasks();
    if (!list.length) {
      var msg;
      if (state.filter === 'mine') msg = '내게 온 업무가 없습니다.';
      else if (state.filter === 'sent') msg = '내가 지시한 업무가 없습니다.<br>오른쪽 아래 ＋ 버튼으로 첫 업무를 지시해 보세요.';
      else if (state.filter === 'unread') msg = '미확인 업무가 없습니다. 모두 확인했어요!';
      else if (state.groupFilter && state.groupFilter !== 'all') msg = esc(groupLabel(state.groupFilter)) + ' 업무가 없습니다.';
      else msg = '아직 업무가 없습니다.<br>오른쪽 아래 ＋ 버튼으로 첫 업무를 지시해 보세요.';
      html += '<div class="empty"><span class="big">💬</span>' + msg + '</div>';
    } else {
      html += '<div class="task-list">';
      list.forEach(function (t) { html += renderTaskItem(t); });
      html += '</div>';
    }
    return html;
  }

  /* ---------- 대상자별 현황 ---------- */
  /* =====================================================================
   * 6-C. 일정(월간 달력) — 교회 통합 캘린더 주요일정 + 업무 마감일
   * ===================================================================== */
  function adminHelperUrlSafe() {
    var u = (state.settings && state.settings.adminHelperUrl) || DEFAULT_ADMIN_HELPER;
    return /^https?:\/\//i.test(u) ? u : DEFAULT_ADMIN_HELPER;
  }
  function calendarTodayParts() {
    var base = state.serverTime || new Date().toISOString();
    return kstParts(base);
  }
  function loadCalendar(opts) {
    opts = opts || {};
    if (!state.loggedIn) return Promise.resolve();
    var cal = state.calendar;
    var tp = calendarTodayParts();
    if (opts.today) { cal.year = tp.y; cal.month = tp.mo; cal.selected = tp.key; }
    if (!cal.year || !cal.month) { cal.year = tp.y; cal.month = tp.mo; cal.selected = tp.key; }
    if (opts.year && opts.month) {
      cal.year = Number(opts.year); cal.month = Number(opts.month);
      var sameMonth = (cal.year === tp.y && cal.month === tp.mo);
      cal.selected = sameMonth ? tp.key : (cal.year + '-' + pad2(cal.month) + '-01');
    }
    if (!cal.selected) cal.selected = cal.year + '-' + pad2(cal.month) + '-01';
    cal.loading = true;
    if (state.view === 'calendar' && !state.overlayMode) renderMain();
    return api('calendar.list', { year: cal.year, month: cal.month }, { timeoutMs: 30000 }).then(function (data) {
      cal.loading = false;
      if (!data) return;
      if (Number(data.year) !== cal.year || Number(data.month) !== cal.month) return;
      cal.data = data;
      cal.error = '';
      if (data.outsideWorkHours !== undefined) {
        state.outsideWorkHours = !!data.outsideWorkHours;
        state.workHoursLabel = data.workHoursLabel || state.workHoursLabel;
        state.nextOpenAt = data.nextOpenAt || '';
      }
      if (data.dataVersion) state.dataVersion = String(data.dataVersion);
      if (!cal.selected || cal.selected.slice(0, 7) !== data.ym) cal.selected = data.ym + '-01';
      if (state.view === 'calendar' && !state.overlayMode) { renderChrome(); renderMain(); }
    }).catch(function (e) {
      cal.loading = false;
      if (e && e.code === 'OUTSIDE_WORK_HOURS' && e.info) {
        state.outsideWorkHours = true; state.workHoursLabel = e.info.workHoursLabel || state.workHoursLabel; state.nextOpenAt = e.info.nextOpenAt || '';
        renderChrome(); renderMain();
        return;
      }
      if (e && e.code === 'AUTH') { handleAuthError(e); return; }
      cal.error = (e && e.message) ? e.message : String(e);
      if (state.view === 'calendar' && !state.overlayMode) renderMain();
    });
  }
  function calTimeText(ev) {
    if (!ev) return '';
    if (ev.allDay) return '종일';
    var s = ev.start ? fmtClock(ev.start) : '';
    var sameDay = ev.start && ev.end && String(ev.start).slice(0, 10) === String(ev.end).slice(0, 10);
    var e = (ev.end && sameDay) ? fmtClock(ev.end) : '';
    return s + (e && e !== s ? ' ~ ' + e : '');
  }
  function calTaskMetaText(t) {
    var bits = ['업무 마감'];
    if (t.categoryLabel) bits.push(t.categoryLabel);
    if (t.createdByName) bits.push('지시 ' + t.createdByName);
    if (Number(t.total || 0) > 0) {
      var sc = t.statusCounts || {};
      var done = Number(sc['완료'] || 0);
      bits.push(t.allDone ? '모두 완료' : ('완료 ' + done + '/' + t.total));
    }
    return bits.join(' · ');
  }
  function renderCalendarView() {
    var cal = state.calendar;
    var tp = calendarTodayParts();
    var year = cal.year || tp.y;
    var month = cal.month || tp.mo;
    var ym = year + '-' + pad2(month);
    var data = (cal.data && cal.data.ym === ym) ? cal.data : null;
    var firstDow = new Date(Date.UTC(year, month - 1, 1)).getUTCDay();
    var daysInMonth = new Date(Date.UTC(year, month, 0)).getUTCDate();
    var evByDate = {}, taskByDate = {};
    ((data && data.events) || []).forEach(function (ev) {
      var key = String(ev.start || '').slice(0, 10);
      if (key) (evByDate[key] = evByDate[key] || []).push(ev);
    });
    ((data && data.tasks) || []).forEach(function (tk) {
      if (tk.dueDate) (taskByDate[tk.dueDate] = taskByDate[tk.dueDate] || []).push(tk);
    });
    var helper = adminHelperUrlSafe();
    var html = '<div class="cal-view">';
    html += '<div class="cal-top">' +
      '<div class="cal-top-title"><div class="cal-title">교회 주요일정</div><div class="cal-sub">' + year + '년 ' + month + '월</div></div>' +
      '<div class="cal-top-links">' +
      '<a class="btn btn-soft btn-sm cal-helper-link" id="adminHelperLink" href="' + esc(helper) + '" target="_blank" rel="noopener noreferrer">행정도우미 ↗</a>' +
      (nasEnabledNow() ? '<button type="button" class="btn btn-soft btn-sm cal-helper-link" id="calendarNasLink" data-action="open-nas" aria-label="NAS 바로가기">NAS ↗</button>' : '') +
      '</div></div>';
    html += '<div class="cal-nav">' +
      '<button type="button" class="icon-btn cal-nav-btn" data-action="cal-prev" aria-label="이전 달">‹</button>' +
      '<div class="cal-month-label">' + year + '년 ' + month + '월</div>' +
      '<button type="button" class="icon-btn cal-nav-btn" data-action="cal-next" aria-label="다음 달">›</button>' +
      '<button type="button" class="btn btn-soft btn-sm cal-today-btn" data-action="cal-today">오늘</button>' +
      '</div>';
    if (data && data.connected === false) {
      html += '<div class="cal-note" id="calNote">교회 통합 캘린더 연동 전에는 업무 마감 일정만 표시돼요</div>';
    }
    html += '<div class="cal-grid" role="grid" aria-label="' + year + '년 ' + month + '월 달력">';
    ['일', '월', '화', '수', '목', '금', '토'].forEach(function (d, i) {
      html += '<div class="cal-wd' + (i === 0 ? ' sun' : (i === 6 ? ' sat' : '')) + '">' + d + '</div>';
    });
    for (var b = 0; b < firstDow; b++) html += '<span class="cal-cell blank"></span>';
    for (var d = 1; d <= daysInMonth; d++) {
      var dateKey = ym + '-' + pad2(d);
      var dow = (firstDow + d - 1) % 7;
      var evs = evByDate[dateKey] || [];
      var tks = taskByDate[dateKey] || [];
      var cls = 'cal-day' + (dateKey === tp.key ? ' today' : '') + (dateKey === cal.selected ? ' selected' : '') + (dow === 0 ? ' sun' : (dow === 6 ? ' sat' : ''));
      var dots = '';
      if (evs.length) dots += '<i class="cal-dot cal-dot-event" title="교회 일정 ' + evs.length + '개"></i>';
      if (tks.length) dots += '<i class="cal-dot cal-dot-task" title="업무 마감 ' + tks.length + '개"></i>';
      html += '<button type="button" class="' + cls + '" data-action="cal-select-day" data-date="' + dateKey + '" aria-label="' + dateKey + ' 교회일정 ' + evs.length + ' 업무마감 ' + tks.length + '" aria-pressed="' + (dateKey === cal.selected ? 'true' : 'false') + '">' +
        '<span class="cal-day-num">' + d + '</span><span class="cal-dots">' + dots + '</span></button>';
    }
    var totalCells = firstDow + daysInMonth;
    var pad = (7 - (totalCells % 7)) % 7;
    for (var p = 0; p < pad; p++) html += '<span class="cal-cell blank"></span>';
    html += '</div>';
    html += '<div class="cal-legend"><span><i class="cal-dot cal-dot-event"></i> 교회 일정</span><span><i class="cal-dot cal-dot-task"></i> 업무 마감</span></div>';

    // 선택한 날 상세
    var sel = cal.selected || (ym + '-01');
    var sm = /^(\d{4})-(\d{2})-(\d{2})$/.exec(sel);
    var selLabel = sel;
    if (sm) {
      var sdow = new Date(Date.UTC(Number(sm[1]), Number(sm[2]) - 1, Number(sm[3]))).getUTCDay();
      selLabel = Number(sm[2]) + '월 ' + Number(sm[3]) + '일 (' + DAY_NAMES[sdow] + ')';
    }
    var selEvents = evByDate[sel] || [];
    var selTasks = taskByDate[sel] || [];
    html += '<div class="cal-day-list" id="calDayList"><div class="cal-list-title">' + esc(selLabel) + ' 일정 <span class="cal-list-count">' + (selEvents.length + selTasks.length) + '</span></div>';
    if (cal.loading && !data) {
      html += '<div class="loading-block"><div class="spinner"></div>일정을 불러오는 중…</div>';
    } else if (cal.error && !data) {
      html += '<div class="cal-empty">일정을 불러오지 못했습니다: ' + esc(cal.error) + '</div>';
    } else if (!selEvents.length && !selTasks.length) {
      html += '<div class="cal-empty">이 날은 등록된 일정이 없어요.</div>';
    } else {
      selEvents.forEach(function (ev) {
        var meta = calTimeText(ev) + (ev.location ? ' · ' + ev.location : '');
        html += '<div class="cal-card cal-event" data-event-id="' + esc(ev.id || '') + '">' +
          '<div class="cal-card-title">📅 ' + esc(ev.title || '(제목 없음)') + '</div>' +
          (meta ? '<div class="cal-card-meta">' + esc(meta) + '</div>' : '') +
          (ev.description ? '<div class="cal-card-desc">' + esc(ev.description) + '</div>' : '') + '</div>';
      });
      selTasks.forEach(function (tk) {
        html += '<button type="button" class="cal-card cal-task" data-action="open-task" data-id="' + esc(tk.id) + '">' +
          '<div class="cal-card-title">📌 ' + esc(tk.title) + '</div>' +
          '<div class="cal-card-meta">' + esc(calTaskMetaText(tk)) + '</div>' +
          '<span class="cal-card-open">대화방 열기 ›</span></button>';
      });
    }
    html += '</div>';

    // 다가오는 주요일정 (오늘 이후 — 이 달이 아니면 이 달의 일정)
    var upcoming = [];
    ((data && data.events) || []).forEach(function (ev) { var k = String(ev.start || '').slice(0, 10); if (k) upcoming.push({ kind: 'event', date: k, ev: ev }); });
    ((data && data.tasks) || []).forEach(function (tk) { upcoming.push({ kind: 'task', date: tk.dueDate, tk: tk }); });
    var sameMonthToday = (year === tp.y && month === tp.mo);
    upcoming = upcoming.filter(function (x) { return !sameMonthToday || x.date >= tp.key; })
      .sort(function (a, b) { var c = a.date.localeCompare(b.date); if (c) return c; return (a.kind === b.kind ? 0 : (a.kind === 'event' ? -1 : 1)); })
      .slice(0, 5);
    if (upcoming.length) {
      html += '<div class="cal-upcoming" id="calUpcoming"><div class="cal-list-title">다가오는 주요일정</div>';
      upcoming.forEach(function (x) {
        var dm = /^(\d{4})-(\d{2})-(\d{2})$/.exec(x.date);
        var dlabel = dm ? (Number(dm[2]) + '/' + Number(dm[3])) : x.date;
        if (x.kind === 'event') {
          html += '<button type="button" class="cal-up-row" data-action="cal-select-day" data-date="' + esc(x.date) + '">' +
            '<span class="cal-up-date">' + esc(dlabel) + '</span><span class="cal-up-text"><i class="cal-dot cal-dot-event"></i> ' + esc(x.ev.title || '') + '</span><span class="chev">›</span></button>';
        } else {
          html += '<button type="button" class="cal-up-row" data-action="open-task" data-id="' + esc(x.tk.id) + '">' +
            '<span class="cal-up-date">' + esc(dlabel) + '</span><span class="cal-up-text"><i class="cal-dot cal-dot-task"></i> ' + esc(x.tk.title || '') + '</span><span class="chev">›</span></button>';
        }
      });
      html += '</div>';
    }
    html += '</div>';
    return html;
  }

  function memberTaskStats(memberId) {
    var stats = { '미확인': 0, '확인': 0, '진행중': 0, '완료': 0, total: 0 };
    state.tasks.forEach(function (t) {
      if (t.archived) return;
      (t.targets || []).forEach(function (x) {
        if (String(x.memberId) === String(memberId)) {
          if (stats[x.status] === undefined) stats[x.status] = 0;
          stats[x.status]++; stats.total++;
        }
      });
    });
    return stats;
  }
  function renderCountPills(stats) {
    var html = '<div class="member-counts">';
    STATUS_ORDER.forEach(function (s) {
      var n = stats[s] || 0;
      html += '<span class="count-pill' + (n > 0 ? ' on' : '') + '" data-status="' + s + '">' + s + ' ' + n + '</span>';
    });
    return html + '</div>';
  }

  function renderMembersTab() {
    var members = activeMembers();
    var html = '<div class="section"><p class="card-sub" style="margin:0 4px 10px">교역자·직원을 눌러 그 사람에게 지시된 업무를 상태별로 모아 볼 수 있어요.</p>';
    members.forEach(function (m) {
      var stats = memberTaskStats(m.id);
      html += '<button type="button" class="member-card" data-action="open-member" data-id="' + esc(m.id) + '">' +
        avatarHtml(m.name, m.id, 'lg') +
        '<div class="grow"><div><span class="member-name">' + esc(m.name) + '</span>' + (m.role ? '<span class="member-role">' + esc(m.role) + '</span>' : '') + ' ' + groupPillHtml(memberGroup(m)) +
        (m.isAdmin ? ' <span class="pill y">관리자</span>' : '') + (String(m.id) === String(state.me.id) ? ' <span class="pill">나</span>' : '') + '</div>' +
        renderCountPills(stats) + '</div><span class="chev">›</span></button>';
    });
    html += '</div>';
    return html;
  }

  /* ---------- 알림 ---------- */
  function notifIcon(type) {
    return { task: '📌', comment: '💬', status: '✅', nudge: '⏰', group: '💬', notice: '📌', test: '🔔' }[type] || '🔔';
  }
  function renderNotifsTab() {
    var list = state.notifications || [];
    var html = '<div class="section">';
    if (!list.length) {
      html += '<div class="empty"><span class="big">🔔</span>아직 받은 알림이 없습니다.<br>새 업무·메시지가 오면 여기에 모입니다.</div>';
    } else {
      if (state.unreadNotif > 0) {
        html += '<div class="filter-summary" style="padding:0 4px 8px"><span>읽지 않은 알림 ' + state.unreadNotif + '개</span><button type="button" class="link-btn" data-action="mark-all-read">모두 읽음</button></div>';
      }
      list.forEach(function (n) {
        var isGroup = n.type === 'group' || n.type === 'notice';
        html += '<button type="button" class="notif-item' + (!n.readAt ? ' unread' : '') + '" data-action="open-notif-task" data-task="' + esc(n.taskId || '') + '" data-kind="' + (isGroup ? 'group' : '') + '">' +
          '<span class="notif-icon">' + notifIcon(n.type) + '</span>' +
          '<span class="grow"><span class="notif-title">' + esc(n.title) + '</span><span class="notif-body" style="display:block">' + esc(n.body) + '</span>' +
          '<span class="notif-time" style="display:block">' + esc(fmtTime(n.createdAt)) + (n.deliverAfter && n.status === 'pending' ? ' · 방해금지 후 발송 예정' : (n.status === 'muted' ? ' · 알림 꺼짐' : '')) + '</span></span>' +
          (!n.readAt ? '<span class="notif-dot"></span>' : '') + '</button>';
      });
    }
    html += '</div>';
    return html;
  }

  function markNotifsRead() {
    var changed = false;
    (state.notifications || []).forEach(function (n) { if (!n.readAt) { n.readAt = new Date().toISOString(); changed = true; } });
    if (state.unreadNotif > 0) { state.unreadNotif = 0; changed = true; }
    if (changed) { renderTabBar(); }
    api('notif.readAll', {}).catch(function () { /* ignore */ });
  }

  /* ---------- 설정 ---------- */
  function pushStatusText() {
    var ps = state.pushStatus;
    if (!state.settings.pushConfigured) return '<span class="pill r">서버 준비 안 됨</span>';
    if (!ps) return '<span class="pill">확인 중…</span>';
    if (!ps.supported) return '<span class="pill">브라우저 미지원</span>';
    if (ps.permission === 'denied') return '<span class="pill r">권한 차단됨</span>';
    if (ps.subscribed && ps.permission === 'granted') return '<span class="pill g">켜짐</span>';
    if (ps.permission === 'granted') return '<span class="pill b">권한 허용됨 · 구독 전</span>';
    return '<span class="pill">꺼짐</span>';
  }

  function renderPushCardBody() {
    var ps = state.pushStatus;
    if (!state.settings.pushConfigured) {
      return '<p class="card-sub">서버에 웹 푸시 키가 준비되지 않았습니다. 앱을 열고 있을 때의 알림만 동작합니다.</p>';
    }
    if (!ps) return '<p class="card-sub">알림 상태를 확인하고 있습니다…</p>';
    if (!ps.supported) {
      return '<p class="card-sub">이 브라우저는 웹 푸시를 지원하지 않습니다.<br>안드로이드는 <b>Chrome</b>, 아이폰은 <b>홈 화면에 추가</b>한 앱에서 알림을 켤 수 있어요.</p>';
    }
    if (ps.permission === 'denied') {
      return '<p class="card-sub">브라우저에서 알림이 차단되어 있습니다. 주소창 왼쪽 자물쇠(사이트 설정)에서 <b>알림 허용</b>으로 바꾼 뒤 다시 켜 주세요.</p>';
    }
    if (ps.subscribed && ps.permission === 'granted') {
      return '<p class="card-sub">새 업무·메시지가 오면 폰으로 알림이 옵니다. (소리·진동은 폰의 알림 설정을 따릅니다.)</p>' +
        '<div class="row" style="margin-top:10px"><button type="button" class="btn btn-soft btn-sm" data-action="test-push">테스트 알림 보내기</button><button type="button" class="btn btn-ghost btn-sm" data-action="disable-push">알림 끄기</button></div>';
    }
    return '<p class="card-sub">알림을 켜면 새 업무·댓글·완료 소식이 도착할 때 폰으로 알려 드려요. 예배 시간·야간에는 아래 설정에 따라 조용히 모아 두었다가 보냅니다.</p>' +
      '<div class="row" style="margin-top:10px"><button type="button" class="btn btn-yellow btn-sm" data-action="enable-push">' + (state.pushBusy ? '켜는 중…' : '알림 켜기') + '</button></div>';
  }

  function updatePushCardDom() {
    var pill = $('pushStatusPill'); if (pill) pill.innerHTML = pushStatusText();
    var body = $('pushCardBody'); if (body) body.innerHTML = renderPushCardBody();
  }

  /* ---------- v1.7.1: 내 NAS 접속 설정 카드(모든 멤버) · v1.7.5 PC 내부망·모바일 FTP 분리 ---------- */
  /* v1.7.6: 폼 안에 보이는 인라인 오류 메시지 — 토스트만으로는 바뀌지 않은 필드 옆에서 놓치기 쉽다 */
  function setNasFormError(id, msg) {
    var el = $(id);
    if (!el) return;
    if (msg) {
      el.textContent = msg; el.hidden = false; el.classList.remove('hidden');
      try { if (el.scrollIntoView) el.scrollIntoView({ block: 'nearest' }); } catch (e) { /* ignore */ }
    } else {
      el.textContent = ''; el.hidden = true; el.classList.add('hidden');
    }
  }
  function renderMyNasCard() {
    var n = myNasInfo();
    var hasGlobalUrl = safeHttpUrl(n.globalPortalUrl, 500);
    var hasGlobalPc = safePcPath(n.globalPcPath, 300);
    var hasGlobalFtp = safeMobileFtpUrl(n.globalMobileFtpUrl, 300);
    var hasGlobal = hasGlobalUrl || hasGlobalPc || hasGlobalFtp;
    var eff = safeHttpUrl(n.effectiveUrl, 500);
    var ownPc = safePcPath(n.pcPathOwn, 300);
    var ownFtp = safeMobileFtpUrl(n.mobileFtpUrlOwn, 300);
    var isCustom = !!n.isCustomUrl || !!ownPc || !!ownFtp;
    var effPc = safePcPath(n.pcPath, 300);
    var effFtp = safeMobileFtpUrl(n.mobileFtpUrl, 300);
    var badge = isCustom ? '<span class="pill b" id="myNasBadge">개인 지정</span>'
      : (hasGlobal ? '<span class="pill g" id="myNasBadge">공통 기본값</span>' : '<span class="pill" id="myNasBadge">주소 없음</span>');
    var html = '<div class="card nas-settings-card" id="myNasCard"><div class="card-title"><span>내 NAS 접속 설정</span>' + badge + '</div>';
    if (n.disabledByAdmin) {
      html += '<div class="nas-disabled-note" id="myNasDisabledNote">관리자가 이 계정의 NAS 접근을 꺼 두었어요. 다시 필요하면 관리자에게 허용을 요청하세요.</div>';
      if (n.folderHint || n.userHint) {
        html += '<div class="nas-memo-view" style="margin-top:10px">' +
          (n.folderHint ? '<div class="nas-memo-row"><span class="nas-memo-k">폴더/권한 메모</span><span class="nas-memo-v">' + esc(n.folderHint) + '</span></div>' : '') +
          (n.userHint ? '<div class="nas-memo-row"><span class="nas-memo-k">아이디 메모</span><span class="nas-memo-v">' + esc(n.userHint) + '</span></div>' : '') +
          '</div>';
      }
      html += '</div>';
      return html;
    }
    var effShow = eff || effPc || effFtp;
    html += '<div class="nas-effective"><div class="field-label">지금 연결되는 NAS 주소 <span class="hint">기존 웹 주소 우선 · 하위 호환</span></div>' +
      (effShow ? '<div class="nas-effective-url" id="myNasEffectiveUrl">' + esc(effShow) + '</div>'
        : '<div class="card-sub" id="myNasEffectiveUrl" style="margin:0">아직 NAS 주소가 없어요. 아래에 개인 NAS 주소를 넣거나 관리자에게 공통 주소를 요청하세요.</div>') +
      (n.isCustomUrl && hasGlobalUrl ? '<div class="card-sub" style="margin:6px 0 0">공통 기본값은 <span class="nas-default-url">' + esc(hasGlobalUrl) + '</span> 이에요.</div>' : '') +
      '</div>';
    if (n.folderHint || n.userHint) {
      html += '<div class="nas-memo-view">' +
        (n.folderHint ? '<div class="nas-memo-row"><span class="nas-memo-k">폴더/권한 메모</span><span class="nas-memo-v">' + esc(n.folderHint) + '</span></div>' : '') +
        (n.userHint ? '<div class="nas-memo-row"><span class="nas-memo-k">아이디 메모</span><span class="nas-memo-v">' + esc(n.userHint) + '</span></div>' : '') +
        '</div>';
    }
    html += '<form id="myNasForm" class="form nas-form" autocomplete="off">' +
      '<div class="nas-section nas-section-pc" id="myNasPcSection"><div class="nas-section-title">🖥️ PC (내부 접속망)</div>' +
      '<div><div class="field-label">PC 내부 접속망 주소 <span class="hint">비우면 공통 기본값</span></div>' +
      '<input class="input" id="myNasPcPath" value="' + esc(ownPc) + '" maxlength="300" placeholder="\\\\192.168.0.x 또는 \\\\192.168.0.x\\업무자료" inputmode="url" spellcheck="false" autocomplete="off" aria-label="PC 내부 접속망 주소">' +
      '<p class="card-sub nas-field-hint">같은 교회 내부망 PC에서만 열려요. 예: <b>\\\\192.168.0.x</b> · <b>\\\\192.168.0.x\\업무자료</b> · <b>smb://192.168.0.x/업무자료</b> · <b>http://192.168.0.x</b></p>' +
      '<p class="card-sub nas-field-now">지금 적용되는 PC 경로: <b id="myNasPcEffective">' + esc(effPc || '없음') + '</b></p></div></div>' +
      '<div class="nas-section nas-section-mobile" id="myNasMobileSection"><div class="nas-section-title">📱 휴대폰 (FTP)</div>' +
      '<div><div class="field-label">휴대폰 접속 주소 <span class="hint">비우면 공통 기본값</span></div>' +
      '<input class="input" id="myNasMobileFtpUrl" value="' + esc(ownFtp) + '" maxlength="300" placeholder="http://iseongsan7.ipdisk.co.kr 또는 ftp://iseongsan7.ipdisk.co.kr:21/업무자료" inputmode="url" spellcheck="false" autocomplete="off" aria-label="휴대폰 접속 주소">' +
      '<p class="card-sub nas-field-hint">휴대폰은 웹 주소(ipDISK)나 FTP로 연결해요. 예: <b>http://iseongsan7.ipdisk.co.kr</b> · <b>ftp://iseongsan7.ipdisk.co.kr:21/업무자료</b> · <b>ftps://</b> · <b>sftp://</b></p>' +
      '<p class="card-sub nas-field-now">지금 적용되는 휴대폰 주소: <b id="myNasMobileEffective">' + esc(effFtp || '없음') + '</b></p></div></div>' +
      '<div class="nas-section nas-section-legacy"><div class="field-label">기존 NAS 웹 주소 <span class="hint">하위 호환 · 비우면 공통 기본값</span></div>' +
      '<div class="row nas-url-row"><input class="input" id="myNasUrl" value="' + esc(n.url || '') + '" maxlength="500" placeholder="https://nas.example.com/" inputmode="url" spellcheck="false" autocomplete="off" aria-label="개인 NAS 주소">' +
      '<button type="button" class="btn btn-ghost btn-sm" id="myNasResetUrl" data-action="my-nas-reset-url">기본값으로 되돌리기</button></div></div>' +
      '<div><div class="field-label">폴더/권한 메모 <span class="hint">선택</span></div>' +
      '<input class="input" id="myNasFolderHint" value="' + esc(n.folderHint || '') + '" maxlength="200" placeholder="예: 교육부 사진 폴더" spellcheck="false" autocomplete="off" aria-label="폴더/권한 메모"></div>' +
      '<div><div class="field-label">NAS 아이디 메모 <span class="hint">아이디만 · 비밀번호 저장 안 함</span></div>' +
      '<input class="input" id="myNasUserHint" value="' + esc(n.userHint || '') + '" maxlength="100" placeholder="예: jungg (비밀번호는 넣지 마세요)" spellcheck="false" autocomplete="off" aria-label="NAS 아이디 메모"></div>' +
      '<p class="card-sub nas-pw-note" id="myNasPasswordNote">비밀번호는 보안상 앱에 저장하지 않아요. 브라우저/휴대폰 자동완성을 써 주세요.</p>' +
      '<p class="form-error nas-form-error hidden" id="myNasError" role="alert" aria-live="polite" hidden></p>' +
      '<button type="submit" class="btn btn-yellow btn-block" id="myNasSaveBtn">NAS 설정 저장</button>' +
      '</form></div>';
    return html;
  }

  function saveMyNas() {
    var n = myNasInfo();
    if (n.disabledByAdmin) { toast('관리자가 이 계정의 NAS 접근을 꺼 두었어요. 관리자에게 허용을 요청하세요.'); return; }
    var urlVal = ($('myNasUrl') ? $('myNasUrl').value : '').trim();
    var pcVal = ($('myNasPcPath') ? $('myNasPcPath').value : '').trim();
    var ftpVal = ($('myNasMobileFtpUrl') ? $('myNasMobileFtpUrl').value : '').trim();
    var fhVal = ($('myNasFolderHint') ? $('myNasFolderHint').value : '').trim();
    var uhVal = ($('myNasUserHint') ? $('myNasUserHint').value : '').trim();
    if (urlVal && !safeHttpUrl(urlVal, 500)) {
      var emUrl = 'NAS 주소는 http:// 또는 https:// 로 시작하는 웹 주소만 쓸 수 있습니다.';
      setNasFormError('myNasError', emUrl); toast(emUrl); return;
    }
    var pcNorm = '';
    if (pcVal) {
      pcNorm = safePcPath(pcVal, 300);
      if (!pcNorm) {
        var emPc = 'PC 내부 접속망 주소는 \\\\서버 · \\\\서버\\공유폴더 · smb:// · http:// · https:// 형식만 쓸 수 있습니다. (계정·비밀번호 포함 주소 불가)';
        setNasFormError('myNasError', emPc); toast(emPc); return;
      }
    }
    var ftpNorm = '';
    if (ftpVal) {
      ftpNorm = safeMobileFtpUrl(ftpVal, 300);
      if (!ftpNorm) {
        var emFtp = '휴대폰 접속 주소는 http:// · https:// · ftp:// · ftps:// · sftp:// 또는 서버주소[:포트][/경로] 형식만 쓸 수 있습니다. (계정·비밀번호 포함 주소 불가)';
        setNasFormError('myNasError', emFtp); toast(emFtp); return;
      }
    }
    setNasFormError('myNasError', '');
    var prev = cloneNas(n);
    var optimistic = composeNas({ url: urlVal, pcPath: pcNorm, mobileFtpUrl: ftpNorm, folderHint: fhVal, userHint: uhVal });
    applyMyNasOptimistic(optimistic);   // 낙관적 반영 — 서버 응답을 기다리지 않고 화면 먼저
    api('settings.myNas.update', { nasUrl: urlVal, nasPcPath: pcNorm, nasMobileFtpUrl: ftpNorm, nasFolderHint: fhVal, nasUserHint: uhVal }).then(function (res) {
      var next = (res && res.myNas) ? res.myNas : optimistic;
      state.myNas = next; if (state.me) state.me.myNas = next;
      renderChrome(); if (state.view === 'settings' && !state.overlayMode) renderMain();
      toast('내 NAS 설정을 저장했어요.');
    }).catch(function (e) {
      state.myNas = prev; if (state.me) state.me.myNas = prev;
      renderChrome(); if (state.view === 'settings' && !state.overlayMode) renderMain();
      toast('NAS 설정을 저장하지 못했어요: ' + (e && e.message ? e.message : e), 3600);
    });
  }

  function resetMyNasUrl() {
    var n = myNasInfo();
    if (n.disabledByAdmin) { toast('관리자가 이 계정의 NAS 접근을 꺼 두었어요.'); return; }
    var prev = cloneNas(n);
    var optimistic = composeNas({ url: '' });
    applyMyNasOptimistic(optimistic);
    api('settings.myNas.update', { nasUrl: '' }).then(function (res) {
      var next = (res && res.myNas) ? res.myNas : optimistic;
      state.myNas = next; if (state.me) state.me.myNas = next;
      renderChrome(); if (state.view === 'settings' && !state.overlayMode) renderMain();
      var hasDefault = !!(safeHttpUrl(next.globalPortalUrl, 500) || safePcPath(next.globalPcPath, 300) || safeMobileFtpUrl(next.globalMobileFtpUrl, 300));
      toast(hasDefault ? '공통 기본값으로 되돌렸어요.' : '개인 NAS 주소를 비웠어요.');
    }).catch(function (e) {
      state.myNas = prev; if (state.me) state.me.myNas = prev;
      renderChrome(); if (state.view === 'settings' && !state.overlayMode) renderMain();
      toast('NAS 설정을 되돌리지 못했어요: ' + (e && e.message ? e.message : e), 3600);
    });
  }

  function renderSettingsTab() {
    var me = state.me;
    var notify = me.notify || {};
    var ps = state.pushStatus;
    var html = '<div class="section">';
    html += '<div class="card helper-card"><div class="card-title">바로가기</div>' +
      '<a class="menu-item helper-link-row" id="settingsHelperLink" href="' + esc(adminHelperUrlSafe()) + '" target="_blank" rel="noopener noreferrer">🗓 교회 행정 도우미 <span class="chev">↗</span></a>' +
      (nasEnabledNow() ? '<button type="button" class="menu-item helper-link-row" id="settingsNasLink" data-action="open-nas">🗂 NAS 바로가기 <span class="chev">↗</span></button>' : '') +
      '<button type="button" class="menu-item helper-link-row" id="settingsWorklogLink" data-action="switch-tab" data-view="worklog">📝 업무일지 <span class="chev">›</span></button>' +
      '<p class="card-sub">주보·예배·일정 등 교회 행정은 행정 도우미에서, 첨부파일 보관함은 NAS에서 바로 확인할 수 있어요.</p></div>';
    html += renderMyNasCard();
    html += '<div class="card"><div class="card-title">내 정보</div>' +
      '<div class="row">' + avatarHtml(me.name, me.id, 'lg') + '<div class="grow"><div class="member-name">' + esc(me.name) + '</div><div class="member-role" style="margin-left:0">' + esc(groupLabel(memberGroup(me))) + ' · ' + esc(me.role || '직분 없음') + (me.isAdmin ? ' · 관리자' : '') + (me.flexHours ? ' <span class="pill flex" title="업무 시간과 상관없이 언제든 사용">유동 근무시간</span>' : '') + '</div></div></div>' +
      '<form id="meForm" class="row" style="margin-top:12px; align-items:stretch">' +
      '<input class="input" id="meName" value="' + esc(me.name) + '" placeholder="이름" maxlength="20" aria-label="이름">' +
      '<input class="input" id="meRole" value="' + esc(me.role || '') + '" placeholder="직분" maxlength="20" aria-label="직분">' +
      '<button type="submit" class="btn btn-yellow btn-sm">저장</button></form></div>';

    // v1.8.1: 내 담당 부서·교구(업무일지 표시 이름) — 본인만 바꾼다 · 열람 권한과 무관
    html += '<div class="card" id="myAssignmentCard">' + myAssignmentCardInner() + '</div>';

    html += '<div class="card"><div class="card-title">알림 <span id="pushStatusPill">' + pushStatusText() + '</span></div><div id="pushCardBody">' + renderPushCardBody() + '</div></div>';

    html += renderNotifyFeedbackCard();   // v1.7.2: 알림 소리 · 진동 (기기별 설정)

    html += '<div class="card"><div class="card-title">방해 금지 시간</div><form id="notifyForm">' +
      '<div class="switch-row"><div><div class="switch-label">야간 알림 억제</div><div class="switch-desc">이 시간에는 알림을 보내지 않고 시간이 지난 뒤 모아서 보내요.</div></div>' +
      '<label class="switch"><input type="checkbox" id="quietEnabled"' + (notify.quietEnabled ? ' checked' : '') + '><span class="slider"></span></label></div>' +
      '<div class="time-range" style="margin-top:10px"><input type="time" class="input" id="quietStart" value="' + esc(notify.quietStart || '22:00') + '" aria-label="시작 시각"><span>~</span><input type="time" class="input" id="quietEnd" value="' + esc(notify.quietEnd || '07:00') + '" aria-label="종료 시각"></div>' +
      '<div class="switch-row" style="margin-top:12px"><div><div class="switch-label">예배 시간 알림 억제</div><div class="switch-desc">주일 낮·저녁, 수요, 금요 예배 시간대에는 알림을 멈춰요.</div></div>' +
      '<label class="switch"><input type="checkbox" id="skipWorship"' + (notify.skipWorship ? ' checked' : '') + '><span class="slider"></span></label></div>' +
      '<button type="submit" class="btn btn-yellow btn-block" style="margin-top:12px">알림 설정 저장</button></form></div>';

    html += '<div class="card"><div class="card-title">앱 설치</div>';
    if (isStandalone()) {
      html += '<p class="card-sub">이미 홈 화면에 추가된 앱으로 사용 중입니다. 📱</p>';
    } else if (state.installPrompt) {
      html += '<p class="card-sub">홈 화면에 추가하면 카톡처럼 아이콘을 눌러 바로 열고, 알림도 더 확실하게 받을 수 있어요.</p><button type="button" class="btn btn-yellow btn-sm" style="margin-top:10px" data-action="install-app">홈 화면에 추가</button>';
    } else {
      html += '<p class="card-sub"><b>안드로이드(Chrome)</b>: 오른쪽 위 ⋮ 메뉴 → <b>홈 화면에 추가</b><br><b>아이폰(Safari)</b>: 아래 공유 버튼 → <b>홈 화면에 추가</b><br>홈 화면에 추가한 뒤 앱을 열어 알림을 켜 주세요.</p>';
    }
    html += '</div>';

    if (me.isAdmin) {
      html += '<div class="card"><div class="card-title">관리자</div><div class="menu-list">' +
        '<button type="button" class="menu-item" data-action="admin-open" data-admin="members">👥 교역자·직원 관리 · 초대 링크 <span class="chev">›</span></button>' +
        '<button type="button" class="menu-item" id="adminScopesBtn" data-action="wl-scopes-open">📋 일지 담당 부서·교구 설정 <span class="chev">›</span></button>' +
        '<button type="button" class="menu-item" data-action="admin-open" data-admin="nas">📁 멤버별 NAS 권한·기본값 관리 <span class="chev">›</span></button>' +
        '<button type="button" class="menu-item" data-action="admin-open" data-admin="worship">⏰ 예배 시간 알림 억제 구간 <span class="chev">›</span></button>' +
        '<button type="button" class="menu-item" data-action="admin-open" data-admin="system">🗂 자료 폴더 · 시스템 정보 <span class="chev">›</span></button>' +
        '</div></div>';
    }
    html += '<div class="section" style="padding:12px 0 0"><button type="button" class="btn btn-ghost btn-block" data-action="logout">로그아웃</button></div>';
    html += '<p class="card-sub" style="text-align:center; padding:14px 0 24px">' + esc(state.settings.appName || '') + ' · 앱 v' + esc(APP_VERSION) + ' · 서버 v' + esc(state.version || '') + '</p>';
    html += '</div>';
    return html;
  }

  function isStandalone() {
    try { return window.matchMedia('(display-mode: standalone)').matches || window.navigator.standalone === true; } catch (e) { return false; }
  }

  /* =====================================================================
   * 6-B. v1.6.0 채팅방(group → roomId) · 업무로 배정(task.assign)
   *  · 채팅방 탭 = 목록(state.activeRoomId=null) ↔ 방 안(state.activeRoomId=roomId)
   *  · 'group' = 전체 채팅방(기존 단체창 호환), r… = 단체방, dm:… = 1:1방
   * ===================================================================== */
  function roomById(id) {
    var list = state.rooms || [];
    for (var i = 0; i < list.length; i++) if (String(list[i].id) === String(id)) return list[i];
    return null;
  }
  function isRoomIdValue(id) {
    var s = String(id || '');
    if (!s || s === GROUP_ID) return true;
    if (s.indexOf('dm:') === 0) return true;
    return !!roomById(s) || /^r[0-9a-f]{6,}$/i.test(s);
  }
  function roomTypeLabel(type) { return type === 'all' ? '전체' : (type === 'direct' ? '1:1' : '단체'); }
  /* 방 목록 항목을 바꿔 쓴다(새 방 추가 또는 기존 방 갱신). 전체 채팅방은 항상 존재한다. */
  function upsertRoom(room) {
    if (!room || !room.id) return;
    room.id = String(room.id);
    state.rooms = state.rooms || [];
    for (var i = 0; i < state.rooms.length; i++) {
      if (String(state.rooms[i].id) === room.id) {
        // 로컬의 최신 unread/last 가 서버 응답에 다 있으면 그대로, 없으면 기존 값 유지
        state.rooms[i] = room;
        return;
      }
    }
    state.rooms.push(room);
  }
  function touchRoomSummary(roomId, patch) {
    if (!roomId) return;
    var r = roomById(roomId);
    if (!r) return;
    for (var k in patch) if (Object.prototype.hasOwnProperty.call(patch, k)) {
      if (k === 'bumpUnread') { if (patch[k]) r.unreadCount = Number(r.unreadCount || 0) + 1; continue; }
      r[k] = patch[k];
    }
  }
  function sortRoomsForView(list) {
    var all = null, others = [];
    (list || []).forEach(function (r) {
      if (String(r.id) === GROUP_ID || r.type === 'all') all = r; else others.push(r);
    });
    others.sort(function (a, b) {
      var c = String((b && b.lastAt) || '').localeCompare(String((a && a.lastAt) || ''));
      if (c) return c;
      return String((b && b.createdAt) || '').localeCompare(String((a && a.createdAt) || ''));
    });
    return (all ? [all] : []).concat(others);
  }

  /* 채팅방 목록 불러오기 — rooms.list (읽기 전용). 캐시를 먼저 그리고 서버 응답으로 교체 */
  function loadRooms(opts) {
    opts = opts || {};
    if (!state.loggedIn) return Promise.resolve();
    if (state.roomsLoading) return state.roomsLoadPromise || Promise.resolve();   // v1.7.9: 이미 불러오는 중이면 같은 약속을 돌려준다
    if (!state.roomsLoaded) {
      var cachedRooms = readRoomsCache(state.token);
      if (cachedRooms && cachedRooms.length) {
        state.rooms = sortRoomsForView(cachedRooms);
        state.roomsLoaded = true;
        if (state.view === 'group' && !state.activeRoomId) { renderChrome(); renderMain(); }
      }
    }
    state.roomsLoading = true;
    var p = api('rooms.list', {}).then(function (data) {
      state.roomsLoading = false;
      state.roomsLoaded = true;
      state.rooms = sortRoomsForView((data && data.rooms) || []);
      syncNoticesFromRooms();
      var wasBlockedRooms = isWorkHoursBlocked();
      if (data && data.outsideWorkHours !== undefined) {
        state.outsideWorkHours = !!data.outsideWorkHours;
        state.workHoursLabel = data.workHoursLabel || state.workHoursLabel;
        state.nextOpenAt = data.nextOpenAt || '';
      }
      if (data && data.me) {
        if (state.me && data.me.isLeader !== undefined) state.me.isLeader = data.me.isLeader;
        if (state.me && data.me.canCreateRoom !== undefined) state.me.canCreate = data.me.canCreateRoom;
      }
      if (data && data.dataVersion) state.dataVersion = String(data.dataVersion);
      writeRoomsCache();
      if (wasBlockedRooms !== isWorkHoursBlocked()) { renderChrome(); renderMain(); state.dataVersion = ''; syncNow({ silent: true, badge: false }); return; }
      if (state.view === 'group' && !state.activeRoomId && !state.overlayMode) { renderChrome(); renderMain(); }
      else updateTabBarOnly();
    }).catch(function (e) {
      state.roomsLoading = false;
      if (e && e.code === 'OUTSIDE_WORK_HOURS' && e.info) {
        state.outsideWorkHours = true; state.workHoursLabel = e.info.workHoursLabel || state.workHoursLabel; state.nextOpenAt = e.info.nextOpenAt || '';
        state.rooms = []; state.roomsLoaded = false; state.tasks = []; state.notifications = []; state.unreadNotif = 0;
        renderChrome(); renderMain();
        return;
      }
      if (e && e.code === 'AUTH') { handleAuthError(e); return; }
      if (!opts.silent) toast('채팅방 목록을 불러오지 못했습니다: ' + (e && e.message ? e.message : e));
    }).then(function () {
      state.roomsLoading = false;
      if (state.roomsLoadPromise === p) state.roomsLoadPromise = null;
    });
    state.roomsLoadPromise = p;
    return p;
  }

  /* 채팅방 목록 폴링 — rooms.list (읽기 전용)
   * v1.7.9: 채팅방 목록을 보고 있을 때만 폴링 · 진행 중이면 새 요청 없이 같은 약속을 돌려준다 */
  function pollRooms() {
    if (!state.loggedIn) return Promise.resolve();
    if (state.view !== 'group' || state.overlayMode || state.activeRoomId) return Promise.resolve();
    if (state.roomsPollPromise) return state.roomsPollPromise;
    if (!state.roomsLoaded) return loadRooms({ silent: true });
    state.syncingRooms = true;
    var p = api('rooms.list', {}, { timeoutMs: 30000 }).then(function (data) {
      state.lastSyncAt = Date.now();
      if (!data) return;
      var prev = state.rooms || [];
      var next = sortRoomsForView(data.rooms || []);
      var wasBlockedPoll = isWorkHoursBlocked();
      state.rooms = next;
      syncNoticesFromRooms();
      if (data.outsideWorkHours !== undefined) {
        state.outsideWorkHours = !!data.outsideWorkHours;
        state.workHoursLabel = data.workHoursLabel || state.workHoursLabel;
        state.nextOpenAt = data.nextOpenAt || '';
      }
      if (data.dataVersion) state.dataVersion = String(data.dataVersion);
      writeRoomsCache();
      if (wasBlockedPoll !== isWorkHoursBlocked()) { renderChrome(); renderMain(); state.dataVersion = ''; syncNow({ silent: true, badge: false }); return; }
      if (state.view === 'group' && !state.activeRoomId && !state.overlayMode) {
        // 목록이 바뀌었을 때만 다시 그린다(4초마다 스크롤·포커스 튐 방지)
        if (JSON.stringify(prev.map(function (r) { return [r.id, r.unreadCount, r.lastAt, r.lastMessage && r.lastMessage.seq, r.name, r.memberCount]; })) !==
            JSON.stringify(next.map(function (r) { return [r.id, r.unreadCount, r.lastAt, r.lastMessage && r.lastMessage.seq, r.name, r.memberCount]; }))) {
          renderMain();
        }
        updateTabBarOnly();
      } else updateTabBarOnly();
    }).catch(function (e) {
      if (e && e.code === 'OUTSIDE_WORK_HOURS' && e.info) {
        state.outsideWorkHours = true; state.workHoursLabel = e.info.workHoursLabel || state.workHoursLabel; state.nextOpenAt = e.info.nextOpenAt || '';
        state.rooms = []; state.roomsLoaded = false; state.tasks = []; state.notifications = []; state.unreadNotif = 0;
        renderChrome(); renderMain();
      } else if (e && e.code === 'AUTH') { handleAuthError(e); }
    }).then(function () {
      state.syncingRooms = false;
      if (state.roomsPollPromise === p) state.roomsPollPromise = null;
    });
    state.roomsPollPromise = p;
    return p;
  }

  function roomPreviewText(r) {
    var lm = r && r.lastMessage;
    if (!lm) return '아직 메시지가 없어요';
    var sender = lm.kind === 'system' ? '' : (lm.senderName ? lm.senderName + ': ' : '');
    return sender + (lm.preview || '');
  }

  /* 채팅방 목록 화면(카톡 스타일) — 전체 채팅방 맨 위 + 나머지 최근순 */
  function renderRoomsListView() {
    var list = sortRoomsForView(state.rooms || []);
    var html = '<div class="rooms-view">' +
      '<div class="rooms-head">' +
        '<div class="rooms-head-title">채팅방 <span class="rooms-count">' + list.length + '</span></div>' +
        (isLeaderUser() ? '<button type="button" class="btn btn-yellow btn-sm rooms-add-btn" data-action="open-room-create">＋ 채팅방</button>' : '') +
      '</div>';
    if (!list.length) {
      html += '<div class="empty"><span class="big">💬</span>' + (state.roomsLoading || !state.roomsLoaded ? '채팅방을 불러오는 중…' : '아직 들어간 채팅방이 없습니다.<br>' + (isLeaderUser() ? '「＋ 채팅방」으로 새 채팅방을 만들어 보세요.' : '교역자가 초대하면 여기에 보입니다.')) + '</div>';
    } else {
      html += '<div id="roomsList" class="rooms-list">';
      list.forEach(function (r) {
        var type = r.type || 'group';
        var unread = Number(r.unreadCount || 0);
        var preview = roomPreviewText(r);
        html += '<button type="button" class="room-item" data-action="enter-room" data-room-id="' + esc(r.id) + '" data-room-type="' + esc(type) + '">' +
          '<span class="room-avatar room-av-' + esc(type) + '" aria-hidden="true">' + esc(roomTypeLabel(type)) + '</span>' +
          '<span class="room-body">' +
            '<span class="room-line1"><span class="room-name">' + esc(r.name || '채팅방') + '</span>' +
              '<span class="room-meta"><span class="room-count">' + Number(r.memberCount || 0) + '명</span> <span class="room-time">' + esc(r.lastAt ? fmtTime(r.lastAt) : '') + '</span></span></span>' +
            '<span class="room-line2"><span class="room-preview">' + esc(preview) + '</span>' +
              (unread > 0 ? '<span class="room-unread" data-unread="' + esc(r.id) + '">' + (unread > 99 ? '99+' : unread) + '</span>' : '') +
            '</span>' +
          '</span></button>';
      });
      html += '</div>';
    }
    html += '</div>';
    return html;
  }

  /* 방에 들어가기 — 목록 항목의 요약을 먼저 보여 주고 group.get(roomId) 으로 채운다 */
  function enterRoom(roomId) {
    roomId = String(roomId || GROUP_ID);
    stopRoomPolling();
    if (state.groupReadTimer) { clearTimeout(state.groupReadTimer); state.groupReadTimer = null; }
    state.overlayMode = null; state.openTaskId = null; state.taskDetail = null; closeSheet(); renderOverlay();
    state.view = 'group';
    state.activeRoomId = roomId;
    state.group = freshGroupState(roomId);
    hydrateNoticeState(roomId);
    state.group.activeNotice = currentActiveNotice(roomId);
    var r = roomById(roomId);
    if (r) {
      state.group.channel = { id: roomId, title: r.name || '채팅방', type: r.type || '', lastSeq: Number(r.lastSeq || 0), readSeq: Number(r.readSeq || 0), memberCount: Number(r.memberCount || 0), members: r.members || [], canManage: !!r.canManage, archived: !!r.archived, activeNotice: r.activeNotice || null };
      state.group.lastSeq = Number(r.lastSeq || 0);
    }
    renderChrome(); renderMain();
    loadGroup();
  }
  function leaveRoom() {
    if (state.groupReadTimer) { clearTimeout(state.groupReadTimer); state.groupReadTimer = null; }
    stopRoomPolling();
    state.activeRoomId = null;
    state.group = freshGroupState(null);
    state.assign = null; state.assignBusy = false;
    renderChrome(); renderMain();
    loadRooms({ silent: true });
  }

  /* ---------- 새 채팅방 만들기 바텀 시트 ---------- */
  function openRoomCreate() {
    if (!isLeaderUser()) { toast('채팅방은 교역자 이상만 만들 수 있어요.'); return; }
    state.roomCreate = { mode: 'group', name: '', memberIds: [] };
    openSheet('room-create');
  }
  function closeRoomCreate() { state.roomCreate = null; closeSheet(); }
  function presetMemberIds(kind) {
    var meId = state.me ? String(state.me.id) : '';
    return activeMembers().filter(function (m) {
      if (String(m.id) === meId) return false;
      if (kind === 'associate') return memberGroup(m) === 'pastor' && !m.isAdmin;
      if (kind === 'office') return memberGroup(m) === 'office';
      if (kind === 'facility') return memberGroup(m) === 'facility';
      return false;
    }).map(function (m) { return String(m.id); });
  }
  function roomMemberPicksHtml(rc, excludeSelf) {
    var meId = state.me ? String(state.me.id) : '';
    var members = activeMembers().filter(function (m) { return !excludeSelf || String(m.id) !== meId; });
    var picks = '';
    MEMBER_GROUPS.forEach(function (g) {
      var list = members.filter(function (m) { return memberGroup(m) === g; });
      if (!list.length) return;
      var chips = list.map(function (m) {
        var on = rc.memberIds.indexOf(String(m.id)) >= 0;
        return '<button type="button" class="pick-chip room-member-chip' + (on ? ' on' : '') + '" data-action="room-toggle-member" data-id="' + esc(m.id) + '" aria-pressed="' + (on ? 'true' : 'false') + '">' +
          avatarHtml(m.name, m.id) + esc(m.name) + (m.role ? ' <small>' + esc(m.role) + '</small>' : '') + (on ? ' <span class="pick-check">✓</span>' : '') + '</button>';
      }).join('');
      picks += '<div class="group-block" data-group="' + g + '"><div class="group-head"><span class="group-title">' + esc(GROUP_LABELS[g]) + ' <span class="group-count">' + list.length + '명</span></span></div><div class="pick-grid">' + chips + '</div></div>';
    });
    if (!picks) picks = '<p class="card-sub">초대할 수 있는 교역자·직원이 없습니다.</p>';
    return picks;
  }
  function renderRoomCreateSheet(sheet) {
    var rc = state.roomCreate;
    if (!rc) return;
    var html = '<div class="sheet-grip"></div>' +
      '<div class="sheet-title">새 채팅방 <button type="button" class="btn btn-ghost btn-sm" data-action="close-room-create">닫기</button></div>' +
      '<div class="room-mode-tabs" role="tablist">' +
        '<button type="button" class="room-mode-tab' + (rc.mode === 'group' ? ' on' : '') + '" data-action="room-create-mode" data-mode="group">단체 채팅방</button>' +
        '<button type="button" class="room-mode-tab' + (rc.mode === 'direct' ? ' on' : '') + '" data-action="room-create-mode" data-mode="direct">1:1 개인방</button>' +
      '</div>';
    if (rc.mode === 'group') {
      var presets = [
        { key: 'associate', label: '부교역자' },
        { key: 'office', label: '사무직원' },
        { key: 'facility', label: '관리직원' }
      ];
      html += '<div class="form room-create-form">' +
        '<div><div class="field-label">채팅방 이름 <span class="hint">' + String(rc.name || '').length + '/40</span></div>' +
        '<input class="input" id="roomName" maxlength="40" placeholder="예: 관리권사 방" value="' + esc(rc.name || '') + '" aria-label="채팅방 이름"></div>' +
        '<div><div class="field-label">빠른 선택 <span class="hint">역할별로 한 번에 고르기</span></div><div class="room-presets">' +
        presets.map(function (p) {
          var ids = presetMemberIds(p.key);
          var on = ids.length > 0 && ids.every(function (id) { return rc.memberIds.indexOf(id) >= 0; });
          return '<button type="button" class="preset-chip' + (on ? ' on' : '') + '" data-action="room-preset" data-preset="' + p.key + '">' + esc(p.label) + ' <span class="preset-count">' + ids.length + '</span></button>';
        }).join('') + '</div></div>' +
        '<div><div class="field-label">멤버 <span class="hint">' + rc.memberIds.length + '명 선택' + (state.me ? ' · 나(' + esc(state.me.name) + ')는 자동 포함' : '') + '</span></div>' +
        '<div id="roomMembers" class="target-picks">' + roomMemberPicksHtml(rc, true) + '</div></div>' +
        '<button type="button" class="btn btn-yellow btn-block" id="roomCreateSubmit" data-action="submit-room-create">채팅방 만들기</button>' +
        '<p class="card-sub">만든 방은 초대된 멤버에게만 보이고, 초대되지 않은 사람은 목록·메시지·파일 어디에도 접근할 수 없어요.</p>' +
        '</div>';
    } else {
      var meId = state.me ? String(state.me.id) : '';
      var others = activeMembers().filter(function (m) { return String(m.id) !== meId; });
      html += '<div class="form room-create-form">' +
        '<p class="card-sub" style="margin:0">1:1로 대화할 사람을 누르면 바로 개인방이 열려요. 이미 있는 방은 같은 방으로 들어가요.</p>' +
        '<div id="roomDirectList" class="direct-list">' +
        (others.length ? others.map(function (m) {
          var label = GROUP_LABELS[memberGroup(m)] || '';
          return '<button type="button" class="direct-item" data-action="room-create-direct" data-id="' + esc(m.id) + '">' +
            avatarHtml(m.name, m.id) + '<span class="grow"><span class="direct-name">' + esc(m.name) + '</span>' + (m.role ? ' <small>' + esc(m.role) + '</small>' : '') +
            ' <span class="pill gpill gp-' + esc(memberGroup(m)) + '">' + esc(label) + '</span></span><span class="chev">›</span></button>';
        }).join('') : '<p class="card-sub">대화할 교역자·직원이 없습니다.</p>') +
        '</div></div>';
    }
    sheet.innerHTML = html;
  }
  function submitRoomCreate() {
    var rc = state.roomCreate;
    if (!rc) return;
    if ($('roomName')) rc.name = $('roomName').value;
    var name = String(rc.name || '').trim();
    if (!name) { toast('채팅방 이름을 입력하세요.'); return; }
    if (!rc.memberIds.length) { toast('채팅방에 넣을 멤버를 한 명 이상 선택하세요.'); return; }
    var btn = $('roomCreateSubmit'); if (btn) { btn.disabled = true; btn.textContent = '만드는 중…'; }
    api('room.create', { type: 'group', name: name, memberIds: rc.memberIds.slice() }, { timeoutMs: 60000 }).then(function (res) {
      state.roomCreate = null; closeSheet();
      if (res && res.room) upsertRoom(res.room);
      state.rooms = sortRoomsForView(state.rooms);
      writeRoomsCache();
      toast('「' + (res && res.room ? res.room.name : name) + '」 채팅방을 만들었어요.');
      if (res && res.room) enterRoom(res.room.id);
    }).catch(function (e) {
      if (btn) { btn.disabled = false; btn.textContent = '채팅방 만들기'; }
      toast('채팅방을 만들지 못했습니다: ' + (e && e.message ? e.message : e), 3600);
    });
  }
  function createDirectRoom(memberId) {
    if (!memberId) return;
    api('room.create', { type: 'direct', memberId: memberId }, { timeoutMs: 60000 }).then(function (res) {
      state.roomCreate = null; closeSheet();
      if (res && res.room) upsertRoom(res.room);
      state.rooms = sortRoomsForView(state.rooms);
      writeRoomsCache();
      var m = memberById(memberId);
      toast((res && res.existing ? '기존 1:1 채팅방을 열었어요' : (m ? m.name + ' 님과의 1:1 채팅방을 만들었어요' : '1:1 채팅방을 열었어요')));
      if (res && res.room) enterRoom(res.room.id);
    }).catch(function (e) { toast('1:1 채팅방을 열지 못했습니다: ' + (e && e.message ? e.message : e), 3600); });
  }

  /* ---------- 채팅방 설정(이름·멤버·보관) 바텀 시트 ---------- */
  function openRoomEdit() {
    var ch = state.group && state.group.channel;
    if (!ch || !ch.canManage || ch.type === 'all') { toast('이 채팅방은 설정을 바꿀 수 없어요.'); return; }
    state.roomEdit = {
      roomId: ch.id, name: ch.title || '', type: ch.type || 'group', archived: !!ch.archived,
      memberIds: (ch.members || []).map(function (m) { return String(m.id); }).filter(function (id) { return state.me && id !== String(state.me.id); })
    };
    openSheet('room-edit');
  }
  function renderRoomEditSheet(sheet) {
    var re = state.roomEdit;
    if (!re) return;
    var html = '<div class="sheet-grip"></div>' +
      '<div class="sheet-title">채팅방 설정 <button type="button" class="btn btn-ghost btn-sm" data-action="close-sheet">닫기</button></div>';
    if (re.type === 'group') {
      html += '<div class="form room-create-form">' +
        '<div><div class="field-label">채팅방 이름</div><input class="input" id="roomEditName" maxlength="40" value="' + esc(re.name || '') + '" aria-label="채팅방 이름"></div>' +
        '<div><div class="field-label">멤버 <span class="hint">' + (re.memberIds.length + (state.me ? 1 : 0)) + '명</span></div><div id="roomEditMembers" class="target-picks">' + roomMemberPicksHtml(re, true) + '</div></div>' +
        '<button type="button" class="btn btn-yellow btn-block" id="roomEditSubmit" data-action="submit-room-edit">저장하기</button>' +
        '<button type="button" class="btn btn-ghost btn-block" data-action="room-archive-toggle" data-archived="' + (re.archived ? '0' : '1') + '">' + (re.archived ? '보관 해제하기' : '채팅방 보관하기') + '</button>' +
        '<p class="card-sub">보관한 채팅방은 목록에서 숨겨지고, 메시지는 그대로 남습니다.</p></div>';
    } else {
      html += '<div class="form room-create-form">' +
        '<p class="card-sub" style="margin:0">1:1 채팅방은 상대 이름·멤버를 바꿀 수 없어요.</p>' +
        '<button type="button" class="btn btn-ghost btn-block" data-action="room-archive-toggle" data-archived="' + (re.archived ? '0' : '1') + '">' + (re.archived ? '보관 해제하기' : '채팅방 보관하기') + '</button></div>';
    }
    sheet.innerHTML = html;
  }
  function submitRoomEdit() {
    var re = state.roomEdit;
    if (!re) return;
    var payload = { roomId: re.roomId };
    if (re.type === 'group') {
      if ($('roomEditName')) re.name = $('roomEditName').value;
      var nm = String(re.name || '').trim();
      if (!nm) { toast('채팅방 이름을 입력하세요.'); return; }
      var ids = re.memberIds.filter(function (id) { return state.me && String(id) !== String(state.me.id); });
      if (!ids.length) { toast('멤버를 한 명 이상 선택하세요.'); return; }
      payload.name = nm;
      payload.memberIds = ids.concat([String(state.me.id)]);
    }
    api('room.update', payload, { timeoutMs: 60000 }).then(function (res) {
      if (res && res.room) {
        upsertRoom(res.room);
        if (state.activeRoomId === res.room.id) {
          state.group.channel.title = res.room.name;
          state.group.channel.members = res.room.members || state.group.channel.members;
          state.group.channel.memberCount = res.room.memberCount;
        }
      }
      state.roomEdit = null; closeSheet();
      writeRoomsCache();
      renderChrome(); renderMain();
      toast('채팅방을 저장했어요.');
    }).catch(function (e) { toast('채팅방을 저장하지 못했습니다: ' + (e && e.message ? e.message : e), 3600); });
  }
  function toggleRoomArchive(archived) {
    var re = state.roomEdit;
    var roomId = re ? re.roomId : state.activeRoomId;
    if (!roomId) return;
    api('room.update', { roomId: roomId, archived: !!archived }, { timeoutMs: 60000 }).then(function (res) {
      state.roomEdit = null; closeSheet();
      if (archived) {
        state.rooms = (state.rooms || []).filter(function (r) { return String(r.id) !== String(roomId); });
        writeRoomsCache();
        toast('채팅방을 보관했어요.');
        leaveRoom();
      } else {
        if (res && res.room) { upsertRoom(res.room); state.rooms = sortRoomsForView(state.rooms); }
        writeRoomsCache();
        renderChrome(); renderMain();
        toast('보관을 해제했어요.');
      }
    }).catch(function (e) { toast('보관 상태를 바꾸지 못했습니다: ' + (e && e.message ? e.message : e), 3600); });
  }

  function loadGroup(opts) {
    opts = opts || {};
    var g = state.group;
    var roomId = g.roomId || state.activeRoomId || GROUP_ID;
    if (g.loading) return Promise.resolve();
    g.loading = true;
    var payload = { limit: 60, roomId: roomId };
    if (opts.aroundMessageId) { payload.aroundMessageId = opts.aroundMessageId; payload.markRead = false; }
    // 캐시 최우선: 저장된 최근 메시지를 먼저 그리고 서버 응답으로 교체한다
    if (!g.loaded) {
      var cached = readGroupCache(state.token, roomId);
      if (cached && cached.messages && cached.messages.length) {
        g.channel = cached.channel || g.channel;
        g.messages = cached.messages;
        g.lastSeq = Number(cached.lastSeq || 0);
        g.readSeq = Number(cached.readSeq || 0);
        g.badges = cached.badges || {};
        g.loaded = true;
        g.cachedView = true;
        if (g.channel && g.channel.activeNotice !== undefined) g.activeNotice = g.channel.activeNotice || null;
        if (state.view === 'group' && state.activeRoomId === roomId) { renderChrome(); renderMain(); }
      }
    }
    return api('group.get', payload).then(function (data) {
      g.loading = false;
      if (state.activeRoomId !== roomId || state.group !== g) return;
      g.loaded = true;
      applyGroupGetData(data, !!opts.aroundMessageId);
      writeGroupCache();
      writeRoomsCache();
      if (state.view === 'group' && state.activeRoomId === roomId) { renderChrome(); renderMain(); }
      else updateTabBarOnly();
      if (opts.aroundMessageId) {
        scrollGroupToMessage(opts.aroundMessageId);
      } else {
        scrollGroupToBottom(true);
        if (!document.hidden) scheduleGroupRead(0);
      }
    }).catch(function (e) {
      g.loading = false;
      if (state.activeRoomId !== roomId || state.group !== g) return;
      if (e && e.code === 'OUTSIDE_WORK_HOURS' && e.info) {
        state.outsideWorkHours = true; state.workHoursLabel = e.info.workHoursLabel || state.workHoursLabel; state.nextOpenAt = e.info.nextOpenAt || '';
        state.rooms = []; state.roomsLoaded = false; state.activeRoomId = null;
        renderChrome(); renderMain();
        toast('지금은 업무 시간이 아닙니다.');
        return;
      }
      if (e && e.code === 'AUTH') { handleAuthError(e); return; }
      if (e && e.code === 'FORBIDDEN') { toast('이 채팅방에 접근할 수 없어요.'); leaveRoom(); return; }
      toast('채팅방을 불러오지 못했습니다: ' + (e && e.message ? e.message : e));
    });
  }

  function applyGroupGetData(data, around) {
    var g = state.group;
    var rid = g.roomId || state.activeRoomId || GROUP_ID;
    var ch = (data && data.channel) || {};
    var noticeIn = (ch.activeNotice !== undefined) ? (ch.activeNotice || null) : (data.activeNotice !== undefined ? (data.activeNotice || null) : undefined);
    if (noticeIn !== undefined) { g.activeNotice = noticeIn; applyActiveNotice(rid, noticeIn, true); }
    g.channel = {
      id: ch.id || rid, title: ch.title || '채팅방', type: ch.type || '',
      lastSeq: Number(ch.lastSeq || 0), readSeq: Number(ch.readSeq || 0), memberCount: Number(ch.memberCount || 0),
      members: ch.members || [], canManage: !!ch.canManage, archived: !!ch.archived,
      activeNotice: noticeIn !== undefined ? noticeIn : (g.activeNotice || null)
    };
    g.lastSeq = Number(ch.lastSeq || 0);
    if (around) g.readSeq = Math.max(Number(g.readSeq || 0), Number(ch.readSeq || 0));
    else g.readSeq = Number(ch.readSeq || 0);
    g.messages = (data.messages || []).map(function (m) { m.assignments = mergeOptimisticAssignments(rid, m.id, m.assignments || []); return m; });
    g.badges = {};
    g.messages.forEach(function (m) { g.badges[String(m.id)] = m.assignments || []; });
    if (data.dataVersion) { state.dataVersion = String(data.dataVersion); g.pollVersion = String(data.dataVersion); }
    if (data.me && state.me) {
      if (data.me.isLeader !== undefined) state.me.isLeader = data.me.isLeader;
      if (data.me.canCreate !== undefined) state.me.canCreate = data.me.canCreate;
      if (data.me.flexHours !== undefined) state.me.flexHours = data.me.flexHours;
    }
    // 방 목록 요약 갱신(방이 목록에 없으면 최소 항목을 만들어 넣는다 — 알림 딥링크로 바로 들어온 경우)
    var lastMsg = g.messages.length ? g.messages[g.messages.length - 1] : null;
    var patch = {
      name: g.channel.title, type: g.channel.type, members: g.channel.members, memberIds: (g.channel.members || []).map(function (m) { return String(m.id); }),
      memberCount: g.channel.memberCount, lastSeq: g.channel.lastSeq, readSeq: g.channel.readSeq,
      canManage: g.channel.canManage, archived: g.channel.archived,
      activeNotice: g.channel.activeNotice !== undefined ? g.channel.activeNotice : (roomById(rid) ? roomById(rid).activeNotice || null : null),
      lastAt: lastMsg ? (lastMsg.createdAt || '') : (roomById(rid) ? roomById(rid).lastAt || '' : ''),
      lastMessage: lastMsg ? { seq: Number(lastMsg.seq), senderId: lastMsg.senderId, senderName: lastMsg.senderName || '', kind: lastMsg.kind, preview: String(lastMsg.body || '').replace(/\s+/g, ' ').trim().slice(0, 90), createdAt: lastMsg.createdAt, hasAttachments: !!(lastMsg.attachments && lastMsg.attachments.length) } : (roomById(rid) ? roomById(rid).lastMessage || null : null)
    };
    if (!around) patch.unreadCount = 0;
    if (roomById(rid)) touchRoomSummary(rid, patch);
    else {
      var fresh = { id: rid, name: g.channel.title, type: g.channel.type, archived: !!g.channel.archived, createdBy: '', createdAt: '', members: g.channel.members, memberIds: patch.memberIds, memberCount: g.channel.memberCount, lastSeq: g.channel.lastSeq, readSeq: g.channel.readSeq, unreadCount: 0, lastAt: patch.lastAt, lastMessage: patch.lastMessage, canManage: g.channel.canManage };
      upsertRoom(fresh); state.rooms = sortRoomsForView(state.rooms);
    }
    if (rid === GROUP_ID && g.summary) {
      g.summary.title = g.channel.title; g.summary.lastSeq = Math.max(Number(g.summary.lastSeq || 0), g.lastSeq);
      if (!around) { g.summary.readSeq = g.readSeq; g.summary.unreadCount = 0; }
    }
    g.cachedView = false;
    attachOutboxToGroup();
  }

  function attachOutboxToGroup() {
    var g = state.group;
    var rid = g.roomId || GROUP_ID;
    (state.outbox || []).forEach(function (o) {
      if (!o || o.ctx !== 'group') return;
      if (String(o.roomId || GROUP_ID) !== String(rid)) return;
      for (var i = 0; i < g.messages.length; i++) if (g.messages[i].clientMsgId === o.clientMsgId) return;
      g.messages.push({ id: 'tmp-' + o.clientMsgId, seq: (g.lastSeq || 0), senderId: state.me.id, senderName: state.me.name, kind: 'comment', body: o.body, createdAt: o.createdAt, clientMsgId: o.clientMsgId, attachments: [], assignments: [], failed: true });
    });
  }

  function attachOutboxToTask(detail) {
    if (!detail || !detail.task) return;
    var tid = String(detail.task.id);
    (state.outbox || []).forEach(function (o) {
      if (!o || o.ctx !== 'task' || String(o.taskId) !== tid) return;
      for (var i = 0; i < detail.messages.length; i++) if (detail.messages[i].clientMsgId === o.clientMsgId) return;
      detail.messages.push({ id: 'tmp-' + o.clientMsgId, seq: Number(detail.task.lastSeq || 0), senderId: state.me.id, senderName: state.me.name, kind: 'comment', body: o.body, createdAt: o.createdAt, clientMsgId: o.clientMsgId, attachments: [], failed: true });
    });
  }

  function mergeGroupMessages(list) {
    var g = state.group;
    var rid = g.roomId || state.activeRoomId || GROUP_ID;
    var added = 0;
    var byId = {}, byClient = {};
    g.messages.forEach(function (m) { byId[String(m.id)] = m; if (m.clientMsgId) byClient[m.clientMsgId] = m; });
    (list || []).forEach(function (m) {
      if (m.clientMsgId && byClient[m.clientMsgId]) {
        var tmp = byClient[m.clientMsgId];
        tmp.id = m.id; tmp.seq = Number(m.seq); tmp.createdAt = m.createdAt || tmp.createdAt;
        tmp.senderName = m.senderName || tmp.senderName; tmp.body = m.body !== undefined ? m.body : tmp.body;
        tmp.pending = false; tmp.failed = false;
        tmp.attachments = mergeServerAttachments(m.attachments, tmp.attachments);
        tmp.assignments = mergeOptimisticAssignments(rid, tmp.id, m.assignments || tmp.assignments || []);
        byId[String(m.id)] = tmp;
        added++;
        return;
      }
      if (byId[String(m.id)]) {
        var ex = byId[String(m.id)];
        ex.seq = Number(m.seq); ex.body = m.body !== undefined ? m.body : ex.body;
        if (m.attachments && m.attachments.length) ex.attachments = m.attachments;
        if (m.assignments && m.assignments.length) ex.assignments = mergeOptimisticAssignments(rid, ex.id, m.assignments);
        ex.pending = false; ex.failed = false;
        return;
      }
      m.assignments = mergeOptimisticAssignments(rid, m.id, m.assignments || (g.badges && g.badges[String(m.id)]) || []);
      g.messages.push(m); byId[String(m.id)] = m; added++;
    });
    g.messages.sort(function (a, b) { return Number(a.seq) - Number(b.seq); });
    return added;
  }

  function groupAssignBoxHtml(m) {
    var list = (m && m.assignments) || [];
    if (!list.length) return '';
    var html = '';
    list.forEach(function (a) {
      var chips = (a.targets || []).map(function (t) {
        return '<span class="target-chip" data-status="' + esc(t.status) + '"><span class="dot"></span>' + esc(t.name) + ' ' + esc(t.status) + '</span>';
      }).join('');
      var allDone = a.allDone ? '<span class="pill g">모두 완료</span>' : '';
      // v1.7.4: 낙관 배정(서버 응답 전) — 「📌 업무 배정됨」 배지 + 저장 중 표시
      var tail = a.optimistic ? '<span class="assign-saving">저장 중…</span>' : (a.canOpen ? '<span class="assign-open">대화방 열기 ›</span>' : '<span class="assign-lock">요약만 보기</span>');
      var titleTxt = a.optimistic ? '업무 배정됨 · ' + a.title : a.title;
      var inner = '<div class="assign-title">📌 ' + esc(titleTxt) + '</div><div class="assign-chips">' + chips + allDone + '</div>' + tail;
      if (a.optimistic) html += '<button type="button" class="assign-box optimistic" data-optimistic="1" data-action="open-assigned-task" data-id="' + esc(a.taskId) + '">' + inner + '</button>';
      else if (a.canOpen) html += '<button type="button" class="assign-box" data-action="open-assigned-task" data-id="' + esc(a.taskId) + '">' + inner + '</button>';
      else html += '<div class="assign-box readonly" data-task-id="' + esc(a.taskId) + '">' + inner + '</div>';
    });
    return '<div class="assign-list">' + html + '</div>';
  }

  function groupBubbleHtml(m) {
    var meId = state.me ? state.me.id : '';
    if (m.kind === 'system') return '<div class="sys-msg" data-msg-id="' + esc(m.id) + '">' + esc(m.body) + '</div>';
    var mine = String(m.senderId) === String(meId);
    var attHtml = '';
    if (m.attachments && m.attachments.length) attHtml = attachmentsHtml(m.attachments, mine, m.id);
    var bodyHtml = m.body ? esc(m.body) : '';
    var stateCls = (m.pending ? ' pending' : '') + (m.failed ? ' failed' : '');
    var stateHtml = '';
    if (m.pending) stateHtml = '<div class="bubble-progress">전송 중…</div>';
    else if (m.failed) stateHtml = '<button type="button" class="bubble-retry" data-action="resend-outgoing" data-client-id="' + esc(m.clientMsgId || '') + '" data-ctx="group">전송 실패 · 다시 보내기</button>';
    var bubble = '<div class="bubble' + ((!m.body && attHtml) ? ' sticker-only' : '') + stateCls + '" data-msg-id="' + esc(m.id) + '">' + bodyHtml + attHtml + stateHtml + '</div>';
    var assignHtml = groupAssignBoxHtml(m);
    var assignBtn = '';
    if (isLeaderUser() && !m.pending && !m.failed && !/^tmp-/.test(String(m.id))) {
      assignBtn = '<button type="button" class="assign-btn" data-action="open-assign-sheet" data-id="' + esc(m.id) + '">📌 업무로 배정</button>';
    }
    if (mine) {
      return '<div class="msg-row me" data-msg-id="' + esc(m.id) + '"><div class="msg-time">' + esc(fmtClock(m.createdAt)) + '</div><div class="msg-col">' + bubble + assignHtml + assignBtn + '</div></div>';
    }
    return '<div class="msg-row" data-msg-id="' + esc(m.id) + '"><span class="avatar sm" style="background:' + avatarColor(m.senderId) + '">' + esc(initialOf(m.senderName)) + '</span>' +
      '<div class="msg-col"><div class="msg-sender">' + esc(m.senderName) + '</div><div class="msg-meta">' + bubble + '<div class="msg-time">' + esc(fmtClock(m.createdAt)) + '</div></div>' + assignHtml + assignBtn + '</div></div>';
  }

  function renderGroupMessagesHtml() {
    var g = state.group;
    var html = '';
    var lastDate = '';
    (g.messages || []).forEach(function (m) {
      var key = kstParts(m.createdAt).key;
      if (key !== lastDate) { html += '<div class="date-divider">' + esc(fmtDateDivider(m.createdAt)) + '</div>'; lastDate = key; }
      html += groupBubbleHtml(m);
    });
    if (!g.messages || !g.messages.length) {
      html += '<div class="empty group-empty"><span class="big">💬</span>' + (g.loading || !g.loaded ? '채팅방을 불러오는 중…' : '아직 채팅방에 메시지가 없습니다.<br>첫 메시지를 남겨 보세요.') + '</div>';
    }
    return html;
  }

  function renderGroupFoot() {
    var foot = $('groupFoot');
    if (!foot) return;
    var g = state.group;
    var files = g.pendingFiles || [];
    var msgFileCount = files.length;
    var filesHtml = '';
    if (msgFileCount) {
      var chips = files.map(function (f, i) { return fileChipHtml(f, i, 'remove-group-file'); }).join('');
      filesHtml = '<div class="compose-files-box"><div class="files-summary"><span>총 ' + msgFileCount + '개 · ' + fmtSize(pendingTotalSize(files)) + '</span><button type="button" class="link-btn" data-action="clear-group-files">전체 비우기</button></div><div class="compose-files" id="groupComposeFiles">' + chips + '</div></div>';
    }
    foot.innerHTML = '<div class="composer group-composer" data-dropzone="group">' + filesHtml + composerPhotoRowHtml('group') +
      '<div class="upload-progress hidden" id="groupUploadProgress" data-upload-progress="group"></div>' +
      '<div class="composer-row">' +
      '<button type="button" class="paperclip" data-action="pick-file" data-target="group" aria-label="파일 첨부">📎</button>' +
      '<textarea id="groupInput" rows="1" placeholder="메시지 입력" aria-label="채팅방 메시지 입력">' + esc(g.draft || '') + '</textarea>' +
      '<button type="button" class="send-btn" data-action="send-group-msg" aria-label="보내기"' + (g.sending ? ' disabled' : '') + '><svg viewBox="0 0 24 24"><path d="M4 12l16-8-6 16-2.5-6.5L4 12z"/></svg></button>' +
      '</div></div>';
    autoGrow($('groupInput'));
    renderUploadProgress();
  }

  /* ---------- v1.7.0 채팅방 공지 UI (고정 공지 바 · 이전 공지 · 관리자 편집) ---------- */
  function noticeActiveRoomId() {
    return String((state.group && state.group.roomId) || state.activeRoomId || (state.noticeUi && state.noticeUi.historyRoomId) || GROUP_ID);
  }
  function renderNoticeBarHtml(roomId) {
    var rid = String(roomId || state.group.roomId || state.activeRoomId || GROUP_ID);
    hydrateNoticeState(rid);
    var n = currentActiveNotice(rid);
    var g = state.group;
    var expanded = !!(g && g.noticeExpanded);
    var isAdmin = !!(state.me && state.me.isAdmin);
    var html = '<div id="noticeBar" class="notice-bar' + (n ? '' : ' hidden') + '" data-notice-id="' + esc(n ? n.noticeId : '') + '" data-expanded="' + (expanded ? '1' : '0') + '" role="region" aria-label="채팅방 공지">';
    if (n) {
      var preview = String(n.body || '').replace(/\s+/g, ' ').trim();
      if (preview.length > 80) preview = preview.slice(0, 80) + '…';
      html += '<button type="button" class="notice-head" data-action="toggle-notice" aria-expanded="' + (expanded ? 'true' : 'false') + '">' +
        '<span class="notice-tag">📌 공지</span>' +
        '<span class="notice-title">' + esc(n.title) + '</span>' +
        '<span class="notice-chev" aria-hidden="true">' + (expanded ? '⌃' : '⌄') + '</span></button>';
      if (expanded) {
        html += '<div class="notice-body" id="noticeBody">' + esc(n.body) + '</div>' +
          '<div class="notice-meta">' + esc(n.authorName || '') + ' · ' + esc(fmtTime(n.updatedAt || n.createdAt)) + (Number(n.version || 1) > 1 ? ' · 수정 v' + Number(n.version) : '') + '</div>';
        if (isAdmin) {
          html += '<div class="notice-admin" id="noticeAdminActions">' +
            '<button type="button" class="btn btn-soft btn-sm" data-action="open-notice-editor" data-id="' + esc(n.noticeId) + '">수정</button>' +
            '<button type="button" class="btn btn-soft btn-sm" data-action="unpin-notice" data-id="' + esc(n.noticeId) + '">고정 해제</button>' +
            '<button type="button" class="btn btn-danger btn-sm" data-action="delete-notice" data-id="' + esc(n.noticeId) + '">삭제</button></div>';
        }
      } else {
        html += '<div class="notice-preview">' + esc(preview) + '</div>';
      }
    }
    html += '</div>';
    return html;
  }
  function renderNoticeBarOnly() {
    var wrap = $('noticeBarWrap');
    if (!wrap) return;
    wrap.innerHTML = renderNoticeBarHtml(state.group.roomId || state.activeRoomId || GROUP_ID);
  }
  function toggleNoticeExpanded() {
    if (!state.group) return;
    state.group.noticeExpanded = !state.group.noticeExpanded;
    renderNoticeBarOnly();
  }
  function noticeByIdInState(roomId, noticeId) {
    var st = hydrateNoticeState(roomId);
    var found = null;
    (st.list || []).forEach(function (n) { if (String(n.noticeId) === String(noticeId)) found = n; });
    if (!found && st.active && String(st.active.noticeId) === String(noticeId)) found = st.active;
    return found;
  }
  function openNoticeHistory() {
    var rid = noticeActiveRoomId();
    state.noticeUi.historyRoomId = rid;
    hydrateNoticeState(rid);
    openSheet('notice-history');
    loadNoticeList(rid, { silent: true });
  }
  function loadNoticeList(roomId, opts) {
    opts = opts || {};
    var rid = String(roomId || noticeActiveRoomId());
    var st = hydrateNoticeState(rid);
    if (st.loading) return Promise.resolve();
    st.loading = true;
    return api('notice.list', { roomId: rid }).then(function (data) {
      st.loading = false;
      if (!data) return;
      st.list = data.notices || [];
      st.loadedAt = Date.now();
      if (data.active !== undefined) {
        st.active = data.active || null; st.hasActive = true;
        var r = roomById(rid); if (r) r.activeNotice = st.active;
        if (state.group && String(state.group.roomId || state.activeRoomId || '') === rid) { state.group.activeNotice = st.active; state.group.channel.activeNotice = st.active; }
        writeRoomsCache();
      }
      writeNoticeCache(rid);
      if (String(state.activeRoomId || '') === rid) renderNoticeBarOnly();
      if (state.sheetOpen && state.sheetKind === 'notice-history' && String(state.noticeUi.historyRoomId) === rid) renderSheet();
    }).catch(function (e) {
      st.loading = false;
      if (opts.silent) return;
      if (e && e.code === 'AUTH') { handleAuthError(e); return; }
      if (e && e.code === 'OUTSIDE_WORK_HOURS') return;
      toast('공지를 불러오지 못했습니다: ' + (e && e.message ? e.message : e));
    });
  }
  function renderNoticeHistorySheet(sheet) {
    var rid = String(state.noticeUi.historyRoomId || state.activeRoomId || GROUP_ID);
    var st = hydrateNoticeState(rid);
    var isAdmin = !!(state.me && state.me.isAdmin);
    var list = st.list;
    var html = '<div class="sheet-grip"></div>' +
      '<div class="sheet-title">이전 공지 <span class="notice-sheet-actions">' +
      (isAdmin ? '<button type="button" class="btn btn-yellow btn-sm" data-action="open-notice-editor">＋ 공지 등록</button>' : '') +
      '<button type="button" class="btn btn-ghost btn-sm" data-action="close-sheet">닫기</button></span></div>';
    if (!list) {
      html += '<div class="loading-block"><div class="spinner"></div>공지를 불러오는 중…</div>';
    } else if (!list.length) {
      html += '<div class="empty"><span class="big">📌</span>아직 등록된 공지가 없어요.</div>';
    } else {
      html += '<div class="notice-hist-list" id="noticeHistoryList">';
      list.forEach(function (n) {
        var active = n.status === 'active' && st.active && String(st.active.noticeId) === String(n.noticeId);
        html += '<div class="notice-hist-item' + (active ? ' active' : '') + '" data-notice-id="' + esc(n.noticeId) + '" data-status="' + esc(n.status) + '">' +
          '<div class="notice-hist-top"><span class="notice-tag">' + (active ? '📌 고정 중' : '📄 지난 공지') + '</span><span class="notice-hist-time">' + esc(fmtTime(n.updatedAt || n.createdAt)) + '</span></div>' +
          '<div class="notice-hist-title">' + esc(n.title) + '</div>' +
          '<div class="notice-hist-body">' + esc(n.body) + '</div>' +
          '<div class="notice-hist-meta">' + esc(n.authorName || '') + (Number(n.version || 1) > 1 ? ' · 수정 v' + Number(n.version) : '') + '</div>' +
          (isAdmin ? '<div class="notice-hist-actions">' +
            (active ? '<button type="button" class="btn btn-soft btn-sm" data-action="open-notice-editor" data-id="' + esc(n.noticeId) + '">수정</button>' +
              '<button type="button" class="btn btn-soft btn-sm" data-action="unpin-notice" data-id="' + esc(n.noticeId) + '">고정 해제</button>' : '') +
            '<button type="button" class="btn btn-danger btn-sm" data-action="delete-notice" data-id="' + esc(n.noticeId) + '">삭제</button></div>' : '') +
          '</div>';
      });
      html += '</div>';
    }
    sheet.innerHTML = html;
  }
  function openNoticeEditor(noticeId) {
    if (!state.me || !state.me.isAdmin) { toast('공지는 관리자만 등록·수정할 수 있어요.'); return; }
    var rid = noticeActiveRoomId();
    hydrateNoticeState(rid);
    var ed = { mode: 'create', roomId: rid, noticeId: '', title: '', body: '', version: 0, notifyPush: true };
    if (noticeId) {
      var found = noticeByIdInState(rid, noticeId);
      if (!found) { toast('공지를 찾을 수 없습니다.'); return; }
      ed = { mode: 'edit', roomId: rid, noticeId: found.noticeId, title: found.title, body: found.body, version: Number(found.version || 1), notifyPush: false };
    }
    state.noticeUi.editor = ed;
    state.noticeUi.historyRoomId = rid;
    openSheet('notice-editor');
  }
  function renderNoticeEditorSheet(sheet) {
    var ed = state.noticeUi.editor;
    if (!ed) { closeSheet(); return; }
    var isCreate = ed.mode === 'create';
    sheet.innerHTML = '<div class="sheet-grip"></div>' +
      '<div class="sheet-title">' + (isCreate ? '공지 등록' : '공지 수정') + ' <button type="button" class="btn btn-ghost btn-sm" data-action="close-sheet">닫기</button></div>' +
      '<form id="noticeForm" class="form notice-form" autocomplete="off">' +
      '<div><div class="field-label">제목 <span class="hint">최대 100자</span></div>' +
      '<input class="input" id="noticeTitle" maxlength="100" value="' + esc(ed.title || '') + '" placeholder="공지 제목" aria-label="공지 제목"></div>' +
      '<div><div class="field-label">내용 <span class="hint">최대 3000자</span></div>' +
      '<textarea class="textarea" id="noticeEditBody" rows="7" maxlength="3000" placeholder="공지 내용을 입력하세요" aria-label="공지 내용">' + esc(ed.body || '') + '</textarea></div>' +
      (isCreate ? '<label class="switch-row"><span class="switch-label" style="font-size:13px">새 공지 알림 보내기</span><span class="switch"><input type="checkbox" id="noticeNotifyPush"' + (ed.notifyPush ? ' checked' : '') + '><span class="slider"></span></span></label>' : '') +
      '<p class="card-sub">공지는 <b>관리자만</b> 등록·수정·고정 해제·삭제할 수 있어요. 새 공지를 고정하면 이전 공지는 「이전 공지」에 보관됩니다.</p>' +
      '<div class="notice-form-actions"><button type="submit" class="btn btn-yellow btn-block" id="noticeSaveBtn">' + (isCreate ? '공지 등록·고정' : '수정 저장') + '</button></div>' +
      '</form>';
  }
  /* 공지 저장 — 낙관적 UI: 바·목록을 먼저 바꿔고( < 100ms) 서버 실패·충돌 시 되돌린 뒤 토스트를 보여준다. */
  function submitNoticeEditor() {
    var ed = state.noticeUi.editor;
    if (!ed || state.noticeUi.busy) return;
    var title = ($('noticeTitle') ? $('noticeTitle').value : ed.title || '').trim().slice(0, 100);
    var body = ($('noticeEditBody') ? $('noticeEditBody').value : ed.body || '').trim().slice(0, 3000);
    if (!title) { toast('공지 제목을 입력하세요.'); return; }
    if (!body) { toast('공지 내용을 입력하세요.'); return; }
    ed.title = title; ed.body = body;
    ed.notifyPush = $('noticeNotifyPush') ? !!$('noticeNotifyPush').checked : false;
    var rid = String(ed.roomId || noticeActiveRoomId());
    var st = hydrateNoticeState(rid);
    var prevActive = st.active;
    var prevList = st.list ? st.list.slice() : null;
    var nowIso = new Date().toISOString();
    var me = state.me || {};
    state.noticeUi.busy = true; st.optimistic = true;
    state.noticeUi.editor = null;
    closeSheet();
    if (ed.mode === 'create') {
      var tempId = 'tmp-notice-' + Date.now();
      var temp = { noticeId: tempId, roomId: rid, title: title, body: body, authorId: me.id, authorName: me.name || '', version: 1, status: 'active', createdAt: nowIso, updatedAt: nowIso, updatedBy: me.id, notifyPush: ed.notifyPush, _pending: true };
      var archivedList = (prevList || (prevActive ? [prevActive] : [])).map(function (n) { return n.noticeId === (prevActive && prevActive.noticeId) ? Object.assign({}, n, { status: 'archived' }) : n; });
      st.list = [temp].concat(archivedList.filter(function (n) { return n.noticeId !== tempId; }));
      applyActiveNotice(rid, temp, false);
      renderNoticeBarOnly();
      writeNoticeCache(rid);
      api('notice.create', { roomId: rid, title: title, body: body, notifyPush: ed.notifyPush }).then(function (res) {
        state.noticeUi.busy = false; st.optimistic = false;
        var real = (res && res.notice) || temp;
        real._pending = false;
        st.list = (st.list || []).map(function (n) { return n.noticeId === tempId ? real : n; });
        if (st.active && st.active.noticeId === tempId) { st.active = real; st.hasActive = true; }
        applyActiveNotice(rid, st.active, true);
        if (res && res.dataVersion) state.dataVersion = String(res.dataVersion);
        renderNoticeBarOnly();
        if (state.sheetOpen && state.sheetKind === 'notice-history') renderSheet();
        toast('공지를 등록·고정했어요.');
      }).catch(function (e) {
        state.noticeUi.busy = false; st.optimistic = false;
        st.list = prevList; st.active = prevActive || null; st.hasActive = true;
        applyActiveNotice(rid, st.active, true);
        renderNoticeBarOnly();
        if (state.sheetOpen && state.sheetKind === 'notice-history') renderSheet();
        toast('공지 등록에 실패했어요: ' + (e && e.message ? e.message : e));
      });
      return;
    }
    // 수정
    var target = noticeByIdInState(rid, ed.noticeId);
    if (!target) { state.noticeUi.busy = false; st.optimistic = false; toast('공지를 찾을 수 없습니다.'); return; }
    var prevNotice = Object.assign({}, target);
    var optimistic = Object.assign({}, target, { title: title, body: body, version: Number(target.version || 1) + 1, updatedAt: nowIso, updatedBy: me.id, _pending: true });
    replaceNoticeInList(rid, optimistic);
    if (st.active && st.active.noticeId === ed.noticeId) applyActiveNotice(rid, optimistic, false);
    renderNoticeBarOnly();
    if (state.sheetOpen && state.sheetKind === 'notice-history') renderSheet();
    writeNoticeCache(rid);
    api('notice.update', { noticeId: ed.noticeId, title: title, body: body, version: ed.version }).then(function (res) {
      state.noticeUi.busy = false; st.optimistic = false;
      var real = (res && res.notice) || optimistic;
      replaceNoticeInList(rid, real);
      if (st.active && st.active.noticeId === real.noticeId) applyActiveNotice(rid, real, true);
      writeNoticeCache(rid);
      renderNoticeBarOnly();
      if (state.sheetOpen && state.sheetKind === 'notice-history') renderSheet();
      toast('공지를 수정했어요.');
    }).catch(function (e) {
      state.noticeUi.busy = false; st.optimistic = false;
      replaceNoticeInList(rid, prevNotice);
      if (st.active && st.active.noticeId === prevNotice.noticeId) applyActiveNotice(rid, prevNotice, true); else writeNoticeCache(rid);
      renderNoticeBarOnly();
      if (state.sheetOpen && state.sheetKind === 'notice-history') renderSheet();
      if (e && e.code === 'CONFLICT') { toast(e.message); loadNoticeList(rid, { silent: true }); }
      else toast('공지 수정에 실패했어요: ' + (e && e.message ? e.message : e));
    });
  }
  function unpinNotice(noticeId) {
    if (!state.me || !state.me.isAdmin) return;
    var rid = noticeActiveRoomId();
    var st = hydrateNoticeState(rid);
    var target = noticeByIdInState(rid, noticeId);
    if (!target) return;
    var prevActive = st.active, prevList = st.list ? st.list.slice() : null;
    st.optimistic = true;
    var archived = Object.assign({}, target, { status: 'archived' });
    replaceNoticeInList(rid, archived);
    if (st.active && String(st.active.noticeId) === String(noticeId)) {
      applyActiveNotice(rid, null, false);
      if (state.group) state.group.noticeExpanded = false;
    }
    renderNoticeBarOnly();
    if (state.sheetOpen && state.sheetKind === 'notice-history') renderSheet();
    writeNoticeCache(rid);
    api('notice.unpin', { noticeId: noticeId }).then(function (res) {
      st.optimistic = false;
      if (res && res.notice) replaceNoticeInList(rid, res.notice);
      writeNoticeCache(rid);
      renderNoticeBarOnly();
      if (state.sheetOpen && state.sheetKind === 'notice-history') renderSheet();
      toast('공지 고정을 해제했어요.');
    }).catch(function (e) {
      st.optimistic = false; st.active = prevActive || null; st.hasActive = true; st.list = prevList;
      applyActiveNotice(rid, st.active, true);
      renderNoticeBarOnly();
      if (state.sheetOpen && state.sheetKind === 'notice-history') renderSheet();
      toast('공지 고정 해제에 실패했어요: ' + (e && e.message ? e.message : e));
    });
  }
  function deleteNotice(noticeId) {
    if (!state.me || !state.me.isAdmin) return;
    var rid = noticeActiveRoomId();
    var st = hydrateNoticeState(rid);
    var target = noticeByIdInState(rid, noticeId);
    if (!target) return;
    var prevActive = st.active, prevList = st.list ? st.list.slice() : null;
    st.optimistic = true;
    st.list = (st.list || []).filter(function (n) { return String(n.noticeId) !== String(noticeId); });
    if (st.active && String(st.active.noticeId) === String(noticeId)) {
      applyActiveNotice(rid, null, false);
      if (state.group) state.group.noticeExpanded = false;
    }
    renderNoticeBarOnly();
    if (state.sheetOpen && state.sheetKind === 'notice-history') renderSheet();
    writeNoticeCache(rid);
    api('notice.delete', { noticeId: noticeId }).then(function () {
      st.optimistic = false;
      writeNoticeCache(rid);
      renderNoticeBarOnly();
      if (state.sheetOpen && state.sheetKind === 'notice-history') renderSheet();
      toast('공지를 삭제했어요.');
    }).catch(function (e) {
      st.optimistic = false; st.active = prevActive || null; st.hasActive = true; st.list = prevList;
      applyActiveNotice(rid, st.active, true);
      renderNoticeBarOnly();
      if (state.sheetOpen && state.sheetKind === 'notice-history') renderSheet();
      toast('공지 삭제에 실패했어요: ' + (e && e.message ? e.message : e));
    });
  }

  /* 방 안 상단 바 — 목록으로(‹) · 방 이름 + 인원 · 설정(멤버 ⋯, 만들었거나 관리 권한 있을 때) */
  function renderGroupRoomBar() {
    var g = state.group;
    var ch = (g && g.channel) || {};
    var canEdit = !!ch.canManage && ch.type !== 'all';
    var isAdmin = !!(state.me && state.me.isAdmin);
    var typeTxt = ch.type === 'direct' ? '1:1' : (ch.type === 'group' ? '단체' : '전체');
    return '<div class="room-bar" id="roomBar">' +
      '<button type="button" class="icon-btn room-back" data-action="leave-room" aria-label="채팅방 목록">‹</button>' +
      '<div class="room-bar-title"><div class="room-bar-name" id="roomBarName">' + esc(ch.title || '채팅방') + '</div>' +
      '<div class="room-bar-sub" id="roomBarSub">' + Number(ch.memberCount || 0) + '명 · ' + esc(typeTxt) + (ch.archived ? ' · 보관됨' : '') + '</div></div>' +
      (isAdmin ? '<button type="button" class="btn btn-yellow btn-sm room-notice-add" id="roomNoticeAdd" data-action="open-notice-editor" aria-label="공지 등록">＋ 공지</button>' : '') +
      '<button type="button" class="icon-btn room-notice-hist" id="roomNoticeHistory" data-action="open-notice-history" aria-label="이전 공지" title="이전 공지">📋</button>' +
      (canEdit ? '<button type="button" class="btn btn-soft btn-sm room-edit-btn" data-action="open-room-edit" aria-label="채팅방 설정">멤버 ⋯</button>' : '') +
      '</div>';
  }

  function renderGroupView() {
    return '<div class="group-view">' +
      renderGroupRoomBar() +
      '<div id="noticeBarWrap" class="notice-bar-wrap">' + renderNoticeBarHtml() + '</div>' +
      renderResumeBannerHtml() +
      '<div id="groupScroll" class="group-scroll" style="background:linear-gradient(180deg,var(--chat-bg) 0%,var(--chat-bg-2) 100%)">' + renderGroupMessagesHtml() + '</div>' +
      '<div id="groupFoot" class="group-foot"></div>' +
      '</div>';
  }

  /* 단체창 안의 메시지만 다시 그리고 스크롤을 유지/하단 고정한다 */
  function renderGroupMessagesOnly(scrollBottom, forceBottom) {
    var scroller = $('groupScroll');
    if (!scroller) return;
    var nearBottom = (scroller.scrollHeight - scroller.scrollTop - scroller.clientHeight < 160);
    var prevTop = scroller.scrollTop;
    scroller.innerHTML = renderGroupMessagesHtml();
    hydrateAttImages();
    if (forceBottom || (scrollBottom && nearBottom)) scrollGroupToBottom(true);
    else scroller.scrollTop = prevTop;
  }

  function renderGroupAfterChange(scrollBottom) {
    if (state.view === 'group' && state.overlayMode === null && state.activeRoomId) {
      var main = $('main');
      if (!main.classList.contains('main-group')) main.classList.add('main-group');
      main.innerHTML = renderGroupView();
      renderGroupFoot();
      if (scrollBottom) { var sc0 = $('groupScroll'); if (sc0) { try { sc0.scrollTop = sc0.scrollHeight; } catch (eS0) { /* ignore */ } } }   // v1.7.9: 화면에 보이는 사진 우선을 위해 먼저 맨 아래로
      hydrateAttImages();
      scrollGroupToBottom(scrollBottom);
    }
    updateTabBarOnly();
  }

  function scrollGroupToBottom(smooth) {
    var scroller = $('groupScroll');
    if (!scroller) return;
    try { scroller.scrollTop = scroller.scrollHeight; } catch (e) { /* ignore */ }
    requestAnimationFrame(function () { try { scroller.scrollTop = scroller.scrollHeight; } catch (e) { /* ignore */ } });
  }

  function scrollGroupToMessage(msgId) {
    var scroller = $('groupScroll');
    if (!scroller) return;
    var el = scroller.querySelector('[data-msg-id="' + String(msgId).replace(/"/g, '\\"') + '"]');
    if (el && el.scrollIntoView) { try { el.scrollIntoView({ block: 'center' }); } catch (e) { /* ignore */ } }
    if (el) { el.classList.add('highlight'); setTimeout(function () { try { el.classList.remove('highlight'); } catch (e2) { /* ignore */ } }, 2400); }
  }

  function openGroupAtMessage(msgId, roomId) {
    stopRoomPolling();
    if (state.groupReadTimer) { clearTimeout(state.groupReadTimer); state.groupReadTimer = null; }
    state.overlayMode = null; state.openTaskId = null; state.taskDetail = null; closeSheet(); renderOverlay();
    state.view = 'group';
    var rid = String(roomId || GROUP_ID);
    state.activeRoomId = rid;
    state.group = freshGroupState(rid);
    hydrateNoticeState(rid);
    state.group.activeNotice = currentActiveNotice(rid);
    var r = roomById(rid);
    if (r) state.group.channel = { id: rid, title: r.name || '채팅방', type: r.type || '', lastSeq: Number(r.lastSeq || 0), readSeq: Number(r.readSeq || 0), memberCount: Number(r.memberCount || 0), members: r.members || [], canManage: !!r.canManage, archived: !!r.archived, activeNotice: r.activeNotice || null };
    renderChrome(); renderMain();
    loadGroup({ aroundMessageId: msgId });
  }

  function postGroupMessage(clientMsgId, body, files) {
    var g = state.group;
    var rid = g.roomId || state.activeRoomId || GROUP_ID;
    g.sending = true;
    return api('group.post', { roomId: rid, body: body, attachments: [], attachmentCount: files.length, clientMsgId: clientMsgId }, { timeoutMs: 60000 }).then(function (res) {
      g.sending = false;
      var msg = res.message || {};
      var target = null;
      for (var i = 0; i < g.messages.length; i++) if (g.messages[i].clientMsgId === clientMsgId) { target = g.messages[i]; break; }
      if (target) {
        target.id = res.messageId || msg.id || target.id;
        target.seq = Number(res.seq || msg.seq || target.seq);
        target.createdAt = msg.createdAt || target.createdAt;
        target.senderName = msg.senderName || target.senderName;
        target.attachments = mergeServerAttachments(msg.attachments, target.attachments);
        target.pending = false; target.failed = false;
      } else {
        msg.assignments = msg.assignments || [];
        g.messages.push(msg);
      }
      g.messages.sort(function (a, b) { return Number(a.seq) - Number(b.seq); });
      if (Number(res.seq) > g.lastSeq) g.lastSeq = Number(res.seq);
      if (res.dataVersion) { state.dataVersion = String(res.dataVersion); g.pollVersion = String(res.dataVersion); }
      removeOutbox(clientMsgId);
      touchRoomSummary(rid, {
        lastSeq: g.lastSeq, readSeq: g.lastSeq, unreadCount: 0, lastAt: msg.createdAt || (target ? target.createdAt : '') || '',
        lastMessage: { seq: Number(res.seq || (target ? target.seq : 0)), senderId: state.me.id, senderName: msg.senderName || state.me.name, kind: 'comment', preview: String(body || (files.length ? '📎 ' + files[0].name : '')).replace(/\s+/g, ' ').trim().slice(0, 90), createdAt: msg.createdAt || (target ? target.createdAt : ''), hasAttachments: !!(files && files.length) }
      });
      if (g.summary) { g.summary.lastSeq = Math.max(Number(g.summary.lastSeq || 0), g.lastSeq); g.summary.readSeq = g.lastSeq; g.summary.unreadCount = 0; }
      writeGroupCache();
      writeRoomsCache();
      if (state.view === 'group' && !state.overlayMode && state.activeRoomId === rid) renderGroupMessagesOnly(true);
      updateTabBarOnly();
      if (files && files.length) {
        enqueueUploadJob({ context: 'group', taskId: rid, messageId: res.messageId, files: files, nextIndex: 0, results: [] });
      }
      if (state.activeRoomId === rid) scheduleGroupRead(0);
    }).catch(function (e) {
      g.sending = false;
      throw e;
    });
  }

  function sendGroupMessage() {
    var g = state.group;
    if (!state.loggedIn || !state.activeRoomId) return;
    var rid = g.roomId || state.activeRoomId || GROUP_ID;
    var body = (g.draft || '').trim();
    var files = (g.pendingFiles || []).slice();
    if (!body && !files.length) return;
    var clientMsgId = newClientMsgId();
    var nowIso = new Date().toISOString();
    var nextSeq = Math.max(Number(g.lastSeq || 0), g.messages.length ? Number(g.messages[g.messages.length - 1].seq || 0) : 0) + 1;
    var optimistic = { id: 'tmp-' + clientMsgId, seq: nextSeq, senderId: state.me.id, senderName: state.me.name, kind: 'comment', body: body, createdAt: nowIso, clientMsgId: clientMsgId, attachments: buildOptimisticPhotoAtts(files, clientMsgId), assignments: [], pending: true };
    g.messages.push(optimistic);
    g.lastSeq = nextSeq;
    g.draft = ''; g.pendingFiles = [];
    renderGroupAfterChange(true);
    postGroupMessage(clientMsgId, body, files).catch(function (e) {
      var t = null;
      for (var i = 0; i < g.messages.length; i++) if (g.messages[i].clientMsgId === clientMsgId) { t = g.messages[i]; break; }
      if (t) { t.pending = false; t.failed = true; }
      addOutbox({ clientMsgId: clientMsgId, ctx: 'group', roomId: rid, taskId: '', body: body, createdAt: nowIso });
      if (files.length) g.pendingFiles = files.concat(g.pendingFiles || []);
      writeGroupCache();
      if (state.view === 'group' && !state.overlayMode && state.activeRoomId === rid) renderGroupAfterChange(false);
      updateTabBarOnly();
      toast('메시지를 보내지 못했습니다: ' + (e && e.message ? e.message : e), 3600);
    });
  }

  /* 전송 실패 말풍선 다시 보내기 — 같은 clientMsgId 로 재전송(서버 멱등이라 실제 도착했어도 중복 없음) */
  function resendOutgoing(clientMsgId, ctx, taskId) {
    if (!clientMsgId) return;
    if (ctx === 'group') {
      var g = state.group;
      var rid = g.roomId || state.activeRoomId || GROUP_ID;
      var target = null;
      for (var i = 0; i < g.messages.length; i++) if (g.messages[i].clientMsgId === clientMsgId) { target = g.messages[i]; break; }
      if (!target) return;
      var body = target.body || '';
      target.failed = false; target.pending = true;
      if (state.view === 'group' && !state.overlayMode && state.activeRoomId === rid) renderGroupMessagesOnly(false);
      postGroupMessage(clientMsgId, body, []).catch(function (e) {
        target.pending = false; target.failed = true;
        if (state.view === 'group' && !state.overlayMode && state.activeRoomId === rid) renderGroupMessagesOnly(false);
        toast('다시 보내지 못했습니다: ' + (e && e.message ? e.message : e), 3600);
      });
      return;
    }
    var d = state.taskDetail;
    if (!d) return;
    var t2 = null;
    for (var j = 0; j < d.messages.length; j++) if (d.messages[j].clientMsgId === clientMsgId) { t2 = d.messages[j]; break; }
    if (!t2) return;
    t2.failed = false; t2.pending = true;
    updateRoomDynamic();
    api('task.comment', { taskId: d.task.id, body: t2.body || '', attachments: [], attachmentCount: 0, clientMsgId: clientMsgId }, { timeoutMs: 60000 }).then(function (res) {
      var msg = res.message || {};
      t2.id = res.messageId || msg.id || t2.id; t2.seq = Number(res.seq || t2.seq); t2.createdAt = msg.createdAt || t2.createdAt;
      t2.attachments = msg.attachments || t2.attachments || []; t2.pending = false; t2.failed = false;
      d.messages.sort(function (a, b) { return Number(a.seq) - Number(b.seq); });
      state.taskLastSeq = Math.max(state.taskLastSeq, Number(res.seq || 0));
      if (res.dataVersion) state.dataVersion = String(res.dataVersion);
      removeOutbox(clientMsgId);
      updateRoomDynamic(); scrollRoomToBottom(true);
    }).catch(function (e) {
      t2.pending = false; t2.failed = true;
      updateRoomDynamic();
      toast('다시 보내지 못했습니다: ' + (e && e.message ? e.message : e), 3600);
    });
  }

  /* ---------- 업무로 배정 (바텀 시트) — 그 채팅방 멤버를 미리 선택해 둔다 ---------- */
  function openAssignSheet(msgId) {
    var origin = findGroupMessage(msgId);
    if (!origin) { toast('배정할 메시지를 찾지 못했습니다.'); return; }
    if (!isLeaderUser()) { toast('업무 배정은 교역자 이상만 할 수 있어요.'); return; }
    var autoTitle = String(origin.body || '').replace(/\s+/g, ' ').trim().slice(0, 40);
    if (!autoTitle && origin.attachments && origin.attachments.length) autoTitle = String(origin.attachments[0].name || '').slice(0, 40);
    var rid = state.activeRoomId || state.group.roomId || GROUP_ID;
    var ch = state.group.channel || {};
    var roomType = ch.type || 'all';
    // 전체 채팅방이 아니면 그 방 멤버(나 제외)를 미리 선택 — 1:1방은 상대 1명이 바로 선택된다.
    var preset = [];
    if (rid !== GROUP_ID && roomType !== 'all') {
      var meId = state.me ? String(state.me.id) : '';
      var memberIds = (ch.members || []).map(function (m) { return String(m.id); }).filter(function (id) { return id !== meId; });
      if (memberIds.length) preset = memberIds;
    }
    // v1.7.4: 실패해서 되돌린 배정이 있으면 입력값(제목·내용·대상·마감·clientMsgId)을 그대로 되살린다 — 한 번에 다시 시도
    var draft = (state.assignDrafts || {})[assignKeyOf(rid, msgId)];
    if (draft) {
      state.assign = { msgId: msgId, roomId: rid, roomName: ch.title || draft.roomName || '', title: draft.title, content: draft.content, targetIds: draft.targetIds.slice(), dueDate: draft.dueDate || '', category: draft.category || 'common', categoryAuto: draft.categoryAuto !== false, clientMsgId: draft.clientMsgId || newClientMsgId() };
    } else {
      state.assign = { msgId: msgId, roomId: rid, roomName: ch.title || '', title: autoTitle, content: String(origin.body || ''), targetIds: preset, dueDate: '', category: 'common', categoryAuto: true, clientMsgId: newClientMsgId() };
    }
    recomputeAssignCategory();
    state.assignBusy = false;
    openSheet('assign');
  }
  function closeAssignSheet() {
    state.assign = null; state.assignBusy = false;
    closeSheet();
  }
  function recomputeAssignCategory() {
    if (state.assign && state.assign.categoryAuto) state.assign.category = deriveCategory(state.assign.targetIds);
  }
  function assignPicksHtml(a) {
    var members = activeMembers().filter(function (m) { return String(m.id) !== String(state.me.id); });
    var picks = '';
    MEMBER_GROUPS.forEach(function (g) {
      var list = members.filter(function (m) { return memberGroup(m) === g; });
      if (!list.length) return;
      var allOn = list.every(function (m) { return a.targetIds.indexOf(m.id) >= 0; });
      var chips = list.map(function (m) {
        var on = a.targetIds.indexOf(m.id) >= 0;
        return '<button type="button" class="pick-chip' + (on ? ' on' : '') + '" data-action="assign-toggle-target" data-id="' + esc(m.id) + '">' +
          avatarHtml(m.name, m.id) + esc(m.name) + (m.role ? ' <small>' + esc(m.role) + '</small>' : '') + '</button>';
      }).join('');
      picks += '<div class="group-block" data-group="' + g + '"><div class="group-head"><span class="group-title">' + esc(GROUP_LABELS[g]) + ' <span class="group-count">' + list.length + '명</span></span>' +
        '<button type="button" class="gselect' + (allOn ? ' on' : '') + '" data-action="assign-toggle-group" data-group="' + g + '">' + (allOn ? '전체 해제' : esc(GROUP_LABELS[g]) + ' 전체') + '</button></div>' +
        '<div class="pick-grid">' + chips + '</div></div>';
    });
    if (!picks) picks = '<p class="card-sub">배정할 수 있는 교역자·직원이 없습니다.</p>';
    return picks;
  }
  function renderAssignSheet(sheet) {
    var a = state.assign;
    if (!a) return;
    var origin = findGroupMessage(a.msgId);
    var preview = origin ? (origin.body ? String(origin.body).slice(0, 160) : (origin.attachments && origin.attachments.length ? '📎 ' + origin.attachments[0].name : '')) : '';
    var catChips = TASK_CATEGORIES.map(function (k) {
      return '<button type="button" class="cat-chip' + (a.category === k ? ' on' : '') + '" data-action="assign-set-category" data-category="' + k + '">' + esc(GROUP_LABELS[k]) + '</button>';
    }).join('');
    sheet.innerHTML = '<div class="sheet-grip"></div>' +
      '<div class="sheet-title">채팅방 메시지 → 업무로 배정 <button type="button" class="btn btn-ghost btn-sm" data-action="close-assign">닫기</button></div>' +
      (a.roomName ? '<div class="card-sub" style="margin:-4px 0 8px">「' + esc(a.roomName) + '」 채팅방</div>' : '') +
      '<div class="assign-origin card-sub">' + esc(preview || '(내용 없음)') + '</div>' +
      '<form id="assignForm" class="form">' +
      '<div><div class="field-label">업무 제목 <span class="hint">' + String(a.title || '').length + '/80</span></div><input class="input" id="assignTitle" maxlength="80" value="' + esc(a.title) + '" placeholder="업무 제목"></div>' +
      '<div><div class="field-label">지시 내용 <span class="hint">원본 본문을 수정할 수 있어요</span></div><textarea class="textarea" id="assignContent" maxlength="5000">' + esc(a.content) + '</textarea></div>' +
      '<div><div class="field-label">대상자 <span class="hint">' + a.targetIds.length + '명 선택</span></div><div id="assignPicks" class="target-picks">' + assignPicksHtml(a) + '</div></div>' +
      '<div><div class="field-label">업무 분류 <span class="hint">' + (a.categoryAuto ? '대상자 직군에 맞춰 자동' : '직접 선택') + '</span></div><div class="cat-row" id="assignCategories">' + catChips + '</div></div>' +
      '<div><div class="field-label">마감일 <span class="hint">선택</span></div><input class="input" type="date" id="assignDue" value="' + esc(a.dueDate) + '"></div>' +
      '<button type="submit" class="btn btn-yellow btn-block" id="assignSubmit"' + (state.assignBusy ? ' disabled' : '') + '>' + (state.assignBusy ? '배정하는 중…' : '배정하기') + '</button>' +
      '<p class="card-sub">배정하면 선택한 대상자에게 새 업무가 가고, 이 메시지 아래에 진행 배지가 붙습니다.</p>' +
      '</form>';
  }
  function syncAssignFromInputs() {
    var a = state.assign; if (!a) return;
    if ($('assignTitle')) a.title = $('assignTitle').value;
    if ($('assignContent')) a.content = $('assignContent').value;
    if ($('assignDue')) a.dueDate = $('assignDue').value;
  }
  /* =====================================================================
   * v1.7.4: 업무로 배정 — 낙관 UI(탭 즉시 시트 닫기·배지·업무 목록·토스트) + 백그라운드 저장
   *  · 탭하는 순간(네트워크 대기 0ms) 시트가 닫히고 원본 메시지에 「📌 업무 배정됨」 배지,
   *    업무 목록 맨 앞에 임시 항목이 들어가며 「배정 저장 중…」 토스트가 뜬다.
   *  · 서버 성공: 임시 배지·항목을 서버 값으로 바꿔 끼우고 시스템 메시지 반영(전체 sync 없음, 스크롤 유지).
   *  · 서버 실패: 배지·항목을 깨끗이 되돌리고 입력값을 보존한 채 「다시 시도」 1탭 재시도 토스트를 띄운다.
   *  · 같은 메시지에 배정 요청이 진행 중이면 중복 요청을 막는다(더블탭 가드). */
  function assignKeyOf(roomId, msgId) { return String(roomId || GROUP_ID) + '|' + String(msgId); }
  function mergeOptimisticAssignments(roomId, msgId, serverList) {
    var out = (serverList || []).slice();
    var opt = (state.optimisticAssigns || {})[assignKeyOf(roomId, msgId)];
    if (opt && opt.length) opt.forEach(function (b) { out.push(b); });
    return out;
  }
  function buildOptimisticAssignmentBadge(a, tempId) {
    var targets = (a.targetIds || []).map(function (id) {
      var m = memberById(id) || {};
      var g = memberGroup(m);
      return { memberId: id, name: m.name || '', role: m.role || '', group: g, groupLabel: groupLabel(g), status: '미확인', readAt: '', startedAt: '', doneAt: '' };
    });
    return {
      taskId: tempId, title: a.title, dueDate: a.dueDate || '', archived: false,
      statusCounts: { '미확인': targets.length, '확인': 0, '진행중': 0, '완료': 0 }, total: targets.length, allDone: false, canOpen: true,
      createdBy: state.me.id, createdByName: state.me.name, targets: targets, optimistic: true
    };
  }
  function badgeFromServerTask(task, taskId) {
    if (!task) return null;
    var targets = (task.targets || []).slice();
    var total = Number(task.targetCount || targets.length || 0);
    var counts = task.statusCounts || { '미확인': total, '확인': 0, '진행중': 0, '완료': 0 };
    return {
      taskId: taskId || task.id, title: task.title, dueDate: task.dueDate || '', archived: !!task.archived,
      statusCounts: counts, total: total, allDone: total > 0 && Number(counts['완료'] || 0) === total,
      canOpen: true, createdBy: task.createdBy, createdByName: task.createdByName, targets: targets
    };
  }
  function optimisticTaskSummary(snap, tempId, content, nowIso) {
    var targets = (snap.targetIds || []).map(function (id) {
      var m = memberById(id) || {};
      var g = memberGroup(m);
      return { memberId: id, name: m.name || '', role: m.role || '', group: g, groupLabel: groupLabel(g), status: '미확인', assignedAt: nowIso, readAt: '', startedAt: '', doneAt: '' };
    });
    var cat = snap.category || deriveCategory(snap.targetIds);
    var preview = content ? content.replace(/\s+/g, ' ').trim() : '';
    if (preview.length > 90) preview = preview.slice(0, 90) + '…';
    return {
      id: tempId, title: snap.title, createdBy: state.me.id, createdByName: state.me.name,
      category: cat, categoryLabel: groupLabel(cat), createdAt: nowIso, updatedAt: nowIso, dueDate: snap.dueDate || '', archived: false, archivedAt: '',
      originMessageId: snap.msgId, originRoomId: snap.roomId || GROUP_ID, targetCount: targets.length, targets: targets,
      statusCounts: { '미확인': targets.length, '확인': 0, '진행중': 0, '완료': 0 },
      lastMessage: { seq: 1, senderId: state.me.id, senderName: state.me.name, preview: preview || '📌 업무 배정', kind: 'instruction', createdAt: nowIso, hasAttachments: false },
      unreadCount: 0, hasUnreadTarget: true,
      my: { isAuthor: true, isTarget: false, status: '' }, optimistic: true
    };
  }
  /* 원본 말풍선 자리의 배지 목록만 조각으로 다시 그린다(메시지 전체 재렌더·스크롤 이동 없음) */
  function refreshOptimisticAssignDom(roomId, msgId) {
    if (state.view !== 'group' || state.overlayMode || String(state.activeRoomId || '') !== String(roomId)) return false;
    var row = document.querySelector('#groupScroll .msg-row[data-msg-id="' + attSel(msgId) + '"]');
    if (!row) return false;
    var col = row.querySelector('.msg-col');
    var msg = findGroupMessage(msgId);
    if (!col || !msg) return false;
    var box = groupAssignBoxHtml(msg);
    var old = col.querySelector('.assign-list');
    if (box) {
      if (old) { old.outerHTML = box; return true; }
      var btn = col.querySelector('.assign-btn');
      if (btn) { btn.insertAdjacentHTML('beforebegin', box); return true; }
      col.insertAdjacentHTML('beforeend', box); return true;
    }
    if (old && old.parentNode) { old.parentNode.removeChild(old); return true; }
    return true;
  }
  function currentAssignSnapshot(a) {
    return {
      msgId: a.msgId, roomId: a.roomId || GROUP_ID, roomName: a.roomName || '', title: String(a.title || '').trim(),
      content: String(a.content || ''), targetIds: a.targetIds.slice(), dueDate: a.dueDate || '',
      category: a.category || 'common', categoryAuto: a.categoryAuto !== false, clientMsgId: a.clientMsgId || newClientMsgId()
    };
  }
  function submitAssign() {
    var a = state.assign;
    if (!a) return;
    syncAssignFromInputs();
    var title = String(a.title || '').trim();
    var content = String(a.content || '').trim();
    if (!title) { toast('업무 제목을 입력하세요.'); return; }
    if (!a.targetIds.length) { toast('업무를 받을 교역자·직원을 선택하세요.'); return; }
    var snap = currentAssignSnapshot(a);
    snap.title = title; snap.content = content;
    var key = assignKeyOf(snap.roomId, snap.msgId);
    if ((state.assignInflight || {})[key]) return;   // 같은 메시지 배정 진행 중 — 더블탭 중복 방지
    performOptimisticAssign(snap);
  }
  function performOptimisticAssign(snap) {
    if (!snap || !snap.title || !snap.targetIds || !snap.targetIds.length) return;
    var key = assignKeyOf(snap.roomId, snap.msgId);
    if ((state.assignInflight || {})[key]) return;
    snap.clientMsgId = snap.clientMsgId || newClientMsgId();
    var tempId = 'tmp-assign-' + snap.clientMsgId;
    var nowIso = new Date().toISOString();
    var badge = buildOptimisticAssignmentBadge(snap, tempId);
    var summary = optimisticTaskSummary(snap, tempId, snap.content, nowIso);
    state.assignInflight = state.assignInflight || {};
    state.assignInflight[key] = { clientMsgId: snap.clientMsgId, tempId: tempId, roomId: snap.roomId, msgId: snap.msgId, title: snap.title, startedAt: Date.now() };
    state.optimisticAssigns = state.optimisticAssigns || {};
    state.optimisticAssigns[key] = [badge];
    // 1) 시트 즉시 닫기
    state.assign = null; state.assignBusy = false;
    closeSheet();
    // 2) 원본 메시지 말풍선에 낙관 배지
    var sameRoom = String(state.activeRoomId || '') === String(snap.roomId || GROUP_ID);
    var origin = sameRoom ? findGroupMessage(snap.msgId) : null;
    if (origin) {
      origin.assignments = (origin.assignments || []).filter(function (x) { return String(x.taskId) !== tempId; }).concat([badge]);
      state.group.badges = state.group.badges || {};
      state.group.badges[String(origin.id)] = origin.assignments;
      writeGroupCache();
    }
    // 3) 업무 목록 맨 앞에 낙관 항목
    upsertTaskSummary(summary, tempId);
    // 4) 화면 반영(스크롤 유지) + 비차단 토스트
    refreshOptimisticAssignDom(snap.roomId, snap.msgId);
    if (state.view === 'tasks') renderMain();
    updateTabBarOnly();
    toast('「' + snap.title + '」 배정 저장 중…', 3200);
    api('task.assign', {
      roomId: snap.roomId || GROUP_ID, messageId: snap.msgId, title: snap.title, content: snap.content,
      targetIds: snap.targetIds.slice(), dueDate: snap.dueDate || '', category: snap.category || 'common', clientMsgId: snap.clientMsgId
    }, { timeoutMs: 90000 }).then(function (res) {
      finalizeOptimisticAssignSuccess(snap, key, tempId, res || {});
    }).catch(function (e) {
      finalizeOptimisticAssignFailure(snap, key, tempId, e);
    });
  }
  function finalizeOptimisticAssignSuccess(snap, key, tempId, res) {
    var inflight = (state.assignInflight || {})[key];
    if (inflight && inflight.tempId !== tempId) return;
    delete state.assignInflight[key];
    if (state.optimisticAssigns) delete state.optimisticAssigns[key];
    if (res.dataVersion) state.dataVersion = String(res.dataVersion);
    var realId = String(res.taskId || (res.task && res.task.id) || '');
    // 업무 목록: 임시 항목 → 서버 요약(task.create/assign 응답의 task)으로 교체
    state.tasks = (state.tasks || []).filter(function (t) { return String(t.id) !== tempId; });
    if (res.task) upsertTaskSummary(res.task, realId);
    // 원본 메시지 배지: 임시 배지 → 서버 배지(assign 응답의 originMessage.assignment 또는 task 요약)로 교체
    var serverBadge = (res.originMessage && res.originMessage.assignment) ? res.originMessage.assignment : badgeFromServerTask(res.task, realId);
    var rid = snap.roomId || GROUP_ID;
    var sameRoom = String(state.activeRoomId || '') === String(rid);
    var origin = sameRoom ? findGroupMessage(snap.msgId) : null;
    var scroller = sameRoom ? $('groupScroll') : null;
    var nearBottom = !scroller || (scroller.scrollHeight - scroller.scrollTop - scroller.clientHeight < 160);
    if (origin) {
      origin.assignments = (origin.assignments || []).filter(function (x) { return String(x.taskId) !== tempId && String(x.taskId) !== realId; });
      if (serverBadge) origin.assignments.push(serverBadge);
      state.group.badges = state.group.badges || {};
      state.group.badges[String(origin.id)] = origin.assignments;
    }
    // 채팅방 시스템 메시지(📌 … 배정했습니다) 반영
    if (res.groupSystemSeq) {
      var targetNames = snap.targetIds.map(function (id) { var m = memberById(id); return m ? m.name : ''; }).filter(Boolean).join(', ');
      var sysMsg = { id: 'sys-' + res.groupSystemSeq, seq: Number(res.groupSystemSeq), senderId: '', senderName: '', kind: 'system',
        body: '📌 ' + state.me.name + ' 님이 「' + snap.title + '」 업무로 배정했습니다 · 대상: ' + targetNames,
        createdAt: new Date().toISOString(), attachments: [], assignments: [] };
      var g = state.group;
      if (sameRoom) {
        var exists = false; for (var i = 0; i < g.messages.length; i++) if (Number(g.messages[i].seq) === sysMsg.seq && g.messages[i].kind === 'system') { exists = true; break; }
        if (!exists) { g.messages.push(sysMsg); g.lastSeq = Math.max(g.lastSeq, sysMsg.seq); g.messages.sort(function (x, y) { return Number(x.seq) - Number(y.seq); }); }
      }
    }
    var nowIso = new Date().toISOString();
    touchRoomSummary(rid, { lastAt: nowIso, lastMessage: { seq: Number(res.groupSystemSeq || 0), senderId: '', senderName: '', kind: 'system', preview: '📌 「' + snap.title + '」 업무로 배정했습니다', createdAt: nowIso, hasAttachments: false } });
    writeGroupCache();
    writeRoomsCache();
    if (state.view === 'group' && !state.overlayMode && sameRoom) renderGroupMessagesOnly(false);   // 로컬 재렌더만(네트워크 없음) · 스크롤 위치 그대로
    else if (state.view === 'tasks') renderMain();
    updateTabBarOnly();
    if (state.assignDrafts) delete state.assignDrafts[key];
    toast('「' + snap.title + '」 배정 완료');
  }
  function finalizeOptimisticAssignFailure(snap, key, tempId, err) {
    var inflight = (state.assignInflight || {})[key];
    if (inflight && inflight.tempId !== tempId) return;
    delete state.assignInflight[key];
    if (state.optimisticAssigns) delete state.optimisticAssigns[key];
    // 롤백: 업무 목록 임시 항목·원본 메시지 낙관 배지 제거
    state.tasks = (state.tasks || []).filter(function (t) { return String(t.id) !== tempId; });
    var rid = snap.roomId || GROUP_ID;
    var sameRoom = String(state.activeRoomId || '') === String(rid);
    var origin = sameRoom ? findGroupMessage(snap.msgId) : null;
    var scroller = sameRoom ? $('groupScroll') : null;
    var nearBottom = !scroller || (scroller.scrollHeight - scroller.scrollTop - scroller.clientHeight < 160);
    if (origin) {
      origin.assignments = (origin.assignments || []).filter(function (x) { return String(x.taskId) !== tempId; });
      state.group.badges = state.group.badges || {};
      state.group.badges[String(origin.id)] = origin.assignments;
      writeGroupCache();
    }
    writeRoomsCache();
    if (state.view === 'group' && !state.overlayMode && sameRoom) renderGroupMessagesOnly(false);
    else if (state.view === 'tasks') renderMain();
    updateTabBarOnly();
    // 입력값 보존(배정 시트를 다시 열어도 그대로) + 1탭 재시도(같은 clientMsgId → 서버 멱등)
    state.assignDrafts = state.assignDrafts || {};
    state.assignDrafts[key] = snap;
    var msg = (err && err.message) ? err.message : String(err || '알 수 없는 오류');
    var retrySnap = snap;
    toastAction('배정하지 못했습니다: ' + msg, '다시 시도', function () { performOptimisticAssign(retrySnap); }, 8000);
  }

  function openAssignedTask(taskId) {
    closeSheet();
    openTask(taskId);
  }


  /* =====================================================================
   * 7. 오버레이 (대화방·새 업무·대상자 상세·관리자)
   * ===================================================================== */
  function renderOverlay() {
    var ov = $('overlay');
    if (!state.overlayMode) { ov.classList.add('hidden'); ov.innerHTML = ''; return; }
    ov.classList.remove('hidden');
    if (state.overlayMode === 'task') renderRoomShell();
    else if (state.overlayMode === 'compose') renderCompose();
    else if (state.overlayMode === 'member') renderMemberDetail();
    else if (state.overlayMode === 'admin') renderAdmin();
  }

  function closeOverlay() {
    // v1.6.0: 파일 업로드는 백그라운드 큐로 계속된다 — 오버레이를 닫아도 취소하지 않는다.
    if (state.overlayMode === 'task') {
      stopRoomPolling();
      state.openTaskId = null; state.taskDetail = null; state.msgDraft = ''; state.msgPendingFiles = [];
      closeSheet();
      if (state.taskReturnTo === 'member' && state.memberDetailId) {
        state.overlayMode = 'member'; state.taskReturnTo = null; renderOverlay();
      } else {
        state.overlayMode = null; state.taskReturnTo = null; renderOverlay();
        renderChrome(); renderMain();   // 목록에 바로 반영(방금 만든 업무 요약 등)
      }
      syncNow({ silent: true, badge: false, noRender: true });
      return;
    }
    if (state.overlayMode === 'compose') {
      // 업무는 이미 만들어졌고 파일을 올리는 중이면 — 업로드는 백그라운드에서 계속되고 화면만 닫는다
      if (state.composeCreatedTaskId && state.upload && state.upload.active) {
        if (state.composeResult && state.composeResult.detail) {
          // 업로드 완료 콜백이 열린 화면 없이도 동작하도록 결과를 비운다
        }
        state.compose = null; state.pendingFiles = []; state.sendingTask = false; state.composeCreatedTaskId = ''; state.composeResult = null;
        state.overlayMode = null; closeSheet(); renderOverlay(); renderChrome(); renderMain();
        toast('파일은 백그라운드에서 계속 올라가요.', 2600);
        return;
      }
      if (state.composeCreatedTaskId) { openTaskFromCompose(state.composeCreatedTaskId); return; }
      state.compose = null; state.pendingFiles = []; state.sendingTask = false; state.composeResult = null;
      state.overlayMode = null; closeSheet(); renderOverlay(); return;
    }
    state.overlayMode = null; closeSheet(); renderOverlay();
  }

  /* opts.preloaded: task.create 응답의 detail 로 받은 대화방 상세 — 있으면 task.get 을 다시 부르지 않고 바로 연다 */
  function openTask(taskId, opts) {
    opts = opts || {};
    // v1.7.4: 낙관 배정 항목(아직 서버 응답 전)은 열 수 없다 — 저장되면 진짜 업무로 바뀜
    if (/^tmp-assign-/.test(String(taskId || ''))) { toast('업무를 저장하고 있어요. 잠시만 기다려 주세요.', 2400); return; }
    state.sendingMsg = false;
    state.openTaskId = taskId; state.taskDetail = null; state.taskLastSeq = 0; state.msgDraft = ''; state.msgPendingFiles = [];
    state.overlayMode = 'task';
    state.taskReturnTo = opts.fromMember ? 'member' : null;
    if (opts.fromMember) state.memberDetailId = taskId ? state.memberDetailId : null;
    if (opts.preloaded && opts.preloaded.task && String(opts.preloaded.task.id) === String(taskId)) {
      state.taskDetail = opts.preloaded;
      state.taskLastSeq = Number(opts.preloaded.task.lastSeq || 0);
      attachOutboxToTask(state.taskDetail);
      renderOverlay();
      scrollRoomToBottom(true);
      startRoomPolling();
      return;
    }
    renderOverlay();
    loadTaskDetail(true);
  }

  function loadTaskDetail(first) {
    if (!state.openTaskId || state.loadingTask) return Promise.resolve();
    state.loadingTask = true;
    var payload = { taskId: state.openTaskId };
    if (!first && state.taskLastSeq > 0) payload.afterSeq = state.taskLastSeq;
    return api(first ? 'task.get' : 'task.poll', first ? payload : { taskId: payload.taskId, afterSeq: state.taskLastSeq, sinceData: state.dataVersion || '' }).then(function (data) {
      state.loadingTask = false;
      if (state.overlayMode !== 'task' || state.openTaskId !== payload.taskId) return;
      if (first) {
        state.taskDetail = data;
        state.taskLastSeq = data.task.lastSeq;
        attachOutboxToTask(state.taskDetail);
        renderRoomShell();
        scrollRoomToBottom(true);
        startRoomPolling();
        if (data.addedSystem) syncNow({ silent: true, badge: false, noRender: true }).then(function () { renderChrome(); });
      } else {
        mergeTaskUpdate(data);
      }
    }).catch(function (e) {
      state.loadingTask = false;
      if (e.code === 'OUTSIDE_WORK_HOURS' && e.info) {
        state.outsideWorkHours = true; state.workHoursLabel = e.info.workHoursLabel || state.workHoursLabel; state.nextOpenAt = e.info.nextOpenAt || '';
        state.tasks = []; state.notifications = []; state.unreadNotif = 0;
        closeOverlay(); renderChrome(); renderMain();
        toast('지금은 업무 시간이 아닙니다.');
        return;
      }
      if (first) {
        toast('업무를 불러오지 못했습니다: ' + e.message);
        closeOverlay();
      }
    });
  }

  function mergeTaskUpdate(data) {
    var d = state.taskDetail;
    if (!d) return;
    d.task = data.task;
    d.targets = data.targets;
    d.me = data.me;
    d.addedSystem = data.addedSystem;
    var existing = {};
    d.messages.forEach(function (m) { existing[m.id] = true; });
    var added = 0;
    (data.messages || []).forEach(function (m) {
      if (!existing[m.id]) { d.messages.push(m); existing[m.id] = true; added++; }
    });
    d.messages.sort(function (a, b) { return Number(a.seq) - Number(b.seq); });
    state.taskLastSeq = Math.max(state.taskLastSeq, Number(data.task.lastSeq || 0));
    if (added > 0 || data.addedSystem) {
      var scroller = $('chatScroll');
      var nearBottom = !scroller || (scroller.scrollHeight - scroller.scrollTop - scroller.clientHeight < 140);
      updateRoomDynamic();
      if (nearBottom) scrollRoomToBottom(true);
      if (data.addedSystem) syncNow({ silent: true, badge: false, noRender: true }).then(function () { renderChrome(); });
    } else {
      updateRoomDynamic();
    }
  }

  /* ---------- 대화방 ---------- */
  function renderRoomShell() {
    var d = state.taskDetail;
    var ov = $('overlay');
    if (!d) {
      ov.innerHTML = roomHeadHtml() + '<div class="overlay-body room" style="display:flex;align-items:center;justify-content:center"><div class="loading-block"><div class="spinner"></div>업무를 불러오는 중…</div></div>';
      return;
    }
    ov.innerHTML =
      roomHeadHtml() +
      '<div id="statusStrip" class="status-strip"></div>' +
      '<div id="chatScroll" class="overlay-body chat-scroll room-scroll" style="background:linear-gradient(180deg,#b8cbdb 0%,#c5d5e2 100%)"></div>' +
      '<div id="roomFoot" class="overlay-foot"></div>';
    updateRoomDynamic(true);
    renderRoomFoot();
  }

  function roomHeadHtml() {
    var d = state.taskDetail;
    var title = d ? d.task.title : '업무';
    var sub = '';
    if (d) {
      var bits = [];
      if (d.task.dueDate) bits.push('마감 ' + fmtDue(d.task.dueDate));
      bits.push('지시 ' + (d.task.createdByName || ''));
      var dcat = taskCategory(d.task);
      if (dcat !== 'common') bits.push(groupLabel(dcat));
      if (d.task.originMessageId) bits.push('채팅방에서 배정');
      sub = bits.join(' · ');
      if (d.task.archived) sub = '보관된 업무 · ' + sub;
      if (d.task.originMessageId) sub += ' <button type="button" class="link-btn origin-link" data-action="open-origin-group" data-id="' + esc(d.task.originMessageId) + '" data-room="' + esc(d.task.originRoomId || 'group') + '">채팅방 원본 보기</button>';
    }
    return '<div class="overlay-head">' +
      '<button type="button" class="icon-btn" data-action="close-overlay" aria-label="뒤로">←</button>' +
      '<div class="overlay-title">' + esc(title) + (sub ? '<span class="overlay-sub">' + sub + '</span>' : '') + '</div>' +
      '<button type="button" class="btn btn-soft btn-sm" data-action="open-status-sheet">대상자 ' + (d ? d.targets.length : 0) + '</button>' +
      '<button type="button" class="icon-btn" data-action="open-task-menu" aria-label="업무 메뉴">⋯</button>' +
      '</div>';
  }

  function targetTimesText(t) {
    var bits = [];
    if (t.readAt) bits.push('확인 ' + fmtClock(t.readAt));
    if (t.startedAt) bits.push('진행 ' + fmtClock(t.startedAt));
    if (t.doneAt) bits.push('완료 ' + fmtClock(t.doneAt));
    if (!bits.length) bits.push('아직 확인 전');
    return bits.join(' · ');
  }

  function renderStatusStripHtml() {
    var d = state.taskDetail;
    if (!d) return '';
    var counts = { '미확인': 0, '확인': 0, '진행중': 0, '완료': 0 };
    d.targets.forEach(function (t) { counts[t.status] = (counts[t.status] || 0) + 1; });
    var html = '';
    STATUS_ORDER.forEach(function (s) {
      if (counts[s] > 0) html += '<span class="strip-chip" data-status="' + s + '">' + s + ' ' + counts[s] + '</span>';
    });
    if (d.me.isTarget) {
      var my = d.me.myStatus;
      html += '<span class="strip-note">내 상태</span>';
      if (my === '완료') {
        html += '<button type="button" class="strip-btn gray" data-action="set-status" data-status="진행중" data-member="" >진행중으로 되돌리기</button>';
      } else if (my === '진행중') {
        html += '<button type="button" class="strip-btn green" data-action="set-status" data-status="완료" data-member="" >완료 처리</button>';
        html += '<button type="button" class="strip-btn gray" data-action="set-status" data-status="확인" data-member="">확인으로</button>';
      } else {
        html += '<button type="button" class="strip-btn yellow" data-action="set-status" data-status="진행중" data-member="" >진행중으로</button>';
        html += '<button type="button" class="strip-btn green" data-action="set-status" data-status="완료" data-member="" >완료</button>';
      }
    } else if ((d.me.isAuthor || d.me.isAdmin) && counts['미확인'] > 0) {
      html += '<button type="button" class="strip-btn yellow" data-action="nudge-all">미확인 ' + counts['미확인'] + '명에게 다시 알림</button>';
    }
    return html;
  }

  /* ---------- v1.7.3: 카톡형 사진 말풍선 ---------- */
  function isImageMime(mime) { var m = String(mime || '').toLowerCase(); return /^image\//.test(m) && m !== 'image/svg+xml'; }
  function isCompressiblePhotoMime(mime) {
    var m = String(mime || '').toLowerCase();
    if (!isImageMime(m)) return false;
    if (/gif/.test(m)) return false;   // 움직이는 GIF 는 원본 그대로
    return true;
  }
  function isPhotoFile(f) { return !!f && isImageMime(f.mime || (f.file && f.file.type) || ''); }
  function willAutoCompressItem(f) {
    if (!f || state.uploadOriginalQuality) return false;
    var mime = f.mime || (f.file && f.file.type) || '';
    return isCompressiblePhotoMime(mime);
  }
  function isPhotoAtt(a) {
    if (!a) return false;
    if (a.local) return true;
    return isImageMime(a.mime);
  }
  function photoSrcUrl(a) {
    if (!a) return '';
    return a._localUrl || a.localUrl || localPreviewByAttId[String(a.id)] || '';
  }

  function attachmentHtml(a, mine) {
    var mime = String(a.mime || '');
    // 10MB 초과(대용량 직접 업로드) 파일은 앱이 base64로 내려받지 않고 Google 드라이브 링크로 연다.
    if (a.direct && !isPhotoAtt(a)) {
      return '<a class="att-file att-direct" href="' + esc(a.driveUrl || '#') + '" target="_blank" rel="noopener">' +
        '<span class="att-icon">📄</span><span style="min-width:0"><span class="att-name" style="display:block">' + esc(a.name) + '</span><span class="att-size">' + fmtSize(a.size) + ' · Google 드라이브에서 열기</span></span></a>';
    }
    if (isPhotoAtt(a)) return attachmentsHtml([a], mine, '');
    return '<button type="button" class="att-file" data-action="download-att" data-id="' + esc(a.id) + '" data-name="' + esc(a.name) + '" data-mime="' + esc(mime) + '">' +
      '<span class="att-icon">📄</span><span style="min-width:0"><span class="att-name" style="display:block">' + esc(a.name) + '</span><span class="att-size">' + fmtSize(a.size) + ' · 받기</span></span></button>';
  }

  /* 첨부 목록 → 사진은 카톡형 그리드(1장: 큰 사진 / 2~4장: 2열 / 5장+: 3열), 나머지는 파일 카드 */
  function attachmentsHtml(list, mine, msgId) {
    var photos = [], files = [];
    (list || []).forEach(function (a) { if (!a) return; if (isPhotoAtt(a)) photos.push(a); else files.push(a); });
    var html = '';
    if (photos.length) {
      var n = photos.length;
      var gridCls = n === 1 ? ' single' : ((n >= 5) ? ' grid n5' : ' grid');
      html += '<div class="photo-grid' + gridCls + '" data-msg-id="' + esc(msgId || '') + '" data-photo-count="' + n + '">';
      photos.forEach(function (a, i) {
        if (!a.local && !attMetaCache[String(a.id)]) attMetaCache[String(a.id)] = { name: a.name, mime: a.mime };
        if (!a.local && a.driveUrl && attMetaCache[String(a.id)]) attMetaCache[String(a.id)].driveUrl = a.driveUrl;
        var localUrl = photoSrcUrl(a);
        // v1.7.4: 세션 메모리 캐시(영구 캐시에서 복원 포함)가 있으면 첫 렌더부터 바로 그린다(스켈레톤 깜빡임 0 · 0ms)
        var cachedUrl = localUrl || (a.local ? '' : (thumbCache[thumbKey(a.id, THUMB_SZ_SMALL)] || thumbCache[String(a.id)] || ''));
        var imgSrc = localUrl || cachedUrl;
        var cls = 'photo-cell' + (imgSrc ? '' : ' loading') + (a.local ? ' is-local' : '') + (a.failed ? ' failed' : '');
        html += '<button type="button" class="' + cls + '" data-action="open-photo" data-att-id="' + esc(a.id) + '" data-msg-id="' + esc(msgId || '') + '" data-photo-index="' + i + '" aria-label="사진 ' + (i + 1) + '/' + n + ' 크게 보기">' +
          '<img class="att-img photo-img" data-att-id="' + esc(a.id) + '" data-att-name="' + esc(a.name || '') + '" data-att-mime="' + esc(a.mime || '') + '"' +
          (imgSrc ? ' src="' + esc(imgSrc) + '" data-loaded="1"' : ' data-loaded="0"') + ' alt="' + esc(a.name || '사진') + '" draggable="false">' +
          (a.local && !a.failed ? '<span class="photo-spin" aria-hidden="true"><span class="photo-spinner"></span><span class="photo-up-label">올리는 중</span></span>' : '') +
          (a.failed ? '<span class="photo-fail">업로드 실패</span>' : '') +
          '</button>';
      });
      html += '</div>';
    }
    if (files.length) {
      html += '<div class="att-list">' + files.map(function (a) { return attachmentHtml(a, mine); }).join('') + '</div>';
    }
    return html;
  }

  /* 입력창의 첨부 칩 — 사진은 동그란 미리보기 + 자동 최적화 표시 */
  function fileChipHtml(f, i, removeAction) {
    var photo = isPhotoFile(f);
    var direct = isDirectItem(f);
    var icon = (photo && f.previewUrl) ? '<img class="chip-thumb" src="' + esc(f.previewUrl) + '" alt="">' : (photo ? '📷' : '📎');
    var optTag = (photo && willAutoCompressItem(f) && Number(f.size || 0) > PHOTO_SKIP_BYTES) ? ' <em class="chip-opt">자동 최적화</em>' : '';
    return '<span class="file-chip' + (direct ? ' direct' : '') + (photo ? ' photo-chip' : '') + '">' + icon + ' <span class="file-chip-name">' + esc(f.name) + '</span> <small style="opacity:.6">' + fmtSize(f.size) + '</small>' +
      optTag + (direct ? ' <em class="chip-direct">드라이브 직접</em>' : '') +
      ' <button type="button" data-action="' + removeAction + '" data-idx="' + i + '" aria-label="첨부 삭제">✕</button></span>';
  }

  /* 사진이 붙어 있거나 사진을 올리는 중일 때만 보이는 「원본 화질로 올리기」 토글 행 */
  function composerPhotoRowHtml(kind) {
    var list = [];
    if (kind === 'group') list = (state.group && state.group.pendingFiles) || [];
    else if (kind === 'msg') list = state.msgPendingFiles || [];
    else list = state.pendingFiles || [];
    var merged = list.slice();
    var job = state.uploadJob || state.failedUploadJob;
    if (job && job.context === kind) merged = merged.concat(job.files || []);
    if (!merged.some(function (f) { return isPhotoFile(f); })) return '';
    var on = !!state.uploadOriginalQuality;
    return '<label class="photo-opt-row' + (on ? ' orig' : '') + '">' +
      '<span class="photo-opt-txt"><b>' + (on ? '원본 화질 업로드' : '사진 자동 최적화') + '</b> <em>' + (on ? '휴대폰 원본 그대로 · 용량이 커서 느릴 수 있어요' : '장당 최대 1600px 고화질 JPEG · 최대 10배 빠름') + '</em></span>' +
      '<span class="switch photo-opt-switch"><input type="checkbox" class="photo-orig-toggle"' + (on ? ' checked' : '') + ' aria-label="원본 화질로 올리기"><span class="slider"></span></span>' +
      '<span class="photo-opt-label">원본 화질로 올리기</span></label>';
  }

  function renderMessagesHtml(messages) {
    var meId = state.me ? state.me.id : '';
    var html = '';
    var lastDate = '';
    (messages || []).forEach(function (m) {
      var key = kstParts(m.createdAt).key;
      if (key !== lastDate) { html += '<div class="date-divider">' + esc(fmtDateDivider(m.createdAt)) + '</div>'; lastDate = key; }
      if (m.kind === 'system') {
        html += '<div class="sys-msg">' + esc(m.body) + '</div>';
        return;
      }
      var mine = String(m.senderId) === String(meId);
      var attHtml = '';
      if (m.attachments && m.attachments.length) attHtml = attachmentsHtml(m.attachments, mine, m.id);
      var kindLabel = m.kind === 'instruction' ? '<span class="bubble-kind">📌 업무 지시</span><br>' : '';
      var bodyHtml = m.body ? esc(m.body) : '';
      var stateCls = (m.pending ? ' pending' : '') + (m.failed ? ' failed' : '');
      var stateHtml = '';
      if (m.pending) stateHtml = '<div class="bubble-progress">전송 중…</div>';
      else if (m.failed) stateHtml = '<button type="button" class="bubble-retry" data-action="resend-outgoing" data-client-id="' + esc(m.clientMsgId || '') + '" data-ctx="task" data-task-id="' + esc(state.openTaskId || '') + '">전송 실패 · 다시 보내기</button>';
      var bubble = '<div class="bubble' + ((!m.body && attHtml) ? ' sticker-only' : '') + stateCls + '" data-msg-id="' + esc(m.id) + '">' + kindLabel + bodyHtml + attHtml + stateHtml + '</div>';
      if (mine) {
        html += '<div class="msg-row me"><div class="msg-time">' + esc(fmtClock(m.createdAt)) + '</div><div class="msg-col">' + bubble + '</div></div>';
      } else {
        html += '<div class="msg-row"><span class="avatar sm" style="background:' + avatarColor(m.senderId) + '">' + esc(initialOf(m.senderName)) + '</span>' +
          '<div class="msg-col"><div class="msg-sender">' + esc(m.senderName) + '</div><div class="msg-meta">' + bubble + '<div class="msg-time">' + esc(fmtClock(m.createdAt)) + '</div></div></div></div>';
      }
    });
    return html;
  }

  function updateRoomDynamic(first) {
    var d = state.taskDetail;
    if (!d) return;
    var strip = $('statusStrip');
    if (strip) strip.innerHTML = renderStatusStripHtml();
    var scroller = $('chatScroll');
    if (scroller) {
      var prevTop = scroller.scrollTop, prevHeight = scroller.scrollHeight;
      var wasBottom = first || (prevHeight - prevTop - scroller.clientHeight < 140);
      scroller.innerHTML = renderMessagesHtml(d.messages);
      // v1.7.9: 새로 그린 만큼 스크롤 위치를 먼저 되돌린다 — 맨 아래를 보고 있으면(처음 열 때 포함) 맨 아래로, 아니면 원래 위치로.
      // 그래야 hydrateAttImages 의 화면 보이는 사진 우선(attImgInView)이 지금 보는 사진부터 받는다.
      try { scroller.scrollTop = wasBottom ? scroller.scrollHeight : prevTop; } catch (eScRoom) { /* ignore */ }
      hydrateAttImages();
    }
    var foot = $('roomFoot');
    if (foot && d.task.archived) renderRoomFoot();
    if (first) { var h = document.querySelector('.overlay-head .overlay-title'); if (h) { /* 타이틀은 그대로 */ } }
  }

  function renderRoomFoot() {
    var d = state.taskDetail;
    var foot = $('roomFoot');
    if (!d || !foot) return;
    if (d.task.archived) {
      var canUnarchive = d.me.isAuthor || d.me.isAdmin;
      foot.innerHTML = '<div class="row between"><span class="card-sub" style="margin:0">보관된 업무입니다. 메시지를 보낼 수 없어요.</span>' +
        (canUnarchive ? '<button type="button" class="btn btn-soft btn-sm" data-action="archive-task" data-archived="0">보관 해제</button>' : '') + '</div>';
      return;
    }
    var filesHtml = '';
    var msgFileCount = state.msgPendingFiles.length;
    if (msgFileCount) {
      var msgChips = state.msgPendingFiles.map(function (f, i) { return fileChipHtml(f, i, 'remove-msg-file'); }).join('');
      filesHtml = '<div class="compose-files-box"><div class="files-summary"><span>총 ' + msgFileCount + '개 · ' + fmtSize(pendingTotalSize(state.msgPendingFiles)) + '</span><button type="button" class="link-btn" data-action="clear-msg-files">전체 비우기</button></div><div class="compose-files" id="msgComposeFiles">' + msgChips + '</div></div>';
    }
    // v1.6.0: 업로드 중에도 입력·첨부·전송 가능(백그라운드 큐) — busy 비활성 제거
    foot.innerHTML = '<div class="composer" data-dropzone="msg">' + filesHtml + composerPhotoRowHtml('msg') +
      '<div class="upload-progress hidden" id="msgUploadProgress" data-upload-progress="msg"></div>' +
      '<div class="composer-row">' +
      '<button type="button" class="paperclip" data-action="pick-file" data-target="msg" aria-label="파일 첨부">📎</button>' +
      '<textarea id="msgInput" rows="1" placeholder="메시지 입력" aria-label="메시지 입력">' + esc(state.msgDraft) + '</textarea>' +
      '<button type="button" class="send-btn" data-action="send-msg" aria-label="보내기"' + (state.sendingMsg ? ' disabled' : '') + '><svg viewBox="0 0 24 24"><path d="M4 12l16-8-6 16-2.5-6.5L4 12z"/></svg></button>' +
      '</div></div>';
    autoGrow($('msgInput'));
    renderUploadProgress();
  }

  function autoGrow(ta) {
    if (!ta) return;
    ta.style.height = 'auto';
    ta.style.height = Math.min(120, Math.max(42, ta.scrollHeight)) + 'px';
  }

  function scrollRoomToBottom(smooth) {
    var scroller = $('chatScroll');
    if (!scroller) return;
    requestAnimationFrame(function () { try { scroller.scrollTop = scroller.scrollHeight; } catch (e) { /* ignore */ } });
  }

  /* ---------- v1.7.4: 사진 썸네일 영구 캐시(wt-thumb-v1) + 묶음 로딩(file.thumbs) ----------
   *  · Cache Storage 'wt-thumb-v1' 에 '첨부id_크기'(att…_512 / att…_1600) 키로 저장 — 새로고침·앱 업데이트에도 남는다(sw.js activate 가 보존).
   *  · 세션 메모리 thumbCache[cacheKey] 에 dataURL 을 함께 두어 방 전환·재렌더 때 동기 0ms 로 표시한다.
   *  · 빈 기기에서는 현재 방의 안 받은 사진들을 file.thumbs 로 최대 10장씩 한 번에 받는다(N번 왕복 → 1번).
   *  · 내가 올린 사진은 업로드 직후 512px 썸네일을 직접 만들어 wt-thumb-v1 에 넣는다(내 사진 다시 안 받음).
   *  · 오래된 것부터 150장·25MB 상한으로 정리. 파일.thumb(단건)는 1600px 라이트박스·구 백엔드 호환용으로 그대로 둔다. */
  var thumbInflight = {};          // cacheKey -> Promise<string dataURL>
  var thumbStorageHydrated = null; // Promise — wt-thumb-v1 → 메모리 복원(앱 시작 때 1회)
  var thumbStorageStats = { ready: false, count: 0, bytes: 0, byKey: {} };

  function makeDeferred_() {
    var d = {};
    d.promise = new Promise(function (resolve, reject) { d.resolve = resolve; d.reject = reject; });
    return d;
  }
  function normalizeThumbSz(sz) {
    var s = Number(sz || THUMB_SZ_SMALL);
    if (!isFinite(s) || s < 120) s = THUMB_SZ_SMALL;
    if (s > THUMB_SZ_LARGE) s = THUMB_SZ_LARGE;
    return Math.round(s / 64) * 64 || THUMB_SZ_SMALL;
  }
  function thumbKey(id, sz) { return String(id) + '_' + normalizeThumbSz(sz); }
  function thumbCacheUrl(key) { return location.origin + location.pathname + '__wt_thumb__/' + encodeURIComponent(key); }
  function thumbKeyFromCacheUrl(url) {
    var s = String(url || '');
    var mark = '/__wt_thumb__/';
    var i = s.indexOf(mark);
    if (i < 0) return '';
    try { return decodeURIComponent(s.slice(i + mark.length)); } catch (e) { return s.slice(i + mark.length); }
  }
  function thumbUrlOf(res) {
    return 'data:' + (res.mime || 'image/jpeg') + ';base64,' + String(res.data || '').replace(/^data:[^,]*,/, '');
  }
  function thumbDataUrlToBlob(dataUrl) {
    var s = String(dataUrl || '');
    var comma = s.indexOf(',');
    var meta = comma > 0 ? s.slice(0, comma) : '';
    var mime = (/data:([^;]+)/.exec(meta) || [])[1] || 'image/jpeg';
    var bin = atob(comma > 0 ? s.slice(comma + 1) : '');
    var len = bin.length;
    var bytes = new Uint8Array(len);
    for (var i = 0; i < len; i++) bytes[i] = bin.charCodeAt(i);
    return new Blob([bytes], { type: mime });
  }
  function thumbMemPut(key, url, dims) {
    thumbCache[key] = url;
    if (dims && (dims.w || dims.h)) {
      var id = key.slice(0, key.lastIndexOf('_'));
      attDims[id] = { w: Number(dims.w) || 0, h: Number(dims.h) || 0 };
    }
  }
  /* 메모리 캐시 + (512px 는 구버전 별칭 thumbCache[id] 도 함께) */
  function cacheThumbResult(id, size, res) {
    var key = thumbKey(id, size);
    var url = thumbUrlOf(res || {});
    var dims = { w: Number((res && res.width) || 0), h: Number((res && res.height) || 0) };
    thumbMemPut(key, url, dims);
    if (size >= THUMB_SZ_LARGE) thumbCache[String(id) + '|' + THUMB_SZ_LARGE] = url;
    else thumbCache[String(id)] = url;
    persistThumb(key, url, dims);
    return url;
  }
  /* wt-thumb-v1 에 저장(오래된 것부터 150장·25MB 상한 유지) */
  function persistThumb(key, dataUrl, dims) {
    if (typeof caches === 'undefined' || !caches || !caches.open) return Promise.resolve(false);
    var mime = (/^data:([^;]+);/.exec(String(dataUrl || '')) || [])[1] || 'image/jpeg';
    var blob;
    try { blob = thumbDataUrlToBlob(dataUrl); } catch (e) { return Promise.resolve(false); }
    if (!blob || !blob.size) return Promise.resolve(false);
    var hadOld = false;
    return caches.open(THUMB_CACHE_NAME).then(function (cache) {
      var reqUrl = thumbCacheUrl(key);
      return cache.match(reqUrl).then(function (old) {
        hadOld = !!old;
        if (old) return cache.delete(reqUrl);
        return null;
      }).then(function () {
        var headers = { 'Content-Type': mime, 'X-WT-Size': String(blob.size || 0) };
        if (dims && dims.w) headers['X-WT-Width'] = String(dims.w);
        if (dims && dims.h) headers['X-WT-Height'] = String(dims.h);
        return cache.put(reqUrl, new Response(blob, { headers: headers }));
      }).then(function () {
        thumbStorageStats.byKey = thumbStorageStats.byKey || {};
        var prev = Number(thumbStorageStats.byKey[key] || 0);
        thumbStorageStats.byKey[key] = blob.size || 0;
        thumbStorageStats.bytes = Math.max(0, Number(thumbStorageStats.bytes || 0) - prev + (blob.size || 0));
        thumbStorageStats.count = Math.max(0, Number(thumbStorageStats.count || 0) + (hadOld ? 0 : 1));
        return thumbPruneStorage(cache);
      }).then(function () { return true; });
    }).catch(function () { return false; });
  }
  function thumbPruneStorage(cache) {
    return cache.keys().then(function (reqs) {
      var list = reqs || [];
      var idx = 0;
      var byKey = thumbStorageStats.byKey || {};
      function remaining() { return list.length - idx; }
      function delNext() {
        if (idx >= list.length) return Promise.resolve(0);
        if (remaining() <= THUMB_CACHE_MAX_COUNT && Number(thumbStorageStats.bytes || 0) <= THUMB_CACHE_MAX_BYTES) return Promise.resolve(0);
        var req = list[idx++];
        var key = thumbKeyFromCacheUrl(req.url);
        var size = Number(byKey[key] || 0);
        return cache.delete(req).then(function () {
          if (byKey[key] !== undefined) { delete byKey[key]; thumbStorageStats.bytes = Math.max(0, Number(thumbStorageStats.bytes || 0) - size); }
          return delNext();
        });
      }
      return delNext().then(function () {
        // 남은 것의 크기 합을 정확히 다시 센다(상한 계산이 어긋나지 않게)
        var total = 0, count = 0;
        var rest = list.slice(idx);
        rest.forEach(function (r) { var k = thumbKeyFromCacheUrl(r.url); if (byKey[k] !== undefined) { total += Number(byKey[k] || 0); count++; } });
        if (count || !rest.length) { thumbStorageStats.bytes = total; thumbStorageStats.count = rest.length; }
      });
    }).catch(function () { /* ignore */ });
  }
  /* wt-thumb-v1 → 메모리(thumbCache) 복원 — 앱 시작 때 1회, 모든 썸네일 조회가 이걸 먼저 기다린다 */
  function hydrateThumbCacheFromStorage() {
    if (thumbStorageHydrated) return thumbStorageHydrated;
    if (typeof caches === 'undefined' || !caches || !caches.open) {
      thumbStorageHydrated = Promise.resolve();
      return thumbStorageHydrated;
    }
    thumbStorageHydrated = caches.open(THUMB_CACHE_NAME).then(function (cache) {
      return cache.keys().then(function (reqs) {
        var byKey = {}, total = 0;
        var jobs = (reqs || []).map(function (req) {
          var key = thumbKeyFromCacheUrl(req.url);
          if (!key) return null;
          return cache.match(req).then(function (res) {
            if (!res) return null;
            return res.blob().then(function (blob) {
              var size = Number(res.headers.get('X-WT-Size') || 0) || Number(blob.size || 0);
              byKey[key] = size; total += size;
              if (thumbCache[key]) return null;
              return blobToDataUrl(blob).then(function (dataUrl) {
                thumbMemPut(key, dataUrl, { w: Number(res.headers.get('X-WT-Width') || 0), h: Number(res.headers.get('X-WT-Height') || 0) });
              });
            });
          }).catch(function () { return null; });
        });
        return Promise.all(jobs).then(function () {
          thumbStorageStats = { ready: true, count: Object.keys(byKey).length, bytes: total, byKey: byKey };
        });
      });
    }).catch(function () {
      thumbStorageStats = { ready: true, count: 0, bytes: 0, byKey: {} };
    });
    return thumbStorageHydrated;
  }
  /* 원본(file.get) 폴백 — 썸네일을 못 만들 때(구 백엔드·썸네일 없음). 10MB 초과는 TOO_LARGE(info.driveUrl) 로 거절된다. */
  function fallbackOriginalThumb(id, size) {
    return api('file.get', { fileId: id }, { timeoutMs: 120000 }).then(function (f) {
      var url = 'data:' + (f.mime || 'image/jpeg') + ';base64,' + String(f.data || '').replace(/^data:[^,]*,/, '');
      thumbCache[thumbKey(id, size)] = url;
      if (size >= THUMB_SZ_LARGE) thumbCache[String(id) + '|' + THUMB_SZ_LARGE] = url;
      else thumbCache[String(id)] = url;
      attCache[id] = url; if (!attMetaCache[id]) attMetaCache[id] = { name: f.name, mime: f.mime };
      return url;
    });
  }

  function attSel(id) { return String(id).replace(/"/g, '\\"'); }
  function pumpThumbQueue() {
    while (thumbQueueState.active < THUMB_CONCURRENCY && thumbQueueState.queue.length) {
      var task = thumbQueueState.queue.shift();
      thumbQueueState.active++;
      Promise.resolve().then(task.fn).then(task.resolve, task.reject).then(function () { thumbQueueState.active--; pumpThumbQueue(); });
    }
  }
  function enqueueThumbTask(fn) {
    return new Promise(function (resolve, reject) {
      thumbQueueState.queue.push({ fn: fn, resolve: resolve, reject: reject });
      pumpThumbQueue();
    });
  }
  /* 단건 썸네일(라이트박스 1600px·구 백엔드 호환) — 영구 캐시 먼저, 없으면 file.thumb(단건) */
  function ensureAttThumb(attId, sz) {
    var id = String(attId || '');
    var size = normalizeThumbSz(sz);
    var key = thumbKey(id, size);
    if (thumbCache[key]) return Promise.resolve(thumbCache[key]);
    if (thumbInflight[key]) return thumbInflight[key];
    var p = hydrateThumbCacheFromStorage().then(function () {
      if (thumbCache[key]) return thumbCache[key];
      if (thumbInflight[key] && thumbInflight[key] !== p) return thumbInflight[key];
      var d = makeDeferred_();
      thumbInflight[key] = d.promise;
      enqueueThumbTask(function () {
        return api('file.thumb', { fileId: id, sz: size }, { timeoutMs: 45000 }).then(function (res) {
          return cacheThumbResult(id, size, res);
        }, function () {
          return fallbackOriginalThumb(id, size);
        });
      }).then(function (url) {
        if (thumbInflight[key] === d.promise) delete thumbInflight[key];
        d.resolve(url);
      }, function (err) {
        if (thumbInflight[key] === d.promise) delete thumbInflight[key];
        d.reject(err);
      });
      return d.promise;
    });
    thumbInflight[key] = p;
    p.catch(function () { /* 호출부에서 처리 */ });
    return p;
  }
  /* 구 백엔드(v1.7.3) — file.thumbs 를 모를 때 file.thumb 로 하나씩 */
  function requestThumbBatchCompat(ids, size) {
    var map = {};
    var chain = Promise.resolve();
    ids.forEach(function (id) {
      chain = chain.then(function () {
        return enqueueThumbTask(function () { return api('file.thumb', { fileId: id, sz: size }, { timeoutMs: 45000 }); }).then(function (res) {
          map[String(id)] = { id: id, ok: true, mime: res.mime, data: res.data, sz: res.sz, width: res.width, height: res.height, cached: res.cached };
        }, function (e2) {
          map[String(id)] = { id: id, ok: false, code: (e2 && e2.code) || 'NO_THUMB', error: (e2 && e2.message) || '사진을 불러오지 못했습니다.' };
        });
      });
    });
    return chain.then(function () { return map; });
  }
  function requestThumbBatch(ids, size) {
    return api('file.thumbs', { attIds: ids.slice(), sz: size }, { timeoutMs: 45000 }).then(function (res) {
      var map = {};
      ((res && res.thumbs) || []).forEach(function (t) { if (t && t.id) map[String(t.id)] = t; });
      ids.forEach(function (id) { if (!map[String(id)]) map[String(id)] = { id: id, ok: false, code: 'NO_THUMB', error: '사진 미리보기를 받지 못했습니다.' }; });
      return map;
    }, function (e) {
      if (e && e.code === 'UNKNOWN_ACTION') return requestThumbBatchCompat(ids, size);
      throw e;
    });
  }
  /* 묶음 썸네일 — 캐시에 없는 id 만 골라 file.thumbs 로 최대 10장씩 한 번에 받는다.
   * 돌려주는 값: { [attId]: dataURL } (받은 것만). 실패한 id 는 없고, 호출부가 markThumbError 로 표시한다.
   * v1.7.9: ① 같은 사진이 이미 진행 중이면 새로 요청하지 않고 그 약속에 붙는다(동시 중복 id 0) — 대기자에게도 결과(onItem)를 알린다
   *          ② 묶음 요청도 썸네일 동시 수(THUMB_CONCURRENCY=4)를 지킨다 ③ 한 장이 실패해도 그 항목만 실패로 돌리고 나머지는 정상 반환 */
  function ensureAttThumbs(ids, sz, onItem) {
    var size = normalizeThumbSz(sz);
    var uniq = [], seen = {};
    (ids || []).forEach(function (v) {
      var id = String(v == null ? '' : v);
      if (!id || /^local-/.test(id) || seen[id]) return;
      seen[id] = true; uniq.push(id);
    });
    var out = {};
    var notify = function (id, url, err) { if (!onItem) return; try { onItem(id, url || '', err || null); } catch (e) { /* ignore */ } };
    if (!uniq.length) return Promise.resolve(out);
    return hydrateThumbCacheFromStorage().then(function () {
      var need = [];
      uniq.forEach(function (id) {
        var k = thumbKey(id, size);
        if (thumbCache[k]) { out[id] = thumbCache[k]; notify(id, thumbCache[k]); return; }
        if (!thumbInflight[k]) need.push(id);
      });
      var groups = [];
      for (var i = 0; i < need.length; i += THUMB_BATCH_MAX) groups.push(need.slice(i, i + THUMB_BATCH_MAX));
      var deferreds = {};
      groups.forEach(function (group) {
        group.forEach(function (id) {
          var k = thumbKey(id, size);
          var d = makeDeferred_();
          deferreds[id] = d;
          thumbInflight[k] = d.promise;
        });
        enqueueThumbTask(function () { return requestThumbBatch(group, size); }).then(function (map) {
          group.forEach(function (id) {
            var k = thumbKey(id, size);
            var item = map[String(id)] || { ok: false, code: 'NO_THUMB' };
            var p;
            if (item.ok) p = Promise.resolve(cacheThumbResult(id, size, item));
            else if (item.code === 'FORBIDDEN' || item.code === 'NOT_FOUND') p = Promise.reject(makeErr(item.error || '사진을 불러오지 못했습니다.', item.code));
            else p = fallbackOriginalThumb(id, size);   // NO_THUMB 등 → 원본 폴백(10MB 초과는 TOO_LARGE → 드라이브 링크)
            // v1.7.4: 한 장이 끝나는 즉시 onItem 으로 화면에 반영(느린 원본 폴백이 빠른 사진 표시를 막지 않게)
            p = p.then(function (url) {
              if (thumbInflight[k] === deferreds[id].promise) delete thumbInflight[k];
              deferreds[id].resolve(url);
              notify(id, url);
              return url;
            }, function (err) {
              if (thumbInflight[k] === deferreds[id].promise) delete thumbInflight[k];
              deferreds[id].reject(err);
              notify(id, '', err);
              throw err;
            });
            p.catch(function () { /* 개별 실패는 deferred 로 호출부에 전달 */ });
          });
        }, function (err) {
          group.forEach(function (id) {
            var k = thumbKey(id, size);
            if (thumbInflight[k] === deferreds[id].promise) delete thumbInflight[k];
            deferreds[id].reject(err);
            notify(id, '', err);
          });
        });
      });
      var waits = uniq.map(function (id) {
        if (out[id]) return Promise.resolve();
        var p = thumbInflight[thumbKey(id, size)];
        if (!p) return Promise.resolve();
        if (deferreds[id]) {   // 이 호출이 직접 요청한 사진 — 결과는 위에서 onItem 으로 알린다
          return p.then(function (url) { out[id] = url; }, function () { /* 실패는 개별 표시 */ });
        }
        // 다른 호출(단건 ensureAttThumb·앞선 묶음)이 이미 요청한 사진 — 그 약속에 붙어 결과를 이 호출의 onItem 으로도 알린다
        return p.then(function (url) { out[id] = url; notify(id, url); }, function (err) { notify(id, '', err); });
      });
      return Promise.all(waits).then(function () { return out; });
    });
  }
  function applyThumbToImg(img, url) {
    img.src = url; img.setAttribute('data-loaded', '1');
    var cell = img.closest ? img.closest('.photo-cell') : null;
    if (cell) cell.classList.remove('loading');
  }
  function applyThumbToImgs(id, url) {
    var list = document.querySelectorAll('img.att-img[data-att-id="' + attSel(id) + '"]');
    for (var k = 0; k < list.length; k++) applyThumbToImg(list[k], url);
  }
  function markThumbError(id) {
    var meta = attMetaCache[String(id)] || {};
    var list = document.querySelectorAll('img.att-img[data-att-id="' + attSel(id) + '"]');
    for (var k = 0; k < list.length; k++) {
      var el = list[k];
      el.setAttribute('data-loaded', 'err');
      var cell = el.closest ? el.closest('.photo-cell') : null;
      if (cell) cell.classList.remove('loading');
      if (meta.driveUrl) {
        // 10MB 초과 사진 등 앱에서 바로 그릴 수 없을 때 — Google 드라이브 링크로 연다(새 탭)
        var link = document.createElement('a');
        link.className = 'photo-drive-link att-open-drive'; link.href = meta.driveUrl; link.target = '_blank'; link.rel = 'noopener';
        link.textContent = 'Google 드라이브에서 보기';
        if (cell && cell.parentNode) cell.parentNode.replaceChild(link, cell);
        else if (el.parentNode) el.parentNode.replaceChild(link, el);
      } else if (cell && cell.parentNode) {
        var div = document.createElement('span'); div.className = 'photo-err-text'; div.textContent = '이미지를 불러오지 못했습니다';
        cell.appendChild(div);
      } else if (el.parentNode) {
        var div2 = document.createElement('div'); div2.className = 'att-loading'; div2.textContent = '이미지를 불러오지 못했습니다';
        el.parentNode.replaceChild(div2, el);
      }
    }
  }
  /* v1.7.9: 지금 화면(스크롤 영역 ∩ 뷰포트)에 걸쳐 있는 사진인지 — 보이는 사진을 묶음 앞에 둔다 */
  function attImgInView(img) {
    try {
      if (!img || !img.getBoundingClientRect) return false;
      var r = img.getBoundingClientRect();
      var sc = img.closest ? img.closest('#chatScroll, #groupScroll') : null;
      var sr = sc && sc.getBoundingClientRect ? sc.getBoundingClientRect() : null;
      var top = sr ? Math.max(sr.top, 0) : 0;
      var vh = (typeof window !== 'undefined' && window.innerHeight) ? window.innerHeight : (sr ? sr.bottom : 0);
      var bottom = sr ? Math.min(sr.bottom, vh) : vh;
      return r.bottom > top && r.top < bottom;
    } catch (e) { return false; }
  }
  /* 화면의 사진 말풍선들: 메모리 캐시는 즉시(0ms), 나머지는 영구 캐시 확인 뒤 안 받은 것만 한 번에 묶어서 받는다
   * v1.7.9: 지금 화면에 보이는 사진을 앞에 두고 묶음 10장을 채운다(위쪽 옛 메시지 사진은 뒤로) */
  function hydrateAttImages() {
    var imgs = document.querySelectorAll('#chatScroll img.att-img, #groupScroll img.att-img, #overlay img.att-img, #main img.att-img');
    var needIds = [], seen = {}, needOn = {};
    for (var i = 0; i < imgs.length; i++) {
      var img = imgs[i];
      if (img.getAttribute('data-loaded') === '1') continue;
      var id = img.getAttribute('data-att-id');
      if (!id || /^local-/.test(id)) continue;
      var key = thumbKey(id, THUMB_SZ_SMALL);
      var cached = thumbCache[key] || thumbCache[String(id)];
      if (cached) { applyThumbToImg(img, cached); continue; }
      img.setAttribute('data-loaded', 'loading');
      if (!seen[id]) { seen[id] = true; needIds.push(id); }
      if (!needOn[id] && attImgInView(img)) needOn[id] = true;
    }
    if (!needIds.length) return;
    var ordered = needIds.filter(function (id) { return needOn[id]; }).concat(needIds.filter(function (id) { return !needOn[id]; }));
    hydrateThumbCacheFromStorage().then(function () {
      var stillNeed = [];
      ordered.forEach(function (id) {
        var cached = thumbCache[thumbKey(id, THUMB_SZ_SMALL)] || thumbCache[String(id)];
        if (cached) applyThumbToImgs(id, cached);
        else stillNeed.push(id);
      });
      if (!stillNeed.length) return null;
      return ensureAttThumbs(stillNeed, THUMB_SZ_SMALL, function (id, url) {
        if (url) applyThumbToImgs(id, url);
        else markThumbError(id);
      });
    }).catch(function () {
      ordered.forEach(function (id) {
        var cached = thumbCache[thumbKey(id, THUMB_SZ_SMALL)] || thumbCache[String(id)];
        if (cached) applyThumbToImgs(id, cached);
        else markThumbError(id);
      });
    });
  }
  function loadThumbIntoImg(img, id) {
    ensureAttThumb(id, THUMB_SZ_SMALL).then(function (url) {
      applyThumbToImgs(id, url);
    }).catch(function () { markThumbError(id); });
  }
  /* 내가 올린 사진 → 512px JPEG 썸네일을 그 자리에서 만들고 wt-thumb-v1 에 바로 저장(내 사진은 다시 안 받는다) */
  function ownPhotoThumbBlob(blob, mime) {
    if (!blob || !isCompressiblePhotoMime(mime || blob.type)) return Promise.resolve(null);
    return decodeImageForCanvas(blob).then(function (dec) {
      var w0 = dec.width, h0 = dec.height;
      var maxSide = Math.max(w0, h0);
      if (!maxSide) { try { dec.close(); } catch (e) { /* ignore */ } return null; }
      var scale = Math.min(1, THUMB_SZ_SMALL / maxSide);
      var w = Math.max(1, Math.round(w0 * scale)), h = Math.max(1, Math.round(h0 * scale));
      var canvas = document.createElement('canvas'); canvas.width = w; canvas.height = h;
      var ctx = canvas.getContext('2d');
      ctx.fillStyle = '#ffffff'; ctx.fillRect(0, 0, w, h);
      try { ctx.imageSmoothingEnabled = true; ctx.imageSmoothingQuality = 'high'; } catch (e2) { /* ignore */ }
      ctx.drawImage(dec.source, 0, 0, w, h);
      try { dec.close(); } catch (e3) { /* ignore */ }
      return new Promise(function (resolve) {
        canvas.toBlob(function (tb) { resolve(tb && tb.size ? { blob: tb, width: w0, height: h0 } : null); }, 'image/jpeg', PHOTO_JPEG_QUALITY);
      });
    }).catch(function () { return null; });
  }
  function rememberOwnUploadedThumb(att, blob, mime) {
    if (!att || !att.id || /^local-/.test(String(att.id))) return Promise.resolve(false);
    var id = String(att.id);
    var key = thumbKey(id, THUMB_SZ_SMALL);
    if (thumbCache[key]) return Promise.resolve(true);
    return ownPhotoThumbBlob(blob, mime).then(function (made) {
      if (!made || !made.blob) return false;
      return blobToDataUrl(made.blob).then(function (dataUrl) {
        thumbMemPut(key, dataUrl, { w: made.width, h: made.height });
        thumbCache[id] = dataUrl;
        return persistThumb(key, dataUrl, { w: made.width, h: made.height }).then(function () { return true; });
      });
    }).catch(function () { return false; });
  }

  /* ---------- 상태 시트 ---------- */
  function openSheet(kind) {
    state.sheetOpen = true; state.sheetKind = kind;
    $('sheetWrap').classList.remove('hidden');
    renderSheet();
  }
  function closeSheet() {
    state.sheetOpen = false; state.sheetKind = '';
    var w = $('sheetWrap'); if (w) w.classList.add('hidden');
  }
  function renderSheet() {
    var sheet = $('sheet');
    if (!state.sheetOpen) return;
    if (state.sheetKind === 'nas') { renderNasSheet(sheet); return; }
    if (state.sheetKind === 'notice-history') { renderNoticeHistorySheet(sheet); return; }
    if (state.sheetKind === 'notice-editor') { renderNoticeEditorSheet(sheet); return; }
    if (state.sheetKind === 'assign') { renderAssignSheet(sheet); return; }
    if (state.sheetKind === 'room-create') { renderRoomCreateSheet(sheet); return; }
    if (state.sheetKind === 'room-edit') { renderRoomEditSheet(sheet); return; }
    if (!state.taskDetail) return;
    var d = state.taskDetail;
    var html = '<div class="sheet-grip"></div>';
    if (state.sheetKind === 'menu') {
      var canManage = d.me.isAuthor || d.me.isAdmin;
      html += '<div class="sheet-title">업무 메뉴 <button type="button" class="btn btn-ghost btn-sm" data-action="close-sheet">닫기</button></div>';
      html += '<div class="card-sub" style="margin-bottom:10px">' + esc(d.task.title) + '<br>지시 ' + esc(d.task.createdByName) + ' · ' + esc(fmtDateDivider(d.task.createdAt)) + ' ' + esc(fmtClock(d.task.createdAt)) + '</div>';
      if (canManage) {
        html += '<div class="sheet-danger-row">' +
          '<button type="button" class="btn btn-soft grow" data-action="archive-task" data-archived="' + (d.task.archived ? '0' : '1') + '">' + (d.task.archived ? '보관 해제' : '보관하기') + '</button>' +
          '<button type="button" class="btn btn-danger grow" data-action="delete-task">업무 삭제</button></div>' +
          '<p class="card-sub" style="margin-top:8px">보관한 업무는 목록에서 숨겨지고, 삭제한 업무는 대화·첨부파일까지 함께 정리됩니다.</p>';
      } else {
        html += '<p class="card-sub">이 업무를 보관하거나 삭제하는 것은 지시자와 관리자만 할 수 있습니다.</p>';
      }
      sheet.innerHTML = html;
      return;
    }
    html += '<div class="sheet-title">대상자 현황 <button type="button" class="btn btn-ghost btn-sm" data-action="close-sheet">닫기</button></div>';
    var canManageAny = d.me.isAuthor || d.me.isAdmin;
    var anyUnread = 0;
    d.targets.forEach(function (t) {
      var self = String(t.memberId) === String(d.me.id);
      var canManage = canManageAny || self;
      if (t.status === '미확인') anyUnread++;
      html += '<div class="target-row">' + avatarHtml(t.name, t.memberId) +
        '<div class="target-info"><div class="target-name">' + esc(t.name) + (t.role ? '<span class="member-role">' + esc(t.role) + '</span>' : '') + ' ' + groupPillHtml(memberGroup({ group: t.group })) + (self ? ' <span class="pill b">나</span>' : '') + '</div>' +
        '<div class="target-times">' + esc(targetTimesText(t)) + '</div>';
      if (canManage && !d.task.archived) {
        var btns = '';
        STATUS_ORDER.forEach(function (s) {
          if (s === '미확인') return;
          if (s === t.status) return;
          if (self && s === '확인' && t.status === '미확인') return;
          btns += '<button type="button" class="btn btn-soft btn-sm" data-action="set-status" data-status="' + s + '" data-member="' + esc(t.memberId) + '">' + s + roParticle(s) + '</button>';
        });
        if (canManageAny && t.status === '미확인') btns += '<button type="button" class="btn btn-yellow btn-sm" data-action="nudge" data-member="' + esc(t.memberId) + '">다시 알림</button>';
        html += '<div class="target-actions">' + btns + '</div>';
      }
      html += '</div><span class="status-tag" data-status="' + esc(t.status) + '">' + esc(t.status) + '</span></div>';
    });
    if (canManageAny && !d.task.archived && anyUnread > 0) {
      html += '<div class="sheet-danger-row"><button type="button" class="btn btn-yellow btn-block" data-action="nudge-all">미확인 ' + anyUnread + '명에게 모두 다시 알림</button></div>';
    }
    html += '<div class="card-sub" style="margin-top:10px">대상자가 업무를 열면 자동으로 <b>확인</b>으로 바뀌고 읽은 시각이 기록됩니다. 그 뒤 진행중·완료를 누르면 됩니다.</div>';
    sheet.innerHTML = html;
  }

  /* ---------- 대상자 상세 ---------- */
  function renderMemberDetail() {
    var m = memberById(state.memberDetailId);
    if (!m) { state.overlayMode = null; renderOverlay(); return; }
    var stats = memberTaskStats(m.id);
    var tasks = state.tasks.filter(function (t) {
      if (t.archived) return false;
      return (t.targets || []).some(function (x) { return String(x.memberId) === String(m.id); });
    });
    var html = '<div class="overlay-head"><button type="button" class="icon-btn" data-action="close-overlay" aria-label="뒤로">←</button>' +
      '<div class="overlay-title">' + esc(m.name) + '<span class="overlay-sub">' + esc(groupLabel(memberGroup(m))) + ' · ' + esc(m.role || '직분 없음') + ' · 받은 업무 ' + stats.total + '건</span></div></div>';
    html += '<div class="overlay-body"><div class="section">';
    html += '<div class="card"><div class="card-title">상태별 현황</div>' + renderCountPills(stats) + '</div>';
    html += '<div style="margin-top:12px"></div>';
    if (!tasks.length) {
      html += '<div class="empty"><span class="big">🗂</span>' + esc(m.name) + ' 님에게 지시된 업무가 없습니다.</div>';
    } else {
      html += '<div class="task-list" style="padding:0">';
      tasks.forEach(function (t) {
        var myT = (t.targets || []).filter(function (x) { return String(x.memberId) === String(m.id); })[0];
        html += '<button type="button" class="task-item" data-action="open-task" data-id="' + esc(t.id) + '" data-from-member="1">' +
          '<div class="task-main"><div class="task-row1"><span class="task-title">' + esc(t.title) + '</span><span class="task-time">' + esc(fmtTime(t.updatedAt)) + '</span></div>' +
          '<div class="task-row2"><span class="task-preview">' + esc(t.lastMessage ? (t.lastMessage.preview || '') : '') + '</span></div>' +
          '<div class="task-meta"><span class="target-chip" data-status="' + esc(myT.status) + '"><span class="dot"></span>' + esc(myT.status) + '</span>' +
          (t.dueDate ? '<span class="task-due">' + esc(fmtDueLeft(t.dueDate)) + '</span>' : '') + '</div></div></button>';
      });
      html += '</div>';
    }
    html += '</div></div>';
    $('overlay').innerHTML = html;
  }

  /* ---------- 새 업무 작성 ---------- */
  function openCompose() {
    state.compose = { title: '', body: '', targetIds: [], dueDate: '', category: 'common', categoryAuto: true };
    state.pendingFiles = [];
    state.composeCreatedTaskId = '';
    state.composeResult = null;
    state.upload = null; state.uploadJob = null;
    state.overlayMode = 'compose';
    state.adminView = null;
    renderOverlay();
  }

  function deriveCategory(ids) {
    if (!ids || !ids.length) return 'common';
    var seen = {};
    ids.forEach(function (id) { var m = memberById(id); if (m) seen[memberGroup(m)] = true; });
    var keys = Object.keys(seen);
    return keys.length === 1 ? keys[0] : 'common';
  }

  function recomputeComposeCategory() {
    if (state.compose && state.compose.categoryAuto) state.compose.category = deriveCategory(state.compose.targetIds);
  }

  function renderCompose() {
    var c = state.compose || { title: '', body: '', targetIds: [], dueDate: '', category: 'common', categoryAuto: true };
    if (!c.category) { c.category = 'common'; c.categoryAuto = true; }
    var members = activeMembers().filter(function (m) { return String(m.id) !== String(state.me.id); });
    var picks = '';
    MEMBER_GROUPS.forEach(function (g) {
      var list = members.filter(function (m) { return memberGroup(m) === g; });
      if (!list.length) return;
      var allOn = list.every(function (m) { return c.targetIds.indexOf(m.id) >= 0; });
      var chips = list.map(function (m) {
        var on = c.targetIds.indexOf(m.id) >= 0;
        return '<button type="button" class="pick-chip' + (on ? ' on' : '') + '" data-action="toggle-target" data-id="' + esc(m.id) + '">' +
          avatarHtml(m.name, m.id) + esc(m.name) + (m.role ? ' <small>' + esc(m.role) + '</small>' : '') + '</button>';
      }).join('');
      picks += '<div class="group-block" data-group="' + g + '">' +
        '<div class="group-head"><span class="group-title">' + esc(GROUP_LABELS[g]) + ' <span class="group-count">' + list.length + '명</span></span>' +
        '<button type="button" class="gselect' + (allOn ? ' on' : '') + '" data-action="toggle-group-targets" data-group="' + g + '">' + (allOn ? '전체 해제' : esc(GROUP_LABELS[g]) + ' 전체') + '</button></div>' +
        '<div class="pick-grid">' + chips + '</div></div>';
    });
    if (!picks) picks = '<p class="card-sub">아직 추가된 교역자·직원이 없습니다. 관리자 메뉴의 「교역자·직원 관리」에서 초대 링크를 만들어 주세요.</p>';
    var catChips = TASK_CATEGORIES.map(function (k) {
      return '<button type="button" class="cat-chip' + (c.category === k ? ' on' : '') + '" data-action="set-compose-category" data-category="' + k + '">' + esc(GROUP_LABELS[k]) + '</button>';
    }).join('');
    var fileCount = state.pendingFiles.length;
    var maxFiles = maxFilesPerMessage();
    var filesHtml = state.pendingFiles.map(function (f, i) { return fileChipHtml(f, i, 'remove-pending-file'); }).join('');
    var prevScroller = document.querySelector('#overlay .overlay-body');
    var prevScroll = (prevScroller && prevScroller.querySelector('#composeForm')) ? prevScroller.scrollTop : 0;
    var composeBusy = !!(state.upload && state.upload.active);
    $('overlay').innerHTML =
      '<div class="overlay-head"><button type="button" class="icon-btn" data-action="close-overlay" aria-label="뒤로">←</button>' +
      '<div class="overlay-title">새 업무 지시<span class="overlay-sub">여러 교역자·직원에게 한 번에 지시할 수 있어요</span></div></div>' +
      '<div class="overlay-body"><form id="composeForm" class="form">' +
      '<div><div class="field-label">제목 <span class="hint">' + c.title.length + '/' + 80 + '</span></div><input class="input" id="composeTitle" maxlength="80" placeholder="예: 주일 2부 예배 안내문 제작" value="' + esc(c.title) + '"></div>' +
      '<div><div class="field-label">지시 내용 <span class="hint">첫 말풍선으로 표시됩니다</span></div><textarea class="textarea" id="composeBody" maxlength="5000" placeholder="무엇을, 언제까지, 어떻게 해 주면 되는지 적어 주세요.">' + esc(c.body) + '</textarea></div>' +
      '<div class="attach-field"><div class="field-label">파일 첨부 <span class="hint" id="composeFileHint">최대 ' + maxMBLabel() + ' · ' + maxFiles + '개 · ' + fileCount + '/' + maxFiles + '</span></div>' +
      '<button type="button" class="dropzone' + (fileCount ? ' has-files' : '') + '" id="composeDropzone" data-action="pick-file" data-target="compose" data-dropzone="compose" aria-label="파일을 여기에 끌어다 놓거나 눌러서 선택하세요">' +
      '<span class="dz-icon" aria-hidden="true">📎</span>' +
      '<span class="dz-main">파일을 여기에 <b>끌어다 놓거나</b> 눌러서 선택하세요</span>' +
      '<span class="dz-sub">' + (fileCount ? (fileCount + '개 첨부됨 · 더 끌어다 놓거나 눌러서 추가할 수 있어요') : '여러 파일 선택 가능 · 나누어 여러 번 놓아도 돼요 · ' + thresholdLabel() + ' 초과는 공유드라이브 직접 업로드') + '</span>' +
      '</button>' +
      '<div class="compose-files-box' + (filesHtml ? '' : ' hidden') + '" id="composeFilesBox">' +
      '<div class="files-summary"><span id="composeFilesSummary">총 ' + fileCount + '개 · ' + fmtSize(pendingTotalSize(state.pendingFiles)) + '</span><button type="button" class="link-btn" data-action="clear-pending-files">전체 비우기</button></div>' +
      '<div class="compose-files" id="composeFiles">' + filesHtml + '</div></div>' + composerPhotoRowHtml('compose') + '</div>' +
      '<div><div class="field-label">대상자 <span class="hint">' + c.targetIds.length + '명 선택</span></div><div id="targetPicks" class="target-picks">' + picks + '</div></div>' +
      '<div><div class="field-label">업무 분류 <span class="hint">' + (c.categoryAuto ? '대상자 직군에 맞춰 자동' : '직접 선택') + '</span></div><div class="cat-row" id="composeCategories">' + catChips + '</div></div>' +
      '<div><div class="field-label">마감일 <span class="hint">선택</span></div><input class="input" type="date" id="composeDue" value="' + esc(c.dueDate) + '"></div>' +
      '<div class="upload-progress hidden" id="uploadProgress" data-upload-progress="compose"></div>' +
      '<button type="submit" class="btn btn-yellow btn-block" id="composeSubmit" style="margin-top:4px"' + ((state.sendingTask || composeBusy) ? ' disabled' : '') + '>' + (state.sendingTask ? '지시 보내는 중…' : (state.composeCreatedTaskId ? '대화방 보기' : '지시 보내기')) + '</button>' +
      '<p class="card-sub"><span class="app-ver">앱 v' + esc(APP_VERSION) + '</span> · 지시하면 대상자에게 알림이 가고, 각 대상자별로 <b>미확인 → 확인 → 진행중 → 완료</b> 상태가 추적됩니다.</p>' +
      '</form></div>';
    if (prevScroll) {
      var nextScroller = document.querySelector('#overlay .overlay-body');
      if (nextScroller) nextScroller.scrollTop = prevScroll;
    }
    renderUploadProgress();
    if (state.upload && state.upload.active) {
      var upEl = $('uploadProgress');
      if (upEl && upEl.scrollIntoView) { try { upEl.scrollIntoView({ block: 'nearest' }); } catch (e) { /* ignore */ } }
    }
  }

  /* ---------- 업로드 진행률·이중 업로드 엔진 ----------
   * 소용량(임계치 이하): 파일마다 upload.simple 요청 1개로 Apps Script 경유 저장(파일별 순차 → 50MB 요청 한도 회피)
   * 대용량(임계치 초과~최대 1GB): upload.session 으로 받은 Google Drive Resumable 세션 URL에
   *   브라우저가 8MB 청크를 직접 PUT(실패 시 최대 3회 재시도, 어디까지 받았는지 먼저 확인) → upload.complete 로 연결 */
  function renderUploadProgress() {
    var u = state.upload;
    var els = document.querySelectorAll('[data-upload-progress]');
    for (var i = 0; i < els.length; i++) {
      var el = els[i];
      if (!u) { el.classList.add('hidden'); el.innerHTML = ''; continue; }
      var pct = Math.max(0, Math.min(100, Math.round(Number(u.percent || 0))));
      var html = '<div class="up-row"><span class="up-label">' + esc(u.label || '업로드 준비 중…') + '</span><span class="up-percent">' + pct + '%</span></div>' +
        '<div class="up-bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="' + pct + '"><span style="width:' + pct + '%"></span></div>';
      if (u.error) {
        html += '<div class="up-error">' + esc(u.error) + '</div>';
        if (u.canRetry) html += '<button type="button" class="btn btn-yellow btn-sm" data-action="retry-upload">남은 파일 다시 시도 (' + Number(u.remaining || 0) + '개)</button>';
      }
      el.innerHTML = html;
      el.classList.remove('hidden');
    }
    renderGlobalUploadBadge();
  }

  /* 전역 업로드 배지 — 다른 탭·화면에서도 진행률을 보여 준다 */
  function renderGlobalUploadBadge() {
    var el = $('uploadBadge');
    if (!el) return;
    var queue = state.uploadQueue || [];
    var activeJobs = 0, sumPct = 0, errCount = 0;
    queue.forEach(function (j) {
      if (j.status === 'uploading') { activeJobs++; sumPct += Number((state.upload && state.upload.jobId === j.jobId) ? state.upload.percent : (j.percent || 0)); }
      else if (j.status === 'queued') { activeJobs++; }
      else if (j.status === 'error') { errCount++; }
    });
    if (!activeJobs && !errCount) { el.classList.add('hidden'); el.innerHTML = ''; return; }
    var avg = activeJobs ? Math.round(sumPct / activeJobs) : 0;
    if (errCount && !activeJobs) el.innerHTML = '📎 업로드 멈춤 · 다시 시도 필요';
    else el.innerHTML = '📎 업로드 ' + activeJobs + '건 · ' + avg + '%' + (errCount ? ' · 실패 ' + errCount : '');
    el.classList.remove('hidden');
  }

  /* 중단된 업로드 재선택 배너 — upload.list 의 7일 이내 pending 중 열리지 않은 것 */
  function renderResumeBannerHtml() {
    var list = state.pendingUploads || [];
    if (!list.length) return '';
    var items = list.slice(0, 4).map(function (u) { return '<span class="resume-item">' + esc(u.name) + ' <small>' + fmtSize(u.size) + '</small></span>'; }).join('');
    return '<div class="resume-banner" id="resumeBanner">' +
      '<div class="resume-row"><span>📎 중단된 업로드 ' + list.length + '개</span>' +
      '<button type="button" class="btn btn-soft btn-sm" data-action="resume-pick-file">파일 다시 선택해 이어올리기</button></div>' +
      '<div class="resume-list">' + items + (list.length > 4 ? '<span class="resume-item">+' + (list.length - 4) + '개</span>' : '') + '</div></div>';
  }
  function renderPendingUploadBanner() {
    if (state.view === 'tasks' || (state.view === 'group' && state.activeRoomId)) renderMain();
  }

  function setUploadProgress(index, totalCount, bytesDone, totalBytes, labelSuffix) {
    if (!state.upload) return;
    var pct = totalBytes > 0 ? Math.floor(bytesDone / totalBytes * 100) : 0;
    if (pct > 99 && index >= totalCount) pct = 100;
    if (pct < 0) pct = 0;
    state.upload.index = index; state.upload.percent = pct;
    state.upload.label = '파일 ' + index + '/' + totalCount + ' · ' + pct + '% · ' + labelSuffix;
    renderUploadProgress();
  }

  function waitMs(ms) { return new Promise(function (resolve) { setTimeout(resolve, ms); }); }

  /* =====================================================================
   * v1.7.3 사진 최적화 업로드 엔진
   *  · 기본(자동 최적화): 긴 변 1600px 이하로 줄이고 고화질 JPEG(0.80) 로 다시 인코딩 → 4~6MB 휴대폰 사진이 150~350KB 로(체감 10배 빠름)
   *  · 원본 화질 토글이 켜져 있으면 압축하지 않고 그대로 올린다(10MB 초과는 기존 공유드라이브 직접 업로드)
   *  · 350KB 이하이면서 1600px 이하인 사진, GIF·SVG·문서 파일은 건드리지 않는다. EXIF 회전은 createImageBitmap(imageOrientation:'from-image') 로 보정
   * ===================================================================== */
  function blobToDataUrl(blob) {
    return new Promise(function (resolve, reject) {
      var fr = new FileReader();
      fr.onload = function () { resolve(String(fr.result)); };
      fr.onerror = function () { reject(new Error('파일을 읽지 못했습니다.')); };
      fr.readAsDataURL(blob);
    });
  }
  function decodeWithImgEl(file) {
    return new Promise(function (resolve, reject) {
      var url = URL.createObjectURL(file);
      var img = new Image();
      img.onload = function () {
        resolve({ source: img, width: img.naturalWidth || img.width, height: img.naturalHeight || img.height, close: function () { URL.revokeObjectURL(url); } });
      };
      img.onerror = function () { URL.revokeObjectURL(url); reject(new Error('이미지를 읽지 못했습니다: ' + (file.name || ''))); };
      img.src = url;
    });
  }
  function decodeImageForCanvas(file) {
    if (typeof createImageBitmap === 'function') {
      try {
        return createImageBitmap(file, { imageOrientation: 'from-image' }).then(function (bmp) {
          return { source: bmp, width: bmp.width, height: bmp.height, close: function () { try { bmp.close(); } catch (e) { /* ignore */ } } };
        }, function () { return decodeWithImgEl(file); });
      } catch (e) { /* fall through */ }
    }
    return decodeWithImgEl(file);
  }
  /* 사진 파일 → { blob, name, mime, size, compressed, width, height } */
  function optimizePhotoBlob(file, name) {
    var origMime = file.type || guessImageMime(file.name || '') || 'image/jpeg';
    if (!isCompressiblePhotoMime(origMime)) return Promise.resolve({ blob: file, name: name, mime: origMime, size: Number(file.size || 0), compressed: false });
    return decodeImageForCanvas(file).then(function (dec) {
      var w0 = dec.width, h0 = dec.height;
      var maxSide = Math.max(w0, h0);
      if (file.size <= PHOTO_SKIP_BYTES && maxSide <= PHOTO_MAX_DIM) {
        try { dec.close(); } catch (e) { /* ignore */ }
        return { blob: file, name: name, mime: origMime, size: Number(file.size || 0), compressed: false, width: w0, height: h0, skipped: true };
      }
      var scale = Math.min(1, PHOTO_MAX_DIM / maxSide);
      var w = Math.max(1, Math.round(w0 * scale)), h = Math.max(1, Math.round(h0 * scale));
      var canvas = document.createElement('canvas'); canvas.width = w; canvas.height = h;
      var ctx = canvas.getContext('2d');
      ctx.fillStyle = '#ffffff'; ctx.fillRect(0, 0, w, h);
      try { ctx.imageSmoothingEnabled = true; ctx.imageSmoothingQuality = 'high'; } catch (e2) { /* ignore */ }
      ctx.drawImage(dec.source, 0, 0, w, h);
      try { dec.close(); } catch (e3) { /* ignore */ }
      var outName = String(name || file.name || 'photo').replace(/\.[^.]+$/, '') + '.jpg';
      return new Promise(function (resolve) {
        canvas.toBlob(function (blob) {
          if (!blob || !blob.size || blob.size >= Number(file.size || 0)) {
            resolve({ blob: file, name: name, mime: origMime, size: Number(file.size || 0), compressed: false, width: w0, height: h0 });
            return;
          }
          resolve({ blob: blob, name: outName, mime: 'image/jpeg', size: blob.size, compressed: true, width: w, height: h, originalSize: Number(file.size || 0) });
        }, 'image/jpeg', PHOTO_JPEG_QUALITY);
      });
    }).catch(function () {
      return { blob: file, name: name, mime: origMime, size: Number(file.size || 0), compressed: false, fallback: true };
    });
  }
  function prepareUploadBlob(item) {
    var file = item.file;
    var mime = item.mime || file.type || 'application/octet-stream';
    var name = item.name || file.name || '첨부파일';
    if (willAutoCompressItem(item)) return optimizePhotoBlob(file, name);
    return Promise.resolve({ blob: file, name: name, mime: mime, size: Number(file.size || 0), compressed: false });
  }
  function uploadOneFile(item, ctx, onProgress) {
    onProgress(0);
    return prepareUploadBlob(item).then(function (prep) {
      item._uploadName = prep.name; item._uploadMime = prep.mime; item._uploadSize = prep.size; item._compressed = !!prep.compressed;
      // 최적화 결과가 임계치(10MB)를 넘으면(대용량 사진·원본 화질) 기존 공유드라이브 직접 업로드로 보낸다
      var p;
      if (Number(prep.size || 0) > directThresholdBytes()) {
        var directItem = { name: prep.name, mime: prep.mime, size: prep.size, kind: 'direct', file: prep.blob, previewUrl: item.previewUrl };
        p = uploadDirectFile(directItem, ctx, onProgress);
      } else {
        p = blobToDataUrl(prep.blob).then(function (dataUrl) {
          return api('upload.simple', { taskId: ctx.taskId, messageId: ctx.messageId, file: { name: prep.name, mime: prep.mime, data: dataUrl } }, { timeoutMs: 180000 });
        }).then(function (res) {
          onProgress(Number(prep.size || 0));
          return res.attachment;
        });
      }
      // v1.7.4: 내가 올린 사진은 512px 썸네일을 바로 만들어 wt-thumb-v1 에 넣어 둔다 — 새로고침 뒤에도 다시 안 받는다
      return p.then(function (att) {
        if (att && att.id && isImageMime(prep.mime)) return rememberOwnUploadedThumb(att, prep.blob, prep.mime).then(function () { return att; });
        return att;
      });
    });
  }

  function parseRangeEnd(rangeHeader) {
    var m = /bytes=(\d+)-(\d+)/.exec(String(rangeHeader || ''));
    return m ? Number(m[2]) : -1;
  }

  function putChunkOnce(uploadUrl, blob, start, end, total) {
    return fetch(uploadUrl, {
      method: 'PUT', cache: 'no-store',
      headers: { 'Content-Range': 'bytes ' + start + '-' + end + '/' + total },
      body: blob
    }).then(function (res) {
      if (res.status === 308) {
        var rng = res.headers.get('Range') || res.headers.get('range') || '';
        var re = parseRangeEnd(rng);
        return { file: null, next: re >= 0 ? re + 1 : end + 1, range: rng };
      }
      if (res.status === 200 || res.status === 201) {
        return res.json().then(function (j) { return { file: j, next: null }; }, function () { throw makeErr('드라이브 응답을 읽지 못했습니다.', 'PARSE'); });
      }
      var err = makeErr('드라이브 업로드 오류 (' + res.status + ')', 'HTTP_' + res.status);
      err.status = res.status;
      err.retryable = res.status >= 500 || res.status === 429 || res.status === 408;
      throw err;
    }, function () {
      var ne = makeErr('네트워크 오류로 업로드가 끊겼습니다.', 'NETWORK');
      ne.retryable = true;
      throw ne;
    });
  }

  /* 지금 어디까지 받았는지 Google Drive에 물어본다(Content-Range: bytes 별표/총량). */
  function queryUploadStatus(uploadUrl, total) {
    return fetch(uploadUrl, { method: 'PUT', cache: 'no-store', headers: { 'Content-Range': 'bytes */' + total }, body: null }).then(function (res) {
      if (res.status === 308) { var re = parseRangeEnd(res.headers.get('Range') || res.headers.get('range')); return { file: null, next: re >= 0 ? re + 1 : -1 }; }
      if (res.status === 200 || res.status === 201) return res.json().then(function (j) { return { file: j, next: null }; }, function () { return { file: null, next: -1 }; });
      return { file: null, next: -1 };
    }).catch(function () { return { file: null, next: -1 }; });
  }

  /* 청크 1개 전송 + 일시 오류(네트워크·5xx·429) 시 최대 3회 재시도. 재시도 전에 서버가 어디까지 받았는지 먼저 확인한다. */
  function putChunkWithRetry(uploadUrl, blob, start, end, total) {
    var attempt = 0;
    function tryOnce() {
      return putChunkOnce(uploadUrl, blob, start, end, total).then(function (r) { return r; }, function (err) {
        if (!err || !err.retryable || attempt >= 3) throw err;
        attempt++;
        return waitMs(900 * attempt).then(function () { return queryUploadStatus(uploadUrl, total); }).then(function (st) {
          if (st.file) return st;
          if (st.next === total) return queryUploadStatus(uploadUrl, total);
          if (st.next > end) return { file: null, next: st.next };
          return tryOnce();
        });
      });
    }
    return tryOnce();
  }

  function uploadDirectFile(item, ctx, onProgress) {
    var file = item.file;
    var total = Number(file.size);
    var chunkSize = uploadChunkBytes();
    var uploadId = '';
    return api('upload.session', { taskId: ctx.taskId, messageId: ctx.messageId, name: item.name, mime: item.mime || 'application/octet-stream', size: total }, { timeoutMs: 60000 }).then(function (sess) {
      if (!sess || !sess.uploadUrl || !sess.uploadId) throw makeErr('업로드 세션을 받지 못했습니다.', 'SESSION');
      uploadId = sess.uploadId;
      if (sess.chunkSize) chunkSize = Number(sess.chunkSize);
      var uploadUrl = sess.uploadUrl;
      var sent = 0;
      function next() {
        if (sent >= total) return queryUploadStatus(uploadUrl, total).then(function (st) { if (st.file) return st.file; throw makeErr('업로드가 끝나지 않았습니다. 다시 시도해 주세요.', 'UPLOAD'); });
        var end = Math.min(sent + chunkSize, total) - 1;
        var blob = file.slice(sent, end + 1);
        return putChunkWithRetry(uploadUrl, blob, sent, end, total).then(function (r) {
          if (r.file) { onProgress(total); return r.file; }
          var nextStart = (r.next === null || r.next === undefined) ? (end + 1) : r.next;
          if (nextStart <= sent) nextStart = end + 1;
          sent = nextStart;
          onProgress(Math.min(sent, total));
          return next();
        });
      }
      return next();
    }).then(function (driveFile) {
      if (!driveFile || !driveFile.id) throw makeErr('드라이브가 파일 ID를 돌려주지 않았습니다.', 'UPLOAD');
      return api('upload.complete', { uploadId: uploadId, fileId: driveFile.id }, { timeoutMs: 60000 });
    }).then(function (res) { return res.attachment; });
  }

  /* =====================================================================
   * v1.6.0 백그라운드 업로드 큐
   *  · job = { jobId, context:'group'|'msg'|'compose', taskId, messageId, files, nextIndex, results, status, percent, error, onAttachment }
   *  · 한 번에 잡 1개(파일 1개씩 순차) — 나머지는 queued. 채팅 입력·새 메시지·오버레이 닫기는 막지 않는다.
   *  · IndexedDB(≤50MB Blob)에 잡을 저장해 새로고침·앱 종료 뒤 자동 복원. 큰 파일은 upload.list 배너 → 재선택 이어올리기.
   * ===================================================================== */
  function newClientMsgId() {
    return 'c' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 10) + Math.random().toString(36).slice(2, 6);
  }

  function hasActiveUploads() {
    if (state.upload && state.upload.active) return true;
    return (state.uploadQueue || []).some(function (j) { return j.status === 'uploading' || j.status === 'queued'; });
  }

  function findGroupMessage(id) {
    var msgs = (state.group && state.group.messages) || [];
    for (var i = 0; i < msgs.length; i++) if (String(msgs[i].id) === String(id)) return msgs[i];
    return null;
  }

  /* v1.7.3: 낙관 말풍선에 사진 자리(로컬 blob 미리보기)를 미리 심는다 — 0ms 체감 대기 */
  function buildOptimisticPhotoAtts(files, clientMsgId) {
    var out = [];
    (files || []).forEach(function (f, i) {
      if (!isPhotoFile(f)) return;
      out.push({
        id: 'local-' + clientMsgId + '-' + i, local: true, fileIndex: i,
        name: f.name, mime: f.mime || (f.file && f.file.type) || 'image/jpeg', size: Number(f.size || 0),
        localUrl: f.previewUrl || '', uploading: true, failed: false
      });
    });
    return out;
  }
  /* 서버가 돌려준 첨부 + 아직 올라가지 않은 로컬 사진 자리(로컬)를 합쳐 유지한다 */
  function mergeServerAttachments(serverList, currentList) {
    var server = (serverList || []).slice();
    var seen = {};
    server.forEach(function (a) { if (a) seen[String(a.id)] = true; });
    (currentList || []).forEach(function (a) {
      if (!a) return;
      if (a.local) { server.push(a); return; }
      if (seen[String(a.id)]) return;
      if (a._localUrl || localPreviewByAttId[String(a.id)]) server.push(a);
    });
    return server;
  }

  /* 로컬 사진 미리보기(낙관 말풍선)가 서버 첨부로 바뀔 때 — 같은 blob 미리보기를 이어서 보여 줘 깜빡임이 없다 */
  function mergeAttachmentIntoMessage(msg, att, idx) {
    if (!msg || !att) return;
    var list = msg.attachments || (msg.attachments = []);
    var pos = -1;
    for (var k = 0; k < list.length; k++) {
      if (list[k] && list[k].local && Number(list[k].fileIndex) === idx) { pos = k; break; }
    }
    if (pos >= 0) list[pos] = att; else list.push(att);
  }
  function findMessageInList(list, messageId) {
    for (var i = 0; i < (list || []).length; i++) if (String(list[i].id) === String(messageId)) return list[i];
    return null;
  }
  /* 업로드 완료 파일을 열려 있는 화면(채팅방·대화방·작성 결과)에 붙인다 */
  function applyUploadedAttachment(job, att, index) {
    if (!job || !att) return;
    var idx = (index === undefined || index === null) ? -1 : Number(index);
    var f = (idx >= 0 && job.files) ? job.files[idx] : null;
    if (f && f.previewUrl) {
      att._localUrl = f.previewUrl;
      localPreviewByAttId[String(att.id)] = f.previewUrl;
    }
    if (job.context === 'group') {
      var g = state.group;
      var jobRoom = String(job.taskId || GROUP_ID);
      if (g && g.messages && String(g.roomId || GROUP_ID) === jobRoom) {
        mergeAttachmentIntoMessage(findMessageInList(g.messages, job.messageId), att, idx);
        writeGroupCache();
        if (state.view === 'group' && state.overlayMode === null && String(state.activeRoomId) === jobRoom) renderGroupMessagesOnly(true);
      }
    } else if (job.context === 'msg') {
      var d = state.taskDetail;
      if (d && state.overlayMode === 'task' && String(state.openTaskId) === String(job.taskId)) {
        mergeAttachmentIntoMessage(findMessageInList(d.messages, job.messageId), att, idx);
        updateRoomDynamic();
        var scroller = $('chatScroll');
        var near = !scroller || (scroller.scrollHeight - scroller.scrollTop - scroller.clientHeight < 160);
        if (near) scrollRoomToBottom(true);
      }
    } else if (job.context === 'compose') {
      if (state.composeResult && state.composeResult.detail) mergeAttachmentIntoMessage(findMessageInList(state.composeResult.detail.messages, job.messageId), att, idx);
    }
    renderUploadProgress();
  }

  /* 낙관 사진 자리(로컬 미리보기)에 업로드 실패 표시를 켜고 끈다 */
  function eachJobMessage(job, fn) {
    if (!job) return;
    if (job.context === 'group') {
      var g = state.group;
      if (g && g.messages && String(g.roomId || GROUP_ID) === String(job.taskId || GROUP_ID)) { var gm = findMessageInList(g.messages, job.messageId); if (gm) fn(gm); }
    } else if (job.context === 'msg') {
      var d = state.taskDetail;
      if (d && String(state.openTaskId) === String(job.taskId)) { var dm = findMessageInList(d.messages, job.messageId); if (dm) fn(dm); }
    } else if (job.context === 'compose') {
      if (state.composeResult && state.composeResult.detail) { var cm = findMessageInList(state.composeResult.detail.messages, job.messageId); if (cm) fn(cm); }
    }
  }
  function refreshJobMessageView(job) {
    if (!job) return;
    if (job.context === 'group') {
      if (state.view === 'group' && !state.overlayMode && String(state.activeRoomId) === String(job.taskId || GROUP_ID)) renderGroupMessagesOnly(false);
    } else if (job.context === 'msg') {
      if (state.overlayMode === 'task' && String(state.openTaskId) === String(job.taskId)) updateRoomDynamic();
    }
  }
  function setJobPlaceholderFlag(job, idx, key, val) {
    if (!job || idx === undefined || idx === null || idx < 0) return;
    var hit = false;
    eachJobMessage(job, function (m) {
      (m.attachments || []).forEach(function (a) { if (a && a.local && Number(a.fileIndex) === Number(idx)) { a[key] = val; hit = true; } });
    });
    if (hit) refreshJobMessageView(job);
  }
  function clearJobPlaceholderFlags(job) {
    eachJobMessage(job, function (m) {
      (m.attachments || []).forEach(function (a) { if (a && a.local) { a.failed = false; a.uploading = true; } });
    });
    refreshJobMessageView(job);
  }
  function jobRemainingCount(job) {
    if (!job || !job.files) return 0;
    if (job.completed) { var done = 0; for (var k in job.completed) if (Object.prototype.hasOwnProperty.call(job.completed, k) && job.completed[k]) done++; return Math.max(0, job.files.length - done); }
    return Math.max(0, job.files.length - Number(job.nextIndex || 0));
  }

  /* ---------- IndexedDB (wt_uploads_v1) ---------- */
  function openUploadDb() {
    return new Promise(function (resolve, reject) {
      try {
        if (typeof indexedDB === 'undefined') { reject(new Error('no indexedDB')); return; }
        var req = indexedDB.open(UPLOAD_IDB_NAME, 1);
        req.onupgradeneeded = function () { try { if (!req.result.objectStoreNames.contains(UPLOAD_IDB_STORE)) req.result.createObjectStore(UPLOAD_IDB_STORE, { keyPath: 'jobId' }); } catch (e) { /* ignore */ } };
        req.onsuccess = function () { resolve(req.result); };
        req.onerror = function () { reject(req.error || new Error('idb open error')); };
      } catch (e) { reject(e); }
    });
  }
  function idbPutJob(rec) {
    return openUploadDb().then(function (db) {
      return new Promise(function (resolve) {
        try {
          var tx = db.transaction(UPLOAD_IDB_STORE, 'readwrite');
          tx.objectStore(UPLOAD_IDB_STORE).put(rec);
          tx.oncomplete = function () { resolve(true); };
          tx.onerror = function () { resolve(false); };
        } catch (e) { resolve(false); }
      });
    }).catch(function () { return false; });
  }
  function idbDeleteJob(jobId) {
    return openUploadDb().then(function (db) {
      return new Promise(function (resolve) {
        try {
          var tx = db.transaction(UPLOAD_IDB_STORE, 'readwrite');
          tx.objectStore(UPLOAD_IDB_STORE).delete(jobId);
          tx.oncomplete = function () { resolve(true); };
          tx.onerror = function () { resolve(false); };
        } catch (e) { resolve(false); }
      });
    }).catch(function () { return false; });
  }
  function idbGetAllJobs() {
    return openUploadDb().then(function (db) {
      return new Promise(function (resolve) {
        try {
          var tx = db.transaction(UPLOAD_IDB_STORE, 'readonly');
          var rq = tx.objectStore(UPLOAD_IDB_STORE).getAll();
          rq.onsuccess = function () { resolve(rq.result || []); };
          rq.onerror = function () { resolve([]); };
        } catch (e) { resolve([]); }
      });
    }).catch(function () { return []; });
  }

  function saveUploadJobToIdb(job) {
    try {
      if (!job || job.context === 'compose' || !state.token) return;
      var rec = { jobId: job.jobId, tokenHash: hashStr(state.token), context: job.context, taskId: job.taskId, messageId: job.messageId, nextIndex: job.nextIndex, files: [] };
      for (var i = 0; i < job.files.length; i++) {
        var f = job.files[i];
        var blob = f.file || null;
        if (blob && Number(blob.size || 0) <= UPLOAD_IDB_MAX_BLOB) {
          rec.files.push({ name: f.name, size: Number(f.size || blob.size || 0), mime: f.mime || blob.type || '', kind: f.kind || '', blob: blob });
        } else {
          rec.files.push({ name: f.name, size: Number(f.size || 0), mime: f.mime || '', kind: f.kind || '', blob: null });
        }
      }
      idbPutJob(rec);
    } catch (e) { /* ignore */ }
  }

  /* 로그인 뒤 IndexedDB 에 남은 잡 복원 — Blob 이 다 있는 잡만 자동 이어올리기(없으면 upload.list 배너로 안내) */
  function restoreUploadsFromIdb() {
    if (!state.token) return;
    var th = hashStr(state.token);
    idbGetAllJobs().then(function (list) {
      var restored = 0;
      (list || []).forEach(function (rec) {
        if (!rec || rec.tokenHash !== th || !rec.files || !rec.files.length) return;
        if ((state.uploadQueue || []).some(function (j) { return j.jobId === rec.jobId; })) return;
        if (rec.files.some(function (f) { return !f.blob; })) return;   // 큰 파일(Blob 미보관)은 배너로 재선택
        var files = rec.files.map(function (f) {
          return { name: f.name, mime: f.mime, size: Number(f.size || 0), kind: f.kind || (Number(f.size || 0) > directThresholdBytes() ? 'direct' : 'small'), file: f.blob };
        });
        restored++;
        var ctx = (rec.context === 'compose') ? 'msg' : rec.context;
        enqueueUploadJob({ jobId: rec.jobId, context: ctx, taskId: rec.taskId, messageId: rec.messageId, files: files, nextIndex: 0, results: [], restored: true });
      });
      if (restored) toast('중단된 업로드 ' + restored + '건을 이어서 올리고 있어요.', 3500);
    }).catch(function () { /* ignore */ });
  }

  /* upload.list 로 7일 이내 pending 세션을 확인해 「중단된 업로드」 배너로 안내 */
  function syncPendingUploads() {
    if (!state.loggedIn || !state.token) return Promise.resolve();
    return api('upload.list', {}).then(function (data) {
      var list = (data && data.uploads) || [];
      var covered = {};
      (state.uploadQueue || []).forEach(function (j) {
        ((j.files || [])).forEach(function (f) { covered[String(j.messageId) + '|' + String(f.name) + '|' + Number(f.size || 0)] = true; });
      });
      state.pendingUploads = list.filter(function (u) { return !covered[String(u.messageId) + '|' + String(u.name) + '|' + Number(u.size || 0)]; });
      if (state.view === 'tasks' || (state.view === 'group' && state.activeRoomId)) renderMain();
    }).catch(function () { /* 업무 시간 밖 등은 무시 */ });
  }

  function handleResumeFiles(fileList) {
    var all = Array.prototype.slice.call(fileList || []);
    if (!all.length) return;
    var list = (state.pendingUploads || []).slice();
    var matched = 0;
    all.forEach(function (file) {
      var idx = -1;
      for (var i = 0; i < list.length; i++) {
        if (String(list[i].name) === String(file.name) && Number(list[i].size) === Number(file.size || 0)) { idx = i; break; }
      }
      if (idx < 0) { toast('이어올릴 중단 업로드와 같은 파일(이름·크기)이 아니에요: ' + file.name, 3200); return; }
      var upload = list.splice(idx, 1)[0];
      matched++;
      resumePendingUpload(upload, file);
    });
    if (!matched) return;
    state.pendingUploads = list;
    renderPendingUploadBanner();
  }

  function nextSetResumeProgress(upload, file, sent, total) {
    var pct = total > 0 ? Math.min(99, Math.floor(sent / total * 100)) : 0;
    state.upload = { context: 'resume', active: true, index: 1, percent: pct, label: '이어올리기 · ' + upload.name + ' · ' + pct + '%', error: '', canRetry: false, remaining: 1 };
    renderUploadProgress();
  }

  /* upload.resume 의 세션 URI 로 받은 만큼(오프셋 확인 후)부터 이어서 PUT → upload.complete */
  function resumePendingUpload(upload, file) {
    return api('upload.resume', { uploadId: upload.uploadId }).then(function (info) {
      var total = Number(info.size || upload.size || file.size);
      var chunkSize = Number(info.chunkSize || uploadChunkBytes());
      var uploadUrl = info.uploadUrl;
      nextSetResumeProgress(upload, file, 0, total);
      return queryUploadStatus(uploadUrl, total).then(function (st) {
        if (st.file) return st.file;
        var sent = (st.next && st.next > 0) ? Math.min(st.next, total) : 0;
        function next() {
          if (sent >= total) return queryUploadStatus(uploadUrl, total).then(function (st3) { if (st3.file) return st3.file; throw makeErr('업로드가 끝나지 않았습니다.', 'UPLOAD'); });
          var end = Math.min(sent + chunkSize, total) - 1;
          var blob = file.slice(sent, end + 1);
          return putChunkWithRetry(uploadUrl, blob, sent, end, total).then(function (r) {
            if (r.file) return r.file;
            var nextStart = (r.next === null || r.next === undefined) ? (end + 1) : r.next;
            if (nextStart <= sent) nextStart = end + 1;
            sent = Math.min(nextStart, total);
            nextSetResumeProgress(upload, file, sent, total);
            return next();
          });
        }
        return next();
      }).then(function (driveFile) {
        if (!driveFile || !driveFile.id) throw makeErr('드라이브가 파일 ID를 돌려주지 않았습니다.', 'UPLOAD');
        return api('upload.complete', { uploadId: upload.uploadId, fileId: driveFile.id }, { timeoutMs: 60000 });
      });
    }).then(function (res) {
      state.upload = null; renderUploadProgress();
      var att = res && res.attachment;
      if (att) applyUploadedAttachment({ context: isRoomIdValue(upload.taskId) ? 'group' : 'msg', taskId: upload.taskId, messageId: upload.messageId }, att);
      toast('이어올리기를 마쳤어요: ' + upload.name, 3200);
    }).catch(function (e) {
      state.upload = null; renderUploadProgress();
      if (e && e.code === 'SESSION_EXPIRED') {
        toast('업로드 세션이 오래되어(7일) 이어올릴 수 없어요. 메시지에서 파일을 다시 올려 주세요.', 4200);
      } else {
        toast('이어올리지 못했습니다: ' + (e && e.message ? e.message : e), 3600);
      }
    });
  }

  /* ---------- 잡 큐 엔진 ---------- */
  function enqueueUploadJob(job) {
    job.jobId = job.jobId || ('job-' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 8));
    job.status = 'queued';
    job.nextIndex = Number(job.nextIndex || 0);
    job.results = job.results || [];
    job.error = '';
    job.percent = 0;
    job.totalBytes = pendingTotalSize(job.files);
    if (!job.onAttachment) job.onAttachment = function (att, idx) { applyUploadedAttachment(job, att, idx); };
    state.uploadQueue.push(job);
    saveUploadJobToIdb(job);
    renderGlobalUploadBadge();
    runNextUploadJob();
    return job;
  }

  function runNextUploadJob() {
    if (state.uploadJob) return;
    var queue = state.uploadQueue || [];
    var next = null;
    for (var i = 0; i < queue.length; i++) { if (queue[i].status === 'queued') { next = queue[i]; break; } }
    if (!next) { renderGlobalUploadBadge(); return; }
    if (typeof navigator !== 'undefined' && navigator.onLine === false) { renderGlobalUploadBadge(); return; }   // online 이벤트에서 재개
    state.uploadJob = next;
    next.status = 'uploading';
    var totalCount = next.files.length;
    var totalBytes = pendingTotalSize(next.files);
    var doneBefore = 0;
    for (var k = 0; k < next.nextIndex; k++) doneBefore += Number(next.files[k].size || 0);
    next.totalBytes = totalBytes;
    state.upload = { context: next.context, active: true, index: next.nextIndex, percent: totalBytes ? Math.floor(doneBefore / totalBytes * 100) : 0, label: '업로드 준비 중…', error: '', canRetry: false, remaining: jobRemainingCount(next), jobId: next.jobId };
    renderUploadProgress(); refreshOpenRoomFoot();
    runUploadJob(next).then(function (list) {
      next.status = 'done';
      try { idbDeleteJob(next.jobId); } catch (e) { /* ignore */ }
      if (state.uploadJob === next) state.uploadJob = null;
      if (state.upload && state.upload.jobId === next.jobId) state.upload = null;
      if (state.failedUploadJob === next) state.failedUploadJob = null;
      var idx = state.uploadQueue.indexOf(next); if (idx >= 0) state.uploadQueue.splice(idx, 1);
      renderUploadProgress(); renderGlobalUploadBadge(); refreshOpenRoomFoot();
      if (next.onDone) { try { next.onDone(list); } catch (e2) { /* ignore */ } }
      runNextUploadJob();
    }, function (err) {
      next.status = 'error';
      next.error = (err && err.message) || String(err);
      if (state.uploadJob === next) state.uploadJob = null;
      state.failedUploadJob = next;
      var totalCount2 = next.files.length;
      if (state.upload && state.upload.jobId === next.jobId) {
        state.upload.active = false;
        state.upload.percent = Number(next.percent || state.upload.percent || 0);
        state.upload.error = '파일 ' + Math.min(next.nextIndex + 1, totalCount2) + '/' + totalCount2 + '에서 멈췄어요: ' + next.error;
        state.upload.canRetry = jobRemainingCount(next) > 0;
        state.upload.remaining = jobRemainingCount(next);
      }
      renderUploadProgress(); renderGlobalUploadBadge(); refreshOpenRoomFoot();
      if (next.onError) { try { next.onError(err); } catch (e3) { /* ignore */ } }
      // 다음 잡은 큐에 두되, 실패 배너(state.upload)가 남아 있지 않으면 이어서 실행
      if (!state.upload) runNextUploadJob();
    });
  }

  function refreshOpenRoomFoot() {
    if (state.overlayMode === 'task' && $('roomFoot') && state.taskDetail) renderRoomFoot();
    if (state.view === 'group' && state.overlayMode === null && state.activeRoomId && $('groupFoot')) renderGroupFoot();
  }

  function jobConcurrency(job) {
    var files = job.files || [];
    if (files.length < 2) return 1;
    for (var i = 0; i < files.length; i++) if (!isPhotoFile(files[i])) return 1;   // 사진 묶음만 병렬 — 문서·일반 파일은 기존 순차
    return PHOTO_UPLOAD_CONCURRENCY;
  }
  function firstUnfinishedIndex(completed, totalCount) { for (var i = 0; i < totalCount; i++) if (!completed[i]) return i; return totalCount; }
  function runUploadJob(job) {
    var conc = jobConcurrency(job);
    if (conc > 1) return runUploadJobParallel(job, conc);
    var totalCount = job.files.length;
    var totalBytes = job.totalBytes || pendingTotalSize(job.files);
    var doneBefore = 0;
    for (var k = 0; k < job.nextIndex; k++) doneBefore += Number(job.files[k].size || 0);
    function step(i, doneBytes) {
      if (job.cancelled) return Promise.reject(makeErr('업로드를 멈췄습니다.', 'CANCELLED'));
      if (i >= totalCount) return Promise.resolve(job.results.slice());
      var item = job.files[i];
      var direct = isDirectItem(item);
      var suffix = direct ? '공유드라이브 직접 업로드 중' : (isPhotoFile(item) ? '사진 업로드 중' : '업로드 중');
      setUploadProgress(i + 1, totalCount, doneBytes, totalBytes, suffix);
      return uploadOneFile(item, { taskId: job.taskId, messageId: job.messageId }, function (fileDone) {
        var b = doneBytes + Math.max(0, Math.min(Number(item.size || 0), Number(fileDone || 0)));
        setUploadProgress(i + 1, totalCount, b, totalBytes, suffix);
      }).then(function (att) {
        job.results.push(att);
        job.nextIndex = i + 1;
        job.percent = totalBytes ? Math.min(99, Math.floor((doneBytes + Number(item.size || 0)) / totalBytes * 100)) : 0;
        if (job.onAttachment) { try { job.onAttachment(att, i, job); } catch (e) { /* ignore */ } }
        if (job.nextIndex < totalCount) saveUploadJobToIdb(job);
        return step(i + 1, doneBytes + Number(item.size || 0));
      });
    }
    return step(job.nextIndex, doneBefore).then(function (list) {
      if (state.upload && state.upload.jobId === job.jobId) { state.upload.active = false; state.upload.percent = 100; state.upload.label = '파일 ' + totalCount + '/' + totalCount + ' · 100% · 업로드 완료'; }
      renderUploadProgress();
      return list;
    }, function (err) {
      setJobPlaceholderFlag(job, job.nextIndex, 'failed', true);
      if (state.upload && state.upload.jobId === job.jobId) {
        state.upload.active = false;
        state.upload.error = '파일 ' + Math.min(job.nextIndex + 1, totalCount) + '/' + totalCount + '에서 멈췄어요: ' + ((err && err.message) || err);
        state.upload.canRetry = jobRemainingCount(job) > 0;
        state.upload.remaining = jobRemainingCount(job);
      }
      renderUploadProgress();
      throw err;
    });
  }

  /* v1.7.3: 사진 묶음은 최대 3장을 동시에 올린다(서버는 기존 upload.simple 그대로·한도 100개/1GB 유지).
   * 하나가 실패하면 새 전송을 멈추고, 이미 끝난 사진은 그대로 두어 「남은 파일 다시 시도」가 실패한 것만 다시 올린다. */
  function runUploadJobParallel(job, conc) {
    var files = job.files;
    var totalCount = files.length;
    var totalBytes = job.totalBytes || pendingTotalSize(files);
    var completed = job.completed || (job.completed = {});
    var ctx = { taskId: job.taskId, messageId: job.messageId };
    function doneBytesNow() { var b = 0; for (var k = 0; k < totalCount; k++) if (completed[k]) b += Number(files[k].size || 0); return b; }
    function doneCount() { var n = 0; for (var k = 0; k < totalCount; k++) if (completed[k]) n++; return n; }
    return new Promise(function (resolve, reject) {
      var cursor = 0, inFlight = 0, failed = false, firstErr = null, failedIdx = -1, finished = false;
      function finish() {
        if (finished) return; finished = true;
        job.results = files.map(function (_, k) { return completed[k]; });
        job.nextIndex = totalCount;
        if (state.upload && state.upload.jobId === job.jobId) { state.upload.active = false; state.upload.percent = 100; state.upload.label = '파일 ' + totalCount + '/' + totalCount + ' · 100% · 업로드 완료'; }
        renderUploadProgress();
        resolve(job.results.slice());
      }
      function launch() {
        if (failed) { if (inFlight === 0) reject(firstErr); return; }
        while (inFlight < conc && cursor < totalCount) {
          var i = cursor++;
          if (completed[i]) continue;
          inFlight++;
          (function (idx) {
            var item = files[idx];
            var suffix = isPhotoFile(item) ? '사진 업로드 중' : '업로드 중';
            job.nextIndex = firstUnfinishedIndex(completed, totalCount);
            setUploadProgress(Math.min(doneCount() + 1, totalCount), totalCount, doneBytesNow(), totalBytes, suffix);
            uploadOneFile(item, ctx, function () { /* upload.simple 은 요청 1개로 끝나 완료 시점에 반영 */ }).then(function (att) {
              inFlight--;
              completed[idx] = att; job.results[idx] = att;
              job.nextIndex = firstUnfinishedIndex(completed, totalCount);
              job.percent = totalBytes ? Math.min(99, Math.floor(doneBytesNow() / totalBytes * 100)) : 0;
              setUploadProgress(Math.min(doneCount(), totalCount), totalCount, doneBytesNow(), totalBytes, suffix);
              if (job.onAttachment) { try { job.onAttachment(att, idx, job); } catch (e) { /* ignore */ } }
              if (firstUnfinishedIndex(completed, totalCount) >= totalCount) finish();
              else launch();
            }, function (err) {
              inFlight--;
              if (!failed) { failed = true; firstErr = err; failedIdx = idx; }
              if (inFlight === 0) {
                job.nextIndex = firstUnfinishedIndex(completed, totalCount);
                setJobPlaceholderFlag(job, failedIdx, 'failed', true);
                if (state.upload && state.upload.jobId === job.jobId) {
                  state.upload.active = false;
                  state.upload.error = '파일 ' + Math.min(failedIdx + 1, totalCount) + '/' + totalCount + '에서 멈췄어요: ' + ((err && err.message) || err);
                  state.upload.canRetry = jobRemainingCount(job) > 0;
                  state.upload.remaining = jobRemainingCount(job);
                }
                renderUploadProgress();
                reject(firstErr);
              }
            });
          })(i);
        }
        if (!failed && inFlight === 0 && firstUnfinishedIndex(completed, totalCount) >= totalCount) finish();
      }
      launch();
    });
  }

  function openTaskFromCompose(taskId) {
    var res = state.composeResult;
    var detail = (res && res.detail && String(res.taskId) === String(taskId)) ? res.detail : null;
    state.compose = null; state.pendingFiles = []; state.composeCreatedTaskId = '';
    state.sendingTask = false;
    state.composeResult = null;
    if (detail) openTask(taskId, { preloaded: detail });
    else openTask(taskId);
  }

  /* 새 업무 목록 요약을 목록 맨 앞에 바로 끼워 넣는다(별도 전체 sync 없이 목록이 최신 상태가 됨) */
  function upsertTaskSummary(summary, taskId) {
    if (!summary) return;
    var id = String(summary.id || taskId || '');
    if (!id) return;
    var list = state.tasks || (state.tasks = []);
    for (var i = 0; i < list.length; i++) if (String(list[i].id) === id) { list.splice(i, 1); break; }
    list.unshift(summary);
  }

  function appendAttachmentToDetail(detail, messageId, att, idx) {
    if (!detail || !att) return;
    var msgs = detail.messages || [];
    for (var i = 0; i < msgs.length; i++) {
      if (String(msgs[i].id) === String(messageId)) { mergeAttachmentIntoMessage(msgs[i], att, idx); break; }
    }
  }

  /* res: task.create 응답 ({ taskId, task, detail, dataVersion }) — detail 이 있으면 task.get 없이 바로 대화방을 연다 */
  function finishComposeSuccess(res) {
    res = res || {};
    var taskId = res.taskId || res.id || state.composeCreatedTaskId;
    var detail = (res.detail && res.detail.task && String(res.detail.task.id) === String(taskId)) ? res.detail : null;
    state.sendingTask = false;
    state.composeCreatedTaskId = '';
    state.composeResult = null;
    state.overlayMode = null; state.compose = null; state.pendingFiles = [];
    if (res.dataVersion) state.dataVersion = res.dataVersion;
    renderOverlay();
    toast('업무를 지시했어요. 대상자에게 알림을 보냈습니다.');
    if (detail) openTask(taskId, { preloaded: detail });
    else openTask(taskId);
  }

  function retryUpload() {
    var job = state.failedUploadJob;
    if (!job) {
      // 대기 중(queued) 잡만 있으면 다시 실행
      if (!state.uploadJob) runNextUploadJob();
      return;
    }
    if (state.upload && state.upload.active) return;
    job.status = 'queued';
    job.cancelled = false;
    job.error = '';
    clearJobPlaceholderFlags(job);
    state.failedUploadJob = null;
    if (job.context === 'compose' && state.overlayMode === 'compose') state.sendingTask = true;
    state.upload = null;
    renderUploadProgress();
    if (job.context === 'compose' && state.overlayMode === 'compose') renderCompose();
    if (job.context === 'msg' && state.overlayMode === 'task') renderRoomFoot();
    runNextUploadJob();
  }

  function submitCompose() {
    if (state.sendingTask) return;
    var c = state.compose;
    if (!c) return;
    if (state.composeCreatedTaskId) { openTaskFromCompose(state.composeCreatedTaskId); return; }
    var title = (c.title || '').trim();
    var body = (c.body || '').trim();
    if (!title) { toast('업무 제목을 입력하세요.'); var ti = $('composeTitle'); if (ti) ti.focus(); return; }
    if (!body && !state.pendingFiles.length) { toast('지시 내용을 입력하세요.'); var bi = $('composeBody'); if (bi) bi.focus(); return; }
    if (!c.targetIds.length) { toast('업무를 받을 교역자·직원을 선택하세요.'); return; }
    state.sendingTask = true;
    var files = state.pendingFiles.slice();
    renderCompose();   // 버튼을 바로 「지시 보내는 중…」으로 바꾸고 비활성화(중복 클릭 방지)
    api('task.create', {
      title: title, content: body, targetIds: c.targetIds.slice(), dueDate: c.dueDate || '', category: c.category || 'common', attachmentCount: files.length
    }, { timeoutMs: 90000 }).then(function (res) {
      state.composeResult = res;
      state.composeCreatedTaskId = res.taskId;
      if (res.dataVersion) state.dataVersion = res.dataVersion;
      upsertTaskSummary(res.task, res.taskId);   // 목록에도 바로 반영
      if (!files.length) { finishComposeSuccess(res); return null; }
      var job = enqueueUploadJob({
        context: 'compose', taskId: res.taskId, messageId: res.messageId, files: files, nextIndex: 0, results: [],
        onAttachment: function (att, idx) { appendAttachmentToDetail(res.detail, res.messageId, att, idx); }
      });
      job.onDone = function () {
        // 업로드 중에 작성 화면을 닫았으면 화면 전환 없이 알림만
        if (state.overlayMode === 'compose' && state.composeCreatedTaskId === res.taskId) finishComposeSuccess(res);
        else {
          state.sendingTask = false; state.composeCreatedTaskId = ''; state.composeResult = null;
          toast('업무와 파일을 모두 보냈어요.');
          syncNow({ silent: true, badge: false, noRender: true }).then(function () { renderChrome(); });
        }
      };
      job.onError = function (e) {
        if (e && e.code === 'CANCELLED') return;
        state.sendingTask = false;
        if (state.overlayMode === 'compose') { renderCompose(); toast('업무는 저장됐지만 파일을 올리다 멈췄어요: ' + (e && e.message ? e.message : e), 4000); }
        else toast('파일을 올리다 멈췄어요: ' + (e && e.message ? e.message : e), 4000);
      };
      renderCompose();
      return null;
    }).catch(function (e) {
      state.sendingTask = false;
      if (e && e.code === 'CANCELLED') { renderCompose(); return; }
      renderCompose();
      toast('지시를 보내지 못했습니다: ' + e.message);
    });
  }


  /* ---------- 관리자 ---------- */
  function openAdmin(view) {
    state.adminView = view;
    state.memberEditId = null;
    state.nasEditId = null;
    state.overlayMode = 'admin';
    if (view === 'scopes') {
      // v1.8.1: 일지권한 목록은 열 때마다 서버에서 최신으로 받는다(메모리 전용)
      state.worklog.scopeAdmin.editId = '';
      state.worklog.scopeAdmin.busy = false;
      loadWorklogScopes();
    }
    renderOverlay();
  }

  function renderAdmin() {
    if (state.adminView === 'members') return renderAdminMembers();
    if (state.adminView === 'scopes') return renderAdminScopes();
    if (state.adminView === 'nas') return renderAdminNas();
    if (state.adminView === 'worship') return renderAdminWorship();
    return renderAdminSystem();
  }

  function memberEditFormHtml(m) {
    var raw = m.flexHoursRaw || '';
    return '<form id="memberEditForm" class="member-edit-form" data-member="' + esc(m.id) + '">' +
      '<div class="row"><input class="input" id="editName" value="' + esc(m.name) + '" maxlength="20" placeholder="이름" aria-label="이름">' +
      '<select class="select" id="editGroup" aria-label="직군">' + groupSelectOptions(memberGroup(m)) + '</select></div>' +
      '<div class="row" style="margin-top:8px"><input class="input" id="editRole" list="roleOptions" value="' + esc(m.role || '') + '" maxlength="20" placeholder="직분 (예: 권사·집사·목사)" aria-label="직분">' +
      '<select class="select" id="editFlexHours" aria-label="근무시간">' +
      '<option value=""' + (raw === '' ? ' selected' : '') + '>근무시간: 자동(역할 기본)</option>' +
      '<option value="Y"' + (raw === 'Y' ? ' selected' : '') + '>유동(언제든)</option>' +
      '<option value="N"' + (raw === 'N' ? ' selected' : '') + '>공통(09:30~17:30)</option></select></div>' +
      '<div class="row" style="margin-top:8px; justify-content:flex-end"><button type="submit" class="btn btn-yellow btn-sm">저장</button><button type="button" class="btn btn-ghost btn-sm" data-action="member-edit-cancel">취소</button></div>' +
      '</form>';
  }

  function renderAdminMembers() {
    var members = state.members.slice().sort(function (a, b) { return (b.active ? 1 : 0) - (a.active ? 1 : 0) || String(a.createdAt).localeCompare(String(b.createdAt)); });
    var canShare = (typeof navigator !== 'undefined' && typeof navigator.share === 'function');
    var html = '<div class="overlay-head"><button type="button" class="icon-btn" data-action="admin-back" aria-label="뒤로">←</button>' +
      '<div class="overlay-title">교역자·직원 관리<span class="overlay-sub">초대 링크를 카톡으로 보내면 한 번 눌러 자동 로그인됩니다</span></div></div>' +
      '<div class="overlay-body"><div class="section" style="padding-bottom:0"><div class="card invite-help"><div class="card-title">초대 보내기 <span class="hint" style="font-weight:600;color:var(--sub-2);font-size:11.5px">PC·휴대폰 모두 가능</span></div>' +
      '<p class="card-sub">· <b>💬 카톡용 문구 복사</b> → 카톡에 붙여넣기 (PC 카톡은 Ctrl+V)<br>· <b>🔗 초대 링크 복사</b> → 링크만 복사<br>· <b># 초대 코드 복사</b> → 링크가 안 열릴 때 코드만 복사<br>· 휴대폰은 <b>📤 공유하기</b>로 카톡·문자 공유 시트를 열 수 있어요.<br>· 복사가 막힌 브라우저에서는 <b>보기·직접 복사</b> 창이 열립니다.</p></div></div>' +
      '<form id="adminAddForm" class="section" style="padding-bottom:0">' +
      '<div class="card"><div class="card-title">새 교역자·직원 추가</div>' +
      '<div class="row"><input class="input" id="newName" placeholder="이름" maxlength="20" aria-label="이름"><select class="select" id="newGroup" aria-label="직군">' + groupSelectOptions('pastor') + '</select></div>' +
      '<div class="row" style="margin-top:8px"><input class="input" id="newRole" list="roleOptions" placeholder="직분 (예: 목사·전도사·사무직원)" maxlength="20" aria-label="직분">' + roleDatalistHtml('roleOptions') + '</div>' +
      '<label class="switch-row" style="margin-top:8px"><span class="switch-label" style="font-size:13px">관리자 권한 부여</span><span class="switch"><input type="checkbox" id="newIsAdmin"><span class="slider"></span></span></label>' +
      '<button type="submit" class="btn btn-yellow btn-block" style="margin-top:8px">추가하고 초대 링크 만들기</button></div></form>' +
      '<div class="section"><div class="card"><div class="card-title">교역자·직원 ' + members.length + '명</div>';
    members.forEach(function (m) {
      var self = String(m.id) === String(state.me.id);
      var hasInvite = !!(m.active && m.token);
      html += '<div class="admin-member">' + avatarHtml(m.name, m.id) +
        '<div class="grow"><div class="admin-member-name">' + esc(m.name) + (m.role ? '<span class="member-role">' + esc(m.role) + '</span>' : '') + ' ' + groupPillHtml(memberGroup(m)) +
        (m.isAdmin ? ' <span class="pill y">관리자</span>' : '') + (m.flexHours ? ' <span class="pill flex">유동 근무</span>' : '') + (self ? ' <span class="pill b">나</span>' : '') + (!m.active ? ' <span class="pill r">비활성</span>' : '') + '</div>' +
        '<div class="admin-member-sub">' + (m.lastAccessAt ? '최근 접속 ' + esc(fmtDateShort(m.lastAccessAt)) + ' ' + esc(fmtClock(m.lastAccessAt)) : '아직 접속 전') + '</div>' +
        '<div class="admin-actions">' +
        (hasInvite ?
          '<button type="button" class="btn btn-yellow btn-sm" data-action="copy-invite-text" data-member="' + esc(m.id) + '">💬 카톡용 문구 복사</button>' +
          '<button type="button" class="btn btn-soft btn-sm" data-action="copy-invite" data-member="' + esc(m.id) + '">🔗 초대 링크 복사</button>' +
          '<button type="button" class="btn btn-soft btn-sm" data-action="copy-token" data-member="' + esc(m.id) + '"># 초대 코드 복사</button>' +
          (canShare ? '<button type="button" class="btn btn-soft btn-sm" data-action="share-invite" data-member="' + esc(m.id) + '">📤 공유하기</button>' : '') +
          '<button type="button" class="btn btn-ghost btn-sm" data-action="show-invite" data-member="' + esc(m.id) + '">보기·직접 복사</button>'
          : '') +
        '<button type="button" class="btn btn-ghost btn-sm" data-action="member-edit" data-member="' + esc(m.id) + '">정보 수정</button>' +
        (self ? '' : '<button type="button" class="btn btn-ghost btn-sm" data-action="member-reissue" data-member="' + esc(m.id) + '">링크 재발급</button>') +
        (self ? '' : '<button type="button" class="btn ' + (m.active ? 'btn-danger' : 'btn-soft') + ' btn-sm" data-action="member-toggle" data-member="' + esc(m.id) + '">' + (m.active ? '비활성화' : '다시 활성화') + '</button>') +
        ((!m.active && !self) ? '<button type="button" class="btn btn-danger btn-sm" data-action="member-delete" data-member="' + esc(m.id) + '">완전 삭제</button>' : '') +
        '</div>' + (state.memberEditId === m.id ? memberEditFormHtml(m) : '') + '</div></div>';
    });
    html += '</div><p class="card-sub" style="padding:4px 4px 24px">초대 링크를 가진 사람은 그 링크로 로그인할 수 있습니다. 링크가 새어 나갔다면 「링크 재발급」으로 이전 링크를 무효화하세요.<br>같은 휴대폰에서 다른 사람의 초대 링크를 누르면 그 계정으로 전환할지 먼저 물어봅니다.</p></div></div>';
    $('overlay').innerHTML = html;
  }

  /* ---------- v1.7.1: 관리자 — 멤버별 NAS 권한·기본값 관리 ---------- */
  function memberNasOf(m) {
    if (m && m.nas) return m.nas;
    var f = emptyNasInfo();
    f.enabled = false;
    return f;
  }
  function updateMemberNasLocal(memberId, nasObj) {
    var m = memberById(memberId);
    if (m) m.nas = nasObj;
    if (state.me && String(state.me.id) === String(memberId)) { state.myNas = nasObj; state.me.myNas = nasObj; }
  }
  function adminNasEditFormHtml(m) {
    var nas = memberNasOf(m);
    return '<form class="admin-nas-form form" data-member="' + esc(m.id) + '" autocomplete="off">' +
      '<div class="field-label">🖥️ PC 내부 접속망 주소 <span class="hint">비우면 공통 기본값</span></div>' +
      '<input class="input admin-nas-pc" value="' + esc(safePcPath(nas.pcPathOwn, 300) || '') + '" maxlength="300" placeholder="\\\\192.168.0.x 또는 \\\\192.168.0.x\\업무자료" inputmode="url" spellcheck="false" autocomplete="off" aria-label="PC 내부 접속망 주소">' +
      '<div class="field-label" style="margin-top:8px">📱 휴대폰 접속 주소 <span class="hint">비우면 공통 기본값</span></div>' +
      '<input class="input admin-nas-mobile" value="' + esc(safeMobileFtpUrl(nas.mobileFtpUrlOwn, 300) || '') + '" maxlength="300" placeholder="http://iseongsan7.ipdisk.co.kr 또는 ftp://iseongsan7.ipdisk.co.kr:21/업무자료" inputmode="url" spellcheck="false" autocomplete="off" aria-label="휴대폰 접속 주소">' +
      '<div class="field-label" style="margin-top:8px">기존 NAS 웹 주소 <span class="hint">하위 호환 · 비우면 공통 기본값</span></div>' +
      '<input class="input admin-nas-url" value="' + esc(nas.url || '') + '" maxlength="500" placeholder="https://nas.example.com/" inputmode="url" spellcheck="false" autocomplete="off" aria-label="개인 NAS 주소">' +
      '<div class="field-label" style="margin-top:8px">폴더/권한 메모</div>' +
      '<input class="input admin-nas-folder" value="' + esc(nas.folderHint || '') + '" maxlength="200" placeholder="예: 교육부 사진 폴더" spellcheck="false" autocomplete="off" aria-label="폴더/권한 메모">' +
      '<div class="field-label" style="margin-top:8px">NAS 아이디 메모 <span class="hint">비밀번호 저장 안 함</span></div>' +
      '<input class="input admin-nas-user" value="' + esc(nas.userHint || '') + '" maxlength="100" placeholder="예: jungg" spellcheck="false" autocomplete="off" aria-label="NAS 아이디 메모">' +
      '<p class="card-sub" style="margin:2px 0 0">비밀번호는 보안상 앱에 저장하지 않아요.</p>' +
      '<p class="form-error admin-nas-error hidden" role="alert" aria-live="polite" hidden></p>' +
      '<div class="row"><button type="submit" class="btn btn-yellow btn-sm">저장</button><button type="button" class="btn btn-ghost btn-sm" data-action="admin-nas-edit-cancel">취소</button></div>' +
      '</form>';
  }
  function renderAdminNas() {
    var members = state.members.slice().sort(function (a, b) { return (b.active ? 1 : 0) - (a.active ? 1 : 0) || String(a.createdAt).localeCompare(String(b.createdAt)); });
    var globalUrl = safeHttpUrl(state.settings && state.settings.nasPortalUrl, 500);
    var globalPc = safePcPath(state.settings && state.settings.nasDefaultPcPath, 300);
    var globalFtp = safeMobileFtpUrl(state.settings && state.settings.nasDefaultMobileFtpUrl, 300);
    var html = '<div class="overlay-head"><button type="button" class="icon-btn" data-action="admin-back" aria-label="뒤로">←</button>' +
      '<div class="overlay-title">멤버별 NAS 권한·기본값 관리<span class="overlay-sub">관리자가 기본값을 정하고, 각자 설정에서 주소를 바꿀 수 있어요</span></div></div>' +
      '<div class="overlay-body"><div class="section" style="padding-bottom:0"><div class="card nas-admin-help"><div class="card-title">공통 기본 NAS 주소</div>' +
      (globalPc ? '<div class="nas-memo-row" style="margin:4px 0"><span class="nas-memo-k">🖥️ PC</span><span class="nas-memo-v nas-effective-url" style="padding:0;border:0;background:none">' + esc(globalPc) + '</span></div>' : '') +
      (globalFtp ? '<div class="nas-memo-row" style="margin:4px 0"><span class="nas-memo-k">📱 FTP</span><span class="nas-memo-v nas-effective-url" style="padding:0;border:0;background:none">' + esc(globalFtp) + '</span></div>' : '') +
      (globalUrl ? '<div class="nas-memo-row" style="margin:4px 0"><span class="nas-memo-k">웹 주소</span><span class="nas-memo-v nas-effective-url" style="padding:0;border:0;background:none">' + esc(globalUrl) + '</span></div>' : '') +
      ((!globalPc && !globalFtp && !globalUrl) ? '<p class="card-sub" style="margin:0">아직 공통 기본 주소가 없어요. <b>자료 폴더 · 시스템 정보</b>에서 넣거나, 아래에서 멤버별 주소를 지정하세요.</p>' : '') +
      '<p class="card-sub">멤버의 개인 주소가 비어 있으면 이 공통 주소로 연결돼요. 비밀번호는 저장하지 않으며 아이디·폴더 메모만 남깁니다.</p></div></div>' +
      '<div class="section"><div class="card"><div class="card-title">교역자·직원 ' + members.length + '명</div>';
    members.forEach(function (m) {
      var nas = memberNasOf(m);
      var self = String(m.id) === String(state.me.id);
      var disabled = !!nas.disabledByAdmin;
      var enabledNow = !!nas.enabled;
      var eff = safeHttpUrl(nas.effectiveUrl, 500);
      var miniPc = safePcPath(nas.pcPath, 300);
      var miniFtp = safeMobileFtpUrl(nas.mobileFtpUrl, 300);
      var isCustomNas = !!nas.isCustomUrl || !!safePcPath(nas.pcPathOwn, 300) || !!safeMobileFtpUrl(nas.mobileFtpUrlOwn, 300);
      var statusPill = disabled ? '<span class="pill r">차단</span>'
        : (isCustomNas ? '<span class="pill b">개인 지정</span>'
          : (enabledNow && (eff || miniPc || miniFtp) ? '<span class="pill g">공통 기본값</span>' : '<span class="pill">주소 없음</span>'));
      html += '<div class="admin-nas-member" data-member="' + esc(m.id) + '">' +
        '<div class="admin-nas-head">' + avatarHtml(m.name, m.id) +
        '<div class="grow"><div class="admin-member-name">' + esc(m.name) + (m.role ? '<span class="member-role">' + esc(m.role) + '</span>' : '') + ' ' + groupPillHtml(memberGroup(m)) +
        (self ? ' <span class="pill b">나</span>' : '') + (!m.active ? ' <span class="pill r">비활성</span>' : '') + '</div>' +
        '<div class="admin-member-sub">' + statusPill +
        (miniPc ? '<span class="nas-mini-url">🖥️ ' + esc(miniPc) + '</span>' : '') +
        (miniFtp ? '<span class="nas-mini-url">📱 ' + esc(miniFtp) + '</span>' : '') +
        (eff && !miniPc ? '<span class="nas-mini-url">' + esc(eff) + '</span>' : '') + '</div></div></div>' +
        '<div class="admin-nas-controls">' +
        '<label class="switch-row nas-allow-row"><span class="switch-label" style="font-size:13px">NAS 허용</span><span class="switch"><input type="checkbox" class="admin-nas-enabled" data-member="' + esc(m.id) + '"' + (enabledNow ? ' checked' : '') + ' aria-label="' + esc(m.name) + ' NAS 허용"><span class="slider"></span></span></label>' +
        '<button type="button" class="btn btn-ghost btn-sm" data-action="admin-nas-edit" data-member="' + esc(m.id) + '">' + (state.nasEditId === m.id ? '닫기' : '주소·메모 수정') + '</button>' +
        '</div>' +
        ((nas.folderHint || nas.userHint) ? '<div class="admin-nas-memo">' + (nas.folderHint ? '폴더: ' + esc(nas.folderHint) : '') + (nas.folderHint && nas.userHint ? ' · ' : '') + (nas.userHint ? '아이디: ' + esc(nas.userHint) : '') + '</div>' : '') +
        (state.nasEditId === m.id ? adminNasEditFormHtml(m) : '') +
        '</div>';
    });
    html += '</div><p class="card-sub" style="padding:4px 4px 24px">NAS 허용을 끄면 그 멤버는 NAS ↗ 버튼이 숨겨지고 설정에서도 직접 바꿀 수 없어요. 다시 켜면 이전에 적어 둔 주소·메모가 그대로 연결됩니다.</p></div></div>';
    $('overlay').innerHTML = html;
  }

  function toggleAdminMemberNas(memberId, allow) {
    var m = memberById(memberId); if (!m) return;
    var prev = m.nas ? cloneNas(m.nas) : null;
    var optimistic = cloneNas(memberNasOf(m));
    optimistic.enabledRaw = allow ? 'Y' : 'N';
    optimistic.disabledByAdmin = !allow;
    optimistic.enabled = allow ? true : false;
    if (allow) optimistic.effectiveUrl = optimistic.url || safeHttpUrl(optimistic.globalPortalUrl || (state.settings && state.settings.nasPortalUrl) || '', 500);
    updateMemberNasLocal(memberId, optimistic);
    renderChrome();
    if (state.overlayMode === 'admin') renderOverlay();
    api('admin.member.nas.update', { memberId: memberId, nasEnabled: allow ? 'Y' : 'N' }).then(function (res) {
      if (res && res.member && res.member.nas) updateMemberNasLocal(memberId, res.member.nas);
      if (res && res.myNas && state.me && String(state.me.id) === String(memberId)) { state.myNas = res.myNas; state.me.myNas = res.myNas; }
      renderChrome();
      if (state.overlayMode === 'admin') renderOverlay();
      toast(m.name + ' 님의 NAS 접근을 ' + (allow ? '허용했어요.' : '꺼 두었어요.'));
    }).catch(function (e) {
      if (prev) updateMemberNasLocal(memberId, prev); else if (m.nas) delete m.nas;
      renderChrome();
      if (state.overlayMode === 'admin') renderOverlay();
      toast('NAS 허용 설정을 바꾸지 못했어요: ' + (e && e.message ? e.message : e), 3600);
    });
  }

  function setAdminNasError(form, msg) {
    if (!form) return;
    var el = form.querySelector('.admin-nas-error');
    if (!el) return;
    if (msg) { el.textContent = msg; el.hidden = false; el.classList.remove('hidden'); }
    else { el.textContent = ''; el.hidden = true; el.classList.add('hidden'); }
  }
  function saveAdminMemberNas(memberId, form) {
    var m = memberById(memberId); if (!m || !form) return;
    var urlInput = form.querySelector('.admin-nas-url');
    var pcInput = form.querySelector('.admin-nas-pc');
    var mobileInput = form.querySelector('.admin-nas-mobile');
    var folderInput = form.querySelector('.admin-nas-folder');
    var userInput = form.querySelector('.admin-nas-user');
    var urlVal = urlInput ? String(urlInput.value || '').trim() : '';
    var pcVal = pcInput ? String(pcInput.value || '').trim() : '';
    var mobileVal = mobileInput ? String(mobileInput.value || '').trim() : '';
    var fhVal = folderInput ? String(folderInput.value || '').trim() : '';
    var uhVal = userInput ? String(userInput.value || '').trim() : '';
    if (urlVal && !safeHttpUrl(urlVal, 500)) { var amUrl = 'NAS 주소는 http:// 또는 https:// 로 시작하는 웹 주소만 쓸 수 있습니다.'; setAdminNasError(form, amUrl); toast(amUrl); return; }
    var pcNorm = '';
    if (pcVal) {
      pcNorm = safePcPath(pcVal, 300);
      if (!pcNorm) { var amPc = 'PC 내부 접속망 주소는 \\\\서버 · \\\\서버\\공유폴더 · smb:// · http:// · https:// 형식만 쓸 수 있습니다. (계정·비밀번호 포함 주소 불가)'; setAdminNasError(form, amPc); toast(amPc); return; }
    }
    var mobileNorm = '';
    if (mobileVal) {
      mobileNorm = safeMobileFtpUrl(mobileVal, 300);
      if (!mobileNorm) { var amMob = '휴대폰 접속 주소는 http:// · https:// · ftp:// · ftps:// · sftp:// 또는 서버주소[:포트][/경로] 형식만 쓸 수 있습니다. (계정·비밀번호 포함 주소 불가)'; setAdminNasError(form, amMob); toast(amMob); return; }
    }
    setAdminNasError(form, '');
    var prev = m.nas ? cloneNas(m.nas) : null;
    var optimistic = cloneNas(memberNasOf(m));
    optimistic.url = safeHttpUrl(urlVal, 500);
    optimistic.isCustomUrl = !!optimistic.url;
    optimistic.effectiveUrl = optimistic.url || safeHttpUrl(optimistic.globalPortalUrl || (state.settings && state.settings.nasPortalUrl) || '', 500);
    optimistic.pcPathOwn = pcNorm;
    optimistic.mobileFtpUrlOwn = mobileNorm;
    optimistic.pcPath = pcNorm || safePcPath(optimistic.globalPcPath, 300) || optimistic.effectiveUrl || '';
    optimistic.mobileFtpUrl = mobileNorm || safeMobileFtpUrl(optimistic.globalMobileFtpUrl, 300) || '';
    optimistic.folderHint = fhVal;
    optimistic.userHint = uhVal;
    var anyAddr = !!(optimistic.pcPath || optimistic.mobileFtpUrl || optimistic.effectiveUrl);
    if (optimistic.enabledRaw === 'Y') optimistic.enabled = true;
    else if (optimistic.enabledRaw === 'N' || optimistic.disabledByAdmin) optimistic.enabled = false;
    else optimistic.enabled = anyAddr;
    updateMemberNasLocal(memberId, optimistic);
    renderChrome();
    if (state.overlayMode === 'admin') renderOverlay();
    api('admin.member.nas.update', { memberId: memberId, nasUrl: urlVal, nasPcPath: pcNorm, nasMobileFtpUrl: mobileNorm, nasFolderHint: fhVal, nasUserHint: uhVal }).then(function (res) {
      if (res && res.member && res.member.nas) updateMemberNasLocal(memberId, res.member.nas);
      if (res && res.myNas && state.me && String(state.me.id) === String(memberId)) { state.myNas = res.myNas; state.me.myNas = res.myNas; }
      state.nasEditId = null;
      renderChrome();
      if (state.overlayMode === 'admin') renderOverlay();
      toast(m.name + ' 님의 NAS 설정을 저장했어요.');
    }).catch(function (e) {
      if (prev) updateMemberNasLocal(memberId, prev);
      renderChrome();
      if (state.overlayMode === 'admin') renderOverlay();
      toast('NAS 설정을 저장하지 못했어요: ' + (e && e.message ? e.message : e), 3600);
    });
  }

  function renderAdminWorship() {
    var wins = state.settings.worshipWindows || [];
    var text = wins.map(formatWindowLine).join('\n');
    $('overlay').innerHTML =
      '<div class="overlay-head"><button type="button" class="icon-btn" data-action="admin-back" aria-label="뒤로">←</button>' +
      '<div class="overlay-title">예배 시간 알림 억제<span class="overlay-sub">이 시간에는 대상자에게 알림을 보내지 않고 끝난 뒤 보냅니다</span></div></div>' +
      '<div class="overlay-body"><form id="worshipForm" class="form">' +
      '<div class="card"><div class="card-title">억제 구간 <span class="hint" style="font-weight:600;color:var(--sub-2);font-size:11.5px">한 줄에 하나</span></div>' +
      '<textarea class="textarea" id="worshipText" rows="7" spellcheck="false" style="min-height:150px; font-family:ui-monospace,Menlo,Consolas,monospace; font-size:13px">' + esc(text) + '</textarea>' +
      '<p class="card-sub">형식: <b>요일 시각-시각 이름</b> (요일은 일·월·화·수·목·금·토, 여러 요일은 쉼표)<br>예) <code>일 08:30-12:30 주일 낮예배</code><br>예) <code>일,수 18:30-20:30 저녁예배</code></p></div>' +
      '<button type="submit" class="btn btn-yellow btn-block">예배 시간 저장</button>' +
      '<p class="card-sub">비워 두고 저장하면 예배 시간 억제 구간이 없어집니다. (각 교역자·직원의 「예배 시간 알림 억제」 스위치가 켜져 있을 때만 적용)</p>' +
      '</form></div>';
  }

  function formatWindowLine(w) {
    var days = (w.days || []).map(function (d) { return DAY_NAMES[d]; }).join(',');
    return days + ' ' + w.start + '-' + w.end + ' ' + (w.label || '');
  }
  function parseWorshipText(text) {
    var out = [];
    var lines = String(text || '').split(/\n+/);
    for (var i = 0; i < lines.length; i++) {
      var line = lines[i].trim();
      if (!line) continue;
      var m = /^([일월화수목금토,,\s]+)\s+(\d{1,2}:\d{2})\s*[-~]\s*(\d{1,2}:\d{2})\s*(.*)$/.exec(line);
      if (!m) throw new Error('형식을 읽지 못한 줄: ' + line);
      var days = [];
      m[1].split(/[,\s]+/).forEach(function (ch) {
        ch = ch.trim(); if (!ch) return;
        for (var k = 0; k < ch.length; k++) {
          var idx = DAY_NAMES.indexOf(ch[k]);
          if (idx >= 0 && days.indexOf(idx) < 0) days.push(idx);
        }
      });
      if (!days.length) throw new Error('요일을 읽지 못한 줄: ' + line);
      var pad = function (s) { var p = s.split(':'); return pad2(Number(p[0])) + ':' + pad2(Number(p[1])); };
      out.push({ days: days, start: pad(m[2]), end: pad(m[3]), label: (m[4] || '예배').trim() });
    }
    return out;
  }

  function renderAdminSystem() {
    var s = state.settings;
    $('overlay').innerHTML =
      '<div class="overlay-head"><button type="button" class="icon-btn" data-action="admin-back" aria-label="뒤로">←</button>' +
      '<div class="overlay-title">자료 폴더 · 시스템 정보<span class="overlay-sub">첨부파일은 교회 Google 공유드라이브에 자동 저장됩니다</span></div></div>' +
      '<div class="overlay-body"><form id="systemForm" class="form">' +
      '<div class="card"><div class="card-title">첨부파일 저장 폴더</div>' +
      '<div class="field-label">공유드라이브 「인천성산교회 행정 파일 공용」 안의 폴더 이름</div>' +
      '<div class="row"><input class="input" id="driveFolderName" value="' + esc(s.driveFolderName || '업무지시_자료') + '" maxlength="40"><button type="submit" class="btn btn-yellow btn-sm">저장</button></div>' +
      '<p class="card-sub">파일은 <b>' + esc(s.driveFolderName || '업무지시_자료') + '/연도/월/날짜_업무ID_제목/</b> 구조로 저장되고, 전체 채팅방 첨부는 <b>' + esc(s.driveFolderName || '업무지시_자료') + '/단체창/월/</b>, 그 밖의 채팅방 첨부는 <b>' + esc(s.driveFolderName || '업무지시_자료') + '/채팅방/방/월/</b> 에 모입니다. 교회 PC나 NAS에서 이 폴더를 Google Drive로 동기화하면 자동 백업됩니다.</p></div>' +
      '<div class="card"><div class="card-title">행정도우미 · 교회 캘린더</div>' +
      '<div class="field-label">행정도우미 주소</div>' +
      '<input class="input" id="adminHelperUrl" value="' + esc(s.adminHelperUrl || DEFAULT_ADMIN_HELPER) + '" maxlength="300" placeholder="https://…">' +
      '<div class="field-label" style="margin-top:10px">교회 통합 캘린더 ID <span class="hint">일정 탭 캘린더 연동</span></div>' +
      '<input class="input" id="calendarId" value="' + esc(s.calendarId || '') + '" maxlength="200" placeholder="…@group.calendar.google.com">' +
      '<p class="card-sub">비워 두면 캘린더 연동을 끄고 업무 마감 일정만 표시해요. 주소를 바꾸면 「행정도우미」 버튼 링크가 바뀝니다.</p></div>' +
      '<div class="card"><div class="card-title">NAS 바로가기 · 주 1회 백업</div>' +
      '<div class="field-label">공통 기본 NAS 주소 <span class="hint">개인 주소가 없는 멤버에게 적용</span></div>' +
      '<input class="input" id="nasPortalUrl" value="' + esc(s.nasPortalUrl || '') + '" maxlength="500" placeholder="https://nas.example.com/" inputmode="url" spellcheck="false">' +
      '<div class="field-label" style="margin-top:10px">공통 PC 내부 접속망 주소 <span class="hint">개인 PC 경로가 없으면 적용</span></div>' +
      '<input class="input" id="nasDefaultPcPath" value="' + esc(s.nasDefaultPcPath || '') + '" maxlength="300" placeholder="\\\\192.168.0.x 또는 \\\\192.168.0.x\\업무자료" inputmode="url" spellcheck="false">' +
      '<div class="field-label" style="margin-top:10px">공통 휴대폰 접속 주소 <span class="hint">개인 주소가 없으면 적용</span></div>' +
      '<input class="input" id="nasDefaultMobileFtpUrl" value="' + esc(s.nasDefaultMobileFtpUrl || '') + '" maxlength="300" placeholder="http://iseongsan7.ipdisk.co.kr 또는 ftp://iseongsan7.ipdisk.co.kr:21/업무자료" inputmode="url" spellcheck="false">' +
      '<div class="field-label" style="margin-top:10px">PC 탐색기 주소 안내 <span class="hint">선택</span></div>' +
      '<input class="input" id="nasSmbHint" value="' + esc(s.nasSmbHint || '') + '" maxlength="200" placeholder="\\\\NAS이름\\backup\\업무지시_자료" spellcheck="false">' +
      '<p class="card-sub">PC 주소는 <b>\\\\서버 · \\\\서버\\공유폴더 · smb:// · http:// · https://</b>, 휴대폰 주소는 <b>http:// · https:// · ftp:// · ftps:// · sftp://</b>(또는 서버주소[:포트][/경로])만 쓸 수 있고 서버 설정에만 저장됩니다. 계정·비밀번호가 들어간 주소는 저장되지 않으며 앱 코드에는 주소·IP·계정을 넣지 않아요. 멤버별 개인 주소·허용 여부는 <b>멤버별 NAS 권한·기본값 관리</b>에서 정하고, 각자 <b>설정 → 내 NAS 접속 설정</b>에서 주소를 바꿀 수 있어요. 주 1회 NAS 백업은 저장소의 <b>ops/nas-weekly-backup/</b> 스크립트로 실행합니다.</p></div>' +
      '<div class="card"><div class="card-title">근무 시간 · 채팅방 알림</div>' +
      '<label class="switch-row"><span class="switch-label" style="font-size:13px">관리직원(관리권사) 근무시간 유동</span><span class="switch"><input type="checkbox" id="facilityFlexHours"' + (s.facilityFlexHours !== 'N' ? ' checked' : '') + '><span class="slider"></span></span></label>' +
      '<p class="card-sub">켜면 관리직원은 업무 시간(화~토 09:30~17:30 · 주일 08:00~20:00) 밖에도 언제든 사용할 수 있어요. 기본 켜짐 — 개인별로는 직원 정보 수정에서 따로 정할 수 있습니다.</p>' +
      '<label class="switch-row"><span class="switch-label" style="font-size:13px">채팅방 새 메시지 알림</span><span class="switch"><input type="checkbox" id="groupNotify"' + (s.groupNotify !== 'N' ? ' checked' : '') + '><span class="slider"></span></span></label>' +
      '<p class="card-sub">켜면 채팅방에 새 메시지가 올 때마다 그 방의 다른 멤버에게만 알림을 보냅니다(방해금지·업무 시간 규칙은 그대로 적용).</p>' +
      '<p class="form-error nas-form-error hidden" id="systemFormError" role="alert" aria-live="polite" hidden></p>' +
      '<button type="submit" class="btn btn-yellow btn-block" style="margin-top:6px">설정 저장</button></div>' +
      '</form>' +
      '<div class="section"><div class="card"><div class="card-title">웹 푸시 (VAPID)</div>' +
      '<div class="row between"><span class="switch-label" style="font-size:13.5px">서버 푸시 키</span><span class="pill ' + (s.pushConfigured ? 'g' : 'r') + '">' + (s.pushConfigured ? '준비됨' : '없음') + '</span></div>' +
      '<div class="row between"><span class="switch-label" style="font-size:13.5px">외부 푸시 릴레이</span><span class="pill ' + (s.pushRelay ? 'g' : '') + '">' + (s.pushRelay ? '사용 중' : '미사용 (내장 전송)') + '</span></div>' +
      '<p class="card-sub" style="word-break:break-all">공개키: <code>' + esc(s.vapidPublicKey || '-') + '</code></p>' +
      '<p class="card-sub">내장 전송은 Apps Script에서 VAPID 서명(ES256)과 aes128gcm 암호화를 직접 계산해 발송합니다. 별도 릴레이 서버를 두려면 스크립트 속성 <code>WT_PUSH_RELAY_URL</code>·<code>WT_PUSH_RELAY_KEY</code>를 설정하세요.</p></div>' +
      '<div class="card"><div class="card-title">연결 정보</div>' +
      '<div class="card-sub">앱 버전: <b>v' + esc(APP_VERSION) + '</b><br>서버 버전: <b>v' + esc(state.version || '') + '</b><br>서버 시각: ' + esc(state.serverTime ? fmtDateShort(state.serverTime) + ' ' + fmtClock(state.serverTime) : '-') + '<br>파일 최대 크기: ' + maxMBLabel() + ' · 한 번에 최대 ' + maxFilesPerMessage() + '개<br>' + thresholdLabel() + ' 초과 파일은 브라우저가 공유드라이브로 직접 업로드(8MB 청크)<br>앱 주소: ' + esc(location.origin + location.pathname) + '</div></div>' +
      '</div></div>';
  }

  /* =====================================================================
   * 8. 동작 (상태 변경·API 호출)
   * ===================================================================== */
  function switchTab(view) {
    state.view = view;
    renderChrome();
    renderMain();
    if (view === 'notifs') markNotifsRead();
    if (view === 'group') {
      if (state.activeRoomId) {
        if (!state.group.loaded) loadGroup();
        else { scrollGroupToBottom(true); if (!document.hidden) scheduleGroupRead(); }
      } else {
        loadRooms({ silent: true });
      }
    }
    if (view === 'tasks' && state.loggedIn && !state.tasks.length) { state.dataVersion = ''; syncNow({ silent: true, badge: false }); }
    if (view === 'calendar') loadCalendar();
    if (view === 'worklog') {
      if (!state.worklog.loaded && !state.worklog.loading) loadWorklogList();
      else if (state.worklog.view === 'list') loadWorklogList({ silent: true });
    }
    $('main').scrollTop = 0;
  }

  function changeStatus(status, memberId) {
    if (state.statusBusy || !state.taskDetail) return;
    state.statusBusy = true;
    var d = state.taskDetail;
    var mid = memberId || d.me.id;
    // 낙관적 UI: 상태 칩·내 상태를 먼저 바꾸고 실패하면 되돌린다
    var target = null;
    d.targets.forEach(function (x) { if (String(x.memberId) === String(mid)) target = x; });
    var prev = target ? { status: target.status, readAt: target.readAt, startedAt: target.startedAt, doneAt: target.doneAt } : null;
    var prevMy = d.me.myStatus;
    var nowIso = new Date().toISOString();
    if (target) {
      target.status = status;
      if (!target.readAt) target.readAt = nowIso;
      if (status === '진행중' && !target.startedAt) target.startedAt = nowIso;
      target.doneAt = (status === '완료') ? nowIso : '';
    }
    if (String(mid) === String(d.me.id)) d.me.myStatus = status;
    updateRoomDynamic();
    if (state.sheetOpen) renderSheet();
    api('task.status', { taskId: d.task.id, status: status, memberId: memberId || undefined }).then(function (res) {
      state.statusBusy = false;
      if (state.overlayMode !== 'task' || state.openTaskId !== d.task.id) return;
      if (res && res.unchanged) { updateRoomDynamic(); return; }
      // 대상자 목록 갱신
      var t = null;
      d.targets.forEach(function (x) { if (String(x.memberId) === String(mid)) t = x; });
      if (t && res && res.target) {
        t.status = res.target.status; t.readAt = res.target.readAt || t.readAt; t.startedAt = res.target.startedAt || t.startedAt; t.doneAt = res.target.doneAt || '';
      }
      if (String(mid) === String(d.me.id)) d.me.myStatus = status;
      if (res && res.systemMessage) {
        var exists = d.messages.some(function (m) { return m.seq === res.systemMessage.seq; });
        if (!exists) {
          res.systemMessage.id = res.systemMessage.id || ('sys-' + res.systemMessage.seq);
          d.messages.push(res.systemMessage);
          d.messages.sort(function (a, b) { return Number(a.seq) - Number(b.seq); });
          state.taskLastSeq = Math.max(state.taskLastSeq, Number(res.systemMessage.seq));
        }
      }
      updateRoomDynamic();
      scrollRoomToBottom();
      if (state.sheetOpen) renderSheet();
      toast(mid === d.me.id ? ('내 상태를 ‘' + status + '’' + roParticle(status) + ' 바꿨어요') : (memberName(mid) + ' 님 상태를 ‘' + status + '’' + roParticle(status) + ' 바꿨어요'));
      syncNow({ silent: true, badge: false, noRender: true }).then(function () { renderChrome(); });
    }).catch(function (e) {
      state.statusBusy = false;
      // 롤백
      if (target && prev) { target.status = prev.status; target.readAt = prev.readAt; target.startedAt = prev.startedAt; target.doneAt = prev.doneAt; }
      if (String(mid) === String(d.me.id)) d.me.myStatus = prevMy;
      if (state.overlayMode === 'task' && state.openTaskId === d.task.id) { updateRoomDynamic(); if (state.sheetOpen) renderSheet(); }
      toast(e.message);
    });
  }

  function nudge(memberId) {
    var d = state.taskDetail; if (!d) return;
    api('task.nudge', { taskId: d.task.id, memberId: memberId || undefined }).then(function (res) {
      toast(res.count > 0 ? (res.count + '명에게 다시 알림을 보냈어요.') : '미확인 대상자가 없습니다.');
    }).catch(function (e) { toast(e.message); });
  }

  function archiveTask(archived) {
    var d = state.taskDetail; if (!d) return;
    api('task.archive', { taskId: d.task.id, archived: archived }).then(function () {
      d.task.archived = !!archived;
      closeSheet();
      renderRoomShell();
      scrollRoomToBottom();
      toast(archived ? '업무를 보관했어요.' : '보관을 해제했어요.');
      syncNow({ silent: true, badge: false });
    }).catch(function (e) { toast(e.message); });
  }

  function deleteTask() {
    var d = state.taskDetail; if (!d) return;
    if (!window.confirm('「' + d.task.title + '」 업무를 완전히 삭제할까요?\n대화 내용과 첨부파일(드라이브)도 함께 정리되며 되돌릴 수 없습니다.')) return;
    api('task.delete', { taskId: d.task.id }).then(function () {
      closeSheet(); state.overlayMode = null; state.openTaskId = null; state.taskDetail = null; renderOverlay();
      toast('업무를 삭제했어요.');
      syncNow({ silent: true, badge: false });
    }).catch(function (e) { toast(e.message); });
  }

  /* 업무 대화방 댓글 — 낙관 말풍선(clientMsgId) → 서버 응답으로 교체, 첨부는 백그라운드 큐로 올린다 */
  function sendMessage() {
    if (state.sendingMsg || !state.taskDetail) return;
    var d = state.taskDetail;
    var body = (state.msgDraft || '').trim();
    var files = state.msgPendingFiles.slice();
    if (!body && !files.length) return;
    var clientMsgId = newClientMsgId();
    var nowIso = new Date().toISOString();
    var tmpId = 'tmp-' + clientMsgId;
    var nextSeq = Math.max(Number(state.taskLastSeq || 0), d.messages.length ? Number(d.messages[d.messages.length - 1].seq || 0) : 0) + 1;
    var optimistic = { id: tmpId, seq: nextSeq, senderId: state.me.id, senderName: state.me.name, kind: 'comment', body: body, createdAt: nowIso, clientMsgId: clientMsgId, attachments: buildOptimisticPhotoAtts(files, clientMsgId), pending: true };
    d.messages.push(optimistic);
    state.taskLastSeq = Math.max(state.taskLastSeq || 0, nextSeq);
    state.msgDraft = ''; state.msgPendingFiles = [];
    state.sendingMsg = true;
    updateRoomDynamic();
    renderRoomFoot();
    scrollRoomToBottom(true);
    api('task.comment', { taskId: d.task.id, body: body, attachments: [], attachmentCount: files.length, clientMsgId: clientMsgId }, { timeoutMs: 90000 }).then(function (res) {
      state.sendingMsg = false;
      var msg = res.message || {};
      var dd = state.taskDetail;
      if (dd && state.openTaskId === d.task.id) {
        var replaced = false;
        for (var i = 0; i < dd.messages.length; i++) {
          if (dd.messages[i].clientMsgId === clientMsgId) {
            var m = dd.messages[i];
            m.id = res.messageId || m.id; m.seq = Number(res.seq || m.seq);
            m.createdAt = msg.createdAt || m.createdAt; m.senderName = msg.senderName || m.senderName;
            m.attachments = mergeServerAttachments(msg.attachments, m.attachments); m.pending = false; m.failed = false;
            replaced = true; break;
          }
        }
        if (!replaced && !dd.messages.some(function (x) { return String(x.id) === String(res.messageId); })) {
          msg.assignments = msg.assignments || [];
          dd.messages.push(msg);
        }
        dd.messages.sort(function (a, b) { return Number(a.seq) - Number(b.seq); });
        state.taskLastSeq = Math.max(state.taskLastSeq, Number(res.seq || 0));
        updateRoomDynamic();
        renderRoomFoot();
        scrollRoomToBottom(true);
      }
      removeOutbox(clientMsgId);
      if (res.dataVersion) state.dataVersion = String(res.dataVersion);
      if (!files.length) return null;
      enqueueUploadJob({ context: 'msg', taskId: d.task.id, messageId: res.messageId, files: files, nextIndex: 0, results: [] });
      return null;
    }).catch(function (e) {
      state.sendingMsg = false;
      var dd = state.taskDetail;
      if (dd) {
        for (var j = 0; j < dd.messages.length; j++) if (dd.messages[j].clientMsgId === clientMsgId) { dd.messages[j].pending = false; dd.messages[j].failed = true; break; }
        if (state.overlayMode === 'task' && state.openTaskId === d.task.id) { updateRoomDynamic(); renderRoomFoot(); }
      }
      addOutbox({ clientMsgId: clientMsgId, ctx: 'task', taskId: d.task.id, body: body, createdAt: nowIso });
      if (files.length && state.overlayMode === 'task' && state.openTaskId === d.task.id) state.msgPendingFiles = files.concat(state.msgPendingFiles || []);
      toast('메시지를 보내지 못했습니다: ' + (e && e.message ? e.message : e), 3600);
    });
  }


  function saveMe() {
    var name = ($('meName') ? $('meName').value : '').trim();
    var role = ($('meRole') ? $('meRole').value : '').trim();
    if (!name) { toast('이름을 입력하세요.'); return; }
    api('me.update', { name: name, role: role }).then(function (res) {
      state.me.name = res.me.name; state.me.role = res.me.role;
      if (res.myNas) { state.myNas = res.myNas; state.me.myNas = res.myNas; }
      toast('내 정보를 저장했어요.');
      renderChrome(); renderMain();
    }).catch(function (e) { toast(e.message); });
  }

  function saveNotify() {
    var notify = {
      quietEnabled: !!($('quietEnabled') && $('quietEnabled').checked),
      quietStart: $('quietStart') ? $('quietStart').value : '22:00',
      quietEnd: $('quietEnd') ? $('quietEnd').value : '07:00',
      skipWorship: !!($('skipWorship') && $('skipWorship').checked),
      pushEnabled: true
    };
    api('me.update', { notify: notify }).then(function (res) {
      state.me.notify = res.me.notify;
      if (res.myNas) { state.myNas = res.myNas; state.me.myNas = res.myNas; }
      toast('알림 설정을 저장했어요.');
      renderMain();
    }).catch(function (e) { toast(e.message); });
  }

  /* ---------- 푸시 ---------- */
  function urlBase64ToUint8Array(base64String) {
    var padding = '='.repeat((4 - base64String.length % 4) % 4);
    var base64 = (base64String + padding).replace(/-/g, '+').replace(/_/g, '/');
    var rawData = window.atob(base64);
    var outputArray = new Uint8Array(rawData.length);
    for (var i = 0; i < rawData.length; ++i) outputArray[i] = rawData.charCodeAt(i);
    return outputArray;
  }

  function refreshPushStatus() {
    var supported = ('serviceWorker' in navigator) && ('PushManager' in window) && ('Notification' in window);
    if (!supported) {
      state.pushStatus = { supported: false, permission: 'unsupported', subscribed: false };
      if (state.view === 'settings' && state.pushStatus) { /* 렌더는 아래에서 */ }
      return Promise.resolve(state.pushStatus);
    }
    var prevKey = JSON.stringify(state.pushStatus);
    return navigator.serviceWorker.ready.then(function (reg) {
      return reg.pushManager.getSubscription().then(function (sub) {
        state.pushStatus = { supported: true, permission: Notification.permission, subscribed: !!sub, endpoint: sub ? sub.endpoint : '' };
        if (state.view === 'settings' && JSON.stringify(state.pushStatus) !== prevKey) updatePushCardDom();
        return state.pushStatus;
      });
    }).catch(function () {
      state.pushStatus = { supported: supported, permission: supported ? Notification.permission : 'unsupported', subscribed: false };
      if (state.view === 'settings' && JSON.stringify(state.pushStatus) !== prevKey) updatePushCardDom();
      return state.pushStatus;
    });
  }

  function enablePush() {
    if (state.pushBusy) return;
    if (!state.settings.pushConfigured) { toast('서버에 푸시 키가 준비되지 않았습니다.'); return; }
    if (!('serviceWorker' in navigator) || !('PushManager' in window) || !('Notification' in window)) {
      toast('이 브라우저는 웹 푸시를 지원하지 않습니다. Chrome 또는 홈 화면에 추가한 앱에서 켜 주세요.'); return;
    }
    state.pushBusy = true; updatePushCardDom();
    Notification.requestPermission().then(function (perm) {
      if (perm !== 'granted') {
        state.pushBusy = false; refreshPushStatus().then(function () { updatePushCardDom(); });
        toast(perm === 'denied' ? '알림 권한이 차단되었습니다. 사이트 설정에서 알림을 허용으로 바꿔 주세요.' : '알림 권한을 허용해야 알림을 받을 수 있어요.');
        return;
      }
      return navigator.serviceWorker.ready.then(function (reg) {
        return reg.pushManager.getSubscription().then(function (sub) {
          if (sub) return sub;
          return reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: urlBase64ToUint8Array(state.settings.vapidPublicKey) });
        });
      }).then(function (sub) {
        return api('push.subscribe', { subscription: sub.toJSON(), ua: navigator.userAgent }).then(function () {
          state.pushBusy = false; state.me.hasPush = true;
          return refreshPushStatus().then(function () { updatePushCardDom(); toast('알림을 켰어요! 새 업무가 오면 폰으로 알려 드릴게요.'); });
        });
      });
    }).catch(function (e) {
      state.pushBusy = false; refreshPushStatus().then(function () { updatePushCardDom(); });
      toast('알림을 켜지 못했습니다: ' + (e && e.message ? e.message : e));
    });
  }

  function disablePush() {
    if (!('serviceWorker' in navigator) || !('PushManager' in window)) return;
    state.pushBusy = true;
    navigator.serviceWorker.ready.then(function (reg) {
      return reg.pushManager.getSubscription().then(function (sub) {
        var endpoint = sub ? sub.endpoint : '';
        var chain = sub ? sub.unsubscribe() : Promise.resolve();
        return chain.then(function () { return api('push.unsubscribe', { endpoint: endpoint }); });
      });
    }).then(function () {
      state.pushBusy = false; state.me.hasPush = false;
      return refreshPushStatus().then(function () { updatePushCardDom(); toast('알림을 껐어요. (앱 안 알림함에는 계속 모입니다)'); });
    }).catch(function (e) { state.pushBusy = false; toast('알림을 끄지 못했습니다: ' + e.message); });
  }

  function testPush() {
    toast('테스트 알림을 보내는 중…');
    api('push.test', {}).then(function (res) {
      if (res.status === 'sent') toast('테스트 알림을 보냈어요! 잠시 후 폰 알림을 확인해 보세요.');
      else if (res.status === 'inapp') toast('이 기기의 푸시 구독이 등록되지 않아 앱 알림함에만 기록했어요. 「알림 켜기」를 먼저 눌러 주세요.');
      else toast('테스트 알림 전송에 실패했어요: ' + (res.error || res.status));
    }).catch(function (e) { toast(e.message); });
  }

  function ensurePushRegistered() {
    if (!('serviceWorker' in navigator) || !('PushManager' in window) || !('Notification' in window)) return;
    if (Notification.permission !== 'granted' || !state.settings.vapidPublicKey) return;
    navigator.serviceWorker.ready.then(function (reg) {
      return reg.pushManager.getSubscription();
    }).then(function (sub) {
      if (!sub) return;
      return api('push.subscribe', { subscription: sub.toJSON(), ua: navigator.userAgent }).then(function () { state.me.hasPush = true; });
    }).catch(function () { /* ignore */ });
  }

  /* ---------- 알림(포그라운드) ---------- */
  function maybeForegroundNotify(list, opts) {
    list = list || [];
    opts = opts || {};
    if (opts.baselineOnly) {
      // v1.7.2: 콜드 스타트 기준선 — 지금 있는 알림으로 기준 시각만 올려 두고 소리·알림은 내지 않는다
      notifSeenInitialized = true;
      var maxB = 0;
      list.forEach(function (n) { if (n && n.id) shownNotifIds[n.id] = true; var ts = toDate(n.createdAt).getTime(); if (ts > maxB) maxB = ts; });
      try { localStorage.setItem(LS_NOTIF_SEEN, String(maxB > 0 ? maxB : Date.now())); } catch (eB) { /* ignore */ }
      return;
    }
    if (!notifSeenInitialized) {
      notifSeenInitialized = true;
      var seenRaw = Number(localStorage.getItem(LS_NOTIF_SEEN) || 0);
      if (!seenRaw) {
        var maxInit = 0;
        list.forEach(function (n) { var ts = toDate(n.createdAt).getTime(); if (ts > maxInit) maxInit = ts; });
        try { localStorage.setItem(LS_NOTIF_SEEN, String(maxInit || Date.now())); } catch (e) { /* ignore */ }
        return;
      }
    }
    var canNotify = !!(('Notification' in window) && Notification.permission === 'granted');
    var seen = Number(localStorage.getItem(LS_NOTIF_SEEN) || 0);
    var maxTs = seen;
    var anyNew = false;
    list.slice().reverse().forEach(function (n) {
      var ts = toDate(n.createdAt).getTime();
      if (ts > maxTs) maxTs = ts;
      if (ts <= seen) return;
      if (n.readAt || n.type === 'test' || n.type === 'muted') return;
      if (shownNotifIds[n.id]) return;
      if (state.view === 'notifs' && !document.hidden) return;
      if (n.type === 'group' && state.view === 'group' && state.activeRoomId && !state.overlayMode && !document.hidden && String(state.activeRoomId) === String(n.taskId || GROUP_ID)) return;
      if (state.overlayMode === 'task' && String(n.taskId) === String(state.openTaskId) && !document.hidden) return;
      shownNotifIds[n.id] = true;
      anyNew = true;
      if (canNotify) showLocalNotification(n);
    });
    if (anyNew) notifyFeedback();   // v1.7.2: 포그라운드 소리·진동 — 설정에 따름(초기 로드는 위에서 걸러진다)
    if (maxTs > seen) { try { localStorage.setItem(LS_NOTIF_SEEN, String(maxTs)); } catch (e) { /* ignore */ } }
  }

  function showLocalNotification(n) {
    try {
      var isGroup = n.type === 'group';
      var nRoomId = isGroup ? String(n.taskId || GROUP_ID) : '';
      var notifUrl = location.pathname + (isGroup ? ('?view=group&roomId=' + encodeURIComponent(nRoomId)) : (n.taskId ? '?task=' + encodeURIComponent(n.taskId) : ''));
      var np = state.notifyPrefs || DEFAULT_NOTIFY_PREFS;
      var opts = {
        body: n.body || '', icon: './icons/icon-192.png', badge: './icons/badge-72.png', tag: n.id, renotify: true,
        silent: !np.soundEnabled,                                      // v1.7.2: 사용자 '알림 소리' 설정
        vibrate: np.vibrateEnabled ? vibratePatternFor(np) : [],      // v1.7.2: 사용자 '진동' 설정
        data: { url: notifUrl, taskId: n.taskId || '', view: isGroup ? 'group' : '', roomId: nRoomId }
      };
      if (navigator.serviceWorker && navigator.serviceWorker.ready) {
        navigator.serviceWorker.ready.then(function (reg) { reg.showNotification(n.title || '인천성산교회 업무지시', opts); }).catch(function () { new Notification(n.title || '인천성산교회 업무지시', { body: n.body || '', tag: n.id }); });
      } else {
        new Notification(n.title || '인천성산교회 업무지시', { body: n.body || '', tag: n.id });
      }
    } catch (e) { /* ignore */ }
  }

  /* ---------- 첨부파일 ----------
   * 파일은 목록에 File 객체만 보관한다(100개를 한꺼번에 base64로 메모리에 올리지 않는다).
   * 전송할 때 한 파일씩: 임계치 이하 → prepareSmallPayload(upload.simple), 임계치 초과 → uploadDirectFile(공유드라이브 직접). */
  function guessImageMime(name) {
    var n = String(name || '').toLowerCase();
    if (/\.jpe?g$/.test(n)) return 'image/jpeg';
    if (/\.png$/.test(n)) return 'image/png';
    if (/\.webp$/.test(n)) return 'image/webp';
    if (/\.gif$/.test(n)) return 'image/gif';
    if (/\.heic$/.test(n)) return 'image/heic';
    if (/\.heif$/.test(n)) return 'image/heif';
    if (/\.bmp$/.test(n)) return 'image/bmp';
    return '';
  }
  function readFilePrepared(file) {
    var maxBytes = maxFileBytes();
    var threshold = directThresholdBytes();
    return new Promise(function (resolve, reject) {
      if (file.size > maxBytes) { reject(new Error('파일이 너무 큽니다(최대 ' + maxMBLabel() + '): ' + file.name)); return; }
      var mime = file.type || guessImageMime(file.name) || 'application/octet-stream';
      var previewUrl = '';
      if (isImageMime(mime)) { try { previewUrl = URL.createObjectURL(file); } catch (e) { previewUrl = ''; } }
      if (file.size > threshold) {
        resolve({ name: file.name, mime: mime, size: file.size, kind: 'direct', file: file, previewUrl: previewUrl });
        return;
      }
      resolve({ name: file.name, mime: mime, size: file.size, kind: 'small', file: file, previewUrl: previewUrl });
    });
  }

  function pendingFileKey(f) {
    return String(f.name || '') + '|' + String(f.size || 0) + '|' + String(f.mime || f.type || '');
  }

  function addFiles(fileList, forTarget) {
    // v1.6.0: 업로드 중에도 침부 추가 가능(백그라운드 큐 — 메시지를 보내면 새 잡으로 쌓인다)
    var kind = (forTarget === 'msg' || forTarget === 'compose' || forTarget === 'group') ? forTarget : (state.fileTarget === 'msg' || state.fileTarget === 'group' ? state.fileTarget : 'compose');
    state.fileTarget = kind;
    var listTarget = kind === 'msg' ? state.msgPendingFiles : (kind === 'group' ? state.group.pendingFiles : state.pendingFiles);
    var all = Array.prototype.slice.call(fileList || []);
    if (!all.length) return;
    var maxFiles = maxFilesPerMessage();
    // 이미 붙어 있는 파일과 같은 파일(이름·크기·형식)은 조용히 건너뛴다
    var exist = {};
    listTarget.forEach(function (p) { exist[pendingFileKey(p)] = true; });
    var files = [];
    var dupCount = 0;
    all.forEach(function (f) {
      var key = pendingFileKey(f);
      if (exist[key]) { dupCount++; return; }
      exist[key] = true;
      files.push(f);
    });
    if (!files.length) { toast('이미 첨부한 파일은 다시 추가하지 않았어요.'); return; }
    var remain = Math.max(0, maxFiles - listTarget.length);
    if (remain <= 0) { toast('한 번에 첨부할 수 있는 파일은 최대 ' + maxFiles + '개입니다.'); return; }
    var dupSkipped = dupCount;
    var overSkipped = Math.max(0, files.length - remain);
    files = files.slice(0, remain);
    Promise.all(files.map(function (f) {
      return readFilePrepared(f).catch(function (e) { toast(e.message); return null; });
    })).then(function (prepared) {
      var added = 0;
      prepared.forEach(function (p) {
        if (!p) return;
        var k = pendingFileKey(p);
        for (var i = 0; i < listTarget.length; i++) { if (pendingFileKey(listTarget[i]) === k) { dupSkipped++; return; } }
        if (listTarget.length >= maxFiles) { overSkipped++; return; }
        listTarget.push(p); added++;
      });
      if (added > 0 && (dupSkipped > 0 || overSkipped > 0)) {
        var parts = [];
        if (dupSkipped > 0) parts.push('이미 첨부한 ' + dupSkipped + '개는 건너뛰고');
        if (overSkipped > 0) parts.push('최대 ' + maxFiles + '개를 넘는 ' + overSkipped + '개는 빼고');
        toast(parts.join(' ') + ' 붙였어요.');
      } else if (added === 0) {
        toast(listTarget.length >= maxFiles ? ('한 번에 첨부할 수 있는 파일은 최대 ' + maxFiles + '개입니다.') : '이미 첨부한 파일은 다시 추가하지 않았어요.');
      }
      if (kind === 'msg') {
        if (state.overlayMode === 'task') renderRoomFoot();
      } else if (kind === 'group') {
        if (state.view === 'group' && !state.overlayMode && state.activeRoomId) renderGroupFoot();
      } else {
        if (state.overlayMode === 'compose') renderCompose();
      }
      syncComposeStateFromInputs();
    });
  }

  /* ---------- 끌어다 놓기(드래그 앤 드롭) ---------- */
  function isFileDrag(ev) {
    var dt = ev && ev.dataTransfer;
    if (!dt) return false;
    if (dt.files && dt.files.length) return true;
    var types = dt.types || [];
    for (var i = 0; i < types.length; i++) {
      if (types[i] === 'Files' || types[i] === 'application/x-moz-file') return true;
    }
    return false;
  }

  function dropzoneOf(ev) {
    var el = ev && ev.target;
    if (!el || !el.closest) return null;
    return el.closest('[data-dropzone]');
  }

  function dragDepthOf(zone) { return Number(zone.getAttribute('data-drag-depth') || 0); }

  function clearDragHighlight() {
    var zones = document.querySelectorAll('[data-dropzone].drag-over, [data-dropzone][data-drag-depth]');
    for (var i = 0; i < zones.length; i++) {
      zones[i].classList.remove('drag-over');
      zones[i].removeAttribute('data-drag-depth');
    }
  }

  function bindFileDrop() {
    document.addEventListener('dragenter', function (ev) {
      if (!isFileDrag(ev)) return;
      var zone = dropzoneOf(ev);
      if (!zone) {
        // 새 업무 화면에 파일을 끌어오면 브라우저가 파일을 열어 화면을 떠나지 않게 막는다
        if (state.overlayMode === 'compose') ev.preventDefault();
        return;
      }
      ev.preventDefault(); ev.stopPropagation();
      zone.setAttribute('data-drag-depth', String(dragDepthOf(zone) + 1));
      zone.classList.add('drag-over');
    });
    document.addEventListener('dragover', function (ev) {
      if (!isFileDrag(ev)) return;
      var zone = dropzoneOf(ev);
      if (!zone) {
        if (state.overlayMode === 'compose') {
          ev.preventDefault();
          if (ev.dataTransfer) { try { ev.dataTransfer.dropEffect = 'copy'; } catch (e) { /* ignore */ } }
        }
        return;
      }
      ev.preventDefault(); ev.stopPropagation();
      if (ev.dataTransfer) { try { ev.dataTransfer.dropEffect = 'copy'; } catch (e) { /* ignore */ } }
      zone.classList.add('drag-over');
    });
    document.addEventListener('dragleave', function (ev) {
      var zone = dropzoneOf(ev);
      if (!zone) return;
      ev.preventDefault(); ev.stopPropagation();
      if (ev.relatedTarget && zone.contains(ev.relatedTarget)) return; // 영역 안의 다른 자식으로 이동
      var depth = dragDepthOf(zone) - 1;
      if (depth <= 0) { zone.classList.remove('drag-over'); zone.removeAttribute('data-drag-depth'); }
      else zone.setAttribute('data-drag-depth', String(depth));
    });
    document.addEventListener('drop', function (ev) {
      var zone = dropzoneOf(ev);
      if (!zone) {
        if (state.overlayMode === 'compose' && isFileDrag(ev)) {
          ev.preventDefault();
          clearDragHighlight();
          toast('파일은 「파일 첨부」 점선 영역에 끌어다 놓아 주세요.');
        }
        return;
      }
      ev.preventDefault(); ev.stopPropagation();
      clearDragHighlight();
      var dt = ev.dataTransfer;
      var files = dt && dt.files ? dt.files : [];
      if (!files || !files.length) { toast('놓은 항목에 첨부할 파일이 없습니다.'); return; }
      addFiles(files, zone.getAttribute('data-dropzone') || 'compose');
    });
  }

  function syncComposeStateFromInputs() {
    if (state.overlayMode !== 'compose' || !state.compose) return;
    var t = $('composeTitle'); if (t) state.compose.title = t.value;
    var b = $('composeBody'); if (b) state.compose.body = b.value;
    var d = $('composeDue'); if (d) state.compose.dueDate = d.value;
    var c = $('composeTitle');
    // 상태를 다시 그리지 않고 글자 수·선택 인원만 갱신
    var hint = document.querySelector('#composeForm .field-label .hint');
  }

  function fetchAttachment(fileId) {
    if (attCache[fileId] && attMetaCache[fileId]) return Promise.resolve({ dataUrl: attCache[fileId], name: attMetaCache[fileId].name, mime: attMetaCache[fileId].mime });
    return api('file.get', { fileId: fileId }).then(function (f) {
      var url = 'data:' + (f.mime || 'application/octet-stream') + ';base64,' + f.data;
      attMetaCache[fileId] = { name: f.name, mime: f.mime };
      if (/^image\//.test(f.mime || '')) attCache[fileId] = url;
      return { dataUrl: url, name: f.name, mime: f.mime };
    });
  }

  function downloadAttachment(fileId, fallbackName) {
    toast('파일을 내려받는 중…');
    fetchAttachment(fileId).then(function (f) {
      var a = document.createElement('a');
      a.href = f.dataUrl; a.download = f.name || fallbackName || '첨부파일';
      document.body.appendChild(a); a.click(); document.body.removeChild(a);
      toast('저장했어요: ' + (f.name || fallbackName || '첨부파일'));
    }).catch(function (e) { toast('파일을 받지 못했습니다: ' + e.message); });
  }

  /* ---------- v1.7.3: 사진 라이트박스(1/4 · 이전/다음 · 닫기 · 원본 저장/열기) ---------- */
  function findPhotoMessage(msgId, attId) {
    var lists = [];
    if (state.group && state.group.messages) lists.push(state.group.messages);
    if (state.taskDetail && state.taskDetail.messages) lists.push(state.taskDetail.messages);
    if (state.composeResult && state.composeResult.detail && state.composeResult.detail.messages) lists.push(state.composeResult.detail.messages);
    var i, k, j;
    if (msgId) {
      for (i = 0; i < lists.length; i++) {
        for (k = 0; k < lists[i].length; k++) if (String(lists[i][k].id) === String(msgId)) return lists[i][k];
      }
    }
    if (attId) {
      for (i = 0; i < lists.length; i++) {
        for (k = 0; k < lists[i].length; k++) {
          var at = lists[i][k].attachments || [];
          for (j = 0; j < at.length; j++) if (String(at[j].id) === String(attId)) return lists[i][k];
        }
      }
    }
    return null;
  }
  function openPhotoLightbox(attId, msgId, index) {
    var msg = findPhotoMessage(msgId, attId);
    var photos = msg ? (msg.attachments || []).filter(isPhotoAtt) : [];
    if (!photos.length) {
      var meta = attMetaCache[String(attId)] || {};
      photos = [{ id: attId, name: meta.name || '사진', mime: meta.mime || 'image/jpeg', driveUrl: meta.driveUrl || '' }];
    }
    var idx = Number(index);
    if (!isFinite(idx) || idx < 0) idx = 0;
    if (attId) { for (var k = 0; k < photos.length; k++) if (String(photos[k].id) === String(attId)) { idx = k; break; } }
    if (idx >= photos.length) idx = 0;
    state.lightbox = { photos: photos, index: idx };
    var lb = $('lightbox'); if (lb) lb.classList.remove('hidden');
    try { document.body.classList.add('lightbox-open'); } catch (e) { /* ignore */ }
    showLightboxCurrent();
  }
  function showLightboxCurrent() {
    var lb = state.lightbox; if (!lb) return;
    var a = lb.photos[lb.index]; if (!a) return;
    var n = lb.photos.length;
    var cnt = $('lightboxCounter'); if (cnt) cnt.textContent = (lb.index + 1) + '/' + n;
    var title = $('lightboxTitle'); if (title) title.textContent = a.name || '사진';
    var prevBtn = $('lightboxPrev'), nextBtn = $('lightboxNext');
    if (prevBtn) prevBtn.classList.toggle('hidden', n < 2);
    if (nextBtn) nextBtn.classList.toggle('hidden', n < 2);
    var img = $('lightboxImg'); if (!img) return;
    var localUrl = photoSrcUrl(a);
    var largeKey = thumbKey(a.id, THUMB_SZ_LARGE), smallKey = thumbKey(a.id, THUMB_SZ_SMALL);
    var largeUrl = a.local ? '' : (thumbCache[largeKey] || '');
    var smallUrl = a.local ? '' : (thumbCache[smallKey] || thumbCache[String(a.id)] || '');
    var cached = largeUrl || smallUrl;
    var first = localUrl || cached;
    if (first) { img.src = first; img.setAttribute('data-loaded', '1'); img.classList.remove('loading'); }
    else { img.removeAttribute('src'); img.setAttribute('data-loaded', '0'); img.classList.add('loading'); }
    var saveBtn = $('lightboxSave'); if (saveBtn) saveBtn.disabled = false;
    var openBtn = $('lightboxOpen'); if (openBtn) openBtn.disabled = false;
    if (localUrl || largeUrl) return;   // 이미 원본/큰 미리보기(캐시 포함)
    // v1.7.4: 영구 캐시(wt-thumb-v1)를 먼저 확인 — 있으면 0ms 로 큰 사진 표시, 없으면 512px 캐시를 먼저 보여 주고 1600px 를 받는다
    hydrateThumbCacheFromStorage().then(function () {
      if (!state.lightbox || state.lightbox.photos[state.lightbox.index] !== a) return;
      var cachedLarge = thumbCache[largeKey] || '';
      if (cachedLarge) { img.src = cachedLarge; img.setAttribute('data-loaded', '1'); img.classList.remove('loading'); return; }
      var cachedSmall = thumbCache[smallKey] || thumbCache[String(a.id)] || '';
      if (cachedSmall && !img.getAttribute('src')) { img.src = cachedSmall; img.setAttribute('data-loaded', '1'); img.classList.remove('loading'); }
      ensureAttThumb(a.id, THUMB_SZ_LARGE).then(function (url) {
        if (!state.lightbox || state.lightbox.photos[state.lightbox.index] !== a) return;
        img.src = url; img.setAttribute('data-loaded', '1'); img.classList.remove('loading');
        // 이웃 사진도 미리 불러 둔다(캐시에 있으면 요청 없이 즉시)
        [state.lightbox.index - 1, state.lightbox.index + 1].forEach(function (k) {
          if (k >= 0 && k < n) ensureAttThumb(lb.photos[k].id, THUMB_SZ_LARGE).catch(function () { /* ignore */ });
        });
      }, function () {
        if (thumbCache[largeKey] || thumbCache[smallKey] || localUrl) return;
        img.setAttribute('data-loaded', 'err'); img.classList.remove('loading');
        toast('사진을 불러오지 못했습니다.', 3000);
      });
    });
  }
  function closeLightbox() {
    state.lightbox = null;
    var lb = $('lightbox'); if (lb) lb.classList.add('hidden');
    try { document.body.classList.remove('lightbox-open'); } catch (e) { /* ignore */ }
    var img = $('lightboxImg'); if (img) { img.removeAttribute('src'); img.classList.remove('loading'); }
  }
  function stepLightbox(delta) {
    var lb = state.lightbox; if (!lb || !lb.photos || lb.photos.length < 2) return;
    lb.index = (lb.index + delta + lb.photos.length) % lb.photos.length;
    showLightboxCurrent();
  }
  function lightboxCurrentPhoto() { var lb = state.lightbox; return (lb && lb.photos) ? lb.photos[lb.index] : null; }
  function saveLightboxPhoto() {
    var a = lightboxCurrentPhoto(); if (!a) return;
    if (a.local && a.localUrl) {
      var el = document.createElement('a'); el.href = a.localUrl; el.download = a.name || '사진.jpg';
      document.body.appendChild(el); el.click(); document.body.removeChild(el);
      toast('사진을 저장했어요.', 2400); return;
    }
    if (a.direct && a.driveUrl) { window.open(a.driveUrl, '_blank', 'noopener'); toast('Google 드라이브에서 원본을 엽니다.', 3000); return; }
    downloadAttachment(a.id, a.name || '사진.jpg');
  }
  function openLightboxOriginal() {
    var a = lightboxCurrentPhoto(); if (!a) return;
    if (a.direct && a.driveUrl) { window.open(a.driveUrl, '_blank', 'noopener'); return; }
    if (a.local && a.localUrl) { window.open(a.localUrl, '_blank', 'noopener'); return; }
    toast('원본을 여는 중…', 1800);
    fetchAttachment(a.id).then(function (f) {
      fetch(f.dataUrl).then(function (r) { return r.blob(); }).then(function (blob) {
        var url = URL.createObjectURL(blob);
        var w = window.open(url, '_blank', 'noopener');
        if (!w) { var img = $('lightboxImg'); if (img) { img.src = url; img.setAttribute('data-loaded', '1'); } toast('원본 화질로 열었어요.', 2400); }
      }).catch(function () { var img = $('lightboxImg'); if (img) { img.src = f.dataUrl; img.setAttribute('data-loaded', '1'); } });
    }).catch(function (e) {
      if (e && e.info && e.info.driveUrl) { window.open(e.info.driveUrl, '_blank', 'noopener'); return; }
      toast('원본을 열지 못했습니다: ' + (e && e.message ? e.message : e), 3200);
    });
  }
  function openLightbox(fileId, name) { openPhotoLightbox(fileId, '', 0); }

  /* =====================================================================
   * 8.5 업무일지·교적 연동 (v1.8.0 1차 MVP) — 메모리 전용
   *  · 업무일지·교적·목회이력·상담 상세는 state.worklog(메모리)에만 둔다.
   *    localStorage · IndexedDB · Cache Storage · Service Worker · sync 폴링 어디에도 쓰지 않는다.
   *  · 상담 상세는 「상담 상세 보기」를 누를 때만 pastoral.detail.get 으로 불러온다(미리 불러오지 않음).
   *  · 제출 의도마다 idempotencyKey 를 만들어(같은 내용 재시도는 같은 키) 더블 클릭을 막는다.
   * ===================================================================== */
  var WORKLOG_VERSION = '1.8.0';
  var WORKLOG_STATUS_LABEL = { DRAFT: '임시저장', SUBMITTED: '제출됨', DELETED: '취소됨' };
  var WORKLOG_STATUS_CLASS = { DRAFT: 'draft', SUBMITTED: 'submitted', DELETED: 'deleted' };
  var WORKLOG_TYPES = ['일반업무', '심방', '전화', '상담', '입원·회복', '경조사', '새가족'];
  var WORKLOG_CATEGORIES = ['심방', '전화', '상담', '입원·회복', '경조사', '새가족'];
  var WORKLOG_PROGRESS = ['예정', '진행중', '완료', '보류'];
  var worklogKeySeq = 0;

  function freshWorklogState() {
    return {
      loaded: false, loading: false, loadPromise: null, error: '',
      view: 'list', list: [], context: null,
      form: null, detail: null, detailId: '', detailSeq: 0, detailLoading: false, detailError: '',
      member: null, memberSeq: 0, memberSearch: null,
      detailUi: {}, cancelUi: null, reassign: null, busy: false,
      // v1.8.1: 본인 담당 부서·교구(표시) · 관리자 일지권한 설정 — 모두 메모리 전용(브라우저 저장 금지)
      profile: { loaded: false, loading: false, error: '', dept: '', parish: '', saving: false },
      scopeAdmin: { loaded: false, loading: false, error: '', members: [], options: { grand_parishes: [], parishes: [], cells: [] }, editId: '', busy: false }
    };
  }

  function newWorklogKey() {
    worklogKeySeq = (worklogKeySeq + 1) % 100000;
    return 'wlk_' + Date.now().toString(36) + '_' + worklogKeySeq.toString(36) + '_' + Math.random().toString(36).slice(2, 8);
  }

  function todayKstLocal() { return kstParts(new Date().toISOString()).key; }

  function scrollMainTop() {
    try { var m = $('main'); if (m) m.scrollTop = 0; } catch (e) { /* ignore */ }
  }

  function wlRerender() {
    if (state.view === 'worklog') renderMain();
  }

  function wlStatusBadge(status) {
    var cls = WORKLOG_STATUS_CLASS[status] || 'draft';
    return '<span class="wl-badge wl-badge-' + cls + '">' + esc(WORKLOG_STATUS_LABEL[status] || status || '') + '</span>';
  }

  function wlOrgText(o) {
    if (!o) return '';
    var parts = [];
    if (o.grand_parish) parts.push(o.grand_parish);
    if (o.parish) parts.push(o.parish);
    if (o.cell) parts.push(o.cell);
    return parts.join(' · ');
  }

  function wlOptions(list, cur) {
    var html = '';
    for (var i = 0; i < list.length; i++) {
      html += '<option value="' + esc(list[i]) + '"' + (String(list[i]) === String(cur) ? ' selected' : '') + '>' + esc(list[i]) + '</option>';
    }
    return html;
  }

  function wlTimeText(iso) {
    if (!iso) return '';
    try {
      var p = kstParts(iso);
      return p.key + ' ' + fmtClock(iso);
    } catch (e) { return String(iso); }
  }

  /* ---------- 8.5.1 목록 ---------- */
  function loadWorklogList(opts) {
    opts = opts || {};
    var wl = state.worklog;
    if (wl.loading) return wl.loadPromise || Promise.resolve();
    wl.loading = true;
    if (!opts.silent) wl.error = '';
    if (state.view === 'worklog' && wl.view === 'list') wlRerender();
    var p = api('worklog.list', {}).then(function (data) {
      wl.loaded = true;
      wl.list = (data && data.worklogs) || [];
      wl.context = (data && data.context) || null;
      wl.error = '';
    }).catch(function (e) {
      if (e && e.code === 'AUTH') { handleAuthError(e); return; }
      wl.error = (e && e.message) || '업무일지를 불러오지 못했어요.';
    }).then(function () {
      wl.loading = false;
      if (wl.loadPromise === p) wl.loadPromise = null;
      if (state.view === 'worklog' && wl.view === 'list') wlRerender();
    });
    wl.loadPromise = p;
    return p;
  }

  function wlGoList() {
    var wl = state.worklog;
    if (wl.busy) return;
    wl.view = 'list'; wl.detail = null; wl.detailId = ''; wl.form = null;
    wl.member = null; wl.memberSeq++;
    wl.cancelUi = null; wl.reassign = null; wl.detailUi = {};
    wlRerender(); scrollMainTop();
    loadWorklogList({ silent: true });
  }

  function renderWorklogList() {
    var wl = state.worklog;
    var ctx = wl.context || {};
    var org = ctx.org || {};
    var html = '<div class="wl-view">';
    html += '<div class="wl-head"><div class="wl-head-main"><div class="wl-title">업무일지 <span class="wl-ver-chip">v' + esc(WORKLOG_VERSION) + '</span></div>' +
      '<div class="wl-sub">' + esc(ctx.today || todayKstLocal()) + ' · ' + esc(ctx.author_name || (state.me && state.me.name) || '') +
      ' · 담당 ' + esc((org.dept || '') + (org.parish ? ' · ' + org.parish : '')) + '</div></div>' +
      '<button type="button" class="btn btn-yellow btn-sm" id="wlNewBtn" data-action="wl-new">＋ 새 일지</button></div>';
    html += '<div class="wl-quick">' +
      '<button type="button" class="btn btn-soft btn-sm" id="wlMemberSearchBtn" data-action="wl-member-search-open">🔍 성도별 목회 이력</button>' +
      (state.me && state.me.isAdmin ? '<button type="button" class="btn btn-ghost btn-sm" id="wlScopesOpenBtn" data-action="wl-scopes-open">⚙ 일지 담당 부서·교구 설정</button>' : '') +
      '<span class="wl-policy-note">상담 상세는 지정 권한자만 · 보존 ' + esc(String(ctx.retention_years || 3)) + '년</span></div>';
    if (wl.loading && !wl.loaded) html += '<div class="card wl-empty">불러오는 중…</div>';
    else if (wl.error) html += '<div class="card wl-empty">' + esc(wl.error) + '</div>';
    else if (!wl.list.length) html += '<div class="card wl-empty">아직 기록한 업무일지가 없어요.<br>「＋ 새 일지」로 오늘의 업무를 3분 안에 적어 보세요.</div>';
    else {
      html += '<div class="wl-list" id="wlList">';
      wl.list.forEach(function (w) {
        var memHtml = '';
        (w.members || []).forEach(function (mm) {
          memHtml += '<span class="wl-mem-pill">' + esc(mm.name) + ' <span class="wl-mid">' + esc(mm.member_id) + '</span></span>';
        });
        html += '<button type="button" class="wl-card" data-action="wl-open" data-id="' + esc(w.worklog_id) + '">' +
          '<div class="wl-card-top">' + wlStatusBadge(w.status) +
          '<span class="wl-card-date">' + esc(w.work_date || '') + '</span>' +
          '<span class="wl-card-author">' + esc(w.author_name || '') + '</span>' +
          '<span class="wl-ver-mini">v' + esc(String(w.version || 1)) + '</span></div>' +
          '<div class="wl-card-content">' + esc(w.preview || '(내용 없음)') + '</div>' +
          '<div class="wl-card-meta">항목 ' + esc(String(w.item_count || 0)) + ' · 성도 ' + esc(String((w.members || []).length)) + '명' +
          (w.dept ? ' · ' + esc(w.dept) : '') + (w.parish ? ' · ' + esc(w.parish) : '') + '</div>' +
          (memHtml ? '<div class="wl-card-members">' + memHtml + '</div>' : '') + '</button>';
      });
      html += '</div>';
    }
    html += '</div>';
    return html;
  }

  /* ---------- 8.5.2 작성·수정 폼 ---------- */
  function freshWorklogItem() {
    return {
      itemId: '', workType: '일반업무', content: '', progressStatus: '진행중', isIncomplete: false,
      nextSchedule: '', coopRequest: '', members: [], searchQ: '', searchResults: null, searchMsg: '', searchLoading: false
    };
  }

  function formFromWorklogDetail(d) {
    var histById = {};
    (d.histories || []).forEach(function (h) { histById[h.history_id] = h; });
    var items = (d.items || []).map(function (it) {
      var members = (it.members || []).filter(function (m) { return m.link_status === 'ACTIVE'; }).map(function (m) {
        var h = histById[m.history_id] || null;
        return {
          memberId: m.member_id, name: m.member_name || '', grandParish: m.member_grand_parish || '', parish: m.member_parish || '', cell: m.member_cell || '', title: m.member_title || '',
          recordType: (h && h.category) || m.record_type || '심방', summary: h ? (h.public_summary || '') : '', followUpDate: h ? (h.follow_up_date || '') : '',
          detailText: '', allowedUserIds: []
        };
      });
      return {
        itemId: it.item_id || '', workType: WORKLOG_TYPES.indexOf(it.work_type) >= 0 ? it.work_type : '일반업무', content: it.content || '',
        progressStatus: it.progress_status || '예정', isIncomplete: it.is_incomplete === 'Y', nextSchedule: it.next_schedule || '', coopRequest: it.coop_request || '',
        members: members, searchQ: '', searchResults: null, searchMsg: '', searchLoading: false
      };
    });
    return {
      mode: 'edit', worklogId: d.worklog_id, version: Number(d.version || 1), status: d.status,
      workDate: d.work_date || '', authorName: d.author_name || '', dept: d.dept || '', parish: d.parish || '',
      reason: '', approvalStatus: '', items: items.length ? items : [freshWorklogItem()], keys: {}
    };
  }

  function openWorklogForm(detail) {
    var wl = state.worklog;
    var ctx = wl.context || {};
    var org = ctx.org || {};
    if (detail) {
      wl.form = formFromWorklogDetail(detail);
    } else {
      wl.form = {
        mode: 'create', worklogId: '', version: 0, status: 'DRAFT',
        workDate: ctx.today || todayKstLocal(),
        authorName: (state.me && state.me.name) || ctx.author_name || '',
        dept: org.dept || '', parish: org.parish || '',
        reason: '', approvalStatus: '',
        items: [freshWorklogItem()], keys: {}
      };
    }
    wl.view = 'form'; wl.cancelUi = null; wl.reassign = null;
    wlRerender(); scrollMainTop();
  }

  function startWorklogEdit() {
    var wl = state.worklog;
    if (!wl.detail) return;
    if (String(wl.detail.author_id) !== String(state.me && state.me.id)) { toast('작성자만 수정할 수 있어요.'); return; }
    if (wl.detail.status !== 'SUBMITTED') { toast('임시저장 일지는 목록에서 이어 쓸 수 있어요.'); return; }
    openWorklogForm(wl.detail);
  }

  function formFromSavedWorklog(f, w) {
    f.worklogId = w.worklog_id; f.version = Number(w.version || 1); f.status = w.status;
    if (f.mode !== 'edit') f.mode = 'draft';
    var histById = {};
    (w.histories || []).forEach(function (h) { histById[h.history_id] = h; });
    f.items = (w.items || []).map(function (it, idx) {
      var prev = f.items[idx] || null;
      var members = (it.members || []).filter(function (m) { return m.link_status === 'ACTIVE'; }).map(function (m) {
        var old = null;
        if (prev) {
          for (var k = 0; k < prev.members.length; k++) {
            if (String(prev.members[k].memberId) === String(m.member_id)) { old = prev.members[k]; break; }
          }
        }
        if (old) return old;
        var h = histById[m.history_id] || null;
        return {
          memberId: m.member_id, name: m.member_name || '', grandParish: m.member_grand_parish || '', parish: m.member_parish || '', cell: m.member_cell || '', title: m.member_title || '',
          recordType: (h && h.category) || m.record_type || '심방', summary: h ? (h.public_summary || '') : '', followUpDate: h ? (h.follow_up_date || '') : '',
          detailText: '', allowedUserIds: []
        };
      });
      return {
        itemId: it.item_id || '', workType: WORKLOG_TYPES.indexOf(it.work_type) >= 0 ? it.work_type : '일반업무', content: it.content || '',
        progressStatus: it.progress_status || '예정', isIncomplete: it.is_incomplete === 'Y', nextSchedule: it.next_schedule || '', coopRequest: it.coop_request || '',
        members: members, searchQ: prev ? prev.searchQ : '', searchResults: prev ? prev.searchResults : null, searchMsg: '', searchLoading: false
      };
    });
    if (!f.items.length) f.items = [freshWorklogItem()];
  }

  function worklogFormSig(f, action) {
    var items = (f.items || []).map(function (it) {
      return {
        itemId: it.itemId || '', workType: it.workType, content: it.content || '', progressStatus: it.progressStatus, isIncomplete: !!it.isIncomplete,
        nextSchedule: it.nextSchedule || '', coopRequest: it.coopRequest || '',
        members: (it.members || []).map(function (m) {
          return { memberId: m.memberId, recordType: m.recordType, summary: m.summary || '', followUpDate: m.followUpDate || '', detailText: m.detailText || '', allowedUserIds: m.allowedUserIds || [] };
        })
      };
    });
    return JSON.stringify({ a: action, w: f.worklogId || '', d: f.workDate || '', dp: f.dept || '', pr: f.parish || '', rs: action === 'update' ? (f.reason || '') : '', items: items });
  }

  function worklogKeyFor(f, action) {
    if (!f.keys) f.keys = {};
    var sig = worklogFormSig(f, action);
    var e = f.keys[action];
    if (!e || e.sig !== sig) { e = { key: newWorklogKey(), sig: sig }; f.keys[action] = e; }
    return e.key;
  }

  function resetWorklogKey(f, action) { if (f && f.keys) delete f.keys[action]; }

  function buildWorklogPayload(f, action, key) {
    var payload = {
      idempotencyKey: key, workDate: f.workDate || '', dept: f.dept || '', parish: f.parish || '',
      items: (f.items || []).map(function (it) {
        var o = {
          workType: it.workType, content: it.content || '', progressStatus: it.progressStatus, isIncomplete: it.isIncomplete ? 'Y' : 'N',
          nextSchedule: it.nextSchedule || '', coopRequest: it.coopRequest || '',
          members: (it.members || []).map(function (m) {
            return { memberId: m.memberId, recordType: m.recordType, summary: m.summary || '', followUpDate: m.followUpDate || '', detailText: m.detailText || '', allowedUserIds: m.allowedUserIds || [] };
          })
        };
        if (it.itemId) o.itemId = it.itemId;
        return o;
      })
    };
    if (f.worklogId) payload.worklogId = f.worklogId;
    if (action === 'update') payload.reason = f.reason || '';
    return payload;
  }

  function validateWorklogForm(f, action) {
    if (!f || !f.items || !f.items.length) { toast('일지 항목을 하나 이상 적어 주세요.'); return false; }
    if (!String(f.workDate || '').trim()) { toast('작성일을 선택해 주세요.'); return false; }
    for (var i = 0; i < f.items.length; i++) {
      if (!String(f.items[i].content || '').trim()) { toast('오늘 한 일 내용을 입력해 주세요.'); return false; }
      var ms = f.items[i].members || [];
      for (var j = 0; j < ms.length; j++) {
        if (WORKLOG_CATEGORIES.indexOf(ms[j].recordType) < 0) { toast('성도의 목회 유형을 선택해 주세요.'); return false; }
      }
    }
    if (action === 'update' && !String(f.reason || '').trim()) { toast('변경 사유를 입력해 주세요.'); return false; }
    return true;
  }

  function saveWorklogDraft() {
    var wl = state.worklog; var f = wl.form;
    if (!f || wl.busy) return;
    if (!validateWorklogForm(f, 'saveDraft')) return;
    var key = worklogKeyFor(f, 'saveDraft');
    var payload = buildWorklogPayload(f, 'saveDraft', key);
    wl.busy = true; wlRerender();
    api('worklog.saveDraft', payload).then(function (res) {
      wl.busy = false;
      if (res && res.worklog) formFromSavedWorklog(f, res.worklog);
      resetWorklogKey(f, 'saveDraft');
      toast(res && res.idempotent ? '이미 저장된 임시저장이에요.' : '임시저장했어요.', 2400);
      wlRerender();
      loadWorklogList({ silent: true });
    }).catch(function (e) {
      wl.busy = false;
      if (e && e.code === 'AUTH') { handleAuthError(e); return; }
      toast((e && e.message) || '임시저장하지 못했어요.', 3600);
      wlRerender();
    });
  }

  function submitWorklogForm() {
    var wl = state.worklog; var f = wl.form;
    if (!f || wl.busy) return;
    var action = f.mode === 'edit' ? 'update' : 'submit';
    if (!validateWorklogForm(f, action)) return;
    var key = worklogKeyFor(f, action);
    var payload = buildWorklogPayload(f, action, key);
    wl.busy = true; wlRerender();
    api(action === 'update' ? 'worklog.update' : 'worklog.submit', payload).then(function (res) {
      wl.busy = false;
      resetWorklogKey(f, action);
      wl.form = null;
      wl.detail = res.worklog; wl.detailId = res.worklog.worklog_id; wl.detailLoading = false; wl.detailError = '';
      wl.detailUi = {}; wl.cancelUi = null; wl.reassign = null;
      wl.view = 'detail';
      toast(action === 'update' ? '수정 내용을 저장했어요.' : '일지를 제출했어요.', 2600);
      wlRerender(); scrollMainTop();
      loadWorklogList({ silent: true });
    }).catch(function (e) {
      wl.busy = false;
      if (e && e.code === 'AUTH') { handleAuthError(e); return; }
      toast((e && e.message) || '저장하지 못했어요.', 3600);
      wlRerender();
    });
  }

  function onWorklogFieldChange(t) {
    var field = t.getAttribute('data-wl-field');
    if (!field) return;
    var wl = state.worklog; var f = wl.form;
    var idx = Number(t.getAttribute('data-wl-index'));
    var mid = t.getAttribute('data-wl-mid') || '';
    var val = t.type === 'checkbox' ? !!t.checked : t.value;
    if (field === 'workDate') { if (f) f.workDate = val; return; }
    if (field === 'changeReason') { if (f) f.reason = val; return; }
    if (field === 'cancelReason') { if (wl.cancelUi) { wl.cancelUi.reason = val; wl.cancelUi.key = ''; } return; }
    if (field === 'memberLookupQ') { if (wl.memberSearch) wl.memberSearch.q = val; return; }
    if (field === 'reassignQ') { if (wl.reassign) wl.reassign.q = val; return; }
    if (field === 'reassignReason') { if (wl.reassign) wl.reassign.reason = val; return; }
    if (!f || !f.items[idx]) return;
    var it = f.items[idx];
    if (field === 'itemContent') { it.content = val; return; }
    if (field === 'itemType') { it.workType = val; return; }
    if (field === 'itemProgress') { it.progressStatus = val; return; }
    if (field === 'itemIncomplete') { it.isIncomplete = !!val; return; }
    if (field === 'itemNext') { it.nextSchedule = val; return; }
    if (field === 'itemCoop') { it.coopRequest = val; return; }
    if (field === 'memberSearchQ') { it.searchQ = val; return; }
    var mm = null;
    for (var i = 0; i < it.members.length; i++) if (String(it.members[i].memberId) === String(mid)) { mm = it.members[i]; break; }
    if (!mm) return;
    if (field === 'memberCat') mm.recordType = val;
    else if (field === 'memberSummary') mm.summary = val;
    else if (field === 'memberFollow') mm.followUpDate = val;
    else if (field === 'memberDetail') mm.detailText = val;
    else if (field === 'memberAllowed') {
      var uid = t.getAttribute('data-wl-uid') || '';
      var pos = mm.allowedUserIds.indexOf(uid);
      if (val && pos < 0) mm.allowedUserIds.push(uid);
      if (!val && pos >= 0) mm.allowedUserIds.splice(pos, 1);
    }
  }

  function runItemMemberSearch(index) {
    var wl = state.worklog; var f = wl.form; if (!f) return;
    var it = f.items[index]; if (!it || it.searchLoading) return;
    var q = String(it.searchQ || '').trim();
    if (!q) { it.searchMsg = '이름·교구·속회를 입력해 주세요.'; wlRerender(); return; }
    it.searchLoading = true; it.searchMsg = '';
    api('member.search', { q: q }).then(function (res) {
      it.searchLoading = false;
      it.searchResults = (res && res.members) || [];
      it.searchMsg = it.searchResults.length ? '' : '검색 결과가 없습니다. 이름·교구·속회를 바꿔 보세요.';
      wlRerender();
    }).catch(function (e) {
      it.searchLoading = false;
      if (e && e.code === 'AUTH') { handleAuthError(e); return; }
      it.searchMsg = (e && e.message) || '성도를 검색하지 못했어요.';
      wlRerender();
    });
  }

  function pickItemMember(index, memberId) {
    var f = state.worklog.form; if (!f) return;
    var it = f.items[index]; if (!it) return;
    var r = null;
    (it.searchResults || []).forEach(function (x) { if (String(x.member_id) === String(memberId)) r = x; });
    if (!r) return;
    for (var i = 0; i < it.members.length; i++) {
      if (String(it.members[i].memberId) === String(r.member_id)) { toast('이미 연결된 성도예요.', 2200); return; }
    }
    if (it.members.length >= 10) { toast('한 항목에 연결할 수 있는 성도는 최대 10명이에요.'); return; }
    it.members.push({
      memberId: r.member_id, name: r.name || '', grandParish: r.grand_parish || '', parish: r.parish || '', cell: r.cell || '', title: r.title || '',
      recordType: WORKLOG_CATEGORIES.indexOf(it.workType) >= 0 ? it.workType : '심방', summary: '', followUpDate: '', detailText: '', allowedUserIds: []
    });
    it.searchResults = null; it.searchQ = ''; it.searchMsg = '';
    wlRerender();
  }

  function unpickItemMember(index, memberId) {
    var f = state.worklog.form; if (!f) return;
    var it = f.items[index]; if (!it) return;
    it.members = it.members.filter(function (m) { return String(m.memberId) !== String(memberId); });
    wlRerender();
  }

  function wlRemoveItem(index) {
    var f = state.worklog.form; if (!f) return;
    var it = f.items[index]; if (!it) return;
    if (f.mode === 'edit' && it.itemId) { toast('제출된 일지의 항목은 삭제할 수 없어요. 일지 취소를 이용해 주세요.', 3000); return; }
    if (f.items.length <= 1) { toast('항목은 하나 이상 있어야 해요.', 2200); return; }
    f.items.splice(index, 1);
    wlRerender();
  }

  function wlAllowedChips(m, index) {
    var me = state.me || {};
    var html = '';
    activeMembers().forEach(function (u) {
      if (String(u.id) === String(me.id)) return;
      var on = (m.allowedUserIds || []).indexOf(String(u.id)) >= 0;
      html += '<label class="wl-allow-chip' + (on ? ' on' : '') + '"><input type="checkbox" data-wl-field="memberAllowed" data-wl-index="' + index + '" data-wl-mid="' + esc(m.memberId) + '" data-wl-uid="' + esc(u.id) + '"' + (on ? ' checked' : '') + '> ' + esc(u.name) + '</label>';
    });
    return html || '<span class="wl-policy-note">지정할 교역자가 없습니다.</span>';
  }

  function wlSelectedMemberCard(m, index) {
    return '<div class="wl-mem-card" data-wl-member-card="' + esc(m.memberId) + '">' +
      '<div class="wl-mem-head"><span class="wl-mem-name">' + esc(m.name) + '</span>' +
      '<span class="wl-mid wl-mid-strong">' + esc(m.memberId) + '</span>' +
      '<span class="wl-mem-org">' + esc(wlOrgText({ grand_parish: m.grandParish, parish: m.parish, cell: m.cell })) + '</span>' +
      '<button type="button" class="wl-x" data-action="wl-unpick-member" data-index="' + index + '" data-mid="' + esc(m.memberId) + '" aria-label="연결 해제">✕</button></div>' +
      '<div class="wl-grid2">' +
      '<label class="wl-field"><span class="field-label">목회 유형</span><select class="select" data-wl-field="memberCat" data-wl-index="' + index + '" data-wl-mid="' + esc(m.memberId) + '">' + wlOptions(WORKLOG_CATEGORIES, m.recordType) + '</select></label>' +
      '<label class="wl-field"><span class="field-label">후속 일정 <span class="hint">선택</span></span><input type="date" class="input" data-wl-field="memberFollow" data-wl-index="' + index + '" data-wl-mid="' + esc(m.memberId) + '" value="' + esc(m.followUpDate || '') + '"></label>' +
      '</div>' +
      '<label class="wl-field"><span class="field-label">공개 가능한 요약 <span class="hint">일반 보고·이력에 표시</span></span><input class="input" data-wl-field="memberSummary" data-wl-index="' + index + '" data-wl-mid="' + esc(m.memberId) + '" value="' + esc(m.summary || '') + '" placeholder="예: 건강 확인 및 기도 (상담 내용은 쓰지 마세요)"></label>' +
      '<details class="wl-detail-toggle"><summary>상담 상세 (지정 권한자 전용)</summary>' +
      '<textarea class="textarea" data-wl-field="memberDetail" data-wl-index="' + index + '" data-wl-mid="' + esc(m.memberId) + '" rows="2" placeholder="상담 상세는 별도 보안 저장소에만 저장돼요">' + esc(m.detailText || '') + '</textarea>' +
      '<div class="wl-allowed"><div class="wl-allowed-title">열람 허용 교역자 (작성자는 항상 열람)</div><div class="wl-allowed-chips">' + wlAllowedChips(m, index) + '</div></div>' +
      '</details></div>';
  }

  function wlSearchResultBtn(r, index) {
    return '<button type="button" class="wl-result" data-action="wl-pick-member" data-index="' + index + '" data-mid="' + esc(r.member_id) + '">' +
      '<span class="wl-result-name">' + esc(r.name) + '</span>' +
      '<span class="wl-mid wl-mid-strong">' + esc(r.member_id) + '</span>' +
      '<span class="wl-result-org">' + esc(wlOrgText(r)) + (r.affiliation_year ? ' · ' + esc(r.affiliation_year) : '') + (r.title ? ' · ' + esc(r.title) : '') + '</span></button>';
  }

  function renderWorklogFormItem(it, i, f) {
    var canRemove = !(f.mode === 'edit' && it.itemId) && f.items.length > 1;
    var html = '<div class="card wl-item" data-wl-item-card="' + i + '">' +
      '<div class="wl-item-head"><span class="wl-item-no">항목 ' + (i + 1) + '</span>' +
      (canRemove ? '<button type="button" class="btn btn-ghost btn-sm" data-action="wl-remove-item" data-index="' + i + '">삭제</button>' : '') + '</div>' +
      '<div class="wl-grid2">' +
      '<label class="wl-field"><span class="field-label">업무 유형</span><select class="select" data-wl-field="itemType" data-wl-index="' + i + '">' + wlOptions(WORKLOG_TYPES, it.workType) + '</select></label>' +
      '<label class="wl-field"><span class="field-label">진행 상태</span><select class="select" data-wl-field="itemProgress" data-wl-index="' + i + '">' + wlOptions(WORKLOG_PROGRESS, it.progressStatus) + '</select></label>' +
      '</div>' +
      '<label class="wl-field"><span class="field-label">오늘 한 일</span><textarea class="textarea" id="wlItemContent_' + i + '" data-wl-field="itemContent" data-wl-index="' + i + '" rows="3" placeholder="오늘 한 일을 간단히 적어 주세요">' + esc(it.content || '') + '</textarea></label>' +
      '<label class="wl-check"><input type="checkbox" data-wl-field="itemIncomplete" data-wl-index="' + i + '"' + (it.isIncomplete ? ' checked' : '') + '> <span>미완료 (다음 날 이어서)</span></label>' +
      '<div class="wl-grid2">' +
      '<label class="wl-field"><span class="field-label">다음 일정 <span class="hint">선택</span></span><input class="input" data-wl-field="itemNext" data-wl-index="' + i + '" value="' + esc(it.nextSchedule || '') + '" placeholder="예: 1/5 재방문"></label>' +
      '<label class="wl-field"><span class="field-label">협조 요청 <span class="hint">선택</span></span><input class="input" data-wl-field="itemCoop" data-wl-index="' + i + '" value="' + esc(it.coopRequest || '') + '" placeholder="예: 차량 협조"></label>' +
      '</div>' +
      '<div class="wl-members-sec">' +
      '<div class="field-label">성도 연결 <span class="hint">이름만으로 자동 연결하지 않아요 · 직접 선택</span></div>' +
      (it.members.length ? '<div class="wl-selected-members">' + it.members.map(function (m) { return wlSelectedMemberCard(m, i); }).join('') + '</div>' : '') +
      '<div class="wl-search-row">' +
      '<input class="input" id="wlSearchQ_' + i + '" data-wl-field="memberSearchQ" data-wl-index="' + i + '" value="' + esc(it.searchQ || '') + '" placeholder="성도 검색: 이름·교구·속회 (예: 홍길동 은혜)" aria-label="성도 검색">' +
      '<button type="button" class="btn btn-soft btn-sm" data-action="wl-search-member" data-index="' + i + '"' + (it.searchLoading ? ' disabled' : '') + '>' + (it.searchLoading ? '검색 중…' : '검색') + '</button></div>' +
      (it.searchMsg ? '<div class="wl-search-msg">' + esc(it.searchMsg) + '</div>' : '') +
      (it.searchResults && it.searchResults.length ? '<div class="wl-search-results">' + it.searchResults.map(function (r) { return wlSearchResultBtn(r, i); }).join('') + '</div>' : '') +
      '</div></div>';
    return html;
  }

  function renderWorklogForm() {
    var wl = state.worklog; var f = wl.form;
    if (!f) return renderWorklogList();
    var isEdit = f.mode === 'edit';
    var html = '<div class="wl-view wl-form-view">';
    html += '<div class="wl-head"><button type="button" class="btn btn-ghost btn-sm" id="wlBackListBtn" data-action="wl-back-list">‹ 목록</button>' +
      '<div class="wl-head-main"><div class="wl-title">' + (isEdit ? '업무일지 수정' : '새 업무일지') + '</div>' +
      '<div class="wl-sub">' + (isEdit ? ('제출된 일지 · v' + esc(String(f.version || 1)) + ' → 저장하면 v' + esc(String(Number(f.version || 1) + 1))) : '임시저장 또는 바로 제출') + '</div></div></div>';
    html += '<div class="card wl-auto-card" id="wlAutoCard">' +
      '<div class="wl-auto-row"><span class="wl-auto-k">작성일</span><input type="date" class="input wl-auto-input" id="wlWorkDate" data-wl-field="workDate" value="' + esc(f.workDate || '') + '" aria-label="작성일"></div>' +
      '<div class="wl-auto-row"><span class="wl-auto-k">작성자</span><span class="wl-auto-v" id="wlAuthorName">' + esc(f.authorName || (state.me && state.me.name) || '') + '</span></div>' +
      '<div class="wl-auto-row"><span class="wl-auto-k">담당 부서·교구</span><span class="wl-auto-v" id="wlOrgName">' + esc((f.dept || '') + (f.parish ? ' · ' + f.parish : '')) + '</span></div>' +
      '</div>';
    if (isEdit) {
      html += '<div class="card wl-reason-card"><label class="wl-field"><span class="field-label">변경 사유 <span class="hint">필수 · 감사 기록에 남아요</span></span>' +
        '<input class="input" id="wlChangeReason" data-wl-field="changeReason" value="' + esc(f.reason || '') + '" placeholder="예: 심방 요약 보완"></label>' +
        '<p class="card-sub">수정해도 기존 결재는 유지되고, 변경 전 내용은 새 버전으로 보존됩니다.</p></div>';
    }
    f.items.forEach(function (it, i) { html += renderWorklogFormItem(it, i, f); });
    html += '<button type="button" class="btn btn-soft btn-block wl-add-item" id="wlAddItemBtn" data-action="wl-add-item">＋ 항목 추가</button>';
    html += '<div class="wl-actions" id="wlActions">';
    if (!isEdit) {
      html += '<button type="button" class="btn btn-ghost wl-act-draft" id="wlDraftBtn" data-action="wl-save-draft"' + (wl.busy ? ' disabled' : '') + '>' + (wl.busy ? '저장 중…' : '임시저장') + '</button>';
    }
    html += '<button type="button" class="btn btn-yellow wl-act-submit" id="wlSubmitBtn" data-action="wl-submit"' + (wl.busy ? ' disabled' : '') + '>' +
      (wl.busy ? '처리 중…' : (isEdit ? '수정 저장' : '제출')) + '</button>';
    html += '</div></div>';
    return html;
  }

  /* ---------- 8.5.3 상세 ---------- */
  function openWorklogDetail(id) {
    var wl = state.worklog;
    wl.view = 'detail'; wl.detailId = id; wl.detail = null; wl.detailError = ''; wl.detailLoading = true;
    wl.detailUi = {}; wl.cancelUi = null; wl.reassign = null;
    wl.detailSeq++;
    var seq = wl.detailSeq;
    wlRerender(); scrollMainTop();
    api('worklog.get', { worklogId: id }).then(function (res) {
      if (wl.detailSeq !== seq || wl.view !== 'detail' || wl.detailId !== id) return;
      wl.detailLoading = false; wl.detail = res.worklog;
      wlRerender();
    }).catch(function (e) {
      if (wl.detailSeq !== seq || wl.view !== 'detail') return;
      wl.detailLoading = false;
      if (e && e.code === 'AUTH') { handleAuthError(e); return; }
      wl.detailError = (e && e.message) || '일지를 불러오지 못했어요.';
      wlRerender();
    });
  }

  function loadPastoralDetail(historyId) {
    var wl = state.worklog; if (!historyId) return;
    var cur = wl.detailUi[historyId];
    if (cur && cur.loading) return;
    wl.detailUi[historyId] = { loading: true, text: '', error: '', updatedAt: '' };
    wlRerender();
    api('pastoral.detail.get', { historyId: historyId }).then(function (res) {
      wl.detailUi[historyId] = { loading: false, text: (res && res.detail_text) || '', error: '', updatedAt: (res && res.updated_at) || '' };
      wlRerender();
    }).catch(function (e) {
      if (e && e.code === 'AUTH') { handleAuthError(e); return; }
      wl.detailUi[historyId] = { loading: false, text: '', error: (e && e.message) || '상담 상세를 불러오지 못했어요.', updatedAt: '' };
      wlRerender();
    });
  }

  function wlDetailBox(historyId) {
    var ui = state.worklog.detailUi[historyId];
    if (!ui) return '';
    if (ui.loading) return '<div class="wl-detail-box" data-wl-detail-box="' + esc(historyId) + '">상담 상세를 불러오는 중…</div>';
    if (ui.error) return '<div class="wl-detail-box wl-detail-err" data-wl-detail-box="' + esc(historyId) + '">' + esc(ui.error) + '</div>';
    return '<div class="wl-detail-box" data-wl-detail-box="' + esc(historyId) + '"><div class="wl-detail-text">' + esc(ui.text) + '</div>' +
      '<div class="wl-detail-foot">지정 권한자 전용 · 열람 기록이 남습니다' + (ui.updatedAt ? ' · ' + esc(wlTimeText(ui.updatedAt)) : '') + '</div></div>';
  }

  function wlHistoryCard(h, opts) {
    opts = opts || {};
    var isActive = h.status === 'ACTIVE';
    var html = '<div class="wl-hist' + (isActive ? '' : ' wl-hist-cancelled') + '" data-wl-history="' + esc(h.history_id) + '">' +
      '<div class="wl-hist-top">' +
      '<span class="wl-cat-chip">' + esc(h.category || '') + '</span>' +
      '<span class="wl-hist-date">' + esc(h.occurred_date || '') + '</span>' +
      '<span class="wl-hist-status' + (isActive ? ' active' : ' cancelled') + '">' + (isActive ? '유효' : '취소됨') + '</span>' +
      (h.is_past_org ? '<span class="wl-past-chip">이동 전 기록</span>' : '') +
      '</div>' +
      '<div class="wl-hist-who">' + esc(h.member_name || '') + ' <span class="wl-mid">' + esc(h.member_id || '') + '</span>' +
      (h.pastor_name ? ' · 담당 ' + esc(h.pastor_name) : '') + '</div>' +
      '<div class="wl-hist-summary">' + esc(h.public_summary || '') + '</div>' +
      '<div class="wl-hist-meta">' +
      (h.follow_up_date ? '후속 일정 ' + esc(h.follow_up_date) + ' · ' : '') +
      '발생 당시 ' + esc([h.org_grand_parish_snapshot, h.org_parish_snapshot, h.org_cell_snapshot, h.org_year_snapshot].filter(Boolean).join(' · ')) +
      ' · v' + esc(String(h.version || 1)) + '</div>';
    if (isActive) {
      html += '<div class="wl-hist-actions">' +
        '<button type="button" class="btn btn-soft btn-sm wl-show-detail-btn" data-action="wl-show-detail" data-hid="' + esc(h.history_id) + '">상담 상세 보기</button>' +
        (opts.canReassign ? '<button type="button" class="btn btn-ghost btn-sm" data-action="wl-reassign-open" data-item-id="' + esc(h.item_id || '') + '" data-mid="' + esc(h.member_id || '') + '" data-link-id="' + esc(h.link_id || '') + '">성도 정정</button>' : '') +
        '</div>' + wlDetailBox(h.history_id);
    }
    html += '</div>';
    return html;
  }

  function renderWorklogReassignBox() {
    var wr = state.worklog.reassign; if (!wr) return '';
    var html = '<div class="card wl-reassign-card" id="wlReassignBox">' +
      '<div class="card-title">성도 오선택 정정</div>' +
      '<p class="card-sub">기존 연결(' + esc(wr.fromName || '') + ' <span class="wl-mid">' + esc(wr.fromMemberId) + '</span>)은 취소로 보존되고, 새로 선택한 성도에 목회 이력이 만들어집니다. 상담 상세도 새 이력으로 옮겨집니다.</p>';
    if (wr.toMemberId) {
      html += '<div class="wl-reassign-picked">정정 대상: <b>' + esc(wr.toName || '') + '</b> <span class="wl-mid wl-mid-strong">' + esc(wr.toMemberId) + '</span> ' +
        '<button type="button" class="link-btn" data-action="wl-reassign-repick">바꾸기</button></div>';
    } else {
      html += '<div class="wl-search-row"><input class="input" id="wlReassignQ" data-wl-field="reassignQ" value="' + esc(wr.q || '') + '" placeholder="정정할 성도 검색: 이름·교구·속회">' +
        '<button type="button" class="btn btn-soft btn-sm" data-action="wl-reassign-search"' + (wr.loading ? ' disabled' : '') + '>' + (wr.loading ? '검색 중…' : '검색') + '</button></div>';
      if (wr.msg) html += '<div class="wl-search-msg">' + esc(wr.msg) + '</div>';
      if (wr.results && wr.results.length) {
        html += '<div class="wl-search-results">' + wr.results.map(function (r) {
          return '<button type="button" class="wl-result" data-action="wl-reassign-pick" data-mid="' + esc(r.member_id) + '"><span class="wl-result-name">' + esc(r.name) + '</span>' +
            '<span class="wl-mid wl-mid-strong">' + esc(r.member_id) + '</span><span class="wl-result-org">' + esc(wlOrgText(r)) + (r.cell ? '' : '') + (r.title ? ' · ' + esc(r.title) : '') + '</span></button>';
        }).join('') + '</div>';
      }
    }
    html += '<label class="wl-field"><span class="field-label">정정 사유 <span class="hint">필수</span></span><input class="input" id="wlReassignReason" data-wl-field="reassignReason" value="' + esc(wr.reason || '') + '" placeholder="예: 동명이인 오선택 정정"></label>' +
      '<div class="wl-actions-inline">' +
      '<button type="button" class="btn btn-ghost btn-sm" data-action="wl-reassign-cancel">닫기</button>' +
      '<button type="button" class="btn btn-yellow btn-sm" id="wlReassignConfirm" data-action="wl-reassign-confirm"' + (state.worklog.busy ? ' disabled' : '') + '>정정 저장</button></div></div>';
    return html;
  }

  function renderWorklogDetail() {
    var wl = state.worklog;
    if (wl.detailLoading && !wl.detail) {
      return '<div class="wl-view"><div class="wl-head"><button type="button" class="btn btn-ghost btn-sm" data-action="wl-back-list">‹ 목록</button>' +
        '<div class="wl-head-main"><div class="wl-title">업무일지</div></div></div><div class="card wl-empty">불러오는 중…</div></div>';
    }
    if (wl.detailError && !wl.detail) {
      return '<div class="wl-view"><div class="wl-head"><button type="button" class="btn btn-ghost btn-sm" data-action="wl-back-list">‹ 목록</button>' +
        '<div class="wl-head-main"><div class="wl-title">업무일지</div></div></div><div class="card wl-empty">' + esc(wl.detailError) + '</div></div>';
    }
    var d = wl.detail; if (!d) return renderWorklogList();
    var me = state.me || {};
    var isAuthor = String(d.author_id) === String(me.id);
    var canEdit = isAuthor && d.status === 'SUBMITTED';
    var canDelete = isAuthor && d.status !== 'DELETED';
    var html = '<div class="wl-view wl-detail-view">';
    html += '<div class="wl-head"><button type="button" class="btn btn-ghost btn-sm" id="wlBackListBtn" data-action="wl-back-list">‹ 목록</button>' +
      '<div class="wl-head-main"><div class="wl-title">업무일지 ' + wlStatusBadge(d.status) + '</div>' +
      '<div class="wl-sub">' + esc(d.work_date || '') + ' · ' + esc(d.author_name || '') + ' · v' + esc(String(d.version || 1)) + '</div></div>' +
      '<div class="wl-head-actions">' +
      (canEdit ? '<button type="button" class="btn btn-soft btn-sm" id="wlEditBtn" data-action="wl-edit">수정</button>' : '') +
      (canDelete ? '<button type="button" class="btn btn-danger btn-sm" id="wlCancelBtn" data-action="wl-cancel-open">일지 취소</button>' : '') +
      '</div></div>';
    html += '<div class="card wl-meta-card"><div class="wl-meta-row"><span>업무일지 ID</span><code>' + esc(d.worklog_id) + '</code></div>' +
      '<div class="wl-meta-row"><span>담당 부서·교구</span><b>' + esc((d.dept || '') + (d.parish ? ' · ' + d.parish : '')) + '</b></div>' +
      '<div class="wl-meta-row"><span>작성</span><span>' + esc(wlTimeText(d.created_at)) + '</span></div>' +
      (d.submitted_at ? '<div class="wl-meta-row"><span>제출</span><span>' + esc(wlTimeText(d.submitted_at)) + '</span></div>' : '') +
      (d.status === 'DELETED' ? '<div class="wl-meta-row wl-deleted-row"><span>취소</span><span>' + esc(wlTimeText(d.deleted_at)) + (d.delete_reason ? ' · 사유: ' + esc(d.delete_reason) : '') + '</span></div>' : '') +
      '</div>';
    html += '<div class="wl-items">';
    (d.items || []).forEach(function (it, i) {
      html += '<div class="card wl-item wl-item-view"><div class="wl-item-head"><span class="wl-item-no">항목 ' + (i + 1) + '</span>' +
        '<span class="wl-cat-chip">' + esc(it.work_type || '') + '</span>' +
        '<span class="wl-prog-chip">' + esc(it.progress_status || '') + '</span>' +
        (it.is_incomplete === 'Y' ? '<span class="wl-incomplete-chip">미완료</span>' : '') + '</div>' +
        '<div class="wl-item-content">' + esc(it.content || '') + '</div>' +
        (it.next_schedule ? '<div class="wl-item-line">다음 일정: ' + esc(it.next_schedule) + '</div>' : '') +
        (it.coop_request ? '<div class="wl-item-line">협조 요청: ' + esc(it.coop_request) + '</div>' : '');
      if (it.members && it.members.length) {
        html += '<div class="wl-item-members">';
        it.members.forEach(function (m) {
          html += '<div class="wl-item-member"><span class="wl-mem-name">' + esc(m.member_name || '') + '</span> ' +
            '<span class="wl-mid wl-mid-strong">' + esc(m.member_id) + '</span> ' +
            '<span class="wl-mem-org">' + esc(wlOrgText({ grand_parish: m.member_grand_parish, parish: m.member_parish, cell: m.member_cell })) + '</span> ' +
            '<span class="wl-cat-chip">' + esc(m.record_type || '') + '</span> ' +
            '<button type="button" class="btn btn-soft btn-sm" data-action="wl-member-history-open" data-mid="' + esc(m.member_id) + '">목회 이력</button>' +
            '</div>';
        });
        html += '</div>';
      }
      html += '</div>';
    });
    html += '</div>';

    if (wl.cancelUi) {
      html += '<div class="card wl-cancel-card" id="wlCancelBox"><div class="card-title">일지 취소 (소프트 삭제)</div>' +
        '<p class="card-sub">연결된 목회 이력도 함께 취소(상태 CANCELLED)되고, 어떤 기록도 지워지지 않고 감사 로그에 남습니다.</p>' +
        '<label class="wl-field"><span class="field-label">취소 사유 <span class="hint">선택</span></span>' +
        '<input class="input" id="wlCancelReason" data-wl-field="cancelReason" value="' + esc(wl.cancelUi.reason || '') + '" placeholder="예: 잘못 작성한 일지"></label>' +
        '<div class="wl-actions-inline"><button type="button" class="btn btn-ghost btn-sm" data-action="wl-cancel-close">닫기</button>' +
        '<button type="button" class="btn btn-danger btn-sm" id="wlCancelConfirm" data-action="wl-cancel-confirm"' + (wl.busy ? ' disabled' : '') + '>취소 확정</button></div></div>';
    }
    if (wl.reassign) html += renderWorklogReassignBox();

    html += '<div class="wl-hist-sec"><div class="wl-sec-title">연결된 목회 이력 <span class="hint">공개 요약 · 상담 상세는 버튼을 눌러 별도 요청</span></div>';
    if (!d.histories || !d.histories.length) {
      html += '<div class="card wl-empty wl-hist-empty">공개된 목회 이력이 없습니다.</div>';
    } else {
      d.histories.forEach(function (h) {
        html += wlHistoryCard(h, { canReassign: (isAuthor || (me && me.isAdmin)) && d.status !== 'DELETED' && h.status === 'ACTIVE' });
      });
    }
    html += '</div>';
    html += '</div>';
    return html;
  }

  /* ---------- 8.5.4 성도별 목회 이력 ---------- */
  function openWorklogMemberSearch() {
    var wl = state.worklog;
    wl.memberSearch = wl.memberSearch || { q: '', results: null, loading: false, msg: '' };
    wl.view = 'memberSearch'; wl.cancelUi = null; wl.reassign = null; wl.detailUi = {};
    wlRerender(); scrollMainTop();
  }

  function runWorklogMemberLookup() {
    var wl = state.worklog; var ms = wl.memberSearch;
    if (!ms || ms.loading) return;
    var q = String(ms.q || '').trim();
    if (!q) { ms.msg = '이름·교구·속회를 입력해 주세요.'; wlRerender(); return; }
    ms.loading = true; ms.msg = '';
    api('member.search', { q: q }).then(function (res) {
      ms.loading = false; ms.results = (res && res.members) || [];
      ms.msg = ms.results.length ? '' : '검색 결과가 없습니다.';
      wlRerender();
    }).catch(function (e) {
      ms.loading = false;
      if (e && e.code === 'AUTH') { handleAuthError(e); return; }
      ms.msg = (e && e.message) || '성도를 검색하지 못했어요.';
      wlRerender();
    });
  }

  function renderWorklogMemberSearch() {
    var wl = state.worklog; var ms = wl.memberSearch || { q: '', results: null, loading: false, msg: '' };
    var html = '<div class="wl-view">';
    html += '<div class="wl-head"><button type="button" class="btn btn-ghost btn-sm" data-action="wl-back-list">‹ 목록</button>' +
      '<div class="wl-head-main"><div class="wl-title">성도별 목회 이력</div><div class="wl-sub">이름·교구·속회로 검색한 뒤 교적 고유번호(member_id)로 선택</div></div></div>';
    html += '<div class="card wl-lookup-card"><div class="wl-search-row">' +
      '<input class="input" id="wlMemberLookupQ" data-wl-field="memberLookupQ" value="' + esc(ms.q || '') + '" placeholder="예: 홍길동 은혜" aria-label="성도 검색">' +
      '<button type="button" class="btn btn-yellow btn-sm" id="wlMemberLookupBtn" data-action="wl-member-search-run"' + (ms.loading ? ' disabled' : '') + '>' + (ms.loading ? '검색 중…' : '검색') + '</button></div>' +
      (ms.msg ? '<div class="wl-search-msg">' + esc(ms.msg) + '</div>' : '');
    if (ms.results && ms.results.length) {
      html += '<div class="wl-search-results">' + ms.results.map(function (r) {
        return '<button type="button" class="wl-result" data-action="wl-member-history-open" data-mid="' + esc(r.member_id) + '"><span class="wl-result-name">' + esc(r.name) + '</span>' +
          '<span class="wl-mid wl-mid-strong">' + esc(r.member_id) + '</span><span class="wl-result-org">' + esc(wlOrgText(r)) + (r.affiliation_year ? ' · ' + esc(r.affiliation_year) : '') + (r.title ? ' · ' + esc(r.title) : '') + '</span></button>';
      }).join('') + '</div>';
    }
    html += '</div></div>';
    return html;
  }

  function openMemberHistory(memberId, prevView) {
    var wl = state.worklog;
    wl.view = 'member'; wl.memberSeq++;
    var seq = wl.memberSeq;
    wl.member = { memberId: memberId, member: null, histories: [], loading: true, error: '', hidden_past_count: 0, can_view_past_history: false, prevView: prevView || 'list' };
    wl.detailUi = {}; wl.cancelUi = null; wl.reassign = null;
    wlRerender(); scrollMainTop();
    api('pastoral.history', { memberId: memberId }).then(function (res) {
      if (wl.memberSeq !== seq || wl.view !== 'member') return;
      wl.member.loading = false; wl.member.member = res.member || null; wl.member.histories = res.histories || [];
      wl.member.hidden_past_count = Number(res.hidden_past_count || 0);
      wl.member.can_view_past_history = !!res.can_view_past_history;
      wlRerender();
    }).catch(function (e) {
      if (wl.memberSeq !== seq || wl.view !== 'member') return;
      wl.member.loading = false;
      if (e && e.code === 'AUTH') { handleAuthError(e); return; }
      wl.member.error = (e && e.message) || '목회 이력을 불러오지 못했어요.';
      wlRerender();
    });
  }

  function renderWorklogMemberHistory() {
    var wl = state.worklog; var mv = wl.member;
    var html = '<div class="wl-view wl-member-history-view">';
    html += '<div class="wl-head"><button type="button" class="btn btn-ghost btn-sm" id="wlMemberBackBtn" data-action="wl-member-back">‹ 뒤로</button>' +
      '<div class="wl-head-main"><div class="wl-title">성도별 목회 이력</div></div></div>';
    if (!mv) return html + '</div>';
    if (mv.loading) return html + '<div class="card wl-empty">불러오는 중…</div></div>';
    if (mv.error) return html + '<div class="card wl-empty">' + esc(mv.error) + '</div></div>';
    var m = mv.member || {};
    html += '<div class="card wl-member-card" id="wlMemberCard">' +
      '<div class="wl-member-top"><span class="wl-member-name">' + esc(m.name || '') + '</span>' +
      '<span class="wl-mid wl-mid-strong">' + esc(m.member_id || '') + '</span>' +
      (m.title ? '<span class="wl-cat-chip">' + esc(m.title) + '</span>' : '') + '</div>' +
      '<div class="wl-member-org">' + esc(wlOrgText(m)) + (m.affiliation_year ? ' · ' + esc(m.affiliation_year) + '년 소속' : '') + '</div>' +
      '</div>';
    if (mv.hidden_past_count > 0) {
      html += '<div class="wl-past-note">이동 전 기록은 담임목사·행정목사만 열람할 수 있습니다.</div>';
    }
    html += '<div class="wl-hist-sec"><div class="wl-sec-title">목회 이력 <span class="hint">날짜순 · 공개 요약</span></div>';
    if (!mv.histories.length) html += '<div class="card wl-empty">표시할 목회 이력이 없습니다.</div>';
    else mv.histories.forEach(function (h) { html += wlHistoryCard(h, { canReassign: false }); });
    html += '</div></div>';
    return html;
  }

  /* ---------- 8.5.5 오선택 정정 ---------- */
  function openReassign(itemId, fromMemberId, linkId) {
    var wl = state.worklog; if (!wl.detail) return;
    var fromName = '';
    (wl.detail.items || []).forEach(function (it) {
      (it.members || []).forEach(function (m) { if (String(m.member_id) === String(fromMemberId)) fromName = m.member_name || ''; });
    });
    wl.reassign = { worklogId: wl.detail.worklog_id, itemId: itemId, linkId: linkId, fromMemberId: fromMemberId, fromName: fromName,
      q: '', results: null, loading: false, msg: '', toMemberId: '', toName: '', reason: '', key: '', keySig: '' };
    wlRerender();
  }

  function runReassignSearch() {
    var wl = state.worklog; var wr = wl.reassign; if (!wr || wr.loading) return;
    var q = String(wr.q || '').trim();
    if (!q) { wr.msg = '검색어(이름·교구·속회)를 입력해 주세요.'; wlRerender(); return; }
    wr.loading = true; wr.msg = '';
    api('member.search', { q: q }).then(function (res) {
      wr.loading = false; wr.results = (res && res.members) || [];
      wr.msg = wr.results.length ? '' : '검색 결과가 없습니다.';
      wlRerender();
    }).catch(function (e) {
      wr.loading = false;
      if (e && e.code === 'AUTH') { handleAuthError(e); return; }
      wr.msg = (e && e.message) || '검색하지 못했어요.';
      wlRerender();
    });
  }

  function pickReassign(mid) {
    var wr = state.worklog.reassign; if (!wr) return;
    var r = null;
    (wr.results || []).forEach(function (x) { if (String(x.member_id) === String(mid)) r = x; });
    if (!r) return;
    wr.toMemberId = r.member_id; wr.toName = r.name; wr.results = null; wr.q = ''; wr.msg = '';
    wlRerender();
  }

  function doReassign() {
    var wl = state.worklog; var wr = wl.reassign;
    if (!wr || wl.busy) return;
    if (!wr.toMemberId) { toast('정정할 성도를 검색해서 선택해 주세요.', 2600); return; }
    if (!String(wr.reason || '').trim()) { toast('정정 사유를 입력해 주세요.', 2600); return; }
    var sig = [wr.worklogId, wr.itemId, wr.fromMemberId, wr.toMemberId, wr.reason].join('|');
    if (wr.keySig !== sig) { wr.key = newWorklogKey(); wr.keySig = sig; }
    wl.busy = true; wlRerender();
    api('worklog.reassignMember', { worklogId: wr.worklogId, itemId: wr.itemId, linkId: wr.linkId, fromMemberId: wr.fromMemberId, toMemberId: wr.toMemberId, reason: wr.reason, idempotencyKey: wr.key }).then(function (res) {
      wl.busy = false; wl.reassign = null; wl.detailUi = {};
      if (res && res.worklog) wl.detail = res.worklog;
      toast('성도 연결을 정정했어요.', 2600);
      wlRerender();
      loadWorklogList({ silent: true });
    }).catch(function (e) {
      wl.busy = false;
      if (e && e.code === 'AUTH') { handleAuthError(e); return; }
      toast((e && e.message) || '정정하지 못했어요.', 3600);
      wlRerender();
    });
  }

  function deleteWorklog() {
    var wl = state.worklog; var d = wl.detail; var cu = wl.cancelUi;
    if (!d || !cu || wl.busy) return;
    if (!cu.key) cu.key = newWorklogKey();
    wl.busy = true; wlRerender();
    api('worklog.delete', { worklogId: d.worklog_id, reason: cu.reason || '', idempotencyKey: cu.key }).then(function (res) {
      wl.busy = false; wl.cancelUi = null; wl.detailUi = {}; wl.reassign = null;
      if (res && res.worklog) wl.detail = res.worklog;
      toast('일지를 취소했어요.', 2600);
      wlRerender();
      loadWorklogList({ silent: true });
    }).catch(function (e) {
      wl.busy = false;
      if (e && e.code === 'AUTH') { handleAuthError(e); return; }
      toast((e && e.message) || '일지를 취소하지 못했어요.', 3600);
      wlRerender();
    });
  }

  /* ---------- 8.5.6 v1.8.1 내 담당 부서·교구(표시) · 관리자 일지권한 설정 ----------
   *  · 둘 다 state.worklog 메모리에만 둔다(localStorage·IndexedDB·Cache Storage 쓰기 없음).
   *  · 내 정보의 담당 부서·교구는 「표시 이름」만 바꾼다(profile.assignment.update) — 열람 권한은 넓어지지 않는다.
   *  · 관리자 「일지 담당 부서·교구 설정」은 일지권한(SCOPES)을 편집한다(worklog.scopes.list · worklog.scopes.update).
   * ===================================================================== */
  var WL_SCOPE_BROAD = ['교역자', '사무직원', '관리직원'];

  function wlJoinHas(list, v) {
    for (var i = 0; i < (list || []).length; i++) if (String(list[i]) === String(v)) return true;
    return false;
  }

  /* ----- 내 정보: 담당 부서·교구(표시 이름) ----- */
  function myAssignmentCardInner() {
    var pr = state.worklog.profile;
    var admin = !!(state.me && state.me.isAdmin);
    var head = '<div class="card-title">담당 부서 · 교구 <span class="hint">업무일지 표시</span></div>';
    if (pr.loading && !pr.loaded) {
      return head + '<p class="card-sub" id="myAssignmentLoading">불러오는 중…</p>';
    }
    if (!pr.loaded && pr.error) {
      return head + '<p class="card-sub">' + esc(pr.error) + '</p>' +
        '<button type="button" class="btn btn-soft btn-sm" id="myAssignmentRetry" data-action="my-assignment-retry">다시 불러오기</button>';
    }
    var org = (state.worklog.context && state.worklog.context.org) || {};
    var orgText = (org.dept || '') + (org.parish ? (org.dept ? ' · ' : '') + org.parish : '');
    return head +
      '<p class="card-sub">「＋ 새 일지」의 담당 부서·교구 칸에 표시되는 이름이에요. 비워 두면 관리자가 정한 일지권한의 첫 값(또는 직군)으로 보여요.</p>' +
      '<form id="myAssignmentForm" class="form my-assign-form" autocomplete="off">' +
      '<div class="wl-grid2">' +
      '<label class="wl-field"><span class="field-label">담당 부서</span><input class="input" id="myDeptInput" data-my-assign="dept" value="' + esc(pr.dept || '') + '" maxlength="40" placeholder="예: 교육부" spellcheck="false" autocomplete="off" aria-label="담당 부서"></label>' +
      '<label class="wl-field"><span class="field-label">담당 교구</span><input class="input" id="myParishInput" data-my-assign="parish" value="' + esc(pr.parish || '') + '" maxlength="40" placeholder="예: 은혜" spellcheck="false" autocomplete="off" aria-label="담당 교구"></label>' +
      '</div>' +
      (pr.error ? '<p class="form-error my-assign-error" id="myAssignmentError" role="alert">' + esc(pr.error) + '</p>' : '') +
      '<p class="wl-policy-note" id="myAssignmentNote">성도 검색·열람 권한은 관리자가 「일지 담당 부서·교구 설정」에서 확정합니다.</p>' +
      '<div class="my-assign-row"><button type="submit" class="btn btn-yellow btn-sm" id="myAssignmentSaveBtn"' + (pr.saving ? ' disabled' : '') + '>' + (pr.saving ? '저장 중…' : '담당 부서·교구 저장') + '</button>' +
      (orgText ? '<span class="my-assign-org" id="myAssignmentOrg">지금 표시: <b>' + esc(orgText) + '</b></span>' : '') + '</div>' +
      '</form>' +
      (admin ? '<button type="button" class="btn btn-ghost btn-sm btn-block my-assign-scope-link" id="myScopeAdminLink" data-action="wl-scopes-open">일지 담당 부서·교구 설정(열람 권한) 열기 ›</button>' : '');
  }

  function paintMyAssignmentCard() {
    var el = $('myAssignmentCard');
    if (el) el.innerHTML = myAssignmentCardInner();
  }

  function loadMyAssignment(opts) {
    opts = opts || {};
    var pr = state.worklog.profile;
    if (!state.loggedIn || pr.loading) return;
    if (opts.force) { pr.loaded = false; }
    if (pr.loaded && !opts.force) return;
    pr.loading = true; if (!opts.silent) pr.error = '';
    paintMyAssignmentCard();
    api('profile.assignment.get', {}).then(function (res) {
      pr.loading = false; pr.loaded = true;
      pr.dept = (res && res.assignment && res.assignment.dept) || '';
      pr.parish = (res && res.assignment && res.assignment.parish) || '';
      pr.error = '';
      if (res && res.context) state.worklog.context = res.context;
      paintMyAssignmentCard();
    }).catch(function (e) {
      pr.loading = false; pr.loaded = true;
      if (e && e.code === 'AUTH') { handleAuthError(e); return; }
      pr.error = (e && e.message) || '담당 부서·교구를 불러오지 못했어요.';
      paintMyAssignmentCard();
    });
  }

  function saveMyAssignment() {
    var pr = state.worklog.profile;
    if (pr.saving) return;
    var deptEl = $('myDeptInput'), parishEl = $('myParishInput');
    var dept = deptEl ? String(deptEl.value || '').replace(/\s+/g, ' ').trim() : '';
    var parish = parishEl ? String(parishEl.value || '').replace(/\s+/g, ' ').trim() : '';
    if (/[\u0000-\u001F\u007F]/.test(dept) || /[\u0000-\u001F\u007F]/.test(parish)) { toast('담당 부서·교구에 사용할 수 없는 문자가 들어 있어요.', 3000); return; }
    if (/^[=+\-@]/.test(dept) || /^[=+\-@]/.test(parish)) { toast('담당 부서·교구는 =, +, -, @ 로 시작할 수 없어요.', 3200); return; }
    if (dept.length > 40 || parish.length > 40) { toast('담당 부서·교구는 40자까지 입력할 수 있어요.', 3000); return; }
    pr.saving = true; pr.error = '';
    paintMyAssignmentCard();
    api('profile.assignment.update', { dept: dept, parish: parish }).then(function (res) {
      pr.saving = false; pr.loaded = true;
      pr.dept = (res && res.assignment && res.assignment.dept) || '';
      pr.parish = (res && res.assignment && res.assignment.parish) || '';
      if (res && res.context) state.worklog.context = res.context;
      var sa = state.worklog.scopeAdmin;
      if (sa && sa.members && sa.members.length) {
        sa.members.forEach(function (m) { if (String(m.user_id) === String(state.me && state.me.id)) { m.display_dept = pr.dept; m.display_parish = pr.parish; } });
      }
      paintMyAssignmentCard();
      if (state.worklog.loaded) loadWorklogList({ silent: true });
      toast('담당 부서·교구를 저장했어요.', 2600);
    }).catch(function (e) {
      pr.saving = false;
      if (e && e.code === 'AUTH') { handleAuthError(e); return; }
      pr.error = (e && e.message) || '담당 부서·교구를 저장하지 못했어요.';
      paintMyAssignmentCard();
      toast(pr.error, 3600);
    });
  }

  /* ----- 관리자: 일지 담당 부서·교구(일지권한) 설정 ----- */
  function openWorklogScopesAdmin() {
    if (!state.me || !state.me.isAdmin) { toast('관리자만 할 수 있는 작업이에요.', 2600); return; }
    openAdmin('scopes');
  }

  function loadWorklogScopes(opts) {
    opts = opts || {};
    var sa = state.worklog.scopeAdmin;
    if (!state.me || !state.me.isAdmin) return;
    if (sa.loading) return;
    sa.loading = true; if (!opts.silent) sa.error = '';
    if (state.overlayMode === 'admin' && state.adminView === 'scopes') renderOverlay();
    api('worklog.scopes.list', {}).then(function (res) {
      sa.loading = false; sa.loaded = true;
      sa.members = (res && res.members) || [];
      sa.options = (res && res.options) || { grand_parishes: [], parishes: [], cells: [] };
      sa.error = '';
      if (state.overlayMode === 'admin' && state.adminView === 'scopes') renderOverlay();
    }).catch(function (e) {
      sa.loading = false;
      if (e && e.code === 'AUTH') { handleAuthError(e); return; }
      sa.error = (e && e.message) || '일지권한 목록을 불러오지 못했어요.';
      if (state.overlayMode === 'admin' && state.adminView === 'scopes') renderOverlay();
    });
  }

  function wlScopeBadgesHtml(m) {
    var sc = m.scope || {};
    var html = '';
    if (m.is_admin) html += '<span class="pill y">관리자 · 전체 열람 기본</span>';
    if (sc.view_all) html += '<span class="wl-scope-badge all">전체 열람</span>';
    if (sc.view_past_history) html += '<span class="wl-scope-badge past">과거이력</span>';
    if ((sc.grand_parishes || []).length) html += '<span class="wl-scope-badge">대교구: ' + esc(sc.grand_parishes.join('·')) + '</span>';
    if ((sc.parishes || []).length) html += '<span class="wl-scope-badge">교구: ' + esc(sc.parishes.join('·')) + '</span>';
    if ((sc.cells || []).length) html += '<span class="wl-scope-badge">속회: ' + esc(sc.cells.join('·')) + '</span>';
    if ((sc.depts || []).length) html += '<span class="wl-scope-badge">부서: ' + esc(sc.depts.join('·')) + '</span>';
    if ((sc.delegated_member_ids || []).length) html += '<span class="wl-scope-badge">위임 성도 ' + sc.delegated_member_ids.length + '명</span>';
    if (!html) html = '<span class="wl-scope-badge none">미설정(본인만)</span>';
    (m.warnings || []).forEach(function (w) {
      html += '<span class="wl-scope-badge warn">⚠ ' + esc(w.value || '') + ' 직군 공통 라벨</span>';
    });
    return html;
  }

  function wlScopeChipsHtml(field, values, curList) {
    if (!values || !values.length) return '';
    var html = '<div class="wl-scope-chips" data-scope-chips="' + esc(field) + '">';
    values.forEach(function (v) {
      html += '<button type="button" class="wl-chip' + (wlJoinHas(curList, v) ? ' on' : '') + '" data-action="wl-scope-chip" data-field="' + esc(field) + '" data-val="' + esc(v) + '">' + esc(v) + '</button>';
    });
    return html + '</div>';
  }

  function wlScopeEditFormHtml(m) {
    var sa = state.worklog.scopeAdmin;
    var sc = m.scope || {};
    var opts = sa.options || {};
    var uid = String(m.user_id);
    var self = state.me && String(state.me.id) === uid;
    var bro = (sc.depts || []).filter(function (d) { return WL_SCOPE_BROAD.indexOf(String(d)) >= 0; });
    var warnLine = bro.length
      ? '<span class="wl-scope-warn-on">⚠ 「' + esc(bro.join('·')) + '」는 직군 공통 라벨이라 그 직군의 일지 전체가 보입니다.</span> 교구별로 나누려면 ‘교역자’ 같은 공통 라벨은 비워 두세요.'
      : '교구별로 나누려면 ‘교역자’ 같은 공통 라벨은 비워 두세요.';
    return '<form class="form wl-scope-form" data-uid="' + esc(uid) + '" autocomplete="off">' +
      '<div class="wl-scope-form-title">' + esc(m.name) + ' 님 열람 범위</div>' +
      '<label class="wl-field"><span class="field-label">대교구 <span class="hint">쉼표로 구분 · 교적의 대교구와 일치</span></span>' +
      '<input class="input" id="wlScopeGrand_' + esc(uid) + '" data-scope-field="grand_parishes" value="' + esc((sc.grand_parishes || []).join(', ')) + '" placeholder="예: 1대교구" spellcheck="false" autocomplete="off"></label>' +
      wlScopeChipsHtml('grand_parishes', opts.grand_parishes, sc.grand_parishes) +
      '<label class="wl-field"><span class="field-label">교구 <span class="hint">쉼표로 구분 · 교적의 교구와 일치</span></span>' +
      '<input class="input" id="wlScopeParish_' + esc(uid) + '" data-scope-field="parishes" value="' + esc((sc.parishes || []).join(', ')) + '" placeholder="예: 은혜, 지혜" spellcheck="false" autocomplete="off"></label>' +
      wlScopeChipsHtml('parishes', opts.parishes, sc.parishes) +
      '<label class="wl-field"><span class="field-label">속회 <span class="hint">쉼표로 구분 · 교적의 속회와 일치</span></span>' +
      '<input class="input" id="wlScopeCell_' + esc(uid) + '" data-scope-field="cells" value="' + esc((sc.cells || []).join(', ')) + '" placeholder="예: 1속, 2속" spellcheck="false" autocomplete="off"></label>' +
      wlScopeChipsHtml('cells', opts.cells, sc.cells) +
      '<label class="wl-field"><span class="field-label">담당 부서 <span class="hint">일지의 부서 칸과 일치</span></span>' +
      '<input class="input wl-scope-depts" id="wlScopeDepts_' + esc(uid) + '" data-scope-field="depts" value="' + esc((sc.depts || []).join(', ')) + '" placeholder="예: 교육부, 청년부" spellcheck="false" autocomplete="off"></label>' +
      '<p class="wl-scope-dept-warn" id="wlScopeDeptWarn_' + esc(uid) + '">' + warnLine + '</p>' +
      '<label class="switch-row wl-scope-switch"><span class="switch-label">전체 교적 열람 <span class="hint">관리자만 부여 · 모든 성도 검색·열람</span></span>' +
      '<span class="switch"><input type="checkbox" id="wlScopeViewAll_' + esc(uid) + '" data-scope-field="view_all"' + (sc.view_all ? ' checked' : '') + ' aria-label="전체 교적 열람"><span class="slider"></span></span></label>' +
      '<label class="switch-row wl-scope-switch"><span class="switch-label">과거(이동 전) 목회이력 열람 <span class="hint">담임목사·행정목사 전용 권장</span></span>' +
      '<span class="switch"><input type="checkbox" id="wlScopeViewPast_' + esc(uid) + '" data-scope-field="view_past_history"' + (sc.view_past_history ? ' checked' : '') + ' aria-label="과거 목회이력 열람"><span class="slider"></span></span></label>' +
      '<p class="form-error wl-scope-error hidden" role="alert" aria-live="polite" hidden></p>' +
      '<div class="wl-scope-actions">' +
      '<button type="submit" class="btn btn-yellow btn-sm wl-scope-save" id="wlScopeSave_' + esc(uid) + '">저장</button>' +
      '<button type="button" class="btn btn-ghost btn-sm" data-action="wl-scope-cancel">취소</button>' +
      (self ? '<button type="button" class="btn btn-ghost btn-sm" data-action="wl-scope-go-profile">내 정보의 담당 부서·교구(표시) 고치기</button>' : '') +
      '</div></form>';
  }

  function renderAdminScopes() {
    var sa = state.worklog.scopeAdmin;
    var html = '<div class="overlay-head"><button type="button" class="icon-btn" data-action="admin-back" aria-label="뒤로">←</button>' +
      '<div class="overlay-title wl-scope-overlay-title">일지 담당 부서·교구 설정<span class="overlay-sub">누가 어떤 일지·성도를 볼지 정합니다 · 관리자 전용</span></div></div>' +
      '<div class="overlay-body"><div class="section" style="padding-bottom:0"><div class="card wl-scope-help"><div class="card-title">열람 범위 안내</div>' +
      '<p class="card-sub">· <b>담당 부서</b>는 일지의 부서 칸, <b>교구</b>는 일지의 교구 칸과 맞을 때 열람이 열립니다.<br>· <b>전체 교적 열람</b>·<b>과거(이동 전) 목회이력</b>은 관리자만 부여할 수 있어요.<br>· 설정이 비어 있으면 그 사람은 <b>자기 일지만</b> 봅니다(미설정 = 본인만).<br>· 변경 내용은 감사로그에 before/after 로 남습니다.<br>· 일지에 보이는 <b>담당 부서·교구 표시</b>는 각자 <b>설정 → 내 정보</b>에서도 바꿀 수 있어요(열람 권한과 별개).</p></div></div>' +
      '<div class="section"><div class="card"><div class="card-title">교역자·직원 ' + sa.members.length + '명' + (sa.loading ? ' <span class="hint">불러오는 중…</span>' : '') + '</div>';
    if (sa.error && !sa.members.length) {
      html += '<p class="card-sub">' + esc(sa.error) + '</p><button type="button" class="btn btn-soft btn-sm" id="wlScopeReloadBtn" data-action="wl-scope-reload">다시 불러오기</button>';
    } else if (!sa.loaded && sa.loading) {
      html += '<p class="card-sub">불러오는 중…</p>';
    } else {
      sa.members.forEach(function (m) {
        var uid = String(m.user_id);
        var self = state.me && String(state.me.id) === uid;
        var disp = (m.display_dept || '') + (m.display_parish ? (m.display_dept ? ' · ' : '') + m.display_parish : '');
        html += '<div class="admin-member wl-scope-member" data-scope-member="' + esc(uid) + '">' + avatarHtml(m.name, uid) +
          '<div class="grow"><div class="admin-member-name">' + esc(m.name) + (m.role ? '<span class="member-role">' + esc(m.role) + '</span>' : '') + ' ' + groupPillHtml(m.group) +
          (self ? ' <span class="pill b">나</span>' : '') + '</div>' +
          '<div class="wl-scope-badges">' + wlScopeBadgesHtml(m) + '</div>' +
          (disp ? '<div class="admin-member-sub wl-scope-display">표시 담당: ' + esc(disp) + '</div>' : '') +
          '<div class="admin-actions"><button type="button" class="btn ' + (sa.editId === uid ? 'btn-ghost' : 'btn-soft') + ' btn-sm" data-action="wl-scope-edit" data-uid="' + esc(uid) + '">' + (sa.editId === uid ? '닫기' : '열람 범위 수정') + '</button></div>' +
          (sa.editId === uid ? wlScopeEditFormHtml(m) : '') +
          '</div></div>';
      });
    }
    html += '</div><p class="card-sub" style="padding:4px 4px 24px">열람 범위는 저장한 즉시 적용됩니다. 「＋ 새 일지」에 보이는 담당 부서·교구 표시는 설정 → 내 정보에서도 바꿀 수 있고, 열람 권한과는 별개입니다.</p></div></div>';
    $('overlay').innerHTML = html;
  }

  function toggleScopeChip(btn) {
    var form = btn.closest ? btn.closest('.wl-scope-form') : null; if (!form) return;
    var field = btn.getAttribute('data-field') || '';
    if (['grand_parishes', 'parishes', 'cells'].indexOf(field) < 0) return;
    var val = btn.getAttribute('data-val') || '';
    var input = form.querySelector('[data-scope-field="' + field + '"]');
    if (!input) return;
    var list = String(input.value || '').split(/[,，\n]/).map(function (x) { return String(x).trim(); }).filter(function (x) { return !!x; });
    var pos = list.indexOf(val);
    if (pos >= 0) list.splice(pos, 1); else list.push(val);
    input.value = list.join(', ');
    if (pos >= 0) btn.classList.remove('on'); else btn.classList.add('on');
  }

  function updateScopeDeptWarn(form) {
    if (!form) return;
    var input = form.querySelector('[data-scope-field="depts"]');
    var el = form.querySelector('.wl-scope-dept-warn');
    if (!input || !el) return;
    var list = String(input.value || '').split(/[,，\n]/).map(function (x) { return String(x).trim(); }).filter(function (x) { return !!x; });
    var hit = list.filter(function (x) { return WL_SCOPE_BROAD.indexOf(x) >= 0; });
    var base = '교구별로 나누려면 ‘교역자’ 같은 공통 라벨은 비워 두세요.';
    if (hit.length) el.innerHTML = '<span class="wl-scope-warn-on">⚠ 「' + esc(hit.join('·')) + '」는 직군 공통 라벨이라 그 직군의 일지 전체가 보입니다.</span> ' + esc(base);
    else el.textContent = base;
  }

  function setScopeError(form, msg) {
    if (!form) return;
    var el = form.querySelector('.wl-scope-error');
    if (!el) return;
    if (msg) { el.textContent = msg; el.hidden = false; el.classList.remove('hidden'); }
    else { el.textContent = ''; el.hidden = true; el.classList.add('hidden'); }
  }

  function saveWorklogScope(uid, form) {
    var sa = state.worklog.scopeAdmin;
    if (!form || sa.busy) return;
    var val = function (field) { var el = form.querySelector('[data-scope-field="' + field + '"]'); return el ? String(el.value || '') : ''; };
    var chk = function (field) { var el = form.querySelector('[data-scope-field="' + field + '"]'); return !!(el && el.checked); };
    var payload = {
      userId: uid,
      grand_parishes: val('grand_parishes'), parishes: val('parishes'), cells: val('cells'), depts: val('depts'),
      view_all: chk('view_all') ? 'Y' : 'N', view_past_history: chk('view_past_history') ? 'Y' : 'N'
    };
    setScopeError(form, '');
    sa.busy = true;
    var btn = form.querySelector('button[type="submit"]');
    if (btn) { btn.disabled = true; btn.textContent = '저장 중…'; }
    api('worklog.scopes.update', payload).then(function (res) {
      sa.busy = false;
      if (res && res.member) {
        for (var i = 0; i < sa.members.length; i++) if (String(sa.members[i].user_id) === String(uid)) { sa.members[i] = res.member; break; }
      }
      sa.editId = '';
      if (res && res.context) state.worklog.context = res.context;
      if (state.overlayMode === 'admin' && state.adminView === 'scopes') renderOverlay();
      var nm = (res && res.member && res.member.name) || '교역자·직원';
      toast(nm + ' 님의 일지 권한을 저장했어요.', 2800);
      if (state.worklog.loaded) loadWorklogList({ silent: true });
    }).catch(function (e) {
      sa.busy = false;
      if (e && e.code === 'AUTH') { handleAuthError(e); return; }
      if (btn) { btn.disabled = false; btn.textContent = '저장'; }
      setScopeError(form, (e && e.message) || '일지권한을 저장하지 못했어요.');
      toast((e && e.message) || '일지권한을 저장하지 못했어요.', 3600);
    });
  }

  function renderWorklogView() {
    var wl = state.worklog;
    if (wl.view === 'form' && wl.form) return renderWorklogForm();
    if (wl.view === 'detail') return renderWorklogDetail();
    if (wl.view === 'memberSearch') return renderWorklogMemberSearch();
    if (wl.view === 'member') return renderWorklogMemberHistory();
    return renderWorklogList();
  }

  /* =====================================================================
   * 9. 이벤트 처리
   * ===================================================================== */
  function handleAction(action, t) {
    switch (action) {
      case 'switch-tab': switchTab(t.getAttribute('data-view')); break;
      case 'send-group-msg': sendGroupMessage(); break;
      case 'open-assign-sheet': openAssignSheet(t.getAttribute('data-id')); break;
      case 'close-assign': closeAssignSheet(); break;
      case 'assign-toggle-target': {
        if (!state.assign) break;
        var atid = t.getAttribute('data-id');
        var apos = state.assign.targetIds.indexOf(atid);
        if (apos >= 0) state.assign.targetIds.splice(apos, 1); else state.assign.targetIds.push(atid);
        recomputeAssignCategory();
        syncAssignFromInputs();
        renderSheet();
        break;
      }
      case 'assign-toggle-group': {
        if (!state.assign) break;
        var agsel = t.getAttribute('data-group');
        var agids = activeMembers().filter(function (m) { return String(m.id) !== String(state.me.id) && memberGroup(m) === agsel; }).map(function (m) { return m.id; });
        var aallOn = agids.length > 0 && agids.every(function (id) { return state.assign.targetIds.indexOf(id) >= 0; });
        if (aallOn) state.assign.targetIds = state.assign.targetIds.filter(function (id) { return agids.indexOf(id) < 0; });
        else agids.forEach(function (id) { if (state.assign.targetIds.indexOf(id) < 0) state.assign.targetIds.push(id); });
        recomputeAssignCategory();
        syncAssignFromInputs();
        renderSheet();
        break;
      }
      case 'assign-set-category':
        if (state.assign) { state.assign.category = t.getAttribute('data-category') || 'common'; state.assign.categoryAuto = false; syncAssignFromInputs(); renderSheet(); }
        break;
      case 'open-assigned-task': openAssignedTask(t.getAttribute('data-id')); break;
      case 'open-origin-group': openGroupAtMessage(t.getAttribute('data-id'), t.getAttribute('data-room') || GROUP_ID); break;
      case 'enter-room': enterRoom(t.getAttribute('data-room-id')); break;
      case 'leave-room': leaveRoom(); break;
      case 'open-nas': openNasPortal(); break;
      case 'copy-nas-smb': copyWithFallback(t.getAttribute('data-text') || nasSmbHintText(), 'NAS 주소를 복사했어요.'); break;
      case 'nas-switch-view': state.nasSheetView = t.getAttribute('data-view') === 'mobile' ? 'mobile' : 'pc'; if (state.sheetOpen && state.sheetKind === 'nas') renderSheet(); break;
      case 'copy-nas-value': copyWithFallback(t.getAttribute('data-text') || '', t.getAttribute('data-msg') || '주소를 복사했어요.'); break;
      case 'open-nas-pc-url': {
        var url = safePcPath(t.getAttribute('data-url') || nasPcPathSafe(), 300);
        if (url && /^https?:\/\//i.test(url)) {
          try { window.open(url, '_blank', 'noopener,noreferrer'); } catch (eOpen) { /* ignore */ }
        }
        break;
      }
      case 'open-nas-mobile-url': {
        // v1.7.6: http(s) 휴대폰 접속 주소를 새 탭으로 열기(ipDISK 웹 등 · ftp:// 는 링크로만)
        var murl = safeMobileFtpUrl(t.getAttribute('data-url') || nasMobileFtpSafe(), 300);
        if (murl && /^https?:\/\//i.test(murl)) {
          try { window.open(murl, '_blank', 'noopener,noreferrer'); } catch (eOpenM) { /* ignore */ }
        }
        break;
      }
      case 'copy-nas-pc-bat': {
        var bpc = nasPcPathSafe();
        if (bpc) copyWithFallback(nasPcBatSnippet(bpc, myNasInfo().userHint || ''), t.getAttribute('data-msg') || 'Windows 연결 명령을 복사했어요.');
        break;
      }
      case 'open-nas-pc-proto': {
        // v1.7.8: <a href="isgnas://open/?path=..."> 의 기본 이동을 그대로 둔다(브라우저가 연결 도우미 실행 · preventDefault 금지).
        if (String(t.getAttribute('data-uri') || '').indexOf('isgnas://open/?path=') !== 0) break;
        toast('탐색기로 여는 중… 처음이면 「1회 연결 도우미」를 먼저 실행해 주세요.', 3200);
        break;
      }
      case 'download-nas-setup': {
        var okSetup = downloadTextFile('SeongsanNAS_Setup.cmd', buildNasSetupCmd(), 'application/octet-stream');
        toast(okSetup ? 'SeongsanNAS_Setup.cmd 를 내려받았어요. 다운로드 폴더에서 실행(더블클릭)해 주세요.' : '다운로드를 시작하지 못했어요.', 4200);
        break;
      }
      case 'download-nas-uninstall': {
        var okUn = downloadTextFile('SeongsanNAS_Uninstall.cmd', buildNasUninstallCmd(), 'application/octet-stream');
        toast(okUn ? '연결 해제 파일(SeongsanNAS_Uninstall.cmd)을 내려받았어요.' : '다운로드를 시작하지 못했어요.', 3600);
        break;
      }
      case 'my-nas-reset-url': resetMyNasUrl(); break;
      case 'admin-nas-edit': { var neId = t.getAttribute('data-member') || ''; state.nasEditId = (state.nasEditId === neId) ? null : neId; if (state.overlayMode === 'admin') renderOverlay(); break; }
      case 'admin-nas-edit-cancel': state.nasEditId = null; if (state.overlayMode === 'admin') renderOverlay(); break;
      case 'toggle-notice': toggleNoticeExpanded(); break;
      case 'open-notice-editor': openNoticeEditor(t.getAttribute('data-id') || ''); break;
      case 'open-notice-history': openNoticeHistory(); break;
      case 'unpin-notice': unpinNotice(t.getAttribute('data-id') || ''); break;
      case 'delete-notice': deleteNotice(t.getAttribute('data-id') || ''); break;
      case 'open-room-create': openRoomCreate(); break;
      case 'close-room-create': closeRoomCreate(); break;
      case 'room-create-mode': {
        if (!state.roomCreate) break;
        if ($('roomName')) state.roomCreate.name = $('roomName').value;
        state.roomCreate.mode = t.getAttribute('data-mode') === 'direct' ? 'direct' : 'group';
        renderSheet();
        break;
      }
      case 'room-toggle-member': {
        var trc = state.sheetKind === 'room-edit' ? state.roomEdit : state.roomCreate;
        if (!trc) break;
        if (state.sheetKind === 'room-create' && $('roomName')) state.roomCreate.name = $('roomName').value;
        if (state.sheetKind === 'room-edit' && $('roomEditName')) state.roomEdit.name = $('roomEditName').value;
        var rmid = String(t.getAttribute('data-id') || '');
        var rpos = trc.memberIds.indexOf(rmid);
        if (rpos >= 0) trc.memberIds.splice(rpos, 1); else trc.memberIds.push(rmid);
        renderSheet();
        break;
      }
      case 'room-preset': {
        if (!state.roomCreate) break;
        if ($('roomName')) state.roomCreate.name = $('roomName').value;
        var pkey = t.getAttribute('data-preset') || '';
        var pids = presetMemberIds(pkey);
        var pallOn = pids.length > 0 && pids.every(function (id) { return state.roomCreate.memberIds.indexOf(id) >= 0; });
        if (pallOn) state.roomCreate.memberIds = state.roomCreate.memberIds.filter(function (id) { return pids.indexOf(id) < 0; });
        else pids.forEach(function (id) { if (state.roomCreate.memberIds.indexOf(id) < 0) state.roomCreate.memberIds.push(id); });
        if (!pallOn && !String(state.roomCreate.name || '').trim()) {
          var plabel = pkey === 'associate' ? '부교역자' : (pkey === 'office' ? '사무직원' : (pkey === 'facility' ? '관리직원' : ''));
          if (plabel) state.roomCreate.name = plabel;
        }
        renderSheet();
        break;
      }
      case 'submit-room-create': submitRoomCreate(); break;
      case 'room-create-direct': createDirectRoom(t.getAttribute('data-id')); break;
      case 'open-room-edit': openRoomEdit(); break;
      case 'submit-room-edit': submitRoomEdit(); break;
      case 'room-archive-toggle': toggleRoomArchive(t.getAttribute('data-archived') === '1'); break;
      case 'cal-prev': { var cc1 = state.calendar; var cy1 = cc1.year, cm1 = cc1.month - 1; if (cm1 < 1) { cm1 = 12; cy1--; } loadCalendar({ year: cy1, month: cm1 }); break; }
      case 'cal-next': { var cc2 = state.calendar; var cy2 = cc2.year, cm2 = cc2.month + 1; if (cm2 > 12) { cm2 = 1; cy2++; } loadCalendar({ year: cy2, month: cm2 }); break; }
      case 'cal-today': loadCalendar({ today: true }); break;
      case 'cal-select-day': state.calendar.selected = t.getAttribute('data-date') || state.calendar.selected; if (state.view === 'calendar') renderMain(); break;
      case 'resend-outgoing': resendOutgoing(t.getAttribute('data-client-id') || '', t.getAttribute('data-ctx') || 'group', t.getAttribute('data-task-id') || ''); break;
      case 'remove-group-file': { var gi = Number(t.getAttribute('data-idx')); state.group.pendingFiles.splice(gi, 1); if (state.view === 'group' && !state.overlayMode && state.activeRoomId) renderGroupFoot(); break; }
      case 'clear-group-files': state.group.pendingFiles = []; if (state.view === 'group' && !state.overlayMode && state.activeRoomId) renderGroupFoot(); break;
      case 'resume-pick-file': state.fileTarget = 'resume'; var rfi = $('fileInput'); if (rfi) { rfi.value = ''; rfi.click(); } break;
      case 'set-filter': state.filter = t.getAttribute('data-filter'); renderMain(); break;
      case 'set-group-filter': state.groupFilter = t.getAttribute('data-group') || 'all'; renderMain(); break;
      case 'set-compose-category':
        if (state.compose) { state.compose.category = t.getAttribute('data-category') || 'common'; state.compose.categoryAuto = false; syncComposeStateFromInputs(); renderCompose(); }
        break;
      case 'toggle-group-targets': {
        if (!state.compose) break;
        var gsel = t.getAttribute('data-group');
        var gids = activeMembers().filter(function (m) { return String(m.id) !== String(state.me.id) && memberGroup(m) === gsel; }).map(function (m) { return m.id; });
        var allOn = gids.length > 0 && gids.every(function (id) { return state.compose.targetIds.indexOf(id) >= 0; });
        if (allOn) state.compose.targetIds = state.compose.targetIds.filter(function (id) { return gids.indexOf(id) < 0; });
        else gids.forEach(function (id) { if (state.compose.targetIds.indexOf(id) < 0) state.compose.targetIds.push(id); });
        recomputeComposeCategory();
        syncComposeStateFromInputs(); renderCompose();
        break;
      }
      case 'clear-target-filter': state.targetFilter = ''; renderMain(); break;
      case 'toggle-archived': state.showArchived = !state.showArchived; renderMain(); break;
      case 'open-task': openTask(t.getAttribute('data-id'), { fromMember: t.getAttribute('data-from-member') === '1' }); break;
      case 'open-member': state.memberDetailId = t.getAttribute('data-id'); state.overlayMode = 'member'; renderOverlay(); break;
      case 'open-notif-task': {
        var tid = t.getAttribute('data-task');
        var nkind = t.getAttribute('data-kind') || '';
        markNotifsRead();
        if (nkind === 'group') { enterRoom(tid || GROUP_ID); }
        else if (tid) openTask(tid);
        break;
      }
      case 'mark-all-read': markNotifsRead(); renderMain(); break;
      case 'close-overlay': closeOverlay(); break;
      case 'open-compose': openCompose(); break;
      case 'open-status-sheet': openSheet('targets'); break;
      case 'open-task-menu': openSheet('menu'); break;
      case 'close-sheet': closeSheet(); break;
      case 'set-status': changeStatus(t.getAttribute('data-status'), t.getAttribute('data-member') || ''); break;
      case 'nudge': nudge(t.getAttribute('data-member') || ''); break;
      case 'nudge-all': nudge(''); break;
      case 'archive-task': archiveTask(t.getAttribute('data-archived') === '1'); break;
      case 'delete-task': deleteTask(); break;
      case 'send-msg': sendMessage(); break;
      case 'pick-file': state.fileTarget = t.getAttribute('data-target') || 'msg'; var fi = $('fileInput'); if (fi) { fi.value = ''; fi.click(); } break;
      case 'remove-pending-file': { var i = Number(t.getAttribute('data-idx')); state.pendingFiles.splice(i, 1); syncComposeStateFromInputs(); renderCompose(); break; }
      case 'remove-msg-file': { var j = Number(t.getAttribute('data-idx')); state.msgPendingFiles.splice(j, 1); renderRoomFoot(); break; }
      case 'clear-pending-files': state.pendingFiles = []; if (state.overlayMode === 'compose') renderCompose(); break;
      case 'clear-msg-files': state.msgPendingFiles = []; renderRoomFoot(); break;
      case 'retry-upload': retryUpload(); break;
      case 'toggle-target': {
        if (!state.compose) break;
        var id = t.getAttribute('data-id');
        var pos = state.compose.targetIds.indexOf(id);
        if (pos >= 0) state.compose.targetIds.splice(pos, 1); else state.compose.targetIds.push(id);
        recomputeComposeCategory();
        syncComposeStateFromInputs(); renderCompose();
        break;
      }
      case 'download-att': downloadAttachment(t.getAttribute('data-id'), t.getAttribute('data-name')); break;
      case 'close-lightbox': closeLightbox(); break;
      case 'lightbox-prev': stepLightbox(-1); break;
      case 'lightbox-next': stepLightbox(1); break;
      case 'open-photo': openPhotoLightbox(t.getAttribute('data-att-id'), t.getAttribute('data-msg-id'), t.getAttribute('data-photo-index')); break;
      case 'enable-push': enablePush(); break;
      case 'disable-push': disablePush(); break;
      case 'test-push': testPush(); break;
      case 'install-app': doInstall(); break;
      case 'admin-open': openAdmin(t.getAttribute('data-admin')); break;
      case 'admin-back': state.adminView = null; state.memberEditId = null; state.nasEditId = null; state.worklog.scopeAdmin.editId = ''; state.worklog.scopeAdmin.busy = false; state.overlayMode = null; renderOverlay(); renderChrome(); renderMain(); break;
      case 'refresh-now': refreshNow(); break;
      case 'copy-invite': {
        var m = memberById(t.getAttribute('data-member'));
        if (!m || !m.token) { toast('초대 링크를 찾을 수 없습니다. 「링크 재발급」을 눌러 새로 만들어 주세요.'); break; }
        copyWithFallback(inviteUrl(m.token), m.name + ' 님의 초대 링크를 복사했어요. 카톡으로 보내 주세요.');
        break;
      }
      case 'copy-token': {
        var mt = memberById(t.getAttribute('data-member'));
        if (!mt || !mt.token) { toast('초대 코드를 찾을 수 없습니다. 「링크 재발급」을 눌러 새로 만들어 주세요.'); break; }
        copyWithFallback(mt.token, mt.name + ' 님의 초대 코드를 복사했어요. 앱 주소에서 코드를 입력하면 바로 로그인됩니다.');
        break;
      }
      case 'copy-invite-text': {
        var m2 = memberById(t.getAttribute('data-member'));
        if (!m2 || !m2.token) { toast('초대 문구를 만들 수 없습니다. 「링크 재발급」을 눌러 새로 만들어 주세요.'); break; }
        copyWithFallback(inviteMessage(m2), '카톡용 초대 문구를 복사했어요. 붙여넣어 보내 주세요.');
        break;
      }
      case 'share-invite': {
        var ms = memberById(t.getAttribute('data-member'));
        if (!ms || !ms.token) break;
        shareInvite(ms);
        break;
      }
      case 'show-invite': {
        var mv = memberById(t.getAttribute('data-member'));
        if (!mv || !mv.token) { toast('초대 정보를 찾을 수 없습니다. 「링크 재발급」을 눌러 새로 만들어 주세요.'); break; }
        openManualCopy(mv.name + ' 님 초대 링크와 코드입니다. 링크를 누르면 ' + mv.name + ' 님 계정으로 로그인됩니다.\n상자를 길게 누르거나(PC는 Ctrl+C) 직접 복사해 주세요.', inviteMessage(mv));
        break;
      }
      case 'close-copy-modal': closeManualCopy(); break;
      case 'member-reissue': reissueMember(t.getAttribute('data-member')); break;
      case 'member-toggle': toggleMemberActive(t.getAttribute('data-member')); break;
      case 'member-edit': state.memberEditId = t.getAttribute('data-member'); if (state.overlayMode === 'admin') renderOverlay(); break;
      case 'member-edit-cancel': state.memberEditId = null; if (state.overlayMode === 'admin') renderOverlay(); break;
      case 'member-delete': deleteMember(t.getAttribute('data-member')); break;
      case 'logout': if (window.confirm('로그아웃할까요? 다시 들어오려면 초대 링크가 필요합니다.')) logout(); break;
      case 'boot-retry': if (state.token) { showBoot('저장된 로그인으로 연결하는 중…'); attemptLogin(state.token, 'boot'); } break;
      case 'boot-switch-account':
        if (window.confirm('저장된 로그인을 지우고 다른 초대 코드를 입력할까요?')) {
          clearTokenEverywhere(); state.token = ''; state.me = null; state.loggedIn = false; showLogin('');
        }
        break;
      case 'retry-conn': retryConnection(); break;
      case 'preview-sound': previewSound(); break;
      case 'test-vibrate': testVibrate(); break;
      /* v1.8.0 업무일지·교적 */
      case 'wl-new': openWorklogForm(null); break;
      case 'wl-back-list': wlGoList(); break;
      case 'wl-open': openWorklogDetail(t.getAttribute('data-id') || ''); break;
      case 'wl-add-item': if (state.worklog.form && !state.worklog.busy) { state.worklog.form.items.push(freshWorklogItem()); wlRerender(); } break;
      case 'wl-remove-item': wlRemoveItem(Number(t.getAttribute('data-index') || 0)); break;
      case 'wl-search-member': runItemMemberSearch(Number(t.getAttribute('data-index') || 0)); break;
      case 'wl-pick-member': pickItemMember(Number(t.getAttribute('data-index') || 0), t.getAttribute('data-mid') || ''); break;
      case 'wl-unpick-member': unpickItemMember(Number(t.getAttribute('data-index') || 0), t.getAttribute('data-mid') || ''); break;
      case 'wl-save-draft': saveWorklogDraft(); break;
      case 'wl-submit': submitWorklogForm(); break;
      case 'wl-edit': startWorklogEdit(); break;
      case 'wl-cancel-open': if (state.worklog.detail && state.worklog.detail.status !== 'DELETED') { state.worklog.cancelUi = { reason: '', key: '' }; wlRerender(); } break;
      case 'wl-cancel-close': state.worklog.cancelUi = null; wlRerender(); break;
      case 'wl-cancel-confirm': deleteWorklog(); break;
      case 'wl-show-detail': loadPastoralDetail(t.getAttribute('data-hid') || ''); break;
      case 'wl-member-search-open': openWorklogMemberSearch(); break;
      case 'wl-member-search-run': runWorklogMemberLookup(); break;
      case 'wl-member-history-open': openMemberHistory(t.getAttribute('data-mid') || '', state.worklog.view === 'detail' ? 'detail' : 'list'); break;
      case 'wl-member-back': {
        var wmv = state.worklog;
        if (wmv.member && wmv.member.prevView === 'detail' && wmv.detail) wmv.view = 'detail'; else wmv.view = 'list';
        wmv.member = null; wmv.memberSeq++; wmv.detailUi = {};
        wlRerender(); scrollMainTop();
        break;
      }
      case 'wl-reassign-open': openReassign(t.getAttribute('data-item-id') || '', t.getAttribute('data-mid') || '', t.getAttribute('data-link-id') || ''); break;
      case 'wl-reassign-cancel': state.worklog.reassign = null; wlRerender(); break;
      case 'wl-reassign-search': runReassignSearch(); break;
      case 'wl-reassign-pick': pickReassign(t.getAttribute('data-mid') || ''); break;
      case 'wl-reassign-repick': if (state.worklog.reassign) { state.worklog.reassign.toMemberId = ''; state.worklog.reassign.toName = ''; state.worklog.reassign.results = null; wlRerender(); } break;
      case 'wl-reassign-confirm': doReassign(); break;
      /* v1.8.1 내 담당 부서·교구(표시) · 관리자 일지권한 설정 */
      case 'my-assignment-retry': { var pr0 = state.worklog.profile; pr0.error = ''; loadMyAssignment({ force: true }); break; }
      case 'wl-scopes-open': openWorklogScopesAdmin(); break;
      case 'wl-scope-reload': loadWorklogScopes(); break;
      case 'wl-scope-edit': {
        var sa0 = state.worklog.scopeAdmin;
        var u0 = t.getAttribute('data-uid') || '';
        if (sa0.busy) break;
        sa0.editId = (sa0.editId === u0) ? '' : u0;
        if (state.overlayMode === 'admin' && state.adminView === 'scopes') renderOverlay();
        break;
      }
      case 'wl-scope-cancel': if (!state.worklog.scopeAdmin.busy) { state.worklog.scopeAdmin.editId = ''; if (state.overlayMode === 'admin' && state.adminView === 'scopes') renderOverlay(); } break;
      case 'wl-scope-chip': toggleScopeChip(t); break;
      case 'wl-scope-go-profile': {
        if (state.worklog.scopeAdmin.busy) break;
        state.overlayMode = null; state.adminView = null; state.worklog.scopeAdmin.editId = '';
        renderOverlay();
        switchTab('settings');
        setTimeout(function () {
          var card = $('myAssignmentCard');
          if (card && card.scrollIntoView) { try { card.scrollIntoView({ block: 'center' }); } catch (eSc) { /* ignore */ } }
          var inp = $('myDeptInput');
          if (inp) { try { inp.focus(); } catch (eF) { /* ignore */ } }
        }, 80);
        break;
      }
      default: break;
    }
  }

  function doInstall() {
    if (!state.installPrompt) { toast('브라우저 메뉴의 「홈 화면에 추가」를 이용해 주세요.'); return; }
    state.installPrompt.prompt();
    state.installPrompt.userChoice.catch(function () { /* ignore */ }).then(function () { state.installPrompt = null; renderMain(); });
  }

  /* ---------- 관리자 동작 ---------- */
  function adminRefresh() {
    return syncNow({ silent: true, badge: false, noRender: true }).then(function () {
      renderChrome();
      if (state.overlayMode === 'admin') renderOverlay();
      if (state.view !== 'settings') renderMain();
    });
  }

  function addMember() {
    var name = ($('newName') ? $('newName').value : '').trim();
    var role = ($('newRole') ? $('newRole').value : '').trim();
    var group = $('newGroup') ? $('newGroup').value : 'pastor';
    var isAdmin = !!($('newIsAdmin') && $('newIsAdmin').checked);
    if (!name) { toast('이름을 입력하세요.'); return; }
    api('member.add', { name: name, role: role, group: group, isAdmin: isAdmin }).then(function (res) {
      var link = inviteUrl(res.member.token);
      copyWithFallback(link, res.member.name + ' 님을 추가했어요. 초대 링크를 복사해 두었습니다. 카톡으로 보내 주세요.').then(function (ok) {
        if (ok) toast(res.member.name + ' 님을 추가했어요. 초대 링크를 복사해 두었습니다. 카톡으로 보내 주세요.', 4200);
      });
      state.members.push(res.member);
      adminRefresh();
    }).catch(function (e) { toast(e.message); });
  }

  function reissueMember(memberId) {
    var m = memberById(memberId); if (!m) return;
    if (!window.confirm('「' + m.name + '」 님의 초대 링크를 새로 발급할까요?\n이전 링크는 바로 사용할 수 없게 됩니다.')) return;
    api('member.reissue', { memberId: memberId }).then(function (res) {
      m.token = res.member.token;
      copyWithFallback(inviteUrl(m.token), '새 초대 링크를 복사했어요. 이전 링크는 더 이상 쓸 수 없습니다.');
      adminRefresh();
    }).catch(function (e) { toast(e.message); });
  }

  /* 휴대폰·OS 공유 시트로 카톡·문자 등에 바로 보내기 (지원 안 하면 문구 복사로 대체) */
  function shareInvite(m) {
    if (typeof navigator === 'undefined' || typeof navigator.share !== 'function') {
      copyWithFallback(inviteMessage(m), '이 브라우저는 공유 시트가 없어 카톡용 문구를 복사했어요.');
      return;
    }
    try {
      navigator.share({ title: '인천성산교회 업무지시 · ' + m.name + ' 님 초대', text: inviteMessage(m), url: inviteUrl(m.token) }).catch(function (e) {
        if (e && e.name === 'AbortError') return;   // 사용자가 공유 시트를 닫음
        copyWithFallback(inviteUrl(m.token), '공유가 안 돼 초대 링크를 복사했어요.');
      });
    } catch (e) {
      copyWithFallback(inviteUrl(m.token), '공유가 안 돼 초대 링크를 복사했어요.');
    }
  }

  function toggleMemberActive(memberId) {
    var m = memberById(memberId); if (!m) return;
    var next = !m.active;
    if (!next && !window.confirm('「' + m.name + '」 님의 초대 링크를 비활성화할까요?\n앱에 들어올 수 없게 됩니다. (업무 기록은 남아 있습니다.)')) return;
    api('member.update', { memberId: memberId, active: next }).then(function (res) {
      m.active = res.member.active;
      toast(next ? m.name + ' 님이 다시 사용할 수 있습니다.' : m.name + ' 님의 접근을 막았습니다.');
      adminRefresh();
    }).catch(function (e) { toast(e.message); });
  }

  function saveMemberEdit(memberId) {
    var m = memberById(memberId); if (!m) return;
    var name = ($('editName') ? $('editName').value : '').trim();
    var role = ($('editRole') ? $('editRole').value : '').trim();
    var group = $('editGroup') ? $('editGroup').value : memberGroup(m);
    var flexHours = $('editFlexHours') ? $('editFlexHours').value : (m.flexHoursRaw || '');
    if (!name) { toast('이름을 입력하세요.'); return; }
    api('member.update', { memberId: memberId, name: name, role: role, group: group, flexHours: flexHours }).then(function (res) {
      m.name = res.member.name; m.role = res.member.role; m.group = res.member.group; m.groupLabel = res.member.groupLabel;
      m.flexHours = res.member.flexHours; m.flexHoursRaw = res.member.flexHoursRaw;
      state.memberEditId = null;
      toast('저장했어요.');
      adminRefresh();
    }).catch(function (e) { toast(e.message); });
  }

  function deleteMember(memberId) {
    var m = memberById(memberId); if (!m) return;
    if (!window.confirm('「' + m.name + '」 님을 완전히 삭제할까요?\n이 작업은 되돌릴 수 없습니다. (지시했던 업무는 남고, 대상자에서 빠집니다.)')) return;
    api('member.delete', { memberId: memberId }).then(function () {
      state.members = state.members.filter(function (x) { return String(x.id) !== String(memberId); });
      toast('삭제했어요.');
      adminRefresh();
    }).catch(function (e) { toast(e.message); });
  }

  function saveWorship() {
    try {
      var wins = parseWorshipText($('worshipText') ? $('worshipText').value : '');
      api('settings.update', { worshipWindows: wins }).then(function (res) {
        state.settings = res.settings;
        toast(wins.length ? ('예배 시간 ' + wins.length + '개 구간을 저장했어요.') : '예배 시간 억제 구간을 비웠습니다.');
        renderOverlay();
      }).catch(function (e) { toast(e.message); });
    } catch (e) { toast(e.message); }
  }

  function saveSystem() {
    var fname = ($('driveFolderName') ? $('driveFolderName').value : '').trim();
    if (!fname) { toast('폴더 이름을 입력하세요.'); return; }
    var payload = { driveFolderName: fname };
    if ($('facilityFlexHours')) payload.facilityFlexHours = $('facilityFlexHours').checked ? 'Y' : 'N';
    if ($('groupNotify')) payload.groupNotify = $('groupNotify').checked ? 'Y' : 'N';
    if ($('adminHelperUrl')) payload.adminHelperUrl = $('adminHelperUrl').value;
    if ($('calendarId')) payload.calendarId = $('calendarId').value;
    if ($('nasPortalUrl')) {
      var nurl = ($('nasPortalUrl').value || '').trim();
      if (nurl && !/^https?:\/\/[^\s]+$/i.test(nurl)) { var sysUrl = 'NAS 주소는 http:// 또는 https:// 로 시작하는 웹 주소만 쓸 수 있습니다.'; setNasFormError('systemFormError', sysUrl); toast(sysUrl); return; }
      payload.nasPortalUrl = nurl;
    }
    if ($('nasSmbHint')) payload.nasSmbHint = $('nasSmbHint').value;
    if ($('nasDefaultPcPath')) {
      var dpcVal = ($('nasDefaultPcPath').value || '').trim();
      if (dpcVal && !safePcPath(dpcVal, 300)) { var sysPc = 'PC 내부 접속망 주소는 \\\\서버 · \\\\서버\\공유폴더 · smb:// · http:// · https:// 형식만 쓸 수 있습니다. (계정·비밀번호 포함 주소 불가)'; setNasFormError('systemFormError', sysPc); toast(sysPc); return; }
      payload.nasDefaultPcPath = dpcVal;
    }
    if ($('nasDefaultMobileFtpUrl')) {
      var dmfVal = ($('nasDefaultMobileFtpUrl').value || '').trim();
      if (dmfVal && !safeMobileFtpUrl(dmfVal, 300)) { var sysMob = '휴대폰 접속 주소는 http:// · https:// · ftp:// · ftps:// · sftp:// 또는 서버주소[:포트][/경로] 형식만 쓸 수 있습니다. (계정·비밀번호 포함 주소 불가)'; setNasFormError('systemFormError', sysMob); toast(sysMob); return; }
      payload.nasDefaultMobileFtpUrl = dmfVal;
    }
    setNasFormError('systemFormError', '');
    api('settings.update', payload).then(function (res) {
      state.settings = res.settings;
      toast('설정을 저장했어요.');
      renderOverlay();
      syncNow({ silent: true, badge: false, noRender: true }).then(function () { renderChrome(); });
    }).catch(function (e) { toast(e.message); });
  }

  /* ---------- 전역 이벤트 ---------- */
  function bindEvents() {
    document.addEventListener('click', function (ev) {
      // 수동 복사 창 바깥을 누르면 닫기
      if (ev.target && ev.target.id === 'copyModal') { closeManualCopy(); return; }
      // 사진 클릭 → 라이트박스 (v1.7.3: 사진 칸 버튼이면 메시지·순번까지 넘긴다)
      var photoBtn = ev.target && ev.target.closest ? ev.target.closest('[data-action="open-photo"]') : null;
      if (photoBtn) {
        ev.preventDefault();
        openPhotoLightbox(photoBtn.getAttribute('data-att-id'), photoBtn.getAttribute('data-msg-id'), photoBtn.getAttribute('data-photo-index'));
        return;
      }
      var img = ev.target && ev.target.closest ? ev.target.closest('img.att-img') : null;
      if (img) {
        ev.preventDefault();
        openLightbox(img.getAttribute('data-att-id'), img.getAttribute('data-att-name'));
        return;
      }
      var t = ev.target && ev.target.closest ? ev.target.closest('[data-action]') : null;
      if (!t) return;
      handleAction(t.getAttribute('data-action'), t);
    });

    var copySel = $('copyModalSelect');
    if (copySel) copySel.addEventListener('click', function () {
      var ta = $('copyModalText'); if (!ta) return;
      try { ta.focus(); ta.select(); ta.setSelectionRange(0, ta.value.length); } catch (e) { /* ignore */ }
    });
    var copyRetry = $('copyModalRetry');
    if (copyRetry) copyRetry.addEventListener('click', function () {
      var ta = $('copyModalText'); if (!ta) return;
      copyText(ta.value).then(function (ok) {
        if (ok) { closeManualCopy(); toast('복사했어요.', 2400); }
        else toast('자동 복사가 막혔어요. 상자를 길게 눌러 전체 선택한 뒤 복사해 주세요.', 3600);
      });
    });

    document.addEventListener('submit', function (ev) {
      var form = ev.target;
      if (!form) return;
      if (form.classList && form.classList.contains('admin-nas-form')) { ev.preventDefault(); saveAdminMemberNas(form.getAttribute('data-member'), form); return; }
      if (form.classList && form.classList.contains('wl-scope-form')) { ev.preventDefault(); saveWorklogScope(form.getAttribute('data-uid'), form); return; }
      if (!form.id) return;
      if (form.id === 'myAssignmentForm') { ev.preventDefault(); saveMyAssignment(); return; }
      if (form.id === 'loginForm') {
        ev.preventDefault();
        var tok = ($('loginToken') ? $('loginToken').value : '').trim();
        if (!tok) { showLoginMessage('초대 코드를 입력하세요.'); return; }
        $('loginBtn').disabled = true; $('loginBtn').textContent = '연결 중…';
        var url = ($('loginApiUrl') ? $('loginApiUrl').value : '').trim();
        if (url) localStorage.setItem(LS_API, url);
        attemptLogin(tok, 'manual');
        return;
      }
      if (form.id === 'composeForm') { ev.preventDefault(); submitCompose(); return; }
      if (form.id === 'assignForm') { ev.preventDefault(); submitAssign(); return; }
      if (form.id === 'meForm') { ev.preventDefault(); saveMe(); return; }
      if (form.id === 'myNasForm') { ev.preventDefault(); saveMyNas(); return; }
      if (form.id === 'notifyForm') { ev.preventDefault(); saveNotify(); return; }
      if (form.id === 'adminAddForm') { ev.preventDefault(); addMember(); return; }
      if (form.id === 'memberEditForm') { ev.preventDefault(); saveMemberEdit(form.getAttribute('data-member')); return; }
      if (form.id === 'worshipForm') { ev.preventDefault(); saveWorship(); return; }
      if (form.id === 'systemForm') { ev.preventDefault(); saveSystem(); return; }
      if (form.id === 'noticeForm') { ev.preventDefault(); submitNoticeEditor(); return; }
    });

    document.addEventListener('input', function (ev) {
      var t = ev.target;
      if (!t || !t.id) return;
      if (t.id === 'msgInput') { state.msgDraft = t.value; autoGrow(t); }
      else if (t.id === 'groupInput') { state.group.draft = t.value; autoGrow(t); }
      else if (t.id === 'roomName') { if (state.roomCreate) state.roomCreate.name = t.value; }
      else if (t.id === 'roomEditName') { if (state.roomEdit) state.roomEdit.name = t.value; }
      else if (t.id === 'noticeTitle') { if (state.noticeUi && state.noticeUi.editor) state.noticeUi.editor.title = t.value; }
      else if (t.id === 'noticeEditBody') { if (state.noticeUi && state.noticeUi.editor) state.noticeUi.editor.body = t.value; }
      else if (t.id === 'assignTitle' || t.id === 'assignContent' || t.id === 'assignDue') {
        if (state.assign) {
          if (t.id === 'assignTitle') state.assign.title = t.value;
          if (t.id === 'assignContent') state.assign.content = t.value;
          if (t.id === 'assignDue') state.assign.dueDate = t.value;
        }
      }
      else if (t.id === 'composeTitle' || t.id === 'composeBody' || t.id === 'composeDue') {
        if (state.compose) {
          if (t.id === 'composeTitle') state.compose.title = t.value;
          if (t.id === 'composeBody') state.compose.body = t.value;
          if (t.id === 'composeDue') state.compose.dueDate = t.value;
        }
      }
      else if (t.getAttribute && t.getAttribute('data-scope-field') === 'depts') { updateScopeDeptWarn(t.closest ? t.closest('.wl-scope-form') : null); }
      else if (t.getAttribute && t.getAttribute('data-wl-field')) { onWorklogFieldChange(t); }
    });

    document.addEventListener('keydown', function (ev) {
      var lbEl = $('lightbox');
      if (state.lightbox && lbEl && !lbEl.classList.contains('hidden')) {
        if (ev.key === 'Escape') { closeLightbox(); return; }
        if (ev.key === 'ArrowRight') { stepLightbox(1); return; }
        if (ev.key === 'ArrowLeft') { stepLightbox(-1); return; }
      }
      var t = ev.target;
      if (t && t.id === 'msgInput' && ev.key === 'Enter' && !ev.shiftKey && !ev.isComposing) {
        ev.preventDefault();
        sendMessage();
      } else if (t && t.id === 'groupInput' && ev.key === 'Enter' && !ev.shiftKey && !ev.isComposing) {
        ev.preventDefault();
        sendGroupMessage();
      }
    });

    document.addEventListener('change', function (ev) {
      /* v1.8.0 업무일지: select·checkbox·date 변경도 상태에 반영(재렌더 없이 값만) */
      if (ev.target && ev.target.getAttribute && ev.target.getAttribute('data-wl-field')) { onWorklogFieldChange(ev.target); return; }
      if (ev.target && ev.target.id === 'noticeNotifyPush' && state.noticeUi && state.noticeUi.editor) state.noticeUi.editor.notifyPush = !!ev.target.checked;
      if (ev.target && ev.target.classList && ev.target.classList.contains('admin-nas-enabled')) {
        toggleAdminMemberNas(ev.target.getAttribute('data-member'), !!ev.target.checked);
      }
      /* v1.7.2: 알림 소리·진동 설정 — 바꾸는 즉시 저장(localStorage + IndexedDB 미러) + 소리/진동 미리 체험 */
      if (ev.target && ev.target.id === 'soundEnabled') { saveNotifyPrefs({ soundEnabled: !!ev.target.checked }); if (ev.target.checked) unlockAudio(); }
      else if (ev.target && ev.target.id === 'soundStyle') { saveNotifyPrefs({ soundStyle: ev.target.value }); unlockAudio(); playChime(ev.target.value); }
      else if (ev.target && ev.target.id === 'vibrateEnabled') { saveNotifyPrefs({ vibrateEnabled: !!ev.target.checked }); if (ev.target.checked) vibrateDevice(vibratePatternFor()); }
      else if (ev.target && ev.target.id === 'vibrateStyle') { saveNotifyPrefs({ vibrateStyle: ev.target.value }); vibrateDevice(vibratePatternFor()); }
      /* v1.7.3: 「원본 화질로 올리기」 토글 — 바꾸는 즉시 저장(localStorage)하고 이 화면의 사진 칩·안내를 다시 그린다 */
      if (ev.target && ev.target.classList && ev.target.classList.contains('photo-orig-toggle')) {
        state.uploadOriginalQuality = !!ev.target.checked;
        try { localStorage.setItem(LS_PHOTO_ORIG, state.uploadOriginalQuality ? '1' : '0'); } catch (eP) { /* ignore */ }
        if (state.overlayMode === 'compose') renderCompose();
        else if (state.overlayMode === 'task') renderRoomFoot();
        else if (state.view === 'group' && state.activeRoomId) renderGroupFoot();
        toast(state.uploadOriginalQuality ? '사진을 휴대폰 원본 화질 그대로 올려요.' : '사진을 고화질(최대 1600px)로 자동 최적화해 빠르게 올려요.', 2600);
        return;
      }
      if (ev.target && ev.target.id === 'fileInput') {
        if (state.fileTarget === 'resume') handleResumeFiles(ev.target.files);
        else addFiles(ev.target.files);
        ev.target.value = '';
      }
    });

    /* v1.7.2: 첫 사용자 제스처 때 Web Audio 잠금 해제(브라우저 자동재생 정책) — 이후 백그라운드 알림 소리가 바로 울린다 */
    try {
      ['pointerdown', 'touchstart', 'keydown'].forEach(function (evtName) {
        window.addEventListener(evtName, function () { unlockAudio(); }, { once: true, passive: true });
      });
    } catch (eGesture) { /* ignore */ }

    bindFileDrop();

    var saveApiBtn = $('saveApiBtn');
    if (saveApiBtn) saveApiBtn.addEventListener('click', function () {
      var url = ($('loginApiUrl') ? $('loginApiUrl').value : '').trim();
      if (url) { localStorage.setItem(LS_API, url); toast('서버 주소를 저장했어요.'); }
      else { localStorage.removeItem(LS_API); toast('기본 서버 주소로 되돌렸어요.'); }
    });

    var lbSave = $('lightboxSave');
    if (lbSave) lbSave.addEventListener('click', function (ev) { ev.stopPropagation(); saveLightboxPhoto(); });
    var lbOpen = $('lightboxOpen');
    if (lbOpen) lbOpen.addEventListener('click', function (ev) { ev.stopPropagation(); openLightboxOriginal(); });
    // 좌우로 쓸어 넘기기(모바일) · 사진 바깥 어두운 곳을 누르면 닫기
    var lbStage = document.querySelector('#lightbox .lb-stage');
    if (lbStage) {
      lbStage.addEventListener('click', function (ev) { if (ev.target === lbStage) closeLightbox(); });
      var lbSx = 0, lbSy = 0;
      lbStage.addEventListener('touchstart', function (ev) {
        var t0 = ev.touches && ev.touches[0]; if (!t0) return;
        lbSx = t0.clientX; lbSy = t0.clientY;
      }, { passive: true });
      lbStage.addEventListener('touchend', function (ev) {
        var t0 = ev.changedTouches && ev.changedTouches[0]; if (!t0) return;
        var dx = t0.clientX - lbSx, dy = t0.clientY - lbSy;
        if (Math.abs(dx) > 45 && Math.abs(dx) > Math.abs(dy) * 1.5) stepLightbox(dx < 0 ? 1 : -1);
      }, { passive: true });
    }

    document.addEventListener('visibilitychange', function () {
      if (!document.hidden) {
        if (state.loggedIn) {
          if (state.overlayMode === 'task' && state.openTaskId) pollTaskDetail();
          else if (state.view === 'group' && !state.overlayMode) { if (state.activeRoomId && state.group.loaded) pollGroup(); else if (!state.activeRoomId) pollRooms(); }
          else syncNow({ silent: true, badge: false });
        }
        if (state.swReg) checkSWUpdate(state.swReg);
      }
      if (state.loggedIn) reschedulePoll();
    });
    // 창이 다시 활성화되거나(포커스) 인터넷이 돌아오면 바로 동기화한다(2초 내 중복은 건너뛴다)
    window.addEventListener('focus', function () {
      reschedulePoll();
      if (state.loggedIn && !document.hidden && Date.now() - (state.lastSyncAt || 0) > 2000) {
        if (state.overlayMode === 'task' && state.openTaskId) pollTaskDetail();
        else if (state.view === 'group' && !state.overlayMode) { if (state.activeRoomId && state.group.loaded) pollGroup(); else if (!state.activeRoomId) pollRooms(); }
        else syncNow({ silent: true, badge: false });
      }
    });
    window.addEventListener('blur', function () { reschedulePoll(); });
    window.addEventListener('online', function () {
      if (state.loggedIn) {
        state.dataVersion = '';
        syncNow({ silent: true, badge: false });
        // 오프라인으로 멈춘 업로드 큐 재개
        if (state.uploadQueue && state.uploadQueue.some(function (j) { return j.status === 'queued'; })) runNextUploadJob();
        syncPendingUploads();
      }
      reschedulePoll();
    });

    window.addEventListener('hashchange', function () {
      var parsed = parseLocation();
      if (parsed.api) localStorage.setItem(LS_API, parsed.api);
      if (parsed.token) {
        try { history.replaceState(null, '', location.pathname + location.search); } catch (e) { /* ignore */ }
        acceptInviteToken(parsed.token);   // 다른 계정으로 로그인 중이면 전환할지 먼저 묻는다
      } else if (parsed.task) {
        try { history.replaceState(null, '', location.pathname); } catch (e) { /* ignore */ }
        if (state.loggedIn) openTask(parsed.task);
      } else if (parsed.group || parsed.roomId) {
        try { history.replaceState(null, '', location.pathname); } catch (e) { /* ignore */ }
        if (state.loggedIn) enterRoom(parsed.roomId || GROUP_ID);
      }
    });

    window.addEventListener('beforeinstallprompt', function (ev) {
      ev.preventDefault();
      state.installPrompt = ev;
      if (state.view === 'settings') renderMain();
    });
    window.addEventListener('appinstalled', function () { state.installPrompt = null; toast('홈 화면에 추가되었습니다.'); });

    // 업로드 중에 탭을 닫거나 페이지를 떠나지 않게 경고한다
    window.addEventListener('beforeunload', function (ev) {
      if (hasActiveUploads()) {
        ev.preventDefault();
        ev.returnValue = '';
        return '';
      }
    });

    if ('serviceWorker' in navigator) {
      navigator.serviceWorker.addEventListener('message', function (ev) {
        if (ev.data && ev.data.type === 'openTask' && state.loggedIn) {
          if (ev.data.taskId) openTask(ev.data.taskId);
        } else if (ev.data && ev.data.type === 'openGroup' && state.loggedIn) {
          enterRoom(ev.data.roomId || GROUP_ID);
        }
      });
    }
  }

  function showLoginMessage(msg) {
    var err = $('loginError');
    err.textContent = msg; err.classList.remove('hidden');
  }

  /* ---------- Service Worker: 새 버전이 준비되면 자동으로 새로고침 ----------
   *  · updateViaCache:'none' → sw.js 를 HTTP 캐시 없이 바로 확인
   *  · 페이지를 열 때·화면으로 돌아올 때마다 reg.update() 로 새 워커 확인
   *  · 새 워커가 활성화(clients.claim) 되어 컨트롤러가 바뀌면(controllerchange) 한 번만 자동 새로고침
   *    — 짧은 시간 안 반복되면 무한 새로고침을 막기 위해 건너뛰고, 업로드 중에는 새로고침하지 않는다 */
  function checkSWUpdate(reg) {
    if (!reg || !reg.update) return;
    try { reg.update().catch(function () { /* ignore */ }); } catch (e) { /* ignore */ }
  }

  function onSWControllerChange() {
    if (!state.swHadController) { state.swHadController = true; return; }   // 첫 설치: 지금 페이지가 이미 새 파일로 동작 중
    if (hasActiveUploads()) { state.swPendingReload = true; return; }   // 업로드 중엔 나중에
    var now = Date.now(), last = 0;
    try { last = Number(sessionStorage.getItem(SW_RELOAD_KEY) || 0); } catch (e) { last = 0; }
    if (last && now - last < 30000) return;   // 30초 안 연속 전환 → 무한 새로고침 방지
    try { sessionStorage.setItem(SW_RELOAD_KEY, String(now)); } catch (e) { /* ignore */ }
    location.reload();
  }

  function registerSW() {
    if (!('serviceWorker' in navigator)) return;
    var sw = navigator.serviceWorker;
    try { state.swHadController = !!sw.controller; } catch (e) { state.swHadController = false; }
    if (!state._swHooked) {
      state._swHooked = true;
      try { sw.addEventListener('controllerchange', onSWControllerChange); } catch (e) { /* ignore */ }
    }
    var opts = { updateViaCache: 'none' };
    sw.register('./sw.js', opts).then(function (reg) {
      state.swReg = reg;
      checkSWUpdate(reg);
    }).catch(function () { /* 오프라인 미지원 환경 무시 */ });
  }

  function boot() {
    bindEvents();
    registerSW();
    hydrateThumbCacheFromStorage();   // v1.7.4: 사진 썸네일 영구 캐시(wt-thumb-v1)를 메모리로 먼저 복원
    requestPersistentStorage();   // v1.7.2: 모바일 OS 의 저장소 압박 정리에서 토큰·설정이 지워지지 않게
    loadNotifyPrefs();            // v1.7.2: 알림 소리·진동 설정(localStorage 우선 · IndexedDB 미러 보강)
    try { state.uploadOriginalQuality = localStorage.getItem(LS_PHOTO_ORIG) === '1'; } catch (ePO) { /* ignore */ }   // v1.7.3: 사진 원본 화질 토글
    var parsed = parseLocation();
    if (parsed.api) localStorage.setItem(LS_API, parsed.api);
    if (parsed.token) {
      // 해시의 토큰은 검증 전에 주소창에서 지운다. 검증 도중 새로고침(SW 갱신의 controllerchange 등)이 와도
      // 로그인이 끊기지 않도록 검증이 끝날 때까지 pending 으로 보관한다.
      setPendingToken(parsed.token);
      try { history.replaceState(null, '', location.pathname + location.search); } catch (e) { /* ignore */ }
      state.pendingTaskFromUrl = parsed.task || '';
      state.pendingGroupFromUrl = !!parsed.group;
      state.pendingRoomFromUrl = parsed.roomId || '';
      acceptInviteToken(parsed.token);
      return;
    }
    if (parsed.task) state.pendingTaskFromUrl = parsed.task;
    if (parsed.group) state.pendingGroupFromUrl = true;
    if (parsed.roomId) state.pendingRoomFromUrl = parsed.roomId;
    /* v1.7.2: URL 해시 → localStorage → IndexedDB → Cache Storage 순으로 토큰을 찾아 살아 있는 저장소에 다시 채운다 */
    hydrateToken().then(function (saved) {
      var token = saved || getPendingToken();
      if (!token) { showLogin(''); return; }
      var cached = readCache(token);
      if (cached && cached.me) {
        state.token = token;
        applySnapshot(cached);
        state.loggedIn = true;
        showApp();
        attemptLogin(token, 'boot');      // 조용한 서버 확인 — 실패해도 로그인 화면으로 보내지 않는다
      } else {
        showBoot('저장된 로그인으로 연결하는 중…');
        attemptLogin(token, 'boot');
      }
    }).catch(function () { showLogin(''); });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
