(function () {
  const APP_VERSION = '0.2.0';
  const US_CENTER = [39.5, -98.35];

  // ----- Tabs -----
  const tabs = document.querySelectorAll('.tab');
  tabs.forEach(tab => {
    tab.addEventListener('click', () => showView(tab.dataset.view));
  });

  function showView(name) {
    tabs.forEach(t => t.classList.toggle('active', t.dataset.view === name));
    document.querySelectorAll('.view').forEach(v => {
      v.classList.toggle('active', v.id === `view-${name}`);
    });
    if (name === 'map') map.invalidateSize();
    if (name === 'settings') renderBackupSummary();
  }

  // ----- Map -----
  const map = L.map('map', { zoomControl: true }).setView(US_CENTER, 4);
  L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
    maxZoom: 18,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
  }).addTo(map);
  const markers = L.layerGroup().addTo(map);

  // ----- Parks -----
  let parks = [];

  async function loadParks() {
    const status = document.getElementById('list-status');
    try {
      const res = await fetch('data/parks.json', { cache: 'no-cache' });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const payload = await res.json();
      parks = payload.parks || [];
      status.textContent = parks.length
        ? `${parks.length} parks`
        : 'No park data yet. Park data arrives in Phase 1.';
    } catch (err) {
      console.error('Could not load parks', err);
      status.textContent = 'Could not load park data.';
    }
    renderMarkers();
    renderList();
    loadOutlines();
  }

  const outlines = L.layerGroup().addTo(map);
  const keyPoints = L.layerGroup();
  const KEY_POINT_ZOOM = 8;
  const KIND_COLORS = {
    'Visitor center': '#2f5d3a', 'Entrance': '#8a4b0f', 'Trailhead': '#1f5f99',
    'Viewpoint': '#7a3d8f', 'Highlight': '#b8860b', 'Campground': '#4f6f2f',
    'Historic site': '#7b5a3c', 'Point of interest': '#555',
  };

  function topTags(p, n) {
    return Object.entries(p.tags || {})
      .filter(([, v]) => v >= 6)
      .sort((a, b) => b[1] - a[1])
      .slice(0, n);
  }

  function parkPopup(p) {
    const box = document.createElement('div');
    box.className = 'park-popup';
    const title = document.createElement('strong');
    title.textContent = p.name;
    box.appendChild(title);
    const meta = document.createElement('div');
    meta.className = 'muted small';
    meta.textContent = [p.designation, (p.states || []).join(', '), (p.regions || []).join(', ')]
      .filter(Boolean).join(' · ');
    box.appendChild(meta);
    if (p.summary) {
      const sum = document.createElement('p');
      sum.textContent = p.summary;
      box.appendChild(sum);
    }
    const tags = topTags(p, 6);
    if (tags.length) {
      const wrap = document.createElement('div');
      wrap.className = 'chips';
      tags.forEach(([name, v]) => {
        const chip = document.createElement('span');
        chip.className = 'chip';
        chip.textContent = `${name} ${v}`;
        wrap.appendChild(chip);
      });
      box.appendChild(wrap);
    }
    if (p.url && p.url.startsWith('https://')) {
      const link = document.createElement('a');
      link.href = p.url;
      link.target = '_blank';
      link.rel = 'noopener';
      link.textContent = 'Official website';
      box.appendChild(link);
    }
    return box;
  }

  function renderMarkers() {
    markers.clearLayers();
    keyPoints.clearLayers();
    parks.forEach(p => {
      if (p.lat == null || p.lon == null) return;
      const big = p.type === 'National Park';
      L.circleMarker([p.lat, p.lon], {
        radius: big ? 7 : 5, color: '#fff', weight: 1.5,
        fillColor: big ? '#1d5e2c' : '#c0632b', fillOpacity: 0.95,
      })
        .bindTooltip(p.name)
        .bindPopup(() => parkPopup(p), { maxWidth: 320 })
        .addTo(markers);
      (p.locations || []).forEach(loc => {
        const color = KIND_COLORS[loc.kind] || '#555';
        L.circleMarker([loc.lat, loc.lon], {
          radius: 6, color: '#fff', weight: 1.5, fillColor: color, fillOpacity: 0.95,
        })
          .bindTooltip(`${loc.name} (${loc.kind}) · ${p.name}`)
          .addTo(keyPoints);
      });
    });
    updateKeyPoints();
  }

  function updateKeyPoints() {
    if (map.getZoom() >= KEY_POINT_ZOOM) keyPoints.addTo(map);
    else keyPoints.remove();
  }
  map.on('zoomend', updateKeyPoints);

  async function loadOutlines() {
    try {
      const res = await fetch('data/boundaries.geojson');
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const geo = await res.json();
      const byId = new Map(parks.map(p => [p.id, p]));
      L.geoJSON(geo, {
        style: { color: '#2f5d3a', weight: 1, fillColor: '#4c8a5a', fillOpacity: 0.18 },
        onEachFeature: (f, layer) => {
          const p = byId.get(f.properties.id);
          if (p) layer.bindPopup(() => parkPopup(p), { maxWidth: 320 });
        },
      }).addTo(outlines);
    } catch (err) {
      console.error('Could not load park outlines', err);
    }
  }

  function renderList() {
    const list = document.getElementById('park-list');
    list.replaceChildren();
    parks
      .slice()
      .sort((a, b) => a.name.localeCompare(b.name))
      .forEach(p => {
        const li = document.createElement('li');
        const name = document.createElement('span');
        name.className = 'park-name';
        name.textContent = p.name;
        const meta = document.createElement('span');
        meta.className = 'muted small';
        meta.textContent = [p.designation, (p.states || []).join(', ')].filter(Boolean).join(' · ');
        li.append(name, meta);
        list.appendChild(li);
      });
  }

  // ----- Backup -----
  function renderBackupSummary() {
    const s = UserData.summary();
    document.getElementById('backup-summary').textContent =
      `Saved on this device: ${s.visited} visited, ${s.want} want to visit, ${s.notes} with notes.`;
  }

  const message = document.getElementById('backup-message');
  document.getElementById('export-btn').addEventListener('click', () => {
    UserData.exportFile();
    message.textContent = 'Backup downloaded. Keep it somewhere safe.';
  });
  document.getElementById('import-input').addEventListener('change', async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    try {
      await UserData.importFile(file);
      message.textContent = 'Backup restored.';
      renderBackupSummary();
    } catch (err) {
      message.textContent = err.message || 'Could not restore that file.';
    }
    e.target.value = '';
  });

  document.getElementById('app-version').textContent = APP_VERSION;

  // ----- Install as an app (offline shell) -----
  if ('serviceWorker' in navigator) {
    window.addEventListener('load', () => {
      navigator.serviceWorker.register('sw.js').catch(err => console.warn('Service worker failed', err));
    });
  }

  loadParks();
})();
