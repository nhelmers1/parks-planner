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
OVERPASS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]
UA = {"User-Agent": "parks-planner (personal trip planner)"}


def get(url, params=None, data=None, timeout=90):
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, data=data, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def wiki(start):
    path = RAW / "wiki.json"
    done = json.loads(path.read_text()) if path.exists() else {}
    units = json.loads((RAW / "units.json").read_text())
    units.sort(key=lambda u: (not u["sp"], -u["acres"]))
    todo = [u for u in units if u["id"] not in done]
    print(f"wikipedia: {len(todo)} to look up")
    api = "https://en.wikipedia.org/api/rest_v1/page/summary/"
    pause = 1.0
    for i, u in enumerate(todo):
        if time.time() - start > BUDGET:
            print("time budget reached")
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
            print(f"  {i}/{len(todo)} found so far: {sum(1 for v in done.values() if v.get('text'))}")
            path.write_text(json.dumps(done, ensure_ascii=False, separators=(",", ":")))
        time.sleep(pause)
    path.write_text(json.dumps(done, ensure_ascii=False, separators=(",", ":")))
    print("wikipedia found:", sum(1 for v in done.values() if v.get("text")), "of", len(done), "looked up;",
          len(units) - len(done), "left")


QUERY = """[out:json][timeout:600];
area["ISO3166-2"="US-{st}"]->.s;
(
  node["highway"="trailhead"](area.s);
  nwr["tourism"="camp_site"](area.s);
  node["tourism"="viewpoint"](area.s);
  node["waterway"="waterfall"](area.s);
  node["natural"="waterfall"](area.s);
  nwr["tourism"="information"]["information"="office"](area.s);
  nwr["natural"="beach"]["name"](area.s);
  node["natural"="cave_entrance"]["name"](area.s);
  node["natural"="arch"](area.s);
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


def osm(start):
    path = RAW / "osm_points.json"
    done = json.loads(path.read_text()) if path.exists() else {}
    states = sorted({u["state"] for u in json.loads((RAW / "units.json").read_text())} - set(done))
    print(f"openstreetmap: {len(states)} states to fetch")
    for i, st in enumerate(states):
        if time.time() - start > BUDGET:
            print("time budget reached")
            break
        body = urllib.parse.urlencode({"data": QUERY.replace("{st}", st)}).encode()
        for attempt in range(4):
            try:
                d = get(OVERPASS[attempt % 2], data=body, timeout=700)
                pts = []
                for e in d.get("elements", []):
                    lat = e.get("lat") or (e.get("center") or {}).get("lat")
                    lon = e.get("lon") or (e.get("center") or {}).get("lon")
                    k = kind(e.get("tags", {}))
                    if lat and k:
                        pts.append({"n": (e.get("tags", {}).get("name") or "")[:80], "k": k,
                                    "lat": round(lat, 5), "lon": round(lon, 5)})
                done[st] = pts
                print(f"  {st}: {len(pts)} places")
                break
            except Exception as err:  # noqa: BLE001
                print(f"  {st} try {attempt + 1}: {err}")
                time.sleep(60)
        path.write_text(json.dumps(done, ensure_ascii=False, separators=(",", ":")))


if __name__ == "__main__":
    t0 = time.time()
    what = sys.argv[2] if len(sys.argv) > 2 else "both"
    if what in ("both", "osm"):
        osm(t0)
    if what in ("both", "wiki"):
        wiki(t0)
