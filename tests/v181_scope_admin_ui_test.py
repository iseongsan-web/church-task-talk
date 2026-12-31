#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v1.8.1 일지 담당 부서·교구 설정(관리자) · 내 정보 담당 부서·교구(본인) UI 검증 — 실제 브라우저(Playwright 390×844) · 가상(더미) 데이터만 사용.

 · 비관리자: 설정 → 내 정보에 담당 부서·교구 입력 카드(안내 문구 포함)는 있지만 관리자 「일지 담당 부서·교구 설정」 버튼·메뉴는 없음
   · 본인 표시 이름 저장 → profile.assignment.update · 즉시 일지 목록 제목줄·「＋ 새 일지」 담당 부서·교구에 반영 · 일지권한(SCOPES) 불변
 · 관리자: 설정 → 관리자에 「일지 담당 부서·교구 설정」 메뉴(기존 admin-open 4개는 그대로) · 목록(배지·미설정=본인만·표시 담당·토큰 미노출)
   · 편집 카드: 교적 선택 칩 토글 · 담당 부서 공통 라벨 경고 · 저장 중 버튼 잠금(더블 클릭에도 1건) · 저장 후 배지·토스트 · 오류 표시 · 취소
 · 관리자 본인 표시 이름은 내 정보 + 일지권한 목록(표시 담당)에 함께 반영 · 관리자 편집이 일반 교역자 「＋ 새 일지」 제목줄에 반영됨
 · 브라우저 저장소(localStorage·sessionStorage·Cache Storage)에 일지권한·표시설정 데이터 0 · 콘솔·페이지 오류 0 · 390px 가로 넘침 0
 · 스크린샷 downloads/church-task-talk/v181-scope-list.png · v181-scope-edit.png · v181-my-profile-dept-parish.png

사용: python3 tests/v181_scope_admin_ui_test.py
결과: tests/v181_scope_admin_ui_report.json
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

