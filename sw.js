// Keeps the app shell available offline. App files load network-first so
// updates show up right away; when offline, the last saved copy is used.
const CACHE = 'parks-planner-v115';
const DATA = 'parks-planner-data'; // park data, kept across versions: only changed files are downloaded again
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
  event.waitUntil(Promise.all([
    caches.open(CACHE).then(cache => Promise.all(SHELL.filter(u => !u.startsWith('data/')).map(u => cache.add(u).catch(() => null)))),
    updateData(SHELL.filter(u => u.startsWith('data/'))).catch(() => null),
  ]));
  self.skipWaiting();
});

self.addEventListener('activate', event => {
  event.waitUntil(
    caches.keys().then(keys =>
      Promise.all(keys.filter(k => k !== CACHE && k !== PHOTOS && k !== DATA).map(k => caches.delete(k)))
    )
  );
  self.clients.claim();
});

// Data files (parks, outlines, borders...) are big and change at most daily, so the saved copy
// is used right away. Once per visit, data/versions.json (a fingerprint of every file) says
// which ones changed, and only those are downloaded again, quietly in the background.
const fullUrl = u => new URL(u, self.registration.scope).href.split('?')[0];
const nameOf = url => url.split('/').pop();
const VERSIONS = 'data/versions.json';
const FULL_CHECK = 14 * 24 * 3600 * 1000; // re-ask for every file this often, in case the fingerprints are ever wrong

async function fingerprint(buffer) {
  const hash = await crypto.subtle.digest('SHA-256', buffer);
  return [...new Uint8Array(hash)].slice(0, 8).map(b => b.toString(16).padStart(2, '0')).join('');
}

// Saves a data file along with its fingerprint. Returns the fingerprint.
async function saveData(url, res) {
  const body = await res.arrayBuffer();
  const mark = await fingerprint(body);
  const cache = await caches.open(DATA);
  await cache.put(url, new Response(body, { headers: {
    'Content-Type': res.headers.get('Content-Type') || 'application/json', 'X-Fingerprint': mark } }));
  return mark;
}

async function getData(url, cacheMode) {
  const res = await fetch(url, { cache: cacheMode });
  return res.ok ? saveData(url, res) : null;
}

// Brings saved data up to date. files: also fetch these if they aren't saved yet.
async function updateData(files = []) {
  const res = await fetch(fullUrl(VERSIONS), { cache: 'no-cache' }).catch(() => null);
  const versions = res && res.ok ? await res.json().catch(() => null) : null;
  const cache = await caches.open(DATA);
  const urls = new Set([...files.map(fullUrl), ...(await cache.keys()).map(r => r.url)]);
  const last = await cache.match(fullUrl('data/last-full-check'));
  const full = !versions || (last && Date.now() - Number(await last.text()) > FULL_CHECK);
  if (versions && (full || !last)) await cache.put(fullUrl('data/last-full-check'), new Response(String(Date.now())));
  for (const url of urls) {
    if (url.endsWith('/last-full-check')) continue;
    const want = versions && versions[nameOf(url)];
    try {
      const saved = await cache.match(url);
      let have = saved && saved.headers.get('X-Fingerprint');
      if (!saved) {
        // Saved by an older version of the app: keep that copy instead of downloading it again.
        const old = await caches.match(url, { ignoreSearch: true });
        have = old ? await saveData(url, old) : await getData(url, 'default');
      }
      if (full || !want || have !== want) await getData(url, 'no-cache');
    } catch (err) { /* offline or a bad download: the saved copy stays, and the next visit tries again */ }
  }
}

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
    const file = url.href.split('?')[0];
    event.respondWith((async () => {
      const saved = await caches.open(DATA).then(c => c.match(file)) || await caches.match(file, { ignoreSearch: true });
      if (saved) return saved;
      const res = await fetch(event.request);
      if (res.ok) event.waitUntil(saveData(file, res.clone()).catch(() => {}));
      return res;
    })());
    // The app asks for parks.json once each time it opens: a good moment to look for changes.
    if (file.endsWith('/data/parks.json')) event.waitUntil(updateData().catch(() => {}));
    return;
  }
  event.respondWith(
    refresh(event.request)
      .catch(() => caches.match(event.request, { ignoreSearch: true }))
  );
});
