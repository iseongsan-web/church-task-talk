#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v1.7.1 UI 검증 — 5탭(단체·업무·대상자별·알림·설정)·단체창·낙관 말풍선·실패 재보내기·업무로 배정·배지·
task.poll/group.poll 4/8/60초 폴링·백그라운드 업로드 큐·전역 배지·재시도·IndexedDB 복원·upload.list 배너·
17:30 안내·유동 근무·관리자 유동 설정·버전 1.7.1/SW v7 (390×844 모바일 + 1280 데스크톱).

사용: python3 tests/v160_ui_test.py
결과: tests/v160_ui_report.json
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

from playwright.sync_api import sync_playwright, expect  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
SHOTS = pathlib.Path('/workspace/downloads/church-task-talk')
SHOTS.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT / 'tests'))
import run_tests as T  # noqa: E402

PORT = 8771
API_URL = 'http://127.0.0.1:%d/api/exec' % PORT
BASE = 'http://127.0.0.1:%d/' % PORT

CHECKS = []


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


def dt_files(page, files):
    """files = [(name, text_or_size, mime)] → DataTransfer"""
    return page.evaluate_handle(
        """(files) => {
            const dt = new DataTransfer();
            for (const f of files) {
                const part = (typeof f.size === 'number') ? new Uint8Array(f.size) : f.text;
                dt.items.add(new File([part], f.name, {type: f.mime || 'application/octet-stream'}));
            }
            return dt;
        }""",
        [{'name': n, 'size': c, 'mime': m} if isinstance(c, int) else {'name': n, 'text': c, 'mime': m} for n, c, m in files],
    )


