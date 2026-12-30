#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v1.7.8 검증 — 윈도우 탐색기 1클릭 열기(isgnas://) + 1회 연결 도우미(SeongsanNAS_Setup.cmd).

 · 정적: 프런트 v1.7.8 · sw v16(church-task-talk-v16) · ?v=1.7.8 자산 · 서버는 1.7.6 유지(화면만 배포) · wt-auth-v1·wt-thumb-v1 보존
 · 정적: 사설 IP·NAS 주소 하드코딩 없음 · isgnas:// 프로토콜(UNC 만) · 관리자 권한(RunAs·HKLM) 없음 · 비밀번호 저장(cmdkey·net use·savecred) 없음
 · JS(QuickJS 로 app.js 의 생성 함수 그대로 실행):
    - nasIsgnasUri: \\\\192.168.0.43 → isgnas://open/?path=%5C%5C192.168.0.43
                    \\\\192.168.0.43\\교회자료 → isgnas://open/?path=%5C%5C192.168.0.43%5C%EA%B5%90%ED%9A%8C%EC%9E%90%EB%A3%8C
                    공백 폴더(%20) · smb:// 변환 · http(s) 웹 주소는 isgnas 아님(빈 값)
    - 버튼 HTML: <a id="nasPcOpenBtn" href="isgnas://open/?path=...">윈도우 탐색기로 열기 ↗</a> · 1회 연결 도우미 다운로드 · 연결 해제 · 「항상 허용」 안내
    - SeongsanNAS_Setup.cmd: 순수 ASCII · CRLF · 줄 길이 <8191 · 교회 IP 없음(설정과 무관하게 같은 파일) · HKCU 만(관리자 불필요)
      · HKCU\\Software\\Classes\\isgnas · "URL Protocol" · shell\\open\\command = powershell.exe … -File "%LOCALAPPDATA%\\SeongsanNAS\\open_nas.ps1" "%1"
      · base64 페이로드가 open_nas.ps1 과 바이트 그대로 일치(UTF-8 안전) · 레지스트리 값에는 확장된 절대 경로(%DIR%·%PS%) 기록
    - open_nas.ps1(페이로드): 순수 ASCII · PowerShell 5.1 호환(?? · && · || · ::new · 삼항 없음) · isgnas://open/?path= 만 허용
      · UnescapeDataString → 제어문자·..·비-UNC 거부(같은 규칙을 파이썬 re 로 재현해 허용/거부 목록 확인) · ProcessStartInfo 로 explorer.exe 실행(문자열 보간 없음)
    - SeongsanNAS_Uninstall.cmd: HKCU\\Software\\Classes\\isgnas 삭제 + %LOCALAPPDATA%\\SeongsanNAS 삭제 · ASCII · 관리자 권한 없음
 · 백엔드(모의): 서버 버전 1.7.6 그대로 · 공유폴더에 한글 \\\\192.168.0.43\\교회자료 저장 → myNas.pcPath → isgnas URI 인코딩까지 연결

