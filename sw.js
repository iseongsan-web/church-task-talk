/* 인천성산교회 업무지시 — Service Worker (PWA 오프라인 셸 + 자동 업데이트 + 웹 푸시 표시)
 *
 * v1.5.0 부터 앱 핵심 파일(index.html·app.js·styles.css·manifest.json)은 **network-first** 입니다.
 * (예전 버전은 cache-first 여서 새 버전을 배포해도 폰에 캐시된 옛 app.js 가 계속 실행되는 문제가 있었습니다.)
 *  · 온라인이면 항상 최신 파일을 받고(HTTP 캐시는 no-cache 로 재확인), 받은 내용을 캐시에 덮어둡니다.
 *  · 오프라인일 때만 캐시로 대신합니다.
 *  · 새 워커는 즉시 활성화(skipWaiting + clients.claim)되고, 페이지는 controllerchange 에서 한 번 새로고침합니다.
 */
const SW_VERSION = '1.6.0';
const CACHE_NAME = 'church-task-talk-v7';
const CORE_ASSETS = [
  './', './index.html', './styles.css?v=1.6.0', './app.js?v=1.6.0', './manifest.json?v=1.6.0',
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
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k))))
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
  const options = {
    body: data.body || '',
    icon: './icons/icon-192.png',
    badge: './icons/badge-72.png',
    tag: data.tag || data.id || undefined,
    renotify: !!(data.tag || data.id),
    vibrate: [180, 80, 180],
    data: { url: data.url || './', taskId: data.taskId || '', view: data.view || '', roomId: data.roomId || '' }
  };
  event.waitUntil(self.registration.showNotification(title, options));
});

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
