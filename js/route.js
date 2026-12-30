// Route search engine: place lookup, driving route, and parks near a route.
// No screen code here, so the layout can change freely.
//
// Services (free, no key, fine for personal use):
//   Place search: Photon (photon.komoot.io), falling back to Nominatim.
//   Driving route: OSRM on routing.openstreetmap.de, falling back to the
//   OSRM demo server.
// Distance from a park to the route is measured to the nearest point of the
// park's boundary or key locations, not its center, and is 0 if the route
// passes through the park.
(function () {
  const KM_PER_MILE = 1.609344;

  // ----- Place search -----
  async function geocode(query, limit = 5) {
    const q = encodeURIComponent(query.trim());
    if (!q) return [];
    try {
      const res = await fetch(`https://photon.komoot.io/api/?q=${q}&limit=${limit}&lang=en`);
      if (!res.ok) throw new Error(`Photon ${res.status}`);
      const data = await res.json();
      const found = (data.features || []).map(f => {
        const pr = f.properties || {};
        const label = [pr.name, pr.city !== pr.name ? pr.city : null, pr.state, pr.country]
          .filter(Boolean).join(', ');
        return { label, lat: f.geometry.coordinates[1], lon: f.geometry.coordinates[0] };
      });
      if (found.length) return found;
    } catch (err) {
      console.warn('Photon failed, trying Nominatim', err);
    }
    const res = await fetch(`https://nominatim.openstreetmap.org/search?format=jsonv2&limit=${limit}&q=${q}`);
    if (!res.ok) throw new Error('Place search is not responding. Try again in a minute.');
    const data = await res.json();
    return data.map(d => ({ label: d.display_name, lat: Number(d.lat), lon: Number(d.lon) }));
  }

  // ----- Driving route -----
  const ROUTERS = [
    'https://routing.openstreetmap.de/routed-car/route/v1/driving/',
    'https://router.project-osrm.org/route/v1/driving/',
  ];

  // points: [{lat, lon}, ...] in order. Returns { coords: [[lat, lon], ...], miles, hours, legs: [{miles, hours}] }.
  async function route(points) {
    const path = points.map(p => `${p.lon.toFixed(5)},${p.lat.toFixed(5)}`).join(';');
    let lastErr;
    for (const base of ROUTERS) {
      try {
        const res = await fetch(`${base}${path}?overview=full&geometries=geojson`);
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data = await res.json();
        if (data.code !== 'Ok' || !data.routes || !data.routes.length) throw new Error(data.message || data.code);
        const r = data.routes[0];
        return {
          coords: r.geometry.coordinates.map(([lon, lat]) => [lat, lon]),
          miles: r.distance / 1000 / KM_PER_MILE,
          hours: r.duration / 3600,
          legs: (r.legs || []).map(l => ({ miles: l.distance / 1000 / KM_PER_MILE, hours: l.duration / 3600 })),
        };
      } catch (err) {
        lastErr = err;
        console.warn('Router failed', base, err);
      }
    }
    throw new Error(`Could not get a driving route (${lastErr && lastErr.message}). Try again in a minute.`);
  }

  // ----- Geometry (flat-earth math in km around each spot; accurate enough at these distances) -----
  const KM_PER_DEG = 111.32;

  function toXY(lat, lon, lat0) {
    return [lon * KM_PER_DEG * Math.cos(lat0 * Math.PI / 180), lat * KM_PER_DEG];
  }

  // Thin the route so consecutive points are at least stepKm apart.
  function thin(coords, stepKm) {
    const out = [coords[0]];
    let last = coords[0];
    for (let i = 1; i < coords.length; i++) {
      const c = coords[i];
      const [x1, y1] = toXY(last[0], last[1], c[0]);
      const [x2, y2] = toXY(c[0], c[1], c[0]);
      if (Math.hypot(x2 - x1, y2 - y1) >= stepKm || i === coords.length - 1) { out.push(c); last = c; }
    }
    return out;
  }

  // Index route segments in a grid of cellDeg cells for fast nearest-segment lookups.
  function buildIndex(coords, reachKm) {
    const cellDeg = 0.5;
    const grid = new Map();
    const segs = [];
    let along = 0;
    for (let i = 0; i < coords.length - 1; i++) {
      const a = coords[i], b = coords[i + 1];
      const [ax, ay] = toXY(a[0], a[1], a[0]);
      const [bx, by] = toXY(b[0], b[1], a[0]);
      const len = Math.hypot(bx - ax, by - ay);
      segs.push({ a, b, start: along, len });
      along += len;
      // add to every cell the segment's box (grown by the reach) touches
      const padLat = reachKm / KM_PER_DEG;
      const padLon = reachKm / (KM_PER_DEG * Math.cos(a[0] * Math.PI / 180));
      const lat1 = Math.min(a[0], b[0]) - padLat, lat2 = Math.max(a[0], b[0]) + padLat;
      const lon1 = Math.min(a[1], b[1]) - padLon, lon2 = Math.max(a[1], b[1]) + padLon;
      for (let gy = Math.floor(lat1 / cellDeg); gy <= Math.floor(lat2 / cellDeg); gy++) {
        for (let gx = Math.floor(lon1 / cellDeg); gx <= Math.floor(lon2 / cellDeg); gx++) {
          const key = `${gy}|${gx}`;
          if (!grid.has(key)) grid.set(key, []);
          grid.get(key).push(segs.length - 1);
        }
      }
    }
    return { grid, segs, cellDeg, totalKm: along };
  }

  // Nearest distance (km) from a point to the route, and how far along the route that is.
  function nearest(index, lat, lon) {
    const key = `${Math.floor(lat / index.cellDeg)}|${Math.floor(lon / index.cellDeg)}`;
    const cand = index.grid.get(key);
    if (!cand) return null;
    let best = null;
    for (const i of cand) {
      const s = index.segs[i];
      const [px, py] = toXY(lat, lon, s.a[0]);
      const [ax, ay] = toXY(s.a[0], s.a[1], s.a[0]);
      const [bx, by] = toXY(s.b[0], s.b[1], s.a[0]);
      const dx = bx - ax, dy = by - ay;
      const l2 = dx * dx + dy * dy;
      let t = l2 ? ((px - ax) * dx + (py - ay) * dy) / l2 : 0;
      t = Math.max(0, Math.min(1, t));
      const d = Math.hypot(px - (ax + t * dx), py - (ay + t * dy));
      if (!best || d < best.km) {
        best = { km: d, alongKm: s.start + t * s.len, lat: s.a[0] + t * (s.b[0] - s.a[0]), lon: s.a[1] + t * (s.b[1] - s.a[1]) };
      }
    }
    return best;
  }

  function pointInRing(lat, lon, ring) {
    let inside = false;
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
      const [xi, yi] = ring[i], [xj, yj] = ring[j]; // [lon, lat]
      if ((yi > lat) !== (yj > lat) && lon < (xj - xi) * (lat - yi) / (yj - yi) + xi) inside = !inside;
    }
    return inside;
  }

  function polygonsOf(geometry) {
    if (!geometry) return [];
    if (geometry.type === 'Polygon') return [geometry.coordinates];
    if (geometry.type === 'MultiPolygon') return geometry.coordinates;
    return [];
  }

  // parks: app park list. shapes: Map parkId -> GeoJSON geometry (may be missing).
  // Returns [{ park, miles, alongMiles, lat, lon }] for parks within maxMiles of the route.
  function parksNear(routeCoords, parks, shapes, maxMiles) {
    const reachKm = maxMiles * KM_PER_MILE;
    const coords = thin(routeCoords, 0.5);
    const index = buildIndex(coords, reachKm);
    let minLat = 90, maxLat = -90, minLon = 180, maxLon = -180;
    coords.forEach(([la, lo]) => {
      minLat = Math.min(minLat, la); maxLat = Math.max(maxLat, la);
      minLon = Math.min(minLon, lo); maxLon = Math.max(maxLon, lo);
    });
    const padLat = reachKm / KM_PER_DEG + 0.1;
    const padLon = reachKm / (KM_PER_DEG * Math.cos(((minLat + maxLat) / 2) * Math.PI / 180)) + 0.1;

    const results = [];
    parks.forEach(p => {
      // quick reject by the park's bounding box ([west, south, east, north]) or its center
      const b = p.bbox || (p.lat != null ? [p.lon, p.lat, p.lon, p.lat] : null);
      if (!b) return;
      if (b[2] < minLon - padLon || b[0] > maxLon + padLon || b[3] < minLat - padLat || b[1] > maxLat + padLat) return;

      let best = null;
      const consider = (lat, lon) => {
        const n = nearest(index, lat, lon);
        if (n && (!best || n.km < best.km)) best = n;
      };
      (p.locations || []).forEach(l => consider(l.lat, l.lon));
      // Forests, BLM land and wilderness are huge: their nearest edge can be a roadless corner,
      // so measure to the nearest way in (trailhead, campground, visitor center) when we know one.
      const accessOnly = p.agency && p.agency !== 'NPS' && p.agency !== 'STATE' && p.agency !== 'PC' && p.agency !== 'EUNP' && p.agency !== 'WNP' && p.agency !== 'WHS' && p.agency !== 'FAME' && (p.locations || []).length > 0;
      const polys = accessOnly ? [] : polygonsOf(shapes.get(p.id));
      polys.forEach(poly => poly[0].forEach(([lon, lat]) => consider(lat, lon)));
      if (!polys.length && !(p.locations || []).length && p.lat != null) consider(p.lat, p.lon);

      // the route passes through the park: distance 0
      if (polys.length) {
        for (const c of coords) {
          if (c[0] < b[1] || c[0] > b[3] || c[1] < b[0] || c[1] > b[2]) continue;
          if (polys.some(poly => pointInRing(c[0], c[1], poly[0]))) {
            const n = nearest(index, c[0], c[1]);
            best = { km: 0, alongKm: n ? n.alongKm : 0, lat: c[0], lon: c[1] };
            break;
          }
        }
      }
      if (best && best.km <= reachKm) {
        results.push({ park: p, access: accessOnly, miles: best.km / KM_PER_MILE, alongMiles: best.alongKm / KM_PER_MILE, lat: best.lat, lon: best.lon });
      }
    });
    return results;
  }

  window.RouteSearch = { geocode, route, parksNear, thin, KM_PER_MILE };
})();
