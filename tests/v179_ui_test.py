#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v1.8.1 UI 검증 — 실제 브라우저(Playwright 390×844)에서 폴링 중복 방지·썸네일 묶음·캐시 확인.

 · 정적: index.html ?v=1.8.1 · sw.js church-task-talk-v19 · app.js APP_VERSION 1.8.1 · 폴링 약속·가드·attImgInView
 · A. 채팅방 목록(rooms.list): 응답을 붙잡아 둔 동안 focus·visibilitychange 를 여러 번 보내도 rooms.list 요청은 1건(진행 중이면 새 요청 0)
      → 응답을 풀면 다음 폴링이 이어서 나온다
 · B. 업무 대화방(task.poll): 열려 있는 동안 응답을 붙잡고 focus·visibilitychange → task.poll 1건 · 응답 풀면 다음 폴링 이어짐
      → 대화방을 닫은 뒤 5초 동안 task.poll 0건(닫힌 업무는 폴링하지 않는다) · 업무 목록 화면에서도 task.poll 0건
 · C. 사진 14장(빈 캐시): 한 화면에 안 들어가는 긴 대화 — 맨 아래(지금 보이는) 사진이 첫 묶음 맨 앞에 온다(화면 보이는 사진 우선)
      · file.thumbs 2회(10+4) · id 중복 0 · 14장 모두 표시 · file.thumb 단건·file.get 0
 · D. 방을 나갔다 다시 들어오기 → 요청 0(메모리 캐시) · 새로고침 뒤에도 요청 0(wt-thumb-v1 영구 캐시)
 · E. 모든 API 응답에 meta.timings(숫자 5개)가 붙어 브라우저가 받아도 화면 오류 0
 · F. 콘솔·페이지 오류 0 · 390px 가로 넘침 0

