#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v1.8.0 검증 — 로컬 최적화·계측·문서정리 (AI 회의실 Top 5 중 코드 4개).

 · 정적: 프런트 v1.8.0 · sw v17(church-task-talk-v18) · ?v=1.8.0 자산 · 서버 1.8.0 · wt-auth-v1·wt-thumb-v1 보존
 · 건드리지 않은 것: 삼중 토큰 저장(persistToken·hydrateToken·confirmAuthOnce) · isgnas:// 도우미 · 시트 스키마(0열) · 락/푸시 구조
 · 프런트(QuickJS 에 app.js 함수 그대로 실행 — 가짜 api·타이머·document):
     - 폴링 중복 방지: pollTaskDetail·pollGroup·pollRooms·syncNow·loadRooms 가 진행 중이면 새 요청 없이 같은 약속을 돌려준다
     - 닫힌 업무·안 보는 화면에서는 task.poll/group.poll/rooms.list 요청 0
     - 숨김 탭: 60초 타이머가 울리면(직전 동기화가 몇 ms 전이어도) 바로 한 번 동기화하고 다시 60초 → 화면 복귀 시 afterSeq 증분으로 즉시 따라잡기
     - 썸네일: 같은 id 중복 제거 · 10장 묶음 · 동시 겹침은 진행 중인 약속에 합류(대기자에게도 결과 통지) ·
       NOT_FOUND/NO_THUMB 부분 실패 격리(NO_THUMB→원본 폴백) · 묶음도 동시 수 4(TUMB_CONCURRENCY) 준수
 · 백엔드(모의 Google 환경):
     - meta.timings = {lockWaitMs, readMs, writeMs, postLockMs, totalMs} 숫자 5개만 — 토큰·본문·이름 누출 0
     - 쓰기(task.create)는 lockWaitMs>0, 읽기(sync)는 lockWaitMs==0, 오류 응답에도 같은 meta
     - task.create 시트 호출 절감(업무 ID 확인 + 다음 빈 행 융합 → 업무 getLastRow 1회) · 멱등(중복 clientMsgId) 유지
     - file.thumbs 항목 격리(없는 파일·썸네일 없음 항목만 실패, 나머지 정상)
     - 채팅방 권한: 비회원(관리자 포함) 내용 FORBIDDEN · room.update 관리자 가능 · notice.create 관리자 가능(비회원 방 포함)
 · README: 1장 구버전 표기·UNC 백슬래시·권한 설명·관리자 체크리스트·평문 HTTP/FTP 주의

사용: python3 tests/v179_test.py
결과: tests/v179_report.json
"""
import base64
import json
import pathlib
import re
import sys
import time
from datetime import datetime

import quickjs

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_tests as T  # noqa: E402

ROOT = HERE.parent
CHECKS = []


def check(name, cond, detail=''):
    CHECKS.append({'name': name, 'ok': bool(cond), 'detail': '' if cond else str(detail)[:700]})
    print(('  ✓ ' if cond else '  ✗ ') + name + ('' if cond else f'  [{str(detail)[:300]}]'))


def drain(ctx, cond_js, max_jobs=600):
    for _ in range(max_jobs):
        try:
            if ctx.eval(cond_js):
                return True
        except Exception:  # noqa
            pass
        try:
            if not ctx.execute_pending_job():
                break
        except Exception:  # noqa
            break
    try:
        return bool(ctx.eval(cond_js))
    except Exception:  # noqa
        return False


def jsn(ctx, expr):
    """QuickJS 식 결과를 JSON 으로 받아 파이썬 값으로."""
    return json.loads(ctx.eval('JSON.stringify(' + expr + ')'))


# ---------------------------------------------------------------------------
# 프런트 폴링 하네스 — app.js 의 동기화·폴링 함수를 잘라 그대로 QuickJS 로 실행
# ---------------------------------------------------------------------------
POLL_PRELUDE = r"""
var __now = 1700000000000;
Date.now = function () { return __now; };
var __focused = true;
var document = { hidden: false, hasFocus: function () { return __focused; } };
var GROUP_ID = 'group';
var __timers = []; var __timerSeq = 1;
function setTimeout(fn, ms) { var id = __timerSeq++; __timers.push({ id: id, fn: fn, ms: Number(ms) || 0, at: __now + (Number(ms) || 0) }); return id; }
function clearTimeout(id) { for (var i = 0; i < __timers.length; i++) { if (__timers[i].id === id) { __timers.splice(i, 1); return; } } }
function __fireNextTimer() {
  if (!__timers.length) return null;
  __timers.sort(function (a, b) { return a.at - b.at; });
  var t = __timers.shift();
  if (t.at > __now) __now = t.at;
  t.fn();
  return { id: t.id, ms: t.ms };
}
function __timerList() { return __timers.map(function (t) { return t.ms; }); }
var __calls = []; var __pending = []; var __log = [];
function api(action, payload, opts) {
  __calls.push({ action: action, payload: JSON.parse(JSON.stringify(payload || {})) });
  return new Promise(function (resolve, reject) { __pending.push({ action: action, resolve: resolve, reject: reject }); });
}
function __resolveApi(action, data) {
  for (var i = 0; i < __pending.length; i++) {
    if (__pending[i].action !== action) continue;
    var p = __pending.splice(i, 1)[0]; p.resolve(data); return true;
  }
  return false;
}
function __rejectApi(action, err) {
  for (var i = 0; i < __pending.length; i++) {
    if (__pending[i].action !== action) continue;
    var p = __pending.splice(i, 1)[0]; p.reject(err); return true;
  }
  return false;
}
function __callsOf(action) { var a = []; for (var i = 0; i < __calls.length; i++) if (__calls[i].action === action) a.push(__calls[i].payload); return a; }
function __callActions() { var a = []; for (var i = 0; i < __calls.length; i++) a.push(__calls[i].action); return a; }

