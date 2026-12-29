#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""파일 첨부 위치 이동·드래그 앤 드롭 UI 검증 — v1.3.0 (모바일 390×844 + 데스크톱 1280×900)

 · 새 업무 작성 폼: 제목 → 지시 내용 → 파일 첨부(점선 드롭존) → 대상자 → 업무 분류 → 마감일 순서
   (파일 첨부 영역이 업무지시 내용 입력 바로 아래, DOM 순서로 확인)
 · 드롭존: 안내 문구("끌어다 놓거나 … 선택하세요")·버튼·접근성 이름, 가로 넘침 없음
 · dragenter/dragover → .drag-over 하이라이트, dragleave → 해제
 · drop 으로 파일 추가 → 누적(두 번째 drop 에도 기존 목록 유지), 중복 파일은 건너뜀
 · 개별 삭제(×), 드롭존을 눌러 파일 선택(<input type=file multiple>) 창 연동 → 누적
 · 최대 100개 제한(v1.4.0), 100개 초과분 제외 안내
 · 업무 상세 댓글 창(.composer)에도 끌어다 놓기로 첨부 추가
 · 데스크톱(1280×900): 레이아웃(최대 520px 가운데 정렬) 유지·넘침 없음·드롭 동작
 · 콘솔·페이지 오류 0건, sw.js 캐시 버전 v5, 테스트 중 실제 업무 생성 없음(DB 건수 불변)

