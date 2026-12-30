#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v1.7.6 UI 검증 — NAS 루트 UNC(\\\\192.168.0.43) · 휴대폰 http(s) 주소(http://iseongsan7.ipdisk.co.kr).
 · PC 1280×800: NAS ↗ → PC 내부 접속망 시트에 루트 UNC \\\\192.168.0.43 표시 · 경로 복사 · .bat 연결 명령 · Win+R 안내 · 루트 안내
 · 모바일 390×844: NAS ↗ → 휴대폰 접속 시트에 http://iseongsan7.ipdisk.co.kr · 주소 복사 · 「열기 ↗」 window.open · FTP 앱 안내(ftp://host · 포트 21)
 · ftp:// 값은 기존 4행 복사 + 「FTP 앱으로 열기」 그대로
 · 설정 → 내 NAS 접속 설정: 루트 UNC·http 직접 입력·저장·덮어쓰기 · 잘못된 값은 인라인 오류(#myNasError) + 토스트 + 서버 요청 없음
 · 관리자: 멤버별 편집(루트 UNC·http · 인라인 오류) · 자료 폴더·시스템 정보 공통 기본값(루트 UNC·http · 인라인 오류)
 · 공통 기본값만 있는 멤버: PC 루트 UNC · 모바일 http + 「열기 ↗」
 · 스크린샷: downloads/church-task-talk/v176-pc-root-unc-modal.png · v176-mobile-http-modal.png · v176-settings-inline-error.png

사용: python3 tests/v176_ui_test.py
결과: tests/v176_ui_report.json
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

PORT = 8776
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
    check('index.html: ?v=1.7.8 자산·앱 v1.7.8',
          'app.js?v=1.7.8' in html_text and 'styles.css?v=1.7.8' in html_text and 'manifest.json?v=1.7.8' in html_text and '앱 v1.7.8' in html_text)
    check('sw.js: v14 캐시·SW_VERSION 1.7.8·?v=1.7.8 셸·wt-auth-v1·wt-thumb-v1 보존',
          "CACHE_NAME = 'church-task-talk-v16'" in sw_text and "SW_VERSION = '1.7.8'" in sw_text and './app.js?v=1.7.8' in sw_text
          and "AUTH_CACHE_NAME = 'wt-auth-v1'" in sw_text and "THUMB_CACHE_NAME = 'wt-thumb-v1'" in sw_text)
    check('app.js: v1.7.6 루트 UNC·http 헬퍼·인라인 오류·열기 액션',
          "var APP_VERSION = '1.7.8'" in app_text and 'function nasPcIsRootUnc' in app_text and 'function nasMobileIsWebUrl' in app_text
          and "case 'open-nas-mobile-url'" in app_text and 'function setNasFormError' in app_text and 'function setAdminNasError' in app_text)
    check('styles.css: v1.7.6 .form-error 인라인 오류 스타일', '.form-error' in css_text and '.form-error[hidden]' in css_text)

    server = start_server()
    env = T.Env()
    T.set_kst(env, datetime.fromisoformat('2026-12-30T10:00:00+09:00'))
    env.ctx.eval('__driveItem("folder", "인천성산교회 행정 파일 공용", ""); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_NAME", "정광연"); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_ROLE", "목사");')
    env.fn('firstSetup')
    ta = json.loads(env.fn('showSetupInfo'))['adminInviteUrl'].split('#token=')[1]
    admin_id = env.ok('sync', ta)['me']['id']

    p1 = env.ok('member.add', ta, name='이교역', role='전도사', group='pastor')['member']
    o1 = env.ok('member.add', ta, name='김사무', role='권사', group='office')['member']
    tp1, to1, ip1, io1 = p1['token'], o1['token'], p1['id'], o1['id']

    # 공통 기본값: 루트 UNC + http 주소 (사용자가 준 실제 값)
    env.ok('settings.update', ta, nasDefaultPcPath='\\\\192.168.0.43', nasDefaultMobileFtpUrl='http://iseongsan7.ipdisk.co.kr')
    env.ok('group.post', ta, body='NAS 연결 안내를 확인해 주세요.', clientMsgId='v176-seed-1')

    def member_row(mid):
        rows = json.loads(env.ctx.eval('JSON.stringify(readTable_("MEMBERS"))'))
        hit = [r for r in rows if str(r.get('id')) == str(mid)]
        return hit[0] if hit else {}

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
                                  timezone_id='Asia/Seoul', is_mobile=mobile, has_touch=mobile)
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

    with sync_playwright() as pw:
        browser = pw.chromium.launch()

        # =========================================================
        # A. 공통 기본값만 있는 멤버(이교역) — PC 1280×800 루트 UNC
        # =========================================================
        c1 = new_ctx(browser, 1280, 800, False)
        pc = c1.new_page(); watch(pc, 'pc-desktop')
        pc.set_default_timeout(30000)
        pc.goto(BASE + '#token=' + tp1)
        pc.wait_for_selector('.rooms-view .room-item[data-room-id="group"]')
        check('PC 1280: 상단 v1.7.8 · 헤더 NAS ↗ 표시(공통 기본값 있음)', pc.inner_text('#topbarVer').strip() == 'v1.7.8' and pc.is_visible('#topBarNas'), pc.inner_text('#topBar'))

        op = sync_open_ms(pc, '#topBarNas', "document.getElementById('nasPcPanel')")
        TIMINGS['pc_modal_open_ms'] = op['ms']
        pc.wait_for_selector('#nasPcPanel')
        check('PC: NAS ↗ 클릭 → PC 내부 접속망 시트 즉시 열림(<100ms)', op['open'] and op['ms'] < 100, op)
        pc_txt = pc.inner_text('#nasPcPanel')
        check('PC 시트: 루트 UNC \\\\192.168.0.43 그대로 표시·공통 기본값 배지·경로 복사·.bat 버튼',
              pc.inner_text('#nasPcPathText') == '\\\\192.168.0.43' and '공통 기본값' in pc_txt
              and pc.locator('#nasPcCopyBtn').count() == 1 and pc.locator('#nasPcBatCopyBtn').count() == 1, pc_txt)
        check('PC 시트: Windows 탐색기 안내(Win + R · Enter → 공유 폴더 목록)·루트 안내(nasPcRootNote)',
              'Win + R' in pc_txt and '공유 폴더 목록' in pc_txt and pc.locator('#nasPcRootNote').count() == 1
              and '공유 폴더까지' in pc_txt, pc_txt)
        # 경로 복사
        pc.evaluate('window.__copied=[];')
        pc.locator('#nasPcCopyBtn').click()
        pc.wait_for_function("document.getElementById('toast').innerText.includes('PC 내부 접속망 경로를 복사했어요.')", timeout=3000)
        copied = pc.evaluate('window.__copied')
        check('PC 루트 UNC 경로 복사: 클립보드 = \\\\192.168.0.43', copied and copied[-1] == '\\\\192.168.0.43', copied)
        # .bat 연결 명령 — 루트 UNC · 비밀번호 하드코딩 없음(* 프롬프트)
        pc.evaluate('window.__copied=[];')
        pc.locator('#nasPcBatCopyBtn').click()
        pc.wait_for_function("document.getElementById('toast').innerText.includes('Windows 연결 명령을 복사했어요.')", timeout=3000)
        bat = (pc.evaluate('window.__copied') or [''])[-1]
        check('.bat 연결 명령(루트 UNC): net use "\\\\192.168.0.43" * · start "" "\\\\192.168.0.43" · 비밀번호 없음',
              'net use "\\\\192.168.0.43" *' in bat and 'start "" "\\\\192.168.0.43"' in bat and 'pass' not in bat.lower(), bat)
        pc.evaluate("var t=document.getElementById('toast'); if(t){t.classList.add('hidden'); t.textContent='';}")
        pc.wait_for_timeout(150)
        pc.screenshot(path=str(SHOTS / 'v176-pc-root-unc-modal.png'))
        check('스크린샷 저장: v176-pc-root-unc-modal.png', (SHOTS / 'v176-pc-root-unc-modal.png').exists())
        # 토글 → 휴대폰 접속(http) 뷰
        pc.locator('#nasViewToggle').click()
        pc.wait_for_selector('#nasMobilePanel')
        pm = pc.inner_text('#nasMobilePanel')
        check('PC 시트 토글 → 휴대폰 접속(http) 뷰: 주소·주소 복사·열기 ↗·FTP 앱 안내(ftp://host · 포트 21)',
              pc.inner_text('#nasMobileUrlText') == 'http://iseongsan7.ipdisk.co.kr'
              and pc.locator('#nasMobileCopyBtn').count() == 1 and pc.locator('#nasMobileOpenBtn').count() == 1
              and 'ftp://iseongsan7.ipdisk.co.kr' in pm and '포트 21' in pm, pm)
        pc.locator('#sheetWrap .sheet-title [data-action="close-sheet"]').click()
        pc.wait_for_function("document.getElementById('sheetWrap').classList.contains('hidden')", timeout=3000)
        c1.close()

        # =========================================================
        # B. 모바일 390×844 — 휴대폰 http 시트: 복사 · 열기 ↗
        # =========================================================
        c2 = new_ctx(browser, 390, 844, True)
        mob = c2.new_page(); watch(mob, 'mobile')
        mob.set_default_timeout(30000)
        mob.goto(BASE + '#token=' + tp1)
        mob.wait_for_selector('.rooms-view .room-item[data-room-id="group"]')
        check('모바일 390: 상단 v1.7.8 · 헤더 NAS ↗ 표시', mob.inner_text('#topbarVer').strip() == 'v1.7.8' and mob.is_visible('#topBarNas'))

        op = sync_open_ms(mob, '#topBarNas', "document.getElementById('nasMobilePanel')")
        TIMINGS['mobile_modal_open_ms'] = op['ms']
        mob.wait_for_selector('#nasMobilePanel')
        check('모바일: NAS ↗ 클릭 → 휴대폰 접속 시트 즉시 열림(<100ms·기기 판별)', op['open'] and op['ms'] < 100 and mob.locator('#nasPcPanel').count() == 0, op)
        m_txt = mob.inner_text('#nasMobilePanel')
        check('모바일 http 시트: 「📱 휴대폰 접속」 제목·http://iseongsan7.ipdisk.co.kr 그대로 표시·공통 기본값',
              '📱 휴대폰 접속' in m_txt and mob.inner_text('#nasMobileUrlText') == 'http://iseongsan7.ipdisk.co.kr' and '공통 기본값' in m_txt, m_txt)
        check('모바일 http 시트: 주소 복사·열기 ↗ 버튼·ipDISK 안내·FTP 앱 참고(ftp://iseongsan7.ipdisk.co.kr · 포트 21)·비밀번호 저장 안내',
              mob.locator('#nasMobileCopyBtn').count() == 1 and mob.locator('#nasMobileOpenBtn').count() == 1
              and 'ipDISK' in m_txt and 'ftp://iseongsan7.ipdisk.co.kr' in m_txt and '포트 21' in m_txt
              and '비밀번호는 보안상 앱에 저장되지 않아요' in m_txt, m_txt)
        mob.evaluate('window.__copied=[];')
        mob.locator('#nasMobileCopyBtn').click()
        mob.wait_for_function("document.getElementById('toast').innerText.includes('휴대폰 접속 주소를 복사했어요.')", timeout=3000)
        check('모바일 http 주소 복사: 클립보드 = http://iseongsan7.ipdisk.co.kr', (mob.evaluate('window.__copied') or [''])[-1] == 'http://iseongsan7.ipdisk.co.kr')
        mob.evaluate('window.__opened=[];')
        mob.locator('#nasMobileOpenBtn').click()
        opened = mob.evaluate('window.__opened')
        check('모바일 「열기 ↗」: window.open(http://iseongsan7.ipdisk.co.kr, 새 창)', opened and opened[-1] == 'http://iseongsan7.ipdisk.co.kr', opened)
        ov = mob.evaluate("({doc: document.documentElement.scrollWidth, sheet: document.getElementById('sheet').scrollWidth, sc: document.getElementById('sheet').clientWidth})")
        check('모바일 390: http 시트 가로 넘침 없음', ov['doc'] <= 390 and ov['sheet'] <= ov['sc'] + 1, ov)
        mob.evaluate("var t=document.getElementById('toast'); if(t){t.classList.add('hidden'); t.textContent='';}")
        mob.wait_for_timeout(150)
        mob.screenshot(path=str(SHOTS / 'v176-mobile-http-modal.png'))
        check('스크린샷 저장: v176-mobile-http-modal.png', (SHOTS / 'v176-mobile-http-modal.png').exists())
        # 토글 → PC 루트 UNC 뷰
        mob.locator('#nasViewToggle').click()
        mob.wait_for_selector('#nasPcPanel')
        check('모바일 시트 토글 → PC 루트 UNC 뷰(\\192.168.0.43 · Win + R 안내)',
              mob.inner_text('#nasPcPathText') == '\\\\192.168.0.43' and 'Win + R' in mob.inner_text('#nasPcPanel'))
        mob.locator('#sheetWrap .sheet-title [data-action="close-sheet"]').click()
        mob.wait_for_function("document.getElementById('sheetWrap').classList.contains('hidden')", timeout=3000)

        # =========================================================
        # C. 설정 → 내 NAS 접속 설정: 직접 입력·저장·인라인 오류
        # =========================================================
        mob.locator('#tabBar button[data-view="settings"]').click()
        mob.wait_for_selector('#myNasForm')
        card = mob.inner_text('#myNasCard')
        check('설정 카드: 빈 입력칸(공통 기본값 안내)·지금 적용되는 PC 경로=\\\\192.168.0.43·휴대폰=http://iseongsan7.ipdisk.co.kr',
              mob.input_value('#myNasPcPath') == '' and mob.input_value('#myNasMobileFtpUrl') == ''
              and '\\\\192.168.0.43' in mob.inner_text('#myNasPcEffective')
              and 'http://iseongsan7.ipdisk.co.kr' in mob.inner_text('#myNasMobileEffective'), card[:400])
        check('설정 카드: http 안내 문구·저장 버튼·인라인 오류 요소(숨김 상태)',
              'http://iseongsan7.ipdisk.co.kr' in card and mob.locator('#myNasSaveBtn').count() == 1
              and mob.locator('#myNasError').count() == 1 and not mob.is_visible('#myNasError'))

        # 잘못된 값 → 인라인 오류 + 토스트 + 서버 요청 없음
        req_log.clear()
        mob.fill('#myNasPcPath', 'javascript:alert(1)')
        mob.fill('#myNasMobileFtpUrl', 'http://iseongsan7.ipdisk.co.kr')
        mob.evaluate("document.getElementById('toast').textContent='';")
        mob.locator('#myNasSaveBtn').click()
        mob.wait_for_function("!document.getElementById('myNasError').classList.contains('hidden')", timeout=3000)
        err_txt = mob.inner_text('#myNasError')
        check('설정 클라이언트 검증: javascript: PC 경로 → 인라인 오류 보임·문구·토스트·서버 요청 없음',
              'PC 내부 접속망 주소는' in err_txt and '형식만 쓸 수 있습니다' in err_txt
              and 'PC 내부 접속망 주소는' in mob.inner_text('#toast') and 'settings.myNas.update' not in req_log, (err_txt, req_log))
        check('인라인 오류: 빨간 오류 상자 스타일(배경·테두리) 적용', mob.evaluate("(function(){var e=document.getElementById('myNasError'); var c=getComputedStyle(e); return c.display !== 'none' && c.backgroundColor !== 'rgba(0, 0, 0, 0)';})()"))
        mob.evaluate("var t=document.getElementById('toast'); if(t){t.classList.add('hidden'); t.textContent='';} var e=document.getElementById('myNasError'); if(e&&e.scrollIntoView) e.scrollIntoView({block:'center'});")
        mob.wait_for_timeout(150)
        mob.screenshot(path=str(SHOTS / 'v176-settings-inline-error.png'))
        check('스크린샷 저장: v176-settings-inline-error.png', (SHOTS / 'v176-settings-inline-error.png').exists())

        # 자격증명 포함 http 주소도 거부(인라인)
        mob.fill('#myNasPcPath', '\\\\192.168.0.43')
        mob.fill('#myNasMobileFtpUrl', 'http://lee:pass@iseongsan7.ipdisk.co.kr')
        mob.evaluate("document.getElementById('toast').textContent='';")
        mob.locator('#myNasSaveBtn').click()
        mob.wait_for_function("document.getElementById('myNasError').innerText.includes('휴대폰 접속 주소는')", timeout=3000)
        check('설정 클라이언트 검증: http://user:pass@… → 인라인 오류·서버 요청 없음',
              '휴대폰 접속 주소는' in mob.inner_text('#myNasError') and 'settings.myNas.update' not in req_log, req_log)

        # 올바른 값 저장 — 사용자가 준 두 값 그대로
        mob.fill('#myNasPcPath', '\\\\192.168.0.43')
        mob.fill('#myNasMobileFtpUrl', 'http://iseongsan7.ipdisk.co.kr')
        mob.evaluate("document.getElementById('toast').textContent='';")
        req_log.clear()
        t0 = time.perf_counter()
        mob.locator('#myNasSaveBtn').click()
        mob.wait_for_function("document.getElementById('toast').innerText.includes('내 NAS 설정을 저장했어요.')", timeout=8000)
        TIMINGS['my_nas_save_ms'] = round((time.perf_counter() - t0) * 1000, 1)
        row = member_row(ip1)
        check('설정 저장: 시트 nasPcPath=\\\\192.168.0.43 · nasMobileFtpUrl=http://iseongsan7.ipdisk.co.kr 그대로',
              row.get('nasPcPath') == '\\\\192.168.0.43' and row.get('nasMobileFtpUrl') == 'http://iseongsan7.ipdisk.co.kr', row)
        check('저장 후: 인라인 오류 숨김·개인 지정 배지·입력칸 값 유지',
              not mob.is_visible('#myNasError') and '개인 지정' in mob.inner_text('#myNasBadge')
              and mob.input_value('#myNasPcPath') == '\\\\192.168.0.43' and mob.input_value('#myNasMobileFtpUrl') == 'http://iseongsan7.ipdisk.co.kr',
              (mob.inner_text('#myNasBadge'), mob.input_value('#myNasPcPath')))
        # 저장 직후 NAS 시트 — 개인 지정(http)·PC 루트 UNC
        mob.locator('#topBarNas').click()
        mob.wait_for_selector('#nasMobilePanel')
        check('저장 뒤 모바일 NAS 시트: 개인 지정 배지·http 주소·열기 ↗',
              '개인 지정' in mob.inner_text('#nasMobilePanel') and mob.inner_text('#nasMobileUrlText') == 'http://iseongsan7.ipdisk.co.kr'
              and mob.locator('#nasMobileOpenBtn').count() == 1, mob.inner_text('#nasMobilePanel'))
        mob.locator('#sheetWrap .sheet-title [data-action="close-sheet"]').click()
        mob.wait_for_function("document.getElementById('sheetWrap').classList.contains('hidden')", timeout=3000)

        # 덮어쓰기: 다른 루트 UNC·ftps 로 바꿔 저장 → 다시 원래 값
        mob.locator('#tabBar button[data-view="settings"]').click()
        mob.wait_for_selector('#myNasForm')
        mob.fill('#myNasPcPath', '\\\\192.168.0.77\\')
        mob.fill('#myNasMobileFtpUrl', 'ftp://iseongsan7.ipdisk.co.kr:21/업무자료')
        mob.evaluate("document.getElementById('toast').textContent='';")
        mob.locator('#myNasSaveBtn').click()
        mob.wait_for_function("document.getElementById('toast').innerText.includes('내 NAS 설정을 저장했어요.')", timeout=8000)
        row2 = member_row(ip1)
        check('덮어쓰기: PC 끝 백슬래시는 정리(\\\\192.168.0.77)·모바일 ftp:// 그대로 저장',
              row2.get('nasPcPath') == '\\\\192.168.0.77' and row2.get('nasMobileFtpUrl') == 'ftp://iseongsan7.ipdisk.co.kr:21/업무자료', row2)
        # ftp:// 값은 기존 4행 복사 + FTP 앱으로 열기 유지
        mob.locator('#topBarNas').click()
        mob.wait_for_selector('#nasMobilePanel')
        f_txt = mob.inner_text('#nasMobilePanel')
        check('ftp:// 값: 기존 휴대폰 (FTP) 4행 복사·「FTP 앱으로 열기」 유지(열기 ↗ 대신)',
              mob.locator('#nasFtpHost').count() == 1 and mob.locator('#nasFtpPort').count() == 1 and mob.locator('#nasFtpPath').count() == 1
              and mob.locator('#nasFtpOpenBtn').count() == 1 and mob.locator('#nasMobileOpenBtn').count() == 0
              and 'FTP 앱으로 열기' in f_txt, f_txt)
        mob.locator('#sheetWrap .sheet-title [data-action="close-sheet"]').click()
        mob.wait_for_function("document.getElementById('sheetWrap').classList.contains('hidden')", timeout=3000)
        # 원래 값으로 되돌리기
        mob.locator('#tabBar button[data-view="settings"]').click()
        mob.wait_for_selector('#myNasForm')
        mob.fill('#myNasPcPath', '\\\\192.168.0.43')
        mob.fill('#myNasMobileFtpUrl', 'http://iseongsan7.ipdisk.co.kr')
        mob.evaluate("document.getElementById('toast').textContent='';")
        mob.locator('#myNasSaveBtn').click()
        mob.wait_for_function("document.getElementById('toast').innerText.includes('내 NAS 설정을 저장했어요.')", timeout=8000)
        row3 = member_row(ip1)
        check('원래 값 복귀 저장: \\\\192.168.0.43 · http://iseongsan7.ipdisk.co.kr',
              row3.get('nasPcPath') == '\\\\192.168.0.43' and row3.get('nasMobileFtpUrl') == 'http://iseongsan7.ipdisk.co.kr', row3)
        c2.close()

        # =========================================================
        # D. 관리자 — 멤버별 편집(루트 UNC·http · 인라인 오류) · 시스템 공통 기본값
        # =========================================================
        c3 = new_ctx(browser, 390, 844, True)
        adm = c3.new_page(); watch(adm, 'admin')
        adm.set_default_timeout(30000)
        adm.goto(BASE + '#token=' + ta)
        adm.wait_for_selector('.rooms-view .room-item[data-room-id="group"]')
        adm.locator('#tabBar button[data-view="settings"]').click()
        adm.wait_for_selector('#myNasCard')
        adm.locator('[data-action="admin-open"][data-admin="nas"]').click()
        adm.wait_for_selector('.admin-nas-member')
        row_sel = '.admin-nas-member[data-member="%s"]' % io1
        adm.locator(row_sel + ' [data-action="admin-nas-edit"]').click()
        adm.wait_for_selector(row_sel + ' .admin-nas-form')
        # 잘못된 값 → 인라인 오류
        adm.fill(row_sel + ' .admin-nas-pc', 'javascript:alert(1)')
        adm.fill(row_sel + ' .admin-nas-mobile', 'http://iseongsan7.ipdisk.co.kr')
        adm.evaluate("document.getElementById('toast').textContent='';")
        adm.locator(row_sel + ' .admin-nas-form button[type="submit"]').click()
        adm.wait_for_selector(row_sel + ' .admin-nas-error:not(.hidden)')
        check('관리자 멤버 편집: 잘못된 PC 경로 → 인라인 오류(.admin-nas-error) 표시·저장 안 됨',
              'PC 내부 접속망 주소는' in adm.inner_text(row_sel + ' .admin-nas-error') and member_row(io1).get('nasPcPath') == '', member_row(io1))
        adm.fill(row_sel + ' .admin-nas-pc', '\\\\192.168.0.43')
        adm.fill(row_sel + ' .admin-nas-mobile', 'http://iseongsan7.ipdisk.co.kr')
        adm.evaluate("document.getElementById('toast').textContent='';")
        adm.locator(row_sel + ' .admin-nas-form button[type="submit"]').click()
        adm.wait_for_function("document.getElementById('toast').innerText.includes('김사무 님의 NAS 설정을 저장했어요.')", timeout=8000)
        row_o = member_row(io1)
        check('관리자 멤버 편집 저장: 루트 UNC·http 주소·개인 지정 배지·미니 주소 표시',
              row_o.get('nasPcPath') == '\\\\192.168.0.43' and row_o.get('nasMobileFtpUrl') == 'http://iseongsan7.ipdisk.co.kr'
              and '개인 지정' in adm.locator(row_sel).inner_text() and '192.168.0.43' in adm.locator(row_sel).inner_text(), row_o)
        adm.locator('[data-action="admin-back"]').click()
        adm.wait_for_selector('#myNasCard')
        adm.locator('[data-action="admin-open"][data-admin="system"]').click()
        adm.wait_for_selector('#nasDefaultPcPath')
        check('시스템 정보: 공통 PC 기본값=\\\\192.168.0.43 · 공통 휴대폰 접속 주소=http://iseongsan7.ipdisk.co.kr 입력칸 표시',
              adm.input_value('#nasDefaultPcPath') == '\\\\192.168.0.43'
              and adm.input_value('#nasDefaultMobileFtpUrl') == 'http://iseongsan7.ipdisk.co.kr')
        # 잘못된 값 → 인라인 오류
        adm.fill('#nasDefaultMobileFtpUrl', 'gopher://bad')
        adm.evaluate("document.getElementById('toast').textContent='';")
        adm.locator('#systemForm button[type="submit"].btn-block').click()
        adm.wait_for_selector('#systemFormError:not(.hidden)')
        check('시스템 정보: 잘못된 휴대폰 주소 → 인라인 오류(#systemFormError)·서버 값 유지',
              '휴대폰 접속 주소는' in adm.inner_text('#systemFormError')
              and json.loads(env.ctx.eval('JSON.stringify(getSetting_("nasDefaultMobileFtpUrl", ""))')) == 'http://iseongsan7.ipdisk.co.kr',
              adm.inner_text('#systemFormError'))
        # 루트 UNC 로 다시 저장(끝 백슬래시 정리 확인)
        adm.fill('#nasDefaultPcPath', '\\\\192.168.0.43\\')
        adm.fill('#nasDefaultMobileFtpUrl', 'http://iseongsan7.ipdisk.co.kr')
        adm.evaluate("document.getElementById('toast').textContent='';")
        adm.locator('#systemForm button[type="submit"].btn-block').click()
        adm.wait_for_function("document.getElementById('toast').innerText.includes('설정을 저장했어요.')", timeout=8000)
        srv_pc = json.loads(env.ctx.eval('JSON.stringify(getSetting_("nasDefaultPcPath", ""))'))
        srv_mob = json.loads(env.ctx.eval('JSON.stringify(getSetting_("nasDefaultMobileFtpUrl", ""))'))
        check('시스템 저장: 설정 시트 nasDefaultPcPath=\\\\192.168.0.43 · nasDefaultMobileFtpUrl=http://iseongsan7.ipdisk.co.kr · 오류 숨김',
              srv_pc == '\\\\192.168.0.43' and srv_mob == 'http://iseongsan7.ipdisk.co.kr' and not adm.is_visible('#systemFormError'), (srv_pc, srv_mob))
        adm.locator('[data-action="admin-back"]').click()
        adm.wait_for_selector('#myNasCard')
        c3.close()

        browser.close()

    server.shutdown()
    check('콘솔·페이지 오류 0건', len(errors) == 0, errors[:6])
    check('모달 열기 지연 <100ms (PC·모바일)', TIMINGS.get('pc_modal_open_ms', 9999) < 100 and TIMINGS.get('mobile_modal_open_ms', 9999) < 100, TIMINGS)

    passed = sum(1 for c in CHECKS if c['ok'])
    failed = len(CHECKS) - passed
    report = {'passed': passed, 'failed': failed, 'total': len(CHECKS), 'checks': CHECKS, 'timings_ms': TIMINGS}
    (ROOT / 'tests' / 'v176_ui_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print('\n[타이밍 ms] ' + json.dumps(TIMINGS, ensure_ascii=False))
    print(f'\n=== v1.7.6 UI 결과: {passed}/{len(CHECKS)} 통과, 실패 {failed} ===')
    return 0 if failed == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
