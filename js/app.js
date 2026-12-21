(function () {
  const APP_VERSION = '0.6.2';
  const US_CENTER = [39.5, -98.35];
  const KEY_POINT_ZOOM = 8;
  const KIND_COLORS = {
    'Visitor center': '#2f5d3a', 'Entrance': '#8a4b0f', 'Trailhead': '#1f5f99',
    'Viewpoint': '#7a3d8f', 'Highlight': '#b8860b', 'Campground': '#4f6f2f',
    'Historic site': '#7b5a3c', 'Point of interest': '#555',
  };
  const STATE_NAMES = {
    AL: 'Alabama', AK: 'Alaska', AS: 'American Samoa', AZ: 'Arizona', AR: 'Arkansas', CA: 'California',
    CO: 'Colorado', CT: 'Connecticut', DE: 'Delaware', DC: 'Washington DC', FL: 'Florida', GA: 'Georgia',
    GU: 'Guam', HI: 'Hawaii', ID: 'Idaho', IL: 'Illinois', IN: 'Indiana', IA: 'Iowa', KS: 'Kansas',
    KY: 'Kentucky', LA: 'Louisiana', ME: 'Maine', MD: 'Maryland', MA: 'Massachusetts', MI: 'Michigan',
    MN: 'Minnesota', MS: 'Mississippi', MO: 'Missouri', MP: 'Mariana Islands', MT: 'Montana',
    NE: 'Nebraska', NV: 'Nevada', NH: 'New Hampshire', NJ: 'New Jersey', NM: 'New Mexico', NY: 'New York',
    NC: 'North Carolina', ND: 'North Dakota', OH: 'Ohio', OK: 'Oklahoma', OR: 'Oregon', PA: 'Pennsylvania',
    PR: 'Puerto Rico', RI: 'Rhode Island', SC: 'South Carolina', SD: 'South Dakota', TN: 'Tennessee',
    TX: 'Texas', UT: 'Utah', VT: 'Vermont', VI: 'Virgin Islands', VA: 'Virginia', WA: 'Washington',
    WV: 'West Virginia', WI: 'Wisconsin', WY: 'Wyoming',
  };

  let parks = [];
  let parkById = new Map();
  let groups = [];

  // ----- Small helpers -----
  function el(tag, props = {}, children = []) {
    const node = document.createElement(tag);
    Object.entries(props).forEach(([k, v]) => {
      if (k === 'class') node.className = v;
      else if (k === 'text') node.textContent = v;
      else if (k.startsWith('on')) node.addEventListener(k.slice(2), v);
      else if (v !== undefined && v !== null) node.setAttribute(k, v);
    });
    (Array.isArray(children) ? children : [children]).forEach(c => {
      if (c == null) return;
      node.appendChild(typeof c === 'string' ? document.createTextNode(c) : c);
    });
    return node;
  }

  function safeLink(url, text) {
    if (!url || !/^https:\/\//.test(url)) return null;
    return el('a', { href: url, target: '_blank', rel: 'noopener', text });
  }

  function metaLine(p) {
    return [p.designation, (p.states || []).join(', '), (p.regions || []).join(', ')].filter(Boolean).join(' · ');
  }

  // ----- Tabs -----
  const tabs = document.querySelectorAll('.tab');
  tabs.forEach(tab => tab.addEventListener('click', () => showView(tab.dataset.view)));

  function showView(name) {
    tabs.forEach(t => t.classList.toggle('active', t.dataset.view === name));
    document.querySelectorAll('.view').forEach(v => v.classList.toggle('active', v.id === `view-${name}`));
    if (name === 'map') setTimeout(() => map.invalidateSize(), 0);
    if (name === 'settings') renderBackupSummary();
    if (name === 'list') renderList();
    if (name === 'prefs') renderPrefs();
  }

  // ----- Map -----
  const map = L.map('map', { zoomControl: true }).setView(US_CENTER, 4);
  L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
    maxZoom: 18,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
  }).addTo(map);
  // Park colors by my status
  const STATUS_COLORS = { none: '#2f7a42', want: '#d99a00', visited: '#2b6cb0', again: '#2b6cb0' };
  function statusOf(p) {
    const mine = UserData.getPark(p.id);
    if (mine.visited && mine.want) return 'again';
    if (mine.visited) return 'visited';
    if (mine.want) return 'want';
    return 'none';
  }

  // Blue and gold diagonal stripes for "visited, want to go back".
  function addStripePattern() {
    const svg = map.getPanes().overlayPane.querySelector('svg');
    if (!svg || svg.querySelector('#again-stripes')) return;
    const ns = 'http://www.w3.org/2000/svg';
    const defs = svg.querySelector('defs') || svg.insertBefore(document.createElementNS(ns, 'defs'), svg.firstChild);
    const pat = document.createElementNS(ns, 'pattern');
    pat.setAttribute('id', 'again-stripes');
    pat.setAttribute('patternUnits', 'userSpaceOnUse');
    pat.setAttribute('width', '10');
    pat.setAttribute('height', '10');
    pat.setAttribute('patternTransform', 'rotate(45)');
    const r1 = document.createElementNS(ns, 'rect');
    r1.setAttribute('width', '5'); r1.setAttribute('height', '10'); r1.setAttribute('fill', STATUS_COLORS.visited);
    const r2 = document.createElementNS(ns, 'rect');
    r2.setAttribute('x', '5'); r2.setAttribute('width', '5'); r2.setAttribute('height', '10');
    r2.setAttribute('fill', STATUS_COLORS.want);
    pat.append(r1, r2);
    defs.appendChild(pat);
  }

  const legend = L.control({ position: 'bottomleft' });
  legend.onAdd = () => el('div', { class: 'legend' }, [
    el('div', {}, [el('span', { class: 'lg-box', style: `background:${STATUS_COLORS.none}` }), 'Not visited']),
    el('div', {}, [el('span', { class: 'lg-box', style: `background:${STATUS_COLORS.want}` }), 'Want to visit']),
    el('div', {}, [el('span', { class: 'lg-box', style: `background:${STATUS_COLORS.visited}` }), 'Visited']),
    el('div', {}, [el('span', { class: 'lg-box lg-stripes' }), 'Visited, want to go back']),
    el('div', { class: 'lg-note', text: 'Small sites show as dots until you zoom in' }),
  ]);
  legend.addTo(map);

  const outlines = L.layerGroup().addTo(map);
  const markers = L.layerGroup().addTo(map);
  const keyPoints = L.layerGroup();
  const markerById = new Map();
  const outlineLayers = new Map();
  const keyPointLayers = new Map(); // "parkId|index" -> layer
  const DOT_BELOW_PX = 14; // show a dot when the park outline is smaller than this on screen

  let selectedId = null;

  function outlineStyle(p) {
    const base = baseOutlineStyle(p);
    if (p.id !== selectedId) return base;
    return { ...base, weight: 4, fillOpacity: Math.min(0.6, base.fillOpacity + 0.2), dashArray: null };
  }

  function setSelected(id) {
    const prev = selectedId;
    selectedId = id;
    [prev, id].forEach(x => { if (x) refreshMarker(x); });
  }

  function baseOutlineStyle(p) {
    const st = statusOf(p);
    if (st === 'again') {
      // Gold line here; a dashed blue line on top (againDashes) makes it alternate.
      return { color: STATUS_COLORS.want, weight: 2.5, fillColor: 'url(#again-stripes)', fillOpacity: 0.45 };
    }
    const c = STATUS_COLORS[st];
    return { color: c, weight: st === 'none' ? 1.2 : 2, fillColor: c, fillOpacity: st === 'none' ? 0.18 : 0.3 };
  }

  function dotStyle(p) {
    const style = baseDotStyle(p);
    if (p.id !== selectedId) return style;
    return { ...style, radius: style.radius + 3, color: '#1d2420', weight: 2.5 };
  }

  function baseDotStyle(p) {
    const big = p.type === 'National Park';
    const st = statusOf(p);
    if (st === 'again') {
      return { radius: big ? 6 : 4.5, color: STATUS_COLORS.visited, weight: 3, fillColor: STATUS_COLORS.want, fillOpacity: 0.95 };
    }
    return { radius: big ? 6 : 4.5, color: '#fff', weight: 1.5, fillColor: STATUS_COLORS[st], fillOpacity: 0.95 };
  }

  function renderMarkers() {
    markers.clearLayers();
    keyPoints.clearLayers();
    markerById.clear();
    keyPointLayers.clear();
    parks.forEach(p => {
      if (p.lat == null || p.lon == null) return;
      const m = L.circleMarker([p.lat, p.lon], dotStyle(p))
        .bindTooltip(p.name)
        .on('click', () => openDetail(p.id));
      markerById.set(p.id, m);
      (p.locations || []).forEach((loc, i) => {
        const layer = L.circleMarker([loc.lat, loc.lon], {
          radius: 6, color: '#fff', weight: 1.5, fillColor: KIND_COLORS[loc.kind] || '#555', fillOpacity: 0.95,
        })
          .bindTooltip(`${loc.name} (${loc.kind}) · ${p.name}`)
          .on('click', () => openDetail(p.id, loc))
          .addTo(keyPoints);
        keyPointLayers.set(`${p.id}|${i}`, layer);
      });
    });
    outlineLayers.forEach((layer, id) => layer.setStyle(outlineStyle(parkById.get(id))));
    updateDots();
    updateKeyPoints();
  }

  function refreshMarker(id) {
    const p = parkById.get(id);
    if (!p) return;
    const m = markerById.get(id);
    if (m) m.setStyle(dotStyle(p));
    const o = outlineLayers.get(id);
    if (o) o.setStyle(outlineStyle(p));
    updateAgainDash(p);
  }

  // Blue dashes over the gold border of "visited, want to go back" parks.
  const againDashes = L.layerGroup().addTo(map);
  const dashById = new Map();
  function updateAgainDash(p) {
    const old = dashById.get(p.id);
    if (old) { againDashes.removeLayer(old); dashById.delete(p.id); }
    const o = outlineLayers.get(p.id);
    if (!o || statusOf(p) !== 'again') return;
    const weight = p.id === selectedId ? 4 : 2.5;
    const dash = L.geoJSON(o.feature, {
      style: { color: STATUS_COLORS.visited, weight, dashArray: '8 8', lineCap: 'butt', fill: false },
      interactive: false,
    });
    againDashes.addLayer(dash);
    dashById.set(p.id, dash);
  }

  // A park gets a dot only when its outline is too small to see or click.
  function updateDots() {
    markerById.forEach((m, id) => {
      const outline = outlineLayers.get(id);
      let show = true;
      if (outline) {
        const b = outline.getBounds();
        const ne = map.latLngToLayerPoint(b.getNorthEast());
        const sw = map.latLngToLayerPoint(b.getSouthWest());
        show = Math.max(Math.abs(ne.x - sw.x), Math.abs(ne.y - sw.y)) < DOT_BELOW_PX;
      }
      if (show) markers.addLayer(m);
      else markers.removeLayer(m);
    });
  }

  function updateKeyPoints() {
    if (map.getZoom() >= KEY_POINT_ZOOM) keyPoints.addTo(map);
    else keyPoints.remove();
  }
  map.on('zoomend', () => { updateDots(); updateKeyPoints(); });

  async function loadOutlines() {
    try {
      const res = await fetch('data/boundaries.geojson');
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const geo = await res.json();
      L.geoJSON(geo, {
        style: feature => {
          const p = parkById.get(feature.properties.id);
          return p ? outlineStyle(p) : {};
        },
        onEachFeature: (feature, layer) => {
          const p = parkById.get(feature.properties.id);
          if (!p) return;
          outlineLayers.set(p.id, layer);
          layer.bindTooltip(p.name, { sticky: true });
          layer.on('click', () => openDetail(p.id));
        },
      }).addTo(outlines);
      parkById.forEach(p => updateAgainDash(p));
      addStripePattern();
      updateDots();
    } catch (err) {
      console.error('Could not load park outlines', err);
    }
  }

  function showParkOnMap(p) {
    showView('map');
    const outline = outlineLayers.get(p.id);
    setTimeout(() => {
      if (outline) map.fitBounds(outline.getBounds(), { padding: [30, 30], maxZoom: 11 });
      else if (p.lat != null) map.setView([p.lat, p.lon], 10);
    }, 50);
  }

  function showLocationOnMap(p, i) {
    const loc = p.locations[i];
    showView('map');
    setTimeout(() => {
      map.setView([loc.lat, loc.lon], 13);
      const layer = keyPointLayers.get(`${p.id}|${i}`);
      if (layer) setTimeout(() => layer.openTooltip(), 300);
    }, 50);
  }

  // ----- Park detail panel -----
  const detail = document.getElementById('detail');
  const detailBody = document.getElementById('detail-body');
  document.getElementById('detail-close').addEventListener('click', closeDetail);
  document.addEventListener('keydown', e => { if (e.key === 'Escape') closeDetail(); });

  function closeDetail() {
    setSelected(null);
    detail.classList.remove('open');
    detail.setAttribute('aria-hidden', 'true');
  }

  function scoreBar(label, value, cls) {
    return el('div', { class: `bar-row ${cls || ''}` }, [
      el('span', { class: 'bar-label', text: label }),
      el('span', { class: 'bar' }, el('span', { class: 'bar-fill', style: `width:${value * 10}%` })),
      el('span', { class: 'bar-value', text: String(value) }),
    ]);
  }

  function tagsSection(p) {
    const wrap = el('div', { class: 'tag-groups' });
    groups.forEach(g => {
      const cats = g.categories.filter(c => (p.tags || {})[c.id]);
      if (!cats.length) return;
      const box = el('div', { class: 'tag-group' }, el('h4', { text: g.name }));
      cats
        .sort((a, b) => p.tags[b.id] - p.tags[a.id])
        .forEach(c => {
          const subs = c.subs.filter(s => (p.subs || {})[s.id]);
          const row = scoreBar(c.name, p.tags[c.id], 'main');
          if (subs.length) {
            const details = el('details', { class: 'sub-details' }, [el('summary', {}, row)]);
            subs.sort((a, b) => p.subs[b.id] - p.subs[a.id])
              .forEach(s => details.appendChild(scoreBar(s.name, p.subs[s.id], 'sub')));
            box.appendChild(details);
          } else {
            box.appendChild(row);
          }
        });
      wrap.appendChild(box);
    });
    return wrap;
  }

  function matchSection(p) {
    const m = Match.score(p, UserData.getPrefs(), groups);
    if (!m) return null;
    const lines = [];
    if (m.strong.length) lines.push(el('span', { class: 'small', text: `Great for: ${m.strong.slice(0, 4).join(', ')}` }));
    const why = el('details', { class: 'match-why' }, el('summary', { text: 'How this score works' }));
    why.appendChild(el('div', { class: 'why-row why-head' }, [
      el('span', { text: 'Category' }), el('span', { text: 'Park' }), el('span', { text: 'You' }), el('span', { text: 'Points' }),
    ]));
    m.parts.forEach(x => {
      const pts = Math.round(x.points);
      why.appendChild(el('div', { class: "why-row" }, [
        el('span', { text: x.name }),
        el('span', { text: String(x.fit) }),
        el('span', { text: String(Math.round(x.weight)) }),
        el('span', { class: pts > 0 ? 'up' : '', text: `+${pts}` }),
      ]));
    });
    why.appendChild(el('p', { class: 'muted small', text:
      'For each thing the park has, its value for you is Park x You / 10. The best of those counts fully, '
      + 'the next counts 60% as much, the next 36%, and so on, so your favorite things at a park drive the match '
      + "and middling extras barely move it. Things the park doesn't have don't count. The total is then put on a "
      + 'grade-like curve (90+ you\'d really enjoy it, 80s good, 70s a quick stop). Points add up to the match.' }));
    lines.push(why);
    return el('div', { class: 'match-box' }, lines);
  }

  function matchBadge(p) {
    const m = Match.score(p, UserData.getPrefs(), groups);
    if (!m) return null;
    return el('div', { class: `match-big ${matchClass(m.pct)}` }, [
      el('span', { class: 'match-big-num', text: `${m.pct}%` }),
      el('span', { class: 'match-big-label', text: 'match' }),
    ]);
  }

  function matchClass(pct) {
    return pct >= 70 ? 'high' : pct >= 45 ? 'mid' : 'low';
  }

  function trackingSection(p) {
    const mine = UserData.getPark(p.id);
    const visited = el('input', { type: 'checkbox' });
    visited.checked = !!mine.visited;
    const want = el('input', { type: 'checkbox' });
    want.checked = !!mine.want;
    const notes = el('textarea', { rows: '4', placeholder: 'Notes: when you went, who with, what to do next time…' });
    notes.value = mine.notes || '';
    const saved = el('span', { class: 'muted small saved-note' });
    let savedTimer;

    const save = (changes) => {
      UserData.setPark(p.id, changes);
      refreshMarker(p.id);
      saved.textContent = 'Saved';
      clearTimeout(savedTimer);
      savedTimer = setTimeout(() => { saved.textContent = ''; }, 1500);
    };
    visited.addEventListener('change', () => save({ visited: visited.checked }));
    want.addEventListener('change', () => save({ want: want.checked }));
    let typing;
    notes.addEventListener('input', () => {
      clearTimeout(typing);
      typing = setTimeout(() => save({ notes: notes.value }), 400);
    });
    notes.addEventListener('blur', () => { clearTimeout(typing); save({ notes: notes.value }); });

    return el('div', { class: 'tracking' }, [
      el('div', { class: 'toggles' }, [
        el('label', { class: 'toggle' }, [visited, ' Visited']),
        el('label', { class: 'toggle' }, [want, ' Want to visit']),
        saved,
      ]),
      notes,
    ]);
  }

  function locationsSection(p) {
    if (!p.locations || !p.locations.length) return null;
    const list = el('ul', { class: 'loc-list' });
    p.locations.forEach((loc, i) => {
      list.appendChild(el('li', {}, el('button', {
        type: 'button', class: 'loc-button', onclick: () => showLocationOnMap(p, i),
      }, [
        el('span', { class: 'loc-dot', style: `background:${KIND_COLORS[loc.kind] || '#555'}` }),
        el('span', { class: 'loc-name', text: loc.name }),
        el('span', { class: 'muted small', text: loc.kind }),
      ])));
    });
    return el('section', {}, [el('h3', { text: 'Key locations' }), list]);
  }

  function openDetail(id, loc) {
    const p = parkById.get(id);
    if (!p) return;
    detailBody.replaceChildren(...[
      loc ? el('div', { class: 'loc-head' }, [
        el('span', { class: 'loc-dot', style: `background:${KIND_COLORS[loc.kind] || '#555'}` }),
        el('span', { class: 'loc-head-name', text: loc.name }),
        el('span', { class: 'muted small', text: loc.kind }),
      ]) : null,
      el('div', { class: 'detail-head' }, [
        el('div', {}, [el('h2', { text: p.name }), el('p', { class: 'muted small', text: metaLine(p) })]),
        matchBadge(p),
      ]),
      matchSection(p),
      trackingSection(p),
      p.summary ? el('p', { class: 'summary', text: p.summary }) : null,
      el('div', { class: 'buttons' }, [
        el('button', { type: 'button', class: 'primary', onclick: () => showParkOnMap(p), text: 'Show on map' }),
        safeLink(p.url, 'Official website'),
      ].filter(Boolean)),
      el('section', {}, [el('h3', { text: 'What it offers' }),
        el('p', { class: 'muted small', text: 'Scores from 0 to 10. Tap a category to see its details.' }),
        tagsSection(p)]),
      locationsSection(p),
    ].filter(Boolean));
    setSelected(p.id);
    detail.classList.add('open');
    detail.setAttribute('aria-hidden', 'false');
    detailBody.scrollTop = 0;
  }

  // ----- List -----
  const f = {
    search: document.getElementById('f-search'),
    type: document.getElementById('f-type'),
    region: document.getElementById('f-region'),
    state: document.getElementById('f-state'),
    status: document.getElementById('f-status'),
    sort: document.getElementById('f-sort'),
  };
  Object.values(f).forEach(input => input.addEventListener('input', renderList));
  document.getElementById('f-clear').addEventListener('click', () => {
    f.search.value = ''; f.type.value = ''; f.region.value = ''; f.state.value = ''; f.status.value = '';
    f.sort.value = defaultSort();
    renderList();
  });

  function fillSelect(select, values, labelFor) {
    values.forEach(v => select.appendChild(el('option', { value: v, text: labelFor ? labelFor(v) : v })));
  }

  function setupFilters() {
    const uniq = arr => [...new Set(arr)].sort((a, b) => a.localeCompare(b));
    fillSelect(f.type, uniq(parks.map(p => p.type)));
    fillSelect(f.region, uniq(parks.flatMap(p => p.regions || [])));
    fillSelect(f.state, uniq(parks.flatMap(p => p.states || [])).sort((a, b) =>
      (STATE_NAMES[a] || a).localeCompare(STATE_NAMES[b] || b)), s => STATE_NAMES[s] || s);
  }

  function matches(p) {
    const q = f.search.value.trim().toLowerCase();
    if (q && !(`${p.name} ${p.designation} ${(p.states || []).map(s => STATE_NAMES[s] || s).join(' ')}`
      .toLowerCase().includes(q))) return false;
    if (f.type.value && p.type !== f.type.value) return false;
    if (f.region.value && !(p.regions || []).includes(f.region.value)) return false;
    if (f.state.value && !(p.states || []).includes(f.state.value)) return false;
    const mine = UserData.getPark(p.id);
    switch (f.status.value) {
      case 'visited': return !!mine.visited;
      case 'want': return !!mine.want;
      case 'not-visited': return !mine.visited;
      case 'notes': return !!(mine.notes && mine.notes.trim());
      default: return true;
    }
  }

  function defaultSort() {
    return Match.hasAny(UserData.getPrefs(), groups) ? 'match' : 'name';
  }

  function sortKey(p) {
    switch (f.sort.value) {
      case 'state': return `${STATE_NAMES[(p.states || [])[0]] || ''}|${p.name}`;
      case 'region': return `${(p.regions || [])[0] || ''}|${p.name}`;
      case 'type': return `${p.type}|${p.name}`;
      default: return p.name;
    }
  }

  function renderList() {
    const list = document.getElementById('park-list');
    const prefs = UserData.getPrefs();
    const scores = new Map();
    if (Match.hasAny(prefs, groups)) parks.forEach(p => scores.set(p.id, Match.score(p, prefs, groups)));
    const shown = parks.filter(matches);
    if (f.sort.value === 'match' && scores.size) {
      shown.sort((a, b) => scores.get(b.id).pct - scores.get(a.id).pct || scores.get(b.id).size - scores.get(a.id).size || a.name.localeCompare(b.name));
    } else {
      shown.sort((a, b) => sortKey(a).localeCompare(sortKey(b)));
    }
    let status = `Showing ${shown.length} of ${parks.length} parks`;
    if (f.sort.value === 'match' && !scores.size) status += '. Set your Preferences to sort by best match.';
    document.getElementById('list-status').textContent = status;
    list.replaceChildren(...shown.map(p => {
      const mine = UserData.getPark(p.id);
      const m = scores.get(p.id);
      const badges = el('span', { class: 'badges' }, [
        m ? el('span', { class: `badge match ${matchClass(m.pct)}`, text: `${m.pct}% match` }) : null,
        mine.visited ? el('span', { class: 'badge visited', text: 'Visited' }) : null,
        mine.want ? el('span', { class: 'badge want', text: 'Want to visit' }) : null,
        mine.notes && mine.notes.trim() ? el('span', { class: 'badge', text: 'Notes' }) : null,
      ]);
      return el('li', {}, el('button', { type: 'button', class: 'park-row', onclick: () => openDetail(p.id) }, [
        el('span', { class: 'park-name', text: p.name }),
        el('span', { class: 'muted small', text: metaLine(p) }),
        badges,
      ]));
    }));
  }

  // ----- Preferences -----
  const prefsBody = document.getElementById('prefs-body');

  function prefSlider(label, value, onChange, cls) {
    const out = el('span', { class: 'pref-value', text: String(value) });
    const input = el('input', { type: 'range', min: '0', max: '10', step: '1', value: String(value), 'aria-label': label });
    input.addEventListener('input', () => {
      const v = Number(input.value);
      out.textContent = String(v);
      onChange(v);
    });
    return el('div', { class: `pref-row ${cls || ''}` }, [el('span', { class: 'pref-label', text: label }), input, out]);
  }

  const openDetails = new Set(); // categories whose parts are showing (this visit only)

  function renderPrefs() {
    const prefs = UserData.getPrefs();
    const save = () => UserData.setPrefs(prefs);
    prefsBody.replaceChildren(...groups.map(g => {
      const box = el('div', { class: 'pref-group' }, el('h3', { text: g.name }));
      g.categories.forEach(c => {
        const subsBox = el('div', { class: 'pref-subs' });
        const note = el('span', { class: 'pref-custom' });
        let main;
        const updateNote = () => {
          const all = Match.allPartsSet(c, prefs);
          note.textContent = all ? 'Average of parts' : Match.isCustomized(c, prefs) ? 'Customized' : '';
          if (!main) return;
          const input = main.querySelector('input');
          input.disabled = all;
          main.classList.toggle('averaged', all);
          if (all) {
            const v = Match.categoryValue(c, prefs);
            input.value = String(v);
            main.querySelector('.pref-value').textContent = String(v);
          }
        };
        const fillSubs = () => {
          const rows = c.subs.map(s => {
            const row = prefSlider(s.name, Match.subWeight(c, s, prefs), v => {
              const wasAll = Match.allPartsSet(c, prefs);
              prefs.subs[s.id] = v; row.classList.remove('following'); updateNote(); save();
              // When the last part is set, the category becomes their average.
              if (!wasAll && Match.allPartsSet(c, prefs)) fillSubs();
            }, 'sub');
            if (prefs.subs[s.id] == null) row.classList.add('following');
            return row;
          });
          const reset = el('button', { type: 'button', class: 'link-button small', text: `Reset parts to follow ${c.name}` });
          reset.addEventListener('click', () => {
            const avg = Match.categoryValue(c, prefs);
            c.subs.forEach(s => { delete prefs.subs[s.id]; });
            prefs.cats[c.id] = avg;
            const input = main.querySelector('input');
            input.value = String(avg); main.querySelector('.pref-value').textContent = String(avg);
            save(); fillSubs(); updateNote();
          });
          subsBox.replaceChildren(...rows, Match.isCustomized(c, prefs) ? reset : '');
        };
        main = prefSlider(c.name, Match.categoryValue(c, prefs), v => {
          prefs.cats[c.id] = v;
          save();
          // Parts you haven't set follow the category slider.
          if (openDetails.has(c.id)) fillSubs();
        }, 'main');
        const open = openDetails.has(c.id);
        const toggle = el('button', { type: 'button', class: `pref-toggle${open ? ' on' : ''}`, text: open ? 'Hide details' : 'Details' });
        toggle.addEventListener('click', () => {
          if (openDetails.has(c.id)) openDetails.delete(c.id); else openDetails.add(c.id);
          renderPrefs();
        });
        if (c.subs.length) {
          main.querySelector('.pref-label').appendChild(note);
          main.appendChild(toggle);
        }
        updateNote();
        if (open) fillSubs();
        box.append(main, open ? subsBox : '');
      });
      return box;
    }));
  }

  document.getElementById('prefs-reset').addEventListener('click', () => {
    UserData.setPrefs({ cats: {}, subs: {} });
    renderPrefs();
  });
  document.getElementById('prefs-to-list').addEventListener('click', () => {
    f.sort.value = defaultSort();
    showView('list');
  });

  // ----- Data -----
  async function loadParks() {
    const status = document.getElementById('list-status');
    try {
      const res = await fetch('data/parks.json', { cache: 'no-cache' });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const payload = await res.json();
      parks = payload.parks || [];
      groups = payload.categories || [];
      parkById = new Map(parks.map(p => [p.id, p]));
    } catch (err) {
      console.error('Could not load parks', err);
      status.textContent = 'Could not load park data.';
      return;
    }
    setupFilters();
    f.sort.value = defaultSort();
    renderMarkers();
    renderList();
    loadOutlines();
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
      renderMarkers();
      renderList();
    } catch (err) {
      message.textContent = err.message || 'Could not restore that file.';
    }
    e.target.value = '';
  });

  document.getElementById('app-version').textContent = APP_VERSION;

  if ('serviceWorker' in navigator) {
    window.addEventListener('load', () => {
      navigator.serviceWorker.register('sw.js').catch(err => console.warn('Service worker failed', err));
    });
  }

  loadParks();
})();
