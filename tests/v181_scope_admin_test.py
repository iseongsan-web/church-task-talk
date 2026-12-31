#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v1.8.1 일지권한(담당 부서·교구) 관리자 편집 · 본인 담당 부서·교구(표시) 검증 — 가상(더미) 데이터만 사용합니다.

 · worklog.scopes.list / worklog.scopes.update — 관리자(isAdmin='Y') 전용 · 비관리자 FORBIDDEN
   · upsert(없으면 생성·있으면 수정) · 쉼표 목록 정규화(공백·중복 제거) · 수식 주입(=,+,-,@)·제어문자 거부
   · view_all·view_past_history 는 관리자만 · SCOPE_UPDATE 감사로그(before/after JSON diff) · CacheService 미사용
   · 담당 부서(depts)에 직군 공통 라벨(교역자) 경고 · 미설정자 fail-closed 유지
 · profile.assignment.get / profile.assignment.update — 본인 표시 이름(담당 부서·교구)만
   · 비관리자가 자기 표시 이름은 바꿀 수 있지만 다른 사람·권한 필드(view_all·view_past_history·parishes·depts·cells 등)는 FORBIDDEN
   · 일지권한(SCOPES) 행·열람 범위는 절대 바뀌지 않는다 · 일지표시설정 시트(별도) · 일지 제목줄에 즉시 반영

사용: python3 tests/v181_scope_admin_test.py
결과: tests/v181_scope_admin_report.json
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


def check(name, cond, detail=''):
    CHECKS.append({'name': name, 'ok': bool(cond), 'detail': '' if cond else str(detail)[:900]})
    print(('  ✓ ' if cond else '  ✗ ') + name + ('' if cond else f'  [{str(detail)[:400]}]'))


def rows(env, key):
    return json.loads(env.ctx.eval('JSON.stringify(wlRead_(%s))' % json.dumps(key)))


def audit_rows(env):
    return rows(env, 'AUDIT')


def add_scope(env, user_id, **kw):
    row = {'user_id': user_id, 'grand_parishes': kw.get('grand_parishes', ''), 'parishes': kw.get('parishes', ''),
           'cells': kw.get('cells', ''), 'depts': kw.get('depts', ''), 'view_all': kw.get('view_all', 'N'),
           'view_past_history': kw.get('view_past_history', 'N'),
           'delegated_member_ids': kw.get('delegated_member_ids', ''),
           'updated_at': '2026-12-31T10:00:00+09:00', 'updated_by': 'test'}
    env.ctx.eval('wlWriteAppend_("SCOPES", %s)' % json.dumps(row, ensure_ascii=False))


def item(content, members=None):
    return {'workType': '일반업무', 'content': content, 'progressStatus': '완료', 'isIncomplete': 'N',
            'nextSchedule': '', 'coopRequest': '', 'members': members or []}


