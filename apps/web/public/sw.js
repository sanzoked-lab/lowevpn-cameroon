// Minimal app-shell cache. This does not create a VPN tunnel and never caches API responses.
const CACHE = 'lowevpn-shell-v2';
const SHELL = [
  '/', '/index.html', '/manifest.webmanifest',
  '/brand/lowe-mark.svg', '/brand/lowe-mascot.svg',
  '/brand/icon-192.png', '/brand/icon-512.png', '/brand/icon-maskable-512.png',
  '/brand/apple-touch-icon.png',
];

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((key) => key !== CACHE).map((key) => caches.delete(key))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener('fetch', (event) => {
  const request = event.request;
  if (request.method !== 'GET' || new URL(request.url).origin !== self.location.origin) return;
  if (request.url.includes('/api/')) return; // live data must always come from the server
  event.respondWith(
    fetch(request).then((response) => {
      const copy = response.clone();
      caches.open(CACHE).then((cache) => cache.put(request, copy));
      return response;
    }).catch(() => caches.match(request).then((cached) => cached || caches.match('/index.html'))),
  );
});
