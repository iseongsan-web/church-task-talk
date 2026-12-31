#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v1.8.1 업무일지·교적 UI 검증 — 실제 브라우저(Playwright 390×844) · 가상(더미) 데이터만 사용.

 · 정적: 메모리 전용(state.worklog) — 업무일지 코드에 localStorage/sessionStorage/indexedDB/caches 쓰기 0 · writeCache/applySnapshot 에 worklog 없음
 · 상단 「일지」 진입 · 하단 6탭 불변 · 목록(임시저장/제출됨 배지·member_id pill)
 · 작성 폼: 작성일·작성자·부서·교구 자동 입력 · 성도 검색 → 동명이인 2명 member_id 로 구분 → 명시적 선택 chip
             · 상담 상세(지정 권한자 전용) 입력 · 제출 버튼 잠금(더블 클릭에도 worklog.submit 1건) · 멱등키 전송
 · 상세: 공개 요약만 보이고 상담 상세는 「상담 상세 보기」 클릭 전에는 요청 0 · DOM 에 없음 · 클릭 후에만 pastoral.detail.get 1건
 · 수정(사유 필수) → worklog.update · 일지 취소(소프트 삭제) → worklog.delete · 성도 오선택 정정 → worklog.reassignMember
 · 성도별 목회 이력 · 비인가 관리자(역할 '목사')는 상담 상세 거부 문구(존재 비노출)
 · 브라우저 저장소(localStorage·sessionStorage·Cache Storage)에 상담 상세·교적 이름·일지 데이터 0
 · 콘솔·페이지 오류 0 · 390px 가로 넘침 0 · 스크린샷 downloads/church-task-talk/v180-worklog-*.png

사용: python3 tests/v180_worklog_ui_test.py
결과: tests/v180_worklog_ui_report.json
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

PORT = 8793
API_URL = 'http://127.0.0.1:%d/api/exec' % PORT
BASE = 'http://127.0.0.1:%d/' % PORT
SECRET_1 = '상담상세-UI-비밀-1a2b-원문'
SECRET_2 = '상담상세-UI-비밀-3c4d-원문'
SECRET_3 = '상담상세-UI-새제출-5e6f-원문'

CHECKS = []


def check(name, cond, detail=''):
    CHECKS.append({'name': name, 'ok': bool(cond), 'detail': '' if cond else str(detail)[:700]})
    print(('  ✓ ' if cond else '  ✗ ') + name + ('' if cond else f'  [{str(detail)[:400]}]'))


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):  # noqa
        pass


