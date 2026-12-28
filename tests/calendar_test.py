#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v1.6.0 일정(월간 달력) · 행정도우미 링크 백엔드 검증
① 행정도우미 주소 설정(adminHelperUrl 기본값·관리자 수정·검증·비관리자 FORBIDDEN)
② calendar.list — 연결 전/권한 예외/캘린더 없음 → connected:false 로 부드럽게(업무 마감 일정은 표시)
③ 연결됨 — CalendarApp 주요일정(기간·정렬·필드) + 5분 CacheService 캐시(재호출 없음)
④ 업무 마감일 병합 — 그 달·보관 제외·호출자 권한(관리자/작성자/대상자)만
⑤ 비업무 시간 차단·유동 근무·무락·읽기 전용·calendarId 관리자 전용 노출
사용: python3 tests/calendar_test.py / 결과: tests/calendar_report.json
"""
import json
import pathlib
import sys
from datetime import datetime, timedelta, timezone

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_tests as T  # noqa: E402

CHECKS = []
KST = timezone(timedelta(hours=9))
CAL_ID = 'c_9334207c24d6abe8a7bfdf25e53dba92bf387e39f7b3451d96959c5614712570@group.calendar.google.com'
HELPER = 'https://iseongsan-web.github.io/church-admin-helper/'


def check(name, cond, detail=''):
    CHECKS.append({'name': name, 'ok': bool(cond), 'detail': '' if cond else str(detail)[:500]})
    print(('  ✓ ' if cond else '  ✗ ') + name + ('' if cond else f'  [{str(detail)[:300]}]'))


def iso(dt_text):
    return datetime.fromisoformat(dt_text)


def ms(dt_text):
    return int(iso(dt_text).timestamp() * 1000)


def err_code(env, action, token=None, **args):
    out = env.call_raw(action, token, **args)
    return out.get('code') if not out.get('ok') else 'OK'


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
    tf1 = f1['token']

    # =================================================================
    # ① 행정도우미 주소 설정
    # =================================================================
    sy_admin = env.ok('sync', admin_token)
    sy_o1 = env.ok('sync', o1['token'])
    check('기본 설정: adminHelperUrl = 교회 행정 도우미 공개 주소(모든 사용자)',
          sy_admin['settings']['adminHelperUrl'] == HELPER and sy_o1['settings']['adminHelperUrl'] == HELPER,
          (sy_admin['settings'].get('adminHelperUrl'), sy_o1['settings'].get('adminHelperUrl')))
    check('settings 캘린더 ID: 관리자에게만 calendarId 기본값 노출·비관리자에게는 없음',
          sy_admin['settings'].get('calendarId') == CAL_ID and 'calendarId' not in sy_o1['settings'],
          (sy_admin['settings'].get('calendarId'), list(sy_o1['settings'].keys())))
    upd = env.ok('settings.update', admin_token, adminHelperUrl='https://iseongsan-web.github.io/church-admin-helper/?from=task')
    check('관리자 adminHelperUrl 수정 → publicSettings 반영', upd['settings']['adminHelperUrl'].endswith('?from=task'), upd['settings'].get('adminHelperUrl'))
    check('비관리자 settings.update → FORBIDDEN', err_code(env, 'settings.update', o1['token'], adminHelperUrl='https://evil.example') == 'FORBIDDEN')
    check('잘못된 행정도우미 주소(javascript:) → BAD_REQUEST',
          err_code(env, 'settings.update', admin_token, adminHelperUrl='javascript:alert(1)') == 'BAD_REQUEST')
    back = env.ok('settings.update', admin_token, adminHelperUrl='')
    check('행정도우미 주소 비움 → 기본값으로 복귀', back['settings']['adminHelperUrl'] == HELPER, back['settings'].get('adminHelperUrl'))
    env.ok('settings.update', admin_token, adminHelperUrl=HELPER)
    check('비관리자 sync settings 에도 바뀐 adminHelperUrl 반영(캘린더 ID 는 미노출)',
          env.ok('sync', o1['token'])['settings']['adminHelperUrl'] == HELPER and 'calendarId' not in env.ok('sync', o1['token'])['settings'])

    # =================================================================
    # ② 업무 마감일 데이터 준비
    # =================================================================
    t_dec1 = env.ok('task.create', admin_token, title='송구영신 예배 준비', content='준비', targetIds=[p1['id']], dueDate='2026-12-31', category='pastor')['taskId']
    t_dec2 = env.ok('task.create', admin_token, title='주보 접기', content='접기', targetIds=[o1['id']], dueDate='2026-12-28', category='office')['taskId']
    t_jan = env.ok('task.create', admin_token, title='신년 감사주일 준비', content='1월', targetIds=[p1['id']], dueDate='2027-01-03')['taskId']
    t_none = env.ok('task.create', admin_token, title='마감일 없는 업무', content='없음', targetIds=[p1['id']])['taskId']
    t_arch = env.ok('task.create', admin_token, title='보관할 업무', content='보관', targetIds=[p1['id']], dueDate='2026-12-30')['taskId']
    env.ok('task.archive', admin_token, taskId=t_arch, archived=True)

    # =================================================================
    # ③ 연결 전/예외 — connected:false 로 부드럽게, 업무 마감 일정은 표시
    # =================================================================
    cal0 = env.ok('calendar.list', admin_token, year=2026, month=12)
    check('연결 전(모의 캘린더 없음): ok·connected:false·events []·calendarNote 안내',
          cal0['connected'] is False and cal0['events'] == [] and '업무 마감 일정만' in (cal0.get('calendarNote') or '')
          and cal0['year'] == 2026 and cal0['month'] == 12 and cal0['ym'] == '2026-12', cal0)
    check('기간: 2026-12-01 00:00 KST ~ 2027-01-01 00:00 KST',
          cal0['rangeStart'] == '2026-12-01T00:00:00+09:00' and cal0['rangeEnd'] == '2027-01-01T00:00:00+09:00',
          (cal0['rangeStart'], cal0['rangeEnd']))
    task_ids = [t['id'] for t in cal0['tasks']]
    check('업무 마감일(관리자): 12월 2건만(1월·마감일 없음·보관 제외) — dueDate 오름차순',
          task_ids == [t_dec2, t_dec1], [(t['id'], t['title'], t['dueDate']) for t in cal0['tasks']])
    check('업무 카드 필드: 제목·dueDate·분류·지시자·대상/완료 집계',
          cal0['tasks'][0]['title'] == '주보 접기' and cal0['tasks'][0]['categoryLabel'] == '사무직원'
          and cal0['tasks'][0]['createdByName'] == '정광연' and cal0['tasks'][0]['total'] == 1
          and cal0['tasks'][0]['my']['isAuthor'] is True, cal0['tasks'][0])

    # 권한 예외 모의(CalendarApp 이 권한 오류를 던져도 응답은 ok)
    env.ctx.eval('__env.calendarThrow = true;')
    out_exc = env.call_raw('calendar.list', admin_token, year=2026, month=12)
    cal_exc = out_exc.get('data') or {}
    check('Calendar 권한 예외(throws) → 던지지 않고 ok·connected:false·업무 마감 일정 유지',
          out_exc.get('ok') is True and cal_exc.get('connected') is False, out_exc)
    check('권한 예외에도 connected:false·calendarNote·tasks 2건',
          cal_exc.get('connected') is False and bool(cal_exc.get('calendarNote')) and [t['id'] for t in cal_exc.get('tasks', [])] == [t_dec2, t_dec1], cal_exc)
    env.ctx.eval('__env.calendarThrow = false;')

    # =================================================================
    # ④ 연결됨 — CalendarApp 주요일정 + 5분 캐시
    # =================================================================
    env.ctx.eval('(function(){ __calendarAdd(%s, {id:"ev1", title:"성탄 감사예배", startMs:%d, endMs:%d, allDay:true, location:"본당", description:"성탄 감사예배 안내"}); '
                 '__calendarAdd(%s, {id:"ev2", title:"송구영신예배", startMs:%d, endMs:%d, allDay:false, location:"본당"}); '
                 '__calendarAdd(%s, {id:"ev3", title:"다음 달 기도회", startMs:%d, endMs:%d, allDay:false}); '
                 '__env.calendarCalls = 0; })()' % (
                     json.dumps(CAL_ID), ms('2026-12-25T00:00:00+09:00'), ms('2026-12-26T00:00:00+09:00'),
                     json.dumps(CAL_ID), ms('2026-12-31T22:00:00+09:00'), ms('2026-12-31T23:59:00+09:00'),
                     json.dumps(CAL_ID), ms('2027-01-05T19:00:00+09:00'), ms('2027-01-05T21:00:00+09:00')))
    # 이전 실패 캐시(60초)가 있을 수 있으니 캐시를 비운다(실제로는 시계가 흘러 만료됨)
    env.ctx.eval('__env.cache = {};')
    cal1 = env.ok('calendar.list', admin_token, year=2026, month=12)
    check('연결됨: connected:true·calendarNote 없음·12월 일정 2개(1월 제외)·시작 시각 순',
          cal1['connected'] is True and not cal1.get('calendarNote') and [e['title'] for e in cal1['events']] == ['성탄 감사예배', '송구영신예배'],
          cal1.get('events'))
    ev1 = cal1['events'][0] if cal1['events'] else {}
    ev2 = cal1['events'][1] if len(cal1['events']) > 1 else {}
    check('일정 필드: 제목·시작/종료 ISO KST·종일·장소·설명',
          ev1.get('title') == '성탄 감사예배' and ev1.get('start') == '2026-12-25T00:00:00+09:00' and ev1.get('allDay') is True
          and ev1.get('location') == '본당' and ev1.get('description') == '성탄 감사예배 안내'
          and ev2.get('start') == '2026-12-31T22:00:00+09:00' and ev2.get('allDay') is False, (ev1, ev2))
    calls_after_first = int(env.ctx.eval('__env.calendarCalls'))
    cal1b = env.ok('calendar.list', admin_token, year=2026, month=12)
    calls_after_second = int(env.ctx.eval('__env.calendarCalls'))
    check('5분 CacheService 캐시: 같은 달 두 번째 요청은 CalendarApp 재호출 없음·같은 일정',
          calls_after_first == 1 and calls_after_second == 1 and [e['title'] for e in cal1b['events']] == ['성탄 감사예배', '송구영신예배'],
          (calls_after_first, calls_after_second))
    cal_jan = env.ok('calendar.list', admin_token, year=2027, month=1)
    check('다른 달(2027-01): 별도 캐시 키로 일정 1개·업무 마감 1건(신년 감사주일)',
          [e['title'] for e in cal_jan['events']] == ['다음 달 기도회'] and [t['id'] for t in cal_jan['tasks']] == [t_jan], cal_jan)

    # =================================================================
    # ⑤ 업무 마감일 권한 필터 — 호출자가 볼 수 있는 업무만
    # =================================================================
    cal_p1 = env.ok('calendar.list', p1['token'], year=2026, month=12)
    check('교역자(이교역) 12월: 자기가 대상인 업무 1건(송구영신)만 — 김사무 업무 제외',
          [t['id'] for t in cal_p1['tasks']] == [t_dec1] and cal_p1['tasks'][0]['my']['isTarget'] is True, cal_p1['tasks'])
    cal_o1 = env.ok('calendar.list', o1['token'], year=2026, month=12)
    check('사무직원(김사무) 12월: 자기가 대상인 업무 1건(주보 접기)만',
          [t['id'] for t in cal_o1['tasks']] == [t_dec2], cal_o1['tasks'])
    cal_f1 = env.ok('calendar.list', tf1, year=2026, month=12)
    check('관리직원(최관리) 12월: 관련 업무 0건(업무 마감은 보이되 권한 있는 것만)',
          cal_f1['tasks'] == [], cal_f1['tasks'])
    check('비관리자 calendar.list 응답에는 calendarId 없음', 'calendarId' not in cal_o1 and 'calendarId' in cal1, list(cal_o1.keys()))
    check('연결됨 상태도 비관리자에게 똑같이 주요일정 표시(연동은 서버 캘린더 기준)',
          cal_o1['connected'] is True and [e['title'] for e in cal_o1['events']] == ['성탄 감사예배', '송구영신예배'], cal_o1.get('events'))

    # 기본 연월(요청 생략 시 지금 KST 달)
    cal_def = env.ok('calendar.list', p1['token'])
    check('year/month 생략 → 서버 KST 현재 달(2026-12)', cal_def['year'] == 2026 and cal_def['month'] == 12, (cal_def['year'], cal_def['month']))

    # =================================================================
    # ⑥ 비업무 시간·유동 근무·무락·읽기 전용
    # =================================================================
    T.set_kst(env, iso('2026-12-29T19:00:00+09:00'))
    check('비업무 시간 비예외(김사무) calendar.list → OUTSIDE_WORK_HOURS',
          err_code(env, 'calendar.list', o1['token'], year=2026, month=12) == 'OUTSIDE_WORK_HOURS')
    check('비업무 시간 유동(최관리)·관리자 calendar.list 허용',
          env.ok('calendar.list', tf1, year=2026, month=12)['connected'] is True
          and env.ok('calendar.list', admin_token, year=2026, month=12)['connected'] is True)
    T.set_kst(env, iso('2026-12-29T10:00:00+09:00'))

    env.ctx.eval('__env.lockEvents = []; __env.sheetOps = {};')
    env.ok('calendar.list', admin_token, year=2026, month=12)
    events_l = json.loads(env.ctx.eval('JSON.stringify(__env.lockEvents)'))
    ops = json.loads(env.ctx.eval('JSON.stringify(__env.sheetOps)'))
    check('calendar.list: 락 없음·시트 쓰기 0(읽기 전용)',
          events_l == [] and not any(k in ops for k in ('setValues', 'appendRow', 'setValue', 'deleteRow')), (events_l, ops))

    # calendarId 설정 변경 → 다른 캘린더(없음) → connected:false
    env.ok('settings.update', admin_token, calendarId='another-calendar@group.calendar.google.com')
    cal_other = env.ok('calendar.list', admin_token, year=2026, month=12)
    check('관리자 calendarId 변경 → 그 캘린더 없음 → connected:false·업무 마감 일정은 그대로',
          cal_other['connected'] is False and [t['id'] for t in cal_other['tasks']] == [t_dec2, t_dec1], cal_other)
    # calendarId 비움 → 연동 끔
    env.ok('settings.update', admin_token, calendarId='')
    cal_off = env.ok('calendar.list', admin_token, year=2026, month=12)
    check('calendarId 비움 → calendarConfigured:false·connected:false', cal_off['calendarConfigured'] is False and cal_off['connected'] is False, cal_off)
    # 원복
    env.ok('settings.update', admin_token, calendarId=CAL_ID)
    env.ctx.eval('__env.cache = {};')
    cal_back = env.ok('calendar.list', admin_token, year=2026, month=12)
    check('calendarId 원복 → 다시 connected:true', cal_back['connected'] is True, cal_back.get('connected'))

    passed = sum(1 for c in CHECKS if c['ok'])
    failed = len(CHECKS) - passed
    report = {'passed': passed, 'failed': failed, 'total': len(CHECKS), 'checks': CHECKS}
    (HERE / 'calendar_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'\n=== 일정·행정도우미 백엔드 검증: {passed}/{len(CHECKS)} 통과, 실패 {failed} ===')
    return 0 if failed == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