사용: python3 tests/dragdrop_ui_test.py
스크린샷: /workspace/downloads/church-task-talk/dragdrop-*.png
결과: tests/dragdrop_ui_report.json
"""
import json
import os
import pathlib
import sys
import tempfile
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

API_URL = 'http://127.0.0.1:8768/api/exec'
BASE = 'http://127.0.0.1:8768/'


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):  # noqa
        pass


def start_server():
    handler = partial(QuietHandler, directory=str(ROOT))
    srv = ThreadingHTTPServer(('127.0.0.1', 8768), handler)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    return srv


CHECKS = []


def check(name, cond, detail=''):
    CHECKS.append({'name': name, 'ok': bool(cond), 'detail': '' if cond else str(detail)})
    print(('  ✓ ' if cond else '  ✗ ') + name + ('' if cond else f'  [{detail}]'))


def make_dt(page, files):
    """Playwright JSHandle: 파일이 담긴 DataTransfer. files = [(name, content, mime)]"""
    return page.evaluate_handle(
        """(files) => {
            const dt = new DataTransfer();
            for (const f of files) dt.items.add(new File([f.content], f.name, {type: f.mime || 'text/plain'}));
            return dt;
        }""",
        [{'name': n, 'content': c, 'mime': m or 'text/plain'} for n, c, m in files],
    )


def chips(page):
    return [t.split('✕')[0].strip() for t in page.locator('#composeFiles .file-chip').all_inner_texts()]


def main():
    sw_text = (ROOT / 'sw.js').read_text(encoding='utf-8')
    server = start_server()
    env = T.Env()
    T.set_kst(env, datetime.fromisoformat('2026-12-29T10:00:00+09:00'))  # 화 10:00 (업무 시간)
    env.ctx.eval('__driveItem("folder", "인천성산교회 행정 파일 공용", ""); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_NAME", "테스트관리자"); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_ROLE", "목사");')
    env.fn('firstSetup')
    admin_token = json.loads(env.fn('showSetupInfo'))['adminInviteUrl'].split('#token=')[1]
    p1 = env.ok('member.add', admin_token, name='이전도', role='전도사', group='pastor')['member']
    o1 = env.ok('member.add', admin_token, name='김은혜', role='권사', group='office')['member']
    seeded_task = env.ok('task.create', admin_token, title='기존 업무(드롭 시험용)', content='기존 업무 본문입니다.',
                         targetIds=[p1['id']], category='pastor')['taskId']
    tasks_before = len(json.loads(env.ctx.eval('JSON.stringify(readTable_("TASKS"))')))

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

        def new_ctx(mobile=True):
            if mobile:
                ctx = browser.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2, locale='ko-KR', timezone_id='Asia/Seoul', is_mobile=True, has_touch=True)
            else:
                ctx = browser.new_context(viewport={'width': 1280, 'height': 900}, device_scale_factor=1, locale='ko-KR', timezone_id='Asia/Seoul')
            ctx.route('**/api/exec', api_handler)
            ctx.add_init_script("try{localStorage.setItem('wt_api_v1', '%s');}catch(e){}" % API_URL)
            return ctx

        def watch(page, tag):
            page.on('pageerror', lambda e: errors.append(f'{tag} pageerror: {e}'))
            page.on('console', lambda m: errors.append(f'{tag} console.error: {m.text}') if m.type == 'error' else None)

        check('sw.js 캐시 버전 v9', "CACHE_NAME = 'church-task-talk-v11'" in sw_text, sw_text[:120])

        # ================= 모바일 390×844 =================
        c1 = new_ctx(mobile=True)
        admin = c1.new_page(); watch(admin, 'mobile')
        admin.set_default_timeout(30000)
        admin.goto(BASE + '#token=' + admin_token)
        admin.wait_for_selector('#tabBar button[data-view="tasks"]')
        admin.locator('#tabBar button[data-view="tasks"]').click()
        admin.wait_for_selector('.task-item')
        admin.locator('#fab').click()
        admin.wait_for_selector('#composeForm')
        admin.locator('#composeDropzone').scroll_into_view_if_needed()

        # ---------- 1. 위치 이동: 업무지시 내용 바로 아래 ----------
        labels = admin.evaluate("""() => [...document.querySelectorAll('#composeForm > div > .field-label')]
            .map(el => (el.childNodes[0] && el.childNodes[0].textContent || '').trim())""")
        check('새 업무 필드 순서: 제목 → 지시 내용 → 파일 첨부 → 대상자 → 업무 분류 → 마감일',
              labels[:6] == ['제목', '지시 내용', '파일 첨부', '대상자', '업무 분류', '마감일'], labels)
        order = admin.evaluate("""() => {
            const form = document.getElementById('composeForm');
            const kids = [...form.children];
            const body = form.querySelector('#composeBody');
            const iBody = kids.findIndex(el => el.contains(body));
            const iDrop = kids.findIndex(el => el.contains(document.getElementById('composeDropzone')));
            const iTarget = kids.findIndex(el => el.contains(document.getElementById('targetPicks')));
            const following = !!(body.compareDocumentPosition(document.getElementById('composeDropzone')) & Node.DOCUMENT_POSITION_FOLLOWING);
            return {iBody, iDrop, iTarget, following};
        }""")
        check('파일 첨부 영역이 지시 내용 입력(#composeBody) 바로 아래 DOM 형제',
              order['iDrop'] == order['iBody'] + 1 and order['following'] and order['iDrop'] < order['iTarget'], order)
        dz = admin.locator('#composeDropzone')
        dz_box = dz.bounding_box()
        dz_text = dz.inner_text()
        check('드롭존: 점선 버튼 + 안내 문구(끌어다 놓거나·눌러서 선택)',
              dz.evaluate('el => el.tagName') == 'BUTTON'
              and '끌어다 놓거나' in dz_text and '눌러서 선택하세요' in dz_text
              and '여러 파일' in dz_text
              and 'dashed' in dz.evaluate('el => getComputedStyle(el).borderTopStyle'),
              dz_text)
        check('드롭존: 모바일 화면 폭 안에 들어옴(가로 넘침 없음)',
              dz_box and dz_box['x'] >= 0 and dz_box['x'] + dz_box['width'] <= 390
              and admin.evaluate('document.documentElement.scrollWidth <= 390'),
              (dz_box, admin.evaluate('document.documentElement.scrollWidth')))
        check('파일 첨부 안내: 최대 용량·개수·현재 0/100', '최대 1GB' in admin.inner_text('#composeForm') and '0/100' in admin.inner_text('#composeForm'))
        admin.screenshot(path=str(SHOTS / 'dragdrop-01-compose-mobile.png'))

        # ---------- 2. dragenter/dragover 하이라이트 → dragleave 해제 ----------
        dt = make_dt(admin, [('안내문_초안.txt', '안내문 초안 내용입니다.', 'text/plain')])
        admin.dispatch_event('#composeDropzone', 'dragenter', {'dataTransfer': dt})
        admin.dispatch_event('#composeDropzone', 'dragover', {'dataTransfer': dt})
        check('dragenter/dragover: 드롭존 .drag-over 하이라이트',
              admin.evaluate("document.getElementById('composeDropzone').classList.contains('drag-over')"))
        admin.screenshot(path=str(SHOTS / 'dragdrop-02-compose-dragover.png'))
        admin.dispatch_event('#composeDropzone', 'dragleave', {'dataTransfer': dt})
        check('dragleave: 하이라이트 해제',
              not admin.evaluate("document.getElementById('composeDropzone').classList.contains('drag-over')"))

        # ---------- 3. drop 1회차 ----------
        admin.dispatch_event('#composeDropzone', 'dragenter', {'dataTransfer': dt})
        admin.dispatch_event('#composeDropzone', 'dragover', {'dataTransfer': dt})
        admin.dispatch_event('#composeDropzone', 'drop', {'dataTransfer': dt})
        admin.wait_for_selector('#composeFiles .file-chip')
        c = chips(admin)
        check('drop: 파일 1개 첨부 + 하이라이트 해제', len(c) == 1 and '안내문_초안.txt' in c[0]
              and not admin.evaluate("document.getElementById('composeDropzone').classList.contains('drag-over')"), c)
        check('drop 후: 안내 문구·개수 표시(1개 첨부됨·1/100)',
              '1개 첨부됨' in admin.inner_text('#composeDropzone') and '1/100' in admin.inner_text('#composeForm'),
              admin.inner_text('#composeDropzone'))

        # ---------- 4. drop 2회차: 기존 목록 유지 + 누적 ----------
        dt2 = make_dt(admin, [('주보_시안.txt', '주보 시안 A', 'text/plain'), ('예배_순서.txt', '예배 순서표', 'text/plain')])
        admin.dispatch_event('#composeDropzone', 'drop', {'dataTransfer': dt2})
        admin.wait_for_function("document.querySelectorAll('#composeFiles .file-chip').length === 3")
        c = chips(admin)
        check('drop 두 번째: 기존 1개 유지 + 2개 누적(총 3개)',
              len(c) == 3 and all(k in ' '.join(c) for k in ['안내문_초안.txt', '주보_시안.txt', '예배_순서.txt']), c)
        check('누적 후 개수 표시(3개 첨부됨·3/100)', '3개 첨부됨' in admin.inner_text('#composeDropzone') and '3/100' in admin.inner_text('#composeForm'))
        admin.screenshot(path=str(SHOTS / 'dragdrop-03-compose-files-added.png'))

        # ---------- 5. 중복 파일은 건너뜀 ----------
        dt_dup = make_dt(admin, [('안내문_초안.txt', '안내문 초안 내용입니다.', 'text/plain')])
        admin.dispatch_event('#composeDropzone', 'drop', {'dataTransfer': dt_dup})
        admin.wait_for_function("document.getElementById('toast').innerText.includes('이미 첨부한')")
        page = admin
        page.wait_for_timeout(200)
        c = chips(admin)
        check('중복 drop: 같은 파일은 추가되지 않음(3개 유지) + 안내 토스트',
              len(c) == 3 and '이미 첨부한' in admin.inner_text('#toast'), (c, admin.inner_text('#toast')))

        # ---------- 6. 중복 + 새 파일 섞인 drop ----------
        dt_mix = make_dt(admin, [('안내문_초안.txt', '안내문 초안 내용입니다.', 'text/plain'),
                                 ('마감_체크리스트.txt', '체크리스트 1. 2. 3.', 'text/plain')])
        admin.dispatch_event('#composeDropzone', 'drop', {'dataTransfer': dt_mix})
        admin.wait_for_function("document.querySelectorAll('#composeFiles .file-chip').length === 4")
        c = chips(admin)
        check('섞인 drop: 새 파일 1개만 추가(총 4개) + 중복 건너뜀 안내',
              len(c) == 4 and '마감_체크리스트.txt' in ' '.join(c) and '건너뛰고' in admin.inner_text('#toast'), (c, admin.inner_text('#toast')))

        # ---------- 7. 개별 삭제(×) ----------
        admin.locator('#composeFiles .file-chip', has_text='주보_시안.txt').locator('[data-action="remove-pending-file"]').click()
        admin.wait_for_function("document.querySelectorAll('#composeFiles .file-chip').length === 3")
        c = chips(admin)
        check('개별 삭제(×): 주보_시안.txt 만 빠지고 3개 유지',
              len(c) == 3 and '주보_시안.txt' not in ' '.join(c) and '안내문_초안.txt' in ' '.join(c), c)

        # ---------- 8. 드롭존을 눌러 파일 선택(기존 input multiple) ----------
        tmp = tempfile.NamedTemporaryFile('w', suffix='_클릭선택.txt', prefix='', delete=False, encoding='utf-8')
        tmp.write('클릭해서 고른 파일'); tmp.close()
        with admin.expect_file_chooser() as fc_info:
            admin.locator('#composeDropzone').click()
        fc_info.value.set_files(tmp.name)
        admin.wait_for_function("document.querySelectorAll('#composeFiles .file-chip').length === 4")
        c = chips(admin)
        check('드롭존 클릭 → 파일 선택 창 → 누적(총 4개)',
              len(c) == 4 and any('_클릭선택.txt' in x for x in c), c)
        check('파일 입력: multiple 속성 유지', admin.evaluate("document.getElementById('fileInput').multiple === true"))

        # ---------- 9. 최대 100개 제한 ----------
        # 4개가 붙어 있는 상태에서 95개를 한 번에 더해 99개로 만들고, 그 뒤 2개를 drop해 100개에서 1개가 빠지는지 본다
        many = [(f'일괄_{i:02d}.txt', f'파일 {i}', 'text/plain') for i in range(1, 96)]
        dt_many = make_dt(admin, many)
        admin.dispatch_event('#composeDropzone', 'drop', {'dataTransfer': dt_many})
        admin.wait_for_function("document.querySelectorAll('#composeFiles .file-chip').length === 99", timeout=15000)
        check('99개 누적: 개수 안내 99/100', '99/100' in admin.inner_text('#composeForm'))
        check('100개 목록: 목록 영역 max-height + 스크롤',
              admin.evaluate("(() => { const el = document.getElementById('composeFiles'); const cs = getComputedStyle(el); return el.scrollHeight > el.clientHeight && cs.overflowY === 'auto'; })()"))
        box = admin.evaluate("(() => { const r = document.getElementById('composeForm').getBoundingClientRect(); return r.height; })()")
        check('100개 목록: 폼이 끝없이 길어지지 않음(목록이 스크롤로 잘림)', box < 1400, box)
        check('목록 요약: 총 개수·용량 + 전체 비우기 버튼', '총 99개' in admin.inner_text('#composeFilesSummary') and admin.locator('#composeForm [data-action="clear-pending-files"]').count() == 1)
        dt_over = make_dt(admin, [('추가_파일1.txt', '추가 1', 'text/plain'), ('추가_파일2.txt', '추가 2', 'text/plain')])
        admin.dispatch_event('#composeDropzone', 'drop', {'dataTransfer': dt_over})
        admin.wait_for_function("document.querySelectorAll('#composeFiles .file-chip').length === 100")
        c = chips(admin)
        check('최대 100개: 99개 상태에서 2개 drop → 1개만 붙고 1개 제외 안내',
              len(c) == 100 and '추가_파일1.txt' in ' '.join(c) and '추가_파일2.txt' not in ' '.join(c)
              and '빼고' in admin.inner_text('#toast'), (len(c), admin.inner_text('#toast')))
        check('100/100 표시', '100/100' in admin.inner_text('#composeForm'))
        admin.screenshot(path=str(SHOTS / 'dragdrop-04-compose-100files.png'))
        # 전체 비우기 버튼
        admin.locator('#composeForm [data-action="clear-pending-files"]').click()
        admin.wait_for_function("document.querySelectorAll('#composeFiles .file-chip').length === 0")
        check('전체 비우기: 첨부 목록 0개·목록 상자 숨김', '0/100' in admin.inner_text('#composeForm') and admin.evaluate("document.getElementById('composeFilesBox').classList.contains('hidden')"))

        # ---------- 10. 업무 상세 댓글 창(.composer)에 끌어다 놓기 ----------
        admin.locator('[data-action="close-overlay"]').click()
        admin.wait_for_selector('.task-item')
        # 닫기 전 확인창 없음(작성 중 이탈) — 폼만 닫힘
        admin.locator('.task-item', has_text='기존 업무(드롭 시험용)').click()
        admin.wait_for_selector('#roomFoot .composer')
        dt_room = make_dt(admin, [('댓글_첨부.txt', '댓글에 붙일 파일', 'text/plain')])
        admin.dispatch_event('#roomFoot .composer', 'dragenter', {'dataTransfer': dt_room})
        check('댓글 창: dragenter 시 .composer.drag-over 하이라이트',
              admin.evaluate("document.querySelector('#roomFoot .composer').classList.contains('drag-over')"))
        admin.dispatch_event('#roomFoot .composer', 'drop', {'dataTransfer': dt_room})
        admin.wait_for_selector('#roomFoot .composer .file-chip')
        room_chips = admin.locator('#roomFoot .composer .file-chip').all_inner_texts()
        check('댓글 창: drop 으로 첨부 대기 목록에 추가(보내지는 않음)',
              len(room_chips) == 1 and '댓글_첨부.txt' in room_chips[0]
              and not admin.evaluate("document.querySelector('#roomFoot .composer').classList.contains('drag-over')"), room_chips)
        admin.locator('#roomFoot [data-action="remove-msg-file"]').click()
        check('댓글 창: 첨부 대기 삭제(×)',
              admin.locator('#roomFoot .composer .file-chip').count() == 0)
        admin.locator('[data-action="close-overlay"]').click()
        admin.wait_for_selector('.task-item')

        # ---------- 11. 실제 업무가 만들어지지 않았는지(폼 제출 안 함) ----------
        tasks_after = len(json.loads(env.ctx.eval('JSON.stringify(readTable_("TASKS"))')))
        check('테스트 중 실제 업무 생성 없음(TASKS 건수 불변)', tasks_after == tasks_before == 1, (tasks_before, tasks_after))
        c1.close()

        # ================= 데스크톱 1280×900 =================
        c2 = new_ctx(mobile=False)
        desk = c2.new_page(); watch(desk, 'desktop')
        desk.set_default_timeout(30000)
        desk.goto(BASE + '#token=' + admin_token)
        desk.wait_for_selector('#tabBar button[data-view="tasks"]')
        desk.locator('#tabBar button[data-view="tasks"]').click()
        desk.wait_for_selector('.task-item')
        desk.locator('#fab').click()
        desk.wait_for_selector('#composeForm')
        desk.locator('#composeDropzone').scroll_into_view_if_needed()
        dbox = desk.locator('#composeDropzone').bounding_box()
        form_box = desk.locator('#composeForm').bounding_box()
        check('데스크톱: 새 업무 폼 최대 520px 가운데 정렬·가로 넘침 없음',
              form_box and form_box['width'] <= 520 and form_box['x'] >= (1280 - 520) / 2 - 1
              and desk.evaluate('document.documentElement.scrollWidth <= window.innerWidth'),
              (form_box, desk.evaluate('document.documentElement.scrollWidth')))
        check('데스크톱: 드롭존이 폼 안에 꽉 차게 보임',
              dbox and dbox['width'] > 300 and dbox['x'] >= form_box['x'] and dbox['x'] + dbox['width'] <= form_box['x'] + form_box['width'] + 1,
              dbox)
        dt_d = make_dt(desk, [('데스크톱_첨부1.txt', '데스크톱 1', 'text/plain'), ('데스크톱_첨부2.txt', '데스크톱 2', 'text/plain')])
        desk.dispatch_event('#composeDropzone', 'dragenter', {'dataTransfer': dt_d})
        desk.dispatch_event('#composeDropzone', 'dragover', {'dataTransfer': dt_d})
        desk.screenshot(path=str(SHOTS / 'dragdrop-05-desktop-dragover.png'))
        desk.dispatch_event('#composeDropzone', 'drop', {'dataTransfer': dt_d})
        desk.wait_for_function("document.querySelectorAll('#composeFiles .file-chip').length === 2")
        check('데스크톱: drop 으로 2개 파일 첨부(누적)', len(chips(desk)) == 2, chips(desk))
        desk.screenshot(path=str(SHOTS / 'dragdrop-06-desktop-compose.png'))
        c2.close()
        browser.close()
    server.shutdown()

    check('콘솔·페이지 오류 0건', len(errors) == 0, errors[:5])
    passed = sum(1 for c in CHECKS if c['ok'])
    failed = len(CHECKS) - passed
    report = {'passed': passed, 'failed': failed, 'total': len(CHECKS), 'checks': CHECKS}
    (ROOT / 'tests' / 'dragdrop_ui_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print('\n=== 파일 드래그앤드롭 UI 결과: %d/%d 통과, 실패 %d ===' % (passed, len(CHECKS), failed))
    return 0 if failed == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
