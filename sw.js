/* KAJZEN Training Club service worker: keeps the app working offline.
   Bump CACHE on every release so phones pick up the new version. */
const CACHE = 'traeningsapp-0.54';
const FILES = ['./', './index.html', './manifest.webmanifest', './icons/icon-192.png', './icons/icon-512.png', './icons/icon-maskable-512.png', './icons/apple-touch-icon.png'];

self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(FILES)).then(() => self.skipWaiting()));
});
self.addEventListener('activate', (e) => {
  e.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener('fetch', (e) => {
  const req = e.request;
  if (req.method !== 'GET' || new URL(req.url).origin !== location.origin) return;
  if (req.mode === 'navigate') {
    // network first, past the browser's own cache (GitHub Pages lets it keep a page 10 minutes), so a new version arrives the next time you open the app; the cached app when offline
    // when the site is down the server still answers, with an error page: never keep that one, and show the saved app instead
    // on a connection that hangs, the saved app opens after 3 seconds, and the new version is still fetched and kept for next time
    const saved = () => caches.match('./index.html');
    const net = fetch(req, { cache: 'no-cache' }).then((res) => {
      if (!res.ok) return saved().then((hit) => hit || res);
      const copy = res.clone(); return caches.open(CACHE).then((c) => c.put('./index.html', copy)).catch(() => {}).then(() => res);
    });
    const late = new Promise((done) => setTimeout(done, 3000)).then(saved).then((hit) => hit || net);
    e.waitUntil(net.catch(() => {}));
    e.respondWith(Promise.race([net, late]).catch(saved));
    return;
  }
  e.respondWith(caches.match(req).then((hit) => hit || fetch(req).then((res) => {
    if (res.ok) { const copy = res.clone(); caches.open(CACHE).then((c) => c.put(req, copy)); }
    return res;
  })));
});
