#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v1.7.6 UI 검증 — PC 내부망(내부 접속망)·모바일 FTP 분리 NAS 시트, 설정 두 칸, 관리자 멤버별 편집.
 · PC 1280×800: NAS ↗ → PC 내부 접속망 시트(UNC 경로·복사·.bat 명령·Win+R 안내·<100ms)
   · http(s) PC 주소면 「열기 ↗」 동작(window.open) · smb:// 는 UNC 로 변환 표시
 · 모바일 390×844: NAS ↗ → 휴대폰 FTP 시트(FTP 주소·포트·폴더 경로·아이디 각각 1탭 복사·FTP 앱으로 열기·<100ms)
   · 토글(PC 내부 접속망 보기 / 휴대폰 FTP 보기)로 다른 기기 안내도 확인
 · 설정 → 내 NAS 접속 설정: 🖥️ PC · 📱 휴대폰 두 칸 입력·클라이언트 검증(자격증명·스킴)·낙관 저장·정규화
 · 관리자 멤버별 NAS 편집(admin-nas-pc·admin-nas-mobile) · 자료 폴더·시스템 정보 공통 기본값 입력칸
 · 스크린샷: downloads/church-task-talk/v175-nas-pc-modal.png · v175-nas-mobile-ftp-modal.png · v175-nas-settings.png

사용: python3 tests/v175_ui_test.py
결과: tests/v175_ui_report.json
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

