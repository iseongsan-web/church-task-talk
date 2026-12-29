#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""교회 업무지시 백엔드 검증기 — 가짜 Google 환경(gas_mock.js)에서 Code.gs 를 실행하고,
Web Push(VAPID ES256 + RFC 8291 aes128gcm)는 파이썬 cryptography 로 실제 복호화해 검증한다.

사용: python3 tests/run_tests.py
결과: tests/report.json
"""
import base64
import hashlib
import hmac as hmac_mod
import json
import os
import pathlib
import re
import sys
import time
import uuid
from datetime import datetime, timedelta, timezone

import quickjs
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.ec import EllipticCurvePublicNumbers
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from cryptography.exceptions import InvalidSignature

ROOT = pathlib.Path(__file__).resolve().parent.parent
CODE = (ROOT / 'gas-backend' / 'Code.gs').read_text(encoding='utf-8')
MOCK = (ROOT / 'tests' / 'gas_mock.js').read_text(encoding='utf-8')

KST = timezone(timedelta(hours=9))


def is_work_hours_kst(dt):
    """업무 시간(Asia/Seoul): 월 휴무, 화~토 09:30~17:30, 주일 08:00~20:00."""
    dow = (dt.weekday() + 1) % 7  # JS getDay: 0=Sun
    mins = dt.hour * 60 + dt.minute
    if dow == 1:
        return False
    if dow == 0:
        return 480 <= mins < 1200
    return 570 <= mins < 1050


def kst_now(env):
    """QuickJS 시계(Date.now)의 현재 시각 — 테스트가 시계를 고정하면 그 시각."""
    ms = env.ctx.eval('Date.now()')
    return datetime.fromtimestamp(ms / 1000.0, KST)


def set_kst(env, dt):
    """QuickJS 시계를 dt(KST)로 고정한다."""
    ms = int(round(dt.timestamp() * 1000))
    env.ctx.eval(f'__setNowMs({ms})')


def ensure_work_hours_clock(env):
    """지금(실제 시각)이 업무 시간 밖이면 업무 시간 안으로 시계를 옮겨 둔다."""
    now = kst_now(env)
    if is_work_hours_kst(now):
        return now
    cur = now.replace(second=0, microsecond=0)
    for _ in range(10 * 24 * 60):
        cur += timedelta(minutes=1)
        if is_work_hours_kst(cur):
            t = cur + timedelta(minutes=10)
            set_kst(env, t if is_work_hours_kst(t) else cur)
            return kst_now(env)
    return now


def b64u_decode(s: str) -> bytes:
    s = s.strip()
    return base64.urlsafe_b64decode(s + '=' * (-len(s) % 4))


def b64u_encode(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode('ascii').rstrip('=')


def hkdf_extract(salt: bytes, ikm: bytes) -> bytes:
    if not salt:
        salt = b'\x00' * 32
    return hmac_mod.new(salt, ikm, hashlib.sha256).digest()


def hkdf_expand(prk: bytes, info: bytes, length: int) -> bytes:
    out, t, counter = b'', b'', 1
    while len(out) < length:
        t = hmac_mod.new(prk, t + info + bytes([counter]), hashlib.sha256).digest()
        out += t
        counter += 1
    return out[:length]


def ec_pub_from_uncompressed(data: bytes):
    assert len(data) == 65 and data[0] == 4
    x = int.from_bytes(data[1:33], 'big')
    y = int.from_bytes(data[33:65], 'big')
    return EllipticCurvePublicNumbers(x, y, ec.SECP256R1()).public_key()


class PushService:
    """브라우저(사용자 기기) 역할: 구독 키를 만들고, 서버가 보낸 푸시를 복호화·서명검증한다."""

    def __init__(self):
        self.subs = {}  # endpoint -> dict(priv, pub, auth)
        self.requests = []
        self.env = None
    def _now_sec(self):
        """VAPID exp 검증 기준 시각 — 모의 환경의 고정 시계(Date.now)를 따른다(실제 벽시계를 쓰면 날짜가 지나면 "시간폭탄")."""
        if self.env is not None:
            try:
                return float(self.env.ctx.eval('Date.now()')) / 1000.0
            except Exception:  # noqa
                pass
        return time.time()

    def make_subscription(self, name: str):
        priv = ec.generate_private_key(ec.SECP256R1())
        pub = priv.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
        auth = os.urandom(16)
        endpoint = f'https://push.example.test/fcm/send/{name}-{uuid.uuid4().hex[:8]}'
        self.subs[endpoint] = {'priv': priv, 'pub': pub, 'auth': auth}
        return {'endpoint': endpoint, 'expirationTime': None, 'keys': {'p256dh': b64u_encode(pub), 'auth': b64u_encode(auth)}}

    def handle(self, url: str, params: dict):
        rec = {'url': url, 'params': params, 'ok': False, 'error': ''}
        self.requests.append(rec)
        if url.startswith('https://relay.example.test/'):
            rec['ok'] = True
            try:
                payload = json.loads(params['payload']) if isinstance(params.get('payload'), str) else None
                rec['relay_payload'] = payload
            except Exception as e:  # noqa
                rec['error'] = f'relay payload parse: {e}'
            return {'code': 202, 'text': 'accepted'}
        sub = self.subs.get(url)
        if not sub:
            return {'code': 404, 'text': 'unknown subscription'}
        if 'force410' in url:
            return {'code': 410, 'text': 'gone'}
        try:
            headers = {k.lower(): v for k, v in (params.get('headers') or {}).items()}
            auth_header = headers.get('authorization', '')
            parts = auth_header.split('vapid', 1)[1].strip() if 'vapid' in auth_header else ''
            t_part = k_part = ''
            for piece in parts.split(','):
                kv = piece.strip().split('=', 1)
                if len(kv) == 2:
                    if kv[0].strip() == 't':
                        t_part = kv[1].strip()
                    elif kv[0].strip() == 'k':
                        k_part = kv[1].strip()
            jwt_parts = t_part.split('.')
            assert len(jwt_parts) == 3, 'VAPID JWT 형식 오류'
            vapid_pub = ec_pub_from_uncompressed(b64u_decode(k_part))
            sig = b64u_decode(jwt_parts[2])
            der = encode_dss_signature(int.from_bytes(sig[:32], 'big'), int.from_bytes(sig[32:], 'big'))
            vapid_pub.verify(der, (jwt_parts[0] + '.' + jwt_parts[1]).encode(), ec.ECDSA(hashes.SHA256()))
            claims = json.loads(b64u_decode(jwt_parts[1]))
            assert claims['aud'] == '/'.join(url.split('/')[:3]), f"aud 불일치 {claims.get('aud')}"
            assert claims['exp'] > self._now_sec() - 5, 'exp 만료'
            assert claims.get('sub', '').startswith('mailto:'), 'sub 없음'
            body = bytes(params['payload'])
            salt, rs = body[:16], int.from_bytes(body[16:20], 'big')
            idlen = body[20]
            as_pub = body[21:21 + idlen]
            ct = body[21 + idlen:]
            assert body[21] == 4, 'keyid 형식 오류'
            shared = sub['priv'].exchange(ec.ECDH(), ec_pub_from_uncompressed(as_pub))
            prk_key = hkdf_extract(sub['auth'], shared)
            ikm = hkdf_expand(prk_key, b'WebPush: info\x00' + sub['pub'] + as_pub, 32)
            prk = hkdf_extract(salt, ikm)
            cek = hkdf_expand(prk, b'Content-Encoding: aes128gcm\x00', 16)
            nonce = hkdf_expand(prk, b'Content-Encoding: nonce\x00', 12)
            pt = AESGCM(cek).decrypt(nonce, ct, None)
            assert pt[-1] == 2, '패딩 구분자 오류'
            data = json.loads(pt[:-1].decode('utf-8'))
            rec['ok'] = True
            rec['payload'] = data
            rec['claims'] = claims
            return {'code': 201, 'text': ''}
        except Exception as e:  # noqa
            rec['error'] = repr(e)
            return {'code': 400, 'text': rec['error']}


class DriveMock:
    """Google Drive API v3 모의 서버 — 대용량 직접(Resumable) 업로드 세션 생성과 파일 메타 조회.
    브라우저가 세션 URL로 청크를 PUT 하는 부분은 simulate_put() 으로 흉내 낸다."""

    def __init__(self):
        self.sessions = {}
        self.files = {}
        self.requests = []
        self.seq = 0
        self.env = None

    def handle(self, url: str, params: dict):
        rec = {'url': url, 'params': params, 'ok': False}
        self.requests.append(rec)
        headers = {str(k).lower(): v for k, v in (params.get('headers') or {}).items()}
        if url.startswith('https://www.googleapis.com/upload/drive/v3/files'):
            if not str(headers.get('authorization', '')).startswith('Bearer mock-oauth-token'):
                rec['error'] = 'no bearer'
                return {'code': 401, 'text': '{"error":{"code":401}}', 'headers': {}}
            if str(params.get('method', 'get')).lower() != 'post':
                return {'code': 405, 'text': 'method', 'headers': {}}
            body = json.loads(params.get('payload') or '{}')
            self.seq += 1
            sid = f'sess{self.seq}'
            sess = {
                'id': sid, 'name': body.get('name'), 'parents': body.get('parents') or [],
                'appProperties': body.get('appProperties') or {},
                'mime': headers.get('x-upload-content-type'), 'size': int(headers.get('x-upload-content-length') or 0),
                'origin': headers.get('origin'), 'fileId': '', 'received': 0, 'done': False,
            }
            self.sessions[sid] = sess
            rec['ok'] = True
            rec['session'] = sess
            rec['query'] = url
            return {'code': 200, 'text': '', 'headers': {
                'Location': f'https://www.googleapis.com/upload/drive/v3/files?uploadType=resumable&upload_id={sid}',
                'X-GUploader-UploadID': sid,
            }}
        m = re.match(r'https://www\.googleapis\.com/drive/v3/files/([^?]+)\?', url)
        if m:
            fid = m.group(1)
            rec['fileId'] = fid
            rec['query'] = url
            item = self.files.get(fid)
            if not item and self.env is not None:
                # DriveApp 으로 만든 파일(일반 업로드·사진)도 Drive API 메타로 조회할 수 있게 모의 환경 items 를 본다
                try:
                    it = json.loads(self.env.ctx.eval('JSON.stringify(__env.items[%s] || null)' % json.dumps(fid)))
                except Exception:  # noqa
                    it = None
                if it and it.get('kind') == 'file' and not it.get('trashed'):
                    item = {'name': it.get('name', ''), 'size': len(it.get('bytes') or []), 'mime': it.get('mime', ''),
                            'parents': [it.get('parentId', '')], 'trashed': False, 'appProperties': it.get('appProperties') or {}}
                    if it.get('thumbnailLink'):
                        item['thumbnailLink'] = it['thumbnailLink']
                    if it.get('imageMediaMetadata'):
                        item['imageMediaMetadata'] = it['imageMediaMetadata']
            if not item:
                return {'code': 404, 'text': '{"error":{"code":404,"message":"File not found"}}', 'headers': {}}
            meta = {
                'id': fid, 'name': item['name'], 'size': str(item.get('size', 0)), 'mimeType': item.get('mime', ''),
                'parents': item.get('parents', []), 'trashed': bool(item.get('trashed')),
                'appProperties': item.get('appProperties', {}),
                'webViewLink': 'https://drive.google.com/file/d/' + fid + '/view',
            }
            if item.get('thumbnailLink'):
                meta['thumbnailLink'] = item['thumbnailLink']
            if item.get('imageMediaMetadata'):
                meta['imageMediaMetadata'] = item['imageMediaMetadata']
            rec['ok'] = True
            return {'code': 200, 'text': json.dumps(meta), 'headers': {}}
        return {'code': 400, 'text': 'unexpected drive api url ' + url, 'headers': {}}

    def simulate_put(self, session_id: str, file_id: str = '', parent: str = None, app_props: dict = None,
                     size: int = None, name: str = None, trashed: bool = False):
        """브라우저가 세션 URL에 모든 청크를 PUT 해 Google Drive에 파일이 만들어진 상태를 만든다."""
        s = self.sessions[session_id]
        fid = file_id or f'drvFileId{len(self.files) + 1:012d}'
        par = parent if parent is not None else s['parents'][0]
        props = app_props if app_props is not None else s['appProperties']
        sz = size if size is not None else s['size']
        nm = name or s['name']
        self.files[fid] = {'name': nm, 'size': sz, 'mime': s['mime'] or 'application/octet-stream', 'parents': [par], 'trashed': trashed, 'appProperties': props}
        if self.env is not None:
            self.env.ctx.eval('__env.items[%s] = {kind:"file", id:%s, name:%s, parentId:%s, trashed:%s, bytes:[], mime:%s};' % (
                json.dumps(fid), json.dumps(fid), json.dumps(nm), json.dumps(par), 'true' if trashed else 'false', json.dumps(s['mime'] or '')))
        s['fileId'] = fid
        s['done'] = True
        return fid


class Env:
    def __init__(self):
        self.ctx = quickjs.Context()
        self.push = PushService()
        self.drive = DriveMock()
        self.drive.env = self
        self.push.env = self
        self.thumbs = {}   # v1.7.3: Drive thumbnailLink 모의 — URL 에 이 키가 들어 있으면 이 바이트(image/jpeg)를 돌려준다
        self.thumb_requests = []   # v1.7.3: 썸네일(thumbnailLink) UrlFetch 기록
        self.ctx.add_callable('__pyUuid', lambda: str(uuid.uuid4()))
        self.ctx.add_callable('__pyFetch', self._py_fetch)
        self.ctx.eval(MOCK)
        self.ctx.eval(CODE)

    def _py_fetch(self, url, params_json):
        params = json.loads(params_json)
        if url.startswith('https://www.googleapis.com/'):
            return json.dumps(self.drive.handle(url, params))
        if 'googleusercontent.com' in url or 'drive.google.com/thumbnail' in url:
            hdrs = {str(k).lower(): v for k, v in (params.get('headers') or {}).items()}
            self.thumb_requests.append({'url': url, 'headers': hdrs})
            if not str(hdrs.get('authorization', '')).startswith('Bearer '):
                return json.dumps({'code': 401, 'text': '', 'headers': {}})
            data = None
            for key, val in self.thumbs.items():
                if key in url:
                    data = val
                    break
            if data is None:
                return json.dumps({'code': 404, 'text': '', 'headers': {}})
            return json.dumps({'code': 200, 'text': '', 'b64': base64.b64encode(data).decode('ascii'),
                               'headers': {'Content-Type': 'image/jpeg'}})
        res = self.push.handle(url, params)
        return json.dumps(res)

    def call_raw(self, action, token=None, **args):
        req = {'action': action, 'token': token}
        req.update(args)
        out = self.ctx.eval('(function(){ return doPost({postData:{contents: %s}}).getContent(); })()' % json.dumps(json.dumps(req)))
        return json.loads(out)

    def api(self, action, token=None, **args):
        out = self.call_raw(action, token, **args)
        return out

    def ok(self, action, token=None, **args):
        out = self.call_raw(action, token, **args)
        if not out.get('ok'):
            raise AssertionError(f'{action} 실패: {out}')
        return out['data']

    def fn(self, name, *args):
        a = ','.join(json.dumps(x) for x in args)
        return self.ctx.eval(f'(function(){{var r={name}({a}); return typeof r === "string" ? r : JSON.stringify(r);}})()')


CHECKS = []


def check(name, cond, detail=''):
    CHECKS.append({'name': name, 'ok': bool(cond), 'detail': '' if cond else str(detail)})
    if not cond:
        print('  ✗', name, detail)


def make_file(name, content_bytes, mime='text/plain'):
    return {'name': name, 'mime': mime, 'data': base64.b64encode(content_bytes).decode('ascii')}


def main():
    env = Env()
    ensure_work_hours_clock(env)
    checks = CHECKS

    # ---------- 1. 초기 설정 ----------
    env.ctx.eval('__driveItem("folder", "인천성산교회 행정 파일 공용", ""); PropertiesService.getScriptProperties().setProperty("WT_ADMIN_NAME", "정광연"); PropertiesService.getScriptProperties().setProperty("WT_ADMIN_ROLE", "목사");')
    setup = json.loads(env.fn('firstSetup'))
    info = json.loads(env.fn('showSetupInfo'))
    admin_token = info['adminInviteUrl'].split('#token=')[1]
    check('firstSetup: 스프레드시트 생성', bool(setup['spreadsheetId']))
    check('firstSetup: 관리자 초대 링크 발급', 'adminInviteUrl' in info and len(admin_token) >= 20)
    check('firstSetup: VAPID 키 생성', json.loads(env.fn('pushConfigured_')) is True)
    check('firstSetup: 공유드라이브 업무지시_자료 폴더 연결', bool(info['rootFolderId']), info)
    check('firstSetup: 관리자 이름 ScriptProperty 반영', info['adminName'] == '정광연', info['adminName'])

    ping = env.call_raw('ping')
    check('ping: setupDone', ping['ok'] and ping['data']['setupDone'] is True and ping['data']['pushConfigured'] is True, ping)

    st = json.loads(env.fn('selfTestCrypto'))
    check('암호화 자가진단: RFC 8291 시험벡터 일치', st['rfc8291Vector'] is True, st)
    check('암호화 자가진단: ECDSA 자체검증', st['ecdsaSelfVerify'] is True, st)

    bad = env.call_raw('sync', 'wrong-token')
    check('인증: 잘못된 토큰 거부', bad['ok'] is False and bad['code'] == 'AUTH', bad)

    sync = env.ok('sync', admin_token)
    me_admin = sync['me']
    check('관리자 sync: me 이름', me_admin['name'] == '정광연' and me_admin['isAdmin'] is True, me_admin)
    check('관리자 sync: 초기 업무 0건', len(sync['tasks']) == 0)
    check('관리자 sync: 교역자 초대 토큰 포함(관리자 전용)', bool(sync['members'][0].get('token')))
    check('관리자 sync: 기본 예배 시간 억제 4구간', len(sync['settings']['worshipWindows']) == 4, sync['settings']['worshipWindows'])
    check('관리자 sync: VAPID 공개키 제공', len(sync['settings']['vapidPublicKey']) == 87, len(sync['settings']['vapidPublicKey']))
    check('관리자 sync: 기본 방해금지 22:00~07:00', me_admin['notify']['quietEnabled'] is True and me_admin['notify']['quietStart'] == '22:00' and me_admin['notify']['quietEnd'] == '07:00', me_admin['notify'])

    # ---------- 2. 교역자 관리 ----------
    a = env.ok('member.add', admin_token, name='김은혜', role='전도사')
    b = env.ok('member.add', admin_token, name='박준호', role='목사')
    c = env.ok('member.add', admin_token, name='이서연', role='간사')
    ta, tb, tc = a['member']['token'], b['member']['token'], c['member']['token']
    ida, idb, idc = a['member']['id'], b['member']['id'], c['member']['id']
    check('교역자 추가: 토큰 발급', len(ta) >= 30 and a['member']['active'] is True)
    sa_tok_check = env.ok('sync', ta)
    check('일반 교역자 sync: 다른 교역자 토큰 비노출', all(('token' not in m) for m in sa_tok_check['members']), [list(m.keys()) for m in sa_tok_check['members']][:2])
    admin_tok_check = env.ok('sync', admin_token)
    check('관리자 sync: 교역자별 토큰 포함', all(bool(m.get('token')) for m in admin_tok_check['members']), admin_tok_check['members'])
    nonadmin = env.call_raw('member.add', ta, name='몰래', role='')
    check('권한: 일반 교역자는 교역자 추가 불가', nonadmin['ok'] is False and nonadmin['code'] == 'FORBIDDEN', nonadmin)

    # ---------- 3. 업무 지시 (다중 대상 + 첨부) ----------
    sub_a = env.push.make_subscription('a')
    sub_b = env.push.make_subscription('b')
    sub_admin = env.push.make_subscription('admin')
    env.ok('push.subscribe', admin_token, subscription=sub_admin, ua='test-agent')
    env.ok('push.subscribe', ta, subscription=sub_a, ua='test-agent')
    env.ok('push.subscribe', tb, subscription=sub_b, ua='test-agent')
    sub_a2 = env.ok('push.subscribe', ta, subscription=sub_a, ua='test-agent-2')
    check('푸시 구독: 같은 endpoint 는 갱신', sub_a2['updated'] is True)
    env.push.requests.clear()

    created = env.ok('task.create', admin_token, title='주일 2부 예배 안내문 제작', content='이번 주 토요일까지 2부 예배 주보에 들어갈 안내문 초안을 만들어 주세요.\n첨부한 예시를 참고하세요.', targetIds=[ida, idb], dueDate='2026-12-26', attachments=[make_file('예시_안내문.txt', '안내문 예시입니다.'.encode('utf-8'))])
    tid1 = created['taskId']
    check('업무 생성: taskId', tid1.startswith('t2026') or tid1.startswith('t20'), tid1)
    check('업무 생성: 대상자 2명 각각 알림 발송(Web Push 복호화 성공)', len([r for r in env.push.requests if r.get('ok')]) == 2 and len(env.push.requests) == 2, [r.get('error') for r in env.push.requests])
    payloads = [r.get('payload') for r in env.push.requests if r.get('ok')]
    check('푸시 payload: 제목·본문·열기 링크 포함', all(p and '새 업무' in p['title'] and p['url'].endswith('?task=' + tid1) and p['tag'] for p in payloads), payloads)
    a_sub = [r for r in env.push.requests if r['url'] == sub_a['endpoint'] or r['url'] == sub_a['endpoint']]
    check('푸시 VAPID: aud·exp·서명 검증 통과', all(r.get('ok') for r in env.push.requests), [r.get('error') for r in env.push.requests])

    # 잘못된 입력
    bad_create = env.call_raw('task.create', admin_token, title='', content='x', targetIds=[ida])
    check('업무 생성 검증: 제목 필수', bad_create['ok'] is False and bad_create['code'] == 'BAD_REQUEST')
    bad_create2 = env.call_raw('task.create', admin_token, title='t', content='x', targetIds=[])
    check('업무 생성 검증: 대상자 필수', bad_create2['ok'] is False)

    # sync for A: 미확인 + unread 1 + badge
    sa = env.ok('sync', ta)
    t1a = [t for t in sa['tasks'] if t['id'] == tid1][0]
    check('대상자 A sync: 내게 온 업무 1건, 상태 미확인', t1a['my']['isTarget'] is True and t1a['my']['status'] == '미확인' and t1a['my']['isAuthor'] is False, t1a['my'])
    check('대상자 A sync: 안 읽음 배지 1', t1a['unreadCount'] == 1, t1a['unreadCount'])
    check('대상자 A sync: hasUnreadTarget true·상태 카운트', t1a['hasUnreadTarget'] is True and t1a['statusCounts']['미확인'] == 2, t1a['statusCounts'])
    check('대상자 A sync: 마지막 메시지 미리보기', t1a['lastMessage']['kind'] == 'instruction' and '안내문' in t1a['lastMessage']['preview'], t1a['lastMessage'])
    check('대상자 A sync: 알림함에 새 업무 알림', any(n['type'] == 'task' and n['taskId'] == tid1 for n in sa['notifications']), sa['notifications'])

    # C (관련 없음) sync: 업무 안 보임, 접근 차단
    sc = env.ok('sync', tc)
    check('비참여자 C: 업무 목록에 안 보임', all(t['id'] != tid1 for t in sc['tasks']))
    cget = env.call_raw('task.get', tc, taskId=tid1)
    check('비참여자 C: task.get 차단', cget['ok'] is False and cget['code'] == 'FORBIDDEN', cget)

    # ---------- 4. 열람 시 자동 확인(읽음) 기록 ----------
    ga = env.ok('task.get', ta, taskId=tid1)
    check('대상자 A 열람: 자동 확인 + 읽음 시각', ga['me']['myStatus'] == '확인' and bool(ga['me']['myReadAt']), ga['me'])
    check('대상자 A 열람: 시스템 메시지 생성', ga['addedSystem'] is True and ga['messages'][-1]['kind'] == 'system' and '확인' in ga['messages'][-1]['body'], ga['messages'][-1])
    check('대상자 A 열람: 지시 내용 말풍선 + 첨부 메타', ga['messages'][0]['kind'] == 'instruction' and len(ga['messages'][0]['attachments']) == 1, ga['messages'][0])
    att1 = ga['messages'][0]['attachments'][0]
    check('첨부파일 이름 유지', att1['name'] == '예시_안내문.txt' and att1['size'] > 0, att1)
    # Drive 경로 구조 확인
    f_got = env.ok('file.get', ta, fileId=att1['id'])
    check('파일 다운로드: 내용 일치', base64.b64decode(f_got['data']).decode('utf-8') == '안내문 예시입니다.', f_got)
    drive_items = env.ctx.eval('JSON.stringify(Object.values(__env.items).filter(function(i){return i.kind==="file"}).map(function(i){return {name:i.name,parent:__env.items[i.parentId].name}}))')
    files_info = json.loads(drive_items)
    t1_targets = [t for t in ga['targets']]
    check('드라이브 저장 경로: 연도/월/날짜_업무ID_제목 폴더', any('_t' in f['parent'] and '예시_안내문' in f['name'] for f in files_info), files_info)
    parent_chain = env.ctx.eval('(function(){var f=Object.values(__env.items).filter(function(i){return i.kind==="file"})[0]; var names=[]; var p=__env.items[f.parentId]; while(p){names.unshift(p.name); p=p.parentId?__env.items[p.parentId]:null;} return JSON.stringify(names);})()')
    chain = json.loads(parent_chain)
    check('드라이브 폴더 구조: 인천성산교회 행정 파일 공용 > 업무지시_자료 > YYYY > MM > 업무폴더', chain[0] == '인천성산교회 행정 파일 공용' and chain[1] == '업무지시_자료' and len(chain) == 5, chain)

    # A sync: unread 0, status 확인
    sa2 = env.ok('sync', ta)
    t1a2 = [t for t in sa2['tasks'] if t['id'] == tid1][0]
    check('대상자 A 재sync: 읽음 처리 후 배지 0', t1a2['unreadCount'] == 0 and t1a2['my']['status'] == '확인', t1a2['unreadCount'])
    # admin sync: readAt 표시 + 누가 읽었는지
    sadm = env.ok('sync', admin_token)
    t1adm = [t for t in sadm['tasks'] if t['id'] == tid1][0]
    a_t = [t for t in t1adm['targets'] if t['memberId'] == ida][0]
    b_t = [t for t in t1adm['targets'] if t['memberId'] == idb][0]
    check('지시자 화면: A 확인(읽음 시각), B 미확인', a_t['status'] == '확인' and bool(a_t['readAt']) and b_t['status'] == '미확인' and not b_t['readAt'], [a_t, b_t])
    check('지시자 화면: 상태 카운트(확인1·미확인1)', t1adm['statusCounts']['확인'] == 1 and t1adm['statusCounts']['미확인'] == 1, t1adm['statusCounts'])

    # B 열람 (afterSeq 지원 확인)
    gb0 = env.ok('task.get', tb, taskId=tid1, afterSeq=2)
    check('대상자 B 열람: afterSeq 이후 메시지만', len(gb0['messages']) >= 1 and all(m['seq'] > 2 for m in gb0['messages']), gb0['messages'])
    check('대상자 B 열람: 자동 확인', gb0['me']['myStatus'] == '확인')

    # ---------- 5. 상태 추적: 진행중 → 완료 ----------
    env.push.requests.clear()
    r1 = env.ok('task.status', ta, taskId=tid1, status='진행중')
    check('상태: A 진행중 → startedAt 기록', r1['status'] == '진행중' and bool(r1['target']['startedAt']) and bool(r1['target']['doneAt']) is False, r1['target'])
    check('상태: 진행중 시스템 메시지', r1['systemMessage']['kind'] == 'system' and '진행' in r1['systemMessage']['body'], r1['systemMessage'])
    check('상태: 진행중 알림 → 지시자와 다른 대상자 B에게 push 발송', len(env.push.requests) == 2 and all(r.get('ok') for r in env.push.requests), [r.get('error') for r in env.push.requests])
    # B 가 볼 때 이전 메시지 이후 seq
    gb1 = env.ok('task.get', tb, taskId=tid1)
    check('B 화면: A 상태 변화 시스템 메시지 보임', any('진행' in m['body'] for m in gb1['messages'] if m['kind'] == 'system'), gb1['messages'][-2:])

    env.push.requests.clear()
    r2 = env.ok('task.status', ta, taskId=tid1, status='완료')
    check('상태: A 완료 → doneAt 기록', r2['status'] == '완료' and bool(r2['target']['doneAt']), r2['target'])
    r2b = env.ok('task.status', ta, taskId=tid1, status='완료')
    check('상태: 같은 상태 재요청은 unchanged', r2b.get('unchanged') is True, r2b)
    r3 = env.ok('task.status', ta, taskId=tid1, status='진행중')
    check('상태: 완료 → 진행중 재개 시 doneAt 비움', r3['status'] == '진행중' and r3['target']['doneAt'] == '', r3['target'])
    r4 = env.ok('task.status', ta, taskId=tid1, status='완료')

    # 권한: B는 다른 사람(A)의 상태를 못 바꿈
    rbad = env.call_raw('task.status', tb, taskId=tid1, status='확인', memberId=ida)
    check('권한: 일반 대상자는 다른 교역자 상태 변경 불가', rbad['ok'] is False and rbad['code'] == 'FORBIDDEN', rbad)
    # 지시자(관리자)는 B의 상태를 바꿀 수 있음
    env.push.requests.clear()
    r5 = env.ok('task.status', admin_token, taskId=tid1, status='진행중', memberId=idb)
    check('지시자: 대상자 B 상태 변경 가능 + B에게 알림', r5['status'] == '진행중' and len(env.push.requests) == 1, len(env.push.requests))

    # nudge: 미확인 대상자 없음 → 0
    n0 = env.ok('task.nudge', admin_token, taskId=tid1)
    check('재알림: 미확인 대상자 없으면 0건', n0['count'] == 0, n0)

    # 두 번째 업무: C·B 대상, 미확인만 보기/필터 데이터
    env.push.requests.clear()
    created2 = env.ok('task.create', admin_token, title='성탄 감사예배 현수막 시안', content='현수막 문구 시안 2개를 화요일까지 올려 주세요.', targetIds=[idb, idc], attachments=[])
    tid2 = created2['taskId']
    sadm = env.ok('sync', admin_token)
    t2 = [t for t in sadm['tasks'] if t['id'] == tid2][0]
    check('업무 2: 미확인 대상 2명(hasUnreadTarget)', t2['hasUnreadTarget'] is True and t2['statusCounts']['미확인'] == 2, t2['statusCounts'])
    check('업무 2: 두 번째 업무가 목록 상단(최신순)', sadm['tasks'][0]['id'] == tid2)
    n1 = env.ok('task.nudge', admin_token, taskId=tid2)
    check('재알림: 미확인 대상 2명에게 발송', n1['count'] == 2 and len(env.push.requests) == 2, n1)

    # ---------- 6. 댓글·첨부파일 주고받기 ----------
    env.push.requests.clear()
    c1 = env.ok('task.comment', tb, taskId=tid2, body='시안 초안을 먼저 올려 봅니다.', attachments=[make_file('현수막_시안.png', b'\x89PNGfakepng', 'image/png')])
    check('댓글: seq 증가·첨부 저장', c1['seq'] >= 2 and len(c1['message']['attachments']) == 1, c1)
    comment_notifs = [r for r in env.push.requests if r.get('ok')]
    check('댓글 알림: 지시자(관리자)에게 push, 다른 대상자 C에게 in-app 알림(작성자 본인 제외)', len(comment_notifs) == 1 and comment_notifs[0]['url'] == sub_admin['endpoint'], [(r['url'], r.get('error')) for r in env.push.requests])
    check('댓글 알림 본문: 메시지 요약', any('시안 초안' in r['payload']['body'] for r in comment_notifs), [r['payload']['body'] for r in comment_notifs])
    comm_rows = json.loads(env.ctx.eval('JSON.stringify(readTable_("NOTIFS").filter(function(n){return n.type==="comment" && n.taskId===' + json.dumps(tid2) + '}))'))
    check('댓글 알림: C에게도 알림 기록(구독 없음 → inapp), B(작성자)에게는 없음', len(comm_rows) == 2 and any(r['memberId'] == idc and r['status'] == 'inapp' for r in comm_rows) and all(r['memberId'] != idb for r in comm_rows), comm_rows)
    gb_c = env.ok('task.comment', tb, taskId=tid2, body='', attachments=[]) if False else None
    bad_comment = env.call_raw('task.comment', tb, taskId=tid2, body='', attachments=[])
    check('댓글 검증: 내용·첨부 모두 비면 거부', bad_comment['ok'] is False)
    # 파일 접근: 참여자 C 가능, 비참여자 A 불가
    att2 = c1['message']['attachments'][0]
    f_c = env.ok('file.get', tc, fileId=att2['id'])
    check('첨부: 참여자 C 다운로드 가능', base64.b64decode(f_c['data']) == b'\x89PNGfakepng')
    f_a = env.call_raw('file.get', ta, fileId=att2['id'])
    check('첨부: 비참여자 A 다운로드 차단', f_a['ok'] is False and f_a['code'] == 'FORBIDDEN', f_a)
    # C가 task.get 하면 미확인 → 확인, 댓글 unread 반영
    sc_before = env.ok('sync', tc)
    t2c = [t for t in sc_before['tasks'] if t['id'] == tid2][0]
    check('C sync: 새 업무+댓글 안 읽음 배지 2', t2c['unreadCount'] == 2, t2c['unreadCount'])
    gc = env.ok('task.get', tc, taskId=tid2)
    check('C 열람: 확인 처리 + 댓글 말풍선 보임', gc['me']['myStatus'] == '확인' and any(m['kind'] == 'comment' for m in gc['messages']), gc['me'])

    # ---------- 7. 방해금지 시간 (야간/예배) 대기 + 5분 트리거 발송 ----------
    env.push.requests.clear()
    # A: 지금 시각(KST)을 끼는 방해금지 구간 설정 (자정 넘김 포함)
    now_kst = kst_now(env)
    start_m = now_kst - timedelta(minutes=30)
    end_m = now_kst + timedelta(minutes=30)
    env.ok('me.update', ta, notify={'quietEnabled': True, 'quietStart': start_m.strftime('%H:%M'), 'quietEnd': end_m.strftime('%H:%M'), 'skipWorship': False, 'pushEnabled': True})
    created3 = env.ok('task.create', admin_token, title='방해금지 시간 테스트', content='지금은 A에게 알림이 대기되어야 합니다.', targetIds=[ida])
    # A의 알림: pending + deliverAfter 미래, push 발송 안 됨
    notifs_a = env.ctx.eval('JSON.stringify(readTable_("NOTIFS").filter(function(n){return n.type==="task" && n.taskId===' + json.dumps(created3['taskId']) + ' && n.memberId===' + json.dumps(ida) + '}))')
    notifs_a = json.loads(notifs_a)
    check('방해금지: A 알림은 pending 으로 대기', len(notifs_a) == 1 and notifs_a[0]['status'] == 'pending', notifs_a)
    check('방해금지: deliverAfter 가 미래 시각', notifs_a[0]['deliverAfter'] > notifs_a[0]['createdAt'], notifs_a[0])
    check('방해금지: 대기 중에는 push 발송 0건', len(env.push.requests) == 0, len(env.push.requests))
    fl = json.loads(env.fn('flushNotificationQueue'))
    check('트리거: 아직 시간 전이면 flush 발송 0건', fl == 0, fl)
    # 시간이 지난 것으로 시트의 deliverAfter 를 과거로 바꾸고 flush 실행
    env.ctx.eval('(function(){var rows=readTable_("NOTIFS"); for(var i=0;i<rows.length;i++){ if(rows[i].id===' + json.dumps(notifs_a[0]['id']) + '){ updateRow_("NOTIFS", rows[i]._row, {deliverAfter: "2000-01-01T00:00:00+09:00"}); } } var ms=readTable_("MEMBERS"); for(var j=0;j<ms.length;j++){ if(ms[j].id===' + json.dumps(ida) + '){ updateRow_("MEMBERS", ms[j]._row, {notifyJson: JSON.stringify({quietEnabled:false,quietStart:"22:00",quietEnd:"07:00",skipWorship:false,pushEnabled:true})}); } } })()')
    fl2 = json.loads(env.fn('flushNotificationQueue'))
    notifs_a2 = json.loads(env.ctx.eval('JSON.stringify(readTable_("NOTIFS").filter(function(n){return n.id===' + json.dumps(notifs_a[0]['id']) + '}))'))
    check('트리거: 시간이 지나면 flush가 대기 알림 발송', fl2 == 1 and notifs_a2[0]['status'] == 'sent' and len([r for r in env.push.requests if r.get('ok')]) == 1, (fl2, notifs_a2))
    check('방해금지 해제 후 도착한 푸시 payload 확인', env.push.requests[-1].get('ok') and '방해금지' in env.push.requests[-1]['payload']['title'], env.push.requests[-1].get('error'))

    # 예배 시간 억제: 지금 요일·시각을 덮는 예배 구간을 설정해 B에게 대기
    env.push.requests.clear()
    dow = (now_kst.weekday() + 1) % 7  # JS getDay: 0=Sun
    ws = now_kst - timedelta(minutes=10)
    we = now_kst + timedelta(minutes=20)
    wins = [{'days': [dow], 'start': ws.strftime('%H:%M'), 'end': we.strftime('%H:%M'), 'label': '테스트 예배'}]
    env.ok('settings.update', admin_token, worshipWindows=wins)
    cur = env.ok('settings.update', admin_token, appName='인천성산교회 업무지시')
    check('설정: 예배 시간 구간 저장', len(cur['settings']['worshipWindows']) == 1 and cur['settings']['worshipWindows'][0]['label'] == '테스트 예배', cur['settings']['worshipWindows'])
    env.ok('me.update', tb, notify={'quietEnabled': False, 'quietStart': '22:00', 'quietEnd': '07:00', 'skipWorship': True, 'pushEnabled': True})
    created4 = env.ok('task.create', admin_token, title='예배 중 알림 억제 테스트', content='예배 시간에는 대기', targetIds=[idb])
    notifs_b = json.loads(env.ctx.eval('JSON.stringify(readTable_("NOTIFS").filter(function(n){return n.taskId===' + json.dumps(created4['taskId']) + '}))'))
    check('예배 시간 억제: B 알림 pending', len(notifs_b) == 1 and notifs_b[0]['status'] == 'pending' and len(env.push.requests) == 0, notifs_b)
    # 예외: pushEnabled=false → muted, 큐에도 안 쌓임
    env.ok('me.update', tc, notify={'quietEnabled': False, 'quietStart': '22:00', 'quietEnd': '07:00', 'skipWorship': False, 'pushEnabled': False})
    created5 = env.ok('task.create', admin_token, title='알림 끔 테스트', content='알림 꺼짐', targetIds=[idc])
    notifs_c = json.loads(env.ctx.eval('JSON.stringify(readTable_("NOTIFS").filter(function(n){return n.taskId===' + json.dumps(created5['taskId']) + '}))'))
    check('알림 끔: muted 상태로 기록, push 없음', len(notifs_c) == 1 and notifs_c[0]['status'] == 'muted', notifs_c)
    # 예배 시간 해제: 대기 중이던 B 알림이 바로 발송
    env.push.requests.clear()
    env.ok('settings.update', admin_token, worshipWindows=[])
    env.ok('me.update', tb, notify={'quietEnabled': False, 'quietStart': '22:00', 'quietEnd': '07:00', 'skipWorship': True, 'pushEnabled': True})
    # tb의 대기 알림은 worshipWindows 가 비면 flush 때 발송됨
    fl3 = json.loads(env.fn('flushNotificationQueue'))
    pending_b = json.loads(env.ctx.eval('JSON.stringify(readTable_("NOTIFS").filter(function(n){return n.taskId===' + json.dumps(created4['taskId']) + ' && n.status==="pending"}))'))
    check('예배 시간 해제 후 대기 알림 발송(me.update 또는 flush)', any(r.get('ok') for r in env.push.requests) and len(pending_b) == 0, (fl3, pending_b, [r.get('error') for r in env.push.requests]))
    # 기본 예배 시간 복원
    env.ok('settings.update', admin_token, worshipWindows=json.loads(env.ctx.eval('JSON.stringify(DEFAULT_WORSHIP_WINDOWS)')))

    # ---------- 8. 푸시 실패·구독 만료·테스트 푸시·릴레이 ----------
    # 410 Gone 구독 → 비활성화
    env.push.requests.clear()
    sub_gone = env.push.make_subscription('gone')
    sub_gone['endpoint'] = sub_gone['endpoint'].replace('/send/', '/send/force410-')
    env.push.subs[sub_gone['endpoint']] = env.push.subs.pop(list(env.push.subs.keys())[-1])
    env.ok('push.subscribe', ta, subscription=sub_gone, ua='old-phone')
    pt = env.ok('push.test', ta)
    check('테스트 푸시: 실패해도 in-app/실패 기록', pt['status'] in ('sent', 'failed') and 'error' in pt, pt)
    subs_a = json.loads(env.ctx.eval('JSON.stringify(readTable_("SUBS").filter(function(s){return s.memberId===' + json.dumps(ida) + '}))'))
    gone_row = [s for s in subs_a if 'force410' in s['endpoint']][0]
    check('푸시 410: 구독 자동 비활성화', gone_row['active'] == 'N', gone_row)
    # 정상 구독은 여전히 살아있어 테스트 푸시가 정상 발송됨
    check('테스트 푸시: 정상 구독으로 발송됨', pt['status'] == 'sent' and len([r for r in env.push.requests if r.get('ok')]) >= 1, pt)

    # 릴레이 확장 포인트
    env.push.requests.clear()
    env.ctx.eval('PropertiesService.getScriptProperties().setProperty("WT_PUSH_RELAY_URL", "https://relay.example.test/push")')
    env.ctx.eval('PropertiesService.getScriptProperties().setProperty("WT_PUSH_RELAY_KEY", "relay-secret")')
    pb = env.ok('push.test', tb)
    relay_reqs = [r for r in env.push.requests if r['url'].startswith('https://relay.example.test/')]
    check('릴레이: 설정 시 릴레이로 먼저 전송(채널 relay)', pb['status'] == 'sent' and len(relay_reqs) == 1 and relay_reqs[0].get('relay_payload', {}).get('subscription', {}).get('endpoint') == sub_b['endpoint'], relay_reqs)
    relay_payload = relay_reqs[0]['relay_payload']
    check('릴레이 payload: 제목·본문·VAPID 공개키 포함', 'title' in relay_payload['payload'] and len(relay_payload['vapid']['publicKey']) > 80 and relay_payload['vapid']['subject'].startswith('mailto:'), relay_payload)
    env.ctx.eval('PropertiesService.getScriptProperties().deleteProperty("WT_PUSH_RELAY_URL")')

    # ---------- 9. 보관·삭제·교역자 비활성·재발급 ----------
    env.ok('task.archive', admin_token, taskId=tid1, archived=True)
    sa3 = env.ok('sync', ta)
    check('보관: 대상자 목록에서 숨김', all(t['id'] != tid1 for t in sa3['tasks']))
    sadm2 = env.ok('sync', admin_token)
    t1arch = [t for t in sadm2['tasks'] if t['id'] == tid1]
    check('보관: 관리자 목록에는 archived 표시', len(t1arch) == 1 and t1arch[0]['archived'] is True, t1arch)
    unarch = env.ok('task.archive', admin_token, taskId=tid1, archived=False)
    check('보관 해제', unarch['archived'] is False)

    # 비활성화 → 로그인 차단, 재활성화 → 새 토큰 재발급
    env.ok('member.update', admin_token, memberId=idc, active=False)
    blocked = env.call_raw('sync', tc)
    check('비활성 교역자: 초대 링크 차단', blocked['ok'] is False and blocked['code'] == 'AUTH', blocked)
    env.ok('member.update', admin_token, memberId=idc, active=True)
    re = env.ok('member.reissue', admin_token, memberId=idc)
    tc2 = re['member']['token']
    check('토큰 재발급: 이전 토큰 무효, 새 토큰 유효', env.call_raw('sync', tc)['ok'] is False and env.ok('sync', tc2)['me']['id'] == idc)
    # 관리자 자기 비활성 차단
    self_block = env.call_raw('member.update', admin_token, memberId=me_admin['id'], active=False)
    check('관리자 자기 비활성 차단', self_block['ok'] is False)

    # 업무 삭제: 행·드라이브 파일 정리
    env.ok('task.delete', admin_token, taskId=tid1)
    left = env.ctx.eval('JSON.stringify({t:readTable_("TASKS").filter(function(r){return r.id===' + json.dumps(tid1) + '}).length, tg:readTable_("TARGETS").filter(function(r){return r.taskId===' + json.dumps(tid1) + '}).length, m:readTable_("MESSAGES").filter(function(r){return r.taskId===' + json.dumps(tid1) + '}).length, f:readTable_("FILES").filter(function(r){return r.taskId===' + json.dumps(tid1) + '}).length})')
    left = json.loads(left)
    trashed = env.ctx.eval('JSON.stringify(Object.values(__env.items).filter(function(i){return i.kind==="file" && i.trashed}).length)')
    check('업무 삭제: 시트 행 정리 + 드라이브 파일 휴지통', left == {'t': 0, 'tg': 0, 'm': 0, 'f': 0} and json.loads(trashed) >= 1, (left, trashed))

    # 교역자 완전 삭제: 활성 상태면 거부, 비활성 후 삭제
    d1 = env.call_raw('member.delete', admin_token, memberId=idc)
    check('교역자 삭제: 활성 상태 거부', d1['ok'] is False)
    env.ok('member.update', admin_token, memberId=idc, active=False)
    d2 = env.ok('member.delete', admin_token, memberId=idc)
    check('교역자 삭제: 비활성 후 완전 삭제', d2['deleted'] is True and env.call_raw('sync', tc2)['ok'] is False)

    # ---------- 10. 알림 읽음 처리·마지막 점검 ----------
    sr = env.ok('sync', admin_token)
    check('관리자 sync: unreadNotif > 0 (알림함)', sr['unreadNotif'] > 0, sr['unreadNotif'])
    rr = env.ok('notif.readAll', admin_token)
    sr2 = env.ok('sync', admin_token)
    check('알림 모두 읽음: unreadNotif 0', rr['read'] > 0 and sr2['unreadNotif'] == 0, (rr, sr2['unreadNotif']))
    check('트리거 등록 함수', '5분' in env.fn('installTriggers') and len(json.loads(env.ctx.eval('JSON.stringify(__env.triggers)'))) == 1)

    # 신규 관리자 초대 링크 재발급
    new_link = env.fn('resetAdminToken')
    new_admin_token = new_link.split('#token=')[1]
    check('resetAdminToken: 새 링크로 로그인, 옛 토큰 무효', env.ok('sync', new_admin_token)['me']['isAdmin'] is True and env.call_raw('sync', admin_token)['ok'] is False)

    # ---------- 결과 ----------
    passed = sum(1 for c in checks if c['ok'])
    failed = len(checks) - passed
    report = {'passed': passed, 'failed': failed, 'total': len(checks), 'checks': checks}
    (ROOT / 'tests' / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'\n=== 결과: {passed}/{len(checks)} 통과, 실패 {failed} ===')
    return 0 if failed == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
