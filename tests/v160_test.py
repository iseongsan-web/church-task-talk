#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v1.6.0 백엔드 검증 — 단체창·업무로 배정·교역자 이상 권한·유동 근무·읽기/쓰기 락 분리·스냅샷 캐시·백그라운드 업로드 복구.

① 17:30 퇴근 경계·다음 업무 시작
② 관리직원 유동 근무(flexHours·facilityFlexHours)·알림 큐·flush·me.update
③ 권한 매트릭스(교역자 이상 작성·배정, 사무/관리 대화·댓글·본인 상태)
④ 단체창 group.get/post/read/poll·안 읽음·sync.group·차단 group:null·토큰 비노출·첨부
⑤ task.assign·originMessageId·배지 집계·사람별 상태 독립·보관/삭제 제외·canOpen
⑥ clientMsgId 멱등(group.post/task.comment/task.create/task.assign)
⑦ 읽기 전용 폴링(락 없음·task.poll 쓰기 0·group.poll unchanged 시트 미읽음)·락 해제 후 푸시
⑧ CacheService 90KB 청크 스냅샷 캐시(cachePutBig_/GetBig_·누락 폴백·버전 무효화)
⑨ upload.list/resume/discard·sessionUri 비노출·7일 stale 만료·정원 계산·단체창 첨부
⑩ 설정·멤버 flex RPC·groupNotify·빈 열 하위 호환

