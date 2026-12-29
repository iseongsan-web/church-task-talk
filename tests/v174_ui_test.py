#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v1.7.4 UI 검증 — ⚡ 초고속 업무로 배정(낙관 UI) + 사진 썸네일 0ms 영구 캐시(wt-thumb-v1) + 묶음 로딩(file.thumbs)

[빈 캐시 묶음 로딩 · 영구 캐시 0ms]
 · 4장의 안 받은 사진 → file.thumbs 1회(attIds 4장·sz 512)로 전부 로드(file.thumb 단건 0 · file.get 0)
 · 받은 썸네일이 Cache Storage wt-thumb-v1 에 <attId>_512 키로 저장(바이너리 blob + X-WT-Size 헤더)
 · 새로고침(같은 브라우저 컨텍스트) → 다시 방 열기: file.thumb/file.thumbs/file.get 요청 0건 · 첫 렌더부터 사진 표시
 · 방을 나갔다 다시 들어와도(세션 메모리) 요청 0건 · 첫 관찰 순간 이미 data-loaded=1
 · 스크린샷: downloads/church-task-talk/v174-cached-photos.png

[내가 올린 사진 즉시 캐시]
 · 사진 전송 → 업로드 직후 <내 첨부id>_512 가 wt-thumb-v1 에 자동 저장 · 내 사진 썸네일 재요청 0
 · 새로고침 뒤에도 내가 올린 사진 0요청 표시

[낙관 업무로 배정 — 서버 2,500ms 인위 지연]
 · 배정하기 탭 → 시트 즉시 닫힘 · 원본 말풍선 「📌 업무 배정됨 · …」 낙관 배지 · 「배정 저장 중…」 토스트 < 150ms(2.5초 지연 중!)
 · 업무 탭에 낙관 항목(tmp-assign-…)이 바로 보임 · 대화방으로 돌아와도 낙관 배지 유지
 · 스크린샷: downloads/church-task-talk/v174-instant-assign.png (2.5초 요청 진행 중 시점)
 · 서버 응답 뒤: 낙관 배지 → 진짜 배지(task id·대상자 미확인) · 시스템 메시지 · 스크롤 위치 유지 · 토스트 「배정 완료」 · 업무 목록 서버 항목 교체
 · 더블탭(버튼 연속 2회 클릭) → task.assign 요청 1건 · 업무 1건 · 배지 1개
 · 서버 실패 → 낙관 배지·업무 항목 깨끗이 롤백 · 「다시 시도」 1탭 버튼 토스트 → 같은 입력값·같은 clientMsgId 로 재요청 → 성공

