"""Descriptions and key places for state parks (runs on GitHub Actions):
  - Wikipedia's lead summary and picture for each area (text CC BY-SA, credited in the app);
  - OpenStreetMap trailheads, campgrounds, viewpoints, waterfalls, beaches, caves and
    visitor centers, one query per 1-degree map square.
Both pick up where they left off. Saved to data/raw/state/wiki.json and osm_points.json.
"""
import json
import re
import socket
import sys
import time
import urllib.parse
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_lands import wiki_fits  # noqa: E402
from build_state import STATE_NAMES, RAW, CANADA, EUROPE  # noqa: E402  (DATASET=canada switches both)
import unicodedata  # noqa: E402
BUDGET = float(sys.argv[1]) if len(sys.argv) > 1 else 3.5 * 3600
OVERPASS = ["https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter"]
UA = {"User-Agent": "parks-planner/1.0 (personal trip planner; python-urllib)"}

_gai = socket.getaddrinfo
socket.getaddrinfo = lambda host, *a, **k: [r for r in _gai(host, *a, **k) if r[0] == socket.AF_INET] or _gai(host, *a, **k)


def get(url, params=None, data=None, timeout=90):
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, data=data, headers=UA)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
    except urllib.error.HTTPError as err:  # say what the server objected to
        body = err.read().decode("utf-8", "replace")
        m = re.search(r"Error</strong>:?(.{0,140})", body, re.S)
        raise RuntimeError(f"HTTP {err.code}: " + (m.group(1) if m else body[:140]).replace("\n", " ")) from None
    try:
        return json.loads(raw)
    except ValueError:
        txt = raw.decode("utf-8", "replace")
        m = re.search(r"Error</strong>:?(.{0,140})", txt, re.S)
        raise RuntimeError("not JSON: " + (m.group(1) if m else txt[:150]).replace("\n", " ")) from None


def wiki(start, reserve=0):
    path = RAW / "wiki.json"
    done = json.loads(path.read_text()) if path.exists() else {}
    units = json.loads((RAW / "units.json").read_text())
    units.sort(key=lambda u: (not u["sp"], -u["acres"]))
    todo = [u for u in units if u["id"] not in done]
    print(f"wikipedia: {len(todo)} to look up")
    pause = 1.0
    for i, u in enumerate(todo):
        if time.time() - start > BUDGET - reserve:
            print("time budget reached", flush=True)
            break
        state = STATE_NAMES.get(u["state"], u["state"])
        found, failed = None, False
        # One request per area: search, and get the top results' intros and pictures in the same call.
        try:
            # Europe's parks come with their article's title from Wikidata: fetch it directly.
            look = {"titles": u["wiki_title"]} if u.get("wiki_title") else {
                "generator": "search", "gsrsearch": f"{u['name']} {state}", "gsrlimit": 4}
            d = get("https://en.wikipedia.org/w/api.php", {
                "action": "query", "format": "json", "formatversion": 2, "redirects": 1, "maxlag": 5, **look,
                "prop": "extracts|pageimages|pageprops|info|description", "exintro": 1, "explaintext": 1,
                "exlimit": 4, "piprop": "thumbnail", "pithumbsize": 960, "ppprop": "disambiguation",
                "inprop": "url"})
            if "error" in d:
                raise RuntimeError(d["error"].get("code"))
            pages = sorted(d.get("query", {}).get("pages", []), key=lambda pg: pg.get("index", 99))
        except Exception as err:  # noqa: BLE001
            failed, pages = True, []
            print("  search failed:", u["name"], err, flush=True)
            pause = min(pause * 2, 30)
            time.sleep(pause * 5)
        for pg in pages:
            ex = pg.get("extract") or ""
            known = bool(u.get("wiki_title"))
            if "disambiguation" in (pg.get("pageprops") or {}) or (not known and not wiki_fits(u["name"], pg.get("title", ""))):
                continue
            # The article has to be about this place, in this state.
            plain = lambda t: unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode()
            where = plain(ex + " " + (pg.get("description") or ""))
            if len(ex) > 80 and (known or state in where or (CANADA and u.get("kind") in ("np", "pc", "nhs") and "Canada" in where)):
                found = {"title": pg["title"], "text": ex, "img": (pg.get("thumbnail") or {}).get("source") or "",
                         "url": pg.get("fullurl")}
                break
        if found or not failed:
            done[u["id"]] = found or {"none": 1}
            pause = max(1.0, pause * 0.9)
        if i % 50 == 0:
            print(f"  {i}/{len(todo)} found so far: {sum(1 for v in done.values() if v.get('text'))}", flush=True)
            path.write_text(json.dumps(done, ensure_ascii=False, separators=(",", ":")))
        time.sleep(pause)
    path.write_text(json.dumps(done, ensure_ascii=False, separators=(",", ":")))
    print("wikipedia found:", sum(1 for v in done.values() if v.get("text")), "of", len(done), "looked up;",
          len(units) - len(done), "left")


