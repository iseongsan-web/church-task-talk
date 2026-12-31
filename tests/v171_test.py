#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v1.7.1 백엔드 검증 — 개인별 NAS 설정(관리자 지정 + 본인 수정).
 · 「교역자」 시트 끝 4열(nasEnabled·nasUrl·nasFolderHint·nasUserHint) 하위 호환
 · 관리자 지정(admin.member.nas.update·admin.members.list) · 본인 수정(settings.myNas.update)
 · 다른 멤버 nas 값 비노출(비관리자) · 비관리자 권한 거부 · 스킴(javascript: 등) 거부
 · 비밀번호 저장 금지 · 공통 URL 폴백 · nasEnabled='N' 차단 · CacheService/dataVersion 무효화

사용: python3 tests/v171_test.py
결과: tests/v171_report.json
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
    T.set_kst(env, datetime.fromisoformat('2026-12-29T10:00:00+09:00'))  # 화 10:00 (업무 시간)

    # ---------------------------------------------------------------
    # ⓪ 정적 검사 — 버전 · 하드코딩 금지 · 비밀번호 열 없음 · XSS esc
    # ---------------------------------------------------------------
    code_text = (ROOT / 'gas-backend' / 'Code.gs').read_text(encoding='utf-8')
    app_text = (ROOT / 'app.js').read_text(encoding='utf-8')
    html_text = (ROOT / 'index.html').read_text(encoding='utf-8')
    sw_text = (ROOT / 'sw.js').read_text(encoding='utf-8')
    css_text = (ROOT / 'styles.css').read_text(encoding='utf-8')
    check('서버 버전 v1.7.4', "VERSION: '1.8.1'" in code_text)
    check('프런트 v1.7.1 · sw v9 · ?v=1.8.1 자산',
          "var APP_VERSION = '1.8.1'" in app_text and "CACHE_NAME = 'church-task-talk-v19'" in sw_text
          and "SW_VERSION = '1.8.1'" in sw_text and 'app.js?v=1.8.1' in html_text and '앱 v1.8.1' in html_text)
    ip_re = re.compile(r'\b(?:192\.168|10\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b')
    for label, txt in (('Code.gs', code_text), ('app.js', app_text), ('index.html', html_text), ('sw.js', sw_text), ('styles.css', css_text)):
        check(f'하드코딩 사설 IP 없음 ({label})', not ip_re.search(txt), ip_re.findall(txt)[:3])
        check(f'NAS 주소 하드코딩 없음 ({label})', "nasPortalUrl: 'http" not in txt and "nasUrl: 'http" not in txt)
    check('스키마: 비밀번호 열 없음(교역자 NAS 6열: nasEnabled·nasUrl·nasFolderHint·nasUserHint·nasPcPath·nasMobileFtpUrl)',
          "'nasEnabled', 'nasUrl', 'nasFolderHint', 'nasUserHint', 'nasPcPath', 'nasMobileFtpUrl']" in code_text and 'nasPassword' not in code_text.split('SHEETS = {', 1)[1].split('};', 1)[0])
    check('서버: URL http/https 외 스킴 거부(normalizeNasUrl_)', 'function normalizeNasUrl_' in code_text and '!/^https?:\\/\\/[^\\s]+$/i.test(s)' in code_text)
    check('서버: 비밀번호 거부 함수 assertNoNasPassword_ · 응답은 본인 myNas 만',
          'function assertNoNasPassword_' in code_text and 'function resolveMyNas_' in code_text
          and 'function apiSettingsMyNasUpdate_' in code_text and 'function apiAdminMemberNasUpdate_' in code_text
          and 'function apiAdminMembersList_' in code_text)
    check('서버: publicMember_ 는 관리자(토큰 포함) 응답에만 nas 첨부',
          "if (includeToken) {\n    o.token = m.token;" in code_text and 'o.nas = resolveMyNas_(m);' in code_text)
    check('프런트: 내 NAS 카드·관리자 멤버 NAS·안전 URL 함수 포함',
          'function renderMyNasCard' in app_text and 'function saveMyNas' in app_text and 'function resetMyNasUrl' in app_text
          and 'function renderAdminNas' in app_text and 'function toggleAdminMemberNas' in app_text
          and 'function saveAdminMemberNas' in app_text and 'function safeHttpUrl' in app_text and 'function myNasInfo' in app_text)
    check('프런트: 비밀번호 저장 안내 문구 그대로 표시',
          '비밀번호는 보안상 앱에 저장하지 않아요. 브라우저/휴대폰 자동완성을 써 주세요.' in app_text)
    check('프런트: 모든 힌트·주소·메모 esc() 렌더',
          "esc(n.folderHint)" in app_text and "esc(n.userHint)" in app_text and "esc(nas.folderHint)" in app_text
          and "esc(nas.userHint)" in app_text and "esc(eff)" in app_text and "esc(n.disable" not in app_text)
    check('프런트: 헤더 NAS 버튼은 enabled+effectiveUrl 일 때만 렌더(nasEnabledNow)',
          'nasEnabledNow() ? \'<button type="button" class="topbar-icon topbar-nas" id="topBarNas"' in app_text
          and "window.open(url, '_blank', 'noopener,noreferrer')" in app_text)
    check('프런트: 비밀번호 입력칸 없음(내 카드·관리자 폼 모두 type=password·비밀번호 input 미사용)',
          'type="password"' not in app_text and 'id="nasPassword' not in app_text and 'id="myNasPw' not in app_text)
    check('styles.css: v1.7.1 NAS 카드·관리자 NAS 스타일 존재',
          '.nas-settings-card' in css_text and '.admin-nas-member' in css_text and '.nas-pw-note' in css_text and '.nas-disabled-note' in css_text)
    check('ops: 하드코딩 NAS 자격증명 없음(사설 IP·비밀번호 리터럴 없음)',
          'password:' not in code_text.lower() and 'password =' not in code_text.lower())

    # ---------------------------------------------------------------
    # 준비: firstSetup + 회원 3명
    # ---------------------------------------------------------------
    env.ctx.eval('__driveItem("folder", "인천성산교회 행정 파일 공용", ""); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_NAME", "정광연"); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_ROLE", "목사");')
    env.fn('firstSetup')
    admin_token = json.loads(env.fn('showSetupInfo'))['adminInviteUrl'].split('#token=')[1]
    admin_sync = env.ok('sync', admin_token)
    admin_id = admin_sync['me']['id']

    p1 = env.ok('member.add', admin_token, name='이교역', role='전도사', group='pastor')['member']
    o1 = env.ok('member.add', admin_token, name='김사무', role='권사', group='office')['member']
    f1 = env.ok('member.add', admin_token, name='최관리', role='권사', group='facility')['member']
    tp1, to1, tf1 = p1['token'], o1['token'], f1['token']
    ip1, io1, if1 = p1['id'], o1['id'], f1['id']

    ping = env.call_raw('ping')
    check('ping: version 1.8.1', ping['ok'] and ping['data']['version'] == '1.8.1', ping)

    # ---------------------------------------------------------------
    # ① 스키마 — 「교역자」 끝에 NAS 4열 추가 · 기존 11열 유지 · 하위 호환
    # ---------------------------------------------------------------
    hdr = sheet_headers(env, '교역자')
    check('교역자 시트 헤더 17열(기존 11열 + nasEnabled·nasUrl·nasFolderHint·nasUserHint·nasPcPath·nasMobileFtpUrl)',
          hdr == ['id', 'token', 'name', 'role', 'isAdmin', 'active', 'createdAt', 'lastAccessAt', 'notifyJson', 'group', 'flexHours',
                  'nasEnabled', 'nasUrl', 'nasFolderHint', 'nasUserHint', 'nasPcPath', 'nasMobileFtpUrl'], hdr)
    # 기존 행(빈 값) 호환 — 새 컬럼이 비어 있어도 정상
    s_p1_0 = env.ok('sync', tp1)
    my0 = s_p1_0.get('myNas') or s_p1_0['me'].get('myNas')
    check('하위 호환: 빈 NAS 열 — 공통 주소 없음 → enabled=false·effectiveUrl 빈 값',
          my0 is not None and my0['enabled'] is False and my0['effectiveUrl'] == '' and my0['isCustomUrl'] is False, my0)
    check('myNas 필수 필드(enabled·url·effectiveUrl·isCustomUrl·folderHint·userHint·globalPortalUrl)',
          all(k in my0 for k in ['enabled', 'url', 'effectiveUrl', 'isCustomUrl', 'folderHint', 'userHint', 'globalPortalUrl']), my0)

    # ---------------------------------------------------------------
    # ② 공통 기본값(nasPortalUrl) — 빈 멤버는 자동 허용·폴백
    # ---------------------------------------------------------------
    upd = env.ok('settings.update', admin_token, nasPortalUrl='https://global.example.test/nas')
    s_p1_1 = env.ok('sync', tp1)
    my1 = s_p1_1['myNas']
    check('공통 주소 설정 후 빈 설정 멤버: enabled=true·effectiveUrl=공통·isCustomUrl=false',
          my1['enabled'] is True and my1['effectiveUrl'] == 'https://global.example.test/nas' and my1['isCustomUrl'] is False
          and my1['url'] == '' and my1['globalPortalUrl'] == 'https://global.example.test/nas', my1)
    check('me.myNas 와 최상위 myNas 동일', s_p1_1['me'].get('myNas') == my1)

    # ---------------------------------------------------------------
    # ③ 본인 수정(settings.myNas.update) — 자기 것만, 나머지 거부
    # ---------------------------------------------------------------
    r_self = env.ok('settings.myNas.update', tp1, nasUrl='https://lee.example.test/portal', nasFolderHint='교육부 · 사진', nasUserHint='lee01')
    my2 = r_self['myNas']
    check('본인 수정: 개인 주소·폴더 메모·아이디 메모 저장·isCustomUrl=true',
          my2['url'] == 'https://lee.example.test/portal' and my2['effectiveUrl'] == 'https://lee.example.test/portal'
          and my2['isCustomUrl'] is True and my2['folderHint'] == '교육부 · 사진' and my2['userHint'] == 'lee01', my2)
    row = member_row(env, ip1)
    check('시트 「교역자」 행에 nasUrl·nasFolderHint·nasUserHint 저장',
          row.get('nasUrl') == 'https://lee.example.test/portal' and row.get('nasFolderHint') == '교육부 · 사진' and row.get('nasUserHint') == 'lee01', row)
    # 다음 sync 에 반영
    my2s = env.ok('sync', tp1)['myNas']
    check('본인 수정 후 sync: 해석된 myNas 반영', my2s['url'] == 'https://lee.example.test/portal' and my2s['isCustomUrl'] is True, my2s)

    # 다른 멤버의 NAS 를 바꾸려 들면 FORBIDDEN
    r_other = env.call_raw('settings.myNas.update', to1, memberId=ip1, nasUrl='https://hack.example.test/', nasUserHint='hacked')
    check('본인 수정: 다른 멤버 memberId 지정 → FORBIDDEN', r_other['ok'] is False and r_other['code'] == 'FORBIDDEN', r_other)
    check('본인 수정: 다른 멤버 값 그대로(변경 없음)', member_row(env, ip1).get('nasUrl') == 'https://lee.example.test/portal')

    # nasEnabled 는 본인이 못 바꿈
    r_en = env.call_raw('settings.myNas.update', to1, nasEnabled='N')
    r_en2 = env.call_raw('settings.myNas.update', to1, nasEnabled='Y')
    check('본인 수정: nasEnabled 변경 시도 → FORBIDDEN(관리자 전용)',
          r_en['ok'] is False and r_en['code'] == 'FORBIDDEN' and r_en2['ok'] is False and r_en2['code'] == 'FORBIDDEN', (r_en, r_en2))

    # URL 스킴·길이 검증
    for bad in ['javascript:alert(1)', 'data:text/html,<b>x</b>', 'ftp://nas.example.test/', 'file:///C:/x',
                'https://nas example.test/', 'vbscript:msgbox(1)', 'https://nas.example.test/' + ('a' * 520)]:
        rb = env.call_raw('settings.myNas.update', to1, nasUrl=bad)
        check(f'본인 수정 URL 거부: {bad[:30]}', rb['ok'] is False and rb['code'] == 'BAD_REQUEST', rb)
    check('URL 거부 후 저장값 그대로(빈 값)', member_row(env, io1).get('nasUrl') == '')
    r_http = env.ok('settings.myNas.update', to1, nasUrl='http://office.example.test/nas')
    check('http:// 주소는 허용', r_http['myNas']['url'] == 'http://office.example.test/nas', r_http['myNas'])

    # 긴 메모는 최대 길이로 잘라 저장
    long_folder = '가' * 250
    long_user = 'u' * 160
    r_long = env.ok('settings.myNas.update', to1, nasFolderHint=long_folder, nasUserHint=long_user)
    check('폴더 메모 최대 200자·아이디 메모 최대 100자로 제한',
          len(r_long['myNas']['folderHint']) == 200 and len(r_long['myNas']['userHint']) == 100, (len(r_long['myNas']['folderHint']), len(r_long['myNas']['userHint'])))

    # 기본값으로 되돌리기(빈 URL) → 공통 폴백
    r_reset = env.ok('settings.myNas.update', to1, nasUrl='')
    check('개인 주소 비우기: 공통 기본값으로 폴백(isCustomUrl=false·effectiveUrl=공통)',
          r_reset['myNas']['url'] == '' and r_reset['myNas']['effectiveUrl'] == 'https://global.example.test/nas' and r_reset['myNas']['isCustomUrl'] is False, r_reset['myNas'])

    # ---------------------------------------------------------------
    # ④ 비밀번호는 절대 받지 않는다
    # ---------------------------------------------------------------
    secret = 'SuperSecret-Pass-123!'
    r_pw1 = env.call_raw('settings.myNas.update', tp1, nasUrl='https://lee.example.test/', password=secret)
    r_pw2 = env.call_raw('settings.myNas.update', tp1, nasUrl='https://lee.example.test/', nasPassword=secret)
    r_pw3 = env.call_raw('admin.member.nas.update', admin_token, memberId=ip1, nasUrl='https://lee.example.test/', password=secret)
    check('비밀번호 필드(password/nasPassword) 전송 → BAD_REQUEST (본인·관리자 모두)',
          r_pw1['ok'] is False and r_pw1['code'] == 'BAD_REQUEST' and r_pw2['ok'] is False and r_pw3['ok'] is False and r_pw3['code'] == 'BAD_REQUEST', (r_pw1, r_pw2, r_pw3))
    check('비밀번호 거부 시 값 저장 안 됨(URL 변경 없음)',
          member_row(env, ip1).get('nasUrl') == 'https://lee.example.test/portal' and secret not in json.dumps(member_row(env, ip1), ensure_ascii=False))
    check('교역자 시트 어디에도 비밀번호 문자열 없음',
          secret not in json.dumps(table(env, 'MEMBERS'), ensure_ascii=False))
    # 빈 password 키는 조용히 무시(빈 값)
    r_pw_empty = env.ok('settings.myNas.update', tp1, nasUrl='https://lee.example.test/portal', password='')
    check('빈 password 키는 저장하지 않고 무시(성공·응답에 password 없음)',
          r_pw_empty['myNas']['url'] == 'https://lee.example.test/portal' and 'password' not in json.dumps(r_pw_empty).lower(), r_pw_empty)

    # ---------------------------------------------------------------
    # ⑤ 관리자 지정(admin.member.nas.update) · 목록(admin.members.list)
    # ---------------------------------------------------------------
    non_admin_update = env.call_raw('admin.member.nas.update', to1, memberId=ip1, nasEnabled='N')
    non_admin_list = env.call_raw('admin.members.list', to1)
    check('비관리자: admin.member.nas.update → FORBIDDEN', non_admin_update['ok'] is False and non_admin_update['code'] == 'FORBIDDEN', non_admin_update)
    check('비관리자: admin.members.list → FORBIDDEN', non_admin_list['ok'] is False and non_admin_list['code'] == 'FORBIDDEN', non_admin_list)

    # 관리자가 f1(최관리) 기본값 지정
    adm_set = env.ok('admin.member.nas.update', admin_token, memberId=if1, nasEnabled='Y', nasUrl='https://facility.example.test/', nasFolderHint='\\\\NAS\\관리', nasUserHint='choi')
    f_nas = adm_set['member']['nas']
    check('관리자 지정: 멤버 nas 필드 반영(url·folderHint·userHint·enabled)',
          f_nas['url'] == 'https://facility.example.test/' and f_nas['folderHint'] == '\\\\NAS\\관리' and f_nas['userHint'] == 'choi'
          and f_nas['enabled'] is True and f_nas['effectiveUrl'] == 'https://facility.example.test/', f_nas)
    s_f1 = env.ok('sync', tf1)['myNas']
    check('관리자 지정 직후 해당 멤버 sync: myNas 즉시 반영', s_f1['url'] == 'https://facility.example.test/' and s_f1['folderHint'] == '\\\\NAS\\관리' and s_f1['userHint'] == 'choi', s_f1)

    # 관리자 지정 URL 검증 · 잘못된 nasEnabled · 없는 멤버
    bad_adm = env.call_raw('admin.member.nas.update', admin_token, memberId=if1, nasUrl='javascript:alert(1)')
    check('관리자 지정: javascript: URL 거부 BAD_REQUEST', bad_adm['ok'] is False and bad_adm['code'] == 'BAD_REQUEST', bad_adm)
    bad_en = env.call_raw('admin.member.nas.update', admin_token, memberId=if1, nasEnabled='MAYBE')
    check('관리자 지정: 잘못된 nasEnabled → BAD_REQUEST', bad_en['ok'] is False and bad_en['code'] == 'BAD_REQUEST', bad_en)
    no_mem = env.call_raw('admin.member.nas.update', admin_token, memberId='u-none', nasUrl='https://x.example.test/')
    check('관리자 지정: 없는 멤버 → NOT_FOUND', no_mem['ok'] is False and no_mem['code'] == 'NOT_FOUND', no_mem)

    # 관리자 목록
    lst = env.ok('admin.members.list', admin_token)
    by_id = {m['id']: m for m in lst['members']}
    check('admin.members.list: 전체 멤버·각 nas 필드 포함·globalPortalUrl 포함',
          len(lst['members']) == 4 and all('nas' in m for m in lst['members']) and lst['globalPortalUrl'] == 'https://global.example.test/nas'
          and by_id[if1]['nas']['url'] == 'https://facility.example.test/', list(by_id.keys()))
    check('admin.members.list: 비밀번호 필드 없음', 'password' not in json.dumps(lst, ensure_ascii=False).lower())

    # 관리자 sync 의 members 에도 nas 포함
    adm_sync = env.ok('sync', admin_token)
    adm_by_id = {m['id']: m for m in adm_sync['members']}
    check('관리자 sync: members[].nas 포함(관리 화면용)', adm_by_id[if1]['nas']['url'] == 'https://facility.example.test/' and adm_by_id[ip1]['nas']['url'] == 'https://lee.example.test/portal')

    # ---------------------------------------------------------------
    # ⑥ 비관리자에게 다른 멤버 nas 값 비노출
    # ---------------------------------------------------------------
    s_p1_raw = json.dumps(env.call_raw('sync', tp1), ensure_ascii=False)
    check('비관리자 sync: 다른 멤버 nasUrl·userHint·folderHint 문자열 없음',
          'https://facility.example.test/' not in s_p1_raw and 'choi' not in s_p1_raw and '\\\\NAS\\관리' not in s_p1_raw, s_p1_raw[:200])
    check('비관리자 sync: 본인 myNas 는 포함', 'https://lee.example.test/portal' in s_p1_raw)
    s_p1 = env.ok('sync', tp1)
    check('비관리자 sync: members[] 항목에 token·nas·nasUrl 키 없음',
          all(('token' not in m and 'nas' not in m and 'nasUrl' not in m and 'nasUserHint' not in m and 'nasFolderHint' not in m) for m in s_p1['members']),
          [list(m.keys()) for m in s_p1['members']][:2])
    # 다른 읽기 API 응답에도 없음
    g_get = json.dumps(env.call_raw('group.get', to1, roomId='group'), ensure_ascii=False)
    rooms_l = json.dumps(env.call_raw('rooms.list', to1), ensure_ascii=False)
    check('group.get·rooms.list 응답에 다른 멤버 NAS 값 없음',
          'https://facility.example.test/' not in g_get and 'choi' not in g_get and 'https://lee.example.test/' not in g_get
          and 'https://facility.example.test/' not in rooms_l and 'choi' not in rooms_l)
    # 관리자라고 자기 myNas 는 본인 것
    check('관리자 sync: myNas 는 관리자 본인 것(공통 기본값)',
          adm_sync['myNas']['globalPortalUrl'] == 'https://global.example.test/nas' and adm_sync['myNas']['url'] == '', adm_sync['myNas'])

    # ---------------------------------------------------------------
    # ⑦ nasEnabled='N' — 차단·버튼 숨김 조건·본인 덮어쓰기 차단
    # ---------------------------------------------------------------
    env.ok('admin.member.nas.update', admin_token, memberId=if1, nasEnabled='N')
    s_f1_off = env.ok('sync', tf1)['myNas']
    check('관리자 N: 해당 멤버 myNas.enabled=false·disabledByAdmin=true', s_f1_off['enabled'] is False and s_f1_off['disabledByAdmin'] is True, s_f1_off)
    check('관리자 N: 주소·메모 데이터는 보존', s_f1_off['url'] == 'https://facility.example.test/' and s_f1_off['folderHint'] == '\\\\NAS\\관리', s_f1_off)
    r_blocked = env.call_raw('settings.myNas.update', tf1, nasUrl='https://try.example.test/', nasUserHint='try')
    check('관리자 N 상태: 본인 수정 시도 → FORBIDDEN·값 변경 없음',
          r_blocked['ok'] is False and r_blocked['code'] == 'FORBIDDEN' and member_row(env, if1).get('nasUrl') == 'https://facility.example.test/'
          and member_row(env, if1).get('nasUserHint') == 'choi', r_blocked)
    # 다시 허용 → 이전 값 그대로 복원
    env.ok('admin.member.nas.update', admin_token, memberId=if1, nasEnabled='Y')
    s_f1_on = env.ok('sync', tf1)['myNas']
    check('관리자 Y 복원: 이전 주소·메모 그대로 enabled=true', s_f1_on['enabled'] is True and s_f1_on['url'] == 'https://facility.example.test/' and s_f1_on['userHint'] == 'choi', s_f1_on)
    # 빈 값('') 자동 복원
    env.ok('admin.member.nas.update', admin_token, memberId=if1, nasEnabled='')
    check('관리자 빈 값: 자동 규칙(주소 있으면 허용)으로 복원', env.ok('sync', tf1)['myNas']['enabled'] is True and member_row(env, if1).get('nasEnabled') == '')

    # ---------------------------------------------------------------
    # ⑧ 캐시 무효화 · dataVersion · 경량 sync
    # ---------------------------------------------------------------
    dv_before = env.ok('sync', tf1).get('dataVersion')
    check('dataVersion 존재', bool(dv_before), dv_before)
    upd_self = env.ok('settings.myNas.update', tf1, nasFolderHint='새 폴더 메모')
    dv_after = upd_self.get('dataVersion')
    check('본인 수정 응답에 새 dataVersion 포함(캐시 즉시 무효화)', bool(dv_after) and dv_after != dv_before, (dv_before, dv_after))
    after_since = env.ok('sync', tf1, since=dv_before)
    check('옛 dataVersion 으로 sync(since): unchanged 아님·새 myNas 즉시 반영',
          not after_since.get('unchanged') and after_since['myNas']['folderHint'] == '새 폴더 메모', after_since.get('unchanged'))
    same_after = env.ok('sync', tf1, since=dv_after)
    check('새 dataVersion 으로 sync(since): 경량 unchanged', same_after.get('unchanged') is True, same_after)
    # CacheService MEMBERS 스냅샷이 옛 값을 돌려주지 않는지
    snap_has_new = env.ctx.eval('(function(){var s=snapshotGet_("MEMBERS"); if(!s) return "nosnap"; var r=s.filter(function(m){return m.id===' + json.dumps(if1) + ';})[0]; return r && r.nasFolderHint;})()')
    check('CacheService MEMBERS 스냅샷도 최신 값(옛 값 아님)', json.loads(json.dumps(snap_has_new)) == '새 폴더 메모', snap_has_new)
    # 관리자 수정도 dataVersion 무효화
    dv2 = env.ok('sync', tp1).get('dataVersion')
    adm_upd = env.ok('admin.member.nas.update', admin_token, memberId=ip1, nasFolderHint='관리자 수정 메모')
    check('관리자 수정 응답 dataVersion 갱신·멤버 sync 새 값', adm_upd.get('dataVersion') and adm_upd['dataVersion'] != dv2
          and env.ok('sync', tp1, since=dv2)['myNas']['folderHint'] == '관리자 수정 메모', adm_upd.get('dataVersion'))

    # ---------------------------------------------------------------
    # ⑨ 비업무 시간 차단 sync 에도 본인 myNas 만
    # ---------------------------------------------------------------
    T.set_kst(env, datetime.fromisoformat('2026-12-29T21:00:00+09:00'))  # 화 21:00 (업무 시간 밖)
    blocked = env.ok('sync', tp1)
    check('비업무 시간 sync: outsideWorkHours=true·me.myNas·최상위 myNas 포함',
          blocked.get('outsideWorkHours') is True and blocked.get('myNas', {}).get('url') == 'https://lee.example.test/portal'
          and blocked['me'].get('myNas', {}).get('url') == 'https://lee.example.test/portal', blocked.get('myNas'))
    check('비업무 시간 차단 sync: 다른 멤버 nas 값 없음',
          'https://facility.example.test/' not in json.dumps(blocked, ensure_ascii=False) and 'choi' not in json.dumps(blocked, ensure_ascii=False))
    T.set_kst(env, datetime.fromisoformat('2026-12-29T10:00:00+09:00'))

    # ---------------------------------------------------------------
    # ⑩ me.update 응답에도 myNas · 응답 성능(<1,000ms)
    # ---------------------------------------------------------------
    me_upd = env.ok('me.update', tp1, name='이교역', role='전도사')
    check('me.update 응답: me.myNas·최상위 myNas 포함', me_upd.get('myNas', {}).get('url') == 'https://lee.example.test/portal'
          and me_upd['me'].get('myNas', {}).get('url') == 'https://lee.example.test/portal', me_upd.get('myNas'))
    t0 = time.perf_counter()
    env.ok('sync', tp1)
    sync_ms = (time.perf_counter() - t0) * 1000
    t1 = time.perf_counter()
    env.ok('settings.myNas.update', tp1, nasUserHint='lee02')
    upd_ms = (time.perf_counter() - t1) * 1000
    check('<1,000ms: sync·본인 NAS 저장(모의 백엔드 실행 시간)', sync_ms < 1000 and upd_ms < 1000, (round(sync_ms, 1), round(upd_ms, 1)))

    # ---------------------------------------------------------------
    # 결과
    # ---------------------------------------------------------------
    passed = sum(1 for c in CHECKS if c['ok'])
    failed = len(CHECKS) - passed
    report = {'passed': passed, 'failed': failed, 'total': len(CHECKS), 'checks': CHECKS,
              'timings_ms': {'sync_ms': round(sync_ms, 1), 'my_nas_update_ms': round(upd_ms, 1)}}
    (ROOT / 'tests' / 'v171_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'\n=== v1.7.1 백엔드 검증: {passed}/{len(CHECKS)} 통과, 실패 {failed} ===')
    return 0 if failed == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
