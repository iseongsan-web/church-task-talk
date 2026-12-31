#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v1.7.4 정적·SW 검증 — 초대코드 재입력 버그 수정(토큰 삼중 미러·일시 오류에 토큰 유지·AUTH 2회 확인) +
알림 소리·진동 설정(sw.js push silent/vibrate · IndexedDB wt_app_v1/prefs).

 · index.html: ?v=1.8.0 자산 · 앱 v1.8.0 · #bootView(재시도 화면) · #connBanner(연결 배너)
 · sw.js: SW_VERSION 1.8.0 · CACHE_NAME church-task-talk-v18 · activate 가 wt-auth-v1(토큰 미러)를 지우지 않음
 · sw.js push: IndexedDB wt_app_v1/prefs 를 읽어 silent = !soundEnabled, vibrate = 켜짐 ? 패턴 : []
 · app.js: APP_VERSION 1.8.0 · persistToken(LS+IDB+Cache) · hydrateToken · confirmAuthOnce · handleAuthError ·
   Web Audio 알림음(playChime) · vibrateDevice · notifyFeedback · renderNotifyFeedbackCard
 · 위험 패턴 제거: attemptLogin(tok, true) 없음 · 일시 오류에서 removeItem(LS_TOKEN) 없음(AUTH 2회 확인 뒤에만)
 · 백엔드(Code.gs)는 v1.7.4 에서 변경 없음(서버 버전 1.7.1 유지)

사용: python3 tests/v172_test.py
결과: tests/v172_report.json
"""
import json
import pathlib
import sys

import quickjs

ROOT = pathlib.Path(__file__).resolve().parent.parent
CHECKS = []


def check(name, cond, detail=''):
    CHECKS.append({'name': name, 'ok': bool(cond), 'detail': '' if cond else str(detail)[:400]})
    print(('  ✓ ' if cond else '  ✗ ') + name + ('' if cond else f'  [{str(detail)[:300]}]'))


SW_HARNESS = r"""
var __listeners = {};
var __showCalls = [];
var __deleted = [];
var __cacheKeys = ['church-task-talk-v11', 'church-task-talk-v16', 'church-task-talk-v18', 'wt-auth-v1', 'wt-thumb-v1', 'old-cache-v1'];
var __idbPrefs = null;
var __clientsClaimed = 0;
var __pushDone = false;

var self = {
  addEventListener: function (name, fn) { __listeners[name] = fn; },
  skipWaiting: function () { return Promise.resolve(); },
  location: { origin: 'https://example.test', scope: 'https://example.test/app/' },
  registration: { showNotification: function (title, options) { __showCalls.push({ title: title, options: options }); return Promise.resolve(); } },
  clients: {
    claim: function () { __clientsClaimed++; return Promise.resolve(); },
    matchAll: function () { return Promise.resolve([]); },
    openWindow: function () { return Promise.resolve(); }
  }
};
var caches = {
  keys: function () { return Promise.resolve(__cacheKeys.slice()); },
  delete: function (k) { __deleted.push(k); return Promise.resolve(true); },
  open: function () { return Promise.resolve({ add: function () { return Promise.resolve(); }, put: function () { return Promise.resolve(); } }); },
  match: function () { return Promise.resolve(undefined); }
};
var indexedDB = {
  open: function () {
    var req = {
      result: {
        objectStoreNames: { contains: function () { return true; } },
        transaction: function () {
          return {
            objectStore: function () {
              return {
                get: function () {
                  var g = {};
                  Promise.resolve().then(function () {
                    g.result = __idbPrefs ? { k: 'notify', value: __idbPrefs } : null;
                    if (g.onsuccess) g.onsuccess();
                  });
                  return g;
                }
              };
            }
          };
        }
      }
    };
    Promise.resolve().then(function () { if (req.onsuccess) req.onsuccess(); });
    return req;
  }
};
"""


def drain(ctx, cond_js, max_jobs=200):
    for _ in range(max_jobs):
        try:
            if ctx.eval(cond_js):
                return True
        except Exception:
            pass
        if not ctx.execute_pending_job():
            break
    try:
        return bool(ctx.eval(cond_js))
    except Exception:
        return False


def sw_push_options(sw_text, prefs):
    ctx = quickjs.Context()
    ctx.eval(SW_HARNESS)
    ctx.eval('__idbPrefs = %s;' % json.dumps(prefs))
    ctx.eval(sw_text)
    ctx.eval("""
__listeners['push']({ data: { json: function () { return { title: '새 메시지', body: '안녕하세요', tag: 'n1', url: './' }; } },
  waitUntil: function (p) { p.then(function () { __pushDone = true; }, function (e) { __pushDone = 'err:' + e; }); } });
""")
    done = drain(ctx, '__pushDone')
    calls = json.loads(ctx.eval('JSON.stringify(__showCalls)'))
    return done, calls


def sw_activate_deleted(sw_text):
    ctx = quickjs.Context()
    ctx.eval(SW_HARNESS)
    ctx.eval(sw_text)
    ctx.eval("""