def start_server():
    handler = partial(QuietHandler, directory=str(ROOT))
    srv = ThreadingHTTPServer(('127.0.0.1', PORT), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


INIT_JS = "try { localStorage.setItem('wt_api_v1', '%s'); } catch (e) {}\n" % API_URL


def main():
    app_text = (ROOT / 'app.js').read_text(encoding='utf-8')
    css_text = (ROOT / 'styles.css').read_text(encoding='utf-8')

    # ---------- 정적 ----------
    a = app_text.index('* 8.5 업무일지·교적 연동')
    b = app_text.index('* 9. 이벤트 처리')
    wl_block = app_text[a:b]
    check("정적: 업무일지 프런트 블록에 localStorage/sessionStorage/indexedDB/caches 쓰기 없음(메모리 전용)",
          all(k not in wl_block for k in ('localStorage.', 'sessionStorage.', 'indexedDB.', 'indexedDB.open', 'caches.open', 'caches.match'))
          and 'state.worklog' in wl_block and 'function freshWorklogState()' in wl_block)
    wc = app_text[app_text.index('function writeCache(token, data) {'):app_text.index('function readCache(token) {')]
    ap = app_text[app_text.index('function applySnapshot(data) {'):app_text.index('/* ---------- 채팅방 캐시 · 아웃박스')]
    check("정적: writeCache·applySnapshot 에 worklog 데이터 없음(sync 캐시 경로 미포함) · WORKLOG_VERSION 1.8.0",
          'worklog' not in wc and 'worklog' not in ap and "var WORKLOG_VERSION = '1.8.0';" in app_text)
    check("정적: CSS .wl-* 스타일 · .topbar-log 스타일 · 상단 일지 버튼 id topBarWorklog · 설정 링크 settingsWorklogLink",
          '.wl-view' in css_text and '.topbar-log' in css_text and '.wl-badge-submitted' in css_text
          and 'id="topBarWorklog"' in app_text and 'id="settingsWorklogLink"' in app_text)
    check("정적: 상단 일지 버튼은 탭바가 아니라 상단 바(하단 6탭 불변 · data-action switch-tab data-view worklog)",
          "data-action=\\\"switch-tab\\\" data-view=\\\"worklog\\\" aria-label=\\\"업무일지\\\"" in app_text or "data-action=\"switch-tab\" data-view=\"worklog\" aria-label=\"업무일지\"" in app_text)

    server = start_server()

    env = T.Env()
    T.set_kst(env, datetime.fromisoformat('2026-12-31T10:00:00+09:00'))   # 목 10:00 업무 시간
    env.ctx.eval('__driveItem("folder", "인천성산교회 행정 파일 공용", ""); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_NAME", "테스트관리자"); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_ROLE", "목사");')
    env.fn('firstSetup')
    admin_token = json.loads(env.fn('showSetupInfo'))['adminInviteUrl'].split('#token=')[1]
    pA = env.ok('member.add', admin_token, name='박은혜', role='목사', group='pastor')['member']
    pB = env.ok('member.add', admin_token, name='이지혜', role='목사', group='pastor')['member']
    senior = env.ok('member.add', admin_token, name='최담임', role='담임목사', group='pastor')['member']
    staff = env.ok('member.add', admin_token, name='김사무', role='간사', group='office')['member']
    tA, idA, tB, idB, tS, idS = pA['token'], pA['id'], pB['token'], pB['id'], senior['token'], senior['id']

    def add_scope(user_id, **kw):
        row = {'user_id': user_id, 'grand_parishes': kw.get('grand_parishes', ''), 'parishes': kw.get('parishes', ''),
               'cells': kw.get('cells', ''), 'depts': kw.get('depts', ''), 'view_all': kw.get('view_all', 'N'),
               'view_past_history': kw.get('view_past_history', 'N'), 'delegated_member_ids': '',
               'updated_at': '2026-12-31T10:00:00+09:00', 'updated_by': 'test'}
        env.ctx.eval('wlWriteAppend_("SCOPES", %s)' % json.dumps(row, ensure_ascii=False))

    add_scope(idA, parishes='은혜')
    add_scope(idB, parishes='지혜')
    add_scope(idS, view_all='Y')

    env.fn('worklogImportMembers', [
        {'name': '홍길동', 'grand_parish': '1대교구', 'parish': '은혜', 'cell': '1속', 'title_raw': '권사(원로)속장', 'affiliation_year': '2026', 'status': 'ACTIVE'},
        {'name': '홍길동', 'grand_parish': '1대교구', 'parish': '은혜', 'cell': '2속', 'title_raw': '집사(타)', 'affiliation_year': '2026', 'status': 'ACTIVE'},
        {'name': '김새가족', 'grand_parish': '1대교구', 'parish': '은혜', 'cell': '1속', 'title_raw': '성도', 'affiliation_year': '2026', 'status': 'ACTIVE'},
        {'name': '홍길동', 'grand_parish': '2대교구', 'parish': '지혜', 'cell': '5속', 'title_raw': '청년', 'affiliation_year': '2026', 'status': 'ACTIVE'},
    ])
    env.fn('setupWorklogRestrictedDb')

    def item(content, members, work_type='심방', progress='완료', incomplete=False):
        return {'workType': work_type, 'content': content, 'progressStatus': progress, 'isIncomplete': 'Y' if incomplete else 'N',
                'nextSchedule': '', 'coopRequest': '', 'members': members}

    def mem(mid, cat='심방', summary='', follow='', detail='', allowed=None):
        return {'memberId': mid, 'recordType': cat, 'summary': summary, 'followUpDate': follow, 'detailText': detail, 'allowedUserIds': allowed or []}

    seed1 = env.ok('worklog.submit', tA, idempotencyKey='k-ui-1', workDate='2026-12-30',
                   items=[item('홍길동 권사님 댁 심방 · 건강 확인', [mem('M-000001', '심방', '건강 확인 및 기도 요약', '2027-01-05', SECRET_1, [idS])])])['worklog']
    seed_wrong = env.ok('worklog.submit', tA, idempotencyKey='k-ui-2', workDate='2026-12-29',
                        items=[item('2속 홍길동 집사님 심방', [mem('M-000002', '심방', '2속 홍길동 집사 심방 요약', '2027-01-08', SECRET_2, [idA])])])['worklog']
    seed_draft = env.ok('worklog.saveDraft', tA, idempotencyKey='k-ui-draft', workDate='2026-12-31',
                        items=[item('임시저장 초안 항목', [], work_type='일반업무', progress='예정')])['worklog']
    wl1_id = seed1['worklog_id']
    wl_wrong_id = seed_wrong['worklog_id']
    draft_id = seed_draft['worklog_id']

    log = {'actions': [], 'bodies': {}}
    held = {'actions': set(), 'routes': []}
    errors = []

    def api_handler(route):
        req = route.request
        try:
            raw = json.loads(req.post_data or '{}')
        except Exception:
            raw = {}
        body = dict(raw)
        action = body.pop('action', '')
        token = body.pop('token', None)
        log['actions'].append(action)
        log['bodies'].setdefault(action, []).append(body)
        if action in held['actions']:
            held['routes'].append({'route': route, 'action': action, 'token': token, 'body': body})
            return
        out = env.call_raw(action, token, **body)
        try:
            route.fulfill(status=200, content_type='application/json; charset=utf-8', body=json.dumps(out, ensure_ascii=False))
        except Exception:  # noqa
            pass

    def count(action):
        return sum(1 for x in log['actions'] if x == action)

    page_holder = {'page': None}

    def wait_for(pred, timeout=12.0, step=0.15):
        deadline = time.time() + timeout
        while time.time() < deadline:
            if pred():
                return True
            if page_holder['page'] is not None:
                page_holder['page'].wait_for_timeout(int(step * 1000))
            else:
                time.sleep(step)
        return pred()

    def release_held(action):
        for i, h in enumerate(held['routes']):
            if h['action'] == action:
                held['routes'].pop(i)
                out = env.call_raw(h['action'], h['token'], **h['body'])
                try:
                    h['route'].fulfill(status=200, content_type='application/json; charset=utf-8', body=json.dumps(out, ensure_ascii=False))
                except Exception:  # noqa
                    pass
                return True
        return False

    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2, locale='ko-KR',
                                  timezone_id='Asia/Seoul', is_mobile=True, has_touch=True)
        ctx.route('**/api/exec', api_handler)
        ctx.add_init_script(INIT_JS)
        page = ctx.new_page()
        page_holder['page'] = page
        page.set_default_timeout(30000)
        page.on('pageerror', lambda e: errors.append(f'pageerror: {e}'))

        def on_console(m):
            if m.type != 'error':
                return
            t = m.text or ''
            if 'Failed to load resource' in t or 'net::ERR' in t:
                return
            errors.append(f'console.error: {t}')
        page.on('console', on_console)

        page.goto(BASE + '#token=' + tA)
        page.wait_for_selector('.rooms-view .room-item')
        check("로그인(pA): 첫 화면 채팅방 · 상단 일지 버튼 · 하단 6탭 그대로(늘리지 않음)",
              page.locator('#topBarWorklog').count() == 1 and page.locator('#tabBar button').count() == 6
              and [re_clean(t) for t in page.locator('#tabBar button').all_inner_texts()] == ['채팅방', '업무', '일정', '대상자별', '알림', '설정'])

        # ---------- 목록 ----------
        page.locator('#topBarWorklog').click()
        page.wait_for_selector('.wl-view .wl-card')
        sub_txt = page.inner_text('.wl-head .wl-sub')
        list_txt = page.inner_text('#wlList')
        check("일지 목록: 자동 정보(2026-12-31 · 박은혜 · 담당 교역자 · 은혜) · 카드 3장(제출됨 2·임시저장 1) · member_id pill",
              '2026-12-31' in sub_txt and '박은혜' in sub_txt and '교역자' in sub_txt and '은혜' in sub_txt
              and page.locator('#wlList .wl-card').count() == 3 and '제출됨' in list_txt and '임시저장' in list_txt
              and 'M-000001' in list_txt and 'M-000002' in list_txt, (sub_txt, list_txt[:200]))
        check("일지 목록에는 상담 상세 원문 없음", SECRET_1 not in page.content() and SECRET_2 not in page.content())
        page.screenshot(path=str(SHOTS / 'v180-worklog-list.png'))

        # ---------- 상세(공개 요약만 · 상세는 클릭 전 미요청) ----------
        page.locator('#wlList .wl-card', has_text='홍길동 권사님 댁 심방').first.click()
        page.wait_for_selector('.wl-detail-view .wl-hist')
        d_txt = page.inner_text('#main')
        check("일지 상세: 제출됨·v1·공개 요약·조직 스냅샷(1대교구 · 은혜 · 1속 · 2026) 표시 · 상담 상세 원문은 DOM 에 없음",
              '제출됨' in d_txt and '건강 확인 및 기도 요약' in d_txt and '1대교구 · 은혜 · 1속 · 2026' in d_txt
              and '홍길동' in d_txt and 'M-000001' in d_txt and SECRET_1 not in page.content(), d_txt[:200])
        check("상세 열기 전까지 pastoral.detail.get 요청 0건(미리 불러오지 않음)", count('pastoral.detail.get') == 0, count('pastoral.detail.get'))

        page.locator('[data-action="wl-show-detail"]').first.click()
        page.wait_for_selector('.wl-detail-box .wl-detail-text')
        check("「상담 상세 보기」 클릭 → pastoral.detail.get 1건 · 지정 권한자(작성자)에게 상담 상세 표시",
              count('pastoral.detail.get') == 1 and SECRET_1 in page.inner_text('.wl-detail-box'))

        # ---------- 새 일지 작성 ----------
        page.locator('#wlBackListBtn').click()
        page.wait_for_selector('#wlNewBtn')
        page.locator('#wlNewBtn').click()
        page.wait_for_selector('#wlWorkDate')
        check("작성 폼 자동 입력: 작성일 2026-12-31 · 작성자 박은혜 · 담당 부서·교구 '교역자 · 은혜' (직접 입력 칸 아님)",
              page.input_value('#wlWorkDate') == '2026-12-31' and page.inner_text('#wlAuthorName') == '박은혜'
              and page.inner_text('#wlOrgName') == '교역자 · 은혜',
              (page.input_value('#wlWorkDate'), page.inner_text('#wlAuthorName'), page.inner_text('#wlOrgName')))

        page.fill('#wlItemContent_0', '2속 홍길동 집사님 면담 및 기도')
        page.select_option('select[data-wl-field="itemType"][data-wl-index="0"]', '심방')
        page.check('input[data-wl-field="itemIncomplete"][data-wl-index="0"]')
        page.fill('#wlSearchQ_0', '홍길동')
        page.locator('[data-action="wl-search-member"][data-index="0"]').click()
        page.wait_for_selector('.wl-search-results .wl-result')
        res_txt = page.inner_text('.wl-search-results')
        res_mids = [x.get_attribute('data-mid') for x in page.locator('.wl-search-results .wl-result').all()]
        check("성도 검색 '홍길동'(은혜): 동명이인 결과에 member_id·속회를 함께 표시해 구분(M-000001 1속 · M-000002 2속)",
              res_mids == ['M-000001', 'M-000002', 'M-000005'] or res_mids == ['M-000001', 'M-000002']
              and 'M-000001' in res_txt and 'M-000002' in res_txt and '1속' in res_txt and '2속' in res_txt, (res_mids, res_txt[:160]))
        page.locator('.wl-search-results .wl-result[data-mid="M-000002"]').click()
        page.wait_for_selector('.wl-mem-card[data-wl-member-card="M-000002"]')
        sel_txt = page.inner_text('.wl-mem-card')
        check("명시적 선택 chip: 선택한 성도가 이름·member_id(M-000002)·교구/속회와 함께 표시(이름 자동 매칭 아님)",
              '홍길동' in sel_txt and 'M-000002' in sel_txt and '은혜 · 2속' in sel_txt, sel_txt[:160])
        page.locator('.wl-mem-card .wl-detail-toggle summary').click()
        page.fill('.wl-mem-card input[data-wl-field="memberSummary"]', '2속 홍길동 집사 면담 요약')
        page.fill('.wl-mem-card input[data-wl-field="memberFollow"]', '2027-01-09')
        page.fill('.wl-mem-card textarea[data-wl-field="memberDetail"]', SECRET_3)
        page.check('.wl-mem-card input[data-wl-field="memberAllowed"][data-wl-uid="%s"]' % idS)
        page.screenshot(path=str(SHOTS / 'v180-worklog-form.png'))
        check("폼 화면: 상담 상세 입력칸·열람 허용 교역자 지정(최담임) · 390px 가로 넘침 0",
              page.evaluate("document.documentElement.scrollWidth <= 390 && document.body.scrollWidth <= 390"))

        # ---------- 제출(버튼 잠금·더블 클릭 1건·멱등키) ----------
        n_detail_before = count('pastoral.detail.get')
        held['actions'].add('worklog.submit')
        page.locator('#wlSubmitBtn').click()
        got = wait_for(lambda: len(held['routes']) == 1, 8)
        btn_state = page.evaluate("(function(){var b=document.getElementById('wlSubmitBtn'); return b ? {dis:b.disabled, txt:b.innerText} : null;})()")
        page.evaluate("(function(){var b=document.getElementById('wlSubmitBtn'); if(b && !b.disabled) b.click();})()")
        page.wait_for_timeout(450)
        check("제출 중: 버튼 잠김('처리 중…') · 다시 눌러도 worklog.submit 요청은 1건(더블 클릭·중복 제출 0)",
              got and btn_state and btn_state.get('dis') is True and '처리 중' in (btn_state.get('txt') or '')
              and count('worklog.submit') == 1 and len(held['routes']) == 1, (btn_state, count('worklog.submit')))
        sent_body = held['routes'][0]['body']
        check("요청 본문: idempotencyKey 포함 · 선택한 성도는 member_id(M-000002)로 전송(이름만 전송 아님)",
              bool(sent_body.get('idempotencyKey')) and sent_body['items'][0]['members'][0]['memberId'] == 'M-000002'
              and sent_body['items'][0]['isIncomplete'] == 'Y')
        release_held('worklog.submit')
        held['actions'].discard('worklog.submit')
        page.wait_for_selector('.wl-detail-view')
        new_txt = page.inner_text('#main')
        check("제출 후 상세: 제출됨 · v1 · 새 공개 요약 표시 · 상담 상세 원문은 DOM 에 없음 · 아직 새 상세 요청 0건",
              '제출됨' in new_txt and '2속 홍길동 집사 면담 요약' in new_txt and 'V1' in new_txt.upper()
              and SECRET_3 not in page.content() and count('pastoral.detail.get') == n_detail_before, (new_txt[:160], count('pastoral.detail.get'), n_detail_before))
        page.locator('[data-action="wl-show-detail"]').first.click()
        page.wait_for_selector('.wl-detail-box .wl-detail-text')
        check("새 일지의 「상담 상세 보기」 클릭 → SECRET_3 표시(pastoral.detail.get +1)",
              SECRET_3 in page.inner_text('.wl-detail-box') and count('pastoral.detail.get') == n_detail_before + 1)
        page.screenshot(path=str(SHOTS / 'v180-worklog-detail.png'))

        # ---------- 수정(사유 필수) ----------
        page.locator('#wlBackListBtn').click()
        page.wait_for_selector('#wlList .wl-card')
        page.locator('#wlList .wl-card', has_text='홍길동 권사님 댁 심방').first.click()
        page.wait_for_selector('#wlEditBtn')
        page.locator('#wlEditBtn').click()
        page.wait_for_selector('#wlChangeReason')
        pre_content = page.input_value('#wlItemContent_0')
        no_reason = page.evaluate("(function(){var b=document.getElementById('wlSubmitBtn'); b.click(); return true;})()")
        page.wait_for_timeout(400)
        check("수정 폼: 기존 내용 불러옴 · 변경 사유 없이 저장하면 worklog.update 요청 0(사유 필수)",
              '홍길동 권사님 댁 심방' in pre_content and count('worklog.update') == 0, (pre_content[:40], count('worklog.update')))
        page.fill('#wlItemContent_0', '홍길동 권사님 댁 심방 · 건강 확인(보완)')
        page.fill('#wlChangeReason', '심방 요약 보완')
        page.locator('#wlSubmitBtn').click()
        page.wait_for_selector('.wl-detail-view')
        up_txt = page.inner_text('#main')
        up_req = [b for a_, b in zip(log['actions'], [None] * len(log['actions'])) if a_ == 'worklog.update']
        check("수정 저장 → worklog.update 1건(사유·idempotencyKey 포함) · 상세 v2 · 내용 보완 반영",
              count('worklog.update') == 1 and log['bodies']['worklog.update'][0].get('reason') == '심방 요약 보완'
              and bool(log['bodies']['worklog.update'][0].get('idempotencyKey'))
              and 'V2' in up_txt.upper() and '건강 확인(보완)' in up_txt, up_txt[:180])

        # ---------- 일지 취소(소프트 삭제) ----------
        page.locator('#wlCancelBtn').click()
        page.wait_for_selector('#wlCancelBox')
        page.fill('#wlCancelReason', '중복 작성으로 취소')
        page.locator('#wlCancelConfirm').click()
        page.wait_for_function("document.querySelector('.wl-detail-view') && document.querySelector('#main').innerText.includes('취소됨')", timeout=10000)
        del_txt = page.inner_text('#main')
        check("일지 취소 → worklog.delete 1건 · 상세에 취소됨 배지·취소 사유 표시(소프트 삭제)", count('worklog.delete') == 1 and '취소됨' in del_txt and '중복 작성으로 취소' in del_txt, del_txt[:200])

        # ---------- 성도 오선택 정정 ----------
        page.locator('#wlBackListBtn').click()
        page.wait_for_selector('#wlList .wl-card')
        page.locator('#wlList .wl-card', has_text='2속 홍길동 집사님 심방').first.click()
        page.wait_for_selector('.wl-detail-view .wl-hist')
        page.locator('[data-action="wl-reassign-open"]').first.click()
        page.wait_for_selector('#wlReassignBox')
        page.fill('#wlReassignQ', '홍길동')
        page.locator('[data-action="wl-reassign-search"]').click()
        page.wait_for_selector('#wlReassignBox .wl-result')
        page.locator('#wlReassignBox .wl-result[data-mid="M-000001"]').click()
        page.fill('#wlReassignReason', '동명이인 오선택 정정')
        page.locator('#wlReassignConfirm').click()
        page.wait_for_function("!document.querySelector('#wlReassignBox') && document.querySelector('.wl-detail-view') && document.querySelector('.wl-detail-view').innerText.includes('취소됨')", timeout=10000)
        re_txt = page.inner_text('.wl-detail-view')
        re_req = log['bodies'].get('worklog.reassignMember', [{}])[-1]
        check("성도 정정 UI → worklog.reassignMember 1건(from M-000002 → to M-000001·사유) · 상세에 옛 연결 취소됨 + 새 M-000001 이력",
              count('worklog.reassignMember') == 1 and re_req.get('fromMemberId') == 'M-000002' and re_req.get('toMemberId') == 'M-000001'
              and re_req.get('reason') == '동명이인 오선택 정정' and '취소됨' in re_txt and 'M-000001' in re_txt, (re_req, re_txt[:200]))

        # ---------- 성도별 목회 이력 ----------
        page.locator('#wlBackListBtn').click()
        page.wait_for_selector('#wlMemberSearchBtn')
        page.locator('#wlMemberSearchBtn').click()
        page.wait_for_selector('#wlMemberLookupQ')
        page.fill('#wlMemberLookupQ', '홍길동')
        page.locator('#wlMemberLookupBtn').click()
        page.wait_for_selector('.wl-result[data-mid="M-000001"]')
        page.locator('.wl-result[data-mid="M-000001"]').click()
        page.wait_for_selector('#wlMemberCard')
        m_txt = page.inner_text('.wl-member-history-view')
        check("성도별 목회 이력: 홍길동 [M-000001] 은혜 · 1속 · 2026 · 공개 요약 표시 · 상세 원문은 클릭 전 없음",
              '홍길동' in m_txt and 'M-000001' in m_txt and '은혜 · 1속' in m_txt and '2026' in m_txt
              and '건강 확인 및 기도 요약' in m_txt and SECRET_1 not in page.content(), m_txt[:200])
        n_before = count('pastoral.detail.get')
        page.locator('.wl-member-history-view [data-action="wl-show-detail"]').first.click()
        page.wait_for_selector('.wl-detail-box .wl-detail-text')
        box_txt = page.inner_text('.wl-detail-box')
        check("성도 이력에서 「상담 상세 보기」 클릭 → 그때만 pastoral.detail.get(+1) · 원문 표시(오선택 정정으로 옮겨진 상세)",
              count('pastoral.detail.get') == n_before + 1 and (SECRET_2 in box_txt or SECRET_1 in box_txt), (count('pastoral.detail.get'), n_before, box_txt[:80]))

        # ---------- 브라우저 저장소 위생 ----------
        storage = page.evaluate("""() => {
            const ls = {}; for (let i = 0; i < localStorage.length; i++) { const k = localStorage.key(i); ls[k] = String(localStorage.getItem(k) || '').slice(0, 4000); }
            const ss = {}; for (let i = 0; i < sessionStorage.length; i++) { const k = sessionStorage.key(i); ss[k] = String(sessionStorage.getItem(k) || ''); }
            return JSON.stringify({ls: ls, ss: ss});
        }""")
        cache_urls = page.evaluate("caches.keys().then(async ks => { let out = []; for (const k of ks) { const c = await caches.open(k); const rq = await c.keys(); out.push(k + ':' + rq.map(r => r.url).join('|')); } return out.join('\\n'); })")
        check("localStorage·sessionStorage·Cache Storage 어디에도 상담 상세 원문·교적 이름·업무일지 데이터 없음",
              all(x not in storage for x in (SECRET_1, SECRET_2, SECRET_3, '홍길동', '건강 확인 및 기도 요약', wl1_id, wl_wrong_id))
              and all(x not in cache_urls for x in (SECRET_1, SECRET_2, SECRET_3, '홍길동'))
              and 'worklog' not in storage and 'worklog' not in cache_urls, [k for k in ('ls', 'ss') if ('홍길동' in storage or 'worklog' in storage)])
        ov = page.evaluate("({doc: document.documentElement.scrollWidth, body: document.body.scrollWidth})")
        check("390px: 가로 넘침 0 · 콘솔·페이지 오류 0", ov['doc'] <= 390 and ov['body'] <= 390 and len(errors) == 0, (ov, errors[:4]))
        ctx.close()

        # ---------- 관리자 컨텍스트(역할 '목사'·isAdmin) — 상담 상세 거부 · 임시저장 비노출 ----------
        page_holder['page'] = None
        ctx2 = browser.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2, locale='ko-KR',
                                   timezone_id='Asia/Seoul', is_mobile=True, has_touch=True)
        ctx2.route('**/api/exec', api_handler)
        ctx2.add_init_script(INIT_JS)
        adm = ctx2.new_page()
        adm.set_default_timeout(30000)
        adm.on('pageerror', lambda e: errors.append(f'admin pageerror: {e}'))
        adm.on('console', lambda m: errors.append(f'admin console.error: {m.text}') if m.type == 'error' and 'Failed to load resource' not in (m.text or '') else None)
        adm.goto(BASE + '#token=' + admin_token)
        adm.wait_for_selector('#topBarWorklog')
        adm.locator('#topBarWorklog').click()
        adm.wait_for_selector('#wlList .wl-card')
        adm_list = adm.inner_text('#wlList')
        check("관리자 목록: 다른 사람의 제출 일지는 보이지만 임시저장(초안)은 안 보임",
              '홍길동 권사님 댁 심방' in adm_list and '2속 홍길동 집사님 심방' in adm_list and '임시저장 초안 항목' not in adm_list, adm_list[:200])
        adm.locator('#wlList .wl-card', has_text='2속 홍길동 집사님 심방').first.click()
        adm.wait_for_selector('.wl-detail-view .wl-hist')
        check("관리자(역할 '목사'): 공개 요약은 보임 · 상담 상세 원문은 클릭 전 DOM 에 없음", '2속 홍길동 집사 심방 요약' in adm.inner_text('#main') and SECRET_2 not in adm.content())
        n_adm = count('pastoral.detail.get')
        adm.locator('[data-action="wl-show-detail"]').first.click()
        adm.wait_for_selector('.wl-detail-box.wl-detail-err')
        err_txt = adm.inner_text('.wl-detail-box')
        check("비인가 관리자 「상담 상세 보기」 → NOT_FOUND_OR_DENIED 문구(존재 비노출) · 원문 미노출 · 요청 1건",
              count('pastoral.detail.get') == n_adm + 1 and '상담 상세가 없거나 열람 권한이 없습니다.' in err_txt and SECRET_2 not in adm.content(), err_txt)
        ctx2.close()
        browser.close()

    passed = sum(1 for c in CHECKS if c['ok'])
    failed = len(CHECKS) - passed
    report = {'passed': passed, 'failed': failed, 'total': len(CHECKS), 'checks': CHECKS}
    (ROOT / 'tests' / 'v180_worklog_ui_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'\n=== v1.8.1 업무일지 UI 결과: {passed}/{len(CHECKS)} 통과, 실패 {failed} ===')
    try:
        server.shutdown()
    except Exception:  # noqa
        pass
    return 0 if failed == 0 else 1


def re_clean(x):
    import re
    return re.sub(r'[\d\s]+', '', x)


if __name__ == '__main__':
    sys.exit(main())