def main():
    # ---------- 정적 파일 검사 ----------
    html_text = (ROOT / 'index.html').read_text(encoding='utf-8')
    sw_text = (ROOT / 'sw.js').read_text(encoding='utf-8')
    app_text = (ROOT / 'app.js').read_text(encoding='utf-8')
    check('index.html: ?v=1.8.1 자산·앱 v1.8.1·전역 업로드 배지 요소',
          'app.js?v=1.8.1' in html_text and 'styles.css?v=1.8.1' in html_text and 'manifest.json?v=1.8.1' in html_text
          and '앱 v1.8.1' in html_text and 'id="uploadBadge"' in html_text)
    check('sw.js: v7 캐시·SW_VERSION 1.7.1·?v=1.8.1 셸', "CACHE_NAME = 'church-task-talk-v19'" in sw_text and "SW_VERSION = '1.8.1'" in sw_text and './app.js?v=1.8.1' in sw_text)
    check('sw.js notificationclick: view=group → openGroup 메시지', "data.view === 'group'" in sw_text and "type: 'openGroup'" in sw_text and "view: data.view || ''" in sw_text)
    check('app.js: APP_VERSION 1.7.1·4/8/60초 폴링 상수·document.hasFocus',
          "var APP_VERSION = '1.8.1'" in app_text and 'SYNC_FOCUSED_MS = 4000' in app_text and 'SYNC_UNFOCUSED_MS = 8000' in app_text
          and 'SYNC_HIDDEN_MS = 60000' in app_text and 'document.hasFocus' in app_text)
    check('app.js: group.poll·task.poll·clientMsgId·IndexedDB 복원·업로드 큐 코드 포함',
          "api('group.poll'" in app_text and "api('task.poll'" in app_text and 'clientMsgId' in app_text
          and "UPLOAD_IDB_NAME = 'wt_uploads_v1'" in app_text and 'function enqueueUploadJob' in app_text
          and 'function restoreUploadsFromIdb' in app_text and "api('upload.list'" in app_text and "api('upload.resume'" in app_text)
    check('app.js: 17:30 안내 fallback·유동 근무·facilityFlexHours·groupNotify UI',
          '화~토 09:30~17:30' in app_text and '유동 근무시간' in app_text and 'id="facilityFlexHours"' in app_text and 'id="groupNotify"' in app_text)

    # ---------- 환경 준비 ----------
    server = start_server()
    env = T.Env()
    T.set_kst(env, datetime.fromisoformat('2026-12-29T10:00:00+09:00'))  # 화 10:00 (업무 시간)
    env.ctx.eval('__driveItem("folder", "인천성산교회 행정 파일 공용", ""); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_NAME", "정광연"); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_ROLE", "목사");')
    env.fn('firstSetup')
    admin_token = json.loads(env.fn('showSetupInfo'))['adminInviteUrl'].split('#token=')[1]
    admin_id = env.ok('sync', admin_token)['me']['id']
    p1 = env.ok('member.add', admin_token, name='이교역', role='전도사', group='pastor')['member']
    o1 = env.ok('member.add', admin_token, name='김사무', role='권사', group='office')['member']
    f1 = env.ok('member.add', admin_token, name='최관리', role='권사', group='facility')['member']
    f2 = env.ok('member.add', admin_token, name='한공통', role='집사', group='facility', flexHours='N')['member']
    ta, tp1, to1, tf1, tf2 = admin_token, p1['token'], o1['token'], f1['token'], f2['token']

    # 단체창 시드 메시지
    gm1 = env.ok('group.post', ta, body='이번 주 토요일 봉사 일정을 확인해 주세요. 오전 9시에 모입니다.', clientMsgId='seed-1')
    gm2 = env.ok('group.post', to1, body='확인했습니다!', clientMsgId='seed-2')
    gm3 = env.ok('group.post', ta, body='주보 접기 담당은 김사무 권사님입니다.', clientMsgId='seed-3')
    # 업무방 시드
    t_room = env.ok('task.create', ta, title='주보 접기', content='이번 주 주보를 접어 주세요.', targetIds=[o1['id'], f1['id']])['taskId']

    defer = {'actions': set()}      # 이 액션 요청은 응답을 붙잡아 두었다가(release_one) 나중에 돌려준다 — 낙관적 UI 관찰용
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

    def pump_until(page, pred, timeout=20.0):
        deadline = time.time() + timeout
        while time.time() < deadline:
            if pred():
                return True
            if held_routes:
                release_one()
            page.wait_for_timeout(120)
        return pred()

    errors = []

    def watch(page, tag):
        page.on('pageerror', lambda e: errors.append(f'{tag} pageerror: {e}'))
        page.on('console', lambda m: errors.append(f'{tag} console.error: {m.text}') if m.type == 'error' else None)

    def table(*args):
        key = args[-1]
        return json.loads(env.ctx.eval('JSON.stringify(readTable_(%s))' % json.dumps(key)))

    with sync_playwright() as p:
        browser = p.chromium.launch()

        def new_ctx(width=390, height=844, mobile=True, init_js=''):
            ctx = browser.new_context(viewport={'width': width, 'height': height}, device_scale_factor=2, locale='ko-KR', timezone_id='Asia/Seoul', is_mobile=mobile, has_touch=mobile)
            ctx.route('**/api/exec', api_handler)
            script = "try{localStorage.setItem('wt_api_v1', '%s');}catch(e){}" % API_URL + (init_js or '')
            ctx.add_init_script(script)
            return ctx

        # =========================================================
        # B. 관리자(정광연) — 390×844 모바일
        # =========================================================
        c1 = new_ctx()
        admin = c1.new_page(); watch(admin, 'admin')
        admin.on('dialog', lambda d: d.accept())
        admin.set_default_timeout(30000)
        admin.goto(BASE + '#token=' + ta)
        admin.wait_for_selector('#tabBar button[data-view="group"]')
        admin.wait_for_selector('.rooms-view .room-item[data-room-id="group"]')
        tab_labels = [re.sub(r'\s+', ' ', t).strip() for t in admin.locator('#tabBar button').all_inner_texts()]
        check('6탭: 채팅방·업무·일정·대상자별·알림·설정', [re.sub(r'[\d\s]+', '', x) for x in tab_labels] == ['채팅방', '업무', '일정', '대상자별', '알림', '설정'], tab_labels)
        check('첫 화면: 기본 채팅방 탭(채팅방 목록)·상단 v1.7.1·＋ 채팅방 버튼', admin.locator('.rooms-view .room-item').count() >= 1 and admin.inner_text('#topbarVer').strip() == 'v1.8.1' and admin.is_visible('.rooms-add-btn') and not admin.is_visible('#fab'))
        check('채팅방 탭 data-view=group 이 첫 번째 탭', admin.locator('#tabBar button').first.get_attribute('data-view') == 'group')
        # 업무 탭: 기본 업무 카드·관리자 + 버튼
        admin.locator('#tabBar button[data-view="tasks"]').click()
        admin.wait_for_selector('.task-item')
        check('업무 탭: 업무 카드 + 관리자 ＋ 버튼 표시', admin.locator('.task-item').count() >= 1 and admin.is_visible('#fab'))

        # 채팅방 목록 → 전체 채팅방 열기
        admin.locator('#tabBar button[data-view="group"]').click()
        admin.wait_for_selector('.room-item[data-room-id="group"]')
        admin.locator('.room-item[data-room-id="group"]').click()
        admin.wait_for_selector('#groupScroll .msg-row')
        check('전체 채팅방: 시드 메시지 3개·날짜 구분선·발신자 이름', admin.locator('#groupScroll .msg-row').count() == 3
              and admin.locator('#groupScroll .date-divider').count() >= 1 and '토요일 봉사 일정' in admin.inner_text('#groupScroll') and '김사무' in admin.inner_text('#groupScroll'))
        check('전체 채팅방: 상단 제목 「채팅방」·방 헤더(전체 채팅방·5명)·입력창·📎·전송 버튼·drag dropzone',
              '채팅방' in admin.inner_text('#topBar') and '전체 채팅방' in admin.inner_text('#roomBar') and '5명' in admin.inner_text('#roomBar') and admin.locator('#groupInput').count() == 1
              and admin.locator('#groupFoot [data-dropzone="group"]').count() == 1 and admin.locator('#groupFoot .send-btn').count() == 1)
        check('전체 채팅방: 교역자(관리자)는 메시지마다 「업무로 배정」 버튼', admin.locator('#groupScroll .assign-btn').count() == 3, admin.locator('#groupScroll .assign-btn').count())
        check('전체 채팅방: 모바일 가로 넘침 없음', admin.evaluate('document.documentElement.scrollWidth <= 390'))
        admin.screenshot(path=str(SHOTS / 'v160-01-group-admin.png'))

        # 낙관적 UI: 전송 중 말풍선 → 서버 메시지로 교체 (group.post 응답을 잠시 붙잡아 둔다)
        defer['actions'].add('group.post')
        req_log.clear()
        admin.fill('#groupInput', '낙관적 전송 시험 메시지입니다')
        admin.locator('#groupFoot .send-btn').click()
        admin.wait_for_selector('#groupScroll .bubble.pending', timeout=3000)
        pending_txt = admin.evaluate("(() => { const el = document.querySelector('#groupScroll .bubble.pending'); return el ? el.innerText : ''; })()")
        check('낙관 말풍선: 즉시 「전송 중…」 표시·입력창 비움', '전송 중…' in pending_txt and '낙관적 전송' in pending_txt and admin.input_value('#groupInput') == '', pending_txt)
        gp_bodies = [b for a, b in req_log if a == 'group.post']
        check('group.post 요청에 clientMsgId 포함', bool(gp_bodies) and len(gp_bodies[-1].get('clientMsgId', '')) >= 8, gp_bodies[-1] if gp_bodies else None)
        release_one()
        admin.wait_for_function("!document.querySelector('#groupScroll .bubble.pending') && document.querySelector('#groupScroll').innerText.includes('낙관적 전송 시험 메시지입니다')", timeout=8000)
        defer['actions'].discard('group.post')
        last_g = [m for m in table(env, 'MESSAGES') if m['taskId'] == 'group'][-1]
        check('서버 반영: 같은 body·clientMsgId 로 단체 메시지 1건 저장', last_g['body'] == '낙관적 전송 시험 메시지입니다' and last_g['clientMsgId'].startswith('c'), last_g)

        # 실패 → 「전송 실패 · 다시 보내기」 → 같은 clientMsgId 재전송
        fail_once['group.post'] = True
        before_fail_msgs = len([m for m in table(env, 'MESSAGES') if m['taskId'] == 'group'])
        admin.fill('#groupInput', '실패 후 다시 보내는 메시지')
        admin.locator('#groupFoot .send-btn').click()
        admin.wait_for_selector('#groupScroll .bubble.failed .bubble-retry', timeout=6000)
        check('전송 실패 말풍선: 빨간 실패 표시 + 「전송 실패 · 다시 보내기」',
              '전송 실패 · 다시 보내기' in admin.inner_text('#groupScroll .bubble.failed') and admin.locator('#groupScroll .bubble.failed').count() == 1)
        check('실패 시 서버에는 저장되지 않음', len([m for m in table(env, 'MESSAGES') if m['taskId'] == 'group']) == before_fail_msgs)
        admin.locator('#groupScroll .bubble.failed .bubble-retry').click()
        admin.wait_for_function("document.querySelectorAll('#groupScroll .bubble.failed').length === 0 && document.querySelector('#groupScroll').innerText.includes('실패 후 다시 보내는 메시지') && !document.querySelector('#groupScroll .bubble.pending')", timeout=8000)
        retry_rows = [m for m in table(env, 'MESSAGES') if m['taskId'] == 'group' and m['body'] == '실패 후 다시 보내는 메시지']
        check('다시 보내기 성공: 서버에 1건만 추가(멱등)', len(retry_rows) == 1, len(retry_rows))

        # 업무로 배정 바텀시트
        admin.locator('#groupScroll .msg-row', has_text='토요일 봉사 일정').locator('.assign-btn').first.click()
        admin.wait_for_selector('#sheet #assignForm')
        title_val = admin.input_value('#assignTitle')
        seed1_body = '이번 주 토요일 봉사 일정을 확인해 주세요. 오전 9시에 모입니다.'
        check('배정 시트: 원본 미리보기·제목 자동(본문 앞 40자)·내용=원본 본문',
              admin.locator('#sheet .assign-origin').count() == 1 and title_val == seed1_body[:40]
              and admin.input_value('#assignContent') == seed1_body, (title_val, admin.input_value('#assignContent')[:60]))
        check('배정 시트: 대상자 직군 묶음(사무직원 1명·관리직원 2명·교역자 1명)·분류 자동',
              admin.locator('#assignPicks .group-block').count() == 3 and admin.locator('#assignPicks .group-block[data-group="office"] .pick-chip').count() == 1
              and '대상자 직군에 맞춰 자동' in admin.inner_text('#sheet'), admin.locator('#assignPicks .group-block').count())
        admin.locator('#assignPicks .pick-chip', has_text='김사무').click()
        admin.wait_for_function("document.querySelector('#sheet').innerText.includes('1명 선택')")
        on_cat = admin.locator('#assignCategories .cat-chip.on').inner_text()
        check('배정 시트: 사무직원 1명 선택 → 분류 자동 사무직원', on_cat == '사무직원', on_cat)
        admin.fill('#assignDue', '2027-01-03')
        admin.locator('#assignSubmit').click()
        admin.wait_for_function("document.getElementById('sheetWrap').classList.contains('hidden')", timeout=8000)
        admin.wait_for_selector('#groupScroll .assign-box', timeout=8000)
        # v1.7.4: 낙관 배지(저장 중) → 서버 확인(진짜 task id)까지 기다린 뒤 확인
        admin.wait_for_function("(() => { const b = document.querySelector('#groupScroll .assign-box:not(.optimistic)'); return b && (b.getAttribute('data-id') || '').startsWith('t'); })()", timeout=8000)
        box_txt = admin.inner_text('#groupScroll .assign-box')
        check('배정 성공: 메시지 아래 배지(📌 제목·김사무 미확인·대화방 열기)',
              '📌' in box_txt and '토요일 봉사' in box_txt and '김사무 미확인' in box_txt and '대화방 열기' in box_txt, box_txt)
        check('배정 성공: 단체창 시스템 메시지(📌 … 업무로 배정했습니다) 표시',
              any('업무로 배정했습니다' in t for t in admin.locator('#groupScroll .sys-msg').all_inner_texts()), admin.locator('#groupScroll .sys-msg').all_inner_texts())
        assigned_row = [t for t in table(env, 'TASKS') if t['originMessageId'] == gm1['messageId']]
        assigned_id = assigned_row[0]['id'] if assigned_row else ''
        assigned_targets = [x['memberId'] for x in table(env, 'TARGETS') if x['taskId'] == assigned_id]
        check('서버: originMessageId=원본 메시지·대상자 김사무 1명·분류 사무직원',
              len(assigned_row) == 1 and assigned_targets == [o1['id']] and assigned_row[0]['category'] == 'office', (len(assigned_row), assigned_targets))
        check('배정 후에도 시스템 메시지에는 「업무로 배정」 버튼 없음', admin.locator('#groupScroll .sys-msg .assign-btn').count() == 0)
        admin.screenshot(path=str(SHOTS / 'v160-02-group-assigned-badge.png'))

        # 개인창 반영: 업무 탭에 파생 업무 카드 + 단체창 pill
        admin.locator('#tabBar button[data-view="tasks"]').click()
        admin.wait_for_selector('.task-item')
        card = admin.locator('.task-item', has_text='토요일 봉사 일정')
        check('개인창(업무 탭): 파생 업무 카드 + 「채팅방」 pill', card.count() >= 1 and '채팅방' in card.first.inner_text(), card.first.inner_text() if card.count() else '')

        # 배지 클릭 → 파생 업무 대화방, task.poll 폴링(락 없는 폴링)
        admin.locator('#tabBar button[data-view="group"]').click()
        admin.wait_for_selector('#groupScroll .assign-box')
        req_log.clear()
        admin.locator('#groupScroll .assign-box').first.click()
        admin.wait_for_selector('#chatScroll .bubble', timeout=8000)
        head_txt = admin.inner_text('.overlay-head')
        check('배지 클릭 → 파생 업무 대화방: 제목·「채팅방에서 배정」·「채팅방 원본 보기」 링크',
              '채팅방에서 배정' in head_txt and '채팅방 원본 보기' in head_txt and admin.locator('.origin-link').count() == 1, head_txt)
        req_log.clear()   # 첫 열기(task.get 1회) 이후의 폴링만 본다
        admin.wait_for_timeout(5200)
        acts = [a for a, b in req_log]
        check('대화방 열림 중 task.poll 로 증분 폴링(5초 안 ≥1회)·task.get 재호출 없음',
              'task.poll' in acts and 'task.get' not in acts, acts)
        req_log.clear()
        admin.locator('.origin-link').click()
        admin.wait_for_function("document.getElementById('overlay').classList.contains('hidden') && document.querySelector('#groupScroll') && document.querySelector('#groupScroll .msg-row.highlight')", timeout=8000)
        around_posts = [b for a, b in req_log if a == 'group.get']
        check('「채팅방 원본 보기」: 오버레이 닫고 채팅방 해당 메시지로 이동(aroundMessageId·하이라이트)',
              any(p.get('aroundMessageId') == gm1['messageId'] for p in around_posts), around_posts)
        admin.screenshot(path=str(SHOTS / 'v160-03-group-origin-jump.png'))

        # group.poll 4초 폴링 + 외부 새 메시지 반영 + sync 대체
        req_log.clear()
        admin.wait_for_timeout(5200)
        acts = [a for a, b in req_log]
        check('채팅방 활성: 4초 폴링 group.poll 사용·그 사이 sync 를 대신함', acts.count('group.poll') >= 1 and 'sync' not in acts, acts)
        env.ok('group.post', tp1, body='바깥에서 보낸 새 단체 메시지', clientMsgId='outside-1')
        admin.wait_for_function("document.querySelector('#groupScroll') && document.querySelector('#groupScroll').innerText.includes('바깥에서 보낸 새 단체 메시지')", timeout=8000)
        check('다른 사람이 보낸 메시지가 group.poll 로 자동 반영', '바깥에서 보낸 새 단체 메시지' in admin.inner_text('#groupScroll'))

        # 단체창 알림 → 알림 탭에 💬 → 누르면 단체창으로
        env.ok('group.post', to1, body='관리자 알림 확인용', clientMsgId='notif-grp-1')
        admin.locator('#tabBar button[data-view="tasks"]').click()
        admin.wait_for_selector('.task-item')
        admin.locator('[data-action="refresh-now"]').click()
        admin.wait_for_function("document.getElementById('toast').innerText.includes('새로고침')", timeout=10000)
        admin.locator('#tabBar button[data-view="notifs"]').click()
        admin.wait_for_selector('.notif-item')
        g_notif = admin.locator('.notif-item[data-kind="group"]', has_text='전체 채팅방 · 김사무')
        check('알림 탭: 채팅방 알림(type=group) 💬 아이콘·제목 표시', g_notif.count() >= 1 and '💬' in g_notif.first.inner_text(), admin.locator('.notif-item').all_inner_texts()[:3])
        g_notif.first.click()
        admin.wait_for_function("document.querySelector('#groupScroll') && document.querySelector('#groupScroll').innerText.includes('관리자 알림 확인용') && document.querySelector('#topBar').innerText.includes('채팅방') && document.querySelector('#roomBar') && document.querySelector('#roomBar').innerText.includes('전체 채팅방')", timeout=10000)
        check('채팅방 알림 클릭 → 전체 채팅방으로 이동', '채팅방' in admin.inner_text('#topBar') and '관리자 알림 확인용' in admin.inner_text('#groupScroll'))

        # 백그라운드 업로드 큐: 업로드 중에도 입력·전송 가능 + 전역 배지 (upload.simple 응답을 붙잡아 둔다)
        defer['actions'].add('upload.simple')
        dt = dt_files(admin, [(f'업로드시험_{i}.txt', f'내용 {i}', 'text/plain') for i in (1, 2, 3)])
        admin.dispatch_event('#groupFoot .composer', 'drop', {'dataTransfer': dt})
        admin.wait_for_selector('#groupFoot .composer .file-chip', timeout=8000)
        check('단체창 첨부: 드롭으로 파일 3개 칩 표시·개수 안내', admin.locator('#groupFoot .file-chip').count() == 3 and '총 3개' in admin.inner_text('#groupFoot .composer'), admin.locator('#groupFoot .file-chip').count())
        admin.fill('#groupInput', '파일 세 개와 함께 보내는 메시지')
        admin.locator('#groupFoot .send-btn').click()
        admin.wait_for_function("(() => { const el = document.getElementById('uploadBadge'); return el && !el.classList.contains('hidden'); })()", timeout=8000)
        badge_txt = admin.inner_text('#uploadBadge')
        check('업로드 중 전역 배지 「📎 업로드 N건 · P%」 표시', '📎 업로드' in badge_txt and '%' in badge_txt and len(held_routes) >= 1, (badge_txt, len(held_routes)))
        check('업로드 중에도 입력창·전송 버튼 활성(비차단)', admin.is_enabled('#groupInput') and admin.is_enabled('#groupFoot .send-btn'))
        admin.fill('#groupInput', '업로드 중에 보내는 두 번째 메시지')
        admin.locator('#groupFoot .send-btn').click()
        admin.wait_for_function("document.querySelector('#groupScroll').innerText.includes('업로드 중에 보내는 두 번째 메시지')", timeout=6000)
        check('업로드 중 다른 메시지 전송 성공(백그라운드 큐)', any(m['body'] == '업로드 중에 보내는 두 번째 메시지' for m in table('MESSAGES') if m['taskId'] == 'group'))
        ok_uploads = pump_until(admin, lambda: len([f for f in table('FILES') if f['taskId'] == 'group' and f['name'].startswith('업로드시험_')]) == 3, 25)
        defer['actions'].discard('upload.simple')
        check('붙잡아 둔 upload.simple 응답을 풀면 3개 파일 순차 업로드 완료(FILES 3행)', ok_uploads, len([f for f in table('FILES') if f['name'].startswith('업로드시험_')]))
        admin.wait_for_function("(() => { const el = document.getElementById('uploadBadge'); return !el || el.classList.contains('hidden'); })()", timeout=15000)
        admin.wait_for_function("(() => { const rows=[...document.querySelectorAll('#groupScroll .msg-row')]; const r=rows.find(x=>x.innerText.includes('파일 세 개와 함께 보내는 메시지')); return r && r.querySelectorAll('.att-file').length === 3; })()", timeout=10000)
        up_files = [f for f in table(env, 'FILES') if f['taskId'] == 'group' and f['name'].startswith('업로드시험_')]
        check('3개 파일 모두 단체 메시지에 첨부·FILES 3행 저장', len(up_files) == 3, len(up_files))
        admin.screenshot(path=str(SHOTS / 'v160-04-group-uploaded.png'))

        # 업로드 실패 → 남은 파일 다시 시도
        fail_once['upload.simple'] = True
        dt = dt_files(admin, [('재시도_자료.txt', '다시 시도할 내용', 'text/plain')])
        admin.dispatch_event('#groupFoot .composer', 'drop', {'dataTransfer': dt})
        admin.wait_for_selector('#groupFoot .composer .file-chip', timeout=6000)
        admin.fill('#groupInput', '재시도 업로드 시험')
        admin.locator('#groupFoot .send-btn').click()
        admin.wait_for_selector('#groupUploadProgress .up-error', timeout=8000)
        check('업로드 실패: 진행 영역에 오류 + 「남은 파일 다시 시도」 버튼',
              admin.locator('#groupUploadProgress [data-action="retry-upload"]').count() == 1 and '남은 파일 다시 시도' in admin.inner_text('#groupUploadProgress'))
        admin.locator('#groupUploadProgress [data-action="retry-upload"]').click()
        admin.wait_for_function("document.querySelector('#groupScroll').innerText.includes('재시도_자료.txt')", timeout=15000)
        retry_files = [f for f in table(env, 'FILES') if f['name'] == '재시도_자료.txt']
        check('다시 시도 후 첨부 완료·FILES 1행', len(retry_files) == 1 and retry_files[0]['taskId'] == 'group', len(retry_files))

        # 관리자: 멤버 유동 근무 pill·수정 폼·저장
        admin.locator('#tabBar button[data-view="settings"]').click()
        admin.wait_for_selector('#meForm')
        check('설정 하단: 앱 v1.8.1 · 서버 v1.8.1', '앱 v1.8.1 · 서버 v1.8.1' in admin.inner_text('#main'), admin.inner_text('#main')[-120:])
        admin.locator('[data-action="admin-open"][data-admin="members"]').click()
        admin.wait_for_selector('#adminAddForm')
        check('교역자·직원 관리: 관리직원(최관리)에 「유동 근무」 pill·개별 N(한공통)에는 없음',
              '유동 근무' in admin.locator('.admin-member', has_text='최관리').inner_text()
              and '유동 근무' not in admin.locator('.admin-member', has_text='한공통').inner_text(),
              (admin.locator('.admin-member', has_text='최관리').inner_text(), admin.locator('.admin-member', has_text='한공통').inner_text()))
        admin.locator('.admin-member', has_text='최관리').locator('[data-action="member-edit"]').click()
        admin.wait_for_selector('#editFlexHours')
        opts = admin.locator('#editFlexHours option').all_inner_texts()
        check('멤버 수정 폼: 근무시간 select(자동·유동·공통) · 기본 선택 자동',
              opts == ['근무시간: 자동(역할 기본)', '유동(언제든)', '공통(09:30~17:30)'] and admin.input_value('#editFlexHours') == '', opts)
        admin.select_option('#editFlexHours', 'N')
        admin.locator('#memberEditForm button[type="submit"]').click()
        admin.wait_for_function("document.getElementById('toast').innerText.includes('저장했어요')", timeout=8000)
        admin.wait_for_function("!document.getElementById('memberEditForm')", timeout=8000)
        f1_row = [m for m in table(env, 'MEMBERS') if m['id'] == f1['id']][0]
        check('유동 → 공통(N) 저장: 서버 flexHours=N·카드 pill 사라짐',
              f1_row['flexHours'] == 'N' and '유동 근무' not in admin.locator('.admin-member', has_text='최관리').inner_text(), f1_row['flexHours'])
        admin.locator('.admin-member', has_text='최관리').locator('[data-action="member-edit"]').click()
        admin.wait_for_selector('#editFlexHours')
        admin.select_option('#editFlexHours', '')
        admin.locator('#memberEditForm button[type="submit"]').click()
        admin.wait_for_function("document.getElementById('toast').innerText.includes('저장했어요')", timeout=8000)
        admin.wait_for_function("!document.getElementById('memberEditForm')", timeout=8000)
        f1_row2 = [m for m in table(env, 'MEMBERS') if m['id'] == f1['id']][0]
        check('자동("")으로 되돌리면 서버 flexHours=""·역할 기본(유동) pill 복귀',
              f1_row2['flexHours'] == '' and '유동 근무' in admin.locator('.admin-member', has_text='최관리').inner_text(), f1_row2['flexHours'])
        # 시스템 정보 토글
        admin.locator('[data-action="admin-back"]').click()
        admin.wait_for_selector('#meForm')
        admin.locator('[data-action="admin-open"][data-admin="system"]').click()
        admin.wait_for_function("!!document.getElementById('facilityFlexHours')", timeout=8000)
        # 스위치 체크박스는 CSS 로 숨겨(0×0) 두므로 checked 상태·클릭은 DOM 으로 확인한다
        chk = admin.evaluate("({flex: document.getElementById('facilityFlexHours').checked, grp: document.getElementById('groupNotify').checked})")
        check('시스템 정보: 관리직원 유동 근무·채팅방 알림 토글 기본 켜짐', chk == {'flex': True, 'grp': True}, chk)
        admin.evaluate("document.getElementById('groupNotify').click()")
        admin.locator('#systemForm button[type="submit"]').first.click()
        admin.wait_for_function("document.getElementById('toast').innerText.includes('설정을 저장')", timeout=8000)
        st_g = json.loads(env.ctx.eval('JSON.stringify(getSetting_("groupNotify", "Y"))'))
        check('채팅방 알림 토글 끔 저장: 서버 groupNotify=N', st_g == 'N', st_g)
        admin.evaluate("document.getElementById('groupNotify').click()")
        admin.locator('#systemForm button[type="submit"]').first.click()
        admin.wait_for_function("document.getElementById('toast').innerText.includes('설정을 저장')", timeout=8000)
        st_g2 = json.loads(env.ctx.eval('JSON.stringify(getSetting_("groupNotify", "Y"))'))
        check('채팅방 알림 토글 다시 켬: 서버 groupNotify=Y', st_g2 == 'Y', st_g2)
        admin.locator('[data-action="admin-back"]').click()
        admin.wait_for_selector('#meForm')
        c1.close()

        # =========================================================
        # C. 사무직원(김사무) — 390×844
        # =========================================================
        env.ok('group.post', ta, body='사무직원 안 읽음 배지 확인용 메시지', clientMsgId='unread-o1-seed')
        expected_unread_o1 = env.ok('sync', to1)['group']['unreadCount']
        c2 = new_ctx()
        po = c2.new_page(); watch(po, 'office'); po.set_default_timeout(30000)
        po.goto(BASE + '#token=' + to1)
        po.wait_for_selector('.rooms-view .room-item[data-room-id="group"]')
        badge_before = po.locator('#tabBar button[data-view="group"] .tab-badge')
        check('사무직원: 안 읽은 채팅 메시지 → 채팅방 탭 배지(서버 unreadCount 와 일치)',
              expected_unread_o1 >= 1 and badge_before.count() == 1 and badge_before.inner_text().strip() == str(expected_unread_o1),
              (expected_unread_o1, badge_before.count(), badge_before.inner_text() if badge_before.count() else ''))
        po.locator('#tabBar button[data-view="tasks"]').click()
        po.wait_for_selector('.task-item')
        check('사무직원: 업무 탭 + 버튼(＋) 숨김(교역자 이상만 작성)', po.locator('#fab').count() == 0 or not po.is_visible('#fab'))
        po.locator('#tabBar button[data-view="group"]').click()
        po.wait_for_selector('.room-item[data-room-id="group"]')
        po.locator('.room-item[data-room-id="group"]').click()
        po.wait_for_selector('#groupScroll .msg-row')
        check('사무직원 전체 채팅방: 열람 후 배지 사라짐·메시지 표시', po.locator('#tabBar button[data-view="group"] .tab-badge').count() == 0 and '토요일 봉사 일정' in po.inner_text('#groupScroll'))
        check('사무직원: 「업무로 배정」 버튼 없음(교역자 이상만)', po.locator('#groupScroll .assign-btn').count() == 0)
        po.fill('#groupInput', '사무직원도 채팅방에 글을 씁니다')
        po.locator('#groupFoot .send-btn').click()
        po.wait_for_function("document.querySelector('#groupScroll').innerText.includes('사무직원도 채팅방에 글을 씁니다') && !document.querySelector('#groupScroll .bubble.pending')", timeout=8000)
        check('사무직원: 채팅방 글쓰기 허용·서버 저장', any(m['body'] == '사무직원도 채팅방에 글을 씁니다' and m['senderId'] == o1['id'] for m in table(env, 'MESSAGES') if m['taskId'] == 'group'))
        po.screenshot(path=str(SHOTS / 'v160-05-group-office.png'))

        # 사무직원: 업무 대화방 댓글 낙관 + 상태 낙관/롤백
        po.locator('#tabBar button[data-view="tasks"]').click()
        po.wait_for_selector('.task-item')
        po.locator('.task-item', has_text='주보 접기').first.click()
        po.wait_for_selector('#chatScroll .bubble', timeout=8000)
        po.fill('#msgInput', '댓글도 낙관적으로 보입니다')
        defer['actions'].add('task.comment')
        po.locator('#roomFoot [data-action="send-msg"]').click()
        po.wait_for_selector('#chatScroll .bubble.pending', timeout=3000)
        pend_room = po.evaluate("(() => { const el = document.querySelector('#chatScroll .bubble.pending'); return el ? el.innerText : ''; })()")
        check('대화방 댓글 낙관 말풍선(전송 중…) 즉시 표시', '전송 중…' in pend_room and po.input_value('#msgInput') == '', pend_room)
        release_one()
        po.wait_for_function("!document.querySelector('#chatScroll .bubble.pending') && document.querySelector('#chatScroll').innerText.includes('댓글도 낙관적으로 보입니다')", timeout=8000)
        defer['actions'].discard('task.comment')
        check('댓글 서버 저장·clientMsgId 포함', any(m['body'] == '댓글도 낙관적으로 보입니다' and m['taskId'] == t_room and m['clientMsgId'] for m in table(env, 'MESSAGES')))

        # 상태 변경 낙관적 표시 (task.status 응답을 붙잡아 두고 먼저 화면 확인)
        defer['actions'].add('task.status')
        po.locator('#statusStrip [data-action="set-status"][data-status="진행중"]').first.click()
        po.wait_for_timeout(200)
        strip_opt = po.evaluate("document.getElementById('statusStrip').innerText")
        check('상태 변경 낙관적 표시: 응답 전에 진행중 반영', '진행중 1' in strip_opt, strip_opt)
        release_one()
        po.wait_for_function("document.getElementById('toast').innerText.includes('내 상태를')", timeout=8000)
        defer['actions'].discard('task.status')
        # 실패 → 롤백
        fail_once['task.status'] = True
        po.locator('#statusStrip [data-action="set-status"][data-status="완료"]').first.click()
        po.wait_for_function("document.getElementById('toast').innerText.includes('일시적인 서버 오류')", timeout=6000)
        strip_rb = po.inner_text('#statusStrip')
        check('상태 변경 실패: 이전 상태(진행중)로 롤백', '완료 처리' in strip_rb or '진행중' in strip_rb, strip_rb)
        o1_status = [x for x in table(env, 'TARGETS') if x['taskId'] == t_room and x['memberId'] == o1['id']][0]['status']
        check('롤백 후 서버 상태는 진행중 그대로', o1_status == '진행중', o1_status)
        po.locator('[data-action="close-overlay"]').click()
        po.wait_for_selector('.task-item')

        # upload.list 배너(중단된 대용량 업로드 재선택 안내)
        g_by_o1 = env.ok('group.post', to1, body='이 메시지에 대용량 첨부가 중단됨', clientMsgId='pend-g-1')
        big_mb = 11 * 1024 * 1024 + 5
        sess = env.ok('upload.session', to1, taskId='group', messageId=g_by_o1['messageId'], name='중단된_대용량.bin', mime='application/octet-stream', size=big_mb)
        po.reload()
        po.wait_for_selector('.rooms-view .room-item[data-room-id="group"]')
        po.locator('#tabBar button[data-view="tasks"]').click()
        po.wait_for_selector('.task-item')
        po.wait_for_selector('#resumeBanner', timeout=8000)
        rb_txt = po.inner_text('#resumeBanner')
        check('업무 탭 배너: 「중단된 업로드 1개」·「파일 다시 선택해 이어올리기」·파일명',
              '중단된 업로드 1개' in rb_txt and '파일 다시 선택해 이어올리기' in rb_txt and '중단된_대용량.bin' in rb_txt, rb_txt)
        po.locator('#tabBar button[data-view="group"]').click()
        po.wait_for_selector('.room-item[data-room-id="group"]')
        po.locator('.room-item[data-room-id="group"]').click()
        po.wait_for_selector('#groupScroll .msg-row')
        check('전체 채팅방에도 중단된 업로드 배너 표시', po.locator('#resumeBanner').count() == 1 and '중단된 업로드' in po.inner_text('#resumeBanner'))
        po.screenshot(path=str(SHOTS / 'v160-06-resume-banner.png'))

        # IndexedDB 자동 복원: 잡 기록을 심고 새로고침 → 자동으로 upload.simple 이어서 완료
        before_restore = len([f for f in table(env, 'FILES') if f['name'] == '자동복원_자료.txt'])
        po.evaluate("""(args) => new Promise((resolve, reject) => {
            const req = indexedDB.open('wt_uploads_v1', 1);
            req.onupgradeneeded = () => { try { req.result.createObjectStore('jobs', {keyPath: 'jobId'}); } catch(e){} };
            req.onsuccess = () => {
              const db = req.result;
              const tx = db.transaction('jobs', 'readwrite');
              const blob = new Blob(['자동 복원 파일 내용'], {type: 'text/plain'});
              tx.objectStore('jobs').put({jobId: 'job-restore-test', tokenHash: args.tokenHash, context: 'group', taskId: 'group',
                messageId: args.messageId, nextIndex: 0, files: [{name: '자동복원_자료.txt', size: blob.size, mime: 'text/plain', kind: 'small', blob: blob}]});
              tx.oncomplete = () => resolve(true); tx.onerror = () => reject(tx.error);
            };
        })""", {'tokenHash': int(po.evaluate("(function(s){var h=0; for(var i=0;i<s.length;i++) h=((h<<5)-h+s.charCodeAt(i))|0; return Math.abs(h);})(%s)" % json.dumps(to1))),
                'messageId': g_by_o1['messageId']})
        po.reload()
        po.wait_for_selector('#tabBar button[data-view="group"]')
        deadline = time.time() + 15
        restored_row = []
        while time.time() < deadline:
            restored_row = [f for f in table(env, 'FILES') if f['name'] == '자동복원_자료.txt']
            if restored_row:
                break
            po.wait_for_timeout(400)
        check('IndexedDB 자동 복원: 새로고침 후 중단된 첨부 업로드를 자동 완료(FILES 1행)', len(restored_row) == before_restore + 1 and restored_row[-1]['taskId'] == 'group', len(restored_row))
        idb_left = po.evaluate("""() => new Promise((resolve) => {
            const req = indexedDB.open('wt_uploads_v1', 1);
            req.onsuccess = () => { const db = req.result; const tx = db.transaction('jobs', 'readonly'); const rq = tx.objectStore('jobs').getAll();
              rq.onsuccess = () => resolve((rq.result || []).map(x => x.jobId)); rq.onerror = () => resolve(['err']); };
            req.onerror = () => resolve(['err']);
        })""")
        check('복원 완료 후 IndexedDB 잡 정리', 'job-restore-test' not in idb_left, idb_left)
        c2.close()

        # =========================================================
        # D. 교역자(이교역, 비관리자) — 권한·읽기 전용 배지
        # =========================================================
        c3 = new_ctx()
        pp = c3.new_page(); watch(pp, 'pastor'); pp.set_default_timeout(30000)
        pp.goto(BASE + '#token=' + tp1)
        pp.wait_for_selector('#tabBar button[data-view="tasks"]', timeout=15000)
        pp.locator('#tabBar button[data-view="tasks"]').click()
        pp.wait_for_selector('#fab', timeout=15000)
        check('교역자(비관리자): ＋ 버튼 표시(업무 지시 가능)', pp.is_visible('#fab'))
        pp.locator('#tabBar button[data-view="group"]').click()
        pp.wait_for_selector('.room-item[data-room-id="group"]')
        pp.locator('.room-item[data-room-id="group"]').click()
        pp.wait_for_selector('#groupScroll .msg-row')
        check('교역자: 전체 채팅방 「업무로 배정」 버튼 표시', pp.locator('#groupScroll .assign-btn').count() >= 3)
        rd_box = pp.locator('#groupScroll .assign-box.readonly')
        check('비대상 교역자: 배지는 요약만(읽기 전용·「요약만 보기」·대화방 열기 없음)',
              rd_box.count() >= 1 and '요약만 보기' in rd_box.first.inner_text() and '대화방 열기' not in rd_box.first.inner_text() and '📌' in rd_box.first.inner_text(),
              rd_box.first.inner_text() if rd_box.count() else '')
        pp.locator('#tabBar button[data-view="tasks"]').click()
        pp.wait_for_selector('.filter-bar')
        check('비대상 교역자 업무 목록: 파생 업무(토요일 봉사 일정) 안 보임', pp.locator('.task-item', has_text='토요일 봉사 일정').count() == 0)
        c3.close()

        # =========================================================
        # E. 비업무 시간(19:00): 사무직원 차단 안내·유동 관리직원 예외
        # =========================================================
        T.set_kst(env, datetime.fromisoformat('2026-12-29T19:00:00+09:00'))
        c4 = new_ctx()
        pn = c4.new_page(); watch(pn, 'office-night'); pn.set_default_timeout(30000)
        pn.goto(BASE + '#token=' + to1)
        pn.wait_for_selector('.wh-block', timeout=15000)
        wh_txt = pn.inner_text('#main')
        check('19:00 사무직원: 「지금은 업무 시간이 아니에요」·화~토 09:30~17:30 안내',
              '지금은 업무 시간이 아니에요' in wh_txt and '화~토 09:30~17:30' in wh_txt and '주일 08:00~20:00' in wh_txt, wh_txt[:150])
        check('19:00 사무직원: 탭바·＋ 버튼 숨김', not pn.is_visible('#tabBar') and not pn.is_visible('#fab'))
        c4.close()

        c5 = new_ctx()
        pf = c5.new_page(); watch(pf, 'facility-night'); pf.set_default_timeout(30000)
        pf.goto(BASE + '#token=' + tf1)
        pf.wait_for_selector('#tabBar button[data-view="tasks"]', timeout=15000)
        pf.locator('#tabBar button[data-view="tasks"]').click()
        pf.wait_for_selector('.task-item', timeout=15000)
        check('19:00 관리직원(유동): 차단 안내 없이 업무 목록 표시', pf.locator('.wh-block').count() == 0 and pf.locator('.task-item', has_text='주보 접기').count() >= 1)
        pf.locator('#tabBar button[data-view="settings"]').click()
        pf.wait_for_selector('#meForm')
        check('유동 근무자 설정 「내 정보」에 「유동 근무시간」 배지', '유동 근무시간' in pf.inner_text('#main'))
        pf.screenshot(path=str(SHOTS / 'v160-07-facility-night-flex.png'))
        c5.close()

        # 관리자 배지: 비업무 시간 안내 배너
        c6 = new_ctx()
        pa = c6.new_page(); watch(pa, 'admin-night'); pa.set_default_timeout(30000)
        pa.goto(BASE + '#token=' + ta)
        pa.wait_for_selector('#tabBar button[data-view="tasks"]', timeout=15000)
        pa.locator('#tabBar button[data-view="tasks"]').click()
        pa.wait_for_selector('.task-item', timeout=15000)
        pa.locator('[data-action="refresh-now"]').click()
        pa.wait_for_function("document.getElementById('toast').innerText.includes('새로고침')", timeout=10000)
        check('19:00 관리자: 상단 비업무 시간 배너 표시·목록 유지', pa.is_visible('#workBanner') and pa.locator('.task-item').count() >= 1, pa.inner_text('#workBanner') if pa.is_visible('#workBanner') else '')
        c6.close()

        T.set_kst(env, datetime.fromisoformat('2026-12-29T10:00:00+09:00'))

        # =========================================================
        # F. 포커스/숨김 폴링 간격: 비포커스 8초·숨김 60초
        # =========================================================
        c7 = new_ctx(init_js="try{ document.hasFocus = function(){ return false; }; }catch(e){}")
        p_unf = c7.new_page(); watch(p_unf, 'unfocus'); p_unf.set_default_timeout(30000)
        p_unf.goto(BASE + '#token=' + ta)
        p_unf.wait_for_selector('.room-item[data-room-id="group"]')
        p_unf.locator('.room-item[data-room-id="group"]').click()
        p_unf.wait_for_selector('#groupScroll .msg-row')
        p_unf.wait_for_timeout(300)
        req_log.clear()
        p_unf.wait_for_timeout(5200)
        polls_early = [a for a, b in req_log if a == 'group.poll']
        p_unf.wait_for_timeout(4500)
        polls_late = [a for a, b in req_log if a == 'group.poll']
        check('비포커스(document.hasFocus()=false): 8초 간격 — 5초 안엔 없고 10초까지 1회 이상', len(polls_early) == 0 and len(polls_late) >= 1, (polls_early, polls_late))
        c7.close()

        c8 = new_ctx(init_js="try{ Object.defineProperty(Document.prototype, 'hidden', { get: function(){ return true; }, configurable: true }); }catch(e){}")
        p_hid = c8.new_page(); watch(p_hid, 'hidden-tab'); p_hid.set_default_timeout(30000)
        p_hid.goto(BASE + '#token=' + ta)
        p_hid.wait_for_selector('.room-item[data-room-id="group"]')
        p_hid.locator('.room-item[data-room-id="group"]').click()
        p_hid.wait_for_selector('#groupScroll .msg-row')
        p_hid.wait_for_timeout(300)
        req_log.clear()
        p_hid.wait_for_timeout(6000)
        polls_hidden = [a for a, b in req_log if a in ('group.poll', 'sync')]
        check('숨김 상태(hidden): 60초 간격 — 6초 동안 group.poll·sync 없음', len(polls_hidden) == 0, polls_hidden)
        c8.close()

        # =========================================================
        # G. 데스크톱 1280×900
        # =========================================================
        c9 = new_ctx(width=1280, height=900, mobile=False)
        pd = c9.new_page(); watch(pd, 'desktop'); pd.set_default_timeout(30000)
        pd.goto(BASE + '#token=' + ta)
        pd.wait_for_selector('.room-item[data-room-id="group"]')
        pd.locator('.room-item[data-room-id="group"]').click()
        pd.wait_for_selector('#groupScroll .msg-row')
        check('데스크톱 1280: 전체 채팅방 가로 넘침 없음·입력창 표시', pd.evaluate('document.documentElement.scrollWidth <= 1280') and pd.locator('#groupInput').is_visible())
        pd.locator('#groupScroll .assign-btn').first.click()
        pd.wait_for_selector('#sheet #assignForm')
        check('데스크톱 1280: 배정 시트 가로 넘침 없음', pd.evaluate('document.documentElement.scrollWidth <= 1280') and pd.locator('#assignSubmit').is_visible())
        pd.screenshot(path=str(SHOTS / 'v160-08-desktop-group-assign.png'))
        c9.close()

        browser.close()
    server.shutdown()

    check('콘솔·페이지 오류 0건', len(errors) == 0, errors[:5])

    passed = sum(1 for c in CHECKS if c['ok'])
    failed = len(CHECKS) - passed
    out = {'total': len(CHECKS), 'passed': passed, 'failed': failed, 'checks': CHECKS}
    (ROOT / 'tests' / 'v160_ui_report.json').write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f"\n=== v1.7.1 UI 결과: {passed}/{len(CHECKS)} 통과, 실패 {failed} ===")
    return 0 if not failed else 1


if __name__ == '__main__':
    sys.exit(main())
