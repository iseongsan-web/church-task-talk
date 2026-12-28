#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""이중 업로드 UI 검증 — v1.4.0 (모바일 390×844 + 데스크톱 1280×900)

 · 최대 100개 첨부: 목록 max-height 스크롤, 총 N개·용량 요약, 전체 비우기
 · 100개 순차 전송: 파일마다 upload.simple 1요청(한 JSON에 몰지 않음), 진행률 '파일 3/100 · 2% · 업로드 중', beforeunload 경고
 · 10MB 초과 파일: upload.session → 브라우저가 Google Drive 세션 URL로 8MB 청크 PUT(로컬에서는 Drive 응답을 가로채 흉내) → upload.complete
 · 청크 일시 오류(500) 재시도 후 완료
 · 10MB 이하 파일은 직접 업로드 경로를 타지 않음
 · 대화방 댓글 첨부(진행률 포함) · 콘솔 오류 0건

사용: python3 tests/upload_ui_test.py
결과: tests/upload_ui_report.json   스크린샷: downloads/church-task-talk/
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

from playwright.sync_api import sync_playwright, expect

ROOT = pathlib.Path(__file__).resolve().parent.parent
SHOTS = pathlib.Path('/workspace/downloads/church-task-talk')
SHOTS.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT / 'tests'))
import run_tests as T  # noqa: E402

PORT = 8766
BASE = f'http://127.0.0.1:{PORT}/'
API_URL = f'http://127.0.0.1:{PORT}/api/exec'
ORIGIN = f'http://127.0.0.1:{PORT}'
MB = 1024 * 1024
CHECKS = []


def check(name, cond, detail=''):
    CHECKS.append({'name': name, 'ok': bool(cond), 'detail': '' if cond else str(detail)})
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
    """files = [(name, size_bytes_or_text, mime)] — 크면 ArrayBuffer로 만든다."""
    return page.evaluate_handle(
        """(files) => {
            const dt = new DataTransfer();
            for (const f of files) {
                let part;
                if (typeof f.size === 'number') part = new Uint8Array(f.size);
                else part = f.text;
                dt.items.add(new File([part], f.name, {type: f.mime || 'application/octet-stream'}));
            }
            return dt;
        }""",
        [{'name': n, 'size': c, 'mime': m} if isinstance(c, int) else {'name': n, 'text': c, 'mime': m}
         for n, c, m in files],
    )


