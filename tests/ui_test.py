#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""모바일 뷰포트(390×844) Playwright UI 검증 — 실제 백엔드(Code.gs)를 QuickJS 로 돌려 응답을 돌려준다.

사용: (LD_LIBRARY_PATH·PLAYWRIGHT_BROWSERS_PATH 설정 후) python3 tests/ui_test.py
스크린샷: downloads/church-task-talk/*.png
결과: tests/ui_report.json
"""
import base64
import io
import json
import os
import pathlib
import sys
import tempfile
import threading
import time
import urllib.parse
from functools import partial
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler

os.environ.setdefault('PLAYWRIGHT_BROWSERS_PATH', '/workspace/.pw-browsers')
os.environ.setdefault('LD_LIBRARY_PATH', '/workspace/debs/root/usr/lib/x86_64-linux-gnu:/workspace/debs/root/lib/x86_64-linux-gnu')

from PIL import Image
from playwright.sync_api import sync_playwright, expect

ROOT = pathlib.Path(__file__).resolve().parent.parent
SHOTS = pathlib.Path('/workspace/downloads/church-task-talk')
SHOTS.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT / 'tests'))
import run_tests as T  # QuickJS 백엔드 환경 재사용

API_URL = 'http://127.0.0.1:8765/api/exec'
BASE = 'http://127.0.0.1:8765/'


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):  # noqa
        pass


def start_server():
    handler = partial(QuietHandler, directory=str(ROOT))
    srv = ThreadingHTTPServer(('127.0.0.1', 8765), handler)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    return srv


def tiny_png(color=(254, 229, 0)):
    img = Image.new('RGB', (240, 140), color)
    buf = io.BytesIO()
    img.save(buf, 'PNG')
    return buf.getvalue()


def make_file(name, content, mime='text/plain'):
    return {'name': name, 'mime': mime, 'data': base64.b64encode(content).decode('ascii')}


def seed(env):
    env.ctx.eval('__driveItem("folder", "인천성산교회 행정 파일 공용", ""); PropertiesService.getScriptProperties().setProperty("WT_ADMIN_NAME", "정광연"); PropertiesService.getScriptProperties().setProperty("WT_ADMIN_ROLE", "목사");')
    setup = json.loads(env.fn('firstSetup'))
    info = json.loads(env.fn('showSetupInfo'))
    admin_token = info['adminInviteUrl'].split('#token=')[1]
    admin_id = json.loads(env.ctx.eval('JSON.stringify(readTable_("MEMBERS")[0].id)'))
    a = env.ok('member.add', admin_token, name='김은혜', role='전도사')['member']
    b = env.ok('member.add', admin_token, name='박준호', role='목사')['member']
    c = env.ok('member.add', admin_token, name='이서연', role='간사')['member']
    t1 = env.ok('task.create', admin_token, title='주일 2부 예배 안내문 제작',
                content='이번 주 토요일까지 2부 예배 주보에 들어갈 안내문 초안을 만들어 주세요.\n첨부한 예시를 참고하세요.',
                targetIds=[a['id'], b['id']], dueDate='2026-12-26',
                attachments=[make_file('예시_안내문.txt', '안내문 예시입니다.'.encode('utf-8'))])['taskId']
    t2 = env.ok('task.create', admin_token, title='성탄 감사예배 현수막 시안',
                content='현수막 문구 시안 2개를 화요일까지 올려 주세요.', targetIds=[b['id'], c['id']])['taskId']
    t3 = env.ok('task.create', admin_token, title='12월 구역장 보고서 취합',
                content='각 구역 보고서를 취합해서 12월 28일까지 행정실로 넘겨 주세요.', targetIds=[a['id']])['taskId']
    # A: t1 확인→진행중, t3 확인→완료
    env.ok('task.get', a['token'], taskId=t1)
    env.ok('task.status', a['token'], taskId=t1, status='진행중')
    env.ok('task.get', a['token'], taskId=t3)
    env.ok('task.status', a['token'], taskId=t3, status='완료')
    # B: t2 확인 → 댓글 + 이미지 첨부, t1 은 아직 미확인
    env.ok('task.get', b['token'], taskId=t2)
    env.ok('task.comment', b['token'], taskId=t2, body='시안 초안을 먼저 올려 봅니다. 문구를 더 다듬어 볼게요.', attachments=[make_file('현수막_시안.png', tiny_png(), 'image/png')])
    # C: t2 확인 → 완료
    env.ok('task.get', c['token'], taskId=t2)
    env.ok('task.status', c['token'], taskId=t2, status='완료')
    # 관리자가 t1 에 댓글
    env.ok('task.comment', admin_token, taskId=t1, body='안내문 글씨는 조금 크게 해 주세요.')
    return {'admin_token': admin_token, 'admin_id': admin_id, 'a': a, 'b': b, 'c': c, 't1': t1, 't2': t2, 't3': t3}


CHECKS = []


def check(name, cond, detail=''):
    CHECKS.append({'name': name, 'ok': bool(cond), 'detail': '' if cond else str(detail)})
    if not cond:
        print('  ✗', name, detail)


def main():
    server = start_server()
    env = T.Env()
    T.ensure_work_hours_clock(env)
    ids = seed(env)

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

    with sync_playwright() as p:
        browser = p.chromium.launch()

        def new_ctx():
            ctx = browser.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2, locale='ko-KR', timezone_id='Asia/Seoul', is_mobile=True, has_touch=True)
            ctx.route('**/api/exec', api_handler)
            ctx.add_init_script("try{localStorage.setItem('wt_api_v1', '%s');}catch(e){}" % API_URL)
            return ctx

        def shot(page, name):
            page.screenshot(path=str(SHOTS / name))

        # ---------- 로그인 화면 ----------
        c0 = new_ctx()
        pg0 = c0.new_page()
        pg0.goto(BASE)
        pg0.wait_for_selector('#loginView:not(.hidden)')
        check('로그인 화면: 초대 코드 입력칸 보임', pg0.is_visible('#loginToken'))
        shot(pg0, '01-login.png')
        # 잘못된 초대 링크
        pg0.goto(BASE + '#token=invalid-token-xyz')
        pg0.wait_for_selector('#loginError:not(.hidden)')
        check('잘못된 초대 링크: 오류 메시지 + 해시 제거', '확인하지 못했습니다' in pg0.inner_text('#loginError') and pg0.evaluate('location.hash') == '', pg0.inner_text('#loginError'))
        c0.close()

        # ---------- 관리자: 초대 링크 자동 로그인 ----------
        c1 = new_ctx()
        c1.grant_permissions(['clipboard-read', 'clipboard-write'])
        admin = c1.new_page()
        admin.on('dialog', lambda d: d.accept())
        admin.goto(BASE + '#token=' + ids['admin_token'])
        admin.wait_for_selector('#tabBar button[data-view="tasks"]')
        admin.locator('#tabBar button[data-view="tasks"]').click()
        admin.wait_for_selector('.task-item')
        check('초대 링크 로그인: URL 해시 제거', admin.evaluate('location.hash') == '')
        check('초대 링크 로그인: 토큰 localStorage 저장', admin.evaluate("localStorage.getItem('wt_token_v1')") == ids['admin_token'])
        expect(admin.locator('.task-item')).to_have_count(3)
        texts = admin.locator('.task-item').all_inner_texts()
        check('업무 목록: 3건 + 대상자 상태 칩 표시', any('주일 2부 예배 안내문 제작' in t for t in texts) and any('김은혜 진행중' in t and '박준호 미확인' in t for t in texts), texts)
        check('목록 레이아웃: 가로 넘침 없음', admin.evaluate('document.documentElement.scrollWidth <= 390'))
        shot(admin, '02-tasks-list-admin.png')

        # 필터
        admin.locator('.chip', has_text='미확인만').click()
        expect(admin.locator('.task-item')).to_have_count(1)  # t1(B 미확인)만 해당
        # 필터 카운트 직접 확인
        unread_items = admin.locator('.task-item').all_inner_texts()
        check('필터: 미확인만 보기 → 미확인 대상자가 있는 업무만', all('미확인' in t for t in unread_items), unread_items)
        admin.locator('.chip', has_text='내가 지시한').click()
        expect(admin.locator('.task-item')).to_have_count(3)
        admin.locator('.chip', has_text='내게 온').click()
        expect(admin.locator('.empty')).to_be_visible()
        check('필터: 내게 온 업무(관리자는 대상자 아님) → 빈 안내', '내게 온 업무가 없습니다' in admin.inner_text('.empty'))
        admin.locator('.chip', has_text='전체').click()
        expect(admin.locator('.task-item')).to_have_count(3)

        # ---------- 대화방 (관리자) ----------
        admin.locator('.task-item', has_text='주일 2부 예배 안내문 제작').click()
        admin.wait_for_selector('#chatScroll .bubble')
        room_text = admin.inner_text('#chatScroll')
        check('대화방: 지시 말풍선·댓글·시스템 메시지', '업무 지시' in room_text and '안내문 글씨는 조금 크게' in room_text and '확인했습니다' in room_text and '진행 중으로 바꿨습니다' in room_text, room_text[:300])
        check('대화방: 첨부파일 카드 표시', admin.locator('#chatScroll .att-file').count() == 1 and '예시_안내문.txt' in admin.inner_text('#chatScroll'))
        strip = admin.inner_text('#statusStrip')
        check('대화방: 상태 스트립(진행중 1·미확인 1)', '진행중 1' in strip and '미확인 1' in strip, strip)
        shot(admin, '03-room-admin.png')

        # 대상자 현황 시트
        admin.locator('[data-action="open-status-sheet"]').click()
        admin.wait_for_selector('#sheet .target-row')
        sheet_text = admin.inner_text('#sheet')
        check('대상자 시트: 누가 읽었는지·상태·시각', '김은혜' in sheet_text and '박준호' in sheet_text and '확인 ' in sheet_text and '미확인' in sheet_text and '다시 알림' in sheet_text, sheet_text)
        shot(admin, '04-status-sheet.png')
        admin.locator('#sheet [data-action="close-sheet"]').click()

        # 댓글 보내기
        admin.fill('#msgInput', '시안은 내일 오전까지 부탁해요.')
        admin.locator('[data-action="send-msg"]').click()
        admin.wait_for_function("document.getElementById('chatScroll').innerText.includes('시안은 내일 오전까지 부탁해요.')")
        check('댓글 전송: 말풍선 추가', '시안은 내일 오전까지 부탁해요.' in admin.inner_text('#chatScroll'))
        admin.go_back() if False else admin.locator('[data-action="close-overlay"]').click()
        admin.wait_for_selector('.task-item')

        # ---------- 새 업무 작성 ----------
        admin.locator('#fab').click()
        admin.wait_for_selector('#composeForm')
        admin.fill('#composeTitle', '유초등부 성탄 발표회 좌석 배치')
        admin.fill('#composeBody', '성탄 발표회 당일 좌석 배치도를 만들어 주세요.')
        admin.locator('#targetPicks .pick-chip', has_text='박준호').click()
        admin.locator('#targetPicks .pick-chip', has_text='이서연').click()
        admin.fill('#composeDue', '2026-12-27')
        tmp = tempfile.NamedTemporaryFile('w', suffix='.txt', delete=False, encoding='utf-8')
        tmp.write('좌석 배치 예시'); tmp.close()
        admin.set_input_files('#fileInput', tmp.name)
        admin.wait_for_selector('#composeForm .file-chip')
        check('새 업무: 대상자 다중 선택 2명 + 첨부파일 준비', '2명 선택' in admin.inner_text('#composeForm') and admin.locator('#composeForm .file-chip').count() == 1)
        shot(admin, '05-compose.png')
        admin.locator('#composeSubmit').click()
        admin.wait_for_selector('#chatScroll .bubble')
        admin.wait_for_function("document.querySelector('.overlay-title').innerText.includes('유초등부 성탄 발표회 좌석 배치')")
        check('새 업무 전송: 대화방으로 이동 + 첨부파일', admin.locator('#chatScroll .att-file').count() == 1, admin.inner_text('#chatScroll')[:200])
        admin.locator('[data-action="close-overlay"]').click()
        admin.wait_for_selector('.task-item')
        expect(admin.locator('.task-item')).to_have_count(4)
        shot(admin, '06-tasks-list-after-create.png')

        # ---------- 교역자 A: 내게 온 업무·자동 확인·완료 ----------
        c2 = new_ctx()
        pa = c2.new_page()
        pa.goto(BASE + '#token=' + ids['a']['token'])
        pa.wait_for_selector('#tabBar button[data-view="tasks"]')
        pa.locator('#tabBar button[data-view="tasks"]').click()
        pa.wait_for_selector('.task-item')
        pa.locator('.chip', has_text='내게 온').click()
        expect(pa.locator('.task-item')).to_have_count(2)  # t1, t3
        check('A: 내게 온 업무 필터', pa.locator('.task-item').count() == 2)
        pa.locator('.chip', has_text='전체').click()
        shot(pa, '07-tasks-list-member.png')
        pa.locator('.task-item', has_text='주일 2부 예배 안내문 제작').click()
        pa.wait_for_selector('#chatScroll .bubble')
        pa.wait_for_selector('#statusStrip [data-action="set-status"]')
        strip_a = pa.inner_text('#statusStrip')
        check('A 대화방: 내 상태 버튼(완료 처리) 노출', '내 상태' in strip_a and '완료 처리' in strip_a, strip_a)
        check('A 대화방: 첨부 이미지 아님 파일 카드 + 댓글', '예시_안내문.txt' in pa.inner_text('#chatScroll'))
        shot(pa, '08-room-member.png')
        pa.locator('#statusStrip [data-action="set-status"][data-status="완료"]').click()
        pa.wait_for_function("document.getElementById('chatScroll').innerText.includes('업무를 완료했습니다.')")
        check('A 완료 처리: 시스템 메시지 + 상태 스트립', '완료했습니다' in pa.inner_text('#chatScroll') and '완료 1' in pa.inner_text('#statusStrip'), pa.inner_text('#statusStrip'))
        shot(pa, '09-room-member-done.png')
        # A: t2(현수막) 화면에서 이미지 첨부 표시 확인 (A는 t2 대상자 아님 → 안 보여야 정상)
        pa.locator('[data-action="close-overlay"]').click()
        pa.wait_for_selector('.task-item')
        names_a = pa.locator('.task-item .task-title').all_inner_texts()
        check('A 목록: 참여하지 않은 업무(현수막)는 보이지 않음', all('현수막' not in n for n in names_a), names_a)
        c2.close()

        # ---------- 교역자 B: 이미지 말풍선 + 완료 ----------
        c3 = new_ctx()
        pb = c3.new_page()
        pb.goto(BASE + '#token=' + ids['b']['token'])
        pb.wait_for_selector('#tabBar button[data-view="tasks"]')
        pb.locator('#tabBar button[data-view="tasks"]').click()
        pb.wait_for_selector('.task-item')
        pb.locator('.task-item', has_text='성탄 감사예배 현수막 시안').click()
        pb.wait_for_selector('#chatScroll img.att-img[data-loaded="1"]')
        check('B 대화방: 이미지 첨부 썸네일 로드', pb.locator('#chatScroll img.att-img').count() == 1)
        shot(pb, '10-room-image.png')
        pb.locator('[data-action="open-status-sheet"]').click()
        pb.wait_for_selector('#sheet .target-row')
        check('B: 대상자 현황 시트에서 본인 상태 변경 가능', pb.locator('#sheet [data-action="set-status"][data-member="%s"]' % ids['b']['id']).count() >= 1)
        pb.locator('#sheet [data-action="close-sheet"]').click()
        pb.locator('#statusStrip [data-action="set-status"][data-status="진행중"]').click()
        pb.wait_for_function("document.getElementById('chatScroll').innerText.includes('진행 중으로 바꿨습니다')")
        check('B 진행중 처리', '진행 중으로 바꿨습니다' in pb.inner_text('#chatScroll'))
        pb.locator('[data-action="close-overlay"]').click()
        pb.wait_for_selector('.task-item')
        # 대상자별 탭
        pb.locator('.tabbar button[data-view="members"]').click()
        pb.wait_for_selector('.member-card')
        shot(pb, '11-members-tab.png')
        member_text = pb.inner_text('#main')
        check('대상자별 탭: 교역자 카드·상태별 카운트', '김은혜' in member_text and '박준호' in member_text and '완료' in member_text)
        check('대상자별: 가로 넘침 없음', pb.evaluate('document.documentElement.scrollWidth <= 390'))
        pb.locator('.member-card', has_text='김은혜').click()
        pb.wait_for_selector('.overlay-head .overlay-title')
        check('대상자 상세: 해당 교역자 업무 목록', '주일 2부 예배 안내문 제작' in pb.inner_text('#overlay'))
        shot(pb, '12-member-detail.png')
        pb.locator('[data-action="close-overlay"]').click()
        # 알림 탭
        pb.locator('.tabbar button[data-view="notifs"]').click()
        pb.wait_for_selector('.notif-item')
        check('알림 탭: 알림 목록 표시', pb.locator('.notif-item').count() >= 3, pb.locator('.notif-item').count())
        shot(pb, '13-notifs.png')
        # 설정 탭
        pb.locator('.tabbar button[data-view="settings"]').click()
        pb.wait_for_selector('#notifyForm')
        pb.wait_for_timeout(600)
        settings_text = pb.inner_text('#main')
        check('설정 탭: 내 정보·방해금지·관리자 메뉴 없음(일반 교역자)', '내 정보' in settings_text and '방해 금지 시간' in settings_text and '교역자 관리' not in settings_text, settings_text[:200])
        shot(pb, '14-settings-member.png')
        pb.locator('#quietStart').fill('21:30')
        pb.locator('#notifyForm button[type="submit"]').click()
        pb.wait_for_function("document.getElementById('toast').innerText.includes('알림 설정을 저장했어요')")
        saved_notify = json.loads(env.ctx.eval('JSON.stringify(parseNotify_(getMemberById_(%s)))' % json.dumps(ids['b']['id'])))
        check('알림 설정 저장: 서버 반영(quietStart 21:30)', saved_notify['quietStart'] == '21:30' and saved_notify['quietEnabled'] is True, saved_notify)
        c3.close()

        # ---------- 관리자: 새로고침 후 최신 상태·관리자 화면 ----------
        admin.reload()
        admin.wait_for_selector('#tabBar button[data-view="tasks"]')
        admin.locator('#tabBar button[data-view="tasks"]').click()
        admin.wait_for_selector('.task-item')
        admin.locator('.task-item', has_text='주일 2부 예배 안내문 제작').click()
        admin.wait_for_selector('#chatScroll .bubble')
        admin.locator('[data-action="open-status-sheet"]').click()
        admin.wait_for_selector('#sheet .target-row')
        stext = admin.inner_text('#sheet')
        check('관리자 재확인: A 완료·B 미확인 반영', '완료' in stext and '미확인' in stext, stext[:200])
        admin.locator('#sheet [data-action="close-sheet"]').click()
        admin.locator('[data-action="open-task-menu"]').click()
        admin.wait_for_selector('#sheet .sheet-title')
        check('업무 메뉴: 보관·삭제 버튼', '보관하기' in admin.inner_text('#sheet') and '업무 삭제' in admin.inner_text('#sheet'))
        admin.locator('#sheet [data-action="close-sheet"]').click()
        admin.locator('[data-action="close-overlay"]').click()
        admin.wait_for_selector('.task-item')
        admin.locator('.tabbar button[data-view="settings"]').click()
        admin.wait_for_selector('#meForm')
        check('설정 탭(관리자): 관리자 메뉴 4개(교역자·직원 / 멤버별 NAS / 예배 시간 / 자료 폴더·시스템)', admin.locator('[data-action="admin-open"]').count() == 4 and admin.locator('[data-action="admin-open"][data-admin="nas"]').count() == 1)
        shot(admin, '15-settings-admin.png')
        admin.locator('[data-action="admin-open"][data-admin="members"]').click()
        admin.wait_for_selector('#adminAddForm')
        shot(admin, '16-admin-members.png')
        before_count = admin.locator('.admin-member').count()
        admin.fill('#newName', '최하늘')
        admin.fill('#newRole', '목사')
        admin.locator('#adminAddForm button[type="submit"]').click()
        admin.wait_for_function("document.querySelectorAll('.admin-member').length === %d" % (before_count + 1))
        check('교역자 추가: 목록 반영 + 초대 링크 복사', admin.locator('.admin-member', has_text='최하늘').count() == 1)
        newbie = json.loads(env.ctx.eval('JSON.stringify(readTable_("MEMBERS").filter(function(m){return m.name==="최하늘"})[0])'))
        check('교역자 추가: 서버에 활성 교역자·토큰 생성', newbie['active'] == 'Y' and len(newbie['token']) >= 30, newbie)
        clip = admin.evaluate('navigator.clipboard.readText()')
        check('초대 링크 클립보드 복사', '#token=' + newbie['token'] in clip, clip)
        # 링크 재발급
        admin.locator('.admin-member', has_text='최하늘').locator('[data-action="member-reissue"]').click()
        admin.wait_for_function("document.getElementById('toast').innerText.includes('새 초대 링크')")
        newbie2 = json.loads(env.ctx.eval('JSON.stringify(readTable_("MEMBERS").filter(function(m){return m.name==="최하늘"})[0])'))
        check('링크 재발급: 토큰 변경', newbie2['token'] != newbie['token'])
        # 비활성화
        admin.locator('.admin-member', has_text='최하늘').locator('[data-action="member-toggle"]').click()
        admin.wait_for_function("document.getElementById('toast').innerText.includes('접근을 막았습니다')")
        newbie3 = json.loads(env.ctx.eval('JSON.stringify(readTable_("MEMBERS").filter(function(m){return m.name==="최하늘"})[0])'))
        check('교역자 비활성화', newbie3['active'] == 'N')
        shot(admin, '17-admin-members-after.png')
        # 완전 삭제
        admin.locator('.admin-member', has_text='최하늘').locator('[data-action="member-delete"]').click()
        admin.wait_for_function("![...document.querySelectorAll('.admin-member')].some(function(e){return e.innerText.includes('최하늘')})")
        check('비활성 교역자 완전 삭제', admin.locator('.admin-member', has_text='최하늘').count() == 0)
        # 예배 시간 설정
        admin.locator('[data-action="admin-back"]').click()
        admin.wait_for_selector('#meForm')
        admin.locator('[data-action="admin-open"][data-admin="worship"]').click()
        admin.wait_for_selector('#worshipForm')
        wtxt = admin.input_value('#worshipText')
        check('예배 시간 화면: 기본 4구간 표시', '주일 낮예배' in wtxt and '금요기도회' in wtxt, wtxt)
        admin.fill('#worshipText', '일 08:30-12:30 주일 낮예배\n수 18:30-20:30 수요예배')
        shot(admin, '18-admin-worship.png')
        admin.locator('#worshipForm button[type="submit"]').click()
        admin.wait_for_function("document.getElementById('toast').innerText.includes('예배 시간 2개 구간')")
        saved_wins = json.loads(env.ctx.eval('JSON.stringify(getWorshipWindows_())'))
        check('예배 시간 저장: 서버 반영', len(saved_wins) == 2 and saved_wins[1]['start'] == '18:30' and saved_wins[1]['days'] == [3], saved_wins)
        admin.locator('[data-action="admin-back"]').click()
        admin.wait_for_selector('#meForm')
        admin.locator('[data-action="admin-open"][data-admin="system"]').click()
        admin.wait_for_selector('#systemForm')
        stext2 = admin.inner_text('#overlay')
        check('시스템 정보: 폴더·VAPID 공개키·버전', '업무지시_자료' in stext2 and '공개키' in stext2 and ('v1.' in stext2))
        shot(admin, '19-admin-system.png')
        admin.locator('[data-action="admin-back"]').click()
        admin.wait_for_selector('#meForm')

        # PWA: manifest·service worker
        manifest = admin.evaluate("fetch('./manifest.json').then(r=>r.json())")
        check('PWA manifest: 이름·standalone·아이콘', manifest['display'] == 'standalone' and manifest['name'] == '인천성산교회 업무지시' and len(manifest['icons']) >= 3, manifest)
        sw_ok = admin.evaluate("navigator.serviceWorker.ready.then(r => !!r.active)")
        check('Service Worker 등록됨', sw_ok is True)

        # 로그아웃
        admin.locator('[data-action="logout"]').click()
        admin.wait_for_selector('#loginView:not(.hidden)')
        check('로그아웃: 로그인 화면 복귀·토큰 삭제', admin.evaluate("localStorage.getItem('wt_token_v1')") is None)
        shot(admin, '20-login-after-logout.png')
        c1.close()
        browser.close()
    server.shutdown()

    passed = sum(1 for c in CHECKS if c['ok'])
    failed = len(CHECKS) - passed
    report = {'passed': passed, 'failed': failed, 'total': len(CHECKS), 'checks': CHECKS}
    (ROOT / 'tests' / 'ui_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'\n=== UI 결과: {passed}/{len(CHECKS)} 통과, 실패 {failed} ===')
    return 0 if failed == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
