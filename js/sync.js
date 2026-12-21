// Sync between devices. Your data still lives on each device first; when you
// are signed in, a copy is kept in your own Firebase database and the copies
// are combined (newest change wins, park by park).
(function () {
  const cfg = window.FIREBASE_CONFIG;
  const listeners = { status: [], applied: [] };
  let state = cfg ? 'loading' : 'off';
  let user = null, lastSynced = null, errorText = '', timer = null, running = null, again = false;

  const emit = (kind) => listeners[kind].forEach(fn => { try { fn(info()); } catch (e) { console.error(e); } });
  const setState = (s, err) => { state = s; errorText = err || ''; emit('status'); };
  function info() {
    return { state, lastSynced, error: errorText,
      email: user ? user.email : null, name: user ? (user.displayName || user.email) : null };
  }

  function loadScript(src) {
    return new Promise((resolve, reject) => {
      const s = document.createElement('script');
      s.src = src; s.onload = resolve; s.onerror = () => reject(new Error(`Could not load ${src}`));
      document.head.appendChild(s);
    });
  }

  function docUrl() {
    return `https://firestore.googleapis.com/v1/projects/${encodeURIComponent(cfg.projectId)}/databases/(default)/documents/users/${encodeURIComponent(user.uid)}`;
  }

  async function pull() {
    const res = await fetch(docUrl(), { headers: { Authorization: `Bearer ${await user.getIdToken()}` }, cache: 'no-store' });
    if (res.status === 404) return null;
    if (!res.ok) throw new Error(`Could not read your synced data (${res.status}).`);
    const doc = await res.json();
    const blob = doc.fields && doc.fields.blob && doc.fields.blob.stringValue;
    return blob ? JSON.parse(blob) : null;
  }

  async function push(data) {
    const body = { fields: { blob: { stringValue: JSON.stringify(data) }, updatedAt: { timestampValue: new Date().toISOString() } } };
    const res = await fetch(`${docUrl()}?updateMask.fieldPaths=blob&updateMask.fieldPaths=updatedAt`, {
      method: 'PATCH',
      headers: { Authorization: `Bearer ${await user.getIdToken()}`, 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    if (!res.ok) throw new Error(`Could not save your synced data (${res.status}).`);
  }

  const core = d => JSON.stringify({ parks: d.parks || {}, prefs: d.prefs || {}, prefsAt: d.prefsAt || 0, trips: d.trips || {} });

  // Pull, combine, save locally if anything new arrived, push if the cloud is behind.
  async function syncNow() {
    if (!user) return;
    if (running) { again = true; return running; }
    running = (async () => {
      setState('syncing');
      try {
        const remote = await pull();
        const local = UserData.load();
        const merged = UserData.merge(local, remote);
        if (core(merged) !== core(local)) { UserData.replace(merged); emit('applied'); }
        if (!remote || core(merged) !== core(remote)) await push(merged);
        lastSynced = new Date();
        setState('synced');
      } catch (err) {
        console.error(err);
        setState(navigator.onLine === false ? 'offline' : 'error', err.message);
      }
    })();
    await running;
    running = null;
    if (again) { again = false; return syncNow(); }
  }

  function soon(ms = 1500) {
    clearTimeout(timer);
    timer = setTimeout(syncNow, ms);
  }

  async function start() {
    if (!cfg) return;
    try {
      await loadScript('vendor/firebase/firebase-app-compat.js');
      await loadScript('vendor/firebase/firebase-auth-compat.js');
    } catch (err) {
      setState('error', 'Sync could not load. Check your connection and reload.');
      return;
    }
    firebase.initializeApp(cfg);
    const auth = firebase.auth();
    auth.getRedirectResult().catch(err => setState('error', err.message));
    auth.onAuthStateChanged(u => {
      user = u;
      if (u) syncNow(); else setState('signed-out');
    });
    UserData.onChange(() => { if (user) soon(); });
    document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible' && user) soon(200); });
    window.addEventListener('online', () => { if (user) soon(200); });
    setInterval(() => { if (user && document.visibilityState === 'visible') syncNow(); }, 120000);
  }

  async function signIn() {
    if (!cfg || typeof firebase === 'undefined') return;
    const provider = new firebase.auth.GoogleAuthProvider();
    provider.setCustomParameters({ prompt: 'select_account' });
    try {
      await firebase.auth().signInWithPopup(provider);
    } catch (err) {
      if (['auth/popup-blocked', 'auth/operation-not-supported-in-this-environment', 'auth/cancelled-popup-request'].includes(err.code)) {
        return firebase.auth().signInWithRedirect(provider);
      }
      if (err.code !== 'auth/popup-closed-by-user') setState('error', err.message);
    }
  }

  async function signOut() {
    if (typeof firebase === 'undefined') return;
    await firebase.auth().signOut();
  }

  window.Sync = {
    start, signIn, signOut, syncNow, info,
    onStatus(fn) { listeners.status.push(fn); fn(info()); },
    onApplied(fn) { listeners.applied.push(fn); },
  };
})();
