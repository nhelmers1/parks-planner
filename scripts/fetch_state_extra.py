"""Descriptions and key places for state parks (runs on GitHub Actions):
  - Wikipedia's lead summary and picture for each area (text CC BY-SA, credited in the app);
  - OpenStreetMap trailheads, campgrounds, viewpoints, waterfalls, beaches, caves and
    visitor centers, one query per state.
Both pick up where they left off. Saved to data/raw/state/wiki.json and osm_points.json.
"""
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_lands import wiki_fits  # noqa: E402
from build_state import STATE_NAMES  # noqa: E402

RAW = Path(__file__).resolve().parent.parent / "data" / "raw" / "state"
BUDGET = float(sys.argv[1]) if len(sys.argv) > 1 else 3.5 * 3600
OVERPASS = ["https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter"]
UA = {"User-Agent": "parks-planner (personal trip planner)"}


def get(url, params=None, data=None, timeout=90):
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, data=data, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def wiki(start, reserve=0):
    path = RAW / "wiki.json"
    done = json.loads(path.read_text()) if path.exists() else {}
    units = json.loads((RAW / "units.json").read_text())
    units.sort(key=lambda u: (not u["sp"], -u["acres"]))
    todo = [u for u in units if u["id"] not in done]
    print(f"wikipedia: {len(todo)} to look up")
    api = "https://en.wikipedia.org/api/rest_v1/page/summary/"
    pause = 1.0
    for i, u in enumerate(todo):
        if time.time() - start > BUDGET - reserve:
            print("time budget reached", flush=True)
            break
        state = STATE_NAMES.get(u["state"], u["state"])
        found, failed = None, False
        titles = [u["name"], f"{u['name']} ({state})"]
        try:
            hits = get("https://en.wikipedia.org/w/api.php", {"action": "query", "list": "search", "format": "json",
                                                               "srsearch": f"{u['name']} {state}", "srlimit": 3})
            titles += [h["title"] for h in hits.get("query", {}).get("search", [])]
        except Exception as err:  # noqa: BLE001
            failed = True
            print("  search failed:", u["name"], err)
            pause = min(pause * 2, 30)
            time.sleep(pause * 5)
        for t in dict.fromkeys(titles):
            if not wiki_fits(u["name"], t):
                continue
            try:
                d = get(api + urllib.parse.quote(t.replace(" ", "_")))
            except Exception:  # noqa: BLE001
                continue
            ex = d.get("extract") or ""
            # The article has to be about this place, in this state.
            in_state = state in ex or state in (d.get("description") or "")
            if d.get("type") == "standard" and len(ex) > 80 and wiki_fits(u["name"], d.get("title", "")) and in_state:
                img = (d.get("thumbnail") or {}).get("source") or ""
                img = re.sub(r"/\d+px-", "/960px-", img) if "/thumb/" in img else img
                found = {"title": d.get("title"), "text": ex, "img": img,
                         "url": (d.get("content_urls") or {}).get("desktop", {}).get("page")}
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


QUERY = """[out:json][timeout:180][bbox:{bb}];
(
  node["highway"="trailhead"];
  nwr["tourism"="camp_site"];
  node["tourism"="viewpoint"];
  node["waterway"="waterfall"];
  node["natural"="waterfall"];
  nwr["tourism"="information"]["information"="office"];
  nwr["natural"="beach"]["name"];
  node["natural"="cave_entrance"]["name"];
  node["natural"="arch"];
);
out center tags;"""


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
    return {"beach": "beach", "cave_entrance": "cave", "arch": "arch"}.get(t.get("natural"))


def osm(start, budget):
    """Small boxes around the parks, one map square (1 degree) at a time: whole-state queries kept timing out."""
    path = RAW / "osm_points.json"
    done = json.loads(path.read_text()) if path.exists() else {}
    done = {k: v for k, v in done.items() if "," in k}  # old whole-state results
    cells = {}
    for u in json.loads((RAW / "units.json").read_text()):
        key = f"{int(u['lat'] // 1)},{int(u['lon'] // 1)}"
        b = cells.setdefault(key, [999, 999, -999, -999])
        x0, y0, x1, y1 = u["bbox"]
        cells[key] = [min(b[0], y0), min(b[1], x0), max(b[2], y1), max(b[3], x1)]
    todo = [k for k in cells if k not in done]
    print(f"openstreetmap: {len(todo)} of {len(cells)} squares to fetch", flush=True)
    t0, bad = time.time(), 0
    for i, key in enumerate(todo):
        if time.time() - t0 > budget or time.time() - start > BUDGET:
            print("time budget reached", flush=True)
            break
        s_, w, n, e = cells[key]
        bb = f"{s_ - 0.01:.4f},{w - 0.01:.4f},{n + 0.01:.4f},{e + 0.01:.4f}"
        body = urllib.parse.urlencode({"data": QUERY.replace("{bb}", bb)}).encode()
        for attempt in range(4):
            try:
                d = get(OVERPASS[attempt % 2], data=body, timeout=200)
                pts = []
                for el in d.get("elements", []):
                    lat = el.get("lat") or (el.get("center") or {}).get("lat")
                    lon = el.get("lon") or (el.get("center") or {}).get("lon")
                    k = kind(el.get("tags", {}))
                    if lat and k:
                        pts.append({"n": (el.get("tags", {}).get("name") or "")[:80], "k": k,
                                    "lat": round(lat, 5), "lon": round(lon, 5)})
                done[key] = pts
                break
            except Exception as err:  # noqa: BLE001
                print(f"  {key} try {attempt + 1}: {str(err)[:120]}", flush=True)
                time.sleep(15 * (attempt + 1))
        else:
            bad += 1
        if i % 25 == 0:
            path.write_text(json.dumps(done, ensure_ascii=False, separators=(",", ":")))
            print(f"  {i}/{len(todo)} squares, {bad} failed", flush=True)
        time.sleep(1)
    path.write_text(json.dumps(done, ensure_ascii=False, separators=(",", ":")))
    print(f"openstreetmap: {len(done)} of {len(cells)} squares done, {bad} failed this run", flush=True)


if __name__ == "__main__":
    t0 = time.time()
    what = sys.argv[2] if len(sys.argv) > 2 else "both"
    # Wikipedia first (it's what most areas need); OpenStreetMap gets the last 50 minutes.
    if what in ("both", "wiki"):
        wiki(t0, reserve=3000 if what == "both" else 0)
    if what in ("both", "osm"):
        osm(t0, BUDGET)