var state = {};
function __resetState() {
  state = {
    loggedIn: true, token: 'tok', view: 'group', overlayMode: null, openTaskId: null, taskDetail: null, taskLastSeq: 0, taskReturnTo: null,
    loadingTask: false, pollingTask: false, syncing: false, syncingGroup: false, syncingRooms: false, roomsLoaded: true, roomsLoading: false,
    activeRoomId: null, rooms: [], dataVersion: '', lastSyncAt: 0, serverTime: '', version: '', outsideWorkHours: false, workHoursLabel: '', nextOpenAt: '',
    tasks: [], notifications: [], unreadNotif: 0, settings: {}, me: null,
    syncPromise: null, taskPollPromise: null, groupPollPromise: null, roomsPollPromise: null, roomsLoadPromise: null,
    taskTimer: null, syncTimer: null,
    group: { roomId: '', loaded: false, lastSeq: 0, readSeq: 0, summary: null, channel: {}, messages: [] }
  };
  __calls = []; __pending = []; __timers = []; __timerSeq = 1; __log = []; __focused = true; document.hidden = false;
  __now = 1700000000000;
}
function setSyncBadge() {}
function isWorkHoursBlocked() { return false; }
function renderWorkBanner() {}
function applySnapshot(d) { __log.push('snapshot'); }
function writeCache() {}
function maybeForegroundNotify() {}
function scheduleGroupRead() {}
function renderChrome() {}
function renderMain() {}
function renderOverlay() {}
function handleAuthError() { __log.push('auth'); }
function toast(m) { __log.push('toast:' + m); }
function syncNoticesFromRooms() {}
function writeRoomsCache() {}
function updateTabBarOnly() {}
function readRoomsCache() { return null; }
function sortRoomsForView(l) { return l || []; }
function applyTaskPollData(d, data) { __log.push('applyTask:' + (data && data.lastSeq)); }
function applyGroupPollData(data) { __log.push('applyGroup:' + (data && data.lastSeq)); }
function leaveRoom() { __log.push('leave'); }
function freshGroupState(r) { return { roomId: r || '', loaded: false, lastSeq: 0 }; }
function closeOverlay() { __log.push('closeOverlay'); }
"""


def load_poll_harness(app_text):
    a = app_text.index('  var SYNC_FOCUSED_MS = 4000;')
    b = app_text.index('  function applyTaskPollData(d, data) {')
    slice1 = app_text[a:b]
    a = app_text.index('  /* 채팅방 증분 폴링')
    b = app_text.index('  function applyGroupPollData(data) {')
    slice2 = app_text[a:b]
    a = app_text.index('  function syncNow(opts) {')
    b = app_text.index('  /* 상단 새로고침 버튼')
    slice3 = app_text[a:b]
    a = app_text.index('  /* 채팅방 목록 불러오기')
    b = app_text.index('  function roomPreviewText(r) {')
    slice4 = app_text[a:b]
    ctx = quickjs.Context()
    ctx.eval(POLL_PRELUDE)
    ctx.eval(slice1)
    ctx.eval(slice2)
    ctx.eval(slice3)
    ctx.eval(slice4)
    ctx.eval('__resetState();')
    return ctx


# ---------------------------------------------------------------------------
# 프런트 썸네일 하네스 — ensureAttThumbs·ensureAttThumb·큐·캐시 블록을 그대로 실행
# ---------------------------------------------------------------------------
THUMB_PRELUDE = r"""
var THUMB_SZ_SMALL = 512, THUMB_SZ_LARGE = 1600;
var THUMB_CACHE_NAME = 'wt-thumb-v1';
var THUMB_CACHE_MAX_COUNT = 150; var THUMB_CACHE_MAX_BYTES = 25 * 1024 * 1024;
var THUMB_BATCH_MAX = 10; var THUMB_CONCURRENCY = 4;
var thumbCache = {}; var attDims = {}; var attCache = {}; var attMetaCache = {};
var thumbQueueState = { active: 0, queue: [] };
var location = { origin: 'https://iseongsan-web.github.io', pathname: '/church-task-talk/' };
function makeErr(msg, code) { var e = new Error(msg); e.code = code; return e; }
var __calls = []; var __pending = []; var __log = [];
function api(action, payload, opts) {
  __calls.push({ action: action, payload: JSON.parse(JSON.stringify(payload || {})) });
  return new Promise(function (resolve, reject) { __pending.push({ action: action, resolve: resolve, reject: reject }); });
}
function __resolveApi(action, data) {
  for (var i = 0; i < __pending.length; i++) {
    if (__pending[i].action !== action) continue;
    var p = __pending.splice(i, 1)[0]; p.resolve(data); return true;
  }
  return false;
}
function __rejectApi(action, err) {
  for (var i = 0; i < __pending.length; i++) {
    if (__pending[i].action !== action) continue;
    var p = __pending.splice(i, 1)[0]; p.reject(err); return true;
  }
  return false;
}
function __pendingCount(action) { var n = 0; for (var i = 0; i < __pending.length; i++) if (__pending[i].action === action) n++; return n; }
function __callsOf(action) { var a = []; for (var i = 0; i < __calls.length; i++) if (__calls[i].action === action) a.push(__calls[i].payload); return a; }
function __callActions() { var a = []; for (var i = 0; i < __calls.length; i++) a.push(__calls[i].action); return a; }
function __resetThumbs() { thumbCache = {}; attDims = {}; attCache = {}; attMetaCache = {}; thumbQueueState = { active: 0, queue: [] }; thumbInflight = {}; __calls = []; __pending = []; __log = []; }
"""


def load_thumb_harness(app_text):
    a = app_text.index('  var thumbInflight = {};')
    b = app_text.index('  function applyThumbToImg(img, url) {')
    block = app_text[a:b]
    ctx = quickjs.Context()
    ctx.eval(THUMB_PRELUDE)
    ctx.eval(block)
    ctx.eval('__resetThumbs();')
    return ctx


def thumb_item(att_id, data='QUJD', ok=True, code=None):
    if ok:
        return {'id': att_id, 'ok': True, 'mime': 'image/jpeg', 'data': data, 'sz': 512, 'width': 100, 'height': 80}
    return {'id': att_id, 'ok': False, 'code': code or 'NO_THUMB', 'error': 'no thumb'}


def main():
    app_text = (ROOT / 'app.js').read_text(encoding='utf-8')
    html_text = (ROOT / 'index.html').read_text(encoding='utf-8')
    sw_text = (ROOT / 'sw.js').read_text(encoding='utf-8')
    code_text = (ROOT / 'gas-backend' / 'Code.gs').read_text(encoding='utf-8')
    readme = (ROOT / 'README.md').read_text(encoding='utf-8')

    # =====================================================================
    # ⓪ 정적 — 버전·보존 항목·새 코드 지점
    # =====================================================================
    check("프런트 v1.8.0 · sw v17(church-task-talk-v18) · ?v=1.8.0 자산 · 앱 v1.8.0 표시",
          "var APP_VERSION = '1.8.0'" in app_text and "CACHE_NAME = 'church-task-talk-v18'" in sw_text
          and "SW_VERSION = '1.8.0'" in sw_text and 'app.js?v=1.8.0' in html_text and 'styles.css?v=1.8.0' in html_text
          and 'manifest.json?v=1.8.0' in html_text and '앱 v1.8.0' in html_text and './app.js?v=1.8.0' in sw_text)
    check("sw.js: wt-auth-v1·wt-thumb-v1 보존 상수 유지(activate 정리에서 제외)",
          "AUTH_CACHE_NAME = 'wt-auth-v1'" in sw_text and "THUMB_CACHE_NAME = 'wt-thumb-v1'" in sw_text
          and 'k !== AUTH_CACHE_NAME && k !== THUMB_CACHE_NAME' in sw_text)
    check("app.js: THUMB_CACHE_NAME wt-thumb-v1 유지(캐시 격리 이름 안 바뀜)",
          "var THUMB_CACHE_NAME = 'wt-thumb-v1'" in app_text and "var AUTH_CACHE_NAME = 'wt-auth-v1'" in app_text)
    check("Code.gs: 서버 버전 1.8.0", "VERSION: '1.8.0'" in code_text)

    # 건드리지 않은 것 — 삼중 토큰 저장 · isgnas:// 도우미
    check("보존: 삼중 토큰 저장 함수 그대로(persistToken·hydrateToken·confirmAuthOnce·clearTokenEverywhere·getPendingToken)",
          all(k in app_text for k in ['function persistToken(token)', 'function hydrateToken()', 'function confirmAuthOnce(token)',
                                      'function clearTokenEverywhere()', 'function getPendingToken()'])
          and 'caches.open(AUTH_CACHE_NAME)' in app_text and "var LS_PENDING_TOKEN = 'wt_pending_token_v1'" in app_text)
    check("보존: isgnas:// 도우미 그대로(nasIsgnasUri 정규형 · setup/uninstall · open_nas.ps1)",
          "return 'isgnas://open/?path=' + encodeURIComponent(w);" in app_text
          and "indexOf('isgnas://open/?path=') !== 0" in app_text
          and all(k in app_text for k in ['function nasOpenPs1Script()', 'function buildNasSetupCmd()', 'function buildNasUninstallCmd()', "case 'open-nas-pc-proto':"]))

    # 시트 스키마 0열 변경
    m = re.search(r"var SHEETS = \{(.*?)\n\};", code_text, re.S)
    schema = {}
    for mm in re.finditer(r"(\w+): \{ name: '([^']+)', cols: \[(.*?)\] \}", m.group(1) if m else ''):
        cols = re.findall(r"'([^']*)'", mm.group(3))
        schema[mm.group(1)] = len(cols)
    expected_schema = {'MEMBERS': 17, 'TASKS': 11, 'TARGETS': 8, 'MESSAGES': 8, 'FILES': 10, 'READS': 4, 'SETTINGS': 2,
                       'NOTIFS': 14, 'SUBS': 10, 'UPLOADS': 14, 'ROOMS': 9, 'NOTICES': 12}
    check("시트 스키마 변경 없음(12개 시트 열 수 그대로: 교역자 17 · 업무 11 · 메시지 8 · 공지 12 …)",
          schema == expected_schema, schema)

    # 시간 계측 코드 지점
    check("Code.gs: 시간 계측 도우미(_reqTiming·nowMs_·timingAdd_·timingMeta_) · 성공/오류/ping 응답에 meta",
          all(k in code_text for k in ['var _reqTiming = null;', 'function nowMs_()', 'function timingAdd_(field, ms)',
                                       'function timingMeta_(tStart)', 'meta: timingMeta_(tStart)', 'errOut.meta = timingMeta_(tStart)'])
          and code_text.count('timingMeta_(tStart)') == 4 and 'meta: pingMeta' in code_text)
    tm = re.search(r"function timingMeta_\(tStart\) \{(.*?)\n\}", code_text, re.S)
    tm_body = tm.group(1) if tm else ''
    tm_keys = re.findall(r'(\w+):\s*(?:Math\.max\(0,\s*)?Math\.round', tm_body)
    leak_terms = [w for w in ['token', 'body', 'name', 'title', 'email', 'member', 'message', 'text', 'url', 'author', 'content'] if w in tm_body.lower().replace('tstart', '')]
    check("timingMeta_ 는 숫자 5개만(lockWaitMs·readMs·writeMs·postLockMs·totalMs) — 토큰·본문·이름·주소 없음",
          tm_keys == ['lockWaitMs', 'readMs', 'writeMs', 'postLockMs', 'totalMs'] and not leak_terms
          and 'timings' in tm_body and 'Math.round' in tm_body, (tm_keys, leak_terms))

    # task.create 시트 호출 절감 · _sheetCache
    check("Code.gs: _sheetCache(요청 안 시트 재사용 · handleApiRequest_/firstSetup 에서 비움) · sheetOf_ 캐시 반환",
          'var _sheetCache = {};' in code_text and code_text.count('_sheetCache = {};') == 3
          and 'if (_sheetCache[def.name]) return _sheetCache[def.name];' in code_text
          and '_sheetCache[def.name] = sh;' in code_text)
    tc_block = code_text[code_text.index('function apiTaskCreate_(me, req) {'):code_text.index('/** task.create/task.assign 멱등 응답용')]
    check("Code.gs task.create: taskIdTakenAndNextRow_ 로 ID 확인+다음 빈 행 한 번에 → writeRowsAt_('TASKS', stampRow.nextRow) · appendRows_('TASKS') 제거",
          'function taskIdTakenAndNextRow_(taskId)' in code_text and 'var stampRow = taskIdTakenAndNextRow_(stamp);' in tc_block
          and "writeRowsAt_('TASKS', stampRow.nextRow, [task]);" in tc_block and 'task._row = stampRow.nextRow;' in tc_block
          and "appendRows_('TASKS'" not in tc_block)
    check("Code.gs apiFileThumbs_: 항목별 try/catch 격리(예상 못 한 예외도 그 항목만 ok:false)",
          'try { item = buildFileThumbResult_(f, sz); } catch (eItem) {' in code_text)
    check("Code.gs: 락 구조·푸시 구조 그대로(락 대기는 waitLock 한 곳 · drainPostLockPush_ 는 락 해제 뒤)",
          code_text.count('lock.waitLock(20000)') == 1 and 'drainPostLockPush_();' in code_text
          and 'if (lock) { try { lock.releaseLock(); } catch (e3) { /* ignore */ } lock = null; _lockHeld = false; released = true; }' in code_text)

    # app.js 폴링·썸네일 새 코드 지점
    check("app.js: 진행 중 폴링 약속(5개) 재사용 — taskPollPromise·groupPollPromise·roomsPollPromise·syncPromise·roomsLoadPromise",
          all(k in app_text for k in ['if (state.taskPollPromise) return state.taskPollPromise;',
                                      'if (state.groupPollPromise) return state.groupPollPromise;',
                                      'if (state.roomsPollPromise) return state.roomsPollPromise;',
                                      'if (state.syncing) return state.syncPromise || Promise.resolve();',
                                      'if (state.roomsLoading) return state.roomsLoadPromise || Promise.resolve();']))
    check("app.js: 안 보는 화면에서 폴링 안 함 — pollTaskDetail(overlayMode!=='task') · pollGroup(view/overlay/activeRoomId) · pollRooms",
          "if (state.overlayMode !== 'task' || !taskId || state.loadingTask || !state.taskDetail) return Promise.resolve();" in app_text
          and "if (state.view !== 'group' || state.overlayMode || !state.activeRoomId) return Promise.resolve();" in app_text
          and "if (state.view !== 'group' || state.overlayMode || state.activeRoomId) return Promise.resolve();" in app_text)
    check("app.js: 숨김 탭은 60초 타이머가 울리면 바로 한 번 동기화(마지막 동기화 경과 재비교 제거 → 120초로 밀리던 문제 수정)",
          'if (Date.now() - (state.lastSyncAt || 0) >= SYNC_HIDDEN_MS)' not in app_text
          and app_text.count('syncNow({ silent: true, badge: false, noRender: true }).then(scheduleNextTick, scheduleNextTick);') == 1)
    check("app.js 썸네일: attImgInView(화면 보이는 사진 우선) · ordered(보이는 것 먼저) · 묶음도 enqueueThumbTask(동시 4) · 대기자에게도 notify",
          'function attImgInView(img)' in app_text and 'var ordered = needIds.filter(function (id) { return needOn[id]; }).concat(' in app_text
          and 'enqueueThumbTask(function () { return requestThumbBatch(group, size); })' in app_text
          and 'notify(id, url); }, function (err) { notify(id, \'\', err); });' in app_text)

    # =====================================================================
    # ① README 정합성
    # =====================================================================
    sec1 = readme[readme.index('## 1. 기능'):readme.index('## v1.8.0 변경 사항')]
    check("README 1장: 구버전 표기 제거(church-task-talk-v7 · ?v=1.6.0 · v1.6.0 표시 · **8초**마다 폴링(숨김 상태 60초))",
          'church-task-talk-v7' not in sec1 and '?v=1.6.0' not in sec1 and '`v1.6.0` 표시' not in sec1
          and '**8초**마다 폴링(숨김 상태 60초)' not in sec1)
    check("README 1장: 실제 v1.8.0 표기(church-task-talk-v18 · ?v=1.8.0 · v1.8.0 표시) · 폴링 4/8/60초",
          'church-task-talk-v18' in sec1 and '?v=1.8.0' in sec1 and '`v1.8.0` 표시' in sec1
          and '포커스 4초 / 비포커스 8초 / 숨김 60초' in sec1)
    check("README: UNC 오타 수정 — `\\\\192.168.x.x\\공유폴더`(단일 백슬래시 `\\192.168.x.x\\공유폴더` 없음)",
          '`\\\\192.168.x.x\\공유폴더`' in readme and '`\\192.168.x.x\\공유폴더`' not in readme)
    check("README 채팅방 권한 설명: Code.gs 실제 규칙과 일치(비회원은 관리자도 내용 FORBIDDEN · room.update 관리자·만든이·교역자 멤버 · notice 쓰기 관리자만·멤버 확인 안 함)",
          '관리자라도 비회원 방은 FORBIDDEN' in readme and '관리자(isAdmin)·만든 사람·그 방에 속한 교역자 이상' in readme
          and '`notice.create/update/unpin/delete`' in readme and '서버가 방 멤버 여부를 따로 확인하지 않으므로' in readme)
    check("README: 관리자 확인 체크리스트 2가지(① calendar.readonly 승인 · ② 교회 PC ops/nas-weekly-backup 첫 시험·backup.manifest 대조)",
          '## 11. 배포 후 관리자 확인 2가지' in readme and 'calendar.readonly' in readme and 'showSetupInfo' in readme
          and 'ops/nas-weekly-backup/' in readme and 'backup.manifest' in readme and '빠진 파일 0개' in readme)
    check("README: 평문 HTTP/FTP NAS 주의(자격증명 거부 · 민감한 파일 금지 · HTTPS/VPN 권장) 가독성 있게 명시",
          '평문 HTTP/FTP NAS 사용 시 주의' in readme and '자격증명' in readme and '민감한 파일' in readme and 'WireGuard VPN' in readme)
    check("README: v1.8.0 변경 사항 절 + 배포 안내(서버 1.8.0 → Apps Script 새 버전 16 + GitHub Pages main)",
          '## v1.8.0 변경 사항' in readme and 'Apps Script 새 버전(16) 재배포 필요' in readme
          and 'CACHE_NAME church-task-talk-v18' in readme and 'APP_VERSION 1.8.0' in readme)
    tail10 = readme[readme.index('## 10. 파일 첨부'):]
    check("README §10 말미: 자산 쿼리 ?v=1.8.0 · CACHE_NAME v18 · 서버 1.8.0 안내(옛 1.7.8/v16 표기 제거)",
          '`?v=1.8.0`' in tail10 and '`church-task-talk-v18`' in tail10 and '`?v=1.7.8`' not in tail10
          and '`church-task-talk-v16`' not in tail10 and '서버 1.8.0' in tail10)

    # =====================================================================
    # ② 프런트 폴링 (QuickJS — app.js 함수 그대로)
    # =====================================================================
    ctx = load_poll_harness(app_text)

    # (1) 닫힌 업무·안 보는 화면에서는 요청 0
    ctx.eval('__resetState(); state.overlayMode = null; state.openTaskId = "t1"; state.taskDetail = { task: { id: "t1" } }; pollTaskDetail();')
    drain(ctx, 'true', 30)
    ctx.eval('__resetState(); state.overlayMode = "task"; state.openTaskId = null; state.taskDetail = { task: {} }; pollTaskDetail();')
    drain(ctx, 'true', 30)
    ctx.eval('__resetState(); state.overlayMode = "member"; state.openTaskId = "t1"; state.taskDetail = { task: {} }; pollTaskDetail();')
    drain(ctx, 'true', 30)
    check("pollTaskDetail: 업무 대화방을 보고 있지 않으면(overlayMode!=='task' · openTaskId 없음 · taskDetail 없음) 요청 0",
          jsn(ctx, '__calls') == [])

    ctx.eval('__resetState(); state.view = "tasks"; state.activeRoomId = "group"; state.group = { roomId: "group", loaded: true, lastSeq: 3 }; pollGroup();')
    ctx.eval('__resetState(); state.view = "group"; state.overlayMode = "task"; state.activeRoomId = "group"; state.group = { roomId: "group", loaded: true, lastSeq: 3 }; pollGroup();')
    ctx.eval('__resetState(); state.view = "group"; state.activeRoomId = null; state.group = { roomId: "group", loaded: true, lastSeq: 3 }; pollGroup();')
    drain(ctx, 'true', 30)
    check("pollGroup: 채팅방을 보고 있을 때만(다른 탭 · 오버레이 위 · 방 밖) 요청 0", jsn(ctx, '__calls') == [])

    ctx.eval('__resetState(); state.view = "group"; state.activeRoomId = "group"; pollRooms();')
    ctx.eval('__resetState(); state.view = "tasks"; state.activeRoomId = null; pollRooms();')
    ctx.eval('__resetState(); state.view = "group"; state.overlayMode = "compose"; state.activeRoomId = null; pollRooms();')
    drain(ctx, 'true', 30)
    check("pollRooms: 채팅방 목록을 보고 있을 때만(방 안 · 다른 탭 · 오버레이 위) 요청 0", jsn(ctx, '__calls') == [])

    # (2) 진행 중이면 같은 약속 재사용 — task.poll
    ctx.eval("""__resetState(); state.overlayMode = 'task'; state.openTaskId = 't1'; state.taskDetail = { task: { id: 't1' } }; state.taskLastSeq = 5; state.dataVersion = 'd1';
