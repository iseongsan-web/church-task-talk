/* 인천성산교회 업무지시 — Service Worker (PWA 오프라인 셸 + 자동 업데이트 + 웹 푸시 표시)
 *
 * v1.5.0 부터 앱 핵심 파일(index.html·app.js·styles.css·manifest.json)은 **network-first** 입니다.
 * (예전 버전은 cache-first 여서 새 버전을 배포해도 폰에 캐시된 옛 app.js 가 계속 실행되는 문제가 있었습니다.)
 *  · 온라인이면 항상 최신 파일을 받고(HTTP 캐시는 no-cache 로 재확인), 받은 내용을 캐시에 덮어둡니다.
 *  · 오프라인일 때만 캐시로 대신합니다.
 *  · 새 워커는 즉시 활성화(skipWaiting + clients.claim)되고, 페이지는 controllerchange 에서 한 번 새로고침합니다.
 */
const SW_VERSION = '1.7.8';
const CACHE_NAME = 'church-task-talk-v16';
/* v1.7.2: 로그인 토큰 미러를 담아 두는 비공개 캐시 — activate 의 옛 캐시 정리에서 지우지 않는다 */
const AUTH_CACHE_NAME = 'wt-auth-v1';
/* v1.7.4: 사진 썸네일 영구 캐시(앱이 직접 Cache Storage 에 넣는다) — activate 의 옛 캐시 정리에서 지우지 않는다 */
const THUMB_CACHE_NAME = 'wt-thumb-v1';
/* v1.7.2: 알림 소리·진동 설정(IndexedDB wt_app_v1 / prefs · app.js 와 같은 이름) */
const PREFS_DB_NAME = 'wt_app_v1';
const PREFS_STORE = 'prefs';
const DEFAULT_VIBRATE = [180, 80, 180];
const CORE_ASSETS = [
  './', './index.html', './styles.css?v=1.7.8', './app.js?v=1.7.8', './manifest.json?v=1.7.8',
  './icons/icon-192.png', './icons/icon-512.png', './icons/icon-maskable-512.png', './icons/apple-touch-icon.png'
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME)
      .then((cache) => Promise.all(CORE_ASSETS.map((u) => (
        cache.add(new Request(u, { cache: 'reload' })).catch(() => null)   // 실패한 파일 하나 때문에 설치가 막히지 않게
      ))))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE_NAME && k !== AUTH_CACHE_NAME && k !== THUMB_CACHE_NAME).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

/* 앱 핵심 파일인지 판별 (HTML·JS·CSS·manifest) */
function isCoreAsset(url) {
  const p = url.pathname;
  return p.endsWith('/') || p.endsWith('/index.html') || p.endsWith('/app.js') || p.endsWith('/styles.css') ||
    p.endsWith('/sw.js') || p.endsWith('/manifest.json');
}

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return; // Apps Script API 등 외부 요청은 네트워크 그대로

  // 1) 핵심 파일(페이지 이동 포함): network-first — 항상 최신을 받고, 오프라인일 때만 캐시로 대체
  if (req.mode === 'navigate' || isCoreAsset(url)) {
    event.respondWith(
      fetch(req, { cache: 'no-cache' }).then((res) => {
        if (res && res.ok) {
          const copy = res.clone();
          caches.open(CACHE_NAME).then((c) => c.put(req, copy));
        }
        return res;
      }).catch(() => caches.match(req, { ignoreSearch: true }).then((hit) => hit || caches.match('./index.html')))
    );
    return;
  }

  // 2) 그 밖의 정적 파일(아이콘 등): 캐시 우선 + 백그라운드 갱신
  event.respondWith(
    caches.match(req).then((cached) => {
      const network = fetch(req).then((res) => {
        if (res && res.ok) {
          const copy = res.clone();
          caches.open(CACHE_NAME).then((c) => c.put(req, copy));
        }
        return res;
      }).catch(() => cached);
      return cached || network;
    })
  );
});

self.addEventListener('message', (event) => {
  if (event.data && event.data.type === 'skipWaiting') self.skipWaiting();
});

/* ---------- Web Push 수신 ---------- */
self.addEventListener('push', (event) => {
  let data = {};
  try {
    data = event.data ? event.data.json() : {};
  } catch (err) {
    data = { title: '인천성산교회 업무지시', body: event.data ? event.data.text() : '' };
  }
  const title = data.title || '인천성산교회 업무지시';
  event.waitUntil(readNotifyPrefs().then((prefs) => {
    const soundEnabled = !prefs || prefs.soundEnabled !== false;
    const vibrateEnabled = !prefs || prefs.vibrateEnabled !== false;
    const pattern = (prefs && Array.isArray(prefs.vibratePattern) && prefs.vibratePattern.length) ? prefs.vibratePattern : DEFAULT_VIBRATE;
    const options = {
      body: data.body || '',
      icon: './icons/icon-192.png',
      badge: './icons/badge-72.png',
      tag: data.tag || data.id || undefined,
      renotify: !!(data.tag || data.id),
      silent: !soundEnabled,                 // v1.7.2: 사용자 '알림 소리' 설정
      vibrate: vibrateEnabled ? pattern : [], // v1.7.2: 사용자 '진동' 설정
      data: { url: data.url || './', taskId: data.taskId || '', view: data.view || '', roomId: data.roomId || '' }
    };
    return self.registration.showNotification(title, options);
  }));
});

/* v1.7.2: 사용자가 앱 설정에서 고른 '알림 소리·진동' 값을 IndexedDB 에서 읽는다. 없으면 기본값(둘 다 켜짐). */
function readNotifyPrefs() {
  return new Promise((resolve) => {
    try {
      if (typeof indexedDB === 'undefined') { resolve(null); return; }
      const req = indexedDB.open(PREFS_DB_NAME, 1);
      req.onupgradeneeded = () => {
        try {
          const db = req.result;
          if (!db.objectStoreNames.contains('auth')) db.createObjectStore('auth', { keyPath: 'k' });
          if (!db.objectStoreNames.contains(PREFS_STORE)) db.createObjectStore(PREFS_STORE, { keyPath: 'k' });
        } catch (e) { /* ignore */ }
      };
      req.onerror = () => resolve(null);
      req.onsuccess = () => {
        try {
          const db = req.result;
          const tx = db.transaction(PREFS_STORE, 'readonly');
          const get = tx.objectStore(PREFS_STORE).get('notify');
          get.onerror = () => resolve(null);
          get.onsuccess = () => resolve((get.result && get.result.value) ? get.result.value : null);
        } catch (e) { resolve(null); }
      };
    } catch (e) { resolve(null); }
  });
}

self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  const data = event.notification.data || {};
  const targetUrl = data.url || './';
  event.waitUntil(
    self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then((list) => {
      for (const client of list) {
        if (client.url.indexOf(self.registration.scope) === 0) {
          if (data.view === 'group') client.postMessage({ type: 'openGroup', roomId: data.roomId || '' });
          else client.postMessage({ type: 'openTask', taskId: data.taskId || '' });
          return client.focus();
        }
      }
      return self.clients.openWindow(targetUrl);
    })
  );
});
