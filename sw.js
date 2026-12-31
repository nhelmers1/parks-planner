// Keeps the app shell available offline. App files load network-first so
// updates show up right away; when offline, the last saved copy is used.
const CACHE = 'parks-planner-v113';
const PHOTOS = 'parks-planner-photos'; // kept across versions
const SHELL = [
  './',
  'index.html',
  'css/style.css',
  'js/app.js',
  'js/world.js',
  'js/storage.js',
  'js/match.js',
  'js/route.js',
  'js/sync.js',
  'js/sync-config.js',
  'vendor/firebase/firebase-app-compat.js',
  'vendor/firebase/firebase-auth-compat.js',
  'vendor/leaflet/leaflet.css',
  'vendor/leaflet/leaflet.js',
  'manifest.webmanifest',
  'icons/icon-192.png',
  'icons/icon-512.png',
  'data/parks.json',
  'data/boundaries.geojson',
  'data/extras.json',
  'data/photos.json',
  'data/country_borders.geojson',
  'data/state_borders.geojson',
  'data/roads.geojson',
  'data/lands.json',
  'data/us_minimap.json',
  'data/lands_boundaries.geojson',
  'data/lands_photos.json',
  'data/state_parks.json',
  'data/state_boundaries.geojson',
  'data/state_photos.json',
  'data/ca_minimap.json',
  'data/canada_parks.json',
  'data/canada_boundaries.geojson',
  'data/canada_photos.json',
  'data/canada_extras.json',
  'data/eu_minimap.json',
  'data/europe_parks.json',
  'data/europe_boundaries.geojson',
  'data/europe_photos.json',
  'data/europe_extras.json',
  'data/heritage_parks.json',
  'data/heritage_photos.json',
  'data/world_parks.json',
  'data/world_photos.json',
  'data/heritage_extras.json',
  'data/us_extras.json',
  'data/trail_names.json',
];

self.addEventListener('install', event => {
  // One missing file shouldn't stop the app from installing: cache each on its own.
  event.waitUntil(caches.open(CACHE).then(cache => Promise.all(SHELL.map(u => cache.add(u).catch(() => null)))));
  self.skipWaiting();
});

self.addEventListener('activate', event => {
  event.waitUntil(
    caches.keys().then(keys =>
      Promise.all(keys.filter(k => k !== CACHE && k !== PHOTOS).map(k => caches.delete(k)))
    )
  );
  self.clients.claim();
});

// Data files (parks, outlines, borders...) are big and change at most daily,
// so a saved copy is used right away and refreshed quietly in the background.
// That keeps the map fast and complete on slow or patchy wifi.
function refresh(request) {
  return fetch(request, { cache: 'no-cache' }).then(res => {
    if (res.ok) {
      const copy = res.clone();
      caches.open(CACHE).then(cache => cache.put(request, copy));
    }
    return res;
  });
}

self.addEventListener('fetch', event => {
  const url = new URL(event.request.url);
  // Park photos saved for a trip: use the saved copy if there is one.
  if (event.request.method === 'GET' && url.hostname.endsWith('nps.gov')) {
    event.respondWith(caches.open(PHOTOS).then(c => c.match(event.request.url))
      .then(saved => saved || fetch(event.request)));
    return;
  }
  if (event.request.method !== 'GET' || url.origin !== self.location.origin) return;
  if (url.pathname.includes('/data/')) {
    event.respondWith(
      caches.match(event.request, { ignoreSearch: true }).then(saved => {
        const fresh = refresh(event.request);
        if (saved) {
          event.waitUntil(fresh.catch(() => {}));
          return saved;
        }
        return fresh;
      })
    );
    return;
  }
  event.respondWith(
    refresh(event.request)
      .catch(() => caches.match(event.request, { ignoreSearch: true }))
  );
});