__p1 = pollTaskDetail(); __p2 = pollTaskDetail(); __same1 = (__p1 === __p2);""")
    check("pollTaskDetail: 진행 중에 또 불러도 새 요청 없이 같은 약속(중복 요청 0) · payload {taskId, afterSeq:5, sinceData:'d1'}",
          jsn(ctx, '__callsOf("task.poll")') == [{'taskId': 't1', 'afterSeq': 5, 'sinceData': 'd1'}]
          and ctx.eval('__same1') is True and ctx.eval('state.pollingTask') is True)
    ctx.eval("__resolveApi('task.poll', { unchanged: true, dataVersion: 'd2' });")
    ok = drain(ctx, 'state.taskPollPromise === null')
    check("pollTaskDetail: 응답이 오면 약속 비움(pollingTask false · dataVersion d2) → 다음 폴링은 새 요청(같은 afterSeq·d2)",
          ok and ctx.eval('state.pollingTask') is False and ctx.eval('state.dataVersion') == 'd2'
          and ctx.eval('state.lastSyncAt > 0'))
    ctx.eval('pollTaskDetail();')
    check("pollTaskDetail: 다음 폴링 요청은 sinceData 'd2' 로 나간다",
          jsn(ctx, '__callsOf("task.poll")')[-1] == {'taskId': 't1', 'afterSeq': 5, 'sinceData': 'd2'})

    # (3) group.poll 같은 약속 재사용 + 응답 반영
    ctx.eval("""__resetState(); state.view = 'group'; state.activeRoomId = 'group'; state.group = { roomId: 'group', loaded: true, lastSeq: 9, readSeq: 0, summary: null, channel: {}, messages: [] };
