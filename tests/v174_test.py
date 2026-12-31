#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v1.7.4 정적·백엔드 검증 — ⚡ 초고속 배정(낙관 UI) · 사진 썸네일 영구 캐시(wt-thumb-v1) · 묶음 썸네일 API(file.thumbs)

[정적]
 · index.html: ?v=1.8.1 자산 · 앱 v1.8.1
 · sw.js: SW_VERSION 1.8.1 · CACHE_NAME church-task-talk-v19 · THUMB_CACHE_NAME wt-thumb-v1 · activate 가 wt-auth-v1·wt-thumb-v1 보존
 · app.js: APP_VERSION 1.8.1 · 영구 썸네일 캐시(wt-thumb-v1·150장·25MB·hydrate/persist)·묶음 로딩(file.thumbs·최대 10) ·
   내 사진 즉시 캐시(rememberOwnUploadedThumb) · 낙관 배정(performOptimisticAssign·finalize…Success/Failure·toastAction·다시 시도·업무 배정됨)
 · styles.css: .assign-box.optimistic · .assign-saving · .toast-action
 · Code.gs: 서버 1.7.4 · file.thumbs 읽기 전용 · apiFileThumbs_ · buildFileThumbResult_ · normalizeThumbSize_ · THUMB_BATCH_MAX 10 ·
   task.assign 슬림화(appendRows_('MESSAGES', [msgRow, sysRow]) 한 번 · originMessage.assignment)

[백엔드 — file.thumbs]
 · 인증(잘못된 토큰 AUTH) · attIds 배열 검증 · 빈 목록 · 최대 10장 상한(11개 BAD_REQUEST) · 중복 id 합치기
 · 정상 묶음 응답(order 유지 · sz · width/height · data base64) · 부분 실패(없는 파일 NOT_FOUND·문서 NO_THUMB·썸네일 없음 NO_THUMB)가 전체를 실패시키지 않음
 · 권한: 방 비회원은 그 방 사진만 ok:false FORBIDDEN, 같은 호출의 전체 채팅방 사진은 정상(항목별 부분 실패)
 · CacheService(WT_TH_) 공유 캐시: 두 번째 호출·단건 file.thumb 모두 cached:true, Drive/UrlFetch 재호출 0
 · 크기 정규화(512/1600 · 상한 1600 · 최소 512)와 크기별 캐시 분리 · 읽기 전용(락 없음·시트 쓰기 0)

[백엔드 — task.assign 슬림화]
 · originMessage { id, seq, roomId, assignment } 반환(배지: taskId·title·statusCounts·targets·canOpen)
 · 응답 task/detail 의 originRoomId = 원본 방(시트 재읽기 없이) · groupSystemSeq 정확
 · MESSAGES 시트: 전체 읽기 1회 · 쓰기 1회(setValues, 지시 메시지+방 시스템 메시지 함께) · appendRow 0
 · 같은 clientMsgId 재요청: duplicate · 업무 1개만 증가 · originMessage 포함