PORT = 8775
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
    check('index.html: ?v=1.7.6 자산·앱 v1.7.6',
          'app.js?v=1.7.6' in html_text and 'styles.css?v=1.7.6' in html_text and 'manifest.json?v=1.7.6' in html_text and '앱 v1.7.6' in html_text)
    check('sw.js: v13 캐시·SW_VERSION 1.7.6·?v=1.7.6 셸·wt-auth-v1·wt-thumb-v1 보존',
          "CACHE_NAME = 'church-task-talk-v14'" in sw_text and "SW_VERSION = '1.7.6'" in sw_text and './app.js?v=1.7.6' in sw_text
          and "AUTH_CACHE_NAME = 'wt-auth-v1'" in sw_text and "THUMB_CACHE_NAME = 'wt-thumb-v1'" in sw_text)
    check('app.js: v1.7.6 분리 NAS 함수·기기 판별·PC/FTP 패널',
          "var APP_VERSION = '1.7.6'" in app_text and 'function renderNasPcPanel' in app_text and 'function renderNasMobilePanel' in app_text
          and 'function isMobileNasDevice' in app_text and 'function parseNasFtpUrl' in app_text and 'function nasPcBatSnippet' in app_text)
    check('styles.css: v1.7.6 NAS 탭·패널·행 스타일', '.nas-device-tabs' in css_text and '.nas-info-row' in css_text and '.nas-section-pc' in css_text)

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

    # p1: 개인 PC 내부망(UNC)·휴대폰 FTP·메모 설정
    env.ok('admin.member.nas.update', ta, memberId=ip1, nasEnabled='Y',
           nasPcPath='\\\\192.168.0.40\\업무자료', nasMobileFtpUrl='ftp://iseongsan7.ipdisk.co.kr:21/업무자료',
           nasFolderHint='교육부 · 주간 공지', nasUserHint='lee01')
    env.ok('group.post', ta, body='NAS 연결 안내를 확인해 주세요.', clientMsgId='v175-seed-1')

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
        """클릭 핸들러 안에서 동기 렌더까지 걸린 시간(ms) — 서버 호출 없음."""
        js = "(function(a){ var el = document.querySelector(a.sel); if (!el) return {ms: -1, open: false}; var t0 = performance.now(); el.click(); var end = performance.now(); var open = false; try { open = !!eval(a.cond); } catch(e) {} return {ms: Math.round((end - t0) * 10) / 10, open: open}; })(%s)" % json.dumps({'sel': selector, 'cond': cond_js})
        return page.evaluate(js)

    with sync_playwright() as pw:
        browser = pw.chromium.launch()

        # =========================================================
        # A. PC 데스크톱 1280×800 — UNC 내부 접속망 시트
        # =========================================================
        c1 = new_ctx(browser, 1280, 800, False)
        pc = c1.new_page(); watch(pc, 'pc-desktop')
        pc.set_default_timeout(30000)
        pc.goto(BASE + '#token=' + tp1)
        pc.wait_for_selector('.rooms-view .room-item[data-room-id="group"]')
        check('PC 1280: 상단 v1.7.6 · 헤더 NAS ↗ 버튼 표시', pc.inner_text('#topbarVer').strip() == 'v1.7.6' and pc.is_visible('#topBarNas'), pc.inner_text('#topBar'))

        op = sync_open_ms(pc, '#topBarNas', "document.getElementById('nasPcPanel')")
        TIMINGS['pc_modal_open_ms'] = op['ms']
        pc.wait_for_selector('#nasPcPanel')
        check('PC: NAS ↗ 클릭 → PC 내부 접속망 시트 즉시 열림(<100ms·서버 호출 없음)',
              op['open'] and op['ms'] < 100 and req_log.count('sync') <= 1, op)
        pc_txt = pc.inner_text('#nasPcPanel')
        check('PC 시트: UNC 경로 그대로 표시·개인 지정 배지·경로 복사 버튼·.bat 명령 버튼',
              '\\\\192.168.0.40\\업무자료' in pc_txt and '개인 지정' in pc_txt
              and pc.locator('#nasPcCopyBtn').count() == 1 and pc.locator('#nasPcBatCopyBtn').count() == 1, pc_txt)
        check('PC 시트: Windows 탐색기 2줄 안내(Win + R · 주소창 붙여넣기 → Enter)·폴더/아이디 힌트',
              'Win + R' in pc_txt and '파일 탐색기 주소창' in pc_txt and 'Enter' in pc_txt
              and '교육부 · 주간 공지' in pc_txt and 'lee01' in pc_txt, pc_txt)
        check('PC 시트: 탭 2개(PC·휴대폰)와 토글 버튼 「휴대폰 FTP 보기」',
              pc.locator('#nasTabPc').count() == 1 and pc.locator('#nasTabMobile').count() == 1 and '휴대폰 FTP 보기' in pc.inner_text('#nasViewToggle'))
        # 경로 복사
        pc.evaluate('window.__copied=[];')
        pc.locator('#nasPcCopyBtn').click()
        pc.wait_for_function("document.getElementById('toast').innerText.includes('PC 내부 접속망 경로를 복사했어요.')", timeout=3000)
        copied = pc.evaluate('window.__copied')
        check('PC 경로 복사: 클립보드에 UNC 경로·토스트', copied and copied[-1] == '\\\\192.168.0.40\\업무자료', copied)
        # .bat 명령 복사 — 비밀번호 하드코딩 없음
        pc.evaluate('window.__copied=[];')
        pc.locator('#nasPcBatCopyBtn').click()
        pc.wait_for_function("document.getElementById('toast').innerText.includes('Windows 연결 명령을 복사했어요.')", timeout=3000)
        bat = (pc.evaluate('window.__copied') or [''])[-1]
        check('.bat 연결 명령: net use + /user:lee01 * (비밀번호 하드코딩 없음) + 시작 경로',
              'net use "\\\\192.168.0.40\\업무자료" /user:lee01 *' in bat and 'start "" "\\\\192.168.0.40\\업무자료"' in bat
              and 'pass' not in bat.lower(), bat)
        # 스크린샷: PC 내부 접속망 모달(데스크톱)
        pc.evaluate("var t=document.getElementById('toast'); if(t){t.classList.add('hidden'); t.textContent='';}")
        pc.wait_for_timeout(150)
        pc.screenshot(path=str(SHOTS / 'v175-nas-pc-modal.png'))
        check('스크린샷 저장: v175-nas-pc-modal.png', (SHOTS / 'v175-nas-pc-modal.png').exists())

        # 토글 → 휴대폰 FTP 뷰(데스크톱)
        pc.locator('#nasViewToggle').click()
        pc.wait_for_selector('#nasMobilePanel')
        m_txt = pc.inner_text('#nasMobilePanel')
        check('PC 시트에서 토글 → 휴대폰 FTP 뷰: FTP 주소·포트·폴더·아이디 4행·토글 문구 「PC 내부 접속망 보기」',
              'ftp://iseongsan7.ipdisk.co.kr' in m_txt and '21' in m_txt and '/업무자료' in m_txt and 'lee01' in m_txt
              and 'PC 내부 접속망 보기' in pc.inner_text('#nasViewToggle'), m_txt)
        pc.locator('#sheetWrap .sheet-title [data-action="close-sheet"]').click()
        pc.wait_for_function("document.getElementById('sheetWrap').classList.contains('hidden')", timeout=3000)
        c1.close()

        # =========================================================
        # B. PC HTTP 주소(열기 ↗) · smb:// 변환
        # =========================================================
        env.ok('admin.member.nas.update', ta, memberId=ip1, nasPcPath='http://192.168.0.40:8000/')
        c2 = new_ctx(browser, 1280, 800, False)
        pc2 = c2.new_page(); watch(pc2, 'pc-http')
        pc2.goto(BASE + '#token=' + tp1)
        pc2.wait_for_selector('.rooms-view .room-item[data-room-id="group"]')
        pc2.locator('#topBarNas').click()
        pc2.wait_for_selector('#nasPcPanel')
        check('PC HTTP 경로: 「열기 ↗」 버튼 표시·경로 복사 버튼', pc2.locator('#nasPcOpenBtn').count() == 1
              and 'http://192.168.0.40:8000/' in pc2.inner_text('#nasPcPathText'), pc2.inner_text('#nasPcPanel'))
        pc2.locator('#nasPcOpenBtn').click()
        opened = pc2.evaluate('window.__opened')
        check('PC HTTP 경로 「열기 ↗」: window.open(http://… , 새 창)', opened and opened[-1] == 'http://192.168.0.40:8000/', opened)
        c2.close()

        env.ok('admin.member.nas.update', ta, memberId=ip1, nasPcPath='smb://192.168.0.40/업무자료')
        c2b = new_ctx(browser, 1280, 800, False)
        pc2b = c2b.new_page(); watch(pc2b, 'pc-smb')
        pc2b.goto(BASE + '#token=' + tp1)
        pc2b.wait_for_selector('.rooms-view .room-item[data-room-id="group"]')
        pc2b.locator('#topBarNas').click()
        pc2b.wait_for_selector('#nasPcPanel')
        check('PC smb:// 경로: Windows UNC(\\\\192.168.0.40\\업무자료)로 변환해 복사·안내',
              pc2b.inner_text('#nasPcPathText') == '\\\\192.168.0.40\\업무자료'
              and pc2b.get_attribute('#nasPcCopyBtn', 'data-text') == '\\\\192.168.0.40\\업무자료', pc2b.inner_text('#nasPcPanel'))
        c2b.close()
        # 되돌리기: 원래 UNC 로
        env.ok('admin.member.nas.update', ta, memberId=ip1, nasPcPath='\\\\192.168.0.40\\업무자료')

        # =========================================================
        # C. 모바일 390×844 — 휴대폰 FTP 시트 · 4행 복사 · 토글 · 설정 두 칸
        # =========================================================
        c3 = new_ctx(browser, 390, 844, True)
        mob = c3.new_page(); watch(mob, 'mobile')
        mob.set_default_timeout(30000)
        mob.goto(BASE + '#token=' + tp1)
        mob.wait_for_selector('.rooms-view .room-item[data-room-id="group"]')
        check('모바일 390: 상단 v1.7.6 · 헤더 NAS ↗ 표시', mob.inner_text('#topbarVer').strip() == 'v1.7.6' and mob.is_visible('#topBarNas'))

        op = sync_open_ms(mob, '#topBarNas', "document.getElementById('nasMobilePanel')")
        TIMINGS['mobile_modal_open_ms'] = op['ms']
        mob.wait_for_selector('#nasMobilePanel')
        check('모바일: NAS ↗ 클릭 → 휴대폰 FTP 시트 즉시 열림(<100ms·기기 판별)',
              op['open'] and op['ms'] < 100 and mob.locator('#nasPcPanel').count() == 0, op)
        m_txt2 = mob.inner_text('#nasMobilePanel')
        check('모바일 FTP 시트: FTP 주소·포트·폴더 경로·아이디 4행 각각 복사 버튼(1탭 복사)',
              all(mob.locator('#' + rid).count() == 1 and mob.locator('#' + rid + ' .nas-copy-btn').count() == 1
                  for rid in ['nasFtpHost', 'nasFtpPort', 'nasFtpPath', 'nasFtpUser'])
              and mob.inner_text('#nasFtpHost .nas-info-text') == 'ftp://iseongsan7.ipdisk.co.kr'
              and mob.inner_text('#nasFtpPort .nas-info-text') == '21'
              and mob.inner_text('#nasFtpPath .nas-info-text') == '/업무자료'
              and mob.inner_text('#nasFtpUser .nas-info-text') == 'lee01', m_txt2)
        href = mob.get_attribute('#nasFtpOpenBtn', 'href')
        check('모바일 FTP 시트: 「FTP 앱으로 열기」 링크 = ftp://host:21/path · 앱 안내(Cx 파일 탐색기·Solid Explorer·ipDISK) · 비밀번호 저장 안내',
              href == 'ftp://iseongsan7.ipdisk.co.kr:21/업무자료'
              and 'Cx 파일 탐색기' in m_txt2 and 'Solid Explorer' in m_txt2 and 'ipDISK' in m_txt2
              and '비밀번호는 보안상 앱에 저장되지 않아요' in m_txt2, (href, m_txt2))
        # 각 행 복사 동작
        mob.evaluate('window.__copied=[];')
        for rid, exp, msg in [('nasFtpHost', 'ftp://iseongsan7.ipdisk.co.kr', 'FTP 주소를 복사했어요.'),
                              ('nasFtpPort', '21', '포트를 복사했어요.'),
                              ('nasFtpPath', '/업무자료', '폴더 경로를 복사했어요.'),
                              ('nasFtpUser', 'lee01', '아이디를 복사했어요.')]:
            mob.evaluate("document.getElementById('toast').textContent='';")
            mob.locator('#' + rid + ' .nas-copy-btn').click()
            mob.wait_for_function("document.getElementById('toast').innerText.includes(%s)" % json.dumps(msg), timeout=3000)
            last = (mob.evaluate('window.__copied') or [''])[-1]
            check(f'모바일 FTP 복사: {rid} → {exp}', last == exp, (last, exp))
        # 가로 넘침 0 · 스크린샷
        ov = mob.evaluate("({doc: document.documentElement.scrollWidth, sheet: document.getElementById('sheet').scrollWidth, sc: document.getElementById('sheet').clientWidth})")
        check('모바일 390: NAS 시트 가로 넘침 없음', ov['doc'] <= 390 and ov['sheet'] <= ov['sc'] + 1, ov)
        mob.evaluate("var t=document.getElementById('toast'); if(t){t.classList.add('hidden'); t.textContent='';}")
        mob.wait_for_timeout(150)
        mob.screenshot(path=str(SHOTS / 'v175-nas-mobile-ftp-modal.png'))
        check('스크린샷 저장: v175-nas-mobile-ftp-modal.png', (SHOTS / 'v175-nas-mobile-ftp-modal.png').exists())
        # 토글 → PC 내부 접속망 보기
        mob.locator('#nasViewToggle').click()
        mob.wait_for_selector('#nasPcPanel')
        check('모바일 시트 토글 → PC 내부 접속망 뷰(UNC 경로·Windows 안내)', '\\\\192.168.0.40\\업무자료' in mob.inner_text('#nasPcPanel')
              and 'Win + R' in mob.inner_text('#nasPcPanel'))
        mob.locator('#nasTabMobile').click()
        mob.wait_for_selector('#nasMobilePanel')
        mob.locator('#sheetWrap .sheet-title [data-action="close-sheet"]').click()
        mob.wait_for_function("document.getElementById('sheetWrap').classList.contains('hidden')", timeout=3000)

        # ---------- 설정 → 내 NAS 접속 설정 카드 ----------
        mob.locator('#tabBar button[data-view="settings"]').click()
        mob.wait_for_selector('#myNasForm')
        card = mob.inner_text('#myNasCard')
        check('설정 카드: 🖥️ PC (내부 접속망) · 📱 휴대폰 (FTP) 두 칸 + 기존 웹 주소(하위 호환) + 비밀번호 저장 안내',
              '🖥️ PC (내부 접속망)' in card and '📱 휴대폰 (FTP)' in card and '기존 NAS 웹 주소' in card
              and mob.locator('#myNasPcPath').count() == 1 and mob.locator('#myNasMobileFtpUrl').count() == 1
              and mob.locator('#myNasUrl').count() == 1 and mob.locator('#myNasCard input[type="password"]').count() == 0
              and '비밀번호는 보안상 앱에 저장하지 않아요' in card, card[:240])
        check('설정 카드: 현재 저장된 PC 경로·FTP 주소·힌트 문구 표시',
              mob.input_value('#myNasPcPath') == '\\\\192.168.0.40\\업무자료'
              and mob.input_value('#myNasMobileFtpUrl') == 'ftp://iseongsan7.ipdisk.co.kr:21/업무자료'
              and '\\\\192.168.0.x\\업무자료' in card and 'ftp://iseongsan7.ipdisk.co.kr:21/업무자료' in card, card[:400])
        # 스크린샷: 설정 카드
        mob.evaluate("var t=document.getElementById('toast'); if(t){t.classList.add('hidden'); t.textContent='';} var c=document.getElementById('myNasCard'); if(c&&c.scrollIntoView) c.scrollIntoView({block:'start'});")
        mob.wait_for_timeout(150)
        mob.screenshot(path=str(SHOTS / 'v175-nas-settings.png'))
        check('스크린샷 저장: v175-nas-settings.png', (SHOTS / 'v175-nas-settings.png').exists())

        # 클라이언트 검증: PC 경로 javascript: · 자격증명 URL 거부(요청 없음)
        req_log.clear()
        for field, bad, msg in [('#myNasPcPath', 'javascript:alert(1)', 'PC 내부 접속망 주소는'),
                                ('#myNasPcPath', 'http://lee:pass@192.168.0.9/x', 'PC 내부 접속망 주소는'),
                                ('#myNasMobileFtpUrl', 'ftp://lee:pass@host/x', '휴대폰 접속 주소는'),
                                ('#myNasMobileFtpUrl', 'javascript:alert(1)', '휴대폰 접속 주소는')]:
            mob.fill('#myNasPcPath', '\\\\192.168.0.40\\업무자료')
            mob.fill('#myNasMobileFtpUrl', 'ftp://iseongsan7.ipdisk.co.kr:21/업무자료')
            mob.fill(field, bad)
            mob.evaluate("document.getElementById('toast').textContent='';")
            mob.locator('#myNasSaveBtn').click()
            mob.wait_for_function("document.getElementById('toast').innerText.includes(%s)" % json.dumps(msg), timeout=4000)
            check(f'설정 클라이언트 검증: {field} = {bad[:26]} → 거부 토스트·서버 요청 없음',
                  'settings.myNas.update' not in req_log, req_log)
        # 올바른 값 저장 — PC UNC + 휴대폰 bare host:port/path 정규화
        mob.fill('#myNasPcPath', '\\\\192.168.0.55\\청년부')
        mob.fill('#myNasMobileFtpUrl', 'iseongsan7.ipdisk.co.kr:2121/청년부')
        mob.fill('#myNasFolderHint', '청년부 · 사진')
        mob.fill('#myNasUserHint', 'lee01')
        mob.evaluate("document.getElementById('toast').textContent='';")
        req_log.clear()
        t0 = time.perf_counter()
        mob.locator('#myNasSaveBtn').click()
        mob.wait_for_function("document.getElementById('toast').innerText.includes('내 NAS 설정을 저장했어요.')", timeout=8000)
        TIMINGS['my_nas_save_ms'] = round((time.perf_counter() - t0) * 1000, 1)
        row = member_row(ip1)
        check('설정 저장: 서버 시트에 nasPcPath·nasMobileFtpUrl(ftp:// 정규화)·메모 반영',
              row.get('nasPcPath') == '\\\\192.168.0.55\\청년부' and row.get('nasMobileFtpUrl') == 'ftp://iseongsan7.ipdisk.co.kr:2121/청년부'
              and row.get('nasFolderHint') == '청년부 · 사진' and row.get('nasUserHint') == 'lee01', row)
        check('설정 저장 후 카드: 정규화된 FTP 주소 입력칸·지금 적용값 표시',
              mob.input_value('#myNasMobileFtpUrl') == 'ftp://iseongsan7.ipdisk.co.kr:2121/청년부'
              and '\\\\192.168.0.55\\청년부' in mob.inner_text('#myNasPcEffective')
              and 'ftp://iseongsan7.ipdisk.co.kr:2121/청년부' in mob.inner_text('#myNasMobileEffective'),
              (mob.input_value('#myNasMobileFtpUrl'), mob.inner_text('#myNasPcEffective')))
        # 저장 후 NAS 시트에 새 FTP 반영(포트 2121)
        mob.locator('#topBarNas').click()
        mob.wait_for_selector('#nasMobilePanel')
        check('저장 뒤 NAS 시트: 새 FTP 주소·포트 2121·폴더 /청년부 반영',
              mob.inner_text('#nasFtpHost .nas-info-text') == 'ftp://iseongsan7.ipdisk.co.kr:2121'
              and mob.inner_text('#nasFtpPort .nas-info-text') == '2121'
              and mob.inner_text('#nasFtpPath .nas-info-text') == '/청년부', mob.inner_text('#nasMobilePanel'))
        mob.locator('#sheetWrap .sheet-title [data-action="close-sheet"]').click()
        mob.wait_for_function("document.getElementById('sheetWrap').classList.contains('hidden')", timeout=3000)

        # 원래 값으로 복구(다른 시나리오용 XSS 힌트는 생략)
        env.ok('admin.member.nas.update', ta, memberId=ip1, nasPcPath='\\\\192.168.0.40\\업무자료',
               nasMobileFtpUrl='ftp://iseongsan7.ipdisk.co.kr:21/업무자료', nasFolderHint='교육부 · 주간 공지', nasUserHint='lee01')
        c3.close()

        # =========================================================
        # D. 관리자 — 멤버별 NAS 새 필드 편집 · 시스템 공통 기본값
        # =========================================================
        c4 = new_ctx(browser, 390, 844, True)
        adm = c4.new_page(); watch(adm, 'admin')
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
        check('관리자 멤버 편집 폼: PC 경로(.admin-nas-pc)·휴대폰 FTP(.admin-nas-mobile) 입력칸',
              adm.locator(row_sel + ' .admin-nas-pc').count() == 1 and adm.locator(row_sel + ' .admin-nas-mobile').count() == 1)
        adm.fill(row_sel + ' .admin-nas-pc', '\\\\192.168.0.60\\사무실')
        adm.fill(row_sel + ' .admin-nas-mobile', 'ftps://office.example.test:990/사무')
        adm.fill(row_sel + ' .admin-nas-folder', '사무실 · 주보')
        adm.fill(row_sel + ' .admin-nas-user', 'kim01')
        adm.evaluate("document.getElementById('toast').textContent='';")
        adm.locator(row_sel + ' .admin-nas-form button[type="submit"]').click()
        adm.wait_for_function("document.getElementById('toast').innerText.includes('김사무 님의 NAS 설정을 저장했어요.')", timeout=8000)
        row_o = member_row(io1)
        check('관리자 저장: 시트 nasPcPath·nasMobileFtpUrl·메모 반영·행에 개인 지정·미니 주소 표시',
              row_o.get('nasPcPath') == '\\\\192.168.0.60\\사무실' and row_o.get('nasMobileFtpUrl') == 'ftps://office.example.test:990/사무'
              and '개인 지정' in adm.locator(row_sel).inner_text() and '192.168.0.60' in adm.locator(row_sel).inner_text(), row_o)
        adm.locator('[data-action="admin-back"]').click()
        adm.wait_for_selector('#myNasCard')
        adm.locator('[data-action="admin-open"][data-admin="system"]').click()
        adm.wait_for_selector('#nasPortalUrl')
        check('시스템 정보: 공통 PC 내부 접속망·공통 휴대폰 FTP 기본값 입력칸',
              adm.locator('#nasDefaultPcPath').count() == 1 and adm.locator('#nasDefaultMobileFtpUrl').count() == 1
              and adm.locator('#nasPortalUrl').count() == 1 and adm.locator('#nasSmbHint').count() == 1)
        adm.fill('#nasDefaultPcPath', '\\\\192.168.0.10\\공용')
        adm.fill('#nasDefaultMobileFtpUrl', 'ftp://iseongsan7.ipdisk.co.kr:21/공용')
        adm.evaluate("document.getElementById('toast').textContent='';")
        adm.locator('#systemForm button[type="submit"].btn-block').click()
        adm.wait_for_function("document.getElementById('toast').innerText.includes('설정을 저장했어요.')", timeout=8000)
        srv_pc = json.loads(env.ctx.eval('JSON.stringify(getSetting_("nasDefaultPcPath", ""))'))
        srv_ftp = json.loads(env.ctx.eval('JSON.stringify(getSetting_("nasDefaultMobileFtpUrl", ""))'))
        check('시스템 저장: 설정 시트 nasDefaultPcPath·nasDefaultMobileFtpUrl 반영',
              srv_pc == '\\\\192.168.0.10\\공용' and srv_ftp == 'ftp://iseongsan7.ipdisk.co.kr:21/공용', (srv_pc, srv_ftp))
        # 비관리자(o1)는 이제 자기 개인 설정이 있으므로 모바일 NAS 시트 확인
        adm.locator('[data-action="admin-back"]').click()
        adm.wait_for_selector('#myNasCard')
        c4.close()

        # =========================================================
        # E. 공통 기본값만 있는 멤버(김사무) — PC 웹/모바일 폴백 · 비활성 멤버 버튼 숨김
        # =========================================================
        c5 = new_ctx(browser, 390, 844, True)
        m2 = c5.new_page(); watch(m2, 'member-defaults')
        m2.goto(BASE + '#token=' + to1)
        m2.wait_for_selector('.rooms-view .room-item[data-room-id="group"]')
        # o1 은 개인 pc/ftp 를 ${192.168.0.60} 으로 저장했으니 지워 공통 기본값 폴백을 확인
        env.ok('admin.member.nas.update', ta, memberId=io1, nasPcPath='', nasMobileFtpUrl='')
        m2.reload()
        m2.wait_for_selector('.rooms-view .room-item[data-room-id="group"]')
        m2.locator('#topBarNas').click()
        m2.wait_for_selector('#nasMobilePanel')
        m_txt = m2.inner_text('#nasMobilePanel')
        check('공통 기본값 멤버(모바일): 공통 기본값 배지·공통 FTP 주소/포트/폴더 분해 표시',
              '공통 기본값' in m_txt and m2.inner_text('#nasFtpHost .nas-info-text') == 'ftp://iseongsan7.ipdisk.co.kr'
              and m2.inner_text('#nasFtpPort .nas-info-text') == '21' and m2.inner_text('#nasFtpPath .nas-info-text') == '/공용'
              and m2.inner_text('#nasFtpUser .nas-info-text') == 'kim01', m_txt)
        m2.locator('#nasViewToggle').click()
        m2.wait_for_selector('#nasPcPanel')
        check('공통 기본값 멤버 토글 → PC 공통 UNC 표시·공통 기본값 배지',
              '\\\\192.168.0.10\\공용' in m2.inner_text('#nasPcPanel') and '공통 기본값' in m2.inner_text('#nasPcPanel'), m2.inner_text('#nasPcPanel'))
        m2.locator('#sheetWrap .sheet-title [data-action="close-sheet"]').click()
        m2.locator('#tabBar button[data-view="settings"]').click()
        m2.wait_for_selector('#myNasForm')
        m2.locator('#topBarNas').click()
        m2.wait_for_selector('#nasMobilePanel')
        m2.locator('#sheetWrap .sheet-title [data-action="close-sheet"]').click()
        c5.close()

        # =========================================================
        # F. 설정 없는 멤버 — 헤더 NAS 숨김 · 안내 시트 (o1 비활성 확인 대신 새 멤버)
        # =========================================================
        p2 = env.ok('member.add', ta, name='박교역', role='목사', group='pastor')['member']
        # 전부 비우고 공통 기본값도 비워 NAS 미설정 상태로
        env.ok('settings.update', ta, nasPortalUrl='', nasDefaultPcPath='', nasDefaultMobileFtpUrl='')
        c6 = new_ctx(browser, 390, 844, True)
        m3 = c6.new_page(); watch(m3, 'member-none')
        m3.goto(BASE + '#token=' + p2['token'])
        m3.wait_for_selector('.rooms-view .room-item[data-room-id="group"]')
        check('NAS 미설정 멤버: 헤더 NAS ↗ 버튼 숨김', m3.locator('#topBarNas').count() == 0)
        c6.close()

        browser.close()

    server.shutdown()
    check('콘솔·페이지 오류 0건', len(errors) == 0, errors[:6])
    budget = ['pc_modal_open_ms', 'mobile_modal_open_ms']
    check('모달 열기 지연 <100ms (모두)', all(TIMINGS.get(k, 9999) < 100 for k in budget), {k: TIMINGS.get(k) for k in budget})

    passed = sum(1 for c in CHECKS if c['ok'])
    failed = len(CHECKS) - passed
    report = {'passed': passed, 'failed': failed, 'total': len(CHECKS), 'checks': CHECKS, 'timings_ms': TIMINGS}
    (ROOT / 'tests' / 'v175_ui_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print('\n[타이밍 ms] ' + json.dumps(TIMINGS, ensure_ascii=False))
    print(f'\n=== v1.7.6 UI 결과: {passed}/{len(CHECKS)} 통과, 실패 {failed} ===')
    return 0 if failed == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
