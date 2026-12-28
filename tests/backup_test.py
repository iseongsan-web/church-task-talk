#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""NAS 주 1회 백업 검증 — ops/nas-weekly-backup/

이 환경에는 PowerShell(pwsh) 이 없어 sync_to_nas.ps1 을 직접 실행할 수 없습니다. 그래서
 ① 스크립트 정적 검사(안전 규칙·경로 구조·지우기 금지·하드코딩 금지·CSV 로그·괄호 균형)
 ② 스크립트와 같은 규칙을 옮긴 Python 미러로 실제 폴더 시뮬레이션(모든 방 종류·금지 문자·중복 이름·
    바뀐 파일 버전 보존·원본 삭제 후에도 NAS 보존·매니페스트 빠진 파일 대조)
을 수행합니다.

사용: python3 tests/backup_test.py
결과: tests/backup_report.json
"""
import csv
import hashlib
import json
import os
import pathlib
import re
import shutil
import sys
import tempfile
from datetime import datetime, timezone, timedelta

ROOT = pathlib.Path(__file__).resolve().parent.parent
OPS = ROOT / 'ops' / 'nas-weekly-backup'
CHECKS = []


def check(name, cond, detail=''):
    CHECKS.append({'name': name, 'ok': bool(cond), 'detail': '' if cond else str(detail)[:500]})
    print(('  ✓ ' if cond else '  ✗ ') + name + ('' if cond else f'  [{str(detail)[:300]}]'))


def ps_balance(text):
    """PowerShell 문자열·주석을 건너뛰고 (), {}, [] 짝을 센다."""
    pairs = {')': '(', '}': '{', ']': '['}
    stack = []
    i, n = 0, len(text)
    in_block_comment = False
    while i < n:
        c = text[i]
        if in_block_comment:
            if text.startswith('#>', i):
                in_block_comment = False
                i += 2
                continue
            i += 1
            continue
        if text.startswith('<#', i):
            in_block_comment = True
            i += 2
            continue
        if c == '#':
            j = text.find('\n', i)
            i = n if j < 0 else j + 1
            continue
        if c == "'":
            i += 1
            while i < n:
                if text[i] == "'":
                    if i + 1 < n and text[i + 1] == "'":
                        i += 2
                        continue
                    i += 1
                    break
                i += 1
            continue
        if c == '"':
            i += 1
            while i < n:
                if text[i] == '`':
                    i += 2
                    continue
                if text[i] == '"':
                    i += 1
                    break
                i += 1
            continue
        if c in '({[':
            stack.append(c)
        elif c in ')}]':
            if not stack or stack[-1] != pairs[c]:
                return False, f'짝 불일치 {c} at {i}'
            stack.pop()
        i += 1
    if in_block_comment or stack:
        return False, f'닫히지 않음: {stack[:5]} block={in_block_comment}'
    return True, ''


# ---------------------------------------------------------------------------
# sync_to_nas.ps1 규칙의 Python 미러 (경로 매핑·이름·버전·추가 전용)
# ---------------------------------------------------------------------------
ILLEGAL_RE = re.compile(r'[\\/:*?"<>|\x00-\x1f\x7f]')


def safe_segment(text, max_len=60, fallback='이름없음'):
    if text is None or str(text).strip() == '':
        return fallback
    s = ILLEGAL_RE.sub('_', str(text))
    s = re.sub(r'\s+', ' ', s).strip().rstrip('.')
    if not s:
        s = fallback
    if re.match(r'(?i)^(con|prn|aux|nul|com[1-9]|lpt[1-9])$', s):
        s = '_' + s
    if len(s) > max_len:
        s = s[:max_len].strip()
    return s or fallback


def split_name(name):
    dot = name.rfind('.')
    if dot > 0 and len(name) - dot <= 12:
        return name[:dot], name[dot:]
    return name, ''


def resolve_target_group(rel, modified_utc, manifest_row):
    segs = rel.replace('\\', '/').split('/')
    month_key = ''
    if len(segs) >= 3 and segs[0] == '단체창':
        mm = segs[1].zfill(2) if re.match(r'^\d{1,2}$', segs[1]) else ''
        if manifest_row and manifest_row.get('createdAt'):
            dt = datetime.fromisoformat(manifest_row['createdAt'].replace('Z', '+00:00')).astimezone(timezone(timedelta(hours=9)))
            month_key = dt.strftime('%Y-%m')
        else:
            month_key = modified_utc.astimezone(timezone(timedelta(hours=9))).strftime('%Y-%m')
        if mm and len(month_key) == 7:
            month_key = month_key[:5] + mm
        return month_key, '전체방_전체채팅방'
    if len(segs) >= 4 and segs[0] == '채팅방':
        room_key = segs[1]
        mm = segs[2].zfill(2) if re.match(r'^\d{1,2}$', segs[2]) else ''
        if manifest_row and manifest_row.get('createdAt'):
            dt = datetime.fromisoformat(manifest_row['createdAt'].replace('Z', '+00:00')).astimezone(timezone(timedelta(hours=9)))
            month_key = dt.strftime('%Y-%m')
        else:
            month_key = modified_utc.astimezone(timezone(timedelta(hours=9))).strftime('%Y-%m')
        if mm and len(month_key) == 7:
            month_key = month_key[:5] + mm
        prefix, name = '채팅방', room_key
        if manifest_row:
            rt = manifest_row.get('roomType', '')
            if rt == 'direct':
                prefix = '1:1방'
            elif rt == 'group':
                prefix = '단체방'
            elif rt == 'all':
                prefix = '전체방'
            if manifest_row.get('roomTitle'):
                name = manifest_row['roomTitle']
        if room_key.startswith('dm'):
            prefix = '1:1방'
        return month_key, safe_segment(prefix, 10, '채팅방') + '_' + safe_segment(name, 50, room_key)
    if len(segs) >= 4 and re.match(r'^\d{4}$', segs[0]) and re.match(r'^\d{2}$', segs[1]):
        month_key = segs[0] + '-' + segs[1]
        folder = segs[2]
        task_id, title = '', ''
        m = re.match(r'^\d{4}-\d{2}-\d{2}_(t[0-9a-z]+)_?(.*)$', folder)
        if m:
            task_id, title = m.group(1), m.group(2)
        else:
            m2 = re.match(r'^\d{4}-\d{2}-\d{2}_(.+)$', folder)
            if m2:
                title = m2.group(1)
        if manifest_row:
            if manifest_row.get('taskId'):
                task_id = manifest_row['taskId']
            if manifest_row.get('taskTitle'):
                title = manifest_row['taskTitle']
        if not title.strip():
            title = folder
        group = '업무_' + safe_segment(title, 45, '제목없음')
        if task_id:
            group = group + '_' + safe_segment(task_id, 20, '')
        return month_key, group
    month_key = modified_utc.astimezone(timezone(timedelta(hours=9))).strftime('%Y-%m')
    first_dir = segs[0] if len(segs) >= 2 else '기타'
    return month_key, '기타_' + safe_segment(first_dir, 40, '자료')


def mirror_sync(src_root, nas_root, manifest=None, dry_run=False):
    """sync_to_nas.ps1 과 같은 규칙의 시뮬레이션. 결과 rows/summary 반환."""
    m_drive, m_rel, m_names = {}, {}, {}
    for mf in ((manifest or {}).get('files') or []):
        if mf.get('driveFileId'):
            m_drive[mf['driveFileId']] = mf
        if mf.get('drivePath'):
            dp = mf['drivePath'].replace('/', '\\')
            dp = re.sub(r'^\s*[^\\]+\\', '', dp)
            m_rel[dp.lower()] = mf
        m_names.setdefault(mf.get('fileName', '') + '|' + str(mf.get('size', 0)), []).append(mf)

    rows = []
    seen_manifest = set()
    count = {'copied': 0, 'versioned': 0, 'skipped': 0, 'errors': 0}
    bytes_copied = 0
    for dirpath, _dirs, filenames in os.walk(src_root):
        for fn in filenames:
            full = os.path.join(dirpath, fn)
            rel = os.path.relpath(full, src_root)
            st = os.stat(full)
            mod = datetime.fromtimestamp(st.st_mtime, tz=timezone.utc)
            mf = m_rel.get(rel.replace('/', '\\').lower())
            if not mf:
                cand = m_names.get(fn + '|' + str(st.st_size), [])
                mf = cand[0] if cand else None
            if mf:
                seen_manifest.add(mf.get('driveFileId') or mf.get('fileId'))
            month_key, group = resolve_target_group(rel, mod, mf)
            group = safe_segment(group, 70, '기타')
            file_id = (mf or {}).get('driveFileId') or 'local-' + hashlib.sha1(rel.lower().encode('utf-8')).hexdigest()[:10]
            file_id = safe_segment(file_id, 80, 'id')
            base, ext = split_name(fn)
            base = safe_segment(base, 100, 'file')
            ext = ILLEGAL_RE.sub('_', ext)
            leaf = f'{base}_{file_id}{ext}'
            if len(leaf) > 180:
                keep = max(10, 180 - (len(file_id) + len(ext) + 2))
                leaf = base[:min(len(base), keep)] + '_' + file_id + ext
            tdir = os.path.join(nas_root, month_key, group)
            tpath = os.path.join(tdir, leaf)
            src_hash = hashlib.sha256(open(full, 'rb').read()).hexdigest()
            action, note = 'copied', ''
            if os.path.exists(tpath):
                same = False
                try:
                    if os.path.getsize(tpath) == st.st_size:
                        if hashlib.sha256(open(tpath, 'rb').read()).hexdigest() == src_hash:
                            same = True
                except OSError:
                    same = False
                if same:
                    count['skipped'] += 1
                    rows.append({'action': 'skipped', 'source': rel, 'target': os.path.join(month_key, group, leaf), 'size': st.st_size, 'note': '', 'sha256': src_hash})
                    continue
                # 가장 최근 버전(__vN) 찾아서 같은 내용이면 건너뜀
                latest_v = 1
                latest_path = tpath
                probe = 2
                while os.path.exists(os.path.join(tdir, f'{base}_{file_id}__v{probe}{ext}')):
                    latest_path = os.path.join(tdir, f'{base}_{file_id}__v{probe}{ext}')
                    latest_v = probe
                    probe += 1
                if latest_v > 1 and os.path.getsize(latest_path) == st.st_size and hashlib.sha256(open(latest_path, 'rb').read()).hexdigest() == src_hash:
                    count['skipped'] += 1
                    rows.append({'action': 'skipped', 'source': rel, 'target': os.path.join(month_key, group, os.path.basename(latest_path)), 'size': st.st_size, 'note': '', 'sha256': src_hash})
                    continue
                new_v = latest_v + 1
                leaf = f'{base}_{file_id}__v{new_v}{ext}'
                tpath = os.path.join(tdir, leaf)
                action, note = 'versioned', '원본이 바뀌어 기존 버전을 보존하고 새 버전으로 저장'
            if not dry_run:
                os.makedirs(tdir, exist_ok=True)
                with open(full, 'rb') as rf, open(tpath, 'xb') as wf:   # xb = 덮어쓰기 금지
                    wf.write(rf.read())
            count['copied' if action == 'copied' else 'versioned'] += 1
            bytes_copied += st.st_size
            rows.append({'action': action, 'source': rel, 'target': os.path.join(month_key, group, leaf), 'size': st.st_size, 'note': note, 'sha256': src_hash})
    missing = []
    if manifest:
        for mf in (manifest.get('files') or []):
            mid = mf.get('driveFileId') or mf.get('fileId')
            if mid not in seen_manifest:
                missing.append(mf)
    return {'rows': rows, 'count': count, 'bytes': bytes_copied, 'missing': missing, 'seenManifest': seen_manifest}


def main():
    sync_ps = (OPS / 'sync_to_nas.ps1').read_text(encoding='utf-8')
    reg_ps = (OPS / 'register_weekly_task.ps1').read_text(encoding='utf-8')
    cfg_txt = (OPS / 'config.example.json').read_text(encoding='utf-8')
    readme = (OPS / 'README.md').read_text(encoding='utf-8')
    gitignore = (ROOT / '.gitignore').read_text(encoding='utf-8')

    # ---------- ① 정적 검사 ----------
    check('ps1 괄호 균형: sync_to_nas.ps1', ps_balance(sync_ps)[0], ps_balance(sync_ps)[1])
    check('ps1 괄호 균형: register_weekly_task.ps1', ps_balance(reg_ps)[0], ps_balance(reg_ps)[1])
    check('추가 전용: Remove-Item/rm/del 없음(지우기 코드 없음)', not re.search(r'\b(Remove-Item|ri|rm|del)\b', sync_ps), re.findall(r'\b(?:Remove-Item|ri|rm|del)\b', sync_ps)[:3])
    check('추가 전용: File.Copy overwrite=false($false)', '[System.IO.File]::Copy($file.LocalPath, $targetPath, $false)' in sync_ps)
    check('금지 문자 치환: [\\\\/:*?"<>|] → _', "'[\\\\/:*?\"<>|]'" in sync_ps)
    check('경로 구조: [NAS_ROOT]\\연-월\\[방구분_방이름|업무명]\\[원본]_[파일ID][확장자]',
          'Join-Path (Join-Path $nasRoot $monthKey) $groupSeg' in sync_ps and "$baseName + '_' + $fileId + $ext" in sync_ps)
    check('방 구분 폴더: 전체방_전체채팅방 · 단체방 · 1:1방 · 업무_', all(s in sync_ps for s in ["'전체방_전체채팅방'", "'단체방'", "'1:1방'", "'업무_'"]) )
    check('바뀐 파일 버전 보존: __v2 새 파일명(기존 파일 유지·최신 버전과 같으면 건너뜀)', "'__v' + $newV" in sync_ps and '$newV = $latestV + 1' in sync_ps and '$latestHash -eq $srcHash' in sync_ps)
    check('CSV 로그: logs\\YYYYMMDD_HHMMSS.csv + .summary.txt', "Get-Date -Format 'yyyyMMdd_HHmmss'" in sync_ps and 'Export-Csv' in sync_ps and '.summary.txt' in sync_ps)
    check('매니페스트 대조: backup.manifest 호출·빠진 파일 종료 코드 2', "action = 'backup.manifest'" in sync_ps and 'exit 2' in sync_ps and '빠진 파일' in sync_ps)
    check('rclone 모드 지원: lsjson · copyto', 'lsjson -R --files-only' in sync_ps and 'copyto' in sync_ps)
    check('local 모드(Google 드라이브 데스크톱/RaiDrive 폴더) 지원', "Get-ChildItem -LiteralPath $resolved -Recurse -File" in sync_ps)
    check('dry-run 지원: -DryRun 시 NAS 에 쓰지 않음', '$isDryRun' in sync_ps and 'DRY-RUN' in sync_ps)
    check('작업 스케줄러 등록 스크립트: 주간 트리거·해제', '-Weekly' in reg_ps and 'Unregister-ScheduledTask' in reg_ps and 'ChurchTaskTalk-NAS-WeeklyBackup' in reg_ps)
    check('config.example.json 유효 JSON·자리표시자만', (lambda o: o['nasRoot'].startswith('\\\\NAS-IP') and o['adminToken'].startswith('여기에_') and 'example' in o['nasPortalUrl'] if 'nasPortalUrl' in o else True)(json.loads(cfg_txt)))
    ip_re = re.compile(r'\b(?:192\.168|10\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b')
    check('하드코딩 사설 IP·이메일·토큰 없음(sync/register/config/README)',
          all(not ip_re.search(t) for t in (sync_ps, reg_ps, cfg_txt, readme))
          and not re.search(r'[\w.+-]+@[\w-]+\.[\w.]+', cfg_txt) and 'adminToken": "여기에_' in cfg_txt)
    check('.gitignore: config.json·logs/ 제외', 'ops/nas-weekly-backup/config.json' in gitignore and 'ops/nas-weekly-backup/logs/' in gitignore)
    check('README: 준비물·설정·dry-run·매니페스트·실패 점검 체크리스트·등록 안내',
          all(k in readme for k in ['준비물', 'dry-run', 'backup.manifest', '실패 알림 점검 체크리스트', 'register_weekly_task.ps1', '되돌리기', '종료 코드']))

    # ---------- ② 실제 폴더 시뮬레이션 (미러) ----------
    tmp = tempfile.mkdtemp(prefix='nasbackup-')
    try:
        src = os.path.join(tmp, '업무지시_자료')
        nas = os.path.join(tmp, 'NAS', '업무지시_자료')

        def put(rel, content, mtime=None):
            p = os.path.join(src, rel)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, 'wb') as f:
                f.write(content if isinstance(content, bytes) else content.encode('utf-8'))
            if mtime:
                ts = datetime.fromisoformat(mtime).timestamp()
                os.utime(p, (ts, ts))
            return p

        put('단체창/12/전체 안내 문의:.hwp', 'whole-room', '2026-12-20T10:00:00+09:00')
        put('채팅방/dm_u1_u2/12/가족사진 (1).jpg', b'\xff\xd8\xffjpeg', '2026-12-21T10:00:00+09:00')
        put('채팅방/r1a2b3c4/12/회의<자료>*?.pdf', b'%PDF', '2026-12-22T10:00:00+09:00')
        put('2026/12/2026-12-23_t20261223-ab12_주보 접기/시안 v1.pdf', b'%PDF-A', '2026-12-23T10:00:00+09:00')
        put('채팅방/dm_u1_u2/12/사진.jpg', b'photo-one', '2026-12-21T11:00:00+09:00')
        # 금지 문자만 다른 두 파일이 같은 이름으로 정리되는 경우(? 와 *) — 파일ID 로 충돌 없이 둘 다 보존
        put('단체창/12/같은 이름?.txt', b'collision-one', '2026-12-21T12:00:00+09:00')
        put('단체창/12/같은 이름*.txt', b'collision-two', '2026-12-21T13:00:00+09:00')

        manifest = {'count': 5, 'files': [
            {'fileId': 'att1', 'driveFileId': 'att1', 'fileName': '전체 안내 문의:.hwp', 'drivePath': '업무지시_자료/단체창/12/전체 안내 문의:.hwp', 'roomId': 'group', 'roomTitle': '전체 채팅방', 'roomType': 'all', 'size': len(b'whole-room'), 'createdAt': '2026-12-20T10:00:00+09:00'},
            {'fileId': 'att2', 'driveFileId': 'att2', 'fileName': '가족사진 (1).jpg', 'drivePath': '업무지시_자료/채팅방/dm_u1_u2/12/가족사진 (1).jpg', 'roomId': 'dm:u1_u2', 'roomTitle': '김사무', 'roomType': 'direct', 'size': len(b'\xff\xd8\xffjpeg'), 'createdAt': '2026-12-21T10:00:00+09:00'},
            {'fileId': 'att3', 'driveFileId': 'att3', 'fileName': '회의<자료>*?.pdf', 'drivePath': '업무지시_자료/채팅방/r1a2b3c4/12/회의<자료>*?.pdf', 'roomId': 'r1a2b3c4', 'roomTitle': '교역자방', 'roomType': 'group', 'size': len(b'%PDF'), 'createdAt': '2026-12-22T10:00:00+09:00'},
            {'fileId': 'att4', 'driveFileId': 'att4', 'fileName': '시안 v1.pdf', 'drivePath': '업무지시_자료/2026/12/2026-12-23_t20261223-ab12_주보 접기/시안 v1.pdf', 'roomId': '', 'taskId': 't20261223-ab12', 'taskTitle': '주보 접기', 'roomTitle': '업무: 주보 접기', 'roomType': 'task', 'size': len(b'%PDF-A'), 'createdAt': '2026-12-23T10:00:00+09:00'},
            {'fileId': 'att5', 'driveFileId': 'att5', 'fileName': '사진.jpg', 'drivePath': '업무지시_자료/채팅방/dm_u1_u2/12/사진.jpg', 'roomId': 'dm:u1_u2', 'roomTitle': '김사무', 'roomType': 'direct', 'size': len(b'photo-one'), 'createdAt': '2026-12-21T11:00:00+09:00'},
        ]}

        ALLROOM_DIR = '전체방_전체채팅방'
        DM_DIR = safe_segment('1:1방', 10) + '_' + safe_segment('김사무')
        GR_DIR = safe_segment('단체방', 10) + '_' + safe_segment('교역자방')
        TASK_DIR = '업무_' + safe_segment('주보 접기', 45) + '_' + safe_segment('t20261223-ab12', 20)
        L_ATT1 = safe_segment('전체 안내 문의:', 100) + '_att1.hwp'
        L_ATT2 = safe_segment('가족사진 (1)', 100) + '_att2.jpg'
        L_ATT3 = safe_segment('회의<자료>*?', 100) + '_att3.pdf'
        L_ATT4 = safe_segment('시안 v1', 100) + '_att4.pdf'
        L_ATT5 = safe_segment('사진', 100) + '_att5.jpg'

        r1 = mirror_sync(src, nas, manifest)
        check('시뮬 1차: 7개 모두 copied·오류 0', r1['count'] == {'copied': 7, 'versioned': 0, 'skipped': 0, 'errors': 0}, r1['count'])
        targets = {r['source']: r['target'] for r in r1['rows']}
        check('시뮬 1차: 전체 채팅방 → 2026-12\\전체방_전체채팅방\\파일_att1.hwp(금지 문자 : → _)',
              targets['단체창/12/전체 안내 문의:.hwp'] == os.path.join('2026-12', ALLROOM_DIR, L_ATT1), targets)
        check('시뮬 1차: 1:1 개인방 → 2026-12\\1_1방_김사무\\파일_att2.jpg (:)은 금지 문자라 _ 로)',
              targets['채팅방/dm_u1_u2/12/가족사진 (1).jpg'] == os.path.join('2026-12', DM_DIR, L_ATT2), targets)
        check('시뮬 1차: 단체(직군)방 → 2026-12\\단체방_교역자방\\회의_자료..._att3.pdf',
              targets['채팅방/r1a2b3c4/12/회의<자료>*?.pdf'] == os.path.join('2026-12', GR_DIR, L_ATT3), targets)
        check('시뮬 1차: 업무 첨부 → 2026-12\\업무_주보 접기_t20261223-ab12\\시안 v1_att4.pdf',
              targets['2026/12/2026-12-23_t20261223-ab12_주보 접기/시안 v1.pdf'] == os.path.join('2026-12', TASK_DIR, L_ATT4), targets)
        check('시뮬 1차: 1:1방 사진 → 1_1방_김사무\\사진_att5.jpg', targets['채팅방/dm_u1_u2/12/사진.jpg'] == os.path.join('2026-12', DM_DIR, L_ATT5), targets)
        # 금지 문자만 다른 같은 이름 두 파일 — local- 파일ID 로 서로 다른 이름, 둘 다 보존
        coll = [t for s_, t in targets.items() if s_.startswith('단체창/12/같은 이름')]
        check('시뮬 1차: 이름 충돌(같은 이름? · 같은 이름*) → 서로 다른 파일ID 이름으로 둘 다 보존(덮어쓰기 없음)',
              len(coll) == 2 and coll[0] != coll[1] and all(t.startswith(os.path.join('2026-12', ALLROOM_DIR)) for t in coll), coll)
        check('시뮬 1차: 매니페스트 빠진 파일 0', len(r1['missing']) == 0, r1['missing'])
        # 실제 NAS 파일 존재
        for t in targets.values():
            p = os.path.join(nas, t)
            if not os.path.exists(p):
                check(f'NAS 파일 존재: {t}', False)
                break
        else:
            check('시뮬 1차: NAS 에 파일 7개 저장됨', sum(len(fs) for _, _, fs in os.walk(nas)) == 7)

        # 2차 실행: 변화 없음 → 전부 skipped (추가 전용·중복 복사 없음)
        r2 = mirror_sync(src, nas, manifest)
        check('시뮬 2차(변화 없음): skipped 7·copied 0·versioned 0', r2['count'] == {'copied': 0, 'versioned': 0, 'skipped': 7, 'errors': 0}, r2['count'])
        check('시뮬 2차: NAS 파일 수 그대로 7개', sum(len(fs) for _, _, fs in os.walk(nas)) == 7)

        # 3차: 원본 파일 내용이 바뀜 → 기존 파일 그대로 두고 __v2 로 새 버전 보존
        put('단체창/12/전체 안내 문의:.hwp', 'whole-room-v2-content', '2026-12-28T10:00:00+09:00')
        r3 = mirror_sync(src, nas, manifest)
        check('시뮬 3차(파일 변경): versioned 1·나머지 skipped·기존 파일 유지', r3['count']['versioned'] == 1 and r3['count']['skipped'] == 6, r3['count'])
        dir_all = os.path.join(nas, '2026-12', ALLROOM_DIR)
        files_all = sorted(os.listdir(dir_all))
        v2name = safe_segment('전체 안내 문의:', 100) + '_att1__v2.hwp'
        check('시뮬 3차: 기존 ..._att1.hwp 보존 + ..._att1__v2.hwp 새 버전 생성(원본 내용도 그대로)',
              L_ATT1 in files_all and v2name in files_all
              and open(os.path.join(dir_all, L_ATT1), 'rb').read() == b'whole-room'
              and open(os.path.join(dir_all, v2name), 'rb').read() == b'whole-room-v2-content', files_all)
        # 4차: 또 바뀜 → __v3 (덮어쓰기 없음)
        put('단체창/12/전체 안내 문의:.hwp', 'whole-room-v3-content', '2026-12-29T10:00:00+09:00')
        r4 = mirror_sync(src, nas, manifest)
        v3name = safe_segment('전체 안내 문의:', 100) + '_att1__v3.hwp'
        check('시뮬 4차: 다시 바뀌면 __v3 로 보존(덮어쓰기 없음)', v3name in os.listdir(dir_all) and r4['count']['versioned'] == 1, os.listdir(dir_all))

        # 4.5차: v3 가 최신인 상태에서 또 실행 — 새 버전을 또 만들지 않고 skipped
        r45 = mirror_sync(src, nas, manifest)
        check('시뮬 4.5차(변경 없음, 최신 v3 존재): versioned 0·skipped 7 (매번 새 버전 만들지 않음)', r45['count'] == {'copied': 0, 'versioned': 0, 'skipped': 7, 'errors': 0}, r45['count'])

        # 5차: 원본(Google Drive)에서 파일이 지워져도 NAS 파일은 남는다(append-only)
        os.remove(os.path.join(src, '채팅방/dm_u1_u2/12/가족사진 (1).jpg'))
        before_cnt = sum(len(fs) for _, _, fs in os.walk(nas))
        r5 = mirror_sync(src, nas, manifest)
        after_cnt = sum(len(fs) for _, _, fs in os.walk(nas))
        dm_dir = os.path.join(nas, '2026-12', DM_DIR)
        check('시뮬 5차(원본 삭제): NAS 파일 수 그대로·삭제 안 함(추가 전용)', after_cnt == before_cnt and os.path.exists(os.path.join(dm_dir, L_ATT2)), (before_cnt, after_cnt))
        check('시뮬 5차: 매니페스트 대조에서 빠진 파일 1건(att2) 보고', len(r5['missing']) == 1 and r5['missing'][0]['fileId'] == 'att2', r5['missing'])

        # 매니페스트 없이(local 모드)도 모든 파일 백업·local- 해시 ID
        nas2 = os.path.join(tmp, 'NAS2', '업무지시_자료')
        r6 = mirror_sync(src, nas2, None)
        check('시뮬 매니페스트 없음: 남은 파일 6개 copied·local- 파일ID 사용·금지 문자 정리',
              r6['count']['copied'] == 6 and all('local-' in os.path.basename(r['target']) for r in r6['rows']), r6['count'])
        check('시뮬 규칙: 매니페스트 없이도 같은 폴더 충돌 파일 2개가 파일ID 로 구분(파일 수 6)', sum(len(fs) for _, _, fs in os.walk(nas2)) == 6)

        # CSV 로그 형식 미러 확인
        log_path = os.path.join(tmp, 'log.csv')
        with open(log_path, 'w', newline='', encoding='utf-8-sig') as cf:
            w = csv.DictWriter(cf, fieldnames=['timestamp', 'action', 'source', 'target', 'sizeBytes', 'sha256', 'note'])
            w.writeheader()
            for r in r1['rows']:
                w.writerow({'timestamp': '2026-12-29 02:00:00', 'action': r['action'], 'source': r['source'], 'target': r['target'], 'sizeBytes': r['size'], 'sha256': r['sha256'], 'note': r['note']})
        with open(log_path, encoding='utf-8-sig') as cf:
            log_rows = list(csv.DictReader(cf))
        check('CSV 로그 미러: 행 수 7·필드(timestamp,action,source,target,sizeBytes,sha256,note)', len(log_rows) == 7 and all(k in log_rows[0] for k in ['timestamp', 'action', 'target', 'sha256']), log_rows[:1])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    passed = sum(1 for c in CHECKS if c['ok'])
    failed = len(CHECKS) - passed
    report = {'passed': passed, 'failed': failed, 'total': len(CHECKS), 'checks': CHECKS,
              'note': 'PowerShell runtime unavailable in this environment; sync_to_nas.ps1 verified by static checks + Python mirror simulation of identical rules.'}
    (ROOT / 'tests' / 'backup_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'\n=== 백업 스크립트 검증: {passed}/{len(CHECKS)} 통과, 실패 {failed} ===')
    return 0 if failed == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