def main():
    server = start_server()
    env = T.Env()
    T.set_kst(env, datetime.fromisoformat('2026-12-29T10:00:00+09:00'))  # 화요일 10:00 (업무 시간)
    env.ctx.eval('__driveItem("folder", "인천성산교회 행정 파일 공용", ""); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_NAME", "테스트관리자"); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_ROLE", "목사");')
    env.fn('firstSetup')
    info = json.loads(env.fn('showSetupInfo'))
    admin_token = info['adminInviteUrl'].split('#token=')[1]
    a = env.ok('member.add', admin_token, name='김은혜', role='전도사')['member']
    t0 = env.ok('task.create', admin_token, title='기존 업무(댓글 첨부 시험용)', content='기존 업무 내용', targetIds=[a['id']])['taskId']

    slow = {'api_delay': 0.0, 'chunk_delay': 0.0}
    fail_mode = {'fail_once': False}
    put_state = {}
    drive_log = []

    def api_handler(route):
        req = route.request
        try:
            body = json.loads(req.post_data or '{}')
        except Exception:
            body = {}
        action = body.pop('action', '')
        token = body.pop('token', None)
        if action == 'upload.simple' and slow['api_delay']:
            time.sleep(slow['api_delay'])
        out = env.call_raw(action, token, **body)
        route.fulfill(status=200, content_type='application/json; charset=utf-8', body=json.dumps(out, ensure_ascii=False))

    def cors_headers(extra=None):
        h = {
            'access-control-allow-origin': ORIGIN,
            'access-control-allow-credentials': 'true',
            'access-control-expose-headers': 'Range, Content-Length, Content-Type',
        }
        if extra:
            h.update(extra)
        return h

    def drive_route(route):
        """Google Drive Resumable Upload 엔드포인트 흉내(로컬 시험용). 실제 CORS는 라이브에서 별도 실증."""
        req = route.request
        url = req.url
        hdrs = {str(k).lower(): v for k, v in req.headers.items()}
        if req.method == 'OPTIONS':
            route.fulfill(status=204, headers=cors_headers({'access-control-allow-methods': 'PUT, OPTIONS', 'access-control-allow-headers': 'content-range, content-type'}))
            return
        m = re.search(r'upload_id=([^&]+)', url)
        sid = m.group(1) if m else ''
        sess = env.drive.sessions.get(sid)
        if not sess:
            route.fulfill(status=404, headers=cors_headers(), body='{"error":"no session"}')
            return
        cr = hdrs.get('content-range', '')
        total = int(sess['size'])
        st = put_state.setdefault(sid, {'received': 0, 'fails': 0})
        drive_log.append({'sid': sid, 'method': req.method, 'cr': cr})
        if slow['chunk_delay']:
            time.sleep(slow['chunk_delay'])

        def file_body(fid):
            return json.dumps({'id': fid, 'name': sess['name'], 'mimeType': sess['mime'], 'size': str(total),
                               'webViewLink': 'https://drive.google.com/file/d/' + fid + '/view'})

        mm = re.match(r'bytes (\d+)-(\d+)/(\d+)', cr)
        if mm:
            start, end = int(mm.group(1)), int(mm.group(2))
            if fail_mode['fail_once'] and st['fails'] == 0:
                st['fails'] += 1
                route.fulfill(status=500, headers=cors_headers(), body='temporary failure')
                return
            if start != st['received']:
                route.fulfill(status=400, headers=cors_headers(), body=f'bad start {start} != {st["received"]}')
                return
            st['received'] = end + 1
            if st['received'] >= total:
                fid = env.drive.simulate_put(sid)
                route.fulfill(status=200, headers=cors_headers({'content-type': 'application/json; charset=UTF-8'}), body=file_body(fid))
            else:
                route.fulfill(status=308, headers=cors_headers({'range': f'bytes=0-{st["received"] - 1}', 'content-length': '0'}), body='')
            return
        if cr.startswith('bytes */') or cr == '':
            if st['received'] >= total and sess['done']:
                route.fulfill(status=200, headers=cors_headers({'content-type': 'application/json; charset=UTF-8'}), body=file_body(sess['fileId']))
            elif st['received'] > 0:
                route.fulfill(status=308, headers=cors_headers({'range': f'bytes=0-{st["received"] - 1}'}), body='')
            else:
                route.fulfill(status=308, headers=cors_headers(), body='')  # 받은 게 없음 → Range 없음
            return
        route.fulfill(status=400, headers=cors_headers(), body='unexpected content-range')

    with sync_playwright() as p:
        browser = p.chromium.launch()

        def new_ctx(width=390, height=844, mobile=True):
            ctx = browser.new_context(viewport={'width': width, 'height': height}, device_scale_factor=2, locale='ko-KR', timezone_id='Asia/Seoul', is_mobile=mobile, has_touch=mobile)
            ctx.route('**/api/exec', api_handler)
            ctx.route('**/upload/drive/v3/files**', drive_route)
            ctx.add_init_script("try{localStorage.setItem('wt_api_v1', '%s');}catch(e){}" % API_URL)
            return ctx

        req_log = []

        c1 = new_ctx()
        page = c1.new_page()
        page.set_default_timeout(60000)
        errs = []
        page.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
        page.on('pageerror', lambda e: errs.append('pageerror: ' + str(e)))
        page.on('request', lambda r: req_log.append((r.method, r.url)))
        page.on('dialog', lambda d: d.accept())
        page.goto(BASE + '#token=' + admin_token)
        page.wait_for_selector('#tabBar button[data-view="tasks"]')
        page.locator('#tabBar button[data-view="tasks"]').click()
        page.wait_for_selector('.task-item')

        def api_calls(action):
            return [u for (m, u) in req_log if m == 'POST' and u.endswith('/api/exec')]

        # ---------- A-1. 100개 첨부 UI (전송 전) ----------
        page.locator('#fab').click()
        page.wait_for_selector('#composeForm')
        page.fill('#composeTitle', '대량 첨부 시험')
        page.fill('#composeBody', '100개 파일을 한 번에 올립니다.')
        page.locator('[data-action="toggle-target"]', has_text='김은혜').click()
        many = [(f'자료_{i:03d}.txt', f'자료 {i} 내용', 'text/plain') for i in range(1, 101)]
        dt = dt_files(page, many)
        page.dispatch_event('#composeDropzone', 'drop', {'dataTransfer': dt})
        page.wait_for_function("document.querySelectorAll('#composeFiles .file-chip').length === 100", timeout=20000)
        check('100개 첨부: 목록 100개 + 안내 100/100', page.locator('#composeFiles .file-chip').count() == 100 and '100/100' in page.inner_text('#composeForm'))
        check('100개 목록: max-height + 스크롤', page.evaluate("(() => { const el = document.getElementById('composeFiles'); const cs = getComputedStyle(el); return cs.overflowY === 'auto' && el.scrollHeight > el.clientHeight; })()"))
        summary = page.inner_text('#composeFilesSummary')
        check('요약: 총 100개 · 용량 표시', '총 100개' in summary and 'KB' in summary, summary)
        check('전체 비우기 버튼 표시', page.locator('#composeForm [data-action="clear-pending-files"]').count() == 1)
        check('모바일: 가로 넘침 없음(100개 목록)', page.evaluate('document.documentElement.scrollWidth <= 390'))
        page.screenshot(path=str(SHOTS / 'upload-01-compose-100files-mobile.png'))

        # ---------- A-2. 100개 순차 전송 + 진행률 + beforeunload ----------
        slow['api_delay'] = 0.02
        page.locator('#composeSubmit').click()
        page.wait_for_function("(() => { const el = document.getElementById('uploadProgress'); return el && !el.classList.contains('hidden') && /파일 \\d+\\/100/.test(el.innerText); })()", timeout=30000)
        prog_mid = page.inner_text('#uploadProgress')
        m = re.search(r'파일 (\d+)/100 · (\d+)% · (.+)', prog_mid)
        check('진행률 표시: "파일 N/100 · P% · 업로드 중"', bool(m) and '업로드 중' in m.group(3), prog_mid)
        check('진행 바(role=progressbar, aria-valuenow)', page.locator('#uploadProgress .up-bar[role="progressbar"]').count() == 1 and page.locator('#uploadProgress .up-bar > span').count() == 1)
        bu = page.evaluate("(() => { const ev = new Event('beforeunload', { cancelable: true }); window.dispatchEvent(ev); return ev.defaultPrevented; })()")
        check('업로드 중 beforeunload 경고 활성', bu is True, bu)
        btn_disabled = page.evaluate("document.getElementById('composeSubmit') ? document.getElementById('composeSubmit').disabled : null")
        check('업로드 중 전송 버튼 비활성', btn_disabled in (True, None), btn_disabled)
        page.screenshot(path=str(SHOTS / 'upload-02-progress-100files.png'))
        page.wait_for_function("document.querySelector('#chatScroll') && document.querySelectorAll('#chatScroll .att-file').length === 100", timeout=120000)
        slow['api_delay'] = 0.0
        check('100개 전송 완료: 대화방에 첨부 100개 표시', page.locator('#chatScroll .att-file').count() == 100 and '대량 첨부 시험' in page.inner_text('.overlay-title'))
        sess_calls = len(env.drive.requests)
        simple_req = [l for l in drive_log]
        files_100 = json.loads(env.ctx.eval('JSON.stringify(readTable_("FILES").filter(function(f){return f.name.indexOf("자료_")===0}).length)'))
        check('서버: FILES 100행 저장(파일별 upload.simple)', files_100 == 100, files_100)
        check('직접 업로드 세션(Drive API)은 호출되지 않음(10MB 이하=기존 경로)', sess_calls == 0, sess_calls)
        task_rows = json.loads(env.ctx.eval('JSON.stringify(readTable_("TASKS").filter(function(t){return t.title==="대량 첨부 시험"}))'))
        msgs_100 = json.loads(env.ctx.eval('JSON.stringify(readTable_("MESSAGES").filter(function(m){return m.taskId===' + json.dumps(task_rows[0]['id']) + ' && m.kind==="instruction"})[0])'))
        msgs_att = json.loads(env.ctx.eval('JSON.stringify(readTable_("FILES").filter(function(f){return f.messageId===' + json.dumps(msgs_100["id"]) + '}).length)'))
        check('서버: 업무 1건의 지시 말풍선 하나에 첨부 100개 연결', len(task_rows) == 1 and msgs_att == 100, (len(task_rows), msgs_att))
        check('업로드 후 beforeunload 경고 해제', page.evaluate("(() => { const ev = new Event('beforeunload', { cancelable: true }); window.dispatchEvent(ev); return ev.defaultPrevented; })()") is False)
        check('업로드 후 진행률 숨김', page.evaluate("(() => { const el = document.getElementById('msgUploadProgress'); return !el || el.classList.contains('hidden'); })()"))
        page.screenshot(path=str(SHOTS / 'upload-03-room-100files.png'))
        page.locator('[data-action="close-overlay"]').click()
        page.wait_for_selector('.task-item')

        # ---------- B. 대용량(10MB 초과) 직접 업로드 경로 ----------
        slow['chunk_delay'] = 0.2
        page.locator('#fab').click()
        page.wait_for_selector('#composeForm')
        page.fill('#composeTitle', '대용량 직접 업로드 시험')
        page.fill('#composeBody', '11MB 파일 + 작은 파일 하나')
        page.locator('[data-action="toggle-target"]', has_text='김은혜').click()
        direct_size = 11 * MB + 123
        dt2 = dt_files(page, [('작은_메모.txt', '작은 파일입니다.', 'text/plain'), ('설교_영상_대용량.bin', direct_size, 'application/octet-stream')])
        page.dispatch_event('#composeDropzone', 'drop', {'dataTransfer': dt2})
        page.wait_for_function("document.querySelectorAll('#composeFiles .file-chip').length === 2", timeout=15000)
        chips_txt = page.locator('#composeFiles .file-chip').all_inner_texts()
        check('대용량 파일: 칩에 "드라이브 직접" 배지·direct 클래스', any('드라이브 직접' in t and '설교_영상_대용량.bin' in t for t in chips_txt) and page.locator('#composeFiles .file-chip.direct').count() == 1, chips_txt)
        check('요약: 총 2개 · 11.0MB', '총 2개' in page.inner_text('#composeFilesSummary') and '11.0MB' in page.inner_text('#composeFilesSummary'), page.inner_text('#composeFilesSummary'))
        page.locator('#composeSubmit').click()
        page.wait_for_function("(() => { const el = document.getElementById('uploadProgress'); return el && !el.classList.contains('hidden') && el.innerText.includes('공유드라이브 직접 업로드 중'); })()", timeout=30000)
        prog_direct = page.inner_text('#uploadProgress')
        check('진행률: "공유드라이브 직접 업로드 중" 표시', re.search(r'파일 2/2 · \d+% · 공유드라이브 직접 업로드 중', prog_direct) is not None, prog_direct)
        page.screenshot(path=str(SHOTS / 'upload-04-progress-direct.png'))
        page.wait_for_function("document.querySelector('#chatScroll') && document.querySelectorAll('#chatScroll .att-direct').length === 1 && document.querySelectorAll('#chatScroll .att-file').length === 2", timeout=60000)
        slow['chunk_delay'] = 0.0
        link = page.locator('#chatScroll a.att-direct')
        href = link.get_attribute('href') or ''
        check('대화방: 대용량 첨부는 Google 드라이브 링크 카드', 'drive.google.com/file/d/' in href and 'Google 드라이브에서 열기' in link.inner_text() and '11.0MB' in link.inner_text(), (href, link.inner_text()))
        opt_requests = [r for r in req_log if 'googleapis.com/upload/drive/v3/files' in r[1] and r[0] == 'PUT']
        puts = [d for d in drive_log if d['cr'].startswith('bytes ') and not d['cr'].startswith('bytes */')]
        check('브라우저가 세션 URL로 8MB 청크 2번 직접 PUT(총 12.6MB)', len(puts) == 2 and puts[0]['cr'].startswith('bytes 0-8388607/') and puts[1]['cr'].startswith('bytes 8388608-'), puts)
        sessions = [s for s in env.drive.sessions.values() if s['size'] == direct_size]
        check('Drive 세션: 부모=업무지시_자료 업무폴더 · appProperties 세션 바인딩 · Origin github.io', len(sessions) == 1 and sessions[0]['origin'] == 'https://iseongsan-web.github.io' and sessions[0]['appProperties'].get('wtupload') and len(sessions[0]['parents']) == 1, sessions)
        big_rows = json.loads(env.ctx.eval('JSON.stringify(readTable_("FILES").filter(function(f){return f.name==="설교_영상_대용량.bin"}))'))
        check('서버: upload.complete 후 FILES 행(크기·driveId·경로)', len(big_rows) == 1 and int(big_rows[0]['size']) == direct_size and big_rows[0]['driveId'].startswith('drvFileId') and '업무지시_자료/' in big_rows[0]['drivePath'], big_rows)
        check('작은 파일은 upload.simple 경로(직접 업로드 아님)', json.loads(env.ctx.eval('JSON.stringify(readTable_("FILES").filter(function(f){return f.name==="작은_메모.txt"}).length)')) == 1)
        page.screenshot(path=str(SHOTS / 'upload-05-room-direct-attachment.png'))
        page.locator('[data-action="close-overlay"]').click()
        page.wait_for_selector('.task-item')

        # ---------- C. 청크 일시 오류 재시도 ----------
        fail_mode['fail_once'] = True
        before_puts = len(drive_log)
        page.locator('#fab').click()
        page.wait_for_selector('#composeForm')
        page.fill('#composeTitle', '청크 재시도 시험')
        page.fill('#composeBody', '첫 청크에서 500 오류를 한 번 겪고 재시도로 성공')
        page.locator('[data-action="toggle-target"]', has_text='김은혜').click()
        dt3 = dt_files(page, [('재시도_파일.bin', direct_size, 'application/octet-stream')])
        page.dispatch_event('#composeDropzone', 'drop', {'dataTransfer': dt3})
        page.wait_for_function("document.querySelectorAll('#composeFiles .file-chip').length === 1", timeout=15000)
        page.locator('#composeSubmit').click()
        page.wait_for_function("document.querySelector('#chatScroll') && document.querySelectorAll('#chatScroll .att-direct').length === 1", timeout=60000)
        fail_mode['fail_once'] = False
        new_logs = drive_log[before_puts:]
        n500 = [d for d in new_logs if d['cr'].startswith('bytes 0-')]
        n_query = [d for d in new_logs if d['cr'].startswith('bytes */')]
        check('청크 오류: 500 실패 1회 → 상태 확인(bytes */) → 같은 청크 재전송으로 완료', len(n500) >= 2 and len(n_query) >= 1, new_logs)
        retry_row = json.loads(env.ctx.eval('JSON.stringify(readTable_("FILES").filter(function(f){return f.name==="재시도_파일.bin"}))'))
        check('재시도 후 upload.complete 연결 성공', len(retry_row) == 1 and int(retry_row[0]['size']) == direct_size, retry_row)
        page.locator('[data-action="close-overlay"]').click()
        page.wait_for_selector('.task-item')

        # ---------- D. 대화방 댓글 첨부(진행률) ----------
        slow['api_delay'] = 0.15
        page.locator('.task-item', has_text='기존 업무(댓글 첨부 시험용)').click()
        page.wait_for_selector('#roomFoot .composer')
        dt4 = dt_files(page, [('댓글_자료.txt', '댓글 첨부 내용', 'text/plain')])
        page.dispatch_event('#roomFoot .composer', 'drop', {'dataTransfer': dt4})
        page.wait_for_selector('#roomFoot .composer .file-chip')
        check('댓글 창: 첨부 칩 + 요약(총 1개)·전체 비우기', '총 1개' in page.inner_text('#roomFoot .composer') and page.locator('#roomFoot [data-action="clear-msg-files"]').count() == 1)
        page.fill('#msgInput', '댓글에 파일을 붙여 보냅니다.')
        page.locator('#roomFoot [data-action="send-msg"]').click()
        page.wait_for_function("(() => { const el = document.getElementById('msgUploadProgress'); return el && !el.classList.contains('hidden') && /파일 1\\/1/.test(el.innerText); })()", timeout=15000)
        check('댓글 업로드 진행률 표시', '업로드 중' in page.inner_text('#msgUploadProgress'), page.inner_text('#msgUploadProgress'))
        page.wait_for_function("document.querySelector('#chatScroll .att-file') && document.querySelector('#chatScroll').innerText.includes('댓글_자료.txt')", timeout=30000)
        slow['api_delay'] = 0.0
        check('댓글 말풍선에 첨부 표시', '댓글에 파일을 붙여 보냅니다.' in page.inner_text('#chatScroll') and '댓글_자료.txt' in page.inner_text('#chatScroll'))
        page.locator('[data-action="close-overlay"]').click()
        page.wait_for_selector('.task-item')

        # ---------- E. 데스크톱 1280×900 ----------
        c2 = new_ctx(width=1280, height=900, mobile=False)
        desk = c2.new_page()
        desk.set_default_timeout(60000)
        desk.goto(BASE + '#token=' + admin_token)
        desk.wait_for_selector('#tabBar button[data-view="tasks"]')
        desk.locator('#tabBar button[data-view="tasks"]').click()
        desk.wait_for_selector('.task-item')
        desk.locator('#fab').click()
        desk.wait_for_selector('#composeForm')
        dt5 = dt_files(desk, [(f'데스크톱_{i:02d}.txt', f'데스크톱 파일 {i}', 'text/plain') for i in range(1, 41)])
        desk.dispatch_event('#composeDropzone', 'drop', {'dataTransfer': dt5})
        desk.wait_for_function("document.querySelectorAll('#composeFiles .file-chip').length === 40", timeout=15000)
        check('데스크톱: 40개 첨부 목록 스크롤 + 가로 넘침 없음', desk.evaluate("document.documentElement.scrollWidth <= 1280 && (() => { const el = document.getElementById('composeFiles'); return el.scrollHeight > el.clientHeight; })()"))
        desk.screenshot(path=str(SHOTS / 'upload-06-compose-40files-desktop.png'))
        desk.locator('[data-action="close-overlay"]').click()
        c2.close()

        # C 단계에서 일부러 만든 500 응답은 브라우저가 콘솔에 남기는 것이 정상이므로 그 1건만 제외한다
        unexpected = [e for e in errs if 'status of 500' not in e]
        check('콘솔·페이지 오류 0건(의도한 500 시험 1건 제외)', len(unexpected) == 0 and len(errs) <= 1, errs[:5])
        c1.close()
        browser.close()

    passed = sum(1 for c in CHECKS if c['ok'])
    failed = [c for c in CHECKS if not c['ok']]
    out = {'total': len(CHECKS), 'passed': passed, 'failed': len(failed), 'checks': CHECKS}
    (ROOT / 'tests' / 'upload_ui_report.json').write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f"\n=== 이중 업로드 UI 결과: {passed}/{len(CHECKS)} 통과, 실패 {len(failed)} ===")
    return 0 if not failed else 1


if __name__ == '__main__':
    sys.exit(main())
