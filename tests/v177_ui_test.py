#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v1.8.1 UI 검증 — 윈도우 탐색기 1클릭 열기(isgnas://) · 1회 연결 도우미 다운로드 · 연결 해제.

 · PC 1280×800 (공통 기본값 \\\\192.168.0.43):
    NAS ↗ → PC 내부 접속망 시트 — 「윈도우 탐색기로 열기 ↗」 앵커(href=isgnas://open/?path=%5C%5C192.168.0.43)가
    시트 폭을 채우는 큰 노란 버튼(높이 ≥44 · 글자 ≥15px)이고, 「경로 복사·.bat·Win+R」 보조 상자보다 앞에 있다 ·
    클릭 → 토스트(탐색기로 여는 중…) · 페이지 이동·JS 오류 없음 ·
    「1회 연결 도우미 다운로드」 → SeongsanNAS_Setup.cmd 다운로드(내용: ASCII · HKCU · URL Protocol · base64→open_nas.ps1 · 교회 IP 없음) ·
    「연결 해제」 → SeongsanNAS_Uninstall.cmd 다운로드(reg delete HKCU · rmdir SeongsanNAS) · 기존 경로 복사·.bat·Win+R·루트 안내 유지
 · PC 1280×800 (한글 공유폴더 \\\\192.168.0.43\\교회자료 · 공백 폴더 \\\\192.168.0.43\\공유 폴더):
    href=isgnas://open/?path=%5C%5C192.168.0.43%5C%EA%B5%90%ED%9A%8C%EC%9E%90%EB%A3%8C / …%5C%EA%B3%B5%EC%9C%A0%20%ED%8F%B4%EB%8D%94
 · PC 주소가 http(s) 웹 주소일 때는 기존 「열기 ↗」(window.open) 그대로 — isgnas 앵커 없음
 · 모바일 390×844: NAS ↗ → 휴대폰 접속(http://iseongsan7.ipdisk.co.kr) 시트 그대로 · 「열기 ↗」 window.open · isgnas 앵커 없음 ·
    PC 탭으로 전환하면 1클릭 버튼 표시 · 가로 넘침 없음
 · 스크린샷: downloads/church-task-talk/v177-pc-nas-oneclick.png · v177-pc-korean-share.png · v177-mobile-pc-oneclick.png

사용: python3 tests/v177_ui_test.py
결과: tests/v177_ui_report.json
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

from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
SHOTS = pathlib.Path('/workspace/downloads/church-task-talk')
SHOTS.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT / 'tests'))
import run_tests as T  # noqa: E402

PORT = 8777
API_URL = 'http://127.0.0.1:%d/api/exec' % PORT
BASE = 'http://127.0.0.1:%d/' % PORT

CHECKS = []
TIMINGS = {}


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