사용: python3 tests/v177_test.py
결과: tests/v177_report.json
"""
import base64
import io
import json
import pathlib
import re
import sys
import time
from datetime import datetime
from urllib.parse import quote, unquote

import quickjs

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_tests as T  # noqa: E402

ROOT = HERE.parent
CHECKS = []


def check(name, cond, detail=''):
    CHECKS.append({'name': name, 'ok': bool(cond), 'detail': '' if cond else str(detail)[:600]})
    print(('  ✓ ' if cond else '  ✗ ') + name + ('' if cond else f'  [{str(detail)[:300]}]'))


BTOA_POLY = ("function btoa(s){var c='ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/',o='';"
             "for(var i=0;i<s.length;i+=3){var b0=s.charCodeAt(i),b1=i+1<s.length?s.charCodeAt(i+1):0,b2=i+2<s.length?s.charCodeAt(i+2):0;"
             "var n=(b0<<16)|(b1<<8)|b2;o+=c[(n>>18)&63]+c[(n>>12)&63]+(i+1<s.length?c[(n>>6)&63]:'=')+(i+2<s.length?c[n&63]:'=');}return o;}")


def load_app_fns(app_text):
    """app.js 에서 v1.7.8 생성 함수 묶음(nasPcWindowsPath … downloadTextFile)을 떼어 QuickJS 로 실행한다."""
    a = app_text.index('  function nasPcWindowsPath(pc) {')
    b = app_text.index('  /* FTP URL 파싱')
    block = app_text[a:b]
    assert 'function nasIsgnasUri' in block and 'function buildNasSetupCmd' in block and 'function downloadTextFile' in block
    src = BTOA_POLY + '\n' + block + '\n' + r'''
JSON.stringify({
  uri_root: nasIsgnasUri('\\\\192.168.0.43'),
  uri_share: nasIsgnasUri('\\\\192.168.0.43\\교회자료'),
  uri_space: nasIsgnasUri('\\\\192.168.0.43\\공유 폴더'),
  uri_sub: nasIsgnasUri('\\\\192.168.0.43\\업무자료\\2026년\\주간'),
  uri_smb: nasIsgnasUri('smb://192.168.0.43/업무자료'),
  uri_web: nasIsgnasUri('http://192.168.0.43'),
  uri_https: nasIsgnasUri('https://example.test/nas'),
  uri_empty: nasIsgnasUri(''),
  uri_local: nasIsgnasUri('C:\\\\Windows'),
  ps1: nasOpenPs1Script(),
  setup: buildNasSetupCmd(),
  setup2: buildNasSetupCmd(),
  uninstall: buildNasUninstallCmd()
})'''
    ctx = quickjs.Context()
    return json.loads(ctx.eval(src))


def ps_quote_scan(line, key):
    """줄에서 key 뒤의 PowerShell 작은따옴표 문자열 하나를 읽는다('' 는 ' 로 푼다)."""
    i = line.index(key) + len(key)
    assert line[i] == "'", line
    i += 1
    out = ''
    while i < len(line):
        ch = line[i]
        if ch == "'":
            if i + 1 < len(line) and line[i + 1] == "'":
                out += "'"
                i += 2
                continue
            return out
        out += ch
        i += 1
    raise AssertionError('unterminated ps quote: ' + line)


def ps_strip_strings_comments(src):
    """PowerShell 소스에서 작은따옴표 문자열·주석 줄을 걷어낸 코드만 남긴다(PS7 전용 문법 검사용)."""
    out = []
    for line in src.split('\r\n'):
        if line.strip().startswith('#'):
            continue
        res = ''
        i = 0
        while i < len(line):
            if line[i] == "'":
                i += 1
                while i < len(line):
                    if line[i] == "'":
                        if i + 1 < len(line) and line[i + 1] == "'":
                            i += 2
                            continue
                        i += 1
                        break
                    i += 1
                res += "''"
                continue
            res += line[i]
            i += 1
        out.append(res)
    return '\n'.join(out)


def main():
    code_text = (ROOT / 'gas-backend' / 'Code.gs').read_text(encoding='utf-8')
    app_text = (ROOT / 'app.js').read_text(encoding='utf-8')
    html_text = (ROOT / 'index.html').read_text(encoding='utf-8')
    sw_text = (ROOT / 'sw.js').read_text(encoding='utf-8')
    css_text = (ROOT / 'styles.css').read_text(encoding='utf-8')

    # ---------------------------------------------------------------
    # ⓪ 정적 — 버전·자산·하드코딩·새 요소
    # ---------------------------------------------------------------
    check('서버 버전은 1.7.6 유지(이번 배포는 화면만 · Apps Script 안 건드림)', "VERSION: '1.7.6'" in code_text)
    check('프런트 v1.7.8 · sw v16(church-task-talk-v16) · ?v=1.7.8 자산 · 앱 v1.7.8 표시',
          "var APP_VERSION = '1.7.8'" in app_text and "CACHE_NAME = 'church-task-talk-v16'" in sw_text
          and "SW_VERSION = '1.7.8'" in sw_text and 'app.js?v=1.7.8' in html_text and 'styles.css?v=1.7.8' in html_text
          and 'manifest.json?v=1.7.8' in html_text and '앱 v1.7.8' in html_text and './app.js?v=1.7.8' in sw_text)
    check('sw.js: wt-auth-v1·wt-thumb-v1 보존 상수 유지(activate 정리에서 제외)',
          "AUTH_CACHE_NAME = 'wt-auth-v1'" in sw_text and "THUMB_CACHE_NAME = 'wt-thumb-v1'" in sw_text
          and 'k !== AUTH_CACHE_NAME && k !== THUMB_CACHE_NAME' in sw_text)
    ip_re = re.compile(r'\b(?:192\.168|10\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b')
    for label, txt in (('Code.gs', code_text), ('app.js', app_text), ('index.html', html_text), ('sw.js', sw_text), ('styles.css', css_text)):
        check(f'하드코딩 사설 IP 없음 ({label})', not ip_re.search(txt), ip_re.findall(txt)[:3])
    check('app.js: 기본 NAS 주소 하드코딩 없음(설정 시트 값만 사용)',
          "nasPortalUrl: 'http" not in app_text and "nasDefaultPcPath: '" not in app_text and "nasDefaultPcPath = 'http" not in app_text)
    check('app.js: v1.7.8 생성 함수 5개 존재(nasIsgnasUri·nasOpenPs1Script·buildNasSetupCmd·buildNasUninstallCmd·downloadTextFile)',
          all(k in app_text for k in ['function nasIsgnasUri(', 'function nasOpenPs1Script()', 'function buildNasSetupCmd()',
                                      'function buildNasUninstallCmd()', 'function downloadTextFile(']))
    check('app.js: v1.7.8 액션 3개(open-nas-pc-proto·download-nas-setup·download-nas-uninstall)',
          all(k in app_text for k in ["case 'open-nas-pc-proto':", "case 'download-nas-setup':", "case 'download-nas-uninstall':"]))
    check('app.js: PC 패널 — isgnas 앵커(nasPcOpenBtn · href · data-action=open-nas-pc-proto) · 1회 연결 도우미 다운로드 · 연결 해제',
          'id="nasPcOpenBtn" href="' in app_text and 'data-action="open-nas-pc-proto"' in app_text
          and 'id="nasSetupDownloadBtn" data-action="download-nas-setup"' in app_text
          and 'id="nasUninstallDownloadBtn" data-action="download-nas-uninstall"' in app_text)
    check('app.js: 버튼 문구 「윈도우 탐색기로 열기 ↗」 · 「1회 연결 도우미 다운로드」 · 「연결 해제」 · 「항상 허용」 안내',
          '윈도우 탐색기로 열기 ↗' in app_text and '1회 연결 도우미 다운로드' in app_text
          and '>연결 해제</button>' in app_text and '「항상 허용」' in app_text)
    check('app.js: 2줄 안내(처음 딱 1번만 · 관리자 권한 불필요 · 비밀번호 저장 없음) · 「처음 클릭할 때 뜨는 브라우저 창」 안내',
          '처음 딱 1번만' in app_text and '관리자 권한 불필요 · 비밀번호 저장 없음' in app_text
          and '처음 클릭할 때 뜨는 브라우저 창에서' in app_text and 'id="nasProtoAllowNote"' in app_text)
    check('app.js: 보조 수단 유지 — 경로 복사 · .bat 연결 명령 복사 · Win + R 안내 · 루트 안내(nasPcRootNote)',
          all(k in app_text for k in ['id="nasPcCopyBtn"', 'id="nasPcBatCopyBtn"', 'Win + R', 'id="nasPcRootNote"', 'id="nasPcFallbackBox"']))
    check('app.js: 휴대폰 http(s) 열기(open-nas-mobile-url · window.open) 그대로 · 웹 PC 주소(open-nas-pc-url) 그대로',
          "case 'open-nas-mobile-url':" in app_text and "window.open(murl, '_blank', 'noopener,noreferrer')" in app_text
          and "case 'open-nas-pc-url':" in app_text and "window.open(url, '_blank', 'noopener,noreferrer')" in app_text)
    check('app.js: 「윈도우 탐색기로 열기」 액션은 preventDefault 없이 앵커 기본 이동(브라우저가 연결 도우미 실행)',
          "case 'open-nas-pc-proto': {" in app_text and "if (String(t.getAttribute('data-uri') || '').indexOf('isgnas://open/?path=') !== 0) break;" in app_text)
    check('styles.css: v1.7.8 1클릭 버튼·도우미·안내 스타일(.nas-oneclick-btn · .nas-oneclick-box · .nas-allow-note · .nas-setup-row · .nas-uninstall-link)',
          all(k in css_text for k in ['.nas-oneclick-btn', '.nas-oneclick-box', '.nas-allow-note', '.nas-setup-row', '.nas-uninstall-link', '.nas-sec-tag']))

    # ---------------------------------------------------------------
    # ① JS 생성 로직 (app.js 그대로 QuickJS 실행)
    # ---------------------------------------------------------------
    d = load_app_fns(app_text)
    ps1, setup, setup2, uninstall = d['ps1'], d['setup'], d['setup2'], d['uninstall']

    check('nasIsgnasUri(\\\\192.168.0.43) = isgnas://open/?path=%5C%5C192.168.0.43',
          d['uri_root'] == 'isgnas://open/?path=%5C%5C192.168.0.43', d['uri_root'])
    check('nasIsgnasUri(\\\\192.168.0.43\\교회자료) = isgnas://open/?path=%5C%5C192.168.0.43%5C%EA%B5%90%ED%9A%8C%EC%9E%90%EB%A3%8C',
          d['uri_share'] == 'isgnas://open/?path=%5C%5C192.168.0.43%5C%EA%B5%90%ED%9A%8C%EC%9E%90%EB%A3%8C', d['uri_share'])
    check('nasIsgnasUri(\\\\192.168.0.43\\공유 폴더) — 공백은 %20 · 한글 UTF-8 인코딩',
          d['uri_space'] == 'isgnas://open/?path=%5C%5C192.168.0.43%5C%EA%B3%B5%EC%9C%A0%20%ED%8F%B4%EB%8D%94', d['uri_space'])
    check('nasIsgnasUri 하위 경로(\\\\192.168.0.43\\업무자료\\2026년\\주간) 인코딩',
          d['uri_sub'].startswith('isgnas://open/?path=%5C%5C192.168.0.43%5C') and d['uri_sub'].endswith('%5C2026%EB%85%84%5C%EC%A3%BC%EA%B0%84'), d['uri_sub'])
    check('nasIsgnasUri(smb://192.168.0.43/업무자료) → UNC 로 변환 후 isgnas URI',
          d['uri_smb'] == 'isgnas://open/?path=%5C%5C192.168.0.43%5C%EC%97%85%EB%AC%B4%EC%9E%90%EB%A3%8C', d['uri_smb'])
    check('nasIsgnasUri: http(s) 웹 주소·빈 값·로컬 드라이브(C:\\)는 isgnas URI 를 만들지 않는다',
          d['uri_web'] == '' and d['uri_https'] == '' and d['uri_empty'] == '' and d['uri_local'] == '',
          (d['uri_web'], d['uri_https'], d['uri_empty'], d['uri_local']))
    check('URI 는 순수 ASCII(브라우저·레지스트리 인자 안전)', all(ord(c) < 128 for c in d['uri_share']) and '&' not in d['uri_share'] and '"' not in d['uri_share'])
    check('setup cmd 는 입력과 무관하게 항상 같은 파일(교회 IP·경로를 넣지 않는다)',
          setup == setup2 and not ip_re.search(setup) and '192.168.0.43' not in setup and '교회자료' not in setup)
    check('setup cmd · uninstall cmd · ps1 모두 순수 ASCII', all(ord(c) < 128 for c in setup) and all(ord(c) < 128 for c in uninstall) and all(ord(c) < 128 for c in ps1))

    # ---------------------------------------------------------------
    # ② SeongsanNAS_Setup.cmd
    # ---------------------------------------------------------------
    sl = setup.split('\r\n')
    check('Setup.cmd: CRLF 줄바꿈 · 제목 · @echo off · setlocal EnableExtensions',
          '\r\n' in setup and sl[0] == '@echo off' and sl[1] == 'setlocal EnableExtensions'
          and sl[2] == 'title Seongsan NAS Explorer Setup' and setup.endswith('\r\n'))
    check('Setup.cmd: %LOCALAPPDATA%\\SeongsanNAS 폴더 사용 · %SystemRoot%\\…\\WindowsPowerShell\\v1.0\\powershell.exe 경로',
          'set "DIR=%LOCALAPPDATA%\\SeongsanNAS"' in setup
          and 'set "PS=%SystemRoot%\\System32\\WindowsPowerShell\\v1.0\\powershell.exe"' in setup
          and 'if not exist "%PS%" goto fail' in setup)
    check('Setup.cmd: 관리자 권한 요구 없음 — HKCU 만 · HKLM 없음 · runas/RunAs 없음 · UAC 없음',
          'HKLM' not in setup and 'runas' not in setup.lower() and 'RunAs' not in setup and 'Verb' not in setup
          and 'HKCU\\Software\\Classes\\isgnas' in setup)
    check('Setup.cmd: 비밀번호·자격증명 저장 없음(cmdkey · net use · savecred · PSCredential · ConvertTo-SecureString · /user: 없음)',
          all(k not in setup for k in ['cmdkey', 'net use', 'savecred', 'SaveCred', 'PSCredential', 'ConvertTo-SecureString', '/user:'])
          and 'net use' not in ps1 and 'cmdkey' not in ps1 and 'PSCredential' not in ps1)
    check('Setup.cmd: 페이로드 블록 — base64 줄들이 `( … ) > "%DIR%\\payload.b64"` 로 기록',
          ') > "%DIR%\\payload.b64"' in setup and any(l.startswith('echo ') for l in sl))
    b64_lines = []
    in_block = False
    for l in sl:
        if l == '(':
            in_block = True
            continue
        if in_block:
            if l == ') > "%DIR%\\payload.b64"':
                break
            assert l.startswith('echo '), l
            b64_lines.append(l[5:])
    b64 = ''.join(b64_lines)
    check('Setup.cmd: base64 줄은 모두 512자 이하 · cmd 한 줄 한도(8191) 안 · base64 문자만',
          len(b64_lines) >= 2 and all(len(x) <= 512 for x in b64_lines) and max(len(x) for x in setup.split('\r\n')) < 1000
          and re.match(r'^[A-Za-z0-9+/]+=*$', b64) is not None)
    decoded = base64.b64decode(b64)
    check('Setup.cmd: base64 페이로드를 풀면 open_nas.ps1 과 바이트 그대로 일치(깨짐 없음)',
          decoded.decode('ascii', errors='strict') == ps1, (len(decoded), len(ps1)))
    check('Setup.cmd: PowerShell 로 페이로드를 [IO.File]::WriteAllBytes 로 기록 → BOM·코드페이지 문제 없음',
          'FromBase64String' in setup and '[IO.File]::WriteAllBytes' in setup and "'open_nas.ps1'" in setup
          and 'Remove-Item' in setup and 'if errorlevel 1 goto fail' in setup)
    check('Setup.cmd: isgnas 키 등록 — (Default)=URL:Seongsan NAS Explorer Launcher · "URL Protocol"="" · shell\\open\\command',
          'reg add "HKCU\\Software\\Classes\\isgnas" /ve /t REG_SZ /d "URL:Seongsan NAS Explorer Launcher" /f' in setup
          and 'reg add "HKCU\\Software\\Classes\\isgnas" /v "URL Protocol" /t REG_SZ /d "" /f' in setup
          and 'reg add "HKCU\\Software\\Classes\\isgnas\\shell\\open\\command" /ve /t REG_SZ /d' in setup)
    reg_line = [l for l in sl if 'shell\\open\\command" /ve' in l and 'reg add' in l][0]
    # cmd 실행 시 확장된 결과 그대로 재현: %PS% · %DIR% 는 설치 시점에 확장, %%1 → %1
    expanded = reg_line.replace('%PS%', r'C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe')
    expanded = expanded.replace('%DIR%', r'C:\Users\테스터\AppData\Local\SeongsanNAS')
    expanded = expanded.replace('%%1', '%1')
    # reg.exe(CommandLineToArgvW) 가 보는 /d 값: \" 는 리터럴 따옴표
    reg_arg = expanded[expanded.index('/d ') + 3:]
    reg_arg = reg_arg[:reg_arg.index(' /f')]
    argv = []
    i = 0
    cur = ''
    in_q = False
    while i < len(reg_arg):
        c = reg_arg[i]
        if c == '\\' and i + 1 < len(reg_arg) and reg_arg[i + 1] == '"':
            cur += '"'
            i += 2
            continue
        if c == '"':
            in_q = not in_q
            i += 1
            continue
        cur += c
        i += 1
    reg_value = cur
    expected_cmd = ('"C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe" -NoProfile -ExecutionPolicy Bypass '
                    '-WindowStyle Hidden -File "C:\\Users\\테스터\\AppData\\Local\\SeongsanNAS\\open_nas.ps1" "%1"')
    check('Setup.cmd: shell\\open\\command 값이 확장된 절대 경로의 powershell.exe … -File "<LOCALAPPDATA>\\SeongsanNAS\\open_nas.ps1" "%1" (리터럴 따옴표)',
          reg_value == expected_cmd, (reg_value, expected_cmd))
    check('Setup.cmd: 레지스트리 값에 확장된 경로 기록(%DIR%·%PS% 를 cmd 가 미리 펼침) · 파일 이름은 %%1 → %1',
          '%DIR%' not in reg_value and '%PS%' not in reg_value and reg_value.endswith('"%1"') and '%%1' in reg_line)
    check('Setup.cmd: 실패 처리(:fail · pause) · 성공 메시지 OK! Setup complete · 사용자에게 보이게 pause',
          ':fail' in setup and 'goto fail' in setup and setup.count('pause') >= 2 and 'OK! Setup complete.' in setup
          and 'exit /b 0' in setup and 'exit /b 1' in setup and setup.count('if errorlevel 1 goto fail') >= 4)

    # ---------------------------------------------------------------
    # ③ open_nas.ps1 (Setup.cmd 페이로드)
    # ---------------------------------------------------------------
    check('ps1: 순수 ASCII · CRLF · 첫 줄 주석 뒤 param(Position=0)[string]$Uri',
          all(ord(c) < 128 for c in ps1) and ps1.count('\r\n') >= 30
          and "param([Parameter(Position=0)][string]$Uri = '')" in ps1)
    check('ps1: isgnas://open/?path= (브라우저 정규형) · isgnas://open?path= 둘 다 허용(정규식 · 대소문자 무시) · (?:(?:\\?)|&)path= 값 추출 → UnescapeDataString 디코드',
          "$u -notmatch '^isgnas://open/?\\?([^#]*&)?path='" in ps1
          and "if ($u -notmatch '(?:\\?|&)path=([^&#]+)')" in ps1
          and '$path = [System.Uri]::UnescapeDataString([string]$Matches[1])' in ps1)
    ps_code = ps_strip_strings_comments(ps1)
    check('ps1: PowerShell 5.1 호환 — 코드(문자열·주석 제외)에 ?? · && · || · ? 삼항 · ::new( · ForEach-Object -Parallel 없음',
          '??' not in ps_code and '&&' not in ps_code and '||' not in ps_code and '?' not in ps_code
          and '::new(' not in ps_code and '-Parallel' not in ps_code and '[string]::IsNullOrWhiteSpace' in ps_code)
    check('ps1: 문자열 보간 실행 없음(Invoke-Expression · iex · cmd /c · Start-Process -Verb · & 연산자 없음)',
          all(k not in ps1 for k in ['Invoke-Expression', 'iex ', 'cmd /c', 'cmd.exe', 'Start-Process -Verb', '& explorer', '& $path', 'reg add', 'HKLM', 'RunAs']))
    check('ps1: explorer.exe 는 SystemRoot 경로 · ProcessStartInfo(UseShellExecute=$false) · 인자 "\' + $path + \'" 로만 전달',
          "$psi.FileName = Join-Path $env:SystemRoot 'explorer.exe'" in ps1
          and "New-Object System.Diagnostics.ProcessStartInfo" in ps1
          and "$psi.UseShellExecute = $false" in ps1
          and "$psi.Arguments = '\"' + $path + '\"'" in ps1
          and '[System.Diagnostics.Process]::Start($psi) | Out-Null' in ps1)
    check('ps1: 끝 백슬래시 제거(인용부호 이스케이프 방지) · 제어문자 거부 · .. 거부',
          '$path = $path.TrimEnd([char[]]@([char]92, [char]47))' in ps1 and "if ($path -match '[\\x00-\\x1f\\x7f]')" in ps1
          and "-match '\\\\\\.\\.(\\\\|$)'" in ps1)
    check('ps1: 오류는 %LOCALAPPDATA%\\SeongsanNAS\\last_error.txt 에 기록 + 메시지 상자 · 비밀번호·자격증명 저장 코드 없음',
          "Join-Path $dir 'last_error.txt'" in ps1 and '[System.Windows.MessageBox]::Show(' in ps1
          and all(k not in ps1 for k in ['PSCredential', 'ConvertTo-SecureString', 'Get-Credential', 'cmdkey', 'net use', 'SaveCred', 'password=', 'Password=']))

    # 규칙 재현: ps1 의 정규식을 그대로 뽑아 파이썬 re 로 같은 허용/거부 목록을 확인한다.
    ctrl_line = [l for l in ps1.split('\r\n') if "if ($path -match '" in l][0]
    trav_line = [l for l in ps1.split('\r\n') if 'Stop-WithMessage \'The NAS path contains ".."' in l][0]
    rx_line = [l for l in ps1.split('\r\n') if l.strip().startswith('$rx = ')][0]
    uri_line = [l for l in ps1.split('\r\n') if "-notmatch '^isgnas://open" in l][0]
    param_line = [l for l in ps1.split('\r\n') if "path=([^&#]+)" in l][0]
    ctrl_pat = ps_quote_scan(ctrl_line, "if ($path -match ")
    trav_pat = ps_quote_scan(trav_line, "$path -match ")
    rx_pat = ps_quote_scan(rx_line, '$rx = ')
    uri_pat = ps_quote_scan(uri_line, "$u -notmatch ")
    param_pat = ps_quote_scan(param_line, "$u -notmatch ")
    check('ps1 UNC 허용 정규식: ^\\\\[A-Za-z0-9._-]+(?:\\[^\\/:*?"<>|&;$()`\'{}\\r\\n]+)*$ 형태',
          rx_pat.startswith('^\\\\\\\\[A-Za-z0-9._-]+(?:\\\\[^\\\\/:*?"<>|&;') and rx_pat.endswith(']+)*$'), rx_pat)

    def ps1_allows(uri):
        """ps1 의 검증 순서를 그대로 재현한다(앞뒤 공백·따옴표 정리 → 스킴 정규식 → path 파라미터 추출 → 디코드 → 제어문자 → TrimEnd → .. → 허용 정규식)."""
        u = uri.strip()
        while len(u) >= 2 and ((u[0] == '"' and u[-1] == '"') or (u[0] == "'" and u[-1] == "'")):
            u = u[1:-1].strip()
        if not re.search(uri_pat, u, re.I):
            return False, 'prefix'
        m2 = re.search(param_pat, u, re.I)
        if not m2:
            return False, 'no-path'
        p = unquote(m2.group(1))
        if re.search(ctrl_pat, p):
            return False, 'ctrl'
        p = p.rstrip('\\/')
        if len(p) < 3 or re.search(trav_pat, p):
            return False, 'len/trav'
        if not re.search(rx_pat, p):
            return False, 'allowlist'
        return True, p

    BS = '\\'
    good_paths = [
        BS * 2 + '192.168.0.43',
        BS * 2 + '192.168.0.43' + BS + 'share',
        BS * 2 + '192.168.0.43' + BS + '교회자료',
        BS * 2 + '192.168.0.43' + BS + '공유 폴더',
        BS * 2 + 'NAS-01' + BS + '업무자료' + BS + '2026년' + BS + '주간',
        BS * 2 + 'a',
        BS * 2 + '192.168.0.43' + BS + '업무자료' + BS + '_보관.old',
        BS * 2 + '192.168.0.43' + BS,
    ]
    for pth in good_paths:
        uri = 'isgnas://open/?path=' + quote(pth, safe='')
        ok, got = ps1_allows(uri)
        exp = pth.rstrip(BS) if len(pth.rstrip(BS)) >= 3 else pth
        check(f'ps1 허용: {pth} → explorer 에 "{exp}" 전달', ok and got == exp, got)
    check('ps1: 앱이 만든 URI(nasIsgnasUri) 그대로 통과 — 루트 UNC·한글 공유폴더·공백·하위경로',
          ps1_allows(d['uri_root'])[0] and ps1_allows(d['uri_share'])[0] and ps1_allows(d['uri_space'])[0] and ps1_allows(d['uri_sub'])[0])
    bad_paths = [
        BS * 2 + 'server' + BS + '..' + BS + 'x',
        BS * 2 + 'server' + BS + 'share&calc.exe',
        BS * 2 + 'server' + BS + 'share|calc',
        BS * 2 + 'server' + BS + 'a:b',
        BS * 2 + 'server' + BS + 'a/b',
        'C:' + BS + 'Windows',
        BS * 2,
        'https://example.com/x',
        BS * 2 + 'server' + BS + 'share"x',
        BS * 2 + 'server' + BS + 'share;x',
        BS * 2 + 'server' + BS + 'share$x',
        BS * 2 + 'server' + BS + 'share(x)',
        BS * 2 + 'server' + BS * 2 + 'share',
        BS * 2 + 'server' + BS + 'share' + BS + '..',
        'localhost' + BS + 'c$',
        '***',
    ]
    for pth in bad_paths:
        ok, why = ps1_allows('isgnas://open/?path=' + quote(pth, safe=''))
        check(f'ps1 거부: {pth!r} ({why})', not ok, why)
    check('ps1 거부: isgnas 가 아닌 스킴(http://… · isgnas://open?pathx=) · 제어문자 %0A · 상위 경로 ..',
          not ps1_allows('http://iseongsan7.ipdisk.co.kr')[0]
          and not ps1_allows('isgnas://open?pathx=%5C%5Cserver')[0]
          and not ps1_allows('isgnas://open/?path=' + quote(BS * 2 + 'server' + BS + 'x') + '%0A')[0]
          and not ps1_allows('isgnas://open/?path=' + quote(BS * 2 + 'server') + '%5C..%5C..%5Cx')[0]
          and not ps1_allows('isgnas://open/?path=')[0])
    check('ps1: 접두사 대소문자 무시(ISGNAS://OPEN?PATH=…) — 앱 URI 는 항상 소문자', ps1_allows('ISGNAS://OPEN?PATH=' + quote(BS * 2 + 'server' + BS + 'x'))[0])

    # ---------------------------------------------------------------
    # ④ SeongsanNAS_Uninstall.cmd
    # ---------------------------------------------------------------
    ul = uninstall.split('\r\n')
    check('Uninstall.cmd: 순수 ASCII · CRLF · @echo off',
          all(ord(c) < 128 for c in uninstall) and uninstall.endswith('\r\n') and ul[0] == '@echo off')
    check('Uninstall.cmd: HKCU\\Software\\Classes\\isgnas 삭제(reg delete … /f) · 관리자 권한 없음(HKLM 없음)',
          'reg delete "HKCU\\Software\\Classes\\isgnas" /f' in uninstall and 'HKLM' not in uninstall and 'runas' not in uninstall.lower())
    check('Uninstall.cmd: %LOCALAPPDATA%\\SeongsanNAS 폴더 삭제(rmdir /s /q) · 완료 안내 · pause',
          'if exist "%LOCALAPPDATA%\\SeongsanNAS" rmdir /s /q "%LOCALAPPDATA%\\SeongsanNAS"' in uninstall
          and 'Removed the Seongsan NAS Explorer link (isgnas://).' in uninstall and 'pause' in uninstall and 'exit /b 0' in uninstall)

    # ---------------------------------------------------------------
    # ⑤ 백엔드(모의) — 서버는 1.7.6 그대로 · 한글 공유폴더 저장 → isgnas URI 연결
    # ---------------------------------------------------------------
    env = T.Env()
    T.set_kst(env, datetime.fromisoformat('2026-12-30T10:00:00+09:00'))
    env.ctx.eval('__driveItem("folder", "인천성산교회 행정 파일 공용", ""); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_NAME", "정광연"); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_ROLE", "목사");')
    env.fn('firstSetup')
    ta = json.loads(env.fn('showSetupInfo'))['adminInviteUrl'].split('#token=')[1]
    env.ok('sync', ta)
    p1 = env.ok('member.add', ta, name='이교역', role='전도사', group='pastor')['member']
    tp1 = p1['token']

    ping = env.call_raw('ping')
    check('모의 백엔드 ping: version 1.7.6 (서버 그대로)', ping['ok'] and ping['data']['version'] == '1.7.6', ping)
    r_kor = env.ok('settings.myNas.update', tp1, nasPcPath=BS * 2 + '192.168.0.43' + BS + '교회자료')
    my = r_kor['myNas']
    check('한글 공유폴더 \\\\192.168.0.43\\교회자료 저장 → myNas.pcPath 그대로 · pcPathSource=own · enabled=true',
          my['pcPath'] == BS * 2 + '192.168.0.43' + BS + '교회자료' and my['pcPathSource'] == 'own' and my['enabled'] is True, my)
    # 저장된 pcPath 를 앱 함수에 그대로 넣어 URI 확인(같은 QuickJS 환경에서 재실행)
    ctx = quickjs.Context()
    a = app_text.index('  function nasPcWindowsPath(pc) {')
    b = app_text.index('  /* FTP URL 파싱')
    uri_from_saved = json.loads(ctx.eval(BTOA_POLY + '\n' + app_text[a:b] + '\nJSON.stringify(nasIsgnasUri(%s))' % json.dumps(my['pcPath'])))
    check('저장된 myNas.pcPath → nasIsgnasUri → isgnas://open/?path=%5C%5C192.168.0.43%5C%EA%B5%90%ED%9A%8C%EC%9E%90%EB%A3%8C',
          uri_from_saved == 'isgnas://open/?path=%5C%5C192.168.0.43%5C%EA%B5%90%ED%9A%8C%EC%9E%90%EB%A3%8C', uri_from_saved)
    check('그 URI 를 ps1 규칙이 허용 → explorer 에 \\\\192.168.0.43\\교회자료 전달', ps1_allows(uri_from_saved) == (True, BS * 2 + '192.168.0.43' + BS + '교회자료'))
    # 루트 UNC 그대로(끝 백슬래시 정리) · 웹 주소는 isgnas 없음
    r_root = env.ok('settings.myNas.update', tp1, nasPcPath=BS * 2 + '192.168.0.43' + BS)
    ctx2 = quickjs.Context()
    uri_root_saved = json.loads(ctx2.eval(BTOA_POLY + '\n' + app_text[a:b] + '\nJSON.stringify(nasIsgnasUri(%s))' % json.dumps(r_root['myNas']['pcPath'])))
    check('루트 UNC \\\\192.168.0.43\\ 저장(끝 \\ 정리) → URI %5C%5C192.168.0.43',
          r_root['myNas']['pcPath'] == BS * 2 + '192.168.0.43' and uri_root_saved == 'isgnas://open/?path=%5C%5C192.168.0.43', (r_root['myNas']['pcPath'], uri_root_saved))
    r_web = env.ok('admin.member.nas.update', ta, memberId=p1['id'], nasPcPath='http://192.168.0.43:8000/')
    ctx3 = quickjs.Context()
    uri_web_saved = json.loads(ctx3.eval(BTOA_POLY + '\n' + app_text[a:b] + '\nJSON.stringify(nasIsgnasUri(%s))' % json.dumps(r_web['member']['nas']['pcPath'])))
    check('PC 주소가 http(s) 웹 주소면 isgnas URI 없음(기존 「열기 ↗」 window.open 경로 그대로)', uri_web_saved == '', uri_web_saved)
    r_pw = env.call_raw('settings.myNas.update', tp1, nasPcPath=BS * 2 + '192.168.0.43', nasPassword='superSecret123')
    members_dump = json.loads(env.ctx.eval('JSON.stringify(readTable_("MEMBERS"))'))
    check('비밀번호 필드 거부 그대로(서버 검증 변화 없음) — nasPassword → BAD_REQUEST · 시트에 비밀번호 저장 없음',
          r_pw['ok'] is False and r_pw['code'] == 'BAD_REQUEST' and 'superSecret123' not in json.dumps(members_dump, ensure_ascii=False), r_pw)
    check('setup/ps1 어디에도 비밀번호·자격증명 저장 없음(cmdkey · net use · savecred · PSCredential · ConvertTo-SecureString · password= 검색 0)',
          all(k not in (setup + ps1 + uninstall) for k in ['cmdkey', 'net use', 'SaveCred', 'PSCredential', 'ConvertTo-SecureString', 'password=', 'Password=']))
    t0 = time.perf_counter()
    env.ok('sync', tp1)
    sync_ms = round((time.perf_counter() - t0) * 1000, 1)
    check('<1,000ms: sync(모의 백엔드)', sync_ms < 1000, sync_ms)

    # ---------------------------------------------------------------
    # 리포트
    # ---------------------------------------------------------------
    passed = sum(1 for c in CHECKS if c['ok'])
    failed = len(CHECKS) - passed
    report = {'passed': passed, 'failed': failed, 'total': len(CHECKS), 'checks': CHECKS,
              'timings_ms': {'sync_ms': sync_ms}, 'generated': {'setup_len': len(setup), 'ps1_len': len(ps1), 'b64_lines': len(b64_lines)}}
    (HERE / 'v177_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'\n=== v1.7.8 검증: {passed}/{len(CHECKS)} 통과, 실패 {failed} ===')
    return 0 if failed == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
