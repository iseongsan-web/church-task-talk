/* QuickJS 검증용 가짜 Google Apps Script 환경 (시트·드라이브·속성·UrlFetch) */
var __env = {
  props: {},
  dbSeq: 0,
  driveSeq: 0,
  items: {},        // id -> {kind:'folder'|'file', name, parentId, trashed, bytes, mime}
  dbs: {},          // id -> ss
  triggers: [],
  logs: [],
  emails: ['iseongsan@i-seongsan.or.kr'],
  nowOffsetMs: 0,
  oauthSeq: 1,
  sheetOps: {},
  sheetOpsBySheet: {},   // 시트별 작업 횟수(v1.7.4: task.assign 슬림화 검증용)
  cache: {},
  cachePuts: 0,
  cacheLimit: 102400,      // Apps Script CacheService 항목당 최대 100KB(문자 수 기준)
  lockEvents: [],          // 'wait' / 'release' 순서
  lockHeld: false,
  fetchDuringLock: [],     // UrlFetchApp.fetch 호출 시점의 락 점유 여부
  calendars: {},           // calendarId -> [{id,title,startMs,endMs,allDay,location,description}]
  calendarThrow: false,    // true 면 CalendarApp 호출이 권한 예외를 던진다(권한 미승인 모의)
  calendarCalls: 0         // CalendarApp.getEvents 호출 횟수(5분 캐시 확인용)
};

function __resetEnv() {
  __env.props = {};
  __env.dbSeq = 0;
  __env.driveSeq = 0;
  __env.items = {};
  __env.dbs = {};
  __env.triggers = [];
  __env.logs = [];
  __env.sheetOps = {};
  __env.sheetOpsBySheet = {};
  __env.cache = {};
  __env.cachePuts = 0;
  __env.lockEvents = [];
  __env.lockHeld = false;
  __env.fetchDuringLock = [];
  __env.calendars = {};
  __env.calendarThrow = false;
  __env.calendarCalls = 0;
}

/* ---- Calendar (교회 통합 캘린더 모의) ---- */
function __calendarAdd(calendarId, ev) {
  __env.calendars[calendarId] = __env.calendars[calendarId] || [];
  var e = {
    id: ev.id || ('ev' + (__env.calendars[calendarId].length + 1)),
    title: ev.title || '', startMs: ev.startMs, endMs: ev.endMs === undefined ? ev.startMs : ev.endMs,
    allDay: !!ev.allDay, location: ev.location || '', description: ev.description || ''
  };
  __env.calendars[calendarId].push(e);
  return e;
}
var CalendarApp = {
  getCalendarById: function (id) {
    if (__env.calendarThrow) throw new Error('You do not have permission to call CalendarApp.getCalendarById');
    if (!__env.calendars[id]) return null;
    var list = __env.calendars[id];
    return {
      getId: function () { return id; },
      getEvents: function (startDate, endDate) {
        __env.calendarCalls++;
        var s = startDate.getTime(), e = endDate.getTime();
        return list.filter(function (ev) { return ev.startMs < e && ev.endMs > s; }).map(function (ev) {
          return {
            getId: function () { return ev.id; },
            getTitle: function () { return ev.title; },
            getStartTime: function () { return new Date(ev.startMs); },
            getEndTime: function () { return new Date(ev.endMs); },
            isAllDayEvent: function () { return ev.allDay; },
            getLocation: function () { return ev.location; },
            getDescription: function () { return ev.description; }
          };
        });
      }
    };
  }
};

function __fakeDateNow() { return Date.now() + __env.nowOffsetMs; }

/* ---- 제어 가능한 시계 (업무 시간 경계·비업무 시간 테스트용) ----
 * __setNowIso('2026-12-29T09:30:00+09:00') / __setNowMs(ms) 로 '지금'을 고정하고,
 * __setNowMs(null) 로 실제 시계로 되돌립니다. */
