#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v1.7.1 다중 채팅방 · 일정(달력) · 행정도우미 링크 UI 검증
- 6탭(채팅방·업무·일정·대상자별·알림·설정) 390px 줄바꿈/넘침 없음 · 기본 착지 탭 = 채팅방 목록
- 채팅방 목록(전체 고정·나머지 최근순·아바타 전체/단체/1:1·미리보기·시각·안 읽음 배지)
- ＋ 채팅방(교역자 이상만) — 단체방 프리셋(부교역자/사무직원/관리직원)·1:1 개인방·중복 방지
- 방 안: ‹ 뒤로·방 이름/인원 헤더·멤버 ⋯ 설정(이름·멤버 추가·보관)
- 업무로 배정: 그 방 멤버 미리 선택(1:1 → 1명) · 시스템 메시지 · 배지 · 원본 링크
- 알림 딥링크(?view=group&roomId=…) · 알림 탭 클릭 시 해당 방
- 일정 탭: 월간 달력·교회 일정/업무 마감 점·선택한 날 카드·다음/이전·오늘·행정도우미 링크·연동 전 안내
- 설정 바로가기·관리자 시스템 정보(adminHelperUrl/calendarId)
- 데스크톱 1280: 가로 넘침 없음 · 배정 시트 불투명 흰색(#fff) 배경 확인
- 콘솔·페이지 오류 0건
스크린샷: rooms-01-list.png · rooms-02-create-sheet.png · rooms-03-dm-room.png ·
          rooms-04-desktop-assign-solid.png · rooms-05-calendar.png
사용: python3 tests/rooms_ui_test.py / 결과: tests/rooms_ui_report.json
"""
import json
import os
import pathlib
import re
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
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

PORT = 8775
API_URL = 'http://127.0.0.1:%d/api/exec' % PORT
BASE = 'http://127.0.0.1:%d/' % PORT
CAL_ID = 'c_9334207c24d6abe8a7bfdf25e53dba92bf387e39f7b3451d96959c5614712570@group.calendar.google.com'
HELPER = 'https://iseongsan-web.github.io/church-admin-helper/'
KST = timezone(timedelta(hours=9))
CHECKS = []


def check(name, cond, detail=''):
    CHECKS.append({'name': name, 'ok': bool(cond), 'detail': '' if cond else str(detail)[:400]})
    print(('  ✓ ' if cond else '  ✗ ') + name + ('' if cond else f'  [{str(detail)[:300]}]'))


def ms(dt_text):
    return int(datetime.fromisoformat(dt_text).timestamp() * 1000)


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):  # noqa
        pass


def start_server():
    handler = partial(QuietHandler, directory=str(ROOT))
    srv = ThreadingHTTPServer(('127.0.0.1', PORT), handler)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    return srv


def main():
    html_text = (ROOT / 'index.html').read_text(encoding='utf-8')
    sw_text = (ROOT / 'sw.js').read_text(encoding='utf-8')
    app_text = (ROOT / 'app.js').read_text(encoding='utf-8')
    css_text = (ROOT / 'styles.css').read_text(encoding='utf-8')

    # ---------- 정적 검사 ----------
    check('sw.js: 알림 클릭 roomId 지원(openGroup roomId·push data.roomId)', "roomId: data.roomId || ''" in sw_text and "type: 'openGroup', roomId: data.roomId || ''" in sw_text)
    check('app.js: 다중 채팅방 API(rooms.list·room.create·room.update) + roomId group.* 호출', "api('rooms.list'" in app_text and "api('room.create'" in app_text and "api('room.update'" in app_text and "roomId: rid" in app_text)
    check('app.js: 일정 탭·calendar.list·행정도우미 링크·opaque 흰색 시트', "api('calendar.list'" in app_text and 'renderCalendarView' in app_text and 'DEFAULT_ADMIN_HELPER' in app_text and 'church-admin-helper' in app_text)
    check('styles.css: .sheet/.modal 불투명 #fff + sheetUp 애니메이션에 opacity 없음', '.sheet, .modal' in css_text and 'background: #ffffff' in css_text and 'sheetUp' in css_text and re.search(r'@keyframes sheetUp \{[^}]*opacity', css_text) is None)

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
    p2 = env.ok('member.add', admin_token, name='박전도', role='전도사', group='pastor')['member']
    o1 = env.ok('member.add', admin_token, name='김사무', role='권사', group='office')['member']
    o2 = env.ok('member.add', admin_token, name='유사무', role='간사', group='office')['member']
    f1 = env.ok('member.add', admin_token, name='최관리', role='권사', group='facility')['member']
    f2 = env.ok('member.add', admin_token, name='한공통', role='집사', group='facility', flexHours='N')['member']
    ta, tp1, to1, tf1 = admin_token, p1['token'], o1['token'], f1['token']

    # 모의 교회 캘린더 (2026년 12월)
    env.ctx.eval('(function(){ __calendarAdd(%s, {id:"ev1", title:"성탄 감사예배", startMs:%d, endMs:%d, allDay:true, location:"본당", description:"성탄 감사예배"}); '
                 '__calendarAdd(%s, {id:"ev2", title:"화요 기도회", startMs:%d, endMs:%d, allDay:false, location:"본당"}); '
                 '__calendarAdd(%s, {id:"ev3", title:"송구영신예배", startMs:%d, endMs:%d, allDay:false, location:"본당"}); })()' % (
                     json.dumps(CAL_ID), ms('2026-12-25T00:00:00+09:00'), ms('2026-12-26T00:00:00+09:00'),
                     json.dumps(CAL_ID), ms('2026-12-29T19:00:00+09:00'), ms('2026-12-29T20:30:00+09:00'),
                     json.dumps(CAL_ID), ms('2026-12-31T22:00:00+09:00'), ms('2026-12-31T23:59:00+09:00')))

    # 업무(마감일) 시드
    t_today = env.ok('task.create', admin_token, title='주보 접기', content='이번 주 주보를 접어 주세요.', targetIds=[o1['id']], dueDate='2026-12-29', category='office')['taskId']
    t_xmas = env.ok('task.create', admin_token, title='성탄 장식 정리', content='성탄 장식을 정리해 주세요.', targetIds=[f1['id'], f2['id']], dueDate='2026-12-25', category='facility')['taskId']

    # 채팅방 시드 (시각을 옮겨가며 최근순 정렬 확인)
    env.ok('group.post', ta, body='이번 주 토요일 봉사 일정을 확인해 주세요.', clientMsgId='seed-all-1')          # 10:00 전체
    T.set_kst(env, datetime.fromisoformat('2026-12-29T10:02:00+09:00'))
    room_p1 = env.ok('room.create', tp1, type='group', name='관리권사 방', memberIds=[f1['id'], f2['id']])['room']
    rp1 = room_p1['id']
    env.ok('group.post', tf1, roomId=rp1, body='관리권사 방 공지입니다', clientMsgId='seed-rp1-1')
    T.set_kst(env, datetime.fromisoformat('2026-12-29T10:03:00+09:00'))
    room_b = env.ok('room.create', admin_token, type='group', name='부교역자 방', memberIds=[p1['id'], p2['id']])['room']
    rb = room_b['id']
    env.ok('group.post', tp1, roomId=rb, body='부교역자 방 첫 공지', clientMsgId='seed-rb-1')                    # 10:03
    T.set_kst(env, datetime.fromisoformat('2026-12-29T10:04:00+09:00'))
    dm = env.ok('room.create', admin_token, type='direct', memberId=o1['id'])['room']
    dm_id = dm['id']
    env.ok('group.post', ta, roomId=dm_id, body='주보 접기 부탁드립니다', clientMsgId='seed-dm-1')            # 10:04
    T.set_kst(env, datetime.fromisoformat('2026-12-29T10:06:00+09:00'))
    env.ok('group.post', to1, roomId=dm_id, body='네, 확인했습니다!', clientMsgId='seed-dm-2')                # 10:06 (관리자 안 읽음 1)
    T.set_kst(env, datetime.fromisoformat('2026-12-29T10:10:00+09:00'))
    env.ok('group.post', ta, roomId='group', body='주보 접기 담당은 김사무 권사님입니다.', clientMsgId='seed-all-2')  # 전체 10:10 → 전체가 맨 위 고정
    T.set_kst(env, datetime.fromisoformat('2026-12-29T10:00:00+09:00'))
    env.push.requests.clear()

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
        out = env.call_raw(action, token, **body)
        route.fulfill(status=200, content_type='application/json; charset=utf-8', body=json.dumps(out, ensure_ascii=False))

    errors = []

    def watch(page, tag):
        page.on('pageerror', lambda e: errors.append(f'{tag} pageerror: {e}'))
        page.on('console', lambda m: errors.append(f'{tag} console.error: {m.text}') if m.type == 'error' else None)

    def table(key):
        return json.loads(env.ctx.eval('JSON.stringify(readTable_(%s))' % json.dumps(key)))

    with sync_playwright() as p:
        browser = p.chromium.launch()

        def new_ctx(width=390, height=844, mobile=True):
            ctx = browser.new_context(viewport={'width': width, 'height': height}, device_scale_factor=2, locale='ko-KR', timezone_id='Asia/Seoul', is_mobile=mobile, has_touch=mobile)
            ctx.route('**/api/exec', api_handler)
            ctx.add_init_script("try{localStorage.setItem('wt_api_v1', '%s');}catch(e){}" % API_URL)
            return ctx

        # =========================================================
        # A. 관리자 390×844 — 채팅방 목록 · 6탭 · 만들기 · 방 안 · 배정
        # =========================================================
        c1 = new_ctx()
        admin = c1.new_page(); watch(admin, 'admin')
        admin.on('dialog', lambda d: d.accept())
        admin.set_default_timeout(30000)
        admin.goto(BASE + '#token=' + ta)
        admin.wait_for_selector('.rooms-view .room-item')
        labels = [re.sub(r'\s+', ' ', t).strip() for t in admin.locator('#tabBar button').all_inner_texts()]
        check('6탭: 채팅방·업무·일정·대상자별·알림·설정', [re.sub(r'[\d\s]+', '', x) for x in labels] == ['채팅방', '업무', '일정', '대상자별', '알림', '설정'], labels)
        tab_ok = admin.evaluate("""() => {
            const btns = [...document.querySelectorAll('#tabBar button')];
            if (btns.length !== 6) return {ok:false, n:btns.length};
            const bar = document.getElementById('tabBar').getBoundingClientRect();
            for (const b of btns) {
              const sp = b.querySelector('span');
              const r = b.getBoundingClientRect();
              const sr = sp ? sp.getBoundingClientRect() : null;
              if (b.scrollWidth > b.clientWidth + 1) return {ok:false, why:'scroll', t:b.innerText, sw:b.scrollWidth, cw:b.clientWidth};
              if (sr && (sr.width > r.width + 1 || sr.height > 20)) return {ok:false, why:'wrap', t:b.innerText, w:sr.width, bw:r.width, h:sr.height};
              if (r.bottom > bar.bottom + 1) return {ok:false, why:'bottom'};
            }
            return {ok: document.documentElement.scrollWidth <= 390 && bar.height <= 66, h: bar.height, sw: document.documentElement.scrollWidth};
        }""")
        check('390px: 6탭 줄바꿈 없음·탭바 높이 유지·가로 넘침 없음', tab_ok.get('ok'), tab_ok)
        check('기본 착지: 채팅방 탭 목록(첫 탭 active)·상단 「채팅방」·＋ 채팅방 버튼(관리자)',
              admin.locator('#tabBar button').first.get_attribute('data-view') == 'group'
              and 'active' in (admin.locator('#tabBar button').first.get_attribute('class') or '')
              and '채팅방' in admin.inner_text('#topBar') and admin.is_visible('.rooms-add-btn') and admin.is_visible('.rooms-view'))
        items = admin.locator('#roomsList .room-item')
        ids_order = [items.nth(i).get_attribute('data-room-id') for i in range(items.count())]
        check('채팅방 목록: 전체 채팅방 맨 위 고정 + 나머지 최근순(1:1 김사무 10:06 > 부교역자 방 10:03)',
              ids_order == ['group', dm_id, rb], ids_order)
        first_txt = items.nth(0).inner_text()
        check('전체 채팅방 항목: 아바타 「전체」·이름·인원(7명)·미리보기·시각·안 읽음 없음',
              '전체' in first_txt and '전체 채팅방' in first_txt and '7명' in first_txt
              and '주보 접기 담당은 김사무 권사님입니다.' in first_txt and ('12월 29일' in first_txt or '오전' in first_txt or '오후' in first_txt or '어제' in first_txt)
              and items.nth(0).locator('.room-unread').count() == 0, first_txt)
        dm_txt = items.nth(1).inner_text()
        check('1:1 항목: 아바타 「1:1」·이름 김사무·2명·미리보기·안 읽음 배지 1',
              '1:1' in dm_txt and '김사무' in dm_txt and '2명' in dm_txt and '네, 확인했습니다!' in dm_txt
              and items.nth(1).locator('.room-unread').inner_text().strip() == '1', dm_txt)
        grp_txt = items.nth(2).inner_text()
        check('단체 항목: 아바타 「단체」·이름 부교역자 방·3명·미리보기', '단체' in grp_txt and '부교역자 방' in grp_txt and '3명' in grp_txt and '부교역자 방 첫 공지' in grp_txt, grp_txt)
        check('관리자 목록에 비회원 방(관리권사 방)은 없음', rp1 not in ids_order)
        admin.screenshot(path=str(SHOTS / 'rooms-01-list.png'))

        # ---------- ＋ 채팅방 (단체방 프리셋) ----------
        admin.locator('[data-action="open-room-create"]').click()
        admin.wait_for_selector('#sheet .room-mode-tabs')
        st = admin.inner_text('#sheet')
        check('새 채팅방 시트: 제목·모드 2개(단체 채팅방/1:1 개인방)·프리셋 3개(부교역자/사무직원/관리직원)',
              '새 채팅방' in st and admin.locator('.room-mode-tab').all_inner_texts() == ['단체 채팅방', '1:1 개인방']
              and [re.sub(r'\s+', '', x) for x in admin.locator('.preset-chip').all_inner_texts()] == ['부교역자2', '사무직원2', '관리직원2'],
              admin.locator('.preset-chip').all_inner_texts())
        check('단체방 시트: 이름 입력·멤버 칩(본인 제외 6명)·만들기 버튼',
              admin.locator('#roomName').count() == 1 and admin.locator('#roomMembers .room-member-chip').count() == 6 and admin.locator('#roomCreateSubmit').count() == 1)
        admin.locator('.preset-chip[data-preset="facility"]').click()
        admin.wait_for_function("document.querySelector('#sheet').innerText.includes('2명 선택')")
        sel_names = admin.locator('#roomMembers .room-member-chip.on').all_inner_texts()
        check('프리셋 「관리직원」: 최관리·한공통 선택·이름 자동 입력·분류 아님(채팅방)',
              len(sel_names) == 2 and any('최관리' in n for n in sel_names) and any('한공통' in n for n in sel_names)
              and admin.input_value('#roomName') == '관리직원', (sel_names, admin.input_value('#roomName')))
        admin.screenshot(path=str(SHOTS / 'rooms-02-create-sheet.png'))
        admin.fill('#roomName', '관리권사 기도방')
        admin.locator('#roomCreateSubmit').click()
        admin.wait_for_function("document.getElementById('sheetWrap').classList.contains('hidden')", timeout=8000)
        admin.wait_for_selector('#roomBar', timeout=8000)
        check('단체방 만들기 → 방 안으로 이동: 방 이름·인원(3명 · 단체)·멤버 ⋯ 버튼',
              '관리권사 기도방' in admin.inner_text('#roomBarName') and '3명' in admin.inner_text('#roomBar') and '단체' in admin.inner_text('#roomBar')
              and admin.locator('#roomBar .room-edit-btn').count() == 1, admin.inner_text('#roomBar'))
        new_room_row = [r for r in table('ROOMS') if r['name'] == '관리권사 기도방']
        new_room_id = new_room_row[0]['id'] if new_room_row else ''
        check('서버 ROOMS: 관리권사 기도방(type=group·만든 사람 자동 포함 3명)',
              len(new_room_row) == 1 and new_room_row[0]['type'] == 'group' and len(json.loads(new_room_row[0]['memberIdsJson'])) == 3
              and admin_id in json.loads(new_room_row[0]['memberIdsJson']), new_room_row)
        admin.fill('#groupInput', '관리권사 기도방 첫 메시지입니다')
        admin.locator('#groupFoot .send-btn').click()
        admin.wait_for_function("document.querySelector('#groupScroll').innerText.includes('관리권사 기도방 첫 메시지입니다') && !document.querySelector('#groupScroll .bubble.pending')", timeout=8000)
        check('방 메시지 전송: 서버 MESSAGES taskId=새 방 id', any(m['taskId'] == new_room_id and m['body'] == '관리권사 기도방 첫 메시지입니다' for m in table('MESSAGES')))
        # 뒤로(‹) → 목록
        admin.locator('#roomBar .room-back').click()
        admin.wait_for_selector('#roomsList .room-item')
        back_ids = [admin.locator('#roomsList .room-item').nth(i).get_attribute('data-room-id') for i in range(admin.locator('#roomsList .room-item').count())]
        check('뒤로(‹) → 채팅방 목록으로 복귀·새 방 포함·전체 채팅방 맨 위(최근순 유지)',
              back_ids[0] == 'group' and new_room_id in back_ids and back_ids.index(rb) < back_ids.index(new_room_id), back_ids)

        # ---------- 1:1 개인방 (새 방 만들기 + 기존 방 중복 없음) ----------
        admin.locator('[data-action="open-room-create"]').click()
        admin.wait_for_selector('#sheet .room-mode-tabs')
        admin.locator('.room-mode-tab[data-mode="direct"]').click()
        admin.wait_for_selector('#roomDirectList .direct-item')
        direct_names = admin.locator('#roomDirectList .direct-item').all_inner_texts()
        check('1:1 모드: 본인 제외 6명 목록·누르면 바로 개인방',
              admin.locator('#roomDirectList .direct-item').count() == 6 and all('정광연' not in n for n in direct_names), len(direct_names))
        admin.locator('#roomDirectList .direct-item', has_text='최관리').click()
        admin.wait_for_selector('#roomBar', timeout=8000)
        lo, hi = sorted([admin_id, f1['id']])
        new_dm_id = f'dm:{lo}_{hi}'
        check('1:1 개인방 열림: 방 이름 최관리·2명 · 1:1·캐논 id 생성',
              '최관리' in admin.inner_text('#roomBarName') and '2명' in admin.inner_text('#roomBar') and '1:1' in admin.inner_text('#roomBar')
              and any(r['id'] == new_dm_id and r['type'] == 'direct' for r in table('ROOMS')), admin.inner_text('#roomBar'))
        admin.fill('#groupInput', '1:1 방 시험 메시지입니다')
        admin.locator('#groupFoot .send-btn').click()
        admin.wait_for_function("document.querySelector('#groupScroll').innerText.includes('1:1 방 시험 메시지입니다') && !document.querySelector('#groupScroll .bubble.pending')", timeout=8000)
        check('1:1 방 메시지 전송·서버 저장', any(m['taskId'] == new_dm_id and m['body'] == '1:1 방 시험 메시지입니다' for m in table('MESSAGES')))
        admin.screenshot(path=str(SHOTS / 'rooms-03-dm-room.png'))

        # 업무로 배정 — 1:1 방이므로 상대(최관리) 1명 미리 선택
        admin.locator('#groupScroll .msg-row', has_text='1:1 방 시험 메시지입니다').locator('.assign-btn').first.click()
        admin.wait_for_selector('#sheet #assignForm')
        sheet_txt = admin.inner_text('#sheet')
        on_names = admin.locator('#assignPicks .pick-chip.on').all_inner_texts()
        dm_msg_id = [m for m in table('MESSAGES') if m['taskId'] == new_dm_id and m['body'] == '1:1 방 시험 메시지입니다'][0]['id']
        check('1:1 방 「업무로 배정」: 제목 「채팅방 메시지 → 업무로 배정」·방 이름 표시·대상 1명(최관리) 미리 선택·분류 자동 관리직원',
              '채팅방 메시지 → 업무로 배정' in sheet_txt and '최관리' in sheet_txt and len(on_names) == 1 and '최관리' in on_names[0]
              and '1명 선택' in sheet_txt and admin.locator('#assignCategories .cat-chip.on').inner_text() == '관리직원',
              (on_names, sheet_txt[:140]))
        admin.fill('#assignTitle', '1:1 주보 배달 확인')
        admin.locator('#assignSubmit').click()
        admin.wait_for_function("document.getElementById('sheetWrap').classList.contains('hidden')", timeout=8000)
        admin.wait_for_selector('#groupScroll .assign-box', timeout=8000)
        # v1.7.4: 낙관 배지(저장 중)가 먼저 붙으므로 서버 확인(진짜 task id)까지 기다린다
        admin.wait_for_function("(() => { const b = document.querySelector('#groupScroll .assign-box:not(.optimistic)'); return b && (b.getAttribute('data-id') || '').startsWith('t'); })()", timeout=8000)
        asg_row = [t for t in table('TASKS') if t['originMessageId'] == dm_msg_id]
        check('배정 성공: 1:1 방 시스템 메시지·메시지 배지·서버 파생 업무(대상 최관리)',
              any('1:1 주보 배달 확인' in t for t in admin.locator('#groupScroll .sys-msg').all_inner_texts())
              and len(asg_row) == 1 and '최관리' in admin.inner_text('#groupScroll .assign-box')
              and [x['memberId'] for x in table('TARGETS') if x['taskId'] == asg_row[0]['id']] == [f1['id']],
              (asg_row, admin.inner_text('#groupScroll .assign-box')))

        # 1:1 중복 방지(UI): 다시 ＋ → 1:1 → 최관리 → 같은 방
        rooms_count_before = len(table('ROOMS'))
        admin.locator('#roomBar .room-back').click()
        admin.wait_for_selector('#roomsList .room-item')
        admin.locator('[data-action="open-room-create"]').click()
        admin.wait_for_selector('#sheet .room-mode-tabs')
        admin.locator('.room-mode-tab[data-mode="direct"]').click()
        admin.wait_for_selector('#roomDirectList .direct-item')
        admin.locator('#roomDirectList .direct-item', has_text='최관리').click()
        admin.wait_for_selector('#roomBar', timeout=8000)
        check('1:1 다시 만들기: 같은 방으로 열림(중복 방 없음)',
              '최관리' in admin.inner_text('#roomBarName') and len(table('ROOMS')) == rooms_count_before
              and any('기존 1:1' in t for t in [admin.inner_text('#toast')] if t is not None), (len(table('ROOMS')), rooms_count_before))

        # ---------- 방 설정(이름·멤버 추가) ----------
        admin.locator('#roomBar .room-back').click()
        admin.wait_for_selector('#roomsList .room-item')
        admin.locator('#roomsList .room-item[data-room-id="%s"]' % new_room_id).click()
        admin.wait_for_selector('#roomBar', timeout=8000)
        admin.locator('#roomBar .room-edit-btn').click()
        admin.wait_for_selector('#sheet #roomEditName')
        check('채팅방 설정 시트: 이름 입력·멤버 칩·보관 버튼', admin.input_value('#roomEditName') == '관리권사 기도방' and admin.locator('#roomEditMembers .room-member-chip').count() == 6 and '보관하기' in admin.inner_text('#sheet'))
        admin.fill('#roomEditName', '관리권사 기도방 (수정)')
        admin.locator('#roomEditMembers .room-member-chip', has_text='김사무').click()
        admin.locator('#roomEditSubmit').click()
        admin.wait_for_function("document.getElementById('sheetWrap').classList.contains('hidden')", timeout=8000)
        admin.wait_for_function("document.getElementById('roomBarName') && document.getElementById('roomBarName').innerText.includes('관리권사 기도방 (수정)')", timeout=8000)
        upd_row = [r for r in table('ROOMS') if r['id'] == new_room_id][0]
        check('설정 저장: 이름 변경·김사무 추가 → 4명 · 서버 ROOMS 반영',
              '4명' in admin.inner_text('#roomBar') and '관리권사 기도방 (수정)' in admin.inner_text('#roomBarName')
              and len(json.loads(upd_row['memberIdsJson'])) == 4 and o1['id'] in json.loads(upd_row['memberIdsJson']), upd_row)

        # ---------- 알림 딥링크: 1:1 방 알림 → 알림 탭 클릭 시 그 방으로 ----------
        env.ok('group.post', to1, roomId=dm_id, body='김사무가 보낸 1:1 새 메시지', clientMsgId='ui-dm-notif-1')
        admin.locator('#tabBar button[data-view="tasks"]').click()
        admin.wait_for_selector('.task-item')
        admin.locator('[data-action="refresh-now"]').click()
        admin.wait_for_function("document.getElementById('toast').innerText.includes('새로고침')", timeout=10000)
        admin.locator('#tabBar button[data-view="notifs"]').click()
        admin.wait_for_selector('.notif-item')
        dm_notif = admin.locator('.notif-item[data-kind="group"]', has_text='김사무가 보낸 1:1 새 메시지')
        check('알림 탭: 1:1 방 알림(type=group·taskId=방 id·제목 💬 김사무) 표시',
              dm_notif.count() >= 1 and '김사무' in dm_notif.first.inner_text() and '김사무가 보낸 1:1 새 메시지' in dm_notif.first.inner_text(), admin.locator('.notif-item').all_inner_texts()[:3])
        dm_notif.first.click()
        admin.wait_for_function("document.querySelector('#roomBarName') && document.querySelector('#roomBarName').innerText==='김사무' && document.querySelector('#groupScroll').innerText.includes('김사무가 보낸 1:1 새 메시지')", timeout=10000)
        check('1:1 방 알림 클릭 → 그 1:1 방(김사무)으로 바로 이동', '김사무' in admin.inner_text('#roomBarName') and '김사무가 보낸 1:1 새 메시지' in admin.inner_text('#groupScroll'))

        # URL 딥링크 ?view=group&roomId=…
        c_dl = new_ctx()
        pdl = c_dl.new_page(); watch(pdl, 'deeplink'); pdl.set_default_timeout(30000)
        pdl.add_init_script("try{localStorage.setItem('wt_token_v1', '%s');}catch(e){}" % ta)
        req_log.clear()
        pdl.goto(BASE + '?view=group&roomId=' + new_dm_id)
        pdl.wait_for_function("document.querySelector('#roomBarName') && document.querySelector('#roomBarName').innerText==='최관리'", timeout=15000)
        check('URL 딥링크 ?view=group&roomId=… → 로그인 후 그 방(최관리)으로 바로 열림', '최관리' in pdl.inner_text('#roomBarName') and pdl.evaluate('location.search') == '', pdl.evaluate('location.search'))
        c_dl.close()

        # =========================================================
        # B. 사무직원(김사무) — ＋ 채팅방 없음 · 전체 채팅방 배정/설정 버튼 없음 · 내 방만
        # =========================================================
        c2 = new_ctx()
        po = c2.new_page(); watch(po, 'office'); po.set_default_timeout(30000)
        po.goto(BASE + '#token=' + to1)
        po.wait_for_selector('.rooms-view .room-item')
        po_ids = [po.locator('#roomsList .room-item').nth(i).get_attribute('data-room-id') for i in range(po.locator('#roomsList .room-item').count())]
        check('사무직원: ＋ 채팅방 버튼 없음(교역자 이상만)', po.locator('.rooms-add-btn').count() == 0)
        check('사무직원 목록: 전체 채팅방·자기 1:1(정광연)·수정된 방(김사무 추가됨)만 — 비회원 방(부교역자 방·관리권사 방) 제외',
              po_ids[0] == 'group' and dm_id in po_ids and new_room_id in po_ids and rb not in po_ids and rp1 not in po_ids, po_ids)
        po.locator('#roomsList .room-item[data-room-id="group"]').click()
        po.wait_for_selector('#groupScroll .msg-row')
        check('전체 채팅방: 사무직원도 글쓰기 가능·「업무로 배정」 버튼 없음·방 설정 버튼 없음(전체 채팅방은 고정)',
              po.locator('#groupScroll .assign-btn').count() == 0 and po.locator('#roomBar .room-edit-btn').count() == 0
              and po.locator('#groupInput').count() == 1)
        po.fill('#groupInput', '사무직원이 전체 채팅방에 남기는 글')
        po.locator('#groupFoot .send-btn').click()
        po.wait_for_function("document.querySelector('#groupScroll').innerText.includes('사무직원이 전체 채팅방에 남기는 글') && !document.querySelector('#groupScroll .bubble.pending')", timeout=8000)
        check('사무직원 전체 채팅방 글쓰기 서버 저장', any(m['taskId'] == 'group' and m['body'] == '사무직원이 전체 채팅방에 남기는 글' for m in table('MESSAGES')))

        # =========================================================
        # C. 일정 탭 — 달력·교회 일정/업무 마감·선택한 날·행정도우미 링크 (관리자)
        # =========================================================
        admin.locator('#tabBar button[data-view="calendar"]').click()
        admin.wait_for_selector('.cal-view .cal-grid')
        admin.wait_for_selector('#calDayList .cal-card', timeout=8000)
        check('일정 탭: 월간 달력 그리드·요일 7개·2026년 12월·31칸',
              admin.locator('.cal-wd').count() == 7 and '2026년 12월' in admin.inner_text('.cal-month-label') and admin.locator('.cal-grid .cal-day').count() == 31)
        helper_link = admin.locator('#adminHelperLink')
        check('일정 헤더 「행정도우미 ↗」 버튼: 기본 주소·새 창·noopener noreferrer',
              helper_link.count() == 1 and '행정도우미' in helper_link.inner_text() and helper_link.get_attribute('href') == HELPER
              and helper_link.get_attribute('target') == '_blank' and 'noopener' in (helper_link.get_attribute('rel') or '')
              and 'noreferrer' in (helper_link.get_attribute('rel') or ''), (helper_link.inner_text(), helper_link.get_attribute('href')))
        day29 = admin.locator('.cal-day[data-date="2026-12-29"]')
        dot_counts = admin.evaluate("""() => ({
            d25: document.querySelectorAll('.cal-day[data-date="2026-12-25"] .cal-dot-event').length,
            d25t: document.querySelectorAll('.cal-day[data-date="2026-12-25"] .cal-dot-task').length,
            d29: document.querySelectorAll('.cal-day[data-date="2026-12-29"] .cal-dot-event').length,
            d29t: document.querySelectorAll('.cal-day[data-date="2026-12-29"] .cal-dot-task').length,
            d31: document.querySelectorAll('.cal-day[data-date="2026-12-31"] .cal-dot-event').length,
            d30e: document.querySelectorAll('.cal-day[data-date="2026-12-30"] .cal-dot').length
        })""")
        check('달력 점: 12/25 교회일정+업무 · 12/29(오늘) 교회일정+업무 · 12/31 교회일정 · 12/30 없음',
              dot_counts == {'d25': 1, 'd25t': 1, 'd29': 1, 'd29t': 1, 'd31': 1, 'd30e': 0}, dot_counts)
        check('오늘(12/29)이 기본 선택·today 표시', 'selected' in (day29.get_attribute('class') or '') and 'today' in (day29.get_attribute('class') or ''))
        day_txt = admin.inner_text('#calDayList')
        check('선택한 날(12월 29일 (화)) 카드: 교회일정 「화요 기도회」(오후 7:00 · 본당) + 업무 마감 「주보 접기」(사무직원)',
              '12월 29일 (화)' in day_txt and '화요 기도회' in day_txt and '오후 7:00' in day_txt and '본당' in day_txt
              and '주보 접기' in day_txt and '업무 마감' in day_txt and '사무직원' in day_txt, day_txt[:260])
        check('다가오는 주요일정 목록 표시(오늘 이후)', admin.locator('#calUpcoming .cal-up-row').count() >= 1 and '화요 기도회' in admin.inner_text('#calUpcoming'))
        try:
            admin.wait_for_function("document.getElementById('toast').classList.contains('hidden') || !document.getElementById('toast').innerText.trim()", timeout=5000)
        except Exception:
            pass
        admin.screenshot(path=str(SHOTS / 'rooms-05-calendar.png'))

        # 다른 날 선택 → 25일(성탄 감사예배 종일 + 성탄 장식 정리)
        admin.locator('.cal-day[data-date="2026-12-25"]').click()
        admin.wait_for_function("document.getElementById('calDayList').innerText.includes('성탄 감사예배')")
        d25 = admin.inner_text('#calDayList')
        check('12/25 선택: 종일 「성탄 감사예배」+ 장소·설명 + 업무 「성탄 장식 정리」',
              '성탄 감사예배' in d25 and '종일' in d25 and '본당' in d25 and '성탄 장식 정리' in d25, d25[:200])
        # 업무 카드 클릭 → 업무 대화방 열림
        admin.locator('#calDayList .cal-task', has_text='성탄 장식 정리').click()
        admin.wait_for_selector('#chatScroll', timeout=8000)
        admin.wait_for_function("document.querySelector('.overlay-title') && document.querySelector('.overlay-title').innerText.includes('성탄 장식 정리')", timeout=8000)
        check('달력 업무 마감 카드 클릭 → 그 업무 대화방 바로 열기', '성탄 장식 정리' in admin.inner_text('.overlay-title'))
        admin.locator('[data-action="close-overlay"]').click()
        admin.wait_for_selector('.cal-view')
        # 다음 달 → 2027년 1월 요청, 오늘 → 2026년 12월 복귀
        req_log.clear()
        admin.locator('[data-action="cal-next"]').click()
        admin.wait_for_function("document.querySelector('.cal-month-label').innerText.includes('2027년 1월')", timeout=8000)
        cal_calls = [b for a, b in req_log if a == 'calendar.list']
        check('다음 달(›): calendar.list year=2027 month=1 요청·2027년 1월 표시', bool(cal_calls) and cal_calls[-1].get('year') == 2027 and cal_calls[-1].get('month') == 1, cal_calls[-1] if cal_calls else None)
        admin.locator('[data-action="cal-today"]').click()
        admin.wait_for_function("document.querySelector('.cal-month-label').innerText.includes('2026년 12월')", timeout=8000)
        check('오늘 버튼 → 2026년 12월·오늘(12/29) 선택 복귀', '2026년 12월' in admin.inner_text('.cal-month-label') and 'selected' in (admin.locator('.cal-day[data-date="2026-12-29"]').get_attribute('class') or ''))

        # 설정 탭 바로가기 + 관리자 시스템 정보(주소·캘린더 ID)
        admin.locator('#tabBar button[data-view="settings"]').click()
        admin.wait_for_selector('#settingsHelperLink')
        sl = admin.locator('#settingsHelperLink')
        check('설정 탭: 바로가기 「교회 행정 도우미」 링크(target=_blank·noopener)',
              '교회 행정 도우미' in sl.inner_text() and sl.get_attribute('href') == HELPER and sl.get_attribute('target') == '_blank'
              and 'noopener' in (sl.get_attribute('rel') or ''), (sl.inner_text(), sl.get_attribute('href')))
        admin.locator('[data-action="admin-open"][data-admin="system"]').click()
        admin.wait_for_selector('#adminHelperUrl')
        check('관리자 시스템 정보: 행정도우미 주소·교회 통합 캘린더 ID 입력칸',
              admin.input_value('#adminHelperUrl') == HELPER and admin.input_value('#calendarId') == CAL_ID,
              (admin.input_value('#adminHelperUrl'), admin.input_value('#calendarId')))
        admin.fill('#adminHelperUrl', 'https://iseongsan-web.github.io/church-admin-helper/?v=1')
        admin.locator('#systemForm button[type="submit"]').first.click()
        admin.wait_for_function("document.getElementById('toast').innerText.includes('설정을 저장')", timeout=8000)
        st_helper = json.loads(env.ctx.eval('JSON.stringify(getSetting_("adminHelperUrl", ""))'))
        admin.locator('[data-action="admin-back"]').click()
        admin.wait_for_selector('#meForm')
        check('행정도우미 주소 수정 저장 → 서버 설정·설정 링크 반영',
              st_helper == 'https://iseongsan-web.github.io/church-admin-helper/?v=1'
              and admin.locator('#settingsHelperLink').get_attribute('href').endswith('?v=1'), (st_helper, admin.locator('#settingsHelperLink').get_attribute('href')))
        admin.locator('#tabBar button[data-view="calendar"]').click()
        admin.wait_for_selector('#adminHelperLink')
        check('바뀐 주소가 일정 헤더 링크에도 반영', admin.locator('#adminHelperLink').get_attribute('href').endswith('?v=1'))
        # 원복
        env.ok('settings.update', admin_token, adminHelperUrl=HELPER)
        admin.locator('[data-action="refresh-now"]').click()
        admin.wait_for_timeout(600)

        # =========================================================
        # D. 사무직원 일정 — 업무 마감 권한 필터 + 연동 전 안내(부드러운 폴백)
        # =========================================================
        po.locator('#tabBar button[data-view="calendar"]').click()
        po.wait_for_selector('.cal-view .cal-grid')
        po.wait_for_selector('#calDayList .cal-card', timeout=8000)
        po_day25 = po.inner_text('#calDayList')
        po.locator('.cal-day[data-date="2026-12-25"]').click()
        po.wait_for_function("document.getElementById('calDayList').innerText.includes('성탄 감사예배')")
        po25 = po.inner_text('#calDayList')
        check('사무직원 달력: 교회 일정은 보이고, 자기 권한 밖 업무 마감(성탄 장식 정리)은 안 보임',
              '성탄 감사예배' in po25 and '성탄 장식 정리' not in po25, po25[:200])
        po.locator('.cal-day[data-date="2026-12-29"]').click()
        po.wait_for_function("document.getElementById('calDayList').innerText.includes('주보 접기')")
        check('사무직원 본인 업무 마감(주보 접기)은 표시', '주보 접기' in po.inner_text('#calDayList'))

        # 모의 캘린더를 지워 '연동 전' 폴백 확인
        env.ctx.eval('__env.calendars = {}; __env.cache = {};')
        po.reload()
        po.wait_for_selector('#tabBar button[data-view="calendar"]')
        po.locator('#tabBar button[data-view="calendar"]').click()
        po.wait_for_selector('.cal-view .cal-grid')
        po.wait_for_selector('#calNote', timeout=8000)
        po.wait_for_selector('#calDayList .cal-task', timeout=8000)
        check('캘린더 연동 전: 안내 문구 「교회 통합 캘린더 연동 전에는 업무 마감 일정만 표시돼요」 + 업무 마감 일정은 그대로',
              '교회 통합 캘린더 연동 전에는 업무 마감 일정만 표시돼요' in po.inner_text('#calNote') and '주보 접기' in po.inner_text('#calDayList'),
              po.inner_text('#calNote'))
        check('사무직원 일정 화면에도 행정도우미 링크', po.locator('#adminHelperLink').count() == 1 and po.locator('#adminHelperLink').get_attribute('target') == '_blank')
        c2.close()

        # =========================================================
        # E. 데스크톱 1280×900 — 배정 시트 불투명 흰색 배경·가로 넘침 없음
        # =========================================================
        c3 = new_ctx(width=1280, height=900, mobile=False)
        pd = c3.new_page(); watch(pd, 'desktop'); pd.set_default_timeout(30000)
        pd.goto(BASE + '#token=' + ta)
        pd.wait_for_selector('#roomsList .room-item')
        check('데스크톱 1280: 채팅방 목록 가로 넘침 없음', pd.evaluate('document.documentElement.scrollWidth <= 1280'))
        pd.locator('#roomsList .room-item[data-room-id="%s"]' % dm_id).click()
        pd.wait_for_selector('#groupScroll .msg-row', timeout=8000)
        pd.locator('#groupScroll .msg-row', has_text='주보 접기 부탁드립니다').locator('.assign-btn').first.click()
        pd.wait_for_selector('#sheet #assignForm')
        bg = pd.evaluate("""() => {
            const sh = document.getElementById('sheet');
            const cs = getComputedStyle(sh);
            const wrap = getComputedStyle(document.getElementById('sheetWrap'));
            return { bg: cs.backgroundColor, opacity: cs.opacity, ws: sh.getBoundingClientRect().width,
                     doc: document.documentElement.scrollWidth, anim: cs.animationName };
        }""")
        check('데스크톱 1280: 「업무로 배정」 시트 배경 불투명 흰색(rgb(255,255,255)·opacity 1)',
              bg.get('bg') == 'rgb(255, 255, 255)' and bg.get('opacity') == '1', bg)
        check('데스크톱 1280: 배정 시트 가로 넘침 없음·최대 폭 520·배정 버튼 표시',
              bg.get('doc') <= 1280 and bg.get('ws') <= 520.5 and pd.locator('#assignSubmit').is_visible(), bg)
        # 시트 뒤로 말풍선이 비치지 않는지: 반투명/투명 배경이 아닌지 + 시트가 화면 하단에 제대로 덮음
        check('배정 시트: animation(sheetUp) 이 투명도(opacity)를 바꾸지 않음', bg.get('anim') in ('sheetUp', 'none') and re.search(r'@keyframes sheetUp \{[^}]*opacity', css_text) is None, bg)
        pd.screenshot(path=str(SHOTS / 'rooms-04-desktop-assign-solid.png'))
        pd.locator('[data-action="close-assign"]').click()
        pd.locator('#tabBar button[data-view="calendar"]').click()
        pd.wait_for_selector('.cal-view .cal-grid')
        check('데스크톱 1280: 일정 달력도 가로 넘침 없음', pd.evaluate('document.documentElement.scrollWidth <= 1280'))
        c3.close()

        browser.close()
    server.shutdown()
    check('콘솔·페이지 오류 0건', len(errors) == 0, errors[:5])

    passed = sum(1 for c in CHECKS if c['ok'])
    failed = len(CHECKS) - passed
    report = {'passed': passed, 'failed': failed, 'total': len(CHECKS), 'checks': CHECKS}
    (ROOT / 'tests' / 'rooms_ui_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'\n=== 다중 채팅방·일정 UI 결과: {passed}/{len(CHECKS)} 통과, 실패 {failed} ===')
    return 0 if failed == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