사용: python3 tests/v174_test.py
결과: tests/v174_report.json
"""
import base64
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tests'))
import run_tests as T  # noqa: E402

CHECKS = []
FAKE_JPEG = bytes([0xFF, 0xD8, 0xFF, 0xE0]) + bytes(range(256)) * 24 + bytes([0xFF, 0xD9])


def check(name, cond, detail=''):
    CHECKS.append({'name': name, 'ok': bool(cond), 'detail': '' if cond else str(detail)[:500]})
    print(('  ✓ ' if cond else '  ✗ ') + name + ('' if cond else f'  [{str(detail)[:300]}]'))


def set_drive_thumb(env, drive_id, data=None, w=1600, h=1200, link=True):
    env.ctx.eval('(function(){var it=__env.items[%s]; if(!it) return false; it.thumbnailLink=%s; it.imageMediaMetadata={width:%d,height:%d}; return true;})()'
                 % (json.dumps(drive_id), json.dumps(('https://lh3.googleusercontent.com/drive-viewer/' + drive_id + '=s220') if link else ''), w, h))
    if data is not None:
        env.thumbs[drive_id] = data


def main():
    html_text = (ROOT / 'index.html').read_text(encoding='utf-8')
    sw_text = (ROOT / 'sw.js').read_text(encoding='utf-8')
    app_text = (ROOT / 'app.js').read_text(encoding='utf-8')
    css_text = (ROOT / 'styles.css').read_text(encoding='utf-8')
    code_text = (ROOT / 'gas-backend' / 'Code.gs').read_text(encoding='utf-8')

    # ---------- 1. 정적 ----------
    check('index.html: ?v=1.8.1 자산 · 앱 v1.8.1',
          'app.js?v=1.8.1' in html_text and 'styles.css?v=1.8.1' in html_text and 'manifest.json?v=1.8.1' in html_text and '앱 v1.8.1' in html_text)
    check('sw.js: SW_VERSION 1.8.1 · CACHE_NAME church-task-talk-v19 · ?v=1.8.1 셸 · wt-auth-v1·wt-thumb-v1 보존 상수',
          "SW_VERSION = '1.8.1'" in sw_text and "CACHE_NAME = 'church-task-talk-v19'" in sw_text
          and './app.js?v=1.8.1' in sw_text and "AUTH_CACHE_NAME = 'wt-auth-v1'" in sw_text
          and "THUMB_CACHE_NAME = 'wt-thumb-v1'" in sw_text)
    check('sw.js activate: 옛 캐시만 삭제 — CACHE_NAME·wt-auth-v1·wt-thumb-v1 보존',
          "k !== CACHE_NAME && k !== AUTH_CACHE_NAME && k !== THUMB_CACHE_NAME" in sw_text)
    check('app.js: APP_VERSION 1.8.1 · 상수(wt-thumb-v1·150장·25MB·묶음 10장)',
          "var APP_VERSION = '1.8.1'" in app_text and "var THUMB_CACHE_NAME = 'wt-thumb-v1'" in app_text
          and 'var THUMB_CACHE_MAX_COUNT = 150' in app_text and 'var THUMB_CACHE_MAX_BYTES = 25 * 1024 * 1024' in app_text
          and 'var THUMB_BATCH_MAX = 10' in app_text)
    check('app.js: 영구 썸네일 캐시 함수(hydrate·persist·prune·cacheThumbResult·thumbCacheUrl __wt_thumb__)',
          'function hydrateThumbCacheFromStorage(' in app_text and 'function persistThumb(' in app_text
          and 'function thumbPruneStorage(' in app_text and 'function cacheThumbResult(' in app_text
          and "__wt_thumb__/" in app_text and "'X-WT-Size'" in app_text and "'X-WT-Width'" in app_text)
    check('app.js: 묶음 썸네일(file.thumbs·최대 10장 청크·구 백엔드 file.thumb 폴백) · file.thumbs 는 읽기 요청',
          "api('file.thumbs', { attIds:" in app_text and 'function ensureAttThumbs(' in app_text
          and 'function requestThumbBatch(' in app_text and 'i += THUMB_BATCH_MAX' in app_text
          and "e.code === 'UNKNOWN_ACTION'" in app_text and "action === 'file.thumbs'" in app_text)
    check('app.js: 내가 올린 사진 즉시 512px 썸네일 → wt-thumb-v1(rememberOwnUploadedThumb·ownPhotoThumbBlob)',
          'function rememberOwnUploadedThumb(' in app_text and 'function ownPhotoThumbBlob(' in app_text
          and 'rememberOwnUploadedThumb(att, prep.blob, prep.mime)' in app_text
          and 'THUMB_SZ_SMALL / maxSide' in app_text)
    check('app.js: 낙관 배정(performOptimisticAssign·finalize…Success/Failure·mergeOptimisticAssignments·배지·토스트)',
          'function performOptimisticAssign(' in app_text and 'function finalizeOptimisticAssignSuccess(' in app_text
          and 'function finalizeOptimisticAssignFailure(' in app_text and 'function mergeOptimisticAssignments(' in app_text
          and 'function toastAction(' in app_text and '업무 배정됨 · ' in app_text
          and '배정 저장 중…' in app_text and '배정 완료' in app_text and "'다시 시도'" in app_text
          and 'if ((state.assignInflight || {})[key]) return;' in app_text
          and 'renderGroupMessagesOnly(false)' in app_text)
    check('app.js: 초기 렌더에서 바로 썸네일 hydrate · boot 에서 영구 캐시 복원',
          app_text.count('hydrateThumbCacheFromStorage()') >= 5 and 'hydrateAttImages();   // v1.7.4' in app_text
          and 'hydrateThumbCacheFromStorage();   // v1.7.4: 사진 썸네일 영구 캐시' in app_text)
    check('styles.css: 낙관 배지(.assign-box.optimistic·.assign-saving) · 재시도 토스트(.toast-action)',
          '.assign-box.optimistic' in css_text and '.assign-saving' in css_text and '.toast-action' in css_text)
    check('Code.gs: 서버 1.7.4 · THUMB_BATCH_MAX 10 · file.thumbs 읽기 전용 · apiFileThumbs_ · buildFileThumbResult_ · normalizeThumbSize_',
          "VERSION: '1.8.1'" in code_text and 'THUMB_BATCH_MAX: 10' in code_text
          and "'file.thumbs': { write: false, fn: apiFileThumbs_ }" in code_text
          and 'function apiFileThumbs_(' in code_text and 'function buildFileThumbResult_(' in code_text
          and 'function normalizeThumbSize_(' in code_text)
    check("Code.gs task.assign: MESSAGES 한 번 읽고 한 번 쓰기 · originMessage.assignment · buildAssignmentBadge_",
          "var msgRows = readTable_('MESSAGES');   // 이 요청에서 MESSAGES 전체 읽기는 여기 한 번뿐" in code_text
          and "appendRows_('MESSAGES', [msgRow, sysRow]);" in code_text
          and 'originMessage: { id: origin.id, seq: Number(origin.seq || 0), roomId: rid, assignment: buildAssignmentBadge_(me, task, targetRows, memberMap) }' in code_text
          and 'function buildAssignmentBadge_(' in code_text)

    # ---------- 2. 백엔드 준비 ----------
    env = T.Env()
    T.set_kst(env, T.datetime.fromisoformat('2026-12-29T10:00:00+09:00'))   # 화 10:00 업무 시간
    env.ctx.eval('__driveItem("folder", "인천성산교회 행정 파일 공용", ""); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_NAME", "정광연"); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_ROLE", "목사");')
    env.fn('firstSetup')
    admin_token = json.loads(env.fn('showSetupInfo'))['adminInviteUrl'].split('#token=')[1]
    p1 = env.ok('member.add', admin_token, name='김은혜', role='목사', group='pastor')['member']
    p2 = env.ok('member.add', admin_token, name='박준호', role='전도사', group='pastor')['member']
    o1 = env.ok('member.add', admin_token, name='이서연', role='간사', group='office')['member']
    ta, tb, to = p1['token'], p2['token'], o1['token']

    def files_rows():
        return json.loads(env.ctx.eval('JSON.stringify(readTable_("FILES"))'))

    def drive_id_of(att_id):
        for r in files_rows():
            if r['id'] == att_id:
                return r['driveId']
        raise AssertionError('FILES row not found ' + att_id)

    def upload_image(token, room_id, msg_id, name, thumb=True):
        att = env.ok('upload.simple', token, taskId=room_id, messageId=msg_id,
                     file={'name': name, 'mime': 'image/jpeg', 'data': base64.b64encode(FAKE_JPEG).decode('ascii')})['attachment']
        if thumb:
            set_drive_thumb(env, drive_id_of(att['id']), FAKE_JPEG)
        return att['id']

    # 전체 채팅방: 사진 2장(썸네일 있음) + 문서 1개 + 썸네일 없는 사진 1장
    gm = env.ok('group.post', ta, body='v1.7.4 묶음 썸네일 시험', attachments=[], clientMsgId='v174-seed-g1')
    gmsg = gm['messageId']
    att1 = upload_image(p1['token'], 'group', gmsg, '사진_1.jpg', True)
    att2 = upload_image(p1['token'], 'group', gmsg, '사진_2.jpg', True)
    att_no = upload_image(p1['token'], 'group', gmsg, '썸네일없음.jpg', False)
    doc = env.ok('upload.simple', p1['token'], taskId='group', messageId=gmsg,
                 file={'name': '안내.txt', 'mime': 'text/plain', 'data': base64.b64encode('안내'.encode('utf-8')).decode('ascii')})['attachment']['id']

    # 단체방 하나 (p1·admin 만 멤버) — 비회원 p2 에게 그 방 사진이 FORBIDDEN 인지 확인용
    rp = env.ok('room.create', admin_token, name='교역자 비공개방', type='group', memberIds=[admin_token and env.ok('sync', admin_token)['me']['id'], p1['id']])
    rid_priv = rp['room']['id']
    pm = env.ok('group.post', admin_token, roomId=rid_priv, body='비공개방 사진', attachments=[], clientMsgId='v174-priv-1')
    att_priv = upload_image(admin_token, rid_priv, pm['messageId'], '비공개.jpg', True)

    # ---------- 3. file.thumbs ----------
    bad = env.call_raw('file.thumbs', 'wrong-token', attIds=[att1], sz=512)
    check('file.thumbs: 잘못된 토큰 → AUTH', bad['ok'] is False and bad['code'] == 'AUTH', bad)
    notarr = env.call_raw('file.thumbs', ta, attIds='nope', sz=512)
    check('file.thumbs: attIds 배열 아님 → BAD_REQUEST', notarr['ok'] is False and notarr['code'] == 'BAD_REQUEST', notarr)
    empty = env.ok('file.thumbs', ta, attIds=[], sz=512)
    check('file.thumbs: 빈 목록 → count 0 · thumbs [] · sz 512', empty['count'] == 0 and empty['thumbs'] == [] and empty['sz'] == 512, empty)
    too_many = env.call_raw('file.thumbs', ta, attIds=['att%02d' % i for i in range(11)], sz=512)
    check('file.thumbs: 11개(상한 10 초과) → BAD_REQUEST', too_many['ok'] is False and too_many['code'] == 'BAD_REQUEST', too_many)

    env.thumb_requests.clear()
    res = env.ok('file.thumbs', ta, attIds=[att1, 'att_missing_zz', doc, att_no, att2, att1], sz=512)
    items = {x['id']: x for x in res['thumbs']}
    check('file.thumbs: 중복 id 합치고 순서 유지(att1·missing·doc·noThumb·att2 = 5항목) · count 2',
          [x['id'] for x in res['thumbs']] == [att1, 'att_missing_zz', doc, att_no, att2] and res['count'] == 2 and res['sz'] == 512,
          [x.get('id') for x in res['thumbs']])
    check('file.thumbs: 정상 사진 2장 ok:true · mime·data(base64)·width/height 1600×1200 · sz 512',
          items[att1].get('ok') is True and items[att1].get('data') == base64.b64encode(FAKE_JPEG).decode('ascii')
          and items[att1].get('mime') == 'image/jpeg' and items[att1].get('width') == 1600 and items[att1].get('height') == 1200
          and items[att2].get('ok') is True, items[att1])
    check('file.thumbs 부분 실패: 없는 파일 NOT_FOUND · 문서 NO_THUMB · 썸네일 없는 사진 NO_THUMB — 전체 응답은 성공',
          items['att_missing_zz'].get('ok') is False and items['att_missing_zz'].get('code') == 'NOT_FOUND'
          and items[doc].get('ok') is False and items[doc].get('code') == 'NO_THUMB'
          and items[att_no].get('ok') is False and items[att_no].get('code') == 'NO_THUMB', [items['att_missing_zz'], items[doc], items[att_no]])

    # 권한: 비회원 p2 — 비공개 방 사진은 그 항목만 FORBIDDEN, 같은 호출의 전체 채팅방 사진은 정상
    res_perm = env.ok('file.thumbs', tb, attIds=[att_priv, att1], sz=512)
    ip = {x['id']: x for x in res_perm['thumbs']}
    check('file.thumbs 권한: 방 비회원은 그 사진만 ok:false FORBIDDEN · 같은 호출의 전체방 사진은 ok:true (부분 실패)',
          ip[att_priv].get('ok') is False and ip[att_priv].get('code') == 'FORBIDDEN'
          and ip[att1].get('ok') is True and res_perm['count'] == 1, ip)

    # 캐시 히트: 위에서 512 를 받았으니 다시 부르면 cached:true, Drive/UrlFetch 재호출 0
    env.thumb_requests.clear()
    res2 = env.ok('file.thumbs', ta, attIds=[att1, att2], sz=512)
    check('file.thumbs 캐시 히트: 두 번째 호출 cached:true · Drive 썸네일 재요청 0',
          all(x.get('cached') is True and x.get('ok') is True for x in res2['thumbs']) and len(env.thumb_requests) == 0,
          (res2, len(env.thumb_requests)))
    single = env.ok('file.thumb', ta, fileId=att1, sz=512)
    check('file.thumb 단건도 같은 WT_TH_ 캐시 공유: cached:true · Drive 재요청 0',
          single.get('cached') is True and single.get('data') == base64.b64encode(FAKE_JPEG).decode('ascii')
          and len(env.thumb_requests) == 0, single)

    # 크기 정규화·크기별 캐시 분리
    env.thumb_requests.clear()
    r512 = env.ok('file.thumbs', ta, attIds=[att1], sz=500)   # 500 → 512 로 정규화
    check('file.thumbs sz 정규화: 500 → 512(64 배수) · 이미 받은 512 캐시 히트', r512['sz'] == 512 and r512['thumbs'][0].get('cached') is True, r512)
    env.thumb_requests.clear()
    r1600 = env.ok('file.thumbs', ta, attIds=[att1], sz=9999)
    check('file.thumbs sz 상한: 9999 → 1600 · 크기별 캐시 분리로 이번엔 Drive 새로 요청(=s1600)',
          r1600['sz'] == 1600 and r1600['thumbs'][0].get('ok') is True and r1600['thumbs'][0].get('cached', False) is False
          and len(env.thumb_requests) == 1 and '=s1600' in env.thumb_requests[0]['url'], (r1600.get('sz'), env.thumb_requests[-1:]))
    r1600b = env.ok('file.thumbs', ta, attIds=[att1], sz=1600)
    check('file.thumbs 1600 은 이제 캐시 히트',
          r1600b['thumbs'][0].get('cached') is True and len(env.thumb_requests) == 1, (r1600b, len(env.thumb_requests)))
    r_low = env.ok('file.thumbs', ta, attIds=[att1], sz=10)
    check('file.thumbs sz 최소 보정: 10 → 512(캐시 히트)', r_low['sz'] == 512 and r_low['thumbs'][0].get('cached') is True, r_low)

    # 읽기 전용: 락 없음 · 시트 쓰기 0
    before_locks = env.ctx.eval('JSON.stringify(__env.lockEvents)')
    before_ops = env.ctx.eval('JSON.stringify(__env.sheetOps)')
    env.ok('file.thumbs', ta, attIds=[att1], sz=512)
    after_locks = env.ctx.eval('JSON.stringify(__env.lockEvents)')
    after_ops = env.ctx.eval('JSON.stringify(__env.sheetOps)')
    check('file.thumbs: 쓰기 락 없음(lockEvents 동일) · 시트 쓰기 0(sheetOps 동일)', before_locks == after_locks and before_ops == after_ops,
          (before_locks == after_locks, before_ops, after_ops))

    # ---------- 4. task.assign 슬림화 + originMessage ----------
    # 시트 읽기·쓰기 횟수를 정확히 세기 위해 CacheService 스냅샷을 비우고 요청
    env.ctx.eval('__env.cache = {}; __env.sheetOpsBySheet = {}; __env.lockEvents = [];')
    env.ctx.eval('__env.sheetOps = {};')
    asg = env.ok('task.assign', admin_token, roomId='group', messageId=gmsg, title='초고속 배정 시험', content='묶음 사진 확인 부탁',
                 targetIds=[p1['id'], o1['id']], dueDate='2027-01-05', clientMsgId='v174-asg-1')
    ops = json.loads(env.ctx.eval('JSON.stringify(__env.sheetOpsBySheet)'))
    mops = ops.get('메시지', {})   # SHEETS.MESSAGES.name = '메시지'
    check('task.assign 응답: taskId·roomId·groupSystemSeq·task·detail',
          str(asg.get('taskId', '')).startswith('t') and asg.get('roomId') == 'group' and asg.get('groupSystemSeq', 0) >= 1
          and asg.get('task', {}).get('originMessageId') == gmsg and asg.get('detail', {}).get('task', {}).get('id') == asg['taskId'], asg.keys())
    om = asg.get('originMessage') or {}
    am = om.get('assignment') or {}
    check('task.assign originMessage: 원본 메시지 id·seq·roomId + assignment 배지(taskId·title·dueDate·statusCounts·total·targets·canOpen)',
          om.get('id') == gmsg and om.get('seq', 0) >= 1 and om.get('roomId') == 'group'
          and am.get('taskId') == asg['taskId'] and am.get('title') == '초고속 배정 시험' and am.get('dueDate') == '2027-01-05'
          and am.get('statusCounts', {}).get('미확인') == 2 and am.get('total') == 2 and am.get('canOpen') is True
          and [t.get('memberId') for t in am.get('targets', [])] == [p1['id'], o1['id']]
          and all(t.get('status') == '미확인' for t in am.get('targets', [])), om)
    check('task.assign: 응답 task·detail 의 originRoomId = group (MESSAGES 재읽기 없이 _originRoomId 로 조립)',
          asg['task'].get('originRoomId') == 'group' and asg['detail']['task'].get('originRoomId') == 'group',
          (asg['task'].get('originRoomId'), asg['detail']['task'].get('originRoomId')))
    check('task.assign 슬림화: MESSAGES 전체 읽기(getValues) 1회만 · 쓰기 setValues 1회 · appendRow 0 (지시+시스템 메시지 한 번에)',
          mops.get('getValues') == 1 and mops.get('setValues') == 1 and mops.get('appendRow', 0) == 0, mops)

    # MESSAGES 행 확인: 지시 메시지(업무) + 방 시스템 메시지가 둘 다 들어갔다
    rows_m = json.loads(env.ctx.eval('JSON.stringify(readTable_("MESSAGES").filter(function(m){return m.taskId===' + json.dumps(asg['taskId']) + ' || (m.taskId==="group" && m.seq===' + str(asg['groupSystemSeq']) + ');}))'))
    kinds = sorted([(r['taskId'] == asg['taskId'], r['kind']) for r in rows_m])
    check('task.assign 결과: 업무 지시 메시지 1 + 채팅방 시스템 메시지 1 (한 번의 배치 쓰기로 저장)',
          len(rows_m) == 2 and (True, 'instruction') in kinds and (False, 'system') in kinds, rows_m)
    sys_rows = [r for r in rows_m if r['taskId'] == 'group']
    check('task.assign 시스템 메시지: 「업무로 배정했습니다 · 대상: 김은혜, 이서연」 · seq = groupSystemSeq',
          bool(sys_rows) and '「초고속 배정 시험」 업무로 배정했습니다' in sys_rows[0]['body'] and '김은혜' in sys_rows[0]['body'] and '이서연' in sys_rows[0]['body']
          and int(sys_rows[0]['seq']) == int(asg['groupSystemSeq']), sys_rows)

    # 멱등: 같은 clientMsgId 두 번 → duplicate, 업무·메시지 증가 없음, originMessage 포함
    tasks_before = int(env.ctx.eval('readTable_("TASKS").length'))
    msgs_before = int(env.ctx.eval('readTable_("MESSAGES").length'))
    asg_dup = env.ok('task.assign', admin_token, roomId='group', messageId=gmsg, title='초고속 배정 시험', content='묶음 사진 확인 부탁',
                     targetIds=[p1['id'], o1['id']], dueDate='2027-01-05', clientMsgId='v174-asg-1')
    tasks_after = int(env.ctx.eval('readTable_("TASKS").length'))
    msgs_after = int(env.ctx.eval('readTable_("MESSAGES").length'))
    check('task.assign 같은 clientMsgId 재요청(재시도): duplicate=true · 같은 taskId · 업무·메시지 증가 0 · originMessage 포함',
          asg_dup.get('duplicate') is True and asg_dup.get('taskId') == asg['taskId']
          and tasks_after == tasks_before and msgs_after == msgs_before
          and (asg_dup.get('originMessage') or {}).get('id') == gmsg
          and (asg_dup.get('originMessage') or {}).get('assignment', {}).get('taskId') == asg['taskId'], asg_dup.get('originMessage'))

    # 권한: 사무직원(to) 은 배정 불가 (그대로 FORBIDDEN)
    forbid = env.call_raw('task.assign', to, roomId='group', messageId=gmsg, title='x', content='y', targetIds=[p1['id']])
    check('task.assign 권한 유지: 사무직원은 FORBIDDEN', forbid['ok'] is False and forbid['code'] == 'FORBIDDEN', forbid)

    # ---------- 결과 ----------
    passed = sum(1 for c in CHECKS if c['ok'])
    failed = len(CHECKS) - passed
    report = {'passed': passed, 'failed': failed, 'total': len(CHECKS), 'checks': CHECKS}
    (ROOT / 'tests' / 'v174_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'\n=== v1.7.4 정적·백엔드 검증: {passed}/{len(CHECKS)} 통과, 실패 {failed} ===')
    return 0 if failed == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