def kind(t):
    if t.get("highway") == "trailhead":
        return "trailhead"
    if t.get("tourism") == "camp_site":
        return "camp"
    if t.get("tourism") == "viewpoint":
        return "view"
    if t.get("waterway") == "waterfall" or t.get("natural") == "waterfall":
        return "falls"
    if t.get("tourism") == "information":
        return "visitor"
    if t.get("highway") in ("path", "footway"):
        return "path"
    return {"beach": "beach", "cave_entrance": "cave", "arch": "arch"}.get(t.get("natural"))


QUERY_PARTS = ['node["highway"="trailhead"]', 'nwr["tourism"="camp_site"]', 'node["tourism"="viewpoint"]',
               'node["waterway"="waterfall"]', 'node["natural"="waterfall"]',
               'nwr["tourism"="information"]["information"="office"]', 'nwr["natural"="beach"]["name"]',
               'node["natural"="cave_entrance"]["name"]', 'node["natural"="arch"]']
# Named footpaths: most state parks never map a trailhead, but their trails have names.
PATH_PARTS = ['way["highway"="path"]["name"]', 'way["highway"="footway"]["name"]']
CHUNK = 12  # parks per request


def chunk_query(boxes, parts=None):
    """One request for a handful of parks, each searched only inside its own box (cheap for the server)."""
    lines = [f"  {q}({s:.4f},{w:.4f},{n:.4f},{e:.4f});" for s, w, n, e in boxes for q in (parts or QUERY_PARTS)]
    return "[out:json][timeout:120];\n(\n" + "\n".join(lines) + "\n);\nout center tags;"


def frange(a, b, step):
    while a < b:
        yield a
        a += step


