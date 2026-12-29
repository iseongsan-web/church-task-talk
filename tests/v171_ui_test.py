#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v1.7.1 UI 검증 — 개인별 NAS 설정(관리자 지정 + 본인 수정), 390×844 모바일 + 1280 데스크톱.
 · 헤더 NAS ↗: 꺼짐/주소 없음이면 숨김 · 개인 주소 지정 시 그 주소를 동기 window.open(<1,000ms)
 · 설정 「내 NAS 접속 설정」 카드: 개인 지정/공통 기본값 배지·폴더/아이디 메모·비밀번호 저장 안내·
   낙관적 저장(서버 실패 시 롤백)·기본값으로 되돌리기·관리자 차단 안내
 · 관리자 「멤버별 NAS 권한·기본값 관리」: 9명 목록·NAS 허용 토글·주소/메모 수정·390px 가로 넘침 0
 · XSS 안전(힌트 문자열 그대로) · 콘솔/페이지 오류 0
 · 스크린샷: downloads/church-task-talk/v171-member-nas-settings.png · v171-admin-member-nas-list.png

사용: python3 tests/v171_ui_test.py
결과: tests/v171_ui_report.json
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

PORT = 8773
API_URL = 'http://127.0.0.1:%d/api/exec' % PORT
BASE = 'http://127.0.0.1:%d/' % PORT

CHECKS = []
TIMINGS = {}


def check(name, cond, detail=''):
    CHECKS.append({'name': name, 'ok': bool(cond), 'detail': '' if cond else str(detail)[:400]})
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


def click_wait_ms(page, selector, cond_js, timeout=8000):
    t0 = page.evaluate('performance.now()')
    page.locator(selector).click()
    page.wait_for_function(cond_js, timeout=timeout)
    t1 = page.evaluate('performance.now()')
    return round(t1 - t0, 1)


