/* KrishiMitra service worker: makes the app installable and usable with weak or no network.
   Strategy: network first (always fresh when online), saved copy when offline.
   Bump CACHE when you want every phone to drop old saved files. */
const CACHE = 'krishimitra-v1';
const APP_SHELL = [
  '/', '/index.html', '/manifest.json',
  '/css/tailwind.css', '/css/styles.css',
  '/js/i18n.js', '/js/chart.js', '/js/features.js', '/js/app.js',
  '/icons/icon-192.png', '/icons/icon-512.png',
];
// GET API responses worth keeping for offline viewing
const CACHEABLE_API = ['/api/options', '/api/health', '/api/dashboard', '/api/weather/risk', '/api/diseases', '/api/locations'];

self.addEventListener('install', event => {
  event.waitUntil(caches.open(CACHE).then(c => c.addAll(APP_SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', event => {
  event.waitUntil(
    caches.keys().then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', event => {
  const req = event.request;
  if (req.method !== 'GET') return;                 // uploads and plans always go to the server
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;  // fonts, WhatsApp, weather API: browser handles them

  const isApi = url.pathname.startsWith('/api/');
  if (isApi && !CACHEABLE_API.some(p => url.pathname.startsWith(p))) return;

  event.respondWith((async () => {
    const cache = await caches.open(CACHE);
    try {
      const fresh = await fetch(req);
      if (fresh.ok) cache.put(req, fresh.clone());
      return fresh;
    } catch (err) {
      const saved = await cache.match(req, { ignoreSearch: !isApi });
      if (saved) return saved;
      if (req.mode === 'navigate') {
        const home = await cache.match('/');
        if (home) return home;
      }
      if (isApi) {
        return new Response(JSON.stringify({ detail: 'You are offline and this data was not saved yet.' }),
          { status: 503, headers: { 'Content-Type': 'application/json' } });
      }
      throw err;
    }
  })());
});