def main():
    # ---------- 정적 파일 검사 ----------
    html_text = (ROOT / 'index.html').read_text(encoding='utf-8')
    sw_text = (ROOT / 'sw.js').read_text(encoding='utf-8')
    app_text = (ROOT / 'app.js').read_text(encoding='utf-8')
    css_text = (ROOT / 'styles.css').read_text(encoding='utf-8')
    check('index.html: ?v=1.8.1 자산·앱 v1.8.1',
          'app.js?v=1.8.1' in html_text and 'styles.css?v=1.8.1' in html_text and 'manifest.json?v=1.8.1' in html_text and '앱 v1.8.1' in html_text)
    check('sw.js: v16 캐시·SW_VERSION 1.8.1·?v=1.8.1 셸·wt-auth-v1·wt-thumb-v1 보존',
          "CACHE_NAME = 'church-task-talk-v19'" in sw_text and "SW_VERSION = '1.8.1'" in sw_text and './app.js?v=1.8.1' in sw_text
          and "AUTH_CACHE_NAME = 'wt-auth-v1'" in sw_text and "THUMB_CACHE_NAME = 'wt-thumb-v1'" in sw_text)
    check('app.js: v1.8.1 isgnas 1클릭·1회 연결 도우미 함수·액션',
          "var APP_VERSION = '1.8.1'" in app_text and 'function nasIsgnasUri' in app_text and 'function nasOpenPs1Script' in app_text
          and 'function buildNasSetupCmd' in app_text and 'function buildNasUninstallCmd' in app_text
          and "case 'open-nas-pc-proto'" in app_text and "case 'download-nas-setup'" in app_text and "case 'download-nas-uninstall'" in app_text)
    check('styles.css: v1.8.1 1클릭 버튼 스타일', '.nas-oneclick-btn' in css_text and '.nas-oneclick-box' in css_text and '.nas-allow-note' in css_text)

    server = start_server()
    env = T.Env()
    T.set_kst(env, datetime.fromisoformat('2026-12-30T10:00:00+09:00'))
    env.ctx.eval('__driveItem("folder", "인천성산교회 행정 파일 공용", ""); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_NAME", "정광연"); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_ROLE", "목사");')
    env.fn('firstSetup')
    ta = json.loads(env.fn('showSetupInfo'))['adminInviteUrl'].split('#token=')[1]
    env.ok('sync', ta)

    p1 = env.ok('member.add', ta, name='이교역', role='전도사', group='pastor')['member']
    p2 = env.ok('member.add', ta, name='박교역', role='목사', group='pastor')['member']
    tp1, ip1 = p1['token'], p1['id']
    tp2, ip2 = p2['token'], p2['id']

    # 공통 기본값: 루트 UNC \\192.168.0.43 + 휴대폰 http(s) 주소 (사용자가 준 실제 값)
    env.ok('settings.update', ta, nasDefaultPcPath='\\\\192.168.0.43', nasDefaultMobileFtpUrl='http://iseongsan7.ipdisk.co.kr')
    # 박교역: 한글 공유폴더 \\192.168.0.43\교회자료
    env.ok('admin.member.nas.update', ta, memberId=ip2, nasPcPath='\\\\192.168.0.43\\교회자료')
    env.ok('group.post', ta, body='NAS 1클릭 연결 안내를 확인해 주세요.', clientMsgId='v177-seed-1')

    errors = []
    req_log = []

    def api_handler(route):
        req = route.request
        body = json.loads(req.post_data or '{}')
        action = body.pop('action', '')
        token = body.pop('token', None)
        req_log.append(action)
        out = env.call_raw(action, token, **body)
        route.fulfill(status=200, content_type='application/json; charset=utf-8', body=json.dumps(out, ensure_ascii=False))

    def watch(page, tag):
        page.on('pageerror', lambda e: errors.append(f'{tag} pageerror: {e}'))
        page.on('console', lambda m: errors.append(f'{tag} console.error: {m.text}') if m.type == 'error' else None)

    def new_ctx(browser, width, height, mobile):
        ctx = browser.new_context(viewport={'width': width, 'height': height}, device_scale_factor=2, locale='ko-KR',
                                  timezone_id='Asia/Seoul', is_mobile=mobile, has_touch=mobile, accept_downloads=True)
        ctx.route('**/api/exec', api_handler)
        init = ("try{localStorage.setItem('wt_api_v1', '%s');}catch(e){}" % API_URL +
                "window.__opened=[]; window.__copied=[]; (function(){var o=window.open; window.open=function(u){ window.__opened.push(String(u)); try{return o.apply(window, arguments);}catch(e){} };"
                " try{ navigator.clipboard.writeText = function(t){ window.__copied.push(String(t)); return Promise.resolve(); }; }catch(e1){"
                "  try{ Object.defineProperty(navigator,'clipboard',{value:{writeText:function(t){window.__copied.push(String(t)); return Promise.resolve();}}, configurable:true}); }catch(e2){}"
                " } })();")
        ctx.add_init_script(init)
        return ctx

    def sync_open_ms(page, selector, cond_js):
        js = "(function(a){ var el = document.querySelector(a.sel); if (!el) return {ms: -1, open: false}; var t0 = performance.now(); el.click(); var end = performance.now(); var open = false; try { open = !!eval(a.cond); } catch(e) {} return {ms: Math.round((end - t0) * 10) / 10, open: open}; })(%s)" % json.dumps({'sel': selector, 'cond': cond_js})
        return page.evaluate(js)

    def read_download(dl, page):
        p = dl.path()
        raw = pathlib.Path(p).read_bytes() if p else b''
        return raw

    def setup_payload_to_ps1(cmd_text):
        lines = cmd_text.split('\r\n')
        in_block = False
        b64 = []
        for l in lines:
            if l == '(':
                in_block = True
                continue
            if in_block:
                if l == ') > "%DIR%\\payload.b64"':
                    break
                if l.startswith('echo '):
                    b64.append(l[5:])
        return base64.b64decode(''.join(b64)).decode('ascii')

    with sync_playwright() as pw:
        browser = pw.chromium.launch()

        # =========================================================
        # A. PC 1280×800 — 공통 기본값 \\192.168.0.43 · 1클릭 열기 · 도우미 다운로드
        # =========================================================
        c1 = new_ctx(browser, 1280, 800, False)
        pc = c1.new_page(); watch(pc, 'pc-root')
        pc.set_default_timeout(30000)
        pc.goto(BASE + '#token=' + tp1)
        pc.wait_for_selector('.rooms-view .room-item[data-room-id="group"]')
        check('PC 1280: 상단 v1.8.1 · 헤더 NAS ↗ 표시', pc.inner_text('#topbarVer').strip() == 'v1.8.1' and pc.is_visible('#topBarNas'), pc.inner_text('#topBar'))

        op = sync_open_ms(pc, '#topBarNas', "document.getElementById('nasPcPanel')")
        TIMINGS['pc_modal_open_ms'] = op['ms']
        pc.wait_for_selector('#nasPcPanel')
        check('PC: NAS ↗ 클릭 → PC 내부 접속망 시트 즉시 열림(<100ms)', op['open'] and op['ms'] < 100, op)

        btn = pc.evaluate("""(() => {
            var el = document.getElementById('nasPcOpenBtn');
            if (!el) return null;
            var r = el.getBoundingClientRect();
            var cs = getComputedStyle(el);
            var panel = document.getElementById('nasPcPanel').getBoundingClientRect();
            var fb = document.getElementById('nasPcFallbackBox');
            return { tag: el.tagName, href: el.getAttribute('href'), action: el.getAttribute('data-action'), text: el.textContent.trim(),
                     h: Math.round(r.height), w: Math.round(r.width), panelW: Math.round(panel.width), bg: cs.backgroundColor,
                     fs: parseFloat(cs.fontSize), fw: Number(cs.fontWeight), color: cs.color,
                     beforeFallback: !!(fb && (el.compareDocumentPosition(fb) & Node.DOCUMENT_POSITION_FOLLOWING)),
                     copyBtn: !!document.getElementById('nasPcCopyBtn'), batBtn: !!document.getElementById('nasPcBatCopyBtn') };
        })()""")
        check('PC 시트: 「윈도우 탐색기로 열기 ↗」 앵커(#nasPcOpenBtn) · href=isgnas://open/?path=%5C%5C192.168.0.43',
              btn and btn['tag'] == 'A' and btn['href'] == 'isgnas://open/?path=%5C%5C192.168.0.43'
              and btn['action'] == 'open-nas-pc-proto' and '윈도우 탐색기로 열기' in btn['text'], btn)
        check('PC 시트: 1클릭 버튼이 눈에 띄는 큰 노란 버튼(높이 ≥44px · 글자 ≥15px · 굵게 · 시트 폭 꽉 채움 · 노란 배경 #FEE500)',
              btn and btn['h'] >= 44 and btn['fs'] >= 15 and btn['fw'] >= 700 and btn['w'] >= btn['panelW'] * 0.9
              and btn['bg'] == 'rgb(254, 229, 0)', btn)
        check('PC 시트: 1클릭 버튼이 보조 수단(경로 복사 · .bat · Win+R 상자)보다 먼저 — 주 버튼으로 돋보임',
              btn and btn['beforeFallback'] and btn['copyBtn'] and btn['batBtn'], btn)
        pc_txt = pc.inner_text('#nasPcPanel')
        check('PC 시트: 경로 표시(\\192.168.0.43 · 공통 기본값) 그대로',
              pc.inner_text('#nasPcPathText') == '\\\\192.168.0.43' and '공통 기본값' in pc_txt, pc_txt[:200])
        check('PC 시트: 2줄 안내 — 「처음 딱 1번만 「1회 연결 도우미」를 실행하면…」 · 「관리자 권한 불필요 · 비밀번호 저장 없음」',
              '처음 딱 1번만' in pc.inner_text('#nasPcOneclickNote') and '1회 연결 도우미' in pc.inner_text('#nasPcOneclickNote')
              and '관리자 권한 불필요 · 비밀번호 저장 없음' in pc.inner_text('#nasPcOneclickNote'), pc.inner_text('#nasPcOneclickNote'))
        check('PC 시트: 「1회 연결 도우미 다운로드」 버튼 · 「연결 해제」 버튼 표시',
              pc.is_visible('#nasSetupDownloadBtn') and '1회 연결 도우미 다운로드' in pc.inner_text('#nasSetupDownloadBtn')
              and pc.is_visible('#nasUninstallDownloadBtn') and pc.inner_text('#nasUninstallDownloadBtn').strip() == '연결 해제')
        check('PC 시트: 브라우저 첫 클릭 안내 — 「처음 클릭할 때 뜨는 브라우저 창에서 「항상 허용」을 체크하면…」',
              '처음 클릭할 때 뜨는 브라우저 창에서' in pc.inner_text('#nasProtoAllowNote')
              and '항상 허용' in pc.inner_text('#nasProtoAllowNote') and pc.is_visible('#nasProtoAllowNote'), pc.inner_text('#nasProtoAllowNote'))
        check('PC 시트: 기존 보조 수단 유지 — 경로 복사 · .bat 연결 명령 복사 · Win + R 안내 · 루트 안내',
              pc.locator('#nasPcCopyBtn').count() == 1 and pc.locator('#nasPcBatCopyBtn').count() == 1
              and 'Win + R' in pc_txt and '공유 폴더 목록' in pc_txt and pc.locator('#nasPcRootNote').count() == 1, pc_txt[-400:])

        # 1클릭 버튼 클릭 → isgnas:// 앵커 이동(헤드리스에서는 이동 없음) · 토스트 · JS 오류 없음
        pc.evaluate("document.getElementById('toast').textContent=''; document.getElementById('toast').classList.add('hidden');")
        err_before = len(errors)
        pc.locator('#nasPcOpenBtn').click()
        pc.wait_for_function("document.getElementById('toast').innerText.includes('탐색기로 여는 중')", timeout=3000)
        check('「윈도우 탐색기로 열기 ↗」 클릭: 토스트 「탐색기로 여는 중…」 · 페이지 이동 없음 · JS 오류 없음',
              '탐색기로 여는 중' in pc.inner_text('#toast') and pc.url.startswith(BASE) and len(errors) == err_before,
              (pc.inner_text('#toast'), pc.url, errors[err_before:]))

        # 1회 연결 도우미 다운로드
        pc.evaluate("document.getElementById('toast').textContent=''; document.getElementById('toast').classList.add('hidden');")
        with pc.expect_download(timeout=10000) as di:
            pc.locator('#nasSetupDownloadBtn').click()
        dl_setup = di.value
        setup_name = dl_setup.suggested_filename
        setup_bytes = read_download(dl_setup, pc)
        setup_text = setup_bytes.decode('ascii', errors='replace')
        TIMINGS['setup_download_bytes'] = len(setup_bytes)
        pc.wait_for_function("document.getElementById('toast').innerText.includes('SeongsanNAS_Setup.cmd')", timeout=3000)
        check('「1회 연결 도우미 다운로드」 → SeongsanNAS_Setup.cmd 다운로드 · 토스트 안내',
              setup_name == 'SeongsanNAS_Setup.cmd' and len(setup_bytes) > 2000 and 'SeongsanNAS_Setup.cmd' in pc.inner_text('#toast'),
              (setup_name, len(setup_bytes), pc.inner_text('#toast')))
        check('Setup.cmd 내용: 순수 ASCII · CRLF · @echo off',
              all(b < 128 for b in setup_bytes) and b'\r\n' in setup_bytes and setup_text.startswith('@echo off\r\n'))
        check('Setup.cmd: HKCU\\Software\\Classes\\isgnas · "URL Protocol" · URL:Seongsan NAS Explorer Launcher · shell\\open\\command',
              'HKCU\\Software\\Classes\\isgnas' in setup_text and '"URL Protocol" /t REG_SZ' in setup_text
              and 'URL:Seongsan NAS Explorer Launcher' in setup_text and 'shell\\open\\command' in setup_text)
        check('Setup.cmd: 관리자 권한(HKLM·runas·UAC) 없음 · 비밀번호 저장(cmdkey·net use·savecred) 없음 · 교회 IP 하드코딩 없음',
              'HKLM' not in setup_text and 'runas' not in setup_text.lower() and 'cmdkey' not in setup_text
              and 'net use' not in setup_text and '192.168' not in setup_text and 'iseongsan' not in setup_text)
        setup_ps1 = setup_payload_to_ps1(setup_text)
        check('Setup.cmd: base64 페이로드 → open_nas.ps1 — isgnas://open/?path= · isgnas://open?path= 둘 다 허용 · UNC 정규식 · explorer.exe 실행',
              "$u -notmatch '^isgnas://open/?\\?([^#]*&)?path='" in setup_ps1 and 'UnescapeDataString' in setup_ps1
              and '^\\\\\\\\[A-Za-z0-9._-]+' in setup_ps1 and "Join-Path $env:SystemRoot 'explorer.exe'" in setup_ps1
              and 'System.Diagnostics.ProcessStartInfo' in setup_ps1 and 'Invoke-Expression' not in setup_ps1)

        # 연결 해제 다운로드
        pc.evaluate("document.getElementById('toast').textContent=''; document.getElementById('toast').classList.add('hidden');")
        with pc.expect_download(timeout=10000) as di2:
            pc.locator('#nasUninstallDownloadBtn').click()
        dl_un = di2.value
        un_name = dl_un.suggested_filename
        un_text = read_download(dl_un, pc).decode('ascii', errors='replace')
        check('「연결 해제」 → SeongsanNAS_Uninstall.cmd 다운로드 · reg delete HKCU\\Software\\Classes\\isgnas · rmdir %LOCALAPPDATA%\\SeongsanNAS',
              un_name == 'SeongsanNAS_Uninstall.cmd' and 'reg delete "HKCU\\Software\\Classes\\isgnas" /f' in un_text
              and 'rmdir /s /q "%LOCALAPPDATA%\\SeongsanNAS"' in un_text and 'HKLM' not in un_text)

        # 보조 수단 그대로 동작 — 경로 복사 · .bat 연결 명령 복사
        pc.evaluate('window.__copied=[];')
        pc.locator('#nasPcCopyBtn').click()
        pc.wait_for_function("document.getElementById('toast').innerText.includes('PC 내부 접속망 경로를 복사했어요.')", timeout=3000)
        copied = pc.evaluate('window.__copied')
        check('보조: 경로 복사 → 클립보드 \\192.168.0.43', copied and copied[-1] == '\\\\192.168.0.43', copied)
        pc.evaluate('window.__copied=[];')
        pc.locator('#nasPcBatCopyBtn').click()
        pc.wait_for_function("document.getElementById('toast').innerText.includes('Windows 연결 명령을 복사했어요.')", timeout=3000)
        bat = (pc.evaluate('window.__copied') or [''])[-1]
        check('보조: .bat 연결 명령 복사 — net use "\\\\192.168.0.43" * · start "" "\\\\192.168.0.43" · 비밀번호 없음',
              'net use "\\\\192.168.0.43" *' in bat and 'start "" "\\\\192.168.0.43"' in bat and 'pass' not in bat.lower(), bat)

        pc.evaluate("var t=document.getElementById('toast'); if(t){t.classList.add('hidden'); t.textContent='';}")
        pc.wait_for_timeout(150)
        pc.screenshot(path=str(SHOTS / 'v177-pc-nas-oneclick.png'))
        check('스크린샷 저장: v177-pc-nas-oneclick.png', (SHOTS / 'v177-pc-nas-oneclick.png').exists())
        pc.locator('#sheetWrap .sheet-title [data-action="close-sheet"]').click()
        pc.wait_for_function("document.getElementById('sheetWrap').classList.contains('hidden')", timeout=3000)
        c1.close()

        # =========================================================
        # B. PC 1280×800 — 한글 공유폴더 · 공백 폴더 · http 웹 주소(기존 열기 ↗)
        # =========================================================
        c2 = new_ctx(browser, 1280, 800, False)
        pc2 = c2.new_page(); watch(pc2, 'pc-korean')
        pc2.set_default_timeout(30000)
        pc2.goto(BASE + '#token=' + tp2)
        pc2.wait_for_selector('.rooms-view .room-item[data-room-id="group"]')
        pc2.locator('#topBarNas').click()
        pc2.wait_for_selector('#nasPcPanel')
        href_kor = pc2.get_attribute('#nasPcOpenBtn', 'href')
        check('한글 공유폴더 \\\\192.168.0.43\\교회자료 → href=isgnas://open/?path=%5C%5C192.168.0.43%5C%EA%B5%90%ED%9A%8C%EC%9E%90%EB%A3%8C',
              href_kor == 'isgnas://open/?path=%5C%5C192.168.0.43%5C%EA%B5%90%ED%9A%8C%EC%9E%90%EB%A3%8C', href_kor)
        check('한글 공유폴더: 경로 표시 그대로 · 개인 지정 배지 · 다운로드 버튼 표시',
              pc2.inner_text('#nasPcPathText') == '\\\\192.168.0.43\\교회자료' and '개인 지정' in pc2.inner_text('#nasPcPanel')
              and pc2.is_visible('#nasSetupDownloadBtn'), pc2.inner_text('#nasPcPanel')[:200])
        pc2.evaluate("var t=document.getElementById('toast'); if(t){t.classList.add('hidden'); t.textContent='';}")
        pc2.wait_for_timeout(120)
        pc2.screenshot(path=str(SHOTS / 'v177-pc-korean-share.png'))
        check('스크린샷 저장: v177-pc-korean-share.png', (SHOTS / 'v177-pc-korean-share.png').exists())
        pc2.locator('#sheetWrap .sheet-title [data-action="close-sheet"]').click()
        pc2.wait_for_function("document.getElementById('sheetWrap').classList.contains('hidden')", timeout=3000)

        # 공백 폴더 \\192.168.0.43\공유 폴더 → %20
        env.ok('admin.member.nas.update', ta, memberId=ip2, nasPcPath='\\\\192.168.0.43\\공유 폴더')
        pc2.reload()
        pc2.wait_for_selector('.rooms-view .room-item[data-room-id="group"]')
        pc2.locator('#topBarNas').click()
        pc2.wait_for_selector('#nasPcPanel')
        href_space = pc2.get_attribute('#nasPcOpenBtn', 'href')
        check('공백 폴더 \\\\192.168.0.43\\공유 폴더 → href=isgnas://open/?path=%5C%5C192.168.0.43%5C%EA%B3%B5%EC%9C%A0%20%ED%8F%B4%EB%8D%94',
              href_space == 'isgnas://open/?path=%5C%5C192.168.0.43%5C%EA%B3%B5%EC%9C%A0%20%ED%8F%B4%EB%8D%94', href_space)
        pc2.locator('#sheetWrap .sheet-title [data-action="close-sheet"]').click()
        pc2.wait_for_function("document.getElementById('sheetWrap').classList.contains('hidden')", timeout=3000)

        # PC 주소가 http(s) 웹 주소면 기존 「열기 ↗」 (window.open) 그대로 — isgnas 앵커 없음
        env.ok('admin.member.nas.update', ta, memberId=ip2, nasPcPath='http://192.168.0.40:8000/')
        pc2.reload()
        pc2.wait_for_selector('.rooms-view .room-item[data-room-id="group"]')
        pc2.locator('#topBarNas').click()
        pc2.wait_for_selector('#nasPcPanel')
        web_btn = pc2.evaluate("(() => { var el = document.getElementById('nasPcOpenBtn'); return { tag: el.tagName, action: el.getAttribute('data-action'), href: el.getAttribute('href'), text: el.innerText.trim() }; })()")
        check('PC 주소=http(s) 웹 주소: 기존 「열기 ↗」 버튼(open-nas-pc-url · isgnas 앵커 없음 · 1회 연결 도우미 버튼 없음)',
              web_btn['tag'] == 'BUTTON' and web_btn['action'] == 'open-nas-pc-url' and web_btn['href'] is None
              and '열기 ↗' in web_btn['text'] and pc2.locator('#nasSetupDownloadBtn').count() == 0
              and pc2.locator('a[href^="isgnas:"]').count() == 0, web_btn)
        pc2.evaluate('window.__opened=[];')
        pc2.locator('#nasPcOpenBtn').click()
        opened = pc2.evaluate('window.__opened')
        check('PC 웹 주소 「열기 ↗」: window.open(http://192.168.0.40:8000/, 새 창) 그대로',
              opened and opened[-1] == 'http://192.168.0.40:8000/', opened)
        pc2.locator('#sheetWrap .sheet-title [data-action="close-sheet"]').click()
        pc2.wait_for_function("document.getElementById('sheetWrap').classList.contains('hidden')", timeout=3000)
        c2.close()

        # =========================================================
        # C. 모바일 390×844 — 휴대폰 접속(http) 시트 그대로 · PC 탭에 1클릭 버튼
        # =========================================================
        c3 = new_ctx(browser, 390, 844, True)
        mob = c3.new_page(); watch(mob, 'mobile')
        mob.set_default_timeout(30000)
        mob.goto(BASE + '#token=' + tp1)
        mob.wait_for_selector('.rooms-view .room-item[data-room-id="group"]')
        check('모바일 390: 상단 v1.8.1 · 헤더 NAS ↗ 표시', mob.inner_text('#topbarVer').strip() == 'v1.8.1' and mob.is_visible('#topBarNas'))
        op = sync_open_ms(mob, '#topBarNas', "document.getElementById('nasMobilePanel')")
        TIMINGS['mobile_modal_open_ms'] = op['ms']
        mob.wait_for_selector('#nasMobilePanel')
        check('모바일: NAS ↗ 클릭 → 휴대폰 접속 시트 즉시 열림(<100ms)', op['open'] and op['ms'] < 100, op)
        m_txt = mob.inner_text('#nasMobilePanel')
        check('모바일: http://iseongsan7.ipdisk.co.kr · 「열기 ↗」 버튼 · isgnas 앵커 없음(휴대폰 화면 그대로)',
              mob.inner_text('#nasMobileUrlText') == 'http://iseongsan7.ipdisk.co.kr' and mob.locator('#nasMobileOpenBtn').count() == 1
              and mob.locator('a[href^="isgnas:"]').count() == 0 and 'isgnas' not in m_txt, m_txt[:200])
        mob.evaluate('window.__opened=[];')
        mob.locator('#nasMobileOpenBtn').click()
        opened_m = mob.evaluate('window.__opened')
        check('모바일 「열기 ↗」: window.open(http://iseongsan7.ipdisk.co.kr, 새 창) 그대로',
              opened_m and opened_m[-1] == 'http://iseongsan7.ipdisk.co.kr', opened_m)
        # PC 탭으로 전환 → 1클릭 버튼
        mob.locator('#nasViewToggle').click()
        mob.wait_for_selector('#nasPcPanel')
        mob_href = mob.get_attribute('#nasPcOpenBtn', 'href')
        ov = mob.evaluate("({doc: document.documentElement.scrollWidth, sheet: document.getElementById('sheet').scrollWidth, sc: document.getElementById('sheet').clientWidth})")
        check('모바일 PC 탭: 「윈도우 탐색기로 열기 ↗」 앵커(href=isgnas://open/?path=%5C%5C192.168.0.43) · 다운로드 버튼 · 가로 넘침 없음',
              mob_href == 'isgnas://open/?path=%5C%5C192.168.0.43' and mob.is_visible('#nasSetupDownloadBtn')
              and ov['doc'] <= 390 and ov['sheet'] <= ov['sc'] + 1, (mob_href, ov))
        mob.evaluate("var t=document.getElementById('toast'); if(t){t.classList.add('hidden'); t.textContent='';}")
        mob.wait_for_timeout(120)
        mob.screenshot(path=str(SHOTS / 'v177-mobile-pc-oneclick.png'))
        check('스크린샷 저장: v177-mobile-pc-oneclick.png', (SHOTS / 'v177-mobile-pc-oneclick.png').exists())
        mob.locator('#sheetWrap .sheet-title [data-action="close-sheet"]').click()
        mob.wait_for_function("document.getElementById('sheetWrap').classList.contains('hidden')", timeout=3000)
        c3.close()

        browser.close()

    server.shutdown()
    check('콘솔·페이지 오류 0건', len(errors) == 0, errors[:6])
    check('모달 열기 지연 <100ms (PC·모바일)', TIMINGS.get('pc_modal_open_ms', 9999) < 100 and TIMINGS.get('mobile_modal_open_ms', 9999) < 100, TIMINGS)
    write_actions = [a for a in req_log if a not in ('sync', 'rooms.list', 'upload.list', 'ping', 'calendar.list', 'notice.list', 'task.list', 'group.poll', 'group.get', 'task.poll', 'file.thumbs', 'backup.manifest')]
    check('읽기 전용 UI 시험 — 쓰기 API 호출 0(설정 저장·업무 생성 등 없음)', len(write_actions) == 0, write_actions[:6])

    passed = sum(1 for c in CHECKS if c['ok'])
    failed = len(CHECKS) - passed
    report = {'passed': passed, 'failed': failed, 'total': len(CHECKS), 'checks': CHECKS, 'timings_ms': TIMINGS}
    (ROOT / 'tests' / 'v177_ui_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print('\n[타이밍 ms] ' + json.dumps(TIMINGS, ensure_ascii=False))
    print(f'\n=== v1.8.1 UI 결과: {passed}/{len(CHECKS)} 통과, 실패 {failed} ===')
    return 0 if failed == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