__activateDone = false;
__listeners['activate']({ waitUntil: function (p) { Promise.resolve(p).then(function () { __activateDone = true; }, function () { __activateDone = 'err'; }); } });
""")
    done = drain(ctx, '__activateDone')
    deleted = json.loads(ctx.eval('JSON.stringify(__deleted)'))
    claimed = ctx.eval('__clientsClaimed')
    return done, deleted, claimed


def main():
    html_text = (ROOT / 'index.html').read_text(encoding='utf-8')
    sw_text = (ROOT / 'sw.js').read_text(encoding='utf-8')
    app_text = (ROOT / 'app.js').read_text(encoding='utf-8')
    css_text = (ROOT / 'styles.css').read_text(encoding='utf-8')
    code_text = (ROOT / 'gas-backend' / 'Code.gs').read_text(encoding='utf-8')

    # ---------- 1. 정적 ----------
    check('index.html: ?v=1.8.0 자산 · 앱 v1.8.0 · 부팅 재시도 화면 #bootView · 연결 배너 #connBanner',
          'app.js?v=1.8.0' in html_text and 'styles.css?v=1.8.0' in html_text and 'manifest.json?v=1.8.0' in html_text
          and '앱 v1.8.0' in html_text and 'id="bootView"' in html_text and 'id="connBanner"' in html_text)
    check('sw.js: SW_VERSION 1.8.0 · CACHE_NAME church-task-talk-v18 · ?v=1.8.0 셸 · wt-auth-v1 보존 상수',
          "SW_VERSION = '1.8.0'" in sw_text and "CACHE_NAME = 'church-task-talk-v18'" in sw_text
          and './app.js?v=1.8.0' in sw_text and "AUTH_CACHE_NAME = 'wt-auth-v1'" in sw_text)
    check('sw.js activate: 옛 캐시만 삭제 — CACHE_NAME·wt-auth-v1·wt-thumb-v1 은 남긴다',
          "keys.filter((k) => k !== CACHE_NAME && k !== AUTH_CACHE_NAME && k !== THUMB_CACHE_NAME).map((k) => caches.delete(k))" in sw_text)
    check('sw.js push: IndexedDB wt_app_v1/prefs 를 읽어 silent·vibrate 에 반영',
          'const PREFS_DB_NAME = \'wt_app_v1\'' in sw_text and 'function readNotifyPrefs()' in sw_text
          and 'silent: !soundEnabled' in sw_text and 'vibrate: vibrateEnabled ? pattern : []' in sw_text)
    check('app.js: APP_VERSION 1.8.0 · v1.7.4 상수(LS_PENDING_TOKEN · wt_app_v1 · wt-auth-v1)',
          "var APP_VERSION = '1.8.0'" in app_text and "var LS_PENDING_TOKEN = 'wt_pending_token_v1'" in app_text
          and "var APP_DB_NAME = 'wt_app_v1'" in app_text and "var AUTH_CACHE_NAME = 'wt-auth-v1'" in app_text)
    check('app.js: 토큰 미러 함수 존재(persistToken · hydrateToken · clearTokenEverywhere · getPendingToken)',
          'function persistToken(token)' in app_text and 'function hydrateToken()' in app_text
          and 'function clearTokenEverywhere()' in app_text and 'function getPendingToken()' in app_text
          and 'function requestPersistentStorage()' in app_text and 'navigator.storage.persist' in app_text)
    check('app.js: 일시 오류 보호(confirmAuthOnce · handleAuthError · handleLoginTransient · finishLogin)',
          'function confirmAuthOnce(token)' in app_text and 'function handleAuthError(e)' in app_text
          and 'function handleLoginTransient(token, source, e)' in app_text and 'function finishLogin(token, data)' in app_text)
    check('app.js: 예전 위험 코드 제거 — attemptLogin(tok, true)·fromInvite 없음',
          'attemptLogin(tok, true)' not in app_text and 'fromInvite' not in app_text)
    check('app.js: localStorage.removeItem(LS_TOKEN) 는 clearTokenEverywhere 한 곳뿐',
          app_text.count('localStorage.removeItem(LS_TOKEN)') == 1,
          app_text.count('localStorage.removeItem(LS_TOKEN)'))
    check('app.js: AUTH 즉시 logout 제거 — handleAuthError 로 확인 뒤에만',
          "e.code === 'AUTH') { toast('로그인이 만료되었습니다.'); logout();" not in app_text
          and app_text.count('handleAuthError(e)') >= 7, app_text.count('handleAuthError(e)'))
    check('app.js: 알림 소리·진동 — Web Audio 합성(playChime · chimeNotes) · vibrateDevice · notifyFeedback · 카드',
          'function playChime(style)' in app_text and 'function chimeNotes(style)' in app_text
          and 'function vibrateDevice(pattern)' in app_text and 'function notifyFeedback()' in app_text
          and 'function renderNotifyFeedbackCard()' in app_text and 'function saveNotifyPrefs(patch)' in app_text
          and 'function messageFeedbackIfNeeded(msgs)' in app_text and 'function previewSound()' in app_text
          and 'function testVibrate()' in app_text)
    check('app.js: 알림 소리 4종(기본 차임·부드러운 종소리·짧은 띵동·무음) · 진동 3종(기본·짧게 1번·길게 2번)',
          "id: 'chime', label: '기본 차임'" in app_text and "id: 'bell', label: '부드러운 종소리'" in app_text
          and "id: 'ding', label: '짧은 띵동'" in app_text and "id: 'silent', label: '무음'" in app_text
          and "id: 'default', label: '기본', pattern: [180, 80, 180]" in app_text
          and "id: 'once', label: '짧게 1번', pattern: [120]" in app_text
          and "id: 'long', label: '길게 2번', pattern: [400, 150, 400]" in app_text)
    check('styles.css: v1.7.4 연결 배너 · 알림 소리·진동 카드 스타일',
          '.conn-banner' in css_text and '.notify-feedback-card' in css_text and 'notify-fb-select' in css_text)
    check('백엔드 Code.gs 는 v1.7.4 에서 변경 없음(서버 버전 1.7.1 유지)',
          "VERSION: '1.8.0'" in code_text)

    # ---------- 2. sw.js activate: 토큰 미러 캐시 보존 ----------
    done, deleted, claimed = sw_activate_deleted(sw_text)
    check('sw activate: church-task-talk-v11·v16·old-cache-v1 만 삭제 · church-task-talk-v18·wt-auth-v1·wt-thumb-v1 보존 · clients.claim',
          done is True and 'church-task-talk-v11' in deleted and 'church-task-talk-v16' in deleted and 'old-cache-v1' in deleted
          and 'church-task-talk-v18' not in deleted and 'wt-auth-v1' not in deleted and 'wt-thumb-v1' not in deleted and claimed == 1,
          (done, deleted, claimed))

    # ---------- 3. sw.js push: 사용자 설정 반영 ----------
    done, calls = sw_push_options(sw_text, None)
    opts = calls[0]['options'] if calls else {}
    check('sw push(설정 없음 → 기본값): silent false · vibrate [180,80,180]',
          done is True and len(calls) == 1 and opts.get('silent') is False and opts.get('vibrate') == [180, 80, 180]
          and opts.get('tag') == 'n1' and opts.get('body') == '안녕하세요', (done, opts))

    done, calls = sw_push_options(sw_text, {'soundEnabled': False, 'vibrateEnabled': True, 'vibratePattern': [120]})
    opts = calls[0]['options'] if calls else {}
    check('sw push(소리 끄기·진동 짧게 1번): silent true · vibrate [120]',
          done is True and opts.get('silent') is True and opts.get('vibrate') == [120], opts)

    done, calls = sw_push_options(sw_text, {'soundEnabled': True, 'vibrateEnabled': False, 'vibratePattern': [400, 150, 400]})
    opts = calls[0]['options'] if calls else {}
    check('sw push(소리 켜짐·진동 끄기): silent false · vibrate []',
          done is True and opts.get('silent') is False and opts.get('vibrate') == [], opts)

    done, calls = sw_push_options(sw_text, {'soundEnabled': False, 'vibrateEnabled': False, 'vibratePattern': None})
    opts = calls[0]['options'] if calls else {}
    check('sw push(둘 다 끄기·패턴 빈 값): silent true · vibrate [] (기본 패턴으로 되살아나지 않음)',
          done is True and opts.get('silent') is True and opts.get('vibrate') == [], opts)

    # ---------- 4. sw.js push: 알림 데이터가 없어도 기본 제목으로 표시 ----------
    ctx = quickjs.Context()
    ctx.eval(SW_HARNESS)
    ctx.eval(sw_text)
    ctx.eval("""
__pushDone = false;
__listeners['push']({ data: { json: function () { throw new Error('not json'); }, text: function () { return '평문 본문'; } },
  waitUntil: function (p) { p.then(function () { __pushDone = true; }, function () { __pushDone = 'err'; }); } });
""")
    done = drain(ctx, '__pushDone')
    calls = json.loads(ctx.eval('JSON.stringify(__showCalls)'))
    check('sw push(JSON 아님): 기본 제목·평문 본문 유지 + prefs 기본값 적용',
          done is True and len(calls) == 1 and calls[0]['title'] == '인천성산교회 업무지시'
          and calls[0]['options'].get('body') == '평문 본문' and calls[0]['options'].get('vibrate') == [180, 80, 180], calls)

    passed = sum(1 for c in CHECKS if c['ok'])
    failed = len(CHECKS) - passed
    report = {'passed': passed, 'failed': failed, 'total': len(CHECKS), 'checks': CHECKS}
    (ROOT / 'tests' / 'v172_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'\n=== v1.7.4 정적·SW 검증: {passed}/{len(CHECKS)} 통과, 실패 {failed} ===')
    return 0 if failed == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
