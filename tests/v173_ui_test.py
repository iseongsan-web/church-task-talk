#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v1.7.4 UI 검증 — 📸 사진 카톡형 미리보기 + 고속 업로드 (390×844 모바일 + 1280 데스크톱)

[사진 말풍선 · 그리드 · 라이트박스]
 · 전체 채팅방: 다른 교역자가 보낸 5장 사진 → 카톡형 3열 그리드(.photo-grid.n5) · 썸네일(file.thumb 512px) 로드
 · 업무 대화방: 지시 말풍선 1장(단일 큰 사진 .photo-grid.single) + 댓글 4장(2×2 .photo-grid.grid) · 파일 카드(문서)는 그대로
 · 썸네일 없는 사진(file.thumb NO_THUMB) → file.get 원본 폴백으로 그대로 표시
 · 10MB 초과 직접 업로드 사진에 썸네일이 없으면 → file.thumb NO_THUMB → file.get TOO_LARGE → 「Google 드라이브에서 보기」 링크 폴백
 · 라이트박스: 1/4 카운터 · 이전/다음(버튼·키보드·좌우 스와이프·순환) · 큰 미리보기(1600px) 요청 · 원본 저장(다운로드)·원본 열기 · 닫기(버튼·배경 탭·Esc)
[즉시 낙관 미리보기 · 자동 최적화 · 원본 화질 토글]
 · 사진을 고르면 입력창에 동그란 미리보기 칩 + 「원본 화질로 올리기」 토글(기본 꺼짐=자동 최적화)
 · 전송 즉시(0ms 체감) 로컬 blob 미리보기 말풍선 + 「올리는 중」 스피너 · 업로드 중 진행률 · 완료 뒤에도 같은 blob 미리보기(깜빡임 0)
 · 4MB급 4000×3000 JPEG → 1600px·JPEG 0.80 자동 최적화(실측 용량/비율 기록) · 업무 대화방에서도 낙관 사진 말풍선
 · 「원본 화질로 올리기」 켜면 압축 없이 원본 그대로(바이트 일치) · localStorage(wt_photo_orig_v1) 유지
[병렬 업로드 · 실패 재시도 · 레이아웃]
 · 사진 3장 묶음: 3개 upload.simple 요청이 동시에 in-flight(동시 3) · 지연 500ms × 3장이 1초 안에 완료(순차라면 ≥1.5초) · 순서 유지
 · 업로드 실패 → 사진 칸 「업로드 실패」 배지 + 진행 영역 오류·「남은 파일 다시 시도 (1개)」 → 재시도 성공
 · 390px 가로 넘침 0 · 콘솔·페이지 오류 0
 ·
스크린샷: downloads/church-task-talk/v173-chat-photo-bubble.png · v173-photo-lightbox.png · v173-upload-progress.png

사용: python3 tests/v173_ui_test.py
결과: tests/v173_ui_report.json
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

import numpy as np  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
SHOTS = pathlib.Path('/workspace/downloads/church-task-talk')
SHOTS.mkdir(parents=True, exist_ok=True)
TMP = pathlib.Path('/tmp/v173_photos')
TMP.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT / 'tests'))
import run_tests as T  # noqa: E402