__g1 = pollGroup(); __g2 = pollGroup(); __sameG = (__g1 === __g2);""")
    check("pollGroup: 진행 중이면 같은 약속(요청 1건) · payload {roomId:'group', afterSeq:9}",
          jsn(ctx, '__callsOf("group.poll")') == [{'roomId': 'group', 'afterSeq': 9, 'sinceData': ''}]
          and ctx.eval('__sameG') is True and ctx.eval('state.syncingGroup') is True)
    ctx.eval("__resolveApi('group.poll', { unchanged: false, lastSeq: 12, dataVersion: 'd3', messages: [], readSeq: 12 });")
    ok = drain(ctx, 'state.groupPollPromise === null')
    check("pollGroup: 응답 적용(applyGroupPollData) 뒤 약속 비움 · syncingGroup false",
          ok and ctx.eval('state.syncingGroup') is False and 'applyGroup:12' in jsn(ctx, '__log'))

    # (4) rooms.list · syncNow · loadRooms 같은 약속 재사용
    ctx.eval("""__resetState(); state.view = 'group'; state.activeRoomId = null; state.roomsLoaded = true;
__r1 = pollRooms(); __r2 = pollRooms(); __sameR = (__r1 === __r2);""")
    check("pollRooms: 진행 중이면 같은 약속(rooms.list 1건)", jsn(ctx, '__callActions()') == ['rooms.list'] and ctx.eval('__sameR') is True)
    ctx.eval("__resolveApi('rooms.list', { rooms: [], me: { isLeader: true, canCreateRoom: true }, outsideWorkHours: false, dataVersion: 'd4' });")
    ok = drain(ctx, 'state.roomsPollPromise === null')
    check("pollRooms: 응답 뒤 약속 비움 · syncingRooms false · dataVersion d4", ok and ctx.eval('state.syncingRooms') is False and ctx.eval('state.dataVersion') == 'd4')

    ctx.eval("""__resetState(); state.token = 'tok'; state.dataVersion = '';
