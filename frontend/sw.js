// Service worker: offline shell for the PWA (API responses are never cached here – always fresh data).
const CACHE = 'hydroplon-v13';
const SHELL = ['./', 'index.html', 'css/app.css', 'js/app.js', 'js/api.js', 'js/map.js', 'js/report.js', 'js/advice.js', 'js/watering.js', 'js/terrain3d.js', 'js/ui-extras.js', 'js/icons.js', 'js/simple.js',
  'vendor/leaflet/leaflet.js', 'vendor/leaflet/leaflet.css', 'vendor/chartjs/chart.umd.min.js', 'vendor/qrcode/qrcode.js', 'icons/icon.svg',
  'manifest.webmanifest'];
self.addEventListener('install', (e) => { e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL))); self.skipWaiting(); });
self.addEventListener('activate', (e) => { e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k))))); self.clients.claim(); });
self.addEventListener('fetch', (e) => {
  const url = new URL(e.request.url);
  if (url.origin !== location.origin || url.pathname.startsWith('/api/')) return;
  if (e.request.method !== 'GET') return;
  // always revalidate with the server (fresh code after deployments); cache only as offline fallback
  e.respondWith(fetch(e.request.url, { cache: 'no-cache', credentials: 'same-origin' }).then(r => { const copy = r.clone(); caches.open(CACHE).then(c => c.put(e.request, copy)); return r; })
    .catch(() => caches.match(e.request)));
});
