(function () {
  const APP_VERSION = '0.32.0';
  const US_CENTER = [39.5, -98.35];
  const KEY_POINT_ZOOM = 10; // visitor centers, campgrounds etc. for every park
  const KEY_POINT_SELECTED_ZOOM = 8; // ...or just the open park's, from further out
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
    // Canada's provinces and territories (no code clashes with US states)
    AB: 'Alberta', BC: 'British Columbia', MB: 'Manitoba', NB: 'New Brunswick', NL: 'Newfoundland and Labrador',
    NS: 'Nova Scotia', NT: 'Northwest Territories', NU: 'Nunavut', ON: 'Ontario', PE: 'Prince Edward Island',
    QC: 'Quebec', SK: 'Saskatchewan', YT: 'Yukon',
  };
  // Europe: a park's "state" is its country, by 3-letter code (2-letter ones would clash with US states).
  const EUROPE = {
    ALB: ['AL', 'Albania'], AND: ['AD', 'Andorra'], AUT: ['AT', 'Austria'], BEL: ['BE', 'Belgium'],
    BIH: ['BA', 'Bosnia and Herzegovina'], BGR: ['BG', 'Bulgaria'], BLR: ['BY', 'Belarus'], CHE: ['CH', 'Switzerland'],
    CYP: ['CY', 'Cyprus'], CZE: ['CZ', 'Czechia'], DEU: ['DE', 'Germany'], DNK: ['DK', 'Denmark'], ESP: ['ES', 'Spain'],
    EST: ['EE', 'Estonia'], FIN: ['FI', 'Finland'], FRA: ['FR', 'France'], GBR: ['GB', 'United Kingdom'],
    GRC: ['GR', 'Greece'], HRV: ['HR', 'Croatia'], HUN: ['HU', 'Hungary'], IRL: ['IE', 'Ireland'], ISL: ['IS', 'Iceland'],
    ITA: ['IT', 'Italy'], XKX: ['XK', 'Kosovo'], LIE: ['LI', 'Liechtenstein'], LTU: ['LT', 'Lithuania'],
    LUX: ['LU', 'Luxembourg'], LVA: ['LV', 'Latvia'], MDA: ['MD', 'Moldova'], MKD: ['MK', 'North Macedonia'],
    MLT: ['MT', 'Malta'], MNE: ['ME', 'Montenegro'], NLD: ['NL', 'Netherlands'], NOR: ['NO', 'Norway'],
    POL: ['PL', 'Poland'], PRT: ['PT', 'Portugal'], ROU: ['RO', 'Romania'], SRB: ['RS', 'Serbia'], SVK: ['SK', 'Slovakia'],
    SVN: ['SI', 'Slovenia'], SWE: ['SE', 'Sweden'], UKR: ['UA', 'Ukraine'], IMN: ['IM', 'Isle of Man'],
    JEY: ['JE', 'Jersey'], FRO: ['FO', 'Faroe Islands'],
  };
  // The rest of the world (js/world.js): same idea, a park's "state" is its country's 3-letter code.
  const WORLD = window.WORLD || {};
  const A3_NAMES = {};
  Object.values(WORLD).forEach(([a3, name]) => { A3_NAMES[a3] = name; });
  Object.entries(EUROPE).forEach(([k, [, name]]) => { A3_NAMES[k] = name; });
  Object.assign(STATE_NAMES, A3_NAMES);
  const COUNTRY_NAMES = { US: 'United States', CA: 'Canada' };
  Object.entries(WORLD).forEach(([c, [, name]]) => { COUNTRY_NAMES[c] = name; });
  Object.values(EUROPE).forEach(([c, name]) => { COUNTRY_NAMES[c] = name; });
  const EU_CODES = new Set(Object.values(EUROPE).map(([c]) => c));
  const COUNTRY_ORDER = ['US', 'CA', ...Object.keys(COUNTRY_NAMES).filter(c => c !== 'US' && c !== 'CA')
    .sort((a, b) => COUNTRY_NAMES[a].localeCompare(COUNTRY_NAMES[b]))];
  const countryOf = p => p.country || 'US';
  const CONTINENT_NAMES = { NA: 'North America', SA: 'South America', EU: 'Europe', AF: 'Africa', AS: 'Asia',
    OC: 'Oceania', AN: 'Antarctica' };
  const CONTINENT_ORDER = ['NA', 'SA', 'EU', 'AF', 'AS', 'OC', 'AN'];
  const continentOfCountry = c => (c === 'US' || c === 'CA' ? 'NA' : EU_CODES.has(c) ? 'EU' : (WORLD[c] || [])[2] || 'NA');
  const continentOf = p => continentOfCountry(countryOf(p));
  const inNorthAmerica = c => c === 'US' || c === 'CA';
  // European countries share one mini map; the US and Canada have their own. Elsewhere there's none.
  const miniKey = c => (EU_CODES.has(c) ? 'EU' : c);
  // The Region menu's groups: the US, Canada, then one per continent.
  const placeGroupKey = c => (inNorthAmerica(c) ? c : `c:${continentOfCountry(c)}`);
  const placeGroupName = k => (k.startsWith('c:') ? CONTINENT_NAMES[k.slice(2)] : COUNTRY_NAMES[k]);
  // Whole-country views: the lower 48, and southern Canada (where nearly all its parks are).
  // European countries' views are worked out from their parks when the data loads.
  const COUNTRY_VIEW = { US: [[24.4, -124.8], [49.4, -66.9]], CA: [[41.7, -139], [62, -52.6]] };
  const CONTINENT_VIEW = { NA: [[14, -139], [62, -52.6]], EU: [[35.5, -11], [71, 32]], SA: [[-55, -82], [12, -34]],
    AF: [[-35, -18], [37, 52]], AS: [[-10, 26], [55, 146]], OC: [[-47, 112], [-8, 179]], AN: [[-78, -70], [-60, 170]] };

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
    const agency = p.agency && p.agency !== 'NPS' && p.agency !== 'STATE' && p.agency !== 'EUNP' && p.agency !== 'WNP' && p.agency !== 'WHS' && p.agency !== 'FAME' ? { USFS: 'Forest Service', BLM: 'BLM', FWS: 'Fish & Wildlife Service', PC: 'Parks Canada' }[p.agency] || p.agency : null;
    // Parks outside the US and Canada show their country's name (their "state" is the country).
    const states = (p.states || []).map(s => A3_NAMES[s] || s).join(', ');
    return [p.designation, agency, states, (p.regions || []).join(', ')].filter(Boolean).join(' · ');
  }

  // ----- Tabs -----
  const tabs = document.querySelectorAll('.tab');
  tabs.forEach(tab => tab.addEventListener('click', () => showView(tab.dataset.view)));

  function showView(name) {
    tabs.forEach(t => t.classList.toggle('active', t.dataset.view === name));
    document.querySelectorAll('.view').forEach(v => v.classList.toggle('active', v.id === `view-${name}`));
    if (name === 'map') setTimeout(() => { map.invalidateSize(); zoomToPlaceFilter(); }, 0);
    if (name === 'settings') renderBackupSummary();
    if (name === 'list') { placeKeyAtList = placeKey(); renderList(); }
    if (name === 'prefs') renderPrefs();
  }

  // Picking regions or states in the List moves the map there when you come back to it, and
  // clearing them goes back to the whole country. Only when the pick changed: if you've moved
  // the map since, it stays where you put it.
  let placeKeyAtList = null;
  const placeKey = () => {
    try { return [...f.region.chosen].sort().join(',') + '|' + [...f.state.chosen].sort().join(',') + '|' + [...f.country.chosen].sort().join(',') + [...f.continent.chosen].sort().join(','); } catch (e) { return ''; }
  };
  function zoomToPlaceFilter() {
    const key = placeKey(), was = placeKeyAtList;
    placeKeyAtList = null;
    if (was == null || key === was) return;
    if (/^\|\|(US)?$/.test(key) && /^\|\|(US)?$/.test(was)) return; // US only <-> every country: same view, leave the map be
    if (key === '||') { showWholeCountry(); return; } // cleared: back to the whole country
    if (!f.region.chosen.size && !f.state.chosen.size) { showWholeCountry(); return; } // just a country picked
    const pts = [];
    // Guam and the other far-Pacific islands sit across the date line: count them west of Hawaii.
    const lon = x => (x > 100 ? x - 360 : x);
    // Only places entirely inside the picked area: a long trail through Tennessee
    // has its middle somewhere else and would pull the map out to the whole country.
    const regionOf = Object.assign({}, ...Object.values(miniMapData).map(d => d.region || {}));
    const inPick = st => (!f.state.chosen.size || f.state.chosen.has(st)) &&
      (!f.region.chosen.size || f.region.chosen.has(regionOf[st]));
    parks.forEach(p => {
      const sts = p.states || [];
      if (!isListed(p) || p.lat == null || !sts.length || !sts.every(inPick)) return;
      pts.push([p.lat, lon(p.lon)]);
      if (p.bbox) pts.push([p.bbox[1], lon(p.bbox[0])], [p.bbox[3], lon(p.bbox[2])]);
    });
    if (!pts.length) return;
    // Fit snugly: allow a quarter step of zoom so a region fills a phone screen instead of half of it.
    const snap = map.options.zoomSnap;
    map.options.zoomSnap = 0.25;
    map.fitBounds(L.latLngBounds(pts), { padding: [12, 12], maxZoom: 9, animate: false });
    map.options.zoomSnap = snap;
  }

  // ----- Map -----
  const map = L.map('map', { zoomControl: true }).setView(US_CENTER, 4);
  // The lower 48 fitted to the screen: on a phone a fixed zoom only showed the middle of the country.
  // With Canada picked (alone or with the US), the view covers it too.
  function showWholeCountry() {
    const snap = map.options.zoomSnap;
    let picked = [], conts = [];
    try { picked = [...f.country.chosen]; conts = [...f.continent.chosen]; } catch (e) { /* filters not set up yet */ }
    // The picked countries, or else the picked continents, or else the lower 48.
    const boxes = picked.length ? picked.map(c => COUNTRY_VIEW[c]).filter(Boolean)
      : conts.length ? conts.map(c => CONTINENT_VIEW[c]) : [COUNTRY_VIEW.US];
    const box = L.latLngBounds(boxes.length ? boxes.flat() : COUNTRY_VIEW.US);
    map.options.zoomSnap = 0.25;
    map.fitBounds(box, { padding: [6, 6], animate: false });
    map.options.zoomSnap = snap;
  }
  showWholeCountry();
  map.attributionControl.setPrefix(false); // keep the credit line short
  if (location.hash === '#debug') window.__map = map; // for testing
  // Background map: a clean gray one (CARTO) by default, so our green park areas stand out;
  // the detailed OpenStreetMap one (forests, land use) is a setting.
  const OSM_CREDIT = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors';
  let baseLayer = null, baseKey = '';
  // Lines we draw over the background map: country borders when zoomed far out,
  // state borders and major highways once zoomed in (the gray map keeps those very faint).
  const lineSets = [];
  map.createPane('lines').style.zIndex = 250; // above the background, below parks
  map.getPane('lines').style.pointerEvents = 'none';
  // Drawn on one canvas: thousands of separate road shapes made every zoom slow.
  // The tolerance makes thin highways easy to point at.
  const lineCanvas = L.canvas({ pane: 'lines', tolerance: 5.6, padding: 0.3 });
  function addLines(url, style, showAt, filter, named) {
    fetch(url).then(r => (r.ok ? r.json() : null)).then(geo => {
      if (!geo) return;
      // Named lines (highways) show their name when you point at them.
      const byName = new Map();
      const layer = L.geoJSON(geo, { renderer: lineCanvas, pane: 'lines', filter, style: () => style(),
        interactive: !!named,
        onEachFeature: (f, l) => {
          const n = f.properties.n;
          if (!named) return;
          if (!n) { l.options.interactive = false; return; }
          if (!byName.has(n)) byName.set(n, []);
          byName.get(n).push(l);
          l.bindTooltip(n, { sticky: true, className: 'road-tip', direction: 'top', offset: [0, -6] })
            .on('mouseover', () => byName.get(n).forEach(x => x.setStyle({ opacity: 0.9, weight: 2 })))
            .on('mouseout', () => byName.get(n).forEach(x => x.setStyle(style())));
        } });
      const set = { layer, style, showAt };
      lineSets.push(set);
      syncLines();
    }).catch(() => {});
  }
  function syncLines() {
    const z = map.getZoom();
    lineSets.forEach(set => { if (set.showAt(z)) set.layer.addTo(map); else set.layer.remove(); });
    if (lineCanvas._container) lineCanvas._container.style.pointerEvents = 'auto'; // so highways can be pointed at
  }
  function restyleLines() { lineSets.forEach(set => set.layer.setStyle(set.style())); }
  const isDark = () => document.documentElement.dataset.theme === 'dark';
  addLines('data/country_borders.geojson', () => ({ color: isDark() ? '#9aa7a0' : '#6f7c75', weight: 1.3, opacity: 0.85 }), z => z <= 8);
  addLines('data/state_borders.geojson', () => ({ color: isDark() ? '#a3aea8' : '#76817b', weight: 1.3, opacity: 0.85, dashArray: '5 4' }), z => z >= 3);
  // Interstates first; smaller highways join two zoom steps later.
  const roadStyle = () => ({ color: isDark() ? '#8a8172' : '#b39a6f', weight: 0.8, opacity: 0.35 });
  addLines('data/roads.geojson', roadStyle, z => z >= 5 && z <= 11, f => f.properties.r <= 4, true);
  addLines('data/roads.geojson', roadStyle, z => z >= 7 && z <= 11, f => f.properties.r > 4, true);
  map.on('zoomend', syncLines);
  // Clean gray background: Esri's Light/Dark Gray Canvas (base + labels on top).
  // If those tiles fail to load, fall back to OpenStreetMap so the map is never blank.
  const ESRI = 'https://server.arcgisonline.com/ArcGIS/rest/services/Canvas';
  const ESRI_CREDIT = '&copy; Esri, HERE, Garmin, OpenStreetMap';
  let grayFailed = false, grayErrors = 0, grayLoaded = false;
  // Zoomed out to the whole country, "UNITED STATES" in the middle of it is just clutter:
  // the place-name layer waits until you've zoomed in past the country view.
  const NAMES_ZOOM = 5.5;
  function fadeCountryNames() {
    const l = baseLayer && baseLayer.labels;
    if (l) l.setOpacity(map.getZoom() < NAMES_ZOOM ? 0 : 1);
  }
  map.on('zoomend', fadeCountryNames);
  function setBasemap() {
    const dark = document.documentElement.dataset.theme === 'dark';
    const key = settings.detailedMap || grayFailed ? 'osm' : dark ? 'Dark' : 'Light';
    if (key === baseKey) return;
    if (baseLayer) baseLayer.remove();
    if (key === 'osm') {
      baseLayer = L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 18, attribution: OSM_CREDIT });
    } else {
      const base = L.tileLayer(`${ESRI}/World_${key}_Gray_Base/MapServer/tile/{z}/{y}/{x}`,
        { maxZoom: 18, maxNativeZoom: 16, attribution: ESRI_CREDIT });
      const labels = L.tileLayer(`${ESRI}/World_${key}_Gray_Reference/MapServer/tile/{z}/{y}/{x}`,
        { maxZoom: 18, maxNativeZoom: 16 });
      // Only give up on the gray map if it never worked at all (not for a few tiles lost on bad wifi).
      base.on('tileerror', () => {
        if (grayLoaded || ++grayErrors < 10 || grayFailed) return;
        grayFailed = true;
        console.warn('Gray map tiles failed; using OpenStreetMap');
        setBasemap();
      });
      base.on('tileload', () => { grayLoaded = true; });
      baseLayer = L.layerGroup([base, labels]);
      baseLayer.labels = labels;
    }
    baseLayer.addTo(map);
    if (baseLayer.bringToBack) baseLayer.bringToBack(); else baseLayer.eachLayer(l => l.bringToBack && l.bringToBack());
    restyleLines();
    fadeCountryNames();
    map.getContainer().classList.toggle('osm-tiles', key === 'osm');
    baseKey = key;
  }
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

  // ----- Marker shapes: star = national park, circle = nature, diamond = history -----
  const HISTORY_TYPES = new Set(['Historic Site or Park', 'Battlefield or Military', 'Memorial']);
  const NATURE_TAGS = ['canyons', 'caves', 'coast-and-beaches', 'desert', 'forests', 'geology', 'lakes', 'mountains', 'rivers', 'waterfalls', 'wildlife'];
  const HISTORY_TAGS = ['history', 'indigenous-history-and-culture', 'military-history'];
  const shapeCache = new Map();
  function shapeOf(p) {
    if (shapeCache.has(p.id)) return shapeCache.get(p.id);
    let shape = 'circle';
    if (p.type === 'National Park') shape = 'star';
    else if (isState(p)) shape = 'square';
    else if (isLand(p)) shape = 'triangle';
    else if (HISTORY_TYPES.has(p.type) || p.whsKind === 'outdoor') shape = 'diamond';
    else if (p.type === 'National Monument' || p.type === 'Other') {
      // Monuments can be either (Devils Tower vs. Statue of Liberty): go by their scores.
      const t = p.tags || {};
      const top = keys => Math.max(0, ...keys.map(k => t[k] || 0));
      if (top(HISTORY_TAGS) > top(NATURE_TAGS)) shape = 'diamond';
    }
    shapeCache.set(p.id, shape);
    return shape;
  }
  const ShapeMarker = L.CircleMarker.extend({
    _updatePath() {
      const shape = this.options.shape;
      if (!shape || shape === 'circle' || this._empty() || !this._renderer._setPath) {
        return L.CircleMarker.prototype._updatePath.call(this);
      }
      const { x, y } = this._point, r = this._radius;
      let d;
      if (shape === 'square') {
        const a = r * 1.05;
        d = `M${x - a},${y - a}L${x + a},${y - a}L${x + a},${y + a}L${x - a},${y + a}Z`;
      } else if (shape === 'diamond') {
        const a = r * 1.3;
        d = `M${x},${y - a}L${x + a},${y}L${x},${y + a}L${x - a},${y}Z`;
      } else if (shape === 'triangle') {
        const a = r * 1.45;
        d = `M${x},${y - a}L${x + a * 0.95},${y + a * 0.7}L${x - a * 0.95},${y + a * 0.7}Z`;
      } else {
        const outer = r * 1.7, inner = outer * 0.48;
        d = '';
        for (let i = 0; i < 10; i++) {
          const rad = i % 2 ? inner : outer, ang = -Math.PI / 2 + i * Math.PI / 5;
          d += `${i ? 'L' : 'M'}${(x + rad * Math.cos(ang)).toFixed(1)},${(y + rad * Math.sin(ang)).toFixed(1)}`;
        }
        d += 'Z';
      }
      this._renderer._setPath(this, d);
    },
  });

  const legend = L.control({ position: 'topright' });
  legend.onAdd = () => {
    const box = el('div', { class: `legend${window.matchMedia('(max-width: 640px)').matches ? ' folded' : ''}` });
    const toggle = el('button', { type: 'button', class: 'lg-toggle', text: 'Map key',
      onclick: () => box.classList.toggle('folded') });
    box.append(toggle, el('div', { class: 'lg-items' }, [
    el('div', {}, [el('span', { class: 'lg-box', style: `background:${STATUS_COLORS.none}` }), 'Not visited']),
    el('div', {}, [el('span', { class: 'lg-box', style: `background:${STATUS_COLORS.want}` }), 'Want to visit']),
    el('div', {}, [el('span', { class: 'lg-box', style: `background:${STATUS_COLORS.visited}` }), 'Visited']),
    el('div', {}, [el('span', { class: 'lg-box lg-stripes' }), 'Visited, want to go back']),
    el('div', { class: 'lg-sep' }, [el('span', { class: 'lg-shape', text: '★' }), 'National park']),
    el('div', {}, [el('span', { class: 'lg-shape', text: '●' }), 'Nature site']),
    el('div', {}, [el('span', { class: 'lg-shape', text: '◆' }), 'History site']),
    el('div', {}, [el('span', { class: 'lg-shape', text: '■' }), 'State or provincial park']),
    el('div', {}, [el('span', { class: 'lg-shape', text: '▲' }), 'Forest, BLM or wilderness']),
    el('div', { class: 'lg-note', text: 'Faded = weaker match for you. Zoomed far out, only your best matches show. Zoom in to see every national park, then forests, wilderness and smaller sites, then visitor centers and campgrounds. Countries not picked in the List show just their highlights and your best matches.' }),
    ]));
    L.DomEvent.disableClickPropagation(box);
    return box;
  };
  legend.addTo(map);

  const outlines = L.layerGroup().addTo(map);
  const markers = L.layerGroup().addTo(map);
  const markerById = new Map();
  const outlineLayers = new Map();
  const keyPointLayers = new Map(); // "parkId|index" -> layer, made the first time it's needed
  // Only what's on screen (and a bit around it, for dragging) is on the map: there are
  // 11,000 parks, 10,000 areas and 19,000 visitor centers and campgrounds in all.
  const drawArea = () => map.getBounds().pad(0.4);
  // Every park always has its marker. Its area is drawn too once it is at least
  // AREA_FROM_PX across on screen (smaller than that it just looks like a smudge).
  const AREA_FROM_PX = 14;
  const AREA_ZOOM = 6; // whole-country view shows markers only, so a few big parks don't stand out oddly

  // App settings (saved on this device).
  const SETTINGS_KEY = 'parksPlanner.settings.v1';
  const SETTING_DEFAULTS = { showTrails: false, showRivers: true, showParkways: true, minMatch: 0, fadeBelow: 70, theme: 'auto', detailedMap: false, allAreas: false, showLands: true, showState: true, routeKinds: { forest: false, wild: true, other: true, state: true } };
  const settings = (() => {
    try { return { ...SETTING_DEFAULTS, ...JSON.parse(localStorage.getItem(SETTINGS_KEY) || '{}') }; }
    catch (err) { return { ...SETTING_DEFAULTS }; }
  })();
  const saveSettings = () => localStorage.setItem(SETTINGS_KEY, JSON.stringify(settings));
  // In the app at all (list, map, searches): long trails and rivers can be switched off.
  const isState = p => p.agency === 'STATE'; // state parks
  const isLand = p => p.agency && p.agency !== 'NPS' && p.agency !== 'PC' && p.agency !== 'EUNP' && p.agency !== 'WNP' && p.agency !== 'WHS' && p.agency !== 'FAME' && !isState(p); // forests, BLM, wilderness
  const isListed = p => (settings.showTrails || p.type !== 'Trail') && (settings.showRivers || p.type !== 'River')
    && (settings.showParkways || p.type !== 'Parkway') && (settings.showLands || !isLand(p)) && (settings.showState || !isState(p));
  // On the map and in searches: also hide weak matches when that setting is on.
  // Parks you marked (want to visit, visited) and the open park always show.
  let matchCache = null;
  // The full score (matchOf) or just the % (matchPct) for a park, or null when no preferences are set. Cached until anything changes.
  function matchOf(p) {
    if (!matchCache) {
      matchCache = new Map();
      matchCache.prefs = UserData.getPrefs();
      matchCache.on = Match.hasAny(matchCache.prefs, groups);
    }
    if (!matchCache.on) return null;
    if (!matchCache.has(p.id)) matchCache.set(p.id, Match.score(p, matchCache.prefs, groups));
    return matchCache.get(p.id);
  }
  function matchPct(p) {
    const m = matchOf(p);
    return m && m.pct;
  }
  function passesMatch(p) {
    if (!settings.minMatch || p.id === selectedId) return true;
    const mine = UserData.getPark(p.id);
    if (mine.visited || mine.want) return true;
    const pct = matchPct(p);
    return pct == null || pct >= settings.minMatch;
  }
  // "Must have" categories (Preferences): a park needs at least 3 of 10 in each one.
  const MUST_MIN = 3;
  const mustLevel = v => (typeof v === 'number' ? v : MUST_MIN); // older saves stored true
  const mustList = () => Object.keys(UserData.getPrefs().must || {}).filter(id => UserData.getPrefs().must[id]);
  let mustCache = null;
  function passesMust(p) {
    if (mustCache == null) mustCache = mustList();
    if (!mustCache.length || p.id === selectedId) return true;
    const mine = UserData.getPark(p.id);
    if (mine.visited || mine.want) return true;
    const must = UserData.getPrefs().must;
    return mustCache.every(id => ((p.tags || {})[id] || 0) >= mustLevel(must[id]));
  }
  // List filters apply to the map and searches too (the open park always shows). The countries left out
  // of the List keep their highlights on the map, and route results show whatever country they're in.
  const isShown = p => isListed(p) && passesMatch(p) && passesMust(p) && (p.id === selectedId
    || (passesOtherFilters(p) && (passesCountry(p) || isAbroadHighlight(p) || !!(routeIds && routeIds.has(p.id)))));
  // Route and "near" searches go by where you're driving: the List's usual US-only view doesn't limit them.
  const isSearchable = p => isListed(p) && passesMatch(p) && passesMust(p) && (p.id === selectedId
    || (passesOtherFilters(p) && (countryIsHome() || passesCountry(p))));
  // Highlights of the countries the List leaves out: parks you marked, the hand-picked famous places,
  // and the best matches. If the bar leaves too few (low sliders), it drops in steps of 5.
  const ABROAD_MIN_MATCH = 80, ABROAD_MIN_PARKS = 300;
  let abroadCutoff = ABROAD_MIN_MATCH; // worked out in updateDots
  function findAbroadCutoff() {
    const pcts = parks.filter(p => !passesCountry(p) && isListed(p)).map(matchPct);
    let cut = ABROAD_MIN_MATCH;
    while (cut > 0 && pcts.filter(x => x != null && x >= cut).length < ABROAD_MIN_PARKS) cut -= 5;
    return cut;
  }
  function isAbroadHighlight(p) {
    if (p.agency === 'FAME' || statusOf(p) !== 'none') return true;
    const pct = matchPct(p);
    // No preferences set: national parks and World Heritage Sites.
    return pct == null ? p.type === 'National Park' || p.agency === 'WHS' : pct >= abroadCutoff;
  }
  let outlineGroup = null;

  let selectedId = null;
  let lastParkTap = 0; // so a tap on a park isn't also read as a tap on the route
  let routeIds = null; // when a route search is showing, parks not near it are dimmed
  // Route results can leave out kinds of public land (a mountain drive crosses forest after forest).
  const ROUTE_KINDS = [['state', 'State parks'], ['forest', 'National forests'], ['wild', 'Wilderness'], ['other', 'Monuments & BLM']];
  const routeKindOf = p => isState(p) ? 'state' : !isLand(p) ? null : p.type === 'National Forest or Grassland' ? 'forest' : p.type === 'Wilderness' ? 'wild' : 'other';
  const routeKindOn = p => { const k = routeKindOf(p); return !k || (settings.routeKinds || {})[k] !== false; };
  const routeVisible = list => list.filter(x => routeKindOn(x.park));
  const shapes = new Map(); // parkId -> boundary geometry, for route distances

  function outlineStyle(p) {
    const base = baseOutlineStyle(p);
    if (routeIds && !routeIds.has(p.id)) return { ...base, opacity: 0.25, fillOpacity: 0.04 };
    if (p.id !== selectedId) {
      const k = matchFade(p);
      // Areas fade only a little, so every park's shape stays visible.
      return k === 1 ? base : { ...base, opacity: k < 0.5 ? 0.6 : 0.8, fillOpacity: base.fillOpacity * (k < 0.5 ? 0.55 : 0.8) };
    }
    return { ...base, weight: 4, fillOpacity: Math.min(0.6, base.fillOpacity + 0.2), dashArray: null };
  }

  function setSelected(id) {
    const prev = selectedId;
    selectedId = id;
    [prev, id].forEach(x => { if (x) refreshMarker(x); });
    if (prev !== id) updateKeyPoints();
    if (settings.minMatch) { updateDots(); applyTrailSetting(); }
  }

  function baseOutlineStyle(p) {
    const st = statusOf(p);
    if (st === 'again') {
      // Gold line here; a dashed blue line on top (againDashes) makes it alternate.
      return { opacity: 1, color: STATUS_COLORS.want, weight: 2.5, fillColor: 'url(#again-stripes)', fillOpacity: 0.45 };
    }
    const dark = document.documentElement.dataset.theme === 'dark';
    if (st === 'none' && isLand(p)) {
      // Forests, BLM land and wilderness: lighter, so they don't swamp the parks. Wilderness is dashed.
      const lc = dark ? '#8fb37a' : '#5e7f4c';
      const wild = p.type === 'Wilderness', forest = p.type === 'National Forest or Grassland';
      return { opacity: 1, color: lc, weight: forest ? 0.9 : 1.1, dashArray: wild ? '5 4' : null, fillColor: lc,
        fillOpacity: forest ? 0.05 : (dark ? 0.12 : 0.1) };
    }
    const c = st === 'none' && dark ? '#5fbf78' : STATUS_COLORS[st]; // brighter green on the dark map
    return { opacity: 1, color: c, weight: st === 'none' ? 1.2 : 2, fillColor: c, fillOpacity: st === 'none' ? (dark ? 0.22 : 0.18) : 0.3 };
  }

  // Weaker matches fade so the good fits stand out. Marked parks never fade.
  function matchFade(p) {
    if (statusOf(p) !== 'none') return 1;
    const pct = matchPct(p);
    if (pct == null || !settings.fadeBelow || pct >= settings.fadeBelow) return 1;
    return pct >= settings.fadeBelow - 25 ? 0.6 : 0.3; // a little short: half faded; far short: mostly faded
  }

  function dotStyle(p) {
    const style = { ...baseDotStyle(p), shape: shapeOf(p) };
    if (routeIds && !routeIds.has(p.id)) return { ...style, opacity: 0.3, fillOpacity: 0.25 };
    if (p.id !== selectedId) {
      const k = matchFade(p);
      return k === 1 ? style : { ...style, opacity: k, fillOpacity: style.fillOpacity * k };
    }
    return { ...style, radius: style.radius + 3, color: '#1d2420', weight: 2.5 };
  }

  // Dots shrink when zoomed out so the whole-country view isn't a wall of dots.
  // National parks stay a bit bigger so they stand out.
  function baseDotStyle(p) {
    const big = p.type === 'National Park';
    const z = map.getZoom();
    const radius = big ? (z <= 2 ? 2.4 : z === 3 ? 3 : z === 4 ? 3.7 : z === 5 ? 4.4 : 5.5)
      : z <= 4 ? 2.6 : z === 5 ? 3.4 : 4.5;
    const thin = z <= 5;
    const st = statusOf(p);
    if (st === 'again') {
      return { radius, opacity: 1, color: STATUS_COLORS.visited, weight: thin ? 2 : 3, fillColor: STATUS_COLORS.want, fillOpacity: 0.95 };
    }
    return { radius, opacity: 1, color: '#fff', weight: thin ? 1 : 1.5, fillColor: STATUS_COLORS[st], fillOpacity: big || !thin ? 0.95 : 0.85 };
  }

  function markerFor(p) {
    let m = markerById.get(p.id);
    if (!m) {
      m = new ShapeMarker([p.lat, p.lon], dotStyle(p))
        .bindTooltip(p.name)
        .on('click', () => { lastParkTap = Date.now(); openDetail(p.id); });
      m.parkId = p.id;
      markerById.set(p.id, m);
    }
    return m;
  }
  function keyPointFor(p, i) {
    const key = `${p.id}|${i}`;
    let layer = keyPointLayers.get(key);
    if (!layer) {
      const loc = p.locations[i];
      layer = L.circleMarker([loc.lat, loc.lon], {
        radius: 6, color: '#fff', weight: 1.5, fillColor: KIND_COLORS[loc.kind] || '#555', fillOpacity: 0.95,
      })
        .bindTooltip(`${loc.name} (${loc.kind}) · ${p.name}`)
        .on('click', () => { lastParkTap = Date.now(); openDetail(p.id, loc); });
      keyPointLayers.set(key, layer);
    }
    return layer;
  }
  // Marks, filters or settings changed: redo what's on the map.
  function renderMarkers() {
    restyleOutlines();
    updateDots(true);
    updateKeyPoints();
    queueLabels();
  }
  // Only what's on the map needs new colors: the rest gets them when it's added.
  function restyleDots() { markers.eachLayer(m => m.setStyle(dotStyle(parkById.get(m.parkId)))); }
  function restyleOutlines() {
    if (outlineGroup) outlineGroup.eachLayer(o => o.setStyle(outlineStyle(parkById.get(o.feature.properties.id))));
  }

  function refreshMarker(id) {
    const p = parkById.get(id);
    if (!p) return;
    const m = markerById.get(id);
    if (m) m.setStyle(dotStyle(p));
    const o = outlineLayers.get(id);
    if (o) o.setStyle(outlineStyle(p));
    updateAgainDash(p);
    queueDots();
  }
  // Which dots show can change with marks, selection and searches; recheck once per frame.
  let dotsQueued = false;
  function queueDots() {
    if (dotsQueued) return;
    dotsQueued = true;
    requestAnimationFrame(() => { dotsQueued = false; updateDots(); applyTrailSetting(); queueLabels(); });
  }

  // Blue dashes over the gold border of "visited, want to go back" parks.
  const againDashes = L.layerGroup().addTo(map);
  const dashById = new Map();
  function updateAgainDash(p) {
    const old = dashById.get(p.id);
    if (old) { againDashes.removeLayer(old); dashById.delete(p.id); }
    const o = outlineLayers.get(p.id);
    if (!o || statusOf(p) !== 'again' || !areaNow(p)) return;
    const weight = p.id === selectedId ? 4 : 2.5;
    const dash = L.geoJSON(o.feature, {
      style: { color: STATUS_COLORS.visited, weight, dashArray: '8 8', lineCap: 'butt', fill: false },
      interactive: false,
    });
    againDashes.addLayer(dash);
    dashById.set(p.id, dash);
  }

  // Zoomed out to the whole country: only national parks, parks you marked,
  // the open park and search results show (dots and areas).
  const FAR_ZOOM = 5;
  const keepWhenFar = p => p.type === 'National Park' || p.id === selectedId || statusOf(p) !== 'none'
    || !!(routeIds && routeIds.has(p.id));
  // Forests, BLM land, wilderness and state parks are many: all of them wait until zoom 7, unless
  // they're open, marked or in your route results.
  const LAND_ZOOM = 7;
  // One step further out (areas are already drawn there) the best matches of them show, a couple
  // per patch of map: all of them would bury the East, where 1,000 can fit on a phone screen.
  const LAND_BEST_ZOOM = 6;
  const PATCH_DEG = 1.5, PER_PATCH = 2, PATCH_MIN_MATCH = 50;
  let landBest = new Set(); // worked out in updateDots
  function findLandBest() {
    const z = map.getZoom(), best = new Set();
    if (z < LAND_BEST_ZOOM || z >= LAND_ZOOM) return best;
    const patches = new Map();
    parks.forEach(p => {
      if (!(isLand(p) || isState(p)) || p.lat == null || !isShown(p)) return;
      const pct = matchPct(p);
      if (pct != null && pct < PATCH_MIN_MATCH) return;
      // Patches are square on the map: the map stretches north-south away from the equator.
      const y = Math.log(Math.tan(Math.PI / 4 + p.lat * Math.PI / 360)) * 180 / Math.PI;
      const key = `${Math.floor(p.lon / PATCH_DEG)},${Math.floor(y / PATCH_DEG)}`;
      if (!patches.has(key)) patches.set(key, []);
      patches.get(key).push(p);
    });
    patches.forEach(list => list.sort((a, b) => (matchPct(b) || 0) - (matchPct(a) || 0) || (b.acres || 0) - (a.acres || 0))
      .slice(0, PER_PATCH).forEach(p => best.add(p.id)));
    return best;
  }
  const keepLand = p => p.id === selectedId || statusOf(p) !== 'none' || !!(routeIds && routeIds.has(p.id));
  // Further out than FAR_ZOOM, national parks need a good match too, or places packed with them
  // (Europe) turn into one blob: 90% for a continent or wider, 80% for a few countries.
  // If that leaves too few parks (low sliders, or a List filter), the bar drops in steps of 5.
  const CONTINENT_ZOOM = 4;
  const FAR_MIN_PARKS = 40;
  let farCutoff = 0; // worked out in updateDots
  function findFarCutoff() {
    const z = map.getZoom();
    if (z > FAR_ZOOM) return 0;
    const pcts = parks.filter(p => p.type === 'National Park' && isShown(p)).map(matchPct);
    let cut = z < CONTINENT_ZOOM ? 90 : 80;
    while (cut > 0 && pcts.filter(x => x == null || x >= cut).length < FAR_MIN_PARKS) cut -= 5;
    return cut;
  }
  const passesFar = p => {
    if (!farCutoff || keepLand(p)) return true; // open, marked and route parks always show
    const pct = matchPct(p);
    return pct == null || pct >= farCutoff;
  };
  const onMapNow = p => isShown(p) && (map.getZoom() > FAR_ZOOM || (keepWhenFar(p) && passesFar(p)))
    && (!(isLand(p) || isState(p)) || map.getZoom() >= LAND_ZOOM || landBest.has(p.id) || keepLand(p));
  // Areas (outlines) wait until you zoom in; far out, parks are just their markers.
  const boundsCache = new Map();
  function boundsOf(id) {
    if (!boundsCache.has(id)) boundsCache.set(id, outlineLayers.get(id).getBounds());
    return boundsCache.get(id);
  }
  function screenSize(id) {
    if (!outlineLayers.has(id)) return 0;
    const b = boundsOf(id);
    const ne = map.latLngToLayerPoint(b.getNorthEast()), sw = map.latLngToLayerPoint(b.getSouthWest());
    return Math.max(Math.abs(ne.x - sw.x), Math.abs(ne.y - sw.y));
  }
  // Areas: national parks once big enough on screen; other parks only when you tap one,
  // once zoomed in close, or always with the "Show all park areas" setting.
  const CLOSE_ZOOM = 9;
  const areaNow = p => onMapNow(p) && (p.id === selectedId
    || (map.getZoom() >= AREA_ZOOM && screenSize(p.id) >= AREA_FROM_PX
      && (p.type === 'National Park' || settings.allAreas || map.getZoom() >= CLOSE_ZOOM)));

  // Every park in view keeps its marker so you can tell its kind at a glance.
  // restyle: also redo the looks of markers already on the map.
  // moved: the map only moved, so which parks qualify is the same as before.
  function updateDots(restyle, moved) {
    if (!moved) { abroadCutoff = findAbroadCutoff(); farCutoff = findFarCutoff(); landBest = findLandBest(); }
    const area = drawArea();
    parks.forEach(p => {
      if (p.lat == null || p.lon == null) return;
      if (area.contains([p.lat, p.lon]) && onMapNow(p)) {
        const m = markerFor(p), on = markers.hasLayer(m);
        if (!on || restyle) m.setStyle(dotStyle(p));
        if (!on) markers.addLayer(m);
      } else {
        const m = markerById.get(p.id);
        if (m) markers.removeLayer(m);
      }
    });
  }

  // ----- Park names on the map once zoomed in (national parks first, the rest closer in) -----
  map.createPane('labels').style.zIndex = 450; // above areas, below markers
  map.getPane('labels').style.pointerEvents = 'none';
  const labelLayer = L.layerGroup().addTo(map);
  const labelById = new Map();
  const NP_LABEL_ZOOM = 7, LABEL_ZOOM = 9, MAX_LABELS = 70;
  function updateLabels() {
    const z = map.getZoom();
    const view = map.getBounds().pad(0.1);
    const want = [];
    markerById.forEach((m, id) => {
      const p = parkById.get(id);
      if (!markers.hasLayer(m) || !view.contains(m.getLatLng())) return;
      const np = p.type === 'National Park';
      if (z >= LABEL_ZOOM || (np && z >= NP_LABEL_ZOOM)) want.push(p);
    });
    // Too many in view: national parks keep their names.
    const keep = new Set((want.length > MAX_LABELS ? want.filter(p => p.type === 'National Park') : want).slice(0, MAX_LABELS).map(p => p.id));
    labelById.forEach((lab, id) => { if (!keep.has(id)) { labelLayer.removeLayer(lab); labelById.delete(id); } });
    keep.forEach(id => {
      if (labelById.has(id)) return;
      const p = parkById.get(id);
      const lab = L.marker([p.lat, p.lon], {
        pane: 'labels', interactive: false, keyboard: false,
        icon: L.divIcon({ className: `park-label${p.type === 'National Park' ? ' np' : ''}`, html: el('span', { text: p.name }), iconSize: null, iconAnchor: [0, 0] }),
      });
      labelLayer.addLayer(lab);
      labelById.set(id, lab);
    });
  }
  let labelTimer = null;
  const queueLabels = () => { clearTimeout(labelTimer); labelTimer = setTimeout(updateLabels, 120); };
  map.on('moveend zoomend', queueLabels);

  // ----- Searching for trails and landmarks: "Half Dome" finds Yosemite -----
  // "Haleakalā" and "haleakala", "Angel's" and "angels" read the same.
  const plainCache = new Map();
  function plainText(t) {
    if (!plainCache.has(t)) {
      if (plainCache.size > 60000) plainCache.clear();
      plainCache.set(t, (t || '').normalize('NFD').replace(/[\u0300-\u036f'’ʻ.]/g, '').toLowerCase().replace(/[^\p{L}\p{N}]+/gu, ' ').trim());
    }
    return plainCache.get(t);
  }
  let featureNames = null; // parkId -> [{ name, kind, plain }], built on the first search
  let trailNames = {};
  function loadFeatureNames() {
    if (loadFeatureNames.started) return;
    loadFeatureNames.started = true;
    Promise.all([getJson('data/trail_names.json'), extrasReady]).then(([names]) => {
      trailNames = names;
      featureNames = null; featureSearch = { q: null, hits: new Map() };
      loadFeatureNames.then.forEach(fn => fn());
    });
  }
  loadFeatureNames.then = []; // what to redo once the names are in
  function buildFeatureNames() {
    featureNames = new Map();
    parks.forEach(p => {
      const x = extras[p.id] || {}, seen = new Set(), list = [];
      const add = (name, kind) => {
        const plain = plainText(name);
        if (!plain || seen.has(plain)) return;
        seen.add(plain); list.push({ name, kind, plain });
      };
      (x.signature || []).forEach(h => add(h.name, 'hike'));
      (p.locations || []).forEach(l => add(l.name, (l.kind || '').toLowerCase()));
      (x.hikes || []).forEach(h => add(h.name, 'hike'));
      ((x.trails || {}).list || []).forEach(t => add(t.name, 'trail'));
      (trailNames[p.id] || []).forEach(t => add(t, 'trail'));
      if (list.length) featureNames.set(p.id, list);
    });
  }
  // Parks with a trail or landmark matching the search: id -> { name, kind, rank }.
  // Everyday words ("lake", "trail") match hundreds of parks, so those searches stay names-only.
  const MAX_FEATURE_PARKS = 250;
  let featureSearch = { q: null, hits: new Map() };
  function featureHits(q) {
    if (q.length < 4) return new Map();
    loadFeatureNames();
    if (featureSearch.q === q) return featureSearch.hits;
    if (!featureNames) buildFeatureNames();
    const hits = new Map();
    featureNames.forEach((list, id) => {
      let best = null;
      list.forEach(x => {
        const at = ` ${x.plain}`.indexOf(` ${q}`); // from the start of a word
        if (at < 0) return;
        const rank = x.plain === q ? 3 : at === 0 ? 2 : 1;
        if (!best || rank > best.rank) best = { name: x.name, kind: x.kind, rank };
      });
      if (best) hits.set(id, best);
    });
    featureSearch = { q, hits: hits.size > MAX_FEATURE_PARKS ? new Map() : hits };
    return featureSearch.hits;
  }
  const nameText = new Map(); // park -> its name, kind and states, ready to search
  const nameHit = (p, q) => {
    if (!nameText.has(p)) nameText.set(p, plainText(`${p.name} ${p.designation} ${(p.states || []).map(s => STATE_NAMES[s] || s).join(' ')}`));
    return nameText.get(p).includes(q);
  };

  // ----- Find a park by name, from the map -----
  const finder = L.control({ position: 'topleft' });
  finder.onAdd = () => {
    const box = el('div', { class: 'find-park leaflet-bar' });
    const input = el('input', { type: 'search', placeholder: 'Find a park', 'aria-label': 'Find a park', autocomplete: 'off' });
    const list = el('ul', { role: 'listbox' });
    const go = p => {
      box.classList.remove('open'); input.value = ''; list.replaceChildren(); input.blur();
      openDetail(p.id);
      showParkOnMap(p);
    };
    const btn = el('button', { type: 'button', 'aria-label': 'Find a park', text: '🔍', onclick: () => {
      const open = box.classList.toggle('open');
      if (open) setTimeout(() => input.focus(), 0); else { input.value = ''; list.replaceChildren(); }
    } });
    input.addEventListener('input', () => {
      showHits();
    });
    const showHits = () => {
      const q = plainText(input.value);
      if (q.length < 2) { list.replaceChildren(); return; }
      const starts = p => plainText(p.name).startsWith(q);
      const byName = parks.filter(p => isListed(p) && plainText(p.name).includes(q))
        .sort((a, b) => (starts(b) - starts(a)) || (b.type === 'National Park') - (a.type === 'National Park') || a.name.localeCompare(b.name))
        .slice(0, 8);
      // Then parks with a trail or landmark by that name.
      const features = featureHits(q);
      const byFeature = parks.filter(p => features.has(p.id) && isListed(p) && !byName.includes(p))
        .sort((a, b) => features.get(b.id).rank - features.get(a.id).rank || (b.type === 'National Park') - (a.type === 'National Park'))
        .slice(0, 8 - byName.length);
      const hits = [...byName, ...byFeature];
      list.replaceChildren(...(hits.length ? hits.map(p => el('li', { role: 'option', onclick: () => go(p) },
        [p.name, el('small', { text: byName.includes(p) ? (p.states || []).join(', ') : features.get(p.id).name })])) : [el('li', { class: 'muted', text: 'No parks found' })]));
    };
    loadFeatureNames.then.push(() => { if (box.classList.contains('open') && input.value) showHits(); });
    input.addEventListener('keydown', e => {
      if (e.key === 'Enter') { const first = list.querySelector('li[role=option]'); if (first) first.click(); }
      if (e.key === 'Escape') btn.click();
    });
    box.append(btn, input, list);
    L.DomEvent.disableClickPropagation(box);
    L.DomEvent.disableScrollPropagation(box);
    return box;
  };
  finder.addTo(map);

  function updateKeyPoints() {
    const z = map.getZoom(), want = new Set();
    if (z >= KEY_POINT_SELECTED_ZOOM) {
      const area = drawArea();
      (z >= KEY_POINT_ZOOM ? parks : [parkById.get(selectedId)]).forEach(p => {
        if (!p || !p.locations || !p.locations.length || !isShown(p)) return;
        p.locations.forEach((loc, i) => {
          if (loc.lat != null && loc.lon != null && area.contains([loc.lat, loc.lon])) want.add(keyPointFor(p, i));
        });
      });
    }
    keyPointLayers.forEach(layer => {
      if (want.has(layer)) { if (!layer._map) layer.addTo(map); } else if (layer._map) layer.remove();
    });
  }
  let drawnZoom = null;
  map.on('moveend', () => {
    const moved = drawnZoom === map.getZoom();
    drawnZoom = map.getZoom();
    updateDots(!moved, moved);
    updateKeyPoints();
    applyTrailSetting();
  });

  // Park outlines come in sets. The US ones load with the app; Canada's and Europe's (and any
  // later ones) load the first time the map, a route or an open park reaches them, so the app
  // doesn't download outlines for places you aren't looking at.
  const OUTLINE_SETS = [
    { url: 'data/canada_boundaries.geojson', box: [[41, -141.5], [84, -52]] },
    { url: 'data/europe_boundaries.geojson', box: [[27, -32], [82, 45]] },
    // World Heritage sites are all over the world: only once you've zoomed in to a region.
    { url: 'data/heritage_boundaries.geojson', box: [[-85, -180], [85, 180]], minZoom: 5 },
    { url: 'data/world_boundaries.geojson', box: [[-85, -180], [85, 180]], minZoom: 5 },
  ];
  const outlineOpts = {
    style: feature => {
      const p = parkById.get(feature.properties.id);
      return p ? outlineStyle(p) : {};
    },
    onEachFeature: (feature, layer) => {
      const p = parkById.get(feature.properties.id);
      if (!p) return;
      outlineLayers.set(p.id, layer);
      shapes.set(p.id, feature.geometry);
      layer.bindTooltip(p.name, { sticky: true });
      layer.on('click', () => { lastParkTap = Date.now(); openDetail(p.id); });
    },
  };
  // Makes the areas; applyTrailSetting puts the ones in view on the map.
  function addOutlines(geo) {
    L.geoJSON(geo, outlineOpts);
    if (!outlineGroup) outlineGroup = L.featureGroup().addTo(outlines);
    applyTrailSetting();
  }
  function loadOutlineSet(set) {
    if (!set.loading) {
      set.loading = fetch(set.url, { cache: 'no-cache' }).then(r => (r.ok ? r.json() : null)).catch(() => null)
        .then(geo => {
          if (!geo || !geo.features || !outlineGroup) { set.loading = null; return; }
          addOutlines(geo);
        });
    }
    return set.loading;
  }
  // Every set that overlaps these bounds (a Leaflet LatLngBounds), loaded.
  function outlinesFor(bounds) {
    if (!outlineGroup || !bounds) return Promise.resolve();
    return Promise.all(OUTLINE_SETS.filter(st => bounds.intersects(L.latLngBounds(st.box))).map(loadOutlineSet));
  }
  // From the map: only once you're zoomed in that far, or looking at the place itself
  // (the whole-US view touches southern Canada but shouldn't load all of it).
  function outlinesForMap() {
    const b = map.getBounds(), c = map.getCenter();
    if (!outlineGroup) return;
    OUTLINE_SETS.filter(st => b.intersects(L.latLngBounds(st.box)) &&
      (st.minZoom ? map.getZoom() >= st.minZoom : map.getZoom() >= 6 || L.latLngBounds(st.box).contains(c))).forEach(loadOutlineSet);
  }
  const outlinesForCoords = coords => (coords && coords.length ? outlinesFor(L.latLngBounds(coords)).catch(() => {}) : Promise.resolve());
  map.on('moveend', outlinesForMap);

  async function loadOutlines() {
    try {
      if (outlineGroup) return; // already loaded
      const landsP = fetch('data/lands_boundaries.geojson', { cache: 'no-cache' })
        .then(r => (r.ok ? r.json() : null)).catch(() => null);
      const stateP = fetch('data/state_boundaries.geojson', { cache: 'no-cache' })
        .then(r => (r.ok ? r.json() : null)).catch(() => null);
      const res = await fetch('data/boundaries.geojson', { cache: 'no-cache' });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const geo = await res.json();
      const lands = await landsP;
      const state = await stateP;
      // Forests and other lands first, so park areas sit on top of them.
      if (lands && lands.features) geo.features = [...lands.features, ...geo.features];
      if (state && state.features) geo.features = [...geo.features, ...state.features];
      addOutlines(geo);
      addStripePattern();
      outlinesForMap();
    } catch (err) {
      console.error('Could not load park outlines', err);
      // Say so on the map (instead of failing quietly) and offer a retry.
      outlineTries += 1;
      if (outlineTries < 3) { setTimeout(loadOutlines, 3000); return; }
      const note = el('div', { class: 'filter-note' }, [
        el('span', { text: 'Park areas didn\'t load' }),
        el('button', { type: 'button', class: 'link-button', text: 'Try again', onclick: () => { note.remove(); outlineTries = 0; loadOutlines(); } }),
      ]);
      note.style.bottom = '62px';
      document.querySelector('.map-box').append(note);
    }
  }
  let outlineTries = 0;

  // Put the areas in view on the map and take the others off.
  function applyTrailSetting() {
    if (!outlineGroup) return;
    const area = drawArea();
    let added = false;
    outlineLayers.forEach((layer, id) => {
      const p = parkById.get(id), on = outlineGroup.hasLayer(layer);
      if (area.intersects(boundsOf(id)) && areaNow(p)) {
        if (!on) { layer.setStyle(outlineStyle(p)); outlineGroup.addLayer(layer); added = true; }
        if (!on || dashById.has(id) !== (statusOf(p) === 'again')) updateAgainDash(p);
      } else if (on) {
        outlineGroup.removeLayer(layer);
        const dash = dashById.get(id);
        if (dash) { againDashes.removeLayer(dash); dashById.delete(id); }
      }
    });
    if (!added) return;
    // Same stacking wherever you've been on the map: forests at the bottom, then parks, then markers.
    dashById.forEach(dash => dash.bringToBack());
    [...outlineLayers.values()].reverse().forEach(layer => { if (outlineGroup.hasLayer(layer)) layer.bringToBack(); });
  }

  function showParkOnMap(p) {
    showView('map');
    if (isPhone() && detail.classList.contains('open')) setSheet('peek');
    const outline = outlineLayers.get(p.id);
    setTimeout(() => {
      if (outline) map.fitBounds(outline.getBounds(), { ...fitPad(30), maxZoom: 11 });
      // Outline not loaded yet (Canada, Europe): fit its box; moving there loads it.
      else if (p.bbox && p.hasBoundary !== false) map.fitBounds([[p.bbox[1], p.bbox[0]], [p.bbox[3], p.bbox[2]]], { ...fitPad(30), maxZoom: 11 });
      else if (p.lat != null) map.setView([p.lat, p.lon], 10);
    }, 50);
  }

  function showLocationOnMap(p, i) {
    const loc = p.locations[i];
    showView('map');
    setTimeout(() => {
      map.setView([loc.lat, loc.lon], 13);
      const layer = keyPointFor(p, i);
      setTimeout(() => { if (!layer._map) layer.addTo(map); layer.openTooltip(); }, 300);
    }, 50);
  }

  // ----- Park detail panel -----
  const detail = document.getElementById('detail');
  const detailBody = document.getElementById('detail-body');
  document.getElementById('detail-close').addEventListener('click', closeDetail);
  document.addEventListener('keydown', e => { if (e.key === 'Escape') closeDetail(); });

  // On phones the panel is a bottom sheet: "peek" shows the top part with the map above,
  // "full" covers most of the screen. Drag or tap the handle to switch.
  const isPhone = () => window.matchMedia('(max-width: 640px)').matches;
  function setPanelOpen(open, size) {
    detail.classList.toggle('open', open);
    detail.classList.remove('peek', 'min');
    if (open && (size === 'peek' || size === 'min')) detail.classList.add(size);
    detail.setAttribute('aria-hidden', open ? 'false' : 'true');
    document.body.classList.toggle('panel-open', open);
    setTimeout(() => map.invalidateSize(), 220);
  }

  function closeDetail() {
    // On a phone with search results, shrink to the title bar instead of hiding them.
    if (isPhone() && routeResults && detail.classList.contains('open')) {
      if (!detail.classList.contains('min')) { showRouteResults(); setSheet('min'); }
      return;
    }
    setSelected(null);
    setPanelOpen(false);
  }

  // Bottom sheet on phones: follows your finger and settles at the closest of three
  // heights (just the title bar, about half, or nearly full screen).
  const sheetTitle = el('span', { class: 'sheet-title' });
  const sheetHandle = el('div', { class: 'sheet-handle', 'aria-hidden': 'true' });
  document.querySelector('.detail-head').prepend(sheetHandle, sheetTitle);
  const SHEET_MIN_PX = 64;
  function setSheet(size) {
    detail.classList.remove('peek', 'min');
    if (size === 'peek' || size === 'min') detail.classList.add(size);
  }
  function sheetOffsets() {
    const h = detail.offsetHeight;
    return { full: 0, peek: Math.max(0, h - window.innerHeight * 0.42), min: h - SHEET_MIN_PX };
  }
  (function dragSheet() {
    // Drag from anywhere on the sheet. On the content, a drag moves the sheet unless the
    // sheet is fully open and you're scrolling the content (then it scrolls as normal,
    // and pulling down at the very top moves the sheet down).
    let startX = 0, startY = null, originY = 0, startOff = 0, lastY = 0, lastT = 0, speed = 0, moved = false, mode = null, fromHead = false;
    const sizeNow = () => detail.classList.contains('min') ? 'min' : detail.classList.contains('peek') ? 'peek' : 'full';
    detail.addEventListener('touchstart', e => {
      if (!isPhone() || !detail.classList.contains('open') || e.target.closest('button, a, input, textarea, select, label, .month-table')) return;
      startOff = sheetOffsets()[sizeNow()];
      startY = originY = lastY = e.touches[0].clientY; startX = e.touches[0].clientX; lastT = performance.now(); speed = 0; moved = false; mode = null;
      fromHead = !!e.target.closest('.detail-head');
    }, { passive: true });
    detail.addEventListener('touchmove', e => {
      if (startY == null) return;
      const y = e.touches[0].clientY, dy = y - startY, now = performance.now();
      if (mode === null) {
        const dx = e.touches[0].clientX - startX;
        if (Math.abs(dy) < 6 && Math.abs(dx) < 6) return;
        if (Math.abs(dx) > Math.abs(dy) && e.target.closest('.photo-strip')) { mode = 'side'; return; }
        if (Math.abs(dy) < 6) return;
        const atTop = detailBody.scrollTop <= 0;
        mode = fromHead || sizeNow() !== 'full' || (dy > 0 && atTop) ? 'drag' : 'scroll';
        if (mode === 'drag') detail.style.transition = 'none';
      }
      if (mode !== 'drag') return;
      speed = (y - lastY) / Math.max(1, now - lastT); lastY = y; lastT = now; moved = true;
      const off = Math.min(sheetOffsets().min, Math.max(0, startOff + dy));
      detail.style.transform = `translateY(${off}px)`;
      e.preventDefault();
    }, { passive: false });
    detail.addEventListener('touchend', () => {
      if (startY == null) return;
      const wasDrag = mode === 'drag';
      startY = null;
      if (!wasDrag) {
        if (fromHead && mode === null) setSheet(sizeNow() === 'min' ? 'peek' : sizeNow() === 'peek' ? 'full' : 'peek');
        return;
      }
      const offs = sheetOffsets();
      const now = Math.min(offs.min, Math.max(0, startOff + (lastY - originY) + speed * 180)); // a flick carries further
      const pick = Object.entries(offs).sort((x, y) => Math.abs(x[1] - now) - Math.abs(y[1] - now))[0][0];
      detail.style.transition = ''; detail.style.transform = '';
      setSheet(pick);
    });
  })();

  // Leave room for the bottom sheet when zooming the map on a phone.
  function fitPad(base) {
    return isPhone()
      ? { paddingTopLeft: [base, base], paddingBottomRight: [base, Math.round(window.innerHeight * 0.42) + base] }
      : { padding: [base, base] };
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
          const main = p.tags[c.id];
          const subs = c.subs.filter(s => (p.subs || {})[s.id]);
          const row = scoreBar(c.name, main, 'main');
          if (!subs.length) { box.appendChild(row); return; }
          const details = el('details', { class: 'sub-details' }, [el('summary', {}, row)]);
          subs.sort((a, b) => p.subs[b.id] - p.subs[a.id])
            .forEach(s => details.appendChild(scoreBar(s.name, p.subs[s.id], 'sub')));
          box.appendChild(details);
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
    const dates = el('div', { class: 'visit-dates' });
    const showDates = () => {
      const list = UserData.getPark(p.id).visitDates || [];
      dates.hidden = !visited.checked;
      const set = next => { save({ visitDates: [...new Set(next.filter(Boolean))].sort() }); showDates(); };
      const add = el('input', { type: 'date', max: localDay(), 'aria-label': 'Date you visited' });
      // "change" fires on every wheel turn on a phone: take the date once the picker closes.
      const take = () => { if (add.value && add.value <= localDay()) set([...list, add.value]); };
      add.addEventListener('blur', take);
      add.addEventListener('keydown', e => { if (e.key === 'Enter') add.blur(); });
      dates.replaceChildren(
        ...list.map(d => el('span', { class: 'date-chip' }, [
          new Date(`${d}T12:00`).toLocaleDateString([], { year: 'numeric', month: 'short', day: 'numeric' }),
          el('button', { type: 'button', 'aria-label': 'Remove this date', text: '✕', onclick: () => set(list.filter(x => x !== d)) }),
        ])),
        el('label', { class: 'small date-add' }, [list.length ? 'Another visit:' : 'When? (optional)', add]));
    };
    visited.addEventListener('change', () => { save({ visited: visited.checked }); showDates(); });
    showDates();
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
      dates,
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
      photoBlock(p),
      el('div', { class: 'park-head' }, [
        el('div', {}, [el('h2', { text: p.name }), el('p', { class: 'muted small', text: metaLine(p) })]),
        matchBadge(p),
      ]),
      matchSection(p),
      trackingSection(p),
      p.summary ? el('p', { class: 'summary', text: p.summary }) : null,
      p.summarySource ? el('p', { class: 'muted small', text: `Description: ${p.summarySource}` }) : null,
      heritageNote(p),
      el('div', { class: 'buttons' }, [
        el('button', { type: 'button', class: 'primary', onclick: () => showParkOnMap(p), text: 'Show on map' }),
        routeResults && routeResults.points ? (isStop(p.id)
          ? el('button', { type: 'button', class: 'button', text: 'Remove from trip',
            onclick: () => removeStop(routeResults.points.findIndex(pt => pt.parkId === p.id)) })
          : el('button', { type: 'button', class: 'button', text: '+ Add to trip', onclick: () => addParkToTrip(p.id) })) : null,
        safeLink(p.url, p.agency === 'WHS' ? (p.url === p.whs ? 'UNESCO page' : 'Wikipedia')
          : p.agency === 'STATE' || p.agency === 'PC' || p.agency === 'EUNP' || p.agency === 'WNP' || p.agency === 'FAME' ? 'Wikipedia' : 'Official website'),
        p.agency === 'WHS' && p.whs !== p.url ? safeLink(p.whs, 'UNESCO page') : null,
        safeLink(p.recUrl, 'Recreation.gov'),
      ].filter(Boolean)),
      visitSection(p),
      el('section', {}, [el('h3', { text: 'What it offers' }),
        el('p', { class: 'muted small offers-note', text: "Scores from 0 to 10, based on the park's terrain, description, activities "
          + "and known places. Tap a category for details: the lines under it are specific features, so they don't add up to it." }),
        tagsSection(p)]),
      locationsSection(p),
    ].filter(Boolean));
    if (routeResults) {
      detailBody.prepend(el('button', { type: 'button', class: 'link-button back-link', text: routeResults.mode === 'near' ? `← Back to parks near ${routeResults.label}` : '← Back to parks along your route',
        onclick: () => showRouteResults() }));
    }
    sheetTitle.textContent = p.name;
    setSelected(p.id);
    setPanelOpen(true, isPhone() && document.getElementById('view-map').classList.contains('active') && !routeResults ? 'peek' : 'full');
    detailBody.scrollTop = 0;
  }

  // UNESCO World Heritage: the sites themselves, and parks already in the app that are one (or part of one).
  let heritageOf = {};
  function heritageNote(p) {
    const h = p.agency === 'WHS' ? { name: p.name, url: p.whs } : heritageOf[p.id];
    if (!h) return null;
    const what = p.agency === 'WHS' || h.name === p.name ? 'A UNESCO World Heritage Site' : `Part of the UNESCO World Heritage Site “${h.name}”`;
    return el('p', { class: 'whs-note' }, [
      el('span', { class: 'whs-badge', text: 'UNESCO' }), ` ${what}`,
      p.danger ? el('span', { class: 'whs-danger', text: ' · on the list of sites in danger' }) : null,
      p.agency === 'WHS' || !safeLink(h.url, '') ? null : el('span', {}, [' · ', safeLink(h.url, 'UNESCO page')]),
    ].filter(Boolean));
  }

  // ----- Park photos (from the park service) -----
  let photos = null;
  const getJson = url => fetch(url).then(r => (r.ok ? r.json() : {})).catch(() => ({}));
  const photosReady = Promise.all([getJson('data/photos.json'), getJson('data/lands_photos.json'), getJson('data/state_photos.json'), getJson('data/canada_photos.json'), getJson('data/europe_photos.json'), getJson('data/heritage_photos.json'), getJson('data/world_photos.json')])
    .then(([a, b, c, d, e, h, w]) => { photos = { ...w, ...h, ...e, ...d, ...c, ...b, ...a }; });

  // Photos sit in a strip you swipe through (phone) or step with arrows (computer).
  function photoBlock(p) {
    const fig = el('figure', { class: 'park-photo' });
    const fill = () => {
      const list = (photos && photos[p.id]) || [];
      if (!list.length) { fig.remove(); return; }
      const strip = el('div', { class: 'photo-strip' }, list.map((ph, i) => {
        const img = el('img', { alt: ph.t || p.name, decoding: 'async', loading: i ? 'lazy' : 'eager',
          src: `${ph.u}?maxwidth=900&autorotate=false` });
        img.addEventListener('error', () => { if (img.src !== ph.u) img.src = ph.u; }, { once: true }); // fall back to the full-size file
        return img;
      }));
      const count = el('span', { class: 'photo-count' });
      const cap = el('figcaption', { class: 'muted small' });
      let cur = -1;
      const showInfo = i => {
        if (i === cur) return;
        cur = i;
        const ph = list[i];
        count.textContent = list.length > 1 ? `${i + 1} / ${list.length}` : '';
        cap.textContent = [ph.t, ph.c ? `Photo: ${ph.c}` : ''].filter(Boolean).join(' · ');
      };
      strip.addEventListener('scroll', () => {
        showInfo(Math.max(0, Math.min(list.length - 1, Math.round(strip.scrollLeft / Math.max(1, strip.clientWidth)))));
      }, { passive: true });
      const go = step => strip.scrollTo({ left: (cur + step) * strip.clientWidth, behavior: 'smooth' });
      const kids = [strip, count];
      if (list.length > 1) {
        kids.push(el('button', { type: 'button', class: 'photo-arrow prev', 'aria-label': 'Previous photo', text: '‹',
          onclick: () => go(cur === 0 ? list.length - 1 : -1) }));
        kids.push(el('button', { type: 'button', class: 'photo-arrow next', 'aria-label': 'Next photo', text: '›',
          onclick: () => go(cur === list.length - 1 ? -(list.length - 1) : 1) }));
      }
      showInfo(0);
      fig.replaceChildren(el('div', { class: 'photo-frame' }, kids), cap);
    };
    if (photos) fill(); else photosReady.then(fill);
    return fig;
  }

  // ----- When to go and getting there -----
  let extras = {};
  const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];

  let extrasReady = null;
  // Airports and weather stations are stored once, with parks pointing at them (see build_extras_us.py).
  function unpackExtras(d) {
    const out = {};
    Object.entries(d.parks || {}).forEach(([id, e]) => {
      const x = out[id] = { airports: (e.a || []).map(([code, miles]) => {
        const [name, city, size] = d.airports[code];
        return { code, name, city, size, miles };
      }) };
      if (!e.c) return;
      const st = d.stations[e.c[0]];
      x.climate = { ...st, miles: e.c[1] };
      if (e.t) Object.assign(x.climate, { hi: st.hi.map(v => v + e.t), lo: st.lo.map(v => v + e.t), shiftedFt: e.e });
      x.monthScores = e.s || st.monthScores;
      x.bestMonths = e.b || st.bestMonths;
    });
    return out;
  }
  async function loadExtras() {
    try {
      const caP = fetch('data/canada_extras.json').then(r => (r.ok ? r.json() : {})).catch(() => ({}));
      const euP = fetch('data/europe_extras.json').then(r => (r.ok ? r.json() : {})).catch(() => ({}));
      const worldP = fetch('data/world_extras.json').then(r => (r.ok ? r.json() : {})).catch(() => ({}));
      const whsP = fetch('data/heritage_extras.json').then(r => (r.ok ? r.json() : {})).catch(() => ({}));
      const usP = getJson('data/us_extras.json');
      const res = await fetch('data/extras.json');
      if (res.ok) extras = (await res.json()).parks || {};
      Object.assign(extras, (await caP).parks || {}); // Canada's parks (Environment Canada weather)
      Object.assign(extras, (await euP).parks || {}); // Europe's national parks
      Object.assign(extras, (await whsP).parks || {});
      Object.assign(extras, (await worldP).parks || {}); // the rest of the world's parks and World Heritage sites
      Object.assign(extras, unpackExtras(await usP)); // US state parks, forests and wilderness
    } catch (err) { console.warn('No extras', err); }
  }

  // [4,5,6,10] -> "April to June, and October"; handles Dec-Jan wrap.
  function monthRanges(months) {
    if (!months || !months.length) return '';
    if (months.length === 12) return 'any time of year';
    const set = new Set(months);
    let start = 1;
    while (set.has(start) && set.has(((start + 10) % 12) + 1)) start = (start % 12) + 1;
    const runs = [];
    for (let i = 0; i < 12; i++) {
      const m = ((start - 1 + i) % 12) + 1;
      if (!set.has(m)) continue;
      const last = runs[runs.length - 1];
      if (last && last[1] % 12 + 1 === m) last[1] = m; else runs.push([m, m]);
    }
    const words = runs.flatMap(([a, b]) => a === b ? [MONTHS[a - 1]] : (a % 12) + 1 === b ? [MONTHS[a - 1], MONTHS[b - 1]] : [`${MONTHS[a - 1]} to ${MONTHS[b - 1]}`]);
    return words.length > 1 ? `${words.slice(0, -1).join(', ')} and ${words[words.length - 1]}` : words[0];
  }

  function signatureBlock(x) {
    const list = x.signature || [];
    if (!list.length) return [];
    const kindWord = k => ({ 'round-trip': 'round trip', loop: 'loop', 'one-way': 'one way' }[k] || '');
    const hrs = h => h < 1 ? 'under an hour' : `about ${h % 1 ? h.toFixed(1) : h} hr`;
    return [
      el('h3', { text: 'Signature hikes' }),
      el('ul', { class: 'hike-list' }, list.map(h => el('li', {}, [
        el('span', { class: 'hike-name' }, [el('span', { text: h.name }),
          h.level ? el('span', { class: `level level-${h.level.toLowerCase().replace(' ', '-')}`, text: h.level }) : null]),
        h.miles ? el('span', { class: 'muted small', text: `${h.miles} mi ${kindWord(h.kind)} · ${h.gain.toLocaleString()} ft climb · ${hrs(h.hours)}` }) : null,
      ]))),
      el('p', { class: 'muted small', text: 'Difficulty and time are estimates from distance and climb (2 mph plus an hour per 2,000 ft). Check the park website for permits and closures.' }),
    ];
  }

  function officialTrailsBlock(x) {
    const t = x.trails;
    if (!t || !t.list.length) return [];
    const hrs = h => h < 1 ? 'under an hour' : `about ${h % 1 ? h.toFixed(1) : h} hr`;
    return [
      el('h3', { text: 'Official trails' }),
      el('p', { class: 'muted small', text: `${t.count} named trails, about ${t.miles.toLocaleString()} miles of trail in all. The longest:` }),
      el('ul', { class: 'hike-list' }, t.list.map(r => el('li', {}, [
        el('span', { class: 'hike-name' }, [el('span', { text: r.name }),
          r.level ? el('span', { class: `level level-${r.level.toLowerCase().replace(' ', '-')}`, text: r.level }) : null]),
        el('span', { class: 'muted small', text: [`${r.miles} mi one way`, r.climb != null ? `${r.climb.toLocaleString()} ft climb` : null, r.hours != null ? hrs(r.hours) : null].filter(Boolean).join(' · ') }),
      ]))),
      el('p', { class: 'muted small', text: 'From the park service trail map. Lengths are one way, end to end; climb is the uphill direction, measured from elevation data, so treat it as approximate.' }),
    ];
  }

  function hikesBlock(p, x) {
    // Only show hikes when the park service gives distances for at least two of them.
    const hikes = (x.hikes || []).filter(h => h.miles);
    if (hikes.length < 2) {
      if (x.signature || p.agency !== 'NPS') return []; // only the park service lists hikes
      return (p.tags || {}).hiking >= 3 || (x.hikes || []).length
        ? [el('h3', { text: 'Hikes' }), el('p', { class: 'muted small', text: 'Limited trail info: the park service doesn\'t list hike distances for this park. Check the official website for trails.' })]
        : [];
    }
    const kindWord = k => ({ 'round-trip': 'round trip', roundtrip: 'round trip', loop: 'loop', 'one-way': 'one way', 'out-and-back': 'out and back' }[k] || '');
    return [
      el('h3', { text: x.signature ? 'More hikes from the park service' : 'Hikes' }),
      el('p', { class: 'muted small', text: x.hikeCount > hikes.length
        ? `The park service lists ${x.hikeCount} hikes here. The longest ones with a stated distance:` : 'Hikes the park service lists here, longest first:' }),
      el('ul', { class: 'hike-list' }, hikes.map(h => el('li', {}, [
        h.url && /^https:\/\//.test(h.url) ? el('a', { href: h.url, target: '_blank', rel: 'noopener', text: h.name }) : el('span', { text: h.name }),
        el('span', { class: 'muted small', text: [h.miles ? `${h.miles} mi${kindWord(h.kind) ? ` ${kindWord(h.kind)}` : ''}` : null, h.time].filter(Boolean).join(' · ') || 'Distance not listed' }),
      ]))),
    ];
  }

  function visitSection(p) {
    const x = extras[p.id];
    if (!x) return null;
    const c = x.climate, v = x.visits, scores = x.monthScores || [];
    const best = new Set(x.bestMonths || []);
    const maxV = v ? Math.max(...v) : 0;
    const row = (label, cells, cls) => el('tr', { class: cls || '' }, [el('th', { text: label }), ...cells]);
    const cells = fn => MONTHS.map((_, i) => fn(i));
    const showSnow = c && c.snow && Math.max(...c.snow) >= 1;
    const table = el('table', { class: 'month-table' }, [
      el('thead', {}, row('', cells(i => el('th', { class: best.has(i + 1) ? 'best' : '', text: MONTHS[i][0] })))),
      el('tbody', {}, [
        row('Best', cells(i => el('td', { class: 'score-cell', title: `${MONTHS[i]}: ${scores[i]} out of 100` },
          el('span', { class: 'score-dot', style: `opacity:${0.15 + 0.85 * (scores[i] || 0) / 100}` })))),
        c ? row('High °F', cells(i => el('td', { text: String(c.hi[i]) })), 'temp-hi') : null,
        c ? row('Low °F', cells(i => el('td', { text: String(c.lo[i]) })), 'temp-lo') : null,
        c && c.rain ? row('Precip in', cells(i => el('td', { text: c.rain[i] >= 10 ? String(Math.round(c.rain[i])) : c.rain[i].toFixed(1) }))) : null,
        showSnow ? row('Snow in', cells(i => el('td', { text: String(Math.round(c.snow[i])) }))) : null,
        v ? row('Crowds', cells(i => el('td', { class: 'crowd-cell', title: `${MONTHS[i]}: about ${v[i].toLocaleString()} visitors` },
          el('span', { class: 'crowd-bar', style: `height:${Math.max(2, Math.round(22 * v[i] / (maxV || 1)))}px` })))) : null,
      ].filter(Boolean)),
    ]);
    const detail = el('p', { class: 'month-detail', text: window.matchMedia('(hover: hover)').matches ? 'Point at a month to see its numbers.' : 'Tap a month to see its numbers.' });
    const showMonth = i => {
      table.querySelectorAll('.picked').forEach(n => n.classList.remove('picked'));
      table.querySelectorAll('tr').forEach(tr => { const cell = tr.children[i + 1]; if (cell) cell.classList.add('picked'); });
      const bits = [];
      if (c) bits.push(`highs ${c.hi[i]}°F, lows ${c.lo[i]}°F`);
      if (c && c.rain) bits.push(`${c.rain[i]} in precip`);
      if (showSnow && c.snow[i] >= 0.5) bits.push(`${Math.round(c.snow[i])} in snow`);
      if (v) bits.push(`about ${v[i].toLocaleString()} visitors`);
      detail.replaceChildren(el('strong', { text: `${MONTHS[i]}${best.has(i + 1) ? ' (a best month)' : ''}: ` }), bits.join(' · '));
    };
    const pick = e => {
      const cell = e.target.closest('td, th');
      if (!cell || cell.cellIndex < 1) return;
      showMonth(cell.cellIndex - 1);
    };
    table.addEventListener('click', pick);
    // On a computer, just pointing at a month shows its numbers.
    if (window.matchMedia('(hover: hover)').matches) table.addEventListener('mouseover', pick);
    const notes = [];
    if (c && c.model) notes.push(`Weather: 2001-2020 averages from NASA's POWER weather model for the middle of the park (about ${c.elevFt.toLocaleString()} ft). No weather station close by, so treat these as rough. Higher parts of the park can be much colder.`);
    else if (c) notes.push(`Weather: 30-year averages from the ${c.station} station${!inNorthAmerica(countryOf(p)) ? ' (via Meteostat)' : ''} (${c.elevFt.toLocaleString()} ft)${c.miles ? `, ${c.miles} mi from the park` : ''}. ${c.shiftedFt != null ? `Temperatures are adjusted to the middle of the park's height range, about ${c.shiftedFt.toLocaleString()} ft.` : 'Higher parts of the park can be much colder.'} Precip is rain plus melted snow.`);
    if (v) notes.push('Crowds: average visitors per month over the last 3 years.');
    const air = x.airports || [];
    return el('section', { class: 'visit' }, [
      el('h3', { text: 'When to go' }),
      best.size ? el('p', {}, [el('strong', { text: 'Best months: ' }), monthRanges([...best].sort((a, b) => a - b))]) : null,
      el('div', { class: 'month-wrap' }, table),
      detail,
      el('p', { class: 'muted small', text: notes.join(' ') }),
      ...signatureBlock(x),
      ...hikesBlock(p, x),
      air.length ? el('h3', { text: 'Nearest airports' }) : null,
      air.length ? el('ul', { class: 'airport-list' }, air.map(a => el('li', {}, [
        el('span', { class: 'airport-code', text: a.code }),
        el('span', { class: 'airport-main' }, [
          el('span', { text: a.name }),
          el('span', { class: 'muted small', text: `${a.city ? `${a.city} · ` : ''}${a.size === 'major' ? 'Major airport' : a.size === 'small' ? 'Small airport' : 'Regional airport'}` }),
        ]),
        el('span', { class: 'airport-miles', text: a.miles < 1 ? 'At the park' : `${a.miles} mi` }),
      ]))) : null,
      air.length ? el('p', { class: 'muted small', text: 'Straight-line miles to the closest edge of the park. Airports with scheduled passenger flights.' }) : null,
    ].filter(Boolean));
  }

  // ----- List -----
  // A dropdown where you can tick several options. Nothing ticked = no filter.
  // ----- Mini US map in the Regions and States filter menus: hover (or tap) to see, tap to pick -----
  const miniMapData = {}; // country -> its mini map
  [['US', 'data/us_minimap.json'], ['CA', 'data/ca_minimap.json'], ['EU', 'data/eu_minimap.json']].forEach(([c, url]) =>
    fetch(url).then(r => r.json()).then(d => {
      miniMapData[c] = d;
      try { f.region.refresh(); f.state.refresh(); } catch (e) { /* filters not set up yet */ }
    }).catch(() => {}));
  // The countries the Region and State menus are about: the ones picked, or all of them.
  const placeCountries = () => {
    const used = new Set(parks.map(countryOf));
    const have = COUNTRY_ORDER.filter(c => used.has(c));
    try {
      if (f.country.chosen.size) return have.filter(c => f.country.chosen.has(c));
      if (f.continent.chosen.size) return have.filter(c => f.continent.chosen.has(continentOfCountry(c)));
    } catch (e) { /* not set up yet */ }
    return have;
  };
  const SVGNS = 'http://www.w3.org/2000/svg';
  function buildMiniMap(kind, chosen, changed, country) {
    const d = miniMapData[country];
    const keyOf = s => kind === 'region' ? d.region[s] : s;
    const nameOf = k => kind === 'region' ? k : (STATE_NAMES[k] || k);
    const svg = document.createElementNS(SVGNS, 'svg');
    svg.setAttribute('viewBox', `0 0 ${d.w} ${d.h}`);
    svg.setAttribute('class', 'mini-map');
    const shapes = []; // [element, key]
    const add = (node, s) => {
      const k = keyOf(s);
      if (!k) return;
      node.dataset.k = k;
      const t = document.createElementNS(SVGNS, 'title'); t.textContent = nameOf(k); node.append(t);
      svg.append(node); shapes.push([node, k]);
    };
    Object.entries(d.paths).forEach(([s, dd]) => {
      if (!dd) return;
      const pth = document.createElementNS(SVGNS, 'path'); pth.setAttribute('d', dd); add(pth, s);
    });
    Object.entries(d.dots).forEach(([s, [x, y]]) => {
      const c = document.createElementNS(SVGNS, 'circle');
      c.setAttribute('cx', x); c.setAttribute('cy', y); c.setAttribute('r', 4.5); add(c, s);
      const t = document.createElementNS(SVGNS, 'text');
      t.setAttribute('x', x); t.setAttribute('y', y - 7); t.setAttribute('class', 'mini-dot-label'); t.textContent = s;
      svg.append(t);
    });
    const caption = el('div', { class: 'mini-caption', text: kind === 'region' ? 'Tap a region to pick it' : 'Tap states to pick them' });
    const hover = k => {
      shapes.forEach(([n, kk]) => n.classList.toggle('hover', kk === k));
      caption.textContent = k ? nameOf(k) + (chosen.has(k) ? ' (picked)' : '') : (kind === 'region' ? 'Tap a region to pick it' : 'Tap states to pick them');
    };
    svg.addEventListener('mouseover', e => { const k = e.target.dataset && e.target.dataset.k; if (k) hover(k); });
    svg.addEventListener('mouseleave', () => hover(null));
    svg.addEventListener('click', e => {
      e.stopPropagation();
      const k = e.target.dataset && e.target.dataset.k;
      if (!k) return;
      chosen.has(k) ? chosen.delete(k) : chosen.add(k);
      changed();
      hover(k);
    });
    const node = el('div', { class: 'mini-wrap' }, [svg, caption]);
    return { node, hover, update() { shapes.forEach(([n, k]) => n.classList.toggle('on', chosen.has(k))); } };
  }

  function makeMulti(box, onChange, mapKind) {
    // A page saved from an older version may not have this menu yet: make a stand-in.
    if (!box) box = el('div', { class: 'multi', hidden: '', 'data-all': 'All', 'data-noun': 'items' });
    let allLabel = box.dataset.all, noun = box.dataset.noun;
    const chosen = new Set();
    let options = [];
    let mini = null; // the little map in the Regions and States menus (one per country)
    const minis = {};
    let miniCountry = 'US';
    const button = el('button', { type: 'button', class: 'multi-button', 'aria-haspopup': 'true', 'aria-expanded': 'false' });
    const pop = el('div', { class: 'multi-pop' });
    box.append(button, pop);
    const close = () => { box.classList.remove('open'); button.setAttribute('aria-expanded', 'false'); };
    button.addEventListener('click', () => {
      document.querySelectorAll('.multi.open').forEach(o => { if (o !== box) o.classList.remove('open'); });
      const open = box.classList.toggle('open');
      button.setAttribute('aria-expanded', String(open));
    });
    document.addEventListener('click', e => { if (!box.contains(e.target)) close(); });
    document.addEventListener('keydown', e => { if (e.key === 'Escape') close(); });
    function label() {
      if (!chosen.size) return allLabel;
      if (options.every(o => chosen.has(o.value))) return `All ${noun}`;
      if (chosen.size === 1) { const o = options.find(o => chosen.has(o.value)); return o ? o.label : allLabel; }
      return `${chosen.size} ${noun}`;
    }
    function render() {
      button.textContent = label();
      box.classList.toggle('active', chosen.size > 0);
      let switcher = null;
      if (mapKind) {
        const cs = [...new Set(placeCountries().map(miniKey))].filter(c => miniMapData[c] &&
          // Europe's map has no states to pick: its countries are in the Country menu.
          !(mapKind === 'state' && c === 'EU'));
        if (!cs.includes(miniCountry)) miniCountry = cs[0];
        mini = miniCountry ? (minis[miniCountry] = minis[miniCountry] ||
          buildMiniMap(mapKind, chosen, () => { render(); onChange(); }, miniCountry)) : null;
        // Both countries in play: a little switch picks which map to show.
        if (cs.length > 1) {
          switcher = el('div', { class: 'mode-toggle mini-switch' }, cs.map(c => el('button', {
            type: 'button', class: c === miniCountry ? 'on' : '', text: COUNTRY_NAMES[c] || CONTINENT_NAMES[c],
            onclick: e => { e.stopPropagation(); miniCountry = c; render(); } })));
        }
      }
      if (mini) mini.update();
      pop.classList.toggle('has-map', !!mini);
      pop.replaceChildren(
        ...(mini ? [switcher ? el('div', { class: 'mini-sticky' }, [switcher, mini.node]) : mini.node] : []),
        el('div', { class: 'multi-actions' }, [
          el('button', { type: 'button', class: 'link-button small multi-all', text: 'Select all',
            onclick: () => { options.forEach(o => chosen.add(o.value)); render(); onChange(); } }),
          el('button', { type: 'button', class: 'link-button small multi-none', text: 'Clear these',
            onclick: () => { chosen.clear(); render(); onChange(); } }),
        ]),
        ...options.flatMap((o, i) => {
          // With both countries listed, a small heading before each country's names.
          const head = o.group && options.some(x => x.group !== o.group) && (i === 0 || options[i - 1].group !== o.group)
            ? el('div', { class: 'multi-group', text: o.group }) : null;
          const cb = el('input', { type: 'checkbox' });
          cb.checked = chosen.has(o.value);
          cb.addEventListener('change', () => {
            cb.checked ? chosen.add(o.value) : chosen.delete(o.value);
            if (mini) { mini.update(); mini.hover(o.value); }
            button.textContent = label();
            box.classList.toggle('active', chosen.size > 0);
            onChange();
          });
          const row = el('label', { class: 'multi-option' }, [cb, el('span', { text: o.label })]);
          if (mini) {
            // Pointing at a name lights it up on the mini map too.
            row.addEventListener('mouseenter', () => mini.hover(o.value));
            row.addEventListener('mouseleave', () => mini.hover(null));
          }
          return head ? [head, row] : [row];
        }));
    }
    render();
    return {
      chosen,
      setOptions(list) {
        options = list;
        // Picks that are no longer offered (a country was unticked) stop filtering.
        [...chosen].forEach(v => { if (!list.some(o => o.value === v)) chosen.delete(v); });
        render();
      },
      setLabels(all, nounWord) { allLabel = all; noun = nounWord; render(); },
      refresh() { render(); },
      reset() { chosen.clear(); render(); close(); },
      pick(list) { chosen.clear(); list.forEach(v => chosen.add(v)); render(); },
      has(v) { return !chosen.size || chosen.has(v); },
      any(vs) { return !chosen.size || vs.some(v => chosen.has(v)); },
    };
  }

  // The List starts with US parks only; other countries are picked in the Country menu or with the
  // link above the list. This usual view doesn't count as a filter being on.
  const HOME = ['US'];
  const countryIsHome = () => f.country.chosen.size === 1 && f.country.chosen.has('US') && !f.continent.chosen.size;
  const everyCountry = () => !f.country.chosen.size && !f.continent.chosen.size;
  const filterMenus = [];
  const filtersPicked = () => filterMenus.filter(m => m.chosen.size && !(m === f.country && countryIsHome()));

  const f = {
    search: document.getElementById('f-search'),
    type: makeMulti(document.getElementById('f-type'), () => filtersChanged()),
    continent: makeMulti(document.getElementById('f-continent'), () => {
      // A continent picked means all of it, not just the US. None picked: back to the US.
      if (f.continent.chosen.size) { if (countryIsHome()) f.country.reset(); }
      setCountryOptions();
      if (!f.continent.chosen.size && !f.country.chosen.size) f.country.pick(HOME);
      setPlaceOptions(); filtersChanged(); }),
    country: makeMulti(document.getElementById('f-country'), () => { setPlaceOptions(); filtersChanged(); }),
    region: makeMulti(document.getElementById('f-region'), () => filtersChanged(), 'region'),
    state: makeMulti(document.getElementById('f-state'), () => filtersChanged(), 'state'),
    status: makeMulti(document.getElementById('f-status'), () => filtersChanged()),
    month: makeMulti(document.getElementById('f-month'), () => filtersChanged()),
    sort: document.getElementById('f-sort'),
  };
  filterMenus.push(f.type, f.continent, f.country, f.region, f.state, f.status, f.month);
  f.month.setOptions(['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']
    .map((name, i) => ({ value: String(i + 1), label: name })));
  f.status.setOptions([
    { value: 'visited', label: 'Visited' },
    { value: 'want', label: 'Want to visit' },
    { value: 'not-visited', label: 'Not visited yet' },
    { value: 'notes', label: 'Has notes' },
  ]);
  // Filters changed: redraw the list now and the map a moment later.
  let filterTimer = null;
  function filtersChanged() {
    renderList();
    updateFilterButton();
    clearTimeout(filterTimer);
    filterTimer = setTimeout(() => { renderMarkers(); applyTrailSetting(); updateFilterNote(); }, 200);
  }
  let searchTimer = null;
  f.search.addEventListener('input', () => { clearTimeout(searchTimer); searchTimer = setTimeout(filtersChanged, 120); });
  loadFeatureNames.then.push(() => { if (f.search.value.trim()) filtersChanged(); });
  f.sort.addEventListener('input', renderList);
  document.getElementById('f-clear').addEventListener('click', () => {
    const zoomOut = !/^\|\|(US)?$/.test(placeKey()) && document.getElementById('view-map').classList.contains('active');
    f.search.value = '';
    filterMenus.forEach(m => m.reset());
    setCountryOptions();
    f.country.pick(HOME);
    setPlaceOptions();
    if (zoomOut) showWholeCountry();
    f.sort.value = defaultSort();
    filtersChanged();
  });

  // On phones the filter boxes fold behind a "Filters" button so the pinned bar stays small.
  const controls = document.querySelector('.list-controls');
  const fToggle = document.getElementById('f-toggle');
  controls.classList.add('folded');
  fToggle.addEventListener('click', () => {
    const open = controls.classList.toggle('folded') === false;
    fToggle.setAttribute('aria-expanded', String(open));
  });
  function updateFilterButton() {
    const n = filtersPicked().length;
    fToggle.textContent = n ? `Filters (${n})` : 'Filters';
    fToggle.classList.toggle('active', n > 0);
  }

  // A note on the map while List filters are hiding parks there.
  const filterNote = el('div', { class: 'filter-note', hidden: '' });
  document.querySelector('.map-box').append(filterNote);
  function updateFilterNote() {
    const on = filtersOn();
    filterNote.hidden = !on;
    if (!on) return;
    const n = parks.filter(p => isListed(p) && passesFilters(p)).length;
    filterNote.replaceChildren(
      el('span', { text: `List filters on · ${n} parks` }),
      el('button', { type: 'button', class: 'link-button', text: 'Clear', onclick: () => document.getElementById('f-clear').click() }));
  }

  function setupFilters() {
    const uniq = arr => [...new Set(arr)].sort((a, b) => a.localeCompare(b));
    const opts = (vals, labelFor) => vals.map(v => ({ value: v, label: labelFor ? labelFor(v) : v }));
    f.type.setOptions(opts(uniq(parks.map(p => p.type))));
    // Each country's whole view outside the US and Canada: the box around its parks.
    parks.forEach(p => {
      const c = countryOf(p);
      if (inNorthAmerica(c) || !p.bbox || p.lat == null) return;
      // Far-off islands (Svalbard, the Canaries, the Azores, overseas France) would shrink the country to a dot.
      if (EU_CODES.has(c) && (p.lat > 72 || p.lat < 34 || p.lon < -12 || p.lon > 45)) return;
      const v = COUNTRY_VIEW[c] = COUNTRY_VIEW[c] || [[90, 180], [-90, -180]];
      v[0] = [Math.min(v[0][0], p.bbox[1]), Math.min(v[0][1], p.bbox[0])];
      v[1] = [Math.max(v[1][0], p.bbox[3]), Math.max(v[1][1], p.bbox[2])];
    });
    const conts = CONTINENT_ORDER.filter(k => parks.some(p => continentOf(p) === k));
    f.continent.setOptions(conts.map(k => ({ value: k, label: CONTINENT_NAMES[k] })));
    { const fc = document.getElementById('f-continent'); if (fc) fc.hidden = conts.length < 2; }
    setCountryOptions();
    f.country.pick(HOME);
    setPlaceOptions();
  }
  // Countries of the continents picked (or all of them).
  function setCountryOptions() {
    const used = new Set(parks.map(countryOf));
    const countries = COUNTRY_ORDER.filter(c => used.has(c) &&
      f.continent.has(continentOfCountry(c)));
    const byCont = k => CONTINENT_ORDER.indexOf(continentOfCountry(k));
    countries.sort((a, b) => byCont(a) - byCont(b) || (inNorthAmerica(b) - inNorthAmerica(a)) ||
      COUNTRY_ORDER.indexOf(a) - COUNTRY_ORDER.indexOf(b));
    f.country.setOptions(countries.map(c => ({ value: c, label: COUNTRY_NAMES[c],
      group: CONTINENT_NAMES[continentOfCountry(c)] })));
    { const fc = document.getElementById('f-country'); if (fc) fc.hidden = countries.length < 2; }
  }
  // Regions and states (or provinces) of the countries picked: the US ones first, then Canada's.
  function setPlaceOptions() {
    const cs = placeCountries();
    const uniq = arr => [...new Set(arr)].sort((a, b) => a.localeCompare(b));
    const regions = [], states = [];
    // One group for the US, one for Canada, one for each other continent.
    [...new Set(cs.map(placeGroupKey))].forEach(k => {
      const ps = parks.filter(p => cs.includes(countryOf(p)) && placeGroupKey(countryOf(p)) === k);
      const group = placeGroupName(k);
      regions.push(...uniq(ps.flatMap(p => p.regions || [])).map(v => ({ value: v, label: v, group })));
      if (k.startsWith('c:')) return; // outside the US and Canada a park's "state" is its country: that's the Country menu
      states.push(...[...new Set(ps.flatMap(p => p.states || []))].sort((a, b) =>
        (STATE_NAMES[a] || a).localeCompare(STATE_NAMES[b] || b)).map(v => ({ value: v, label: STATE_NAMES[v] || v, group })));
    });
    f.region.setOptions(regions);
    f.state.setOptions(states);
    { const fs = document.getElementById('f-state'); if (fs) fs.hidden = !states.length; }
    const words = cs.length === 1 && cs[0] === 'CA' ? ['All provinces', 'provinces']
      : cs.includes('CA') ? ['All states and provinces', 'states and provinces'] : ['All states', 'states'];
    f.state.setLabels(...words);
  }

  function matches(p) {
    return isListed(p) && passesMust(p) && passesFilters(p);
  }
  function filtersOn() {
    return !!f.search.value.trim() || filtersPicked().length > 0;
  }
  const passesCountry = p => f.continent.has(continentOf(p)) && f.country.has(countryOf(p));
  const passesFilters = p => passesCountry(p) && passesOtherFilters(p);
  function passesOtherFilters(p) {
    const q = plainText(f.search.value);
    if (q && !nameHit(p, q) && !featureHits(q).has(p.id)) return false;
    if (!f.type.has(p.type)) return false;
    if (!f.region.any(p.regions || [])) return false;
    if (!f.state.any(p.states || [])) return false;
    if (f.month.chosen.size && !f.month.any(((extras[p.id] || {}).bestMonths || []).map(String))) return false;
    if (!f.status.chosen.size) return true;
    const mine = UserData.getPark(p.id);
    const status = [];
    if (mine.visited) status.push('visited'); else status.push('not-visited');
    if (mine.want) status.push('want');
    if (mine.notes && mine.notes.trim()) status.push('notes');
    return f.status.any(status);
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

  // Only the rows near the screen are drawn; more are added as you scroll down.
  const LIST_CHUNK = 60;
  let listShown = [], listDrawn = 0, listKey = '';
  const listEnd = el('li', { class: 'list-end', 'aria-hidden': 'true' });
  const drawMore = () => {
    const q = plainText(f.search.value);
    const next = listShown.slice(listDrawn, listDrawn + LIST_CHUNK);
    listDrawn += next.length;
    const list = document.getElementById('park-list');
    listEnd.remove();
    list.append(...next.map(p => listRow(p, matchOf(p), q && !nameHit(p, q) ? featureHits(q).get(p.id) : null)));
    if (listDrawn < listShown.length) list.append(listEnd);
  };
  const listWatch = new IntersectionObserver(seen => {
    if (!seen.some(x => x.isIntersecting)) return;
    drawMore();
    // Still in view (a fast scroll)? Watching it afresh reports again.
    listWatch.unobserve(listEnd);
    if (listDrawn < listShown.length) listWatch.observe(listEnd);
  }, { root: document.getElementById('view-list'), rootMargin: '1200px' });

  const byText = new Intl.Collator().compare; // like localeCompare, but much quicker on long lists
  function renderList() {
    const list = document.getElementById('park-list');
    const hasPrefs = Match.hasAny(UserData.getPrefs(), groups);
    const shown = parks.filter(matches);
    const q = plainText(f.search.value);
    // Searching: parks by that name come before parks that only have a trail or landmark by it.
    const order = new Map(q ? shown.map(p => [p.id, nameHit(p, q) ? 9 : featureHits(q).get(p.id).rank]) : []);
    const byHit = q ? (a, b) => order.get(b.id) - order.get(a.id) : () => 0;
    if (f.sort.value === 'match' && hasPrefs) {
      shown.sort((a, b) => byHit(a, b) || matchOf(b).pct - matchOf(a).pct || matchOf(b).size - matchOf(a).size || byText(a.name, b.name));
    } else {
      const keys = new Map(shown.map(p => [p.id, sortKey(p)]));
      shown.sort((a, b) => byHit(a, b) || byText(keys.get(a.id), keys.get(b.id)));
    }
    const home = countryIsHome();
    const total = parks.filter(p => isListed(p) && (!home || passesCountry(p))).length;
    let status = `Showing ${shown.length.toLocaleString()} of ${total.toLocaleString()} ${home ? 'US parks' : 'parks'}`;
    if (mustList().length) status += ' (Must have is on in Preferences)';
    if (f.sort.value === 'match' && !hasPrefs) status += '. Set your Preferences to sort by best match.';
    // US only: one tap adds the other countries' parks (that fit the search and filters), one tap goes back.
    const abroad = home ? parks.filter(p => !passesCountry(p) && isListed(p) && passesMust(p) && passesOtherFilters(p)).length : 0;
    const link = abroad ? [`Show ${abroad.toLocaleString()} in other countries`, []] : everyCountry() ? ['Show US only', HOME] : null;
    document.getElementById('list-status').replaceChildren(status, ...(link ? [' ', el('button', { type: 'button',
      class: 'link-button list-countries', text: link[0],
      onclick: () => { f.country.pick(link[1]); setPlaceOptions(); filtersChanged(); } })] : []));
    // Same filters as before (back from another tab): keep as many rows as you had scrolled to.
    const key = JSON.stringify([q, f.sort.value, ...filterMenus.map(m => [...m.chosen])]);
    const want = key === listKey ? Math.max(LIST_CHUNK, listDrawn) : LIST_CHUNK;
    listKey = key;
    listShown = shown; listDrawn = 0;
    list.replaceChildren();
    listWatch.unobserve(listEnd);
    do drawMore(); while (listDrawn < Math.min(want, shown.length));
    if (listDrawn < shown.length) listWatch.observe(listEnd);
    renderListTop();
    if (!listWaiting) { listWaiting = true; Promise.all([photosReady, extrasReady]).then(renderList); }
  }

  // ----- Top of the List: Place of the Day and your progress (hidden while you search or filter) -----
  const localDay = (d = new Date()) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  // A steady "random" number for some text, so the same day picks the same park on every device.
  function hashOf(text) {
    let h = 2166136261;
    for (let i = 0; i < text.length; i++) h = Math.imul(h ^ text.charCodeAt(i), 16777619);
    h = Math.imul(h ^ (h >>> 15), 2246822507);
    return (h ^ (h >>> 13)) >>> 0;
  }
  // Somewhere you haven't been, with a photo and a real description. Two days in three it comes
  // from your best matches; the third day it's from a much wider mix.
  const DAY_KEY = 'parksPlanner.placeOfDay';
  const DAY_BEST = 300, DAY_WIDE = 2000;
  function placeOfDay() {
    if (!photos || !parks.length) return null;
    const day = localDay();
    try {
      const saved = JSON.parse(localStorage.getItem(DAY_KEY) || 'null');
      if (saved && saved.day === day && parkById.has(saved.id)) return parkById.get(saved.id); // stays put all day
    } catch (err) { /* pick again */ }
    let pool = parks.filter(p => isListed(p) && p.summary && (photos[p.id] || []).length
      && (p.agency === 'NPS' || p.summarySource || isLand(p)) && !UserData.getPark(p.id).visited);
    if (!pool.length) return null;
    if (matchOf(pool[0])) {
      pool = pool.sort((a, b) => matchOf(b).pct - matchOf(a).pct || matchOf(b).size - matchOf(a).size || (a.id < b.id ? -1 : 1)).slice(0, hashOf(day) % 3 ? DAY_BEST : DAY_WIDE);
    }
    const pick = pool.map(p => [hashOf(`${day}|${p.id}`), p]).reduce((a, b) => (b[0] < a[0] ? b : a))[1];
    localStorage.setItem(DAY_KEY, JSON.stringify({ day, id: pick.id }));
    return pick;
  }

  function progressBox() {
    const isNP = p => p.type === 'National Park';
    const visited = parks.filter(p => UserData.getPark(p.id).visited);
    if (!visited.length) return null;
    const groupsOf = [
      ['US national parks', p => p.agency === 'NPS' && isNP(p)],
      ['All National Park Service sites', p => p.agency === 'NPS' && p.type !== 'Wilderness'],
      ['Forests, BLM land and wilderness', isLand],
      ['US state parks', p => isState(p) && countryOf(p) === 'US'],
      ['Canadian national parks', p => p.agency === 'PC' && isNP(p)],
      ['Canadian provincial parks', p => isState(p) && countryOf(p) === 'CA'],
      ['European national parks', p => p.agency === 'EUNP'],
      ['National parks elsewhere in the world', p => p.agency === 'WNP'],
      ['UNESCO World Heritage Sites', p => p.agency === 'WHS' || !!heritageOf[p.id]],
    ];
    const rows = groupsOf.map(([label, test]) => ({ label, n: visited.filter(test).length, of: parks.filter(test).length }))
      .filter((x, i) => x.n || i === 0);
    const states = new Set(visited.filter(p => countryOf(p) === 'US' && (p.states || []).length === 1).map(p => p.states[0])).size;
    const year = String(new Date().getFullYear());
    const thisYear = visited.filter(p => (UserData.getPark(p.id).visitDates || []).some(d => d.startsWith(year))).length;
    const np = rows[0];
    const box = el('details', { class: 'progress-box' }, [
      el('summary', {}, [el('strong', { text: 'Your progress' }), el('span', { class: 'muted small', text: `${np.n} of ${np.of} US national parks` })]),
      ...rows.map(x => el('div', { class: 'progress-row' }, [
        el('span', { text: x.label }),
        el('span', { class: 'muted small', text: `${x.n} of ${x.of.toLocaleString()}` }),
        el('span', { class: 'bar' }, el('span', { class: 'bar-fill', style: `width:${Math.max(x.n ? 1.5 : 0, 100 * x.n / Math.max(1, x.of))}%` })),
      ])),
      el('p', { class: 'muted small', text: [`${visited.length} ${visited.length === 1 ? 'place' : 'places'} visited in all`,
        states ? `in at least ${states} US ${states === 1 ? 'state' : 'states'}` : null,
        thisYear ? `${thisYear} with a date in ${year}` : null].filter(Boolean).join(', ') + '.' }),
    ]);
    box.open = progressOpen;
    box.addEventListener('toggle', () => { progressOpen = box.open; });
    return box;
  }
  let progressOpen = false;

  function renderListTop() {
    const box = document.getElementById('list-top');
    if (!box) return; // a page saved from an older version
    if (filtersOn()) { box.replaceChildren(); return; }
    const p = placeOfDay();
    const m = p && matchOf(p);
    box.replaceChildren(...[
      p ? el('button', { type: 'button', class: 'day-card', onclick: () => openDetail(p.id) }, [
        thumb(p),
        el('span', { class: 'row-text' }, [
          el('span', { class: 'day-label', text: 'Place of the Day' }),
          el('span', { class: 'park-name', text: p.name }),
          el('span', { class: 'muted small', text: metaLine(p) }),
          el('span', { class: 'small day-summary', text: p.summary }),
          m ? el('span', { class: 'badges' }, el('span', { class: `badge match ${matchClass(m.pct)}`, text: `${m.pct}% match` })) : null,
        ]),
      ]) : null,
      progressBox(),
    ].filter(Boolean));
  }

  let listWaiting = false;
  let previewId = null;

  function thumb(p) {
    const ph = photos && (photos[p.id] || [])[0];
    if (!ph) return el('span', { class: 'row-thumb empty' });
    const img = el('img', { class: 'row-thumb', alt: '', loading: 'lazy', decoding: 'async', src: `${ph.u}?maxwidth=160&autorotate=false` });
    img.addEventListener('error', () => img.replaceWith(el('span', { class: 'row-thumb empty' })), { once: true });
    return img;
  }

  function listRow(p, m, found) {
    const mine = UserData.getPark(p.id);
    const x = extras[p.id];
    const badges = el('span', { class: 'badges' }, [
      m ? el('span', { class: `badge match ${matchClass(m.pct)}`, text: `${m.pct}% match` }) : null,
      mine.visited ? el('span', { class: 'badge visited', text: (mine.visitDates || []).length ? `Visited ${mine.visitDates[mine.visitDates.length - 1].slice(0, 4)}` : 'Visited' }) : null,
      mine.want ? el('span', { class: 'badge want', text: 'Want to visit' }) : null,
      mine.notes && mine.notes.trim() ? el('span', { class: 'badge', text: 'Notes' }) : null,
    ]);
    const li = el('li', { class: previewId === p.id ? 'open' : '' });
    const row = el('button', { type: 'button', class: 'park-row', 'aria-expanded': String(previewId === p.id),
      onclick: () => {
        // A park's full details are already open beside the list: show this park's there instead.
        if (detail.classList.contains('open') && selectedId && selectedId !== p.id) { openDetail(p.id); return; }
        const was = previewId === p.id;
        document.querySelectorAll('#park-list li.open').forEach(o => { o.classList.remove('open'); o.querySelector('.park-preview')?.remove(); });
        previewId = was ? null : p.id;
        if (!was) {
          li.classList.add('open');
          li.append(previewOf(p, m));
          setTimeout(() => li.scrollIntoView({ block: 'nearest', behavior: 'smooth' }), 30);
        }
      } }, [
      thumb(p),
      el('span', { class: 'row-text' }, [
        el('span', { class: 'park-name', text: p.name }),
        el('span', { class: 'muted small', text: metaLine(p) }),
        found ? el('span', { class: 'small row-found', text: `Has ${found.name}${found.kind && !found.name.includes('(') && !plainText(found.name).includes(found.kind) ? ` (${found.kind})` : ''}` }) : null,
        x && x.bestMonths && x.bestMonths.length ? el('span', { class: 'muted small', text: `Best: ${monthRanges(x.bestMonths)}` }) : null,
        badges,
      ]),
    ]);
    li.append(row);
    if (previewId === p.id) li.append(previewOf(p, m));
    return li;
  }

  // The short version of a park, opened right in the list.
  function previewOf(p, m) {
    const catName = new Map(groups.flatMap(g => g.categories.map(c => [c.id, c.name])));
    const top = Object.entries(p.tags || {}).sort((a, b) => b[1] - a[1]).slice(0, 3).map(([k]) => catName.get(k)).filter(Boolean);
    const x = extras[p.id];
    const mine = UserData.getPark(p.id);
    const toggle = (key, label) => {
      const b = el('button', { type: 'button', class: `chip-toggle${mine[key] ? ' on' : ''}`, text: label, 'aria-pressed': String(!!mine[key]) });
      b.addEventListener('click', () => {
        const on = !UserData.getPark(p.id)[key];
        UserData.setPark(p.id, { [key]: on });
        refreshMarker(p.id);
        b.classList.toggle('on', on);
        b.setAttribute('aria-pressed', String(on));
      });
      return b;
    };
    const photo = photoBlock(p);
    return el('div', { class: 'park-preview' }, [el('div', { class: 'preview-inner' }, [
      photo,
      el('div', { class: 'preview-text' }, [
      p.summary ? el('p', { class: 'small preview-summary', text: p.summary }) : null,
      top.length ? el('p', { class: 'small' }, [el('strong', { text: 'Known for: ' }), top.join(', ')]) : null,
      x && x.bestMonths && x.bestMonths.length ? el('p', { class: 'small' }, [el('strong', { text: 'Best time: ' }), monthRanges(x.bestMonths)]) : null,
      el('div', { class: 'preview-toggles' }, [toggle('visited', 'Visited'), toggle('want', 'Want to visit')]),
      el('div', { class: 'buttons preview-buttons' }, [
        el('button', { type: 'button', class: 'primary', text: 'Full details', onclick: () => openDetail(p.id) }),
        el('button', { type: 'button', class: 'button', text: 'Show on map', onclick: () => { setSelected(p.id); showParkOnMap(p); } }),
      ]),
      ]),
    ])]);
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

  function showMustNote() {
    const box = document.getElementById('must-note');
    if (!box) return;
    const prefs = UserData.getPrefs();
    const names = groups.flatMap(g => g.categories).filter(c => prefs.must[c.id]).map(c => `${c.name} ${mustLevel(prefs.must[c.id])}+`);
    box.hidden = !names.length;
    box.textContent = names.length ? `Must have: ${names.join(', ')}. Parks scoring lower are hidden from the map, list and routes (except ones you've marked).` : '';
  }

  function renderPrefs() {
    showMustNote();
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
        const must = el('button', { type: 'button', class: `pref-toggle must${prefs.must[c.id] ? ' on' : ''}`, text: 'Must have',
          title: `Only show parks that score at least this much for ${c.name.toLowerCase()}` });
        // When on, a small slider sets how much the park needs (1-10).
        const mustRow = el('div', { class: 'pref-row must-row' });
        const fillMust = () => {
          if (!prefs.must[c.id]) { mustRow.replaceChildren(); mustRow.hidden = true; return; }
          mustRow.hidden = false;
          const lvl = mustLevel(prefs.must[c.id]);
          const out = el('span', { class: 'pref-value', text: String(lvl) });
          const input = el('input', { type: 'range', min: '1', max: '10', step: '1', value: String(lvl), 'aria-label': `${c.name} must have at least` });
          input.addEventListener('input', () => {
            prefs.must[c.id] = Number(input.value); out.textContent = input.value; save(); showMustNote();
          });
          mustRow.replaceChildren(el('span', { class: 'pref-label', text: `Must have at least` }), input, out);
        };
        must.addEventListener('click', () => {
          if (prefs.must[c.id]) delete prefs.must[c.id]; else prefs.must[c.id] = MUST_MIN;
          must.classList.toggle('on', !!prefs.must[c.id]);
          save(); showMustNote(); fillMust();
        });
        fillMust();
        main.appendChild(must);
        if (c.subs.length) {
          main.querySelector('.pref-label').appendChild(note);
          main.appendChild(toggle);
        }
        updateNote();
        if (open) fillSubs();
        box.append(main, mustRow, open ? subsBox : '');
      });
      return box;
    }));
  }

  document.getElementById('prefs-reset').addEventListener('click', () => {
    UserData.setPrefs({ cats: {}, subs: {}, must: UserData.getPrefs().must, base: 5 });
    renderPrefs();
  });
  document.getElementById('prefs-to-list').addEventListener('click', () => {
    f.sort.value = defaultSort();
    showView('list');
  });

  // ----- Route search -----
  const ROUTE_KEY = 'parksPlanner.route.v1';
  const routeForm = document.getElementById('route-form');
  const routeStatus = document.getElementById('route-status');
  const routeStops = document.getElementById('route-stops');
  const milesInput = document.getElementById('route-miles');
  const milesValue = document.getElementById('route-miles-value');
  const routeLayer = L.layerGroup().addTo(map);
  let routeResults = null; // { list, miles, hours, label }
  let routeSort = 'match';

  milesInput.addEventListener('input', () => { milesValue.textContent = `${milesInput.value} mi`; });

  // City and address suggestions as you type.
  function attachSuggest(input) {
    const box = el('ul', { class: 'suggest', role: 'listbox' });
    input.parentNode.appendChild(box);
    let timer = null, seq = 0;
    const hide = () => { box.replaceChildren(); box.classList.remove('open'); };
    input.addEventListener('input', () => {
      delete input.dataset.lat; delete input.dataset.lon; delete input.dataset.park; delete input.dataset.nights;
      clearTimeout(timer);
      const q = input.value.trim();
      if (q.length < 3) return hide();
      timer = setTimeout(async () => {
        const mine = ++seq;
        try {
          const found = await RouteSearch.geocode(q, 5);
          if (mine !== seq || document.activeElement !== input) return;
          box.replaceChildren(...found.map(f => {
            const item = el('li', { role: 'option', text: f.label });
            item.addEventListener('mousedown', e => {
              e.preventDefault();
              input.value = f.label; input.dataset.lat = f.lat; input.dataset.lon = f.lon;
              hide();
            });
            return item;
          }));
          box.classList.toggle('open', found.length > 0);
        } catch (err) { hide(); }
      }, 300);
    });
    input.addEventListener('blur', () => setTimeout(hide, 150));
  }

  function addStop(value) {
    const field = el('div', { class: 'place-field' }, [
      el('span', { class: 'place-tag', text: 'Stop' }),
      el('input', { class: 'place-input', type: 'text', placeholder: 'City or address', 'aria-label': 'Stop' }),
      el('button', { type: 'button', class: 'icon-button small', 'aria-label': 'Remove stop', text: '✕',
        onclick: () => field.remove() }),
    ]);
    routeStops.appendChild(field);
    const input = field.querySelector('input');
    if (value) setPlace(input, value);
    attachSuggest(input);
    return input;
  }

  document.getElementById('route-add-stop').addEventListener('click', () => addStop().focus());
  document.querySelectorAll('.clear-x').forEach(btn => btn.addEventListener('click', () => {
    const input = document.getElementById(btn.dataset.clear);
    input.value = ''; delete input.dataset.lat; delete input.dataset.lon;
    input.dispatchEvent(new Event('input'));
    input.focus();
  }));
  // Fill From / Near with where you are right now.
  const locateBtn = document.getElementById('route-locate');
  if (!navigator.geolocation) locateBtn.hidden = true;
  locateBtn.addEventListener('click', () => {
    const input = document.getElementById('route-from');
    locateBtn.classList.add('busy');
    routeStatus.textContent = 'Finding your location…';
    navigator.geolocation.getCurrentPosition(pos => {
      locateBtn.classList.remove('busy');
      input.value = 'Your location';
      input.dataset.lat = pos.coords.latitude; input.dataset.lon = pos.coords.longitude;
      routeStatus.textContent = '';
      if (searchMode === 'near') routeForm.requestSubmit();
    }, err => {
      locateBtn.classList.remove('busy');
      routeStatus.textContent = err.code === 1
        ? 'Location is turned off for this site. Allow it in your browser settings, or type a city instead.'
        : 'Could not get your location. Try again, or type a city instead.';
    }, { enableHighAccuracy: false, timeout: 15000, maximumAge: 300000 });
  });
  attachSuggest(document.getElementById('route-from'));
  attachSuggest(document.getElementById('route-to'));

  // Route mode = From, To and stops. Near mode = one place and a circle around it.
  let searchMode = 'route';
  // Is this park the start, end or center you typed? ("Chiricahua National Park, Arizona")
  // Then it isn't a park "along the way", so it's left off the results.
  const plainName = t => (t || '').toLowerCase().split(',')[0].replace(/[^a-z0-9 ]/g, '').replace(/\s+/g, ' ').trim();
  function isPlacePark(p, places) {
    const name = plainName(p.name);
    return places.some(pl => pl && (pl.parkId === p.id || plainName(pl.label) === name));
  }

  function setMode(mode) {
    searchMode = mode;
    routeForm.classList.toggle('near', mode === 'near');
    document.querySelectorAll('.mode-toggle button').forEach(b => {
      const on = b.dataset.mode === mode;
      b.classList.toggle('on', on); b.setAttribute('aria-pressed', String(on));
    });
    document.getElementById('route-from-tag').textContent = mode === 'near' ? 'Near' : 'From';
    document.getElementById('route-from').setAttribute('aria-label', mode === 'near' ? 'Near' : 'From');
    document.getElementById('route-miles-label').textContent = mode === 'near' ? 'Distance from place' : 'Distance from route';
    milesInput.max = mode === 'near' ? '250' : '100';
    milesValue.textContent = `${milesInput.value} mi`;
    routeStatus.textContent = '';
    if (typeof updateSaveBtn === 'function') updateSaveBtn();
  }
  document.querySelectorAll('.mode-toggle button').forEach(b => b.addEventListener('click', () => setMode(b.dataset.mode)));

  function setPlace(input, pt) {
    input.value = pt.label; input.dataset.lat = pt.lat; input.dataset.lon = pt.lon;
    if (pt.parkId) input.dataset.park = pt.parkId; else delete input.dataset.park;
    if (pt.nights) input.dataset.nights = pt.nights; else delete input.dataset.nights;
  }

  function placeInputs() {
    return [document.getElementById('route-from'), ...routeStops.querySelectorAll('input'), document.getElementById('route-to')];
  }

  async function resolvePlace(input) {
    if (input.dataset.lat) {
      const pt = { label: input.value, lat: Number(input.dataset.lat), lon: Number(input.dataset.lon) };
      if (input.dataset.park) pt.parkId = input.dataset.park;
      if (input.dataset.nights) pt.nights = Number(input.dataset.nights);
      return pt;
    }
    const found = await RouteSearch.geocode(input.value, 1);
    if (!found.length) throw new Error(`Couldn't find "${input.value}". Try a city and state.`);
    input.value = found[0].label; input.dataset.lat = found[0].lat; input.dataset.lon = found[0].lon;
    return found[0];
  }

  routeForm.addEventListener('submit', async e => {
    e.preventDefault();
    if (document.activeElement) document.activeElement.blur();
    if (searchMode === 'near') return searchNear();
    const inputs = placeInputs().filter(i => i.value.trim());
    if (inputs.length < 2) { routeStatus.textContent = 'Enter where you are starting and where you are going.'; return; }
    document.querySelectorAll('.suggest').forEach(x => { x.classList.remove('open'); x.replaceChildren(); });
    let points;
    try {
      routeStatus.textContent = 'Finding places…';
      points = [];
      for (const i of inputs) points.push(await resolvePlace(i));
    } catch (err) {
      routeStatus.textContent = err.message || 'Something went wrong. Try again.';
      return;
    }
    runRoute(points);
  });

  // Get the drive for these places (start, stops, end) and the parks along it.
  async function runRoute(points, opts = {}) {
    const btn = document.getElementById('route-go');
    btn.disabled = true;
    fillRouteForm(points);
    try {
      routeStatus.textContent = 'Getting the driving route…';
      let r;
      try {
        r = await RouteSearch.route(points);
      } catch (err) {
        r = savedRouteFor(points); // offline: use the drive saved with the trip
        if (!r) throw err;
      }
      const maxMiles = Number(milesInput.value);
      const stopIds = new Set(points.map(pt => pt.parkId).filter(Boolean));
      await outlinesForCoords(r.coords);
      const list = RouteSearch.parksNear(r.coords, parks.filter(p => isSearchable(p) && !isPlacePark(p, points)), shapes, maxMiles);
      localStorage.setItem(ROUTE_KEY, JSON.stringify({ mode: 'route', points, maxMiles, tripId: currentTrip }));
      drawRoute(r, points, list, stopIds);
      routeResults = { list, miles: r.miles, hours: r.hours, maxMiles, points, legs: r.legs || [], coords: r.coords, offline: !!r.saved,
        label: `${shortLabel(points[0])} to ${shortLabel(points[points.length - 1])}` };
      if (currentTrip) {
        const t = UserData.getTrips().find(x => x.id === currentTrip);
        if (t) {
          if (r.saved && samePoints(t.points, points) && t.maxMiles === maxMiles) { /* unchanged, offline copy */ }
          else UserData.saveTrip(currentTrip, { name: t.name, points, maxMiles, route: packRoute(r) });
          saveForOffline(list, points);
        } else currentTrip = null;
      }
      collapseSearch(`${tripName() || routeResults.label} · ${maxMiles} mi`);
      routeStatus.textContent = `${Math.round(r.miles)} miles, about ${formatHours(r.hours)} of driving. `
        + `${list.length} ${list.length === 1 ? 'park' : 'parks'} within ${maxMiles} miles.`;
      if (opts.open) openDetail(opts.open); else showRouteResults({ askSave: wantSave });
      wantSave = false;
      renderTrips();
    } catch (err) {
      console.error(err);
      wantSave = false;
      routeStatus.textContent = err.message || 'Something went wrong. Try again.';
    } finally {
      btn.disabled = false;
    }
  }

  const shortLabel = pt => (pt.label || '').split(',')[0];

  // A saved trip keeps a light copy of its drive, so it still opens with no signal.
  const samePoints = (a, b) => a && b && a.length === b.length
    && a.every((p, i) => Math.abs(p.lat - b[i].lat) < 1e-4 && Math.abs(p.lon - b[i].lon) < 1e-4);
  function packRoute(r) {
    return { c: RouteSearch.thin(r.coords, 2).map(([a, b]) => [Math.round(a * 1e4) / 1e4, Math.round(b * 1e4) / 1e4]),
      miles: r.miles, hours: r.hours, legs: r.legs };
  }
  function savedRouteFor(points) {
    const t = UserData.getTrips().find(x => x.route && samePoints(x.points, points));
    return t ? { coords: t.route.c, miles: t.route.miles, hours: t.route.hours, legs: t.route.legs || [], saved: true } : null;
  }

  // Save the photos of a trip's parks on the phone (the park info itself is already saved).
  function saveForOffline(list, points) {
    if (!navigator.onLine || !('caches' in window)) return;
    photosReady.then(async () => {
      const ids = [...points.map(p => p.parkId).filter(Boolean), ...list.map(x => x.park.id)];
      const urls = ids.flatMap(id => ((photos && photos[id]) || []).slice(0, id === ids[0] || points.some(p => p.parkId === id) ? 5 : 1))
        .map(ph => `${ph.u}?maxwidth=900&autorotate=false`);
      const cache = await caches.open('parks-planner-photos');
      for (const u of urls) {
        if (await cache.match(u)) continue;
        try { await cache.put(u, await fetch(u, { mode: 'no-cors' })); } catch (err) { /* skip */ }
      }
    });
  }

  // Send the whole trip, every stop in order, to a maps app for turn-by-turn directions.
  function mapsLinks(points) {
    const here = pt => pt.label === 'Your location';
    // Parks go by name (plus state) so the maps app opens the park itself, not the nearest road.
    const parkName = pt => { const p = parkById.get(pt.parkId); return p ? `${p.name}${p.states && p.states[0] ? `, ${p.states[0]}` : ''}` : pt.label; };
    const spot = pt => (here(pt) ? `${pt.lat},${pt.lon}` : pt.parkId ? parkName(pt) : pt.label);
    const first = points[0], last = points[points.length - 1], mid = points.slice(1, -1);
    const a = new URLSearchParams();
    if (!here(first)) a.append('source', spot(first));
    mid.forEach(pt => a.append('waypoint', spot(pt)));
    a.append('destination', spot(last));
    a.append('mode', 'driving');
    const g = new URLSearchParams({ api: '1', travelmode: 'driving', destination: spot(last) });
    if (!here(first)) g.set('origin', spot(first));
    if (mid.length) g.set('waypoints', mid.map(spot).join('|'));
    return { apple: `https://maps.apple.com/directions?${a}`, google: `https://www.google.com/maps/dir/?${g}` };
  }

  // Put these places back into the From / stops / To boxes.
  function fillRouteForm(points) {
    if (searchMode !== 'route') setMode('route');
    setPlace(document.getElementById('route-from'), points[0]);
    routeStops.replaceChildren();
    points.slice(1, -1).forEach(pt => addStop(pt));
    setPlace(document.getElementById('route-to'), points[points.length - 1]);
  }

  // ----- Trips: a route with stops you can save, reorder and add parks to -----
  let currentTrip = null; // id of the saved trip being shown, if any
  const tripName = () => { const t = currentTrip && UserData.getTrips().find(x => x.id === currentTrip); return t ? t.name : ''; };

  // Where to drive to for a park: its key location closest to the route, else the closest edge point.
  function stopFor(p, near) {
    let best = null;
    (p.locations || []).forEach(l => {
      if (l.lat == null) return;
      const d = Math.hypot(l.lat - near.lat, (l.lon - near.lon) * Math.cos(near.lat * Math.PI / 180));
      if (!best || d < best.d) best = { d, lat: l.lat, lon: l.lon };
    });
    const pt = best && best.d < 0.6 ? best : near;
    return { label: p.name, lat: Number(pt.lat.toFixed(5)), lon: Number(pt.lon.toFixed(5)), parkId: p.id };
  }

  const isStop = id => !!(routeResults && routeResults.points && routeResults.points.some(pt => pt.parkId === id));

  // Slot a park into the drive where it fits: between the two places it sits between along the route.
  function addParkToTrip(id) {
    const p = parkById.get(id);
    if (!p || !routeResults || !routeResults.points || isStop(id)) return;
    let x = routeResults.list.find(r => r.park.id === id);
    if (!x) x = RouteSearch.parksNear(routeResults.coords, [p], shapes, 100000)[0];
    if (!x) return;
    const pts = routeResults.points;
    let at = pts.length - 1, along = 0;
    for (let i = 1; i < pts.length; i++) {
      along += (routeResults.legs[i - 1] || {}).miles || 0;
      if (along >= x.alongMiles) { at = i; break; }
    }
    const next = [...pts.slice(0, at), stopFor(p, x), ...pts.slice(at)];
    runRoute(next, { keepTrip: true });
  }

  function removeStop(i) {
    const pts = routeResults.points.slice();
    pts.splice(i, 1);
    runRoute(pts, { keepTrip: true });
  }

  function moveStop(i, dir) {
    const pts = routeResults.points.slice();
    const j = i + dir;
    if (j <= 0 || j >= pts.length - 1) return;
    [pts[i], pts[j]] = [pts[j], pts[i]];
    runRoute(pts, { keepTrip: true });
  }

  // ----- Splitting a trip into days: each stop can be somewhere you spend the night -----
  const MAX_NIGHTS = 7;
  const DAY_HOURS = 6; // "Suggest days" keeps each day's driving under this where the stops allow
  function setNights(nights) { // nights: one number per place in the trip
    routeResults.points = routeResults.points.map((pt, i) => {
      const { nights: was, ...rest } = pt;
      return nights[i] ? { ...rest, nights: nights[i] } : rest;
    });
    const { points, maxMiles } = routeResults;
    fillRouteForm(points);
    localStorage.setItem(ROUTE_KEY, JSON.stringify({ mode: 'route', points, maxMiles, tripId: currentTrip }));
    const t = currentTrip && UserData.getTrips().find(x => x.id === currentTrip);
    if (t) { const { id, ...trip } = t; UserData.saveTrip(id, { ...trip, points }); }
    const top = detailBody.scrollTop, size = ['peek', 'min'].find(c => detail.classList.contains(c));
    showRouteResults();
    setSheet(size); // stay where you were
    detailBody.scrollTop = top;
  }
  function suggestDays() {
    const pts = routeResults.points, legs = routeResults.legs || [];
    const nights = pts.map(() => 0);
    let today = 0;
    legs.forEach((leg, i) => {
      if (i > 0 && today + leg.hours > DAY_HOURS) { nights[i] = pts[i].nights || 1; today = 0; }
      today += leg.hours;
    });
    return nights;
  }

  // The trip box at the top of the route results: each place, the drive between them, and Save.
  // ----- Sharing a trip: the whole trip rides in the link, nothing is uploaded -----
  const b64url = str => btoa(unescape(encodeURIComponent(str))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
  const unb64url = str => decodeURIComponent(escape(atob(str.replace(/-/g, '+').replace(/_/g, '/'))));
  function shareLink() {
    const data = { n: tripName() || routeResults.label, m: routeResults.maxMiles,
      p: routeResults.points.map(pt => [pt.label, +(+pt.lat).toFixed(4), +(+pt.lon).toFixed(4), pt.parkId || 0, ...(pt.nights ? [pt.nights] : [])]) };
    return `${location.origin}${location.pathname}#trip=${b64url(JSON.stringify(data))}`;
  }
  async function shareTrip(btn) {
    const url = shareLink(), title = tripName() || routeResults.label;
    if (navigator.share) {
      try { await navigator.share({ title, text: `Trip: ${title}`, url }); return; } catch (err) { if (err && err.name === 'AbortError') return; }
    }
    try {
      await navigator.clipboard.writeText(url);
      btn.textContent = 'Link copied ✓';
    } catch (err) {
      window.prompt('Copy this link:', url); // last resort
    }
    setTimeout(() => { btn.textContent = 'Share trip'; }, 2500);
  }
  let sharedName = '';
  function openSharedTrip() {
    const m = location.hash.match(/^#trip=([A-Za-z0-9_-]+)/);
    if (!m) return;
    history.replaceState(null, '', location.pathname + location.search);
    try {
      const d = JSON.parse(unb64url(m[1]));
      const points = (d.p || []).map(([label, lat, lon, parkId, nights]) => ({ label, lat, lon, ...(parkId ? { parkId } : {}),
        ...(nights > 0 ? { nights: Math.min(MAX_NIGHTS, Math.round(nights)) } : {}) }));
      if (points.length < 2) return;
      currentTrip = null;
      sharedName = String(d.n || '').slice(0, 80);
      milesInput.value = d.m || 30;
      milesValue.textContent = `${milesInput.value} mi`;
      showView('map');
      runRoute(points).then(() => { if (routeResults) showRouteResults({ askSave: true }); });
    } catch (err) {
      console.warn('Could not open shared trip', err);
    }
  }

  function tripSection(askSave) {
    const pts = routeResults.points || [];
    const legs = routeResults.legs || [];
    const rows = [];
    const split = pts.some(pt => pt.nights);
    let day = 1;
    // The heading for a day of driving: from place i to the next night (or the end).
    const dayRow = i => {
      let hours = 0, miles = 0, j = i;
      do { hours += (legs[j] || {}).hours || 0; miles += (legs[j] || {}).miles || 0; j++; } while (j < pts.length - 1 && !pts[j].nights);
      return el('li', { class: 'trip-day' }, [el('strong', { text: `Day ${day}` }),
        el('span', { class: 'muted small', text: `${formatHours(hours)} driving · ${Math.round(miles)} mi` })]);
    };
    if (split) rows.push(dayRow(0));
    pts.forEach((pt, i) => {
      const end = i === 0 || i === pts.length - 1;
      rows.push(el('li', { class: 'trip-stop' + (end ? ' end' : '') }, [
        el('span', { class: 'trip-dot ' + (i === 0 ? 'from' : i === pts.length - 1 ? 'to' : 'stop') }),
        pt.parkId
          ? el('button', { type: 'button', class: 'link-button trip-name', text: shortLabel(pt), onclick: () => openDetail(pt.parkId) })
          : el('span', { class: 'trip-name', text: shortLabel(pt) }),
        end ? null : el('span', { class: 'trip-tools' }, [
          i > 1 ? el('button', { type: 'button', class: 'icon-button small', 'aria-label': 'Move earlier', text: '↑', onclick: () => moveStop(i, -1) }) : null,
          i < pts.length - 2 ? el('button', { type: 'button', class: 'icon-button small', 'aria-label': 'Move later', text: '↓', onclick: () => moveStop(i, 1) }) : null,
          el('button', { type: 'button', class: 'icon-button small', 'aria-label': 'Remove stop', text: '✕', onclick: () => removeStop(i) }),
        ].filter(Boolean)),
      ].filter(Boolean)));
      if (!end) {
        const sel = el('select', { 'aria-label': `Nights at ${shortLabel(pt)}` }, Array.from({ length: MAX_NIGHTS + 1 }, (_, n) =>
          el('option', { value: n, text: n === 0 ? 'Just stopping' : n === 1 ? 'Stay 1 night' : `Stay ${n} nights` })));
        sel.value = String(pt.nights || 0);
        sel.addEventListener('change', () => setNights(pts.map((x, k) => (k === i ? Number(sel.value) : x.nights || 0))));
        rows.push(el('li', { class: `trip-nights${pt.nights ? ' on' : ''}` }, sel));
      }
      if (pt.nights && !end) {
        const free = pt.nights - 1; // whole days there before driving on
        if (free) rows.push(el('li', { class: 'trip-day' }, [el('strong', { text: free === 1 ? `Day ${day + 1}` : `Days ${day + 1} to ${day + free}` }),
          el('span', { class: 'muted small', text: `at ${shortLabel(pt)}` })]));
        day += pt.nights;
        rows.push(dayRow(i));
      }
      const leg = legs[i];
      if (leg && i < pts.length - 1) rows.push(el('li', { class: 'trip-leg muted small', text: `${formatHours(leg.hours)} · ${Math.round(leg.miles)} mi` }));
    });

    const saveRow = el('div', { class: 'trip-save' });
    const showSaved = () => saveRow.replaceChildren(
      el('span', { class: 'small', text: `✓ Saved as "${tripName()}"` }),
      el('button', { type: 'button', class: 'link-button small', text: 'Rename', onclick: () => askName(tripName()) }));
    const askName = (value) => {
      const input = el('input', { type: 'text', class: 'trip-name-input', placeholder: 'Trip name', 'aria-label': 'Trip name', value: value || sharedName || routeResults.label });
      const save = () => {
        const name = input.value.trim() || routeResults.label;
        sharedName = '';
        currentTrip = UserData.saveTrip(currentTrip, { name, points: routeResults.points, maxMiles: routeResults.maxMiles,
          route: packRoute(routeResults) });
        saveForOffline(routeResults.list, routeResults.points);
        localStorage.setItem(ROUTE_KEY, JSON.stringify({ mode: 'route', points: routeResults.points, maxMiles: routeResults.maxMiles, tripId: currentTrip }));
        collapseSearch(`${name} · ${routeResults.maxMiles} mi`);
        renderTrips();
        showSaved();
        if (isPhone()) setSheet('peek');
      };
      input.addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); save(); } });
      saveRow.replaceChildren(input, el('button', { type: 'button', class: 'primary small', text: 'Save', onclick: save }));
      input.focus(); input.select();
    };
    if (askSave) setTimeout(() => askName(tripName()), 0);
    else if (tripName()) showSaved();
    else saveRow.replaceChildren(el('button', { type: 'button', class: 'button small', text: 'Save this trip', onclick: () => askName() }));

    return el('section', { class: 'trip-box' }, [
      el('h3', { text: tripName() || (sharedName ? `Shared trip: ${sharedName}` : 'Your trip') }),
      el('ol', { class: 'trip-stops' }, rows),
      el('p', { class: 'muted small', text: `Total: ${Math.round(routeResults.miles)} mi, about ${formatHours(routeResults.hours)} of driving${split ? ` over ${day} days` : ''}.`
        + (routeResults.offline ? ' (Saved copy, you are offline.)' : '') }),
      daysRow(pts, legs, split),
      (() => { const l = mapsLinks(pts); return el('div', { class: 'trip-open' }, [
        el('button', { type: 'button', class: 'link-button small trip-clear', text: 'Clear route',
          onclick: () => document.getElementById('route-clear').click() }),
        el('a', { class: 'button small', href: l.apple, target: '_blank', rel: 'noopener', text: 'Open in Apple Maps' }),
        el('a', { class: 'link-button small', href: l.google, target: '_blank', rel: 'noopener', text: 'Google Maps' }),
        (() => { const b = el('button', { type: 'button', class: 'link-button small trip-share', text: 'Share trip' });
          b.addEventListener('click', () => shareTrip(b)); return b; })(),
      ]); })(),
      saveRow,
    ]);
  }

  function daysRow(pts, legs, split) {
    if (split) return el('button', { type: 'button', class: 'link-button small trip-days', text: 'Undo days', onclick: () => setNights(pts.map(() => 0)) });
    if (legs.reduce((t, l) => t + l.hours, 0) <= DAY_HOURS) return null;
    if (pts.length < 3 || !suggestDays().some(Boolean)) {
      return el('p', { class: 'muted small', text: 'To split this drive into days, add a stop along the way, then pick how many nights you stay there.' });
    }
    return el('button', { type: 'button', class: 'button small trip-days', text: 'Split into days', onclick: () => setNights(suggestDays()) });
  }

  // Save trip button by the search box (and in the folded search bar on phones).
  const saveBtn = document.getElementById('route-save');
  let wantSave = false;
  function updateSaveBtn() {
    const filled = placeInputs().filter(i => i.value.trim()).length >= 2;
    saveBtn.hidden = searchMode !== 'route' || !filled;
    const saved = !!tripName() && !!routeResults;
    saveBtn.textContent = saved ? '★ Saved' : '☆ Save trip';
    saveBtn.classList.toggle('saved', saved);
  }
  saveBtn.addEventListener('click', () => {
    if (routeResults && routeResults.points) { showRouteResults({ askSave: true }); return; }
    wantSave = true;
    routeForm.requestSubmit();
  });
  routeForm.addEventListener('input', updateSaveBtn);

  // Saved trips, listed under the search box.
  const tripsBox = document.getElementById('route-trips');
  function renderTrips() {
    const trips = UserData.getTrips();
    updateSaveBtn();
    tripsBox.hidden = !trips.length;
    tripsBox.replaceChildren(
      el('span', { class: 'muted small', text: 'My trips:' }),
      ...trips.map(t => {
        const del = el('button', { type: 'button', class: 'trip-chip-x', 'aria-label': `Delete ${t.name}`, text: '✕' });
        del.addEventListener('click', e => {
          e.stopPropagation();
          if (del.dataset.sure) {
            UserData.deleteTrip(t.id);
            if (currentTrip === t.id) currentTrip = null;
            renderTrips();
            if (routeResults && routeResults.points) showRouteResults();
          } else { del.dataset.sure = '1'; del.textContent = 'Delete?'; setTimeout(() => { delete del.dataset.sure; del.textContent = '✕'; }, 3000); }
        });
        return el('span', { class: 'trip-chip' + (t.id === currentTrip ? ' on' : '') }, [
          el('button', { type: 'button', class: 'trip-chip-name', text: t.name, onclick: () => openTrip(t) }), del]);
      }),
    );
  }

  function openTrip(t) {
    currentTrip = t.id;
    milesInput.value = t.maxMiles || 30;
    milesValue.textContent = `${milesInput.value} mi`;
    runRoute(t.points, { keepTrip: true });
  }

  // After a search on a phone, fold the search box into one line; tap it to edit.
  const routeSummary = document.getElementById('route-summary');
  function collapseSearch(text) {
    routeSummary.querySelector('span').textContent = text;
    routeForm.classList.add('collapsed');
    setTimeout(() => map.invalidateSize(), 50);
  }
  routeSummary.addEventListener('click', () => {
    routeForm.classList.remove('collapsed');
    setTimeout(() => map.invalidateSize(), 50);
  });

  async function searchNear() {
    const input = document.getElementById('route-from');
    if (!input.value.trim()) { routeStatus.textContent = 'Enter a city or address.'; return; }
    const btn = document.getElementById('route-go');
    btn.disabled = true;
    document.querySelectorAll('.suggest').forEach(x => { x.classList.remove('open'); x.replaceChildren(); });
    try {
      routeStatus.textContent = 'Finding the place…';
      const pt = await resolvePlace(input);
      const maxMiles = Number(milesInput.value);
      await outlinesForCoords([[pt.lat - 2, pt.lon - 3], [pt.lat + 2, pt.lon + 3]]);
      const list = RouteSearch.parksNear([[pt.lat, pt.lon], [pt.lat, pt.lon]], parks.filter(p => isSearchable(p) && !isPlacePark(p, [pt])), shapes, maxMiles);
      localStorage.setItem(ROUTE_KEY, JSON.stringify({ mode: 'near', points: [pt], maxMiles }));
      drawCircle(pt, maxMiles, list);
      routeResults = { mode: 'near', center: { lat: pt.lat, lon: pt.lon }, list, maxMiles, label: pt.label === 'Your location' ? 'you' : pt.label.split(',')[0] };
      collapseSearch(`Near ${routeResults.label} · ${maxMiles} mi`);
      routeStatus.textContent = `${list.length} ${list.length === 1 ? 'park' : 'parks'} within ${maxMiles} miles of ${routeResults.label}.`;
      showRouteResults();
    } catch (err) {
      console.error(err);
      routeStatus.textContent = err.message || 'Something went wrong. Try again.';
    } finally {
      btn.disabled = false;
    }
  }

  // Tapping inside the search circle (not on a park) brings the results back.
  // Tapping the map itself (not a park or the route):
  //  inside a Location circle -> back to its results; anywhere else -> let go of the open park.
  map.on('click', e => {
    if (Date.now() - lastParkTap < 400) return;
    const c = routeResults && routeResults.mode === 'near' && routeResults.center;
    if (c && map.distance(e.latlng, [c.lat, c.lon]) <= routeResults.maxMiles * 1609.34) {
      setSelected(null);
      showRouteResults();
      return;
    }
    if (!selectedId) return;
    if (routeResults) {
      setSelected(null);
      showRouteResults();
      if (isPhone()) setSheet('min');
    } else {
      closeDetail();
    }
  });

  function drawCircle(pt, maxMiles, list) {
    routeLayer.clearLayers();
    const circle = L.circle([pt.lat, pt.lon], { radius: maxMiles * 1609.34, color: '#5b3a8c', weight: 2.5,
      fillColor: '#5b3a8c', fillOpacity: 0.06, interactive: false }).addTo(routeLayer);
    L.circleMarker([pt.lat, pt.lon], { radius: 7, color: '#fff', weight: 2.5, fillColor: '#5b3a8c', fillOpacity: 1 })
      .bindTooltip(pt.label).on('click', () => { lastParkTap = Date.now(); showRouteResults(); }).addTo(routeLayer);
    routeIds = new Set(routeVisible(list).map(x => x.park.id));
    parkById.forEach(p => refreshMarker(p.id));
    showView('map');
    setTimeout(() => map.fitBounds(circle.getBounds(), fitPad(20)), 260);
  }

  document.getElementById('route-clear').addEventListener('click', () => {
    // The form opens up and the map box moves; keep looking at the same place.
    const keepCenter = map.getCenter(), keepZoom = map.getZoom();
    routeLayer.clearLayers();
    routeResults = null; routeIds = null; currentTrip = null;
    routeForm.classList.remove('collapsed');
    renderTrips();
    parkById.forEach(p => refreshMarker(p.id));
    routeStatus.textContent = '';
    routeStops.replaceChildren();
    placeInputs().forEach(i => { i.value = ''; delete i.dataset.lat; delete i.dataset.lon; });
    localStorage.removeItem(ROUTE_KEY);
    closeDetail();
    requestAnimationFrame(() => { map.invalidateSize({ pan: false }); map.setView(keepCenter, keepZoom, { animate: false }); });
    setTimeout(() => { map.invalidateSize({ pan: false }); map.setView(keepCenter, keepZoom, { animate: false }); }, 350);
  });

  function formatHours(h) {
    const hrs = Math.floor(h), mins = Math.round((h - hrs) * 60);
    return hrs ? `${hrs} hr ${mins} min` : `${mins} min`;
  }

  function drawRoute(r, points, list, stopIds) {
    routeLayer.clearLayers();
    const line = L.polyline(r.coords, { color: '#ffffff', weight: 8, opacity: 0.9, interactive: false }).addTo(routeLayer);
    L.polyline(r.coords, { color: '#5b3a8c', weight: 4.5, opacity: 0.95, interactive: false }).addTo(routeLayer);
    // A wide invisible line on top, so the route is easy to tap: it brings the results back.
    if (!map.getPane('routeHit')) map.createPane('routeHit').style.zIndex = 350; // below parks, so parks win taps
    L.polyline(r.coords, { color: '#000', weight: 22, opacity: 0, pane: 'routeHit' })
      .on('click', () => { lastParkTap = Date.now(); showRouteResults(); }).addTo(routeLayer);
    points.forEach((pt, i) => {
      const last = i === points.length - 1;
      if (i > 0 && !last) {
        // Stops: a numbered pin with the place's name beside it.
        L.marker([pt.lat, pt.lon], { pane: 'markerPane', zIndexOffset: 1000, icon: L.divIcon({ className: 'stop-pin', html: `<span>${i}</span>`, iconSize: [24, 24], iconAnchor: [12, 12] }) })
          .bindTooltip(shortLabel(pt), { permanent: true, direction: 'right', offset: [12, 0], className: 'stop-label' })
          .on('click', () => { lastParkTap = Date.now(); if (pt.parkId) openDetail(pt.parkId); else showRouteResults(); }).addTo(routeLayer);
        return;
      }
      L.circleMarker([pt.lat, pt.lon], { radius: 7, color: '#fff', weight: 2.5, fillColor: i === 0 ? '#2f7a42' : last ? '#a33a2a' : '#5b3a8c', fillOpacity: 1 })
        .bindTooltip(`${i === 0 ? 'From' : last ? 'To' : 'Stop'}: ${shortLabel(pt)}`).on('click', () => { lastParkTap = Date.now(); showRouteResults(); }).addTo(routeLayer);
    });
    routeIds = new Set([...routeVisible(list).map(x => x.park.id), ...(stopIds || [])]);
    parkById.forEach(p => refreshMarker(p.id));
    showView('map');
    setTimeout(() => map.fitBounds(line.getBounds(), fitPad(30)), 260);
  }

  function showRouteResults(opts = {}) {
    if (!routeResults) return;
    const prefs = UserData.getPrefs();
    const hasPrefs = Match.hasAny(prefs, groups);
    const hiddenCount = routeResults.list.length - routeVisible(routeResults.list).length;
    const rows = routeVisible(routeResults.list).map(x => ({ ...x, m: hasPrefs ? Match.score(x.park, prefs, groups) : null }));
    const kindsRow = routeResults.list.some(x => routeKindOf(x.park)) ? el('div', { class: 'route-kinds' }, [
      el('span', { class: 'muted small', text: 'Show:' }),
      ...ROUTE_KINDS.map(([k, label]) => {
        const cb = el('input', { type: 'checkbox' });
        cb.checked = (settings.routeKinds || {})[k] !== false;
        cb.addEventListener('change', () => {
          settings.routeKinds = { ...(settings.routeKinds || {}), [k]: cb.checked };
          saveSettings();
          const keep = new Set(routeVisible(routeResults.list).map(x => x.park.id));
          (routeIds || new Set()).forEach(id => { if (!routeResults.list.some(x => x.park.id === id)) keep.add(id); }); // trip stops stay
          routeIds = keep;
          parkById.forEach(pk => refreshMarker(pk.id));
          showRouteResults();
        });
        return el('label', { class: 'route-kind' }, [cb, el('span', { text: label })]);
      }),
    ]) : null;
    const near = routeResults.mode === 'near';
    const sortBy = hasPrefs ? routeSort : 'along';
    rows.sort(sortBy === 'match'
      ? (a, b) => (b.m ? b.m.pct : 0) - (a.m ? a.m.pct : 0) || a.miles - b.miles
      : near ? (a, b) => a.miles - b.miles : (a, b) => a.alongMiles - b.alongMiles);
    const sortSel = el('select', { 'aria-label': 'Sort route results' }, [
      el('option', { value: 'match', text: 'Best match first' }),
      el('option', { value: 'along', text: near ? 'Closest first' : 'In order along the route' }),
    ]);
    sortSel.value = sortBy;
    sortSel.disabled = !hasPrefs;
    sortSel.addEventListener('change', () => { routeSort = sortSel.value; showRouteResults(); });
    detailBody.replaceChildren(...[
      near ? null : tripSection(opts.askSave),
      el('h2', { text: near ? `Parks near ${routeResults.label}` : 'Parks along your route' }),
      el('p', { class: 'muted small', text: near ? `${rows.length} ${rows.length === 1 ? 'park' : 'parks'} within ${routeResults.maxMiles} mi`
        : `${routeResults.label} · ${Math.round(routeResults.miles)} mi · ${rows.length} ${rows.length === 1 ? 'park' : 'parks'} within ${routeResults.maxMiles} mi` }),
      kindsRow,
      hiddenCount ? el('p', { class: 'muted small', text: `${hiddenCount} hidden by the switches above.` }) : null,
      hasPrefs ? sortSel : el('p', { class: 'muted small', text: 'Set your Preferences to rank these by match.' }),
      near ? null : el('p', { class: 'muted small', text: 'Tap + to add a park to your trip. It goes in where it fits along the drive.' }),
      el('ul', { class: 'route-list' }, rows.map(x => {
        const mine = UserData.getPark(x.park.id);
        return el('li', { class: 'route-item' }, [el('button', { type: 'button', class: 'route-row', onclick: () => openDetail(x.park.id) }, [
          el('span', { class: 'route-row-main' }, [
            el('span', { class: 'park-name', text: x.park.name }),
            el('span', { class: 'muted small', text: (near
              ? (x.miles < 0.5 ? 'Right here' : `${Math.round(x.miles)} mi away${x.access ? ' (nearest way in)' : ''}`)
              : `${x.miles < 0.5 ? (x.access ? 'Way in on the route' : 'On the route') : `${Math.round(x.miles)} mi off route${x.access ? ' to nearest way in' : ''}`} · at mile ${Math.round(x.alongMiles)}`)
              + `${mine.visited ? ' · Visited' : ''}${mine.want ? ' · Want to visit' : ''}` }),
          ]),
          x.m ? el('span', { class: `badge match ${matchClass(x.m.pct)}`, text: `${x.m.pct}%` }) : null,
        ]), near ? null : el('button', { type: 'button', class: 'add-stop-btn', title: 'Add to trip', 'aria-label': `Add ${x.park.name} to trip`,
          text: '+', onclick: () => addParkToTrip(x.park.id) })].filter(Boolean));
      })),
      ...(rows.length ? [] : [el('p', { text: `No parks that close to this ${near ? 'place' : 'route'}. Try a bigger distance.` })]),
    ].filter(Boolean));
    setSelected(null);
    sheetTitle.textContent = near ? `${rows.length} ${rows.length === 1 ? 'park' : 'parks'} near ${routeResults.label}` : `${rows.length} ${rows.length === 1 ? 'park' : 'parks'} along your route`;
    setPanelOpen(true, 'peek');
    detailBody.scrollTop = 0;
  }

  // Bring back the last search's places (without re-running it).
  renderTrips();
  (function restoreRoute() {
    try {
      const saved = JSON.parse(localStorage.getItem(ROUTE_KEY) || 'null');
      if (!saved || !saved.points || !saved.points.length) return;
      const set = setPlace;
      if (saved.tripId && UserData.getTrips().some(t => t.id === saved.tripId)) currentTrip = saved.tripId;
      if (saved.mode === 'near') {
        setMode('near');
        set(document.getElementById('route-from'), saved.points[0]);
        milesInput.value = saved.maxMiles || 30;
        milesValue.textContent = `${milesInput.value} mi`;
        return;
      }
      if (saved.points.length < 2) return;
      set(document.getElementById('route-from'), saved.points[0]);
      saved.points.slice(1, -1).forEach(pt => addStop(pt));
      set(document.getElementById('route-to'), saved.points[saved.points.length - 1]);
      milesInput.value = saved.maxMiles || 30;
      milesValue.textContent = `${milesInput.value} mi`;
    } catch (err) { /* ignore */ }
  })();
  updateSaveBtn();

  // Keep the side panel below the top bar.
  function syncTopbar() {
    document.documentElement.style.setProperty('--topbar-h', `${document.querySelector('.topbar').offsetHeight}px`);
  }
  window.addEventListener('resize', syncTopbar);
  syncTopbar();

  // ----- Settings -----
  const trailsBox = document.getElementById('set-trails');
  trailsBox.checked = settings.showTrails;
  trailsBox.addEventListener('change', () => {
    settings.showTrails = trailsBox.checked;
    saveSettings();
    refreshShown();
  });
  const riversBox = document.getElementById('set-rivers');
  riversBox.checked = settings.showRivers;
  riversBox.addEventListener('change', () => {
    settings.showRivers = riversBox.checked;
    saveSettings();
    refreshShown();
  });
  const areasBox = document.getElementById('set-areas');
  areasBox.checked = settings.allAreas;
  areasBox.addEventListener('change', () => {
    settings.allAreas = areasBox.checked;
    saveSettings();
    applyTrailSetting();
  });
  const landsBox = document.getElementById('set-lands');
  landsBox.checked = settings.showLands;
  landsBox.addEventListener('change', () => {
    settings.showLands = landsBox.checked;
    saveSettings();
    refreshShown();
  });  const stateBox = document.getElementById('set-state');
  stateBox.checked = settings.showState;
  stateBox.addEventListener('change', () => {
    settings.showState = stateBox.checked;
    saveSettings();
    refreshShown();
  });
  const parkwaysBox = document.getElementById('set-parkways');
  parkwaysBox.checked = settings.showParkways;
  parkwaysBox.addEventListener('change', () => {
    settings.showParkways = parkwaysBox.checked;
    saveSettings();
    refreshShown();
  });
  function refreshShown() {
    matchCache = null;
    renderMarkers();
    applyTrailSetting();
    renderList();
  }

  // Hide weak matches on the map
  const minBox = document.getElementById('set-minmatch');
  const minValue = document.getElementById('set-minmatch-value');
  const minNote = document.getElementById('set-minmatch-note');
  function showMinMatch() {
    minValue.textContent = settings.minMatch ? `${settings.minMatch}%` : 'Off';
    minNote.hidden = !settings.minMatch || Match.hasAny(UserData.getPrefs(), groups);
  }
  minBox.value = settings.minMatch;
  showMinMatch();
  let minTimer = null;
  minBox.addEventListener('input', () => {
    settings.minMatch = Number(minBox.value);
    saveSettings();
    showMinMatch();
    clearTimeout(minTimer);
    minTimer = setTimeout(refreshShown, 150);
  });
  // Fade weaker matches on the map
  const fadeBox = document.getElementById('set-fade');
  const fadeValue = document.getElementById('set-fade-value');
  const showFade = () => { fadeValue.textContent = settings.fadeBelow ? `${settings.fadeBelow}%` : 'Off'; };
  fadeBox.value = settings.fadeBelow;
  showFade();
  let fadeTimer = null;
  fadeBox.addEventListener('input', () => {
    settings.fadeBelow = Number(fadeBox.value);
    saveSettings();
    showFade();
    clearTimeout(fadeTimer);
    fadeTimer = setTimeout(() => {
      restyleDots();
      restyleOutlines();
    }, 100);
  });

  // Preferences or marks changed: weak-match hiding needs a fresh look.
  let prefTimer = null;
  let hadMust = false;
  let lastPrefs = '', scoresChanged = false;
  UserData.onChange(() => {
    // Scores only change with the preferences, not when a park is marked or a note is typed.
    const now = JSON.stringify(UserData.getPrefs());
    if (now !== lastPrefs) { matchCache = null; mustCache = null; lastPrefs = now; scoresChanged = true; }
    clearTimeout(prefTimer);
    prefTimer = setTimeout(() => {
      restyleDots();
      restyleOutlines();
      if (settings.minMatch || mustList().length || hadMust) { updateDots(); applyTrailSetting(); showMinMatch(); }
      else if (scoresChanged) { updateDots(); applyTrailSetting(); } // other countries' highlights go by match
      else if (map.getZoom() <= FAR_ZOOM) updateDots(); // so does the zoomed-out view
      scoresChanged = false;
      hadMust = mustList().length > 0;
    }, 300);
  });

  // Light / dark look
  const darkQuery = window.matchMedia('(prefers-color-scheme: dark)');
  const themeMeta = document.querySelector('meta[name=theme-color]');
  function applyTheme() {
    const dark = settings.theme === 'dark' || (settings.theme === 'auto' && darkQuery.matches);
    document.documentElement.dataset.theme = dark ? 'dark' : 'light';
    if (themeMeta) themeMeta.content = dark ? '#16241b' : '#2f5d3a';
    document.querySelectorAll('#set-theme button').forEach(b => b.classList.toggle('on', b.dataset.theme === settings.theme));
    restyleOutlines();
    setBasemap();
  }
  const detailBox = document.getElementById('set-detailed');
  detailBox.checked = settings.detailedMap;
  detailBox.addEventListener('change', () => {
    settings.detailedMap = detailBox.checked;
    saveSettings();
    setBasemap();
  });
  document.querySelectorAll('#set-theme button').forEach(b => b.addEventListener('click', () => {
    settings.theme = b.dataset.theme;
    saveSettings();
    applyTheme();
  }));
  darkQuery.addEventListener('change', applyTheme);
  applyTheme();

  // ----- Data -----
  async function loadParks() {
    const status = document.getElementById('list-status');
    try {
      const landsP = fetch('data/lands.json', { cache: 'no-cache' }).then(r => (r.ok ? r.json() : { parks: [] })).catch(() => ({ parks: [] }));
      const stateP = fetch('data/state_parks.json', { cache: 'no-cache' }).then(r => (r.ok ? r.json() : { parks: [] })).catch(() => ({ parks: [] }));
      const canadaP = fetch('data/canada_parks.json', { cache: 'no-cache' }).then(r => (r.ok ? r.json() : { parks: [] })).catch(() => ({ parks: [] }));
      const europeP = fetch('data/europe_parks.json', { cache: 'no-cache' }).then(r => (r.ok ? r.json() : { parks: [] })).catch(() => ({ parks: [] }));
      const worldParksP = fetch('data/world_parks.json', { cache: 'no-cache' }).then(r => (r.ok ? r.json() : { parks: [] })).catch(() => ({ parks: [] }));
      const heritageP = fetch('data/heritage_parks.json', { cache: 'no-cache' }).then(r => (r.ok ? r.json() : { parks: [] })).catch(() => ({ parks: [] }));
      const res = await fetch('data/parks.json', { cache: 'no-cache' });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const payload = await res.json();
      parks = [...(payload.parks || []), ...((await landsP).parks || []), ...((await stateP).parks || []), ...((await canadaP).parks || []), ...((await europeP).parks || [])];
      parks.push(...((await worldParksP).parks || []));
      const heritage = await heritageP;
      heritageOf = heritage.existing || {};
      parks.push(...(heritage.parks || []));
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
    loadOutlines().finally(openSharedTrip);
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

  // ----- Sync -----
  const syncStatus = document.getElementById('sync-status');
  const syncIn = document.getElementById('sync-signin');
  const syncOut = document.getElementById('sync-signout');
  const syncBtn = document.getElementById('sync-now');
  syncIn.addEventListener('click', () => Sync.signIn());
  syncOut.addEventListener('click', () => Sync.signOut());
  syncBtn.addEventListener('click', () => Sync.syncNow());
  Sync.onStatus(s => {
    const signedIn = !!s.email;
    syncIn.hidden = signedIn || s.state === 'off' || s.state === 'loading';
    syncOut.hidden = !signedIn;
    syncBtn.hidden = !signedIn;
    const when = s.lastSynced ? s.lastSynced.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }) : '';
    const text = {
      off: 'Sync is not set up yet.',
      loading: 'Starting sync…',
      'signed-out': 'Not signed in. Your data is only on this device.',
      syncing: `Signed in as ${s.email}. Syncing…`,
      synced: `Signed in as ${s.email}. Synced at ${when}.`,
      offline: `Signed in as ${s.email}. Offline, will sync when you are back online.`,
      error: `${s.email ? `Signed in as ${s.email}. ` : ''}Sync problem: ${s.error}`,
    }[s.state] || '';
    syncStatus.textContent = text;
    syncStatus.dataset.state = s.state;
  });
  Sync.onApplied(() => {
    matchCache = null;
    renderTrips();
    renderBackupSummary();
    renderMarkers();
    renderList();
    renderPrefs();
  });
  Sync.start();

  document.getElementById('app-version').textContent = APP_VERSION;

  if ('serviceWorker' in navigator) {
    window.addEventListener('load', () => {
      navigator.serviceWorker.register('sw.js').catch(err => console.warn('Service worker failed', err));
    });
  }

  loadParks();
  extrasReady = loadExtras();
})();
