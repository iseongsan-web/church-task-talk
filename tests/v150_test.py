#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v1.5.0 백엔드 검증 — 빠른 task.create(배치 쓰기·응답에 요약/상세 포함)·경량 sync(dataVersion)·토큰 비노출.

사용: python3 tests/v150_test.py
결과: tests/v150_report.json
"""
import json
import pathlib
import sys
from datetime import datetime, timedelta

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_tests as T  # noqa: E402

ROOT = HERE.parent
CHECKS = []
KST = T.KST


def check(name, cond, detail=''):
    CHECKS.append({'name': name, 'ok': bool(cond), 'detail': '' if cond else str(detail)})
    print(('  ✓ ' if cond else '  ✗ ') + name + ('' if cond else f'  [{str(detail)[:300]}]'))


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


def strip_volatile(d):
    d = json.loads(json.dumps(d))
    d.pop('serverTime', None)
    d.pop('addedSystem', None)
    return d


def main():
    env = T.Env()
    T.set_kst(env, datetime.fromisoformat('2026-12-29T10:00:00+09:00'))  # 화 10:00 (업무 시간, 방해금지 아님)
    env.ctx.eval('__driveItem("folder", "인천성산교회 행정 파일 공용", ""); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_NAME", "테스트관리자"); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_ROLE", "목사");')
    env.fn('firstSetup')
    info = json.loads(env.fn('showSetupInfo'))
    admin = info['adminInviteUrl'].split('#token=')[1]

    ping = env.call_raw('ping')
    check('ping: 버전 1.7.0(v1.5.0 기능 위에 누적)', ping['ok'] and ping['data']['version'] == '1.7.0', ping.get('data'))

    a = env.ok('member.add', admin, name='김은혜', role='전도사')['member']
    b = env.ok('member.add', admin, name='박준호', role='목사')['member']
    c = env.ok('member.add', admin, name='이서연', role='간사')['member']
    ida, idb, idc = a['id'], b['id'], c['id']
    ta, tb, tc = a['token'], b['token'], c['token']
    sub_a = env.push.make_subscription('a')
    env.ok('push.subscribe', ta, subscription=sub_a, ua='test-agent')
    env.ok('me.update', tc, notify={'quietEnabled': False, 'quietStart': '22:00', 'quietEnd': '07:00', 'skipWorship': False, 'pushEnabled': False})
    env.push.requests.clear()

    # ---------- 1. 배치 쓰기: task.create 시트 호출 절감 ----------
    env.ctx.eval('__env.sheetOps = {}')
    created = env.ok('task.create', admin, title='배치 쓰기 시험', content='대상 3명에게 한 번에 지시합니다.', targetIds=[ida, idb, idc])
    ops = json.loads(env.ctx.eval('JSON.stringify(__env.sheetOps)'))
    tid = created['taskId']
    check('task.create: 개별 appendRow 미사용(시트별 한 번에 setValues)', ops.get('appendRow', 0) == 0, ops)
    check('task.create: setValues 5회 이하(업무·대상자3·메시지·알림·알림상태)', ops.get('setValues', 99) <= 5, ops)
    check('task.create: 읽기도 8회 이하', ops.get('getValues', 99) <= 8, ops)
    check('task.create: 푸시 대상(A) 1명에게만 push 발송', len(env.push.requests) == 1 and env.push.requests[0].get('ok'), [r.get('error') for r in env.push.requests])

    rows = json.loads(env.ctx.eval('JSON.stringify(readTable_("NOTIFS").filter(function(n){return n.taskId===' + json.dumps(tid) + '}))'))
    by_member = {r['memberId']: r for r in rows}
    check('알림 3건 배치 기록: A=sent, B=inapp(구독 없음), C=muted(알림 끔)',
          len(rows) == 3 and by_member[ida]['status'] == 'sent' and by_member[idb]['status'] == 'inapp'
          and by_member[idc]['status'] == 'muted', [(r['memberId'], r['status'], r.get('channel')) for r in rows])
    check('알림 배치: inapp·muted 도 channel/sentAt 채워짐', by_member[idb].get('channel') == 'inapp' and bool(by_member[idb].get('sentAt'))
          and by_member[ida].get('channel') == 'webpush', [by_member[idb], by_member[ida]])

    targets = json.loads(env.ctx.eval('JSON.stringify(readTable_("TARGETS").filter(function(t){return t.taskId===' + json.dumps(tid) + '}))'))
    check('대상자 3명 배치 기록', len(targets) == 3 and all(t['status'] == '미확인' for t in targets), targets)

    # ---------- 2. task.create 응답: 요약(task)·상세(detail) ----------
    check('task.create 응답에 task·detail·dataVersion 포함', isinstance(created.get('task'), dict) and isinstance(created.get('detail'), dict) and bool(created.get('dataVersion')), sorted(created.keys()))
    check('응답 detail: 업무·대상자3·지시 말풍선 모양(task.get 과 동일)', created['detail']['task']['id'] == tid
          and len(created['detail']['targets']) == 3 and len(created['detail']['messages']) == 1
          and created['detail']['messages'][0]['kind'] == 'instruction' and created['detail']['me']['isAuthor'] is True, created['detail'])
    tg = env.ok('task.get', admin, taskId=tid)
    check('응답 detail == task.get 결과(작성자 기준)', strip_volatile(created['detail']) == strip_volatile(tg),
          (strip_volatile(created['detail']).get('task'), strip_volatile(tg).get('task')))
    syn = env.ok('sync', admin)
    s_task = [t for t in syn['tasks'] if t['id'] == tid][0]
    check('응답 task 요약 == sync 목록 항목', strip_volatile(created['task']) == strip_volatile(s_task),
          (created['task'].get('statusCounts'), s_task.get('statusCounts')))

    # ---------- 3. 토큰 비노출 ----------
    check('task.create 응답에 어떤 token 도 없음', token_paths(created) == [], token_paths(created))
    check('task.get 응답에 어떤 token 도 없음', token_paths(tg) == [], token_paths(tg))
    sa = env.ok('sync', ta)
    check('일반 교역자 sync: token 없음', token_paths(sa) == [], token_paths(sa))
    sadm = env.ok('sync', admin)
    admin_members_with_token = [m for m in sadm['members'] if m.get('token')]
    check('관리자 sync: 초대 링크용 token 은 관리자 응답에만 있음', len(admin_members_with_token) >= 3 and token_paths(sa) == [])
    check('member.add 응답 token 은 새로 만든 본인 것 하나뿐(관리자 요청)', token_paths(env.ok('member.add', admin, name='임시토큰', role='')) == ['.member.token'])

    # ---------- 4. 경량 sync (dataVersion) ----------
    sadm = env.ok('sync', admin)
    d1 = sadm.get('dataVersion')
    check('sync 응답에 dataVersion 포함', bool(d1), d1)
    same = env.ok('sync', admin, since=d1)
    check('변경 없음 + since == dataVersion → unchanged 만', same.get('unchanged') is True and 'tasks' not in same
          and same.get('dataVersion') == d1 and same.get('outsideWorkHours') is False and same.get('version') == '1.7.0', same)
    env.ctx.eval('_tableCache = {}; _ssCache = null; __env.sheetOps = {}')
    same2 = env.ok('sync', admin, since=d1)
    ops_unch = json.loads(env.ctx.eval('JSON.stringify(__env.sheetOps)'))
    check('unchanged sync 는 시트를 거의 읽지 않음(스냅샷 캐시·인증용 표 포함 1회 이하)', same2.get('unchanged') is True and ops_unch.get('getValues', 0) <= 1, ops_unch)
    # v1.6.0: CacheService 스냅샷 캐시 — 캐시가 비어 있는(콜드) 상태의 전체 sync 는 시트를 읽고, 데워진 뒤에는 캐시로 처리한다
    env.ctx.eval('_tableCache = {}; _ssCache = null; __env.sheetOps = {}; __env.cache = {}')
    env.ok('sync', admin)   # 비교: 콜드 캐시 전체 sync 는 여러 시트를 읽는다
    ops_full = json.loads(env.ctx.eval('JSON.stringify(__env.sheetOps)'))
    check('전체 sync 대비 unchanged 의 시트 읽기 수가 훨씬 적다(콜드 캐시 기준)', ops_unch.get('getValues', 0) < ops_full.get('getValues', 0) and ops_full.get('getValues', 0) >= 5, (ops_unch, ops_full))
    env.ctx.eval('_tableCache = {}; _ssCache = null; __env.sheetOps = {}')
    env.ok('sync', admin)   # 웜 캐시(스냅샷) 전체 sync 는 시트를 거의 읽지 않는다
    ops_warm = json.loads(env.ctx.eval('JSON.stringify(__env.sheetOps)'))
    check('스냅샷 캐시 웜 상태의 전체 sync 는 시트 읽기 0', ops_warm.get('getValues', 0) == 0, ops_warm)
    same_a = env.ok('sync', ta, since=d1)
    check('일반 교역자도 since == dataVersion → unchanged', same_a.get('unchanged') is True and 'tasks' not in same_a, same_a)

    env.ok('task.create', admin, title='버전 올림 시험', content='다음 sync 는 전체를 받아야 한다.', targetIds=[idb])
    sadm2 = env.ok('sync', admin)
    d2 = sadm2.get('dataVersion')
    check('쓰기(task.create) 뒤 dataVersion 증가', d2 and d2 != d1, (d1, d2))
    stale = env.ok('sync', admin, since=d1)
    check('since 가 오래됨 → 전체 sync(unchanged 아님)', not stale.get('unchanged') and len(stale.get('tasks', [])) >= 2 and stale.get('dataVersion') == d2, (stale.get('unchanged'), len(stale.get('tasks', []))))
    check('since == 새 버전 → 다시 unchanged', env.ok('sync', admin, since=d2).get('unchanged') is True)

    # task.get: 작성자는 읽음 변화 없음 → 버전 그대로 / 대상자가 처음 열면 확인 처리(addedSystem) → 버전 올라감
    env.ok('task.get', admin, taskId=tid)
    check('작성자 task.get(변화 없음)은 dataVersion 유지', env.ok('sync', admin, since=d2).get('unchanged') is True)
    ra = env.ok('task.get', ta, taskId=tid)
    d3 = env.ok('sync', admin, since=d2)
    check('대상자 첫 열람(미확인→확인) → dataVersion 올라가 전체 sync', ra.get('addedSystem') is True and not d3.get('unchanged') and d3.get('dataVersion') != d2, (ra.get('addedSystem'), d3.get('dataVersion'), d2))
    d3v = d3.get('dataVersion')
    env.ok('task.get', ta, taskId=tid)   # 이미 확인 상태 → 추가 변화 없음
    check('이미 확인한 대상자가 다시 열면 버전 유지', env.ok('sync', admin, since=d3v).get('unchanged') is True)

    # CacheService 가 비어도 ScriptProperties 로 같은 버전 유지
    env.ctx.eval('__env.cache = {}')
    check('CacheService 비어도 저장된 dataVersion 으로 unchanged', env.ok('sync', admin, since=d3v).get('unchanged') is True)

    # ---------- 5. 비업무 시간 차단 응답의 dataVersion 은 'blocked:' 표식(업무 시간 열린 첫 sync 는 전체) ----------
    T.set_kst(env, datetime.fromisoformat('2026-12-29T19:00:00+09:00'))  # 화 19:00 (업무 시간 밖)
    blocked = env.ok('sync', tb)
    check('비업무 시간 일반 교역자 sync: 차단 응답 dataVersion 은 blocked: 표식', blocked.get('outsideWorkHours') is True
          and str(blocked.get('dataVersion', '')).startswith('blocked:') and blocked.get('dataVersion') != d3v and blocked.get('tasks') == [],
          {k: blocked.get(k) for k in ('outsideWorkHours', 'dataVersion')})
    T.set_kst(env, datetime.fromisoformat('2026-12-30T09:30:00+09:00'))  # 수 09:30 (업무 시간 시작)
    reopen = env.ok('sync', tb, since=blocked.get('dataVersion'))
    check('업무 시간이 열린 뒤 차단 때 받은 표식으로 보내도 전체 sync(업무 목록 받음)', not reopen.get('unchanged') and reopen.get('outsideWorkHours') is False
          and any(t['id'] == tid for t in reopen.get('tasks', [])), (reopen.get('unchanged'), [t['id'] for t in reopen.get('tasks', [])]))

    # ---------- 6. 방해금지 대기 알림 + 트리거 발송 시 버전 올림 ----------
    T.set_kst(env, datetime.fromisoformat('2026-12-30T10:00:00+09:00'))
    env.ok('me.update', tb, notify={'quietEnabled': True, 'quietStart': '09:00', 'quietEnd': '11:00', 'skipWorship': False, 'pushEnabled': True})
    dv_before = env.ok('sync', admin).get('dataVersion')
    env.push.requests.clear()
    env.ok('task.create', admin, title='방해금지 대기 시험', content='대기 후 발송', targetIds=[idb])
    dv_after_create = env.ok('sync', admin).get('dataVersion')
    check('방해금지: B 알림은 pending·push 미발송', len(env.push.requests) == 0 and dv_after_create != dv_before)
    env.ctx.eval('(function(){var rows=readTable_("NOTIFS"); for(var i=0;i<rows.length;i++){ if(rows[i].type==="task" && rows[i].title.indexOf("방해금지 대기")>=0){ updateRow_("NOTIFS", rows[i]._row, {deliverAfter: "2000-01-01T00:00:00+09:00"}); } } '
                 'var ms=readTable_("MEMBERS"); for(var j=0;j<ms.length;j++){ if(ms[j].id===' + json.dumps(idb) + '){ updateRow_("MEMBERS", ms[j]._row, {notifyJson: JSON.stringify({quietEnabled:false,quietStart:"22:00",quietEnd:"07:00",skipWorship:false,pushEnabled:true})}); } } })()')
    n_sent = int(env.ctx.eval('flushNotificationQueue()'))
    dv_after_flush = env.ok('sync', admin).get('dataVersion')
    check('flushNotificationQueue 발송 시 dataVersion 올라감', n_sent >= 1 and dv_after_flush != dv_after_create, (n_sent, dv_after_flush, dv_after_create))

    # ---------- 7. 첨부(기존 인라인 경로) 도 detail·summary 에 바로 반영 ----------
    env.push.requests.clear()
    f = {'name': '안내문.txt', 'mime': 'text/plain', 'data': T.make_file('안내문.txt', '안녕'.encode('utf-8'))['data']}
    with_att = env.ok('task.create', admin, title='첨부 즉시 표시', content='첨부 확인', targetIds=[ida], attachments=[f])
    check('인라인 첨부 task.create: detail 말풍선에 첨부 1개·요약 hasAttachments',
          len(with_att['detail']['messages'][0]['attachments']) == 1 and with_att['detail']['messages'][0]['attachments'][0]['name'] == '안내문.txt'
          and with_att['task']['lastMessage']['hasAttachments'] is True, (with_att['detail']['messages'][0], with_att['task'].get('lastMessage')))
    check('첨부 task.create 응답에도 token 없음', token_paths(with_att) == [])

    passed = sum(1 for x in CHECKS if x['ok'])
    failed = [x for x in CHECKS if not x['ok']]
    out = {'total': len(CHECKS), 'passed': passed, 'failed': len(failed), 'checks': CHECKS}
    (HERE / 'v150_report.json').write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f"\n=== v1.5.0 백엔드 검증: {passed}/{len(CHECKS)} 통과, 실패 {len(failed)} ===")
    return 0 if not failed else 1


if __name__ == '__main__':
    sys.exit(main())