(function (g) {
  var RealDate = g.Date;
  var clock = { fakeMs: null, real: RealDate, stepMs: 0 };
  function FakeDate(y, mo, d, h, mi, s, ms) {
    if (!(this instanceof FakeDate)) return new RealDate(clock.fakeMs === null ? RealDate.now() : clock.fakeMs).toString();
    if (arguments.length === 0) return new RealDate(clock.fakeMs === null ? RealDate.now() : clock.fakeMs);
    if (arguments.length === 1) return new RealDate(y);
    if (arguments.length === 2) return new RealDate(y, mo);
    if (arguments.length === 3) return new RealDate(y, mo, d);
    if (arguments.length === 4) return new RealDate(y, mo, d, h);
    if (arguments.length === 5) return new RealDate(y, mo, d, h, mi);
    if (arguments.length === 6) return new RealDate(y, mo, d, h, mi, s);
    return new RealDate(y, mo, d, h, mi, s, ms);
  }
  FakeDate.now = function () {
    if (clock.fakeMs === null) return RealDate.now();
    var v = clock.fakeMs;
    if (clock.stepMs) clock.fakeMs = v + clock.stepMs;   // v1.7.9: 계측 시험용 — Date.now() 를 부를 때마다 고정 시계가 stepMs 만큼 흘러간다(기본 0 = 시계 고정 그대로)
    return v;
  };
  FakeDate.UTC = RealDate.UTC;
  FakeDate.parse = RealDate.parse;
  FakeDate.prototype = RealDate.prototype;
  g.Date = FakeDate;
  g.__clock = clock;
  g.__setNowMs = function (ms) { clock.fakeMs = (ms === null || ms === undefined) ? null : Number(ms); };
  g.__setNowIso = function (iso) { clock.fakeMs = iso ? RealDate.parse(iso) : null; };
  g.__setClockStep = function (ms) { clock.stepMs = Number(ms) || 0; };
  g.__realNowMs = function () { return RealDate.now(); };
})(globalThis);

var Logger = { log: function (v) { __env.logs.push(String(v)); } };
var console = { log: function (v) { __env.logs.push(String(v)); } };
var Session = { getEffectiveUser: function () { return { getEmail: function () { return __env.emails[0]; } }; } };

var Utilities = {
  getUuid: function () { return __pyUuid(); },
  newBlob: function (bytes, mime, name) { return { __blob: true, bytes: Array.prototype.slice.call(bytes), mime: mime, name: name }; }
};

var PropertiesService = {
  getScriptProperties: function () {
    return {
      getProperty: function (k) { return Object.prototype.hasOwnProperty.call(__env.props, k) ? __env.props[k] : null; },
      setProperty: function (k, v) { __env.props[k] = String(v); },
      deleteProperty: function (k) { delete __env.props[k]; }
    };
  }
};

var CacheService = {
  getScriptCache: function () {
    if (!__env.cache) __env.cache = {};
    return {
      get: function (k) { return Object.prototype.hasOwnProperty.call(__env.cache, k) ? __env.cache[k] : null; },
      put: function (k, v, ttlSec) {
        var s = String(v);
        if (s.length > __env.cacheLimit) throw new Error('CacheService put: value too large (' + s.length + ' > ' + __env.cacheLimit + ')');
        __env.cachePuts++;
        __env.cache[k] = s;
      },
      remove: function (k) { delete __env.cache[k]; },
      getAll: function (keys) { var o = {}; (keys || []).forEach(function (k) { if (Object.prototype.hasOwnProperty.call(__env.cache, k)) o[k] = __env.cache[k]; }); return o; }
    };
  }
};