PORT = 8794
API_URL = 'http://127.0.0.1:%d/api/exec' % PORT
BASE = 'http://127.0.0.1:%d/' % PORT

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
    check("정적: 업무일지·일지권한·표시설정 프런트 블록에 localStorage/sessionStorage/indexedDB/caches 쓰기 없음(메모리 전용)",
          all(k not in wl_block for k in ('localStorage.', 'sessionStorage.', 'indexedDB.', 'indexedDB.open', 'caches.open', 'caches.match'))
          and 'function freshWorklogState()' in wl_block and 'scopeAdmin' in wl_block and 'profile:' in wl_block)
    check("정적: 내 정보 담당 부서·교구 카드 myAssignmentCard · 관리자 버튼 adminScopesBtn(wl-scopes-open) · CSS .wl-scope-*/.my-assign-*",
          'id="myAssignmentCard"' in app_text and 'id="adminScopesBtn"' in app_text and 'data-admin="scopes"' not in app_text
          and '.wl-scope-badge' in css_text and '.my-assign-row' in css_text and '.wl-scope-chips' in css_text)
    check("정적: 관리자 메뉴는 기존 admin-open 4개 그대로 두고 새 버튼은 data-action wl-scopes-open(회귀 영향 없음)",
          app_text.count('data-action="admin-open"') == 4 and 'id="adminScopesBtn" data-action="wl-scopes-open"' in app_text)

    server = start_server()
    env = T.Env()
    T.set_kst(env, datetime.fromisoformat('2026-12-31T10:00:00+09:00'))   # 목 10:00 업무 시간
    env.ctx.eval('__driveItem("folder", "인천성산교회 행정 파일 공용", ""); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_NAME", "테스트관리자"); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_ROLE", "목사");')
    env.fn('firstSetup')
    admin_token = json.loads(env.fn('showSetupInfo'))['adminInviteUrl'].split('#token=')[1]
    id_admin = env.ok('sync', admin_token)['me']['id']
    pA = env.ok('member.add', admin_token, name='박은혜', role='목사', group='pastor')['member']
    pB = env.ok('member.add', admin_token, name='이지혜', role='목사', group='pastor')['member']
    senior = env.ok('member.add', admin_token, name='최담임', role='담임목사', group='pastor')['member']
    staff = env.ok('member.add', admin_token, name='김사무', role='간사', group='office')['member']
    facility = env.ok('member.add', admin_token, name='이관리', role='관리원', group='facility')['member']
    tA, idA = pA['token'], pA['id']
    tB, idB = pB['token'], pB['id']
    tS, idS = senior['token'], senior['id']
    tStaff, idStaff = staff['token'], staff['id']
    tFac, idFac = facility['token'], facility['id']

    def add_scope(user_id, **kw):
        row = {'user_id': user_id, 'grand_parishes': kw.get('grand_parishes', ''), 'parishes': kw.get('parishes', ''),
               'cells': kw.get('cells', ''), 'depts': kw.get('depts', ''), 'view_all': kw.get('view_all', 'N'),
               'view_past_history': kw.get('view_past_history', 'N'), 'delegated_member_ids': '',
               'updated_at': '2026-12-31T10:00:00+09:00', 'updated_by': 'test'}
        env.ctx.eval('wlWriteAppend_("SCOPES", %s)' % json.dumps(row, ensure_ascii=False))

    add_scope(idA, parishes='은혜')
    add_scope(idB, parishes='지혜')
    add_scope(idS, view_all='Y')
    add_scope(idStaff, depts='사무실')
    env.fn('worklogImportMembers', [
        {'name': '홍길동', 'grand_parish': '1대교구', 'parish': '은혜', 'cell': '1속', 'title_raw': '권사', 'affiliation_year': '2026', 'status': 'ACTIVE'},
        {'name': '홍길동', 'grand_parish': '1대교구', 'parish': '은혜', 'cell': '2속', 'title_raw': '집사', 'affiliation_year': '2026', 'status': 'ACTIVE'},
        {'name': '김새가족', 'grand_parish': '2대교구', 'parish': '지혜', 'cell': '5속', 'title_raw': '성도', 'affiliation_year': '2026', 'status': 'ACTIVE'},
    ])
    env.fn('setupWorklogRestrictedDb')
    env.ok('worklog.submit', tB, idempotencyKey='k-ui-b1', workDate='2026-12-30',
           items=[{'workType': '일반업무', 'content': '지혜 교구 심방 기록', 'progressStatus': '완료', 'isIncomplete': 'N', 'nextSchedule': '', 'coopRequest': '', 'members': []}])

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

    def scope_row(uid):
        rows = json.loads(env.ctx.eval('JSON.stringify(wlRead_("SCOPES"))'))
        hits = [r for r in rows if r['user_id'] == uid]
        return hits[0] if hits else None

    with sync_playwright() as p:
        browser = p.chromium.launch()

        # =================================================================
        # 1) 비관리자(박은혜) — 내 정보 담당 부서·교구 카드 · 관리자 메뉴 없음
        # =================================================================
        ctxA = browser.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2, locale='ko-KR',
                                   timezone_id='Asia/Seoul', is_mobile=True, has_touch=True)
        ctxA.route('**/api/exec', api_handler)
        ctxA.add_init_script(INIT_JS)
        pa = ctxA.new_page()
        pa.set_default_timeout(30000)
        pa.on('pageerror', lambda e: errors.append(f'pA pageerror: {e}'))
        pa.on('console', lambda m: errors.append(f'pA console.error: {m.text}') if m.type == 'error' and 'Failed to load resource' not in (m.text or '') else None)
        pa.goto(BASE + '#token=' + tA)
        pa.wait_for_selector('.rooms-view .room-item')
        pa.locator('.tabbar button[data-view="settings"]').click()
        pa.wait_for_selector('#meForm')
        pa.wait_for_selector('#myDeptInput')
        st = pa.inner_text('#main')
        note = pa.inner_text('#myAssignmentNote')
        check("비관리자 설정: 내 정보 아래 「담당 부서 · 교구」 입력칸(myDeptInput·myParishInput) · 안내 문구 그대로",
              pa.locator('#myAssignmentCard #myDeptInput').count() == 1 and pa.locator('#myAssignmentCard #myParishInput').count() == 1
              and note.strip() == '성도 검색·열람 권한은 관리자가 「일지 담당 부서·교구 설정」에서 확정합니다.'
              and '담당 부서 · 교구' in pa.inner_text('#myAssignmentCard'), note)
        check("비관리자: 관리자 「일지 담당 부서·교구 설정」 메뉴·링크 없음(adminScopesBtn 0 · wl-scopes-open 0 · myScopeAdminLink 0)",
              pa.locator('#adminScopesBtn').count() == 0 and pa.locator('[data-action="wl-scopes-open"]').count() == 0
              and pa.locator('#myScopeAdminLink').count() == 0 and '일지 담당 부서·교구 설정' not in st.replace(note, ''), st[:200])
        check("비관리자 초기 표시: 입력칸 비어 있음(일지권한으로 대체) · 지금 표시 '교역자 · 은혜'",
              pa.input_value('#myDeptInput') == '' and pa.input_value('#myParishInput') == ''
              and '교역자 · 은혜' in pa.inner_text('#myAssignmentOrg'), pa.inner_text('#myAssignmentCard')[:200])

        # 본인 표시 이름 저장
        pa.fill('#myDeptInput', '청년부')
        pa.fill('#myParishInput', '은혜')
        pa.locator('#myAssignmentSaveBtn').click()
        pa.wait_for_function("document.querySelector('#myAssignmentOrg') && document.querySelector('#myAssignmentOrg').innerText.includes('청년부 · 은혜')", timeout=10000)
        toast_txt = pa.inner_text('#toast') if pa.locator('#toast').count() else ''
        pa.wait_for_function("document.querySelector('#toast') && document.querySelector('#toast').innerText.includes('담당 부서·교구를 저장했어요')", timeout=6000)
        req_body = log['bodies'].get('profile.assignment.update', [{}])[-1]
        check("내 정보 저장 → profile.assignment.update 1건(dept 청년부 · parish 은혜만 · 권한 필드 없음)",
              count('profile.assignment.update') == 1 and req_body == {'dept': '청년부', 'parish': '은혜'}, req_body)
        pa.wait_for_function("document.querySelector('#toast') && document.querySelector('#toast').innerText.includes('담당 부서·교구를 저장했어요')", timeout=6000)
        check("저장 성공: 토스트 '담당 부서·교구를 저장했어요.' · 카드 '지금 표시: 청년부 · 은혜'",
              '담당 부서·교구를 저장했어요' in pa.inner_text('#toast') and '지금 표시' in pa.inner_text('#myAssignmentOrg')
              and pa.inner_text('#myAssignmentOrg').replace('\n', ' ').find('청년부 · 은혜') >= 0, pa.inner_text('#myAssignmentOrg'))
        rowA = scope_row(idA)
        ctx_a = env.ok('worklog.list', tA)['context']
        check("표시 이름 저장은 일지권한(SCOPES)을 바꾸지 않음 — parishes '은혜' · depts '' 그대로 · view_all false",
              rowA['parishes'] == '은혜' and rowA['depts'] == '' and rowA['view_all'] == 'N' and ctx_a['view_all'] is False
              and ctx_a['parishes'] == ['은혜'], (rowA, ctx_a))

        # 「＋ 새 일지」 제목줄에 즉시 반영 + 관리자 전용 바로가기 없음
        pa.locator('#topBarWorklog').click()
        pa.wait_for_selector('#wlNewBtn')
        pa.wait_for_function("document.querySelector('.wl-head .wl-sub') && document.querySelector('.wl-head .wl-sub').innerText.includes('청년부 · 은혜')", timeout=8000)
        sub = pa.inner_text('.wl-head .wl-sub')
        check("일지 목록 제목줄: 담당 '청년부 · 은혜'(내 정보 표시 이름 반영) · 비관리자에게 ⚙ 일지 담당 설정 버튼 없음",
              '담당 청년부 · 은혜' in sub and pa.locator('#wlScopesOpenBtn').count() == 0, sub)
        pa.locator('#wlNewBtn').click()
        pa.wait_for_selector('#wlOrgName')
        check("「＋ 새 일지」 담당 부서·교구 칸: '청년부 · 은혜' (내 정보에서 고친 표시 이름)",
              pa.inner_text('#wlOrgName').strip() == '청년부 · 은혜', pa.inner_text('#wlOrgName'))
        check("비관리자 브라우저: worklog.scopes.list·update 요청 0건", count('worklog.scopes.list') == 0 and count('worklog.scopes.update') == 0)

        # 서버 측 권한 상승 시도(UI 밖) — 여전히 FORBIDDEN
        r0 = env.call_raw('profile.assignment.update', tA, view_all='Y')
        r1 = env.call_raw('worklog.scopes.list', tA)
        check("API: 비관리자가 view_all 부여 시도 FORBIDDEN · scopes.list FORBIDDEN · 일지권한 그대로",
              r0['ok'] is False and r0['code'] == 'FORBIDDEN' and r1['ok'] is False and r1['code'] == 'FORBIDDEN'
              and scope_row(idA)['view_all'] == 'N', (r0, r1))

        # 저장소 위생(비관리자)
        storage_a = pa.evaluate("""() => {
            const ls = {}; for (let i = 0; i < localStorage.length; i++) { const k = localStorage.key(i); ls[k] = String(localStorage.getItem(k) || '').slice(0, 4000); }
            const ss = {}; for (let i = 0; i < sessionStorage.length; i++) { const k = sessionStorage.key(i); ss[k] = String(sessionStorage.getItem(k) || ''); }
            return JSON.stringify({ls: ls, ss: ss});
        }""")
        cache_a = pa.evaluate("caches.keys().then(async ks => { let out = []; for (const k of ks) { const c = await caches.open(k); const rq = await c.keys(); out.push(k + ':' + rq.map(r => r.url).join('|')); } return out.join('\\\\n'); })")
        ov_a = pa.evaluate("({doc: document.documentElement.scrollWidth, body: document.body.scrollWidth})")
        check("비관리자 저장소 위생: localStorage·sessionStorage·Cache Storage 에 청년부·scopeAdmin·scope 데이터 없음 · 오류 0",
              all(x not in storage_a for x in ('청년부', 'scopeAdmin', 'wl-scope', 'SCOPE_UPDATE')) and all(x not in cache_a for x in ('청년부', 'scopeAdmin'))
              and len(errors) == 0, errors[:3])

        # =================================================================
        # 2) 관리자 — 내 정보 + 일지 담당 부서·교구 설정
        # =================================================================
        ctxB = browser.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2, locale='ko-KR',
                                   timezone_id='Asia/Seoul', is_mobile=True, has_touch=True)
        ctxB.route('**/api/exec', api_handler)
        ctxB.add_init_script(INIT_JS)
        ad = ctxB.new_page()
        ad.set_default_timeout(30000)
        ad.on('pageerror', lambda e: errors.append(f'admin pageerror: {e}'))
        ad.on('console', lambda m: errors.append(f'admin console.error: {m.text}') if m.type == 'error' and 'Failed to load resource' not in (m.text or '') else None)
        ad.goto(BASE + '#token=' + admin_token)
        ad.wait_for_selector('.rooms-view .room-item')
        ad.locator('.tabbar button[data-view="settings"]').click()
        ad.wait_for_selector('#meForm')
        ad.wait_for_selector('#myDeptInput')
        check("관리자 설정: 관리자 메뉴 「일지 담당 부서·교구 설정」 버튼(adminScopesBtn) · 기존 admin-open 4개 그대로 · 내 정보에 관리자 빠른 링크",
              ad.locator('#adminScopesBtn').count() == 1 and '일지 담당 부서·교구 설정' in ad.inner_text('#adminScopesBtn')
              and ad.locator('[data-action="admin-open"]').count() == 4 and ad.locator('#myScopeAdminLink').count() == 1)

        # 관리자 본인 담당 부서·교구 입력 → 스크린샷
        ad.fill('#myDeptInput', '목사실')
        ad.fill('#myParishInput', '은혜')
        ad.locator('#myAssignmentSaveBtn').click()
        ad.wait_for_function("document.querySelector('#myAssignmentOrg') && document.querySelector('#myAssignmentOrg').innerText.includes('목사실 · 은혜')", timeout=10000)
        ad.wait_for_function("document.querySelector('#toast') && document.querySelector('#toast').innerText.includes('담당 부서·교구를 저장했어요')", timeout=6000)
        ad.wait_for_function("(function(){var t=document.getElementById('toast'); return !t || t.classList.contains('hidden');})()", timeout=8000)
        ad.evaluate("document.querySelector('#myAssignmentCard').scrollIntoView({block:'center'})")
        ad.wait_for_timeout(250)
        ad.screenshot(path=str(SHOTS / 'v181-my-profile-dept-parish.png'))
        check("관리자 내 정보 저장: 지금 표시 '목사실 · 은혜' · 토스트 · 입력칸 값 유지(목사실/은혜)",
              '목사실 · 은혜' in ad.inner_text('#myAssignmentOrg') and ad.input_value('#myDeptInput') == '목사실'
              and ad.input_value('#myParishInput') == '은혜')
        check("스크린샷 저장: downloads/church-task-talk/v181-my-profile-dept-parish.png",
              (SHOTS / 'v181-my-profile-dept-parish.png').exists() and (SHOTS / 'v181-my-profile-dept-parish.png').stat().st_size > 10000)

        # 일지 담당 부서·교구 설정 열기
        n_list0 = count('worklog.scopes.list')
        ad.locator('#adminScopesBtn').click()
        ad.wait_for_selector('.wl-scope-member')
        check("관리자 「일지 담당 부서·교구 설정」 열림: worklog.scopes.list 1건 · 제목 · 활성 교역자·직원 6명 카드",
              count('worklog.scopes.list') == n_list0 + 1 and '일지 담당 부서·교구 설정' in ad.inner_text('.overlay-title')
              and ad.locator('.wl-scope-member').count() == 6, (count('worklog.scopes.list'), ad.locator('.wl-scope-member').count()))
        cardA = ad.inner_text('.wl-scope-member[data-scope-member="%s"]' % idA)
        cardB = ad.inner_text('.wl-scope-member[data-scope-member="%s"]' % idB)
        cardS = ad.inner_text('.wl-scope-member[data-scope-member="%s"]' % idS)
        cardF = ad.inner_text('.wl-scope-member[data-scope-member="%s"]' % idFac)
        cardAdm = ad.inner_text('.wl-scope-member[data-scope-member="%s"]' % id_admin)
        check("목록 배지: 박은혜 '교구: 은혜' + '표시 담당: 청년부 · 은혜' · 이지혜 '교구: 지혜' · 최담임 '전체 열람' · 이관리 '미설정(본인만)'",
              '교구: 은혜' in cardA and '표시 담당: 청년부 · 은혜' in cardA and '교구: 지혜' in cardB
              and '전체 열람' in cardS and '미설정(본인만)' in cardF, (cardA, cardB, cardS, cardF))
        check("관리자 본인 카드: '관리자 · 전체 열람 기본' + 내 정보 표시 '목사실 · 은혜' 함께 보임",
              '관리자 · 전체 열람 기본' in cardAdm and '표시 담당: 목사실 · 은혜' in cardAdm, cardAdm)
        html_ov = ad.content()
        check("일지권한 화면에 초대 토큰·성도 이름 없음", all(tok not in html_ov for tok in (admin_token, tA, tB, tS, tStaff, tFac, '홍길동')))
        ad.wait_for_function("(function(){var t=document.getElementById('toast'); return !t || t.classList.contains('hidden');})()", timeout=8000)
        ad.evaluate("(function(){var b=document.querySelector('.overlay-body'); if(b) b.scrollTop = 0;})()")
        ad.wait_for_timeout(150)
        ad.screenshot(path=str(SHOTS / 'v181-scope-list.png'))
        check("스크린샷 저장: downloads/church-task-talk/v181-scope-list.png",
              (SHOTS / 'v181-scope-list.png').exists() and (SHOTS / 'v181-scope-list.png').stat().st_size > 10000)

        # 편집 카드 — 박은혜
        ad.locator('.wl-scope-member[data-scope-member="%s"] [data-action="wl-scope-edit"]' % idA).click()
        ad.wait_for_selector('.wl-scope-form')
        formA = ad.locator('.wl-scope-form')
        check("편집 카드: 박은혜 현재 값(교구 '은혜' · 대교구/속회/담당 부서 빈칸 · 전체 열람/과거이력 꺼짐)",
              ad.input_value('#wlScopeParish_' + idA) == '은혜' and ad.input_value('#wlScopeGrand_' + idA) == ''
              and ad.input_value('#wlScopeDepts_' + idA) == '' and not ad.locator('#wlScopeViewAll_' + idA).is_checked()
              and not ad.locator('#wlScopeViewPast_' + idA).is_checked())
        check("교적 선택 칩: 교구 칩 은혜·지혜 · 대교구 칩 1대교구·2대교구 · 속회 칩 1속·2속·5속 · 현재 '은혜' 칩 on",
              ad.locator('.wl-scope-chips[data-scope-chips="parishes"] .wl-chip').count() == 2
              and ad.locator('.wl-scope-chips[data-scope-chips="grand_parishes"] .wl-chip').count() == 2
              and ad.locator('.wl-scope-chips[data-scope-chips="cells"] .wl-chip').count() == 3
              and 'on' in (ad.locator('[data-action="wl-scope-chip"][data-field="parishes"][data-val="은혜"]').get_attribute('class') or ''))
        # 칩 토글 → 지혜 추가
        ad.locator('[data-action="wl-scope-chip"][data-field="parishes"][data-val="지혜"]').click()
        check("칩 '지혜' 클릭 → 교구 입력칸 '은혜, 지혜' · 칩 on",
              ad.input_value('#wlScopeParish_' + idA) == '은혜, 지혜'
              and 'on' in (ad.locator('[data-action="wl-scope-chip"][data-field="parishes"][data-val="지혜"]').get_attribute('class') or ''))
        check("담당 부서 경고 1줄(기본): '교구별로 나누려면 … 공통 라벨은 비워 두세요.' 표시",
              '교구별로 나누려면' in ad.inner_text('#wlScopeDeptWarn_' + idA) and '비워 두세요' in ad.inner_text('#wlScopeDeptWarn_' + idA))
        ad.fill('#wlScopeDepts_' + idA, '교역자')
        w1 = ad.inner_text('#wlScopeDeptWarn_' + idA)
        ad.fill('#wlScopeDepts_' + idA, '교육부')
        w2 = ad.inner_text('#wlScopeDeptWarn_' + idA)
        check("담당 부서에 '교역자' 입력 → 강한 경고(직군 공통 라벨) · '교육부' 로 바꾸면 기본 안내로 돌아감",
              '직군 공통 라벨' in w1 and '교역자' in w1 and '직군 공통 라벨' not in w2, (w1, w2))
        ad.wait_for_function("(function(){var t=document.getElementById('toast'); return !t || t.classList.contains('hidden');})()", timeout=8000)
        ad.evaluate("document.querySelector('.wl-scope-form').scrollIntoView({block:'center'})")
        ad.wait_for_timeout(250)
        ad.screenshot(path=str(SHOTS / 'v181-scope-edit.png'))
        check("스크린샷 저장: downloads/church-task-talk/v181-scope-edit.png",
              (SHOTS / 'v181-scope-edit.png').exists() and (SHOTS / 'v181-scope-edit.png').stat().st_size > 10000)

        # 저장 — hold 로 잠금·중복 방지 확인
        n_upd0 = count('worklog.scopes.update')
        held['actions'].add('worklog.scopes.update')
        ad.locator('#wlScopeSave_' + idA).click()
        deadline = time.time() + 8
        while time.time() < deadline and len(held['routes']) == 0:
            ad.wait_for_timeout(120)
        btn_state = ad.evaluate("(function(){var b=document.getElementById('wlScopeSave_%s'); return b ? {dis:b.disabled, txt:b.innerText} : null;})()" % idA)
        ad.evaluate("(function(){var f=document.querySelector('.wl-scope-form'); if(f){ var b=f.querySelector('button[type=submit]'); if(b && !b.disabled) b.click(); }})()")
        ad.wait_for_timeout(450)
        check("저장 중: 버튼 잠김('저장 중…') · 다시 눌러도 요청 1건(더블 클릭 중복 0) · 아직 목록 배지 낙관 변경 없음(서버 확인 후 반영)",
              btn_state and btn_state.get('dis') is True and '저장 중' in (btn_state.get('txt') or '')
              and count('worklog.scopes.update') == n_upd0 + 1 and len(held['routes']) == 1
              and '부서: 교육부' not in ad.inner_text('.wl-scope-member[data-scope-member="%s"]' % idA), (btn_state, count('worklog.scopes.update')))
        sent = held['routes'][0]['body']
        check("요청 본문: userId 박은혜 · parishes '은혜, 지혜' · depts '교육부' · view_all 'N' · view_past_history 'N'",
              sent.get('userId') == idA and sent.get('parishes') == '은혜, 지혜' and sent.get('depts') == '교육부'
              and sent.get('view_all') == 'N' and sent.get('view_past_history') == 'N', sent)
        release_held('worklog.scopes.update')
        held['actions'].discard('worklog.scopes.update')
        ad.wait_for_selector('.wl-scope-form', state='detached')
        ad.wait_for_function("document.querySelector('#toast') && document.querySelector('#toast').innerText.includes('일지 권한을 저장했어요')", timeout=8000)
        newA = ad.inner_text('.wl-scope-member[data-scope-member="%s"]' % idA)
        check("저장 성공: 토스트 '박은혜 님의 일지 권한을 저장했어요.' · 카드 배지 '교구: 은혜·지혜' · '부서: 교육부' · 편집 카드 닫힘",
              '박은혜 님의 일지 권한을 저장했어요' in ad.inner_text('#toast') and '교구: 은혜·지혜' in newA and '부서: 교육부' in newA
              and ad.locator('.wl-scope-form').count() == 0, newA)
        rowA = scope_row(idA)
        aud = [x for x in json.loads(env.ctx.eval('JSON.stringify(wlRead_("AUDIT"))')) if x['action'] == 'SCOPE_UPDATE']
        check("서버 확인: SCOPES 박은혜 행 parishes '은혜,지혜' · depts '교육부' · view_all 'N' · SCOPE_UPDATE 감사로그 기록",
              rowA['parishes'] == '은혜,지혜' and rowA['depts'] == '교육부' and rowA['view_all'] == 'N' and len(aud) >= 1, rowA)

        # 이관리(미설정) — 전체 교적 열람 토글 + 담당 부서 저장
        ad.locator('.wl-scope-member[data-scope-member="%s"] [data-action="wl-scope-edit"]' % idFac).click()
        ad.wait_for_selector('.wl-scope-form')
        ad.wait_for_selector('#wlScopeViewAll_' + idFac, state='attached')
        check("미설정 이관리 편집 카드: 초기 전체 열람·과거이력 꺼짐 · 빈 입력칸",
              not ad.locator('#wlScopeViewAll_' + idFac).is_checked() and not ad.locator('#wlScopeViewPast_' + idFac).is_checked()
              and ad.input_value('#wlScopeParish_' + idFac) == '')
        ad.locator('label.wl-scope-switch:has(#wlScopeViewAll_%s) .slider' % idFac).click()
        ad.wait_for_timeout(120)
        check("전체 교적 열람 토글 클릭 → 체크됨(스위치)", ad.locator('#wlScopeViewAll_' + idFac).is_checked())
        ad.fill('#wlScopeDepts_' + idFac, '교육부')
        ad.locator('#wlScopeSave_' + idFac).click()
        ad.wait_for_function("!document.querySelector('.wl-scope-form') && document.querySelector('.wl-scope-member[data-scope-member=\"%s\"]').innerText.includes('전체 열람')" % idFac, timeout=10000)
        newF = ad.inner_text('.wl-scope-member[data-scope-member="%s"]' % idFac)
        rowF = scope_row(idFac)
        check("이관리 저장: 전체 교적 열람 토글→ 'Y' 저장 · 배지 '전체 열람' + '부서: 교육부' + '미설정(본인만)' 사라짐",
              '전체 열람' in newF and '부서: 교육부' in newF and '미설정(본인만)' not in newF and rowF['view_all'] == 'Y' and rowF['depts'] == '교육부', (newF, rowF))

        # 이지혜 — 담당 부서 '교역자' 로 저장(경고 배지 확인) + 취소 동작
        ad.locator('.wl-scope-member[data-scope-member="%s"] [data-action="wl-scope-edit"]' % idB).click()
        ad.wait_for_selector('.wl-scope-form')
        n_upd1 = count('worklog.scopes.update')
        ad.locator('.wl-scope-form [data-action="wl-scope-cancel"]').click()
        ad.wait_for_selector('.wl-scope-form', state='detached')
        check("편집 취소: 폼만 닫히고 요청 0건", count('worklog.scopes.update') == n_upd1)

        # 서버 검증 오류 — 수식 주입 (이지혜)
        ad.locator('.wl-scope-member[data-scope-member="%s"] [data-action="wl-scope-edit"]' % idB).click()
        ad.wait_for_selector('.wl-scope-form')
        ad.fill('#wlScopeDepts_' + idB, '=1+1')
        ad.locator('#wlScopeSave_' + idB).click()
        ad.wait_for_function("(function(){var e=document.querySelector('.wl-scope-error'); return e && !e.hidden && e.innerText.length>0;})()", timeout=10000)
        err_txt = ad.inner_text('.wl-scope-error')
        check("오류 표시: 담당 부서 '=1+1' 저장 → BAD_REQUEST 오류 문구(수식 시작 불가) · 폼 유지 · 입력값 보존",
              '시작할 수 없습니다' in err_txt and ad.locator('.wl-scope-form').count() == 1 and ad.input_value('#wlScopeDepts_' + idB) == '=1+1'
              and scope_row(idB)['depts'] == '', err_txt)
        ad.locator('.wl-scope-form [data-action="wl-scope-cancel"]').click()
        ad.wait_for_selector('.wl-scope-form', state='detached')

        # 이지혜 정상 저장 — 경고 배지('교역자') + 관리자 본인 편집 카드의 '내 정보' 링크
        ad.locator('.wl-scope-member[data-scope-member="%s"] [data-action="wl-scope-edit"]' % idB).click()
        ad.wait_for_selector('.wl-scope-form')
        ad.fill('#wlScopeDepts_' + idB, '교역자')
        ad.fill('#wlScopeParish_' + idB, '지혜, 은혜')
        ad.locator('#wlScopeSave_' + idB).click()
        ad.wait_for_function("!document.querySelector('.wl-scope-form') && document.querySelector('.wl-scope-member[data-scope-member=\"%s\"]').innerText.includes('부서: 교역자')" % idB, timeout=10000)
        newB = ad.inner_text('.wl-scope-member[data-scope-member="%s"]' % idB)
        check("이지혜 저장: '교구: 지혜·은혜' · '부서: 교역자' + ⚠ 직군 공통 라벨 경고 배지",
              '교구: 지혜·은혜' in newB and '부서: 교역자' in newB and '직군 공통 라벨' in newB, newB)
        ad.locator('.wl-scope-member[data-scope-member="%s"] [data-action="wl-scope-edit"]' % id_admin).click()
        ad.wait_for_selector('.wl-scope-form')
        check("관리자 본인 편집 카드: 「내 정보의 담당 부서·교구(표시) 고치기」 링크 있음 · 관리자 카드 배지 '관리자 · 전체 열람 기본'",
              ad.locator('.wl-scope-form [data-action="wl-scope-go-profile"]').count() == 1 and '관리자 · 전체 열람 기본' in cardAdm,
              (ad.locator('.wl-scope-form [data-action="wl-scope-go-profile"]').count(), cardAdm))
        ad.locator('.wl-scope-form [data-action="wl-scope-cancel"]').click()
        ad.wait_for_selector('.wl-scope-form', state='detached')

        # 오버레이 가로 넘침
        ov1 = ad.evaluate("({doc: document.documentElement.scrollWidth, body: document.body.scrollWidth})")
        # 저장소 위생(관리자)
        storage_b = ad.evaluate("""() => {
            const ls = {}; for (let i = 0; i < localStorage.length; i++) { const k = localStorage.key(i); ls[k] = String(localStorage.getItem(k) || '').slice(0, 4000); }
            const ss = {}; for (let i = 0; i < sessionStorage.length; i++) { const k = sessionStorage.key(i); ss[k] = String(sessionStorage.getItem(k) || ''); }
            return JSON.stringify({ls: ls, ss: ss});
        }""")
        cache_b = ad.evaluate("caches.keys().then(async ks => { let out = []; for (const k of ks) { const c = await caches.open(k); const rq = await c.keys(); out.push(k + ':' + rq.map(r => r.url).join('|')); } return out.join('\\\\n'); })")
        check("관리자 저장소 위생: localStorage·sessionStorage·Cache Storage 에 일지권한·표시설정 데이터('교육부'·목사실·미설정·wl-scope·scopeAdmin) 없음",
              all(x not in storage_b for x in ('교육부', '목사실', '미설정(본인만)', 'wl-scope', 'scopeAdmin', 'SCOPE_UPDATE'))
              and all(x not in cache_b for x in ('교육부', '목사실', 'scopeAdmin')), [k for k in ('교육부', '목사실', 'scopeAdmin') if k in storage_b or k in cache_b])
        check("관리자 390px: 가로 넘침 0 · 콘솔·페이지 오류 0",
              ov1['doc'] <= 390 and ov1['body'] <= 390 and len(errors) == 0, (ov1, errors[:4]))

        # 뒤로 → 설정 → 일지: 관리자 본인 + 새 일지 제목줄
        ad.locator('.overlay-head [data-action="admin-back"]').click()
        ad.wait_for_selector('#meForm')
        ad.locator('#topBarWorklog').click()
        ad.wait_for_selector('#wlScopesOpenBtn')
        ad.wait_for_selector('.wl-view .wl-head')
        ad.wait_for_function("document.querySelector('.wl-head .wl-sub') && document.querySelector('.wl-head .wl-sub').innerText.includes('목사실 · 은혜')", timeout=8000)
        sub_ad = ad.inner_text('.wl-head .wl-sub')
        ad.locator('#wlNewBtn').click()
        ad.wait_for_selector('#wlOrgName')
        check("관리자 일지 목록: ⚙ 일지 담당 부서·교구 설정 바로가기 · 제목줄 '담당 목사실 · 은혜' · 새 일지 '목사실 · 은혜'",
              '담당 목사실 · 은혜' in sub_ad and ad.inner_text('#wlOrgName').strip() == '목사실 · 은혜', (sub_ad, ad.inner_text('#wlOrgName')))
        ctxB.close()

        # =================================================================
        # 3) 일반 교역자(이지혜) — 관리자가 정한 담당 부서·교구가 「＋ 새 일지」에 반영
        # =================================================================
        ctxC = browser.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2, locale='ko-KR',
                                   timezone_id='Asia/Seoul', is_mobile=True, has_touch=True)
        ctxC.route('**/api/exec', api_handler)
        ctxC.add_init_script(INIT_JS)
        pb = ctxC.new_page()
        pb.set_default_timeout(30000)
        pb.on('pageerror', lambda e: errors.append(f'pB pageerror: {e}'))
        pb.on('console', lambda m: errors.append(f'pB console.error: {m.text}') if m.type == 'error' and 'Failed to load resource' not in (m.text or '') else None)
        pb.goto(BASE + '#token=' + tB)
        pb.wait_for_selector('.rooms-view .room-item')
        pb.locator('#topBarWorklog').click()
        pb.wait_for_selector('.wl-view .wl-head')
        pb.wait_for_function("document.querySelector('.wl-head .wl-sub') && document.querySelector('.wl-head .wl-sub').innerText.includes('교역자 · 지혜')", timeout=8000)
        lsub = pb.inner_text('.wl-head .wl-sub')
        pb.locator('#wlNewBtn').click()
        pb.wait_for_selector('#wlOrgName')
        check("관리자가 정한 일지권한이 「＋ 새 일지」에 반영: 이지혜 담당 '교역자 · 지혜' · 표시 이름을 또 비워 두면 일지권한 첫 값",
              '담당 교역자 · 지혜' in lsub and pb.inner_text('#wlOrgName').strip() == '교역자 · 지혜', (lsub, pb.inner_text('#wlOrgName')))
        ov_c = pb.evaluate("({doc: document.documentElement.scrollWidth, body: document.body.scrollWidth})")
        check("일반 교역자 390px: 가로 넘침 0 · 전체 오류 0", ov_c['doc'] <= 390 and ov_c['body'] <= 390 and len(errors) == 0, (ov_c, errors[:3]))
        ctxC.close()
        ctxA.close()
        browser.close()

    passed = sum(1 for c in CHECKS if c['ok'])
    failed = len(CHECKS) - passed
    report = {'passed': passed, 'failed': failed, 'total': len(CHECKS), 'checks': CHECKS}
    (ROOT / 'tests' / 'v181_scope_admin_ui_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'\n=== v1.8.1 일지권한·표시 담당 UI 결과: {passed}/{len(CHECKS)} 통과, 실패 {failed} ===')
    try:
        server.shutdown()
    except Exception:  # noqa
        pass
    return 0 if failed == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
