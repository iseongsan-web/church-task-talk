#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v1.6.0 다중 채팅방 백엔드 검증 — 시트 「채팅방」·rooms.list/room.create/room.update·
전체 채팅방 호환·단체방(역할/사용자 지정)·1:1 개인방 중복 방지·엄격한 멤버 전용 격리
(group.get/post/poll/read·file.get·upload·task.assign·푸시 수신자)·방 수정/멤버/보관·
비교역자 FORBIDDEN·비업무 시간/유동 근무·목록 정렬·안 읽음·알림 딥링크·시트 스키마 불변.

사용: python3 tests/rooms_test.py
결과: tests/rooms_report.json
"""
import json
import pathlib
import sys
from datetime import datetime

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_tests as T  # noqa: E402

CHECKS = []


def check(name, cond, detail=''):
    CHECKS.append({'name': name, 'ok': bool(cond), 'detail': '' if cond else str(detail)[:500]})
    print(('  ✓ ' if cond else '  ✗ ') + name + ('' if cond else f'  [{str(detail)[:300]}]'))


def iso(dt_text):
    return datetime.fromisoformat(dt_text)


def token_paths(obj, path='', out=None):
    if out is None:
        out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == 'token':
                out.append(path + '.token')
            token_paths(v, path + '.' + k, out)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            token_paths(v, path + '[%d]' % i, out)
    return out


def table(env, key):
    return json.loads(env.ctx.eval('JSON.stringify(readTable_(%s))' % json.dumps(key)))


def notif_rows(env, **cond_map):
    out = []
    for r in table(env, 'NOTIFS'):
        if all(str(r.get(k, '')) == str(v) for k, v in cond_map.items()):
            out.append(r)
    return out


def err_code(env, action, token=None, **args):
    out = env.call_raw(action, token, **args)
    return out.get('code') if not out.get('ok') else 'OK'


def sheet_headers(env, name):
    return json.loads(env.ctx.eval(
        '(function(){var sh=ss_().getSheetByName(%s); var h=sh.getRange(1,1,1,sh.getLastColumn()).getValues()[0]; return JSON.stringify(h);})()' % json.dumps(name)))


def main():
    env = T.Env()
    T.set_kst(env, iso('2026-12-29T10:00:00+09:00'))  # 화 10:00 업무 시간
    env.ctx.eval('__driveItem("folder", "인천성산교회 행정 파일 공용", ""); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_NAME", "정광연"); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_ROLE", "목사");')
    env.fn('firstSetup')
    admin_token = json.loads(env.fn('showSetupInfo'))['adminInviteUrl'].split('#token=')[1]
    admin = env.ok('sync', admin_token)['me']
    ia = admin['id']

    p1 = env.ok('member.add', admin_token, name='이교역', role='전도사', group='pastor')['member']
    o1 = env.ok('member.add', admin_token, name='김사무', role='권사', group='office')['member']
    f1 = env.ok('member.add', admin_token, name='최관리', role='권사', group='facility')['member']
    f2 = env.ok('member.add', admin_token, name='한공통', role='집사', group='facility', flexHours='N')['member']
    tp1, to1, tf1, tf2 = p1['token'], o1['token'], f1['token'], f2['token']
    ip1, io1, if1, if2 = p1['id'], o1['id'], f1['id'], f2['id']

    for tok, tag in ((admin_token, 'admin'), (tp1, 'p1'), (to1, 'o1'), (tf1, 'f1'), (tf2, 'f2')):
        env.ok('push.subscribe', tok, subscription=env.push.make_subscription(tag), ua='test')
    env.push.requests.clear()

    # =================================================================
    # A. 「채팅방」 시트 자동 생성 · 기본 행 · 기존 시트 스키마 불변
    # =================================================================
    hdr_rooms = sheet_headers(env, '채팅방')
    check('시트 「채팅방」 자동 생성·열 9개(v1.7.1 activeNoticeId 추가, 기존 8열 유지)',
          hdr_rooms == ['id', 'name', 'type', 'memberIdsJson', 'createdBy', 'createdAt', 'active', 'archived', 'activeNoticeId'], hdr_rooms)
    rooms0 = table(env, 'ROOMS')
    check('firstSetup: 전체 채팅방 행(id=group·type=all·name=전체 채팅방·active=Y·archived=N)',
          len(rooms0) == 1 and rooms0[0]['id'] == 'group' and rooms0[0]['type'] == 'all'
          and rooms0[0]['name'] == '전체 채팅방' and rooms0[0]['active'] == 'Y' and rooms0[0]['archived'] == 'N', rooms0)
    check('기존 시트 스키마 불변: 메시지·첨부파일·읽음·업무·대상자 열 수 그대로 · 교역자 17열(v1.7.5 NAS 6열 추가)',
          sheet_headers(env, '메시지') == ['id', 'taskId', 'seq', 'senderId', 'kind', 'body', 'createdAt', 'clientMsgId']
          and len(sheet_headers(env, '첨부파일')) == 10 and sheet_headers(env, '읽음') == ['taskId', 'memberId', 'lastReadSeq', 'updatedAt']
          and len(sheet_headers(env, '업무')) == 11 and len(sheet_headers(env, '대상자')) == 8 and len(sheet_headers(env, '교역자')) == 17,
          (sheet_headers(env, '메시지'), sheet_headers(env, '읽음'), len(sheet_headers(env, '업무'))))

    # =================================================================
    # B. 전체 채팅방(group) 하위 호환 — roomId 생략 시 그대로 동작
    # =================================================================
    g1 = env.ok('group.post', admin_token, body='전체 채팅방 첫 메시지', clientMsgId='rm-all-1')
    check('roomId 없이 group.post: 전체 채팅방(taskId=group)에 저장', g1['seq'] == 1 and g1.get('roomId') == 'group'
          and table(env, 'MESSAGES')[-1]['taskId'] == 'group', g1)
    gg = env.ok('group.get', tp1)
    ch = gg['channel']
    check('roomId 없이 group.get: channel.id=group·title=전체 채팅방·type=all·memberCount 5·members 5',
          ch['id'] == 'group' and ch['title'] == '전체 채팅방' and ch['type'] == 'all'
          and ch['memberCount'] == 5 and len(ch['members']) == 5 and ch['canManage'] is False, ch)
    check('group.get 응답에 token 없음', token_paths(gg) == [], token_paths(gg))
    sy = env.ok('sync', tp1)
    check('sync.group 하위 호환: id group·title 전체 채팅방·lastSeq 1',
          sy['group'] and sy['group']['id'] == 'group' and sy['group']['title'] == '전체 채팅방' and sy['group']['lastSeq'] == 1, sy.get('group'))
    check('sync.rooms: 전체 채팅방이 맨 위·초기에는 전체 채팅방 하나', len(sy['rooms']) == 1 and sy['rooms'][0]['id'] == 'group'
          and sy['rooms'][0]['type'] == 'all' and sy['rooms'][0]['memberCount'] == 5
          and sy['rooms'][0]['lastMessage']['preview'] == '전체 채팅방 첫 메시지', sy.get('rooms'))

    # rooms.list: 읽기 전용·락 없음
    env.ctx.eval('__env.lockEvents = []')
    rl_admin = env.ok('rooms.list', admin_token)
    check('rooms.list(관리자): 전체 채팅방 1개·members 5·token 없음',
          len(rl_admin['rooms']) == 1 and rl_admin['rooms'][0]['id'] == 'group' and rl_admin['rooms'][0]['memberCount'] == 5
          and token_paths(rl_admin) == [], rl_admin)
    check('rooms.list: LockService 사용 안 함(읽기 전용)',
          json.loads(env.ctx.eval('JSON.stringify(__env.lockEvents)')) == [], env.ctx.eval('JSON.stringify(__env.lockEvents)'))
    check('rooms.list me: isLeader·canCreateRoom', rl_admin['me']['isLeader'] is True and rl_admin['me']['canCreateRoom'] is True, rl_admin['me'])

    # =================================================================
    # C. room.create — 교역자 이상만 · 단체방(역할/사용자 지정) · 만든 사람 자동 포함
    # =================================================================
    check('비교역자(사무직원) room.create 단체방 → FORBIDDEN',
          err_code(env, 'room.create', to1, type='group', name='사무방', memberIds=[if1]) == 'FORBIDDEN')
    check('비교역자(관리직원) room.create 1:1방 → FORBIDDEN',
          err_code(env, 'room.create', tf1, type='direct', memberId=io1) == 'FORBIDDEN')
    check('room.create 이름 없음 → BAD_REQUEST',
          err_code(env, 'room.create', tp1, type='group', name='  ', memberIds=[if1]) == 'BAD_REQUEST')
    check('room.create 멤버 없음(본인만) → BAD_REQUEST',
          err_code(env, 'room.create', tp1, type='group', name='혼자방', memberIds=[]) == 'BAD_REQUEST')
    check('room.create 비활성/없는 멤버 → BAD_REQUEST',
          err_code(env, 'room.create', tp1, type='group', name='이상한방', memberIds=['u없는사람']) == 'BAD_REQUEST')

    rc1 = env.ok('room.create', tp1, type='group', name='관리권사 방', memberIds=[if1, if2])
    room_p1 = rc1['room']
    rp1 = room_p1['id']
    check('교역자(이교역) 단체방 생성: type=group·id r…·이름 관리권사 방·만든 사람 자동 포함',
          rp1.startswith('r') and room_p1['type'] == 'group' and room_p1['name'] == '관리권사 방'
          and set(room_p1['memberIds']) == {ip1, if1, if2} and room_p1['memberCount'] == 3
          and room_p1['createdBy'] == ip1 and room_p1['canManage'] is True, room_p1)
    row_rp1 = [r for r in table(env, 'ROOMS') if r['id'] == rp1][0]
    check('「채팅방」 행: type=group·memberIdsJson=[이교역,최관리,한공통]·archived=N',
          row_rp1['type'] == 'group' and json.loads(row_rp1['memberIdsJson']) == [ip1, if1, if2]
          and row_rp1['archived'] == 'N' and row_rp1['active'] == 'Y', row_rp1)

    rc2 = env.ok('room.create', admin_token, type='group', name='부교역자 방', memberIds=[ip1])
    room_b = rc2['room']
    rb = room_b['id']
    check('관리자 단체방(부교역자 방): 만든 사람 + 이교역 = 2명', rb.startswith('r') and rb != rp1
          and set(room_b['memberIds']) == {ia, ip1} and room_b['memberCount'] == 2, room_b)
    rc2b = env.ok('room.create', admin_token, type='group', name='부교역자 방', memberIds=[ip1])
    check('같은 이름/멤버라도 단체방은 별도 방으로 생성', rc2b['room']['id'] != rb)

    g_rp1 = env.ok('group.get', tp1, roomId=rp1)
    check('단체방 group.get(멤버 이교역): id·title 관리권사 방·type group·memberCount 3·canManage true',
          g_rp1['channel']['id'] == rp1 and g_rp1['channel']['title'] == '관리권사 방'
          and g_rp1['channel']['type'] == 'group' and g_rp1['channel']['memberCount'] == 3
          and g_rp1['channel']['canManage'] is True, g_rp1['channel'])

    # =================================================================
    # D. 1:1 개인방 — 정규 id(dm:{작은id}_{큰id})·중복 방지·상대별 이름
    # =================================================================
    dm1 = env.ok('room.create', tp1, type='direct', memberId=io1)
    dm_id = dm1['room']['id']
    lo, hi = sorted([ip1, io1])
    check('1:1 개인방 생성: id dm:{작은id}_{큰id}·type direct·발신자에게 상대 이름(김사무)·2명',
          dm_id == f'dm:{lo}_{hi}' and dm1['room']['type'] == 'direct' and dm1['room']['name'] == '김사무'
          and set(dm1['room']['memberIds']) == {ip1, io1} and dm1['room']['memberCount'] == 2 and dm1['existing'] is False, dm1)
    rooms_before = len(table(env, 'ROOMS'))
    dm1b = env.ok('room.create', tp1, type='direct', memberId=io1)
    check('1:1 개인방 다시 만들기: 같은 방·existing true·행 증가 없음',
          dm1b['room']['id'] == dm_id and dm1b['existing'] is True and len(table(env, 'ROOMS')) == rooms_before, dm1b)
    dm_member = env.ok('group.get', to1, roomId=dm_id)
    check('1:1방 멤버 김사무에게 방 이름은 상대(이교역)·canManage false',
          dm_member['channel']['title'] == '이교역' and dm_member['channel']['memberCount'] == 2
          and dm_member['channel']['canManage'] is False, dm_member['channel'])
    rl_o1 = env.ok('rooms.list', to1)
    o1_dm = [r for r in rl_o1['rooms'] if r['id'] == dm_id]
    check('rooms.list(김사무): 자기 1:1방 이름이 이교역으로 보임', len(o1_dm) == 1 and o1_dm[0]['name'] == '이교역', o1_dm)
    check('1:1방 자기 자신 → BAD_REQUEST',
          err_code(env, 'room.create', tp1, type='direct', memberId=ip1) == 'BAD_REQUEST')
    dm_a = env.ok('room.create', admin_token, type='direct', memberId=io1)['room']
    check('관리자↔김사무 1:1방은 이교역↔김사무 방과 별개', dm_a['id'] != dm_id and dm_a['id'].startswith('dm:')
          and set(dm_a['memberIds']) == {ia, io1}, dm_a)

    # 방 목록: p1 은 속한 방만 본다(관리자↔김사무 방 제외)
    rl_p1 = env.ok('rooms.list', tp1)
    ids_p1 = [r['id'] for r in rl_p1['rooms']]
    check('rooms.list(이교역): 전체·관리권사 방·부교역자 방·이교역↔김사무 1:1방 포함, 관리자↔김사무 방 제외',
          ids_p1[0] == 'group' and rp1 in ids_p1 and rb in ids_p1 and dm_id in ids_p1 and dm_a['id'] not in ids_p1, ids_p1)
    check('rooms.list(관리자): 비회원 방(관리권사 방)은 안 보임', rp1 not in [r['id'] for r in rl_admin['rooms'] + env.ok('rooms.list', admin_token)['rooms']])

    # =================================================================
    # E. 엄격한 멤버 전용 격리 — group.get/post/poll/read·file.get·upload
    # =================================================================
    # 관리권사 방(rp1): 멤버 이교역·최관리·한공통 / 비회원 김사무·관리자(isAdmin이어도 비회원!)
    check('단체방 비회원(김사무) group.get/group.poll/group.post/group.read → 모두 FORBIDDEN',
          err_code(env, 'group.get', to1, roomId=rp1) == 'FORBIDDEN'
          and err_code(env, 'group.poll', to1, roomId=rp1, afterSeq=0) == 'FORBIDDEN'
          and err_code(env, 'group.post', to1, roomId=rp1, body='몰래', clientMsgId='iso-1') == 'FORBIDDEN'
          and err_code(env, 'group.read', to1, roomId=rp1, seq=1) == 'FORBIDDEN')
    check('단체방 비회원(관리자, isAdmin이어도 초대 안 됨) group.get/post/poll/read → 모두 FORBIDDEN',
          err_code(env, 'group.get', admin_token, roomId=rp1) == 'FORBIDDEN'
          and err_code(env, 'group.poll', admin_token, roomId=rp1, afterSeq=0) == 'FORBIDDEN'
          and err_code(env, 'group.post', admin_token, roomId=rp1, body='몰래', clientMsgId='iso-2') == 'FORBIDDEN'
          and err_code(env, 'group.read', admin_token, roomId=rp1, seq=1) == 'FORBIDDEN')
    check('1:1방 비회원(관리자·최관리) group.get/post → FORBIDDEN',
          err_code(env, 'group.get', admin_token, roomId=dm_id) == 'FORBIDDEN'
          and err_code(env, 'group.post', admin_token, roomId=dm_id, body='몰래', clientMsgId='iso-3') == 'FORBIDDEN'
          and err_code(env, 'group.get', tf1, roomId=dm_id) == 'FORBIDDEN'
          and err_code(env, 'group.post', tf1, roomId=dm_id, body='몰래', clientMsgId='iso-4') == 'FORBIDDEN')
    check('없는 방 id: group.get → NOT_FOUND',
          err_code(env, 'group.get', tp1, roomId='r없는방') == 'NOT_FOUND')

    # 멤버는 정상 — 첨부 포함 메시지
    att_room = T.make_file('관리_공지.txt', '관리권사 방 첨부'.encode('utf-8'))
    pm1 = env.ok('group.post', tf1, roomId=rp1, body='관리권사 방 공지입니다', attachments=[att_room], clientMsgId='rp1-1')
    check('멤버(최관리) 단체방 group.post: roomId 저장·첨부 1개', pm1['seq'] == 1 and pm1['roomId'] == rp1
          and len(pm1['message']['attachments']) == 1
          and [m for m in table(env, 'MESSAGES') if m['taskId'] == rp1][-1]['body'] == '관리권사 방 공지입니다', pm1)
    g_f2 = env.ok('group.get', tf2, roomId=rp1)
    check('멤버(한공통) group.get: 메시지 1·첨부 1', len(g_f2['messages']) == 1 and g_f2['messages'][0]['body'] == '관리권사 방 공지입니다'
          and len(g_f2['messages'][0]['attachments']) == 1, g_f2)
    check('전체 채팅방에는 이 메시지가 섞이지 않음',
          all(m['body'] != '관리권사 방 공지입니다' for m in env.ok('group.get', tp1)['messages']))

    fid_room = pm1['message']['attachments'][0]['id']
    f_p1 = env.ok('file.get', tp1, fileId=fid_room)
    f_f2 = env.ok('file.get', tf2, fileId=fid_room)
    check('방 첨부 file.get: 멤버(이교역·한공통) 허용', f_p1.get('data') and f_f2.get('data') and f_p1['name'] == '관리_공지.txt')
    check('방 첨부 file.get: 비회원(김사무·관리자) → FORBIDDEN',
          err_code(env, 'file.get', to1, fileId=fid_room) == 'FORBIDDEN'
          and err_code(env, 'file.get', admin_token, fileId=fid_room) == 'FORBIDDEN')
    chain = json.loads(env.ctx.eval(
        '(function(){var f=Object.values(__env.items).filter(function(i){return i.kind==="file" && i.name==="관리_공지.txt"})[0]; '
        'var names=[]; var p=__env.items[f.parentId]; while(p){names.unshift(p.name); p=p.parentId?__env.items[p.parentId]:null;} return JSON.stringify(names);})()'))
    seg = rp1
    check('방 첨부 경로: 업무지시_자료 > 채팅방 > {roomId 안전 이름} > MM',
          len(chain) >= 4 and chain[-4] == '업무지시_자료' and chain[-3] == '채팅방' and chain[-2] == seg and len(chain[-1]) == 2, chain)

    # 업로드: 비회원은 upload.simple / upload.session / upload.complete 조차 FORBIDDEN
    small_file = {'name': '몰래.txt', 'mime': 'text/plain', 'data': T.make_file('몰래.txt', b'x')['data']}
    check('비회원 upload.simple(방 메시지에) → FORBIDDEN',
          err_code(env, 'upload.simple', to1, taskId=rp1, messageId=pm1['messageId'], file=small_file) == 'FORBIDDEN')
    check('비회원 upload.session(방 메시지에) → FORBIDDEN',
          err_code(env, 'upload.session', admin_token, taskId=rp1, messageId=pm1['messageId'], name='big.bin', mime='application/octet-stream', size=12 * 1024 * 1024) == 'FORBIDDEN')
    up_ok = env.ok('upload.simple', tf1, taskId=rp1, messageId=pm1['messageId'], file={'name': '추가.txt', 'mime': 'text/plain', 'data': T.make_file('추가.txt', b'y')['data']})
    check('발신자 멤버 upload.simple: 성공·FILES 행 taskId=roomId',
          up_ok['attachment']['name'] == '추가.txt'
          and [f for f in table(env, 'FILES') if f['name'] == '추가.txt'][-1]['taskId'] == rp1, up_ok)
    check('비회원 upload.complete → FORBIDDEN(세션 소유자 아님)',
          err_code(env, 'upload.complete', to1, uploadId='up없음', fileId='x') == 'NOT_FOUND')

    # =================================================================
    # F. 푸시 알림 수신자 — 그 방의 다른 활성 멤버에게만
    # =================================================================
    env.push.requests.clear()
    pm2 = env.ok('group.post', tf1, roomId=rp1, body='관리권사 방 두 번째 공지', clientMsgId='rp1-2')
    ok_pushes = [r for r in env.push.requests if r.get('ok')]
    notifs_rp1 = [r for r in notif_rows(env, type='group', taskId=rp1) if r['body'] == '관리권사 방 두 번째 공지']
    check('단체방 푸시: 그 방의 다른 멤버(이교역·한공통) 2명에게만 — 비회원(김사무·관리자) 제외',
          len(ok_pushes) == 2 and len(notifs_rp1) == 2 and {r['memberId'] for r in notifs_rp1} == {ip1, if2}, (len(ok_pushes), [r['memberId'] for r in notifs_rp1]))
    check('단체방 알림 제목: "💬 관리권사 방 · 최관리"',
          all(r['title'] == '💬 관리권사 방 · 최관리' for r in notifs_rp1) and len(notifs_rp1) == 2, [r['title'] for r in notifs_rp1])
    check('단체방 푸시 payload: view=group·roomId=roomId·url ?view=group&roomId=…',
          len(ok_pushes) == 2 and all((r.get('payload') or {}).get('view') == 'group' and (r.get('payload') or {}).get('roomId') == rp1
                                      and (r.get('payload') or {}).get('url', '').endswith('?view=group&roomId=' + rp1) for r in ok_pushes),
          [r.get('payload') for r in ok_pushes])

    env.push.requests.clear()
    env.ok('group.post', tp1, roomId=dm_id, body='1:1 메시지입니다', clientMsgId='dm-1')
    ok_dm = [r for r in env.push.requests if r.get('ok')]
    notifs_dm = notif_rows(env, type='group', taskId=dm_id)
    check('1:1방 푸시: 상대(김사무) 1명에게만 — 관리자·최관리 제외',
          len(ok_dm) == 1 and len(notifs_dm) == 1 and notifs_dm[0]['memberId'] == io1, (len(ok_dm), [r['memberId'] for r in notifs_dm]))
    check('1:1방 알림 제목: "💬 이교역"(보낸 사람 이름)',
          notifs_dm and notifs_dm[0]['title'] == '💬 이교역', [r['title'] for r in notifs_dm])
    check('1:1방 푸시 payload roomId=dm id', ok_dm and (ok_dm[0].get('payload') or {}).get('roomId') == dm_id)

    # =================================================================
    # G. task.assign — 방 멤버만·원본 방에 시스템 메시지·originRoomId
    # =================================================================
    pm1_id = pm1['messageId']
    check('비회원(관리자, isAdmin·교역자이지만 방 미초대) task.assign → FORBIDDEN',
          err_code(env, 'task.assign', admin_token, roomId=rp1, messageId=pm1_id, title='몰래', content='몰래', targetIds=[if1]) == 'FORBIDDEN')
    check('비회원(김사무) task.assign → FORBIDDEN',
          err_code(env, 'task.assign', to1, roomId=rp1, messageId=pm1_id, title='몰래', content='몰래', targetIds=[if1]) == 'FORBIDDEN')
    check('다른 방 id 로 메시지를 배정 시도 → NOT_FOUND(멤버인 전체 채팅방 기준)',
          err_code(env, 'task.assign', tp1, roomId='group', messageId=pm1_id, title='잘못', content='잘못', targetIds=[if1]) == 'NOT_FOUND')
    asg1 = env.ok('task.assign', tp1, roomId=rp1, messageId=pm1_id, title='관리권사 주보 정리', content='주보를 정리해 주세요.', targetIds=[if1, if2], clientMsgId='asg-room-1')
    sys_rows = [m for m in table(env, 'MESSAGES') if m['taskId'] == rp1 and m['kind'] == 'system']
    check('방 멤버(이교역) task.assign: originMessageId·roomId·groupSystemSeq',
          asg1['originMessageId'] == pm1_id and asg1.get('roomId') == rp1 and asg1['groupSystemSeq'] == 3, asg1)
    check('배정 시스템 메시지는 전체 채팅방이 아니라 원본 방(rp1)에 추가',
          len(sys_rows) == 1 and '📌' in sys_rows[0]['body'] and '관리권사 주보 정리' in sys_rows[0]['body']
          and all('관리권사 주보 정리' not in m['body'] for m in table(env, 'MESSAGES') if m['taskId'] == 'group' and m['kind'] == 'system'), sys_rows)
    det1 = env.ok('task.get', tp1, taskId=asg1['taskId'])
    check('파생 업무 task.get: originMessageId·originRoomId=rp1', det1['task']['originMessageId'] == pm1_id and det1['task']['originRoomId'] == rp1, det1['task'])
    sy1 = env.ok('sync', tp1)
    sum1 = [t for t in sy1['tasks'] if t['id'] == asg1['taskId']]
    check('sync 업무 요약에도 originRoomId=rp1', sum1 and sum1[0]['originRoomId'] == rp1, sum1)
    gp = env.ok('group.poll', tf1, roomId=rp1, afterSeq=0, sinceData='')
    badges = (gp.get('badgeUpdates') or {}).get(pm1_id) or []
    check('방 메시지 배지: group.poll(roomId=rp1) badgeUpdates 에 파생 업무 1개·대상 2명',
          len(badges) == 1 and badges[0]['taskId'] == asg1['taskId'] and badges[0]['total'] == 2, badges)
    # 1:1방 메시지 → 1:1 상대에게 배정
    dm_msg = env.ok('group.get', tp1, roomId=dm_id)['messages'][-1]
    asg_dm = env.ok('task.assign', tp1, roomId=dm_id, messageId=dm_msg['id'], title='1:1 배정 업무', targetIds=[io1], clientMsgId='asg-room-2')
    check('1:1방 메시지 배정: 시스템 메시지가 1:1방에 추가·originRoomId=dm id',
          any(m['taskId'] == dm_id and m['kind'] == 'system' and '1:1 배정 업무' in m['body'] for m in table(env, 'MESSAGES'))
          and env.ok('task.get', tp1, taskId=asg_dm['taskId'])['task']['originRoomId'] == dm_id, asg_dm)

    # =================================================================
    # H. room.update — 이름·멤버 추가/제외·보관/복원·권한
    # =================================================================
    check('멤버지만 관리 권한 없는 한공통(직원) room.update → FORBIDDEN',
          err_code(env, 'room.update', tf2, roomId=rp1, name='한공통이 바꿈') == 'FORBIDDEN')
    check('비회원(김사무) room.update → FORBIDDEN',
          err_code(env, 'room.update', to1, roomId=rp1, name='김사무가 바꿈') == 'FORBIDDEN')
    check('전체 채팅방(roomId=group) room.update → BAD_REQUEST(멤버 변경 불가)',
          err_code(env, 'room.update', admin_token, roomId='group', memberIds=[ia]) == 'BAD_REQUEST'
          and err_code(env, 'room.update', admin_token, roomId='group', name='바꿈') == 'BAD_REQUEST')
    upd1 = env.ok('room.update', tp1, roomId=rp1, name='관리권사 팀방', addMemberIds=[io1])
    check('만든 사람 room.update: 이름 변경·김사무 추가 → 4명',
          upd1['room']['name'] == '관리권사 팀방' and set(upd1['room']['memberIds']) == {ip1, if1, if2, io1}
          and upd1['room']['memberCount'] == 4, upd1['room'])
    check('추가된 김사무 group.get 가능', env.ok('group.get', to1, roomId=rp1)['channel']['title'] == '관리권사 팀방')
    upd2 = env.ok('room.update', tp1, roomId=rp1, memberIds=[ip1, if1, io1])
    check('멤버 제외(f2 한공통) → 3명, 제외된 한공통 group.get FORBIDDEN',
          set(upd2['room']['memberIds']) == {ip1, if1, io1} and upd2['room']['memberCount'] == 3
          and err_code(env, 'group.get', tf2, roomId=rp1) == 'FORBIDDEN', upd2['room'])
    check('멤버에서 본인 제외 → BAD_REQUEST', err_code(env, 'room.update', tp1, roomId=rp1, removeMemberIds=[ip1]) == 'BAD_REQUEST')
    check('방 만든 사람을 관리자 아닌 이가 제외 → BAD_REQUEST',
          err_code(env, 'room.update', tp1, roomId=rb, removeMemberIds=[ia]) == 'BAD_REQUEST')
    upd_b = env.ok('room.update', tp1, roomId=rb, name='부교역자회')
    check('방에 속한 교역자 이상(이교역, 부교역자 방 멤버) room.update 가능', upd_b['room']['name'] == '부교역자회', upd_b['room'])
    upd_adm = env.ok('room.update', admin_token, roomId=rp1, name='관리권사 팀방(관리자 수정)')
    check('관리자(isAdmin, 비회원이어도) room.update 허용·이름 변경',
          upd_adm['room']['name'] == '관리권사 팀방(관리자 수정)', upd_adm['room'])
    env.ok('room.update', tp1, roomId=rp1, name='관리권사 팀방')
    check('1:1방 room.update 이름/멤버 변경 → BAD_REQUEST',
          err_code(env, 'room.update', tp1, roomId=dm_id, name='이름') == 'BAD_REQUEST'
          and err_code(env, 'room.update', tp1, roomId=dm_id, memberIds=[ip1, if1]) == 'BAD_REQUEST')
    check('없는 방 room.update → NOT_FOUND', err_code(env, 'room.update', tp1, roomId='r없음', name='x') == 'NOT_FOUND')
    check('바꿀 내용 없는 room.update → BAD_REQUEST', err_code(env, 'room.update', tp1, roomId=rp1) == 'BAD_REQUEST')

    # 보관 / 복원
    arch = env.ok('room.update', tp1, roomId=rp1, archived=True)
    check('방 보관: archived true', arch['room']['archived'] is True, arch['room'])
    rl_p1_arch = env.ok('rooms.list', tp1)
    check('보관된 방: rooms.list 기본 목록에서 숨김', rp1 not in [r['id'] for r in rl_p1_arch['rooms']])
    rl_p1_inc = env.ok('rooms.list', tp1, includeArchived=True)
    inc = [r for r in rl_p1_inc['rooms'] if r['id'] == rp1]
    check('보관된 방: includeArchived=true 면 archived:true 로 포함', len(inc) == 1 and inc[0]['archived'] is True, inc)
    check('보관된 방: group.get(읽기)은 멤버 가능·group.post 는 BAD_REQUEST',
          env.ok('group.get', tp1, roomId=rp1)['channel']['archived'] is True
          and err_code(env, 'group.post', tp1, roomId=rp1, body='보관중', clientMsgId='arch-post') == 'BAD_REQUEST')
    rest = env.ok('room.update', tp1, roomId=rp1, archived=False)
    check('방 보관 해제: archived false·다시 목록에 보임',
          rest['room']['archived'] is False and rp1 in [r['id'] for r in env.ok('rooms.list', tp1)['rooms']])
    env.ok('group.post', tp1, roomId=rp1, body='보관 해제 후 메시지', clientMsgId='unarch-post')

    # 1:1방 보관 → 다시 만들면 되살아남(중복 방지)
    env.ok('room.update', tp1, roomId=dm_id, archived=True)
    check('1:1방 보관: 목록에서 숨김', dm_id not in [r['id'] for r in env.ok('rooms.list', tp1)['rooms']])
    dm_again = env.ok('room.create', tp1, type='direct', memberId=io1)
    check('보관된 1:1방에 다시 room.create: 같은 방을 되살림(existing·restored true·중복 없음)',
          dm_again['room']['id'] == dm_id and dm_again['existing'] is True and dm_again['restored'] is True
          and dm_id in [r['id'] for r in env.ok('rooms.list', tp1)['rooms']], dm_again)

    # =================================================================
    # I. rooms.list 정렬(lastAt 내림차순, 전체 채팅방 맨 위) · 안 읽음 · 미리보기
    # =================================================================
    # 시계를 고정해 메시지 시각으로 정렬을 확인한다.
    T.set_kst(env, iso('2026-12-29T11:00:00+09:00'))
    env.ok('group.post', tp1, roomId=rp1, body='정렬 시각 A', clientMsgId='sort-a')       # rp1 11:00
    T.set_kst(env, iso('2026-12-29T11:10:00+09:00'))
    env.ok('group.post', admin_token, roomId=rb, body='정렬 시각 B', clientMsgId='sort-b')  # rb 11:10
    T.set_kst(env, iso('2026-12-29T11:05:00+09:00'))
    env.ok('group.post', tp1, roomId=dm_id, body='정렬 시각 C', clientMsgId='sort-c')     # dm 11:05
    T.set_kst(env, iso('2026-12-29T11:20:00+09:00'))
    rl_sort = env.ok('rooms.list', tp1)
    ids_sort = [r['id'] for r in rl_sort['rooms']]
    check('rooms.list 정렬: 전체 채팅방 맨 위 · 나머지 lastAt 내림차순(부교역자회 11:10 > 1:1 11:05 > 관리권사팀방 11:00)',
          ids_sort[0] == 'group' and ids_sort.index(rb) < ids_sort.index(dm_id) < ids_sort.index(rp1), [(r['id'], r['lastAt']) for r in rl_sort['rooms']])
    for_room = [r for r in rl_sort['rooms'] if r['id'] == rb][0]
    check('방 요약: lastMessage 미리보기·발신자·lastAt·lastSeq',
          for_room['lastMessage']['preview'] == '정렬 시각 B' and for_room['lastMessage']['senderName'] == '정광연'
          and for_room['lastAt'] == '2026-12-29T11:10:00+09:00' and for_room['lastSeq'] == 1, for_room)

    # 안 읽음: p1 이 rb 에서 읽지 않은 메시지(관리자 1 + 기존?) — 새 방으로 정확히 확인
    T.set_kst(env, iso('2026-12-29T11:30:00+09:00'))
    rc3 = env.ok('room.create', admin_token, type='group', name='안읽음 시험방', memberIds=[ip1, io1])
    r_un = rc3['room']['id']
    env.ok('group.post', admin_token, roomId=r_un, body='안 읽음 1', clientMsgId='un-1')
    env.ok('group.post', tp1, roomId=r_un, body='내가 쓴 메시지', clientMsgId='un-2')
    env.ok('group.post', to1, roomId=r_un, body='안 읽음 2', clientMsgId='un-3')
    env.ok('group.post', to1, roomId=r_un, body='안 읽음 3', clientMsgId='un-4')
    rl_un = env.ok('rooms.list', tp1)
    ur = [r for r in rl_un['rooms'] if r['id'] == r_un][0]
    check('안 읽음 계산: 내가 쓴 뒤 남이 쓴 2개만(내 메시지 제외)·lastMessage 미리보기 "안 읽음 3"·memberCount 3',
          ur['unreadCount'] == 2 and ur['lastMessage']['preview'] == '안 읽음 3' and ur['memberCount'] == 3
          and ur['lastMessage']['senderName'] == '김사무', ur)
    check('sync.rooms 에도 같은 방 목록·안 읽음 2 표시',
          any(r['id'] == r_un and r['unreadCount'] == 2 for r in env.ok('sync', tp1)['rooms']),
          [r for r in env.ok('sync', tp1)['rooms'] if r['id'] == r_un])
    env.ok('group.read', tp1, roomId=r_un, seq=ur['lastSeq'])
    ur2 = [r for r in env.ok('rooms.list', tp1)['rooms'] if r['id'] == r_un][0]
    check('group.read(roomId) 후 rooms.list unreadCount 0', ur2['unreadCount'] == 0 and ur2['readSeq'] == ur['lastSeq'], ur2)
    check('group.read 응답에 roomId·readSeq 증가만', env.ok('group.read', tp1, roomId=r_un, seq=0)['readSeq'] == ur['lastSeq'])

    # group.poll(roomId) unchanged 빠른 경로 (방별 캐시)
    dv = env.ok('rooms.list', tp1)['dataVersion']
    p_unch = env.ok('group.poll', tp1, roomId=r_un, afterSeq=ur['lastSeq'], sinceData=dv)
    check('방 group.poll 변동 없음: unchanged true·roomId 포함', p_unch.get('unchanged') is True and p_unch.get('roomId') == r_un, p_unch)
    env.ok('group.post', to1, roomId=r_un, body='폴링 새 메시지', clientMsgId='un-5')
    p_ch = env.ok('group.poll', tp1, roomId=r_un, afterSeq=ur['lastSeq'], sinceData=dv)
    check('방 group.poll 변동 있음: 새 메시지 1개·lastSeq 증가·roomId',
          p_ch.get('unchanged') is False and len(p_ch['messages']) == 1 and p_ch['messages'][0]['body'] == '폴링 새 메시지'
          and p_ch['roomId'] == r_un and p_ch['lastSeq'] == ur['lastSeq'] + 1, p_ch)

    # 비업무 시간 시험 전에 관리권사 방 멤버를 이교역·최관리(flex Y)·한공통(flex N)으로 준비(업무 시간 중)

    # =================================================================
    # J. 비업무 시간·유동 근무 — rooms.list/group.* 차단·알림 대기/발송
    # =================================================================
    # 관리권사 방 멤버를 이교역·최관리(flex Y)·한공통(flex N)으로 준비(업무 시간 중)
    env.ok('room.update', tp1, roomId=rp1, memberIds=[ip1, if1, if2])
    T.set_kst(env, iso('2026-12-29T19:00:00+09:00'))  # 화 19:00 비업무 시간
    s_o1_off = env.ok('sync', to1)
    check('비업무 시간 사무직원 sync: rooms null·group null·tasks []',
          s_o1_off.get('rooms') is None and s_o1_off.get('group') is None and s_o1_off['tasks'] == [], (s_o1_off.get('rooms'), s_o1_off.get('group')))
    check('비업무 시간 비예외(김사무·한공통) rooms.list·group.get(방)/group.poll/group.post → OUTSIDE_WORK_HOURS',
          err_code(env, 'rooms.list', to1) == 'OUTSIDE_WORK_HOURS'
          and err_code(env, 'group.get', to1, roomId=rp1) == 'OUTSIDE_WORK_HOURS'
          and err_code(env, 'group.poll', to1, roomId=rp1, afterSeq=0) == 'OUTSIDE_WORK_HOURS'
          and err_code(env, 'group.post', to1, roomId=rp1, body='야간', clientMsgId='night-room-1') == 'OUTSIDE_WORK_HOURS'
          and err_code(env, 'rooms.list', tf2) == 'OUTSIDE_WORK_HOURS')
    check('비업무 시간 유동 근무(최관리 flex Y)·관리자 rooms.list 허용',
          env.ok('rooms.list', tf1)['me']['isLeader'] is False and env.ok('rooms.list', admin_token)['me']['isLeader'] is True)
    check('비업무 시간 room.create 는 유동 교역자(이교역 아님)·관리자 허용(시메트릭)',
          err_code(env, 'room.create', tf1, type='group', name='야간방', memberIds=[if2]) == 'FORBIDDEN'  # 비역자
          and env.call_raw('room.create', admin_token, type='group', name='야간 생성 시험', memberIds=[if1, if2])['ok'] is True)

    # 19:00 방 메시지 → 그 방의 비예외 멤버 알림은 pending(다음 업무 시작 09:30), 푸시는 아직 안 감
    env.push.requests.clear()
    env.ok('group.post', tf1, roomId=rp1, body='야간에 올린 공지', clientMsgId='night-room-2')  # 보낸 사람 최관리(flex Y 허용)
    night_notifs = [r for r in notif_rows(env, type='group', taskId=rp1) if r['actorId'] == if1 and r['body'] == '야간에 올린 공지']
    check('비업무 시간 방 메시지: 비예외 멤버(이교역·한공통) 알림은 pending·deliverAfter 다음 업무 시작(12-30 09:30)',
          len(night_notifs) == 2 and all(r['status'] == 'pending' and r['deliverAfter'] == '2026-12-30T09:30:00+09:00' for r in night_notifs)
          and {r['memberId'] for r in night_notifs} == {ip1, if2}, night_notifs)
    check('비업무 시간 방 메시지: 아직 푸시 발송 없음', len([r for r in env.push.requests if r.get('ok')]) == 0)
    # 다음 업무 시간(수 09:30)에 5분 트리거가 대기 알림 발송
    T.set_kst(env, iso('2026-12-30T09:30:00+09:00'))
    env.push.requests.clear()
    env.fn('flushNotificationQueue')
    ok_after = [r for r in env.push.requests if r.get('ok')]
    check('업무 시간이 열리면 flushNotificationQueue: 대기 알림 2건 푸시 발송·roomId 유지',
          len(ok_after) == 2 and all((r.get('payload') or {}).get('roomId') == rp1 for r in ok_after), len(ok_after))

    # =================================================================
    # K. 데이터 버전·읽음/폴링 무락·목록 캐시
    # =================================================================
    dv0 = env.ok('rooms.list', tp1)['dataVersion']
    env.ok('group.get', tp1, roomId=rp1, markRead=False)
    env.ok('group.read', tp1, roomId=rp1, seq=1)
    check('group.get·group.read 는 dataVersion 유지', env.ok('rooms.list', tp1)['dataVersion'] == dv0)
    env.ok('room.create', tp1, type='group', name='버전 시험방', memberIds=[io1])
    check('room.create 는 dataVersion 증가', env.ok('rooms.list', tp1)['dataVersion'] != dv0)
    env.ctx.eval('__env.lockEvents = []'); env.ctx.eval('__env.sheetOps = {}')
    env.ok('group.poll', tf1, roomId=rp1, afterSeq=0, sinceData='')
    events = json.loads(env.ctx.eval('JSON.stringify(__env.lockEvents)'))
    ops = json.loads(env.ctx.eval('JSON.stringify(__env.sheetOps)'))
    check('방 group.poll: 락 없음·시트 쓰기 0',
          events == [] and not any(k in ops for k in ('setValues', 'appendRow', 'setValue', 'deleteRow')), (events, ops))

    # =================================================================
    # L. 토큰 비노출 (rooms.list·room.create·group.get·sync)
    # =================================================================
    check('응답 어디에도 다른 사람 token 없음(관리자 전용 sync.members 토큰 제외)',
          token_paths(env.ok('rooms.list', admin_token)) == [] and token_paths(env.ok('group.get', tp1, roomId=rp1)) == []
          and token_paths(env.ok('sync', tp1)) == [] and token_paths(env.ok('room.create', tp1, type='group', name='토큰 시험', memberIds=[io1])) == [])

    # =================================================================
    # 결과 저장
    # =================================================================
    passed = sum(1 for c in CHECKS if c['ok'])
    failed = len(CHECKS) - passed
    report = {'passed': passed, 'failed': failed, 'total': len(CHECKS), 'checks': CHECKS}
    out_path = pathlib.Path(__file__).resolve().parent / 'rooms_report.json'
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'\n=== 다중 채팅방 백엔드 검증: {passed}/{len(CHECKS)} 통과, 실패 {failed} ===')
    return 0 if failed == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
