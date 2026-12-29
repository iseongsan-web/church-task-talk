#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v1.7.1 UI 검증 — 자동 업데이트(SW network-first·버전 표시)·빠른 지시 보내기·경량 sync·계정 전환 가드·PC/모바일 초대 UI.

 · index.html 자산 ?v=1.7.2 · sw.js v6 network-first/skipWaiting/clients.claim · register(updateViaCache:'none')
 · 새 워커 controllerchange → 한 번 자동 새로고침(30초 가드) · 화면 복귀 시 reg.update()
 · 버전 표시(상단 v1.7.1 · 설정 「앱 v1.7.2 · 서버 v1.7.1」 · 새 업무 화면 · 관리자 시스템 정보)
 · 빠른 지시 보내기: 버튼 즉시 「지시 보내는 중…」·중복 클릭 1회만·응답 detail 로 대화방 바로 열기(task.get 0회)·목록 즉시 반영
 · 지시 실패 시 작성 화면 유지·다시 보내기 · 소용량 첨부 task.get 없이 대화방 표시
 · 경량 sync: 폴링이 since 를 보내고, 다른 사람의 변경은 자동 반영 · 새로고침 버튼(전체 sync) · 화면 복귀 즉시 sync
 · 다른 계정 초대 링크: 확인 창(취소하면 유지·확인하면 전환)·잘못된 링크는 유지
 · 초대 UI: 카톡용 문구·링크 복사·초대 코드 복사·보기/직접 복사·공유하기 · 클립보드 차단 시 수동 복사 창 · a href=#token 없음
 · 데스크톱 1280×900 관리자 화면 캡처

사용: python3 tests/v150_ui_test.py
결과: tests/v150_ui_report.json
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

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
SHOTS = pathlib.Path('/workspace/downloads/church-task-talk')
SHOTS.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT / 'tests'))
import run_tests as T  # noqa: E402

PORT = 8769
BASE = f'http://127.0.0.1:{PORT}/'
API_URL = f'http://127.0.0.1:{PORT}/api/exec'
CHECKS = []


def check(name, cond, detail=''):
    CHECKS.append({'name': name, 'ok': bool(cond), 'detail': '' if cond else str(detail)})
    print(('  ✓ ' if cond else '  ✗ ') + name + ('' if cond else f'  [{str(detail)[:300]}]'))


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def start_server():
    handler = partial(QuietHandler, directory=str(ROOT))
    srv = ThreadingHTTPServer(('127.0.0.1', PORT), handler)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    return srv


CLIP_STUB = """
(function(){
  try {
    window.__clip = [];
    Object.defineProperty(navigator, 'clipboard', { configurable: true, value: {
      writeText: function(t){ window.__clip.push(String(t)); return Promise.resolve(); }
    }});
  } catch (e) {}
})();
"""

CLIP_BLOCKED = """
(function(){
  try {
    Object.defineProperty(navigator, 'clipboard', { configurable: true, value: {
      writeText: function(){ return Promise.reject(new Error('blocked')); }
    }});
  } catch (e) {}
  try { Document.prototype.execCommand = function(){ return false; }; } catch (e) {}
})();
"""

SHARE_STUB = """
(function(){
  try {
    Object.defineProperty(navigator, 'share', { configurable: true, value: function(d){ window.__share = d; return Promise.resolve(); } });
  } catch (e) {}
})();
"""

SW_WRAP = """
(function(){
  try {
    var sw = navigator.serviceWorker;
    if (sw && sw.register) {
      var orig = sw.register.bind(sw);
      window.__swRegCalls = [];
      sw.register = function(url, opts){ window.__swRegCalls.push({ url: String(url), opts: opts || null }); return orig(url, opts); };
    }
  } catch (e) {}
})();
"""