function __sheet(name) {
  function bump(op) {
    __env.sheetOps[op] = (__env.sheetOps[op] || 0) + 1;
    if (!__env.sheetOpsBySheet) __env.sheetOpsBySheet = {};
    var m = __env.sheetOpsBySheet[name] = __env.sheetOpsBySheet[name] || {};
    m[op] = (m[op] || 0) + 1;
  }
  return {
    __kind: 'sheet', name: name, rows: [],
    getName: function () { return this.name; },
    setName: function (n) { this.name = n; },
    getLastRow: function () { bump('getLastRow'); return this.rows.length; },
    getLastColumn: function () { bump('getLastColumn'); var max = 0; for (var i = 0; i < this.rows.length; i++) if (this.rows[i].length > max) max = this.rows[i].length; return max; },
    setFrozenRows: function () {},
    appendRow: function (arr) { bump('appendRow'); this.rows.push(arr.slice()); },
    deleteRow: function (idx1) { bump('deleteRow'); this.rows.splice(idx1 - 1, 1); },
    getRange: function (r, c, nr, nc) {
      var sh = this;
      nr = nr || 1; nc = nc || 1;
      return {
        getValues: function () {
          bump('getValues');
          var out = [];
          for (var i = 0; i < nr; i++) {
            var row = sh.rows[r - 1 + i] || [];
            var line = [];
            for (var j = 0; j < nc; j++) line.push(row[c - 1 + j] === undefined ? '' : row[c - 1 + j]);
            out.push(line);
          }
          return out;
        },
        setValues: function (vals) {
          bump('setValues');
          for (var i = 0; i < nr; i++) {
            while (sh.rows.length < r + i) sh.rows.push([]);
            var line = sh.rows[r - 1 + i].slice();
            while (line.length < c - 1 + nc) line.push('');
            for (var j = 0; j < nc; j++) line[c - 1 + j] = vals[i][j];
            sh.rows[r - 1 + i] = line;
          }
          return this;
        },
        setValue: function (v) {
          bump('setValue');
          for (var i = 0; i < nr; i++) {
            while (sh.rows.length < r + i) sh.rows.push([]);
            var line = sh.rows[r - 1 + i].slice();
            while (line.length < c - 1 + nc) line.push('');
            line[c - 1] = v;
            sh.rows[r - 1 + i] = line;
          }
          return this;
        },
        setFontWeight: function () { return this; }
      };
    }
  };
}

function __spreadsheet(id, name, withDefaultSheet) {
  var ss = {
    __kind: 'ss', id: id, name: name, sheets: [],
    getId: function () { return this.id; },
    getName: function () { return this.name; },
    getUrl: function () { return 'https://docs.google.com/spreadsheets/d/' + this.id + '/edit'; },
    getSheets: function () { return this.sheets; },
    getSheetByName: function (n) { for (var i = 0; i < this.sheets.length; i++) if (this.sheets[i].name === n) return this.sheets[i]; return null; },
    insertSheet: function (n) { var sh = __sheet(n); this.sheets.push(sh); return sh; }
  };
  if (withDefaultSheet) ss.sheets.push(__sheet('Sheet1'));
  return ss;
}

var SpreadsheetApp = {
  create: function (name) {
    __env.dbSeq++;
    var id = 'db_' + __env.dbSeq;
    var ss = __spreadsheet(id, name, true);
    __env.dbs[id] = ss;
    return ss;
  },
  openById: function (id) {
    if (!__env.dbs[id]) throw new Error('스프레드시트를 찾을 수 없습니다: ' + id);
    return __env.dbs[id];
  }
};

/* ---- Drive ---- */
function __driveItem(kind, name, parentId, extra) {
  __env.driveSeq++;
  var id = (kind === 'folder' ? 'fld_' : 'fil_') + __env.driveSeq;
  var item = { kind: kind, id: id, name: name, parentId: parentId || '', trashed: false, bytes: null, mime: '' };
  if (extra) for (var k in extra) item[k] = extra[k];
  __env.items[id] = item;
  return item;
}
function __iter(list) {
  var i = 0;
  return { hasNext: function () { return i < list.length; }, next: function () { return list[i++]; } };
}
function __childrenFolders(parentId, name) {
  var out = [];
  for (var id in __env.items) {
    var it = __env.items[id];
    if (it.kind === 'folder' && it.parentId === parentId && !it.trashed && (name === undefined || it.name === name)) out.push(it);
  }
  return out;
}
function __childrenFiles(parentId, name) {
  var out = [];
  for (var id in __env.items) {
    var it = __env.items[id];
    if (it.kind === 'file' && it.parentId === parentId && !it.trashed && (name === undefined || it.name === name)) out.push(it);
  }
  return out;
}
function __folderApi(item) {
  return {
    getId: function () { return item.id; },
    getName: function () { return item.name; },
    getFoldersByName: function (n) { return __iter(__childrenFolders(item.id, n).map(__folderApi)); },
    createFolder: function (n) { var f = __driveItem('folder', n, item.id); return __folderApi(f); },
    getFilesByName: function (n) { return __iter(__childrenFiles(item.id, n).map(__fileApi)); },
    createFile: function (blob) {
      var b = blob && blob.__blob ? blob : { bytes: [], mime: '', name: String(blob) };
      var f = __driveItem('file', b.name, item.id, { bytes: b.bytes.slice(), mime: b.mime });
      return __fileApi(f);
    }
  };
}
function __fileApi(item) {
  return {
    getId: function () { return item.id; },
    getName: function () { return item.name; },
    getMimeType: function () { return item.mime; },
    setTrashed: function (v) { item.trashed = !!v; },
    getBlob: function () { return { getBytes: function () { return item.bytes.slice(); }, getContentType: function () { return item.mime; }, getName: function () { return item.name; } }; }
  };
}
var DriveApp = {
  searchFolders: function (q) {
    var m = /title\s*=\s*"([^"]+)"/.exec(q);
    var want = m ? m[1] : null;
    var out = [];
    for (var id in __env.items) {
      var it = __env.items[id];
      if (it.kind === 'folder' && !it.trashed && (want === null || it.name === want)) out.push(it);
    }
    return __iter(out.map(__folderApi));
  },
  getFolderById: function (id) {
    var it = __env.items[id];
    if (!it || it.kind !== 'folder' || it.trashed) throw new Error('폴더가 없습니다: ' + id);
    return __folderApi(it);
  },
  getFileById: function (id) {
    var it = __env.items[id];
    if (!it || it.kind !== 'file' || it.trashed) throw new Error('파일이 없습니다: ' + id);
    return __fileApi(it);
  }
};

