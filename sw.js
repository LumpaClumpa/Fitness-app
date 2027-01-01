/* KAJZEN Training Club service worker: keeps the app working offline.
   Bump CACHE on every release so phones pick up the new version. */
const CACHE = 'traeningsapp-0.80.1';
// The icons never change with a release, so they are kept across versions and not downloaded again each time. Rename this if an icon changes.
const STATIC = 'traeningsapp-icons-1';
// './' is not listed: it is the same page as './index.html', and listing both downloaded the whole app twice on every new version
const FILES = ['./index.html', './manifest.webmanifest'];
const ICONS = ['./icons/icon-192.png', './icons/icon-512.png', './icons/icon-maskable-512.png', './icons/apple-touch-icon.png'];

self.addEventListener('install', (e) => {
  e.waitUntil(Promise.all([
    // past the browser's own 10-minute cache, so the new version is the one kept; the page fetched a moment before is only checked (a tiny "not changed" answer), not downloaded again
    caches.open(CACHE).then((c) => c.addAll(FILES.map((u) => new Request(u, { cache: 'no-cache' })))),
    caches.open(STATIC).then((c) => Promise.all(ICONS.map((u) => c.match(u))).then((have) => { const miss = ICONS.filter((u, i) => !have[i]); return miss.length ? c.addAll(miss) : 0; }))
  ]).then(() => self.skipWaiting()));
});
self.addEventListener('activate', (e) => {
  e.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE && k !== STATIC).map((k) => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener('fetch', (e) => {
  const req = e.request;
  if (req.method !== 'GET' || new URL(req.url).origin !== location.origin) return;
  if (req.mode === 'navigate') {
    // the saved app opens at once, also on a slow or hanging connection; the newest version is fetched in the background (past the browser's own
    // 10-minute cache) and opens the next time. When the site is down the server still answers, with an error page: that one is never kept.
    // With nothing saved yet (the very first visit) the page comes from the network, and the saved one is the fallback.
    const saved = () => caches.match('./index.html');
    // the first visit, or nothing saved: the page from the network, kept for next time
    const fresh = () => fetch(req, { cache: 'no-cache' }).then((res) => {
      if (res.ok) { const copy = res.clone(); return caches.open(CACHE).then((c) => c.put('./index.html', copy)).catch(() => {}).then(() => res); }
      return res;
    });
    // the check in the background asks the server whether the saved page is still the newest (its ETag and date), so an unchanged app is a tiny
    // "not changed" answer and only a new version is downloaded. It only writes into a cache that still exists, so a worker replaced by a newer one
    // does not bring its deleted cache back.
    const check = () => saved().then((old) => {
      if (!old) return 0;
      const h = {}; const tag = old.headers.get('etag'), date = old.headers.get('last-modified');
      if (tag) h['If-None-Match'] = tag; if (date) h['If-Modified-Since'] = date;
      return fetch(req.url, { cache: 'no-store', headers: h, credentials: 'same-origin' }).then((res) => {
        if (!res.ok) return 0; // 304: not changed; an error page: never kept
        return caches.has(CACHE).then((ok) => (ok ? caches.open(CACHE).then((c) => c.put('./index.html', res)) : 0));
      });
    });
    // the check waits 3 seconds, so it does not compete with the app starting; when a new version is already being installed, that one fetches the page and this check is skipped
    const later = () => new Promise((done) => setTimeout(done, 3000)).then(() => (self.registration.installing || self.registration.waiting ? 0 : check()));
    const hit = saved();
    e.waitUntil(hit.then((h) => (h ? later() : 0)).catch(() => {})); // kept alive until the new copy is saved
    e.respondWith(hit.then((h) => h || fresh().then((res) => (res.ok ? res : saved().then((s) => s || res))).catch(() => saved())));
    return;
  }
  e.respondWith(caches.match(req).then((hit) => hit || fetch(req).then((res) => {
    if (res.ok) { const copy = res.clone(); caches.open(CACHE).then((c) => c.put(req, copy)); }
    return res;
  })));
});