사용: python3 tests/v160_test.py
결과: tests/v160_report.json
"""
import json
import pathlib
import sys
from datetime import datetime

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_tests as T  # noqa: E402

ROOT = HERE.parent
CHECKS = []
KST = T.KST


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


def notif_rows(env, **cond_map):
    rows = json.loads(env.ctx.eval('JSON.stringify(readTable_("NOTIFS"))'))
    out = []
    for r in rows:
        ok = True
        for k, v in cond_map.items():
            if str(r.get(k, '')) != str(v):
                ok = False
                break
        if ok:
            out.append(r)
    return out


def table(env, key):
    return json.loads(env.ctx.eval('JSON.stringify(readTable_(%s))' % json.dumps(key)))


def main():
    env = T.Env()

    # ---------------------------------------------------------------
    # ① 17:30 퇴근 경계 · 주일 · 월요일 · 다음 업무 시작
    # ---------------------------------------------------------------
    def wh_state(when):
        env.ctx.eval('__setNowIso(%s)' % json.dumps(when))
        return json.loads(env.ctx.eval(
            'JSON.stringify((function(){var n=nextWorkHourStart_(new Date());'
            'return {within:isWithinWorkHours_(new Date()), next:n?toIsoKst_(n):null};})())'))

    check('17:30 경계: 화 17:29 업무 시간 안', wh_state('2026-12-29T17:29:00+09:00') == {'within': True, 'next': None})
    check('17:30 경계: 화 17:30 업무 시간 밖 → 다음 시작 수 09:30',
          wh_state('2026-12-29T17:30:00+09:00') == {'within': False, 'next': '2026-12-30T09:30:00+09:00'})
    check('17:30 경계: 금 17:30 → 토 09:30',
          wh_state('2026-12-25T17:30:00+09:00') == {'within': False, 'next': '2026-12-26T09:30:00+09:00'})
    check('17:30 경계: 토 17:30 → 일 08:00',
          wh_state('2026-12-26T17:30:00+09:00') == {'within': False, 'next': '2026-12-27T08:00:00+09:00'})
    check('17:30 경계: 일 19:59 안 · 20:00 밖 → 화 09:30(월 건너뜀)',
          wh_state('2026-12-27T19:59:00+09:00')['within'] is True
          and wh_state('2026-12-27T20:00:00+09:00') == {'within': False, 'next': '2026-12-29T09:30:00+09:00'})
    check('업무 시간 라벨 17:30 반영', '화~토 09:30~17:30' in env.ctx.eval('workHoursLabel_()'))

    # ---------------------------------------------------------------
    # 공통 준비 (화 10:00 업무 시간)
    # ---------------------------------------------------------------
    T.set_kst(env, iso('2026-12-29T10:00:00+09:00'))
    env.ctx.eval('__driveItem("folder", "인천성산교회 행정 파일 공용", ""); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_NAME", "정광연"); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_ROLE", "목사");')
    env.fn('firstSetup')
    admin_token = json.loads(env.fn('showSetupInfo'))['adminInviteUrl'].split('#token=')[1]
    admin_id = env.ok('sync', admin_token)['me']['id']

    p1 = env.ok('member.add', admin_token, name='이교역', role='전도사', group='pastor')['member']
    o1 = env.ok('member.add', admin_token, name='김사무', role='권사', group='office')['member']
    f1 = env.ok('member.add', admin_token, name='최관리', role='권사', group='facility')['member']
    f2 = env.ok('member.add', admin_token, name='한공통', role='집사', group='facility', flexHours='N')['member']
    o_flex = env.ok('member.add', admin_token, name='유사무', role='간사', group='office', flexHours='Y')['member']
    tp1, to1, tf1, tf2, toflex = p1['token'], o1['token'], f1['token'], f2['token'], o_flex['token']
    ip1, io1, if1, if2, iflex = p1['id'], o1['id'], f1['id'], f2['id'], o_flex['id']

    sub_o1 = env.push.make_subscription('o1')
    sub_p1 = env.push.make_subscription('p1')
    sub_f1 = env.push.make_subscription('f1')
    env.ok('push.subscribe', to1, subscription=sub_o1, ua='test')
    env.ok('push.subscribe', tp1, subscription=sub_p1, ua='test')
    env.ok('push.subscribe', tf1, subscription=sub_f1, ua='test')
    env.push.requests.clear()

    # ---------------------------------------------------------------
    # ② 유동 근무(flexHours) — 역할 기본 · 개별 · 설정
    # ---------------------------------------------------------------
    check('관리직원 기본값: flexHours=true·flexHoursRaw=""(역할 기본 유동)',
          f1['flexHours'] is True and f1['flexHoursRaw'] == '', f1)
    check('관리직원 개별 N: flexHours=false·flexHoursRaw="N"', f2['flexHours'] is False and f2['flexHoursRaw'] == 'N', f2)
    check('사무직원 개별 Y: flexHours=true·flexHoursRaw="Y"', o_flex['flexHours'] is True and o_flex['flexHoursRaw'] == 'Y', o_flex)
    check('교역자 기본값: flexHours=false', p1['flexHours'] is False and o1['flexHours'] is False, (p1, o1))

    t0 = env.ok('task.create', admin_token, title='유동 근무 시험 업무', content='flex 시험', targetIds=[io1, if1])
    tid0 = t0['taskId']

    T.set_kst(env, iso('2026-12-29T19:00:00+09:00'))  # 화 19:00 (비업무 시간)
    s_o1 = env.ok('sync', to1)
    check('19:00 사무직원 sync: 차단(빈 목록·group null)', s_o1['outsideWorkHours'] is True and s_o1['tasks'] == [] and s_o1.get('group') is None and s_o1['me']['flexHours'] is False, s_o1.get('outsideWorkHours'))
    s_f2 = env.ok('sync', tf2)
    check('19:00 관리직원(flexHours=N 개별) sync: 차단', s_f2['outsideWorkHours'] is True and s_f2['tasks'] == [] and s_f2['me']['flexHours'] is False)
    s_f1 = env.ok('sync', tf1)
    check('19:00 관리직원(기본 유동) sync: 예외로 업무 열람·me.flexHours true',
          s_f1['me']['flexHours'] is True and any(t['id'] == tid0 for t in s_f1['tasks']), (s_f1['me'].get('flexHours'), len(s_f1['tasks'])))
    check('19:00 관리직원(기본 유동) task.get 허용', env.call_raw('task.get', tf1, taskId=tid0)['ok'] is True)
    check('19:00 관리직원(기본 유동) task.comment 허용',
          env.call_raw('task.comment', tf1, taskId=tid0, body='유동 근무 댓글')['ok'] is True)

    # 알림: 관리직원(유동)은 비업무 시간에도 즉시, 사무직원은 다음 업무 시작까지 pending
    env.push.requests.clear()
    t1 = env.ok('task.create', admin_token, title='야간 지시(유동 시험)', content='밤에 지시', targetIds=[io1, if1])
    rows_t1 = notif_rows(env, taskId=t1['taskId'])
    r_o1 = [r for r in rows_t1 if r['memberId'] == io1][0]
    r_f1 = [r for r in rows_t1 if r['memberId'] == if1][0]
    check('비업무 시간 알림: 사무직원은 pending·deliverAfter=수 09:30',
          r_o1['status'] == 'pending' and r_o1['deliverAfter'] == '2026-12-30T09:30:00+09:00', r_o1)
    check('비업무 시간 알림: 관리직원(유동)은 즉시 sent + 웹푸시 1건 발송',
          r_f1['status'] == 'sent' and r_f1['deliverAfter'] == r_f1['createdAt'] and len([r for r in env.push.requests if r.get('ok') and r['url'] == sub_f1['endpoint']]) == 1,
          (r_f1, [r.get('error') for r in env.push.requests]))

    fl = json.loads(env.fn('flushNotificationQueue'))
    check('19:00 flush: pending(사무직원) 발송 0건', fl == 0, fl)

    # 유동 관리직원: 방해금지로 pending 이던 알림이 비업무 시간의 me.update 로 즉시 발송
    env.push.requests.clear()
    T.set_kst(env, iso('2026-12-30T10:00:00+09:00'))
    env.ok('me.update', tf1, notify={'quietEnabled': True, 'quietStart': '10:00', 'quietEnd': '11:00', 'skipWorship': False, 'pushEnabled': True})
    tq = env.ok('task.create', admin_token, title='유동 방해금지 시험', content='x', targetIds=[if1])
    rq = notif_rows(env, taskId=tq['taskId'], memberId=if1)[0]
    check('유동 관리직원도 방해금지(10:00~11:00)엔 pending', rq['status'] == 'pending' and rq['deliverAfter'] == '2026-12-30T11:00:00+09:00', rq)
    T.set_kst(env, iso('2026-12-30T19:00:00+09:00'))
    env.push.requests.clear()
    env.ok('me.update', tf1, notify={'quietEnabled': False, 'quietStart': '22:00', 'quietEnd': '07:00', 'skipWorship': False, 'pushEnabled': True})
    rq2 = notif_rows(env, taskId=tq['taskId'], memberId=if1)[0]
    check('유동 관리직원 me.update: 방해금지 해제 → 비업무 시간에도 즉시 발송',
          rq2['status'] == 'sent' and len([r for r in env.push.requests if r.get('ok')]) == 1, (rq2['status'], [r.get('error') for r in env.push.requests]))

    # 설정 facilityFlexHours='N' → 관리직원 전체 공통 시간(개별 Y 는 예외 유지)
    env.ok('settings.update', admin_token, facilityFlexHours='N')
    s_f1n = env.ok('sync', tf1)
    check('facilityFlexHours=N: 관리직원(개별 빈 값)도 차단·group null',
          s_f1n['outsideWorkHours'] is True and s_f1n['tasks'] == [] and s_f1n['me']['flexHours'] is False and s_f1n.get('group') is None,
          (s_f1n['me'].get('flexHours'), len(s_f1n['tasks'])))
    check('facilityFlexHours=N: 관리직원 task.get OUTSIDE_WORK_HOURS',
          env.call_raw('task.get', tf1, taskId=tid0)['code'] == 'OUTSIDE_WORK_HOURS')
    env.ok('member.update', admin_token, memberId=if1, flexHours='Y')
    s_f1y = env.ok('sync', tf1)
    check('facilityFlexHours=N 이어도 개별 flexHours=Y 는 예외', s_f1y['me']['flexHours'] is True and len(s_f1y['tasks']) >= 1)
    env.ok('member.update', admin_token, memberId=if1, flexHours='')
    env.ok('settings.update', admin_token, facilityFlexHours='Y')
    check('facilityFlexHours=Y 복귀: 관리직원 다시 유동', env.ok('sync', tf1)['me']['flexHours'] is True)
    # 개별 N 사무직원(flexHours='Y')도 업무 시간 밖 허용
    s_ofl = env.ok('sync', toflex)
    check('사무직원 개별 flexHours=Y: 비업무 시간 업무 열람 가능', s_ofl['me']['flexHours'] is True and 'tasks' in s_ofl, s_ofl['me'].get('flexHours'))

    # ---------------------------------------------------------------
    # ③ 권한 매트릭스 (수 10:00 업무 시간)
    # ---------------------------------------------------------------
    T.set_kst(env, iso('2026-12-30T10:00:00+09:00'))
    c_o = env.call_raw('task.create', to1, title='사무 직원 작성 시도', content='x', targetIds=[if1])
    check('사무직원 task.create: FORBIDDEN + 안내 문구', c_o['ok'] is False and c_o['code'] == 'FORBIDDEN' and '교역자 이상' in c_o.get('error', ''), c_o)
    c_f = env.call_raw('task.create', tf1, title='관리 직원 작성 시도', content='x', targetIds=[io1])
    check('관리직원(유동) task.create: FORBIDDEN', c_f['ok'] is False and c_f['code'] == 'FORBIDDEN', c_f)
    c_p = env.call_raw('task.create', tp1, title='교역자 작성', content='교역자는 가능', targetIds=[ip1, io1])
    check('교역자(pastor, 비관리자) task.create: 허용', c_p['ok'] is True, c_p)
    tid_p = c_p['data']['taskId'] if c_p['ok'] else ''
    a_o = env.call_raw('task.assign', to1, messageId='none', title='x', content='y', targetIds=[if1])
    check('사무직원 task.assign: FORBIDDEN', a_o['ok'] is False and a_o['code'] == 'FORBIDDEN', a_o)
    a_f = env.call_raw('task.assign', tf1, messageId='none', title='x', content='y', targetIds=[io1])
    check('관리직원 task.assign: FORBIDDEN', a_f['ok'] is False and a_f['code'] == 'FORBIDDEN', a_f)
    check('교역자 task.assign 대상 없음: NOT_FOUND(권한 통과)', env.call_raw('task.assign', tp1, messageId='nope', title='x', content='y', targetIds=[io1])['code'] == 'NOT_FOUND')

    s_p = env.ok('sync', tp1)
    s_o = env.ok('sync', to1)
    s_a = env.ok('sync', admin_token)
    check('sync.me 권한 플래그: 교역자 isLeader/canCreate true',
          s_p['me']['isLeader'] is True and s_p['me']['canCreate'] is True, (s_p['me'].get('isLeader'), s_p['me'].get('canCreate')))
    check('sync.me 권한 플래그: 사무직원 false·관리직원 false·관리자 true',
          s_o['me']['isLeader'] is False and s_o['me']['canCreate'] is False
          and env.ok('sync', tf1)['me']['canCreate'] is False
          and s_a['me']['isLeader'] is True and s_a['me']['canCreate'] is True)
    # 비대상 교역자(p1)는 관리자 업무에 접근 불가
    check('비대상 교역자 task.get: FORBIDDEN', env.call_raw('task.get', tp1, taskId=tid0)['code'] == 'FORBIDDEN')
    check('대상 교역자(p1)는 자기 업무 task.get 허용', env.call_raw('task.get', tp1, taskId=tid_p)['ok'] is True)
    check('대상 교역자(p1) task.comment 허용', env.call_raw('task.comment', tp1, taskId=tid_p, body='댓글')['ok'] is True)
    check('대상 교역자(p1) 본인 task.status 허용', env.call_raw('task.status', tp1, taskId=tid_p, status='진행중')['ok'] is True)
    # 사무직원: 배정된 업무 댓글·본인 상태 가능, 남의 상태/재알림/보관/삭제 불가
    check('사무직원 task.comment(대상 업무): 허용', env.call_raw('task.comment', to1, taskId=tid0, body='사무 댓글')['ok'] is True)
    check('사무직원 본인 task.status: 허용', env.call_raw('task.status', to1, taskId=tid0, status='확인')['ok'] is True)
    check('사무직원 남의 상태 변경: FORBIDDEN', env.call_raw('task.status', to1, taskId=tid0, status='완료', memberId=if1)['code'] == 'FORBIDDEN')
    check('사무직원 task.nudge: FORBIDDEN', env.call_raw('task.nudge', to1, taskId=tid0)['code'] == 'FORBIDDEN')
    check('사무직원 task.archive: FORBIDDEN', env.call_raw('task.archive', to1, taskId=tid0, archived=True)['code'] == 'FORBIDDEN')
    check('사무직원 task.delete: FORBIDDEN', env.call_raw('task.delete', to1, taskId=tid0)['code'] == 'FORBIDDEN')
    check('교역자(작성자) task.nudge: 허용(미확인 대상 1명)', env.ok('task.nudge', tp1, taskId=tid_p)['count'] == 1)

    # ---------------------------------------------------------------
    # ④ 단체창 group.get/post/read/poll·안 읽음·sync.group·차단·토큰 비노출
    # ---------------------------------------------------------------
    g1 = env.ok('group.post', admin_token, body='안녕하세요, 단체창 첫 메시지입니다.', clientMsgId='gmsg-1')
    check('group.post: seq 1·messageId·message 모양', g1['seq'] == 1 and g1['messageId'].startswith('m') and g1['message']['kind'] == 'comment'
          and g1['message']['senderName'] == '정광연' and g1['message']['body'].startswith('안녕하세요'), g1)
    check('group.post: 단체 메시지는 업무 시트(TASKS)에 행을 만들지 않음',
          all(t['id'] != 'group' for t in table(env, 'TASKS')) and table(env, 'TASKS')[0]['originMessageId'] == '')
    env.push.requests.clear()
    g2 = env.ok('group.post', to1, body='네, 확인했습니다!', clientMsgId='gmsg-2')
    check('group.post(사무직원): 허용·seq 2', g2['seq'] == 2, g2)
    check('group.post 알림: 구독 있는 다른 멤버(p1·f1)에게 푸시 발송', len([r for r in env.push.requests if r.get('ok')]) == 2,
          [(r['url'][-20:], r.get('error')) for r in env.push.requests])
    gr_all = notif_rows(env, type='group')
    gr = [r for r in gr_all if r['actorId'] == io1]
    check('group 알림 행: g2(사무직원 발신)은 발신자 제외 활성 5명에게·제목 "💬 전체 채팅방 · 김사무"',
          len(gr) == 5 and all(r['memberId'] != io1 for r in gr) and any('전체 채팅방 · 김사무' in r['title'] for r in gr)
          and len(gr_all) == 10, (len(gr), len(gr_all)))
    check('group 푸시 payload: view=group·url ?view=group&roomId=group', any((r.get('payload') or {}).get('view') == 'group' and (r.get('payload') or {}).get('url', '').endswith('?view=group&roomId=group') and (r.get('payload') or {}).get('roomId') == 'group' for r in env.push.requests if r.get('ok')))

    sp = env.ok('sync', tp1)
    check('sync.group 요약(p1): lastSeq 2·unreadCount 2·lastMessage 미리보기',
          sp.get('group') and sp['group']['id'] == 'group' and sp['group']['lastSeq'] == 2 and sp['group']['unreadCount'] == 2
          and sp['group']['lastMessage']['preview'] == '네, 확인했습니다!' and sp['group']['lastMessage']['senderName'] == '김사무', sp.get('group'))
    so = env.ok('sync', to1)
    check('sync.group 요약(o1): 방금 쓴 자기 메시지까지 읽음(2)·안 읽음 0', so['group']['readSeq'] == 2 and so['group']['unreadCount'] == 0, so['group'])
    check('sync.tasks 에 group 메시지가 업무로 섞이지 않음', all(t['id'] != 'group' for t in sp['tasks']))

    gg = env.ok('group.get', tp1, limit=50)
    check('group.get(p1): 최근 메시지 2개·channel 정보·memberCount',
          len(gg['messages']) == 2 and gg['channel']['lastSeq'] == 2 and gg['channel']['readSeq'] == 2 and gg['channel']['memberCount'] == 6,
          gg['channel'])
    check('group.get(p1): me 권한 정보(isLeader/canCreate/flexHours)', gg['me']['isLeader'] is True and gg['me']['canCreate'] is True and gg['me']['flexHours'] is False, gg['me'])
    check('group.get(p1): 첫 열람 시 읽음 처리', env.ok('sync', tp1)['group']['unreadCount'] == 0)
    check('group.get 응답에 token 없음', token_paths(gg) == [], token_paths(gg))

    g3 = env.ok('group.post', to1, body='세 번째 메시지', clientMsgId='gmsg-3')
    gg_nr = env.ok('group.get', tp1, markRead=False)
    check('group.get markRead:false 는 읽음 위치를 올리지 않음', gg_nr['channel']['readSeq'] == 2 and env.ok('sync', tp1)['group']['unreadCount'] == 1,
          (gg_nr['channel']['readSeq'], env.ok('sync', tp1)['group']['unreadCount']))
    rd = env.ok('group.read', tp1, seq=3)
    check('group.read seq 3 → readSeq 3·안 읽음 0', rd['readSeq'] == 3 and env.ok('sync', tp1)['group']['unreadCount'] == 0, rd)
    rd_low = env.ok('group.read', tp1, seq=1)
    check('group.read 낮은 seq: 읽음 위치는 줄지 않음', rd_low['readSeq'] == 3, rd_low)
    rd_hi = env.ok('group.read', tp1, seq=999)
    check('group.read 마지막 seq 초과: 마지막 seq 로 제한', rd_hi['readSeq'] == 3, rd_hi)

    dv_before = env.ok('sync', admin_token)['dataVersion']
    gp_unch = env.ok('group.poll', tp1, afterSeq=3, sinceData=dv_before)
    check('group.poll 변동 없음: unchanged true·본문 없음·lastSeq/readSeq/dataVersion',
          gp_unch.get('unchanged') is True and 'messages' not in gp_unch and gp_unch['lastSeq'] == 3 and gp_unch['readSeq'] == 3
          and gp_unch['dataVersion'] == dv_before and 'outsideWorkHours' in gp_unch, gp_unch)
    g4 = env.ok('group.post', to1, body='네 번째 메시지', clientMsgId='gmsg-4')
    dv_after = env.ok('sync', admin_token)['dataVersion']
    check('group.post 후 dataVersion 증가', dv_after != dv_before)
    gp_ch = env.ok('group.poll', tp1, afterSeq=3, sinceData=dv_before)
    check('group.poll 변동 있음: 새 메시지 1개(seq 4)·badgeUpdates 포함',
          gp_ch.get('unchanged') is False and len(gp_ch['messages']) == 1 and gp_ch['messages'][0]['seq'] == 4
          and isinstance(gp_ch.get('badgeUpdates'), dict) and gp_ch['lastSeq'] == 4, gp_ch)
    gp_unch2 = env.ok('group.poll', tp1, afterSeq=4, sinceData=dv_after)
    check('group.poll 새 버전·최신 afterSeq → 다시 unchanged', gp_unch2.get('unchanged') is True)

    # 첨부(단체창): 업로드 경로 단체창/월 폴더·다른 활성 멤버 file.get 허용
    att_data = T.make_file('단체_공지.txt', '단체창 첨부 내용'.encode('utf-8'))
    g5 = env.ok('group.post', admin_token, body='공지 파일 올립니다', attachments=[att_data], clientMsgId='gmsg-5')
    att_g = g5['message']['attachments'][0] if g5['message']['attachments'] else {}
    check('group.post 인라인 첨부: 파일 1개 연결', len(g5['message']['attachments']) == 1 and att_g.get('name') == '단체_공지.txt', g5['message'])
    fg = env.ok('file.get', tp1, fileId=att_g.get('id'))
    check('단체창 첨부: 활성 멤버(발신자 아님) file.get 허용', 'data' in fg and fg['name'] == '단체_공지.txt', fg.get('name'))
    chain = json.loads(env.ctx.eval(
        '(function(){var f=Object.values(__env.items).filter(function(i){return i.kind==="file" && i.name==="단체_공지.txt"})[0]; '
        'var names=[]; var p=__env.items[f.parentId]; while(p){names.unshift(p.name); p=p.parentId?__env.items[p.parentId]:null;} return JSON.stringify(names);})()'))
    check('단체창 첨부 경로: … > 업무지시_자료 > 단체창 > MM', chain[-3:] == ['업무지시_자료', '단체창', chain[-1]] and len(chain[-1]) == 2, chain)
    check('단체창 시스템/메시지에 다른 사람 메시지에 upload.simple → FORBIDDEN',
          env.call_raw('upload.simple', tp1, taskId='group', messageId=g1['messageId'], file={'name': 'x.txt', 'mime': 'text/plain', 'data': T.make_file('x.txt', b'x')['data']})['code'] == 'FORBIDDEN')

    near = env.ok('group.get', tp1, aroundMessageId=g1['messageId'], limit=4)
    check('group.get aroundMessageId: 해당 메시지 포함 창·markRead 없음',
          any(m['id'] == g1['messageId'] for m in near['messages']) and len(near['messages']) <= 4 and near['channel']['readSeq'] == 3, near['channel'])
    check('group.post 빈 본문·첨부 없음: BAD_REQUEST', env.call_raw('group.post', to1, body='', clientMsgId='empty-1')['code'] == 'BAD_REQUEST')
    check('task.get 에 group taskId: BAD_REQUEST', env.call_raw('task.get', admin_token, taskId='group')['code'] == 'BAD_REQUEST')
    check('task.archive/delete/nudge group taskId: BAD_REQUEST',
          env.call_raw('task.archive', admin_token, taskId='group', archived=True)['code'] == 'BAD_REQUEST'
          and env.call_raw('task.delete', admin_token, taskId='group')['code'] == 'BAD_REQUEST'
          and env.call_raw('task.nudge', admin_token, taskId='group')['code'] == 'BAD_REQUEST')

    # 차단 상태(비업무 시간) — group:null · group.* OUTSIDE_WORK_HOURS
    T.set_kst(env, iso('2026-12-30T19:00:00+09:00'))
    s_o1b = env.ok('sync', to1)
    check('비업무 시간 사무직원 sync: tasks []·notifications []·group null', s_o1b['tasks'] == [] and s_o1b['notifications'] == [] and s_o1b.get('group') is None and s_o1b['members'] == [], s_o1b.get('group'))
    check('비업무 시간 group.get/group.poll/group.post: OUTSIDE_WORK_HOURS',
          env.call_raw('group.get', to1)['code'] == 'OUTSIDE_WORK_HOURS'
          and env.call_raw('group.poll', to1, afterSeq=0)['code'] == 'OUTSIDE_WORK_HOURS'
          and env.call_raw('group.post', to1, body='야간', clientMsgId='night-1')['code'] == 'OUTSIDE_WORK_HOURS')
    check('비업무 시간 관리직원(유동) group.get: 허용', env.call_raw('group.get', tf1)['ok'] is True)
    T.set_kst(env, iso('2026-12-31T10:00:00+09:00'))  # 목 10:00 업무 시간

    # ---------------------------------------------------------------
    # ⑤ task.assign · originMessageId · 배지 집계 · 사람별 상태 독립 · 보관/삭제 제외 · canOpen
    # ---------------------------------------------------------------
    group_count_before = len([m for m in table(env, 'MESSAGES') if m['taskId'] == 'group'])
    asg = env.ok('task.assign', admin_token, messageId=g1['messageId'], title='단체 공지 확인', content='공지 파일을 확인하고 회신해 주세요.', targetIds=[io1, if1], dueDate='2027-01-02', clientMsgId='asg-1')
    tid_a1 = asg['taskId']
    check('task.assign: taskId·originMessageId·groupSystemSeq 반환', tid_a1.startswith('t') and asg['originMessageId'] == g1['messageId'] and asg['groupSystemSeq'] == group_count_before + 1, asg)
    check('task.assign: 응답 task·detail 에 originMessageId', asg['task']['originMessageId'] == g1['messageId'] and asg['detail']['task']['originMessageId'] == g1['messageId'])
    trow = [t for t in table(env, 'TASKS') if t['id'] == tid_a1][0]
    check('TASKS 행: originMessageId 저장·createdBy=배정 교역자', trow['originMessageId'] == g1['messageId'] and trow['createdBy'] == admin_id, trow)
    tg_a1 = [x for x in table(env, 'TARGETS') if x['taskId'] == tid_a1]
    check('TARGETS 행: 대상 2명 각각 미확인', len(tg_a1) == 2 and all(x['status'] == '미확인' for x in tg_a1), tg_a1)
    m_a1 = [m for m in table(env, 'MESSAGES') if m['taskId'] == tid_a1]
    check('파생 업무 첫 메시지: seq 1·instruction·내용·배정자', len(m_a1) == 1 and m_a1[0]['kind'] == 'instruction' and m_a1[0]['seq'] == 1 and '공지 파일' in m_a1[0]['body'], m_a1)
    sys_rows = [m for m in table(env, 'MESSAGES') if m['taskId'] == 'group' and m['kind'] == 'system']
    check('단체창 시스템 메시지: 📌·제목·대상 이름·seq 증가', len(sys_rows) == 1 and '📌' in sys_rows[0]['body'] and '단체 공지 확인' in sys_rows[0]['body'] and '김사무' in sys_rows[0]['body'] and '최관리' in sys_rows[0]['body'] and sys_rows[0]['seq'] == group_count_before + 1, sys_rows)
    an = notif_rows(env, taskId=tid_a1)
    check('배정 알림: 대상 2명 type=task·새 업무 제목', len(an) == 2 and all(r['type'] == 'task' for r in an) and any('새 업무: 단체 공지 확인' in r['title'] for r in an), an)

    dv = env.ok('sync', admin_token)['dataVersion']
    gpa = env.ok('group.poll', admin_token, afterSeq=group_count_before, sinceData='')
    bu = gpa.get('badgeUpdates') or {}
    b_g1 = (bu.get(g1['messageId']) or [])
    check('group.poll badgeUpdates: 원본 메시지에 배정 배지 1개·total 2·미확인 2·allDone false',
          len(b_g1) == 1 and b_g1[0]['taskId'] == tid_a1 and b_g1[0]['total'] == 2 and b_g1[0]['statusCounts']['미확인'] == 2 and b_g1[0]['allDone'] is False, b_g1)
    check('배지 canOpen: 관리자 true·사무직원(대상) true·관리직원(대상) true', b_g1[0]['canOpen'] is True
          and [x for x in (env.ok('group.poll', to1, afterSeq=group_count_before, sinceData='')['badgeUpdates'].get(g1['messageId']) or []) if x['taskId'] == tid_a1][0]['canOpen'] is True
          and [x for x in (env.ok('group.poll', tf1, afterSeq=group_count_before, sinceData='')['badgeUpdates'].get(g1['messageId']) or []) if x['taskId'] == tid_a1][0]['canOpen'] is True)
    p1_badges = env.ok('group.poll', tp1, afterSeq=group_count_before, sinceData='')['badgeUpdates'].get(g1['messageId']) or []
    check('배지 canOpen: 비대상 교역자(p1) false + task.get FORBIDDEN', p1_badges[0]['canOpen'] is False and env.call_raw('task.get', tp1, taskId=tid_a1)['code'] == 'FORBIDDEN', p1_badges)

    # 사람별 상태 독립
    env.ok('task.status', to1, taskId=tid_a1, status='진행중')
    b_after = [x for x in env.ok('group.poll', admin_token, afterSeq=group_count_before, sinceData='')['badgeUpdates'].get(g1['messageId']) or [] if x['taskId'] == tid_a1][0]
    check('사람별 상태 독립: o1 진행중 → f1 은 미확인 그대로', b_after['statusCounts']['진행중'] == 1 and b_after['statusCounts']['미확인'] == 1 and b_after['allDone'] is False, b_after['statusCounts'])
    env.ok('task.status', tf1, taskId=tid_a1, status='완료')
    b_after2 = [x for x in env.ok('group.poll', admin_token, afterSeq=group_count_before, sinceData='')['badgeUpdates'].get(g1['messageId']) or [] if x['taskId'] == tid_a1][0]
    check('사람별 상태 독립: f1 완료 → 진행중 1·완료 1·allDone false', b_after2['statusCounts']['완료'] == 1 and b_after2['statusCounts']['진행중'] == 1 and b_after2['allDone'] is False, b_after2['statusCounts'])
    env.ok('task.status', to1, taskId=tid_a1, status='완료')
    b_after3 = [x for x in env.ok('group.poll', admin_token, afterSeq=group_count_before, sinceData='')['badgeUpdates'].get(g1['messageId']) or [] if x['taskId'] == tid_a1][0]
    check('모두 완료: allDone true·완료 2', b_after3['allDone'] is True and b_after3['statusCounts']['완료'] == 2, b_after3['statusCounts'])

    # 같은 메시지에 추가 배정 → 배지 2개
    asg2 = env.ok('task.assign', admin_token, messageId=g1['messageId'], title='추가 배정 업무', content='추가', targetIds=[ip1], clientMsgId='asg-2')
    tid_a2 = asg2['taskId']
    b_two = env.ok('group.poll', admin_token, afterSeq=0, sinceData='')['badgeUpdates'].get(g1['messageId']) or []
    check('한 메시지에 추가 배정: 배지 2개·시스템 메시지 2개', len(b_two) == 2 and len([m for m in table(env, 'MESSAGES') if m['taskId'] == 'group' and m['kind'] == 'system']) == 2, len(b_two))
    # 보관된 파생 업무는 배지에서 빠짐
    env.ok('task.archive', admin_token, taskId=tid_a1, archived=True)
    b_arch = env.ok('group.poll', admin_token, afterSeq=0, sinceData='')['badgeUpdates'].get(g1['messageId']) or []
    check('보관된 파생 업무는 배지에서 제외(1개 남음)', len(b_arch) == 1 and b_arch[0]['taskId'] == tid_a2, b_arch)
    # 삭제된 파생 업무도 배지에서 빠지고 원본 메시지는 그대로
    env.ok('task.delete', admin_token, taskId=tid_a2)
    b_del = env.ok('group.poll', admin_token, afterSeq=0, sinceData='')['badgeUpdates'].get(g1['messageId']) or []
    check('삭제된 파생 업무도 배지에서 제외·원본 단체 메시지 유지', b_del == [] and any(m['id'] == g1['messageId'] for m in table(env, 'MESSAGES')), b_del)
    # 자동 제목(본문 첫 80자) · 첨부 파일명 fallback · 오류
    g_html = env.ok('group.post', admin_token, body='', attachments=[T.make_file('공지_양식.hwp', b'hwpdata')], clientMsgId='gmsg-att-only')
    asg3 = env.ok('task.assign', admin_token, messageId=g_html['messageId'], targetIds=[io1], clientMsgId='asg-3')
    check('배정 제목 자동: 본문 비면 첨부 파일명 fallback', asg3['task']['title'] == '공지_양식.hwp', asg3['task']['title'])
    g_long = env.ok('group.post', to1, body='본문에서 자동으로 제목을 만드는지 확인하는 아주 긴 문장입니다 ' * 3, clientMsgId='gmsg-long')
    asg4 = env.ok('task.assign', admin_token, messageId=g_long['messageId'], targetIds=[io1], clientMsgId='asg-4')
    check('배정 제목 자동: 본문 앞 80자·지시 내용은 원본 본문', len(asg4['task']['title']) <= 80 and asg4['task']['title'].startswith('본문에서 자동으로')
          and '아주 긴 문장' in asg4['detail']['task']['content'], asg4['task']['title'])
    check('task.assign 시스템 메시지 원본: BAD_REQUEST', env.call_raw('task.assign', admin_token, messageId=sys_rows[0]['id'], targetIds=[io1])['code'] == 'BAD_REQUEST')
    check('task.assign 대상 0명: BAD_REQUEST', env.call_raw('task.assign', admin_token, messageId=g1['messageId'], targetIds=[])['code'] == 'BAD_REQUEST')

    # ---------------------------------------------------------------
    # ⑥ clientMsgId 멱등
    # ---------------------------------------------------------------
    gcnt0 = len([m for m in table(env, 'MESSAGES') if m['taskId'] == 'group'])
    gp1 = env.ok('group.post', admin_token, body='멱등 시험 메시지', clientMsgId='idem-group-1')
    gp2 = env.ok('group.post', admin_token, body='멱등 시험 메시지', clientMsgId='idem-group-1')
    gcnt1 = len([m for m in table(env, 'MESSAGES') if m['taskId'] == 'group'])
    check('group.post 같은 clientMsgId 두 번: 같은 messageId·seq·duplicate·행 1개만 증가',
          gp2.get('duplicate') is True and gp2['messageId'] == gp1['messageId'] and gp2['seq'] == gp1['seq'] and gcnt1 == gcnt0 + 1, (gp1['seq'], gp2.get('duplicate'), gcnt1 - gcnt0))
    gp3 = env.ok('group.post', to1, body='다른 사람 같은 clientMsgId', clientMsgId='idem-group-1')
    check('다른 발신자 같은 clientMsgId 는 새 메시지', gp3['messageId'] != gp1['messageId'] and gp3.get('duplicate') is not True)
    check('group.post 응답 clientMsgId 그대로', gp1.get('clientMsgId') == 'idem-group-1' and gp2.get('clientMsgId') == 'idem-group-1')

    tcm = env.ok('task.comment', to1, taskId=tid0, body='멱등 댓글', clientMsgId='idem-cmt-1')
    tcm2 = env.ok('task.comment', to1, taskId=tid0, body='멱등 댓글', clientMsgId='idem-cmt-1')
    cmt_count = len([m for m in table(env, 'MESSAGES') if m['taskId'] == tid0 and m['kind'] == 'comment' and m['body'] == '멱등 댓글'])
    check('task.comment 같은 clientMsgId 두 번: 같은 messageId·duplicate·행 1개',
          tcm2.get('duplicate') is True and tcm2['messageId'] == tcm['messageId'] and tcm2['seq'] == tcm['seq'] and cmt_count == 1, (tcm2.get('duplicate'), cmt_count))
    check('task.comment 응답 clientMsgId 포함', tcm.get('clientMsgId') == 'idem-cmt-1')

    tasks_before = len(table(env, 'TASKS'))
    tc1 = env.ok('task.create', admin_token, title='멱등 지시', content='한 번만', targetIds=[io1], clientMsgId='idem-task-1')
    tc2 = env.ok('task.create', admin_token, title='멱등 지시', content='한 번만', targetIds=[io1], clientMsgId='idem-task-1')
    check('task.create 같은 clientMsgId 두 번: 같은 taskId·duplicate·업무 1개만 증가',
          tc2.get('duplicate') is True and tc2['taskId'] == tc1['taskId'] and len(table(env, 'TASKS')) == tasks_before + 1, (tc2.get('duplicate'), len(table(env, 'TASKS')) - tasks_before))
    check('task.create 응답 originMessageId="" 포함', tc1.get('originMessageId') == '' and tc1['detail']['task']['originMessageId'] == '')
    as1 = env.ok('task.assign', admin_token, messageId=g_long['messageId'], title='멱등 배정', content='한 번만 배정', targetIds=[io1], clientMsgId='idem-asg-9')
    as2 = env.ok('task.assign', admin_token, messageId=g_long['messageId'], title='멱등 배정', content='한 번만 배정', targetIds=[io1], clientMsgId='idem-asg-9')
    check('task.assign 같은 clientMsgId 두 번: 같은 taskId·duplicate·업무 1개만 증가',
          as2.get('duplicate') is True and as2['taskId'] == as1['taskId'] and len(table(env, 'TASKS')) == tasks_before + 2, (as2.get('duplicate'), len(table(env, 'TASKS'))))

    # ---------------------------------------------------------------
    # ⑦ 읽기/쓰기 락 분리 · task.poll 쓰기 0 · group.poll unchanged 시트 미읽음 · 락 해제 후 푸시
    # ---------------------------------------------------------------
    env.push.requests.clear()
    env.ctx.eval('__env.lockEvents = []; __env.sheetOps = {}; __env.fetchDuringLock = [];')
    tc_push = env.ok('task.create', admin_token, title='락 밖 푸시 시험', content='락 해제 후 발송', targetIds=[io1])
    lock_ev = json.loads(env.ctx.eval('JSON.stringify(__env.lockEvents)'))
    fdl = json.loads(env.ctx.eval('JSON.stringify(__env.fetchDuringLock)'))
    push_fetches = [f for f in fdl if 'push.example.test' in f['url']]
    check('쓰기(task.create): 락 획득·해제 순서 기록', lock_ev[:2] == ['wait', 'release'] or ('wait' in lock_ev and 'release' in lock_ev), lock_ev[:6])
    check('푸시(UrlFetch)는 전부 락 해제 후에 발송됨', len(push_fetches) == 1 and all(f['held'] is False for f in push_fetches), fdl[:5])
    # 재락(write statuses)이 있어 락 이벤트가 2쌍일 수 있다 — 푸시 시점 held=false 가 핵심
    check('알림 상태 sent 재기록', notif_rows(env, taskId=tc_push['taskId'], memberId=io1)[0]['status'] == 'sent')

    # group.poll unchanged: 락 없음·시트 쓰기/읽기 없음
    dv7 = env.ok('sync', admin_token)['dataVersion']
    env.ctx.eval('__env.lockEvents = []; __env.sheetOps = {};')
    gp_ro = env.ok('group.poll', to1, afterSeq=2, sinceData=dv7)  # afterSeq < lastSeq → changed 경로지만 read-only
    ev7 = json.loads(env.ctx.eval('JSON.stringify(__env.lockEvents)'))
    ops7 = json.loads(env.ctx.eval('JSON.stringify(__env.sheetOps)'))
    check('group.poll: LockService 사용 안 함', ev7 == [], ev7)
    check('group.poll: 시트 쓰기 0(setValues/appendRow/setValue/deleteRow)', not any(k in ops7 for k in ('setValues', 'appendRow', 'setValue', 'deleteRow')), ops7)
    last_seq_now = gp_ro['lastSeq']
    env.ctx.eval('__env.sheetOps = {};')
    gp_ro2 = env.ok('group.poll', to1, afterSeq=last_seq_now, sinceData=dv7)
    ops7b = json.loads(env.ctx.eval('JSON.stringify(__env.sheetOps)'))
    check('group.poll unchanged 빠른 경로: 시트 읽기 0(getValues 없음)', gp_ro2.get('unchanged') is True and ops7b.get('getValues', 0) == 0, (gp_ro2.get('unchanged'), ops7b))

    # task.poll: 쓰기 0·락 없음·확인 처리/시스템/READS 갱신 없음
    tgt_before = json.loads(env.ctx.eval('JSON.stringify(readTable_("TARGETS").filter(function(x){return x.taskId===' + json.dumps(tc_push['taskId']) + '}))'))
    msgs_before = len([m for m in table(env, 'MESSAGES') if m['taskId'] == tc_push['taskId']])
    reads_before = len([r for r in table(env, 'READS') if r['taskId'] == tc_push['taskId']])
    env.ctx.eval('__env.lockEvents = []; __env.sheetOps = {};')
    tp_ro = env.ok('task.poll', to1, taskId=tc_push['taskId'], afterSeq=0, sinceData='')
    ev8 = json.loads(env.ctx.eval('JSON.stringify(__env.lockEvents)'))
    ops8 = json.loads(env.ctx.eval('JSON.stringify(__env.sheetOps)'))
    tgt_after = json.loads(env.ctx.eval('JSON.stringify(readTable_("TARGETS").filter(function(x){return x.taskId===' + json.dumps(tc_push['taskId']) + '}))'))
    check('task.poll: LockService 사용 안 함', ev8 == [], ev8)
    check('task.poll: 시트 쓰기 0', not any(k in ops8 for k in ('setValues', 'appendRow', 'setValue', 'deleteRow')), ops8)
    check('task.poll: 대상자 상태·메시지·READS 변화 없음(열람 확인 처리 없음)',
          [x['status'] for x in tgt_after] == [x['status'] for x in tgt_before] and tgt_after[0]['status'] == '미확인'
          and len([m for m in table(env, 'MESSAGES') if m['taskId'] == tc_push['taskId']]) == msgs_before
          and len([r for r in table(env, 'READS') if r['taskId'] == tc_push['taskId']]) == reads_before, tgt_after)
    check('task.poll 비대상(교역자 p1): FORBIDDEN', env.call_raw('task.poll', tp1, taskId=tc_push['taskId'], afterSeq=0)['code'] == 'FORBIDDEN')
    dvp = tp_ro['dataVersion']
    tp_unch = env.ok('task.poll', to1, taskId=tc_push['taskId'], afterSeq=tp_ro['task']['lastSeq'], sinceData=dvp)
    check('task.poll 변동 없음: unchanged true·lastSeq·archived', tp_unch.get('unchanged') is True and tp_unch['lastSeq'] == tp_ro['task']['lastSeq'] and tp_unch['archived'] is False, tp_unch)
    poll_cmt = env.ok('task.comment', to1, taskId=tc_push['taskId'], body='폴링 새 댓글', clientMsgId='poll-cmt-1')
    tp_ch = env.ok('task.poll', admin_token, taskId=tc_push['taskId'], afterSeq=tp_ro['task']['lastSeq'], sinceData=dvp)
    check('task.poll 변동 있음: 새 댓글·dataVersion 변경·addedSystem false',
          tp_ch.get('unchanged') is False and any(m['body'] == '폴링 새 댓글' for m in tp_ch['messages']) and tp_ch['dataVersion'] != dvp and tp_ch['addedSystem'] is False, tp_ch)

    # 읽기 API(무락): upload.list/resume/sync, 쓰기 API(락): group.post/group.read
    env.ctx.eval('__env.lockEvents = [];')
    env.ok('upload.list', to1)
    check('upload.list:락 없음', json.loads(env.ctx.eval('JSON.stringify(__env.lockEvents)')) == [])
    env.ctx.eval('__env.lockEvents = [];')
    env.ok('sync', to1)
    check('sync(무변경·경량 포함):락 없음', json.loads(env.ctx.eval('JSON.stringify(__env.lockEvents)')) == [])
    env.ctx.eval('__env.lockEvents = [];')
    env.ok('group.post', to1, body='락 기록 시험', clientMsgId='lock-1')
    ev_lock = json.loads(env.ctx.eval('JSON.stringify(__env.lockEvents)'))
    check('group.post: 락 획득·해제', 'wait' in ev_lock and 'release' in ev_lock, ev_lock)
    env.ctx.eval('__env.lockEvents = [];')
    env.ok('group.read', to1, seq=0)
    check('group.read: 락 획득·해제', 'wait' in json.loads(env.ctx.eval('JSON.stringify(__env.lockEvents)')))

    # group.get/group.read 는 버전을 올리지 않고, group.post 는 올린다
    dv_g1 = env.ok('sync', admin_token)['dataVersion']
    env.ok('group.get', to1)
    env.ok('group.read', to1, seq=gp_ro['lastSeq'] + 10)
    check('group.get·group.read 는 dataVersion 유지(개인 읽음 기록만)', env.ok('sync', admin_token)['dataVersion'] == dv_g1 and env.ok('sync', admin_token, since=dv_g1).get('unchanged') is True)
    env.ok('group.post', to1, body='버전 올림 단체 메시지', clientMsgId='bump-1')
    dv_g2 = env.ok('sync', admin_token)['dataVersion']
    check('group.post 후 dataVersion 증가·이전 since 는 전체 sync', dv_g2 != dv_g1 and not env.ok('sync', admin_token, since=dv_g1).get('unchanged'))

    # ---------------------------------------------------------------
    # ⑧ CacheService 90KB 청크 스냅샷 캐시
    # ---------------------------------------------------------------
    big = '가나다ABC' * 20000  # 160,000자
    put_ok = env.ctx.eval('cachePutBig_("WT_TEST_BIG", %s, 600)' % json.dumps(big))
    got = env.ctx.eval('cacheGetBig_("WT_TEST_BIG")')
    import base64
    enc_big = base64.b64encode(big.encode('utf-8')).decode('ascii')
    raw_got = env.ctx.eval('(function(){var s=cacheGetBig_("WT_TEST_BIG")||""; var bytes=[]; for(var i=0;i<s.length;i++){var c=s.charCodeAt(i); if(c<0x80) bytes.push(c); else if(c<0x800){bytes.push(0xC0|(c>>6),0x80|(c&63));} else {bytes.push(0xE0|(c>>12),0x80|((c>>6)&63),0x80|(c&63));}} var bin=""; for(var j=0;j<bytes.length;j++) bin+=String.fromCharCode(bytes[j]); return btoa(bin);})()') if False else None
    check('cachePutBig_/cacheGetBig_: 16만 자 분할 저장·재조립 일치', bool(put_ok) and len(got) == len(big) and got == big, (put_ok, len(got) if got else None))
    keys = json.loads(env.ctx.eval('JSON.stringify(Object.keys(__env.cache).filter(function(k){return k.indexOf("WT_TEST_BIG#")===0;}).sort())'))
    sizes = json.loads(env.ctx.eval('JSON.stringify(Object.keys(__env.cache).filter(function(k){return k.indexOf("WT_TEST_BIG#")===0;}).map(function(k){return __env.cache[k].length;}))'))
    check('청크 키 key#0..n-1 + key#meta·각 조각 90KB 이하·100KB 제한 미초과',
          '#meta' in ''.join(keys) and len([k for k in keys if k != 'WT_TEST_BIG#meta']) == 2 and all(s <= 90000 for s in sizes) and all(s <= 100000 for s in sizes), (keys, sizes))
    try:
        env.ctx.eval('CacheService.getScriptCache().put("WT_OVER", "x".repeat(102401), 60)')
        over_blocked = False
    except Exception:
        over_blocked = True
    check('모의 CacheService: 100KB 초과 put 은 예외(제약 모사)', over_blocked is True)
    env.ctx.eval('CacheService.getScriptCache().remove("WT_TEST_BIG#1")')
    check('cacheGetBig_: 조각 누락 시 null → 호출부 Sheets 폴백', env.ctx.eval('cacheGetBig_("WT_TEST_BIG")') is None)

    dv_snap = env.ok('sync', admin_token)['dataVersion']
    env.ctx.eval('_tableCache = {};')
    had_snap = env.ctx.eval('(function(){var r=readTable_("TASKS"); return !!cacheGetBig_("WT_SNAP_" + getDataVersion_() + "_TASKS");})()')
    check('스냅샷 캐시: readTable_ 가 WT_SNAP_<dataVersion>_TASKS 저장', had_snap is True)
    env.ok('group.post', admin_token, body='스냅샷 무효화 시험', clientMsgId='snap-1')
    dv_snap2 = env.ok('sync', admin_token)['dataVersion']
    new_key_ok = env.ctx.eval('(function(){var r=readTable_("TASKS"); return !!cacheGetBig_("WT_SNAP_" + getDataVersion_() + "_TASKS");})()')
    check('버전이 바뀌면 새 키 WT_SNAP_<새 버전>_ 에 스냅샷 생성', dv_snap2 != dv_snap and new_key_ok is True, (dv_snap, dv_snap2))
    # 쓰기 직후(__dirtyExec)에는 스냅샷을 읽지 않는다
    dirty_ok = env.ctx.eval('(function(){__dirtyExec = true; var v = snapshotGet_("TASKS"); __dirtyExec = false; return v === null;})()')
    check('쓰기 실행 중(__dirtyExec)에는 스냅샷을 읽지 않음', dirty_ok is True)

    # ---------------------------------------------------------------
    # ⑨ upload.list/resume/discard·sessionUri 비노출·7일 stale 만료·정원·단체창 첨부
    # ---------------------------------------------------------------
    T.set_kst(env, iso('2026-12-31T10:00:00+09:00'))
    big_mb = 11 * 1024 * 1024 + 77
    sess_o = env.ok('upload.session', to1, taskId=tc_push['taskId'], messageId=poll_cmt['messageId'],
                    name='큰파일_업무.bin', mime='application/octet-stream', size=big_mb)
    up_o = sess_o['uploadId']
    ul_o = env.ok('upload.list', to1)
    check('upload.list(o1): 본인 pending 1건·target=taskId·sessionUri/uploadUrl 없음',
          len(ul_o['uploads']) == 1 and ul_o['uploads'][0]['uploadId'] == up_o and ul_o['uploads'][0]['target'] == tc_push['taskId']
          and 'sessionUri' not in json.dumps(ul_o) and 'uploadUrl' not in json.dumps(ul_o) and 'googleapis.com' not in json.dumps(ul_o), ul_o)
    check('upload.list(다른 사람 f1): 0건', env.ok('upload.list', tf1)['uploads'] == [])
    ur_o = env.ok('upload.resume', to1, uploadId=up_o)
    check('upload.resume(본인): uploadUrl=세션 URI·chunkSize·name·size·messageId',
          ur_o['uploadUrl'] == sess_o['uploadUrl'] and ur_o['chunkSize'] == sess_o['chunkSize'] and ur_o['name'] == '큰파일_업무.bin'
          and ur_o['size'] == big_mb and ur_o['messageId'] == poll_cmt['messageId'], ur_o)
    check('upload.resume(다른 사람): FORBIDDEN', env.call_raw('upload.resume', tf1, uploadId=up_o)['code'] == 'FORBIDDEN')
    check('upload.resume(없는 id): NOT_FOUND', env.call_raw('upload.resume', to1, uploadId='up_nope')['code'] == 'NOT_FOUND')
    check('upload.discard(다른 사람): FORBIDDEN', env.call_raw('upload.discard', tf1, uploadId=up_o)['code'] == 'FORBIDDEN')
    disc = env.ok('upload.discard', to1, uploadId=up_o)
    check('upload.discard(본인): discarded true·목록 0·resume 불가', disc['discarded'] is True and env.ok('upload.list', to1)['uploads'] == []
          and env.call_raw('upload.resume', to1, uploadId=up_o)['code'] == 'BAD_REQUEST')

    # 단체창 대용량 세션: 소유자만·단체창 폴더·완료 후 file.get 허용
    gsess = env.ok('upload.session', to1, taskId='group', messageId=g2['messageId'], name='단체_영상.bin', mime='application/octet-stream', size=big_mb)
    upg = gsess['uploadId']
    check('단체창 upload.session: target group·폴더 없음(단체창/월)·uploadUrl 반환', gsess['uploadId'].startswith('up') and bool(gsess.get('uploadUrl')), gsess)
    gdrive = env.drive.sessions.get(gsess['uploadUrl'].split('upload_id=')[1])
    parent_name = None
    if gdrive and gdrive['parents']:
        parent_name = env.ctx.eval('(function(){var it=__env.items[%s]; var p=__env.items[it.parentId]; var gp=__env.items[p.parentId]; return p.name + "/" + gp.name;})()' % json.dumps(gdrive['parents'][0]))
    check('단체창 Drive 세션: 부모 폴더 = 단체창/MM', parent_name and parent_name.startswith('단체창/'), parent_name)
    srv_id = gsess['uploadUrl'].split('upload_id=')[1]
    fid_done = env.drive.simulate_put(srv_id)
    comp = env.ok('upload.complete', to1, uploadId=upg, fileId=fid_done)
    check('단체창 upload.complete: FILES 행 taskId=group·drivePath 단체창', comp['attachment']['name'] == '단체_영상.bin'
          and [f for f in table(env, 'FILES') if f['id'] == comp['attachment']['id']][0]['taskId'] == 'group', comp)
    fgr = env.ok('upload.list', to1)
    check('완료된 세션은 upload.list 에서 빠짐', all(u['uploadId'] != upg for u in fgr['uploads']))
    check('단체창 대용량 첨부: file.get 활성 멤버 허용(>10MB 는 TOO_LARGE+driveUrl)',
          env.call_raw('file.get', tp1, fileId=comp['attachment']['id']).get('info', {}).get('driveUrl', '').startswith('https://drive.google.com/file/d/'))

    # 정원 계산 + stale(7일 초과) 자동 expired
    msg_id_cap = poll_cmt['messageId']
    env.ctx.eval(
        '(function(){ for (var i=0;i<100;i++){ appendRow_("UPLOADS", {id: "upcap_" + i, memberId: %s, taskId: %s, messageId: %s, name: "cap" + i + ".bin", mime: "application/octet-stream", size: 12000000, folderId: "f", drivePath: "p", sessionUri: "https://session/" + i, status: "pending", fileId: "", createdAt: (i === 0 ? "2026-12-01T10:00:00+09:00" : "2026-12-31T10:00:00+09:00"), completedAt: ""}); } })()'
        % (json.dumps(io1), json.dumps(tc_push['taskId']), json.dumps(msg_id_cap)))
    s_cap = env.ok('upload.session', to1, taskId=tc_push['taskId'], messageId=msg_id_cap, name='정원시험.bin', mime='application/octet-stream', size=big_mb)
    up_cap = s_cap['uploadId']
    stale_row = [u for u in table(env, 'UPLOADS') if u['id'] == 'upcap_0'][0]
    check('100개 pending 중 7일 지난 1건은 expired 로 정리→새 세션 허용(정원 누수 방지)',
          bool(up_cap) and stale_row['status'] == 'expired' and len([u for u in table(env, 'UPLOADS') if u['id'].startswith('upcap_') and u['status'] == 'pending']) == 99, (stale_row['status'], up_cap))

    # 7일 경과 후: list 제외·resume/complete SESSION_EXPIRED
    T.set_kst(env, iso('2027-01-07T10:01:00+09:00'))
    ul_late = env.ok('upload.list', to1)
    check('7일 지난 pending 은 upload.list 에서 제외', all(u['uploadId'] != up_cap for u in ul_late['uploads']), [u['uploadId'] for u in ul_late['uploads']])
    r_late = env.call_raw('upload.resume', to1, uploadId=up_cap)
    check('7일 지난 upload.resume: SESSION_EXPIRED', r_late['ok'] is False and r_late['code'] == 'SESSION_EXPIRED', r_late)
    c_late = env.call_raw('upload.complete', to1, uploadId=up_cap, fileId='drvFileId000000000099')
    check('7일 지난 upload.complete: SESSION_EXPIRED+row expired', c_late['code'] == 'SESSION_EXPIRED' and [u for u in table(env, 'UPLOADS') if u['id'] == up_cap][0]['status'] == 'expired', c_late)

    # ---------------------------------------------------------------
    # ⑩ 설정·멤버 flex RPC·groupNotify·빈 열 하위 호환
    # ---------------------------------------------------------------
    s_set = env.ok('settings.update', admin_token, facilityFlexHours='N', groupNotify='N')
    check('settings.update: facilityFlexHours·groupNotify 저장', s_set['settings']['facilityFlexHours'] == 'N' and s_set['settings']['groupNotify'] == 'N', s_set['settings'])
    gcnt_before = len(notif_rows(env, type='group'))
    env.ok('group.post', admin_token, body='알림 끔 단체 메시지', clientMsgId='gn-off-1')
    check('groupNotify=N: 단체 메시지 알림 행 생성 안 함', len(notif_rows(env, type='group')) == gcnt_before)
    env.ok('settings.update', admin_token, facilityFlexHours='Y', groupNotify='Y')
    gcnt_before2 = len(notif_rows(env, type='group'))
    env.ok('group.post', admin_token, body='알림 켬 단체 메시지', clientMsgId='gn-on-1')
    check('groupNotify=Y 복귀: 다시 활성 전원 알림 생성', len(notif_rows(env, type='group')) == gcnt_before2 + 5)

    # 빈 열(구버전 시트) 하위 호환: 마지막 열 3개를 잘라낸 뒤 머리글 자동 추가·데이터 보존
    env.ctx.eval('(function(){var sh=__env.dbs["db_1"].getSheetByName("교역자"); sh.rows=sh.rows.map(function(r){return r.slice(0,10);});})()')
    env.ctx.eval('(function(){var sh=__env.dbs["db_1"].getSheetByName("업무"); sh.rows=sh.rows.map(function(r){return r.slice(0,10);});})()')
    env.ctx.eval('(function(){var sh=__env.dbs["db_1"].getSheetByName("메시지"); sh.rows=sh.rows.map(function(r){return r.slice(0,7);});})()')
    env.ctx.eval('invalidate_("MEMBERS"); invalidate_("TASKS"); invalidate_("MESSAGES");')
    s_legacy = env.ok('sync', admin_token)   # 이 요청 때 sheetOf_ → ensureSheetColumns_ 가 머리글만 다시 덧붙인다
    s_hdr = json.loads(env.ctx.eval('JSON.stringify({m:__env.dbs["db_1"].getSheetByName("교역자").rows[0], t:__env.dbs["db_1"].getSheetByName("업무").rows[0], g:__env.dbs["db_1"].getSheetByName("메시지").rows[0]})'))
    check('구버전 시트(열 부족) 머리글 자동 추가: flexHours·originMessageId·clientMsgId',
          s_hdr['m'][10] == 'flexHours' and s_hdr['t'][10] == 'originMessageId' and s_hdr['g'][7] == 'clientMsgId', (s_hdr['m'][-2:], s_hdr['t'][-2:], s_hdr['g'][-2:]))
    check('빈 flexHours 행: 관리직원은 설정 기본(유동)으로·기존 업무 originMessageId=""',
          [m for m in s_legacy['members'] if m['id'] == if1][0]['flexHours'] is True
          and all(t.get('originMessageId', '') == '' for t in s_legacy['tasks']), [m for m in s_legacy['members'] if m['id'] == if1])
    s_leg2 = env.ok('group.poll', admin_token, afterSeq=0, sinceData='')
    check('clientMsgId 빈 기존 메시지가 있어도 group.poll 정상', s_leg2.get('unchanged') is False and isinstance(s_leg2.get('messages'), list), s_leg2.get('unchanged'))
    check('member.add/update flexHours 왕복: ""→Y→N',
          env.ok('member.update', admin_token, memberId=if2, flexHours='Y')['member']['flexHours'] is True
          and env.ok('member.update', admin_token, memberId=if2, flexHours='')['member']['flexHoursRaw'] == ''
          and env.ok('member.update', admin_token, memberId=if2, flexHours='N')['member']['flexHours'] is False)

    passed = sum(1 for x in CHECKS if x['ok'])
    failed = [x for x in CHECKS if not x['ok']]
    out = {'total': len(CHECKS), 'passed': passed, 'failed': len(failed), 'checks': CHECKS}
    (HERE / 'v160_report.json').write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f"\n=== v1.6.0 백엔드 검증: {passed}/{len(CHECKS)} 통과, 실패 {len(failed)} ===")
    return 0 if not failed else 1


if __name__ == '__main__':
    sys.exit(main())