def main():
    start_server()
    env = T.Env()
    T.set_kst(env, datetime.fromisoformat('2026-12-29T10:00:00+09:00'))  # 화 10:00 (업무 시간)
    env.ctx.eval('__driveItem("folder", "인천성산교회 행정 파일 공용", ""); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_NAME", "테스트관리자"); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_ROLE", "목사");')
    env.fn('firstSetup')
    info = json.loads(env.fn('showSetupInfo'))
    admin_token = info['adminInviteUrl'].split('#token=')[1]
    a = env.ok('member.add', admin_token, name='김은혜', role='전도사')['member']
    b = env.ok('member.add', admin_token, name='박준호', role='목사')['member']
    env.ok('task.create', admin_token, title='기존 업무(동기화 시험용)', content='기존 업무 본문', targetIds=[a['id']])

    # ---------- 0. 정적 파일 점검 ----------
    html_text = (ROOT / 'index.html').read_text(encoding='utf-8')
    sw_text = (ROOT / 'sw.js').read_text(encoding='utf-8')
    app_text = (ROOT / 'app.js').read_text(encoding='utf-8')
    check('index.html: app.js?v=1.7.2 · styles.css?v=1.7.2 · manifest.json?v=1.7.2', 'app.js?v=1.7.2' in html_text and 'styles.css?v=1.7.2' in html_text and 'manifest.json?v=1.7.2' in html_text)
    check('index.html: 로그인 화면에 앱 v1.7.2 표시', 'class="app-ver">앱 v1.7.2<' in html_text)
    check('sw.js: CACHE_NAME v6 + ?v=1.7.2 셸 + skipWaiting/clients.claim/old cache delete',
          "CACHE_NAME = 'church-task-talk-v10'" in sw_text and './app.js?v=1.7.2' in sw_text and 'self.skipWaiting()' in sw_text
          and 'self.clients.claim()' in sw_text and 'caches.delete' in sw_text)
    core_i = sw_text.index('if (req.mode === \'navigate\' || isCoreAsset(url))')
    net_i = sw_text.index("fetch(req, { cache: 'no-cache' })", core_i)
    cache_i = sw_text.index('caches.match(req', net_i)
    catch_i = sw_text.index('.catch(() => caches.match(req', net_i)
    check('sw.js: 앱 핵심 파일은 network-first(fetch → 실패 .catch 에서만 캐시)', core_i < net_i < catch_i and cache_i > net_i)
    check('app.js: register(updateViaCache none)·controllerchange·visibilitychange/focus/online·가드 키',
          "updateViaCache: 'none'" in app_text and 'controllerchange' in app_text and "addEventListener('focus'" in app_text
          and "addEventListener('online'" in app_text and 'SW_RELOAD_KEY' in app_text and "sessionStorage.getItem(SW_RELOAD_KEY)" in app_text)
    check('app.js: 계정 전환 확인 문구(acceptInviteToken)', '계정으로 전환할까요?' in app_text and '지금 계정을 그대로 유지했어요' in app_text)
    check('app.js: 다른 사람 초대를 여는 <a href=#token> 없음', 'href="#token=' not in app_text and "href=\"#token" not in app_text)

    slow = {'create_delay': 0.0, 'fail_once': False, 'calls': [], 'create_calls': 0}
    req_log = []

    def api_handler(route):
        req = route.request
        try:
            body = json.loads(req.post_data or '{}')
        except Exception:
            body = {}
        action = body.get('action', '')
        slow['calls'].append(action)
        if action == 'task.create':
            slow['create_calls'] += 1
            if slow['create_delay']:
                time.sleep(slow['create_delay'])
            if slow['fail_once']:
                slow['fail_once'] = False
                out = {'ok': False, 'code': 'ERROR', 'error': '서버 오류 시험'}
                route.fulfill(status=200, content_type='application/json; charset=utf-8', body=json.dumps(out, ensure_ascii=False))
                return
        tok = body.pop('token', None)
        body.pop('action', None)
        out = env.call_raw(action, tok, **body)
        route.fulfill(status=200, content_type='application/json; charset=utf-8', body=json.dumps(out, ensure_ascii=False))

    with sync_playwright() as p:
        browser = p.chromium.launch()

        def new_ctx(width=390, height=844, mobile=True, scripts=()):
            ctx = browser.new_context(viewport={'width': width, 'height': height}, device_scale_factor=2, locale='ko-KR', timezone_id='Asia/Seoul', is_mobile=mobile, has_touch=mobile)
            ctx.route('**/api/exec', api_handler)
            ctx.add_init_script("try{localStorage.setItem('wt_api_v1', '%s');}catch(e){}" % API_URL)
            for s in scripts:
                ctx.add_init_script(s)
            return ctx

        # ========== 1. 로그인 · 버전 표시 · SW 등록 ==========
        c1 = new_ctx(scripts=[SW_WRAP, CLIP_STUB])
        page = c1.new_page()
        page.set_default_timeout(60000)
        errs = []
        page.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
        page.on('pageerror', lambda e: errs.append('pageerror: ' + str(e)))
        page.on('dialog', lambda d: d.accept())
        page.on('request', lambda r: req_log.append({'action': (json.loads(r.post_data).get('action') if r.post_data and r.method == 'POST' else ''), 'post': r.post_data or '', 'url': r.url}))
        page.goto(BASE + '#token=' + admin_token)
        page.wait_for_selector('#tabBar button[data-view="tasks"]')
        page.locator('#tabBar button[data-view="tasks"]').click()
        page.wait_for_selector('.task-item')

        reg_calls = page.evaluate('window.__swRegCalls || []')
        check('SW 등록: ./sw.js + updateViaCache none', bool(reg_calls) and reg_calls[0]['url'] == './sw.js' and (reg_calls[0].get('opts') or {}).get('updateViaCache') == 'none', reg_calls)
        sw_ready = page.evaluate("navigator.serviceWorker.ready.then(function(reg){ return !!reg.active; }).catch(function(){ return false; })")
        check('SW 활성화됨', sw_ready is True, sw_ready)
        cache_ok = page.evaluate("caches.open('church-task-talk-v10').then(function(c){ return c.keys().then(function(keys){ return keys.map(function(r){ return r.url; }); }); }).catch(function(){ return []; })")
        check('SW 캐시 v6 에 index.html·app.js?v=1.7.2 저장', any('index.html' in u for u in cache_ok) and any('app.js?v=1.7.2' in u for u in cache_ok), cache_ok)

        ver_top = page.inner_text('#topbarVer')
        check('상단 버전 표시 v1.7.1', ver_top.strip() == 'v1.7.2', ver_top)
        page.locator('.topbar-me').click()
        page.wait_for_selector('#meForm')
        settings_text = page.inner_text('#main')
        check('설정 하단: 「앱 v1.7.2 · 서버 v1.7.1」', '앱 v1.7.2 · 서버 v1.7.1' in settings_text, settings_text[-120:])
        page.locator('[data-action="switch-tab"][data-view="tasks"]').click()
        page.wait_for_selector('.task-item')

        # ========== 2. 빠른 지시 보내기(텍스트 전용) ==========
        slow['create_delay'] = 1.1
        page.locator('#fab').click()
        page.wait_for_selector('#composeForm')
        compose_text = page.inner_text('#composeForm')
        check('새 업무 화면: 첨부 점선 영역이 「지시 내용」 바로 아래 · 「최대 1GB · 100개」 · 앱 v1.7.2',
              page.evaluate("(() => { const b = document.getElementById('composeBody'); const d = document.getElementById('composeDropzone'); return !!(b && d && b.compareDocumentPosition(d) & Node.DOCUMENT_POSITION_FOLLOWING) && d.closest('.attach-field'); })()")
              and '최대 1GB' in compose_text and '100개' in compose_text and '앱 v1.7.2' in compose_text, compose_text[:200])
        page.fill('#composeTitle', '빠른 지시 시험')
        page.fill('#composeBody', '버튼 누르면 바로 지시됩니다.')
        page.locator('[data-action="toggle-target"]', has_text='김은혜').click()
        slow['calls'].clear()
        slow['create_calls'] = 0
        req_log.clear()
        t0 = time.time()
        page.locator('#composeSubmit').click()
        # 즉시 진행 표시 + 버튼 비활성
        page.wait_for_function("(() => { const b = document.getElementById('composeSubmit'); return b && b.disabled && b.innerText.includes('지시 보내는 중'); })()", timeout=2000)
        check('버튼 누르자마자 「지시 보내는 중…」+ 비활성', True)
        page.evaluate("(() => { const f = document.getElementById('composeForm'); if (f) f.dispatchEvent(new Event('submit', {cancelable: true, bubbles: true})); const b = document.getElementById('composeSubmit'); if (b) b.click(); })()")
        page.wait_for_selector('#chatScroll .bubble', timeout=15000)
        elapsed = time.time() - t0
        check('중복 클릭해도 task.create 는 1번만', slow['create_calls'] == 1, slow['create_calls'])
        check('대화방 바로 열림(task.get 재호출 없음)', 'task.get' not in slow['calls'] and '빠른 지시 시험' in page.inner_text('.overlay-title'), slow['calls'])
        check('대화방 말풍선·대상자 상태 표시', '버튼 누르면 바로 지시됩니다.' in page.inner_text('#chatScroll') and '미확인 1' in page.inner_text('#statusStrip'), page.inner_text('#statusStrip'))
        check('응답 detail 로 즉시 열림(서버 응답 1.1초 + 여유)', elapsed < 1.9, round(elapsed, 2))
        room_calls = list(slow['calls'])
        check('대화방을 여는 동안 추가 네트워크 호출 없음(전체 sync·task.get 없음)', all(c == 'task.create' for c in room_calls), room_calls)
        slow['create_delay'] = 0.0

        # 목록 반영(닫으면 새 업무가 바로)
        slow['calls'].clear()
        page.locator('[data-action="close-overlay"]').click()
        page.wait_for_selector('.task-item')
        titles = page.locator('.task-item .task-title').all_inner_texts()
        check('닫으면 목록에 새 업무가 바로 표시(2건)', len(titles) == 2 and '빠른 지시 시험' in titles, titles)
        # 닫을 때의 sync 는 since(경량) 를 보내고 응답은 unchanged
        sync_posts = [json.loads(r['post']) for r in req_log if r['action'] == 'sync']
        check('닫을 때 sync 는 since 를 붙여 경량 요청', bool(sync_posts) and bool(sync_posts[-1].get('since')), sync_posts[-1] if sync_posts else None)

        # ========== 3. 소용량 첨부: task.get 없이 대화방 표시 ==========
        slow['calls'].clear()
        page.locator('#fab').click()
        page.wait_for_selector('#composeForm')
        page.fill('#composeTitle', '첨부 빠른 지시')
        page.fill('#composeBody', '파일 하나와 함께')
        page.locator('[data-action="toggle-target"]', has_text='김은혜').click()
        tmpf = pathlib.Path('/tmp/v150_안내_파일.txt')
        tmpf.write_text('v1.7.1 첨부 시험 내용', encoding='utf-8')
        page.set_input_files('#fileInput', str(tmpf))
        page.wait_for_selector('#composeForm .file-chip')
        page.locator('#composeSubmit').click()
        page.wait_for_function("document.querySelector('#chatScroll') && document.querySelectorAll('#chatScroll .att-file').length === 1", timeout=20000)
        check('첨부 지시: task.get 없이 대화방에 첨부 카드 표시', 'task.get' not in slow['calls'] and '안내_파일.txt' in page.inner_text('#chatScroll'), slow['calls'])
        check('첨부 지시: upload.simple 로 저장', 'upload.simple' in slow['calls'], slow['calls'])
        page.locator('[data-action="close-overlay"]').click()
        page.wait_for_selector('.task-item')

        # ========== 4. 지시 실패 → 작성 화면 유지·다시 보내기 ==========
        slow['fail_once'] = True
        page.locator('#fab').click()
        page.wait_for_selector('#composeForm')
        page.fill('#composeTitle', '실패 후 재시도')
        page.fill('#composeBody', '첫 시도는 서버 오류')
        page.locator('[data-action="toggle-target"]', has_text='김은혜').click()
        page.locator('#composeSubmit').click()
        page.wait_for_function("!document.getElementById('composeForm') || !document.getElementById('composeSubmit').disabled")
        page.wait_for_function("document.getElementById('toast').innerText.includes('지시를 보내지 못했습니다')", timeout=5000)
        check('지시 실패: 작성 화면 유지+오류 안내+버튼 다시 활성', page.locator('#composeForm').count() == 1 and '지시 보내기' in page.inner_text('#composeSubmit'))
        page.locator('#composeSubmit').click()
        page.wait_for_selector('#chatScroll .bubble', timeout=15000)
        check('다시 보내기 성공 → 대화방', '실패 후 재시도' in page.inner_text('.overlay-title'))
        page.locator('[data-action="close-overlay"]').click()
        page.wait_for_selector('.task-item')
        expect_titles = page.locator('.task-item .task-title').all_inner_texts()
        check('목록 4건', len(expect_titles) == 4, expect_titles)

        # ========== 5. 경량 sync 폴링·변경 반영·새로고침 ==========
        req_log.clear()
        # 다음 폴링(8초)까지 기다려 since 가 실린 sync 가 나가는지 확인 (wait_for_timeout 은 이벤트 처리를 멈추지 않는다)
        deadline = time.time() + 13
        poll_posts = []
        while time.time() < deadline:
            poll_posts = [json.loads(r['post']) for r in req_log if r['action'] == 'sync']
            if poll_posts:
                break
            page.wait_for_timeout(300)
        check('자동 폴링이 since 를 붙인 경량 sync 를 보냄', bool(poll_posts) and bool(poll_posts[-1].get('since')), poll_posts[-1] if poll_posts else None)
        # 다른 사람(김은혜)이 댓글을 달면 → 다음 폴링에서 화면에 반영
        env.ok('task.comment', a['token'], taskId=json.loads(env.ctx.eval('JSON.stringify(readTable_("TASKS").filter(function(t){return t.title==="기존 업무(동기화 시험용)"})[0].id)')),
               body='다른 기기에서 단 댓글이 동기화되는지 확인')
        t_sync = time.time()
        page.wait_for_function("document.getElementById('main').innerText.includes('다른 기기에서 단 댓글')", timeout=15000)
        sync_wait = time.time() - t_sync
        check('다른 사람의 변경이 자동 폴링으로 반영(≤12초)', sync_wait <= 12.5, round(sync_wait, 2))
        # 수동 새로고침 버튼: since 없이 전체 sync
        req_log.clear()
        page.locator('[data-action="refresh-now"]').click()
        page.wait_for_function("document.getElementById('toast').innerText.includes('새로고침')", timeout=10000)
        manual = [json.loads(r['post']) for r in req_log if r['action'] == 'sync' and r['url'].endswith('/api/exec')]
        check('새로고침 버튼: since 없는 전체 sync + 안내', bool(manual) and 'since' not in manual[-1], manual[-1] if manual else None)
        # 화면 복귀(visibilitychange) 시 즉시 sync
        page.wait_for_timeout(2200)
        req_log.clear()
        page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
        got = False
        for _ in range(30):
            if any(r['action'] == 'sync' for r in req_log):
                got = True
                break
            page.wait_for_timeout(100)
        check('화면으로 돌아오면(visibilitychange) 즉시 sync', got)

        # ========== 6. SW controllerchange 자동 새로고침(1회) + 30초 가드 ==========
        page.evaluate("window.__swMarker = 'alive'")
        page.evaluate("navigator.serviceWorker.dispatchEvent(new Event('controllerchange'))")
        try:
            page.wait_for_function("window.__swMarker === undefined", timeout=5000)
            reloaded = True
        except Exception:
            reloaded = False
        if reloaded:
            page.wait_for_selector('#tabBar button[data-view="tasks"]', timeout=20000)
            page.locator('#tabBar button[data-view="tasks"]').click()
            page.wait_for_selector('.task-item', timeout=20000)
        check('새 워커 활성화(controllerchange) → 자동 새로고침 1회', reloaded)
        # 곧바로 한 번 더 와도 30초 가드로 다시 새로고침하지 않는다
        if reloaded:
            page.evaluate("window.__swMarker = 'still-here'")
            page.evaluate("navigator.serviceWorker.dispatchEvent(new Event('controllerchange'))")
            page.wait_for_timeout(1000)
            still = page.evaluate("window.__swMarker === 'still-here'")
            check('짧은 시간 연속 controllerchange 는 무한 새로고침 가드로 무시', still is True)

        # ========== 7. PC·모바일 초대 UI (관리자) ==========
        page.wait_for_selector('#tabBar button[data-view="tasks"]')
        if not page.locator('#tabBar button[data-view="tasks"]').evaluate("el => el.classList.contains('active')"):
            page.locator('#tabBar button[data-view="tasks"]').click()
        page.wait_for_selector('.task-item')
        page.locator('.topbar-me').click()
        page.wait_for_selector('#meForm')
        page.locator('[data-action="admin-open"][data-admin="members"]').click()
        page.wait_for_selector('.admin-member')
        admin_text = page.inner_text('#overlay')
        check('교역자·직원 관리: 초대 도움말 + 버튼들(카톡 문구·링크·코드·보기)', '초대 보내기' in admin_text and 'PC·휴대폰 모두 가능' in admin_text
              and page.locator('.admin-member', has_text='김은혜').locator('[data-action="copy-invite-text"]').count() == 1
              and page.locator('.admin-member', has_text='김은혜').locator('[data-action="copy-invite"]').count() == 1
              and page.locator('.admin-member', has_text='김은혜').locator('[data-action="copy-token"]').count() == 1
              and page.locator('.admin-member', has_text='김은혜').locator('[data-action="show-invite"]').count() == 1)
        check('초대 영역에 <a href="#token=…"> 링크 없음(세션 덮어쓰기 방지)', page.evaluate("document.querySelectorAll('#overlay a[href*=\"#token=\"], #overlay a[href*=\"token=\"]').length") == 0)
        card = page.locator('.admin-member', has_text='김은혜')
        page.evaluate("window.__clip = []")
        card.locator('[data-action="copy-invite-text"]').click()
        page.wait_for_function("window.__clip && window.__clip.length === 1")
        msg = page.evaluate("window.__clip[0]")
        check('카톡용 문구 복사: 이름·직분 + 링크 + 앱 주소 + 순수 초대 코드', '김은혜 전도사' in msg and ('#token=' + a['token']) in msg and ('초대 코드: ' + a['token']) in msg and (BASE) in msg, msg[:200])
        card.locator('[data-action="copy-token"]').click()
        page.wait_for_function("window.__clip.length === 2")
        check('초대 코드(토큰) 복사: 순수 토큰만', page.evaluate("window.__clip[1]") == a['token'])
        card.locator('[data-action="copy-invite"]').click()
        page.wait_for_function("window.__clip.length === 3")
        check('초대 링크 복사: …#token=<토큰>', page.evaluate("window.__clip[2]").endswith('#token=' + a['token']))
        # 보기·직접 복사 창
        card.locator('[data-action="show-invite"]').click()
        page.wait_for_selector('#copyModal:not(.hidden)')
        modal_text = page.input_value('#copyModalText')
        check('보기·직접 복사 창: 전체 초대 문구 표시', '김은혜 전도사' in modal_text and ('#token=' + a['token']) in modal_text and '초대 코드:' in modal_text, modal_text[:120])
        page.locator('#copyModalSelect').click()
        sel = page.evaluate("(() => { const t = document.getElementById('copyModalText'); return [t.selectionStart, t.selectionEnd, t.value.length]; })()")
        check('전체 선택 버튼: 본문 전체 선택', sel[0] == 0 and sel[1] == sel[2] and sel[2] > 20, sel)
        page.locator('#copyModal [data-action="close-copy-modal"]').click()
        page.wait_for_function("document.getElementById('copyModal').classList.contains('hidden')")
        page.screenshot(path=str(SHOTS / 'v150-05-admin-members-mobile.png'))

        # ========== 8. 클립보드 차단 환경 → 수동 복사 창 ==========
        c_blk = new_ctx(scripts=[CLIP_BLOCKED])
        pb = c_blk.new_page()
        pb.set_default_timeout(60000)
        pb.on('dialog', lambda d: d.accept())
        pb.goto(BASE + '#token=' + admin_token)
        pb.wait_for_selector('#tabBar button[data-view="tasks"]')
        pb.locator('#tabBar button[data-view="tasks"]').click()
        pb.wait_for_selector('.task-item')
        pb.locator('.topbar-me').click()
        pb.wait_for_selector('#meForm')
        pb.locator('[data-action="admin-open"][data-admin="members"]').click()
        pb.wait_for_selector('.admin-member')
        pb.locator('.admin-member', has_text='김은혜').locator('[data-action="copy-invite"]').click()
        pb.wait_for_selector('#copyModal:not(.hidden)', timeout=5000)
        check('복사 차단(클립보드·execCommand 실패) → 수동 복사 창 자동 표시', '초대 링크' in pb.input_value('#copyModalText') or ('#token=' + a['token']) in pb.input_value('#copyModalText'), pb.input_value('#copyModalText')[:80])
        pb.locator('#copyModal [data-action="close-copy-modal"]').click()
        c_blk.close()

        # ========== 9. 공유하기(Web Share) ==========
        c_sh = new_ctx(scripts=[SHARE_STUB, CLIP_STUB])
        ps = c_sh.new_page()
        ps.set_default_timeout(60000)
        ps.on('dialog', lambda d: d.accept())
        ps.goto(BASE + '#token=' + admin_token)
        ps.wait_for_selector('#tabBar button[data-view="tasks"]')
        ps.locator('#tabBar button[data-view="tasks"]').click()
        ps.wait_for_selector('.task-item')
        ps.locator('.topbar-me').click()
        ps.wait_for_selector('#meForm')
        ps.locator('[data-action="admin-open"][data-admin="members"]').click()
        ps.wait_for_selector('.admin-member')
        sh_btn = ps.locator('.admin-member', has_text='김은혜').locator('[data-action="share-invite"]')
        check('공유 지원 기기에서 「📤 공유하기」 버튼 표시', sh_btn.count() == 1)
        if sh_btn.count() == 1:
            sh_btn.click()
            ps.wait_for_function("window.__share && window.__share.url")
            share = ps.evaluate("window.__share")
            check('공유 시트로 이름·링크·초대 코드 전달', '김은혜' in share.get('title', '') + share.get('text', '') and share.get('url', '').endswith('#token=' + a['token']) and ('초대 코드: ' + a['token']) in share.get('text', ''), share.get('title'))
        c_sh.close()

        # ========== 10. 다른 계정 초대 링크: 전환 확인 가드 ==========
        c2 = new_ctx()
        p2 = c2.new_page()
        p2.set_default_timeout(60000)
        dialogs = []
        mode = {'answer': False}

        def on_dialog(d):
            dialogs.append(d.message)
            if mode['answer']:
                d.accept()
            else:
                d.dismiss()

        p2.on('dialog', on_dialog)
        # 이미 테스트관리자로 로그인된 상태를 만든다
        p2.goto(BASE)
        p2.evaluate("(tok) => { localStorage.setItem('wt_token_v1', tok); }", admin_token)
        p2.goto(BASE)
        p2.wait_for_selector('#tabBar button[data-view="tasks"]')
        p2.locator('#tabBar button[data-view="tasks"]').click()
        p2.wait_for_selector('.task-item')
        check('전제: 테스트관리자로 로그인됨', '테스트관리자' in p2.inner_text('.topbar-me'))
        # 김은혜 초대 링크를 연다 → 전환 확인 창 → 취소
        mode['answer'] = False
        p2.goto(BASE + '#token=' + a['token'])
        p2.wait_for_function("document.getElementById('toast').innerText.includes('유지')", timeout=10000)
        check('다른 계정 초대 링크: 현재/새 계정 이름을 담은 전환 확인 창', bool(dialogs) and '테스트관리자' in dialogs[-1] and '김은혜' in dialogs[-1] and '전환할까요' in dialogs[-1], dialogs[-1] if dialogs else None)
        check('취소하면 기존 계정 유지(이름·저장된 토큰 그대로)', '테스트관리자' in p2.inner_text('.topbar-me') and p2.evaluate("localStorage.getItem('wt_token_v1')") == admin_token and p2.evaluate('location.hash') == '')
        # 다시 열고 확인 → 김은혜로 전환
        mode['answer'] = True
        p2.goto(BASE + '#token=' + a['token'])
        p2.wait_for_function("document.querySelector('.topbar-me') && document.querySelector('.topbar-me').innerText.includes('김은혜')", timeout=10000)
        check('확인하면 새 계정(김은혜)으로 전환', '김은혜' in p2.inner_text('.topbar-me') and p2.evaluate("localStorage.getItem('wt_token_v1')") == a['token'])
        # 관리자 링크로 되돌아오기
        p2.goto(BASE + '#token=' + admin_token)
        p2.wait_for_function("document.querySelector('.topbar-me') && document.querySelector('.topbar-me').innerText.includes('테스트관리자')", timeout=10000)
        check('관리자 초대 링크로 다시 열면 확인 후 관리자 계정으로 복귀', '테스트관리자' in p2.inner_text('.topbar-me') and p2.evaluate("localStorage.getItem('wt_token_v1')") == admin_token)
        # 잘못된 링크는 계정을 유지(로그아웃 안 됨)
        dialogs.clear()
        p2.goto(BASE + '#token=invalid-token-xyz')
        p2.wait_for_function("document.getElementById('toast').innerText.includes('유지')", timeout=10000)
        check('잘못된 초대 링크는 기존 계정 유지(로그아웃 안 됨)', '테스트관리자' in p2.inner_text('.topbar-me') and not dialogs and p2.evaluate("localStorage.getItem('wt_token_v1')") == admin_token, dialogs)
        c2.close()

        # ========== 11. 데스크톱 1280×900 관리자 초대 화면 ==========
        c3 = new_ctx(width=1280, height=900, mobile=False, scripts=[CLIP_STUB])
        pd = c3.new_page()
        pd.set_default_timeout(60000)
        pd.on('dialog', lambda d: d.accept())
        pd.goto(BASE + '#token=' + admin_token)
        pd.wait_for_selector('#tabBar button[data-view="tasks"]')
        pd.locator('#tabBar button[data-view="tasks"]').click()
        pd.wait_for_selector('.task-item')
        pd.locator('.topbar-me').click()
        pd.wait_for_selector('#meForm')
        pd.locator('[data-action="admin-open"][data-admin="members"]').click()
        pd.wait_for_selector('.admin-member')
        check('데스크톱 1280: 관리자 초대 화면 가로 넘침 없음', pd.evaluate('document.documentElement.scrollWidth <= 1280'))
        card_d = pd.locator('.admin-member', has_text='김은혜')
        check('데스크톱 1280: 카드에 초대 버튼 4개 이상 보임', card_d.locator('.admin-actions button').count() >= 4 and card_d.locator('[data-action="copy-invite-text"]').is_visible())
        card_d.locator('[data-action="copy-invite-text"]').click()
        pd.wait_for_function("window.__clip && window.__clip.length >= 1")
        check('데스크톱 1280: 카톡용 문구 복사 동작', '김은혜 전도사' in pd.evaluate("window.__clip[window.__clip.length - 1]"))
        pd.screenshot(path=str(SHOTS / 'v150-06-admin-members-desktop-1280.png'))
        c3.close()

        # ---------- 콘솔 오류 ----------
        bad_errs = [e for e in errs if 'invalid-token' not in e]
        check('콘솔·페이지 오류 0건', len(bad_errs) == 0, bad_errs[:5])
        c1.close()
        browser.close()

    passed = sum(1 for c in CHECKS if c['ok'])
    failed = [c for c in CHECKS if not c['ok']]
    out = {'total': len(CHECKS), 'passed': passed, 'failed': len(failed), 'checks': CHECKS}
    (ROOT / 'tests' / 'v150_ui_report.json').write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f"\n=== v1.7.1 UI 결과: {passed}/{len(CHECKS)} 통과, 실패 {len(failed)} ===")
    return 0 if not failed else 1


if __name__ == '__main__':
    sys.exit(main())
