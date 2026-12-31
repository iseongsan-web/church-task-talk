#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v1.8.0 업무일지·교적 연동 1차 MVP 검증 — 가상(더미) 데이터만 사용합니다.

AI 회의실 5대 엣지 케이스 + 2026-12-31 사용자 확정 정책 4가지:
  ① 동명이인 오선택·수정(REASSIGN_MEMBER — 옛 연결·이력 취소, 새 연결·이력, 감사 기록, 상세 이동)
  ② 제출 일지 수정·삭제(버전+1·사유·원본 행 보존·소프트 삭제·연결 이력 CANCELLED·결재 유지)
  ③ 중복 제출 멱등성(같은 키=최초 결과·중복 0 / 다른 내용=거절 / 중간 실패 시 보상 롤백·재시도 성공)
  ④ 교구·속회 이동(조직 스냅샷 보존 · 현재 교구 기준 판정 · 이동 전 이력은 담임목사·행정목사만)
  ⑤ 상담 상세 비공개 전 경로 차단(응답·검색·목록·이력·sync·감사 meta·CacheService·메인 DB 셀 전수 · fail-closed)
정책 1(담임·행정목사만 과거 이력) · 정책 2(결재 완료 수정 시 결재 유지·approval_preserved) ·
정책 3(보존 3년 1095일 상수) · 정책 4(서버 발급 불변 member_id · 이름은 키가 아님)

사용: python3 tests/v180_worklog_test.py
결과: tests/v180_worklog_report.json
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

SECRET_DETAIL_1 = '상담상세-비밀-7f3a-원문'   # 가상 상담 상세(절대 다른 경로에 나타나면 실패)
SECRET_DETAIL_2 = '상세-오선택-9a1c-원문'
SECRET_DETAIL_3 = '상세-이동전-4d2e-원문'
SECRET_DETAIL_FAIL = '롤백-실패-시험-c0de-원문'


def check(name, cond, detail=''):
    CHECKS.append({'name': name, 'ok': bool(cond), 'detail': '' if cond else str(detail)[:900]})
    print(('  ✓ ' if cond else '  ✗ ') + name + ('' if cond else f'  [{str(detail)[:400]}]'))


def all_main_db_cells(env):
    """메인 DB(교적·업무일지·목회이력·감사로그 등)의 모든 셀을 문자열로 — 상담 상세 제한 저장소(WORKLOG_RESTRICTED_DB_ID)는 제외."""
    out = env.ctx.eval('JSON.stringify((function(){var out=[];var rid=PropertiesService.getScriptProperties().getProperty("WORKLOG_RESTRICTED_DB_ID")||"";var ids=Object.keys(__env.dbs);for(var i=0;i<ids.length;i++){if(ids[i]===rid)continue;var ss=__env.dbs[ids[i]];for(var j=0;j<ss.sheets.length;j++){var sh=ss.sheets[j];for(var r=0;r<sh.rows.length;r++){out.push([ids[i],sh.name].concat(sh.rows[r]));}}}return out;})())')
    return out


def main_table_cells(env, sheet_name):
    out = env.ctx.eval('JSON.stringify((function(){var out=[];var ids=Object.keys(__env.dbs);for(var i=0;i<ids.length;i++){var ss=__env.dbs[ids[i]];for(var j=0;j<ss.sheets.length;j++){var sh=ss.sheets[j];if(sh.name===%s){for(var r=0;r<sh.rows.length;r++){out.push(sh.rows[r]);}}}}return out;})())' % json.dumps(sheet_name))
    return json.loads(out)


def cache_dump(env):
    return env.ctx.eval('JSON.stringify(__env.cache)') + env.ctx.eval('JSON.stringify(__env.props)')


def rows(env, key):
    return json.loads(env.ctx.eval('JSON.stringify(wlRead_(%s))' % json.dumps(key)))


def add_scope(env, user_id, **kw):
    row = {'user_id': user_id, 'grand_parishes': kw.get('grand_parishes', ''), 'parishes': kw.get('parishes', ''),
           'cells': kw.get('cells', ''), 'depts': kw.get('depts', ''), 'view_all': kw.get('view_all', 'N'),
           'view_past_history': kw.get('view_past_history', 'N'),
           'delegated_member_ids': kw.get('delegated_member_ids', ''),
           'updated_at': '2026-12-31T10:00:00+09:00', 'updated_by': 'test'}
    env.ctx.eval('wlWriteAppend_("SCOPES", %s)' % json.dumps(row, ensure_ascii=False))


def submit_item(content, members, work_type='심방', progress='완료', incomplete=False, next_sched='', coop=''):
    return {'workType': work_type, 'content': content, 'progressStatus': progress, 'isIncomplete': 'Y' if incomplete else 'N',
            'nextSchedule': next_sched, 'coopRequest': coop, 'members': members}


def mem(member_id, record_type='심방', summary='', follow='', detail='', allowed=None):
    return {'memberId': member_id, 'recordType': record_type, 'summary': summary, 'followUpDate': follow,
            'detailText': detail, 'allowedUserIds': allowed or []}


