#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""직군(교역자·사무직원·관리직원)과 업무 분류 검증 — v1.2.0

 · 멤버 추가·수정의 직군(group): pastor·office·facility, 한글 이름 허용, 기본값 교역자
 · 기존 데이터 호환: group 열이 없던 시트(9열)·빈 group 값 → 자동으로 교역자(pastor)
 · 업무 분류(category): 교역자·사무직원·관리직원·공통, 생략하면 대상자 직군에서 자동 결정
 · 목록·상세 응답의 category/categoryLabel, targetList 의 group/groupLabel
 · 업무 시간 제한은 직군과 무관하게 일반(non-admin) 교역자·사무직원·관리직원 모두에 적용

사용: python3 tests/groups_test.py
결과: tests/groups_report.json
"""
import json
import pathlib
import sys
from datetime import datetime

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tests'))
from run_tests import Env, check, CHECKS, set_kst  # noqa: E402

LABEL = '화~토 09:30~17:30 · 주일 08:00~20:00 (월요일 휴무)'


def at(s):
    return datetime.fromisoformat(s)


def notif_for(env, task_id):
    return json.loads(env.ctx.eval(
        'JSON.stringify(readTable_("NOTIFS").filter(function(n){return String(n.taskId)===%s;}))' % json.dumps(task_id)))


def main():
    env = Env()
    set_kst(env, at('2026-12-29T10:00:00+09:00'))  # 화 10:00 (업무 시간)
    env.ctx.eval('__driveItem("folder", "인천성산교회 행정 파일 공용", ""); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_NAME", "정광연"); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_ROLE", "목사");')
    env.fn('firstSetup')
    info = json.loads(env.fn('showSetupInfo'))
    admin_token = info['adminInviteUrl'].split('#token=')[1]
    adm = env.ok('sync', admin_token)
    admin_id = adm['me']['id']
    check('firstSetup 관리자: 직군 기본값 교역자(pastor)·label',
          adm['me'].get('group') == 'pastor' and adm['me'].get('groupLabel') == '교역자', adm['me'])

    # ---------- 1. 멤버 추가: 직군별 ----------
    o1 = env.ok('member.add', admin_token, name='사무A', role='권사', group='office')['member']
    o2 = env.ok('member.add', admin_token, name='사무B', role='사무직원', group='사무직원')['member']
    f1 = env.ok('member.add', admin_token, name='관리A', role='권사', group='facility')['member']
    f2 = env.ok('member.add', admin_token, name='관리B', role='관리직원', group='관리직원')['member']
    p1 = env.ok('member.add', admin_token, name='교역A', role='전도사')['member']  # group 생략 → 교역자
    p2 = env.ok('member.add', admin_token, name='교역B', role='목사', group='pastor')['member']
    check('멤버 추가: 사무직원(office)·한글 직군 이름 허용',
          o1['group'] == 'office' and o1['groupLabel'] == '사무직원' and o2['group'] == 'office', (o1, o2))
    check('멤버 추가: 관리직원(facility)·한글 직군 이름 허용',
          f1['group'] == 'facility' and f1['groupLabel'] == '관리직원' and f2['group'] == 'facility', (f1, f2))
    check('멤버 추가: 직군 생략 시 교역자 기본값', p1['group'] == 'pastor' and p1['groupLabel'] == '교역자', p1)
    check('멤버 추가: isAdmin 기본 N(일반)', o1['isAdmin'] is False and f1['isAdmin'] is False and p1['isAdmin'] is False)
    bad = env.call_raw('member.add', admin_token, name='잘못', role='권사', group='기타팀')
    check('멤버 추가: 알 수 없는 직군 → BAD_REQUEST', bad['ok'] is False and bad['code'] == 'BAD_REQUEST' and '직군' in bad['error'], bad)

    # ---------- 2. 멤버 수정: 직군 변경·검증 ----------
    upd = env.ok('member.update', admin_token, memberId=o1['id'], group='facility')['member']
    check('멤버 수정: 직군 office → facility', upd['group'] == 'facility' and upd['groupLabel'] == '관리직원', upd)
    env.ok('member.update', admin_token, memberId=o1['id'], group='office')  # 원복
    bad2 = env.call_raw('member.update', admin_token, memberId=o1['id'], group='알수없음')
    check('멤버 수정: 잘못된 직군 → BAD_REQUEST', bad2['ok'] is False and bad2['code'] == 'BAD_REQUEST', bad2)
    bad3 = env.call_raw('member.update', admin_token, memberId=o1['id'], group='')
    check('멤버 수정: 빈 직군 → BAD_REQUEST(교역자로 임의 변경 안 함)', bad3['ok'] is False and bad3['code'] == 'BAD_REQUEST', bad3)
    keep = env.ok('member.update', admin_token, memberId=o2['id'], name='사무B2', role='권사')['member']
    check('멤버 수정: group 미전달 시 기존 직군 유지', keep['group'] == 'office' and keep['name'] == '사무B2', keep)
    # 이름·직분 수정 뒤에도 사무직원 직군 유지 확인용 원복
    env.ok('member.update', admin_token, memberId=o2['id'], name='사무B')

    # ---------- 3. 기존 데이터 호환 ----------
    # (a) group 값이 빈 기존 행 → 교역자
    env.ctx.eval('(function(){var rows=readTable_("MEMBERS"); updateRow_("MEMBERS", rows[0]._row, {group:""}); '
                 'var r1=readTable_("MEMBERS")[1]; })()')
    env.ctx.eval('invalidate_("MEMBERS")')
    adm2 = env.ok('sync', admin_token)
    check('호환: 관리자 group 빈 값 → 교역자(pastor)', adm2['me']['group'] == 'pastor', adm2['me'])

    # (b) group 열이 없던 9열 시트 → 머리글 자동 추가, 데이터 그대로
    before_names = [m['name'] for m in adm2['members']]
    env.ctx.eval('(function(){var sh=__env.dbs["db_1"].getSheetByName("교역자"); '
                 'sh.rows = sh.rows.map(function(r){ return r.slice(0,9); }); })()')
    env.ctx.eval('invalidate_("MEMBERS")')
    adm3 = env.ok('sync', admin_token)
    hdr = json.loads(env.ctx.eval('JSON.stringify(__env.dbs["db_1"].getSheetByName("교역자").rows[0])'))
    check('호환: 9열 기존 시트에 group 머리글 자동 추가', hdr[9] == 'group' and hdr[:2] == ['id', 'token'], hdr)
    check('호환: 열 추가 뒤에도 기존 멤버 전원 교역자로 조회·데이터 보존',
          [m['name'] for m in adm3['members']] == before_names and all(m['group'] == 'pastor' for m in adm3['members']),
          [(m['name'], m['group']) for m in adm3['members']])
    # 이후 새 멤버 추가·기존 멤버 수정 정상 동작
    f3 = env.ok('member.add', admin_token, name='관리C', role='권사', group='facility')['member']
    check('호환: 열 추가 후 새 멤버(관리직원) 저장·조회', f3['group'] == 'facility', f3)
    env.ok('member.update', admin_token, memberId=f3['id'], group='facility')
    # 기존 6명 직군 복원(group 열이 지워졌으므로 다시 지정)
    env.ok('member.update', admin_token, memberId=o1['id'], group='office')
    env.ok('member.update', admin_token, memberId=o2['id'], group='office')
    env.ok('member.update', admin_token, memberId=f1['id'], group='facility')
    env.ok('member.update', admin_token, memberId=f2['id'], group='facility')
    env.ok('member.update', admin_token, memberId=admin_id, group='pastor')

    # ---------- 4. 동기화 응답의 직군 ----------
    so = env.ok('sync', o1['token'])
    check('일반 사무직원 sync: me.group=office, members 에 직군 포함',
          so['me']['group'] == 'office' and all('group' in m for m in so['members'])
          and any(m['name'] == '관리A' and m['group'] == 'facility' for m in so['members']),
          (so['me'], so['members'][:2]))
    sf = env.ok('sync', f1['token'])
    check('일반 관리직원 sync: me.group=facility', sf['me']['group'] == 'facility' and sf['me']['groupLabel'] == '관리직원', sf['me'])

    # ---------- 5. 업무 분류 ----------
    t_office = env.ok('task.create', admin_token, title='사무 업무 자동 분류', content='사무직원 두 명', targetIds=[o1['id'], o2['id']])
    check('업무 생성: 분류 생략 + 사무직원 대상 → office 자동',
          t_office['category'] == 'office' and t_office['categoryLabel'] == '사무직원', t_office)
    t_fac = env.ok('task.create', admin_token, title='관리 업무', content='관리직원 두 명', targetIds=[f1['id'], f2['id']], category='facility')
    check('업무 생성: category facility', t_fac['category'] == 'facility' and t_fac['categoryLabel'] == '관리직원', t_fac)
    t_pas = env.ok('task.create', admin_token, title='교역자 업무', content='교역자들', targetIds=[p1['id'], p2['id']], category='pastor')
    check('업무 생성: category pastor', t_pas['category'] == 'pastor' and t_pas['categoryLabel'] == '교역자', t_pas)
    t_common = env.ok('task.create', admin_token, title='공통 업무', content='사무·관리 함께', targetIds=[o1['id'], f1['id']], category='공통')
    check('업무 생성: category 한글 공통 → common', t_common['category'] == 'common' and t_common['categoryLabel'] == '공통', t_common)
    t_mixed_auto = env.ok('task.create', admin_token, title='섞인 대상 자동', content='교역·관리', targetIds=[p1['id'], f1['id']])
    check('업무 생성: 분류 생략 + 서로 다른 직군 → common', t_mixed_auto['category'] == 'common', t_mixed_auto)
    t_manual = env.ok('task.create', admin_token, title='수동 분류 우선', content='대상 사무직원, 분류 관리직원', targetIds=[o2['id']], category='facility')
    check('업무 생성: 명시한 분류가 대상자 자동 분류보다 우선', t_manual['category'] == 'facility', t_manual)
    t_invalid = env.ok('task.create', admin_token, title='알 수 없는 분류', content='자동으로 보정', targetIds=[o2['id']], category='xyz')
    check('업무 생성: 알 수 없는 분류 값 → 대상자 직군(office)으로 보정', t_invalid['category'] == 'office', t_invalid)
    bad_t = env.call_raw('task.create', admin_token, title='대상 없음', content='없음', targetIds=[])
    check('업무 생성: 대상 없음 오류 문구가 교역자·직원 기준', bad_t['ok'] is False and '교역자·직원' in bad_t['error'], bad_t)

    # ---------- 6. 목록·상세 응답 ----------
    sa = env.ok('sync', admin_token)
    by_title = {t['title']: t for t in sa['tasks']}
    check('sync 목록: 각 업무 category·categoryLabel 포함',
          all('category' in t and 'categoryLabel' in t for t in sa['tasks'])
          and by_title['사무 업무 자동 분류']['category'] == 'office'
          and by_title['공통 업무']['category'] == 'common',
          [(t['title'], t.get('category')) for t in sa['tasks']])
    tl = by_title['공통 업무']['targets']
    check('sync 목록 대상자: group·groupLabel 포함',
          any(x['name'] == '사무A' and x['group'] == 'office' and x['groupLabel'] == '사무직원' for x in tl)
          and any(x['name'] == '관리A' and x['group'] == 'facility' and x['groupLabel'] == '관리직원' for x in tl), tl)
    gd = env.ok('task.get', o1['token'], taskId=t_office['taskId'])
    check('task.get: 업무 category·대상자 group 반환',
          gd['task']['category'] == 'office' and gd['task']['categoryLabel'] == '사무직원'
          and all('group' in x for x in gd['targets']), (gd['task'], gd['targets']))
    sg = env.ok('task.get', f1['token'], taskId=t_fac['taskId'])
    check('관리직원 토큰: 배정된 관리직원 업무 열람(확인 처리)', sg['me']['myStatus'] == '확인' and sg['task']['category'] == 'facility', sg['me'])
    # 다른 직군 업무는 목록에 노출되지 않음(대상자 아님)
    fo_titles = [t['title'] for t in env.ok('sync', f1['token'])['tasks']]
    check('관리직원 목록: 본인이 대상인 업무만(사무 전용 업무 비노출)',
          '관리 업무' in fo_titles and '공통 업무' in fo_titles and '사무 업무 자동 분류' not in fo_titles and '교역자 업무' not in fo_titles, fo_titles)

    # ---------- 7. 권한(직군과 무관) ----------
    forb = env.call_raw('member.add', o1['token'], name='권한없음', role='권사', group='office')
    check('권한: 사무직원은 멤버 추가 불가(FORBIDDEN)', forb['ok'] is False and forb['code'] == 'FORBIDDEN', forb)
    forb2 = env.call_raw('task.status', f1['token'], taskId=t_office['taskId'], status='완료', memberId=o1['id'])
    check('권한: 관리직원은 다른 직원 상태 변경 불가(FORBIDDEN)', forb2['ok'] is False and forb2['code'] == 'FORBIDDEN', forb2)
    # 관리자(교역자)는 직군 무관 전체 조회·관리
    check('관리자: 모든 직군의 업무·멤버 조회', len(sa['tasks']) >= 7 and len(sa['members']) == 8, (len(sa['tasks']), len(sa['members'])))

    # ---------- 8. 업무 시간 제한 — 사무직원은 공통, 관리직원(관리권사)은 기본 유동 근무(v1.6.0) ----------
    set_kst(env, at('2026-12-29T19:00:00+09:00'))  # 화 19:00 (비업무 시간)
    bo = env.ok('sync', o1['token'])
    check('비업무 시간 사무직원 sync: 안내 메타 + 빈 목록',
          bo.get('outsideWorkHours') is True and bo.get('workHoursLabel') == LABEL and bo['tasks'] == [] and bo['members'] == [] and bo['notifications'] == [] and bo.get('group') is None,
          (bo.get('outsideWorkHours'), len(bo['tasks'])))
    bf = env.ok('sync', f1['token'])
    check('비업무 시간 관리직원(기본 유동 근무) sync: 예외로 업무 열람(me.flexHours=true)',
          bf['me'].get('flexHours') is True and any(t['id'] == t_fac['taskId'] for t in bf['tasks']), (bf['me'].get('flexHours'), len(bf['tasks'])))
    go = env.call_raw('task.get', o1['token'], taskId=t_office['taskId'])
    check('비업무 시간 사무직원 task.get: OUTSIDE_WORK_HOURS + info',
          go['ok'] is False and go['code'] == 'OUTSIDE_WORK_HOURS' and go.get('info', {}).get('outsideWorkHours') is True
          and go['info'].get('nextOpenAt') == '2026-12-30T09:30:00+09:00', go)
    cf_office = env.call_raw('task.comment', o1['token'], taskId=t_office['taskId'], body='야간 댓글')
    check('비업무 시간 사무직원 댓글: OUTSIDE_WORK_HOURS', cf_office['ok'] is False and cf_office['code'] == 'OUTSIDE_WORK_HOURS', cf_office)
    cf = env.call_raw('task.comment', f1['token'], taskId=t_fac['taskId'], body='야간 댓글(유동 근무)')
    check('비업무 시간 관리직원(기본 유동) 댓글: 허용', cf['ok'] is True, cf)
    # 설정 facilityFlexHours='N' → 관리직원도 공통 시간 적용
    env.ok('settings.update', admin_token, facilityFlexHours='N')
    bf_off = env.ok('sync', f1['token'])
    check('facilityFlexHours=N: 비업무 시간 관리직원 sync 차단 + group:null',
          bf_off.get('outsideWorkHours') is True and bf_off['tasks'] == [] and bf_off['me'].get('flexHours') is False and bf_off.get('group') is None,
          (bf_off.get('outsideWorkHours'), len(bf_off['tasks']), bf_off['me'].get('flexHours')))
    cf_off = env.call_raw('task.comment', f1['token'], taskId=t_fac['taskId'], body='야간 댓글2')
    check('facilityFlexHours=N: 비업무 시간 관리직원 댓글 OUTSIDE_WORK_HOURS', cf_off['ok'] is False and cf_off['code'] == 'OUTSIDE_WORK_HOURS', cf_off)
    env.ok('member.update', admin_token, memberId=f1['id'], flexHours='Y')  # 개별 유동 재정의
    bf_ind = env.ok('sync', f1['token'])
    check('facilityFlexHours=N 이어도 멤버 flexHours=Y 개인 예외는 업무 열람', bf_ind['me'].get('flexHours') is True and len(bf_ind['tasks']) >= 1, (bf_ind['me'].get('flexHours'), len(bf_ind['tasks'])))
    env.ok('member.update', admin_token, memberId=f1['id'], flexHours='')
    env.ok('settings.update', admin_token, facilityFlexHours='Y')
    cc = env.call_raw('task.create', o1['token'], title='야간 작성', content='안 됨', targetIds=[f1['id']])
    check('비업무 시간 사무직원 업무 작성: OUTSIDE_WORK_HOURS', cc['ok'] is False and cc['code'] == 'OUTSIDE_WORK_HOURS', cc)
    # 관리자는 비업무 시간에도 작성 가능 + 알림은 업무 시간까지 보류
    tn = env.ok('task.create', admin_token, title='야간 지시(관리자)', content='내일 아침에 보이게', targetIds=[o1['id']], category='office')
    ns = notif_for(env, tn['taskId'])
    check('비업무 시간 관리자 지시: 사무직원 알림 pending(다음 업무 시작 대기)',
          len(ns) == 1 and ns[0]['status'] == 'pending' and ns[0]['deliverAfter'] == '2026-12-30T09:30:00+09:00', ns)
    check('비업무 시간 flush: 사무직원 대기 알림 발송 안 함', json.loads(env.fn('flushNotificationQueue')) == 0, notif_for(env, tn['taskId']))
    sadm = env.ok('sync', admin_token)
    check('비업무 시간 관리자 sync: outsideWorkHours true(안내)·업무 목록 유지', sadm.get('outsideWorkHours') is True and len(sadm['tasks']) >= 8, sadm.get('outsideWorkHours'))

    set_kst(env, at('2026-12-30T09:30:00+09:00'))  # 수 09:30 (업무 시간 시작)
    opened = env.ok('sync', o1['token'])
    check('업무 시간 시작 후 사무직원 sync: 업무 다시 노출', opened.get('outsideWorkHours') is False and any(t['title'] == '야간 지시(관리자)' for t in opened['tasks']), opened.get('outsideWorkHours'))
    fl = json.loads(env.fn('flushNotificationQueue'))
    ns2 = notif_for(env, tn['taskId'])
    check('업무 시간 시작 flush: 사무직원 대기 알림 발송', fl >= 1 and all(n['status'] != 'pending' for n in ns2), (fl, ns2))
    check('업무 시간 시작 후 관리직원 sync 복귀', env.ok('sync', f1['token']).get('outsideWorkHours') is False)

    # ---------- 결과 ----------
    passed = sum(1 for c in CHECKS if c['ok'])
    failed = len(CHECKS) - passed
    report = {'passed': passed, 'failed': failed, 'total': len(CHECKS), 'checks': CHECKS}
    (ROOT / 'tests' / 'groups_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'\n=== 직군 검증: {passed}/{len(CHECKS)} 통과, 실패 {failed} ===')
    return 0 if failed == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
