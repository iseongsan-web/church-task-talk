#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""업무 시간 제한 검증 — 월요일 휴무 · 화~토 09:30~17:30 · 주일 08:00~20:00 (Asia/Seoul)

 · isWithinWorkHours_ / nextWorkHourStart_ 경계값 전부
 · 일반 교역자(non-admin): 비업무 시간 list/detail/comments/쓰기 차단 + 안내 메타
 · 관리자(admin, 복수 관리자 포함): 업무 시간과 무관하게 작성·열람·목록
 · 알림 큐: 비업무 시간에는 교역자 대상 알림을 대기 → 업무 시간이 열리면 5분 트리거(flush)가 발송
 · 기존 방해금지(야간·예배) 설정과의 결합(max)

사용: python3 tests/workhours_test.py
결과: tests/workhours_report.json
"""
import json
import pathlib
import sys
from datetime import datetime, timedelta, timezone

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tests'))
from run_tests import Env, check, CHECKS, KST, set_kst, kst_now  # noqa: E402

LABEL = '화~토 09:30~17:30 · 주일 08:00~20:00 (월요일 휴무)'


def at(s):
    """'2026-12-29T09:30:00+09:00' → aware KST datetime."""
    return datetime.fromisoformat(s)


def iso(dt):
    return dt.astimezone(KST).strftime('%Y-%m-%dT%H:%M:%S+09:00')


def notif_rows(env, task_id=None, member_id=None):
    cond = []
    if task_id:
        cond.append('String(n.taskId)===%s' % json.dumps(task_id))
    if member_id:
        cond.append('String(n.memberId)===%s' % json.dumps(member_id))
    where = ' && '.join(cond) if cond else 'true'
    return json.loads(env.ctx.eval(
        'JSON.stringify(readTable_("NOTIFS").filter(function(n){return ' + where + ';}))'))


def helper_state(env, when_iso):
    env.ctx.eval('__setNowIso(%s)' % json.dumps(when_iso))
    out = env.ctx.eval(
        'JSON.stringify((function(){var n=nextWorkHourStart_(new Date());'
        'return {within:isWithinWorkHours_(new Date()), withinNoArg:isWithinWorkHours_(), next:n?toIsoKst_(n):null};})())')
    return json.loads(out)


def main():
    env = Env()

    # ---------------------------------------------------------------
    # 1. 경계값 (순수 헬퍼)
    # ---------------------------------------------------------------
    cases = [
        # (시각 KST, 업무 시간 안?, 다음 시작 ISO 또는 None)
        ('2026-12-28T00:00:00+09:00', False, '2026-12-29T09:30:00+09:00'),  # 월 00:00 → 화 09:30
        ('2026-12-28T09:30:00+09:00', False, '2026-12-29T09:30:00+09:00'),  # 월 09:30
        ('2026-12-28T12:00:00+09:00', False, '2026-12-29T09:30:00+09:00'),  # 월 12:00
        ('2026-12-28T23:59:00+09:00', False, '2026-12-29T09:30:00+09:00'),  # 월 23:59
        ('2026-12-29T09:29:00+09:00', False, '2026-12-29T09:30:00+09:00'),  # 화 09:29 → 당일 09:30
        ('2026-12-29T09:30:00+09:00', True, None),                           # 화 09:30
        ('2026-12-29T17:29:00+09:00', True, None),                           # 화 17:29 (v1.6.0: 퇴근 17:30)
        ('2026-12-29T17:30:00+09:00', False, '2026-12-30T09:30:00+09:00'),  # 화 17:30 → 수 09:30
        ('2026-12-29T18:00:00+09:00', False, '2026-12-30T09:30:00+09:00'),  # 화 18:00 → 수 09:30
        ('2026-12-26T17:29:00+09:00', True, None),                           # 토 17:29
        ('2026-12-26T17:30:00+09:00', False, '2026-12-27T08:00:00+09:00'),  # 토 17:30 → 일 08:00
        ('2026-12-26T18:00:00+09:00', False, '2026-12-27T08:00:00+09:00'),  # 토 18:00 → 일 08:00
        ('2026-12-27T07:59:00+09:00', False, '2026-12-27T08:00:00+09:00'),  # 일 07:59 → 당일 08:00
        ('2026-12-27T08:00:00+09:00', True, None),                           # 일 08:00
        ('2026-12-27T19:59:00+09:00', True, None),                           # 일 19:59
        ('2026-12-27T20:00:00+09:00', False, '2026-12-29T09:30:00+09:00'),  # 일 20:00 → 화 09:30 (월 건너뜀)
        # 추가 경계
        ('2026-12-26T00:00:00+09:00', False, '2026-12-26T09:30:00+09:00'),  # 토 00:00 → 토 09:30
        ('2026-12-26T09:29:00+09:00', False, '2026-12-26T09:30:00+09:00'),
        ('2026-12-27T00:00:00+09:00', False, '2026-12-27T08:00:00+09:00'),  # 일 00:00 → 일 08:00
        ('2026-12-25T18:00:00+09:00', False, '2026-12-26T09:30:00+09:00'),  # 금 18:00 → 토 09:30
        ('2026-12-25T18:01:00+09:00', False, '2026-12-26T09:30:00+09:00'),
        ('2026-12-27T20:01:00+09:00', False, '2026-12-29T09:30:00+09:00'),
        ('2026-12-31T23:59:00+09:00', False, '2027-01-01T09:30:00+09:00'),  # 목 23:59 → 다음 날(2027-01-01 금) 09:30
        ('2027-01-01T12:00:00+09:00', True, None),                           # 2027-01-01 금 12:00
        ('2027-01-03T20:00:00+09:00', False, '2027-01-05T09:30:00+09:00'),  # 일 20:00 → 화 09:30
        ('2027-01-04T10:00:00+09:00', False, '2027-01-05T09:30:00+09:00'),  # 월 10:00 → 화 09:30
    ]
    # 2026-12-31(목) 23:59 → 다음 날은 2027-01-01(금) 09:30
    for when, expect_within, expect_next in cases:
        st = helper_state(env, when)
        ok = (st['within'] is expect_within) and (st['withinNoArg'] is expect_within) and (st['next'] == expect_next)
        check('경계 %s → within=%s, next=%s' % (when[11:16] + ' ' + ['일', '월', '화', '수', '목', '금', '토'][datetime.fromisoformat(when).weekday()] if False else when, expect_within, expect_next), ok, st)

    # Date 인자를 직접 넘기는 경우
    st2 = json.loads(env.ctx.eval(
        'JSON.stringify({a:isWithinWorkHours_(new Date("2026-12-29T09:30:00+09:00")),'
        'b:isWithinWorkHours_(new Date("2026-12-29T17:30:00+09:00")),'
        'c:toIsoKst_(nextWorkHourStart_(new Date("2026-12-27T20:00:00+09:00"))),'
        'd:isWithinWorkHours_(new Date("2026-12-29T17:29:00+09:00"))})'))
    check('Date 인자 직접 전달: 화 09:30 true / 화 17:30 false / 화 17:29 true / 일 20:00 next=화 09:30',
          st2['a'] is True and st2['b'] is False and st2['d'] is True and st2['c'] == '2026-12-29T09:30:00+09:00', st2)

    # ---------------------------------------------------------------
    # 2. 준비: 관리자 2명(관리자 2명) + 교역자 A·B
    # ---------------------------------------------------------------
    set_kst(env, at('2026-12-29T10:00:00+09:00'))  # 화요일 10:00 (업무 시간)
    env.ctx.eval('__driveItem("folder", "인천성산교회 행정 파일 공용", ""); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_NAME", "정광연"); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_ROLE", "목사");')
    env.fn('firstSetup')
    info = json.loads(env.fn('showSetupInfo'))
    admin_token = info['adminInviteUrl'].split('#token=')[1]
    admin_sync = env.ok('sync', admin_token)
    admin_id = admin_sync['me']['id']
    check('관리자(정광연) sync: 업무 시간 안 → outsideWorkHours false', admin_sync.get('outsideWorkHours') is False and admin_sync.get('workHoursLabel') == LABEL, admin_sync.get('outsideWorkHours'))

    a = env.ok('member.add', admin_token, name='교역자A', role='전도사')['member']
    b = env.ok('member.add', admin_token, name='교역자B', role='간사')['member']
    senior = env.ok('member.add', admin_token, name='담임목사', role='담임목사', isAdmin=True)['member']
    ta, tb, ts = a['token'], b['token'], senior['token']
    ida, idb, ids = a['id'], b['id'], senior['id']
    check('두 번째 관리자(담임목사) 추가: isAdmin true·토큰 발급', senior['isAdmin'] is True and len(ts) >= 30, senior)

    sub_a = env.push.make_subscription('a')
    sub_b = env.push.make_subscription('b')
    sub_s = env.push.make_subscription('senior')
    env.ok('push.subscribe', ta, subscription=sub_a, ua='test')
    env.ok('push.subscribe', tb, subscription=sub_b, ua='test')
    env.ok('push.subscribe', ts, subscription=sub_s, ua='test')
    env.push.requests.clear()

    # 업무 시간 안: 관리자 지시 → A에게 즉시 push
    t1 = env.ok('task.create', admin_token, title='화요일 오전 지시', content='업무 시간 안 지시입니다.', targetIds=[ida])['taskId']
    check('업무 시간 안: 지시 → A에게 즉시 push', len([r for r in env.push.requests if r.get('ok')]) == 1, [r.get('error') for r in env.push.requests])
    sa = env.ok('sync', ta)
    check('업무 시간 안: A sync → 업무 보임·outsideWorkHours false',
          sa.get('outsideWorkHours') is False and any(t['id'] == t1 for t in sa['tasks']), sa.get('outsideWorkHours'))
    ga = env.ok('task.get', ta, taskId=t1)
    check('업무 시간 안: A task.get 열람(자동 확인)', ga['me']['myStatus'] == '확인')
    env.ok('task.status', ta, taskId=t1, status='진행중')

    # ---------------------------------------------------------------
    # 3. 비업무 시간 (화 19:00) — 일반 교역자 차단
    # ---------------------------------------------------------------
    set_kst(env, at('2026-12-29T19:00:00+09:00'))
    sa_off = env.ok('sync', ta)
    check('비업무 시간 A sync: 안내 메타 + 빈 목록 (업무·알림·교역자 비노출)',
          sa_off.get('outsideWorkHours') is True and sa_off.get('tasks') == [] and sa_off.get('notifications') == []
          and sa_off.get('members') == [] and sa_off.get('unreadNotif') == 0,
          {k: sa_off.get(k) for k in ('outsideWorkHours', 'tasks', 'notifications', 'members', 'unreadNotif')})
    check('비업무 시간 A sync: workHoursLabel·nextOpenAt(수 09:30) 안내',
          sa_off.get('workHoursLabel') == LABEL and sa_off.get('nextOpenAt') == '2026-12-30T09:30:00+09:00',
          (sa_off.get('workHoursLabel'), sa_off.get('nextOpenAt')))
    check('비업무 시간 A sync: 내 정보(me)는 유지·비관리자', sa_off['me']['id'] == ida and sa_off['me']['isAdmin'] is False)

    denied = {}
    for act, kwargs in [
        ('task.get', {'taskId': t1}),
        ('task.comment', {'taskId': t1, 'body': '몰래 댓글'}),
        ('task.status', {'taskId': t1, 'status': '완료'}),
        ('task.create', {'title': '몰래 지시', 'content': 'x', 'targetIds': [idb]}),
        ('task.nudge', {'taskId': t1}),
        ('task.archive', {'taskId': t1, 'archived': True}),
        ('task.delete', {'taskId': t1}),
    ]:
        out = env.call_raw(act, ta, **kwargs)
        denied[act] = out
        check('비업무 시간 A %s → OUTSIDE_WORK_HOURS 차단 + 안내 메타' % act,
              out['ok'] is False and out.get('code') == 'OUTSIDE_WORK_HOURS' and out.get('info', {}).get('nextOpenAt') == '2026-12-30T09:30:00+09:00',
              out)
    check('비업무 시간 차단 메시지: 업무 시간 안내 포함', '업무 시간이 아닙니다' in denied['task.get'].get('error', ''), denied['task.get'].get('error'))
    # 기존 업무가 그대로인지 (쓰기가 막혔으니 상태 변경 없음)
    check('비업무 시간 차단: t1 상태 그대로(진행중)', json.loads(env.ctx.eval('JSON.stringify(readTable_("TARGETS").filter(function(t){return t.taskId===' + json.dumps(t1) + ' && t.memberId===' + json.dumps(ida) + '}).map(function(t){return t.status;}))')) == ['진행중'])

    # 알림 설정·푸시 구독처럼 업무 내용이 아닌 요청은 허용
    mu = env.call_raw('me.update', ta, notify={'quietEnabled': True, 'quietStart': '22:00', 'quietEnd': '07:00', 'skipWorship': True, 'pushEnabled': True})
    check('비업무 시간 A me.update(알림 설정)는 허용', mu['ok'] is True, mu)
    ps = env.call_raw('push.subscribe', ta, subscription=sub_a, ua='test')
    check('비업무 시간 A push.subscribe는 허용', ps['ok'] is True, ps)
    pr = env.call_raw('notif.readAll', ta)
    check('비업무 시간 A notif.readAll은 허용(업무 데이터 없음)', pr['ok'] is True, pr)

    # ---------------------------------------------------------------
    # 4. 비업무 시간 — 관리자(관리자 2명)는 항상 가능
    # ---------------------------------------------------------------
    adm_off = env.ok('sync', admin_token)
    check('비업무 시간 관리자(정광연) sync: 전체 업무 열람·outsideWorkHours 안내값 true(차단 아님)',
          adm_off.get('outsideWorkHours') is True and any(t['id'] == t1 for t in adm_off['tasks']) and len(adm_off['members']) >= 3
          and adm_off.get('nextOpenAt') == '2026-12-30T09:30:00+09:00',
          (adm_off.get('outsideWorkHours'), len(adm_off.get('tasks', [])), adm_off.get('nextOpenAt')))
    t1_adm = env.ok('task.get', admin_token, taskId=t1)
    check('비업무 시간 관리자 task.get 열람', t1_adm['task']['id'] == t1)
    env.push.requests.clear()
    t2 = env.ok('task.create', admin_token, title='퇴근 후 저장한 지시', content='내일 업무 시간에 보일 지시입니다.', targetIds=[ida, idb])['taskId']
    check('비업무 시간 관리자 지시 작성: 저장 성공·즉시 push 0건', bool(t2) and len(env.push.requests) == 0, len(env.push.requests))
    rows2 = notif_rows(env, task_id=t2)
    check('비업무 시간 지시 알림: A·B 각각 pending, deliverAfter=다음 업무 시작(수 09:30)',
          len(rows2) == 2 and all(r['status'] == 'pending' and r['deliverAfter'] == '2026-12-30T09:30:00+09:00' and r['createdAt'] == '2026-12-29T19:00:00+09:00' for r in rows2),
          rows2)

    # 두 번째 관리자(담임목사)도 동일하게 전체 권한
    sen_off = env.ok('sync', ts)
    check('비업무 시간 두 번째 관리자(담임목사) sync: 전체 업무 열람',
          len(sen_off['tasks']) >= 2 and sen_off['me']['isAdmin'] is True and sen_off.get('outsideWorkHours') is True,
          (sen_off.get('outsideWorkHours'), len(sen_off.get('tasks', []))))
    check('두 번째 관리자 task.get 열람', env.call_raw('task.get', ts, taskId=t1)['ok'] is True)
    check('두 번째 관리자 task.comment 작성', env.call_raw('task.comment', ts, taskId=t1, body='담임목사 댓글')['ok'] is True)
    check('두 번째 관리자 task.status 변경', env.call_raw('task.status', ts, taskId=t1, status='완료', memberId=ida)['ok'] is True)
    t3 = env.call_raw('task.create', ts, title='담임목사가 퇴근 후 지시', content='내일 아침에 보입니다.', targetIds=[ida])
    check('두 번째 관리자 task.create(비업무 시간) 성공·대상 알림 대기', t3['ok'] is True and len(notif_rows(env, task_id=t3['data']['taskId'])) == 1
          and notif_rows(env, task_id=t3['data']['taskId'])[0]['status'] == 'pending', t3)
    t3 = t3['data']['taskId']
    check('두 번째 관리자도 업무 시간 밖엔 즉시 push 없음', len(env.push.requests) == 0, len(env.push.requests))

    # 관리자 본인 대상 알림은 비업무 시간에도 즉시 (업무 시간 19:00, 관리자 방해금지 22:00~07:00 아님)
    env.ctx.eval('notifyMembers_([%s], {type:"info", title:"관리자 알림", body:"즉시 발송", actorId:%s})' % (json.dumps(admin_id), json.dumps(ida)))
    adm_notifs = [r for r in env.push.requests if r.get('ok') and r['url'] == sub_s['endpoint']]
    # 관리자 id 의 구독은 없으므로 inapp 으로 기록 → 상태 확인
    adm_rows = [r for r in notif_rows(env, member_id=admin_id) if r['type'] == 'info']
    check('관리자 대상 알림은 비업무 시간에도 즉시 처리(inapp/sent)', len(adm_rows) == 1 and adm_rows[0]['status'] in ('sent', 'inapp') and adm_rows[0]['createdAt'] == '2026-12-29T19:00:00+09:00', adm_rows)
    env.push.requests.clear()

    # A 의 me.update 가 대기 알림을 업무 시간 밖에 몰래 발송하지 않는지
    env.ok('me.update', ta, notify={'quietEnabled': True, 'quietStart': '22:00', 'quietEnd': '07:00', 'skipWorship': True, 'pushEnabled': True})
    check('비업무 시간 A me.update 후에도 대기 알림은 pending 유지·push 0건',
          len(env.push.requests) == 0 and all(r['status'] == 'pending' for r in notif_rows(env, task_id=t2)), len(env.push.requests))

    # ---------------------------------------------------------------
    # 5. 5분 트리거(flushNotificationQueue) — 업무 시간 전엔 발송 안 함
    # ---------------------------------------------------------------
    set_kst(env, at('2026-12-29T19:05:00+09:00'))
    fl = json.loads(env.fn('flushNotificationQueue'))
    check('화 19:05 flush: 발송 0건 (대기 유지)', fl == 0 and len(env.push.requests) == 0, fl)
    set_kst(env, at('2026-12-29T23:59:00+09:00'))
    fl = json.loads(env.fn('flushNotificationQueue'))
    check('화 23:59 flush: 발송 0건', fl == 0 and len(env.push.requests) == 0, fl)
    set_kst(env, at('2026-12-30T09:29:00+09:00'))
    fl = json.loads(env.fn('flushNotificationQueue'))
    check('수 09:29 flush: 아직 업무 시간 전 → 발송 0건', fl == 0 and len(env.push.requests) == 0, fl)
    pending_before = [r for r in json.loads(env.ctx.eval('JSON.stringify(readTable_("NOTIFS"))')) if r['status'] == 'pending']
    check('수 09:29 시점: 교역자 대상 대기 알림 = 5건 (t2 A·B, t3 A, 담임목사 댓글·상태변경 알림 A)',
          len(pending_before) == 5 and all(r['deliverAfter'] == '2026-12-30T09:30:00+09:00' for r in pending_before),
          [(r['type'], r['memberId'], r['deliverAfter']) for r in pending_before])
    set_kst(env, at('2026-12-30T09:30:00+09:00'))
    fl = json.loads(env.fn('flushNotificationQueue'))
    sent_ok = [r for r in env.push.requests if r.get('ok')]
    check('수 09:30 flush: 대기 알림 일괄 발송(5건)', fl == 5 and len(sent_ok) == 5, (fl, len(sent_ok), [r.get('error') for r in env.push.requests]))
    payloads = [r.get('payload') for r in sent_ok]
    check('발송된 push payload: 퇴근 후 지시·담임목사 지시 제목 포함', any('퇴근 후 저장한 지시' in (p or {}).get('title', '') for p in payloads) and any('담임목사가 퇴근 후 지시' in (p or {}).get('title', '') for p in payloads), [p and p.get('title') for p in payloads])
    all_rows = json.loads(env.ctx.eval('JSON.stringify(readTable_("NOTIFS"))'))
    pending_ids = {r['id'] for r in pending_before}
    check('발송 후 NOTIFS 상태 sent', all(r['status'] == 'sent' for r in all_rows if r['id'] in pending_ids)
          and notif_rows(env, task_id=t3)[0]['status'] == 'sent', [(r['id'], r['status']) for r in all_rows if r['id'] in pending_ids])
    fl2 = json.loads(env.fn('flushNotificationQueue'))
    check('같은 시각 재실행 flush: 중복 발송 0건', fl2 == 0, fl2)

    sa_open = env.ok('sync', ta)
    check('수 09:30 A sync: 다시 업무 보임(3건)·outsideWorkHours false',
          sa_open.get('outsideWorkHours') is False and len(sa_open['tasks']) == 3 and sa_open['members'] != [],
          (sa_open.get('outsideWorkHours'), len(sa_open.get('tasks', []))))
    check('수 09:30 A task.get 열람 재개', env.call_raw('task.get', ta, taskId=t2)['ok'] is True)
    check('수 09:30 A task.comment 작성 재개', env.call_raw('task.comment', ta, taskId=t2, body='확인했습니다')['ok'] is True)
    env.push.requests.clear()

    # ---------------------------------------------------------------
    # 6. 월요일·주일 경계에서 API 동작
    # ---------------------------------------------------------------
    set_kst(env, at('2026-12-28T12:00:00+09:00'))  # 월요일 12:00
    mon_a = env.ok('sync', ta)
    check('월 12:00 A sync: 차단 + nextOpenAt=화 09:30', mon_a.get('outsideWorkHours') is True and mon_a.get('tasks') == [] and mon_a.get('nextOpenAt') == '2026-12-29T09:30:00+09:00', mon_a.get('nextOpenAt'))
    mon_adm = env.ok('sync', admin_token)
    check('월 12:00 관리자 sync: 정상 열람(+비업무 안내값)', mon_adm.get('outsideWorkHours') is True and len(mon_adm['tasks']) >= 2 and mon_adm.get('nextOpenAt') == '2026-12-29T09:30:00+09:00', mon_adm.get('nextOpenAt'))
    set_kst(env, at('2026-12-27T07:59:00+09:00'))  # 주일 07:59
    sun_a = env.ok('sync', ta)
    check('주일 07:59 A sync: 차단 + nextOpenAt=주일 08:00', sun_a.get('outsideWorkHours') is True and sun_a.get('nextOpenAt') == '2026-12-27T08:00:00+09:00', sun_a.get('nextOpenAt'))
    set_kst(env, at('2026-12-27T08:00:00+09:00'))  # 주일 08:00
    sun_a2 = env.ok('sync', ta)
    check('주일 08:00 A sync: 열림', sun_a2.get('outsideWorkHours') is False and len(sun_a2['tasks']) >= 2, sun_a2.get('outsideWorkHours'))
    set_kst(env, at('2026-12-27T20:00:00+09:00'))  # 주일 20:00
    sun_a3 = env.ok('sync', ta)
    check('주일 20:00 A sync: 차단 + nextOpenAt=화 09:30(월 건너뜀)', sun_a3.get('outsideWorkHours') is True and sun_a3.get('nextOpenAt') == '2026-12-29T09:30:00+09:00', sun_a3.get('nextOpenAt'))

    # ---------------------------------------------------------------
    # 7. 기존 방해금지(야간·예배) 설정과의 결합
    # ---------------------------------------------------------------
    # 7-1) 야간 방해금지(22:00~07:00) 중 비업무 시간에 만든 알림 → 더 늦은 쪽(다음 업무 시작 09:30)까지 대기
    set_kst(env, at('2026-12-29T23:00:00+09:00'))
    t4 = env.ok('task.create', admin_token, title='야간+비업무 결합', content='x', targetIds=[ida])['taskId']
    rows4 = notif_rows(env, task_id=t4)
    check('야간 방해금지+비업무: deliverAfter = max(07:00, 다음 업무 시작 09:30) = 수 09:30',
          len(rows4) == 1 and rows4[0]['status'] == 'pending' and rows4[0]['deliverAfter'] == '2026-12-30T09:30:00+09:00', rows4)
    set_kst(env, at('2026-12-30T06:50:00+09:00'))
    fl = json.loads(env.fn('flushNotificationQueue'))
    check('야간 방해금지가 끝나기 전·비업무 시간: flush 0건', fl == 0 and len(env.push.requests) == 0, fl)
    set_kst(env, at('2026-12-30T07:05:00+09:00'))
    fl = json.loads(env.fn('flushNotificationQueue'))
    check('야간 방해금지는 끝났지만 07:05는 비업무 시간: flush 0건 (대기 유지)', fl == 0 and len(env.push.requests) == 0, fl)
    set_kst(env, at('2026-12-30T09:30:00+09:00'))
    fl = json.loads(env.fn('flushNotificationQueue'))
    check('09:30 업무 시간 시작: 결합 대기 알림 발송 1건', fl == 1 and len([r for r in env.push.requests if r.get('ok')]) == 1, (fl, [r.get('error') for r in env.push.requests]))
    env.push.requests.clear()

    # 7-2) 업무 시간 안이라도 교역자 방해금지(예: 09:30~10:00)면 그때까지 대기 (기존 동작 유지)
    env.ok('me.update', ta, notify={'quietEnabled': True, 'quietStart': '09:30', 'quietEnd': '10:00', 'skipWorship': False, 'pushEnabled': True})
    set_kst(env, at('2026-12-30T09:40:00+09:00'))
    t5 = env.ok('task.create', admin_token, title='업무 시간+방해금지', content='x', targetIds=[ida])['taskId']
    rows5 = notif_rows(env, task_id=t5)
    check('업무 시간 안 개별 방해금지: 10:00까지 대기(2026-12-30T10:00:00+09:00)', len(rows5) == 1 and rows5[0]['status'] == 'pending' and rows5[0]['deliverAfter'] == '2026-12-30T10:00:00+09:00', rows5)
    fl = json.loads(env.fn('flushNotificationQueue'))
    check('09:40 방해금지 중 flush 0건', fl == 0 and len(env.push.requests) == 0, fl)
    set_kst(env, at('2026-12-30T10:00:00+09:00'))
    fl = json.loads(env.fn('flushNotificationQueue'))
    check('10:00 방해금지 해제 후 flush 발송 1건', fl == 1 and len([r for r in env.push.requests if r.get('ok')]) == 1, fl)
    env.push.requests.clear()

    # 7-3) 주일 예배 시간(기본 주일 낮예배 08:30~12:30) 중 지시 → 예배 끝 12:30까지 대기 (업무 시간 안)
    env.ok('me.update', ta, notify={'quietEnabled': False, 'quietStart': '22:00', 'quietEnd': '07:00', 'skipWorship': True, 'pushEnabled': True})
    set_kst(env, at('2026-12-27T09:00:00+09:00'))  # 주일 09:00 (업무 시간 안, 주일 낮예배 시간)
    t6 = env.ok('task.create', admin_token, title='주일 예배 중 지시', content='x', targetIds=[ida])['taskId']
    rows6 = notif_rows(env, task_id=t6)
    check('주일 예배 시간 억제 유지: deliverAfter=주일 12:30', len(rows6) == 1 and rows6[0]['status'] == 'pending' and rows6[0]['deliverAfter'] == '2026-12-27T12:30:00+09:00', rows6)
    fl = json.loads(env.fn('flushNotificationQueue'))
    check('주일 09:00 예배 시간 중 flush 0건', fl == 0 and len(env.push.requests) == 0, fl)
    set_kst(env, at('2026-12-27T12:30:00+09:00'))
    fl = json.loads(env.fn('flushNotificationQueue'))
    check('주일 12:30 예배 끝 → flush 발송 1건', fl == 1 and len([r for r in env.push.requests if r.get('ok')]) == 1, fl)

    passed = sum(1 for c in CHECKS if c['ok'])
    failed = len(CHECKS) - passed
    report = {'passed': passed, 'failed': failed, 'total': len(CHECKS), 'checks': CHECKS}
    (ROOT / 'tests' / 'workhours_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print('\n=== 업무 시간 검증: %d/%d 통과, 실패 %d ===' % (passed, len(CHECKS), failed))
    return 0 if failed == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
