// Personal data (visited, want to visit, notes, preferences) lives in the
// browser's localStorage, kept apart from the park data so a park data
// refresh never touches it.
(function () {
  const KEY = 'parksPlanner.user.v1';
  const FORMAT = 'parks-planner-backup';

  function empty() {
    return { version: 1, parks: {}, prefs: {}, trips: {}, updatedAt: null };
  }

  // The saved text is only read again after it changes: checking thousands of parks asks for it each time.
  let cache = null;
  window.addEventListener('storage', () => { cache = null; }); // changed in another tab
  function load() {
    if (!cache) cache = read();
    return cache;
  }

  function read() {
    try {
      const raw = localStorage.getItem(KEY);
      if (!raw) return empty();
      const data = JSON.parse(raw);
      return { ...empty(), ...data, parks: data.parks || {}, prefs: data.prefs || {}, trips: data.trips || {} };
    } catch (err) {
      console.error('Could not read saved data', err);
      return empty();
    }
  }

  const listeners = [];
  function onChange(fn) { listeners.push(fn); }

  // A change made on this device: save it and tell sync.
  function save(data) {
    data.updatedAt = new Date().toISOString();
    cache = null;
    localStorage.setItem(KEY, JSON.stringify(data));
    listeners.forEach(fn => { try { fn(data); } catch (err) { console.error(err); } });
  }

  // Data that came from another device: save it without sending it back out.
  function replace(data) {
    cache = null;
    localStorage.setItem(KEY, JSON.stringify({ ...empty(), ...data }));
  }

  // Combine two copies: each park keeps its most recently changed version,
  // and preferences come from whichever copy changed them last.
  function merge(a, b) {
    a = { ...empty(), ...(a || {}) }; b = { ...empty(), ...(b || {}) };
    const parks = { ...a.parks };
    Object.entries(b.parks || {}).forEach(([id, entry]) => {
      const mine = parks[id];
      if (!mine || (entry.t || 0) > (mine.t || 0)) parks[id] = entry;
    });
    // Trips work the same way; a deleted trip stays as a marker so the delete syncs too.
    const trips = { ...(a.trips || {}) };
    Object.entries(b.trips || {}).forEach(([id, entry]) => {
      const mine = trips[id];
      if (!mine || (entry.t || 0) > (mine.t || 0)) trips[id] = entry;
    });
    const aPrefs = a.prefs && Object.keys(a.prefs).length, bPrefs = b.prefs && Object.keys(b.prefs).length;
    let prefs = a.prefs, prefsAt = a.prefsAt || 0;
    if (bPrefs && (!aPrefs || (b.prefsAt || 0) > prefsAt)) { prefs = b.prefs; prefsAt = b.prefsAt || 0; }
    return { version: 1, parks, prefs, prefsAt, trips, updatedAt: [a.updatedAt, b.updatedAt].filter(Boolean).sort().pop() || null };
  }

  function getPark(id) {
    return load().parks[id] || { visited: false, want: false, notes: '' };
  }

  function setPark(id, changes) {
    const data = load();
    data.parks[id] = { ...getPark(id), ...changes, t: Date.now() };
    save(data);
  }

  // prefs: { cats: {catId: 0-10}, subs: {subId: 0-10}, must: {catId: true} }
  // A sub-category appears in subs only once the person has set it; until then
  // it follows its category's value.
  function getPrefs() {
    const p = load().prefs || {};
    const cats = { ...(p.cats || {}) };
    const subs = { ...(p.subs || {}) };
    if (p.subsOn) {
      // Older format filled every sub with the category value when Details opened.
      Object.keys(subs).forEach(id => {
        if ((subs[id] || 0) === (cats[id.split('/')[0]] || 0)) delete subs[id];
      });
    }
    // base: what a category you haven't touched counts as. New people start everything at 5;
    // people who set preferences before that existed keep untouched ones at 0.
    const base = p.base != null ? p.base : (Object.keys(cats).length || Object.keys(subs).length ? 0 : 5);
    return { cats, subs, must: { ...(p.must || {}) }, base };
  }

  function setPrefs(prefs) {
    const data = load();
    data.prefs = prefs;
    data.prefsAt = Date.now();
    save(data);
  }

  // Saved trips: { id: { name, points: [{label, lat, lon, parkId?}], maxMiles, t } }
  function getTrips() {
    return Object.entries(load().trips || {}).filter(([, t]) => !t.deleted)
      .map(([id, t]) => ({ id, ...t })).sort((a, b) => (b.t || 0) - (a.t || 0));
  }

  function saveTrip(id, trip) {
    const data = load();
    id = id || `t${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;
    data.trips[id] = { ...trip, t: Date.now() };
    save(data);
    return id;
  }

  function deleteTrip(id) {
    const data = load();
    data.trips[id] = { deleted: true, t: Date.now() };
    save(data);
  }

  function summary() {
    const parks = Object.values(load().parks);
    return {
      visited: parks.filter(p => p.visited).length,
      want: parks.filter(p => p.want).length,
      notes: parks.filter(p => p.notes && p.notes.trim()).length,
    };
  }

  function exportFile() {
    const data = load();
    const backup = { format: FORMAT, exportedAt: new Date().toISOString(), data };
    const blob = new Blob([JSON.stringify(backup, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `parks-planner-backup-${new Date().toISOString().slice(0, 10)}.json`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }

  async function importFile(file) {
    const text = await file.text();
    const backup = JSON.parse(text);
    if (!backup || backup.format !== FORMAT || !backup.data) {
      throw new Error('This file is not a Parks Planner backup.');
    }
    // Stamp restored entries as new so they win over older copies on other devices.
    const now = Date.now();
    const restored = { ...empty(), ...backup.data };
    Object.values(restored.parks).forEach(p => { p.t = now; });
    restored.prefsAt = now;
    Object.values(restored.trips || {}).forEach(t => { t.t = now; });
    save(restored);
  }

  window.UserData = { load, save, replace, merge, onChange, getPark, setPark, getPrefs, setPrefs, getTrips, saveTrip, deleteTrip, summary, exportFile, importFile };
})();