/* ---- Lock / Content / ScriptApp / UrlFetch ---- */
var LockService = {
  getScriptLock: function () {
    return {
      waitLock: function () { __env.lockHeld = true; __env.lockEvents.push('wait'); },
      releaseLock: function () { __env.lockHeld = false; __env.lockEvents.push('release'); }
    };
  }
};
var ContentService = {
  MimeType: { JSON: 'application/json' },
  createTextOutput: function (text) {
    return { __text: text, mime: '', setMimeType: function (m) { this.mime = m; return this; }, getContent: function () { return this.__text; } };
  }
};
var ScriptApp = {
  getOAuthToken: function () { return 'mock-oauth-token-' + __env.oauthSeq; },
  getProjectTriggers: function () { return __env.triggers.slice(); },
  deleteTrigger: function (t) { var i = __env.triggers.indexOf(t); if (i >= 0) __env.triggers.splice(i, 1); },
  newTrigger: function (handler) {
    var spec = { handler: handler, every: 0 };
    return {
      timeBased: function () { return this; },
      everyMinutes: function (n) { spec.every = n; return this; },
      create: function () { __env.triggers.push(spec); return spec; }
    };
  }
};
/* 바이너리 응답(사진 썸네일 등) getBlob().getBytes() 용 base64 디코더 */
function __b64ToBytes(b64) {
  var B = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/';
  var s = String(b64 || '').replace(/[^A-Za-z0-9+/]/g, '');
  var out = [];
  for (var i = 0; i < s.length; i += 4) {
    var c0 = B.indexOf(s[i]), c1 = B.indexOf(s[i + 1]);
    var c2 = i + 2 < s.length ? B.indexOf(s[i + 2]) : -1;
    var c3 = i + 3 < s.length ? B.indexOf(s[i + 3]) : -1;
    if (c0 < 0 || c1 < 0) continue;
    out.push((c0 << 2) | (c1 >> 4));
    if (c2 >= 0) out.push(((c1 & 15) << 4) | (c2 >> 2));
    if (c2 >= 0 && c3 >= 0) out.push(((c2 & 3) << 6) | c3);
  }
  return out;
}
var UrlFetchApp = {
  fetch: function (url, params) {
    params = params || {};
    __env.fetchDuringLock.push({ url: String(url), held: !!__env.lockHeld });
    var payload = params.payload;
    if (payload && typeof payload !== 'string') payload = Array.prototype.slice.call(payload);
    var res = JSON.parse(__pyFetch(String(url), JSON.stringify({
      method: params.method || 'get', headers: params.headers || {},
      payload: payload === undefined ? null : payload, contentType: params.contentType || ''
    })));
    return {
      getResponseCode: function () { return res.code; },
      getContentText: function () { return res.text === undefined ? '' : res.text; },
      getContent: function () { return res.text || ''; },
      getAllHeaders: function () { return res.headers || {}; },
      getHeaders: function () { return res.headers || {}; },
      getBlob: function () {
        var bytes = __b64ToBytes(res.b64 || '');
        return {
          getBytes: function () { return bytes.slice(); },
          getContentType: function () { return res.contentType || ''; },
          getName: function () { return ''; }
        };
      }
    };
  }
};