def main():
    # ---------- 정적 파일 검사 ----------
    html_text = (ROOT / 'index.html').read_text(encoding='utf-8')
    sw_text = (ROOT / 'sw.js').read_text(encoding='utf-8')
    app_text = (ROOT / 'app.js').read_text(encoding='utf-8')
    css_text = (ROOT / 'styles.css').read_text(encoding='utf-8')
    check('index.html: ?v=1.7.5 자산·앱 v1.7.5',
          'app.js?v=1.7.5' in html_text and 'styles.css?v=1.7.5' in html_text and 'manifest.json?v=1.7.5' in html_text and '앱 v1.7.5' in html_text)
    check('sw.js: v9 캐시·SW_VERSION 1.7.1·?v=1.7.5 셸',
          "CACHE_NAME = 'church-task-talk-v13'" in sw_text and "SW_VERSION = '1.7.5'" in sw_text and './app.js?v=1.7.5' in sw_text)
    check('app.js: v1.7.1 개인별 NAS 함수·관리자 목록·비밀번호 저장 안내',
          "var APP_VERSION = '1.7.5'" in app_text and 'function renderMyNasCard' in app_text and 'function saveMyNas' in app_text
          and 'function resetMyNasUrl' in app_text and 'function renderAdminNas' in app_text and 'function saveAdminMemberNas' in app_text
          and '비밀번호는 보안상 앱에 저장하지 않아요. 브라우저/휴대폰 자동완성을 써 주세요.' in app_text)
    check('styles.css: v1.7.1 NAS 카드·관리자 NAS 스타일', '.nas-settings-card' in css_text and '.admin-nas-member' in css_text and '.nas-disabled-note' in css_text)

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

    # 활성 9명(관리자 + 8명) — 390px 목록 가로 넘침 검증용
    p1 = env.ok('member.add', ta, name='이교역', role='전도사', group='pastor')['member']
    o1 = env.ok('member.add', ta, name='김사무', role='권사', group='office')['member']
    f1 = env.ok('member.add', ta, name='최관리', role='권사', group='facility')['member']
    p2 = env.ok('member.add', ta, name='박부교역', role='목사', group='pastor')['member']
    p3 = env.ok('member.add', ta, name='정전도사', role='전도사', group='pastor')['member']
    o2 = env.ok('member.add', ta, name='한사무', role='집사', group='office')['member']
    f2 = env.ok('member.add', ta, name='왕관리', role='권사', group='facility')['member']
    f3 = env.ok('member.add', ta, name='유관리', role='권사', group='facility')['member']
    tp1, to1 = p1['token'], o1['token']
    ip1, io1, if1 = p1['id'], o1['id'], f1['id']
    all_ids = [admin_id, ip1, io1, if1, p2['id'], p3['id'], o2['id'], f2['id'], f3['id']]

    # 채팅 시드(첫 화면 정상)
    env.ok('group.post', ta, body='NAS 설정 안내를 확인해 주세요.', clientMsgId='v171-seed-1')

    fail_once = {}
    req_log = []
    defer = {'actions': set()}
    held_routes = []

    def api_handler(route):
        req = route.request
        try:
            body = json.loads(req.post_data or '{}')
        except Exception:
            body = {}
        action = body.pop('action', '')
        token = body.pop('token', None)
        req_log.append((action, json.loads(req.post_data or '{}')))
        if fail_once.get(action):
            fail_once[action] = False
            route.fulfill(status=200, content_type='application/json; charset=utf-8',
                          body=json.dumps({'ok': False, 'code': 'ERROR', 'error': '일시적인 서버 오류(시험)'}, ensure_ascii=False))
            return
        if action in defer['actions']:
            held_routes.append({'route': route, 'action': action, 'token': token, 'body': body})
            return
        out = env.call_raw(action, token, **body)
        route.fulfill(status=200, content_type='application/json; charset=utf-8', body=json.dumps(out, ensure_ascii=False))

    def release_one():
        if not held_routes:
            return False
        h = held_routes.pop(0)
        out = env.call_raw(h['action'], h['token'], **h['body'])
        try:
            h['route'].fulfill(status=200, content_type='application/json; charset=utf-8', body=json.dumps(out, ensure_ascii=False))
        except Exception:  # noqa
            pass
        return True

    def table(key):
        return json.loads(env.ctx.eval('JSON.stringify(readTable_(%s))' % json.dumps(key)))

    def member_row(mid):
        rows = [r for r in table('MEMBERS') if str(r.get('id')) == str(mid)]
        return rows[0] if rows else {}

    errors = []

    def watch(page, tag):
        page.on('pageerror', lambda e: errors.append(f'{tag} pageerror: {e}'))
        page.on('console', lambda m: errors.append(f'{tag} console.error: {m.text}') if m.type == 'error' else None)

    def overlay_overflow(page):
        return page.evaluate("""(function(){
            var o = document.getElementById('overlay');
            var b = o ? o.querySelector('.overlay-body') : null;
            return { doc: document.documentElement.scrollWidth, win: window.innerWidth,
                     o: o ? o.scrollWidth : 0, oc: o ? o.clientWidth : 0,
                     b: b ? b.scrollWidth : 0, bc: b ? b.clientWidth : 0 };
        })()""")

    with sync_playwright() as p:
        browser = p.chromium.launch()

        def new_ctx(width=390, height=844, mobile=True):
            ctx = browser.new_context(viewport={'width': width, 'height': height}, device_scale_factor=2, locale='ko-KR', timezone_id='Asia/Seoul', is_mobile=mobile, has_touch=mobile)
            ctx.route('**/api/exec', api_handler)
            ctx.route('https://nas.example.test/**', lambda r: r.fulfill(status=200, content_type='text/html; charset=utf-8', body='<html><body>NAS</body></html>'))
            ctx.route('https://global-nas.example.test/**', lambda r: r.fulfill(status=200, content_type='text/html; charset=utf-8', body='<html><body>NAS</body></html>'))
            init = ("try{localStorage.setItem('wt_api_v1', '%s');}catch(e){}" % API_URL +
                    "window.__opened=[]; (function(){var o=window.open; window.open=function(u){ window.__opened.push({u:String(u), t:performance.now()}); try{return o.apply(window, arguments);}catch(e){} };})();")
            ctx.add_init_script(init)
            return ctx

        # =========================================================
        # A. 관리자 모바일 390×844 — 멤버별 NAS 권한·기본값 관리
        # =========================================================
        c1 = new_ctx()
        admin = c1.new_page(); watch(admin, 'admin-mobile')
        admin.set_default_timeout(30000)
        admin.goto(BASE + '#token=' + ta)
        admin.wait_for_selector('.rooms-view .room-item[data-room-id="group"]')
        check('상단 v1.7.1 · NAS 주소 없음 → 헤더 NAS ↗ 버튼 숨김', admin.inner_text('#topbarVer').strip() == 'v1.7.5' and admin.locator('#topBarNas').count() == 0, admin.inner_text('#topBar'))

        admin.locator('#tabBar button[data-view="settings"]').click()
        admin.wait_for_selector('#myNasCard')
        card0 = admin.inner_text('#myNasCard')
        check('관리자 내 NAS 카드(미설정): 주소 없음 배지·비밀번호 저장 안내·password 입력칸 없음',
              '주소 없음' in card0 and '비밀번호는 보안상 앱에 저장하지 않아요' in card0 and admin.locator('#myNasCard input[type="password"]').count() == 0, card0)
        check('관리자 메뉴: 「멤버별 NAS 권한·기본값 관리」 있음', admin.locator('[data-action="admin-open"][data-admin="nas"]').count() == 1)

        TIMINGS['admin_nas_open_ms'] = click_wait_ms(admin, '[data-action="admin-open"][data-admin="nas"]',
            "document.querySelectorAll('#overlay .admin-nas-member').length === 9", timeout=8000)
        check('관리자 NAS 관리 화면: 9명 목록 열기 < 1,000ms', TIMINGS['admin_nas_open_ms'] < 1000, TIMINGS['admin_nas_open_ms'])
        ov0 = overlay_overflow(admin)
        check('관리자 NAS 목록(390px): 가로 넘침 0·9명 각각 NAS 허용 토글·수정 버튼',
              ov0['doc'] <= 390 and ov0['b'] <= ov0['bc'] + 1 and admin.locator('.admin-nas-member .admin-nas-enabled').count() == 9
              and admin.locator('.admin-nas-member [data-action="admin-nas-edit"]').count() == 9, ov0)

        # 관리자 → 김사무(o1) 개인 주소·메모 지정 (낙관적 저장: 응답 붙잡고 먼저 확인)
        o1_row = admin.locator('.admin-nas-member[data-member="%s"]' % io1)
        o1_row.locator('[data-action="admin-nas-edit"]').click()
        admin.wait_for_selector('.admin-nas-member[data-member="%s"] .admin-nas-form' % io1)
        admin.fill('.admin-nas-member[data-member="%s"] .admin-nas-url' % io1, 'https://nas.example.test/office-kim')
        admin.fill('.admin-nas-member[data-member="%s"] .admin-nas-folder' % io1, '사무실 · 주보')
        admin.fill('.admin-nas-member[data-member="%s"] .admin-nas-user' % io1, 'kim01')
        defer['actions'].add('admin.member.nas.update')
        TIMINGS['admin_nas_save_optimistic_ms'] = click_wait_ms(admin, '.admin-nas-member[data-member="%s"] .admin-nas-form button[type="submit"]' % io1,
            "document.querySelector('.admin-nas-member[data-member=\"%s\"]') && document.querySelector('.admin-nas-member[data-member=\"%s\"]').innerText.includes('개인 지정') && document.querySelector('.admin-nas-member[data-member=\"%s\"] .admin-nas-url').value === 'https://nas.example.test/office-kim'" % (io1, io1, io1))
        check('관리자 멤버 NAS 저장 낙관적 UI: 서버 응답 전에 개인 지정·입력값 반영 < 1,000ms', TIMINGS['admin_nas_save_optimistic_ms'] < 1000, TIMINGS['admin_nas_save_optimistic_ms'])
        check('낙관 상태에서는 아직 서버 저장 전', member_row(io1).get('nasUrl') == '')
        release_one()
        admin.wait_for_function("document.getElementById('toast').innerText.includes('김사무 님의 NAS 설정을 저장했어요.')", timeout=8000)
        defer['actions'].discard('admin.member.nas.update')
        check('관리자 저장 완료: 시트 nasUrl·nasFolderHint·nasUserHint 반영·폼 닫힘',
              member_row(io1).get('nasUrl') == 'https://nas.example.test/office-kim' and member_row(io1).get('nasFolderHint') == '사무실 · 주보'
              and member_row(io1).get('nasUserHint') == 'kim01' and admin.locator('.admin-nas-member[data-member="%s"] .admin-nas-form' % io1).count() == 0,
              member_row(io1))
        check('저장 후 행 요약: 개인 지정·주소·폴더/아이디 메모 표시',
              '개인 지정' in admin.locator('.admin-nas-member[data-member="%s"]' % io1).inner_text()
              and '사무실 · 주보' in admin.locator('.admin-nas-member[data-member="%s"]' % io1).inner_text()
              and 'kim01' in admin.locator('.admin-nas-member[data-member="%s"]' % io1).inner_text())
        ov1 = overlay_overflow(admin)
        check('관리자 저장 후(390px): 가로 넘침 0', ov1['doc'] <= 390 and ov1['b'] <= ov1['bc'] + 1, ov1)

        # 관리자 저장 실패 → 롤백
        f1_row = admin.locator('.admin-nas-member[data-member="%s"]' % if1)
        f1_row.locator('[data-action="admin-nas-edit"]').click()
        admin.wait_for_selector('.admin-nas-member[data-member="%s"] .admin-nas-form' % if1)
        admin.fill('.admin-nas-member[data-member="%s"] .admin-nas-url' % if1, 'https://nas.example.test/fail-choi')
        fail_once['admin.member.nas.update'] = True
        TIMINGS['admin_nas_save_fail_rollback_ms'] = click_wait_ms(admin, '.admin-nas-member[data-member="%s"] .admin-nas-form button[type="submit"]' % if1,
            "document.getElementById('toast').innerText.includes('NAS 설정을 저장하지 못했어요')", timeout=8000)
        check('관리자 저장 실패: 롤백 + 실패 토스트 < 1,000ms',
              TIMINGS['admin_nas_save_fail_rollback_ms'] < 1000 and '주소 없음' in f1_row.inner_text() and '개인 지정' not in f1_row.inner_text()
              and admin.input_value('.admin-nas-member[data-member="%s"] .admin-nas-url' % if1) == '' and member_row(if1).get('nasUrl') == '',
              (TIMINGS['admin_nas_save_fail_rollback_ms'], f1_row.inner_text()))
        f1_row.locator('[data-action="admin-nas-edit-cancel"]').click()

        # 관리자 토글: 이교역(p1) — 주소 없음(빈 값 자동 → 꺼짐) 상태에서 허용 켜기 → 다시 끄기(차단)
        p1_sw = '.admin-nas-member[data-member="%s"] .nas-allow-row .switch' % ip1
        admin.locator(p1_sw).click()
        admin.wait_for_function("document.getElementById('toast').innerText.includes('NAS 접근을 허용했어요')", timeout=8000)
        check('관리자 NAS 허용 켜기: 서버 nasEnabled=Y·토글 체크', member_row(ip1).get('nasEnabled') == 'Y'
              and admin.locator('.admin-nas-member[data-member="%s"] .admin-nas-enabled' % ip1).is_checked(), member_row(ip1).get('nasEnabled'))
        TIMINGS['admin_nas_toggle_off_ms'] = click_wait_ms(admin, p1_sw,
            "document.querySelector('.admin-nas-member[data-member=\"%s\"]').innerText.includes('차단')" % ip1, timeout=8000)
        admin.wait_for_function("document.getElementById('toast').innerText.includes('NAS 접근을 꺼 두었어요')", timeout=8000)
        check('관리자 NAS 허용 끄기 < 1,000ms·서버 nasEnabled=N·행 차단 표시',
              TIMINGS['admin_nas_toggle_off_ms'] < 1000 and member_row(ip1).get('nasEnabled') == 'N'
              and '차단' in admin.locator('.admin-nas-member[data-member="%s"]' % ip1).inner_text(), (TIMINGS['admin_nas_toggle_off_ms'], member_row(ip1).get('nasEnabled')))

        # 관리자 편집 폼 펼친 상태에서도 390px 가로 넘침 0
        admin.locator('.admin-nas-member[data-member="%s"] [data-action="admin-nas-edit"]' % io1).click()
        admin.wait_for_selector('.admin-nas-member[data-member="%s"] .admin-nas-form' % io1)
        ov2 = overlay_overflow(admin)
        check('관리자 편집 폼 펼친 상태(390px): 가로 넘침 0', ov2['doc'] <= 390 and ov2['b'] <= ov2['bc'] + 1, ov2)
        admin.locator('#overlay [data-action="admin-back"]').click()
        admin.wait_for_selector('#meForm')

        # =========================================================
        # B. 비관리자(이교역 p1) 모바일 390×844 — 관리자 차단 상태
        # =========================================================
        c2 = new_ctx()
        mem = c2.new_page(); watch(mem, 'member-mobile')
        mem.set_default_timeout(30000)
        mem.goto(BASE + '#token=' + tp1)
        mem.wait_for_selector('#tabBar button[data-view="settings"]')
        check('차단된 멤버: 헤더 NAS ↗ 버튼 숨김', mem.locator('#topBarNas').count() == 0)
        mem.locator('#tabBar button[data-view="settings"]').click()
        mem.wait_for_selector('#myNasCard')
        dis_txt = mem.inner_text('#myNasCard')
        check('차단된 멤버 설정 카드: 관리자 비활성 안내·저장 폼 없음·password 입력칸 없음',
              '관리자가 이 계정의 NAS 접근을 꺼 두었어요' in dis_txt and mem.locator('#myNasForm').count() == 0 and mem.locator('#myNasCard input[type="password"]').count() == 0, dis_txt)
        mem.locator('#tabBar button[data-view="calendar"]').click()
        mem.wait_for_selector('.cal-view')
        check('차단된 멤버 일정 탭: NAS ↗ 링크 없음', mem.locator('#calendarNasLink').count() == 0)
        mem.locator('#tabBar button[data-view="settings"]').click()
        mem.wait_for_selector('#myNasCard')

        # 관리자가 다시 허용(관리자 페이지에서 토글 켜기)
        admin.locator('[data-action="admin-open"][data-admin="nas"]').click()
        admin.wait_for_selector('.admin-nas-member[data-member="%s"]' % ip1)
        admin.locator('.admin-nas-member[data-member="%s"] .nas-allow-row .switch' % ip1).click()
        admin.wait_for_function("document.getElementById('toast').innerText.includes('NAS 접근을 허용했어요')", timeout=8000)
        check('관리자 NAS 허용 다시 켜기: 서버 nasEnabled=Y', member_row(ip1).get('nasEnabled') == 'Y', member_row(ip1).get('nasEnabled'))
        admin.locator('#overlay [data-action="admin-back"]').click()
        admin.wait_for_selector('#meForm')

        # 관리자가 공통 기본 주소 저장 (시스템 설정 UI)
        admin.locator('[data-action="admin-open"][data-admin="system"]').click()
        admin.wait_for_selector('#nasPortalUrl')
        admin.fill('#nasPortalUrl', 'https://global-nas.example.test/nas')
        admin.locator('#systemForm button[type="submit"]').first.click()
        admin.wait_for_function("document.getElementById('toast').innerText.includes('설정을 저장했어요')", timeout=8000)
        admin.locator('#overlay [data-action="admin-back"]').click()
        admin.wait_for_selector('#meForm')
        admin.wait_for_selector('#topBarNas')
        check('공통 기본 주소 저장 후 관리자: 헤더 NAS 버튼 표시·설정 카드 공통 기본값', admin.is_visible('#topBarNas') and '공통 기본값' in admin.inner_text('#myNasCard'))

        # 스크린샷: 관리자 멤버별 NAS 관리(390px) — 공통 기본 주소 저장 후·토스트 지운 뒤
        admin.locator('[data-action="admin-open"][data-admin="nas"]').click()
        admin.wait_for_selector('.admin-nas-member[data-member="%s"]' % io1)
        admin.locator('.admin-nas-member[data-member="%s"] [data-action="admin-nas-edit"]' % io1).click()
        admin.wait_for_selector('.admin-nas-member[data-member="%s"] .admin-nas-form' % io1)
        admin.evaluate("var t=document.getElementById('toast'); if(t){t.classList.add('hidden'); t.textContent='';} var b=document.querySelector('#overlay .overlay-body'); if(b) b.scrollTop=0;")
        admin.screenshot(path=str(SHOTS / 'v171-admin-member-nas-list.png'))
        admin.locator('#overlay [data-action="admin-back"]').click()
        admin.wait_for_selector('#meForm')

        # 멤버 새로고침 → 공통 기본값으로 허용됨
        mem.reload()
        mem.wait_for_selector('#tabBar button[data-view="settings"]')
        mem.wait_for_selector('#topBarNas')
        check('허용된 멤버: 헤더 NAS ↗ 버튼 표시(공통 기본값)', mem.is_visible('#topBarNas') and 'NAS' in mem.inner_text('#topBarNas'))
        mem.locator('#tabBar button[data-view="settings"]').click()
        mem.wait_for_selector('#myNasForm')
        card1 = mem.inner_text('#myNasCard')
        check('멤버 설정 카드: 공통 기본값 배지·지금 연결되는 공통 주소·폴더/아이디 메모 입력칸·비밀번호 저장 안내',
              '공통 기본값' in card1 and 'https://global-nas.example.test/nas' in card1
              and mem.locator('#myNasUrl').count() == 1 and mem.locator('#myNasFolderHint').count() == 1 and mem.locator('#myNasUserHint').count() == 1
              and '비밀번호는 보안상 앱에 저장하지 않아요. 브라우저/휴대폰 자동완성을 써 주세요.' in card1, card1)

        # v1.7.5: 공통 URL 열기 — 기기별 NAS 시트(모바일→FTP 뷰) → PC 내부 접속망 보기 → 「열기 ↗」
        mem.locator('#topBarNas').click()
        mem.wait_for_selector('#nasMobilePanel')
        check('공통 기본값: 헤더 클릭 → 모바일 FTP 시트 즉시 열림·FTP 미설정 안내·PC 보기 토글',
              '아직 휴대폰 FTP 주소가 설정되지 않았어요' in mem.inner_text('#nasMobilePanel') and 'PC 내부 접속망 보기' in mem.inner_text('#nasViewToggle'))
        mem.locator('#nasViewToggle').click()
        mem.wait_for_selector('#nasPcPanel')
        op0 = mem.evaluate('(function(){ window.__opened = []; var el = document.getElementById("nasPcOpenBtn"); var t0 = performance.now(); el.click(); return {u: window.__opened.length ? window.__opened[0].u : "", delta: window.__opened.length ? window.__opened[0].t - t0 : 9999}; })()')
        TIMINGS['nas_open_global_ms'] = round(op0['delta'], 1)
        check('공통 기본값: PC 보기에 공통 주소 폴백·「열기 ↗」 window.open(공통 주소) < 1,000ms', op0['u'] == 'https://global-nas.example.test/nas' and op0['delta'] < 1000, op0)
        mem.locator('#sheetWrap .sheet-title [data-action="close-sheet"]').click()
        mem.wait_for_function("document.getElementById('sheetWrap').classList.contains('hidden')", timeout=3000)

        # 멤버 본인 개인 주소·메모 저장 — 낙관적
        mem.fill('#myNasUrl', 'https://nas.example.test/lee')
        mem.fill('#myNasFolderHint', '교육부 · 사진')
        mem.fill('#myNasUserHint', 'lee01')
        defer['actions'].add('settings.myNas.update')
        TIMINGS['my_nas_save_optimistic_ms'] = click_wait_ms(mem, '#myNasSaveBtn',
            "document.getElementById('myNasBadge') && document.getElementById('myNasBadge').innerText.includes('개인 지정') && document.getElementById('myNasEffectiveUrl').innerText.includes('/lee')")
        check('멤버 저장 낙관적 UI: 서버 응답 전에 개인 지정 배지·개인 주소 반영 < 1,000ms', TIMINGS['my_nas_save_optimistic_ms'] < 1000, TIMINGS['my_nas_save_optimistic_ms'])
        check('낙관 상태에서는 아직 서버 저장 전', member_row(ip1).get('nasUrl') == '')
        release_one()
        mem.wait_for_function("document.getElementById('toast').innerText.includes('내 NAS 설정을 저장했어요.')", timeout=8000)
        defer['actions'].discard('settings.myNas.update')
        check('멤버 저장 완료: 시트 nasUrl·nasFolderHint·nasUserHint 반영·카드 메모 표시',
              member_row(ip1).get('nasUrl') == 'https://nas.example.test/lee' and member_row(ip1).get('nasFolderHint') == '교육부 · 사진'
              and member_row(ip1).get('nasUserHint') == 'lee01' and '교육부 · 사진' in mem.inner_text('#myNasCard') and 'lee01' in mem.inner_text('#myNasCard'),
              member_row(ip1))
        check('저장 후 카드: 개인 지정 배지·공통 기본값 안내 유지', '개인 지정' in mem.inner_text('#myNasBadge') and 'https://global-nas.example.test/nas' in mem.inner_text('#myNasCard'))

        # 멤버 개인 URL 로 헤더 열기 — 모바일 FTP 뷰 → PC 보기(개인 웹주소 폴백) → 「열기 ↗」
        mem.locator('#topBarNas').click()
        mem.wait_for_selector('#nasMobilePanel')
        mem.locator('#nasViewToggle').click()
        mem.wait_for_selector('#nasPcPanel')
        check('개인 주소 지정 멤버: PC 보기 PC 경로 = 개인 웹주소 폴백·시트 열림', 'https://nas.example.test/lee' in mem.inner_text('#nasPcPathText') and mem.locator('#sheetWrap.hidden').count() == 0, mem.inner_text('#nasPcPanel'))
        op1 = mem.evaluate('(function(){ window.__opened = []; var el = document.getElementById("nasPcOpenBtn"); var t0 = performance.now(); el.click(); return {u: window.__opened.length ? window.__opened[0].u : "", delta: window.__opened.length ? window.__opened[0].t - t0 : 9999}; })()')
        TIMINGS['nas_open_personal_ms'] = round(op1['delta'], 1)
        check('개인 주소 지정 멤버: 헤더 클릭 → NAS 시트 → 「열기 ↗」 개인 URL 동기 window.open < 1,000ms',
              op1['u'] == 'https://nas.example.test/lee' and op1['delta'] < 1000, op1)
        mem.locator('#sheetWrap .sheet-title [data-action="close-sheet"]').click()
        mem.wait_for_function("document.getElementById('sheetWrap').classList.contains('hidden')", timeout=3000)

        # 스크린샷: 멤버의 내 NAS 접속 설정 카드 (390px) — 토스트 지우고 카드 상단 정렬
        mem.evaluate("var t=document.getElementById('toast'); if(t){t.classList.add('hidden'); t.textContent='';} var c=document.getElementById('myNasCard'); if(c && c.scrollIntoView) c.scrollIntoView({block:'start'});")
        mem.wait_for_timeout(150)
        mem.screenshot(path=str(SHOTS / 'v171-member-nas-settings.png'))
        check('스크린샷 저장(멤버 내 NAS 카드)', (SHOTS / 'v171-member-nas-settings.png').exists() and (SHOTS / 'v171-admin-member-nas-list.png').exists())
        check('멤버 설정 화면(390px): 가로 넘침 없음', mem.evaluate('document.documentElement.scrollWidth') <= 390)

        # XSS: 힌트 문자열이 실행되지 않고 글자 그대로
        xss = '<img src=x onerror="window.__xss=1">'
        mem.fill('#myNasFolderHint', xss)
        mem.evaluate("document.getElementById('toast').textContent='';")
        mem.locator('#myNasSaveBtn').click()
        mem.wait_for_function("document.getElementById('toast').innerText.includes('내 NAS 설정을 저장했어요.')", timeout=8000)
        xss_ran = mem.evaluate('window.__xss === undefined ? null : window.__xss')
        check('XSS 안전: 폴더 메모의 <img onerror> 실행 안 됨·이미지 노드 0·문자열 그대로 표시',
              xss_ran is None and mem.locator('#myNasCard img').count() == 0 and '<img' in mem.inner_text('#myNasCard'), (xss_ran, mem.inner_text('#myNasCard')[:150]))

        # 클라이언트 검증: javascript: URL 거부
        mem.fill('#myNasUrl', 'javascript:alert(1)')
        mem.evaluate("document.getElementById('toast').textContent='';")
        req_log.clear()
        mem.locator('#myNasSaveBtn').click()
        mem.wait_for_function("document.getElementById('toast').innerText.includes('NAS 주소는 http')", timeout=5000)
        check('멤버 카드 클라이언트 검증: javascript: 주소 저장 거부·토스트·서버 요청 없음·저장값 유지',
              'settings.myNas.update' not in [a for a, b in req_log] and member_row(ip1).get('nasUrl') == 'https://nas.example.test/lee',
              ([a for a, b in req_log], member_row(ip1).get('nasUrl')))
        mem.reload()
        mem.wait_for_selector('#tabBar button[data-view="settings"]')
        mem.locator('#tabBar button[data-view="settings"]').click()
        mem.wait_for_selector('#myNasForm')
        check('거부 후 새로고침: 개인 주소 그대로 유지', mem.input_value('#myNasUrl') == 'https://nas.example.test/lee')

        # 저장 실패 → 롤백
        mem.fill('#myNasUrl', 'https://nas.example.test/fail-lee')
        mem.fill('#myNasFolderHint', '실패 메모')
        fail_once['settings.myNas.update'] = True
        TIMINGS['my_nas_save_fail_rollback_ms'] = click_wait_ms(mem, '#myNasSaveBtn',
            "document.getElementById('toast').innerText.includes('NAS 설정을 저장하지 못했어요')", timeout=8000)
        check('멤버 저장 실패: 롤백(이전 주소·메모 복원) + 실패 토스트 < 1,000ms',
              TIMINGS['my_nas_save_fail_rollback_ms'] < 1000 and mem.input_value('#myNasUrl') == 'https://nas.example.test/lee'
              and 'https://nas.example.test/lee' in mem.inner_text('#myNasEffectiveUrl') and member_row(ip1).get('nasUrl') == 'https://nas.example.test/lee'
              and '저장하지 못했어요' in mem.inner_text('#toast'),
              (TIMINGS['my_nas_save_fail_rollback_ms'], mem.input_value('#myNasUrl'), mem.inner_text('#toast')))

        # 기본값으로 되돌리기 → 공통 기본값 폴백(낙관적)
        TIMINGS['my_nas_reset_ms'] = click_wait_ms(mem, '#myNasResetUrl',
            "document.getElementById('myNasBadge') && document.getElementById('myNasBadge').innerText.includes('공통 기본값') && document.getElementById('myNasEffectiveUrl').innerText.includes('global-nas.example.test')")
        mem.wait_for_function("document.getElementById('toast').innerText.includes('공통 기본값으로 되돌렸어요.')", timeout=8000)
        check('기본값으로 되돌리기: 개인 주소 비움·공통 기본값 배지·폴더/아이디 메모 유지 < 1,000ms',
              TIMINGS['my_nas_reset_ms'] < 1000 and member_row(ip1).get('nasUrl') == '' and member_row(ip1).get('nasFolderHint') == xss
              and member_row(ip1).get('nasUserHint') == 'lee01' and mem.input_value('#myNasUrl') == '', (TIMINGS['my_nas_reset_ms'], member_row(ip1)))
        mem.locator('#topBarNas').click()
        mem.wait_for_selector('#nasMobilePanel')
        mem.locator('#nasViewToggle').click()
        mem.wait_for_selector('#nasPcPanel')
        op2 = mem.evaluate('(function(){ window.__opened = []; var el = document.getElementById("nasPcOpenBtn"); var t0 = performance.now(); el.click(); return {u: window.__opened.length ? window.__opened[0].u : "", delta: window.__opened.length ? window.__opened[0].t - t0 : 9999}; })()')
        TIMINGS['nas_open_after_reset_ms'] = round(op2['delta'], 1)
        check('되돌린 뒤 헤더 클릭 → NAS 시트 → PC 보기 「열기 ↗」 공통 기본 URL 열림 < 1,000ms', op2['u'] == 'https://global-nas.example.test/nas' and op2['delta'] < 1000, op2)
        mem.locator('#sheetWrap .sheet-title [data-action="close-sheet"]').click()
        mem.wait_for_function("document.getElementById('sheetWrap').classList.contains('hidden')", timeout=3000)
        c2.close()

        # =========================================================
        # C. 데스크톱 1280×900 — 관리자 NAS 관리·멤버 카드
        # =========================================================
        c3 = new_ctx(1280, 900, mobile=False)
        desk = c3.new_page(); watch(desk, 'admin-desktop')
        desk.set_default_timeout(30000)
        desk.goto(BASE + '#token=' + ta)
        desk.wait_for_selector('.rooms-view .room-item[data-room-id="group"]')
        check('데스크톱 1280: 헤더 NAS ↗ 버튼(공통 기본값)', desk.is_visible('#topBarNas'))
        desk.locator('#tabBar button[data-view="settings"]').click()
        desk.wait_for_selector('#myNasForm')
        check('데스크톱 1280: 내 NAS 카드·가로 넘침 없음', desk.locator('#myNasCard').count() == 1 and desk.evaluate('document.documentElement.scrollWidth') <= 1280)
        desk.locator('[data-action="admin-open"][data-admin="nas"]').click()
        desk.wait_for_selector('.admin-nas-member')
        ov3 = overlay_overflow(desk)
        check('데스크톱 1280: 관리자 NAS 목록 9명·가로 넘침 없음',
              desk.locator('.admin-nas-member').count() == 9 and ov3['doc'] <= 1280 and ov3['b'] <= ov3['bc'] + 1, ov3)
        desk.screenshot(path=str(SHOTS / 'v171-admin-member-nas-desktop.png'))
        c3.close()

        browser.close()

    server.shutdown()
    check('콘솔·페이지 오류 0건', len(errors) == 0, errors[:6])

    budget_keys = ['admin_nas_open_ms', 'admin_nas_save_optimistic_ms', 'admin_nas_save_fail_rollback_ms',
                   'admin_nas_toggle_off_ms', 'nas_open_global_ms', 'my_nas_save_optimistic_ms',
                   'nas_open_personal_ms', 'my_nas_save_fail_rollback_ms', 'my_nas_reset_ms', 'nas_open_after_reset_ms']
    check('모든 측정 UI 반응 < 1,000ms 예산 충족', all(TIMINGS.get(k, 9999) < 1000 for k in budget_keys), {k: TIMINGS.get(k) for k in budget_keys})

    passed = sum(1 for c in CHECKS if c['ok'])
    failed = len(CHECKS) - passed
    report = {'passed': passed, 'failed': failed, 'total': len(CHECKS), 'checks': CHECKS, 'timings_ms': TIMINGS}
    (ROOT / 'tests' / 'v171_ui_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print('\n[타이밍 ms] ' + json.dumps(TIMINGS, ensure_ascii=False))
    print(f'\n=== v1.7.1 UI 결과: {passed}/{len(CHECKS)} 통과, 실패 {failed} ===')
    return 0 if failed == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