사용: python3 tests/v174_ui_test.py
결과: tests/v174_ui_report.json
"""
import base64
import io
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
TMP = pathlib.Path('/tmp/v174_photos')
TMP.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT / 'tests'))
import run_tests as T  # noqa: E402

PORT = 8778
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


INIT_JS = r"""
try { localStorage.setItem('wt_api_v1', '__API_URL__'); } catch (e) {}
window.__assignDelayMs = 0;
(function () {
  var origFetch = window.fetch;
  window.fetch = function (url, opts) {
    try {
      var body = opts && opts.body;
      if (typeof body === 'string' && body.indexOf('"task.assign"') >= 0 && window.__assignDelayMs > 0) {
        var d = window.__assignDelayMs;
        return new Promise(function (res) { setTimeout(res, d); }).then(function () { return origFetch(url, opts); });
      }
    } catch (e) {}
    return origFetch(url, opts);
  };
})();
window.__watchAssign = function (selector) {
  window.__t0 = performance.now();
  window.__assignMs = 0;
  if (window.__mo) { try { window.__mo.disconnect(); } catch (e) {} }
  window.__mo = new MutationObserver(function () {
    if (window.__assignMs) return;
    var sheetHidden = document.getElementById('sheetWrap').classList.contains('hidden');
    var badge = document.querySelector(selector);
    if (sheetHidden && badge) {
      window.__assignMs = Math.round((performance.now() - window.__t0) * 10) / 10;
      try { window.__mo.disconnect(); } catch (e) {}
    }
  });
  window.__mo.observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ['class', 'src'] });
};
window.__watchRoomPhotos = function () {
  window.__photoT0 = performance.now();
  window.__photoMs = 0;
  window.__photoFirstLoaded = false;
  if (window.__pmo) { try { window.__pmo.disconnect(); } catch (e) {} }
  window.__pmo = new MutationObserver(function () {
    if (window.__photoMs) return;
    var cells = document.querySelectorAll('#groupScroll .photo-cell, #chatScroll .photo-cell');
    if (!cells.length) return;
    var loaded = 0;
    cells.forEach(function (c) { var i = c.querySelector('img.att-img'); if (i && i.getAttribute('data-loaded') === '1' && (i.getAttribute('src') || '').length > 20) loaded++; });
    if (loaded === cells.length) {
      window.__photoFirstLoaded = cells.length > 0 && document.querySelectorAll('#groupScroll .photo-cell.loading, #chatScroll .photo-cell.loading').length === 0;
      window.__photoMs = Math.round((performance.now() - window.__photoT0) * 10) / 10;
      try { window.__pmo.disconnect(); } catch (e) {}
    }
  });
  window.__pmo.observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ['class', 'src', 'data-loaded'] });
};
window.__cacheThumbKeys = function () {
  return caches.open('wt-thumb-v1').then(function (c) { return c.keys().then(function (ks) { return ks.map(function (r) { return r.url; }); }); });
};
window.__cacheThumbInfo = function (key) {
  return caches.open('wt-thumb-v1').then(function (c) {
    return c.match(location.origin + location.pathname + '__wt_thumb__/' + encodeURIComponent(key)).then(function (res) {
      if (!res) return null;
      return res.blob().then(function (b) { return { size: b.size, type: b.type, hdrSize: res.headers.get('X-WT-Size'), w: res.headers.get('X-WT-Width'), h: res.headers.get('X-WT-Height'), b64: '' }; });
    });
  });
};
window.__cacheThumbB64 = function (key) {
  return caches.open('wt-thumb-v1').then(function (c) {
    return c.match(location.origin + location.pathname + '__wt_thumb__/' + encodeURIComponent(key)).then(function (res) {
      if (!res) return '';
      return res.blob().then(function (b) {
        return new Promise(function (resolve) { var fr = new FileReader(); fr.onload = function () { resolve(String(fr.result)); }; fr.onerror = function () { resolve(''); }; fr.readAsDataURL(b); });
      });
    });
  });
};
""".replace('__API_URL__', API_URL)


def make_jpeg(w, h, color1, color2=(255, 255, 255), quality=85):
    img = Image.new('RGB', (w, h), color1)
    d = ImageDraw.Draw(img)
    d.rectangle([w // 10, h // 10, w * 9 // 10, h * 9 // 10], outline=color2, width=max(4, w // 70))
    d.ellipse([w // 3, h // 3, w * 2 // 3, h * 2 // 3], fill=color2)
    buf = io.BytesIO()
    img.save(buf, 'JPEG', quality=quality)
    return buf.getvalue()


def data_url_of(jpeg_bytes):
    return 'data:image/jpeg;base64,' + base64.b64encode(jpeg_bytes).decode('ascii')


def main():
    server = start_server()

    # ---------- 환경 · 시드 ----------
    env = T.Env()
    T.set_kst(env, datetime.fromisoformat('2026-12-29T10:00:00+09:00'))   # 화요일 10:00 (업무 시간)
    env.ctx.eval('__driveItem("folder", "인천성산교회 행정 파일 공용", ""); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_NAME", "정광연"); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_ROLE", "목사");')
    env.fn('firstSetup')
    admin_token = json.loads(env.fn('showSetupInfo'))['adminInviteUrl'].split('#token=')[1]
    admin_id = env.ok('sync', admin_token)['me']['id']
    m1 = env.ok('member.add', admin_token, name='김은혜', role='전도사', group='pastor')['member']
    m2 = env.ok('member.add', admin_token, name='박준호', role='목사', group='pastor')['member']
    m3 = env.ok('member.add', admin_token, name='이서연', role='간사', group='office')['member']

    def files_rows():
        return json.loads(env.ctx.eval('JSON.stringify(readTable_("FILES"))'))

    def row_by_att(att_id):
        for r in files_rows():
            if r['id'] == att_id:
                return r
        raise AssertionError('FILES row not found: ' + att_id)

    def set_thumb(drive_id, thumb_bytes, w=1600, h=1200):
        env.ctx.eval('(function(){var it=__env.items[%s]; if(!it) return false; it.thumbnailLink=%s; it.imageMediaMetadata={width:%d,height:%d}; return true;})()'
                     % (json.dumps(drive_id), json.dumps('https://lh3.googleusercontent.com/drive-viewer/' + drive_id + '=s220'), w, h))
        env.thumbs[drive_id] = thumb_bytes

    # 메시지 A — 글 메시지(낙관 배정 대상)
    msg_a_res = env.ok('group.post', m1['token'], body='이번 주일 주보에 들어갈 중고등부 광고 문구를 다듬어 주세요.', attachments=[], clientMsgId='v174-msgA')
    msg_a = msg_a_res['messageId']
    # 메시지 B — 사진 4장(빈 캐시 묶음 로딩용)
    msg_b = env.ok('group.post', m2['token'], body='지난 주 행사 사진 네 장 올립니다.', attachments=[], clientMsgId='v174-msgB')['messageId']
    palette = [(220, 80, 80), (80, 160, 220), (90, 190, 120), (230, 170, 60)]
    photo_atts, photo_thumbs = [], []
    for i in range(4):
        full = make_jpeg(1600, 1200, palette[i], (250, 250, 250))
        att = env.ok('upload.simple', m2['token'], taskId='group', messageId=msg_b,
                     file={'name': '행사_사진_%d.jpg' % (i + 1), 'mime': 'image/jpeg', 'data': base64.b64encode(full).decode('ascii')})['attachment']
        th = make_jpeg(512, 384, palette[i], (20, 20, 20))
        set_thumb(row_by_att(att['id'])['driveId'], th)
        photo_atts.append(att['id']); photo_thumbs.append(data_url_of(th))
    # 메시지 C — 글 메시지(더블탭 가드 대상)
    msg_c = env.ok('group.post', m3['token'], body='다음 주 수요예배 차량 운행 명단을 정리해 주세요.', attachments=[], clientMsgId='v174-msgC')['messageId']
    # 메시지 E — 글 메시지(실패 롤백·재시도 대상)
    msg_e = env.ok('group.post', m1['token'], body='성탄 감사예배 현수막 설치 위치를 확인해 주세요.', attachments=[], clientMsgId='v174-msgE')['messageId']

    # ---------- API 목 ----------
    held = []
    fail_once = {}
    req_log = []
    payload_log = {'file.thumb': [], 'file.thumbs': [], 'file.get': [], 'task.assign': [], 'upload.simple': []}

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
        if action == 'task.assign':
            payload_log['task.assign'].append({'title': body.get('title'), 'content': body.get('content'),
                                               'targetIds': body.get('targetIds'), 'dueDate': body.get('dueDate'),
                                               'category': body.get('category'), 'clientMsgId': body.get('clientMsgId'),
                                               'messageId': body.get('messageId'), 'roomId': body.get('roomId'),
                                               'at': time.time()})
        elif action == 'file.thumbs':
            payload_log['file.thumbs'].append({'attIds': body.get('attIds'), 'sz': body.get('sz')})
        elif action == 'file.thumb':
            payload_log['file.thumb'].append({'fileId': body.get('fileId'), 'sz': body.get('sz')})
        elif action == 'file.get':
            payload_log['file.get'].append(body.get('fileId'))
        elif action == 'upload.simple':
            f = body.get('file') or {}
            payload_log['upload.simple'].append({'name': f.get('name'), 'mime': f.get('mime')})
        if action in held_actions['set']:
            held.append({'route': route, 'action': action, 'token': token, 'body': body})
            return
        if fail_once.get(action, 0) > 0:
            fail_once[action] -= 1
            route.fulfill(status=200, content_type='application/json; charset=utf-8',
                          body=json.dumps({'ok': False, 'code': 'ERROR', 'error': '서버 오류(시험)'}, ensure_ascii=False))
            return
        out = env.call_raw(action, token, **body)
        route.fulfill(status=200, content_type='application/json; charset=utf-8', body=json.dumps(out, ensure_ascii=False))

    held_actions = {'set': set()}

    def release_one():
        h = held.pop(0)
        out = env.call_raw(h['action'], h['token'], **h['body'])
        h['route'].fulfill(status=200, content_type='application/json; charset=utf-8', body=json.dumps(out, ensure_ascii=False))
        return out

    def clear_file_logs():
        for k in ('file.thumb', 'file.thumbs', 'file.get'):
            payload_log[k].clear()

    def server_tasks_with_title(title):
        return json.loads(env.ctx.eval('JSON.stringify(readTable_("TASKS").filter(function(t){return t.title===' + json.dumps(title) + ';}))'))

    errors = []

    def watch(page, tag):
        page.on('pageerror', lambda e: errors.append(f'{tag} pageerror: {e}'))

        def on_console(m):
            if m.type != 'error':
                return
            t = m.text or ''
            if 'Failed to load resource' in t or 'net::ERR' in t:
                return
            errors.append(f'{tag} console.error: {t}')
        page.on('console', on_console)

    def overflow(page):
        return page.evaluate("({doc: document.documentElement.scrollWidth, body: document.body.scrollWidth, win: window.innerWidth})")

    # ---------- 내가 올릴 사진 파일 ----------
    own_photo = TMP / '내가_올린_사진.jpg'
    own_img = Image.new('RGB', (1200, 900), (70, 140, 200))
    d = ImageDraw.Draw(own_img)
    d.rectangle([100, 100, 1100, 800], outline=(250, 250, 250), width=12)
    own_img.save(own_photo, 'JPEG', quality=82)

    with sync_playwright() as p:
        browser = p.chromium.launch()

        def new_ctx(width=390, height=844):
            ctx = browser.new_context(viewport={'width': width, 'height': height}, device_scale_factor=2, locale='ko-KR',
                                      timezone_id='Asia/Seoul', is_mobile=True, has_touch=True, accept_downloads=True)
            ctx.route('**/api/exec', api_handler)
            ctx.add_init_script(INIT_JS)
            return ctx

        # =====================================================================
        # A. 빈 캐시 — 4장 묶음 1회 file.thumbs · wt-thumb-v1 저장
        # =====================================================================
        c1 = new_ctx()
        pg = c1.new_page(); watch(pg, 'A')
        pg.set_default_timeout(30000)
        pg.goto(BASE + '#token=' + admin_token)
        pg.wait_for_selector('.rooms-view .room-item[data-room-id="group"]')
        clear_file_logs()
        pg.locator('.room-item[data-room-id="group"]').click()
        pg.wait_for_selector('#groupScroll .msg-row')
        pg.wait_for_function("document.querySelectorAll('#groupScroll img.att-img[data-loaded=\"1\"]').length === 4", timeout=15000)
        check('A1 빈 캐시: 사진 4장 모두 로드(data-loaded=1) · data:image/jpeg 썸네일 4장',
              pg.evaluate("[...document.querySelectorAll('#groupScroll .photo-grid.grid img.att-img')].every(i => (i.getAttribute('src')||'').startsWith('data:image/jpeg;base64,'))")
              and pg.evaluate("document.querySelectorAll('#groupScroll .photo-grid.grid .photo-cell').length") == 4)
        batch_calls = list(payload_log['file.thumbs'])
        check('A1 빈 캐시: 4장을 file.thumbs 1회(attIds 4장·sz 512)로 한 번에 — file.thumb 단건 0 · file.get 0',
              len(batch_calls) == 1 and sorted(batch_calls[0]['attIds']) == sorted(photo_atts) and batch_calls[0]['sz'] == 512
              and len(payload_log['file.thumb']) == 0 and len(payload_log['file.get']) == 0,
              (batch_calls, payload_log['file.thumb'], payload_log['file.get']))
        TIMINGS['empty_cache_photos'] = 4
        TIMINGS['empty_cache_file_thumbs_calls'] = len(batch_calls)
        imgs = pg.evaluate("[...document.querySelectorAll('#groupScroll .photo-grid.grid .photo-cell')].map(c => c.getAttribute('data-att-id'))")
        check('A1 사진 4장이 서버 썸네일과 일치(순서 유지)', imgs == photo_atts, imgs)
        # Cache Storage wt-thumb-v1 저장 확인(키 attId_512 · binary blob · X-WT-Size)
        keys = pg.evaluate("window.__cacheThumbKeys()")
        key_ok = all(any(k.endswith('/' + a + '_512') or k.endswith('%5F' + a + '%5F512') or (a + '_512') in k for k in keys) for a in photo_atts)
        check('A2 wt-thumb-v1 에 <attId>_512 키 4개 저장', key_ok and len(keys) >= 4, keys)
        info0 = pg.evaluate("window.__cacheThumbInfo('%s_512')" % photo_atts[0])
        b64fromcache = pg.evaluate("window.__cacheThumbB64('%s_512')" % photo_atts[0])
        check('A2 저장된 썸네일: 바이너리 blob(image/jpeg) · X-WT-Size 헤더 · 원본 썸네일 바이트와 일치',
              info0 is not None and info0['type'] == 'image/jpeg' and int(info0['hdrSize'] or 0) > 0
              and int(info0['hdrSize'] or 0) == info0['size'] and b64fromcache == photo_thumbs[0],
              (info0, b64fromcache[:30], photo_thumbs[0][:30]))
        ov = overflow(pg)
        check('A3 390px: 사진 그리드 가로 넘침 0', ov['doc'] <= 390 and ov['body'] <= 390, ov)

        # =====================================================================
        # B. 새로고침 → 영구 캐시 히트: 파일 요청 0건 · 첫 렌더부터 표시
        # =====================================================================
        pg.reload()
        pg.wait_for_selector('.rooms-view .room-item[data-room-id="group"]')
        clear_file_logs()
        pg.evaluate('window.__watchRoomPhotos()')
        pg.locator('.room-item[data-room-id="group"]').click()
        pg.wait_for_function('window.__photoMs > 0', timeout=10000)
        cached_ms = pg.evaluate('window.__photoMs')
        first_loaded = pg.evaluate('window.__photoFirstLoaded')
        TIMINGS['cached_reload_click_to_all_photos_ms'] = cached_ms
        TIMINGS['cached_reload_thumb_requests'] = len(payload_log['file.thumbs']) + len(payload_log['file.thumb']) + len(payload_log['file.get'])
        check('B1 새로고침 뒤 같은 방: file.thumbs·file.thumb·file.get 네트워크 요청 0건 (전부 wt-thumb-v1 캐시에서)',
              len(payload_log['file.thumbs']) == 0 and len(payload_log['file.thumb']) == 0 and len(payload_log['file.get']) == 0,
              (payload_log['file.thumbs'], payload_log['file.thumb'], payload_log['file.get']))
        check('B1 새로고침 뒤: 사진 4장이 첫 관찰 순간 이미 data-loaded=1 · 스켈레톤(.loading) 없음 — 스크롤 전 0ms 표시',
              first_loaded is True and pg.evaluate("document.querySelectorAll('#groupScroll .photo-cell.loading').length") == 0, cached_ms)
        srcs = pg.evaluate("[...document.querySelectorAll('#groupScroll .photo-grid.grid img.att-img')].map(i => i.getAttribute('src'))")
        check('B2 캐시에서 복원한 썸네일 dataURL 이 원본 썸네일과 정확히 일치', srcs == photo_thumbs, [s[:34] for s in srcs])
        # 메모리(세션) 캐시: 방 나갔다 다시 들어와도 요청 0 · 첫 렌더부터 로드
        clear_file_logs()
        pg.locator('#roomBar .room-back').click()
        pg.wait_for_selector('.rooms-view .room-item[data-room-id="group"]')
        pg.evaluate('window.__watchRoomPhotos()')
        pg.locator('.room-item[data-room-id="group"]').click()
        pg.wait_for_function('window.__photoMs > 0', timeout=8000)
        TIMINGS['session_memory_reenter_photos_ms'] = pg.evaluate('window.__photoMs')
        check('B3 방을 나갔다 다시 들어와도(세션 메모리 Map) 요청 0건 · 첫 렌더부터 표시(동기 0ms)',
              len(payload_log['file.thumbs']) == 0 and len(payload_log['file.thumb']) == 0 and len(payload_log['file.get']) == 0
              and pg.evaluate('window.__photoFirstLoaded') is True,
              (payload_log['file.thumbs'], pg.evaluate('window.__photoFirstLoaded')))
        # 스크린샷: 새로고침 뒤 캐시로 즉시 표시된 채팅방 사진
        pg.evaluate("document.querySelector('#groupScroll .photo-grid.grid').scrollIntoView({block:'center'})")
        pg.wait_for_timeout(180)
        pg.screenshot(path=str(SHOTS / 'v174-cached-photos.png'))
        check('스크린샷 저장: v174-cached-photos.png', (SHOTS / 'v174-cached-photos.png').exists())

        # =====================================================================
        # C. 내가 올린 사진 → 업로드 직후 512px 썸네일 wt-thumb-v1 · 재요청 0
        # =====================================================================
        clear_file_logs()
        with pg.expect_file_chooser() as fc:
            pg.locator('#groupFoot .paperclip').click()
        fc.value.set_files(str(own_photo))
        pg.wait_for_selector('#groupFoot .photo-chip', timeout=8000)
        pg.locator('#groupFoot .send-btn').click()
        pg.wait_for_function("document.querySelectorAll('#groupScroll .photo-cell.is-local').length === 0 && (() => { const rows = [...document.querySelectorAll('#groupScroll .msg-row')]; const c = rows[rows.length - 1].querySelector('.photo-cell'); return c && c.getAttribute('data-att-id').startsWith('att'); })()", timeout=20000)
        own_att = pg.evaluate("(() => { const rows = [...document.querySelectorAll('#groupScroll .msg-row')]; return rows[rows.length - 1].querySelector('.photo-cell').getAttribute('data-att-id'); })()")
        pg.wait_for_function("window.__cacheThumbKeys().then(ks => ks.some(k => k.indexOf('%s_512') >= 0))" % own_att, timeout=8000)
        own_info = pg.evaluate("window.__cacheThumbInfo('%s_512')" % own_att)
        own_b64 = pg.evaluate("window.__cacheThumbB64('%s_512')" % own_att)
        own_thumb_bytes = base64.b64decode(own_b64.split(',', 1)[1]) if own_b64.startswith('data:image/jpeg;base64,') else b''
        own_thumb_img = Image.open(io.BytesIO(own_thumb_bytes)) if own_thumb_bytes else None
        check('C1 내가 올린 사진: 업로드 직후 <attId>_512 썸네일이 wt-thumb-v1 에 자동 저장(JPEG 512px 이하)',
              own_info is not None and own_info['type'] == 'image/jpeg' and own_thumb_img is not None
              and max(own_thumb_img.size) == 512, (own_info, own_thumb_img.size if own_thumb_img else None))
        check('C1 내 사진은 썸네일을 서버에서 받지 않는다: upload 뒤 file.thumb·file.thumbs·file.get 어디에도 내 첨부 id 없음',
              all(t.get('fileId') != own_att for t in payload_log['file.thumb'])
              and all(own_att not in (t.get('attIds') or []) for t in payload_log['file.thumbs'])
              and own_att not in payload_log['file.get'], (payload_log['file.thumb'], payload_log['file.thumbs']))
        # 새로고침 뒤에도 내 사진 포함 모든 사진 0요청
        pg.reload()
        pg.wait_for_selector('.rooms-view .room-item[data-room-id="group"]')
        clear_file_logs()
        pg.evaluate('window.__watchRoomPhotos()')
        pg.locator('.room-item[data-room-id="group"]').click()
        pg.wait_for_function('window.__photoMs > 0', timeout=10000)
        own_src = pg.evaluate("(() => { const c = document.querySelector('#groupScroll .photo-cell[data-att-id=\"%s\"] img.att-img'); return c ? { src: (c.getAttribute('src')||'').slice(0,23), loaded: c.getAttribute('data-loaded') } : null; })()" % own_att)
        check('C2 새로고침 뒤 내 사진도 0요청: file.thumbs·file.thumb·file.get 0건 · data:image/jpeg 로 즉시 표시',
              len(payload_log['file.thumbs']) == 0 and len(payload_log['file.thumb']) == 0 and len(payload_log['file.get']) == 0
              and own_src is not None and own_src['loaded'] == '1' and own_src['src'].startswith('data:image/jpeg'),
              (payload_log['file.thumbs'], own_src))

        # =====================================================================
        # D. 낙관 업무로 배정 — 서버 2,500ms 인위 지연
        # =====================================================================
        DELAY_MS = 2500
        pg.evaluate('window.__assignDelayMs = %d' % DELAY_MS)
        TIMINGS['simulated_assign_server_delay_ms'] = DELAY_MS
        # 메시지 A 로 스크롤해서 배정 시트 열기
        pg.evaluate("document.querySelector('#groupScroll .msg-row[data-msg-id=\"%s\"]').scrollIntoView({block:'center'})" % msg_a)
        pg.wait_for_timeout(120)
        scroll_before = pg.evaluate("document.getElementById('groupScroll').scrollTop")
        msg_top_before = pg.evaluate("document.querySelector('#groupScroll .msg-row[data-msg-id=\"%s\"]').getBoundingClientRect().top" % msg_a)
        pg.locator('#groupScroll .msg-row[data-msg-id="%s"] [data-action="open-assign-sheet"]' % msg_a).click()
        pg.wait_for_selector('#assignForm')
        pg.fill('#assignTitle', '주보 광고 문구 다듬기')
        pg.fill('#assignContent', '중고등부 광고 문구를 30자 안으로 다듬어 금요일까지 올려 주세요.')
        pg.locator('#assignPicks [data-action="assign-toggle-target"][data-id="%s"]' % m1['id']).click()
        pg.locator('#assignPicks [data-action="assign-toggle-target"][data-id="%s"]' % m3['id']).click()
        pg.fill('#assignDue', '2027-01-03')
        payload_log['task.assign'].clear()
        t_click = time.time()
        pg.evaluate("window.__watchAssign('#groupScroll .msg-row[data-msg-id=\"%s\"] .assign-box.optimistic')" % msg_a)
        pg.locator('#assignSubmit').click()
        pg.wait_for_function('window.__assignMs > 0', timeout=3000)
        opt_ms = pg.evaluate('window.__assignMs')
        el_at_opt = round((time.time() - t_click) * 1000)
        TIMINGS['optimistic_assign_click_to_badge_ms'] = opt_ms
        sheet_closed = pg.locator('#sheetWrap.hidden').count() == 1
        opt_state = pg.evaluate("""(() => {
            const row = document.querySelector('#groupScroll .msg-row[data-msg-id="%s"]');
            const box = row.querySelector('.assign-box.optimistic');
            const toast = document.getElementById('toast');
            return { box: !!box, cls: box ? box.className : '', text: box ? box.innerText.replace(/\\s+/g, ' ') : '',
                     optimisticAttr: box ? box.getAttribute('data-optimistic') : '', canOpenAttr: box ? box.getAttribute('data-action') : '',
                     toastText: toast.innerText.replace(/\\s+/g, ' '), toastHidden: toast.classList.contains('hidden'),
                     loading: row.querySelectorAll('.photo-cell.loading').length };
        })()""" % msg_a)
        check('D1 배정하기 탭 → 시트 즉시 닫힘 · 원본 말풍선 「📌 업무 배정됨 · 주보 광고 문구 다듬기」 낙관 배지 · 저장 중… (< 150ms, 서버 2,500ms 지연 중)',
              sheet_closed and opt_ms < 150 and opt_state['box'] and 'optimistic' in opt_state['cls']
              and '업무 배정됨' in opt_state['text'] and '주보 광고 문구 다듬기' in opt_state['text']
              and '저장 중' in opt_state['text'] and '김은혜 미확인' in opt_state['text'] and '이서연 미확인' in opt_state['text'],
              (sheet_closed, opt_ms, opt_state))
        check('D1 「「주보 광고 문구 다듬기」 배정 저장 중…」 비차단 토스트 · 아직 서버 요청 도착 전(2.5초 지연 중)',
              not opt_state['toastHidden'] and '배정 저장 중…' in opt_state['toastText'] and len(payload_log['task.assign']) == 0
              and el_at_opt < DELAY_MS, (opt_state['toastText'], len(payload_log['task.assign']), el_at_opt))
        # 스크린샷: 낙관 배지 + 토스트가 보이고, 2.5초 서버 요청은 아직 진행 중
        pg.evaluate("document.querySelector('#groupScroll .msg-row[data-msg-id=\"%s\"]').scrollIntoView({block:'center'})" % msg_a)
        pg.wait_for_timeout(80)
        still_inflight = len(payload_log['task.assign']) == 0
        pg.screenshot(path=str(SHOTS / 'v174-instant-assign.png'))
        check('스크린샷 저장: v174-instant-assign.png (2.5초 요청 진행 중 낙관 배지+토스트)', (SHOTS / 'v174-instant-assign.png').exists() and still_inflight)
        # 업무 탭에 낙관 항목 즉시 표시(서버 응답 전)
        if len(payload_log['task.assign']) == 0:
            pg.locator('#tabBar button[data-view="tasks"]').click()
            pg.wait_for_selector('.task-item')
            opt_task = pg.evaluate("""(() => {
                const items = [...document.querySelectorAll('.task-item')];
                const it = items.find(x => x.innerText.includes('주보 광고 문구 다듬기'));
                return it ? { id: it.getAttribute('data-id'), text: it.innerText.replace(/\\s+/g, ' ') } : null;
            })()""")
            TIMINGS['tasks_tab_optimistic_visible_before_server'] = True
            check('D2 업무 탭에도 낙관 항목이 바로 보임(tmp-assign-… · 「내가 지시」 · 김은혜·이서연 미확인)',
                  opt_task is not None and str(opt_task['id']).startswith('tmp-assign-') and '내가 지시' in opt_task['text']
                  and '김은혜 미확인' in opt_task['text'] and '이서연 미확인' in opt_task['text'], opt_task)
            # 대화방으로 돌아와도 낙관 배지 유지
            pg.locator('#tabBar button[data-view="group"]').click()
            pg.wait_for_selector('#groupScroll .msg-row')
            pg.locator('#groupScroll .msg-row[data-msg-id="%s"] [data-action="open-assign-sheet"]' % msg_a).wait_for()
            check('D2 대화방으로 돌아와도 낙관 배지 유지(서버 응답 전)', pg.locator('#groupScroll .msg-row[data-msg-id="%s"] .assign-box.optimistic' % msg_a).count() == 1)
        else:
            TIMINGS['tasks_tab_optimistic_visible_before_server'] = False

        # 서버 응답 도착(2,500ms 지연 + 처리) — 그 전에 보고 있던 메시지 위치를 다시 기록(탭 전환은 맨 아래로 스크롤하므로 별도)
        if len(payload_log['task.assign']) == 0:
            pg.evaluate("document.querySelector('#groupScroll .msg-row[data-msg-id=\"%s\"]').scrollIntoView({block:'center'})" % msg_a)
            pg.wait_for_timeout(60)
            scroll_before = pg.evaluate("document.getElementById('groupScroll').scrollTop")
            msg_top_before = pg.evaluate("document.querySelector('#groupScroll .msg-row[data-msg-id=\"%s\"]').getBoundingClientRect().top" % msg_a)
        pg.wait_for_function("document.querySelector('#groupScroll .msg-row[data-msg-id=\"%s\"] .assign-box:not(.optimistic)') && document.querySelector('#groupScroll .msg-row[data-msg-id=\"%s\"] .assign-box:not(.optimistic)').getAttribute('data-id').startsWith('t')" % (msg_a, msg_a), timeout=12000)
        total_ms = round((time.time() - t_click) * 1000)
        TIMINGS['assign_click_to_server_confirmed_ms'] = total_ms
        pg.wait_for_function("document.getElementById('toast').innerText.indexOf('배정 완료') >= 0", timeout=5000)
        real_state = pg.evaluate("""(() => {
            const row = document.querySelector('#groupScroll .msg-row[data-msg-id="%s"]');
            const boxes = [...row.querySelectorAll('.assign-box')];
            const toast = document.getElementById('toast');
            const sys = [...document.querySelectorAll('#groupScroll .sys-msg')].map(x => x.innerText);
            const sc = document.getElementById('groupScroll');
            return { n: boxes.length, id: boxes[0] ? boxes[0].getAttribute('data-id') : '', text: boxes[0] ? boxes[0].innerText.replace(/\\s+/g, ' ') : '',
                     optimistic: boxes.filter(b => b.classList.contains('optimistic')).length, toast: toast.innerText.replace(/\\s+/g, ' '),
                     sys: sys, scrollTop: sc.scrollTop,
                     msgTop: row.getBoundingClientRect().top };
        })()""" % msg_a)
        check('D3 서버 확인 뒤: 낙관 배지가 진짜 배지(task id·「대화방 열기 ›」)로 교체 · optimistic 0 · 「배정 완료」 토스트',
              real_state['n'] == 1 and real_state['id'].startswith('t') and 'optimistic' not in real_state['id']
              and real_state['optimistic'] == 0 and '대화방 열기' in real_state['text'] and '김은혜 미확인' in real_state['text']
              and '배정 완료' in real_state['toast'], real_state)
        check('D3 채팅방 시스템 메시지 「📌 정광연 님이 「주보 광고 문구 다듬기」 업무로 배정했습니다 · 대상: 김은혜, 이서연」 추가',
              any('「주보 광고 문구 다듬기」 업무로 배정했습니다' in s and '김은혜, 이서연' in s for s in real_state['sys']), real_state['sys'][-3:])
        check('D3 성공 뒤에도 보고 있던 메시지 위치 그대로(전체 재렌더·맨 위로 튐 없음, 화면 위치 차이 ≤ 5px)',
              abs(real_state['msgTop'] - msg_top_before) <= 5, (msg_top_before, real_state['msgTop'], scroll_before, real_state['scrollTop']))
        sent = payload_log['task.assign'][-1] if payload_log['task.assign'] else {}
        check('D4 서버로 간 배정 값: 제목·내용(수정본)·대상자 2명·마감일 2027-01-03 · clientMsgId 포함',
              sent.get('title') == '주보 광고 문구 다듬기' and '30자 안으로' in (sent.get('content') or '')
              and sent.get('targetIds') == [m1['id'], m3['id']] and sent.get('dueDate') == '2027-01-03' and bool(sent.get('clientMsgId')),
              sent)
        real_tid = real_state['id']
        srv_tasks = server_tasks_with_title('주보 광고 문구 다듬기')
        check('D4 서버 시트에 진짜 업무 1건 생성(originMessageId=원본 메시지)',
              len(srv_tasks) == 1 and srv_tasks[0]['id'] == real_tid and srv_tasks[0]['originMessageId'] == msg_a, srv_tasks)
        # 업무 탭: 낙관 항목 사라지고 서버 항목으로 교체(1건)
        pg.locator('#tabBar button[data-view="tasks"]').click()
        pg.wait_for_selector('.task-item')
        task_items = pg.evaluate("""(() => { const items = [...document.querySelectorAll('.task-item')].filter(x => x.innerText.includes('주보 광고 문구 다듬기')); return items.map(x => ({id: x.getAttribute('data-id'), text: x.innerText.replace(/\\s+/g, ' ')})); })()""")
        check('D4 업무 목록: 낙관 항목(tmp) 사라지고 서버 항목 1건만 남음',
              len(task_items) == 1 and task_items[0]['id'] == real_tid and all(not str(x['id']).startswith('tmp') for x in task_items), task_items)
        pg.locator('#tabBar button[data-view="group"]').click()
        pg.wait_for_selector('#groupScroll .msg-row')

        # ---------- D5. 더블탭 가드 ----------
        # 메시지 C: 배정 시트를 연 뒤 버튼을 같은 순간에 두 번 누른다(지연 600ms)
        pg.evaluate('window.__assignDelayMs = 600')
        pg.evaluate("document.querySelector('#groupScroll .msg-row[data-msg-id=\"%s\"]').scrollIntoView({block:'center'})" % msg_c)
        pg.locator('#groupScroll .msg-row[data-msg-id="%s"] [data-action="open-assign-sheet"]' % msg_c).click()
        pg.wait_for_selector('#assignForm')
        pg.fill('#assignTitle', '차량 운행 명단 정리')
        pg.locator('#assignPicks [data-action="assign-toggle-target"][data-id="%s"]' % m2['id']).click()
        before_n = len(payload_log['task.assign'])
        pg.evaluate("var b = document.getElementById('assignSubmit'); b.click(); b.click();")
        pg.wait_for_function("document.querySelector('#groupScroll .msg-row[data-msg-id=\"%s\"] .assign-box:not(.optimistic)') && document.querySelector('#groupScroll .msg-row[data-msg-id=\"%s\"] .assign-box:not(.optimistic)').getAttribute('data-id').startsWith('t')" % (msg_c, msg_c), timeout=8000)
        after_assigns = [x for x in payload_log['task.assign'][before_n:]]
        c_state = pg.evaluate("""(() => { const row = document.querySelector('#groupScroll .msg-row[data-msg-id="%s"]'); const boxes = [...row.querySelectorAll('.assign-box')]; return { n: boxes.length, id: boxes[0] ? boxes[0].getAttribute('data-id') : '' }; })()""" % msg_c)
        check('D5 더블탭(배정하기 연속 2회) → task.assign 요청 1건 · 배지 1개 · 업무 1건 (중복 배정 없음)',
              len(after_assigns) == 1 and c_state['n'] == 1 and len(server_tasks_with_title('차량 운행 명단 정리')) == 1, (after_assigns, c_state))
        pg.evaluate('window.__assignDelayMs = 0')

        # ---------- E. 서버 실패 → 롤백 + 1탭 재시도(같은 입력값·같은 clientMsgId) ----------
        pg.evaluate("document.querySelector('#groupScroll .msg-row[data-msg-id=\"%s\"]').scrollIntoView({block:'center'})" % msg_e)
        pg.locator('#groupScroll .msg-row[data-msg-id="%s"] [data-action="open-assign-sheet"]' % msg_e).click()
        pg.wait_for_selector('#assignForm')
        pg.fill('#assignTitle', '현수막 설치 위치 확인')
        pg.fill('#assignContent', '성탄 감사예배 현수막을 본당 입구 위에 달 위치를 사진으로 찍어 주세요.')
        pg.locator('#assignPicks [data-action="assign-toggle-target"][data-id="%s"]' % m1['id']).click()
        pg.fill('#assignDue', '2027-01-02')
        fail_once['task.assign'] = 1
        pg.evaluate('window.__assignDelayMs = 500')
        n_before_fail = len(payload_log['task.assign'])
        pg.locator('#assignSubmit').click()
        pg.wait_for_selector('#groupScroll .msg-row[data-msg-id="%s"] .assign-box.optimistic' % msg_e, timeout=2000)
        check('E1 실패 시험: 탭 즉시 낙관 배지가 먼저 붙는다(서버 응답 전)', pg.locator('#groupScroll .msg-row[data-msg-id="%s"] .assign-box.optimistic' % msg_e).count() == 1)
        pg.wait_for_function("document.getElementById('toast').innerText.indexOf('배정하지 못했습니다') >= 0 && !!document.querySelector('#toast .toast-action')", timeout=6000)
        fail_toast = pg.evaluate("document.getElementById('toast').innerText.replace(/\\s+/g, ' ')")
        rolled = pg.evaluate("""(() => { const row = document.querySelector('#groupScroll .msg-row[data-msg-id="%s"]'); return { boxes: row.querySelectorAll('.assign-box').length, opt: row.querySelectorAll('.assign-box.optimistic').length }; })()""" % msg_e)
        check('E2 서버 실패 → 낙관 배지 깨끗이 롤백(배지 0) · 「배정하지 못했습니다: 서버 오류(시험)」 + 「다시 시도」 버튼 토스트',
              rolled['boxes'] == 0 and rolled['opt'] == 0 and '배정하지 못했습니다: 서버 오류(시험)' in fail_toast and '다시 시도' in fail_toast,
              (rolled, fail_toast))
        check('E2 실패한 배정은 서버·업무 목록에 생기지 않음', len(server_tasks_with_title('현수막 설치 위치 확인')) == 0)
        # 1탭 재시도 — 토스트의 「다시 시도」 버튼 클릭(입력값 그대로)
        pg.evaluate('window.__assignDelayMs = 300')
        pg.locator('#toast .toast-action').click()
        pg.wait_for_selector('#groupScroll .msg-row[data-msg-id="%s"] .assign-box.optimistic' % msg_e, timeout=2000)
        pg.wait_for_function("document.querySelector('#groupScroll .msg-row[data-msg-id=\"%s\"] .assign-box:not(.optimistic)') && document.querySelector('#groupScroll .msg-row[data-msg-id=\"%s\"] .assign-box:not(.optimistic)').getAttribute('data-id').startsWith('t')" % (msg_e, msg_e), timeout=8000)
        pg.wait_for_function("document.getElementById('toast').innerText.indexOf('배정 완료') >= 0", timeout=4000)
        attempts = payload_log['task.assign'][n_before_fail:]
        e_tasks = server_tasks_with_title('현수막 설치 위치 확인')
        e_state = pg.evaluate("""(() => { const b = document.querySelector('#groupScroll .msg-row[data-msg-id="%s"] .assign-box'); return b ? { id: b.getAttribute('data-id'), text: b.innerText.replace(/\\s+/g, ' ') } : null; })()""" % msg_e)
        check('E3 「다시 시도」 1탭 → 같은 제목·내용·대상·마감·clientMsgId 로 재요청해 성공(업무 1건·진짜 배지)',
              len(attempts) == 2 and attempts[0]['clientMsgId'] == attempts[1]['clientMsgId']
              and attempts[1]['title'] == '현수막 설치 위치 확인' and '사진으로 찍어' in (attempts[1]['content'] or '')
              and attempts[1]['targetIds'] == [m1['id']] and attempts[1]['dueDate'] == '2027-01-02'
              and len(e_tasks) == 1 and e_state is not None and e_state['id'] == e_tasks[0]['id'] and '김은혜 미확인' in e_state['text'],
              (attempts, e_tasks, e_state))
        check('E3 재시도 성공 토스트 「배정 완료」 · 390px 가로 넘침 0 · 콘솔·페이지 오류 0',
              pg.evaluate("document.getElementById('toast').innerText.indexOf('배정 완료') >= 0")
              and overflow(pg)['doc'] <= 390 and len(errors) == 0, (overflow(pg), errors[:5]))

        c1.close()
        browser.close()

    passed = sum(1 for c in CHECKS if c['ok'])
    failed = len(CHECKS) - passed
    report = {'passed': passed, 'failed': failed, 'total': len(CHECKS), 'checks': CHECKS, 'timings_ms': TIMINGS}
    (ROOT / 'tests' / 'v174_ui_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print('\n[타이밍]', json.dumps(TIMINGS, ensure_ascii=False))
    print(f'\n=== v1.7.4 UI 결과: {passed}/{len(CHECKS)} 통과, 실패 {failed} ===')
    try:
        server.shutdown()
    except Exception:  # noqa
        pass
    return 0 if failed == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