def main():
    app_text = (ROOT / 'app.js').read_text(encoding='utf-8')
    code_text = (ROOT / 'gas-backend' / 'Code.gs').read_text(encoding='utf-8')
    readme = (ROOT / 'README.md').read_text(encoding='utf-8')

    # =================================================================
    # ⓪ 정적 — 버전·정책 상수·기존 스키마 불변
    # =================================================================
    check("Code.gs: WORKLOG_VERSION '1.8.0' · 앱 버전(1.7.9)은 배포 전까지 유지(기존 회귀 테스트 보존)",
          "var WORKLOG_VERSION = '1.8.0';" in code_text and "VERSION: '1.7.9'" in code_text and "WORKLOG_VERSION: '1.8.0'" in code_text)
    check("정책 3: 보존 기간 상수 RETENTION_YEARS 3 · RETENTION_DAYS 1095",
          'RETENTION_YEARS: 3' in code_text and 'RETENTION_DAYS: 1095' in code_text and 'APPROVED_EDIT_KEEPS_APPROVAL: true' in code_text)
    check("정책 1: 과거 이력 허용 역할 PAST_HISTORY_ROLES = ['담임목사','행정목사'] · name 키 금지(NAME_AS_KEY: false)",
          "PAST_HISTORY_ROLES: ['담임목사', '행정목사']" in code_text and 'NAME_AS_KEY: false' in code_text)
    check("정책 4: member_id 서버 발급 불변 PK(M-000000…) · 이름으로 찾지 않음 주석/코드",
          "function wlNextMemberId_()" in code_text and "return 'M-' + ('000000' + (max + 1)).slice(-6);" in code_text
          and '이름이 같아도 새 고유번호를 발급한다' in code_text)
    m = re.search(r"var SHEETS = \{(.*?)\n\};", code_text, re.S)
    schema = {}
    for mm in re.finditer(r"(\w+): \{ name: '([^']+)', cols: \[(.*?)\] \}", m.group(1) if m else ''):
        cols = re.findall(r"'([^']*)'", mm.group(3))
        schema[mm.group(1)] = len(cols)
    expected_schema = {'MEMBERS': 17, 'TASKS': 11, 'TARGETS': 8, 'MESSAGES': 8, 'FILES': 10, 'READS': 4, 'SETTINGS': 2,
                       'NOTIFS': 14, 'SUBS': 10, 'UPLOADS': 14, 'ROOMS': 9, 'NOTICES': 12}
    check("기존 12개 시트(SHEETS) 스키마 0열 변경 없음 — 새 시트는 WORKLOG_SHEETS 로 격리",
          schema == expected_schema and 'var WORKLOG_SHEETS = {' in code_text, schema)
    acts = ['worklog.list', 'worklog.get', 'worklog.saveDraft', 'worklog.submit', 'worklog.update', 'worklog.delete',
            'worklog.reassignMember', 'worklog.audit.list', 'member.search', 'pastoral.history', 'pastoral.detail.get']
    check("API_ACTIONS 에 v1.8.0 API 11종 등록",
          all(("'%s':" % a) in code_text for a in acts), [a for a in acts if ("'%s':" % a) not in code_text])
    check("CacheService 스냅샷 캐시 우회: 업무일지 표는 wlRead_ 만 사용(snapshotPut_/cachePutBig_ 미호출)",
          'function wlRead_(key)' in code_text and 'snapshotPut_(key, rows)' not in code_text.split('var WORKLOG_SHEETS = {', 1)[1].split('var API_ACTIONS = {', 1)[0])
    check("README: v1.8.0 1차 MVP 절 · 보존 3년(1095일) · 상담 상세 제한 저장소 · 정책 4가지 문서화",
          '## v1.8.0' in readme and 'RETENTION_DAYS = 1095' in readme and 'WORKLOG_RESTRICTED_DB_ID' in readme
          and '담임목사' in readme and '행정목사' in readme and 'approval_preserved' in readme and 'member_id' in readme)

    env = T.Env()
    T.set_kst(env, datetime.fromisoformat('2026-12-31T10:00:00+09:00'))   # 목 10:00 (업무 시간)
    env.ctx.eval('__driveItem("folder", "인천성산교회 행정 파일 공용", ""); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_NAME", "테스트관리자"); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_ROLE", "목사");')
    env.fn('firstSetup')
    admin = json.loads(env.fn('showSetupInfo'))['adminInviteUrl'].split('#token=')[1]
    me_admin = env.ok('sync', admin)['me']
    id_admin = me_admin['id']

    pA = env.ok('member.add', admin, name='박은혜', role='목사', group='pastor')['member']
    pB = env.ok('member.add', admin, name='이지혜', role='목사', group='pastor')['member']
    senior = env.ok('member.add', admin, name='최담임', role='담임목사', group='pastor')['member']
    pastAdmin = env.ok('member.add', admin, name='정행정', role='행정목사', group='pastor')['member']
    staff = env.ok('member.add', admin, name='김사무', role='간사', group='office')['member']
    tA, tB, tS, tPA, tStaff = pA['token'], pB['token'], senior['token'], pastAdmin['token'], staff['token']
    idA, idB, idS, idPA, idStaff = pA['id'], pB['id'], senior['id'], pastAdmin['id'], staff['id']

    add_scope(env, idA, parishes='은혜')
    add_scope(env, idB, parishes='지혜')
    add_scope(env, idS, view_all='Y')                       # 담임목사 — 전체 열람
    add_scope(env, idPA, parishes='은혜,지혜')                # 행정목사 — 두 교구 담당
    add_scope(env, idStaff, depts='사무실')

    # =================================================================
    # ① 교적 등록 — 서버 발급 불변 member_id(정책 4) · 이름은 키가 아님
    # =================================================================
    imp = json.loads(env.fn('worklogImportMembers', [
        {'name': '홍길동', 'grand_parish': '1대교구', 'parish': '은혜', 'cell': '1속', 'title_raw': '권사(원로)속장', 'affiliation_year': '2026', 'status': 'ACTIVE', 'gender': '남', 'age': '70대', 'household_head': '홍길동'},
        {'name': '홍길동', 'grand_parish': '1대교구', 'parish': '은혜', 'cell': '2속', 'title_raw': '집사(타)', 'affiliation_year': '2026', 'status': 'ACTIVE'},
        {'name': '김새가족', 'grand_parish': '1대교구', 'parish': '은혜', 'cell': '1속', 'title_raw': '성도', 'affiliation_year': '2026', 'status': 'ACTIVE'},
    ]))
    ids = imp['created']
    check("정책 4: member_id 없는 3행 → 서버가 M-000001·M-000002·M-000003 발급(같은 이름 홍길동 2명도 서로 다른 번호)",
          ids == ['M-000001', 'M-000002', 'M-000003'], imp)
    crm_headers = main_table_cells(env, '교적')[0]
    check("교적 시트 머리글: member_id·name·gender·relation·member_type·age·title·title_raw·title_tags·grand_parish·parish·cell·affiliation_year·household_head·status·updated_at (교적고유번호 열 없음)",
          crm_headers == ['member_id', 'name', 'gender', 'relation', 'member_type', 'age', 'title', 'title_raw', 'title_tags', 'grand_parish', 'parish', 'cell', 'affiliation_year', 'household_head', 'status', 'updated_at'], crm_headers)
    m1 = rows(env, 'CRM')[0]
    check("title_raw 정규화: '권사(원로)속장' → title '권사' · title_tags '원로,속장'",
          m1['title'] == '권사' and '원로' in m1['title_tags'] and '속장' in m1['title_tags'], m1)
    # 같은 member_id 재등록 → id 불변 · 내용만 갱신
    imp2 = json.loads(env.fn('worklogImportMembers', [
        {'member_id': 'M-000002', 'name': '홍길동', 'grand_parish': '1대교구', 'parish': '은혜', 'cell': '2속(갱신)', 'title_raw': '집사(타)', 'affiliation_year': '2026', 'status': 'ACTIVE'},
    ]))
    r2 = [r for r in rows(env, 'CRM') if r['member_id'] == 'M-000002'][0]
    check("정책 4: 같은 member_id 재등록은 번호 불변·필드만 갱신(updated 목록) · 이름 홍길동으로 다른 행을 건드리지 않음",
          imp2['updated'] == ['M-000002'] and r2['cell'] == '2속(갱신)' and rows(env, 'CRM')[0]['cell'] == '1속' and len(rows(env, 'CRM')) == 3, (imp2, r2))
    # 이름만 같고 member_id 없는 행 → 새 번호 발급(이름으로 합치지 않는다)
    imp3 = json.loads(env.fn('worklogImportMembers', [
        {'name': '홍길동', 'grand_parish': '2대교구', 'parish': '지혜', 'cell': '5속', 'affiliation_year': '2026', 'status': 'ACTIVE'},
    ]))
    check("정책 4: member_id 없이 같은 이름 홍길동 추가 → M-000004 새 번호(이름으로 기존 행에 합치지 않음 · 총 4행)",
          imp3['created'] == ['M-000004'] and len(rows(env, 'CRM')) == 4, imp3)
    added = env.ok('worklog.member.add', admin, member={'name': '홍길동', 'parish': '은혜', 'cell': '3속', 'grand_parish': '1대교구', 'title_raw': '장로(원로)', 'affiliation_year': '2026'})['member']
    check("정책 4: worklog.member.add(관리자)도 서버가 M-000005 발급 · 응답에 member_id·title '장로'",
          added['member_id'] == 'M-000005' and added['title'] == '장로' and '원로' in added['title_tags'], added)
    nonadm = env.call_raw('worklog.member.add', tA, member={'name': '몰래', 'parish': '은혜'})
    check("worklog.member.add: 비관리자 → FORBIDDEN",
          nonadm['ok'] is False and nonadm['code'] == 'FORBIDDEN', nonadm)
    # M-000002 셀을 원래대로(2속) — 아래 테스트 가독성
    env.fn('worklogImportMembers', [{'member_id': 'M-000002', 'name': '홍길동', 'grand_parish': '1대교구', 'parish': '은혜', 'cell': '2속', 'title_raw': '집사(타)', 'affiliation_year': '2026', 'status': 'ACTIVE'}])

    # =================================================================
    # ② member.search — 명시적 선택(member_id) · 이름 자동 매칭 금지 · 최소 정보
    # =================================================================
    sr = env.ok('member.search', tA, q='홍길동')
    sr_ids = [x['member_id'] for x in sr['members']]
    check("member.search(pA·은혜): '홍길동' → 은혜 교구 3명이 member_id(M-000001·M-000002·M-000005)·속회로 구분되어 목록 반환 · auto_matched false",
          sr_ids == ['M-000001', 'M-000002', 'M-000005'] and sr['auto_matched'] is False and 'match' not in sr
          and sr['members'][0]['cell'] == '1속' and sr['members'][1]['cell'] == '2속' and sr['members'][2]['cell'] == '3속'
          and '홍길동' in sr['members'][0]['name'], sr)
    check("member.search 응답 최소 정보: 민감 개인정보(gender·age·relation·household_head) 미포함",
          all(not any(k in x for k in ('gender', 'age', 'relation', 'household_head')) for x in sr['members']), sr['members'][:1])
    sradm = env.ok('member.search', admin, q='홍길동')
    check("member.search(관리자): '홍길동' 전체 범위 → 3명(M-000001·2·4·5 중 4명? 은혜2·지혜1·은혜3속1 = 4명) 서로 다른 member_id",
          sorted(x['member_id'] for x in sradm['members']) == ['M-000001', 'M-000002', 'M-000004', 'M-000005'], [x['member_id'] for x in sradm['members']])
    sr_q = env.ok('member.search', tA, q='은혜 1속')
    check("member.search 교구·속회 검색('은혜 1속'): 은혜 1속(홍길동 M-000001 · 김새가족 M-000003)만",
          sorted(x['member_id'] for x in sr_q['members']) == ['M-000001', 'M-000003'], sr_q)
    sr_b = env.ok('member.search', tB, q='홍길동')
    check("member.search(pB·지혜): 은혜 교구 홍길동은 범위 밖 → 지혜 홍길동 M-000004 만",
          [x['member_id'] for x in sr_b['members']] == ['M-000004'], sr_b)
    sr_staff = env.ok('member.search', tStaff, q='홍길동')
    check("member.search(사무직원·범위 없음): 범위 밖이라 0건(자동 매칭 없음)",
          sr_staff['count'] == 0 and sr_staff['members'] == [], sr_staff)

    # =================================================================
    # ③ 정책 5 — 상담 상세 fail-closed (제한 저장소 미설정)
    # =================================================================
    n_wl0 = len(rows(env, 'WORKLOGS'))
    fail0 = env.call_raw('worklog.submit', tA, idempotencyKey='k-nodb-1', workDate='2026-12-31',
                         items=[submit_item('홍길동 권사님 댁 심방', [mem('M-000001', '심방', '공개 요약', '', SECRET_DETAIL_FAIL, [idS])])])
    check("fail-closed: WORKLOG_RESTRICTED_DB_ID 미설정 + 상담 상세 포함 제출 → DETAIL_UNAVAILABLE 거절",
          fail0['ok'] is False and fail0['code'] == 'DETAIL_UNAVAILABLE', fail0)
    check("fail-closed: 거절 시 업무일지·항목·연결·목회이력·요청키 행 0건(메인 시트로 대체 저장 안 함)",
          len(rows(env, 'WORKLOGS')) == n_wl0 and len(rows(env, 'ITEMS')) == 0 and len(rows(env, 'LINKS')) == 0
          and len(rows(env, 'HISTORY')) == 0 and len(rows(env, 'IDEMPOTENCY')) == 0
          and SECRET_DETAIL_FAIL not in all_main_db_cells(env), len(rows(env, 'WORKLOGS')))
    nodb_get = env.call_raw('pastoral.detail.get', tS, historyId='ph_any')
    check("fail-closed: 제한 저장소 없을 때 pastoral.detail.get → NOT_FOUND_OR_DENIED(존재 여부 비노출)",
          nodb_get['ok'] is False and nodb_get['code'] == 'NOT_FOUND_OR_DENIED'
          and nodb_get['error'] == '상담 상세가 없거나 열람 권한이 없습니다.', nodb_get)

    # 제한 저장소 설정(편집기 1회 실행 함수)
    rdb_id = env.fn('setupWorklogRestrictedDb')
    check("setupWorklogRestrictedDb: 별도 스프레드시트 생성 · WORKLOG_RESTRICTED_DB_ID 설정 · 전용 시트 '상담상세보안'",
          bool(rdb_id) and env.ctx.eval('PropertiesService.getScriptProperties().getProperty("WORKLOG_RESTRICTED_DB_ID")') == rdb_id
          and '상담상세보안' in env.ctx.eval('JSON.stringify(Object.keys(__env.dbs).map(function(k){return __env.dbs[k].sheets.map(function(s){return s.name;}).join(",");}))'), rdb_id)
    main_db_id = env.ctx.eval('PropertiesService.getScriptProperties().getProperty("WT_DB_ID")')
    check("상담 상세 저장소는 메인 DB 가 아닌 별도 스프레드시트(격리)",
          rdb_id != main_db_id and bool(rdb_id), (rdb_id, main_db_id))

    # =================================================================
    # ④ 엣지 5 — 제출 · 상담 상세 비공개 전 경로 차단
    # =================================================================
    sub1 = env.ok('worklog.submit', tA, idempotencyKey='k-sub-1', workDate='2026-12-31',
                  items=[submit_item('홍길동 권사님 댁 심방 · 건강 확인', [mem('M-000001', '심방', '공개 요약: 건강 확인 및 기도', '2027-01-05', SECRET_DETAIL_1, [idS])])])
    wl1 = sub1['worklog']
    check("worklog.submit: 제출됨 · version 1 · 항목 1 · 연결 성도 M-000001 · 역사 1건 ACTIVE",
          wl1['status'] == 'SUBMITTED' and wl1['version'] == 1 and len(wl1['items']) == 1
          and wl1['items'][0]['members'][0]['member_id'] == 'M-000001' and len(wl1['histories']) == 1
          and wl1['histories'][0]['status'] == 'ACTIVE' and wl1['histories'][0]['category'] == '심방', wl1)
    h1 = wl1['histories'][0]
    check("목회이력: 공개 요약·후속 일정·조직 스냅샷(1대교구/은혜/1속/2026) 저장 · 담당자 pA",
          h1['public_summary'] == '공개 요약: 건강 확인 및 기도' and h1['follow_up_date'] == '2027-01-05'
          and h1['org_grand_parish_snapshot'] == '1대교구' and h1['org_parish_snapshot'] == '은혜'
          and h1['org_cell_snapshot'] == '1속' and h1['org_year_snapshot'] == '2026' and h1['pastor_id'] == idA, h1)
    check("응답 JSON 어디에도 상담 상세 원문·detail_text 필드 없음",
          SECRET_DETAIL_1 not in json.dumps(sub1, ensure_ascii=False) and 'detail_text' not in json.dumps(sub1, ensure_ascii=False))
    main_dump = all_main_db_cells(env)
    check("메인 DB(+제한 DB 외) 전 시트 셀 어디에도 상담 상세 원문 없음(공개 요약은 있음)",
          SECRET_DETAIL_1 not in main_dump and '공개 요약: 건강 확인 및 기도' in main_dump)
    rdb_cells = main_table_cells(env, '상담상세보안')
    check("상담 상세는 제한 저장소 '상담상세보안' 시트에만 저장(history_id·allowed_user_ids JSON)",
          any(r[0] == h1['history_id'] and r[1] == SECRET_DETAIL_1 for r in rdb_cells), rdb_cells[:2])

    # CacheService·props 에 민감 정보 없음
    cd = cache_dump(env)
    check("CacheService·ScriptProperties 어디에도 상담 상세·교적 이름·공개 요약 캐시 없음(업무일지 표는 스냅샷 캐시 미사용)",
          SECRET_DETAIL_1 not in cd and '홍길동' not in cd and '공개 요약: 건강 확인 및 기도' not in cd, [k for k in ['상담상세-비밀', '홍길동', '공개 요약'] if k in cd])

    # 목록·상세·검색·이력·sync 응답에 상세 없음
    lst = env.ok('worklog.list', tA)
    wg = env.ok('worklog.get', tA, worklogId=wl1['worklog_id'])
    ph = env.ok('pastoral.history', tA, memberId='M-000001')
    ms = env.ok('member.search', admin, q='홍길동')
    sy = env.ok('sync', tA)
    check("worklog.list·worklog.get·pastoral.history·member.search·sync 응답 어디에도 상담 상세 없음",
          all(SECRET_DETAIL_1 not in json.dumps(x, ensure_ascii=False) for x in (lst, wg, ph, ms, sy)))
    check("sync 응답에는 업무일지·교적 데이터 자체가 없음(기존 sync 스키마 불변 — worklogs/멤버 없음)",
          'worklogs' not in sy and 'histories' not in sy and 'M-000001' not in json.dumps(sy, ensure_ascii=False), list(sy.keys()))
    check("worklog.get 응답에 hasDetail 같은 존재 힌트 없음 · histories 에 detail 키 없음",
          'hasDetail' not in json.dumps(wg) and 'has_detail' not in json.dumps(wg)
          and all('detail' not in h for h in wg['worklog']['histories']), list(wg['worklog']['histories'][0].keys()))
    check("pastoral.history: 공개 요약은 보이고 상담 상세·hasDetail 없음(인가된 pA)",
          len(ph['histories']) == 1 and ph['histories'][0]['public_summary'] == '공개 요약: 건강 확인 및 기도'
          and 'hasDetail' not in json.dumps(ph))

    # 감사로그 meta_json 위생
    audits = rows(env, 'AUDIT')
    audit_dump = json.dumps(audits, ensure_ascii=False)
    check("감사로그 존재: CREATE·READ 등 기록 · meta_json 어디에도 상담 상세·성도 이름 없음",
          any(a['action'] == 'CREATE' and a['target_type'] == 'WORKLOG' for a in audits)
          and any(a['action'] == 'READ' and a['target_id'] == wl1['worklog_id'] for a in audits)
          and SECRET_DETAIL_1 not in audit_dump and '홍길동' not in audit_dump
          and all('detail' not in str(a.get('meta_json', '')) for a in audits), audit_dump[:400])

    # pastoral.detail.get — 비인가자에게는 존재 여부와 무관하게 같은 응답
    denied_b = env.call_raw('pastoral.detail.get', tB, historyId=h1['history_id'])
    denied_admin = env.call_raw('pastoral.detail.get', admin, historyId=h1['history_id'])
    denied_none = env.call_raw('pastoral.detail.get', tB, historyId='ph_does_not_exist')
    denied_staff = env.call_raw('pastoral.detail.get', tStaff, historyId=h1['history_id'])
    shape = lambda r: (r.get('ok'), r.get('code'), r.get('error'))
    check("pastoral.detail.get: 비인가자(pB·관리자(목사)·사무직원)와 없는 historyId 응답이 완전히 동일(NOT_FOUND_OR_DENIED)",
          shape(denied_b) == shape(denied_admin) == shape(denied_none) == shape(denied_staff) == (False, 'NOT_FOUND_OR_DENIED', '상담 상세가 없거나 열람 권한이 없습니다.')
          and SECRET_DETAIL_1 not in json.dumps([denied_b, denied_admin, denied_none, denied_staff], ensure_ascii=False),
          (shape(denied_b), shape(denied_none), shape(denied_admin)))
    denies_b = [a for a in rows(env, 'AUDIT') if a['action'] == 'DENY' and a['actor_id'] == idB]
    check("비인가 pastoral.detail.get 시도 → DENY 감사 로그 기록(상대방 id·사유만, 상세 없음)",
          len(denies_b) >= 1 and SECRET_DETAIL_1 not in json.dumps(denies_b), denies_b[:1])

    ok_s = env.ok('pastoral.detail.get', tS, historyId=h1['history_id'])
    ok_a = env.ok('pastoral.detail.get', tA, historyId=h1['history_id'])
    check("지정 권한자(담임목사·작성자 pA)는 상담 상세 열람 가능 · READ_DETAIL 감사 로그 기록",
          ok_s['detail_text'] == SECRET_DETAIL_1 and ok_a['detail_text'] == SECRET_DETAIL_1
          and any(a['action'] == 'READ_DETAIL' and a['actor_id'] == idS and a['target_id'] == h1['history_id'] for a in rows(env, 'AUDIT')))
    rd_audits = [a for a in rows(env, 'AUDIT') if a['action'] == 'READ_DETAIL']
    check("READ_DETAIL 감사 meta 는 history_id·member_id·item_id 식별자만(상세 원문·성도 이름 없음)",
          all(SECRET_DETAIL_1 not in a['meta_json'] and '홍길동' not in a['meta_json'] for a in rd_audits), rd_audits[:1])
    # 제한 저장소 설정을 잠시 지우면 fail-closed
    env.ctx.eval('PropertiesService.getScriptProperties().deleteProperty("WORKLOG_RESTRICTED_DB_ID")')
    fc = env.call_raw('pastoral.detail.get', tS, historyId=h1['history_id'])
    env.ctx.eval('PropertiesService.getScriptProperties().setProperty("WORKLOG_RESTRICTED_DB_ID", %s)' % json.dumps(rdb_id))
    check("WORKLOG_RESTRICTED_DB_ID 가 사라지면 담임목사도 NOT_FOUND_OR_DENIED(fail-closed) · 복구 후 열람 재개",
          fc['ok'] is False and fc['code'] == 'NOT_FOUND_OR_DENIED' and env.ok('pastoral.detail.get', tS, historyId=h1['history_id'])['detail_text'] == SECRET_DETAIL_1, fc)

    # =================================================================
    # ⑤ 엣지 1 — 동명이인 오선택(홍길동 M-000002 잘못 선택) → 정정(REASSIGN_MEMBER)
    # =================================================================
    wrong = env.ok('worklog.submit', tA, idempotencyKey='k-wrong-1', workDate='2026-12-31',
                   items=[submit_item('2속 홍길동 집사님 심방', [mem('M-000002', '심방', '2속 홍길동 집사 심방 요약', '2027-01-08', SECRET_DETAIL_2, [idA])])])
    wl_wrong = wrong['worklog']
    item_w = wl_wrong['items'][0]['item_id']
    old_hist_id = wl_wrong['histories'][0]['history_id']
    check("오선택 제출: M-000002(2속 홍길동)에 목회이력 1건 생성",
          wl_wrong['items'][0]['members'][0]['member_id'] == 'M-000002' and wl_wrong['histories'][0]['member_id'] == 'M-000002')

    bad_re = env.call_raw('worklog.reassignMember', tB, worklogId=wl_wrong['worklog_id'], itemId=item_w,
                          fromMemberId='M-000002', toMemberId='M-000001', reason='남의 일지 정정 시도')
    check("reassign: 작성자·관리자 아닌 pB → 거부(NOT_FOUND_OR_DENIED)", bad_re['ok'] is False and bad_re['code'] == 'NOT_FOUND_OR_DENIED', bad_re)
    same_re = env.call_raw('worklog.reassignMember', tA, worklogId=wl_wrong['worklog_id'], itemId=item_w,
                           fromMemberId='M-000002', toMemberId='M-000002', reason='같은 성도')
    check("reassign: 같은 성도로 정정 → BAD_REQUEST", same_re['ok'] is False and same_re['code'] == 'BAD_REQUEST', same_re)
    noreason = env.call_raw('worklog.reassignMember', tA, worklogId=wl_wrong['worklog_id'], itemId=item_w,
                            fromMemberId='M-000002', toMemberId='M-000001', reason='')
    check("reassign: 사유 없음 → BAD_REQUEST", noreason['ok'] is False and noreason['code'] == 'BAD_REQUEST', noreason)

    re1 = env.ok('worklog.reassignMember', tA, worklogId=wl_wrong['worklog_id'], itemId=item_w,
                 fromMemberId='M-000002', toMemberId='M-000001', reason='동명이인 오선택 정정', idempotencyKey='k-re-1')
    rwl = re1['worklog']
    active_links = [l for l in rows(env, 'LINKS') if l['worklog_id'] == wl_wrong['worklog_id'] and l['status'] == 'ACTIVE']
    all_links = [l for l in rows(env, 'LINKS') if l['worklog_id'] == wl_wrong['worklog_id']]
    hist_w = [h for h in rows(env, 'HISTORY') if h['member_id'] in ('M-000001', 'M-000002') and h['item_id'] == item_w]
    check("reassign: 옛 ACTIVE 연결 CANCELLED · 새 ACTIVE 연결(M-000001) 1개만 · 항목-성도 ACTIVE 중복 0",
          len(active_links) == 1 and active_links[0]['member_id'] == 'M-000001' and len(all_links) == 2
          and sorted(l['status'] for l in all_links) == ['ACTIVE', 'CANCELLED'], all_links)
    check("reassign: 옛 목회이력 CANCELLED(행 보존) · 새 M-000001 목회이력 ACTIVE(스냅샷 1속) · 응답 histories 에 취소·신규 모두 표시",
          len(hist_w) == 2 and sorted(h['status'] for h in hist_w) == ['ACTIVE', 'CANCELLED']
          and [h for h in hist_w if h['status'] == 'ACTIVE'][0]['member_id'] == 'M-000001'
          and [h for h in hist_w if h['status'] == 'ACTIVE'][0]['org_cell_snapshot'] == '1속'
          and [h for h in hist_w if h['status'] == 'CANCELLED'][0]['member_id'] == 'M-000002'
          and len(rwl['histories']) == 2, hist_w)
    re_audit = [a for a in rows(env, 'AUDIT') if a['action'] == 'REASSIGN_MEMBER' and a['target_id'] == wl_wrong['worklog_id']]
    check("reassign: 감사로그 REASSIGN_MEMBER(사유·from/to member_id·link·history 식별자, 이름 없음)",
          len(re_audit) == 1 and re_audit[0]['reason'] == '동명이인 오선택 정정'
          and json.loads(re_audit[0]['meta_json'])['from_member_id'] == 'M-000002'
          and json.loads(re_audit[0]['meta_json'])['to_member_id'] == 'M-000001'
          and '홍길동' not in re_audit[0]['meta_json'] and SECRET_DETAIL_2 not in re_audit[0]['meta_json'], re_audit)
    new_hist_id = [h for h in hist_w if h['status'] == 'ACTIVE'][0]['history_id']
    old_detail_gone = env.call_raw('pastoral.detail.get', tA, historyId=old_hist_id)
    new_detail = env.ok('pastoral.detail.get', tA, historyId=new_hist_id)
    rdb_after = main_table_cells(env, '상담상세보안')
    check("reassign: 상담 상세는 새 이력으로 이동(옛 history_id 상세 삭제 · 새 history_id 에만 원문 1건)",
          new_detail['detail_text'] == SECRET_DETAIL_2 and old_detail_gone['ok'] is False
          and old_detail_gone['code'] == 'NOT_FOUND_OR_DENIED'
          and sum(1 for r in rdb_after if r[1] == SECRET_DETAIL_2) == 1, rdb_after)
    # 재시도(같은 키) → 최초 결과 반환 · 중복 연결/이력 없음
    re1b = env.ok('worklog.reassignMember', tA, worklogId=wl_wrong['worklog_id'], itemId=item_w,
                  fromMemberId='M-000002', toMemberId='M-000001', reason='동명이인 오선택 정정', idempotencyKey='k-re-1')
    check("reassign 재시도(같은 키): idempotent 재생 · LINK·HISTORY 행 추가 0",
          re1b.get('idempotent') is True and len([l for l in rows(env, 'LINKS') if l['worklog_id'] == wl_wrong['worklog_id']]) == 2
          and len([h for h in rows(env, 'HISTORY') if h['item_id'] == item_w]) == 2, re1b.get('idempotent'))

    # =================================================================
    # ⑥ 엣지 3 — 멱등성(더블 클릭·재시도) · 중복 거절 · 부분 실패 보상 롤백
    # =================================================================
    before = (len(rows(env, 'WORKLOGS')), len(rows(env, 'ITEMS')), len(rows(env, 'LINKS')), len(rows(env, 'HISTORY')))
    payload = dict(idempotencyKey='k-idem-1', workDate='2026-12-31',
                   items=[submit_item('새가족 돌봄 전화', [mem('M-000003', '새가족', '새가족 첫 전화 연결', '2027-01-03')])])
    s_first = env.ok('worklog.submit', tA, **payload)
    s_again = env.ok('worklog.submit', tA, **payload)
    after = (len(rows(env, 'WORKLOGS')), len(rows(env, 'ITEMS')), len(rows(env, 'LINKS')), len(rows(env, 'HISTORY')))
    check("엣지 3: 같은 idempotencyKey 두 번 제출 → 최초 결과 재생(idempotent true·같은 worklog_id) · 업무일지·항목·연결·이력 각 +1(중복 0)",
          s_again.get('idempotent') is True and s_again['worklog']['worklog_id'] == s_first['worklog']['worklog_id']
          and (after[0] - before[0], after[1] - before[1], after[2] - before[2], after[3] - before[3]) == (1, 1, 1, 1), (before, after))
    conflict = env.call_raw('worklog.submit', tA, idempotencyKey='k-idem-1', workDate='2026-12-31',
                            items=[submit_item('내용을 바꿔 다시 보냄', [mem('M-000003', '새가족', '다른 요약')])])
    check("엣지 3: 같은 키에 다른 내용 → IDEMPOTENCY_CONFLICT 거절 · 행 추가 0",
          conflict['ok'] is False and conflict['code'] == 'IDEMPOTENCY_CONFLICT'
          and len(rows(env, 'WORKLOGS')) == after[0] and len(rows(env, 'HISTORY')) == after[3], conflict)
    nokey = env.call_raw('worklog.submit', tA, workDate='2026-12-31', items=[submit_item('키 없음', [])])
    check("엣지 3: idempotencyKey 없음 → BAD_REQUEST", nokey['ok'] is False and nokey['code'] == 'BAD_REQUEST', nokey)
    dupmem = env.call_raw('worklog.submit', tA, idempotencyKey='k-dup-1', workDate='2026-12-31',
                          items=[submit_item('같은 성도 두 번', [mem('M-000001', '심방', 'a'), mem('M-000001', '전화', 'b')])])
    check("엣지 3: 한 항목에 같은 성도 중복 연결 → DUPLICATE_MEMBER 거절(중복 이력 방지)",
          dupmem['ok'] is False and dupmem['code'] == 'DUPLICATE_MEMBER', dupmem)
    # 임시저장 멱등
    d1 = env.ok('worklog.saveDraft', tA, idempotencyKey='k-draft-1', workDate='2026-12-31',
                items=[submit_item('임시저장 초안 항목', [mem('M-000003', '전화', '전화 예정 요약')], work_type='전화', progress='예정')])
    d2 = env.ok('worklog.saveDraft', tA, idempotencyKey='k-draft-1', workDate='2026-12-31',
                items=[submit_item('임시저장 초안 항목', [mem('M-000003', '전화', '전화 예정 요약')], work_type='전화', progress='예정')])
    d_id = d1['worklog']['worklog_id']
    d_rows = [w for w in rows(env, 'WORKLOGS') if w['worklog_id'] == d_id]
    check("임시저장 멱등: 같은 키 두 번 → worklog_id 동일·version 1 유지·DRAFT 행 1개 · 임시저장은 목회이력 미생성",
          d2.get('idempotent') is True and d2['worklog']['worklog_id'] == d_id and len(d_rows) == 1 and d_rows[0]['status'] == 'DRAFT'
          and d_rows[0]['version'] == 1 and not [h for h in rows(env, 'HISTORY') if h['item_id'] == d1['worklog']['items'][0]['item_id']], d_rows)
    check("임시저장은 작성자 외에는 안 보임: pB worklog.get → NOT_FOUND_OR_DENIED · pB·관리자 목록에도 없음",
          env.call_raw('worklog.get', tB, worklogId=d_id)['code'] == 'NOT_FOUND_OR_DENIED'
          and d_id not in [w['worklog_id'] for w in env.ok('worklog.list', tB)['worklogs']]
          and d_id not in [w['worklog_id'] for w in env.ok('worklog.list', admin)['worklogs']])
    # 임시저장 수정(새 키) → 버전 증가
    it_d = d1['worklog']['items'][0]['item_id']
    d3 = env.ok('worklog.saveDraft', tA, worklogId=d_id, idempotencyKey='k-draft-2', workDate='2026-12-31',
                items=[{'itemId': it_d, 'workType': '전화', 'content': '임시저장 초안 항목(수정)', 'progressStatus': '진행중', 'isIncomplete': 'N',
                        'members': [mem('M-000003', '전화', '전화 예정 요약')]}])
    check("임시저장 수정: 같은 초안 worklogId + 새 키 → version 2 · 항목 내용 갱신(행 1개)",
          d3['worklog']['version'] == 2 and d3['worklog']['items'][0]['content'] == '임시저장 초안 항목(수정)'
          and len([w for w in rows(env, 'WORKLOGS') if w['worklog_id'] == d_id]) == 1, d3['worklog'])
    # 임시저장 → 제출 전환
    d4 = env.ok('worklog.submit', tA, worklogId=d_id, idempotencyKey='k-draft-sub', workDate='2026-12-31',
                items=[{'itemId': it_d, 'workType': '전화', 'content': '임시저장 초안 항목(수정)', 'progressStatus': '완료', 'isIncomplete': 'N',
                        'members': [mem('M-000003', '전화', '전화 예정 요약')]}])
    check("임시저장 → 제출: 같은 worklog 행이 SUBMITTED·version 3 · 목회이력 1건 생성(전화)",
          d4['worklog']['status'] == 'SUBMITTED' and d4['worklog']['version'] == 3
          and len(d4['worklog']['histories']) == 1 and d4['worklog']['histories'][0]['category'] == '전화', d4['worklog'])
    # 부분 실패 주입 → 보상 롤백
    snap = (len(rows(env, 'WORKLOGS')), len(rows(env, 'ITEMS')), len(rows(env, 'LINKS')), len(rows(env, 'HISTORY')),
            len(rows(env, 'AUDIT')), len(rows(env, 'IDEMPOTENCY')), len(main_table_cells(env, '상담상세보안')))
    env.ctx.eval('var __wlOrigAppend = wlWriteAppend_; wlWriteAppend_ = function (key, obj) { if (key === "HISTORY") { wlWriteAppend_ = __wlOrigAppend; throw new Error("injected-failure"); } return __wlOrigAppend(key, obj); };')
    inj = env.call_raw('worklog.submit', tA, idempotencyKey='k-fail-1', workDate='2026-12-31',
                       items=[submit_item('중간 실패 시험', [mem('M-000001', '심방', '중간 실패 요약', '', SECRET_DETAIL_FAIL, [idA])])])
    after_inj = (len(rows(env, 'WORKLOGS')), len(rows(env, 'ITEMS')), len(rows(env, 'LINKS')), len(rows(env, 'HISTORY')),
                 len(rows(env, 'AUDIT')), len(rows(env, 'IDEMPOTENCY')), len(main_table_cells(env, '상담상세보안')))
    check("엣지 3 부분 실패: 목회이력 쓰기에서 예외 → 요청 실패 · 업무일지·항목·연결·이력·감사·요청키·제한DB 상세까지 전부 원복(고아 이력 0)",
          inj['ok'] is False and after_inj == snap and SECRET_DETAIL_FAIL not in all_main_db_cells(env), (snap, after_inj, inj))
    env.ctx.eval('wlWriteAppend_ = __wlOrigAppend;')
    retry = env.ok('worklog.submit', tA, idempotencyKey='k-fail-1', workDate='2026-12-31',
                   items=[submit_item('중간 실패 시험', [mem('M-000001', '심방', '중간 실패 요약', '', SECRET_DETAIL_FAIL, [idA])])])
    check("엣지 3 부분 실패 후 같은 키 재시도: 성공(요청키도 롤백돼 재사용 가능) · 업무일지 +1 · 이력 +1 · 상세 +1",
          retry['worklog']['status'] == 'SUBMITTED' and len(rows(env, 'WORKLOGS')) == snap[0] + 1
          and len(rows(env, 'HISTORY')) == snap[3] + 1 and len(main_table_cells(env, '상담상세보안')) == snap[6] + 1, retry['worklog']['worklog_id'])

    # =================================================================
    # ⑦ 엣지 2 + 정책 2 — 제출 일지 수정(버전·사유·결재 유지) · 소프트 삭제
    # =================================================================
    ed = env.ok('worklog.submit', tA, idempotencyKey='k-ed-1', workDate='2026-12-30',
                items=[submit_item('연말 심방 일정 확인', [mem('M-000001', '심방', '일정 확인 요약', '2027-01-10', '편집 전 상세 x1', [idA])])])
    ewl = ed['worklog']
    eid = ewl['worklog_id']
    eitem = ewl['items'][0]['item_id']
    ehist = ewl['histories'][0]['history_id']
    # 결재 완료 상태를 모의(2차 결재 연동 훅: 결재 시트에 APPROVED 행)
    env.ctx.eval('wlWriteAppend_("APPROVALS", %s)' % json.dumps({'approval_id': 'ap_test_1', 'target_type': 'WORKLOG', 'target_id': eid,
                                                                   'approver_id': idS, 'status': 'APPROVED', 'reason': '확인', 'decided_at': '2026-12-31T09:00:00+09:00', 'updated_at': '2026-12-31T09:00:00+09:00'}, ensure_ascii=False))
    appr_before = main_table_cells(env, '결재')

    noreason_u = env.call_raw('worklog.update', tA, worklogId=eid, idempotencyKey='k-ed-noreason', workDate='2026-12-30',
                              reason='', items=[{'itemId': eitem, 'workType': '심방', 'content': '내용 바꿈', 'progressStatus': '완료', 'isIncomplete': 'N',
                                                 'members': [mem('M-000001', '심방', '요약 바뀜')]}])
    check("엣지 2: 제출 일지 수정 시 변경 사유 없음 → BAD_REQUEST · 버전·행 변화 0",
          noreason_u['ok'] is False and noreason_u['code'] == 'BAD_REQUEST'
          and [w for w in rows(env, 'WORKLOGS') if w['worklog_id'] == eid][0]['version'] == 1, noreason_u)
    nonauthor = env.call_raw('worklog.update', tB, worklogId=eid, idempotencyKey='k-ed-b', reason='남의 일지',
                             items=[{'itemId': eitem, 'workType': '심방', 'content': 'x', 'progressStatus': '완료', 'isIncomplete': 'N', 'members': []}])
    check("엣지 2: 작성자가 아닌 pB 수정 → NOT_FOUND_OR_DENIED · DENY 감사",
          nonauthor['ok'] is False and nonauthor['code'] == 'NOT_FOUND_OR_DENIED'
          and any(a['action'] == 'DENY' and a['actor_id'] == idB and a['target_id'] == eid for a in rows(env, 'AUDIT')), nonauthor)
    remove_item = env.call_raw('worklog.update', tA, worklogId=eid, idempotencyKey='k-ed-rm', reason='항목 삭제 시도',
                               workDate='2026-12-30', items=[submit_item('다른 새 항목', [])])
    check("엣지 2: 제출된 일지에서 기존 항목을 빼고 수정 → BAD_REQUEST(물리 삭제 금지) · 원래 항목 유지",
          remove_item['ok'] is False and remove_item['code'] == 'BAD_REQUEST'
          and any(i['item_id'] == eitem and i['content'] == '연말 심방 일정 확인' for i in rows(env, 'ITEMS')), remove_item)

    rev_before = len(rows(env, 'REVISIONS'))
    up1 = env.ok('worklog.update', tA, worklogId=eid, idempotencyKey='k-ed-2', workDate='2026-12-30', reason='심방 요약 보완 · 새가족 추가',
                 items=[{'itemId': eitem, 'workType': '심방', 'content': '연말 심방 일정 확인(보완)', 'progressStatus': '완료', 'isIncomplete': 'N',
                         'nextSchedule': '2027-01-10', 'coopRequest': '차량 협조',
                         'members': [mem('M-000001', '심방', '일정 확인 요약(보완)'), mem('M-000003', '새가족', '연말 새가족 인사', '2027-01-06')]}])
    uwl = up1['worklog']
    check("엣지 2+정책 2: 수정 → version 2 · previous_version 1 · 사유 저장(일지버전 스냅샷) · 원본 항목 행 유지 + 새 항목 없이 연결 1개 추가",
          uwl['version'] == 2 and up1.get('previous_version') == 1 and up1.get('approval_preserved') is True
          and up1.get('approval_status') == 'APPROVED' and len(uwl['items']) == 1
          and uwl['items'][0]['content'] == '연말 심방 일정 확인(보완)'
          and len(uwl['items'][0]['members']) == 2 and len(rows(env, 'ITEMS')) >= 1, (uwl['version'], up1.get('approval_preserved')))
    revs = rows(env, 'REVISIONS')
    check("엣지 2: 변경 전 스냅샷을 새 버전으로 보존(일지버전 +1 · version 1 · 사유 · 스냅샷에 상세·성도 이름 없음)",
          len(revs) == rev_before + 1 and revs[-1]['worklog_id'] == eid and revs[-1]['version'] == 1
          and revs[-1]['reason'] == '심방 요약 보완 · 새가족 추가' and '편집 전 상세 x1' not in revs[-1]['snapshot_json']
          and '홍길동' not in revs[-1]['snapshot_json'], revs[-1])
    check("엣지 2: 기존 목회이력 갱신(version 2·요약 보완) · 새 성도 M-000003 목회이력 신규 ACTIVE(새가족) · 연결 2개 모두 ACTIVE",
          [h for h in rows(env, 'HISTORY') if h['history_id'] == ehist][0]['public_summary'] == '일정 확인 요약(보완)'
          and [h for h in rows(env, 'HISTORY') if h['history_id'] == ehist][0]['version'] == 2
          and any(h['member_id'] == 'M-000003' and h['status'] == 'ACTIVE' and h['category'] == '새가족' and h['item_id'] == eitem for h in rows(env, 'HISTORY'))
          and len([l for l in rows(env, 'LINKS') if l['worklog_id'] == eid and l['status'] == 'ACTIVE']) == 2)
    check("정책 2: 결재 완료 일지 수정 후에도 결재 행은 글자 하나 바뀌지 않음(무효화 없음) · 응답 approval_preserved true",
          main_table_cells(env, '결재') == appr_before and up1['approval_preserved'] is True
          and any(a['approval_id'] == 'ap_test_1' and a['status'] == 'APPROVED' for a in rows(env, 'APPROVALS')))
    up_audits = [a for a in rows(env, 'AUDIT') if a['action'] == 'UPDATE' and a['target_id'] == eid and a['actor_id'] == idA]
    check("정책 2: 수정 감사 UPDATE 기록(사유·previous_version·version·approval_preserved) · 상세·이름 없음",
          any(a['reason'] == '심방 요약 보완 · 새가족 추가' and json.loads(a['meta_json']).get('approval_preserved') is True
              and json.loads(a['meta_json']).get('previous_version') == 1 and json.loads(a['meta_json']).get('version') == 2 for a in up_audits)
          and all('편집 전 상세 x1' not in a['meta_json'] for a in rows(env, 'AUDIT')), up_audits[-1:])
    # 같은 수정 키 재시도 → 재생(중복 없음)
    up1b = env.ok('worklog.update', tA, worklogId=eid, idempotencyKey='k-ed-2', workDate='2026-12-30', reason='심방 요약 보완 · 새가족 추가',
                  items=[{'itemId': eitem, 'workType': '심방', 'content': '연말 심방 일정 확인(보완)', 'progressStatus': '완료', 'isIncomplete': 'N',
                          'nextSchedule': '2027-01-10', 'coopRequest': '차량 협조',
                          'members': [mem('M-000001', '심방', '일정 확인 요약(보완)'), mem('M-000003', '새가족', '연말 새가족 인사', '2027-01-06')]}])
    check("수정 재시도(같은 키): idempotent 재생 · version 2 유지 · 일지버전 추가 0",
          up1b.get('idempotent') is True and up1b['worklog']['version'] == 2 and len(rows(env, 'REVISIONS')) == rev_before + 1, up1b.get('idempotent'))
    # 상세 유지: 편집 때 detailText 를 안 보내도 기존 상담 상세 보존
    check("수정 시 상담 상세 미전송 → 기존 상담 상세 보존(pA 열람 '편집 전 상세 x1')",
          env.ok('pastoral.detail.get', tA, historyId=ehist)['detail_text'] == '편집 전 상세 x1')

    # 소프트 삭제 — 어떤 행도 물리 삭제하지 않는다
    counts_before_del = {'WL': len(rows(env, 'WORKLOGS')), 'IT': len(rows(env, 'ITEMS')), 'LK': len(rows(env, 'LINKS')),
                         'HI': len(rows(env, 'HISTORY')), 'RD': len(main_table_cells(env, '상담상세보안'))}
    dely_b = env.call_raw('worklog.delete', tB, worklogId=eid, reason='남의 일지 취소', idempotencyKey='k-del-b')
    check("엣지 2: 작성자가 아닌 pB 취소 → NOT_FOUND_OR_DENIED", dely_b['ok'] is False and dely_b['code'] == 'NOT_FOUND_OR_DENIED', dely_b)
    dele = env.ok('worklog.delete', tA, worklogId=eid, reason='작성 오류로 취소', idempotencyKey='k-del-1')
    dwl = dele['worklog']
    counts_after_del = {'WL': len(rows(env, 'WORKLOGS')), 'IT': len(rows(env, 'ITEMS')), 'LK': len(rows(env, 'LINKS')),
                        'HI': len(rows(env, 'HISTORY')), 'RD': len(main_table_cells(env, '상담상세보안'))}
    wrow = [w for w in rows(env, 'WORKLOGS') if w['worklog_id'] == eid][0]
    hrows = [h for h in rows(env, 'HISTORY') if h['item_id'] == eitem]
    lrows = [l for l in rows(env, 'LINKS') if l['worklog_id'] == eid]
    check("엣지 2: 취소는 소프트 삭제 — 상태 DELETED·deleted_at·delete_reason·version 3 · 어떤 행도 물리 삭제 0",
          dwl['status'] == 'DELETED' and bool(wrow['deleted_at']) and wrow['delete_reason'] == '작성 오류로 취소'
          and int(wrow['version']) == 3 and counts_before_del == counts_after_del, (counts_before_del, counts_after_del, wrow))
    check("엣지 2: 취소 시 연결된 목회이력·연결 모두 CANCELLED(행 보존·version+1) · 일지취소 감사 DELETE 기록",
          len(hrows) == 2 and all(h['status'] == 'CANCELLED' for h in hrows)
          and len(lrows) == 2 and all(l['status'] == 'CANCELLED' for l in lrows)
          and any(a['action'] == 'DELETE' and a['target_id'] == eid and a['reason'] == '작성 오류로 취소' for a in rows(env, 'AUDIT')))
    check("엣지 2: 취소된 이력의 상담 상세는 열람 불가(NOT_FOUND_OR_DENIED) · 작성자 worklog.get 은 DELETED 로 보임 · pB 는 못 봄",
          env.call_raw('pastoral.detail.get', tA, historyId=ehist)['code'] == 'NOT_FOUND_OR_DENIED'
          and env.ok('worklog.get', tA, worklogId=eid)['worklog']['status'] == 'DELETED'
          and env.call_raw('worklog.get', tB, worklogId=eid)['code'] == 'NOT_FOUND_OR_DENIED')
    del_again_same = env.ok('worklog.delete', tA, worklogId=eid, reason='작성 오류로 취소', idempotencyKey='k-del-1')
    del_again_new = env.call_raw('worklog.delete', tA, worklogId=eid, reason='또 취소', idempotencyKey='k-del-2')
    check("엣지 2: 같은 키 재취소 → 재생 · 새 키 재취소 → ALREADY_DELETED",
          del_again_same.get('idempotent') is True and del_again_new['ok'] is False and del_again_new['code'] == 'ALREADY_DELETED', del_again_new)

    # =================================================================
    # ⑧ 엣지 4 + 정책 1 — 교구·속회 이동(스냅샷 보존 · 현재 교구 기준 · 과거 이력은 담임·행정목사만)
    # =================================================================
    tr = env.ok('worklog.submit', tA, idempotencyKey='k-tr-1', workDate='2026-12-29',
                items=[submit_item('김새가족 성도 심방(이동 전)', [mem('M-000003', '심방', '이동 전 은혜 교구 심방 요약', '2027-01-12', SECRET_DETAIL_3, [idA, idS, idPA])])])
    twl = tr['worklog']
    th = twl['histories'][0]
    thid = th['history_id']
    check("이동 전: 김새가족 스냅샷 1대교구/은혜/1속/2026 · pA 이력 1건 열람",
          th['org_parish_snapshot'] == '은혜' and th['org_cell_snapshot'] == '1속' and th['org_year_snapshot'] == '2026'
          and len(env.ok('pastoral.history', tA, memberId='M-000003')['histories']) >= 1)
    # 2027 속회 개편: 같은 member_id 내용만 갱신(지혜/2속/2027)
    env.fn('worklogImportMembers', [{'member_id': 'M-000003', 'name': '김새가족', 'grand_parish': '2대교구', 'parish': '지혜', 'cell': '2속', 'title_raw': '성도', 'affiliation_year': '2027', 'status': 'ACTIVE'}])
    moved = [r for r in rows(env, 'CRM') if r['member_id'] == 'M-000003'][0]
    th_after = [h for h in rows(env, 'HISTORY') if h['history_id'] == thid][0]
    check("엣지 4: 이동 후에도 과거 기록의 조직 스냅샷 불변(은혜/1속/2026) · 교적 현재 조직은 지혜/2속/2027 · member_id 그대로",
          moved['member_id'] == 'M-000003' and moved['parish'] == '지혜' and moved['affiliation_year'] == '2027'
          and th_after['org_parish_snapshot'] == '은혜' and th_after['org_cell_snapshot'] == '1속' and th_after['org_year_snapshot'] == '2026', (moved, th_after))

    # 이전 담당자 pA(은혜) → 현재 교구 기준 거부
    hist_a = env.call_raw('pastoral.history', tA, memberId='M-000003')
    det_a = env.call_raw('pastoral.detail.get', tA, historyId=thid)
    wg_a = env.ok('worklog.get', tA, worklogId=twl['worklog_id'])
    check("엣지 4: 이전 담당자 pA — pastoral.history 거부(NOT_FOUND_OR_DENIED) · detail 거부 · 자기 일지의 과거 이력은 숨김(histories 0)",
          hist_a['ok'] is False and hist_a['code'] == 'NOT_FOUND_OR_DENIED'
          and det_a['ok'] is False and det_a['code'] == 'NOT_FOUND_OR_DENIED'
          and wg_a['worklog']['histories'] == [], (hist_a.get('code'), det_a.get('code'), len(wg_a['worklog']['histories'])))
    # 현재 담당자 pB(지혜·일반 목사) → 현재 조직 접근은 되지만 이동 전 이력은 제외
    hist_b = env.ok('pastoral.history', tB, memberId='M-000003')
    det_b = env.call_raw('pastoral.detail.get', tB, historyId=thid)
    check("정책 1: 현재 담당자 pB(목사) — 성도 현재 범위 접근은 되지만 이동 전 이력은 제외(histories 0 · hidden_past_count ≥1) · 상세 거부",
          len(hist_b['histories']) == 0 and hist_b.get('hidden_past_count', 0) >= 1 and hist_b.get('can_view_past_history') is False
          and det_b['ok'] is False and det_b['code'] == 'NOT_FOUND_OR_DENIED', (hist_b, det_b))
    # 관리자(목사·isAdmin) → viewAll 이지만 과거 이력 역할은 아님
    hist_adm = env.ok('pastoral.history', admin, memberId='M-000003')
    det_adm = env.call_raw('pastoral.detail.get', admin, historyId=thid)
    check("정책 1: 관리자(역할 '목사'·isAdmin)도 담임·행정목사가 아니면 이동 전 이력 제외 · 상세 거부",
          all(h['history_id'] != thid for h in hist_adm['histories']) and hist_adm.get('hidden_past_count', 0) >= 1
          and det_adm['ok'] is False and det_adm['code'] == 'NOT_FOUND_OR_DENIED', (len(hist_adm['histories']), det_adm))
    # 사무직원(범위 없음) → 성도 자체 접근 거부
    hist_staff = env.call_raw('pastoral.history', tStaff, memberId='M-000003')
    check("정책 1: 사무직원(범위 없음) → pastoral.history 거부",
          hist_staff['ok'] is False and hist_staff['code'] == 'NOT_FOUND_OR_DENIED', hist_staff)
    # 담임목사 → 과거 이력 포함 열람 + 상세 열람
    hist_s = env.ok('pastoral.history', tS, memberId='M-000003')
    hs = [h for h in hist_s['histories'] if h['history_id'] == thid]
    det_s = env.ok('pastoral.detail.get', tS, historyId=thid)
    check("정책 1: 담임목사 — 이동 전 이력 포함 열람(is_past_org true·스냅샷 은혜/1속/2026) · 상담 상세 열람 가능",
          hist_s.get('can_view_past_history') is True and len(hs) == 1 and hs[0]['org_parish_snapshot'] == '은혜'
          and hs[0].get('is_past_org') is True and det_s['detail_text'] == SECRET_DETAIL_3, (len(hist_s['histories']), hs[:1]))
    # 행정목사 → 과거 이력 포함 열람 + 상세 열람
    hist_pa = env.ok('pastoral.history', tPA, memberId='M-000003')
    hpa = [h for h in hist_pa['histories'] if h['history_id'] == thid]
    det_pa = env.ok('pastoral.detail.get', tPA, historyId=thid)
    check("정책 1: 행정목사 — 이동 전 이력 포함 열람 · 상담 상세 열람 가능",
          hist_pa.get('can_view_past_history') is True and len(hpa) == 1 and det_pa['detail_text'] == SECRET_DETAIL_3, (hist_pa.get('can_view_past_history'), len(hpa)))
    # 명시적 위임(delegated_member_ids)은 현재 조직 접근만 — 이동 전 이력은 여전히 담임·행정목사 전용
    env.ctx.eval('wlWriteUpdate_("SCOPES", %d, {"delegated_member_ids": "M-000003"})' % [r['_row'] for r in rows(env, 'SCOPES') if r['user_id'] == idA][0])
    hist_deleg = env.ok('pastoral.history', tA, memberId='M-000003')
    check("명시적 위임(pA delegated_member_ids=M-000003): 성도 범위 접근은 열리지만 이동 전 이력은 여전히 숨김(역할 제한 우선)",
          all(h['history_id'] != thid for h in hist_deleg['histories']) and hist_deleg.get('hidden_past_count', 0) >= 1, len(hist_deleg['histories']))

    # =================================================================
    # ⑨ 목록 범위·감사 로그 목록·정책 3
    # =================================================================
    lst_a = env.ok('worklog.list', tA)
    lst_b = env.ok('worklog.list', tB)
    ids_a = [w['worklog_id'] for w in lst_a['worklogs']]
    ids_b = [w['worklog_id'] for w in lst_b['worklogs']]
    check("worklog.list 범위: pA 는 본인 일지(임시저장 포함) · pB(지혜 교구)는 은혜 교구 pA 일지 안 보임(본인 것만)",
          wl1['worklog_id'] in ids_a and wl1['worklog_id'] not in ids_b and d_id in ids_a
          and all(w['author_id'] == idB for w in lst_b['worklogs']), (len(ids_a), len(ids_b)))
    ctx_a = lst_a['context']
    check("worklog.list context: 오늘·작성자·자동 org(교역자·은혜)·보존 3년/1095일(정책 3)",
          ctx_a['today'] == '2026-12-31' and ctx_a['author_name'] == '박은혜' and ctx_a['org']['dept'] == '교역자'
          and ctx_a['org']['parish'] == '은혜' and ctx_a['retention_years'] == 3 and ctx_a['retention_days'] == 1095
          and lst_a['policy'] == {'retention_years': 3, 'retention_days': 1095}, ctx_a)
    # 상태 배지 데이터(임시저장 하나 추가)
    env.ok('worklog.saveDraft', tA, idempotencyKey='k-draft-keep', workDate='2026-12-31',
           items=[submit_item('내일 이어서 할 초안', [], work_type='일반업무', progress='예정')])
    sts = set(w['status'] for w in env.ok('worklog.list', tA)['worklogs'])
    check("worklog.list 상태: 임시저장(DRAFT)·제출됨(SUBMITTED)·취소됨(DELETED) 모두 표시",
          {'DRAFT', 'SUBMITTED', 'DELETED'} <= sts, sts)
    # 감사 로그 목록
    aud_non = env.call_raw('worklog.audit.list', tA)
    aud_adm = env.ok('worklog.audit.list', admin, limit=300)
    acts_seen = set(a['action'] for a in aud_adm['audits'])
    check("worklog.audit.list: 비관리자 FORBIDDEN · 관리자 조회 가능 · CREATE/READ/READ_DETAIL/UPDATE/DELETE/REASSIGN_MEMBER/DENY 모두 기록",
          aud_non['ok'] is False and aud_non['code'] == 'FORBIDDEN'
          and {'CREATE', 'READ', 'READ_DETAIL', 'UPDATE', 'DELETE', 'REASSIGN_MEMBER', 'DENY'} <= acts_seen
          and aud_adm['retention_days'] == 1095 and aud_adm['retention_years'] == 3, sorted(acts_seen))
    check("worklog.audit.list 응답 전체에 상담 상세 원문·성도 이름 없음",
          all(s not in json.dumps(aud_adm, ensure_ascii=False) for s in (SECRET_DETAIL_1, SECRET_DETAIL_2, SECRET_DETAIL_3, SECRET_DETAIL_FAIL, '홍길동')))
    # 최종 위생: 메인 DB(제한 DB 제외) 모든 셀에 상담 상세 없음 · 제한 DB 에만 있음
    main_db_only = env.ctx.eval('JSON.stringify((function(){var out=[];var id=PropertiesService.getScriptProperties().getProperty("WT_DB_ID");var ss=__env.dbs[id];for(var j=0;j<ss.sheets.length;j++){var sh=ss.sheets[j];for(var r=0;r<sh.rows.length;r++){out.push(sh.rows[r]);}}return JSON.stringify(out);})())')
    check("최종: 메인 DB 모든 시트 셀에 상담 상세 원문(1·2·3·실패분) 0건 — 상세는 제한 저장소에만",
          all(s not in main_db_only for s in (SECRET_DETAIL_1, SECRET_DETAIL_2, SECRET_DETAIL_3, SECRET_DETAIL_FAIL)))
    check("최종: CacheService·ScriptProperties 에 상담 상세·교적 이름·공개 요약 0건",
          all(s not in cache_dump(env) for s in (SECRET_DETAIL_1, SECRET_DETAIL_2, SECRET_DETAIL_3, '홍길동', '공개 요약')))
    check("최종: 새 시트들은 기존 12개 시트와 별도 이름(교적·업무일지·업무일지항목·일지교적연결·목회이력·감사로그·일지권한·일지버전·일지요청키·결재) · 기존 12개 시트 머리글 그대로",
          env.ctx.eval('JSON.stringify((function(){var ss=ss_();return ss.getSheets().map(function(s){return s.getName();});})())') and
          all(w in env.ctx.eval('JSON.stringify(ss_().getSheets().map(function(s){return s.getName();}))') for w in
              ['교적', '업무일지', '업무일지항목', '일지교적연결', '목회이력', '감사로그', '일지권한', '일지버전', '일지요청키', '결재', '교역자', '업무', '메시지', '채팅방', '공지']))

    passed = sum(1 for c in CHECKS if c['ok'])
    failed = len(CHECKS) - passed
    report = {'passed': passed, 'failed': failed, 'total': len(CHECKS), 'checks': CHECKS}
    (HERE / 'v180_worklog_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'\n=== v1.8.0 업무일지·교적 검증: {passed}/{len(CHECKS)} 통과, 실패 {failed} ===')
    return 0 if failed == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
