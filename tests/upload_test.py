#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""이중 업로드(소용량 Apps Script 경유 + 대용량 공유드라이브 직접 Resumable) 백엔드 검증 — v1.4.0

사용: python3 tests/upload_test.py
결과: tests/upload_report.json
"""
import base64
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tests'))
import run_tests as T  # noqa: E402
from run_tests import check, make_file  # noqa: E402

MB = 1024 * 1024
CHECKS = T.CHECKS


def seed(env):
    env.ctx.eval('__driveItem("folder", "인천성산교회 행정 파일 공용", ""); PropertiesService.getScriptProperties().setProperty("WT_ADMIN_NAME", "정광연"); PropertiesService.getScriptProperties().setProperty("WT_ADMIN_ROLE", "목사");')
    json.loads(env.fn('firstSetup'))
    info = json.loads(env.fn('showSetupInfo'))
    admin_token = info['adminInviteUrl'].split('#token=')[1]
    a = env.ok('member.add', admin_token, name='김은혜', role='전도사')['member']
    b = env.ok('member.add', admin_token, name='박준호', role='목사')['member']
    c = env.ok('member.add', admin_token, name='이서연', role='간사')['member']
    return {'admin_token': admin_token, 'root_id': info['rootFolderId'], 'a': a, 'b': b, 'c': c}


def parent_chain(env, item_id):
    return json.loads(env.ctx.eval('(function(){var names=[]; var it=__env.items[%s]; while(it){names.unshift(it.name); it=it.parentId?__env.items[it.parentId]:null;} return JSON.stringify(names);})()' % json.dumps(item_id)))


def sheet_names(env):
    return json.loads(env.ctx.eval('JSON.stringify(ss_().getSheets().map(function(s){return s.getName();}))'))


def main():
    env = T.Env()
    T.ensure_work_hours_clock(env)
    ids = seed(env)
    admin = ids['admin_token']
    a, b, c = ids['a'], ids['b'], ids['c']
    root_id = ids['root_id']

    # ---------- 1. 설정값 ----------
    s0 = env.ok('sync', admin)
    st = s0['settings']
    check('버전 1.4.0', s0['version'] == '1.4.0', s0['version'])
    check('설정: maxFileMB=1024', st.get('maxFileMB') == 1024, st)
    check('설정: maxFiles=100', st.get('maxFiles') == 100, st)
    check('설정: directThresholdMB=10', st.get('directThresholdMB') == 10, st)
    check('설정: chunkSizeBytes=8MB', st.get('chunkSizeBytes') == 8 * MB, st)
    check('업로드세션 시트가 생성됨(firstSetup)', '업로드세션' in sheet_names(env), sheet_names(env))

    # ---------- 2. 업무 생성(파일은 나중에 하나씩) ----------
    created = env.ok('task.create', admin, title='이중 업로드 시험 업무', content='', targetIds=[a['id']], attachmentCount=3)
    tid = created['taskId']
    mid = created['messageId']
    check('task.create: attachmentCount 로 빈 내용 허용 + messageId 반환', bool(tid) and mid.startswith('m'), created)

    too_many = env.call_raw('task.create', admin, title='초과', content='x', targetIds=[a['id']], attachmentCount=101)
    check('task.create: attachmentCount 101 → BAD_REQUEST', too_many['ok'] is False and too_many['code'] == 'BAD_REQUEST', too_many)
    bad_zero = env.call_raw('task.create', admin, title='빈', content='', targetIds=[a['id']])
    check('task.create: 내용·첨부 모두 없으면 거부', bad_zero['ok'] is False, bad_zero)

    # ---------- 3. 소용량 경로(upload.simple) ----------
    data = '안녕하세요 소용량 첨부입니다.'
    res1 = env.ok('upload.simple', admin, taskId=tid, messageId=mid, file=make_file('소용량_안내.txt', data.encode('utf-8')))
    att1 = res1['attachment']
    check('upload.simple: 첨부 생성 + direct=false', att1['id'].startswith('att') and att1['name'] == '소용량_안내.txt' and att1['size'] == len(data.encode('utf-8')) and att1['direct'] is False, att1)
    got = env.ok('file.get', admin, fileId=att1['id'])
    check('upload.simple: 파일 내용 일치', base64.b64decode(got['data']).decode('utf-8') == data)
    files_rows = json.loads(env.ctx.eval('JSON.stringify(readTable_("FILES").filter(function(f){return f.messageId===' + json.dumps(mid) + '}))'))
    check('upload.simple: FILES 시트에 1행·messageId 연결·uploaderId', len(files_rows) == 1 and files_rows[0]['messageId'] == mid and bool(files_rows[0]['uploaderId']), files_rows)
    chain = parent_chain(env, files_rows[0]['driveId'])
    check('upload.simple: 공유드라이브 업무지시_자료 아래 업무 폴더에 저장', chain[0] == '인천성산교회 행정 파일 공용' and chain[1] == '업무지시_자료' and any(tid in x for x in chain), chain)

    # 접근 권한
    forb = env.call_raw('upload.simple', c['token'], taskId=tid, messageId=mid, file=make_file('몰래.txt', b'x'))
    check('upload.simple: 업무 비참여자 → FORBIDDEN', forb['ok'] is False and forb['code'] == 'FORBIDDEN', forb)
    wrong_msg = env.call_raw('upload.simple', admin, taskId=tid, messageId='m_no_such', file=make_file('x.txt', b'x'))
    check('upload.simple: 없는 메시지 → NOT_FOUND', wrong_msg['ok'] is False and wrong_msg['code'] == 'NOT_FOUND', wrong_msg)
    empty = env.call_raw('upload.simple', admin, taskId=tid, messageId=mid, file={'name': '빈.txt', 'mime': 'text/plain', 'data': ''})
    check('upload.simple: 빈 내용 → BAD_REQUEST', empty['ok'] is False and empty['code'] == 'BAD_REQUEST', empty)

    # 소용량 경로 크기 보호(임계값을 임시로 낮춰 10MB 초과 동작을 확인)
    env.ctx.eval('(function(){window_small=APP.SMALL_FILE_MB; APP.SMALL_FILE_MB=0.001;})()')
    big_small = env.call_raw('upload.simple', admin, taskId=tid, messageId=mid, file=make_file('너무큰_소용량.txt', b'x' * 3000))
    env.ctx.eval('APP.SMALL_FILE_MB=10;')
    check('upload.simple: 10MB 초과 파일 거부(TOO_LARGE)', big_small['ok'] is False and big_small['code'] == 'TOO_LARGE', big_small)

    # ---------- 4. 대용량 직접 업로드 세션(upload.session) ----------
    SIZE = 11 * MB + 123
    s_obj = env.ok('upload.session', admin, taskId=tid, messageId=mid, name='설교_영상.mp4', mime='video/mp4', size=SIZE)
    check('upload.session: uploadId·Location·chunkSize 반환', s_obj['uploadId'].startswith('up') and 'upload_id=' in s_obj['uploadUrl'] and s_obj['chunkSize'] == 8 * MB and s_obj['mode'] == 'direct', s_obj)
    check('upload.session: OAuth 액세스 토큰은 응답에 없음', 'mock-oauth-token' not in json.dumps(s_obj), s_obj)
    req = env.drive.requests[-1]
    hdr = {str(k).lower(): v for k, v in (req['params'].get('headers') or {}).items()}
    check('Drive 세션 생성: Origin=https://iseongsan-web.github.io', hdr.get('origin') == 'https://iseongsan-web.github.io', hdr)
    check('Drive 세션 생성: Authorization Bearer (서버에서만)', str(hdr.get('authorization', '')).startswith('Bearer mock-oauth-token'), hdr)
    check('Drive 세션 생성: X-Upload-Content-Type/Length', hdr.get('x-upload-content-type') == 'video/mp4' and hdr.get('x-upload-content-length') == str(SIZE), hdr)
    check('Drive 세션 생성 URL: uploadType=resumable·supportsAllDrives=true', 'uploadType=resumable' in req['url'] and 'supportsAllDrives=true' in req['url'], req['url'])
    body = json.loads(req['params']['payload'])
    check('Drive 세션 메타: 이름·부모폴더·appProperties(세션 바인딩)', body['name'] == '설교_영상.mp4' and len(body['parents']) == 1 and body['appProperties']['wtupload'] == s_obj['uploadId'], body)
    task_folder_id = body['parents'][0]
    check('Drive 세션 부모 폴더가 업무지시_자료 아래', parent_chain(env, task_folder_id)[:2] == ['인천성산교회 행정 파일 공용', '업무지시_자료'], parent_chain(env, task_folder_id))
    up_row = json.loads(env.ctx.eval('JSON.stringify(readTable_("UPLOADS").filter(function(u){return u.id===' + json.dumps(s_obj['uploadId']) + '}))'))
    check('업로드세션 시트에 pending 기록', len(up_row) == 1 and up_row[0]['status'] == 'pending' and up_row[0]['messageId'] == mid and up_row[0]['folderId'] == task_folder_id, up_row)

    low = env.call_raw('upload.session', admin, taskId=tid, messageId=mid, name='작은.txt', mime='text/plain', size=5 * MB)
    check('upload.session: 10MB 이하 → BAD_REQUEST(소용량 경로 안내)', low['ok'] is False and low['code'] == 'BAD_REQUEST' and 'upload.simple' in low['error'], low)
    over = env.call_raw('upload.session', admin, taskId=tid, messageId=mid, name='넘침.mp4', mime='video/mp4', size=1024 * MB + 1)
    check('upload.session: 1GB 초과 → TOO_LARGE', over['ok'] is False and over['code'] == 'TOO_LARGE', over)
    zero = env.call_raw('upload.session', admin, taskId=tid, messageId=mid, name='0.mp4', mime='video/mp4', size=0)
    check('upload.session: 크기 0 → BAD_REQUEST', zero['ok'] is False and zero['code'] == 'BAD_REQUEST', zero)
    forb_s = env.call_raw('upload.session', c['token'], taskId=tid, messageId=mid, name='x.mp4', mime='video/mp4', size=SIZE)
    check('upload.session: 비참여자 → FORBIDDEN', forb_s['ok'] is False and forb_s['code'] == 'FORBIDDEN', forb_s)
    notfound_m = env.call_raw('upload.session', admin, taskId=tid, messageId='m_nope', name='x.mp4', mime='video/mp4', size=SIZE)
    check('upload.session: 다른/없는 메시지 → NOT_FOUND', notfound_m['ok'] is False and notfound_m['code'] == 'NOT_FOUND', notfound_m)

    # 같은 이름으로 두 번째 세션 → 이름 중복 회피
    s_obj2 = env.ok('upload.session', admin, taskId=tid, messageId=mid, name='설교_영상.mp4', mime='video/mp4', size=SIZE + 5)
    check('upload.session: 같은 이름 두 번째 세션은 " (2)" 붙음', s_obj2['name'] == '설교_영상 (2).mp4', s_obj2['name'])

    # 일반 교역자가 자기 댓글에 대용량 첨부: 본인 메시지면 가능, 남의 메시지에는 불가
    a_msg = env.ok('task.comment', a['token'], taskId=tid, body='제가 답장합니다.')
    a_mid = a_msg['message']['id']
    a_sess = env.ok('upload.session', a['token'], taskId=tid, messageId=a_mid, name='답장_영상.mp4', mime='video/mp4', size=SIZE)
    check('upload.session: 대상자 본인 댓글에는 세션 가능', a_sess['uploadId'].startswith('up'), a_sess)
    a_to_admin_msg = env.call_raw('upload.session', a['token'], taskId=tid, messageId=mid, name='남의말풍선.mp4', mime='video/mp4', size=SIZE)
    check('upload.session: 남이 보낸 메시지에 붙이기 → FORBIDDEN', a_to_admin_msg['ok'] is False and a_to_admin_msg['code'] == 'FORBIDDEN', a_to_admin_msg)

    # ---------- 5. upload.complete + 폴더·세션 소유 검증 ----------
    fid = env.drive.simulate_put(session_of(env, s_obj['uploadId']))
    done = env.ok('upload.complete', admin, uploadId=s_obj['uploadId'], fileId=fid)
    att_big = done['attachment']
    check('upload.complete: attachment direct=true·driveUrl', att_big['direct'] is True and att_big['driveUrl'] == 'https://drive.google.com/file/d/' + fid + '/view' and att_big['size'] == SIZE and att_big['name'] == '설교_영상.mp4', att_big)
    files_big = json.loads(env.ctx.eval('JSON.stringify(readTable_("FILES").filter(function(f){return f.driveId===' + json.dumps(fid) + '}))'))
    check('upload.complete: FILES 시트에 driveId·drivePath(공유드라이브 경로)', len(files_big) == 1 and '업무지시_자료/' in files_big[0]['drivePath'] and files_big[0]['messageId'] == mid, files_big)
    up_done = json.loads(env.ctx.eval('JSON.stringify(readTable_("UPLOADS").filter(function(u){return u.id===' + json.dumps(s_obj['uploadId']) + '}))'))
    check('upload.complete: 업로드세션 상태 done·fileId 기록', up_done[0]['status'] == 'done' and up_done[0]['fileId'] == fid, up_done)
    dup = env.ok('upload.complete', admin, uploadId=s_obj['uploadId'], fileId=fid)
    cnt_after = json.loads(env.ctx.eval('JSON.stringify(readTable_("FILES").filter(function(f){return f.driveId===' + json.dumps(fid) + '}).length)'))
    check('upload.complete: 같은 세션 재요청은 같은 첨부 반환(중복 행 없음)', dup.get('duplicate') is True and dup['attachment']['id'] == att_big['id'] and cnt_after == 1, (dup, cnt_after))

    fg_big = env.call_raw('file.get', admin, fileId=att_big['id'])
    check('file.get: 10MB 초과 파일은 TOO_LARGE + 드라이브 링크 안내', fg_big['ok'] is False and fg_big['code'] == 'TOO_LARGE' and fg_big.get('info', {}).get('driveUrl', '').endswith(fid + '/view'), fg_big)

    tg = env.ok('task.get', a['token'], taskId=tid)
    m0 = [m for m in tg['messages'] if m['id'] == mid][0]
    names = [(x['name'], x['direct']) for x in m0['attachments']]
    check('task.get: 지시 말풍선에 소용량+대용량 첨부 메타', ('소용량_안내.txt', False) in names and ('설교_영상.mp4', True) in names, names)

    # 폴더 검증 실패: 다른 폴더(업무지시_자료 밖)에 있는 파일
    other_folder = env.ctx.eval('__driveItem("folder", "다른폴더", "").id')
    sid_second = [k for k, v in env.drive.sessions.items() if v['appProperties'].get('wtupload') == s_obj2['uploadId']][0]
    wrong_parent_fid = env.drive.simulate_put(sid_second, parent=other_folder)
    bad_parent = env.call_raw('upload.complete', admin, uploadId=s_obj2['uploadId'], fileId=wrong_parent_fid)
    check('upload.complete: 폴더(업무지시_자료 바깥) 불일치 → FORBIDDEN, 연결 안 함', bad_parent['ok'] is False and bad_parent['code'] == 'FORBIDDEN', bad_parent)
    cnt_bad = json.loads(env.ctx.eval('JSON.stringify(readTable_("FILES").filter(function(f){return f.driveId===' + json.dumps(wrong_parent_fid) + '}).length)'))
    check('upload.complete: 검증 실패 파일은 FILES 행 없음', cnt_bad == 0, cnt_bad)

    # 세션 바인딩(appProperties) 불일치
    s3 = env.ok('upload.session', admin, taskId=tid, messageId=mid, name='세션위조.mp4', mime='video/mp4', size=SIZE)
    sid3 = [k for k, v in env.drive.sessions.items() if v['appProperties'].get('wtupload') == s3['uploadId']][0]
    forged_fid = env.drive.simulate_put(sid3, app_props={'wtupload': 'up_forged'}, parent=task_folder_id)
    bad_props = env.call_raw('upload.complete', admin, uploadId=s3['uploadId'], fileId=forged_fid)
    check('upload.complete: appProperties(세션 ID) 불일치 → FORBIDDEN', bad_props['ok'] is False and bad_props['code'] == 'FORBIDDEN', bad_props)

    # 크기 불일치
    s4 = env.ok('upload.session', admin, taskId=tid, messageId=mid, name='크기불일치.mp4', mime='video/mp4', size=SIZE)
    sid4 = [k for k, v in env.drive.sessions.items() if v['appProperties'].get('wtupload') == s4['uploadId']][0]
    small_fid = env.drive.simulate_put(sid4, size=SIZE - 1, parent=task_folder_id)
    bad_size = env.call_raw('upload.complete', admin, uploadId=s4['uploadId'], fileId=small_fid)
    check('upload.complete: 크기 불일치 → BAD_REQUEST', bad_size['ok'] is False and bad_size['code'] == 'BAD_REQUEST', bad_size)

    # 휴지통
    s5 = env.ok('upload.session', admin, taskId=tid, messageId=mid, name='휴지통.mp4', mime='video/mp4', size=SIZE)
    sid5 = [k for k, v in env.drive.sessions.items() if v['appProperties'].get('wtupload') == s5['uploadId']][0]
    trashed_fid = env.drive.simulate_put(sid5, parent=task_folder_id, trashed=True)
    bad_trash = env.call_raw('upload.complete', admin, uploadId=s5['uploadId'], fileId=trashed_fid)
    check('upload.complete: 휴지통 파일 → DRIVE 오류', bad_trash['ok'] is False and bad_trash['code'] == 'DRIVE', bad_trash)

    # 남의 세션 완료 시도 / 없는 세션 / 없는 파일
    other_complete = env.call_raw('upload.complete', b['token'], uploadId=s5['uploadId'], fileId=trashed_fid)
    check('upload.complete: 남의 세션 → FORBIDDEN', other_complete['ok'] is False and other_complete['code'] == 'FORBIDDEN', other_complete)
    no_sess = env.call_raw('upload.complete', admin, uploadId='up_none', fileId=fid)
    check('upload.complete: 없는 세션 → NOT_FOUND', no_sess['ok'] is False and no_sess['code'] == 'NOT_FOUND', no_sess)
    no_file = env.call_raw('upload.complete', admin, uploadId=s5['uploadId'], fileId='drv_no_such_file')
    check('upload.complete: 드라이브에 없는 파일 → DRIVE 오류', no_file['ok'] is False and no_file['code'] == 'DRIVE', no_file)
    bad_id = env.call_raw('upload.complete', admin, uploadId=s5['uploadId'], fileId='../etc')
    check('upload.complete: 형식 나쁜 fileId → BAD_REQUEST', bad_id['ok'] is False and bad_id['code'] == 'BAD_REQUEST', bad_id)

    # ---------- 6. 정원 100개 ----------
    full = env.ok('task.create', admin, title='100개 시험', content='한 번에 100개', targetIds=[a['id']], attachmentCount=100)
    env.ctx.eval('(function(){for(var i=0;i<100;i++){appendRow_("FILES",{id:"attf"+i,taskId:' + json.dumps(full['taskId']) + ',messageId:' + json.dumps(full['messageId']) + ',name:"f"+i+".txt",mime:"text/plain",size:1,driveId:"drvx"+i,drivePath:"x",uploaderId:"u",createdAt:""});}})()')
    over100 = env.call_raw('upload.simple', admin, taskId=full['taskId'], messageId=full['messageId'], file=make_file('101번째.txt', b'x'))
    check('정원: 100개가 채워진 메시지에 101번째 → BAD_REQUEST', over100['ok'] is False and over100['code'] == 'BAD_REQUEST', over100)
    over100s = env.call_raw('upload.session', admin, taskId=full['taskId'], messageId=full['messageId'], name='101.mp4', mime='video/mp4', size=SIZE)
    check('정원: 100개가 채워진 메시지에 대용량 세션 → BAD_REQUEST', over100s['ok'] is False and over100s['code'] == 'BAD_REQUEST', over100s)

    # ---------- 7. 댓글 + 대용량 시퀀스 ----------
    a_done_fid = env.drive.simulate_put(session_of(env, a_sess['uploadId']))
    a_done = env.ok('upload.complete', a['token'], uploadId=a_sess['uploadId'], fileId=a_done_fid)
    check('대상자: 본인 댓글 대용량 첨부 완료', a_done['attachment']['direct'] is True, a_done)
    tg_a = env.ok('task.get', a['token'], taskId=tid)
    am = [m for m in tg_a['messages'] if m['id'] == a_mid][0]
    check('task.get: 댓글 말풍선에 대용량 첨부 표시', len(am['attachments']) == 1 and am['attachments'][0]['direct'] is True, am)

    cm = env.ok('task.comment', admin, taskId=tid, body='', attachmentCount=1)
    check('task.comment: attachmentCount 로 빈 본문 허용', cm['message']['id'].startswith('m') and cm.get('attachmentPending') == 1, cm)
    small2 = env.ok('upload.simple', admin, taskId=tid, messageId=cm['message']['id'], file=make_file('댓글_첨부.txt', b'comment file'))
    check('upload.simple: 댓글 메시지에 첨부', small2['attachment']['name'] == '댓글_첨부.txt', small2)

    # ---------- 8. 업무 삭제 시 업로드 세션 행·드라이브 파일 정리 ----------
    env.ok('task.delete', admin, taskId=full['taskId'])
    env.ok('task.delete', admin, taskId=tid)
    left = json.loads(env.ctx.eval('JSON.stringify({f:readTable_("FILES").filter(function(r){return r.taskId===' + json.dumps(tid) + '}).length, u:readTable_("UPLOADS").filter(function(r){return r.taskId===' + json.dumps(tid) + '}).length})'))
    trashed_cnt = json.loads(env.ctx.eval('JSON.stringify(Object.values(__env.items).filter(function(i){return i.kind==="file" && i.trashed}).length)'))
    check('task.delete: FILES·UPLOADS 행 정리 + 드라이브 파일 휴지통', left == {'f': 0, 'u': 0} and trashed_cnt >= 2, (left, trashed_cnt))

    # ---------- 9. 기존 DB 호환: 업로드세션 시트가 없던 DB 에도 자동 생성 ----------
    env.ctx.eval('(function(){var ss=ss_(); var sh=ss.getSheetByName("업로드세션"); ss.sheets.splice(ss.sheets.indexOf(sh),1); invalidate_("UPLOADS");})()')
    check('호환: 업로드세션 시트 제거 후', '업로드세션' not in sheet_names(env), sheet_names(env))
    again = env.ok('task.create', admin, title='호환 시험', content='시트 자동 생성', targetIds=[a['id']])
    ss2 = env.ok('upload.simple', admin, taskId=again['taskId'], messageId=again['messageId'], file=make_file('호환.txt', b'ok'))
    check('호환: 업로드세션 시트가 자동으로 다시 만들어짐', '업로드세션' in sheet_names(env) and ss2['attachment']['name'] == '호환.txt', sheet_names(env))
    env.ok('task.delete', admin, taskId=again['taskId'])

    passed = sum(1 for c in CHECKS if c['ok'])
    failed = [c for c in CHECKS if not c['ok']]
    out = {'total': len(CHECKS), 'passed': passed, 'failed': len(failed), 'checks': CHECKS}
    (ROOT / 'tests' / 'upload_report.json').write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f"\n=== 이중 업로드 검증: {passed}/{len(CHECKS)} 통과, 실패 {len(failed)} ===")
    for f in failed:
        print('  ✗', f['name'])
    return 0 if not failed else 1


def session_of(env, upload_id):
    for k, v in env.drive.sessions.items():
        if v['appProperties'].get('wtupload') == upload_id:
            return k
    raise AssertionError('session not found: ' + upload_id)


if __name__ == '__main__':
    sys.exit(main())
