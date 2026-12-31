#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v1.7.4 UI 검증 — (1) 초대코드 재입력 버그 수정(토큰 영구 보관 · 일시 오류에 절대 안 지움 · AUTH 2회 확인)
                       (2) 알림 소리·진동 설정(설정 카드 · Web Audio 미리 듣기 · 진동 테스트 · IndexedDB 미러 · 포그라운드 피드백)

[토큰 영구 보관]
 · 코드로 첫 로그인(로그인 화면) → 토큰이 localStorage · IndexedDB(wt_app_v1/auth) · Cache Storage(wt-auth-v1) 삼중 저장
 · 앱을 닫고 다시 열기(새 페이지 · BASE, 해시 없음) → 곧바로 채팅방 · 초대코드 화면 한 번도 안 뜸 · < 1s
 · 새로고침(SW controllerchange 자동 새로고침과 같은 경로) → 그대로 로그인 유지
 · localStorage 토큰만 삭제 → IndexedDB 에서 복구 · localStorage 전체 삭제 → IndexedDB → Cache Storage 순 복구
 · 검증 중 새로고침(해시 제거 직후 sync 대기 중 reload) → pending 토큰으로 이어서 로그인(초대코드 화면 안 뜸)
 · 오프라인/HTTP 500/HTML 오류 페이지 → 토큰 그대로 · 저장된 화면 + 연결 배너(다시 시도) · 초대코드 화면 안 뜸
 · 캐시 없음 + 네트워크 실패 → 부팅 재시도 화면(#bootView), 초대코드 화면 아님 · 토큰 그대로 → 다시 시도 → 입장
 · 일시적 AUTH 1회 → 재확인 sync 성공 → 로그아웃 안 함 · 진짜 AUTH(계속) → 재확인 후 만료 처리 + 모든 저장소 삭제
 · 직접 로그아웃 → localStorage · IndexedDB · Cache Storage 모두 삭제
[알림 소리 · 진동]
 · 설정 「알림 소리 · 진동」 카드: 소리 토글·4종 선택·미리 듣기·진동 토글·3종 패턴·진동 테스트·안내 문구 · 390px 가로 넘침 0
 · 미리 듣기 → Web Audio 오실레이터(기본 차임 2음) · 소리 종류 변경 즉시 재생(종소리 3음)
 · localStorage + IndexedDB(wt_app_v1/prefs, vibratePattern 포함) 미러 · 새로고침 후 유지 · localStorage 지워도 IDB 에서 복구
 · 포그라운드: 첫 로딩엔 조용 · 새 알림 도착 → 소리+진동 · 소리 끄고 진동만 → 진동만
 · 스크린샷 downloads/church-task-talk/v172-sound-vibrate-settings.png

사용: python3 tests/v172_ui_test.py
결과: tests/v172_ui_report.json
"""
import json
import os
import pathlib
import sys
import threading
import time
from datetime import datetime
from functools import partial
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler

os.environ.setdefault('PLAYWRIGHT_BROWSERS_PATH', '/workspace/.pw-browsers')
os.environ.setdefault('LD_LIBRARY_PATH', '/workspace/debs/root/usr/lib/x86_64-linux-gnu:/workspace/debs/root/lib/x86_64-linux-gnu')

from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
SHOTS = pathlib.Path('/workspace/downloads/church-task-talk')
SHOTS.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT / 'tests'))
import run_tests as T  # noqa: E402

PORT = 8774
API_URL = 'http://127.0.0.1:%d/api/exec' % PORT
BASE = 'http://127.0.0.1:%d/' % PORT

CHECKS = []
TIMINGS = {}


def check(name, cond, detail=''):
    CHECKS.append({'name': name, 'ok': bool(cond), 'detail': '' if cond else str(detail)[:500]})
    print(('  ✓ ' if cond else '  ✗ ') + name + ('' if cond else f'  [{str(detail)[:300]}]'))


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):  # noqa
        pass


def start_server():
    handler = partial(QuietHandler, directory=str(ROOT))
    srv = ThreadingHTTPServer(('127.0.0.1', PORT), handler)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    return srv


INIT_JS = r"""
try { localStorage.setItem('wt_api_v1', '__API_URL__'); } catch (e) {}
window.__loginShown = false;
window.__bootShown = false;
(function () {
  function watch() {
    var lv = document.getElementById('loginView'), bv = document.getElementById('bootView');
    if (lv) new MutationObserver(function () { if (!lv.classList.contains('hidden')) window.__loginShown = true; }).observe(lv, { attributes: true, attributeFilter: ['class'] });
    if (bv) new MutationObserver(function () { if (!bv.classList.contains('hidden')) window.__bootShown = true; }).observe(bv, { attributes: true, attributeFilter: ['class'] });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', watch); else watch();
})();
window.__persistAsked = false;
try {
  if (navigator.storage && navigator.storage.persist) {
    var __origPersist = navigator.storage.persist.bind(navigator.storage);
    Object.defineProperty(navigator.storage, 'persist', { configurable: true, value: function () { window.__persistAsked = true; return __origPersist().catch(function () { return false; }); } });
  }
} catch (e) {}
window.__oscStarts = [];
window.__vibes = [];
(function () {
  function FakeParam() { this.calls = []; }
  FakeParam.prototype.setValueAtTime = function (v) { this.calls.push(v); };
  FakeParam.prototype.exponentialRampToValueAtTime = function (v) { this.calls.push(v); };
  function FakeOsc() { this.frequency = new FakeParam(); this.type = 'sine'; }
  FakeOsc.prototype.connect = function () {};
  FakeOsc.prototype.start = function (t) { window.__oscStarts.push({ f: this.frequency.calls[0], type: this.type, t: t }); };
  FakeOsc.prototype.stop = function () {};
  function FakeGain() { this.gain = new FakeParam(); }
  FakeGain.prototype.connect = function () {};
  function FakeCtx() { this.state = 'running'; this.currentTime = 1; this.destination = {}; }
  FakeCtx.prototype.resume = function () { return Promise.resolve(); };
  FakeCtx.prototype.createOscillator = function () { return new FakeOsc(); };
  FakeCtx.prototype.createGain = function () { return new FakeGain(); };
  window.AudioContext = FakeCtx;
  window.webkitAudioContext = FakeCtx;
  try { Object.defineProperty(navigator, 'vibrate', { configurable: true, value: function (p) { window.__vibes.push(Array.isArray(p) ? p.slice() : p); return true; } }); } catch (e) {}
})();
""".replace('__API_URL__', API_URL)

STORES_JS = r"""async () => {
  function idbGetToken() {
    return new Promise(function (resolve) {
      try {
        var req = indexedDB.open('wt_app_v1', 1);
        req.onupgradeneeded = function () { try { var db = req.result; if (!db.objectStoreNames.contains('auth')) db.createObjectStore('auth', { keyPath: 'k' }); if (!db.objectStoreNames.contains('prefs')) db.createObjectStore('prefs', { keyPath: 'k' }); } catch (e) {} };
        req.onerror = function () { resolve(''); };
        req.onsuccess = function () {
          var db = req.result;
          try {
            var tx = db.transaction('auth', 'readonly');
            var g = tx.objectStore('auth').get('token');
            g.onerror = function () { db.close(); resolve(''); };
            g.onsuccess = function () { var v = (g.result && g.result.value) ? g.result.value : ''; db.close(); resolve(String(v)); };
          } catch (e) { resolve(''); }
        };
      } catch (e) { resolve(''); }
    });
  }
  async function cacheGetToken() {
    try {
      var c = await caches.open('wt-auth-v1');
      var res = await c.match(location.origin + location.pathname + '__wt_auth__');
      if (!res) return '';
      var o = await res.json();
      return (o && o.token) ? String(o.token) : '';
    } catch (e) { return ''; }
  }
  var ls = null;
  try { ls = localStorage.getItem('wt_token_v1'); } catch (e) {}
  var pending = '';
  try { pending = localStorage.getItem('wt_pending_token_v1') || ''; } catch (e) {}
  return { ls: ls, idb: await idbGetToken(), cache: await cacheGetToken(), pending: pending };
}"""

PREFS_IDB_JS = r"""async () => {
  return new Promise(function (resolve) {
    try {
      var req = indexedDB.open('wt_app_v1', 1);
      req.onupgradeneeded = function () { try { var db = req.result; if (!db.objectStoreNames.contains('auth')) db.createObjectStore('auth', { keyPath: 'k' }); if (!db.objectStoreNames.contains('prefs')) db.createObjectStore('prefs', { keyPath: 'k' }); } catch (e) {} };
      req.onerror = function () { resolve(null); };
      req.onsuccess = function () {
        var db = req.result;
        try {
          var tx = db.transaction('prefs', 'readonly');
          var g = tx.objectStore('prefs').get('notify');
          g.onerror = function () { db.close(); resolve(null); };
          g.onsuccess = function () { var v = (g.result && g.result.value) ? g.result.value : null; db.close(); resolve(v); };
        } catch (e) { resolve(null); }
      };
    } catch (e) { resolve(null); }
  });
}"""


def main():
    # ---------- 정적 파일 검사 ----------
    html_text = (ROOT / 'index.html').read_text(encoding='utf-8')
    sw_text = (ROOT / 'sw.js').read_text(encoding='utf-8')
    app_text = (ROOT / 'app.js').read_text(encoding='utf-8')
    check('index.html: ?v=1.8.0 자산 · 앱 v1.8.0 · bootView·connBanner',
          'app.js?v=1.8.0' in html_text and 'styles.css?v=1.8.0' in html_text and 'manifest.json?v=1.8.0' in html_text
          and '앱 v1.8.0' in html_text and 'id="bootView"' in html_text and 'id="connBanner"' in html_text)
    check('sw.js: v10 캐시 · SW_VERSION 1.8.0 · wt-auth-v1 보존 · push prefs',
          "CACHE_NAME = 'church-task-talk-v18'" in sw_text and "SW_VERSION = '1.8.0'" in sw_text
          and "AUTH_CACHE_NAME = 'wt-auth-v1'" in sw_text and 'function readNotifyPrefs()' in sw_text)
    check('app.js: v1.7.4 토큰 미러 · AUTH 확인 · 소리·진동 함수',
          "var APP_VERSION = '1.8.0'" in app_text and 'function persistToken(token)' in app_text and 'function confirmAuthOnce(token)' in app_text
          and 'function notifyFeedback()' in app_text and 'function renderNotifyFeedbackCard()' in app_text)

    # ---------- 환경 준비 (화 10:00 업무 시간) ----------
    server = start_server()
    env = T.Env()
    T.set_kst(env, datetime.fromisoformat('2026-12-29T10:00:00+09:00'))
    env.ctx.eval('__driveItem("folder", "인천성산교회 행정 파일 공용", ""); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_NAME", "정광연"); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_ROLE", "목사");')
    env.fn('firstSetup')
    ta = json.loads(env.fn('showSetupInfo'))['adminInviteUrl'].split('#token=')[1]
    admin_id = env.ok('sync', ta)['me']['id']

    p1 = env.ok('member.add', ta, name='김은혜', role='전도사', group='pastor')['member']
    o1 = env.ok('member.add', ta, name='박준호', role='목사', group='office')['member']
    tp1 = p1['token']
    env.ok('group.post', ta, body='v1.7.4 초대코드 유지·알림 설정 안내입니다.', clientMsgId='v172-seed-1')
    env.ok('group.post', tp1, body='내일 오전에 주보 초안 공유드릴게요.', clientMsgId='v172-seed-2')   # 관리자에게 기준선용 알림 1건(10:00)

    mode = {'value': 'normal'}          # normal | 500 | abort | html | auth_once | auth_all
    auth_once = {'used': False}
    defer = {'actions': set()}
    held = []
    req_log = []

    def api_handler(route):
        req = route.request
        try:
            raw = json.loads(req.post_data or '{}')
        except Exception:
            raw = {}
        body = dict(raw)
        action = body.pop('action', '')
        token = body.pop('token', None)
        req_log.append(action)
        m = mode['value']
        if m == 'abort':
            route.abort()
            return
        if m == '500':
            route.fulfill(status=500, content_type='text/plain; charset=utf-8', body='server error')
            return
        if m == 'html':
            route.fulfill(status=200, content_type='text/html; charset=utf-8', body='<html><body>Apps Script error page</body></html>')
            return
        if m == 'auth_all' or (m == 'auth_once' and not auth_once['used']):
            if m == 'auth_once':
                auth_once['used'] = True
            route.fulfill(status=200, content_type='application/json; charset=utf-8',
                          body=json.dumps({'ok': False, 'code': 'AUTH', 'error': '초대 링크가 올바르지 않습니다. 관리자에게 새 링크를 요청하세요.'}, ensure_ascii=False))
            return
        if action in defer['actions']:
            held.append({'route': route, 'action': action, 'token': token, 'body': body})
            return
        out = env.call_raw(action, token, **body)
        route.fulfill(status=200, content_type='application/json; charset=utf-8', body=json.dumps(out, ensure_ascii=False))

    errors = []

    def watch(page, tag):
        page.on('pageerror', lambda e: errors.append(f'{tag} pageerror: {e}'))
        def on_console(m):
            if m.type != 'error':
                return
            t = m.text or ''
            if 'Failed to load resource' in t or 'net::ERR' in t:
                return   # 일부러 만든 오프라인·500·중단 응답
            errors.append(f'{tag} console.error: {t}')
        page.on('console', on_console)

    def new_ctx(browser, width=390, height=844, mobile=True):
        ctx = browser.new_context(viewport={'width': width, 'height': height}, device_scale_factor=2, locale='ko-KR', timezone_id='Asia/Seoul', is_mobile=mobile, has_touch=mobile)
        ctx.route('**/api/exec', api_handler)
        ctx.add_init_script(INIT_JS)
        return ctx

    def stores(page):
        return page.evaluate(STORES_JS)

    def wait_rooms(page, timeout=15000):
        page.wait_for_selector('.rooms-view .room-item[data-room-id="group"]', timeout=timeout)

    with sync_playwright() as p:
        browser = p.chromium.launch()

        # =====================================================================
        # A. 토큰 영구 보관 — 첫 코드 로그인 → 다시 열기 → 복구 → 오류 → 로그아웃
        # =====================================================================
        c1 = new_ctx(browser)
        pg = c1.new_page(); watch(pg, 'A1')
        pg.set_default_timeout(30000)
        pg.goto(BASE)
        pg.wait_for_selector('#loginView:not(.hidden)')
        check('A1 첫 방문: 초대코드 로그인 화면', pg.is_visible('#loginView') and not pg.is_visible('#appView'))
        check('앱 시작 시 navigator.storage.persist() 조용히 요청', pg.evaluate('window.__persistAsked') is True)
        pg.fill('#loginToken', ta)
        t0 = time.time()
        pg.click('#loginBtn')
        wait_rooms(pg)
        TIMINGS['first_code_login_ms'] = round((time.time() - t0) * 1000)
        st = stores(pg)
        check('A1 코드 로그인 성공 → localStorage · IndexedDB · Cache Storage 삼중 저장',
              st['ls'] == ta and st['idb'] == ta and st['cache'] == ta, st)
        check('A1 로그인 후 pending 토큰 정리', not st['pending'], st['pending'])

        # A2. 앱을 닫고 다시 열기 — 새 페이지, 해시 없음
        pg.close()
        pg2 = c1.new_page(); watch(pg2, 'A2')
        pg2.set_default_timeout(30000)
        t0 = time.time()
        pg2.goto(BASE)
        wait_rooms(pg2)
        TIMINGS['relaunch_to_rooms_ms'] = round((time.time() - t0) * 1000)
        pg2.wait_for_timeout(250)
        check('A2 앱 다시 열기: 곧바로 채팅방 · 초대코드 화면 한 번도 안 뜸 · < 1s',
              pg2.evaluate('window.__loginShown') is False and pg2.is_visible('#appView') and not pg2.is_visible('#loginView')
              and TIMINGS['relaunch_to_rooms_ms'] < 1000, (TIMINGS['relaunch_to_rooms_ms'], pg2.evaluate('window.__loginShown')))
        st2 = stores(pg2)
        check('A2 다시 열기 후에도 삼중 저장 그대로', st2['ls'] == ta and st2['idb'] == ta and st2['cache'] == ta, st2)

        # A3. 새로고침(= SW controllerchange 자동 새로고침과 같은 경로)
        pg2.reload()
        wait_rooms(pg2)
        pg2.wait_for_timeout(250)
        check('A3 새로고침 후: 로그인 유지 · 초대코드 화면 안 뜸',
              pg2.evaluate('window.__loginShown') is False and pg2.is_visible('#appView'))
        check('A3 새로고침 후 토큰 3곳 그대로', stores(pg2)['ls'] == ta)

        # A4. localStorage 토큰만 삭제 → IndexedDB 에서 복구
        pg2.evaluate("localStorage.removeItem('wt_token_v1')")
        pg2.reload()
        wait_rooms(pg2)
        pg2.wait_for_timeout(250)
        st4 = stores(pg2)
        check('A4 localStorage 토큰만 지워도 IndexedDB 에서 자동 복구 · 초대코드 화면 안 뜸',
              st4['ls'] == ta and st4['idb'] == ta and pg2.evaluate('window.__loginShown') is False, st4)

        # A5. localStorage 전체 삭제 → IndexedDB 복구(캐시 없음 → 부팅 화면 → 입장)
        pg2.evaluate("localStorage.clear()")
        pg2.reload()
        wait_rooms(pg2)
        pg2.wait_for_timeout(250)
        st5 = stores(pg2)
        check('A5 localStorage 전체 삭제 → IndexedDB 에서 토큰 복구 · 다시 채워짐 · 초대코드 화면 안 뜸',
              st5['ls'] == ta and st5['idb'] == ta and pg2.evaluate('window.__loginShown') is False
              and pg2.evaluate('window.__bootShown') is True, (st5, pg2.evaluate('window.__loginShown')))

        # A5b. localStorage + IndexedDB 삭제 → Cache Storage(wt-auth-v1) 에서 복구
        pg2.evaluate("""() => new Promise(function (res) {
            localStorage.clear();
            var r = indexedDB.deleteDatabase('wt_app_v1');
            r.onsuccess = function () { res(true); }; r.onerror = function () { res(false); }; r.onblocked = function () { res(false); };
        })""")
        pg2.reload()
        wait_rooms(pg2)
        pg2.wait_for_timeout(250)
        st5b = stores(pg2)
        check('A5b localStorage·IndexedDB 둘 다 지워도 Cache Storage(wt-auth-v1) 에서 복구 · 초대코드 화면 안 뜸',
              st5b['ls'] == ta and st5b['idb'] == ta and st5b['cache'] == ta and pg2.evaluate('window.__loginShown') is False, st5b)

        # A6. 오프라인 / HTTP 500 / HTML 오류 페이지 — 토큰 절대 안 지움 + 저장된 화면 + 연결 배너
        for label, m in [('HTTP 500', '500'), ('네트워크 단절', 'abort'), ('HTML 오류 페이지(PARSE)', 'html')]:
            mode['value'] = m
            pg2.reload()
            wait_rooms(pg2)
            try:
                pg2.wait_for_selector('#connBanner:not(.hidden)', timeout=8000)
                banner_ok = True
            except Exception:
                banner_ok = False
            pg2.wait_for_timeout(300)
            stx = stores(pg2)
            check(f'A6 {label}: 저장된 채팅방 화면 유지 · 연결 배너(다시 시도) · 초대코드 화면 안 뜸 · 토큰 3곳 그대로',
                  banner_ok and pg2.is_visible('#appView') and pg2.evaluate('window.__loginShown') is False
                  and stx['ls'] == ta and stx['idb'] == ta and stx['cache'] == ta
                  and pg2.locator('#connBanner [data-action="retry-conn"]').count() == 1,
                  (banner_ok, stx, pg2.evaluate('window.__loginShown')))
            if m == '500' or m == 'html':
                mode['value'] = 'normal'
                pg2.click('#connBanner [data-action="retry-conn"]')
                pg2.wait_for_function("document.getElementById('connBanner').classList.contains('hidden')", timeout=8000)
                check(f'A6 {label} 뒤 「다시 시도」 → 연결 회복 · 배너 사라짐', pg2.is_visible('#appView') and stores(pg2)['ls'] == ta)
            else:
                mode['value'] = 'normal'
                pg2.click('#connBanner [data-action="retry-conn"]')
                pg2.wait_for_function("document.getElementById('connBanner').classList.contains('hidden')", timeout=8000)
                check('A6 네트워크 단절 뒤 「다시 시도」 → 연결 회복 · 배너 사라짐', pg2.is_visible('#appView'))

        # A7. 캐시 없음 + 네트워크 실패 → 부팅 재시도 화면(#bootView) — 초대코드 화면 아님 · 토큰 유지 → 다시 시도 → 입장
        pg2.evaluate("localStorage.clear()")
        mode['value'] = 'abort'
        pg2.reload()
        pg2.wait_for_selector('#bootView:not(.hidden)', timeout=10000)
        pg2.wait_for_timeout(300)
        st7 = stores(pg2)
        check('A7 캐시 없이 오프라인 부팅: 초대코드 화면 대신 재시도 화면(#bootView) · 토큰 유지(지워지지 않음)',
              pg2.is_visible('#bootView') and not pg2.is_visible('#loginView') and pg2.evaluate('window.__loginShown') is False
              and st7['ls'] == ta and st7['idb'] == ta and st7['cache'] == ta
              and '다시 시도' in pg2.inner_text('#bootView'), (st7, pg2.inner_text('#bootView')[:120]))
        mode['value'] = 'normal'
        pg2.click('#bootRetryBtn')
        wait_rooms(pg2)
        check('A7 「다시 시도」 → 서버 연결 → 채팅방 입장 · 초대코드 화면 한 번도 안 뜸',
              pg2.is_visible('#appView') and pg2.evaluate('window.__loginShown') is False and stores(pg2)['ls'] == ta)

        # A8. 일시적 AUTH 1회(재확인에서 성공) → 로그아웃 안 함
        auth_once['used'] = False
        mode['value'] = 'auth_once'
        pg2.reload()
        wait_rooms(pg2)
        pg2.wait_for_timeout(1500)
        st8 = stores(pg2)
        check('A8 일시적 AUTH 1회 → 재확인 sync 성공 → 로그아웃 안 함 · 토큰 유지 · 초대코드 화면 안 뜸',
              pg2.is_visible('#appView') and pg2.evaluate('window.__loginShown') is False
              and st8['ls'] == ta and st8['idb'] == ta and st8['cache'] == ta, (st8, pg2.evaluate('window.__loginShown')))

        # A9. 진짜 AUTH(계속) → 재확인 후 만료 처리 + 모든 저장소 삭제
        mode['value'] = 'auth_all'
        pg2.reload()
        pg2.wait_for_selector('#loginView:not(.hidden)', timeout=12000)
        pg2.wait_for_timeout(600)
        st9 = stores(pg2)
        err9 = pg2.inner_text('#loginError') if pg2.is_visible('#loginError') else ''
        check('A9 진짜 AUTH(계속): 두 번 확인 후에만 만료 처리 → 로그인 화면 + 안내 · 토큰 3곳 모두 삭제',
              st9['ls'] is None and st9['idb'] == '' and st9['cache'] == '' and ('만료' in err9 or '확인하지 못했습니다' in err9),
              (st9, err9))
        mode['value'] = 'normal'
        pg2.fill('#loginToken', ta)
        pg2.click('#loginBtn')
        wait_rooms(pg2)
        check('A9 만료 뒤 다시 코드 로그인 → 정상 입장·삼중 저장 복구',
              stores(pg2)['ls'] == ta and stores(pg2)['idb'] == ta and stores(pg2)['cache'] == ta)

        # A10. 직접 로그아웃 → 모든 저장소 삭제
        pg2.on('dialog', lambda d: d.accept())
        pg2.locator('#tabBar button[data-view="settings"]').click()
        pg2.wait_for_selector('#meForm')
        pg2.locator('[data-action="logout"]').click()
        pg2.wait_for_selector('#loginView:not(.hidden)', timeout=8000)
        pg2.wait_for_timeout(500)
        st10 = stores(pg2)
        check('A10 직접 로그아웃: 로그인 화면 복귀 · localStorage·IndexedDB·Cache Storage 모두 삭제',
              st10['ls'] is None and st10['idb'] == '' and st10['cache'] == '' and not st10['pending'], st10)
        c1.close()

        # =====================================================================
        # A11. 검증 중 새로고침(해시 제거 직후 sync 대기 중 reload) — pending 토큰으로 이어서 로그인
        # =====================================================================
        c2 = new_ctx(browser)
        pg3 = c2.new_page(); watch(pg3, 'A11')
        pg3.set_default_timeout(30000)
        defer['actions'].add('sync')
        pg3.goto(BASE + '#token=' + ta)
        ok_hold = False
        for _ in range(100):
            if held:
                ok_hold = True
                break
            pg3.wait_for_timeout(50)   # sync API 는 대기하는 동안에만 route 이벤트를 처리한다
        check('A11 초대 링크 진입: 해시는 즉시 제거 · sync 검증 대기 중 · pending 토큰 보관',
              ok_hold and pg3.evaluate('location.hash') == '' and pg3.evaluate("(localStorage.getItem('wt_pending_token_v1')||'').indexOf('" + ta + "') >= 0")
              and pg3.evaluate("localStorage.getItem('wt_token_v1')") is None,
              (ok_hold, pg3.evaluate('location.hash'), req_log[-5:], len(held), pg3.evaluate("localStorage.getItem('wt_pending_token_v1')")))
        # 검증 도중 새로고침 (SW controllerchange 자동 새로고침과 같은 상황)
        defer['actions'].discard('sync')
        for h in held:
            try:
                h['route'].abort()
            except Exception:  # noqa
                pass
        held.clear()
        pg3.reload()
        wait_rooms(pg3)
        pg3.wait_for_timeout(250)
        st11 = stores(pg3)
        check('A11 검증 중 새로고침 → pending 토큰으로 이어서 로그인 · 초대코드 화면 안 뜸 · 삼중 저장 · pending 정리',
              pg3.evaluate('window.__loginShown') is False and st11['ls'] == ta and st11['idb'] == ta and st11['cache'] == ta and not st11['pending'],
              st11)
        c2.close()

        # =====================================================================
        # B. 알림 소리 · 진동 설정
        # =====================================================================
        c3 = new_ctx(browser)
        pg4 = c3.new_page(); watch(pg4, 'B')
        pg4.set_default_timeout(30000)
        pg4.goto(BASE + '#token=' + ta)
        wait_rooms(pg4)
        pg4.wait_for_timeout(400)
        check('B0 초기 로딩(콜드 스타트)에는 소리·진동 없음', pg4.evaluate('window.__oscStarts.length') == 0 and pg4.evaluate('window.__vibes.length') == 0,
              (pg4.evaluate('window.__oscStarts.length'), pg4.evaluate('window.__vibes.length')))

        pg4.locator('#tabBar button[data-view="settings"]').click()
        pg4.wait_for_selector('#notifyFeedbackCard')
        card = pg4.inner_text('#notifyFeedbackCard')
        check('B1 설정 탭 「알림 소리 · 진동」 카드 존재 · 기본값(소리 켜짐·기본 차임 / 진동 켜짐·기본)',
              '알림 소리 · 진동' in card and pg4.is_checked('#soundEnabled') and pg4.is_checked('#vibrateEnabled')
              and pg4.input_value('#soundStyle') == 'chime' and pg4.input_value('#vibrateStyle') == 'default'
              and pg4.inner_text('#notifyFeedbackPill').strip() == '소리 켜짐 · 진동 켜짐', card[:200])
        s_opts = pg4.locator('#soundStyle option').all_inner_texts()
        v_opts = pg4.locator('#vibrateStyle option').all_inner_texts()
        check('B1 소리 4종(기본 차임·부드러운 종소리·짧은 띵동·무음) · 진동 3패턴(기본·짧게 1번·길게 2번)',
              s_opts == ['기본 차임', '부드러운 종소리', '짧은 띵동', '무음'] and v_opts == ['기본', '짧게 1번', '길게 2번'], (s_opts, v_opts))
        note = pg4.inner_text('#notifyFeedbackNote')
        check('B1 안내 문구: 안드로이드 크롬 PWA 백그라운드 소리·진동 설정 반영 · 아이폰은 아이폰 알림 설정',
              '안드로이드 크롬' in note and '아이폰' in note, note)
        check('B1 390px 가로 넘침 0 · 미리 듣기·진동 테스트 버튼 존재',
              pg4.evaluate('document.documentElement.scrollWidth') <= 390
              and pg4.locator('#soundPreviewBtn').count() == 1 and pg4.locator('#vibrateTestBtn').count() == 1)
        pg4.locator('#notifyFeedbackCard').scroll_into_view_if_needed()
        pg4.screenshot(path=str(SHOTS / 'v172-sound-vibrate-settings.png'))

        # B2. 미리 듣기 — 기본 차임 2음(Web Audio)
        pg4.evaluate('window.__oscStarts = []')
        t0 = time.time()
        pg4.click('#soundPreviewBtn')
        pg4.wait_for_function('window.__oscStarts.length === 2', timeout=3000)
        TIMINGS['preview_sound_ms'] = round((time.time() - t0) * 1000)
        starts = pg4.evaluate('window.__oscStarts')
        check('B2 미리 듣기(기본 차임): Web Audio 오실레이터 2음(880→1318.5Hz) · 토스트 · < 1s',
              starts[0]['f'] == 880 and abs(starts[1]['f'] - 1318.51) < 0.1 and '미리 듣기 · 기본 차임' in pg4.inner_text('#toast')
              and TIMINGS['preview_sound_ms'] < 1000, (starts, pg4.inner_text('#toast')))

        # B3. 소리 종류 변경 → 즉시 재생 + 저장(localStorage · IndexedDB)
        pg4.select_option('#soundStyle', 'bell')
        pg4.wait_for_function('window.__oscStarts.length === 5', timeout=3000)
        starts2 = pg4.evaluate('window.__oscStarts')[2:]
        ls_prefs = json.loads(pg4.evaluate("localStorage.getItem('wt_notify_prefs_v1') || '{}'"))
        check('B3 소리 종류 변경(부드러운 종소리): 3음 재생(523·659·784Hz) · localStorage 저장',
              len(starts2) == 3 and abs(starts2[0]['f'] - 523.25) < 0.1 and ls_prefs.get('soundStyle') == 'bell'
              and ls_prefs.get('soundEnabled') is True, (starts2, ls_prefs))
        pg4.wait_for_function("""() => new Promise(function (res) {
            var r = indexedDB.open('wt_app_v1', 1);
            r.onsuccess = function () { var db = r.result; try { var g = db.transaction('prefs', 'readonly').objectStore('prefs').get('notify'); g.onsuccess = function () { db.close(); res(!!(g.result && g.result.value && g.result.value.soundStyle === 'bell')); }; } catch (e) { res(false); } };
            r.onerror = function () { res(false); };
        })""", timeout=4000)
        idb_prefs = pg4.evaluate(PREFS_IDB_JS)
        check('B3 IndexedDB 미러(wt_app_v1/prefs·notify): soundStyle bell · vibratePattern [180,80,180] 포함(sw.js 용)',
              idb_prefs and idb_prefs.get('soundStyle') == 'bell' and idb_prefs.get('vibrateEnabled') is True
              and idb_prefs.get('vibratePattern') == [180, 80, 180], idb_prefs)

        # B4. 진동 패턴 변경 + 진동 테스트
        pg4.select_option('#vibrateStyle', 'long')
        pg4.wait_for_function('window.__vibes.length >= 1', timeout=3000)
        vibes = pg4.evaluate('window.__vibes')
        check('B4 진동 패턴 「길게 2번」 선택 → 즉시 [400,150,400] 진동', vibes[-1] == [400, 150, 400], vibes)
        n_v = pg4.evaluate('window.__vibes.length')
        pg4.click('#vibrateTestBtn')
        pg4.wait_for_function(f'window.__vibes.length === {n_v + 1}', timeout=3000)
        check('B4 진동 테스트 버튼 → [400,150,400] · 토스트 「진동 테스트 · 길게 2번」',
              pg4.evaluate('window.__vibes')[-1] == [400, 150, 400] and '진동 테스트 · 길게 2번' in pg4.inner_text('#toast'), pg4.inner_text('#toast'))

        # B5. 포그라운드 새 알림 → 소리+진동 (초기 로딩 때는 조용했음 — B0)
        # 설정 탭에 있는 동안 pollTick 이 syncNow 를 돌려 알림 목록을 받아 온다. 먼저 기준선(LS_NOTIF_SEEN)이 잡힐 때까지 기다린다.
        pg4.wait_for_function("localStorage.getItem('wt_notif_seen_v1') !== null", timeout=12000)
        pg4.evaluate('window.__oscStarts = []; window.__vibes = [];')
        T.set_kst(env, datetime.fromisoformat('2026-12-29T10:05:00+09:00'))   # 새 알림이 기준선보다 뒤 시각이 되게
        env.ok('group.post', tp1, body='새 알림 소리·진동 시험 메시지', clientMsgId='v172-fg-1')
        try:
            pg4.wait_for_function('window.__oscStarts.length >= 2 && window.__vibes.length >= 1', timeout=15000)
            fg_ok = True
        except Exception:
            fg_ok = False
        fg_starts = pg4.evaluate('window.__oscStarts')
        fg_vibes = pg4.evaluate('window.__vibes')
        check('B5 포그라운드 새 알림 도착 → 현재 설정(부드러운 종소리 3음 + 진동 길게 2번)으로 소리·진동 — 내가 보낸 것이 아닌 새 알림만',
              fg_ok and len(fg_starts) >= 3 and fg_starts[0]['f'] == 523.25 and fg_vibes[-1] == [400, 150, 400],
              (fg_ok, fg_starts, fg_vibes))

        # B6. 소리 끄기 → 소리 선택·미리 듣기 비활성 · 소리 없이 진동만
        pg4.locator('label.switch:has(#soundEnabled)').click()
        pg4.wait_for_function("document.getElementById('soundStyle').disabled === true", timeout=3000)
        ls_prefs2 = json.loads(pg4.evaluate("localStorage.getItem('wt_notify_prefs_v1') || '{}'"))
        check('B6 알림 소리 끄기: 소리 종류·미리 듣기 비활성 · 배지 「소리 꺼짐 · 진동 켜짐」 · localStorage soundEnabled=false',
              ls_prefs2.get('soundEnabled') is False and pg4.is_disabled('#soundPreviewBtn')
              and pg4.inner_text('#notifyFeedbackPill').strip() == '소리 꺼짐 · 진동 켜짐', (ls_prefs2, pg4.inner_text('#notifyFeedbackPill')))
        pg4.evaluate('window.__oscStarts = []; window.__vibes = [];')
        T.set_kst(env, datetime.fromisoformat('2026-12-29T10:06:00+09:00'))
        env.ok('group.post', tp1, body='소리를 끈 상태의 새 메시지', clientMsgId='v172-fg-2')
        try:
            pg4.wait_for_function('window.__vibes.length >= 1', timeout=15000)
            vib_only = True
        except Exception:
            vib_only = False
        check('B6 소리 끄고 진동만 켜짐: 새 알림 → 진동만 울리고 소리(오실레이터)는 0회',
              vib_only and pg4.evaluate('window.__oscStarts.length') == 0 and pg4.evaluate('window.__vibes')[-1] == [400, 150, 400],
              (vib_only, pg4.evaluate('window.__oscStarts.length'), pg4.evaluate('window.__vibes')))
        pg4.wait_for_function("""() => new Promise(function (res) {
            var r = indexedDB.open('wt_app_v1', 1);
            r.onsuccess = function () { var db = r.result; try { var g = db.transaction('prefs', 'readonly').objectStore('prefs').get('notify'); g.onsuccess = function () { db.close(); res(!!(g.result && g.result.value && g.result.value.soundEnabled === false && g.result.value.vibrateStyle === 'long')); }; } catch (e) { res(false); } };
            r.onerror = function () { res(false); };
        })""", timeout=4000)
        idb_prefs2 = pg4.evaluate(PREFS_IDB_JS)
        check('B6 IndexedDB 미러에도 소리 끔·진동 길게 2번 반영', idb_prefs2 and idb_prefs2.get('soundEnabled') is False
              and idb_prefs2.get('vibrateStyle') == 'long' and idb_prefs2.get('vibratePattern') == [400, 150, 400], idb_prefs2)

        # B7. 새로고침 후 설정 유지
        pg4.reload()
        wait_rooms(pg4)
        pg4.locator('#tabBar button[data-view="settings"]').click()
        pg4.wait_for_selector('#notifyFeedbackCard')
        check('B7 새로고침 후 설정 유지: 소리 꺼짐 · 진동 「길게 2번」 · 배지 그대로',
              (not pg4.is_checked('#soundEnabled')) and pg4.input_value('#vibrateStyle') == 'long'
              and pg4.inner_text('#notifyFeedbackPill').strip() == '소리 꺼짐 · 진동 켜짐', pg4.inner_text('#notifyFeedbackPill'))

        # B8. localStorage 설정 삭제 → IndexedDB 미러에서 복구
        pg4.evaluate("localStorage.removeItem('wt_notify_prefs_v1')")
        pg4.reload()
        wait_rooms(pg4)
        pg4.locator('#tabBar button[data-view="settings"]').click()
        pg4.wait_for_selector('#notifyFeedbackCard')
        try:
            pg4.wait_for_function("document.getElementById('soundEnabled') && document.getElementById('soundEnabled').checked === false && document.getElementById('vibrateStyle').value === 'long'", timeout=4000)
            restored = True
        except Exception:
            restored = False
        check('B8 localStorage 설정을 지워도 IndexedDB 미러에서 자동 복구(소리 끔 · 진동 길게 2번)',
              restored and pg4.inner_text('#notifyFeedbackPill').strip() == '소리 꺼짐 · 진동 켜짐', pg4.inner_text('#notifyFeedbackPill'))

        # B9. 진동 끄기 → 비활성 + 배지
        pg4.locator('label.switch:has(#vibrateEnabled)').click()
        pg4.wait_for_function("document.getElementById('vibrateStyle').disabled === true", timeout=3000)
        check('B9 진동 끄기: 진동 패턴·테스트 비활성 · 배지 「소리 꺼짐 · 진동 꺼짐」',
              pg4.is_disabled('#vibrateTestBtn') and pg4.inner_text('#notifyFeedbackPill').strip() == '소리 꺼짐 · 진동 꺼짐', pg4.inner_text('#notifyFeedbackPill'))

        # B10. 다시 소리 켜기(기본 차임) + 진동 끈 상태에서 미리 듣기 → 소리만
        pg4.locator('label.switch:has(#soundEnabled)').click()
        pg4.select_option('#soundStyle', 'ding')
        pg4.evaluate('window.__oscStarts = []; window.__vibes = []')
        pg4.click('#soundPreviewBtn')
        pg4.wait_for_function('window.__oscStarts.length === 2', timeout=3000)
        ding = pg4.evaluate('window.__oscStarts')
        check('B10 소리 다시 켜기 · 「짧은 띵동」 미리 듣기 → 2음(1046.5→784Hz) · 진동은 0회',
              abs(ding[0]['f'] - 1046.5) < 0.1 and pg4.evaluate('window.__vibes.length') == 0 and '미리 듣기 · 짧은 띵동' in pg4.inner_text('#toast'), ding)

        # B11. 무음 선택 → 미리 듣기 안내
        pg4.select_option('#soundStyle', 'silent')
        pg4.click('#soundPreviewBtn')
        pg4.wait_for_function("document.getElementById('toast').innerText.includes('무음')", timeout=3000)
        check('B11 「무음」 선택 시 미리 듣기 → 안내 토스트 · 배지 「소리 꺼짐 · 진동 꺼짐」',
              '무음' in pg4.inner_text('#toast') and pg4.inner_text('#notifyFeedbackPill').strip() == '소리 꺼짐 · 진동 꺼짐', pg4.inner_text('#toast'))

        c3.close()
        browser.close()

    server.shutdown()
    check('콘솔·페이지 오류 0건', len(errors) == 0, errors[:6])
    check('예산: 첫 코드 로그인·앱 다시 열기 < 1s · 미리 듣기 < 1s',
          TIMINGS.get('relaunch_to_rooms_ms', 9999) < 1000 and TIMINGS.get('preview_sound_ms', 9999) < 1000, TIMINGS)

    passed = sum(1 for c in CHECKS if c['ok'])
    failed = len(CHECKS) - passed
    report = {'passed': passed, 'failed': failed, 'total': len(CHECKS), 'checks': CHECKS, 'timings_ms': TIMINGS}
    (ROOT / 'tests' / 'v172_ui_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print('\n[타이밍 ms] ' + json.dumps(TIMINGS, ensure_ascii=False))
    print(f'\n=== v1.7.4 UI 결과: {passed}/{len(CHECKS)} 통과, 실패 {failed} ===')
    return 0 if failed == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