__s1 = syncNow({ silent: true, badge: false }); __s2 = syncNow({ silent: true, badge: false }); __sameS = (__s1 === __s2);""")
    check("syncNow: 진행 중이면 같은 약속(sync 1건)", jsn(ctx, '__callsOf("sync")') == [{}] and ctx.eval('__sameS') is True and ctx.eval('state.syncing') is True)
    ctx.eval("__resolveApi('sync', { unchanged: true, dataVersion: 'd5', serverTime: 't', version: '1.8.0', outsideWorkHours: false });")
    ok = drain(ctx, 'state.syncPromise === null')
    check("syncNow: 응답(unchanged) 뒤 약속 비움 · syncing false", ok and ctx.eval('state.syncing') is False)

    ctx.eval("""__resetState(); state.roomsLoaded = false; state.roomsLoading = false;
__l1 = loadRooms({ silent: true }); __l2 = loadRooms({ silent: true }); __sameL = (__l1 === __l2);""")
    check("loadRooms: 진행 중이면 같은 약속(rooms.list 1건) · roomsLoading true",
          jsn(ctx, '__callActions()') == ['rooms.list'] and ctx.eval('__sameL') is True and ctx.eval('state.roomsLoading') is True)
    ctx.eval("__resolveApi('rooms.list', { rooms: [], me: { isLeader: true, canCreateRoom: true }, outsideWorkHours: false, dataVersion: 'd6' });")
    ok = drain(ctx, 'state.roomsLoadPromise === null')
    check("loadRooms: 응답 뒤 roomsLoading false · 약속 비움 · roomsLoaded true", ok and ctx.eval('state.roomsLoading') is False and ctx.eval('state.roomsLoaded') is True)

    # (5) 폴링 간격 4/8/60초
    ctx.eval('__resetState(); scheduleNextTick(); __t1 = __timerList();')
    ctx.eval('__focused = false; reschedulePoll(); __t2 = __timerList();')
    ctx.eval('document.hidden = true; reschedulePoll(); __t3 = __timerList();')
    check("폴링 간격: 포커스 4000ms · 비포커스 8000ms · 숨김 60000ms", jsn(ctx, '[__t1, __t2, __t3]') == [[4000], [8000], [60000]], jsn(ctx, '[__t1, __t2, __t3]'))

    # (6) 숨김 탭 — 직전 동기화가 10ms 전이어도 타이머가 울리면 한 번 동기화하고 다시 60초
    ctx.eval("""__resetState(); document.hidden = true; state.lastSyncAt = __now - 10; state.view = 'group'; state.activeRoomId = 'group'; state.group = { roomId: 'group', loaded: true, lastSeq: 3 };
scheduleNextTick(); __ht1 = __timerList(); __fireNextTimer();""")
    check("숨김: 타이머 60초 → 울리면(마지막 동기화 10ms 전이어도) 바로 sync 1건(120초로 밀리지 않음)",
          jsn(ctx, '__ht1') == [60000] and jsn(ctx, '__callActions()') == ['sync'] and len(jsn(ctx, '__callsOf("group.poll")')) == 0,
          (jsn(ctx, '__ht1'), jsn(ctx, '__callActions()')))
    ctx.eval("__resolveApi('sync', { unchanged: true, dataVersion: 'd7', serverTime: 't', version: '1.8.0', outsideWorkHours: false });")
    ok = drain(ctx, 'state.syncing === false && __timers.length === 1')
    check("숨김: 응답 뒤 다음 타이머도 60초 · 숨김 중에는 group.poll 을 하지 않는다", ok and jsn(ctx, '__timerList()') == [60000] and len(jsn(ctx, '__callsOf("group.poll")')) == 0, jsn(ctx, '__timerList()'))

    # (7) 화면 복귀 — 숨김 sync 가 진행 중이어도 group.poll 은 즉시 별개로 출발(따라잡기)
    ctx.eval("""__resetState(); document.hidden = true; state.view = 'group'; state.activeRoomId = 'group'; state.group = { roomId: 'group', loaded: true, lastSeq: 5, readSeq: 0, summary: null, channel: {}, messages: [] };
state.dataVersion = 'd8'; state.lastSyncAt = __now - 10; scheduleNextTick(); __fireNextTimer();""")
    ctx.eval("document.hidden = false; __focused = true; pollGroup(); __resumeCalls = __callActions();")
    check("복귀: 숨김 sync 진행 중에 화면으로 돌아오면 group.poll 을 즉시 afterSeq 5 로 출발(따라잡기)",
          jsn(ctx, '__resumeCalls') == ['sync', 'group.poll'] and jsn(ctx, '__callsOf("group.poll")')[0]['afterSeq'] == 5, jsn(ctx, '__calls'))
    ctx.eval("__resolveApi('group.poll', { unchanged: false, lastSeq: 8, dataVersion: 'd9', messages: [], readSeq: 8 });")
    okg = drain(ctx, 'state.groupPollPromise === null')
    ctx.eval("__resolveApi('sync', { unchanged: true, dataVersion: 'd10', serverTime: 't', version: '1.8.0', outsideWorkHours: false });")
    oks = drain(ctx, 'state.syncing === false && __timers.length >= 1')
    check("복귀: group.poll 응답 반영(applyGroup:8) · 이어서 타이머가 포커스 간격 4000ms 로 복귀",
          okg and oks and 'applyGroup:8' in jsn(ctx, '__log') and 4000 in jsn(ctx, '__timerList()'), (jsn(ctx, '__log'), jsn(ctx, '__timerList()')))

    # (8) 업무 대화방 화면 라우팅 — task.poll 사용 · 닫힌 업무에서는 task.poll 없음
    ctx.eval("""__resetState(); state.overlayMode = 'task'; state.openTaskId = 't1'; state.taskDetail = { task: { id: 't1' } }; state.taskLastSeq = 3; state.view = 'group'; state.activeRoomId = 'group'; state.group = { roomId: 'group', loaded: true, lastSeq: 7 };
scheduleNextTick(); __fireNextTimer();""")
    check("pollTick(업무 대화방 열림): sync 대신 task.poll {taskId:'t1', afterSeq:3}",
          jsn(ctx, '__callActions()') == ['task.poll'] and jsn(ctx, '__callsOf("task.poll")')[0] == {'taskId': 't1', 'afterSeq': 3, 'sinceData': ''}, jsn(ctx, '__calls'))
    ctx.eval("state.overlayMode = null; state.openTaskId = null; state.taskDetail = null; __calls = []; scheduleNextTick(); __fireNextTimer();")
    check("pollTick(업무 닫힌 뒤): task.poll 0건 · 채팅방이 열려 있으면 group.poll 로 간다",
          jsn(ctx, '__callActions()') == ['group.poll'], jsn(ctx, '__calls'))

    # (9) scheduleRoomPoll 체인 — 진행 중 같은 약속 · 닫히면 요청 0
    ctx.eval("""__resetState(); state.overlayMode = 'task'; state.openTaskId = 't2'; state.taskDetail = { task: { id: 't2' } }; state.taskLastSeq = 1;
startRoomPolling(); __rt1 = __timerList(); __fireNextTimer();""")
    check("scheduleRoomPoll: 업무 대화방 열림 → 4000ms 타이머 → task.poll 1건", jsn(ctx, '__rt1') == [4000] and jsn(ctx, '__callActions()') == ['task.poll'])
    ctx.eval("var __tp = pollTaskDetail(); __rsame = (__tp === state.taskPollPromise);")
    check("scheduleRoomPoll 진행 중에 pollTaskDetail/폴링틱이 또 불러도 같은 약속(추가 요청 0)", ctx.eval('__rsame') is True and len(jsn(ctx, '__callsOf("task.poll")')) == 1)
    ctx.eval("state.overlayMode = null; state.openTaskId = null; state.taskDetail = null; __resolveApi('task.poll', { unchanged: true });")
    drain(ctx, 'state.taskPollPromise === null')
    ctx.eval("if (__timers.length) __fireNextTimer(); __afterClose = __callActions();")
    check("업무 대화방을 닫으면 다음 타이머가 울려도 task.poll 을 보내지 않는다(요청 0)", jsn(ctx, '__afterClose') == ['task.poll'], jsn(ctx, '__afterClose'))

    # =====================================================================
    # ③ 프런트 썸네일 (QuickJS — ensureAttThumbs·큐 블록 그대로)
    # =====================================================================
    tctx = load_thumb_harness(app_text)

    # 중복 id 제거 + 10장 묶음 + 순서 유지
    tctx.eval("""__resetThumbs(); __cb = [];