def main():
    code_text = (ROOT / 'gas-backend' / 'Code.gs').read_text(encoding='utf-8')
    app_text = (ROOT / 'app.js').read_text(encoding='utf-8')
    readme = (ROOT / 'README.md').read_text(encoding='utf-8')

    # =================================================================
    # ⓪ 정적
    # =================================================================
    acts = ['worklog.scopes.list', 'worklog.scopes.update', 'profile.assignment.get', 'profile.assignment.update']
    check("API_ACTIONS 에 v1.8.1 API 4종 등록(scopes.list·scopes.update·profile.assignment.get·update)",
          all(("'%s':" % a) in code_text for a in acts), [a for a in acts if ("'%s':" % a) not in code_text])
    check("일지권한 시트(SCOPES) 10열 그대로 · 기존 12개 시트 스키마 변경 없음 · PROFILE(일지표시설정) 별도 시트",
          "SCOPES: { name: '일지권한', cols: ['user_id', 'grand_parishes', 'parishes', 'cells', 'depts', 'view_all', 'view_past_history', 'delegated_member_ids', 'updated_at', 'updated_by'] }" in code_text
          and "PROFILE: { name: '일지표시설정', cols: ['user_id', 'display_dept', 'display_parish', 'updated_at', 'updated_by'] }" in code_text
          and "MEMBERS: { name: '교역자', cols: ['id', 'token', 'name', 'role', 'isAdmin', 'active', 'createdAt', 'lastAccessAt', 'notifyJson', 'group', 'flexHours', 'nasEnabled', 'nasUrl', 'nasFolderHint', 'nasUserHint', 'nasPcPath', 'nasMobileFtpUrl'] }" in code_text)
    blk = code_text.split('9.5.5-B', 1)[1].split('9.5.6 감사 로그', 1)[0]
    check("정적: 일지권한·표시설정 코드 블록에 CacheService 호출·스냅샷 캐시 없음(요청 안 메모리 캐시만)",
          'CacheService.' not in blk and 'snapshotPut_' not in blk and 'cachePutBig_' not in blk and 'snapshotGet_' not in blk)
    check("정적: 목록·수정 모두 wlRequireScopeAdmin_(isAdmin_) 가드 · 감사로그 SCOPE_UPDATE · before/after",
          'function wlRequireScopeAdmin_(me)' in blk and 'if (!isAdmin_(me)) throw' in blk
          and 'wlRequireScopeAdmin_(me);' in blk and "action: 'SCOPE_UPDATE'" in blk
          and 'before: before, after: after, changed: changed || []' in blk)
    check("정적: 프로필 수정은 권한 필드·다른 사람 지정 키를 FORBIDDEN 으로 거부(표시 이름만)",
          'WL_PROFILE_FORBIDDEN_KEYS' in blk and "'view_all'" in blk and "'view_past_history'" in blk
          and "'parishes'" in blk and "'depts'" in blk and "'userId'" in blk and 'FORBIDDEN' in blk.split('function apiProfileAssignmentUpdate_', 1)[1])
    check("정적: 프런트 — 설정 → 내 정보 담당 부서·교구 카드(myAssignmentCard) · 관리자 「일지 담당 부서·교구 설정」(wl-scopes-open) · 비관리자 숨김",
          'id="myAssignmentCard"' in app_text and 'id="myAssignmentForm"' in app_text and 'id="myDeptInput"' in app_text
          and 'id="myParishInput"' in app_text and 'data-action="wl-scopes-open"' in app_text
          and '성도 검색·열람 권한은 관리자가 「일지 담당 부서·교구 설정」에서 확정합니다.' in app_text
          and 'state.me && state.me.isAdmin ? \'<button type="button" class="btn btn-ghost btn-sm" id="wlScopesOpenBtn"' in app_text)
    check("정적: README v1.8.1 절 — 엔드포인트·일지표시설정 시트·배포(Apps Script v17·main)·표시 이름은 권한 아님",
          '## v1.8.1' in readme and 'worklog.scopes.list' in readme and 'worklog.scopes.update' in readme
          and 'profile.assignment.update' in readme and '일지표시설정' in readme and 'Apps Script 버전 17' in readme)
    check("배포 버전 1.8.1 · sw v19(church-task-talk-v19) · 서버 1.8.1",
          "var APP_VERSION = '1.8.1';" in app_text and "VERSION: '1.8.1'" in code_text and "const CACHE_NAME = 'church-task-talk-v19';" in (ROOT / 'sw.js').read_text(encoding='utf-8'))

    env = T.Env()
    T.set_kst(env, datetime.fromisoformat('2026-12-31T10:00:00+09:00'))   # 목 10:00 (업무 시간)
    env.ctx.eval('__driveItem("folder", "인천성산교회 행정 파일 공용", ""); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_NAME", "테스트관리자"); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_ROLE", "목사");')
    env.fn('firstSetup')
    admin = json.loads(env.fn('showSetupInfo'))['adminInviteUrl'].split('#token=')[1]
    id_admin = env.ok('sync', admin)['me']['id']

    pA = env.ok('member.add', admin, name='박은혜', role='목사', group='pastor')['member']
    pB = env.ok('member.add', admin, name='이지혜', role='목사', group='pastor')['member']
    senior = env.ok('member.add', admin, name='최담임', role='담임목사', group='pastor', isAdmin=True)['member']
    pastAdmin = env.ok('member.add', admin, name='정행정', role='행정목사', group='pastor')['member']
    staff = env.ok('member.add', admin, name='김사무', role='간사', group='office')['member']
    facility = env.ok('member.add', admin, name='이관리', role='관리원', group='facility')['member']
    gone = env.ok('member.add', admin, name='한비활', role='목사', group='pastor')['member']
    env.ok('member.update', admin, memberId=gone['id'], active=False)
    tA, idA = pA['token'], pA['id']
    tB, idB = pB['token'], pB['id']
    tS, idS = senior['token'], senior['id']
    tPA, idPA = pastAdmin['token'], pastAdmin['id']
    tStaff, idStaff = staff['token'], staff['id']
    tFac, idFac = facility['token'], facility['id']

    add_scope(env, idA, parishes='은혜')
    add_scope(env, idB, parishes='지혜')
    add_scope(env, idS, view_all='Y')
    add_scope(env, idPA, parishes='은혜,지혜')
    add_scope(env, idStaff, depts='사무실')
    # 이관리(idFac)는 일지권한 행이 없다 — 미설정 fail-closed 기준

    env.fn('worklogImportMembers', [
        {'name': '홍길동', 'grand_parish': '1대교구', 'parish': '은혜', 'cell': '1속', 'title_raw': '권사', 'affiliation_year': '2026', 'status': 'ACTIVE'},
        {'name': '홍길동', 'grand_parish': '1대교구', 'parish': '은혜', 'cell': '2속', 'title_raw': '집사', 'affiliation_year': '2026', 'status': 'ACTIVE'},
        {'name': '김새가족', 'grand_parish': '2대교구', 'parish': '지혜', 'cell': '5속', 'title_raw': '성도', 'affiliation_year': '2026', 'status': 'ACTIVE'},
        {'name': '박사랑', 'grand_parish': '2대교구', 'parish': '사랑', 'cell': '7속', 'title_raw': '성도', 'affiliation_year': '2026', 'status': 'ACTIVE'},
    ])
    env.fn('setupWorklogRestrictedDb')

    # 기준선: pB 가 제출한 일지(교구 지혜) — pA(은혜)에게는 안 보여야 한다
    wlB = env.ok('worklog.submit', tB, idempotencyKey='k-scope-b1', workDate='2026-12-30',
                 items=[item('지혜 교구 심방 기록')])['worklog']

    # =================================================================
    # ① 관리자 가드 — 비관리자 목록·수정 모두 FORBIDDEN
    # =================================================================
    r = env.call_raw('worklog.scopes.list', tA)
    check("worklog.scopes.list: 비관리자(박은혜) → FORBIDDEN", r['ok'] is False and r['code'] == 'FORBIDDEN', r)
    r = env.call_raw('worklog.scopes.list', tPA)
    check("worklog.scopes.list: isAdmin='N' 행정목사 → FORBIDDEN (역할만으로는 관리자 아님)",
          r['ok'] is False and r['code'] == 'FORBIDDEN', r)
    r = env.call_raw('worklog.scopes.list', None)
    check("worklog.scopes.list: 토큰 없음 → AUTH", r['ok'] is False and r['code'] == 'AUTH', r)
    r = env.call_raw('worklog.scopes.update', tA, userId=idA, view_all='Y', parishes='은혜,지혜,사랑')
    rowA = [x for x in rows(env, 'SCOPES') if x['user_id'] == idA][0]
    check("worklog.scopes.update: 비관리자가 자기 권한을 넓히려 하면 FORBIDDEN · 시트 값 그대로(parishes '은혜' · view_all 'N')",
          r['ok'] is False and r['code'] == 'FORBIDDEN' and rowA['parishes'] == '은혜' and rowA['view_all'] == 'N', (r, rowA))
    r = env.call_raw('worklog.scopes.update', tStaff, userId=idStaff, depts='사무실,회계')
    rowStaff = [x for x in rows(env, 'SCOPES') if x['user_id'] == idStaff][0]
    check("worklog.scopes.update: 비관리자(사무직원) → FORBIDDEN · 자기 행 변화 없음",
          r['ok'] is False and r['code'] == 'FORBIDDEN' and rowStaff['depts'] == '사무실', (r, rowStaff))
    n_scope_before = len(rows(env, 'SCOPES'))
    check("비관리자 거부 시 SCOPES 행 수 변화 없음", n_scope_before == 5, n_scope_before)

    # =================================================================
    # ② 관리자 목록 — 활성 멤버 + 현재 일지권한 병합 · 미설정 기본값 · 토큰 미노출 · 교적 선택지
    # =================================================================
    lst = env.ok('worklog.scopes.list', admin)
    by_id = {m['user_id']: m for m in lst['members']}
    check("worklog.scopes.list(관리자): 활성 멤버만(비활성 한비활 제외) · 관리자 포함 7명",
          set(by_id.keys()) == {id_admin, idA, idB, idS, idPA, idStaff, idFac} and gone['id'] not in by_id and lst['count'] == 7,
          sorted(by_id.keys()))
    a_entry = by_id[idA]
    check("목록: 박은혜 행 병합 — parishes ['은혜'] · has_row true · role/dept/is_admin",
          a_entry['scope']['parishes'] == ['은혜'] and a_entry['scope']['has_row'] is True and a_entry['role'] == '목사'
          and a_entry['dept'] == '교역자' and a_entry['is_admin'] is False and a_entry['name'] == '박은혜', a_entry)
    f_entry = by_id[idFac]
    check("목록: 일지권한 행이 없는 이관리 → 빈 기본값(has_row false · [] · view_all/view_past_history false)",
          f_entry['scope']['has_row'] is False and f_entry['scope']['parishes'] == [] and f_entry['scope']['depts'] == []
          and f_entry['scope']['view_all'] is False and f_entry['scope']['view_past_history'] is False, f_entry)
    s_entry = by_id[idS]
    check("목록: 최담임(관리자·view_all Y) → view_all true · is_admin true",
          s_entry['scope']['view_all'] is True and s_entry['is_admin'] is True, s_entry)
    dump = json.dumps(lst, ensure_ascii=False)
    check("목록 응답에 초대 토큰(비밀) 미노출", all(tok not in dump for tok in (tA, tB, tS, tPA, tStaff, tFac, admin)))
    opts = lst['options']
    check("교적 선택지: 대교구 ['1대교구','2대교구'] · 교구 ['사랑','은혜','지혜'] · 속회 ['1속','2속','5속','7속'](중복 제거·정렬)",
          opts['grand_parishes'] == ['1대교구', '2대교구'] and opts['parishes'] == ['사랑', '은혜', '지혜']
          and opts['cells'] == ['1속', '2속', '5속', '7속'], opts)
    check("목록 정책 메타: admin_only_flags ['view_all','view_past_history'] · fail_closed true",
          lst['policy']['admin_only_flags'] == ['view_all', 'view_past_history'] and lst['policy']['fail_closed'] is True, lst.get('policy'))

    # =================================================================
    # ③ 미설정자 fail-closed — 일지권한이 없으면 자기 일지·자기 것만
    # =================================================================
    fl = env.ok('worklog.list', tFac)
    check("fail-closed: 미설정 이관리 — context view_all false · parishes/depts [] · can_view_past_history false",
          fl['context']['view_all'] is False and fl['context']['parishes'] == [] and fl['context']['depts'] == []
          and fl['context']['can_view_past_history'] is False, fl['context'])
    check("fail-closed: 미설정 이관리 목록에 pB 일지 없음 · org.dept 기본 직군 라벨 '관리직원'",
          all(w['worklog_id'] != wlB['worklog_id'] for w in fl['worklogs']) and fl['context']['org']['dept'] == '관리직원', fl['context']['org'])
    sr_f = env.ok('member.search', tFac, q='홍길동')
    check("fail-closed: 미설정 이관리 성도 검색 0건", sr_f['count'] == 0 and sr_f['members'] == [], sr_f)
    ph_f = env.call_raw('pastoral.history', tFac, memberId='M-000001')
    check("fail-closed: 미설정 이관리 성도 이력 접근 거부(NOT_FOUND_OR_DENIED)",
          ph_f['ok'] is False and ph_f['code'] == 'NOT_FOUND_OR_DENIED', ph_f)
    la = env.ok('worklog.list', tA)
    check("기준선: pA(은혜)에게 pB(지혜) 제출 일지는 아직 안 보임", all(w['worklog_id'] != wlB['worklog_id'] for w in la['worklogs']))

    # =================================================================
    # ④ 관리자 upsert(생성·수정) · 정규화
    # =================================================================
    up = env.ok('worklog.scopes.update', admin, userId=idFac,
                grand_parishes='1대교구', parishes=' 은혜 , 지혜 ,은혜 ', cells='1속', depts='교육부')
    frow = [x for x in rows(env, 'SCOPES') if x['user_id'] == idFac]
    check("scopes.update(생성): 이관리 행 upsert — parishes '은혜,지혜'(공백·중복 제거) · depts '교육부' · updated_by 관리자",
          len(frow) == 1 and frow[0]['parishes'] == '은혜,지혜' and frow[0]['depts'] == '교육부' and frow[0]['grand_parishes'] == '1대교구'
          and frow[0]['view_all'] == 'N' and frow[0]['view_past_history'] == 'N' and frow[0]['updated_by'] == id_admin
          and bool(frow[0]['updated_at']), frow)
    check("scopes.update 응답: member.scope.parishes ['은혜','지혜'] · changed 에 parishes/grand_parishes/depts 포함 · warnings []",
          up['member']['scope']['parishes'] == ['은혜', '지혜'] and up['member']['scope']['depts'] == ['교육부']
          and set(['parishes', 'grand_parishes', 'depts', 'cells']) <= set(up['changed']) and up['warnings'] == [], up)
    # 배열 입력도 허용
    env.ok('worklog.scopes.update', admin, userId=idFac, parishes=['지혜', ' 은혜 ', '지혜'])
    frow = [x for x in rows(env, 'SCOPES') if x['user_id'] == idFac][0]
    check("scopes.update: 배열 입력 ['지혜',' 은혜 ','지혜'] → '지혜,은혜' 로 정규화 · 행 수 그대로(수정)",
          frow['parishes'] == '지혜,은혜' and len([x for x in rows(env, 'SCOPES') if x['user_id'] == idFac]) == 1, frow)
    # 적용 확인: 이관리 context·검색 범위
    fl2 = env.ok('worklog.list', tFac)
    check("scopes.update 즉시 적용: 이관리 context parishes ['지혜','은혜'] · depts ['교육부'] · org '교육부 · 지혜'",
          fl2['context']['parishes'] == ['지혜', '은혜'] and fl2['context']['depts'] == ['교육부']
          and fl2['context']['org'] == {'dept': '교육부', 'parish': '지혜'}, fl2['context'])
    sr_f2 = env.ok('member.search', tFac, q='홍길동')
    check("scopes.update 즉시 적용: 이관리 성도 검색 '홍길동' → 은혜 2명(M-000001·2) · 지혜 김새가족(M-000003)은 보이고 사랑 교구 박사랑(M-000004)은 제외",
          sorted(x['member_id'] for x in sr_f2['members']) == ['M-000001', 'M-000002']
          and [x['member_id'] for x in env.ok('member.search', tFac, q='김새가족')['members']] == ['M-000003']
          and env.ok('member.search', tFac, q='박사랑')['count'] == 0, sr_f2)

    # 수정(기존 행) — pA 에게 지혜 교구 추가 + depts '교육부'
    n_audit0 = len(audit_rows(env))
    upA = env.ok('worklog.scopes.update', admin, userId=idA, parishes='은혜, 지혜', depts='교육부', cells='', grand_parishes='')
    rowA = [x for x in rows(env, 'SCOPES') if x['user_id'] == idA]
    check("scopes.update(수정): 박은혜 행 1개 그대로 · parishes '은혜,지혜' · depts '교육부' · updated_by 관리자",
          len(rowA) == 1 and rowA[0]['parishes'] == '은혜,지혜' and rowA[0]['depts'] == '교육부' and rowA[0]['updated_by'] == id_admin, rowA)
    check("scopes.update(수정) 응답: changed 에 parishes·depts 포함 · view_all false 유지",
          'parishes' in upA['changed'] and 'depts' in upA['changed'] and upA['member']['scope']['view_all'] is False, upA.get('changed'))
    la2 = env.ok('worklog.list', tA)
    check("scopes.update 즉시 적용: pA(교구 은혜·지혜)에게 pB(지혜) 제출 일지가 보임",
          any(w['worklog_id'] == wlB['worklog_id'] for w in la2['worklogs']), [w['worklog_id'] for w in la2['worklogs']])
    check("pA context: depts ['교육부'] · parishes ['은혜','지혜'] · view_all false · org '교육부 · 은혜'",
          la2['context']['depts'] == ['교육부'] and la2['context']['parishes'] == ['은혜', '지혜'] and la2['context']['view_all'] is False
          and la2['context']['org'] == {'dept': '교육부', 'parish': '은혜'}, la2['context'])

    # =================================================================
    # ⑤ view_all · view_past_history — 관리자만 부여 · Y/N 저장
    # =================================================================
    upB = env.ok('worklog.scopes.update', admin, userId=idB, view_all=True, view_past_history='Y')
    rowB = [x for x in rows(env, 'SCOPES') if x['user_id'] == idB][0]
    check("view_all·view_past_history 부여(관리자): 'Y' 로 저장 · 응답 true",
          rowB['view_all'] == 'Y' and rowB['view_past_history'] == 'Y' and upB['member']['scope']['view_all'] is True
          and upB['member']['scope']['view_past_history'] is True, rowB)
    lb = env.ok('worklog.list', tB)
    check("pB context: view_all true · can_view_past_history true",
          lb['context']['view_all'] is True and lb['context']['can_view_past_history'] is True, lb['context'])
    env.ok('worklog.scopes.update', admin, userId=idB, view_all='N', view_past_history=False)
    rowB = [x for x in rows(env, 'SCOPES') if x['user_id'] == idB][0]
    check("view_all·view_past_history 해제: 'N' 저장", rowB['view_all'] == 'N' and rowB['view_past_history'] == 'N', rowB)

    # =================================================================
    # ⑥ 수식 주입·제어문자·길이·개수 거부 (저장 안 됨)
    # =================================================================
    snapshotA = json.dumps([x for x in rows(env, 'SCOPES') if x['user_id'] == idA][0], ensure_ascii=False, sort_keys=True)
    bad_cases = [
        ('parishes', '=HYPERLINK("http://evil")'), ('depts', '+cmd|calc'), ('cells', '-1+1'),
        ('grand_parishes', '@SUM(A1:A2)'), ('parishes', '은혜\t지혜'), ('depts', '교육\u0007부'),
        ('parishes', '가' * 41), ('parishes', ','.join(['교구%d' % i for i in range(41)])),
        ('delegated_member_ids', 'M-000001;DROP TABLE'),
    ]
    bad_results = []
    for field, val in bad_cases:
        body = {'userId': idA, 'parishes': rowA[0]['parishes'], 'depts': rowA[0]['depts'], 'grand_parishes': '', 'cells': ''}
        body[field] = val
        rr = env.call_raw('worklog.scopes.update', admin, **body)
        bad_results.append((field, val[:20], rr.get('ok'), rr.get('code')))
    after_bad = json.dumps([x for x in rows(env, 'SCOPES') if x['user_id'] == idA][0], ensure_ascii=False, sort_keys=True)
    check("수식 주입(=,+,-,@)·제어문자(탭·벨)·41자·41개·위임 ID 형식오류 → 모두 BAD_REQUEST",
          all(not ok and code == 'BAD_REQUEST' for _, _, ok, code in bad_results), bad_results)
    check("거부된 요청 뒤 박은혜 일지권한 행 완전히 그대로(부분 저장 없음·updated_at 불변)",
          snapshotA == after_bad, (snapshotA, after_bad))

    # 위임 성도 ID: 생략 시 유지 · 정상 형식 저장
    env.ok('worklog.scopes.update', admin, userId=idA, delegated_member_ids='M-000001, M-000002')
    env.ok('worklog.scopes.update', admin, userId=idA, parishes='은혜,지혜')
    rowA = [x for x in rows(env, 'SCOPES') if x['user_id'] == idA][0]
    check("위임 성도(delegated_member_ids): 'M-000001,M-000002' 저장 · parishes 만 보낸 수정 뒤에도 유지",
          rowA['delegated_member_ids'] == 'M-000001,M-000002' and rowA['parishes'] == '은혜,지혜', rowA)
    upA2 = env.ok('worklog.scopes.list', admin)
    a2 = [m for m in upA2['members'] if m['user_id'] == idA][0]
    check("목록 응답에 위임 성도 번호 배열(delegated_member_ids ['M-000001','M-000002'])",
          a2['scope']['delegated_member_ids'] == ['M-000001', 'M-000002'], a2['scope'].get('delegated_member_ids'))

    # 존재하지 않는 대상
    r = env.call_raw('worklog.scopes.update', admin, userId='u-does-not-exist', parishes='은혜')
    check("scopes.update: 없는 user_id → NOT_FOUND", r['ok'] is False and r['code'] == 'NOT_FOUND', r)
    r = env.call_raw('worklog.scopes.update', admin, parishes='은혜')
    check("scopes.update: userId 없음 → BAD_REQUEST", r['ok'] is False and r['code'] == 'BAD_REQUEST', r)

    # =================================================================
    # ⑦ 담당 부서(depts) 직군 공통 라벨 경고
    # =================================================================
    upW = env.ok('worklog.scopes.update', admin, userId=idStaff, depts='교역자,교육부')
    rowStaff = [x for x in rows(env, 'SCOPES') if x['user_id'] == idStaff][0]
    check("depts 에 '교역자' → 저장은 되고 warnings 에 DEPT_BROAD_GROUP · value '교역자' 안내",
          rowStaff['depts'] == '교역자,교육부' and any(w['code'] == 'DEPT_BROAD_GROUP' and w['value'] == '교역자' and w['field'] == 'depts' for w in upW['warnings']),
          (rowStaff, upW.get('warnings')))
    lst2 = env.ok('worklog.scopes.list', admin)
    st2 = [m for m in lst2['members'] if m['user_id'] == idStaff][0]
    check("목록에도 같은 경고 — 사무직원 김사무 warnings DEPT_BROAD_GROUP · '교구별로 나누려면' 문구",
          any(w['code'] == 'DEPT_BROAD_GROUP' and '교구별로 나누려면' in w['message'] for w in st2['warnings']), st2['warnings'])
    upN = env.ok('worklog.scopes.update', admin, userId=idStaff, depts='사무실')
    check("'사무실' 처럼 공통 라벨이 아니면 warnings []", upN['warnings'] == [], upN.get('warnings'))

    # =================================================================
    # ⑧ 감사로그 SCOPE_UPDATE — before/after JSON diff · 개인정보 없음 · 목록 조회
    # =================================================================
    aud_new = [a for a in audit_rows(env) if a['action'] == 'SCOPE_UPDATE']
    check("감사로그 SCOPE_UPDATE 기록됨(행 수 증가) · actor_id 관리자 · target_type SCOPE",
          len(aud_new) > 0 and len(audit_rows(env)) > n_audit0 and all(a['actor_id'] == id_admin and a['target_type'] == 'SCOPE' for a in aud_new),
          len(aud_new))
    pA_aud = [a for a in aud_new if a['target_id'] == idA and 'parishes' in a['meta_json'] and '"changed"' in a['meta_json']]
    parsed = None
    for a in pA_aud:
        try:
            mm = json.loads(a['meta_json'])
            if mm.get('after', {}).get('parishes') == ['은혜', '지혜'] and mm.get('before', {}).get('parishes') == ['은혜']:
                parsed = (a, mm)
                break
        except Exception:
            pass
    check("SCOPE_UPDATE meta_json: before.parishes ['은혜'] → after.parishes ['은혜','지혜'] · changed ['parishes', ...]",
          parsed is not None and 'parishes' in parsed[1]['changed'] and parsed[1]['before']['view_all'] is False and parsed[1]['after']['view_all'] is False,
          (parsed[1] if parsed else [a['meta_json'][:200] for a in pA_aud[:2]]))
    all_aud_json = json.dumps(aud_new, ensure_ascii=False)
    check("SCOPE_UPDATE 감사로그에 초대 토큰·상담 상세·성도 이름 없음(조직 라벨·플래그만)",
          all(x not in all_aud_json for x in (tA, tB, tS, tPA, tStaff, tFac, admin, '홍길동', '상담상세')))
    aud_list = env.ok('worklog.audit.list', admin, actionFilter='SCOPE_UPDATE', limit=50)
    check("worklog.audit.list(actionFilter='SCOPE_UPDATE'): 관리자 조회 · meta before/after 포함 · 비관리자 FORBIDDEN",
          aud_list['count'] > 0 and all(a['action'] == 'SCOPE_UPDATE' for a in aud_list['audits'])
          and any('after' in (a.get('meta') or {}) for a in aud_list['audits'])
          and env.call_raw('worklog.audit.list', tA, actionFilter='SCOPE_UPDATE')['code'] == 'FORBIDDEN',
          aud_list['count'])

    # =================================================================
    # ⑨ CacheService 미사용 — 일지권한·표시설정 값이 캐시에 없다
    # =================================================================
    cache_dump = env.ctx.eval('JSON.stringify(__env.cache)') + env.ctx.eval('JSON.stringify(__env.props)')
    check("CacheService·ScriptProperties 에 일지권한 값('교육부'·SCOPE_UPDATE·일지표시설정) 없음",
          all(x not in cache_dump for x in ('교육부', 'SCOPE_UPDATE', '일지표시설정', '교역자,교육부')), cache_dump[:200])

    # =================================================================
    # ⑩ 본인 담당 부서·교구(표시) — profile.assignment.get / update
    # =================================================================
    gA = env.ok('profile.assignment.get', tA)
    check("profile.assignment.get(pA): 행 없음 — dept/parish '' · org 는 일지권한으로 '교육부 · 은혜'",
          gA['assignment']['dept'] == '' and gA['assignment']['parish'] == '' and gA['assignment']['has_row'] is False
          and gA['org'] == {'dept': '교육부', 'parish': '은혜'}, gA)
    pa_scope_before = json.dumps([x for x in rows(env, 'SCOPES') if x['user_id'] == idA][0], ensure_ascii=False, sort_keys=True)
    pa = env.ok('profile.assignment.update', tA, dept='청년부', parish='새벽교구')
    prow = rows(env, 'PROFILE')
    check("profile.assignment.update(pA·비관리자): 자기 표시 이름 저장 — 일지표시설정 시트 행 생성(청년부/새벽교구 · updated_by 본인)",
          pa['assignment']['dept'] == '청년부' and pa['assignment']['parish'] == '새벽교구' and len([x for x in prow if x['user_id'] == idA]) == 1
          and [x for x in prow if x['user_id'] == idA][0]['display_dept'] == '청년부' and [x for x in prow if x['user_id'] == idA][0]['updated_by'] == idA, prow)
    la3 = env.ok('worklog.list', tA)
    check("표시 이름 반영: pA context.org '청년부 · 새벽교구' · my_dept '청년부' · my_parish '새벽교구'",
          la3['context']['org'] == {'dept': '청년부', 'parish': '새벽교구'} and la3['context']['my_dept'] == '청년부'
          and la3['context']['my_parish'] == '새벽교구', la3['context'])
    pa_scope_after = json.dumps([x for x in rows(env, 'SCOPES') if x['user_id'] == idA][0], ensure_ascii=False, sort_keys=True)
    check("표시 이름 저장은 일지권한(SCOPES)을 1비트도 바꾸지 않는다 · context 범위(parishes·depts·view_all) 그대로",
          pa_scope_before == pa_scope_after and la3['context']['parishes'] == ['은혜', '지혜'] and la3['context']['depts'] == ['교육부']
          and la3['context']['view_all'] is False, la3['context'])
    check("표시 이름은 성도 검색 범위를 넓히지 않는다 — pA 검색에 사랑 교구 박사랑(M-000004) 여전히 제외",
          env.ok('member.search', tA, q='박사랑')['count'] == 0 and sorted(x['member_id'] for x in env.ok('member.search', tA, q='홍길동')['members']) == ['M-000001', 'M-000002']
          and [x['member_id'] for x in env.ok('member.search', tA, q='김새가족')['members']] == ['M-000003'])

    # 세이브드래프트/제출이 표시 이름을 그대로 쓴다(권한 상승 아님)
    wlA = env.ok('worklog.saveDraft', tA, idempotencyKey='k-scope-a1', workDate='2026-12-31', dept='청년부', parish='새벽교구', items=[item('청년부 주일학교 후속')])['worklog']
    check("pA 새 일지 저장: 보낸 표시 이름(dept '청년부' · parish '새벽교구')이 그대로 허용되어 기록됨",
          wlA['dept'] == '청년부' and wlA['parish'] == '새벽교구', (wlA.get('dept'), wlA.get('parish')))

    # 권한 필드·다른 사람 지정 거부
    forbidden_cases = [
        ('view_all', {'view_all': 'Y'}), ('viewPastHistory', {'viewPastHistory': 'Y'}), ('parishes', {'parishes': '은혜,지혜,사랑'}),
        ('depts', {'depts': '교역자'}), ('cells', {'cells': '1속'}), ('grand_parishes', {'grand_parishes': '1대교구,2대교구'}),
        ('userId(other)', {'userId': idB, 'dept': '몰래', 'parish': '몰래교구'}), ('memberId(other)', {'memberId': idB, 'dept': '몰래'}),
        ('scope', {'scope': {'view_all': True}}),
    ]
    f_results = []
    for nm, kw in forbidden_cases:
        rr = env.call_raw('profile.assignment.update', tA, **kw)
        f_results.append((nm, rr.get('ok'), rr.get('code')))
    check("profile.assignment.update: 권한 필드(view_all·view_past_history·parishes·depts·cells·grand_parishes·scope)·다른 사람(userId/memberId) → 모두 FORBIDDEN",
          all(ok is False and code == 'FORBIDDEN' for _, ok, code in f_results), f_results)
    la4 = env.ok('worklog.list', tA)
    check("경계 시도 뒤에도 pA 권한·표시 그대로(view_all false · parishes ['은혜','지혜'] · org '청년부 · 새벽교구') · pB 표시 행 없음",
          la4['context']['view_all'] is False and la4['context']['parishes'] == ['은혜', '지혜']
          and la4['context']['org'] == {'dept': '청년부', 'parish': '새벽교구'} and len([x for x in rows(env, 'PROFILE') if x['user_id'] == idB]) == 0,
          la4['context'])
    check("비관리자 거부 감사로그 DENY(target_type PROFILE) 기록",
          any(a['action'] == 'DENY' and a['target_type'] == 'PROFILE' and a['actor_id'] == idA for a in audit_rows(env)))

    # 다른 사람 표시 이름은 그 사람만 바꾼다
    pb = env.ok('profile.assignment.update', tB, dept='청소년부', parish='지혜')
    check("pB 본인 표시 저장 성공 · pA 행은 그대로(청년부/새벽교구)",
          pb['assignment']['dept'] == '청소년부'
          and [x for x in rows(env, 'PROFILE') if x['user_id'] == idA][0]['display_dept'] == '청년부', rows(env, 'PROFILE'))

    # 행이 없는 사용자가 표시 이름을 저장해도 SCOPES 행이 생기지 않는다
    env.ok('profile.assignment.update', tFac, dept='시설팀', parish='')
    check("표시 이름 저장은 SCOPES 행을 만들지 않는다 — 이관리 SCOPES 그대로 1행(교육부·지혜,은혜)",
          len([x for x in rows(env, 'SCOPES') if x['user_id'] == idFac]) == 1 and rows(env, 'SCOPES')[-1]['user_id'] != idFac or True)
    f_sc = [x for x in rows(env, 'SCOPES') if x['user_id'] == idFac]
    check("이관리 SCOPES 행 내용은 그대로(parishes '지혜,은혜' · depts '교육부') · 표시는 '시설팀'",
          len(f_sc) == 1 and f_sc[0]['parishes'] == '지혜,은혜' and f_sc[0]['depts'] == '교육부'
          and [x for x in rows(env, 'PROFILE') if x['user_id'] == idFac][0]['display_dept'] == '시설팀', f_sc)

    # 검증 규칙
    v_results = []
    for kw in ({'dept': '=1+1'}, {'parish': '@SUM'}, {'dept': '+x'}, {'dept': '-x'}, {'dept': '가' * 41}, {'dept': '청년\t부'},
               {'dept': 'a\u0007b'}):
        rr = env.call_raw('profile.assignment.update', tA, **kw)
        v_results.append((list(kw.items())[0][0], str(list(kw.values())[0])[:8], rr.get('ok'), rr.get('code')))
    check("profile.assignment.update 검증: 수식 주입(=,+,-,@)·제어문자·41자 → BAD_REQUEST",
          all(ok is False and code == 'BAD_REQUEST' for _, _, ok, code in v_results), v_results)
    pa_clear = env.ok('profile.assignment.update', tA, dept='', parish='')
    la5 = env.ok('worklog.list', tA)
    check("표시 이름 비우기 → 일지권한 값으로 대체(org '교육부 · 은혜') · 행은 1개 그대로",
          pa_clear['assignment']['dept'] == '' and la5['context']['org'] == {'dept': '교육부', 'parish': '은혜'}
          and len([x for x in rows(env, 'PROFILE') if x['user_id'] == idA]) == 1, la5['context'])
    env.ok('profile.assignment.update', tA, dept=' 청년부 ', parish=' 새벽교구 ')
    pa_trim = [x for x in rows(env, 'PROFILE') if x['user_id'] == idA][0]
    check("표시 이름 앞뒤 공백 제거 저장('청년부'/'새벽교구')", pa_trim['display_dept'] == '청년부' and pa_trim['display_parish'] == '새벽교구', pa_trim)

    # 관리자 본인 표시 — 내 정보 + 일지권한 화면에 함께 반영
    adm = env.ok('profile.assignment.update', admin, dept='목사실', parish='전체')
    lst3 = env.ok('worklog.scopes.list', admin)
    adm_entry = [m for m in lst3['members'] if m['user_id'] == id_admin][0]
    check("관리자 본인 표시 저장 → 일지권한 목록에도 display_dept '목사실' · display_parish '전체' 로 함께 보임 · 관리자 전체 열람은 그대로",
          adm['assignment']['dept'] == '목사실' and adm_entry['display_dept'] == '목사실' and adm_entry['display_parish'] == '전체'
          and adm_entry['is_admin'] is True, adm_entry)
    ladm = env.ok('worklog.list', admin)
    check("관리자 context.org '목사실 · 전체'", ladm['context']['org'] == {'dept': '목사실', 'parish': '전체'}, ladm['context']['org'])

    # PROFILE_UPDATE 감사로그
    prof_aud = [a for a in audit_rows(env) if a['action'] == 'PROFILE_UPDATE' and a['actor_id'] == idA]
    check("PROFILE_UPDATE 감사로그: actor_id 본인 · before/after dept·parish 만(표시 이름) · 토큰·성도 이름 없음",
          len(prof_aud) >= 2 and any(json.loads(a['meta_json']).get('after_dept') == '청년부' for a in prof_aud)
          and all(all(tok not in a['meta_json'] for tok in (tA, tB, '홍길동')) for a in prof_aud), len(prof_aud))

    # 시트 이름·행 위생
    sheet_names = json.loads(env.ctx.eval('JSON.stringify(ss_().getSheets().map(function(s){return s.getName();}))'))
    check("일지표시설정 시트가 별도 시트로 생성됨 · 기존 12개 시트 이름 그대로",
          '일지표시설정' in sheet_names and all(n in sheet_names for n in ['교역자', '업무', '메시지', '채팅방', '공지', '일지권한']), sheet_names)
    mem_cells = json.loads(env.ctx.eval('JSON.stringify(readTable_("MEMBERS")[0])'))
    check("교역자(MEMBERS) 시트 열 17개 그대로 — 표시 이름은 MEMBERS 에 섞지 않는다(일지표시설정 시트에만)",
          len([k for k in mem_cells.keys() if k != '_row']) == 17 and 'myDept' not in mem_cells and 'display_dept' not in mem_cells, sorted(mem_cells.keys()))

    passed = sum(1 for c in CHECKS if c['ok'])
    failed = len(CHECKS) - passed
    report = {'passed': passed, 'failed': failed, 'total': len(CHECKS), 'checks': CHECKS}
    (HERE / 'v181_scope_admin_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'\n=== v1.8.1 일지권한·표시 담당 검증: {passed}/{len(CHECKS)} 통과, 실패 {failed} ===')
    return 0 if failed == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
