(function () {
  const APP_VERSION = '0.1.0';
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
  }

  function renderMarkers() {
    markers.clearLayers();
    parks.forEach(p => {
      if (p.lat == null || p.lon == null) return;
      const popup = document.createElement('div');
      const title = document.createElement('strong');
      title.textContent = p.name;
      popup.appendChild(title);
      if (p.designation) {
        popup.appendChild(document.createElement('br'));
        popup.appendChild(document.createTextNode(`${p.designation} · ${(p.states || []).join(', ')}`));
      }
      if (p.url && p.url.startsWith('https://')) {
        popup.appendChild(document.createElement('br'));
        const link = document.createElement('a');
        link.href = p.url;
        link.target = '_blank';
        link.rel = 'noopener';
        link.textContent = 'Official website';
        popup.appendChild(link);
      }
      L.marker([p.lat, p.lon]).bindPopup(popup).addTo(markers);
    });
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