PORT = 8776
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
window.__uploadDelayMs = 0;
window.__uploadTimes = [];
(function () {
  var origFetch = window.fetch;
  window.fetch = function (url, opts) {
    try {
      var body = opts && opts.body;
      if (typeof body === 'string' && body.indexOf('"upload.simple"') >= 0) {
        var entry = { req: performance.now(), res: 0 };
        window.__uploadTimes.push(entry);
        var d = window.__uploadDelayMs;
        var p0 = d > 0 ? new Promise(function (res) { setTimeout(res, d); }) : Promise.resolve();
        return p0.then(function () { return origFetch(url, opts); }).then(function (r) { entry.res = performance.now(); return r; });
      }
    } catch (e) {}
    return origFetch(url, opts);
  };
})();
window.__watchOptimistic = function () {
  window.__t0 = performance.now();
  window.__optimisticMs = 0;
  if (window.__mo) { try { window.__mo.disconnect(); } catch (e) {} }
  window.__mo = new MutationObserver(function () {
    if (window.__optimisticMs) return;
    var img = document.querySelector('#groupScroll .photo-cell.is-local img.att-img, #chatScroll .photo-cell.is-local img.att-img');
    if (img && /^blob:/.test(img.getAttribute('src') || '')) {
      window.__optimisticMs = Math.round((performance.now() - window.__t0) * 10) / 10;
      try { window.__mo.disconnect(); } catch (e) {}
    }
  });
  window.__mo.observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ['src', 'class'] });
};
""".replace('__API_URL__', API_URL)


# ---------- 사진 만들기 ----------
def make_jpeg(w, h, color1, color2=(255, 255, 255)):
    img = Image.new('RGB', (w, h), color1)
    d = ImageDraw.Draw(img)
    d.rectangle([w // 10, h // 10, w * 9 // 10, h * 9 // 10], outline=color2, width=max(4, w // 70))
    d.ellipse([w // 3, h // 3, w * 2 // 3, h * 2 // 3], fill=color2)
    buf = io.BytesIO()
    img.save(buf, 'JPEG', quality=85)
    return buf.getvalue()


def make_photo_like_jpeg(path, w, h, seed=1, quality=88):
    """휴대폰 사진처럼 하늘 그라데이션 + 질감 + 약한 노이즈 (자동 최적화 효과가 실제처럼 나오게)."""
    r = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    img = np.zeros((h, w, 3), dtype=np.float32)
    img[..., 0] = 120 + 100 * yy / h
    img[..., 1] = 150 + 60 * xx / w
    img[..., 2] = 210 - 60 * yy / h
    top = h * 2 // 3
    rows = h - top
    tex = r.normal(0, 42, (rows // 3 + 1, w // 3 + 1, 3)).astype(np.float32)
    tex = np.repeat(np.repeat(tex, 3, axis=0), 3, axis=1)[:rows, :w, :]
    img[top:, :, :] += tex
    img += r.normal(0, 5, img.shape).astype(np.float32)
    Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).save(path, 'JPEG', quality=quality)
    return path.stat().st_size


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

    def set_thumb(drive_id, thumb_bytes, w=1600, h=1200, link=True):
        env.ctx.eval('(function(){var it=__env.items[%s]; if(!it) return false; it.thumbnailLink=%s; it.imageMediaMetadata={width:%d,height:%d}; return true;})()'
                     % (json.dumps(drive_id), json.dumps(('https://lh3.googleusercontent.com/drive-viewer/' + drive_id + '=s220') if link else ''), w, h))
        if thumb_bytes:
            env.thumbs[drive_id] = thumb_bytes

    # -- 전체 채팅방: 김은혜가 보낸 5장 사진(썸네일 있음) --
    gm5 = env.ok('group.post', m1['token'], body='단체 사진 다섯 장 올립니다.', attachments=[], clientMsgId='v173-seed-g5')
    g5_atts, g5_thumbs, g5_full = [], [], []
    palette = [(220, 80, 80), (80, 160, 220), (90, 190, 120), (230, 170, 60), (150, 110, 220)]
    for i in range(5):
        full = make_jpeg(1600, 1200, palette[i], (250, 250, 250))
        att = env.ok('upload.simple', m1['token'], taskId='group', messageId=gm5['messageId'],
                     file={'name': '단체_사진_%d.jpg' % (i + 1), 'mime': 'image/jpeg', 'data': base64.b64encode(full).decode('ascii')})['attachment']
        thumb = make_jpeg(512, 384, palette[i], (20, 20, 20))
        set_thumb(row_by_att(att['id'])['driveId'], thumb)
        g5_atts.append(att['id']); g5_thumbs.append(data_url_of(thumb)); g5_full.append(full)

    # -- 전체 채팅방: 10MB 초과 직접 업로드 사진(썸네일 없음) → Google 드라이브 링크 폴백 --
    gm_big = env.ok('group.post', m1['token'], body='카메라 원본 그대로(큰 사진)입니다.', attachments=[], clientMsgId='v173-seed-gbig')
    sess = env.ok('upload.session', m1['token'], taskId='group', messageId=gm_big['messageId'], name='카메라_원본.jpg', mime='image/jpeg', size=12 * 1024 * 1024)
    sid = [k for k, v in env.drive.sessions.items() if v['appProperties'].get('wtupload') == sess['uploadId']][0]
    fid_big = env.drive.simulate_put(sid, size=12 * 1024 * 1024, name='카메라_원본.jpg', app_props={'wtupload': sess['uploadId']})
    att_big = env.ok('upload.complete', m1['token'], uploadId=sess['uploadId'], fileId=fid_big)['attachment']
    # thumbnailLink 없음 → file.thumb NO_THUMB → file.get TOO_LARGE → driveUrl 링크

    # -- 업무 대화방: 지시 말풍선 1장 + 댓글 4장(3장 썸네일, 1장 썸네일 없음 → file.get 폴백) --
    inst_full = make_jpeg(1600, 1200, (60, 120, 200), (255, 255, 255))
    created = env.ok('task.create', admin_token, title='주일 현수막 시안 확인', content='첨부한 대표 시안 사진을 먼저 확인해 주세요.', targetIds=[m1['id']],
                     attachments=[{'name': '대표_시안.jpg', 'mime': 'image/jpeg', 'data': base64.b64encode(inst_full).decode('ascii')}])
    t1 = created['taskId']
    tg = env.ok('task.get', admin_token, taskId=t1)
    inst_msg = [m for m in tg['messages'] if m['kind'] == 'instruction'][0]
    inst_att_id = inst_msg['attachments'][0]['id']
    inst_thumb = make_jpeg(512, 384, (60, 120, 200), (10, 10, 10))
    set_thumb(row_by_att(inst_att_id)['driveId'], inst_thumb)

    cm = env.ok('task.comment', admin_token, taskId=t1, body='시안 4장입니다. 마음에 드는 번호를 알려 주세요.', attachments=[])['messageId']
    c4_atts, c4_thumbs, c4_full = [], [], []
    palette4 = [(210, 90, 90), (90, 170, 120), (200, 150, 60), (120, 120, 210)]
    for i in range(4):
        full = make_jpeg(1600, 1200, palette4[i], (255, 255, 255))
        att = env.ok('upload.simple', admin_token, taskId=t1, messageId=cm,
                     file={'name': '시안_%d.jpg' % (i + 1), 'mime': 'image/jpeg', 'data': base64.b64encode(full).decode('ascii')})['attachment']
        c4_atts.append(att['id']); c4_full.append(full)
        if i < 3:
            th = make_jpeg(512, 384, palette4[i], (0, 0, 0))
            set_thumb(row_by_att(att['id'])['driveId'], th)
            c4_thumbs.append(data_url_of(th))
        else:
            # 썸네일 없음 → file.thumb NO_THUMB → file.get 원본 폴백
            c4_thumbs.append(data_url_of(full))

    # -- 문서 첨부(파일 카드 유지 확인) --
    env.ok('upload.simple', admin_token, taskId=t1, messageId=cm, file={'name': '시안_안내.txt', 'mime': 'text/plain', 'data': base64.b64encode('안내 문서'.encode('utf-8')).decode('ascii')})
    t2 = env.ok('task.create', admin_token, title='다른 업무', content='문서 첨부 확인용', targetIds=[m2['id']])['taskId']

    # ---------- API 목 ----------
    defer = {'actions': set()}
    held = []
    fail_once = {}
    req_log = []
    payload_log = {'upload.simple': [], 'file.thumb': [], 'file.get': []}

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
        if action == 'upload.simple':
            f = body.get('file') or {}
            data = str(f.get('data') or '')
            b64 = data.split(',', 1)[1] if data[:40].find('base64,') >= 0 else data
            payload_log['upload.simple'].append({'name': f.get('name'), 'mime': f.get('mime'), 'b64_len': len(b64),
                                                 'bytes': (len(b64) * 3) // 4 - b64.count('='), 'b64': b64})
        elif action == 'file.thumb':
            payload_log['file.thumb'].append({'fileId': body.get('fileId'), 'sz': body.get('sz')})
        elif action == 'file.thumbs':
            # v1.7.4: 묶음 썸네일 요청도 사진별 file.thumb 요청과 같은 기록으로 남긴다(기존 단언 유지)
            sz_v = body.get('sz', 512)
            for _aid in (body.get('attIds') or []):
                payload_log['file.thumb'].append({'fileId': _aid, 'sz': sz_v, 'batch': True})
        elif action == 'file.get':
            payload_log['file.get'].append(body.get('fileId'))
        if action in defer['actions']:
            held.append({'route': route, 'action': action, 'token': token, 'body': body})
            return
        if fail_once.get(action, 0) > 0:
            fail_once[action] -= 1
            route.fulfill(status=200, content_type='application/json; charset=utf-8',
                          body=json.dumps({'ok': False, 'code': 'ERROR', 'error': '서버 오류(시험)'}, ensure_ascii=False))
            return
        out = env.call_raw(action, token, **body)
        route.fulfill(status=200, content_type='application/json; charset=utf-8', body=json.dumps(out, ensure_ascii=False))

    def release_one():
        h = held.pop(0)
        out = env.call_raw(h['action'], h['token'], **h['body'])
        h['route'].fulfill(status=200, content_type='application/json; charset=utf-8', body=json.dumps(out, ensure_ascii=False))
        return out

    def wait_held(page, n, ms=12000):
        for _ in range(int(ms / 50)):
            if len(held) >= n:
                return True
            page.wait_for_timeout(50)
        return False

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

    def hide_toast(page):
        page.evaluate("var t=document.getElementById('toast'); if(t){t.classList.add('hidden'); t.textContent='';}")

    def overflow(page):
        return page.evaluate("({doc: document.documentElement.scrollWidth, body: document.body.scrollWidth, win: window.innerWidth})")

    # ---------- 사진 파일(실제 휴대폰 사진 크기) 준비 ----------
    big1 = TMP / 'IMG_20261229_01.jpg'
    size_big1 = make_photo_like_jpeg(big1, 4000, 3000, seed=11, quality=90)          # ≈ 4MB
    orig2 = TMP / '사진_원본화질_시험.jpg'
    size_orig2 = make_photo_like_jpeg(orig2, 3000, 2250, seed=22, quality=88)      # ≈ 2MB
    batch = []
    for i in range(3):
        p = TMP / ('단체_사진_묶음_%d.jpg' % (i + 1))
        batch.append((p, make_photo_like_jpeg(p, 2400, 1800, seed=31 + i, quality=88)))
    task_photo = TMP / '업무_사진.jpg'
    size_task_photo = make_photo_like_jpeg(task_photo, 2400, 1800, seed=44, quality=88)
    retry_photo = TMP / '재시도_사진.jpg'
    make_photo_like_jpeg(retry_photo, 1800, 1350, seed=55, quality=88)

    with sync_playwright() as p:
        browser = p.chromium.launch()

        def new_ctx(width=390, height=844, mobile=True):
            ctx = browser.new_context(viewport={'width': width, 'height': height}, device_scale_factor=2, locale='ko-KR',
                                      timezone_id='Asia/Seoul', is_mobile=mobile, has_touch=mobile, accept_downloads=True)
            ctx.route('**/api/exec', api_handler)
            ctx.add_init_script(INIT_JS)
            return ctx

        # =====================================================================
        # A. 모바일 390×844 — 전체 채팅방(카톡형 사진 그리드 · 라이트박스)
        # =====================================================================
        c1 = new_ctx()
        pg = c1.new_page(); watch(pg, 'A')
        pg.set_default_timeout(30000)
        pg.goto(BASE + '#token=' + admin_token)
        pg.wait_for_selector('.rooms-view .room-item[data-room-id="group"]')
        pg.locator('.room-item[data-room-id="group"]').click()
        pg.wait_for_selector('#groupScroll .msg-row')

        # 5장 메시지 — 3열 그리드 + 썸네일(file.thumb) 로드
        pg.wait_for_function("document.querySelectorAll('#groupScroll .photo-grid.n5 .photo-cell').length === 5", timeout=10000)
        pg.wait_for_function("document.querySelectorAll('#groupScroll .photo-grid.n5 img.att-img[data-loaded=\"1\"]').length === 5", timeout=15000)
        grid_info = pg.evaluate("""(() => {
            const g = document.querySelector('#groupScroll .photo-grid.n5');
            const cells = [...g.querySelectorAll('.photo-cell')];
            const img = cells[0].querySelector('img.att-img');
            const cs = getComputedStyle(g);
            return { cols: cs.gridTemplateColumns.split(' ').length, cells: cells.length, loaded: cells.filter(c => { const i = c.querySelector('img.att-img'); return i && i.getAttribute('data-loaded') === '1'; }).length, src0: img.getAttribute('src').slice(0, 40), fullSrc0: img.getAttribute('src') };
        })()""")
        check('A1 전체 채팅방: 5장 사진 → 카톡형 3열 그리드(.photo-grid.n5) · 5칸 모두 로드',
              grid_info['cols'] == 3 and grid_info['cells'] == 5 and grid_info['loaded'] == 5, grid_info)
        check('A1 썸네일은 file.thumb(512px) 응답(data:image/jpeg) — 원본 전체가 아닌 작은 미리보기',
              grid_info['src0'].startswith('data:image/jpeg;base64,') and grid_info['fullSrc0'] == g5_thumbs[0]
              and any(t['fileId'] == g5_atts[0] and t['sz'] == 512 for t in payload_log['file.thumb']),
              (grid_info['src0'], [t for t in payload_log['file.thumb'] if t['fileId'] == g5_atts[0]]))
        ov = overflow(pg)
        check('A1 390px: 사진 그리드 가로 넘침 0', ov['doc'] <= 390 and ov['body'] <= 390, ov)

        # 10MB 초과 직접 업로드 사진 — 썸네일 불가 → Google 드라이브에서 보기 링크 폴백
        pg.wait_for_selector('#groupScroll .photo-drive-link', timeout=15000)
        drv = pg.evaluate("(() => { const a = document.querySelector('#groupScroll .photo-drive-link'); return { href: a.href, text: a.innerText.trim(), target: a.target }; })()")
        check('A2 10MB 초과 사진(썸네일 없음): file.thumb NO_THUMB → file.get TOO_LARGE → 「Google 드라이브에서 보기」 링크 폴백',
              drv['text'] == 'Google 드라이브에서 보기' and drv['href'] == 'https://drive.google.com/file/d/%s/view' % fid_big and drv['target'] == '_blank'
              and any(t['fileId'] == att_big['id'] for t in payload_log['file.thumb']) and att_big['id'] in payload_log['file.get'],
              (drv, payload_log['file.thumb'][-3:], payload_log['file.get'][-3:]))

        # ---------- A3. 라이트박스: 5장 메시지에서 열기 ----------
        pg.locator('#groupScroll .photo-grid.n5 .photo-cell').nth(2).click()
        pg.wait_for_selector('#lightbox:not(.hidden)')
        lb1 = pg.evaluate("({ cnt: document.getElementById('lightboxCounter').textContent, title: document.getElementById('lightboxTitle').textContent, prevHidden: document.getElementById('lightboxPrev').classList.contains('hidden'), nextHidden: document.getElementById('lightboxNext').classList.contains('hidden') })")
        check('A3 사진 3번째 탭 → 라이트박스 열림 · 「3/5」 · 파일명 · 이전/다음 버튼 표시',
              lb1['cnt'] == '3/5' and lb1['title'] == '단체_사진_3.jpg' and not lb1['prevHidden'] and not lb1['nextHidden'], lb1)
        pg.wait_for_function("document.getElementById('lightboxImg').getAttribute('data-loaded') === '1' && (document.getElementById('lightboxImg').getAttribute('src') || '').indexOf('data:image/jpeg') === 0", timeout=10000)
        check('A3 라이트박스: 큰 미리보기(file.thumb sz=1600) 요청',
              any(t['fileId'] == g5_atts[2] and t['sz'] == 1600 for t in payload_log['file.thumb']), [t for t in payload_log['file.thumb'] if t['sz'] == 1600])

        pg.locator('#lightboxNext').click()
        check('A3 다음(›) → 「4/5」', pg.inner_text('#lightboxCounter') == '4/5', pg.inner_text('#lightboxCounter'))
        pg.locator('#lightboxPrev').click(); pg.locator('#lightboxPrev').click()
        check('A3 이전(‹) 두 번 → 「2/5」', pg.inner_text('#lightboxCounter') == '2/5', pg.inner_text('#lightboxCounter'))
        pg.keyboard.press('ArrowRight')
        check('A3 키보드 → → 「3/5」', pg.inner_text('#lightboxCounter') == '3/5', pg.inner_text('#lightboxCounter'))
        pg.keyboard.press('ArrowLeft'); pg.keyboard.press('ArrowLeft')
        check('A3 키보드 ← 두 번 → 「1/5」', pg.inner_text('#lightboxCounter') == '1/5', pg.inner_text('#lightboxCounter'))
        pg.locator('#lightboxPrev').click()
        check('A3 첫 사진에서 이전(‹) → 마지막 「5/5」 순환', pg.inner_text('#lightboxCounter') == '5/5', pg.inner_text('#lightboxCounter'))
        # 좌우 스와이프(모바일)
        pg.evaluate("""(() => {
            const st = document.querySelector('#lightbox .lb-stage');
            function touchEv(type, x) {
                const t = new Touch({ identifier: 7, target: st, clientX: x, clientY: 300 });
                const ev = new TouchEvent(type, { cancelable: true, bubbles: true, touches: type === 'touchend' ? [] : [t], changedTouches: [t] });
                st.dispatchEvent(ev);
            }
            touchEv('touchstart', 300); touchEv('touchend', 120);
        })()""")
        check('A3 좌우 스와이프(왼쪽으로) → 다음 사진 「1/5」', pg.inner_text('#lightboxCounter') == '1/5', pg.inner_text('#lightboxCounter'))
        pg.keyboard.press('Escape')
        check('A3 Esc → 라이트박스 닫힘', pg.locator('#lightbox.hidden').count() == 1)

        # 배경(어두운 곳) 탭으로 닫기
        pg.locator('#groupScroll .photo-grid.n5 .photo-cell').nth(0).click()
        pg.wait_for_selector('#lightbox:not(.hidden)')
        pg.locator('#lightbox .lb-stage').click(position={'x': 6, 'y': 6})
        check('A3 사진 바깥 어두운 곳 탭 → 라이트박스 닫힘', pg.locator('#lightbox.hidden').count() == 1)

        # ---------- A4. 사진 선택 → 미리보기 칩 · 토글 · 낙관 말풍선(0ms) ----------
        payload_log['upload.simple'].clear()
        with pg.expect_file_chooser() as fc:
            pg.locator('#groupFoot .paperclip').click()
        fc.value.set_files(str(big1))
        pg.wait_for_selector('#groupFoot .photo-chip', timeout=8000)
        chip = pg.evaluate("""(() => {
            const c = document.querySelector('#groupFoot .photo-chip');
            const row = document.querySelector('#groupFoot .photo-opt-row');
            const sw = row ? row.querySelector('.photo-orig-toggle') : null;
            return { chipText: c.innerText, hasThumb: !!c.querySelector('img.chip-thumb'), thumbSrc: c.querySelector('img.chip-thumb') ? c.querySelector('img.chip-thumb').src.slice(0, 5) : '',
                     rowText: row ? row.innerText.replace(/\\s+/g, ' ') : '', checked: sw ? sw.checked : null, label: row ? row.innerText.includes('원본 화질로 올리기') : false };
        })()""")
        check('A4 사진 선택: 입력창에 동그란 미리보기 칩(blob) + 「자동 최적화」 표시',
              chip['hasThumb'] and chip['thumbSrc'] == 'blob:' and '자동 최적화' in chip['chipText'] and 'IMG_20261229_01.jpg' in chip['chipText'], chip)
        check('A4 「원본 화질로 올리기」 토글 표시 · 기본 꺼짐(자동 최적화 켜짐) · 안내 문구',
              chip['label'] and chip['checked'] is False and '사진 자동 최적화' in chip['rowText'] and '1600px' in chip['rowText'], chip)
        check('A4 390px: 입력창(사진 칩+토글) 가로 넘침 0', overflow(pg)['doc'] <= 390, overflow(pg))

        # 업로드 응답을 붙잡아 두고: 전송 즉시 낙관 미리보기 + 진행률 + 토글 유지 확인
        defer['actions'].add('upload.simple')
        pg.evaluate('window.__watchOptimistic()')
        pg.locator('#groupFoot .send-btn').click()
        pg.wait_for_function('window.__optimisticMs > 0', timeout=5000)
        TIMINGS['optimistic_photo_bubble_ms'] = pg.evaluate('window.__optimisticMs')
        opt = pg.evaluate("""(() => {
            const rows = [...document.querySelectorAll('#groupScroll .msg-row')];
            const last = rows[rows.length - 1];
            const cell = last.querySelector('.photo-grid.single .photo-cell');
            const img = cell ? cell.querySelector('img.att-img') : null;
            return { single: !!last.querySelector('.photo-grid.single'), local: cell ? cell.classList.contains('is-local') : false,
                     src: img ? (img.getAttribute('src') || '').slice(0, 5) : '', loaded: img ? img.getAttribute('data-loaded') : '',
                     natural: img ? img.naturalWidth : 0, spin: last.querySelector('.photo-spin') ? last.querySelector('.photo-spin').innerText.trim() : '' };
        })()""")
        check('A4 전송 즉시 낙관 사진 말풍선: 로컬 blob 미리보기 · 단일 사진(.photo-grid.single) · 「올리는 중」 스피너 · < 1,000ms',
              opt['single'] and opt['local'] and opt['src'] == 'blob:' and opt['loaded'] == '1' and opt['natural'] > 0 and opt['spin'] == '올리는 중'
              and TIMINGS['optimistic_photo_bubble_ms'] < 1000, (TIMINGS['optimistic_photo_bubble_ms'], opt))

        ok_held = wait_held(pg, 1)
        up = payload_log['upload.simple'][-1] if payload_log['upload.simple'] else {}
        compressed_bytes = up.get('bytes') or 0
        check('A4 사진 업로드 도착: upload.simple 1요청 · 자동 최적화(1600px JPEG)로 이름 .jpg·image/jpeg·용량 크게 감소',
              ok_held and up.get('mime') == 'image/jpeg' and str(up.get('name', '')).endswith('.jpg')
              and up.get('b64_len', 0) > 0 and (up.get('bytes') or 0) < size_big1, (ok_held, up))
        ratio = round(size_big1 / max(1, compressed_bytes), 1)
        TIMINGS['compression_original_bytes'] = size_big1
        TIMINGS['compression_compressed_bytes'] = compressed_bytes
        TIMINGS['compression_ratio'] = ratio
        check('A4 자동 최적화 효과: 원본 %.2fMB → %.0fKB (%.1f배 감소)' % (size_big1 / 1048576, compressed_bytes / 1024, ratio),
              compressed_bytes > 0 and ratio >= 3.0 and compressed_bytes < 350 * 1024, (size_big1, compressed_bytes))

        # 업로드 중 화면: 진행률 + 토글 유지 + 스피너
        pg.wait_for_function("(() => { const el = document.getElementById('groupUploadProgress'); return el && !el.classList.contains('hidden') && el.innerText.indexOf('사진 업로드 중') >= 0; })()", timeout=8000)
        prog = pg.evaluate("""(() => {
            const el = document.getElementById('groupUploadProgress');
            const row = document.querySelector('#groupFoot .photo-opt-row');
            return { text: el.innerText.replace(/\\s+/g, ' '), bar: !!el.querySelector('.up-bar[role="progressbar"]'),
                     rowVisible: !!row, toggle: row ? !!row.querySelector('.photo-orig-toggle') : false,
                     spin: document.querySelectorAll('#groupScroll .photo-cell.is-local .photo-spin').length };
        })()""")
        check('A4 업로드 중: 진행률(파일 1/1 · 사진 업로드 중 · 진행 바) + 「원본 화질로 올리기」 토글 유지 + 낙관 스피너',
              prog['bar'] and '파일 1/1' in prog['text'] and '사진 업로드 중' in prog['text'] and prog['rowVisible'] and prog['toggle'] and prog['spin'] == 1, prog)
        hide_toast(pg)
        pg.screenshot(path=str(SHOTS / 'v173-upload-progress.png'))
        check('스크린샷 저장: v173-upload-progress.png', (SHOTS / 'v173-upload-progress.png').exists())

        # 응답 풀기 → 서버 첨부로 교체(같은 blob 미리보기 유지 = 깜빡임 0)
        release_one()
        defer['actions'].discard('upload.simple')
        pg.wait_for_function("document.querySelectorAll('#groupScroll .photo-cell.is-local').length === 0 && document.querySelectorAll('#groupScroll .photo-cell:not(.loading)').length >= 1", timeout=15000)
        pg.wait_for_function("(() => { const el = document.getElementById('uploadBadge'); return !el || el.classList.contains('hidden'); })()", timeout=10000)
        done_info = pg.evaluate("""(() => {
            const rows = [...document.querySelectorAll('#groupScroll .msg-row')];
            const last = rows[rows.length - 1];
            const cell = last.querySelector('.photo-grid.single .photo-cell');
            const img = cell ? cell.querySelector('img.att-img') : null;
            return { attId: cell ? cell.getAttribute('data-att-id') : '', src: img ? (img.getAttribute('src') || '').slice(0, 5) : '', loaded: img ? img.getAttribute('data-loaded') : '',
                     spin: last.querySelectorAll('.photo-spin').length, natural: img ? img.naturalWidth : 0, rows: rows.length };
        })()""")
        check('A4 업로드 완료: 서버 첨부(id att…)로 교체 · 같은 blob 미리보기 유지(깜빡임 0) · 스피너 사라짐',
              done_info['attId'].startswith('att') and done_info['src'] == 'blob:' and done_info['loaded'] == '1' and done_info['spin'] == 0 and done_info['natural'] > 0, done_info)
        frow = row_by_att(done_info['attId'])
        check('A4 서버 저장: FILES 행 — 1600px JPEG 로 압축된 크기 · .jpg 이름 · 공유드라이브 경로 유지',
              frow['mime'] == 'image/jpeg' and frow['name'].endswith('.jpg') and int(frow['size']) == compressed_bytes
              and frow['taskId'] == 'group' and '업무지시_자료' in frow['drivePath'], {k: frow[k] for k in ('name', 'mime', 'size', 'taskId', 'drivePath')})
        pg.wait_for_function("document.querySelector('#groupScroll .photo-cell').getAttribute('data-att-id').startsWith('att')", timeout=10000)
        # 올라간 JPEG 자체를 디코드해 크기 확인(4000×3000 → 1600×1200) · 말풍선 미리보기는 원본 blob 그대로
        up_img = Image.open(io.BytesIO(base64.b64decode(up.get('b64') or '')))
        pg.wait_for_function("(() => { const i = document.querySelector('#groupScroll .photo-grid.single img.att-img'); return i && i.naturalWidth > 0; })()", timeout=8000)
        natural = pg.evaluate("document.querySelector('#groupScroll .photo-grid.single img.att-img').naturalWidth")
        check('A4 자동 최적화 이미지: 올라간 JPEG 이 1600×1200(긴 변 1600px) · 말풍선은 원본 blob 미리보기(4000px) 그대로',
              up_img.size == (1600, 1200) and up_img.format == 'JPEG' and natural == 4000,
              (up_img.size, up_img.format, natural))

        # ---------- A5. 「원본 화질로 올리기」 토글 → 압축 없이 원본 그대로 ----------
        payload_log['upload.simple'].clear()
        with pg.expect_file_chooser() as fc:
            pg.locator('#groupFoot .paperclip').click()
        fc.value.set_files(str(orig2))
        pg.wait_for_selector('#groupFoot .photo-chip', timeout=8000)
        pg.locator('#groupFoot .photo-opt-row .switch').click()
        pg.wait_for_function("document.querySelector('#groupFoot .photo-opt-row') && document.querySelector('#groupFoot .photo-opt-row').innerText.indexOf('원본 화질 업로드') >= 0", timeout=5000)
        tog = pg.evaluate("""({ ls: localStorage.getItem('wt_photo_orig_v1'), row: document.querySelector('#groupFoot .photo-opt-row').innerText.replace(/\\s+/g, ' '),
                            chip: document.querySelector('#groupFoot .photo-chip').innerText, checked: document.querySelector('#groupFoot .photo-orig-toggle').checked })""")
        check('A5 「원본 화질로 올리기」 켜기: 안내·칩 「자동 최적화」 해제 · localStorage wt_photo_orig_v1 = 1',
              tog['checked'] and tog['ls'] == '1' and '원본 화질 업로드' in tog['row'] and '자동 최적화' not in tog['chip'], tog)
        pg.locator('#groupFoot .send-btn').click()
        pg.wait_for_function("document.querySelectorAll('#groupScroll .photo-cell.is-local').length === 0", timeout=20000)
        pg.wait_for_function("(() => { const el = document.getElementById('uploadBadge'); return !el || el.classList.contains('hidden'); })()", timeout=10000)
        up2 = payload_log['upload.simple'][-1] if payload_log['upload.simple'] else {}
        check('A5 원본 화질 전송: 압축 없이 원본 바이트 그대로(이름·용량·mime 일치)',
              up2.get('name') == '사진_원본화질_시험.jpg' and up2.get('mime') == 'image/jpeg' and up2.get('bytes') == size_orig2,
              (up2, size_orig2))
        last_att = pg.evaluate("(() => { const rows = [...document.querySelectorAll('#groupScroll .msg-row')]; const c = rows[rows.length - 1].querySelector('.photo-cell'); return c ? c.getAttribute('data-att-id') : ''; })()")
        frow2 = row_by_att(last_att)
        check('A5 서버 저장 크기 = 원본 크기(자동 최적화 우회 확인)', int(frow2['size']) == size_orig2 and frow2['name'] == '사진_원본화질_시험.jpg', (frow2['size'], size_orig2))
        # 다시 끄고 기본값으로 — 사진을 하나 붙여 토글 행을 띄운 뒤 끈다(기본값 유지 확인은 다음 3장 묶음에서)
        with pg.expect_file_chooser() as fc:
            pg.locator('#groupFoot .paperclip').click()
        fc.value.set_files(str(batch[0][0]))
        pg.wait_for_selector('#groupFoot .photo-orig-toggle', state='attached', timeout=8000)
        pg.locator('#groupFoot .photo-opt-row .switch').click()
        pg.wait_for_function("localStorage.getItem('wt_photo_orig_v1') === '0'", timeout=5000)
        check('A5 토글 다시 끄기 → localStorage 0 · 안내 「사진 자동 최적화」로 복귀 (새로고침 전까지 유지)',
              pg.evaluate("localStorage.getItem('wt_photo_orig_v1')") == '0'
              and '사진 자동 최적화' in pg.inner_text('#groupFoot .photo-opt-row'))
        pg.locator('#groupFoot .photo-chip button[data-action="remove-group-file"]').click()
        pg.wait_for_function("document.querySelectorAll('#groupFoot .photo-chip').length === 0", timeout=5000)

        # ---------- A6. 사진 3장 묶음: 동시 3 병렬 업로드 + 낙관 그리드 ----------
        payload_log['upload.simple'].clear()
        with pg.expect_file_chooser() as fc:
            pg.locator('#groupFoot .paperclip').click()
        fc.value.set_files([str(b[0]) for b in batch])
        pg.wait_for_function("document.querySelectorAll('#groupFoot .photo-chip').length === 3", timeout=8000)
        check('A6 사진 3장 선택: 미리보기 칩 3개 + 토글 행 1개', pg.locator('#groupFoot .photo-chip').count() == 3 and pg.locator('#groupFoot .photo-opt-row').count() == 1)
        defer['actions'].add('upload.simple')
        pg.evaluate("window.__uploadDelayMs = 500; window.__uploadTimes = []; window.__watchOptimistic()")
        t0_batch = time.time()
        pg.locator('#groupFoot .send-btn').click()
        pg.wait_for_function('window.__optimisticMs > 0', timeout=5000)
        ob = pg.evaluate("""(() => { const rows = [...document.querySelectorAll('#groupScroll .msg-row')]; const g = rows[rows.length - 1].querySelector('.photo-grid'); return { cells: g ? g.querySelectorAll('.photo-cell').length : 0, local: g ? g.querySelectorAll('.photo-cell.is-local').length : 0, spins: g ? g.querySelectorAll('.photo-spin').length : 0, cls: g ? g.className : '' }; })()""")
        check('A6 전송 즉시 3장 그리드(2열 .photo-grid.grid) · 3칸 모두 로컬 미리보기+스피너 · < 1,000ms',
              ob['cells'] == 3 and ob['local'] == 3 and ob['spins'] == 3 and 'grid' in ob['cls'] and 'n5' not in ob['cls'] and pg.evaluate('window.__optimisticMs') < 1000, ob)
        concurrent = wait_held(pg, 3, ms=12000)
        check('A6 병렬 업로드: 3개 upload.simple 요청이 동시에 in-flight(동시 3, 첫 응답 전에 3건 도착)', concurrent, len(held))
        check('A6 3장 모두 사진 자동 최적화(.jpg·image/jpeg)',
              len(payload_log['upload.simple']) == 3 and all(u['mime'] == 'image/jpeg' and str(u['name']).endswith('.jpg') for u in payload_log['upload.simple']),
              payload_log['upload.simple'])
        for _ in range(3):
            release_one()
        defer['actions'].discard('upload.simple')
        pg.wait_for_function("document.querySelectorAll('#groupScroll .photo-cell.is-local').length === 0", timeout=20000)
        batch_ms = round((time.time() - t0_batch) * 1000)
        ut = pg.evaluate('window.__uploadTimes')
        up_phase_ms = round(max(e['res'] for e in ut if e['res']) - min(e['req'] for e in ut)) if len(ut) == 3 and all(e['res'] for e in ut) else -1
        overlap = bool(len(ut) == 3 and all(e['res'] for e in ut) and max(e['req'] for e in ut) < min(e['res'] for e in ut))
        TIMINGS['batch3_total_ms_with_500ms_fetch_delay'] = batch_ms
        TIMINGS['batch3_upload_phase_ms_3_parallel_with_500ms_delay'] = up_phase_ms
        TIMINGS['batch3_all3_in_flight_before_first_response'] = overlap
        TIMINGS['optimistic_batch3_ms'] = pg.evaluate('window.__optimisticMs')
        pg.evaluate('window.__uploadDelayMs = 0')
        batch_grid = pg.evaluate("""(() => { const rows = [...document.querySelectorAll('#groupScroll .msg-row')]; const g = rows[rows.length - 1].querySelector('.photo-grid'); const cells = [...g.querySelectorAll('.photo-cell')]; return { cells: cells.length, ids: cells.map(c => c.getAttribute('data-att-id')), blobs: cells.filter(c => { const i = c.querySelector('img.att-img'); return i && i.getAttribute('src').startsWith('blob:') && i.getAttribute('data-loaded') === '1'; }).length }; })()""")
        check('A6 지연 500ms × 3장: 3요청이 첫 응답 전에 모두 in-flight · 업로드 구간(최적화~완료) < 1,500ms(순차 지연 하한 1,500ms 보다 짧음) · 낙관 그리드 < 1,000ms',
              overlap and up_phase_ms > 0 and up_phase_ms < 1500 and TIMINGS['optimistic_batch3_ms'] < 1000,
              (overlap, up_phase_ms, batch_ms, TIMINGS['optimistic_batch3_ms'], ut))
        check('A6 3장 모두 서버 첨부로 교체 · blob 미리보기 유지 · 순서(1→2→3) 유지',
              batch_grid['cells'] == 3 and all(str(x).startswith('att') for x in batch_grid['ids']) and batch_grid['blobs'] == 3
              and [row_by_att(x)['name'] for x in batch_grid['ids']] == ['단체_사진_묶음_1.jpg', '단체_사진_묶음_2.jpg', '단체_사진_묶음_3.jpg'],
              (batch_grid, [row_by_att(x)['name'] for x in batch_grid['ids'] if x.startswith('att')]))

        # ---------- A7. 업로드 실패 → 사진 칸 실패 배지 + 다시 시도 ----------
        fail_once['upload.simple'] = 1
        with pg.expect_file_chooser() as fc:
            pg.locator('#groupFoot .paperclip').click()
        fc.value.set_files(str(retry_photo))
        pg.wait_for_selector('#groupFoot .photo-chip', timeout=8000)
        pg.locator('#groupFoot .send-btn').click()
        pg.wait_for_selector('#groupScroll .photo-cell.failed .photo-fail', timeout=15000)
        pg.wait_for_selector('#groupUploadProgress .up-error', timeout=8000)
        fail_state = pg.evaluate("""(() => { const err = document.querySelector('#groupUploadProgress .up-error'); const btn = document.querySelector('#groupUploadProgress [data-action="retry-upload"]'); const cell = document.querySelector('#groupScroll .photo-cell.failed'); return { err: err ? err.innerText : '', btn: btn ? btn.innerText : '', fail: cell ? cell.querySelector('.photo-fail').innerText : '' }; })()""")
        check('A7 업로드 실패: 사진 칸 「업로드 실패」 배지 + 진행 영역 오류 · 「남은 파일 다시 시도 (1개)」 버튼',
              fail_state['fail'] == '업로드 실패' and '멈췄어요' in fail_state['err'] and '남은 파일 다시 시도 (1개)' in fail_state['btn'], fail_state)
        pg.locator('#groupUploadProgress [data-action="retry-upload"]').click()
        pg.wait_for_function("document.querySelectorAll('#groupScroll .photo-cell.is-local, #groupScroll .photo-cell.failed').length === 0", timeout=20000)
        retry_cell = pg.evaluate("""(() => { const rows = [...document.querySelectorAll('#groupScroll .msg-row')]; const c = rows[rows.length - 1].querySelector('.photo-cell'); return { id: c ? c.getAttribute('data-att-id') : '', fail: !!c.querySelector('.photo-fail'), src: c.querySelector('img.att-img').getAttribute('src').slice(0, 5) }; })()""")
        check('A7 다시 시도 → 성공: 실패 배지 사라지고 서버 첨부로 교체 · 미리보기 유지',
              retry_cell['id'].startswith('att') and not retry_cell['fail'] and retry_cell['src'] == 'blob:' and row_by_att(retry_cell['id'])['name'] == '재시도_사진.jpg', retry_cell)
        check('A7 390px: 사진 그리드 여러 개 있어도 가로 넘침 0', overflow(pg)['doc'] <= 390, overflow(pg))

        # =====================================================================
        # B. 업무 대화방 — 단일 사진 + 4장 그리드 + 파일 카드 + 라이트박스(1/4)
        # =====================================================================
        payload_log['file.thumb'].clear(); payload_log['file.get'].clear()
        pg.locator('#tabBar button[data-view="tasks"]').click()
        pg.wait_for_selector('.task-item')
        pg.locator('.task-item', has_text='주일 현수막 시안 확인').click()
        pg.wait_for_selector('#chatScroll .bubble')
        pg.wait_for_function("document.querySelectorAll('#chatScroll img.att-img[data-loaded=\"1\"]').length === 5", timeout=20000)
        room = pg.evaluate("""(() => {
            const single = document.querySelector('#chatScroll .photo-grid.single');
            const grid = document.querySelector('#chatScroll .photo-grid.grid');
            const cells = grid ? [...grid.querySelectorAll('.photo-cell')] : [];
            const imgs = [...document.querySelectorAll('#chatScroll img.att-img')].map(i => i.getAttribute('src'));
            const docs = [...document.querySelectorAll('#chatScroll .att-file')].filter(e => !e.classList.contains('att-direct'));
            return { single: !!single, singleLoaded: single ? single.querySelectorAll('img.att-img[data-loaded="1"]').length : 0,
                     gridCells: cells.length, gridLoaded: cells.filter(c => c.querySelector('img.att-img[data-loaded="1"]')).length,
                     gridCols: grid ? getComputedStyle(grid).gridTemplateColumns.split(' ').length : 0,
                     docCards: docs.length, docText: docs.length ? docs[0].innerText.replace(/\\s+/g, ' ') : '',
                     srcs: imgs.map(s => (s || '').slice(0, 23)) };
        })()""")
        check('B1 업무 대화방: 지시 말풍선 1장 = 단일 사진(.photo-grid.single) 로드 · 댓글 4장 = 2열 그리드(.photo-grid.grid) 4칸 로드',
              room['single'] and room['singleLoaded'] == 1 and room['gridCells'] == 4 and room['gridLoaded'] == 4 and room['gridCols'] == 2, room)
        check('B1 문서 첨부(txt)는 기존 파일 카드(.att-file) 그대로',
              room['docCards'] == 1 and '시안_안내.txt' in room['docText'] and '받기' in room['docText'], room['docText'])
        check('B1 사진은 카톡형 썸네일(data:image/jpeg;base64,·file.thumb 512px) — 지시 사진·시안_1 썸네일 요청 확인',
              all(x.startswith('data:image/jpeg;base64,') for x in room['srcs'])
              and any(t['fileId'] == inst_att_id and t['sz'] == 512 for t in payload_log['file.thumb'])
              and any(t['fileId'] == c4_atts[0] and t['sz'] == 512 for t in payload_log['file.thumb']), room['srcs'])
        check('B1 썸네일 없는 4번째 시안: file.thumb(NO_THUMB) → file.get 원본 폴백으로 그대로 표시',
              c4_atts[3] in payload_log['file.get'] and any(t['fileId'] == c4_atts[3] for t in payload_log['file.thumb'])
              and pg.evaluate("(() => { const g = document.querySelector('#chatScroll .photo-grid.grid'); const c = g.querySelectorAll('.photo-cell')[3]; const i = c.querySelector('img.att-img'); return i ? i.getAttribute('src') : ''; })()") == c4_thumbs[3],
              (payload_log['file.get'], [t for t in payload_log['file.thumb'] if t['fileId'] == c4_atts[3]]))
        ovr = overflow(pg)
        check('B1 업무 대화방 390px: 가로 넘침 0', ovr['doc'] <= 390 and pg.evaluate("(() => { const el = document.getElementById('chatScroll'); return el.scrollWidth <= el.clientWidth + 1; })()"), ovr)

        # 스크린샷: 단일 + 4장 그리드가 한 화면에 보이도록 세로만 길게(390×1100)
        pg.set_viewport_size({'width': 390, 'height': 1100})
        pg.evaluate("document.getElementById('chatScroll').scrollTop = document.getElementById('chatScroll').scrollHeight;")
        hide_toast(pg)
        pg.wait_for_timeout(250)
        pg.screenshot(path=str(SHOTS / 'v173-chat-photo-bubble.png'))
        pg.set_viewport_size({'width': 390, 'height': 844})
        check('스크린샷 저장: v173-chat-photo-bubble.png', (SHOTS / 'v173-chat-photo-bubble.png').exists())

        # ---------- B2. 라이트박스 1/4 · 다음/이전 · 원본 저장 ----------
        payload_log['file.thumb'].clear()
        pg.locator('#chatScroll .photo-grid.grid .photo-cell').nth(1).click()
        pg.wait_for_selector('#lightbox:not(.hidden)')
        check('B2 4장 중 2번째 탭 → 라이트박스 「2/4」 · 파일명 시안_2.jpg · 이전/다음 표시',
              pg.inner_text('#lightboxCounter') == '2/4' and pg.inner_text('#lightboxTitle') == '시안_2.jpg'
              and pg.locator('#lightboxPrev').is_visible() and pg.locator('#lightboxNext').is_visible())
        pg.wait_for_function("document.getElementById('lightboxImg').getAttribute('data-loaded') === '1' && (document.getElementById('lightboxImg').getAttribute('src') || '').indexOf('data:image/jpeg') === 0", timeout=10000)
        check('B2 라이트박스: 큰 미리보기(file.thumb sz=1600) 요청 · 원본 저장/열기 버튼 사용 가능',
              any(t['fileId'] == c4_atts[1] and t['sz'] == 1600 for t in payload_log['file.thumb'])
              and pg.locator('#lightboxSave').is_enabled() and pg.locator('#lightboxOpen').is_enabled(),
              [t for t in payload_log['file.thumb'] if t['sz'] == 1600])
        pg.locator('#lightboxNext').click(); pg.locator('#lightboxNext').click()
        check('B2 다음 두 번 → 「4/4」', pg.inner_text('#lightboxCounter') == '4/4', pg.inner_text('#lightboxCounter'))
        pg.locator('#lightboxNext').click()
        check('B2 마지막에서 다음 → 첫 사진 「1/4」 순환', pg.inner_text('#lightboxCounter') == '1/4', pg.inner_text('#lightboxCounter'))
        pg.locator('#lightboxNext').click()
        pg.wait_for_function("document.getElementById('lightboxImg').getAttribute('data-loaded') === '1'", timeout=10000)
        hide_toast(pg)
        pg.screenshot(path=str(SHOTS / 'v173-photo-lightbox.png'))
        check('스크린샷 저장: v173-photo-lightbox.png', (SHOTS / 'v173-photo-lightbox.png').exists())

        # 원본 저장 → 다운로드(파일 이름 확인)
        dl_ok, dl_name = False, ''
        try:
            with pg.expect_download(timeout=8000) as dl_info:
                pg.locator('#lightboxSave').click()
            d = dl_info.value
            dl_name = d.suggested_filename
            dl_ok = dl_name == '시안_2.jpg'
        except Exception as e:  # noqa
            dl_name = 'ERR ' + str(e)[:120]
        check('B2 「원본 저장」 → 원본 파일 다운로드(파일명 시안_2.jpg)', dl_ok, dl_name)

        # 원본 열기 → 새 탭(blob:) 또는 라이트박스 원본 표시
        open_ok = False
        try:
            with c1.expect_page(timeout=5000) as pg_info:
                pg.locator('#lightboxOpen').click()
            np = pg_info.value
            open_ok = (np.url or '').startswith('blob:') or '원본 화질' in (pg.inner_text('#toast') if pg.is_visible('#toast') else '')
            try:
                np.close()
            except Exception:  # noqa
                pass
        except Exception:  # noqa
            open_ok = '원본' in (pg.inner_text('#toast') if pg.is_visible('#toast') else '')
        check('B2 「원본 열기」 → 새 탭(blob:)으로 원본 열기', open_ok, pg.is_visible('#toast') and pg.inner_text('#toast'))

        # 닫기 버튼(하단 「닫기」) → 라이트박스 닫힘
        pg.locator('#lightbox .lb-actions [data-action="close-lightbox"]').click()
        check('B2 「닫기」 버튼 → 라이트박스 닫힘', pg.locator('#lightbox.hidden').count() == 1)

        # ---------- B3. 업무 대화방에서 사진 1장 보내기 — 낙관 말풍선 → 업로드 완료 ----------
        defer['actions'].add('upload.simple')
        with pg.expect_file_chooser() as fc:
            pg.locator('#roomFoot .paperclip').click()
        fc.value.set_files(str(task_photo))
        pg.wait_for_selector('#roomFoot .photo-chip', timeout=8000)
        check('B3 업무 대화방 입력창: 사진 칩 + 「원본 화질로 올리기」 토글',
              pg.locator('#roomFoot .photo-chip').count() == 1 and pg.locator('#roomFoot .photo-opt-row').count() == 1)
        pg.evaluate('window.__watchOptimistic()')
        pg.locator('#roomFoot .send-btn').click()
        pg.wait_for_function('window.__optimisticMs > 0', timeout=5000)
        TIMINGS['optimistic_task_photo_ms'] = pg.evaluate('window.__optimisticMs')
        t_opt = pg.evaluate("""(() => { const rows = [...document.querySelectorAll('#chatScroll .msg-row')]; const last = rows[rows.length - 1]; const c = last.querySelector('.photo-cell.is-local'); const i = c ? c.querySelector('img.att-img') : null; return { local: !!c, blob: i ? (i.getAttribute('src') || '').slice(0, 5) : '', spin: last.querySelectorAll('.photo-spin').length }; })()""")
        check('B3 업무 대화방: 전송 즉시 낙관 사진 말풍선(blob 미리보기+스피너) < 1,000ms',
              t_opt['local'] and t_opt['blob'] == 'blob:' and t_opt['spin'] == 1 and TIMINGS['optimistic_task_photo_ms'] < 1000, (TIMINGS['optimistic_task_photo_ms'], t_opt))
        ok_held = wait_held(pg, 1)
        release_one()
        defer['actions'].discard('upload.simple')
        pg.wait_for_function("document.querySelectorAll('#chatScroll .photo-cell.is-local').length === 0", timeout=20000)
        t_done = pg.evaluate("""(() => { const rows = [...document.querySelectorAll('#chatScroll .msg-row')]; const last = rows[rows.length - 1]; const c = last.querySelector('.photo-cell'); const i = c.querySelector('img.att-img'); return { id: c.getAttribute('data-att-id'), blob: i.getAttribute('src').slice(0, 5), loaded: i.getAttribute('data-loaded') }; })()""")
        check('B3 업무 대화방 업로드 완료: 서버 첨부 교체 · blob 미리보기 유지',
              ok_held and t_done['id'].startswith('att') and t_done['blob'] == 'blob:' and t_done['loaded'] == '1' and int(row_by_att(t_done['id'])['size']) < size_task_photo, t_done)
        pg.wait_for_function("(() => { const el = document.getElementById('uploadBadge'); return !el || el.classList.contains('hidden'); })()", timeout=10000)
        check('B3 업무 대화방 390px: 가로 넘침 0', overflow(pg)['doc'] <= 390, overflow(pg))
        pg.locator('#overlay [data-action="close-overlay"]').click()
        pg.wait_for_selector('.task-item')
        check('A/B 콘솔·페이지 오류 0건', len(errors) == 0, errors[:5])
        c1.close()

        # =====================================================================
        # C. 데스크톱 1280×800 — 사진 말풍선·라이트박스 레이아웃
        # =====================================================================
        c2 = new_ctx(width=1280, height=800, mobile=False)
        dk = c2.new_page(); watch(dk, 'C')
        dk.set_default_timeout(30000)
        dk.goto(BASE + '#token=' + admin_token)
        dk.wait_for_selector('.rooms-view .room-item[data-room-id="group"]')
        dk.locator('.room-item[data-room-id="group"]').click()
        dk.wait_for_selector('#groupScroll .msg-row')
        dk.wait_for_function("document.querySelectorAll('#groupScroll img.att-img[data-loaded=\"1\"]').length >= 5", timeout=45000)
        dw = dk.evaluate("""(() => { const g = document.querySelector('#groupScroll .photo-grid.n5'); const r = g.getBoundingClientRect(); return { w: Math.round(r.width), doc: document.documentElement.scrollWidth, win: window.innerWidth }; })()""")
        check('C1 데스크톱 1280: 사진 그리드가 말풍선 안에 단정한 폭(≤260px) · 가로 넘침 없음',
              dw['w'] <= 260 and dw['doc'] <= 1280, dw)
        dk.locator('#groupScroll .photo-grid.n5 .photo-cell').nth(0).click()
        dk.wait_for_selector('#lightbox:not(.hidden)')
        dk.wait_for_function("document.getElementById('lightboxImg').getAttribute('data-loaded') === '1'", timeout=10000)
        lbd = dk.evaluate("""(() => { const i = document.getElementById('lightboxImg').getBoundingClientRect(); const a = document.querySelector('#lightbox .lb-actions').getBoundingClientRect(); return { imgW: Math.round(i.width), imgH: Math.round(i.height), actionsBottom: Math.round(a.bottom), winH: window.innerHeight }; })()""")
        check('C1 데스크톱 1280 라이트박스: 사진 크게 표시 · 버튼 영역 화면 안', lbd['imgW'] > 300 and lbd['actionsBottom'] <= lbd['winH'] + 1, lbd)
        dk.keyboard.press('Escape')
        check('C1 데스크톱 Esc 닫기 · 콘솔·페이지 오류 0건', dk.locator('#lightbox.hidden').count() == 1 and len(errors) == 0, errors[:3])
        c2.close()

        browser.close()

    passed = sum(1 for c in CHECKS if c['ok'])
    failed = len(CHECKS) - passed
    report = {'passed': passed, 'failed': failed, 'total': len(CHECKS), 'checks': CHECKS, 'timings_ms': TIMINGS}
    (ROOT / 'tests' / 'v173_ui_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print('\n[타이밍·용량]', json.dumps(TIMINGS, ensure_ascii=False))
    print(f'\n=== v1.7.4 UI 결과: {passed}/{len(CHECKS)} 통과, 실패 {failed} ===')
    try:
        server.shutdown()
    except Exception:  # noqa
        pass
    return 0 if failed == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