ensureAttThumbs(['a','b','a','c','b'], 512, function (id, url, err) { __cb.push([id, url ? 'ok' : 'err']); });""")
    drain(tctx, '__calls.length >= 1', 50)
    check("ensureAttThumbs: 같은 요청 안 중복 id 제거(a,b,a,c,b → a,b,c) · file.thumbs 1회 · sz 512",
          jsn(tctx, '__callsOf("file.thumbs")') == [{'attIds': ['a', 'b', 'c'], 'sz': 512}], jsn(tctx, '__callsOf("file.thumbs")'))
    tctx.eval("__resolveApi('file.thumbs', { sz: 512, count: 3, thumbs: %s });" % json.dumps([thumb_item('a'), thumb_item('b'), thumb_item('c')]))
    drain(tctx, '__cb.length === 3', 120)
    check("ensureAttThumbs: 세 장 모두 onItem 성공(ok) · 메모리 캐시에 a_512,b_512,c_512 저장",
          jsn(tctx, '__cb') == [['a', 'ok'], ['b', 'ok'], ['c', 'ok']]
          and tctx.eval("!!(thumbCache['a_512'] && thumbCache['b_512'] && thumbCache['c_512'])") is True, jsn(tctx, '__cb'))

    # 동시 겹침: 이미 진행 중인 id 는 새 요청에서 빼고, 진행 중 약속에 합류해 대기자에게도 통지
    tctx.eval("""__resetThumbs(); __cb1 = []; __cb2 = [];
ensureAttThumbs(['p','q'], 512, function (id, url, err) { __cb1.push([id, url ? 'ok' : 'err']); });""")
    drain(tctx, '__calls.length >= 1', 50)
    tctx.eval("""ensureAttThumbs(['q','r'], 512, function (id, url, err) { __cb2.push([id, url ? 'ok' : 'err']); });""")
    drain(tctx, '__calls.length >= 2', 80)
    batches = jsn(tctx, '__callsOf("file.thumbs")')
    check("ensureAttThumbs 동시 겹침: 두 번째 호출은 진행 중인 q 를 빼고 r 만 요청(['p','q'] → ['r'])",
          [b['attIds'] for b in batches] == [['p', 'q'], ['r']], batches)
    tctx.eval("__resolveApi('file.thumbs', { sz: 512, count: 2, thumbs: %s });" % json.dumps([thumb_item('p'), thumb_item('q')]))
    drain(tctx, 'false', 60)
    tctx.eval("__resolveApi('file.thumbs', { sz: 512, count: 1, thumbs: %s });" % json.dumps([thumb_item('r')]))
    drain(tctx, 'false', 80)
    drain(tctx, 'false', 160)
    drain(tctx, 'false', 160)
    cb2 = jsn(tctx, '__cb2')
    check("ensureAttThumbs 동시 겹침: 두 번째 대기자도 q·r 결과를 onItem 으로 받는다(q 는 진행 중 약속에 합류)",
          sorted(cb2) == [['q', 'ok'], ['r', 'ok']], cb2)

    # 단건 ensureAttThumb 도 같은 사진 두 번 → 1요청
    tctx.eval("__resetThumbs(); __sp1 = ensureAttThumb('zz', 512); __sp2 = ensureAttThumb('zz', 512); __sameSP = (__sp1 === __sp2);")
    drain(tctx, '__calls.length >= 1', 50)
    tctx.eval("__resolveApi('file.thumb', { mime: 'image/jpeg', data: 'QUJD', sz: 512 });")
    drain(tctx, 'thumbCache["zz_512"] !== undefined', 60)
    check("ensureAttThumb(단건): 같은 사진 동시 호출은 같은 약속 · file.thumb 1건만",
          tctx.eval('__sameSP') is True and jsn(tctx, '__callActions()') == ['file.thumb']
          and tctx.eval("(thumbCache['zz_512'] || '').indexOf('data:image/jpeg;base64,') === 0") is True, jsn(tctx, '__callActions()'))

    # 부분 실패: NOT_FOUND 는 그 항목만 실패 · NO_THUMB 는 file.get 폴백 · 나머지는 정상
    tctx.eval("""__resetThumbs(); __cb3 = []; __res3 = null;
ensureAttThumbs(['ok1','missing','nothumb'], 512, function (id, url, err) { __cb3.push([id, url ? 'ok' : 'err', err && err.code ? err.code : '']); })
  .then(function (out) { __res3 = Object.keys(out).sort(); }, function () { __res3 = ['REJECTED']; });""")
    drain(tctx, '__calls.length >= 1', 50)
    tctx.eval("__resolveApi('file.thumbs', { sz: 512, count: 1, thumbs: %s });" % json.dumps([thumb_item('ok1'), thumb_item('missing', ok=False, code='NOT_FOUND'), thumb_item('nothumb', ok=False, code='NO_THUMB')]))
    drain(tctx, '__callsOf("file.get").length >= 1', 100)
    check("부분 실패: NOT_FOUND 는 그 항목만 실패 · NO_THUMB 는 file.get 원본 폴백(다른 사진은 그대로)",
          jsn(tctx, '__callsOf("file.get")') == [{'fileId': 'nothumb'}] and tctx.eval("!!thumbCache['ok1_512']") is True, jsn(tctx, '__calls'))
    tctx.eval("__resolveApi('file.get', { name: 'nothumb.jpg', mime: 'image/jpeg', data: 'REVG' });")
    drain(tctx, '__res3 !== null', 120)
    cb3 = jsn(tctx, '__cb3')
    check("부분 실패: ok1 성공 · missing 실패(NOT_FOUND) · nothumb 폴백 성공(ok) · out 에는 성공 2개만(ok1,nothumb)",
          any(x[0] == 'ok1' and x[1] == 'ok' for x in cb3) and any(x[0] == 'nothumb' and x[1] == 'ok' for x in cb3)
          and any(x[0] == 'missing' and x[1] == 'err' and x[2] == 'NOT_FOUND' for x in cb3)
          and jsn(tctx, '__res3') == ['nothumb', 'ok1'], (cb3, jsn(tctx, '__res3')))

    # 25장 → 10/10/5 묶음
    tctx.eval("""__resetThumbs(); __cb4 = []; __out4 = null;
var __ids = []; for (var i = 0; i < 25; i++) __ids.push('att' + i);
ensureAttThumbs(__ids, 512, function (id, url) { __cb4.push(id); }).then(function (o) { __out4 = Object.keys(o).length; }, function () { __out4 = -1; });""")
    drain(tctx, '__calls.length >= 3', 120)
    sizes = [len(b['attIds']) for b in jsn(tctx, '__callsOf("file.thumbs")')]
    check("ensureAttThumbs 25장: file.thumbs 를 10·10·5 로 나눠 요청(THUMB_BATCH_MAX=10)",
          sizes == [10, 10, 5] and all(len(set(b['attIds'])) == len(b['attIds']) for b in jsn(tctx, '__callsOf("file.thumbs")')),
          (sizes, jsn(tctx, '__callsOf("file.thumbs")')[:1]))
    # 모두 성공으로 응답
    for k in range(3):
        batch = jsn(tctx, '__callsOf("file.thumbs")')[k]
        tctx.eval("__resolveApi('file.thumbs', %s);" % json.dumps({'sz': 512, 'count': len(batch['attIds']), 'thumbs': [thumb_item(a) for a in batch['attIds']]}))
        drain(tctx, 'false', 120)
    drain(tctx, '__out4 !== null', 200)
    check("ensureAttThumbs 25장: 3묶음 모두 성공하면 25장 전부 캐시·out(25)", tctx.eval('__out4') == 25, tctx.eval('__out4'))

    # 50장 → 동시 4 묶음까지만 in-flight(THUMB_CONCURRENCY=4), 첫 묶음이 끝나면 다음 묶음 출발
    tctx.eval("""__resetThumbs();
