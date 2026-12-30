#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v1.7.4 정적·백엔드 검증 — 사진 카톡형 미리보기 · 고속 업로드(자동 최적화) · 사진 썸네일 API(file.thumb)

[정적]
 · index.html: ?v=1.7.8 자산 · 앱 v1.7.8 · 새 라이트박스(1/4 카운터 · 이전/다음 · 원본 저장/열기 · 닫기 · 바깥 클릭 닫기)
 · sw.js: SW_VERSION 1.7.8 · CACHE_NAME church-task-talk-v16 · wt-auth-v1 보존
 · app.js: APP_VERSION 1.7.8 · 사진 최적화(optimizePhotoBlob·PHOTO_MAX_DIM 1600·품질 0.80·350KB/1600px 건너뛰기) ·
   카톡형 그리드(attachmentsHtml·photo-grid) · 낙관 사진 말풍선(buildOptimisticPhotoAtts) · 썸네일(file.thumb→file.get 폴백) ·
   사진 묶음 병렬 업로드(동시 3) · 「원본 화질로 올리기」 토글(ls wt_photo_orig_v1)
 · styles.css: 사진 그리드·스켈레톤·업로드 오버레이·실패 배지·라이트박스·최적화 토글 스타일
 · Code.gs: 서버 버전 1.7.6 · 'file.thumb' 읽기 전용 액션 · apiFileThumb_ · WT_TH_ 캐시 · 공유 접근 검사(assertFileAccess_)

[백엔드 — file.thumb]
 · 참여자만 성공(비참여자 FORBIDDEN·없는 파일 NOT_FOUND·이미지 아님 NO_THUMB·thumbnailLink 없음 NO_THUMB)
 · thumbnailLink 의 크기 표기를 요청 sz(512·1600)로 바꿔 Drive 에서 받고 base64·mime·원본 비율(width/height) 반환
 · CacheService(WT_TH_...) 캐시 — 두 번째 호출은 cached:true, Drive/UrlFetch 재호출 0
 · 크기별 캐시 분리(512 와 1600) · sz 상한 1600 · 쓰기 락을 잡지 않음(읽기 전용)
 · 채팅방(전체 채팅방) 첨부 사진도 활성 멤버는 썸네일 가능 · 10MB 초과(직접 업로드) 사진도 썸네일 가능

사용: python3 tests/v173_test.py
결과: tests/v173_report.json
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tests'))
import run_tests as T  # noqa: E402

CHECKS = []


def check(name, cond, detail=''):
    CHECKS.append({'name': name, 'ok': bool(cond), 'detail': '' if cond else str(detail)[:400]})
    print(('  ✓ ' if cond else '  ✗ ') + name + ('' if cond else f'  [{str(detail)[:300]}]'))


FAKE_JPEG = bytes([0xFF, 0xD8, 0xFF, 0xE0]) + bytes(range(256)) * 24 + bytes([0xFF, 0xD9])   # 흉내용 '사진' 바이트


def set_drive_thumb(env, drive_id, link=None, w=1600, h=1200, data=None):
    """모의 Drive 파일(DriveApp 생성)에 thumbnailLink·imageMediaMetadata 를 심는다."""
    env.ctx.eval('(function(){var it=__env.items[%s]; if(!it) return false; it.thumbnailLink=%s; it.imageMediaMetadata={width:%d,height:%d}; return true;})()'
                 % (json.dumps(drive_id), json.dumps(link if link is not None else ('https://lh3.googleusercontent.com/drive-viewer/' + drive_id + '=s220')), w, h))
    if data is not None:
        env.thumbs[drive_id] = data


