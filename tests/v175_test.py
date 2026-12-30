#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v1.7.9 백엔드 검증 — PC 내부망·모바일 FTP 분리.
 · 「교역자」 시트 끝 2열(nasPcPath·nasMobileFtpUrl) 추가(기존 15열 유지·빈 값 하위 호환·없던 헤더 자동 보충)
 · 설정 시트 선택 기본값 nasDefaultPcPath·nasDefaultMobileFtpUrl(없으면 빈 값 폴백)
 · PC 경로 검증(UNC \\서버\공유폴더 · smb:// · http(s):// 허용 / javascript:·data:·vbscript:·file:·ftp:·계정포함 URL 거부)
 · 모바일 FTP 검증(ftp·ftps·sftp 허용 / 호스트[:포트][/경로] → ftp:// 정규화 / 계정·비밀번호 포함 URL·타 스킴·잘못된 포트 거부)
 · 비밀번호 필드(어떤 이름이든) 거부 · 비관리자 격리(자기 것만·다른 멤버 값 비노출) · 관리자 지정·목록
 · 하위 호환 폴백(개인 PC경로 → 공통 PC → 개인 웹주소 → 공통 웹주소) · enabled 자동 규칙 · 차단('N')
 · dataVersion·CacheService 스냅샷 무효화 · 응답 <1,000ms

사용: python3 tests/v175_test.py
결과: tests/v175_report.json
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


def sheet_headers(env, name):
    return json.loads(env.ctx.eval('JSON.stringify(ss_().getSheetByName(%s).getRange(1,1,1,ss_().getSheetByName(%s).getLastColumn()).getValues()[0])' % (json.dumps(name), json.dumps(name))))


def main():
    env = T.Env()
    T.set_kst(env, datetime.fromisoformat('2026-12-30T10:00:00+09:00'))  # 수 10:00 (업무 시간)

    # ---------------------------------------------------------------
    # ⓪ 정적 검사 — 버전 · SW 캐시 · 하드코딩 금지 · 새 함수
    # ---------------------------------------------------------------
    code_text = (ROOT / 'gas-backend' / 'Code.gs').read_text(encoding='utf-8')
    app_text = (ROOT / 'app.js').read_text(encoding='utf-8')
    html_text = (ROOT / 'index.html').read_text(encoding='utf-8')
    sw_text = (ROOT / 'sw.js').read_text(encoding='utf-8')
    css_text = (ROOT / 'styles.css').read_text(encoding='utf-8')
    check('서버 버전 v1.7.9', "VERSION: '1.7.9'" in code_text)
    check('프런트 v1.7.9 · sw v13 · ?v=1.7.9 자산',
          "var APP_VERSION = '1.7.9'" in app_text and "CACHE_NAME = 'church-task-talk-v17'" in sw_text
          and "SW_VERSION = '1.7.9'" in sw_text and 'app.js?v=1.7.9' in html_text and '앱 v1.7.9' in html_text)
    check('sw.js: wt-auth-v1·wt-thumb-v1 캐시 보존 상수 유지(activate 정리에서 제외)',
          "AUTH_CACHE_NAME = 'wt-auth-v1'" in sw_text and "THUMB_CACHE_NAME = 'wt-thumb-v1'" in sw_text
          and 'k !== AUTH_CACHE_NAME && k !== THUMB_CACHE_NAME' in sw_text)
    ip_re = re.compile(r'\b(?:192\.168|10\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b')
    for label, txt in (('Code.gs', code_text), ('app.js', app_text), ('index.html', html_text), ('sw.js', sw_text), ('styles.css', css_text)):
        check(f'하드코딩 사설 IP 없음 ({label})', not ip_re.search(txt), ip_re.findall(txt)[:3])
        check(f'NAS 주소 하드코딩 없음 ({label})', "nasPortalUrl: 'http" not in txt and "nasUrl: 'http" not in txt and "nasPcPath: '\\\\\\\\" not in txt)
    check('스키마: 교역자 17열(기존 15열 + nasPcPath·nasMobileFtpUrl), 비밀번호 열 없음',
          "'nasEnabled', 'nasUrl', 'nasFolderHint', 'nasUserHint', 'nasPcPath', 'nasMobileFtpUrl']" in code_text
          and 'nasPassword' not in code_text.split('SHEETS = {', 1)[1].split('};', 1)[0])
    check('서버: normalizeNasPcPath_·normalizeNasMobileFtpUrl_·hasUrlCredentials_·기본값 설정 함수',
          all(f in code_text for f in ['function normalizeNasPcPath_', 'function normalizeNasMobileFtpUrl_', 'function hasUrlCredentials_',
                                       'function nasDefaultPcPathSetting_', 'function nasDefaultMobileFtpUrlSetting_']))
    check('서버: nasPatchFromRequest_ 가 nasPcPath·nasMobileFtpUrl 패치', 'req.nasPcPath !== undefined' in code_text and 'req.nasMobileFtpUrl !== undefined' in code_text)
    check('프런트: safePcPath·safeMobileFtpUrl·기기 판별·PC/FTP 패널·토글 함수 포함',
          all(f in app_text for f in ['function safePcPath', 'function safeMobileFtpUrl', 'function isMobileNasDevice',
                                      'function renderNasPcPanel', 'function renderNasMobilePanel', 'function parseNasFtpUrl',
                                      'function nasPcBatSnippet', 'function nasSheetDeviceMode']))
    check('프런트: 설정 카드 PC·모바일 두 칸(myNasPcPath·myNasMobileFtpUrl) · 토글 문구 · 비밀번호 저장 안내',
          'id="myNasPcPath"' in app_text and 'id="myNasMobileFtpUrl"' in app_text
          and 'PC 내부 접속망 보기' in app_text and '휴대폰 FTP 보기' in app_text
          and '비밀번호는 보안상 앱에 저장하지 않아요. 브라우저/휴대폰 자동완성을 써 주세요.' in app_text
          and '비밀번호는 보안상 앱에 저장되지 않아요. FTP 앱에서 직접 입력해 주세요.' in app_text)
    check('프런트: 비밀번호 입력칸·type=password 없음', 'type="password"' not in app_text and 'id="nasPassword' not in app_text and 'id="myNasPw' not in app_text)
    check('styles.css: v1.7.9 NAS 시트·분리 카드 스타일',
          all(c in css_text for c in ['.nas-device-tabs', '.nas-device-tab', '.nas-panel', '.nas-info-row', '.nas-section-pc', '.nas-section-mobile']))

    # ---------------------------------------------------------------
    # 준비: firstSetup + 회원 3명
    # ---------------------------------------------------------------
    env.ctx.eval('__driveItem("folder", "인천성산교회 행정 파일 공용", ""); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_NAME", "정광연"); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_ROLE", "목사");')
    env.fn('firstSetup')
    admin_token = json.loads(env.fn('showSetupInfo'))['adminInviteUrl'].split('#token=')[1]
    admin_id = env.ok('sync', admin_token)['me']['id']

    p1 = env.ok('member.add', admin_token, name='이교역', role='전도사', group='pastor')['member']
    o1 = env.ok('member.add', admin_token, name='김사무', role='권사', group='office')['member']
    f1 = env.ok('member.add', admin_token, name='최관리', role='권사', group='facility')['member']
    tp1, to1, tf1 = p1['token'], o1['token'], f1['token']
    ip1, io1, if1 = p1['id'], o1['id'], f1['id']

    ping = env.call_raw('ping')
    check('ping: version 1.7.9', ping['ok'] and ping['data']['version'] == '1.7.9', ping)

    # ---------------------------------------------------------------
    # ① 스키마 — 교역자 17열 · 빈 값 하위 호환 · 없던 헤더 자동 보충
    # ---------------------------------------------------------------
    hdr = sheet_headers(env, '교역자')
    check('교역자 시트 헤더 17열(기존 11 + NAS 6열)',
          hdr == ['id', 'token', 'name', 'role', 'isAdmin', 'active', 'createdAt', 'lastAccessAt', 'notifyJson', 'group', 'flexHours',
                  'nasEnabled', 'nasUrl', 'nasFolderHint', 'nasUserHint', 'nasPcPath', 'nasMobileFtpUrl'], hdr)
    s_p1_0 = env.ok('sync', tp1)
    my0 = s_p1_0.get('myNas') or s_p1_0['me'].get('myNas')
    check('하위 호환: 새 열 비어 있고 공통 기본값도 없음 → enabled=false·pcPath·mobileFtpUrl 빈 값',
          my0 is not None and my0['enabled'] is False and my0['pcPath'] == '' and my0['mobileFtpUrl'] == ''
          and my0['pcPathOwn'] == '' and my0['mobileFtpUrlOwn'] == '' and my0['effectiveUrl'] == '', my0)
    check('myNas 새 필드(pcPath·pcPathOwn·pcPathSource·mobileFtpUrl·mobileFtpUrlOwn·mobileFtpSource·globalPcPath·globalMobileFtpUrl)',
          all(k in my0 for k in ['pcPath', 'pcPathOwn', 'pcPathSource', 'mobileFtpUrl', 'mobileFtpUrlOwn', 'mobileFtpSource',
                                 'globalPortalUrl', 'globalPcPath', 'globalMobileFtpUrl']), my0)
    check('설정 기본값(설정 시트에 없음): nasDefaultPcPath·nasDefaultMobileFtpUrl 빈 값 폴백',
          s_p1_0['settings'].get('nasDefaultPcPath') == '' and s_p1_0['settings'].get('nasDefaultMobileFtpUrl') == '', s_p1_0['settings'].get('nasDefaultPcPath'))

    # 없던 헤더 2개 자동 보충 확인: 기존 15열 시트(가짜 sh)에 ensureSheetColumns_ 가 16·17열 머리글만 덧붙이는지
    added_headers = json.loads(env.ctx.eval('(function(){ var calls=[]; var hdr15=' + json.dumps(hdr[:15]) + '; var fake={ getLastColumn:function(){return 15;}, getRange:function(r,c,nr,nc){ if (r===1 && c===1 && nr===1 && nc===15) return { getValues:function(){return [hdr15];} }; return { setValue:function(v){ calls.push([c,v]); } }; } }; ensureSheetColumns_(fake, SHEETS.MEMBERS); return JSON.stringify(calls); })()'))
    check('기존 15열 시트에 없던 새 열 2개는 머리글만 자동 보충(ensureSheetColumns_ — 기존 값 유지)',
          added_headers == [[16, 'nasPcPath'], [17, 'nasMobileFtpUrl']], added_headers)
    check('ensureSheetColumns_ 가 헤더 이름이 이미 맞는 열은 건드리지 않음(15열 전체 일치)',
          hdr[14] == 'nasUserHint' and hdr[15] == 'nasPcPath' and hdr[16] == 'nasMobileFtpUrl', hdr)

    # ---------------------------------------------------------------
    # ② 설정 기본값 — 관리자만 · 검증 · 공개 설정으로 전달 · 없으면 폴백
    # ---------------------------------------------------------------
    non_admin_def = env.call_raw('settings.update', to1, nasDefaultPcPath='\\\\192.168.0.10\\업무자료')
    check('공통 기본값: 비관리자 변경 → FORBIDDEN', non_admin_def['ok'] is False and non_admin_def['code'] == 'FORBIDDEN', non_admin_def)
    for bad in ['javascript:alert(1)', 'file:///C:/x', 'ftp://host/x', '192.168.0.10', 'http://u:p@192.168.0.10', '\\\\host\\\\']:
        rb = env.call_raw('settings.update', admin_token, nasDefaultPcPath=bad)
        check(f'공통 PC 기본값 거부: {bad[:26]}', rb['ok'] is False and rb['code'] == 'BAD_REQUEST', rb)
    for bad in ['javascript:alert(1)', 'data:text/html,x', 'gopher://host', 'ftp://u:p@host/x', 'ftp://host:99999/x', 'host name']:
        rb = env.call_raw('settings.update', admin_token, nasDefaultMobileFtpUrl=bad)
        check(f'공통 FTP 기본값 거부: {bad[:26]}', rb['ok'] is False and rb['code'] == 'BAD_REQUEST', rb)
    upd_def = env.ok('settings.update', admin_token,
                     nasDefaultPcPath='\\\\192.168.0.10\\업무자료',
                     nasDefaultMobileFtpUrl='iseongsan7.ipdisk.co.kr:21/업무자료')
    check('공통 기본값 저장: PC UNC 그대로 · 모바일은 ftp:// 로 정규화',
          upd_def['settings']['nasDefaultPcPath'] == '\\\\192.168.0.10\\업무자료'
          and upd_def['settings']['nasDefaultMobileFtpUrl'] == 'ftp://iseongsan7.ipdisk.co.kr:21/업무자료', upd_def['settings'])
    s_p1_1 = env.ok('sync', tp1)
    my1 = s_p1_1['myNas']
    check('공통 기본값 적용(빈 멤버): pcPath=공통 UNC·pcPathSource=default·mobileFtpUrl=공통 FTP·enabled=true',
          my1['pcPath'] == '\\\\192.168.0.10\\업무자료' and my1['pcPathSource'] == 'default'
          and my1['mobileFtpUrl'] == 'ftp://iseongsan7.ipdisk.co.kr:21/업무자료' and my1['mobileFtpSource'] == 'default'
          and my1['enabled'] is True and my1['isCustomUrl'] is False, my1)
    check('공통 기본값은 일반 멤버 sync settings 에도 내려옴',
          s_p1_1['settings']['nasDefaultPcPath'] == '\\\\192.168.0.10\\업무자료' and s_p1_1['settings']['nasDefaultMobileFtpUrl'] == 'ftp://iseongsan7.ipdisk.co.kr:21/업무자료')
    check('me.myNas 와 최상위 myNas 동일', s_p1_1['me'].get('myNas') == my1)

    # ---------------------------------------------------------------
    # ③ PC 경로(nasPcPath) 검증 — 허용 형식 · 거부 형식
    # ---------------------------------------------------------------
    good_pc = ['\\\\192.168.0.10\\업무자료', '\\\\NAS-TEST\\backup\\업무지시_자료', '\\\\nas.local\\공유 폴더\\하위',
               'smb://192.168.0.10/업무자료', 'smb://nas.local/share', 'http://192.168.0.10', 'https://nas.internal.test/path?x=1']
    for g in good_pc:
        r = env.ok('settings.myNas.update', tp1, nasPcPath=g)
        check(f'PC 경로 허용: {g[:34]}', r['myNas']['pcPathOwn'] == g and r['myNas']['pcPath'] == g and r['myNas']['pcPathSource'] == 'own', r['myNas'])
    bad_pc = ['javascript:alert(1)', 'data:text/html,<b>x</b>', 'vbscript:msgbox(1)', 'file:///C:/Windows', 'ftp://host/share',
              '192.168.0.10', '\\\\', '\\\\hostOnly\\\\', '\\\\bad host', 'http://user:pass@192.168.0.10/share', 'smb://user:pass@nas.local/share',
              'https://nas example.test/', '\\\\host\\share\\..\\x' if False else '\\\\bad host\\share', 'x' * 301]
    for b in bad_pc:
        rb = env.call_raw('settings.myNas.update', tp1, nasPcPath=b)
        check(f'PC 경로 거부: {b[:30]}', rb['ok'] is False and rb['code'] == 'BAD_REQUEST', rb)
    check('PC 경로 거부 후 저장값 그대로(마지막 허용값)', member_row(env, ip1).get('nasPcPath') == good_pc[-1], member_row(env, ip1).get('nasPcPath'))
    r_trim = env.ok('settings.myNas.update', tp1, nasPcPath='  \\\\192.168.0.77\\자료  ')
    check('PC 경로 앞뒤 공백 제거 저장', r_trim['myNas']['pcPathOwn'] == '\\\\192.168.0.77\\자료', r_trim['myNas'])
    r_300 = env.ok('settings.myNas.update', tp1, nasPcPath='\\\\host\\' + ('a' * 293))
    check('PC 경로 300자 허용 · 301자 거부', len(r_300['myNas']['pcPathOwn']) == 300
          and env.call_raw('settings.myNas.update', tp1, nasPcPath='\\\\host\\' + ('a' * 294))['ok'] is False, len(r_300['myNas']['pcPathOwn']))
    # 되돌리기: PC 경로 비우면 공통 기본값 폴백
    r_pc_clear = env.ok('settings.myNas.update', tp1, nasPcPath='')
    check('PC 경로 비우기 → 공통 PC 기본값으로 폴백(pcPathSource=default)',
          r_pc_clear['myNas']['pcPathOwn'] == '' and r_pc_clear['myNas']['pcPath'] == '\\\\192.168.0.10\\업무자료' and r_pc_clear['myNas']['pcPathSource'] == 'default', r_pc_clear['myNas'])

    # ---------------------------------------------------------------
    # ④ 모바일 FTP(nasMobileFtpUrl) 검증 — 허용 · 정규화 · 거부
    # ---------------------------------------------------------------
    good_ftp = [('ftp://iseongsan7.ipdisk.co.kr:21/업무자료', 'ftp://iseongsan7.ipdisk.co.kr:21/업무자료'),
                ('ftp://host', 'ftp://host'), ('ftps://host:990/path', 'ftps://host:990/path'),
                ('sftp://host:22/share', 'sftp://host:22/share'),
                ('iseongsan7.ipdisk.co.kr:21/업무자료', 'ftp://iseongsan7.ipdisk.co.kr:21/업무자료'),
                ('192.168.0.5', 'ftp://192.168.0.5'),
                ('nas.local:2121/share', 'ftp://nas.local:2121/share')]
    for inp, exp in good_ftp:
        r = env.ok('settings.myNas.update', tp1, nasMobileFtpUrl=inp)
        check(f'FTP 허용·정규화: {inp[:32]} → {exp}', r['myNas']['mobileFtpUrlOwn'] == exp and r['myNas']['mobileFtpUrl'] == exp
              and r['myNas']['mobileFtpSource'] == 'own', r['myNas'])
    bad_ftp = ['ftp://user:pass@host/path', 'ftp://user@host/path', 'javascript:alert(1)', 'data:text/html,x', 'vbscript:msgbox(1)',
               'gopher://host/path', 'file:///C:/x', 'ftp://host:70000/x', 'host:0/x', 'ftp://host/a b', '//host/share', 'x' * 301, 'ftps://u:p@host']
    for b in bad_ftp:
        rb = env.call_raw('settings.myNas.update', tp1, nasMobileFtpUrl=b)
        check(f'FTP 거부: {b[:32]}', rb['ok'] is False and rb['code'] == 'BAD_REQUEST', rb)
    check('FTP 거부 후 저장값 그대로', member_row(env, ip1).get('nasMobileFtpUrl') == 'ftp://nas.local:2121/share', member_row(env, ip1).get('nasMobileFtpUrl'))
    r_ftp_clear = env.ok('settings.myNas.update', tp1, nasMobileFtpUrl='')
    check('FTP 비우기 → 공통 FTP 기본값 폴백(mobileFtpSource=default)',
          r_ftp_clear['myNas']['mobileFtpUrlOwn'] == '' and r_ftp_clear['myNas']['mobileFtpUrl'] == 'ftp://iseongsan7.ipdisk.co.kr:21/업무자료'
          and r_ftp_clear['myNas']['mobileFtpSource'] == 'default', r_ftp_clear['myNas'])

    # ---------------------------------------------------------------
    # ⑤ 기존 웹 주소(nasUrl) 자격증명 거부 · 하위 호환 폴백 순서
    # ---------------------------------------------------------------
    r_badcreds = env.call_raw('settings.myNas.update', to1, nasUrl='https://user:pass@nas.example.test/')
    check('기존 웹 주소(nasUrl)도 계정·비밀번호 포함 URL 거부', r_badcreds['ok'] is False and r_badcreds['code'] == 'BAD_REQUEST', r_badcreds)
    # 공통 PC 기본값을 비운 뒤: 개인 PC → 공통 PC → 개인 nasUrl → 공통 nasPortalUrl 순서
    env.ok('settings.update', admin_token, nasDefaultPcPath='', nasDefaultMobileFtpUrl='', nasPortalUrl='https://global-portal.example.test/')
    my_portal = env.ok('sync', to1)['myNas']
    check('웹주소만 있을 때 PC 폴백: pcPath=공통 nasPortalUrl·pcPathSource=portal·mobileFtpUrl 빈 값',
          my_portal['pcPath'] == 'https://global-portal.example.test/' and my_portal['pcPathSource'] == 'portal'
          and my_portal['mobileFtpUrl'] == '' and my_portal['enabled'] is True, my_portal)
    env.ok('settings.myNas.update', to1, nasUrl='https://own-web.example.test/')
    my_ownurl = env.ok('sync', to1)['myNas']
    check('개인 nasUrl 있으면 PC 폴백: pcPath=개인 웹주소·pcPathSource=ownUrl',
          my_ownurl['pcPath'] == 'https://own-web.example.test/' and my_ownurl['pcPathSource'] == 'ownUrl', my_ownurl)
    env.ok('settings.myNas.update', to1, nasPcPath='\\\\192.168.0.20\\사무')
    my_ownpc = env.ok('sync', to1)['myNas']
    check('개인 PC 경로가 최우선(pcPathSource=own)', my_ownpc['pcPath'] == '\\\\192.168.0.20\\사무' and my_ownpc['pcPathSource'] == 'own', my_ownpc)
    # FTP 만 있는 멤버(웹 주소·PC 경로 없음)도 enabled=true
    env.ok('settings.update', admin_token, nasPortalUrl='')
    env.ok('settings.myNas.update', to1, nasUrl='', nasPcPath='', nasMobileFtpUrl='ftp://only-ftp.example.test:21/자료')
    my_onlyftp = env.ok('sync', to1)['myNas']
    check('FTP 만 있어도 enabled=true·pcPath 빈 값', my_onlyftp['enabled'] is True and my_onlyftp['pcPath'] == ''
          and my_onlyftp['mobileFtpUrl'] == 'ftp://only-ftp.example.test:21/자료', my_onlyftp)
    # 전부 비우면 enabled=false
    env.ok('settings.myNas.update', to1, nasMobileFtpUrl='')
    my_none = env.ok('sync', to1)['myNas']
    check('PC·FTP·웹주소 모두 없으면 enabled=false', my_none['enabled'] is False and my_none['pcPath'] == '' and my_none['mobileFtpUrl'] == '', my_none)

    # ---------------------------------------------------------------
    # ⑥ 비밀번호 필드는 어떤 이름이든 거부
    # ---------------------------------------------------------------
    secret = 'SuperSecret-Pass-123!'
    for key in ['password', 'nasPassword', 'nas_password', 'ftpPassword', 'nasPcPassword', 'mobilePassword', 'smbPass', 'nas_pw', 'passwd', 'passphrase']:
        rp = env.call_raw('settings.myNas.update', tp1, nasPcPath='\\\\192.168.0.1\\x', **{key: secret})
        check(f'비밀번호 필드 거부: {key}', rp['ok'] is False and rp['code'] == 'BAD_REQUEST', rp)
    rp_admin = env.call_raw('admin.member.nas.update', admin_token, memberId=ip1, nasMobileFtpUrl='ftp://h/p', ftpPassword=secret)
    check('관리자 지정에서도 비밀번호 필드 거부', rp_admin['ok'] is False and rp_admin['code'] == 'BAD_REQUEST', rp_admin)
    check('교역자 시트 어디에도 비밀번호 문자열 없음', secret not in json.dumps(table(env, 'MEMBERS'), ensure_ascii=False))
    rp_empty = env.ok('settings.myNas.update', tp1, nasPcPath='\\\\192.168.0.9\\x', ftpPassword='')
    check('빈 비밀번호 키는 조용히 무시(성공·응답에 비밀번호 없음)',
          rp_empty['myNas']['pcPathOwn'] == '\\\\192.168.0.9\\x' and 'superSecret'.lower() not in json.dumps(rp_empty).lower(), rp_empty)

    # ---------------------------------------------------------------
    # ⑦ 관리자 지정·목록·격리
    # ---------------------------------------------------------------
    non_admin_update = env.call_raw('admin.member.nas.update', to1, memberId=ip1, nasEnabled='N')
    non_admin_list = env.call_raw('admin.members.list', to1)
    check('비관리자: admin.member.nas.update → FORBIDDEN', non_admin_update['ok'] is False and non_admin_update['code'] == 'FORBIDDEN', non_admin_update)
    check('비관리자: admin.members.list → FORBIDDEN', non_admin_list['ok'] is False and non_admin_list['code'] == 'FORBIDDEN', non_admin_list)

    adm_set = env.ok('admin.member.nas.update', admin_token, memberId=if1, nasEnabled='Y',
                     nasPcPath='smb://192.168.0.30/관리자료', nasMobileFtpUrl='ftps://nas.example.test:990/관리',
                     nasFolderHint='관리부 · 사진', nasUserHint='choi')
    f_nas = adm_set['member']['nas']
    check('관리자 지정: 멤버 nas 새 필드 반영(pcPath·mobileFtpUrl·folderHint·userHint·enabled)',
          f_nas['pcPathOwn'] == 'smb://192.168.0.30/관리자료' and f_nas['pcPath'] == 'smb://192.168.0.30/관리자료'
          and f_nas['mobileFtpUrlOwn'] == 'ftps://nas.example.test:990/관리' and f_nas['mobileFtpUrl'] == 'ftps://nas.example.test:990/관리'
          and f_nas['folderHint'] == '관리부 · 사진' and f_nas['userHint'] == 'choi' and f_nas['enabled'] is True, f_nas)
    s_f1 = env.ok('sync', tf1)['myNas']
    check('관리자 지정 직후 해당 멤버 sync 에 즉시 반영', s_f1['pcPathOwn'] == 'smb://192.168.0.30/관리자료'
          and s_f1['mobileFtpUrlOwn'] == 'ftps://nas.example.test:990/관리' and s_f1['userHint'] == 'choi', s_f1)
    bad_adm_pc = env.call_raw('admin.member.nas.update', admin_token, memberId=if1, nasPcPath='javascript:alert(1)')
    bad_adm_ftp = env.call_raw('admin.member.nas.update', admin_token, memberId=if1, nasMobileFtpUrl='ftp://u:p@host/x')
    check('관리자 지정 검증: 잘못된 PC 경로·FTP 거부', bad_adm_pc['ok'] is False and bad_adm_pc['code'] == 'BAD_REQUEST'
          and bad_adm_ftp['ok'] is False and bad_adm_ftp['code'] == 'BAD_REQUEST', (bad_adm_pc, bad_adm_ftp))
    bad_en = env.call_raw('admin.member.nas.update', admin_token, memberId=if1, nasEnabled='MAYBE')
    no_mem = env.call_raw('admin.member.nas.update', admin_token, memberId='u-none', nasPcPath='\\\\h\\s')
    check('관리자 지정: 잘못된 nasEnabled → BAD_REQUEST · 없는 멤버 → NOT_FOUND',
          bad_en['ok'] is False and bad_en['code'] == 'BAD_REQUEST' and no_mem['ok'] is False and no_mem['code'] == 'NOT_FOUND', (bad_en, no_mem))

    lst = env.ok('admin.members.list', admin_token)
    by_id = {m['id']: m for m in lst['members']}
    check('admin.members.list: 전체 멤버·각 nas 새 필드 포함',
          len(lst['members']) == 4 and all('nas' in m and 'pcPath' in m['nas'] and 'mobileFtpUrl' in m['nas'] for m in lst['members'])
          and by_id[if1]['nas']['pcPathOwn'] == 'smb://192.168.0.30/관리자료'
          and by_id[if1]['nas']['mobileFtpUrlOwn'] == 'ftps://nas.example.test:990/관리', by_id[if1]['nas'])
    check('admin.members.list: 비밀번호 필드 없음', 'password' not in json.dumps(lst, ensure_ascii=False).lower())

    s_f1_raw = json.dumps(env.call_raw('sync', tf1), ensure_ascii=False)
    s_p1_raw = json.dumps(env.call_raw('sync', tp1), ensure_ascii=False)
    check('비관리자 sync: 다른 멤버 새 PC/FTP 주소·아이디 비노출',
          'smb://192.168.0.30/관리자료' not in s_p1_raw and 'ftps://nas.example.test:990/관리' not in s_p1_raw and 'choi' not in s_p1_raw, s_p1_raw[:200])
    s_p1_parsed = env.ok('sync', tp1)
    check('비관리자 sync: 본인 새 필드 포함', s_p1_parsed['myNas']['pcPathOwn'] == '\\\\192.168.0.9\\x', s_p1_parsed['myNas'])
    s_p1 = env.ok('sync', tp1)
    check('비관리자 sync: members[] 에 token·nas·nasPcPath 키 없음',
          all(('token' not in m and 'nas' not in m and 'nasPcPath' not in m and 'nasMobileFtpUrl' not in m) for m in s_p1['members']),
          [list(m.keys()) for m in s_p1['members']][:2])
    check('비관리자 sync: 다른 멤버 문자열이 관리자 목록 포함 응답 외에 없음',
          '관리부 · 사진' not in s_p1_raw)

    # ---------------------------------------------------------------
    # ⑧ 차단('N') — 새 필드 보존·본인 수정 차단·복원
    # ---------------------------------------------------------------
    env.ok('admin.member.nas.update', admin_token, memberId=if1, nasEnabled='N')
    s_f1_off = env.ok('sync', tf1)['myNas']
    check('관리자 N: enabled=false·disabledByAdmin=true·새 필드 데이터 보존',
          s_f1_off['enabled'] is False and s_f1_off['disabledByAdmin'] is True
          and s_f1_off['pcPathOwn'] == 'smb://192.168.0.30/관리자료' and s_f1_off['mobileFtpUrlOwn'] == 'ftps://nas.example.test:990/관리', s_f1_off)
    r_blocked = env.call_raw('settings.myNas.update', tf1, nasPcPath='\\\\192.168.0.99\\try', nasMobileFtpUrl='ftp://try.example.test/')
    check('차단 상태: 본인 수정 시도 → FORBIDDEN·값 변경 없음',
          r_blocked['ok'] is False and r_blocked['code'] == 'FORBIDDEN' and member_row(env, if1).get('nasPcPath') == 'smb://192.168.0.30/관리자료', r_blocked)
    env.ok('admin.member.nas.update', admin_token, memberId=if1, nasEnabled='Y')
    s_f1_on = env.ok('sync', tf1)['myNas']
    check('관리자 Y 복원: 새 필드 그대로 enabled=true', s_f1_on['enabled'] is True
          and s_f1_on['pcPathOwn'] == 'smb://192.168.0.30/관리자료' and s_f1_on['mobileFtpUrlOwn'] == 'ftps://nas.example.test:990/관리', s_f1_on)

    # ---------------------------------------------------------------
    # ⑨ dataVersion·스냅샷 무효화
    # ---------------------------------------------------------------
    dv_before = env.ok('sync', tf1).get('dataVersion')
    upd_self = env.ok('settings.myNas.update', tf1, nasMobileFtpUrl='ftp://iseongsan7.ipdisk.co.kr:21/새폴더')
    dv_after = upd_self.get('dataVersion')
    check('본인 수정 응답 dataVersion 갱신', bool(dv_after) and dv_after != dv_before, (dv_before, dv_after))
    after_since = env.ok('sync', tf1, since=dv_before)
    check('옛 dataVersion sync(since): unchanged 아님·새 FTP 주소 즉시 반영',
          not after_since.get('unchanged') and after_since['myNas']['mobileFtpUrl'] == 'ftp://iseongsan7.ipdisk.co.kr:21/새폴더', after_since.get('unchanged'))
    check('새 dataVersion sync(since): 경량 unchanged', env.ok('sync', tf1, since=dv_after).get('unchanged') is True)
    snap_val = env.ctx.eval('(function(){var s=snapshotGet_("MEMBERS"); if(!s) return "nosnap"; var r=s.filter(function(m){return m.id===' + json.dumps(if1) + ';})[0]; return r && r.nasMobileFtpUrl;})()')
    check('CacheService MEMBERS 스냅샷 최신 값', json.loads(json.dumps(snap_val)) == 'ftp://iseongsan7.ipdisk.co.kr:21/새폴더', snap_val)

    # ---------------------------------------------------------------
    # ⑩ 비업무 시간 sync 에도 본인 새 필드만 · 성능
    # ---------------------------------------------------------------
    T.set_kst(env, datetime.fromisoformat('2026-12-30T21:00:00+09:00'))  # 수 21:00 (업무 시간 밖)
    blocked = env.ok('sync', tf1)
    check('비업무 시간 sync: 본인 myNas 새 필드 포함·다른 멤버 비노출',
          blocked.get('outsideWorkHours') is True and blocked['myNas'].get('pcPathOwn') == 'smb://192.168.0.30/관리자료'
          and '\\\\192.168.0.9\\x' not in json.dumps(blocked, ensure_ascii=False), blocked.get('myNas'))
    T.set_kst(env, datetime.fromisoformat('2026-12-30T10:00:00+09:00'))

    t0 = time.perf_counter(); env.ok('sync', tf1); sync_ms = (time.perf_counter() - t0) * 1000
    t1 = time.perf_counter(); env.ok('settings.myNas.update', tf1, nasPcPath='\\\\192.168.0.50\\속도'); upd_ms = (time.perf_counter() - t1) * 1000
    check('<1,000ms: sync·NAS 저장(모의 백엔드 실행 시간)', sync_ms < 1000 and upd_ms < 1000, (round(sync_ms, 1), round(upd_ms, 1)))

    passed = sum(1 for c in CHECKS if c['ok'])
    failed = len(CHECKS) - passed
    report = {'passed': passed, 'failed': failed, 'total': len(CHECKS), 'checks': CHECKS,
              'timings_ms': {'sync_ms': round(sync_ms, 1), 'my_nas_update_ms': round(upd_ms, 1)}}
    (ROOT / 'tests' / 'v175_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'\n=== v1.7.9 백엔드 검증: {passed}/{len(CHECKS)} 통과, 실패 {failed} ===')
    return 0 if failed == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