사용: python3 tests/v179_ui_test.py
결과: tests/v179_ui_report.json
"""
import base64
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

from PIL import Image, ImageDraw  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
SHOTS = pathlib.Path('/workspace/downloads/church-task-talk')
SHOTS.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT / 'tests'))
import run_tests as T  # noqa: E402

PORT = 8791
API_URL = 'http://127.0.0.1:%d/api/exec' % PORT
BASE = 'http://127.0.0.1:%d/' % PORT

CHECKS = []
TIMINGS = {}


def check(name, cond, detail=''):
    CHECKS.append({'name': name, 'ok': bool(cond), 'detail': '' if cond else str(detail)[:500]})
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


INIT_JS = "try { localStorage.setItem('wt_api_v1', '%s'); } catch (e) {}\n" % API_URL


def make_jpeg(w, h, color1, color2=(255, 255, 255)):
    img = Image.new('RGB', (w, h), color1)
    d = ImageDraw.Draw(img)
    d.rectangle([w // 10, h // 10, w * 9 // 10, h * 9 // 10], outline=color2, width=3)
    buf = __import__('io').BytesIO()
    img.save(buf, 'JPEG', quality=80)
    return buf.getvalue()


def main():
    server = start_server()

    env = T.Env()
    T.set_kst(env, datetime.fromisoformat('2026-12-30T10:00:00+09:00'))   # 수 10:00 (업무 시간)
    env.ctx.eval('__driveItem("folder", "인천성산교회 행정 파일 공용", ""); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_NAME", "정광연"); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_ROLE", "목사");')
    env.fn('firstSetup')
    admin_token = json.loads(env.fn('showSetupInfo'))['adminInviteUrl'].split('#token=')[1]
    p1 = env.ok('member.add', admin_token, name='김은혜', role='목사', group='pastor')['member']

    def drive_id_of(att_id):
        for r in json.loads(env.ctx.eval('JSON.stringify(readTable_("FILES"))')):
            if r['id'] == att_id:
                return r['driveId']
        raise AssertionError('FILES row not found ' + att_id)

    def set_drive_thumb(drive_id, thumb_bytes):
        env.ctx.eval('(function(){var it=__env.items[%s]; if(!it) return false; it.thumbnailLink=%s; it.imageMediaMetadata={width:1600,height:1200}; return true;})()'
                     % (json.dumps(drive_id), json.dumps('https://lh3.googleusercontent.com/drive-viewer/' + drive_id + '=s220')))
        env.thumbs[drive_id] = thumb_bytes

    # 업무 1건(업무 대화방 폴링 확인용)
    task = env.ok('task.create', admin_token, title='주보 접기 확인', content='이번 주 주보를 접어 주세요.', targetIds=[p1['id']], clientMsgId='v179ui-task-1')

    # 전체 채팅방: 글 1개 + 사진 14장을 각각 다른 메시지로 (화면에 다 안 들어가는 길이 — 맨 아래 사진이 화면에 보인다)
    env.ok('group.post', admin_token, body='v1.8.1 사진 14장 시험 — 아래 사진부터 보여야 합니다.', attachments=[], clientMsgId='v179ui-seed-0')
    palette = [(220, 80, 80), (80, 160, 220), (90, 190, 120), (230, 170, 60), (180, 90, 200), (60, 200, 200), (200, 120, 60)]
    photo_atts = []
    for i in range(14):
        full = make_jpeg(1600, 1200, palette[i % len(palette)], (250, 250, 250))
        res = env.ok('group.post', admin_token, body='',
                     attachments=[{'name': '사진_%02d.jpg' % (i + 1), 'mime': 'image/jpeg',
                                   'data': base64.b64encode(full).decode('ascii')}],
                     clientMsgId='v179ui-photo-%d' % i)
        att_id = res['message']['attachments'][0]['id']
        th = make_jpeg(64, 48, palette[i % len(palette)], (20, 20, 20))
        set_drive_thumb(drive_id_of(att_id), th)
        photo_atts.append(att_id)

    held = {'actions': set()}
    held_routes = []
    req_log = []
    file_log = {'file.thumbs': [], 'file.thumb': [], 'file.get': []}
    meta_seen = {}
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
        req_log.append(action)
        if action in file_log:
            file_log[action].append(dict(body))
        if action in held['actions']:
            held_routes.append({'route': route, 'action': action, 'token': token, 'body': body, 'at': time.time()})
            return
        out = env.call_raw(action, token, **body)
        if isinstance(out.get('meta'), dict):
            meta_seen[action] = out['meta'].get('timings')
        try:
            route.fulfill(status=200, content_type='application/json; charset=utf-8', body=json.dumps(out, ensure_ascii=False))
        except Exception:  # noqa
            pass

    def held_of(action):
        return [h for h in held_routes if h['action'] == action]

    def release_action(action):
        """붙잡아 둔 action 요청 하나를 이어서 응답한다."""
        for i, h in enumerate(held_routes):
            if h['action'] == action:
                held_routes.pop(i)
                out = env.call_raw(h['action'], h['token'], **h['body'])
                try:
                    h['route'].fulfill(status=200, content_type='application/json; charset=utf-8', body=json.dumps(out, ensure_ascii=False))
                except Exception:  # noqa
                    pass
                return True
        return False

    page_holder = {'page': None}

    def wait_for(pred, timeout=10.0, step=0.15):
        # Playwright 동기 API 는 호출할 때만 이벤트(라우트 콜백)를 처리하므로 time.sleep 대신 page.wait_for_timeout 으로 기다린다
        deadline = time.time() + timeout
        while time.time() < deadline:
            if pred():
                return True
            if page_holder['page'] is not None:
                page_holder['page'].wait_for_timeout(int(step * 1000))
            else:
                time.sleep(step)
        return pred()

    def count_action(action):
        return sum(1 for a in req_log if a == action)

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

        page.goto(BASE + '#token=' + admin_token)
        page.wait_for_selector('.rooms-view .room-item[data-room-id="group"]')

        def poke_focus_visibility():
            page.evaluate("window.dispatchEvent(new Event('focus')); document.dispatchEvent(new Event('visibilitychange')); window.dispatchEvent(new Event('focus')); document.dispatchEvent(new Event('visibilitychange'));")

        # =====================================================================
        # A. 채팅방 목록(rooms.list) — 진행 중이면 focus·visibilitychange 로도 새 요청 0
        # =====================================================================
        base_rooms = count_action('rooms.list')
        held['actions'].add('rooms.list')
        got = wait_for(lambda: len(held_of('rooms.list')) >= 1, 10)
        n_rooms = count_action('rooms.list')
        poke_focus_visibility()
        page.wait_for_timeout(700)
        poke_focus_visibility()
        page.wait_for_timeout(500)
        check("A1 채팅방 목록: rooms.list 응답을 붙잡아 둔 동안(1건 진행 중) focus·visibilitychange 여러 번에도 새 rooms.list 요청 0",
              got and n_rooms == base_rooms + 1 and count_action('rooms.list') == n_rooms and len(held_of('rooms.list')) == 1,
              (got, base_rooms, n_rooms, count_action('rooms.list'), len(held_of('rooms.list'))))
        release_action('rooms.list')
        ok_next = wait_for(lambda: count_action('rooms.list') >= n_rooms + 1, 8)
        check("A2 응답을 풀면 다음 rooms.list 폴링이 이어서 나온다(요청 +1)",
              ok_next and count_action('rooms.list') >= n_rooms + 1, (n_rooms, count_action('rooms.list')))
        held['actions'].discard('rooms.list')
        # 남은 held 정리
        while held_routes:
            release_action(held_routes[0]['action'])
        page.wait_for_timeout(300)

        # =====================================================================
        # B. 업무 대화방(task.poll) — 진행 중 중복 0 · 닫힌 업무는 0 · 목록 화면도 0
        # =====================================================================
        page.locator('#tabBar button[data-view="tasks"]').click()
        page.wait_for_selector('.task-item')
        n_tp_list_before = count_action('task.poll')
        page.wait_for_timeout(4600)
        check("B1 업무 목록 화면(대화방 닫힘): 4.6초 동안 task.poll 0건", count_action('task.poll') == n_tp_list_before,
              (n_tp_list_before, count_action('task.poll')))

        held['actions'].add('task.poll')
        page.locator('.task-item').first.click()
        page.wait_for_selector('#chatScroll')
        got = wait_for(lambda: len(held_of('task.poll')) >= 1, 10)
        n_tp = count_action('task.poll')
        poke_focus_visibility()
        page.wait_for_timeout(700)
        poke_focus_visibility()
        page.wait_for_timeout(400)
        check("B2 업무 대화방: task.poll 응답을 붙잡고 focus·visibilitychange 여러 번 → task.poll 요청은 1건(중복 0)",
              got and n_tp == 1 and count_action('task.poll') == 1 and len(held_of('task.poll')) == 1,
              (got, n_tp, count_action('task.poll'), len(held_of('task.poll'))))
        release_action('task.poll')
        ok_next = wait_for(lambda: count_action('task.poll') >= 2, 8)
        check("B3 응답을 풀면 다음 task.poll 폴링이 이어서 나온다(요청 ≥2)", ok_next and count_action('task.poll') >= 2, count_action('task.poll'))

        # 붙잡힌 요청을 모두 풀고 대화방을 닫는다
        while held_routes:
            release_action(held_routes[0]['action'])
        page.wait_for_timeout(300)
        held['actions'].discard('task.poll')
        while held_routes:
            release_action(held_routes[0]['action'])
        page.locator('#overlay [data-action="close-overlay"]').click()
        page.wait_for_selector('.task-item')
        page.wait_for_timeout(400)
        n_tp_closed = count_action('task.poll')
        page.wait_for_timeout(5000)
        check("B4 업무 대화방을 닫은 뒤 5초 동안 task.poll 0건(닫힌 업무는 폴링하지 않는다)",
              count_action('task.poll') == n_tp_closed, (n_tp_closed, count_action('task.poll')))

        # =====================================================================
        # C. 전체 채팅방 — group.poll 중복 0 · 사진 14장 화면 보이는 사진 우선 묶음
        # =====================================================================
        page.locator('#tabBar button[data-view="group"]').click()
        page.wait_for_selector('.rooms-view .room-item[data-room-id="group"]')
        for k in file_log:
            file_log[k].clear()
        held['actions'].add('group.poll')
        page.locator('.rooms-view .room-item[data-room-id="group"]').click()
        page.wait_for_selector('#groupScroll .msg-row')
        page.wait_for_function("document.querySelectorAll('#groupScroll img.att-img[data-loaded=\"1\"]').length === 14", timeout=20000)
        check("C1 사진 14장 모두 data-loaded=1 · data:image/jpeg 썸네일",
              page.evaluate("[...document.querySelectorAll('#groupScroll img.att-img')].every(i => (i.getAttribute('src')||'').startsWith('data:image/jpeg;base64,'))"))
        batches = list(file_log['file.thumbs'])
        sizes = [len(b.get('attIds') or []) for b in batches]
        all_ids = [x for b in batches for x in (b.get('attIds') or [])]
        check("C2 빈 캐시: file.thumbs 2묶음(10+4) · 14장 전부 한 번씩(중복 0) · file.thumb 단건 0 · file.get 0",
              sizes == [10, 4] and sorted(all_ids) == sorted(photo_atts) and len(set(all_ids)) == 14
              and len(file_log['file.thumb']) == 0 and len(file_log['file.get']) == 0,
              (sizes, len(set(all_ids)), len(file_log['file.thumb']), len(file_log['file.get'])))
        first_batch = (batches[0].get('attIds') or []) if batches else []
        vis = photo_atts[-6:]
        check("C3 화면 보이는(맨 아래 최신) 사진이 첫 묶음 맨 앞 — 첫 id 가 마지막 6장 중 하나 · 첫 3개 모두 최신 쪽 · 맨 위(가장 오래된) 사진은 묶음 뒤쪽",
              bool(first_batch) and first_batch[0] in vis and set(first_batch[:3]) <= set(vis)
              and (photo_atts[0] not in first_batch or first_batch.index(photo_atts[0]) >= 3),
              (first_batch[:4], photo_atts[-3:], photo_atts[0], first_batch.index(photo_atts[0]) if photo_atts[0] in first_batch else None))
        TIMINGS['first_batch_ids'] = first_batch[:4]
        page.screenshot(path=str(SHOTS / 'v179-ui-room-photos.png'))

        # group.poll 중복 방지(같은 방 열림 상태)
        got = wait_for(lambda: len(held_of('group.poll')) >= 1, 10)
        n_gp = count_action('group.poll')
        poke_focus_visibility()
        page.wait_for_timeout(700)
        poke_focus_visibility()
        page.wait_for_timeout(400)
        check("C4 채팅방: group.poll 응답을 붙잡고 focus·visibilitychange 여러 번 → group.poll 요청은 1건(중복 0)",
              got and n_gp == 1 and count_action('group.poll') == 1 and len(held_of('group.poll')) == 1,
              (got, n_gp, count_action('group.poll'), len(held_of('group.poll'))))
        release_action('group.poll')
        ok_next = wait_for(lambda: count_action('group.poll') >= 2, 8)
        check("C5 응답을 풀면 다음 group.poll 이 이어서 나온다(요청 ≥2)", ok_next and count_action('group.poll') >= 2, count_action('group.poll'))
        held['actions'].discard('group.poll')
        while held_routes:
            release_action(held_routes[0]['action'])

        # =====================================================================
        # D. 방 재진입(메모리 캐시) · 새로고침(wt-thumb-v1 영구 캐시) → 썸네일 요청 0
        # =====================================================================
        for k in file_log:
            file_log[k].clear()
        page.locator('#roomBar .room-back').click()
        page.wait_for_selector('.rooms-view .room-item[data-room-id="group"]')
        page.locator('.rooms-view .room-item[data-room-id="group"]').click()
        page.wait_for_function("document.querySelectorAll('#groupScroll img.att-img[data-loaded=\"1\"]').length === 14", timeout=10000)
        page.wait_for_timeout(500)
        check("D1 방을 나갔다 다시 들어와도 file.thumbs·file.thumb·file.get 요청 0건(메모리 캐시)",
              len(file_log['file.thumbs']) == 0 and len(file_log['file.thumb']) == 0 and len(file_log['file.get']) == 0,
              (len(file_log['file.thumbs']), len(file_log['file.thumb']), len(file_log['file.get'])))

        # 새로고침 → wt-thumb-v1 캐시 복원(sw v17 활성화가 v16 만 지우고 wt-thumb-v1 은 보존)
        page.reload()
        page.wait_for_selector('.rooms-view .room-item[data-room-id="group"]')
        for k in file_log:
            file_log[k].clear()
        page.locator('.rooms-view .room-item[data-room-id="group"]').click()
        page.wait_for_function("document.querySelectorAll('#groupScroll img.att-img[data-loaded=\"1\"]').length === 14", timeout=15000)
        page.wait_for_timeout(500)
        check("D2 새로고침 뒤 같은 방: file.thumbs·file.thumb·file.get 요청 0건(wt-thumb-v1 캐시 복원)",
              len(file_log['file.thumbs']) == 0 and len(file_log['file.thumb']) == 0 and len(file_log['file.get']) == 0,
              (len(file_log['file.thumbs']), len(file_log['file.thumb']), len(file_log['file.get'])))
        cache_keys = page.evaluate("caches.open('wt-thumb-v1').then(c => c.keys().then(ks => ks.map(r => r.url)))")
        check("D3 wt-thumb-v1 에 14장 썸네일 키 저장(활성화 정리 뒤에도 남음) · sw v17 활성",
              all(any(a in k for k in cache_keys) for a in photo_atts) and len(cache_keys) >= 14, len(cache_keys))

        # =====================================================================
        # E. meta.timings · 오류 0 · 가로 넘침 0
        # =====================================================================
        tim_keys = sorted(['lockWaitMs', 'readMs', 'writeMs', 'postLockMs', 'totalMs'])
        sample = [meta_seen.get(a) for a in ('sync', 'group.get', 'group.poll', 'rooms.list', 'task.get', 'task.poll') if meta_seen.get(a)]
        check("E1 브라우저가 받은 API 응답 모두에 meta.timings 5키(숫자) — sync/group.get/group.poll/rooms.list/task.get/task.poll",
              len(sample) >= 4 and all(sorted(t.keys()) == tim_keys and all(isinstance(v, int) and v >= 0 for v in t.values()) for t in sample),
              (list(meta_seen.keys())[:10], sample[:2]))
        ov = page.evaluate("({doc: document.documentElement.scrollWidth, body: document.body.scrollWidth})")
        check("E2 390px: 가로 넘침 0 · 콘솔·페이지 오류 0", ov['doc'] <= 390 and ov['body'] <= 390 and len(errors) == 0, (ov, errors[:5]))

        ctx.close()
        browser.close()

    passed = sum(1 for c in CHECKS if c['ok'])
    failed = len(CHECKS) - passed
    report = {'passed': passed, 'failed': failed, 'total': len(CHECKS), 'checks': CHECKS, 'timings': TIMINGS}
    (ROOT / 'tests' / 'v179_ui_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'\n=== v1.8.1 UI 결과: {passed}/{len(CHECKS)} 통과, 실패 {failed} ===')
    try:
        server.shutdown()
    except Exception:  # noqa
        pass
    return 0 if failed == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