def main():
    html_text = (ROOT / 'index.html').read_text(encoding='utf-8')
    sw_text = (ROOT / 'sw.js').read_text(encoding='utf-8')
    app_text = (ROOT / 'app.js').read_text(encoding='utf-8')
    css_text = (ROOT / 'styles.css').read_text(encoding='utf-8')
    code_text = (ROOT / 'gas-backend' / 'Code.gs').read_text(encoding='utf-8')

    # ---------- 1. 정적 ----------
    check('index.html: ?v=1.7.8 자산 · 앱 v1.7.8',
          'app.js?v=1.7.8' in html_text and 'styles.css?v=1.7.8' in html_text and 'manifest.json?v=1.7.8' in html_text and '앱 v1.7.8' in html_text)
    check('index.html 라이트박스: 카운터 1/1 · 이전/다음 · 원본 저장/열기 · 닫기 · 바깥 클릭 닫기(백드롭)',
          'id="lightboxCounter"' in html_text and 'id="lightboxPrev"' in html_text and 'id="lightboxNext"' in html_text
          and 'id="lightboxSave"' in html_text and 'id="lightboxOpen"' in html_text
          and 'id="lightboxImg"' in html_text and 'class="lb-backdrop" data-action="close-lightbox"' in html_text
          and 'data-action="lightbox-prev"' in html_text and 'data-action="lightbox-next"' in html_text)
    check('index.html: 바깥 #lightbox 에 닫기 액션이 남아 있지 않음(사진·버튼 클릭이 닫힘으로 번지지 않게)',
          '<div id="lightbox" class="lightbox hidden" role="dialog"' in html_text
          and '<div id="lightbox" class="lightbox hidden" data-action="close-lightbox">' not in html_text)
    check('sw.js: SW_VERSION 1.7.8 · CACHE_NAME church-task-talk-v16 · ?v=1.7.8 셸 · wt-auth-v1 보존',
          "SW_VERSION = '1.7.8'" in sw_text and "CACHE_NAME = 'church-task-talk-v16'" in sw_text
          and './app.js?v=1.7.8' in sw_text and "AUTH_CACHE_NAME = 'wt-auth-v1'" in sw_text)

    check('app.js: APP_VERSION 1.7.8 · 최적화 상수(1600px·JPEG 0.80·350KB 건너뛰기·병렬 3)',
          "var APP_VERSION = '1.7.8'" in app_text and "var PHOTO_MAX_DIM = 1600;" in app_text
          and "var PHOTO_JPEG_QUALITY = 0.80;" in app_text and "var PHOTO_SKIP_BYTES = 350 * 1024;" in app_text
          and "var PHOTO_UPLOAD_CONCURRENCY = 3;" in app_text and "var LS_PHOTO_ORIG = 'wt_photo_orig_v1';" in app_text)
    check('app.js: 사진 최적화 함수(optimizePhotoBlob·prepareUploadBlob·EXIF from-image·GIF/SVG 제외)',
          'function optimizePhotoBlob(' in app_text and 'function prepareUploadBlob(' in app_text
          and "imageOrientation: 'from-image'" in app_text and 'function isCompressiblePhotoMime(' in app_text
          and 'function willAutoCompressItem(' in app_text and "canvas.toBlob(" in app_text and "'image/jpeg', PHOTO_JPEG_QUALITY" in app_text)
    check('app.js: 카톡형 사진 그리드(attachmentsHtml·photo-grid single/grid/n5) · 파일 카드는 그대로(att-file)',
          'function attachmentsHtml(' in app_text and 'class="photo-grid' in app_text and "n === 1 ? ' single'" in app_text
          and "n >= 5" in app_text and 'class="att-file' in app_text)
    check('app.js: 낙관 사진 말풍선(buildOptimisticPhotoAtts·blob 미리보기·올리는 중·실패 배지·병합 유지)',
          'function buildOptimisticPhotoAtts(' in app_text and 'localUrl: f.previewUrl' in app_text
          and 'photo-spinner' in app_text and 'photo-fail' in app_text
          and 'function mergeServerAttachments(' in app_text and 'function setJobPlaceholderFlag(' in app_text
          and 'attachments: buildOptimisticPhotoAtts(files, clientMsgId)' in app_text)
    check('app.js: 썸네일 로더(file.thumb → file.get 폴백·동시 4·캐시) · file.thumb 는 읽기 요청',
          "api('file.thumb', { fileId: id, sz: size }" in app_text and 'function ensureAttThumb(' in app_text
          and "action === 'file.thumb'" in app_text and 'function loadThumbIntoImg(' in app_text
          and 'THUMB_CONCURRENCY' in app_text)
    check('app.js: 사진 묶음 병렬 업로드(runUploadJobParallel·jobConcurrency — 사진 전부일 때만)',
          'function runUploadJobParallel(' in app_text and 'function jobConcurrency(' in app_text
          and 'if (!isPhotoFile(files[i])) return 1;' in app_text and 'return PHOTO_UPLOAD_CONCURRENCY;' in app_text)
    check('app.js: 라이트박스(1/4 카운터·이전/다음·키보드·스와이프·원본 저장/열기)',
          'function openPhotoLightbox(' in app_text and 'function showLightboxCurrent(' in app_text
          and "cnt.textContent = (lb.index + 1) + '/' + n" in app_text and 'function stepLightbox(' in app_text
          and "ev.key === 'ArrowRight'" in app_text and 'touchstart' in app_text and 'function saveLightboxPhoto(' in app_text
          and 'function openLightboxOriginal(' in app_text)
    check('app.js: 「원본 화질로 올리기」 토글(photo-orig-toggle·localStorage 저장·세 입력창 공통)',
          'class="photo-orig-toggle"' in app_text and 'function composerPhotoRowHtml(' in app_text
          and "localStorage.setItem(LS_PHOTO_ORIG" in app_text and "composerPhotoRowHtml('msg')" in app_text
          and "composerPhotoRowHtml('group')" in app_text and "composerPhotoRowHtml('compose')" in app_text)

    check('styles.css: 사진 그리드·스켈레톤·업로드 오버레이·실패 배지·라이트박스·최적화 토글 스타일',
          '.photo-grid {' in css_text and '.photo-grid.grid {' in css_text and '.photo-grid.grid.n5 {' in css_text
          and '.photo-cell.loading' in css_text and '.photo-spin {' in css_text and '.photo-fail {' in css_text
          and '.lb-stage {' in css_text and '.lb-counter' in css_text and '.photo-opt-row {' in css_text
          and '.chip-thumb {' in css_text and '@keyframes photoShimmer' in css_text)
    check('Code.gs: 서버 버전 1.7.6 · file.thumb 읽기 전용 · apiFileThumb_ · driveThumbMeta_ · thumbLinkWithSize_ · WT_TH_ 캐시',
          "VERSION: '1.7.6'" in code_text and "'file.thumb': { write: false, fn: apiFileThumb_ }" in code_text
          and 'function apiFileThumb_(' in code_text and 'function driveThumbMeta_(' in code_text
          and 'function thumbLinkWithSize_(' in code_text and "var cacheKey = 'WT_TH_'" in code_text
          and 'function assertFileAccess_(' in code_text)

    # ---------- 2. 백엔드 준비 ----------
    env = T.Env()
    T.set_kst(env, T.datetime.fromisoformat('2026-12-29T10:00:00+09:00'))   # 화 10:00 업무 시간
    env.ctx.eval('__driveItem("folder", "인천성산교회 행정 파일 공용", ""); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_NAME", "정광연"); '
                 'PropertiesService.getScriptProperties().setProperty("WT_ADMIN_ROLE", "목사");')
    env.fn('firstSetup')
    admin = json.loads(env.fn('showSetupInfo'))['adminInviteUrl'].split('#token=')[1]
    m1 = env.ok('member.add', admin, name='김은혜', role='전도사', group='pastor')['member']
    m2 = env.ok('member.add', admin, name='박준호', role='목사', group='pastor')['member']
    m3 = env.ok('member.add', admin, name='이서연', role='간사', group='office')['member']

    tid = env.ok('task.create', admin, title='현수막 시안 사진', content='사진 확인해 주세요.', targetIds=[m1['id']])['taskId']
    msg = env.ok('task.comment', admin, taskId=tid, body='시안 사진 올려요.', attachments=[])['messageId']

    def fake_image(name, data=FAKE_JPEG, mime='image/jpeg'):
        return {'name': name, 'mime': mime, 'data': T.base64.b64encode(data).decode('ascii')}

    att_img = env.ok('upload.simple', admin, taskId=tid, messageId=msg, file=fake_image('현수막_시안.jpg'))['attachment']
    att_txt = env.ok('upload.simple', admin, taskId=tid, messageId=msg, file={'name': '안내.txt', 'mime': 'text/plain', 'data': T.base64.b64encode('안내'.encode('utf-8')).decode('ascii')})['attachment']
    rows = json.loads(env.ctx.eval('JSON.stringify(readTable_("FILES"))'))
    row_img = [r for r in rows if r['id'] == att_img['id']][0]
    row_txt = [r for r in rows if r['id'] == att_txt['id']][0]
    drive_img = row_img['driveId']
    drive_txt = row_txt['driveId']

    # 2-1. 권한·오류
    no_link = env.call_raw('file.thumb', admin, fileId=att_img['id'])
    check('file.thumb: thumbnailLink 없음 → NO_THUMB(앱이 file.get 폴백)', no_link['ok'] is False and no_link['code'] == 'NO_THUMB', no_link)
    not_img = env.call_raw('file.thumb', admin, fileId=att_txt['id'])
    check('file.thumb: 이미지 아님(문서) → NO_THUMB', not_img['ok'] is False and not_img['code'] == 'NO_THUMB', not_img)
    forbid = env.call_raw('file.thumb', m3['token'], fileId=att_img['id'])
    check('file.thumb: 업무 비참여자 → FORBIDDEN', forbid['ok'] is False and forbid['code'] == 'FORBIDDEN', forbid)
    missing = env.call_raw('file.thumb', admin, fileId='att_no_such')
    check('file.thumb: 없는 첨부 → NOT_FOUND', missing['ok'] is False and missing['code'] == 'NOT_FOUND', missing)

    # 2-2. 정상 썸네일(512) — thumbnailLink 의 =s220 → =s512 로 바꿔 Drive 에서 받는다
    set_drive_thumb(env, drive_img, link='https://lh3.googleusercontent.com/drive-viewer/' + drive_img + '=s220', w=4000, h=3000, data=FAKE_JPEG)
    env.ctx.eval('__env.lockEvents = []')
    before_req = len(env.drive.requests)
    before_th = len(env.thumb_requests)
    th = env.ok('file.thumb', admin, fileId=att_img['id'])
    reqs = env.drive.requests[before_req:]
    treqs = env.thumb_requests[before_th:]
    check('file.thumb(512): 성공 · mime image/jpeg · base64 내용 일치 · 원본 비율(4000×3000) 반환',
          th['mime'] == 'image/jpeg' and T.base64.b64decode(th['data']) == FAKE_JPEG and th['width'] == 4000 and th['height'] == 3000 and th['sz'] == 512, {k: v for k, v in th.items() if k != 'data'})
    check('file.thumb: Drive thumbnailLink 크기 치환(=s220 → =s512) · 서버 OAuth 토큰으로 요청',
          len(reqs) == 1 and len(treqs) == 1 and '=s512' in treqs[0]['url']
          and str(treqs[0]['headers'].get('authorization', '')).startswith('Bearer mock-oauth-token'),
          [(r['url'], r['headers'].get('authorization', '')[:20]) for r in treqs])
    check('file.thumb: 읽기 전용 — 쓰기 락(LockService)을 잡지 않는다', json.loads(env.ctx.eval('JSON.stringify(__env.lockEvents)')) == [], env.ctx.eval('JSON.stringify(__env.lockEvents)'))
    check('file.thumb: CacheService(WT_TH_ + 첨부 + 크기) 에 캐시 저장', 'WT_TH_' + att_img['id'] + '_512#meta' in json.loads(env.ctx.eval('JSON.stringify(__env.cache)')))

    # 2-3. 두 번째 호출은 캐시 히트 — Drive API·UrlFetch 재호출 0
    before_req2 = len(env.drive.requests) + len(env.thumb_requests)
    th2 = env.ok('file.thumb', admin, fileId=att_img['id'])
    after_req2 = len(env.drive.requests) + len(env.thumb_requests)
    before_fetch = after_fetch = 0
    check('file.thumb 캐시 히트: cached:true · 같은 데이터 · Drive/UrlFetch 호출 0',
          th2.get('cached') is True and th2['data'] == th['data'] and after_req2 == before_req2 and after_fetch == before_fetch,
          (th2.get('cached'), after_req2 - before_req2, after_fetch - before_fetch))
    th_m1 = env.ok('file.thumb', m1['token'], fileId=att_img['id'])
    check('file.thumb: 대상자(참여자)도 같은 캐시 썸네일 조회 가능', th_m1['data'] == th['data'] and th_m1.get('cached') is True)

    # 2-4. 크기별 캐시 분리 — 라이트박스 1600
    before_th2 = len(env.thumb_requests)
    th1600 = env.ok('file.thumb', admin, fileId=att_img['id'], sz=1600)
    reqs2 = env.thumb_requests[before_th2:]
    check('file.thumb(1600): 크기별 별도 요청(=s1600) · 캐시 키 분리 · 원본 비율 유지',
          th1600.get('cached') is not True and th1600['sz'] == 1600 and any('=s1600' in r['url'] for r in reqs2)
          and ('WT_TH_' + att_img['id'] + '_1600#meta') in json.loads(env.ctx.eval('JSON.stringify(__env.cache)')),
          [r['url'] for r in reqs2])
    th_clamp = env.ok('file.thumb', admin, fileId=att_img['id'], sz=99999)
    check('file.thumb: sz 상한 1600 (99999 → 1600 · 캐시 히트)', th_clamp['sz'] == 1600 and th_clamp.get('cached') is True, th_clamp.get('sz'))
    th_small = env.ok('file.thumb', admin, fileId=att_img['id'], sz=40)
    check('file.thumb: 너무 작은 sz(40) → 기본 512 로 보정', th_small['sz'] == 512, th_small.get('sz'))

    # 2-5. thumbnailLink 형식 두 가지(?sz=s220) 와 업로드 실패
    set_drive_thumb(env, drive_img, link='https://drive.google.com/thumbnail?id=' + drive_img + '&sz=s220', w=1200, h=900, data=FAKE_JPEG)
    env.ctx.eval('delete __env.cache["WT_TH_' + att_img['id'] + '_512#meta"]')
    th_q = env.ok('file.thumb', admin, fileId=att_img['id'])
    last_req = env.thumb_requests[-1]
    check('file.thumb: ?sz=s220 형식 링크도 w512 로 치환', th_q['mime'] == 'image/jpeg' and 'w512' in last_req['url'], last_req['url'])
    # 썸네일 응답 없음(404) → NO_THUMB
    env.ctx.eval('delete __env.cache["WT_TH_' + att_img['id'] + '_512#meta"]')
    env.thumbs.pop(drive_img, None)
    bad = env.call_raw('file.thumb', admin, fileId=att_img['id'])
    check('file.thumb: 썸네일 이미지 응답 404 → NO_THUMB(앱은 file.get 폴백)', bad['ok'] is False and bad['code'] == 'NO_THUMB', bad)

    # 2-6. 채팅방(전체 채팅방) 사진 — 활성 멤버 누구나 · 방 초대 멤버 제한은 방 첨부 규칙 그대로
    gm = env.ok('group.post', admin, body='채팅방 사진', attachments=[], clientMsgId='v173-g1')
    att_g = env.ok('upload.simple', admin, taskId='group', messageId=gm['messageId'], file=fake_image('단체_사진.jpg'))['attachment']
    row_g = [r for r in json.loads(env.ctx.eval('JSON.stringify(readTable_("FILES"))')) if r['id'] == att_g['id']][0]
    set_drive_thumb(env, row_g['driveId'], w=2000, h=1500, data=FAKE_JPEG)
    th_g = env.ok('file.thumb', m3['token'], fileId=att_g['id'])
    check('file.thumb: 전체 채팅방 사진 — 활성 멤버(사무직원)도 조회', th_g['mime'] == 'image/jpeg' and T.base64.b64decode(th_g['data']) == FAKE_JPEG)

    # 2-7. 10MB 초과(직접 업로드) 사진 — file.get 은 TOO_LARGE 이지만 썸네일은 가능
    big_meta = env.ok('task.comment', admin, taskId=tid, body='고화질 원본', attachments=[])['messageId']
    sess = env.ok('upload.session', admin, taskId=tid, messageId=big_meta, name='고화질.jpg', mime='image/jpeg', size=12 * 1024 * 1024)
    sid_big = [k for k, v in env.drive.sessions.items() if v['appProperties'].get('wtupload') == sess['uploadId']][0]
    fid_big = env.drive.simulate_put(sid_big, size=12 * 1024 * 1024, name='고화질.jpg', app_props={'wtupload': sess['uploadId']})
    att_big = env.ok('upload.complete', admin, uploadId=sess['uploadId'], fileId=fid_big)['attachment']
    env.drive.files[fid_big]['thumbnailLink'] = 'https://lh3.googleusercontent.com/drive-viewer/' + fid_big + '=s220'
    env.drive.files[fid_big]['imageMediaMetadata'] = {'width': 6000, 'height': 4000}
    env.thumbs[fid_big] = FAKE_JPEG
    get_big = env.call_raw('file.get', admin, fileId=att_big['id'])
    th_big = env.ok('file.thumb', admin, fileId=att_big['id'])
    check('file.thumb: 10MB 초과 직접 업로드 사진도 썸네일 가능(file.get 은 TOO_LARGE 유지)',
          get_big['ok'] is False and get_big['code'] == 'TOO_LARGE' and att_big.get('direct') is True
          and th_big['mime'] == 'image/jpeg' and th_big['width'] == 6000 and th_big['height'] == 4000,
          (get_big.get('code'), th_big.get('width'), th_big.get('height')))

    # 2-8. 공개 응답에 token·세션 URI 가 섞이지 않음
    check('file.thumb 응답: token·sessionUri·driveId 없음',
          not any(k in th for k in ('token', 'sessionUri', 'driveId', 'driveUrl'))
          and 'token' not in json.dumps({k: v for k, v in th.items() if k != 'data'}))

    passed = sum(1 for c in CHECKS if c['ok'])
    failed = len(CHECKS) - passed
    report = {'passed': passed, 'failed': failed, 'total': len(CHECKS), 'checks': CHECKS}
    (ROOT / 'tests' / 'v173_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'\n=== v1.7.4 정적·백엔드 검증: {passed}/{len(CHECKS)} 통과, 실패 {failed} ===')
    return 0 if failed == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
