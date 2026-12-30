#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v1.7.8 검증 — 윈도우 isgnas://open/?path= 슬래시 정규형 수정 + open_nas.ps1 견고화.

실제 Windows 브라우저에서 「윈도우 탐색기로 열기 ↗」 클릭 시 브라우저가 사용자 정의 스킴 주소를
isgnas://open/?path=... 로 정규화해 전달했는데 v1.7.7 open_nas.ps1 은 isgnas://open?path= 접두사만
허용해 「This is not an isgnas:// link…」 메시지가 떴다. 이 시험은 그 수정을 검증한다.

 · 정적: 프런트 v1.7.8 · sw v16(church-task-talk-v16) · ?v=1.7.8 자산 · 서버 1.7.6 유지 · wt-auth-v1·wt-thumb-v1 보존
 · JS(QuickJS): nasIsgnasUri 가 정규형 isgnas://open/?path=... 생성 · 클릭 핸들러 검사도 같은 정규형
 · SeongsanNAS_Setup.cmd: base64 → open_nas.ps1 바이트 일치 · HKCU 등록 · shell\\open\\command 의 "%1" 인용 유지
 · open_nas.ps1:
    - ^isgnas://open/?\\?([^#]*&)?path=  (슬래시 있음/없음 둘 다 · 대소문자 무시)
    - (?:\?|&)path=([^&#]+) 로 path 값 추출 → UnescapeDataString 디코드
    - 앞뒤 공백·따옴표(" … " · ' … ') 제거 · param $Uri 와 $args[0] 둘 다 수용
    - 거부 시 받은 원문(raw · 최대 300자)을 %LOCALAPPDATA%\\SeongsanNAS\\last_error.txt 에 기록
    - 규칙을 파이썬 re 로 그대로 재현해 필수 사례·허용·거부 목록 확인
 · 모의 백엔드: 저장된 myNas.pcPath(한글 공유폴더) → nasIsgnasUri → ps1 허용

사용: python3 tests/v178_test.py
결과: tests/v178_report.json
"""
import base64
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
import v177_test as V  # noqa: E402

ROOT = HERE.parent
CHECKS = []


def check(name, cond, detail=''):
    CHECKS.append({'name': name, 'ok': bool(cond), 'detail': '' if cond else str(detail)[:600]})
    print(('  ✓ ' if cond else '  ✗ ') + name + ('' if cond else f'  [{str(detail)[:300]}]'))


def main():
    code_text = (ROOT / 'gas-backend' / 'Code.gs').read_text(encoding='utf-8')
    app_text = (ROOT / 'app.js').read_text(encoding='utf-8')
    html_text = (ROOT / 'index.html').read_text(encoding='utf-8')
    sw_text = (ROOT / 'sw.js').read_text(encoding='utf-8')
    css_text = (ROOT / 'styles.css').read_text(encoding='utf-8')

    # ---------------------------------------------------------------
    # ⓪ 정적 — 버전·수정 지점
    # ---------------------------------------------------------------
    check('서버 버전은 1.7.6 유지(이번 배포는 화면만 · gas-backend/Code.gs 변경 없음)', "VERSION: '1.7.6'" in code_text)
    check('프런트 v1.7.8 · sw v16(church-task-talk-v16) · ?v=1.7.8 자산 · 앱 v1.7.8 표시',
          "var APP_VERSION = '1.7.8'" in app_text and "CACHE_NAME = 'church-task-talk-v16'" in sw_text
          and "SW_VERSION = '1.7.8'" in sw_text and 'app.js?v=1.7.8' in html_text and 'styles.css?v=1.7.8' in html_text
          and 'manifest.json?v=1.7.8' in html_text and '앱 v1.7.8' in html_text and './app.js?v=1.7.8' in sw_text)
    check('sw.js: wt-auth-v1·wt-thumb-v1 보존 상수 유지(activate 정리에서 제외)',
          "AUTH_CACHE_NAME = 'wt-auth-v1'" in sw_text and "THUMB_CACHE_NAME = 'wt-thumb-v1'" in sw_text
          and 'k !== AUTH_CACHE_NAME && k !== THUMB_CACHE_NAME' in sw_text)
    check('app.js: nasIsgnasUri 가 정규형 isgnas://open/?path= 를 만든다(return \'isgnas://open/?path=\' + encodeURIComponent)',
          "return 'isgnas://open/?path=' + encodeURIComponent(w);" in app_text
          and "return 'isgnas://open?path=' + encodeURIComponent(w);" not in app_text)
    check('app.js: 「윈도우 탐색기로 열기」 액션의 data-uri 검사도 isgnas://open/?path= 정규형',
          "indexOf('isgnas://open/?path=') !== 0" in app_text
          and "indexOf('isgnas://open?path=') !== 0" not in app_text)
    ip_re = re.compile(r'\b(?:192\.168|10\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b')
    for label, txt in (('Code.gs', code_text), ('app.js', app_text), ('index.html', html_text), ('sw.js', sw_text)):
        check(f'하드코딩 사설 IP 없음 ({label})', not ip_re.search(txt), ip_re.findall(txt)[:3])

    # ---------------------------------------------------------------
    # ① JS 생성 로직 (app.js 그대로 QuickJS 실행)
    # ---------------------------------------------------------------
    d = V.load_app_fns(app_text)
    ps1, setup, setup2, uninstall = d['ps1'], d['setup'], d['setup2'], d['uninstall']

    check('nasIsgnasUri(\\\\192.168.0.43) = isgnas://open/?path=%5C%5C192.168.0.43 (슬래시 정규형)',
          d['uri_root'] == 'isgnas://open/?path=%5C%5C192.168.0.43', d['uri_root'])
    check('nasIsgnasUri(\\\\192.168.0.43\\교회자료) = isgnas://open/?path=%5C%5C192.168.0.43%5C%EA%B5%90%ED%9A%8C%EC%9E%90%EB%A3%8C',
          d['uri_share'] == 'isgnas://open/?path=%5C%5C192.168.0.43%5C%EA%B5%90%ED%9A%8C%EC%9E%90%EB%A3%8C', d['uri_share'])
    check('nasIsgnasUri(\\\\192.168.0.43\\공유 폴더) — 공백 %20 · 한글 UTF-8',
          d['uri_space'] == 'isgnas://open/?path=%5C%5C192.168.0.43%5C%EA%B3%B5%EC%9C%A0%20%ED%8F%B4%EB%8D%94', d['uri_space'])
    check('nasIsgnasUri 하위 경로(\\\\192.168.0.43\\업무자료\\2026년\\주간) · smb:// 변환 모두 isgnas://open/?path= 정규형',
          d['uri_sub'].startswith('isgnas://open/?path=%5C%5C192.168.0.43%5C') and d['uri_sub'].endswith('%5C2026%EB%85%84%5C%EC%A3%BC%EA%B0%84')
          and d['uri_smb'] == 'isgnas://open/?path=%5C%5C192.168.0.43%5C%EC%97%85%EB%AC%B4%EC%9E%90%EB%A3%8C',
          (d['uri_sub'], d['uri_smb']))
    check('nasIsgnasUri: http(s)·빈 값·로컬 드라이브는 isgnas URI 를 만들지 않는다',
          d['uri_web'] == '' and d['uri_https'] == '' and d['uri_empty'] == '' and d['uri_local'] == '',
          (d['uri_web'], d['uri_https'], d['uri_empty'], d['uri_local']))
    check('URI 는 순수 ASCII · & · " 없음', all(ord(c) < 128 for c in d['uri_share']) and '&' not in d['uri_share'] and '"' not in d['uri_share'])
    check('setup cmd 는 입력과 무관하게 항상 같은 파일(교회 IP·경로 없음) · 순수 ASCII · CRLF',
          setup == setup2 and not ip_re.search(setup) and '192.168.0.43' not in setup and '교회자료' not in setup
          and all(ord(c) < 128 for c in setup) and '\r\n' in setup)

    # ---------------------------------------------------------------
    # ② SeongsanNAS_Setup.cmd — base64 → open_nas.ps1 · 레지스트리 %1 인용
    # ---------------------------------------------------------------
    sl = setup.split('\r\n')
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
    decoded = base64.b64decode(b64)
    check('Setup.cmd: base64 페이로드를 풀면 open_nas.ps1 과 바이트 그대로 일치(UTF-8 안전)',
          decoded.decode('ascii', errors='strict') == ps1 and all(ord(c) < 128 for c in ps1), (len(decoded), len(ps1)))
    reg_line = [l for l in sl if 'shell\\open\\command" /ve' in l and 'reg add' in l][0]
    expanded = reg_line.replace('%PS%', r'C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe')
    expanded = expanded.replace('%DIR%', r'C:\Users\테스터\AppData\Local\SeongsanNAS')
    expanded = expanded.replace('%%1', '%1')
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
    check('Setup.cmd: shell\\open\\command = powershell.exe … -File "<LOCALAPPDATA>\\SeongsanNAS\\open_nas.ps1" "%1" (리터럴 따옴표 · %1 안 삼켜짐)',
          reg_value == expected_cmd and '%DIR%' not in reg_value and '%PS%' not in reg_value and reg_value.endswith('"%1"'),
          reg_value)
    check('Setup.cmd: HKCU 만(관리자 권한 없음) · URL Protocol · URL:Seongsan NAS Explorer Launcher',
          'HKCU\\Software\\Classes\\isgnas' in setup and 'HKLM' not in setup and '"URL Protocol" /t REG_SZ' in setup
          and 'URL:Seongsan NAS Explorer Launcher' in setup)

    # ---------------------------------------------------------------
    # ③ open_nas.ps1 — 정규형 수용 · 파라미터 추출 · 견고화
    # ---------------------------------------------------------------
    check('ps1: 순수 ASCII · CRLF · param([Parameter(Position=0)][string]$Uri) 유지',
          all(ord(c) < 128 for c in ps1) and ps1.count('\r\n') >= 30
          and "param([Parameter(Position=0)][string]$Uri = '')" in ps1)
    check('ps1: 스킴 정규식 ^isgnas://open/?\\?([^#]*&)?path= — 슬래시 있음(브라우저 정규형)·없음(v1.7.7 형) 둘 다 허용',
          "if ($u -notmatch '^isgnas://open/?\\?([^#]*&)?path=') {" in ps1)
    check('ps1: path 값은 취약한 부분 문자열 자르기($u.Substring($prefix.Length)) 대신 (?:\?|&)path=([^&#]+) 정규식으로 추출',
          "if ($u -notmatch '(?:\\?|&)path=([^&#]+)') { Stop-WithMessage 'The isgnas:// link has no path= value.' }" in ps1
          and "$u.Substring($prefix.Length)" not in ps1 and "$prefix = " not in ps1)
    check('ps1: UnescapeDataString 으로 디코드 ([string]$Matches[1])',
          '$path = [System.Uri]::UnescapeDataString([string]$Matches[1])' in ps1)
    check('ps1: 앞뒤 공백·따옴표(" … " · \' … \') 제거 — 브라우저/셸이 인용부호를 붙여 넘겨도 통과',
          '$u = $u.Trim()' in ps1 and '($u[0] -eq [char]34 -and $u[$u.Length - 1] -eq [char]34)' in ps1
          and '($u[0] -eq [char]39 -and $u[$u.Length - 1] -eq [char]39)' in ps1
          and '$u = $u.Substring(1, $u.Length - 2).Trim()' in ps1)
    check('ps1: param $Uri 가 비면 $args[0] 도 받는다(-File 인자 전달 방식 차이 대비)',
          'if ([string]::IsNullOrWhiteSpace($u) -and $args.Count -gt 0) { $u = [string]$args[0] }' in ps1)
    check('ps1: 거부 시 받은 원문(raw)을 last_error.txt 에 남긴다 — $raw = $u · 최대 300자 · \'raw: \' 줄',
          '$raw = $u' in ps1 and 'if ($raw.Length -gt 300) { $raw = $raw.Substring(0, 300) + \'...\' }' in ps1
          and "if ($raw) { $lines += ('raw: ' + $raw) }" in ps1 and "Join-Path $dir 'last_error.txt'" in ps1)
    check('ps1: 거부 메시지 문구 유지(사용자가 v1.7.7 에서 본 문구 · 이제는 진짜 isgnas 가 아닌 링크에만)',
          "Stop-WithMessage 'This is not an isgnas:// link. Open the NAS with the Explorer button in the task app.'" in ps1
          and "Stop-WithMessage 'The isgnas:// link has no path= value.'" in ps1)
    ps_code = V.ps_strip_strings_comments(ps1)
    check('ps1: PowerShell 5.1 호환 — 코드(문자열·주석 제외)에 ?? · && · || · ? 삼항 · ::new( 없음',
          '??' not in ps_code and '&&' not in ps_code and '||' not in ps_code and '?' not in ps_code
          and '::new(' not in ps_code and '-Parallel' not in ps_code and '[string]::IsNullOrWhiteSpace' in ps_code)
    check('ps1: 문자열 보간 실행 없음(Invoke-Expression · iex · cmd /c · & explorer 없음)',
          all(k not in ps1 for k in ['Invoke-Expression', 'iex ', 'cmd /c', 'cmd.exe', '& explorer', '& $path', 'reg add', 'HKLM', 'RunAs']))
    check('ps1: explorer.exe 는 SystemRoot 경로 · ProcessStartInfo(UseShellExecute=$false) · 인자 "…" 로만 전달',
          "$psi.FileName = Join-Path $env:SystemRoot 'explorer.exe'" in ps1
          and 'New-Object System.Diagnostics.ProcessStartInfo' in ps1 and '$psi.UseShellExecute = $false' in ps1
          and '[System.Diagnostics.Process]::Start($psi) | Out-Null' in ps1)
    check('ps1: 끝 백슬래시·슬래시 정리 · 제어문자 거부 · .. 거부 · UNC 허용 정규식 유지',
          '$path = $path.TrimEnd([char[]]@([char]92, [char]47))' in ps1 and "if ($path -match '[\\x00-\\x1f\\x7f]')" in ps1
          and r"-match '\\\.\.(\\|$)'" in ps1 and "if ($path -notmatch $rx)" in ps1)
    check('ps1: 비밀번호·자격증명 저장 코드 없음',
          all(k not in ps1 for k in ['PSCredential', 'ConvertTo-SecureString', 'Get-Credential', 'cmdkey', 'net use', 'SaveCred', 'password=', 'Password=']))

    # 규칙 재현 — ps1 의 정규식을 그대로 뽑아 파이썬 re 로 같은 허용/거부 목록을 확인한다.
    ps1_lines = ps1.split('\r\n')
    ctrl_line = [l for l in ps1_lines if "if ($path -match '" in l][0]
    trav_line = [l for l in ps1_lines if 'Stop-WithMessage \'The NAS path contains ".."' in l][0]
    rx_line = [l for l in ps1_lines if l.strip().startswith('$rx = ')][0]
    uri_line = [l for l in ps1_lines if "-notmatch '^isgnas://open" in l][0]
    param_line = [l for l in ps1_lines if 'path=([^&#]+)' in l][0]
    ctrl_pat = V.ps_quote_scan(ctrl_line, "if ($path -match ")
    trav_pat = V.ps_quote_scan(trav_line, "$path -match ")
    rx_pat = V.ps_quote_scan(rx_line, '$rx = ')
    uri_pat = V.ps_quote_scan(uri_line, "$u -notmatch ")
    param_pat = V.ps_quote_scan(param_line, "$u -notmatch ")
    check('ps1 에서 뽑은 정규식: 스킴 ^isgnas://open/?\\?([^#]*&)?path= · 파라미터 (?:\?|&)path=([^&#]+)',
          uri_pat == '^isgnas://open/?\\?([^#]*&)?path=' and param_pat == '(?:\\?|&)path=([^&#]+)', (uri_pat, param_pat))

    def ps1_eval(uri):
        """ps1 의 검증 순서를 그대로 재현: 공백·따옴표 정리 → 스킴 정규식 → path 추출 → 디코드 → 제어문자 → TrimEnd → .. → 허용 정규식.
        거부면 (False, 이유, 로그에 남을 raw) 를 돌려준다."""
        u = uri.strip()
        while len(u) >= 2 and ((u[0] == '"' and u[-1] == '"') or (u[0] == "'" and u[-1] == "'")):
            u = u[1:-1].strip()
        raw = u if len(u) <= 300 else u[:300] + '...'
        if not re.search(uri_pat, u, re.I):
            return False, 'prefix', raw
        m2 = re.search(param_pat, u, re.I)
        if not m2:
            return False, 'no-path', raw
        p = unquote(m2.group(1))
        if re.search(ctrl_pat, p):
            return False, 'ctrl', raw
        p = p.rstrip('\\/')
        if len(p) < 3 or re.search(trav_pat, p):
            return False, 'len/trav', raw
        if not re.search(rx_pat, p):
            return False, 'allowlist', raw
        return True, p, raw

    BS = '\\'
    # --- 브리프 필수 사례 (실제 Windows 브라우저가 넘기는 형태 포함) ---
    req_cases = [
        ('isgnas://open?path=%5C%5C192.168.0.43', BS * 2 + '192.168.0.43'),
        ('isgnas://open/?path=%5C%5C192.168.0.43', BS * 2 + '192.168.0.43'),
        ('isgnas://open/?path=%5C%5C192.168.0.43%5C%EA%B5%90%ED%9A%8C%EC%9E%90%EB%A3%8C', BS * 2 + '192.168.0.43' + BS + '교회자료'),
        ('"isgnas://open/?path=%5C%5C192.168.0.43"', BS * 2 + '192.168.0.43'),
        ('isgnas://open/?foo=bar&path=%5C%5C192.168.0.43', BS * 2 + '192.168.0.43'),
    ]
    for uri, exp in req_cases:
        ok, got, raw = ps1_eval(uri)
        check(f'필수 허용: {uri} → explorer 에 "{exp}" 전달', ok and got == exp, (ok, got))

    # --- 추가 허용 ---
    more_good = [
        ("'isgnas://open/?path=%5C%5C192.168.0.43'", BS * 2 + '192.168.0.43'),
        ('  isgnas://open/?path=%5C%5C192.168.0.43  ', BS * 2 + '192.168.0.43'),
        ('  "isgnas://open/?path=%5C%5C192.168.0.43"  ', BS * 2 + '192.168.0.43'),
        ('ISGNAS://OPEN/?PATH=%5C%5C192.168.0.43', BS * 2 + '192.168.0.43'),
        ('isgnas://open?foo=bar&path=%5C%5C192.168.0.43', BS * 2 + '192.168.0.43'),
        ('isgnas://open/?a=1&b=2&path=%5C%5C192.168.0.43%5C%EC%97%85%EB%AC%B4', BS * 2 + '192.168.0.43' + BS + '업무'),
        ('isgnas://open/?path=%5C%5C192.168.0.43%5C', BS * 2 + '192.168.0.43'),
        ('isgnas://open/?path=%5C%5C192.168.0.43%5C/', BS * 2 + '192.168.0.43'),
        ('isgnas://open/?path=%5C%5C192.168.0.43%5C%EA%B5%90%ED%9A%8C%EC%9E%90%EB%A3%8C%5C/', BS * 2 + '192.168.0.43' + BS + '교회자료'),
        ('isgnas://open/?path=\\\\192.168.0.43\\교회자료', BS * 2 + '192.168.0.43' + BS + '교회자료'),
        ('isgnas://open/?path=%5C%5C192.168.0.43%5C%EA%B3%B5%EC%9C%A0%20%ED%8F%B4%EB%8D%94', BS * 2 + '192.168.0.43' + BS + '공유 폴더'),
    ]
    for uri, exp in more_good:
        ok, got, raw = ps1_eval(uri)
        check(f'허용: {uri} → "{exp}"', ok and got == exp, (ok, got))

    # --- 앱이 만든 URI 그대로 통과 ---
    for key in ('uri_root', 'uri_share', 'uri_space', 'uri_sub', 'uri_smb'):
        ok, got, raw = ps1_eval(d[key])
        check(f'앱 생성 URI 통과({key}): {d[key]}', ok and got == unquote(d[key].split('path=', 1)[1]), (ok, got))

    # --- 거부 ---
    bad = [
        ('http://iseongsan7.ipdisk.co.kr', 'prefix'),
        ('isgnas://open?pathx=%5C%5Cserver', 'prefix'),
        ('isgnas://open/?pathx=%5C%5Cserver', 'prefix'),
        ('isgnas://open/?foo=%5C%5Cserver', 'prefix'),
        ('isgnas://open/', 'prefix'),
        ('', 'prefix'),
        ('"isgnas://open/?path=%5C%5Cserver"x', 'prefix'),
        ('isgnas://open/?path=', 'no-path'),
        ('isgnas://open/?path=&x=1', 'no-path'),
        ('isgnas://open/?path=%5C%5Cserver%5C..%5Cx', 'len/trav'),
        ('isgnas://open/?path=%5C%5Cserver%5Cshare%5C..', 'len/trav'),
        ('isgnas://open/?path=%5C%5Cserver%5Cx%0A', 'ctrl'),
        ('isgnas://open/?path=C%3A%5CWindows', 'allowlist'),
        ('isgnas://open/?path=%5C%5Cserver%5Cshare%26calc.exe', 'allowlist'),
        ('isgnas://open/?path=%5C%5Cserver%5Cshare%7Ccalc', 'allowlist'),
        ('isgnas://open/?path=%5C%5Cserver%2Fshare', 'allowlist'),
        ('isgnas://open/?path=%5C%5C', 'len/trav'),
        ('isgnas://open/?path=%5C%5Cserver%5Cshare%22x', 'allowlist'),
        ('isgnas://open/?path=%5C%5Cserver%5Cshare%3Bx', 'allowlist'),
    ]
    for uri, why in bad:
        ok, got, raw = ps1_eval(uri)
        check(f'거부({why}): {uri!r}', not ok and got == why, (ok, got))

    # --- 거부 시 last_error.txt 에 남는 raw (원인 추적용) ---
    ok, why, raw = ps1_eval('isgnas://open/?path=C%3A%5CWindows')
    check('거부 로그: 받은 원문이 raw 에 그대로 남는다(다음에 무엇이 오든 1초 안에 원인 확인)',
          (not ok) and raw == 'isgnas://open/?path=C%3A%5CWindows' and why == 'allowlist', (ok, why, raw))
    ok, why, raw = ps1_eval('not-a-link')
    check('거부 로그: isgnas 가 아닌 인자도 raw 에 그대로 남는다(prefix 거부)',
          (not ok) and why == 'prefix' and raw == 'not-a-link', (ok, why, raw))
    ok, why, raw = ps1_eval('"isgnas://open/?path=%5C%5Cserver"')
    check('거부 로그: 인용부호는 정리된 뒤의 원문이 남는다', raw == 'isgnas://open/?path=%5C%5Cserver', raw)
    long_uri = 'isgnas://open/?path=' + 'A' * 400
    ok, why, raw = ps1_eval(long_uri)
    check('거부 로그: 아주 긴 입력은 300자 + "..." 로 잘라 기록(파일 비대화 방지)',
          raw.endswith('...') and len(raw) == 303 and raw.startswith('isgnas://open/?path=AAA'), (len(raw), raw[-10:]))

    # ---------------------------------------------------------------
    # ④ SeongsanNAS_Uninstall.cmd 그대로
    # ---------------------------------------------------------------
    check('Uninstall.cmd: 순수 ASCII · HKCU\\Software\\Classes\\isgnas 삭제 · %LOCALAPPDATA%\\SeongsanNAS 삭제',
          all(ord(c) < 128 for c in uninstall) and 'reg delete "HKCU\\Software\\Classes\\isgnas" /f' in uninstall
          and 'rmdir /s /q "%LOCALAPPDATA%\\SeongsanNAS"' in uninstall and 'HKLM' not in uninstall)

    # ---------------------------------------------------------------
    # ⑤ 모의 백엔드 — 저장된 한글 공유폴더 → 정규형 URI → ps1 허용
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
    r_kor = env.ok('settings.myNas.update', tp1, nasPcPath=BS * 2 + '192.168.0.43' + BS + '교회자료')
    ctx = quickjs.Context()
    a = app_text.index('  function nasPcWindowsPath(pc) {')
    b = app_text.index('  /* FTP URL 파싱')
    uri_from_saved = json.loads(ctx.eval(V.BTOA_POLY + '\n' + app_text[a:b] + '\nJSON.stringify(nasIsgnasUri(%s))' % json.dumps(r_kor['myNas']['pcPath'])))
    check('저장된 myNas.pcPath(\\\\192.168.0.43\\교회자료) → isgnas://open/?path=%5C%5C192.168.0.43%5C%EA%B5%90%ED%9A%8C%EC%9E%90%EB%A3%8C',
          uri_from_saved == 'isgnas://open/?path=%5C%5C192.168.0.43%5C%EA%B5%90%ED%9A%8C%EC%9E%90%EB%A3%8C', uri_from_saved)
    ok, got, raw = ps1_eval(uri_from_saved)
    check('그 URI 를 ps1 규칙이 허용 → explorer 에 \\\\192.168.0.43\\교회자료 전달', ok and got == BS * 2 + '192.168.0.43' + BS + '교회자료', (ok, got))
    # 브라우저가 정규화해서 넘기는 형태(같은 URI 그대로)도 통과
    ok2, got2, _ = ps1_eval(uri_from_saved)
    check('브라우저 정규형 그대로(슬래시 포함)도 같은 폴더로 열림', ok2 and got2 == got, (ok2, got2))

    # ---------------------------------------------------------------
    # 리포트
    # ---------------------------------------------------------------
    passed = sum(1 for c in CHECKS if c['ok'])
    failed = len(CHECKS) - passed
    report = {'passed': passed, 'failed': failed, 'total': len(CHECKS), 'checks': CHECKS,
              'generated': {'setup_len': len(setup), 'ps1_len': len(ps1), 'b64_lines': len(b64_lines)}}
    (HERE / 'v178_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'\n=== v1.7.8 검증: {passed}/{len(CHECKS)} 통과, 실패 {failed} ===')
    return 0 if failed == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