def osm(start, budget, query_parts=None, file="osm_points.json"):
    """A few parks per request, each searched inside its own outline's box. Whole states, then whole
    map squares, kept timing out on the free servers. Results are saved per 1-degree map square."""
    path = RAW / file
    done = json.loads(path.read_text()) if path.exists() else {}
    done = {k: v for k, v in done.items() if "," in k}  # old whole-state results
    # Which areas each map square has been searched for: an area added later (a better download)
    # gets its own extra search instead of being skipped because its square was done.
    ids_path = RAW / file.replace(".json", "_ids.json")
    units = json.loads((RAW / "units.json").read_text())
    unit_cell = {u["id"]: f"{int(u['lat'] // 1)},{int(u['lon'] // 1)}" for u in units}
    covered = set(json.loads(ids_path.read_text())) if ids_path.exists() else \
        {i for i, k in unit_cell.items() if k in done}
    import hashlib
    fresh = {}  # map square -> areas added since it was searched
    for u in units:
        if unit_cell[u["id"]] in done and u["id"] not in covered:
            fresh.setdefault(unit_cell[u["id"]], []).append(u["id"])
    extra = {k: k + "+" + hashlib.sha1(",".join(sorted(v)).encode()).hexdigest()[:6] for k, v in fresh.items()}
    cells, owners, unit_keys = {}, {}, {}
    for u in units:
        key = unit_cell[u["id"]]
        if u["id"] in covered:
            continue
        key = extra.get(key, key)  # a separate search just for the new areas
        unit_keys[u["id"]] = {key}
        owners.setdefault(key, set()).add(u["id"])
        x0, y0, x1, y1 = u["bbox"]
        if u.get("kind") == "np" and (x1 - x0 > 0.6 or y1 - y0 > 0.6):
            # Big national parks (Banff, Jasper): search the whole park, in half-degree boxes.
            from shapely.geometry import shape, box
            g = shape(u["geom"]).simplify(0.01)
            tiles = [(y, x) for y in frange(y0, y1, 0.5) for x in frange(x0, x1, 0.5)
                     if g.intersects(box(x, y, x + 0.5, y + 0.5))][:60]
            unit_keys[u["id"]] = {key + f"@{int(y // 1)},{int(x // 1)}" for y, x in tiles}
            for k in unit_keys[u["id"]]:
                owners.setdefault(k, set()).add(u["id"])
            for y, x in tiles:
                cells.setdefault(key + f"@{int(y // 1)},{int(x // 1)}", []).append(
                    (round(y, 3), round(x, 3), round(min(y + 0.5, y1), 3), round(min(x + 0.5, x1), 3)))
            continue
        # Huge areas (big state forests): cap the box around the center so one request stays small.
        if x1 - x0 > 0.6 or y1 - y0 > 0.6:
            x0, x1 = max(x0, u["lon"] - 0.3), min(x1, u["lon"] + 0.3)
            y0, y1 = max(y0, u["lat"] - 0.3), min(y1, u["lat"] + 0.3)
        cells.setdefault(key, []).append((y0 - 0.01, x0 - 0.01, y1 + 0.01, x1 + 0.01))
    todo = [k for k in cells if k not in done]
    print(f"openstreetmap: {len(todo)} of {len(cells)} squares to fetch", flush=True)
    t0, bad = time.time(), 0
    for i, key in enumerate(todo):
        if time.time() - t0 > budget or time.time() - start > BUDGET:
            print("time budget reached", flush=True)
            break
        boxes = sorted(set(cells[key]))
        n = CHUNK if not query_parts else 4  # footpath searches are heavy: fewer parks per request
        parts = [boxes[j:j + n] for j in range(0, len(boxes), n)]
        for j, part in enumerate(parts):
            sub = f"{key}#{j}"
            if sub in done:
                continue
            body = urllib.parse.urlencode({"data": chunk_query(part, query_parts)}).encode()
            for attempt in range(3):
                try:
                    d = get(OVERPASS[attempt % len(OVERPASS)], data=body, timeout=150)
                    if d.get("remark") and "error" in d["remark"].lower():
                        raise RuntimeError(d["remark"][:140])
                    pts = []
                    for el in d.get("elements", []):
                        lat = el.get("lat") or (el.get("center") or {}).get("lat")
                        lon = el.get("lon") or (el.get("center") or {}).get("lon")
                        k = kind(el.get("tags", {}))
                        if lat and k:
                            pts.append({"n": (el.get("tags", {}).get("name") or "")[:80], "k": k,
                                        "lat": round(lat, 5), "lon": round(lon, 5)})
                    done[sub] = pts
                    break
                except Exception as err:  # noqa: BLE001
                    print(f"  {sub} try {attempt + 1}: {str(err)[:140]}", flush=True)
                    time.sleep(10 * (attempt + 1))
            time.sleep(1)
        subs = [f"{key}#{j}" for j in range(len(parts))]
        if all(x in done for x in subs):
            done[key] = [pt for x in subs for pt in done.pop(x)]
            covered |= {i for i in owners.get(key, set()) if all(k in done for k in unit_keys[i])}
        else:
            bad += 1
        if i % 10 == 0:
            path.write_text(json.dumps(done, ensure_ascii=False, separators=(",", ":")))
            ids_path.write_text(json.dumps(sorted(covered)))
            print(f"  {i}/{len(todo)} squares, {bad} failed", flush=True)
    path.write_text(json.dumps(done, ensure_ascii=False, separators=(",", ":")))
    ids_path.write_text(json.dumps(sorted(covered)))
    print(f"openstreetmap: {sum(1 for k in done if '#' not in k)} of {len(cells)} squares done, {bad} failed this run",
          flush=True)


if __name__ == "__main__":
    t0 = time.time()
    what = sys.argv[2] if len(sys.argv) > 2 else "both"
    # Wikipedia first (it's what most areas need); OpenStreetMap gets the last 50 minutes.
    if what in ("both", "wiki"):
        wiki(t0, reserve=3000 if what == "both" else 0)
    if what in ("both", "osm"):
        osm(t0, BUDGET)
    if what == "paths":
        osm(t0, BUDGET, PATH_PARTS, "osm_paths.json")
