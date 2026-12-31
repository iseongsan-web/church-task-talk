#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v1.7.1 백엔드 검증 — 채팅방 공지(관리자 전용 RBAC·방 격리·버전 충돌·소프트 삭제·activeNoticeId 하위 호환),
NAS 바로가기 설정(스킴 검증·하드코딩 금지), 관리자 전용 backup.manifest, CacheService 캐시 무효화.

사용: python3 tests/v170_test.py
결과: tests/v170_report.json
"""
import json
import pathlib
import re
import sys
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


def lock_count(env):
    return len(json.loads(env.ctx.eval('JSON.stringify(__env.lockEvents)')))


def notif_rows(env, **cond_map):
    rows = table(env, 'NOTIFS')
    out = []
    for r in rows:
        if all(str(r.get(k, '')) == str(v) for k, v in cond_map.items()):
            out.append(r)
    return out


def main():
    env = T.Env()
    T.set_kst(env, datetime.fromisoformat('2026-12-29T10:00:00+09:00'))  # 화 10:00 (업무 시간)

    # ---------------------------------------------------------------
    # ⓪ 정적 검사 — 버전 · 하드코딩 IP/URL 금지 · XSS 안전 렌더
    # ---------------------------------------------------------------
    code_text = (ROOT / 'gas-backend' / 'Code.gs').read_text(encoding='utf-8')
    app_text = (ROOT / 'app.js').read_text(encoding='utf-8')
    html_text = (ROOT / 'index.html').read_text(encoding='utf-8')
    sw_text = (ROOT / 'sw.js').read_text(encoding='utf-8')
    check('서버 버전 v1.7.4', "VERSION: '1.8.1'" in code_text)
    check('프런트 v1.7.1 · sw v8 · ?v=1.8.1 자산',
          "var APP_VERSION = '1.8.1'" in app_text and "CACHE_NAME = 'church-task-talk-v19'" in sw_text
          and "SW_VERSION = '1.8.1'" in sw_text and 'app.js?v=1.8.1' in html_text and '앱 v1.8.1' in html_text)
    ip_re = re.compile(r'\b(?:192\.168|10\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b')
    for label, txt in (('Code.gs', code_text), ('app.js', app_text), ('index.html', html_text), ('sw.js', sw_text)):
        check(f'하드코딩 사설 IP 없음 ({label})', not ip_re.search(txt), ip_re.findall(txt)[:3])
        check(f'NAS 주소/토큰 하드코딩 없음 ({label})', "nasPortalUrl: 'http" not in txt and "nasPortalUrl = 'http" not in txt and 'nas://' not in txt.replace('isgnas://', ''))   # v1.8.1: isgnas:// 프로토콜은 예외
    check('서버: normalizeNasUrl_ http/https 외 스킴 거부 로직', 'function normalizeNasUrl_' in code_text and "!/^https?:\\/\\/[^\\s]+$/i.test(s)" in code_text)
    check('프런트: 클라이언트 검증 nasUrlSafe + 동기 window.open(NAS)', 'function nasUrlSafe' in app_text and "window.open(url, '_blank', 'noopener,noreferrer')" in app_text)
    check('프런트: 공지 제목·본문 esc() 렌더(HTML 주입 방지)', "'<span class=\"notice-title\">' + esc(n.title)" in app_text and "esc(n.body)" in app_text)
    check('프런트: 관리자 전용 버튼 조건 state.me.isAdmin', 'var isAdmin = !!(state.me && state.me.isAdmin);' in app_text)
    check('ops 백업 패키지 4파일 존재',
          all((ROOT / 'ops' / 'nas-weekly-backup' / f).exists() for f in ['sync_to_nas.ps1', 'config.example.json', 'register_weekly_task.ps1', 'README.md']))

    # ---------------------------------------------------------------
    # 준비: firstSetup + 회원 + 구독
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

    sub_o1 = env.push.make_subscription('o1')
    sub_p1 = env.push.make_subscription('p1')
    env.ok('push.subscribe', to1, subscription=sub_o1, ua='test')
    env.ok('push.subscribe', tp1, subscription=sub_p1, ua='test')
    env.push.requests.clear()

    ping = env.call_raw('ping')
    check('ping: version 1.8.1', ping['ok'] and ping['data']['version'] == '1.8.1', ping)

    # ---------------------------------------------------------------
    # ① 스키마: 채팅방 activeNoticeId 1열 추가 · 공지 시트 12열 · 하위 호환
    # ---------------------------------------------------------------
    hdr_rooms = json.loads(env.ctx.eval('JSON.stringify(sheetOf_("ROOMS").getRange(1,1,1,9).getValues()[0])'))
    check('채팅방 시트: 기존 8열 뒤에 activeNoticeId 1열', hdr_rooms == ['id', 'name', 'type', 'memberIdsJson', 'createdBy', 'createdAt', 'active', 'archived', 'activeNoticeId'], hdr_rooms)
    hdr_notices = json.loads(env.ctx.eval('JSON.stringify(sheetOf_("NOTICES").getRange(1,1,1,12).getValues()[0])'))
    check('공지 시트 12열(noticeId,roomId,title,body,authorId,authorName,version,status,createdAt,updatedAt,updatedBy,notifyPush)',
          hdr_notices == ['noticeId', 'roomId', 'title', 'body', 'authorId', 'authorName', 'version', 'status', 'createdAt', 'updatedAt', 'updatedBy', 'notifyPush'], hdr_notices)

    # v1.6.0 이하 행(activeNoticeId 열이 없던 시절) 흉내: 셀을 빈 값으로 두고도 정상 동작해야 한다
    env.ctx.eval('(function(){ var sh=sheetOf_("ROOMS"); var vals=sh.getRange(2,1,1,9).getValues()[0]; vals[8]=""; sh.getRange(2,1,1,9).setValues([vals]); _tableCache={}; })()')
    rooms_old = env.ok('rooms.list', to1)
    check('하위 호환: activeNoticeId 빈 기존 방 → rooms.list 정상·activeNotice null',
          len(rooms_old['rooms']) == 1 and rooms_old['rooms'][0]['id'] == 'group' and rooms_old['rooms'][0].get('activeNotice') is None, rooms_old['rooms'])

    # ---------------------------------------------------------------
    # ② NAS 설정 — 기본 빈 값 · 관리자만 변경 · 스킴 검증 · sync 로 전원에게 전달
    # ---------------------------------------------------------------
    s0 = env.ok('sync', admin_token)['settings']
    check('NAS 기본값: nasPortalUrl 빈 문자열·nasSmbHint 빈 문자열', s0.get('nasPortalUrl') == '' and s0.get('nasSmbHint') == '', s0)
    check('설정 맵 CacheService 캐시(WT_SETTINGS_MAP)', env.ctx.eval('!!CacheService.getScriptCache().get("WT_SETTINGS_MAP")') is True)

    for bad in ['javascript:alert(1)', 'file:///C:/Windows', 'data:text/html,<b>x</b>', 'ftp://nas.example.test', 'nas.example.test', 'https://nas example.test', 'vbscript:msgbox(1)']:
        r = env.call_raw('settings.update', admin_token, nasPortalUrl=bad)
        check(f'NAS 주소 거부: {bad[:28]}', r['ok'] is False and r['code'] == 'BAD_REQUEST', r)
    rn = env.call_raw('settings.update', to1, nasPortalUrl='https://nas.example.test/')
    check('NAS 주소: 관리자가 아니면 변경 불가(FORBIDDEN)', rn['ok'] is False and rn['code'] == 'FORBIDDEN', rn)

    upd = env.ok('settings.update', admin_token, nasPortalUrl='https://nas.example.test:8443/portal', nasSmbHint='\\\\NAS-TEST\\backup\\업무지시_자료')
    check('NAS 주소 저장(https)·smb 힌트 저장', upd['settings']['nasPortalUrl'] == 'https://nas.example.test:8443/portal' and upd['settings']['nasSmbHint'] == '\\\\NAS-TEST\\backup\\업무지시_자료', upd['settings'])
    so1 = env.ok('sync', to1)['settings']
    check('일반 교역자 sync 에도 nasPortalUrl·nasSmbHint 내려옴', so1.get('nasPortalUrl') == 'https://nas.example.test:8443/portal' and so1.get('nasSmbHint') == '\\\\NAS-TEST\\backup\\업무지시_자료', so1)
    upd_http = env.ok('settings.update', admin_token, nasPortalUrl='http://nas.example.test/')
    check('http:// 주소는 허용', upd_http['settings']['nasPortalUrl'] == 'http://nas.example.test/', upd_http['settings'])
    upd_clear = env.ok('settings.update', admin_token, nasPortalUrl='')
    check('빈 값으로 NAS 주소 해제(기능 끔)', upd_clear['settings']['nasPortalUrl'] == '', upd_clear['settings'])
    env.ok('settings.update', admin_token, nasPortalUrl='https://nas.example.test/', nasSmbHint='')

    # ---------------------------------------------------------------
    # ③ 공지: 방 만들기 · 관리자만 작성(RBAC) · 푸시 · 방 격리
    # ---------------------------------------------------------------
    dm = env.ok('room.create', admin_token, type='direct', memberId=io1)['room']
    dm_id = dm['id']
    gr = env.ok('room.create', admin_token, type='group', name='교역자방', memberIds=[ip1])['room']
    gr_id = gr['id']

    # 비관리자(교역자 포함) 작성 차단
    for tok, label in ((tp1, '교역자(리더, 비관리자)'), (to1, '사무직원'), (tf1, '관리직원')):
        r = env.call_raw('notice.create', tok, roomId='group', title='몰래 공지', body='내용')
        check(f'공지 작성 차단: {label} → FORBIDDEN + 한국어 안내',
              r['ok'] is False and r['code'] == 'FORBIDDEN' and '관리자' in r['error'], r)

    # 빈 제목/내용 검증
    rb = env.call_raw('notice.create', admin_token, roomId='group', title='', body='내용')
    check('공지 작성 검증: 제목 필수', rb['ok'] is False and rb['code'] == 'BAD_REQUEST', rb)
    rb2 = env.call_raw('notice.create', admin_token, roomId='group', title='제목', body='   ')
    check('공지 작성 검증: 내용 필수', rb2['ok'] is False and rb2['code'] == 'BAD_REQUEST', rb2)
    rb3 = env.call_raw('notice.create', admin_token, roomId='r_nonexistent', title='제목', body='내용')
    check('공지 작성 검증: 없는 방 → NOT_FOUND', rb3['ok'] is False and rb3['code'] == 'NOT_FOUND', rb3)

    # 정상 작성(전체 채팅방) — 푸시: 구독한 o1·p1 에게, 작성자 admin 제외
    env.push.requests.clear()
    n1 = env.ok('notice.create', admin_token, roomId='group', title='전체 공지 제목', body='첫째 줄\n둘째 줄 <b>굵게</b> & <script>alert(1)</script>')
    n1id = n1['notice']['noticeId']
    check('공지 작성: noticeId·version=1·status=active·작성자', n1['notice']['noticeId'].startswith('nt') and n1['notice']['version'] == 1 and n1['notice']['status'] == 'active' and n1['notice']['authorName'] == '정광연', n1['notice'])
    check('공지 작성: plain text 그대로 저장(XSS 문자열 escape 없이 원문 보관 → 프런트 esc 렌더)', '<script>alert(1)</script>' in n1['notice']['body'], n1['notice'])
    rows_g = table(env, 'ROOMS')
    grow = [r for r in rows_g if r['id'] == 'group'][0]
    check('공지 작성: 채팅방.activeNoticeId = 새 공지 id', grow.get('activeNoticeId') == n1id, grow)
    notif_n = notif_rows(env, type='notice')
    check('공지 푸시: 다른 활성 멤버 o1·p1·f1에게 알림(작성자 admin 제외, 전체 3건·f1 구독 없음 inapp)',
          len(notif_n) == 3 and set(r['memberId'] for r in notif_n) == {io1, ip1, if1}
          and [r for r in notif_n if r['memberId'] == if1][0]['status'] == 'inapp', notif_n)
    ok_push = [r for r in env.push.requests if r.get('ok')]
    check('공지 푸시: Web Push 복호화 2건 성공·제목에 공지', len(ok_push) == 2 and all('공지' in r['payload']['title'] for r in ok_push), [r.get('error') for r in env.push.requests])
    check('공지 푸시 payload: 누르면 전체 채팅방(view=group&roomId=group)으로', all(r['payload'].get('view') == 'group' and r['payload'].get('roomId') == 'group' and 'view=group' in r['payload']['url'] for r in ok_push), [r['payload'] for r in ok_push])
    check('공지 푸시: 락 해제 뒤 발송(락 중 fetch 0)', all(not f['held'] for f in json.loads(env.ctx.eval('JSON.stringify(__env.fetchDuringLock)'))), env.ctx.eval('JSON.stringify(__env.fetchDuringLock)'))

    # 번들 전달: rooms.list / group.get / sync
    ro = env.ok('rooms.list', to1)['rooms']
    check('rooms.list 번들: 전체 방 activeNotice 포함(별도 요청 없이 첫 화면에)', ro[0]['id'] == 'group' and ro[0].get('activeNotice') and ro[0]['activeNotice']['noticeId'] == n1id and ro[0]['activeNotice']['title'] == '전체 공지 제목', ro[0])
    gg_o = env.ok('group.get', to1, roomId='group', markRead=False)
    check('group.get 번들: channel.activeNotice·top activeNotice 포함', gg_o['channel'].get('activeNotice', {}).get('noticeId') == n1id and gg_o.get('activeNotice', {}).get('noticeId') == n1id, gg_o['channel'].keys())
    syn_o = env.ok('sync', to1)
    check('sync.rooms 번들: activeNotice 포함', any(r['id'] == 'group' and r.get('activeNotice', {}).get('noticeId') == n1id for r in syn_o['rooms']), syn_o['rooms'])

    # notice.list: 읽기 전용(락 없음) · 멤버 읽기 가능 · isAdmin 구분
    lk0 = lock_count(env)
    nl = env.ok('notice.list', to1, roomId='group')
    check('notice.list: 일반 멤버 읽기 가능·active/목록 반환·isAdmin false', nl['active']['noticeId'] == n1id and len(nl['notices']) == 1 and nl['isAdmin'] is False, nl)
    check('notice.list: 락 없음(읽기 전용)', lock_count(env) == lk0, (lk0, lock_count(env)))
    check('notice.list: CacheService 스냅샷 캐시 생성(WT_NTL_)', env.ctx.eval('(function(){var k=Object.keys(__env.cache).filter(function(x){return x.indexOf("WT_NTL_group_")===0}); return k.length>0;})()') is True, env.ctx.eval('JSON.stringify(Object.keys(__env.cache))'))

    # 두 번째 공지 → 이전 공지 archived, 새 공지 active, 버전·목록 순서
    env.push.requests.clear()
    n2 = env.ok('notice.create', admin_token, roomId='group', title='두 번째 공지', body='내용 2', notifyPush=False)
    n2id = n2['notice']['noticeId']
    nl2 = env.ok('notice.list', admin_token, roomId='group')
    st_by_id = {n['noticeId']: n['status'] for n in nl2['notices']}
    check('새 공지 고정: 이전 active → archived, 새 공지 active', st_by_id.get(n1id) == 'archived' and st_by_id.get(n2id) == 'active' and nl2['active']['noticeId'] == n2id, nl2)
    check('공지 이력 순서: 최근 수정(새 공지)이 맨 위', nl2['notices'][0]['noticeId'] == n2id and len(nl2['notices']) == 2, nl2['notices'])
    check('notifyPush=false: 푸시 알림 0건', len(notif_rows(env, type='notice', title=None)) >= 0 and len([r for r in env.push.requests if r.get('ok')]) == 0, len(env.push.requests))

    # 방 격리: 교역자방(admin+p1), 1:1방(admin+o1)
    n_gr = env.ok('notice.create', admin_token, roomId=gr_id, title='교역자방 공지', body='교역자만')
    n_dm = env.ok('notice.create', admin_token, roomId=dm_id, title='1:1 공지', body='개인방')
    r_iso1 = env.call_raw('notice.list', to1, roomId=gr_id)
    check('방 격리: 비멤버 o1 은 교역자방 공지 목록 FORBIDDEN', r_iso1['ok'] is False and r_iso1['code'] == 'FORBIDDEN', r_iso1)
    r_iso2 = env.call_raw('notice.list', tp1, roomId=dm_id)
    check('방 격리: 비멤버 p1 은 1:1방 공지 목록 FORBIDDEN', r_iso2['ok'] is False and r_iso2['code'] == 'FORBIDDEN', r_iso2)
    r_iso3 = env.call_raw('group.get', to1, roomId=gr_id)
    check('방 격리: 비멤버 o1 group.get 교역자방 FORBIDDEN', r_iso3['ok'] is False and r_iso3['code'] == 'FORBIDDEN', r_iso3)
    nl_o_group = env.ok('notice.list', to1, roomId='group')
    check('방 격리: 전체 채팅방 목록에 다른 방 공지가 새지 않음', all(n['noticeId'] != n_gr['notice']['noticeId'] and n['noticeId'] != n_dm['notice']['noticeId'] for n in nl_o_group['notices']), nl_o_group)
    ro_o = env.ok('rooms.list', to1)['rooms']
    check('방 격리: rooms.list 에 초대 안 된 방(교역자방) 없음·1:1방은 초대됐으니 있음', gr_id not in [r['id'] for r in ro_o] and dm_id in [r['id'] for r in ro_o], [r['id'] for r in ro_o])
    nl_p_gr = env.ok('notice.list', tp1, roomId=gr_id)
    check('방 격리: 멤버 p1 은 교역자방 공지 읽기 가능', nl_p_gr['active']['noticeId'] == n_gr['notice']['noticeId'], nl_p_gr)
    nl_o_dm = env.ok('notice.list', to1, roomId=dm_id)
    check('방 격리: 1:1방 멤버 o1 은 그 방 공지 읽기 가능', nl_o_dm['active']['noticeId'] == n_dm['notice']['noticeId'], nl_o_dm)

    # 업무 시간 밖: 비예외 일반 교역자 notice.list 차단(관리자는 허용)
    T.set_kst(env, datetime.fromisoformat('2026-12-28T03:00:00+09:00'))  # 월 03:00 휴무
    out_o = env.call_raw('notice.list', to1, roomId='group')
    check('업무 시간 밖: 일반 교역자 notice.list OUTSIDE_WORK_HOURS', out_o['ok'] is False and out_o['code'] == 'OUTSIDE_WORK_HOURS', out_o)
    adm_out = env.ok('notice.list', admin_token, roomId='group')
    check('업무 시간 밖: 관리자는 notice.list 가능', adm_out['active']['noticeId'] == n2id, adm_out)
    T.set_kst(env, datetime.fromisoformat('2026-12-29T10:00:00+09:00'))

    # ---------------------------------------------------------------
    # ④ 수정(버전 충돌) · 고정 해제 · 소프트 삭제
    # ---------------------------------------------------------------
    ru = env.call_raw('notice.update', to1, noticeId=n2id, title='덮어쓰기', body='x', version=1)
    check('공지 수정 차단: 비관리자 FORBIDDEN', ru['ok'] is False and ru['code'] == 'FORBIDDEN', ru)
    ru2 = env.call_raw('notice.update', admin_token, noticeId=n2id, title='수정', body='수정 내용', version=99)
    check('공지 수정: 버전 불일치 CONFLICT', ru2['ok'] is False and ru2['code'] == 'CONFLICT' and '수정' in ru2['error'], ru2)
    ru3 = env.call_raw('notice.update', admin_token, noticeId=n2id, title='수정', body='수정 내용')
    check('공지 수정: 버전 누락 BAD_REQUEST', ru3['ok'] is False and ru3['code'] == 'BAD_REQUEST', ru3)
    ru4 = env.ok('notice.update', admin_token, noticeId=n2id, title='수정된 공지', body='수정된 내용', version=1)
    check('공지 수정: version 2 로 증가·제목/내용 반영·updatedBy', ru4['notice']['version'] == 2 and ru4['notice']['title'] == '수정된 공지' and ru4['notice']['body'] == '수정된 내용' and ru4['notice']['updatedBy'] == admin_id, ru4['notice'])
    # 오래된 version 으로 다시 수정 → CONFLICT (낙관적 검사)
    ru5 = env.call_raw('notice.update', admin_token, noticeId=n2id, title='또 수정', body='x', version=1)
    check('공지 수정: 오래된 버전(1) 재시도 CONFLICT', ru5['ok'] is False and ru5['code'] == 'CONFLICT', ru5)
    # 캐시 무효화 확인 — 수정 직후 notice.list 가 새 내용
    nl3 = env.ok('notice.list', to1, roomId='group')
    check('수정 직후 캐시 무효화: notice.list 가 새 제목·v2 반환', nl3['active']['title'] == '수정된 공지' and nl3['active']['version'] == 2, nl3['active'])

    # 고정 해제
    runp = env.call_raw('notice.unpin', to1, noticeId=n2id)
    check('공지 고정 해제 차단: 비관리자 FORBIDDEN', runp['ok'] is False and runp['code'] == 'FORBIDDEN', runp)
    unp = env.ok('notice.unpin', admin_token, noticeId=n2id)
    grow2 = [r for r in table(env, 'ROOMS') if r['id'] == 'group'][0]
    check('고정 해제: status archived·채팅방.activeNoticeId 비움·changed true', unp['notice']['status'] == 'archived' and grow2.get('activeNoticeId') == '' and unp.get('changed') is True, (unp, grow2))
    ro_after_unpin = env.ok('rooms.list', to1)['rooms']
    check('고정 해제 후 rooms.list activeNotice null', ro_after_unpin[0].get('activeNotice') is None, ro_after_unpin[0])
    gg_un = env.ok('group.get', to1, roomId='group', markRead=False)
    check('고정 해제 후 group.get activeNotice null', gg_un['channel'].get('activeNotice') is None and gg_un.get('activeNotice') is None, gg_un['channel'].get('activeNotice'))
    nl_un = env.ok('notice.list', to1, roomId='group')
    check('고정 해제: 이력에는 남음(삭제 아님, archived 2건)·active null', nl_un['active'] is None and len(nl_un['notices']) == 2 and all(n['status'] == 'archived' for n in nl_un['notices']), nl_un)

    # 다시 고정할 공지 하나 만들고 삭제(소프트 삭제) — 기존 이력도 보존
    n3 = env.ok('notice.create', admin_token, roomId='group', title='삭제할 공지', body='삭제 대상', notifyPush=False)
    n3id = n3['notice']['noticeId']
    rdel = env.call_raw('notice.delete', to1, noticeId=n3id)
    check('공지 삭제 차단: 비관리자 FORBIDDEN', rdel['ok'] is False and rdel['code'] == 'FORBIDDEN', rdel)
    dele = env.ok('notice.delete', admin_token, noticeId=n3id)
    grow3 = [r for r in table(env, 'ROOMS') if r['id'] == 'group'][0]
    check('소프트 삭제: deleted·activeNoticeId 비움', dele.get('deleted') is True and grow3.get('activeNoticeId') == '', (dele, grow3))
    nrow = [r for r in table(env, 'NOTICES') if r['noticeId'] == n3id]
    check('소프트 삭제: 시트 행은 남고 status=deleted(이력 보존)', len(nrow) == 1 and nrow[0]['status'] == 'deleted', nrow)
    nl_del = env.ok('notice.list', admin_token, roomId='group')
    check('삭제 후 notice.list: deleted 공지 미노출·이전 이력 2건 유지', nl_del['active'] is None and all(n['noticeId'] != n3id for n in nl_del['notices']) and len(nl_del['notices']) == 2, nl_del)

    # ---------------------------------------------------------------
    # ⑤ backup.manifest — 관리자 전용·모든 방/업무 첨부 메타데이터
    # ---------------------------------------------------------------
    # 첨부 4종: 전체 채팅방, 1:1방, 단체방(교역자방), 업무(task.create) + 업무 댓글
    gpost = env.ok('group.post', admin_token, roomId='group', body='전체방 첨부', attachments=[T.make_file('전체 방 안내.txt', b'whole-room')])
    dpost = env.ok('group.post', admin_token, roomId=dm_id, body='1:1 첨부', attachments=[T.make_file('개인방 사진.jpg', b'\xff\xd8\xffjpeg')])
    grpost = env.ok('group.post', admin_token, roomId=gr_id, body='교역자방 첨부', attachments=[T.make_file('교역자 자료.hwp', b'hwpdata')])
    tsk = env.ok('task.create', admin_token, title='주보 접기', content='접어 주세요', targetIds=[io1], attachments=[T.make_file('주보 시안.pdf', b'%PDF-1.4')])
    tsk2 = env.ok('task.create', admin_token, title='현수막', content='시안 부탁', targetIds=[io1])
    env.ok('task.comment', admin_token, taskId=tsk2['taskId'], body='첨부', attachments=[T.make_file('현수막.png', b'\x89PNG')])

    rm_o = env.call_raw('backup.manifest', to1)
    check('backup.manifest: 비관리자 FORBIDDEN', rm_o['ok'] is False and rm_o['code'] == 'FORBIDDEN', rm_o)
    rm_p = env.call_raw('backup.manifest', tp1)
    check('backup.manifest: 교역자(리더)도 FORBIDDEN(관리자 전용)', rm_p['ok'] is False and rm_p['code'] == 'FORBIDDEN', rm_p)
    lk1 = lock_count(env)
    man = env.ok('backup.manifest', admin_token)
    check('backup.manifest: 관리자 성공·읽기 전용(락 없음)', man['count'] == 5 and lock_count(env) == lk1, (man['count'], lk1, lock_count(env)))
    files_m = man['files']
    check('backup.manifest: 행 필드(roomId,roomTitle,roomType,taskId,fileName,driveFileId,mimeType,size,createdAt,updatedAt)',
          all(all(k in f for k in ['roomId', 'roomTitle', 'roomType', 'taskId', 'fileName', 'driveFileId', 'mimeType', 'size', 'createdAt', 'updatedAt']) for f in files_m), files_m[:1])
    by_name = {f['fileName']: f for f in files_m}
    check('backup.manifest: 전체 채팅방 첨부 roomType=all·roomId=group', by_name['전체 방 안내.txt']['roomType'] == 'all' and by_name['전체 방 안내.txt']['roomId'] == 'group' and '전체' in by_name['전체 방 안내.txt']['roomTitle'], by_name['전체 방 안내.txt'])
    check('backup.manifest: 1:1 개인방 포함 roomType=direct·roomId=dm:…', by_name['개인방 사진.jpg']['roomType'] == 'direct' and by_name['개인방 사진.jpg']['roomId'] == dm_id and by_name['개인방 사진.jpg']['roomTitle'] == '김사무', by_name['개인방 사진.jpg'])
    check('backup.manifest: 단체(직군)방 roomType=group·roomTitle=교역자방', by_name['교역자 자료.hwp']['roomType'] == 'group' and by_name['교역자 자료.hwp']['roomId'] == gr_id and by_name['교역자 자료.hwp']['roomTitle'] == '교역자방', by_name['교역자 자료.hwp'])
    check('backup.manifest: 업무 첨부 roomType=task·taskId·taskTitle·roomTitle', by_name['주보 시안.pdf']['roomType'] == 'task' and by_name['주보 시안.pdf']['taskId'] == tsk['taskId'] and by_name['주보 시안.pdf']['taskTitle'] == '주보 접기' and by_name['주보 시안.pdf']['roomTitle'] == '업무: 주보 접기', by_name['주보 시안.pdf'])
    check('backup.manifest: 업무 댓글 첨부도 포함', by_name['현수막.png']['taskId'] == tsk2['taskId'], by_name.get('현수막.png'))
    check('backup.manifest: driveFileId·mimeType·size·totalSize 일치', all(f['driveFileId'] and f['mimeType'] and f['size'] > 0 for f in files_m) and man['totalSize'] == sum(f['size'] for f in files_m), man['totalSize'])
    check('backup.manifest: 파일 내용·토큰은 응답에 없음', all('data' not in f and 'token' not in f for f in files_m))

    # ---------------------------------------------------------------
    # ⑥ 캐시 성능: 설정·active 공지·목록 CacheService 캐시 히트
    # ---------------------------------------------------------------
    # active 공지 캐시 키(WT_NTA_) 확인 (교역자방에 새 공지 하나 고정)
    env.ok('notice.create', admin_token, roomId=gr_id, title='교역자방 고정', body='캐시 확인', notifyPush=False)
    before_puts = int(env.ctx.eval('__env.cachePuts'))
    a1 = env.ok('rooms.list', tp1)
    after_first = int(env.ctx.eval('__env.cachePuts'))
    a2 = env.ok('rooms.list', tp1)
    after_second = int(env.ctx.eval('__env.cachePuts'))
    check('active 공지 CacheService 키(WT_NTA_) 존재', env.ctx.eval('Object.keys(__env.cache).filter(function(k){return k.indexOf("WT_NTA_")===0}).length > 0') is True)
    check('rooms.list 두 번째 호출: 캐시 히트로 CacheService put 0건', after_second == after_first, (before_puts, after_first, after_second))
    # 설정 변경 즉시 무효화 → sync 에 새 값
    env.ok('settings.update', admin_token, nasPortalUrl='https://nas2.example.test/')
    check('설정 변경 후 CacheService 무효화 → sync 새 NAS 주소', env.ok('sync', to1)['settings']['nasPortalUrl'] == 'https://nas2.example.test/')

    # ---------------------------------------------------------------
    # 결과
    # ---------------------------------------------------------------
    passed = sum(1 for c in CHECKS if c['ok'])
    failed = len(CHECKS) - passed
    report = {'passed': passed, 'failed': failed, 'total': len(CHECKS), 'checks': CHECKS}
    (ROOT / 'tests' / 'v170_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'\n=== v1.7.1 백엔드 검증: {passed}/{len(CHECKS)} 통과, 실패 {failed} ===')
    return 0 if failed == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
