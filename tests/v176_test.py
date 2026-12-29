#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v1.7.6 백엔드 검증 — NAS 루트 UNC(\\\\192.168.0.43) · 휴대폰 http(s) 주소 허용.
 · 정적: 버전 1.7.6 · sw v14 · ?v=1.7.6 자산 · wt-auth-v1·wt-thumb-v1 보존 · 사설 IP·주소 하드코딩 없음 · 새 함수/요소
 · PC 경로(nasPcPath): 루트 UNC \\\\192.168.0.43(끝 \\ 선택 → 정리) · \\\\서버\\공유폴더\\하위 허용, javascript:/data:/vbscript:/file:/ftp: 거부
 · 휴대폰 접속 주소(nasMobileFtpUrl): http:// · https:// 허용(그대로 저장) · ftp/ftps/sftp·호스트 → ftp:// 정규화 유지 · 자격증명 포함 URL 거부
 · 비밀번호 필드(어떤 이름이든) 거부 · 관리자 공통 기본값(루트 UNC · http) · 본인 덮어쓰기 · 비관리자 격리 · 차단('N')
 · dataVersion·CacheService 스냅샷 무효화 · 응답 <1,000ms

사용: python3 tests/v176_test.py
결과: tests/v176_report.json
"""
import json
import pathlib
import re
import sys
import time
from datetime import datetime

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_tests as T  # noqa: E402

ROOT = HERE.parent
CHECKS = []


def check(name, cond, detail=''):
    CHECKS.append({'name': name, 'ok': bool(cond), 'detail': '' if cond else str(detail)[:500]})
    print(('  ✓ ' if cond else '  ✗ ') + name + ('' if cond else f'  [{str(detail)[:300]}]'))


def table(env, key):
    return json.loads(env.ctx.eval('JSON.stringify(readTable_(%s))' % json.dumps(key)))


def member_row(env, member_id):
    rows = table(env, 'MEMBERS')
    hits = [r for r in rows if str(r.get('id')) == str(member_id)]
    return hits[0] if hits else {}


def main():
    env = T.Env()
    T.set_kst(env, datetime.fromisoformat('2026-12-30T10:00:00+09:00'))  # 수 10:00 (업무 시간)

    # ---------------------------------------------------------------
    # ⓪ 정적 검사
    # ---------------------------------------------------------------
    code_text = (ROOT / 'gas-backend' / 'Code.gs').read_text(encoding='utf-8')
    app_text = (ROOT / 'app.js').read_text(encoding='utf-8')
    html_text = (ROOT / 'index.html').read_text(encoding='utf-8')
    sw_text = (ROOT / 'sw.js').read_text(encoding='utf-8')
    css_text = (ROOT / 'styles.css').read_text(encoding='utf-8')
    check('서버 버전 v1.7.6', "VERSION: '1.7.6'" in code_text)
    check('프런트 v1.7.6 · sw v14 · ?v=1.7.6 자산',
          "var APP_VERSION = '1.7.6'" in app_text and "CACHE_NAME = 'church-task-talk-v14'" in sw_text
          and "SW_VERSION = '1.7.6'" in sw_text and 'app.js?v=1.7.6' in html_text and '앱 v1.7.6' in html_text)
    check('sw.js: wt-auth-v1·wt-thumb-v1 캐시 보존 상수 유지(activate 정리에서 제외)',
          "AUTH_CACHE_NAME = 'wt-auth-v1'" in sw_text and "THUMB_CACHE_NAME = 'wt-thumb-v1'" in sw_text
          and 'k !== AUTH_CACHE_NAME && k !== THUMB_CACHE_NAME' in sw_text)
    ip_re = re.compile(r'\b(?:192\.168|10\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b')
    for label, txt in (('Code.gs', code_text), ('app.js', app_text), ('index.html', html_text), ('sw.js', sw_text), ('styles.css', css_text)):
        check(f'하드코딩 사설 IP 없음 ({label})', not ip_re.search(txt), ip_re.findall(txt)[:3])
        check(f'NAS 주소 하드코딩 없음 ({label})', "nasPortalUrl: 'http" not in txt and "nasUrl: 'http" not in txt and "nasPcPath: '\\\\\\\\\\\\\\\\" not in txt)
    check('서버: 루트 UNC 허용 정규식(공유폴더 선택) · normalizeNasMobileFtpUrl_ http(s) 분기',
          "if (/^https?:\\/\\//i.test(s)) return normalizeNasUrl_(s);" in code_text
          and "/^\\\\\\\\[A-Za-z0-9._-]+(?:\\\\[^\\\\/:*?\"<>|\\r\\n]+)*\\\\?$/.test(s)" in code_text
          and "if (/^\\\\\\\\[A-Za-z0-9._-]+\\\\$/.test(s)) s = s.slice(0, -1);" in code_text)
    check('프런트: 루트 UNC·모바일 http(s) 헬퍼 · 열기 액션 · 인라인 오류 요소',
          all(k in app_text for k in ['function nasPcIsRootUnc', 'function nasMobileIsWebUrl', 'function nasUrlHost',
                                      "case 'open-nas-mobile-url'", 'function setNasFormError', 'function setAdminNasError',
                                      'id="myNasError"', 'id="systemFormError"', 'class="form-error admin-nas-error']))
    check('프런트: 모바일 패널 http(s) 분기(주소 복사·열기 ↗·FTP 앱 안내·ftp:/스킴은 기존 4행 유지)',
          'nasMobileUrlText' in app_text and 'nasMobileOpenBtn' in app_text and 'nasMobileFtpNote' in app_text
          and 'FTP 앱으로 열기' in app_text and 'window.open(murl, \'_blank\', \'noopener,noreferrer\')' in app_text)
    check('프런트: PC 패널 루트 UNC 안내(공유 폴더 목록)·.bat·Win+R 안내 유지',
          'nasPcRootNote' in app_text and '공유 폴더 목록' in app_text and 'Win + R' in app_text and 'nasPcBatCopyBtn' in app_text)
    check('프런트: 오류 문구에 루트 UNC·http 안내',
          'PC 내부 접속망 주소는 \\\\\\\\서버 · \\\\\\\\서버\\\\공유폴더 · smb:// · http:// · https:// 형식만' in app_text
          and '휴대폰 접속 주소는 http:// · https:// · ftp:// · ftps:// · sftp:// 또는' in app_text)
    check('styles.css: v1.7.6 인라인 오류(.form-error) 스타일', '.form-error' in css_text and '.form-error[hidden]' in css_text)

    # ---------------------------------------------------------------
    # 준비
    # ---------------------------------------------------------------
    env.ctx.eval('__driveItem("folder", "인천성산교회 행정 파일 공용", ""); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_NAME", "정광연"); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_ROLE", "목사");')
    env.fn('firstSetup')
    admin_token = json.loads(env.fn('showSetupInfo'))['adminInviteUrl'].split('#token=')[1]
    admin_id = env.ok('sync', admin_token)['me']['id']

    p1 = env.ok('member.add', admin_token, name='이교역', role='전도사', group='pastor')['member']
    o1 = env.ok('member.add', admin_token, name='김사무', role='권사', group='office')['member']
    tp1, to1, ip1, io1 = p1['token'], o1['token'], p1['id'], o1['id']

    ping = env.call_raw('ping')
    check('ping: version 1.7.6', ping['ok'] and ping['data']['version'] == '1.7.6', ping)

    # ---------------------------------------------------------------
    # ① 루트 UNC(\\192.168.0.43) — PC 내부 접속망 주소
    # ---------------------------------------------------------------
    r_root = env.ok('settings.myNas.update', tp1, nasPcPath='\\\\192.168.0.43')
    my_root = r_root['myNas']
    check('루트 UNC \\\\192.168.0.43 저장: pcPathOwn=pcPath=\\\\192.168.0.43 · pcPathSource=own · enabled=true',
          my_root['pcPathOwn'] == '\\\\192.168.0.43' and my_root['pcPath'] == '\\\\192.168.0.43'
          and my_root['pcPathSource'] == 'own' and my_root['enabled'] is True, my_root)
    check('루트 UNC 시트 저장값 그대로', member_row(env, ip1).get('nasPcPath') == '\\\\192.168.0.43', member_row(env, ip1).get('nasPcPath'))

    r_root_slash = env.ok('settings.myNas.update', tp1, nasPcPath='\\\\192.168.0.43\\')
    check('루트 UNC 끝 백슬래시(\\\\192.168.0.43\\) → 떼고 \\\\192.168.0.43 로 정리',
          r_root_slash['myNas']['pcPathOwn'] == '\\\\192.168.0.43', r_root_slash['myNas'])

    for g, exp in [('\\\\nas-host', '\\\\nas-host'), ('\\\\NAS-01', '\\\\NAS-01'), ('\\\\192.168.0.43\\', '\\\\192.168.0.43'),
                   ('\\\\192.168.0.43\\업무자료', '\\\\192.168.0.43\\업무자료'),
                   ('\\\\192.168.0.43\\업무자료\\', '\\\\192.168.0.43\\업무자료\\'),
                   ('\\\\192.168.0.43\\share\\sub\\하위', '\\\\192.168.0.43\\share\\sub\\하위'),
                   ('\\\\192.168.0.43\\공유 폴더', '\\\\192.168.0.43\\공유 폴더'),
                   ('  \\\\192.168.0.43  ', '\\\\192.168.0.43'),
                   ('smb://192.168.0.43', 'smb://192.168.0.43'), ('smb://192.168.0.43/업무자료', 'smb://192.168.0.43/업무자료'),
                   ('http://192.168.0.43', 'http://192.168.0.43'), ('https://nas.internal.test/path?x=1', 'https://nas.internal.test/path?x=1')]:
        r = env.ok('settings.myNas.update', tp1, nasPcPath=g)
        check(f'PC 경로 허용: {g.strip()[:34]} → {exp}', r['myNas']['pcPathOwn'] == exp and r['myNas']['pcPath'] == exp
              and r['myNas']['pcPathSource'] == 'own', r['myNas'])

    bad_pc = ['\\\\', '\\\\192.168.0.43\\\\', '\\\\192.168.0.43\\share\\\\', '\\\\bad host', '\\\\192.168.0.43\\a/b',
              '\\\\user:pass@192.168.0.43', '\\\\192.168.0.43\\업무:자료', '\\\\192.168.0.43\\업무*자료',
              'javascript:alert(1)', 'data:text/html,<b>x</b>', 'vbscript:msgbox(1)', 'file:///C:/Windows', 'ftp://192.168.0.43/x',
              'http://user:pass@192.168.0.43', 'http://user@192.168.0.43', 'smb://user:pass@192.168.0.43/share',
              '192.168.0.43', '192.168.0.43\\share', 'https://nas example.test/', 'x' * 301]
    for b in bad_pc:
        rb = env.call_raw('settings.myNas.update', tp1, nasPcPath=b)
        check(f'PC 경로 거부: {b[:32]}', rb['ok'] is False and rb['code'] == 'BAD_REQUEST', rb)
    check('PC 경로 거부 오류 문구에 루트 UNC 안내(\\서버 · \\서버\공유폴더)', '\\\\서버 · \\\\서버\\공유폴더' in (rb.get('error') or ''), rb.get('error'))
    check('PC 경로 거부 후 저장값은 마지막 허용값 그대로', member_row(env, ip1).get('nasPcPath') == 'https://nas.internal.test/path?x=1', member_row(env, ip1).get('nasPcPath'))
    check('PC 경로 300자 허용(루트 UNC + 긴 하위) · 301자 거부',
          env.ok('settings.myNas.update', tp1, nasPcPath='\\\\192.168.0.43\\' + ('a' * 285))['myNas']['pcPathOwn'].startswith('\\\\192.168.0.43\\')
          and env.call_raw('settings.myNas.update', tp1, nasPcPath='\\\\192.168.0.43\\' + ('a' * 286))['ok'] is False)

    # ---------------------------------------------------------------
    # ② 휴대폰 http(s) 주소 — http://iseongsan7.ipdisk.co.kr
    # ---------------------------------------------------------------
    r_http = env.ok('settings.myNas.update', tp1, nasMobileFtpUrl='http://iseongsan7.ipdisk.co.kr')
    my_http = r_http['myNas']
    check('휴대폰 http 주소 저장: mobileFtpUrlOwn=mobileFtpUrl=http://iseongsan7.ipdisk.co.kr · mobileFtpSource=own',
          my_http['mobileFtpUrlOwn'] == 'http://iseongsan7.ipdisk.co.kr' and my_http['mobileFtpUrl'] == 'http://iseongsan7.ipdisk.co.kr'
          and my_http['mobileFtpSource'] == 'own', my_http)
    check('http 주소 시트 저장값 그대로', member_row(env, ip1).get('nasMobileFtpUrl') == 'http://iseongsan7.ipdisk.co.kr', member_row(env, ip1).get('nasMobileFtpUrl'))

    for g, exp in [('http://iseongsan7.ipdisk.co.kr', 'http://iseongsan7.ipdisk.co.kr'),
                   ('https://iseongsan7.ipdisk.co.kr', 'https://iseongsan7.ipdisk.co.kr'),
                   ('http://iseongsan7.ipdisk.co.kr/', 'http://iseongsan7.ipdisk.co.kr/'),
                   ('http://iseongsan7.ipdisk.co.kr/ipdisk/', 'http://iseongsan7.ipdisk.co.kr/ipdisk/'),
                   ('http://192.168.0.43:8080', 'http://192.168.0.43:8080'),
                   ('https://nas.example.test/path?x=1', 'https://nas.example.test/path?x=1'),
                   ('  http://iseongsan7.ipdisk.co.kr  ', 'http://iseongsan7.ipdisk.co.kr'),
                   ('ftp://iseongsan7.ipdisk.co.kr:21/업무자료', 'ftp://iseongsan7.ipdisk.co.kr:21/업무자료'),
                   ('iseongsan7.ipdisk.co.kr', 'ftp://iseongsan7.ipdisk.co.kr'),
                   ('iseongsan7.ipdisk.co.kr:2121/업무자료', 'ftp://iseongsan7.ipdisk.co.kr:2121/업무자료')]:
        r = env.ok('settings.myNas.update', tp1, nasMobileFtpUrl=g)
        check(f'휴대폰 주소 허용: {g.strip()[:36]} → {exp}', r['myNas']['mobileFtpUrlOwn'] == exp and r['myNas']['mobileFtpUrl'] == exp
              and r['myNas']['mobileFtpSource'] == 'own', r['myNas'])

    bad_mob = ['javascript:alert(1)', 'data:text/html,x', 'vbscript:msgbox(1)', 'file:///C:/x', 'gopher://host/x',
               'http://user:pass@iseongsan7.ipdisk.co.kr', 'http://user@iseongsan7.ipdisk.co.kr', 'https://u:p@host/x',
               'ftp://u:p@host/x', 'http://bad host/x', 'http://', 'https://', 'http://host/a b', 'x' * 301,
               'ftp://host:70000/x', 'host:0/x', '//host/share']
    for b in bad_mob:
        rb = env.call_raw('settings.myNas.update', tp1, nasMobileFtpUrl=b)
        check(f'휴대폰 주소 거부: {b[:32]}', rb['ok'] is False and rb['code'] == 'BAD_REQUEST', rb)
    check('휴대폰 주소 거부 오류 문구에 http:// · https:// 안내', 'http:// · https://' in (rb.get('error') or ''), rb.get('error'))
    check('휴대폰 주소 거부 후 저장값은 마지막 허용값 그대로', member_row(env, ip1).get('nasMobileFtpUrl') == 'ftp://iseongsan7.ipdisk.co.kr:2121/업무자료', member_row(env, ip1).get('nasMobileFtpUrl'))

    # 기존 웹 주소(nasUrl)는 여전히 http(s)만
    check('기존 nasUrl 은 그대로 http(s)만: \\\\192.168.0.43 거부',
          env.call_raw('settings.myNas.update', tp1, nasUrl='\\\\192.168.0.43')['ok'] is False)

    # ---------------------------------------------------------------
    # ③ 비밀번호 필드 거부(어떤 이름이든) · 자격증명
    # ---------------------------------------------------------------
    for key in ['password', 'nasPassword', 'ftpPassword', 'nasPcPassword', 'mobilePassword', 'smbPass', 'nas_pw', 'passwd', 'passphrase', 'ftpPw']:
        rp = env.call_raw('settings.myNas.update', tp1, nasPcPath='\\\\192.168.0.43', nasMobileFtpUrl='http://iseongsan7.ipdisk.co.kr', **{key: 'superSecret123'})
        check(f'비밀번호 필드 거부: {key}', rp['ok'] is False and rp['code'] == 'BAD_REQUEST', rp)
    check('교역자 시트에 비밀번호 문자열 없음', 'superSecret123' not in json.dumps(table(env, 'MEMBERS'), ensure_ascii=False))
    rp_empty = env.ok('settings.myNas.update', tp1, nasPcPath='\\\\192.168.0.43', nasMobileFtpUrl='http://iseongsan7.ipdisk.co.kr', nasPassword='')
    check('빈 비밀번호 키는 조용히 무시(성공·응답에 비밀번호 없음)',
          rp_empty['myNas']['pcPathOwn'] == '\\\\192.168.0.43' and rp_empty['myNas']['mobileFtpUrlOwn'] == 'http://iseongsan7.ipdisk.co.kr'
          and 'superSecret123' not in json.dumps(rp_empty).lower(), rp_empty)

    # ---------------------------------------------------------------
    # ④ 관리자 공통 기본값 — 루트 UNC + http 주소
    # ---------------------------------------------------------------
    check('공통 기본값: 비관리자 변경 → FORBIDDEN',
          env.call_raw('settings.update', to1, nasDefaultPcPath='\\\\192.168.0.43')['code'] == 'FORBIDDEN')
    upd = env.ok('settings.update', admin_token,
                 nasDefaultPcPath='\\\\192.168.0.43', nasDefaultMobileFtpUrl='http://iseongsan7.ipdisk.co.kr')
    check('공통 기본값 저장: nasDefaultPcPath=\\\\192.168.0.43 · nasDefaultMobileFtpUrl=http://iseongsan7.ipdisk.co.kr',
          upd['settings']['nasDefaultPcPath'] == '\\\\192.168.0.43'
          and upd['settings']['nasDefaultMobileFtpUrl'] == 'http://iseongsan7.ipdisk.co.kr', upd['settings'].get('nasDefaultPcPath'))
    s_default = env.ok('sync', to1)
    mn = s_default['myNas']
    check('빈 멤버(김사무): 공통 루트 UNC·http 주소가 기본값으로 적용(default·enabled=true)',
          mn['pcPath'] == '\\\\192.168.0.43' and mn['pcPathSource'] == 'default'
          and mn['mobileFtpUrl'] == 'http://iseongsan7.ipdisk.co.kr' and mn['mobileFtpSource'] == 'default'
          and mn['enabled'] is True and mn['pcPathOwn'] == '' and mn['mobileFtpUrlOwn'] == '', mn)
    check('일반 멤버 sync settings 에도 공통 기본값 내려옴',
          s_default['settings'].get('nasDefaultPcPath') == '\\\\192.168.0.43'
          and s_default['settings'].get('nasDefaultMobileFtpUrl') == 'http://iseongsan7.ipdisk.co.kr')
    check('관리자 공통 기본값에 루트 UNC 끝 백슬래시 → 정리해 저장',
          env.ok('settings.update', admin_token, nasDefaultPcPath='\\\\192.168.0.43\\')['settings']['nasDefaultPcPath'] == '\\\\192.168.0.43')

    # ---------------------------------------------------------------
    # ⑤ 본인이 직접 덮어쓰기(override) · 비우면 기본값 복귀
    # ---------------------------------------------------------------
    s_o_own = env.ok('settings.myNas.update', to1, nasPcPath='\\\\192.168.0.50', nasMobileFtpUrl='https://own-nas.example.test')
    own = s_o_own['myNas']
    check('본인 덮어쓰기: 개인 루트 UNC·https 가 공통 기본값보다 우선(own)',
          own['pcPath'] == '\\\\192.168.0.50' and own['pcPathOwn'] == '\\\\192.168.0.50' and own['pcPathSource'] == 'own'
          and own['mobileFtpUrl'] == 'https://own-nas.example.test' and own['mobileFtpSource'] == 'own', own)
    check('본인 덮어쓰기 시트 반영', member_row(env, io1).get('nasPcPath') == '\\\\192.168.0.50'
          and member_row(env, io1).get('nasMobileFtpUrl') == 'https://own-nas.example.test', member_row(env, io1))
    s_o_clear = env.ok('settings.myNas.update', to1, nasPcPath='', nasMobileFtpUrl='')
    check('본인 값 비우면 공통 기본값(루트 UNC·http)으로 복귀(default)',
          s_o_clear['myNas']['pcPath'] == '\\\\192.168.0.43' and s_o_clear['myNas']['pcPathSource'] == 'default'
          and s_o_clear['myNas']['mobileFtpUrl'] == 'http://iseongsan7.ipdisk.co.kr' and s_o_clear['myNas']['mobileFtpSource'] == 'default',
          s_o_clear['myNas'])

    # 관리자 멤버 지정에서도 루트 UNC·http 허용
    r_adm = env.ok('admin.member.nas.update', admin_token, memberId=io1, nasPcPath='\\\\192.168.0.43', nasMobileFtpUrl='http://iseongsan7.ipdisk.co.kr')
    check('관리자 멤버 지정: 루트 UNC·http 주소 저장·개인 지정(own)',
          r_adm['member']['nas']['pcPathOwn'] == '\\\\192.168.0.43' and r_adm['member']['nas']['pcPathSource'] == 'own'
          and r_adm['member']['nas']['mobileFtpUrlOwn'] == 'http://iseongsan7.ipdisk.co.kr', r_adm['member']['nas'])
    bad_adm = env.call_raw('admin.member.nas.update', admin_token, memberId=io1, nasPcPath='javascript:alert(1)')
    check('관리자 멤버 지정: javascript: 거부', bad_adm['ok'] is False and bad_adm['code'] == 'BAD_REQUEST', bad_adm)

    # ---------------------------------------------------------------
    # ⑥ 격리 · 차단 · 캐시 무효화 · 시간
    # ---------------------------------------------------------------
    s_p1 = env.ok('sync', tp1)
    check('비관리자 sync: 다른 멤버(김사무) 주소 비노출·본인 것만',
          'own-nas.example.test' not in json.dumps(s_p1, ensure_ascii=False)
          and s_p1['myNas']['pcPathOwn'] == '\\\\192.168.0.43' and s_p1['myNas']['mobileFtpUrlOwn'] == 'http://iseongsan7.ipdisk.co.kr',
          s_p1['myNas'])
    check('비관리자 sync: members[] 에 token·nas·nasPcPath 키 없음',
          all('token' not in m and 'nas' not in m and 'nasPcPath' not in m for m in s_p1.get('members', [])))
    lst = env.ok('admin.members.list', admin_token)
    check('admin.members.list: 멤버 nas 새 필드 포함(pcPathOwn·mobileFtpUrlOwn)',
          any(m['id'] == io1 and m['nas']['pcPath'] == '\\\\192.168.0.43' and m['nas']['mobileFtpUrl'] == 'http://iseongsan7.ipdisk.co.kr' for m in lst['members']))

    # 차단('N') → 루트 UNC·http 값 보존·enabled=false
    env.ok('admin.member.nas.update', admin_token, memberId=ip1, nasEnabled='N')
    s_blk = env.ok('sync', tp1)['myNas']
    check("차단('N'): disabledByAdmin=true·enabled=false·루트 UNC·http 값 보존",
          s_blk['disabledByAdmin'] is True and s_blk['enabled'] is False
          and s_blk['pcPathOwn'] == '\\\\192.168.0.43' and s_blk['mobileFtpUrlOwn'] == 'http://iseongsan7.ipdisk.co.kr', s_blk)
    check('차단 상태: 본인 수정 → FORBIDDEN', env.call_raw('settings.myNas.update', tp1, nasPcPath='\\\\192.168.0.9')['code'] == 'FORBIDDEN')
    env.ok('admin.member.nas.update', admin_token, memberId=ip1, nasEnabled='Y')
    check("허용 복원('Y'): 루트 UNC·http 그대로 enabled=true",
          env.ok('sync', tp1)['myNas']['enabled'] is True and env.ok('sync', tp1)['myNas']['pcPath'] == '\\\\192.168.0.43')

    dv_before = env.ok('sync', tp1).get('dataVersion')
    t0 = time.perf_counter()
    r_upd = env.ok('settings.myNas.update', tp1, nasPcPath='\\\\192.168.0.43\\', nasMobileFtpUrl='http://iseongsan7.ipdisk.co.kr/')
    upd_ms = (time.perf_counter() - t0) * 1000
    dv_after = r_upd.get('dataVersion') or env.ok('sync', tp1).get('dataVersion')
    check('저장 시 dataVersion 갱신 · 옛 버전 since sync 는 최신값 반환', bool(dv_after) and dv_after != dv_before, (dv_before, dv_after))
    check('새 dataVersion sync(since): 경량 unchanged', env.ok('sync', tp1, since=dv_after).get('unchanged') is True)
    snap_val = env.ctx.eval('(function(){var s=snapshotGet_("MEMBERS"); if(!s) return "nosnap"; var r=s.filter(function(m){return m.id===' + json.dumps(ip1) + ';})[0]; return r ? (r.nasPcPath + "|" + r.nasMobileFtpUrl) : "none";})()')
    snap_val = json.loads(json.dumps(snap_val))
    check('CacheService MEMBERS 스냅샷에 새 루트 UNC·http 반영', json.loads(json.dumps(snap_val)) == '\\\\192.168.0.43|http://iseongsan7.ipdisk.co.kr/', snap_val)

    t1 = time.perf_counter()
    for _ in range(5):
        env.ok('sync', tp1)
    sync_ms = (time.perf_counter() - t1) * 1000 / 5
    check('<1,000ms: sync·NAS 저장(모의 백엔드 실행 시간)', sync_ms < 1000 and upd_ms < 1000, (round(sync_ms, 1), round(upd_ms, 1)))

    # ---------------------------------------------------------------
    # 리포트
    # ---------------------------------------------------------------
    passed = sum(1 for c in CHECKS if c['ok'])
    failed = len(CHECKS) - passed
    report = {'passed': passed, 'failed': failed, 'total': len(CHECKS), 'checks': CHECKS,
              'timings_ms': {'sync_ms': round(sync_ms, 2), 'my_nas_update_ms': round(upd_ms, 2)}}
    (HERE / 'v176_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'\n=== v1.7.6 백엔드 검증: {passed}/{len(CHECKS)} 통과, 실패 {failed} ===')
    return 0 if failed == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
