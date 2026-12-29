#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v1.7.1 UI 검증 — 채팅방 공지(고정 바 접기/펼치기·이전 공지·관리자 등록/수정/고정 해제/삭제 vs 비관리자 읽기 전용),
NAS ↗ 버튼(설정됨/설정 안 됨), 버전 1.7.1/SW v8, 콘솔·페이지 오류 0,
그리고 <1,000ms 체감 지연 예산(캐시 방 전환·낙관적 공지 조작·NAS 열기).

사용: python3 tests/v170_ui_test.py
결과: tests/v170_ui_report.json
"""
import json
import os
import pathlib
import re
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

PORT = 8772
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
    """클릭 전 performance.now() → 조건 충족 후 performance.now() 차이(ms)."""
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
    check('index.html: ?v=1.7.7 자산·앱 v1.7.7',
          'app.js?v=1.7.7' in html_text and 'styles.css?v=1.7.7' in html_text and 'manifest.json?v=1.7.7' in html_text and '앱 v1.7.7' in html_text)
    check('sw.js: v9 캐시·SW_VERSION 1.7.1·?v=1.7.7 셸', "CACHE_NAME = 'church-task-talk-v15'" in sw_text and "SW_VERSION = '1.7.7'" in sw_text and './app.js?v=1.7.7' in sw_text)
    check('app.js: APP_VERSION 1.7.1·공지 바/이전 공지/낙관 공지·NAS 함수 포함',
          "var APP_VERSION = '1.7.7'" in app_text and 'function renderNoticeBarHtml' in app_text and 'function renderNoticeHistorySheet' in app_text
          and 'function submitNoticeEditor' in app_text and 'function openNasPortal' in app_text and 'function nasUrlSafe' in app_text)
    check('app.js: 관리자 전용 조건·동기 window.open·esc 렌더', 'state.me && state.me.isAdmin' in app_text and "window.open(url, '_blank', 'noopener,noreferrer')" in app_text and 'esc(n.title)' in app_text)
    check('styles.css: notice-bar·notice-admin·topbar-nas 스타일', '.notice-bar' in css_text and '.notice-admin' in css_text and '.topbar-nas' in css_text)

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
    p1 = env.ok('member.add', ta, name='이교역', role='전도사', group='pastor')['member']
    o1 = env.ok('member.add', ta, name='김사무', role='권사', group='office')['member']
    f1 = env.ok('member.add', ta, name='최관리', role='권사', group='facility')['member']
    tp1, to1, tf1 = p1['token'], o1['token'], f1['token']

    dm = env.ok('room.create', ta, type='direct', memberId=o1['id'])['room']
    dm_id = dm['id']
    gr = env.ok('room.create', ta, type='group', name='교역자방', memberIds=[p1['id']])['room']
    gr_id = gr['id']

    # 단체방(교역자방) 공지 — 비멤버 o1 에게 새지 않는지 확인용
    env.ok('notice.create', ta, roomId=gr_id, title='교역자방 전용 공지', body='교역자만 봐요', notifyPush=False)
    env.ok('notice.create', ta, roomId=dm_id, title='개인방 공지', body='1:1 방 공지 본문', notifyPush=False)

    # 전체 채팅방: 지난 공지(보관) + 현재 공지(XSS 문자열 포함)
    env.ok('notice.create', ta, roomId='group', title='지난 주 공지', body='지난 주에 고정했던 공지입니다.', notifyPush=False)
    xss_body = '<img src=x onerror="window.__xss=1">\n둘째 줄 공지 본문입니다.'
    env.ok('notice.create', ta, roomId='group', title='주보 접기 일정', body=xss_body, notifyPush=False)

    # 채팅 시드
    env.ok('group.post', ta, body='이번 주 토요일 봉사 일정을 확인해 주세요.', clientMsgId='seed-1')
    env.ok('group.post', to1, body='확인했습니다!', clientMsgId='seed-2')
    env.ok('task.create', ta, title='주보 접기', content='이번 주 주보를 접어 주세요.', targetIds=[o1['id'], f1['id']])

    defer = {'actions': set()}
    held_routes = []
    fail_once = {}
    req_log = []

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

    def table(*args):
        key = args[-1]
        return json.loads(env.ctx.eval('JSON.stringify(readTable_(%s))' % json.dumps(key)))

    errors = []

    def watch(page, tag):
        page.on('pageerror', lambda e: errors.append(f'{tag} pageerror: {e}'))
        page.on('console', lambda m: errors.append(f'{tag} console.error: {m.text}') if m.type == 'error' else None)

    with sync_playwright() as p:
        browser = p.chromium.launch()

        def new_ctx(width=390, height=844, mobile=True):
            ctx = browser.new_context(viewport={'width': width, 'height': height}, device_scale_factor=2, locale='ko-KR', timezone_id='Asia/Seoul', is_mobile=mobile, has_touch=mobile)
            ctx.route('**/api/exec', api_handler)
            ctx.route('https://nas.example.test/**', lambda r: r.fulfill(status=200, content_type='text/html; charset=utf-8', body='<html><body>NAS</body></html>'))
            init = ("try{localStorage.setItem('wt_api_v1', '%s');}catch(e){}" % API_URL +
                    "window.__opened=[]; (function(){var o=window.open; window.open=function(u){ window.__opened.push({u:String(u), t:performance.now()}); try{return o.apply(window, arguments);}catch(e){} };})();")
            ctx.add_init_script(init)
            return ctx

        # =========================================================
        # A. 관리자 모바일 390×844
        # =========================================================
        c1 = new_ctx()
        admin = c1.new_page(); watch(admin, 'admin-mobile')
        admin.set_default_timeout(30000)
        admin.goto(BASE + '#token=' + ta)
        admin.wait_for_selector('#tabBar button[data-view="group"]')
        admin.wait_for_selector('.rooms-view .room-item[data-room-id="group"]')
        check('상단 v1.7.1 · NAS 주소 없으면 헤더 NAS 버튼 숨김(v1.7.1 개인별 NAS)', admin.inner_text('#topbarVer').strip() == 'v1.7.7' and admin.locator('#topBarNas').count() == 0, admin.inner_text('#topBar'))

        # v1.7.1: NAS 미설정 → 헤더 버튼 숨김, 설정의 「내 NAS 접속 설정」 카드에서 주소 없음 안내
        t_card0 = admin.evaluate('performance.now()')
        admin.locator('#tabBar button[data-view="settings"]').click()
        admin.wait_for_selector('#myNasCard')
        TIMINGS['my_nas_card_open_ms'] = round(admin.evaluate('performance.now()') - t_card0, 1)
        card_txt = admin.inner_text('#myNasCard')
        check('NAS 미설정: 헤더 버튼 숨김 · 내 NAS 카드에 주소 없음·비밀번호 저장 안내', admin.locator('#topBarNas').count() == 0 and '주소 없음' in card_txt and '아직 NAS 주소가 없어요' in card_txt and '비밀번호는 보안상 앱에 저장하지 않아요' in card_txt, card_txt)
        check('내 NAS 설정 카드 열기 < 1,000ms', TIMINGS['my_nas_card_open_ms'] < 1000, TIMINGS['my_nas_card_open_ms'])
        admin.locator('#tabBar button[data-view="group"]').click()
        admin.wait_for_selector('.rooms-view .room-item[data-room-id="group"]')

        # 방 전환(전체 채팅방) — 첫 진입
        admin.locator('.room-item[data-room-id="group"]').click()
        admin.wait_for_selector('#groupScroll .msg-row')
        admin.wait_for_selector('#noticeBar:not(.hidden)')
        bar_txt = admin.inner_text('#noticeBar')
        check('전체 채팅방: 고정 공지 바 표시(📌 공지·제목·1줄 미리보기) — 접힌 상태', '📌 공지' in bar_txt and '주보 접기 일정' in bar_txt and '둘째 줄 공지 본문' in bar_txt and admin.get_attribute('#noticeBar', 'data-expanded') == '0', bar_txt)
        check('전체 채팅방: 관리자에게 ＋ 공지 버튼·이전 공지(📋) 버튼', admin.is_visible('#roomNoticeAdd') and '공지' in admin.inner_text('#roomNoticeAdd') and admin.is_visible('#roomNoticeHistory'))
        check('전체 채팅방: 접힌 상태에서는 관리자 수정/고정해제/삭제 버튼 없음', admin.locator('#noticeAdminActions').count() == 0)

        # 펼치기 / 접기 속도 + XSS 안전
        TIMINGS['notice_expand_ms'] = click_wait_ms(admin, '#noticeBar .notice-head', "document.querySelector('#noticeBar').getAttribute('data-expanded') === '1' && !!document.getElementById('noticeBody')")
        check('공지 펼치기 < 1,000ms', TIMINGS['notice_expand_ms'] < 1000, TIMINGS['notice_expand_ms'])
        body_txt = admin.inner_text('#noticeBody')
        xss_ran = admin.evaluate('window.__xss === undefined ? null : window.__xss')
        check('공지 펼침: 본문 전체 표시·관리자 버튼(수정·고정 해제·삭제) 표시',
              '둘째 줄 공지 본문입니다.' in body_txt and admin.locator('#noticeAdminActions button').count() == 3
              and '수정' in admin.inner_text('#noticeAdminActions') and '고정 해제' in admin.inner_text('#noticeAdminActions') and '삭제' in admin.inner_text('#noticeAdminActions'), admin.inner_text('#noticeAdminActions'))
        check('XSS 안전: 본문의 <img onerror> 가 실행되지 않고 글자 그대로 표시(이미지 노드 0)', xss_ran is None and admin.locator('#noticeBody img').count() == 0 and '<img' in body_txt, (xss_ran, body_txt[:80]))
        admin.screenshot(path=str(SHOTS / 'v170-02-notice-expanded-and-admin.png'))

        TIMINGS['notice_collapse_ms'] = click_wait_ms(admin, '#noticeBar .notice-head', "document.querySelector('#noticeBar').getAttribute('data-expanded') === '0' && !document.getElementById('noticeBody')")
        check('공지 접기 < 1,000ms·본문 숨김', TIMINGS['notice_collapse_ms'] < 1000 and admin.locator('#noticeBody').count() == 0, TIMINGS['notice_collapse_ms'])

        # 이전 공지(첫 열기 → 서버 목록 / 다시 열기 → 캐시 즉시)
        TIMINGS['history_first_open_ms'] = click_wait_ms(admin, '#roomNoticeHistory', "document.querySelector('#sheet') && document.querySelectorAll('#sheet .notice-hist-item').length === 2")
        check('이전 공지 첫 열기 < 1,000ms·현재 고정 + 지난 공지 2건(서버 목록)', TIMINGS['history_first_open_ms'] < 1000 and '고정 중' in admin.inner_text('#noticeHistoryList') and '지난 주 공지' in admin.inner_text('#noticeHistoryList'), admin.inner_text('#sheet')[:160])
        check('이전 공지 시트: 관리자에게 ＋ 공지 등록·수정·고정 해제·삭제 버튼', admin.locator('#sheet [data-action="open-notice-editor"]').count() >= 2 and admin.locator('#sheet [data-action="unpin-notice"]').count() == 1 and admin.locator('#sheet [data-action="delete-notice"]').count() >= 2)
        admin.locator('#sheet [data-action="close-sheet"]').first.click()
        admin.wait_for_function("document.getElementById('sheetWrap').classList.contains('hidden')")
        TIMINGS['history_cached_open_ms'] = click_wait_ms(admin, '#roomNoticeHistory', "document.querySelector('#sheet') && document.querySelectorAll('#sheet .notice-hist-item').length === 2")
        check('이전 공지 다시 열기(로컬 캐시) < 1,000ms·바로 목록 표시', TIMINGS['history_cached_open_ms'] < 1000, TIMINGS['history_cached_open_ms'])
        admin.locator('#sheet [data-action="close-sheet"]').first.click()
        admin.wait_for_function("document.getElementById('sheetWrap').classList.contains('hidden')")

        # 관리자 공지 등록 — 낙관적 UI(응답을 붙잡아 두고 화면이 먼저 바뀌는지)
        admin.locator('#roomNoticeAdd').click()
        admin.wait_for_selector('#noticeForm')
        check('공지 등록 시트: 제목·내용·알림 스위치·저장 버튼', admin.locator('#noticeTitle').count() == 1 and admin.locator('#noticeEditBody').count() == 1 and admin.locator('#noticeNotifyPush').count() == 1 and admin.locator('#noticeSaveBtn').count() == 1)
        admin.fill('#noticeTitle', '새 주일 공지')
        admin.fill('#noticeEditBody', '주일 예배 시간이 오전 10시로 바뀌었습니다.')
        admin.evaluate("document.getElementById('noticeNotifyPush').click()")
        defer['actions'].add('notice.create')
        TIMINGS['notice_create_optimistic_ms'] = click_wait_ms(admin, '#noticeSaveBtn', "document.querySelector('#noticeBar') && document.querySelector('#noticeBar').innerText.includes('새 주일 공지') && document.getElementById('sheetWrap').classList.contains('hidden')")
        opt_txt = admin.inner_text('#noticeBar')
        check('공지 등록 낙관적 UI: 서버 응답 전에 바·시트 닫힘이 먼저 바뀜 < 1,000ms', TIMINGS['notice_create_optimistic_ms'] < 1000 and '새 주일 공지' in opt_txt and '오전 10시' in opt_txt, (TIMINGS['notice_create_optimistic_ms'], opt_txt))
        check('낙관 상태: 바의 notice-id 가 임시(tmp-notice-) 상태', admin.get_attribute('#noticeBar', 'data-notice-id').startswith('tmp-notice-'), admin.get_attribute('#noticeBar', 'data-notice-id'))
        release_one()
        admin.wait_for_function("document.getElementById('toast').innerText.includes('공지를 등록·고정했어요')", timeout=8000)
        defer['actions'].discard('notice.create')
        new_id = admin.get_attribute('#noticeBar', 'data-notice-id')
        rows_n = [n for n in table(env, 'NOTICES') if n['title'] == '새 주일 공지']
        check('공지 등록 완료: 서버 NOTICES active 1행·채팅방.activeNoticeId 반영·바 id 가 실제 nt…', len(rows_n) == 1 and rows_n[0]['noticeId'] == new_id and new_id.startswith('nt') and rows_n[0]['status'] == 'active' and [r for r in table(env, 'ROOMS') if r['id'] == 'group'][0]['activeNoticeId'] == new_id, (new_id, rows_n[:1]))
        check('낙관적 등록 후 제목 유지·임시 id 사라짐', '새 주일 공지' in admin.inner_text('#noticeBar') and not admin.get_attribute('#noticeBar', 'data-notice-id').startswith('tmp-'))

        # 등록 실패 → 롤백 + 명확한 한국어 토스트
        active_before_fail = admin.inner_text('#noticeBar')
        admin.locator('#roomNoticeAdd').click()
        admin.wait_for_selector('#noticeForm')
        admin.fill('#noticeTitle', '실패할 공지')
        admin.fill('#noticeEditBody', '되돌려져야 합니다.')
        fail_once['notice.create'] = True
        TIMINGS['notice_create_fail_rollback_ms'] = click_wait_ms(admin, '#noticeSaveBtn', "document.getElementById('toast').innerText.includes('공지 등록에 실패')")
        after_fail = admin.inner_text('#noticeBar')
        check('공지 등록 실패: 바가 이전 공지로 롤백·실패 토스트 표시 < 1,000ms', TIMINGS['notice_create_fail_rollback_ms'] < 1000 and '실패할 공지' not in after_fail and '새 주일 공지' in after_fail and '실패' in admin.inner_text('#toast'), (after_fail, admin.inner_text('#toast')))

        # 관리자 수정 — 낙관적 UI + 버전 증가
        admin.locator('#noticeBar .notice-head').click()
        admin.wait_for_selector('#noticeAdminActions')
        admin.locator('#noticeAdminActions [data-action="open-notice-editor"]').click()
        admin.wait_for_selector('#noticeForm')
        check('수정 시트: 기존 제목·본문이 미리 채워짐', admin.input_value('#noticeTitle') == '새 주일 공지' and '오전 10시' in admin.input_value('#noticeEditBody'))
        admin.fill('#noticeTitle', '주일 예배 안내 (수정)')
        admin.fill('#noticeEditBody', '주일 예배는 오전 10시 30분에 드립니다.')
        defer['actions'].add('notice.update')
        TIMINGS['notice_update_optimistic_ms'] = click_wait_ms(admin, '#noticeSaveBtn', "document.querySelector('#noticeBody') && document.querySelector('#noticeBody').innerText.includes('오전 10시 30분')")
        check('공지 수정 낙관적 UI: 펼친 본문·제목이 즉시 바뀜 < 1,000ms', TIMINGS['notice_update_optimistic_ms'] < 1000 and '주일 예배 안내 (수정)' in admin.inner_text('#noticeBar'), admin.inner_text('#noticeBar'))
        release_one()
        admin.wait_for_function("document.getElementById('toast').innerText.includes('공지를 수정했어요')", timeout=8000)
        defer['actions'].discard('notice.update')
        upd_row = [n for n in table(env, 'NOTICES') if n['noticeId'] == new_id][0]
        check('공지 수정 완료: 서버 version 2·제목/본문 반영·updatedBy', upd_row['version'] == '2' or upd_row['version'] == 2, upd_row)
        check('수정 후 서버 원문 일치·updatedBy=관리자', upd_row['title'] == '주일 예배 안내 (수정)' and upd_row['body'] == '주일 예배는 오전 10시 30분에 드립니다.' and upd_row['updatedBy'] == admin_id, upd_row)

        # 고정 해제 — 낙관적
        TIMINGS['notice_unpin_optimistic_ms'] = click_wait_ms(admin, '#noticeAdminActions [data-action="unpin-notice"]', "document.getElementById('noticeBar').classList.contains('hidden')")
        check('고정 해제 낙관적: 바가 즉시 사라짐 < 1,000ms', TIMINGS['notice_unpin_optimistic_ms'] < 1000 and admin.locator('#noticeBar.hidden').count() == 1, TIMINGS['notice_unpin_optimistic_ms'])
        admin.wait_for_function("document.getElementById('toast').innerText.includes('공지 고정을 해제했어요')", timeout=8000)
        grow = [r for r in table(env, 'ROOMS') if r['id'] == 'group'][0]
        unp_row = [n for n in table(env, 'NOTICES') if n['noticeId'] == new_id][0]
        check('고정 해제 완료: 서버 status archived·채팅방.activeNoticeId 비움·바는 계속 숨김', unp_row['status'] == 'archived' and grow['activeNoticeId'] == '' and admin.locator('#noticeBar.hidden').count() == 1, (unp_row['status'], grow['activeNoticeId']))

        # 이전 공지에서 삭제(소프트) — 낙관적 제거
        admin.locator('#roomNoticeHistory').click()
        admin.wait_for_selector('#sheet .notice-hist-item')
        del_item = admin.locator('#sheet .notice-hist-item', has_text='주일 예배 안내 (수정)')
        check('고정 해제 후 이전 공지: 고정 중 없음·수정한 공지가 지난 공지로 표시', admin.locator('#sheet .notice-hist-item.active').count() == 0 and del_item.count() == 1, admin.inner_text('#sheet')[:120])
        before_cnt = admin.locator('#sheet .notice-hist-item').count()
        TIMINGS['notice_delete_optimistic_ms'] = click_wait_ms(admin, '#sheet .notice-hist-item:has-text("주일 예배 안내 (수정)") [data-action="delete-notice"]', "document.querySelectorAll('#sheet .notice-hist-item').length === %d" % (before_cnt - 1))
        check('공지 삭제 낙관적: 목록에서 즉시 사라짐 < 1,000ms', TIMINGS['notice_delete_optimistic_ms'] < 1000, TIMINGS['notice_delete_optimistic_ms'])
        admin.wait_for_function("document.getElementById('toast').innerText.includes('공지를 삭제했어요')", timeout=8000)
        del_row = [n for n in table(env, 'NOTICES') if n['noticeId'] == new_id][0]
        check('소프트 삭제 완료: 서버 행 유지·status deleted·목록 미노출', del_row['status'] == 'deleted' and admin.locator('#sheet .notice-hist-item', has_text='주일 예배 안내 (수정)').count() == 0, del_row['status'])
        admin.locator('#sheet [data-action="close-sheet"]').first.click()
        admin.wait_for_function("document.getElementById('sheetWrap').classList.contains('hidden')")

        # 스크린샷용 새 공지 등록 → 접힌 바(01) / 펼친 바(02 는 위에서 촬영)
        admin.locator('#roomNoticeAdd').click()
        admin.wait_for_selector('#noticeForm')
        admin.fill('#noticeTitle', '성탄 감사예배 안내')
        admin.fill('#noticeEditBody', '12월 25일 오전 10시 30분에 성탄 감사예배를 드립니다.\n모두 함께해 주세요.')
        admin.locator('#noticeSaveBtn').click()
        admin.wait_for_function("document.getElementById('toast').innerText.includes('공지를 등록·고정했어요')", timeout=8000)
        admin.wait_for_function("document.getElementById('noticeBar') && document.getElementById('noticeBar').innerText.includes('성탄 감사예배 안내') && !document.getElementById('noticeBar').classList.contains('hidden')", timeout=5000)
        admin.screenshot(path=str(SHOTS / 'v170-01-notice-bar-collapsed.png'))

        # 관리자 시스템 설정 — NAS 주소 클라이언트 검증·저장
        admin.locator('#tabBar button[data-view="settings"]').click()
        admin.wait_for_selector('#myNasForm')
        check('설정: 내 NAS 접속 설정 카드·관리자 멤버별 NAS 메뉴(주소 없음 → 헤더·바로가기 숨김)',
              admin.locator('#myNasCard').count() == 1 and admin.locator('[data-action="admin-open"][data-admin="nas"]').count() == 1 and admin.locator('#topBarNas').count() == 0 and admin.locator('#settingsNasLink').count() == 0)
        admin.locator('[data-action="admin-open"][data-admin="system"]').click()
        admin.wait_for_function("!!document.getElementById('nasPortalUrl')", timeout=8000)
        check('시스템 정보: NAS 외부접속 주소·PC 탐색기 안내 입력칸', admin.locator('#nasPortalUrl').count() == 1 and admin.locator('#nasSmbHint').count() == 1 and admin.input_value('#nasPortalUrl') == '')
        admin.fill('#nasPortalUrl', 'javascript:alert(1)')
        admin.locator('#systemForm button[type="submit"]').first.click()
        admin.wait_for_function("document.getElementById('toast').innerText.includes('NAS 주소는 http')", timeout=5000)
        srv_nas = json.loads(env.ctx.eval('JSON.stringify(getSetting_("nasPortalUrl", ""))'))
        check('NAS 주소 클라이언트 검증: javascript: 저장 거부(서버 값 그대로 빈 값)·토스트', srv_nas == '', srv_nas)
        admin.fill('#nasPortalUrl', 'https://nas.example.test/portal')
        admin.fill('#nasSmbHint', '\\\\NAS-TEST\\backup\\업무지시_자료')
        admin.locator('#systemForm button[type="submit"]').first.click()
        admin.wait_for_function("document.getElementById('toast').innerText.includes('설정을 저장했어요')", timeout=8000)
        srv_nas2 = json.loads(env.ctx.eval('JSON.stringify(getSetting_("nasPortalUrl", ""))'))
        srv_hint = json.loads(env.ctx.eval('JSON.stringify(getSetting_("nasSmbHint", ""))'))
        check('NAS 주소 저장: 서버 설정 nasPortalUrl·nasSmbHint 반영', srv_nas2 == 'https://nas.example.test/portal' and srv_hint == '\\\\NAS-TEST\\backup\\업무지시_자료', (srv_nas2, srv_hint))
        admin.locator('[data-action="admin-back"]').click()
        admin.wait_for_selector('#meForm')
        admin.wait_for_selector('#topBarNas')
        check('공통 주소 저장 후: 헤더 NAS 버튼·설정 NAS 바로가기 표시', admin.is_visible('#topBarNas') and admin.is_visible('#settingsNasLink'))

        # v1.7.6: NAS 설정됨 → 클릭 즉시 기기별 NAS 시트(모바일 390 → 휴대폰 FTP 뷰 · 서버 호출 없음)
        admin.evaluate('window.__opened = []; window.__t0 = performance.now()')
        admin.locator('#topBarNas').click()
        admin.wait_for_selector('#nasMobilePanel')
        opened0 = admin.evaluate('({sheet: !document.getElementById("sheetWrap").classList.contains("hidden"), delta: performance.now() - window.__t0, txt: document.getElementById("nasMobilePanel").innerText})')
        TIMINGS['nas_open_popup_ms'] = round(opened0['delta'], 1)
        check('NAS 설정됨: 클릭 즉시 기기별 NAS 시트(모바일→휴대폰 FTP 뷰·FTP 미설정 안내·<1,000ms)',
              opened0['sheet'] and '아직 휴대폰 FTP 주소가 설정되지 않았어요' in opened0['txt'] and opened0['delta'] < 1000, opened0)
        # 토글 → PC 내부 접속망 보기: 공통 웹 주소 폴백 + 「열기 ↗」
        admin.locator('#nasViewToggle').click()
        admin.wait_for_selector('#nasPcPanel')
        check('PC 내부 접속망 보기: 공통 기본 웹 주소 폴백 표시·「열기 ↗」 버튼',
              'https://nas.example.test/portal' in admin.inner_text('#nasPcPathText') and admin.locator('#nasPcOpenBtn').count() == 1, admin.inner_text('#nasPcPanel'))
        opened = admin.evaluate('(function(){ window.__opened = []; var el = document.getElementById("nasPcOpenBtn"); var t0 = performance.now(); el.click(); var t1 = performance.now(); return {u: window.__opened.length ? window.__opened[0].u : "", delta: window.__opened.length ? window.__opened[0].t - t0 : 9999, sync: t1 - t0}; })()')
        check('PC 「열기 ↗」: 클릭 핸들러 안에서 동기 window.open(주소 정확·await 없음) < 1,000ms',
              opened['u'] == 'https://nas.example.test/portal' and opened['delta'] < 1000, opened)
        admin.locator('#sheetWrap .sheet-title [data-action="close-sheet"]').click()
        admin.wait_for_function("document.getElementById('sheetWrap').classList.contains('hidden')", timeout=3000)
        admin.screenshot(path=str(SHOTS / 'v170-03-nas-button-header.png'))

        # 데스크톱 스크린샷용 상태로 복귀: 다시 전체 채팅방 화면(방 안 유지)
        admin.locator('#tabBar button[data-view="group"]').click()
        admin.wait_for_selector('#groupScroll .msg-row')
        admin.wait_for_selector('#noticeBar:not(.hidden)')
        c1.close()

        # =========================================================
        # B. 비관리자(김사무) 모바일 390×844 — 읽기 전용·방 격리
        # =========================================================
        c2 = new_ctx()
        mem = c2.new_page(); watch(mem, 'member-mobile')
        mem.set_default_timeout(30000)
        mem.goto(BASE + '#token=' + to1)
        mem.wait_for_selector('.rooms-view .room-item[data-room-id="group"]')
        mem.wait_for_selector('.rooms-view .room-item[data-room-id="' + dm_id.replace(':', '\\:') + '"]')
        room_ids = mem.evaluate("Array.from(document.querySelectorAll('.rooms-view .room-item')).map(function(e){return e.getAttribute('data-room-id');})")
        check('비관리자 방 목록: 전체 채팅방·1:1방은 보이고 교역자방·그 공지는 안 보임',
              'group' in room_ids and dm_id in room_ids and gr_id not in room_ids and '교역자방' not in mem.inner_text('.rooms-view'), room_ids)
        mem.locator('.room-item[data-room-id="group"]').click()
        mem.wait_for_selector('#groupScroll .msg-row')
        mem.wait_for_selector('#noticeBar:not(.hidden)')
        check('비관리자: 고정 공지 바 보임(성탄 감사예배 안내)·＋ 공지 버튼 없음·이전 공지 버튼 있음',
              '성탄 감사예배 안내' in mem.inner_text('#noticeBar') and mem.locator('#roomNoticeAdd').count() == 0 and mem.is_visible('#roomNoticeHistory'), mem.inner_text('#noticeBar'))
        mem.locator('#noticeBar .notice-head').click()
        mem.wait_for_selector('#noticeBody')
        check('비관리자: 공지 펼침 본문 보임·관리자 버튼(수정·고정해제·삭제) 전혀 없음', '성탄 감사예배를 드립니다' in mem.inner_text('#noticeBody') and mem.locator('#noticeAdminActions').count() == 0 and mem.locator('[data-action="unpin-notice"], [data-action="delete-notice"]').count() == 0)
        mem.locator('#roomNoticeHistory').click()
        mem.wait_for_selector('#sheet .notice-hist-item')
        check('비관리자 이전 공지: 목록 읽기만·공지 등록/삭제 버튼 없음',
              mem.locator('#sheet [data-action="open-notice-editor"]').count() == 0 and mem.locator('#sheet [data-action="delete-notice"]').count() == 0 and mem.locator('#sheet .notice-hist-item').count() >= 2, mem.inner_text('#sheet')[:160])
        mem.locator('#sheet [data-action="close-sheet"]').first.click()
        mem.wait_for_function("document.getElementById('sheetWrap').classList.contains('hidden')")

        # 새로고침(로컬 캐시 상태) 후 캐시된 방 전환 속도 — 추가 notice.list 없이 번들 activeNotice 로 즉시
        mem.reload()
        mem.wait_for_selector('.rooms-view .room-item[data-room-id="group"]')
        req_log.clear()
        TIMINGS['cached_room_switch_ms'] = click_wait_ms(mem, '.room-item[data-room-id="group"]', "document.querySelector('#noticeBar') && !document.querySelector('#noticeBar').classList.contains('hidden') && document.querySelector('#noticeBar').innerText.includes('성탄 감사예배 안내')")
        acts_during = [a for a, b in req_log]
        check('캐시된 방 전환: 공지 바 포함 < 1,000ms', TIMINGS['cached_room_switch_ms'] < 1000, TIMINGS['cached_room_switch_ms'])
        check('방 전환에 별도 notice.list 요청 없음(rooms.list/group.get 번들 activeNotice 사용)', 'notice.list' not in acts_during, acts_during)

        # 1:1 개인방 전환 — 그 방 공지 즉시 표시
        mem.locator('[data-action="leave-room"]').click()
        mem.wait_for_selector('.rooms-view .room-item')
        req_log.clear()
        TIMINGS['room_switch_dm_notice_ms'] = click_wait_ms(mem, '.room-item[data-room-id="' + dm_id + '"]', "document.querySelector('#noticeBar') && !document.querySelector('#noticeBar').classList.contains('hidden') && document.querySelector('#noticeBar').innerText.includes('개인방 공지')")
        check('1:1 개인방 전환: 그 방 공지만 표시(교역자방 공지 아님) < 1,000ms', TIMINGS['room_switch_dm_notice_ms'] < 1000 and admin_not_in(mem.inner_text('#noticeBar'), '교역자방'), (TIMINGS['room_switch_dm_notice_ms'], mem.inner_text('#noticeBar')))
        check('1:1 개인방: 컨트롤러에 notice.list 없이 바로 표시', 'notice.list' not in [a for a, b in req_log], [a for a, b in req_log])
        c2.close()

        # =========================================================
        # C. 데스크톱 1280×900 — 관리자
        # =========================================================
        c3 = new_ctx(1280, 900, mobile=False)
        desk = c3.new_page(); watch(desk, 'admin-desktop')
        desk.set_default_timeout(30000)
        desk.goto(BASE + '#token=' + ta)
        desk.wait_for_selector('.rooms-view .room-item[data-room-id="group"]')
        desk.locator('.room-item[data-room-id="group"]').click()
        desk.wait_for_selector('#noticeBar:not(.hidden)')
        check('데스크톱 1280: NAS ↗ 헤더 버튼·고정 공지 바 표시', desk.is_visible('#topBarNas') and '성탄 감사예배 안내' in desk.inner_text('#noticeBar'))
        desk.locator('#noticeBar .notice-head').click()
        desk.wait_for_selector('#noticeBody')
        check('데스크톱 1280: 공지 펼침·가로 넘침 없음·관리자 버튼 보임', desk.evaluate('document.documentElement.scrollWidth <= 1280') and desk.locator('#noticeAdminActions button').count() == 3)
        desk.screenshot(path=str(SHOTS / 'v170-04-desktop-notice-expanded.png'))
        c3.close()

        browser.close()

    server.shutdown()
    check('콘솔·페이지 오류 0건', len(errors) == 0, errors[:6])

    # 타이밍 요약
    budget_keys = ['my_nas_card_open_ms', 'notice_expand_ms', 'notice_collapse_ms', 'history_first_open_ms', 'history_cached_open_ms',
                   'notice_create_optimistic_ms', 'notice_create_fail_rollback_ms', 'notice_update_optimistic_ms',
                   'notice_unpin_optimistic_ms', 'notice_delete_optimistic_ms', 'nas_open_popup_ms',
                   'cached_room_switch_ms', 'room_switch_dm_notice_ms']
    check('모든 측정 UI 반응 < 1,000ms 예산 충족', all(TIMINGS.get(k, 9999) < 1000 for k in budget_keys), {k: TIMINGS.get(k) for k in budget_keys})

    passed = sum(1 for c in CHECKS if c['ok'])
    failed = len(CHECKS) - passed
    report = {'passed': passed, 'failed': failed, 'total': len(CHECKS), 'checks': CHECKS, 'timings_ms': TIMINGS}
    (ROOT / 'tests' / 'v170_ui_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print('\n[타이밍 ms] ' + json.dumps(TIMINGS, ensure_ascii=False))
    print(f'\n=== v1.7.1 UI 결과: {passed}/{len(CHECKS)} 통과, 실패 {failed} ===')
    return 0 if failed == 0 else 1


def admin_not_in(text, word):
    return word not in text


if __name__ == '__main__':
    sys.exit(main())