var __ids5 = []; for (var j = 0; j < 50; j++) __ids5.push('b' + j);
ensureAttThumbs(__ids5, 512, function () {});""")
    drain(tctx, '__pendingCount("file.thumbs") >= 4', 200)
    n_before = len(jsn(tctx, '__callsOf("file.thumbs")'))
    pend_before = tctx.eval('__pendingCount("file.thumbs")')
    tctx.eval("__resolveApi('file.thumbs', %s);" % json.dumps({'sz': 512, 'count': 10, 'thumbs': [thumb_item('b%d' % i) for i in range(10)]}))
    drain(tctx, '__pendingCount("file.thumbs") >= 4 && __callsOf("file.thumbs").length >= 5', 200)
    n_after = len(jsn(tctx, '__callsOf("file.thumbs")'))
    check("ensureAttThumbs 50장: 묶음 요청도 동시 수 4(TUMB_CONCURRENCY)를 지킨다 — 처음 4건만 in-flight, 하나 끝나면 5번째 출발",
          n_before == 4 and pend_before == 4 and n_after == 5, (n_before, pend_before, n_after))

    # =====================================================================
    # ④ 백엔드 — 시간 계측·시트 호출 절감·썸네일 격리·채팅방 권한
    # =====================================================================
    env = T.Env()
    T.set_kst(env, datetime.fromisoformat('2026-12-30T10:00:00+09:00'))
    env.ctx.eval('__driveItem("folder", "인천성산교회 행정 파일 공용", ""); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_NAME", "정광연"); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_ROLE", "목사");')
    env.fn('firstSetup')
    admin_token = json.loads(env.fn('showSetupInfo'))['adminInviteUrl'].split('#token=')[1]
    admin_id = env.ok('sync', admin_token)['me']['id']
    p1 = env.ok('member.add', admin_token, name='김은혜', role='목사', group='pastor')['member']
    p2 = env.ok('member.add', admin_token, name='박준호', role='전도사', group='pastor')['member']
    o1 = env.ok('member.add', admin_token, name='이서연', role='간사', group='office')['member']
    ta, tp1, tp2, to1 = admin_token, p1['token'], p2['token'], o1['token']

    base_ms = int(datetime.fromisoformat('2026-12-30T10:00:00+09:00').timestamp() * 1000)

    def step_clock(ms=7):
        env.ctx.eval('__setNowMs(%d); __setClockStep(%d);' % (base_ms, ms))

    def stop_clock():
        env.ctx.eval('__setClockStep(0); __setNowMs(%d);' % base_ms)

    # --- meta.timings: task.create(쓰기) ---
    step_clock(7)
    out = env.call_raw('task.create', ta, title='타이밍 시험 업무', content='본문 비밀 텍스트 12345',
                       targetIds=[p1['id']], clientMsgId='v179-timing-1')
    stop_clock()
    check("task.create 성공 + meta.timings 존재", out.get('ok') is True and isinstance(out.get('meta'), dict), out.get('meta'))
    tim = (out.get('meta') or {}).get('timings') or {}
    check("timings 키는 정확히 5개(lockWaitMs·readMs·writeMs·postLockMs·totalMs) · 모두 0 이상 정수",
          sorted(tim.keys()) == ['lockWaitMs', 'postLockMs', 'readMs', 'totalMs', 'writeMs']
          and all(isinstance(v, int) and not isinstance(v, bool) and v >= 0 for v in tim.values()), tim)
    check("쓰기 요청(task.create): lockWaitMs>0 · readMs>0 · writeMs>0 · postLockMs>0 · totalMs ≥ 부분 합(계단 시계 7ms)",
          tim.get('lockWaitMs', 0) > 0 and tim.get('readMs', 0) > 0 and tim.get('writeMs', 0) > 0 and tim.get('postLockMs', 0) > 0
          and tim.get('totalMs', 0) >= sum(tim.get(k, 0) for k in ('lockWaitMs', 'readMs', 'writeMs', 'postLockMs'))
          and all(v % 7 == 0 for v in tim.values()), tim)
    meta_json = json.dumps(out.get('meta'), ensure_ascii=False)
    leak = any(s and s in meta_json for s in [ta, tp1, tp2, to1, '타이밍 시험 업무', '본문 비밀 텍스트', '김은혜', '박준호', '이서연'])
    check("timings 에 토큰·제목·본문·이름 등 PII 누출 0(meta JSON 은 숫자 5개뿐)",
          not leak and not re.search(r'[가-힣A-Za-z]{2,}', re.sub(r'"[a-zA-Z]+"', '', meta_json).replace(':', '').replace(',', '').replace('{', '').replace('}', '').replace(' ', '').strip('"')),
          meta_json)

    # --- meta.timings: sync(읽기) ---
    step_clock(5)
    sy = env.call_raw('sync', ta)
    stop_clock()
    stim = (sy.get('meta') or {}).get('timings') or {}
    check("읽기 요청(sync): lockWaitMs == 0 · readMs ≥ 0 · totalMs ≥ readMs",
          sy.get('ok') is True and stim.get('lockWaitMs') == 0 and stim.get('readMs', -1) >= 0 and stim.get('totalMs', -1) >= stim.get('readMs', 0)
          and sorted(stim.keys()) == ['lockWaitMs', 'postLockMs', 'readMs', 'totalMs', 'writeMs'], stim)

    # --- meta.timings: 오류 응답(BAD_REQUEST) ---
    step_clock(3)
    err = env.call_raw('task.create', ta, title='', content='x', targetIds=[p1['id']])
    stop_clock()
    etim = (err.get('meta') or {}).get('timings') or {}
    check("오류 응답(BAD_REQUEST)에도 meta.timings — 쓰기라 lockWaitMs>0 · 시트 쓰기 0(writeMs==0) · code 유지",
          err.get('ok') is False and err.get('code') == 'BAD_REQUEST' and etim.get('lockWaitMs', 0) > 0
          and etim.get('writeMs') == 0 and sorted(etim.keys()) == ['lockWaitMs', 'postLockMs', 'readMs', 'totalMs', 'writeMs'], (err.get('code'), etim))

    # --- ping ---
    ping = env.call_raw('ping')
    ptim = (ping.get('data') or {}).get('version') == '1.8.0' and ((ping.get('meta') or {}).get('timings') or {})
    check("ping: version 1.8.0 · meta.timings 5키(쓰기 아님 → lockWaitMs 0)", isinstance(ptim, dict) and ptim.get('lockWaitMs') == 0
          and sorted(ptim.keys()) == ['lockWaitMs', 'postLockMs', 'readMs', 'totalMs', 'writeMs'], (ping.get('data', {}).get('version'), ptim))

    # --- 알 수 없는 action ---
    unk = env.call_raw('nope.nothing')
    check("알 수 없는 action 은 그대로 UNKNOWN_ACTION", unk.get('ok') is False and unk.get('code') == 'UNKNOWN_ACTION', unk)

    # --- task.create 시트 호출 절감: 업무 getLastRow 1회 · setValues 1회(동작 동일) ---
    env.ctx.eval('__setClockStep(0); __env.sheetOps = {}; __env.sheetOpsBySheet = {};')
    mk = env.ok('task.create', ta, title='시트 호출 시험', content='내용', targetIds=[p1['id'], o1['id']], clientMsgId='v179-ops-1')
    ops = jsn(env.ctx, '__env.sheetOpsBySheet')
    check("task.create: 업무 시트 getLastRow 는 1회(ID 확인과 다음 빈 행을 한 번에 — 예전 2회) · setValues 1회",
          ops.get('업무', {}).get('getLastRow') == 1 and ops.get('업무', {}).get('setValues') == 1
          and ops.get('대상자', {}).get('setValues') == 1 and ops.get('메시지', {}).get('setValues') == 1, ops.get('업무'))
    tasks_after = json.loads(env.ctx.eval('JSON.stringify(readTable_("TASKS"))'))
    tgt_after = json.loads(env.ctx.eval('JSON.stringify(readTable_("TARGETS"))'))
    msg_after = json.loads(env.ctx.eval('JSON.stringify(readTable_("MESSAGES"))'))
    check("task.create 저장 내용 동일: 업무 1행 · 대상자 2행 · 지시 메시지 1행(seq 1) · 응답 detail.task.id == taskId",
          any(t['id'] == mk['taskId'] and t['title'] == '시트 호출 시험' for t in tasks_after)
          and len([t for t in tgt_after if t['taskId'] == mk['taskId']]) == 2
          and len([m for m in msg_after if m['taskId'] == mk['taskId']]) == 1
          and mk['detail']['task']['id'] == mk['taskId'] and mk['task']['title'] == '시트 호출 시험')

    # --- 멱등(중복 clientMsgId) 유지 ---
    n_tasks_before = len(tasks_after)
    dup = env.ok('task.create', ta, title='시트 호출 시험', content='내용', targetIds=[p1['id'], o1['id']], clientMsgId='v179-ops-1')
    tasks_dup = json.loads(env.ctx.eval('JSON.stringify(readTable_("TASKS"))'))
    check("task.create 같은 clientMsgId 재요청 → duplicate:true · 같은 taskId · 업무 행 늘지 않음(멱등)",
          dup.get('duplicate') is True and dup['taskId'] == mk['taskId'] and len(tasks_dup) == n_tasks_before,
          (dup.get('duplicate'), dup.get('taskId'), len(tasks_dup)))
    mk2 = env.ok('task.create', ta, title='시트 호출 시험', content='내용2', targetIds=[p1['id']], clientMsgId='v179-ops-2')
    check("다른 clientMsgId 의 같은 제목 업무는 새로 만든다(taskId 다름)", mk2['taskId'] != mk['taskId'] and mk2.get('duplicate') is None)

    # --- file.thumbs 항목 격리 ---
    FAKE = base64.b64decode('/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8UHRofHh0aHBwgJC4nICIsIxwcKDcpLDAxNDQ0Hyc5PTgyPC4zNDL/wAALCAABAAEBAREA/8QAFAABAAAAAAAAAAAAAAAAAAAACf/EABQQAQAAAAAAAAAAAAAAAAAAAAD/2gAIAQEAAD8AVN//2Q==')

    def set_drive_thumb(drive_id, data=None, link=True):
        env.ctx.eval('(function(){var it=__env.items[%s]; if(!it) return false; it.thumbnailLink=%s; it.imageMediaMetadata={width:1600,height:1200}; return true;})()'
                     % (json.dumps(drive_id), json.dumps(('https://lh3.googleusercontent.com/drive-viewer/' + drive_id + '=s220') if link else '')))
        if data is not None:
            env.thumbs[drive_id] = data

    def drive_id_of(att_id):
        for r in json.loads(env.ctx.eval('JSON.stringify(readTable_("FILES"))')):
            if r['id'] == att_id:
                return r['driveId']
        raise AssertionError('FILES row not found ' + att_id)

    gmsg = env.ok('group.post', tp1, body='v1.8.0 썸네일 격리 시험', attachments=[], clientMsgId='v179-th-msg')['messageId']

    def upload_image(token, name, thumb=True):
        att = env.ok('upload.simple', token, taskId='group', messageId=gmsg,
                     file={'name': name, 'mime': 'image/jpeg', 'data': base64.b64encode(FAKE).decode('ascii')})['attachment']
        if thumb:
            set_drive_thumb(drive_id_of(att['id']), FAKE)
        return att['id']

    ia1 = upload_image(tp1, '사진_A.jpg', True)
    ia2 = upload_image(tp1, '사진_B.jpg', True)
    ia3 = upload_image(tp1, '썸네일없음.jpg', False)
    res = env.ok('file.thumbs', ta, attIds=[ia1, 'att_missing_zz', ia2, ia3, ia1], sz=512)
    items = {x['id']: x for x in res['thumbs']}
    check("file.thumbs 격리: 중복 id 합침(5→4) · 정상 2장 ok · 없는 파일 NOT_FOUND · 썸네일 없음 NO_THUMB — 전체 응답 성공",
          [x['id'] for x in res['thumbs']] == [ia1, 'att_missing_zz', ia2, ia3] and res.get('count') == 2
          and items[ia1].get('ok') is True and items[ia2].get('ok') is True
          and items['att_missing_zz'].get('code') == 'NOT_FOUND' and items[ia3].get('code') == 'NO_THUMB',
          (list(items.keys()), res.get('count')))
    r11 = env.call_raw('file.thumbs', ta, attIds=['att%02d' % i for i in range(11)], sz=512)
    check("file.thumbs 상한 10 초과 → BAD_REQUEST 그대로", r11.get('ok') is False and r11.get('code') == 'BAD_REQUEST', r11)

    # --- 채팅방 권한: Code.gs 실제 규칙 ---
    room = env.ok('room.create', tp1, type='group', name='교역자 비공개방', memberIds=[p2['id']])['room']
    rid = room['id']
    a_get = env.call_raw('group.get', ta, roomId=rid)
    a_poll = env.call_raw('group.poll', ta, roomId=rid)
    a_post = env.call_raw('group.post', ta, roomId=rid, body='관리자 글', clientMsgId='v179-perm-1')
    a_nlist = env.call_raw('notice.list', ta, roomId=rid)
    a_list_has = rid in [r['id'] for r in env.ok('rooms.list', ta)['rooms']]
    check("비회원(관리자 포함): 비공개방 group.get/poll/post·notice.list → FORBIDDEN · rooms.list 에 안 보임",
          all(r.get('ok') is False and r.get('code') == 'FORBIDDEN' for r in (a_get, a_poll, a_post, a_nlist)) and a_list_has is False,
          [(r.get('ok'), r.get('code')) for r in (a_get, a_poll, a_post, a_nlist)] + [a_list_has])
    a_upd = env.call_raw('room.update', ta, roomId=rid, name='관리자변경방')
    a_nc = env.call_raw('notice.create', ta, roomId=rid, title='공지', body='내용')
    check("관리자(isAdmin): 비회원 방이어도 room.update · notice.create 허용(서버가 멤버 여부를 따로 막지 않음)",
          a_upd.get('ok') is True and a_nc.get('ok') is True, (a_upd.get('code'), a_nc.get('code')))
    o_upd = env.call_raw('room.update', to1, roomId=rid, name='몰래방')
    o_nc = env.call_raw('notice.create', to1, roomId=rid, title='공지', body='내용')
    o_get = env.call_raw('group.get', to1, roomId=rid)
    check("비회원 일반 직원(비관리자): room.update·notice.create·group.get 모두 FORBIDDEN",
          all(r.get('ok') is False and r.get('code') == 'FORBIDDEN' for r in (o_upd, o_nc, o_get)))
    m_get = env.call_raw('group.get', tp2, roomId=rid)
    check("그 방 멤버(p2): group.get/vote 가능(ok)", m_get.get('ok') is True, m_get.get('code'))

    # =====================================================================
    # 리포트
    # =====================================================================
    passed = sum(1 for c in CHECKS if c['ok'])
    failed = len(CHECKS) - passed
    report = {'passed': passed, 'failed': failed, 'total': len(CHECKS), 'checks': CHECKS,
              'generated': {'timestamp': datetime.now().isoformat(timespec='seconds')}}
    (HERE / 'v179_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'\n=== v1.8.0 검증: {passed}/{len(CHECKS)} 통과, 실패 {failed} ===')
    return 0 if failed == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
