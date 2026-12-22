"""Deeper info for the public-lands areas (runs overnight on GitHub Actions):
  - the full write-up of each wilderness area from wilderness.net;
  - the Forest Service's own recreation sites (trailheads, campgrounds,
    viewpoints, lakes, hot springs...) for key locations.
  - a short Wikipedia summary for forests, monuments and recreation areas
    (the agencies' own write-ups for those are often one line).
Saved to data/raw/lands/wild_text.json, usfs_sites.json and wiki_text.json. Pages already
fetched are kept, so each night only fills gaps.
"""
import html
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

RAW = Path(__file__).resolve().parent.parent / "data" / "raw" / "lands"
SITES_LAYERS = [
    "https://apps.fs.usda.gov/arcx/rest/services/EDW/EDW_RecInfraRecreationSites_02/MapServer",
    "https://apps.fs.usda.gov/arcx/rest/services/EDW/EDW_InfraRecreationSites_01/MapServer",
]
BUDGET = float(sys.argv[1]) if len(sys.argv) > 1 else 3 * 3600


def get(url, params=None, as_json=True, tries=3):
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "parks-planner (personal trip planner)"})
            with urllib.request.urlopen(req, timeout=90) as r:
                body = r.read()
            return json.loads(body) if as_json else body.decode("utf-8", "replace")
        except Exception as err:  # noqa: BLE001
            if i == tries - 1:
                raise
            print(f"  retry {i + 1}: {err}")
            time.sleep(4 * (i + 1))


def page_text(raw):
    raw = re.sub(r"(?is)<(script|style|nav|header|footer|noscript)[^>]*>.*?</\1>", " ", raw)
    # Prefer the main content block if there is one.
    m = re.search(r"(?is)<main[^>]*>(.*?)</main>", raw) or re.search(r'(?is)<article[^>]*>(.*?)</article>', raw)
    body = m.group(1) if m else raw
    body = re.sub(r"(?i)<br\s*/?>|</p>|</h\d>|</li>", "\n", body)
    text = html.unescape(re.sub(r"<[^>]+>", " ", body))
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in text.split("\n")]
    return "\n".join(ln for ln in lines if len(ln) > 2)


def wilderness_text(start):
    out_path = RAW / "wild_text.json"
    done = json.loads(out_path.read_text()) if out_path.exists() else {}
    feats = json.loads((RAW / "wilderness.geojson").read_text())["features"]
    wids = sorted({str(f["properties"].get("WID")) for f in feats if f["properties"].get("WID")} - set(done))
    print(f"wilderness pages to fetch: {len(wids)}")
    for i, wid in enumerate(wids):
        if time.time() - start > BUDGET:
            print("time budget reached")
            break
        try:
            raw = get(f"https://wilderness.net/visit-wilderness/?ID={wid}", as_json=False)
            done[wid] = page_text(raw)[:8000]
        except Exception as err:  # noqa: BLE001
            print(f"  {wid}: {err}")
        if i % 50 == 0:
            print(f"  {i}/{len(wids)}")
            out_path.write_text(json.dumps(done, ensure_ascii=False))
        time.sleep(1.0)  # polite
    out_path.write_text(json.dumps(done, ensure_ascii=False))
    sample = next(iter(done.values()), "")
    print("wilderness sample:", sample[:1500].replace("\n", " | "))


def usfs_sites():
    for base in SITES_LAYERS:
        try:
            info = get(base, {"f": "json"})
            layers = info.get("layers", [])
            print("sites service", base, [(l["id"], l["name"]) for l in layers])
            lid = layers[0]["id"]
            meta = get(f"{base}/{lid}", {"f": "json"})
            fields = [f["name"] for f in meta.get("fields", [])]
            print("fields:", fields)
            rows, offset = [], 0
            while True:
                d = get(f"{base}/{lid}/query", {"where": "1=1", "outFields": "*", "returnGeometry": "true", "outSR": "4326",
                                                 "f": "json", "resultOffset": offset, "resultRecordCount": 2000})
                got = d.get("features", [])
                for g in got:
                    a, geo = g.get("attributes", {}), g.get("geometry") or {}
                    if "x" in geo:
                        rows.append({**{k: v for k, v in a.items() if isinstance(v, (str, int, float)) and k.lower() not in
                                        ("shape", "objectid", "globalid")}, "_lon": round(geo["x"], 5), "_lat": round(geo["y"], 5)})
                print(f"  sites: {len(rows)}")
                if len(got) < 2000:
                    break
                offset += 2000
            if rows:
                (RAW / "usfs_sites.json").write_text(json.dumps(rows, separators=(",", ":"), ensure_ascii=False))
                print("site sample:", json.dumps(rows[:3])[:1500])
                return
        except Exception as err:  # noqa: BLE001
            print("sites failed for", base, err)


def wiki_text(start):
    """Wikipedia's lead summary for each non-wilderness area (text is CC BY-SA; we credit it)."""
    out_path = RAW / "wiki_text.json"
    done = json.loads(out_path.read_text()) if out_path.exists() else {}
    lands = json.loads((RAW.parent.parent / "lands.json").read_text())["parks"]
    todo = [p for p in lands if p["type"] != "Wilderness" and not done.get(p["id"])]
    print(f"wikipedia summaries to fetch: {len(todo)}")
    api = "https://en.wikipedia.org/api/rest_v1/page/summary/"
    words = lambda s: set(re.findall(r"[a-z]{4,}", s.lower())) - {"national", "forest", "forests", "area", "recreation",
                                                                    "monument", "conservation", "scenic", "grassland", "grasslands"}
    for i, p in enumerate(todo):
        if time.time() - start > BUDGET:
            print("time budget reached")
            break
        found, failed = None, False
        titles = [p["name"]]
        try:
            hits = get("https://en.wikipedia.org/w/api.php", {"action": "query", "list": "search", "format": "json",
                                                               "srsearch": p["name"], "srlimit": 3})
            titles += [h["title"] for h in hits.get("query", {}).get("search", [])]
        except Exception as err:  # noqa: BLE001
            print("  search failed:", p["name"], err)
            failed = True
            time.sleep(30)
        for t in titles:
            try:
                d = get(api + urllib.parse.quote(t.replace(" ", "_")), tries=1)
            except Exception:  # noqa: BLE001
                continue
            ex = d.get("extract") or ""
            # Only keep it if it's clearly about this place.
            if d.get("type") == "standard" and len(ex) > 80 and words(p["name"]) & words(d.get("title", "") + " " + ex[:300]):
                found = {"title": d.get("title"), "text": ex, "url": (d.get("content_urls") or {}).get("desktop", {}).get("page")}
                break
        if found or not failed:
            done[p["id"]] = found or {"none": 1}  # {"none": 1}: looked, nothing fits
        if i % 25 == 0:
            print(f"  {i}/{len(todo)}")
            out_path.write_text(json.dumps(done, ensure_ascii=False, separators=(",", ":")))
        time.sleep(1.5)
    out_path.write_text(json.dumps(done, ensure_ascii=False, separators=(",", ":")))
    print("wikipedia found:", sum(1 for v in done.values() if v.get("text")), "of", len(done))


if __name__ == "__main__":
    t0 = time.time()
    usfs_sites()
    wiki_text(t0)
    wilderness_text(t0)
