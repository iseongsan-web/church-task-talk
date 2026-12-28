#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""직군(교역자·사무직원·관리직원) UI 검증 — v1.2.0 (390×844 모바일 뷰포트)

 · 목록: 직군 필터 칩 `전체 · 교역자 · 사무직원 · 관리직원` 과 건수·필터링(공통 업무는 모든 직군에 함께 표시)
 · 업무 카드: 업무 분류 배지(교역자·사무직원·관리직원), 대화방 제목 아래 분류
 · 새 업무: 직군별 대상자 묶음 + 「사무직원 전체」 등 전체 선택 버튼, 업무 분류 선택(대상자 직군에 맞춰 자동 → 직접 선택)
 · 관리자: 「교역자·직원 관리」 — 추가 시 직군 select·직분 예시, 「정보 수정」에서 이름·직군·직분 변경
 · 일반 사무직원·관리직원: 목록·직군 필터·설정(관리자 메뉴 없음)·대상자별 탭
 · 콘솔·페이지 오류 0건

사용: python3 tests/groups_ui_test.py
결과: tests/groups_ui_report.json
"""
import json
import os
import pathlib
import re
import sys
import threading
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

API_URL = 'http://127.0.0.1:8767/api/exec'
BASE = 'http://127.0.0.1:8767/'


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):  # noqa
        pass


def start_server():
    handler = partial(QuietHandler, directory=str(ROOT))
    srv = ThreadingHTTPServer(('127.0.0.1', 8767), handler)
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
    o1 = env.ok('member.add', admin_token, name='김은혜', role='권사', group='office')['member']
    o2 = env.ok('member.add', admin_token, name='박서연', role='사무직원', group='office')['member']
    f1 = env.ok('member.add', admin_token, name='최관리', role='권사', group='facility')['member']
    f2 = env.ok('member.add', admin_token, name='정보수', role='집사', group='관리직원')['member']
    p1 = env.ok('member.add', admin_token, name='이전도', role='전도사', group='pastor')['member']
    t_office = env.ok('task.create', admin_token, title='사무실 주보 접기', content='이번 주 주보를 접어 주세요.', targetIds=[o1['id'], o2['id']], category='office')['taskId']
    t_fac = env.ok('task.create', admin_token, title='본당 냉난방 점검', content='본당 보일러와 냉난방을 점검해 주세요.', targetIds=[f1['id'], f2['id']], category='facility')['taskId']
    t_pastor = env.ok('task.create', admin_token, title='주일 설교 원고 정리', content='원고를 정리해 주세요.', targetIds=[p1['id']], category='pastor')['taskId']
    t_common = env.ok('task.create', admin_token, title='전체 대청소 준비', content='연말 대청소 물품을 준비해 주세요.', targetIds=[o1['id'], f1['id']], category='common')['taskId']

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

        # ---------- 1. 관리자: 직군 필터 ----------
        c1 = new_ctx()
        c1.grant_permissions(['clipboard-read', 'clipboard-write'])
        admin = c1.new_page(); watch(admin, 'admin')
        admin.on('dialog', lambda d: d.accept())
        admin.set_default_timeout(30000)
        admin.goto(BASE + '#token=' + admin_token)
        admin.wait_for_selector('#tabBar button[data-view="tasks"]')
        admin.locator('#tabBar button[data-view="tasks"]').click()
        admin.wait_for_selector('.task-item')
        expect(admin.locator('.task-item')).to_have_count(4)
        gchips = [re.sub(r'\s+', ' ', g).strip() for g in admin.locator('.group-bar .gchip').all_inner_texts()]
        gnames = [re.match(r'(\S+)\s+(\d+)$', g).group(1) if re.match(r'(\S+)\s+(\d+)$', g) else g for g in gchips]
        gcounts = {re.match(r'(\S+)\s+(\d+)$', g).group(1): re.match(r'(\S+)\s+(\d+)$', g).group(2) for g in gchips if re.match(r'(\S+)\s+(\d+)$', g)}
        check('직군 필터 칩: 전체·교역자·사무직원·관리직원 4개', len(gchips) == 4 and gnames == ['전체', '교역자', '사무직원', '관리직원'], gchips)
        check('직군 필터 건수: 전체 4 · 교역자 2(1+공통) · 사무직원 2(1+공통) · 관리직원 2(1+공통)',
              gcounts == {'전체': '4', '교역자': '2', '사무직원': '2', '관리직원': '2'}, gchips)
        check('기존 필터(전체·내게 온·내가 지시한·미확인만) 유지', admin.locator('.filter-bar:not(.group-bar) .chip').count() == 4, admin.locator('.filter-bar:not(.group-bar) .chip').all_inner_texts())
        admin.screenshot(path=str(SHOTS / 'groups-01-tasks-group-bar.png'))

        admin.locator('.gchip[data-group="office"]').click()
        admin.wait_for_function("document.querySelectorAll('.task-item').length === 2")
        titles = admin.locator('.task-item .task-title').all_inner_texts()
        check('사무직원 필터: 사무직원 업무 1건 + 공통 1건(2건)', sorted(titles) == sorted(['사무실 주보 접기', '전체 대청소 준비']), titles)
        admin.screenshot(path=str(SHOTS / 'groups-02-filter-office.png'))
        admin.locator('.gchip[data-group="facility"]').click()
        admin.wait_for_function("!document.querySelector('.task-item .task-title') || [...document.querySelectorAll('.task-item .task-title')].some(e=>e.innerText==='본당 냉난방 점검')")
        titles = admin.locator('.task-item .task-title').all_inner_texts()
        check('관리직원 필터: 관리직원 업무 1건 + 공통 1건', len(titles) == 2 and '본당 냉난방 점검' in titles and '전체 대청소 준비' in titles, titles)
        admin.locator('.gchip[data-group="pastor"]').click()
        admin.wait_for_function("[...document.querySelectorAll('.task-item .task-title')].every(e=>e.innerText!=='본당 냉난방 점검')")
        titles = admin.locator('.task-item .task-title').all_inner_texts()
        check('교역자 필터: 교역자 업무 1건 + 공통 1건', len(titles) == 2 and '주일 설교 원고 정리' in titles and '전체 대청소 준비' in titles, titles)
        admin.locator('.gchip[data-group="all"]').click()
        admin.wait_for_function("document.querySelectorAll('.task-item').length === 4")
        check('전체 필터: 4건 모두 표시', admin.locator('.task-item').count() == 4)
        card_office = admin.locator('.task-item', has_text='사무실 주보 접기').inner_text()
        check('업무 카드: 업무 분류 배지(사무직원)', '사무직원' in card_office, card_office)

        # ---------- 2. 새 업무: 직군 묶음·전체 선택·분류 자동 ----------
        admin.locator('#fab').click()
        admin.wait_for_selector('#composeForm')
        check('새 업무: 직군별 묶음(교역자·사무직원·관리직원) — 본인 제외',
              admin.locator('.group-block[data-group="office"] .pick-chip').count() == 2
              and admin.locator('.group-block[data-group="facility"] .pick-chip').count() == 2
              and admin.locator('.group-block[data-group="pastor"] .pick-chip').count() == 1,
              admin.locator('.group-block').count())
        check('새 업무: 직군별 전체 선택 버튼 문구', '사무직원 전체' in admin.inner_text('.gselect[data-group="office"]')
              and '관리직원 전체' in admin.inner_text('.gselect[data-group="facility"]'), admin.locator('.gselect').all_inner_texts())
        cat_chips = admin.locator('#composeCategories .cat-chip').all_inner_texts()
        check('새 업무: 업무 분류 선택지 교역자·사무직원·관리직원·공통', cat_chips == ['교역자', '사무직원', '관리직원', '공통'], cat_chips)
        admin.fill('#composeTitle', '임시 확인 업무(사무직원 전체)')
        admin.fill('#composeBody', '사무직원 전체 선택과 분류 자동 지정을 확인하는 임시 업무입니다. 곧 삭제됩니다.')
        admin.locator('.gselect[data-group="office"]').click()
        admin.wait_for_function("document.querySelector('#composeForm .field-label .hint').innerText.includes('2명 선택') || document.querySelector('#composeForm').innerText.includes('2명 선택')")
        on_cat = admin.locator('#composeCategories .cat-chip.on').inner_text()
        sel_hint = admin.inner_text('#composeForm')
        check('「사무직원 전체」 선택: 2명 선택 + 분류 자동 사무직원',
              '2명 선택' in sel_hint and on_cat == '사무직원' and '대상자 직군에 맞춰 자동' in sel_hint, (on_cat, sel_hint[:200]))
        admin.locator('.gselect[data-group="facility"]').click()
        admin.wait_for_function("document.querySelector('#composeForm').innerText.includes('4명 선택')")
        on_cat2 = admin.locator('#composeCategories .cat-chip.on').inner_text()
        check('관리직원 전체도 선택(4명): 섞이면 분류 자동 공통', on_cat2 == '공통', on_cat2)
        admin.locator('.gselect[data-group="facility"]').click()
        admin.wait_for_function("document.querySelector('#composeForm').innerText.includes('2명 선택')")
        on_cat3 = admin.locator('#composeCategories .cat-chip.on').inner_text()
        check('관리직원 전체 해제: 다시 2명·분류 사무직원으로 자동 복귀', on_cat3 == '사무직원', on_cat3)
        admin.screenshot(path=str(SHOTS / 'groups-03-compose-group-select.png'))
        admin.locator('#composeSubmit').click()
        admin.wait_for_selector('#chatScroll .bubble', timeout=30000)
        admin.wait_for_function("document.querySelector('.overlay-title').innerText.includes('임시 확인 업무')")
        check('새 업무 생성: 대화방 제목 아래 분류(사무직원) 표시', '사무직원' in admin.inner_text('.overlay-title'), admin.inner_text('.overlay-title'))
        admin.locator('[data-action="close-overlay"]').click()
        admin.wait_for_selector('.task-item')
        expect(admin.locator('.task-item')).to_have_count(5)
        latest = json.loads(env.ctx.eval('JSON.stringify(readTable_("TASKS").filter(function(t){return t.title==="임시 확인 업무(사무직원 전체)"})[0])'))
        targets = json.loads(env.ctx.eval('JSON.stringify(readTable_("TARGETS").filter(function(x){return x.taskId===%s}).map(function(x){return x.memberId}))' % json.dumps(latest['id'])))
        check('새 업무 서버 반영: category=office·대상자 사무직원 2명만',
              latest['category'] == 'office' and sorted(targets) == sorted([o1['id'], o2['id']]), (latest.get('category'), targets))
        # 임시 업무 삭제 후 새로고침
        env.ok('task.delete', admin_token, taskId=latest['id'])
        admin.reload()
        admin.wait_for_selector('#tabBar button[data-view="tasks"]')
        admin.locator('#tabBar button[data-view="tasks"]').click()
        admin.wait_for_selector('.task-item')
        expect(admin.locator('.task-item')).to_have_count(4)
        check('임시 업무 정리: 목록 4건으로 복귀', admin.locator('.task-item').count() == 4)

        # ---------- 3. 관리자: 교역자·직원 관리 ----------
        admin.locator('.tabbar button[data-view="settings"]').click()
        admin.wait_for_selector('#meForm')
        settings_text = admin.inner_text('#main')
        check('설정(관리자): 「교역자·직원 관리」 메뉴·내 정보 직군 표시',
              '교역자·직원 관리' in settings_text and '교역자 · 목사' in settings_text, settings_text[:300])
        admin.locator('[data-action="admin-open"][data-admin="members"]').click()
        admin.wait_for_selector('#adminAddForm')
        check('관리 화면 제목: 교역자·직원 관리', '교역자·직원 관리' in admin.inner_text('.overlay-head'))
        check('새 교역자·직원 추가: 직군 select(교역자·사무직원·관리직원)',
              admin.locator('#newGroup option').all_inner_texts() == ['교역자', '사무직원', '관리직원'], admin.locator('#newGroup option').all_inner_texts())
        dl = admin.locator('#roleOptions option').evaluate_all('els => els.map(e => e.value)')
        check('직분 예시: 담임목사·목사·전도사·사무직원·관리직원 포함',
              all(x in dl for x in ['담임목사', '목사', '전도사', '사무직원', '관리직원']), dl)
        member_texts = admin.locator('.admin-member').all_inner_texts()
        check('교역자·직원 목록 6명: 직군 배지(교역자·사무직원·관리직원) 표시',
              len(member_texts) == 6 and any('김은혜' in t and '사무직원' in t for t in member_texts)
              and any('최관리' in t and '관리직원' in t for t in member_texts) and any('이전도' in t and '교역자' in t for t in member_texts), member_texts)
        admin.screenshot(path=str(SHOTS / 'groups-04-admin-members.png'))
        # 추가: 사무직원
        admin.fill('#newName', '임시직원')
        admin.fill('#newRole', '권사')
        admin.select_option('#newGroup', 'office')
        admin.locator('#adminAddForm button[type="submit"]').click()
        admin.wait_for_function("document.querySelectorAll('.admin-member').length === 7")
        newbie = json.loads(env.ctx.eval('JSON.stringify(readTable_("MEMBERS").filter(function(m){return m.name==="임시직원"})[0])'))
        clip = admin.evaluate('navigator.clipboard.readText()')
        check('직군 선택 추가: 사무직원으로 저장·토큰 발급·링크 복사',
              newbie['group'] == 'office' and newbie['role'] == '권사' and newbie['isAdmin'] == 'N' and newbie['active'] == 'Y'
              and ('#token=' + newbie['token']) in clip, (newbie.get('group'), newbie.get('isAdmin')))
        check('추가된 직원 카드에 사무직원 배지', '사무직원' in admin.locator('.admin-member', has_text='임시직원').inner_text())
        # 정보 수정: 직군을 관리직원으로, 직분을 집사로
        admin.locator('.admin-member', has_text='임시직원').locator('[data-action="member-edit"]').click()
        admin.wait_for_selector('#memberEditForm')
        check('정보 수정 폼: 현재 직군 office 선택 상태',
              admin.input_value('#editGroup') == 'office' and admin.input_value('#editName') == '임시직원', admin.input_value('#editGroup'))
        admin.select_option('#editGroup', 'facility')
        admin.fill('#editRole', '집사')
        admin.locator('#memberEditForm button[type="submit"]').click()
        admin.wait_for_function("document.getElementById('toast').innerText.includes('저장했어요')")
        admin.wait_for_function("!document.getElementById('memberEditForm')")
        edited = json.loads(env.ctx.eval('JSON.stringify(readTable_("MEMBERS").filter(function(m){return m.name==="임시직원"})[0])'))
        check('정보 수정: 직군 office→facility·직분 집사·이름 유지·토큰 유지',
              edited['group'] == 'facility' and edited['role'] == '집사' and edited['name'] == '임시직원' and edited['token'] == newbie['token'], edited)
        check('수정 뒤 카드 배지 관리직원', '관리직원' in admin.locator('.admin-member', has_text='임시직원').inner_text())
        admin.screenshot(path=str(SHOTS / 'groups-05-admin-edit-saved.png'))
        # 임시 직원 정리(비활성 → 완전 삭제)
        admin.locator('.admin-member', has_text='임시직원').locator('[data-action="member-toggle"]').click()
        admin.wait_for_function("document.getElementById('toast').innerText.includes('접근을 막았습니다')")
        admin.locator('.admin-member', has_text='임시직원').locator('[data-action="member-delete"]').click()
        admin.wait_for_function("![...document.querySelectorAll('.admin-member')].some(function(e){return e.innerText.includes('임시직원')})")
        check('임시 직원 정리: 완전 삭제 후 6명', admin.locator('.admin-member').count() == 6)
        c1.close()

        # ---------- 4. 일반 사무직원(김은혜) ----------
        c2 = new_ctx()
        po = c2.new_page(); watch(po, 'office')
        po.set_default_timeout(30000)
        po.goto(BASE + '#token=' + o1['token'])
        po.wait_for_selector('#tabBar button[data-view="tasks"]')
        po.locator('#tabBar button[data-view="tasks"]').click()
        po.wait_for_selector('.task-item')
        expect(po.locator('.task-item')).to_have_count(2)
        ot = po.locator('.task-item .task-title').all_inner_texts()
        check('사무직원 로그인: 배정된 업무(사무실 주보 접기·전체 대청소 준비)만 표시',
              sorted(ot) == sorted(['사무실 주보 접기', '전체 대청소 준비']), ot)
        po.locator('.gchip[data-group="office"]').click()
        expect(po.locator('.task-item')).to_have_count(2)
        po.locator('.gchip[data-group="facility"]').click()
        expect(po.locator('.task-item')).to_have_count(1)
        check('사무직원: 관리직원 필터에는 공통 업무만', '전체 대청소 준비' in po.inner_text('.task-list'), po.inner_text('.task-list')[:120])
        po.locator('.gchip[data-group="pastor"]').click()
        expect(po.locator('.task-item')).to_have_count(1)
        check('사무직원: 교역자 필터에도 공통 업무만(교역자 전용 비노출)', '전체 대청소 준비' in po.inner_text('.task-list') and '주일 설교 원고 정리' not in po.inner_text('.task-list'))
        po.locator('.gchip[data-group="all"]').click()
        po.wait_for_function("document.querySelectorAll('.task-item').length === 2")
        po.locator('.tabbar button[data-view="members"]').click()
        po.wait_for_selector('.member-card')
        mt = po.inner_text('#main')
        check('사무직원 대상자별 탭: 직군 배지 표시(김은혜 사무직원·최관리 관리직원·이전도 교역자)',
              '사무직원' in mt and '관리직원' in mt and '교역자' in mt, mt[:200])
        po.locator('.tabbar button[data-view="settings"]').click()
        po.wait_for_selector('#meForm')
        st = po.inner_text('#main')
        check('사무직원 설정: 관리자 메뉴 없음·내 정보 직군 표시', po.locator('[data-action="admin-open"]').count() == 0 and '교역자·직원 관리' not in st and '사무직원 · 권사' in st, st[:200])
        po.screenshot(path=str(SHOTS / 'groups-06-office-settings.png'))
        c2.close()

        # ---------- 5. 일반 관리직원(최관리) ----------
        c3 = new_ctx()
        pf = c3.new_page(); watch(pf, 'facility')
        pf.set_default_timeout(30000)
        pf.goto(BASE + '#token=' + f1['token'])
        pf.wait_for_selector('#tabBar button[data-view="tasks"]')
        pf.locator('#tabBar button[data-view="tasks"]').click()
        pf.wait_for_selector('.task-item')
        ft = sorted(pf.locator('.task-item .task-title').all_inner_texts())
        check('관리직원 로그인: 본당 냉난방 점검·전체 대청소 준비만 표시', ft == sorted(['본당 냉난방 점검', '전체 대청소 준비']), ft)
        pf.locator('.gchip[data-group="facility"]').click()
        expect(pf.locator('.task-item')).to_have_count(2)
        pf.locator('.gchip[data-group="office"]').click()
        expect(pf.locator('.task-item')).to_have_count(1)
        check('관리직원: 사무직원 필터에는 공통 업무만', '전체 대청소 준비' in pf.inner_text('.task-list'), pf.inner_text('.task-list')[:120])
        pf.locator('.gchip[data-group="all"]').click()
        pf.wait_for_function("document.querySelectorAll('.task-item').length === 2")
        pf.locator('.task-item', has_text='본당 냉난방 점검').click()
        pf.wait_for_selector('#chatScroll .bubble')
        check('관리직원 대화방: 제목 아래 분류(관리직원)·업무 지시 말풍선', '관리직원' in pf.inner_text('.overlay-title') and '업무 지시' in pf.inner_text('#chatScroll'), pf.inner_text('.overlay-title'))
        pf.screenshot(path=str(SHOTS / 'groups-07-facility-room.png'))
        c3.close()
        browser.close()
    server.shutdown()

    check('콘솔·페이지 오류 0건', len(errors) == 0, errors[:5])
    passed = sum(1 for c in CHECKS if c['ok'])
    failed = len(CHECKS) - passed
    report = {'passed': passed, 'failed': failed, 'total': len(CHECKS), 'checks': CHECKS}
    (ROOT / 'tests' / 'groups_ui_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print('\n=== 직군 UI 결과: %d/%d 통과, 실패 %d ===' % (passed, len(CHECKS), failed))
    return 0 if failed == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
