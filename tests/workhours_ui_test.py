#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""업무 시간 밖 UI 검증 (390×844 모바일 뷰포트, 실제 백엔드 Code.gs 를 QuickJS 로 실행)

 · 일반 교역자: 비업무 시간에 앱을 열면 「지금은 업무 시간이 아니에요」 안내 화면(탭·＋·업무 숨김)
 · 관리자: 비업무 시간에도 업무 목록 그대로 + 상단 비업무 시간 안내 배지
 · 시계를 업무 시간으로 옮기면 자동 동기화(20초 폴링)로 목록이 열림

사용: python3 tests/workhours_ui_test.py
"""
import json
import os
import pathlib
import sys
import threading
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

API_URL = 'http://127.0.0.1:8766/api/exec'
BASE = 'http://127.0.0.1:8766/'
LABEL = '화~토 09:30~17:30 · 주일 08:00~20:00 (월요일 휴무)'


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):  # noqa
        pass


def start_server():
    handler = partial(QuietHandler, directory=str(ROOT))
    srv = ThreadingHTTPServer(('127.0.0.1', 8766), handler)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    return srv


CHECKS = []


def check(name, cond, detail=''):
    CHECKS.append({'name': name, 'ok': bool(cond), 'detail': '' if cond else str(detail)})
    print(('  ✓ ' if cond else '  ✗ ') + name + ('' if cond else f'  [{detail}]'))


def main():
    server = start_server()
    env = T.Env()
    T.set_kst(env, datetime.fromisoformat('2026-12-29T10:00:00+09:00'))  # 화 10:00 (업무 시간)
    env.ctx.eval('__driveItem("folder", "인천성산교회 행정 파일 공용", ""); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_NAME", "정광연"); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_ROLE", "목사");')
    env.fn('firstSetup')
    admin_token = json.loads(env.fn('showSetupInfo'))['adminInviteUrl'].split('#token=')[1]
    a = env.ok('member.add', admin_token, name='김은혜', role='전도사')['member']
    senior = env.ok('member.add', admin_token, name='담임목사A', role='담임목사', isAdmin=True)['member']
    t1 = env.ok('task.create', admin_token, title='주일 2부 예배 안내문 제작', content='이번 주 토요일까지 초안을 만들어 주세요.', targetIds=[a['id']])['taskId']

    def api_handler(route):
        req = route.request
        try:
            body = json.loads(req.post_data or '{}')
        except Exception:
            body = {}
        action = body.pop('action', '')
        token = body.pop('token', None)
        out = env.call_raw(action, token, **body)
        route.fulfill(status=200, content_type='application/json; charset=utf-8', body=json.dumps(out, ensure_ascii=False))

    errors = []
    with sync_playwright() as p:
        browser = p.chromium.launch()

        def new_ctx():
            ctx = browser.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2, locale='ko-KR', timezone_id='Asia/Seoul', is_mobile=True, has_touch=True)
            ctx.route('**/api/exec', api_handler)
            ctx.add_init_script("try{localStorage.setItem('wt_api_v1', '%s');}catch(e){}" % API_URL)
            return ctx

        def watch(page, tag):
            page.on('pageerror', lambda e: errors.append(f'{tag} pageerror: {e}'))
            page.on('console', lambda m: errors.append(f'{tag} console.error: {m.text}') if m.type == 'error' else None)

        # ---------- 비업무 시간: 화요일 19:00 ----------
        T.set_kst(env, datetime.fromisoformat('2026-12-29T19:00:00+09:00'))

        # 1) 일반 교역자 → 안내 화면
        ca = new_ctx()
        pa = ca.new_page(); watch(pa, 'member')
        pa.goto(BASE + '#token=' + a['token'])
        pa.wait_for_selector('.wh-block', timeout=30000)
        txt = pa.inner_text('.wh-block')
        check('일반 교역자 비업무 시간: 「지금은 업무 시간이 아니에요」 안내', '지금은 업무 시간이 아니에요' in txt, txt)
        check('안내 화면: 운영 시간(화~토 09:30~17:30 · 주일 08:00~20:00 · 월 휴무) 표시',
              '화~토 09:30~17:30' in txt and '주일 08:00~20:00' in txt and '월요일 휴무' in txt, txt)
        check('안내 화면: 다음 업무 시작 안내(내일(수요일) 09:30)', '다음 업무 시작' in txt and '내일(수요일) 09:30' in txt, txt)
        check('안내 화면: 업무 목록·탭바·＋ 버튼 숨김',
              pa.locator('.task-item').count() == 0 and not pa.is_visible('#tabBar') and not pa.is_visible('#fab'),
              (pa.locator('.task-item').count(), pa.is_visible('#tabBar'), pa.is_visible('#fab')))
        check('안내 화면: 관리자 배지 비노출', not pa.is_visible('#workBanner'))
        check('안내 화면: 제목·상단바 정상', '인천성산교회 업무지시' in pa.inner_text('#topBar') and '김은혜' in pa.inner_text('#topBar'), pa.inner_text('#topBar'))
        check('안내 화면: 가로 넘침 없음', pa.evaluate('document.documentElement.scrollWidth <= 390'))
        pa.screenshot(path=str(SHOTS / 'workhours-01-member-offhours.png'))

        # 2) 관리자 → 목록 그대로 + 상단 배지
        cadm = new_ctx()
        padm = cadm.new_page(); watch(padm, 'admin')
        padm.goto(BASE + '#token=' + admin_token)
        padm.wait_for_selector('#tabBar button[data-view="tasks"]', timeout=30000)
        padm.locator('#tabBar button[data-view="tasks"]').click()
        padm.wait_for_selector('.task-item', timeout=30000)
        check('관리자 비업무 시간: 업무 목록 정상 표시', padm.locator('.task-item').count() == 1 and '주일 2부 예배 안내문 제작' in padm.inner_text('.task-item'))
        check('관리자 비업무 시간: 상단 안내 배지 표시', padm.is_visible('#workBanner'), padm.inner_text('#workBanner'))
        bt = padm.inner_text('#workBanner') if padm.is_visible('#workBanner') else ''
        check('관리자 배지 문구: 비업무 시간·다음 시작·노출/알림 발송 안내',
              '현재 교역자·직원 비업무 시간' in bt and '내일(수요일) 09:30' in bt and '저장된 지시는 다음 업무 시간에 노출·알림 발송' in bt, bt)
        check('관리자 비업무 시간: ＋ 버튼·탭바 표시', padm.is_visible('#fab') and padm.is_visible('#tabBar'))
        padm.screenshot(path=str(SHOTS / 'workhours-02-admin-offhours.png'))
        # 관리자 새 업무 작성 화면까지 열림
        padm.locator('#fab').click()
        padm.wait_for_selector('#composeForm', timeout=15000)
        check('관리자 비업무 시간: 새 업무 작성 화면 열림', padm.is_visible('#composeTitle'))
        padm.locator('[data-action="close-overlay"]').click()
        padm.wait_for_selector('.task-item')
        # 두 번째 관리자(담임목사)도 동일
        csen = new_ctx()
        psen = csen.new_page(); watch(psen, 'senior')
        psen.goto(BASE + '#token=' + senior['token'])
        psen.wait_for_selector('#tabBar button[data-view="tasks"]', timeout=30000)
        psen.locator('#tabBar button[data-view="tasks"]').click()
        psen.wait_for_selector('.task-item', timeout=30000)
        check('두 번째 관리자(담임목사) 비업무 시간: 목록·배지·＋ 표시',
              psen.locator('.task-item').count() == 1 and psen.is_visible('#workBanner') and psen.is_visible('#fab'))
        psen.screenshot(path=str(SHOTS / 'workhours-04-senior-offhours.png'))
        csen.close()

        # ---------- 시계를 업무 시간(수 09:30)으로 → 자동 열림 ----------
        T.set_kst(env, datetime.fromisoformat('2026-12-30T09:30:00+09:00'))
        pa.wait_for_selector('#tabBar button[data-view="tasks"]', timeout=40000)  # 20초 폴링 동기화로 자동 전환
        pa.locator('#tabBar button[data-view="tasks"]').click()
        pa.wait_for_selector('.task-item', timeout=10000)
        check('업무 시간이 되면 일반 교역자 화면 자동으로 목록 열림(안내 화면 사라짐)',
              pa.locator('.wh-block').count() == 0 and pa.locator('.task-item').count() == 1 and pa.is_visible('#tabBar') and pa.is_visible('#fab'))
        check('업무 시간: 받은 업무 제목 표시', '주일 2부 예배 안내문 제작' in pa.inner_text('.task-item'))
        pa.screenshot(path=str(SHOTS / 'workhours-03-member-open.png'))

        # 관리자 배지: 업무 시간에는 사라짐
        padm.wait_for_function("document.getElementById('workBanner').classList.contains('hidden')", timeout=40000)
        check('관리자 배지: 업무 시간에는 숨김', not padm.is_visible('#workBanner'))

        ca.close(); cadm.close()
        browser.close()
    server.shutdown()

    check('콘솔·페이지 오류 0건', len(errors) == 0, errors[:5])

    passed = sum(1 for c in CHECKS if c['ok'])
    failed = len(CHECKS) - passed
    report = {'passed': passed, 'failed': failed, 'total': len(CHECKS), 'checks': CHECKS}
    (ROOT / 'tests' / 'workhours_ui_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print('\n=== 업무 시간 UI 결과: %d/%d 통과, 실패 %d ===' % (passed, len(CHECKS), failed))
    return 0 if failed == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
