"""Download official National Park Service trails and work out each trail's length and climb.

Source: NPS Public Trails (NPS Land Resources Division), a public map service.
Elevation: Mapzen/AWS terrain tiles (USGS elevation data), zoom 12, about 30 m detail.

Trails come in many small segments. Segments with the same name in the same park are
joined into one trail. For each park we keep the total count and miles, and the longest
named trails with their climb.

Writes data/raw/nps_trails.json. Runs on GitHub (the trail service is not reachable from
every network); if it fails, the previous file is kept.
"""
import io
import json
import math
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "raw" / "nps_trails.json"
SERVICE = "https://mapservices.nps.gov/arcgis/rest/services/NationalDatasets/NPS_Public_Trails_Geographic/FeatureServer/0"
TILE = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
ZOOM = 12
KEEP_PER_PARK = 12
SKIP_NAME = re.compile(r"^(unnamed|unknown|none|n/?a|trail|connector|spur|social trail|access)$", re.I)


def get(url, timeout=180):
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "parks-planner-data-build"})
            with urllib.request.urlopen(req, timeout=timeout) as res:
                return res.read()
        except Exception as err:
            if attempt == 3:
                raise
            print(f"  retry after {err}")
            time.sleep(5 * (attempt + 1))


def get_json(url):
    return json.loads(get(url))


def km(a, b):
    p = math.pi / 180
    lat1, lon1, lat2, lon2 = a[1] * p, a[0] * p, b[1] * p, b[0] * p
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 12742 * math.asin(math.sqrt(min(1, h)))


def pick(fields, *names):
    lower = {f.lower(): f for f in fields}
    for n in names:
        if n.lower() in lower:
            return lower[n.lower()]
    return None


def download():
    info = get_json(SERVICE + "?f=json")
    fields = [f["name"] for f in info.get("fields", [])]
    print("Trail fields:", fields)
    unit_f = pick(fields, "UNITCODE", "UNIT_CODE", "PARKCODE")
    name_f = pick(fields, "TRLNAME", "TRAILNAME", "TRAIL_NAME", "NAME", "MAPLABEL")
    alt_f = pick(fields, "TRLALTNAME", "ALTNAME", "MAPLABEL")
    status_f = pick(fields, "TRLSTATUS", "STATUS")
    oid_f = pick(fields, "OBJECTID", "FID") or "OBJECTID"
    if not unit_f or not name_f:
        raise RuntimeError(f"Could not find park and name fields in {fields}")
    page = min(int(info.get("maxRecordCount") or 1000), 2000)
    out_fields = ",".join(f for f in (unit_f, name_f, alt_f, status_f, oid_f) if f)
    segments, offset = [], 0
    while True:
        q = urllib.parse.urlencode({
            "where": "1=1", "outFields": out_fields, "returnGeometry": "true", "outSR": "4326",
            "geometryPrecision": "5", "orderByFields": oid_f, "resultOffset": offset,
            "resultRecordCount": page, "f": "json"})
        data = get_json(f"{SERVICE}/query?{q}")
        feats = data.get("features") or []
        for f in feats:
            a, g = f.get("attributes") or {}, f.get("geometry") or {}
            paths = g.get("paths") or []
            if not paths:
                continue
            status = str(a.get(status_f) or "") if status_f else ""
            if re.search(r"closed|decommission|abandon|proposed|planned", status, re.I):
                continue
            segments.append({"unit": str(a.get(unit_f) or "").strip().lower(),
                             "name": str(a.get(name_f) or a.get(alt_f) or "").strip(),
                             "paths": paths})
        offset += len(feats)
        if offset % 10000 < page:
            print(f"  {offset} segments read")
        if not feats or not data.get("exceededTransferLimit", len(feats) == page):
            break
    print(f"Read {len(segments)} open trail segments")
    return segments


def clean_name(name):
    name = re.sub(r"\s+", " ", name).strip()
    if name.isupper() or name.islower():
        name = " ".join(w if w in ("NPS",) else w.capitalize() for w in name.lower().split())
    return name


# ---------- Elevation ----------
class Elevation:
    def __init__(self):
        from PIL import Image  # installed in the workflow
        self.Image = Image
        self.tiles = {}

    def tile(self, x, y):
        key = (x, y)
        if key not in self.tiles:
            try:
                img = self.Image.open(io.BytesIO(get(TILE.format(z=ZOOM, x=x, y=y), timeout=60))).convert("RGB")
                self.tiles[key] = img.load()
            except Exception as err:
                print(f"  no elevation tile {x},{y}: {err}")
                self.tiles[key] = None
        return self.tiles[key]

    def at(self, lon, lat):
        n = 2 ** ZOOM
        fx = (lon + 180) / 360 * n
        fy = (1 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2 * n
        x, y = int(fx), int(fy)
        px = self.tile(x, y)
        if px is None:
            return None
        u, v = min(255, int((fx - x) * 256)), min(255, int((fy - y) * 256))
        r, g, b = px[u, v]
        return r * 256 + g + b / 256 - 32768  # meters

    def climb(self, paths, step_km=0.05):
        """Total feet up and down along the paths, sampling every ~50 m, ignoring jitter under 5 m."""
        up = down = 0.0
        for path in paths:
            pts = []
            for i in range(len(path) - 1):
                a, b = path[i], path[i + 1]
                d = km(a, b)
                n = max(1, int(d / step_km))
                for k in range(n):
                    t = k / n
                    pts.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
            pts.append(tuple(path[-1]))
            elev = [e for e in (self.at(lon, lat) for lon, lat in pts) if e is not None]
            if len(elev) < 2:
                continue
            ref = elev[0]
            for e in elev[1:]:
                if e - ref >= 5:
                    up += e - ref; ref = e
                elif ref - e >= 5:
                    down += ref - e; ref = e
        return round(up * 3.28084), round(down * 3.28084)


def main():
    try:
        segments = download()
    except Exception as err:
        print(f"Trails: FAILED ({err}); keeping the previous file", file=sys.stderr)
        return 0
    parks = {}
    for s in segments:
        miles = sum(km(p[i], p[i + 1]) for p in s["paths"] for i in range(len(p) - 1)) * 0.621371
        park = parks.setdefault(s["unit"], {"count": 0, "miles": 0.0, "named": {}})
        park["miles"] += miles
        name = clean_name(s["name"])
        if not name or SKIP_NAME.match(name):
            continue
        t = park["named"].setdefault(name.lower(), {"name": name, "miles": 0.0, "paths": []})
        t["miles"] += miles
        t["paths"].extend(s["paths"])
    try:
        elevation = Elevation()
    except Exception as err:
        print(f"Elevation off ({err})")
        elevation = None
    out = {}
    started = time.time()
    for unit, park in sorted(parks.items()):
        named = sorted(park["named"].values(), key=lambda t: -t["miles"])
        trails = []
        for t in named[:KEEP_PER_PARK]:
            if t["miles"] < 0.2:
                continue
            row = {"name": t["name"], "miles": round(t["miles"], 1)}
            if elevation:
                row["up"], row["down"] = elevation.climb(t["paths"])
            trails.append(row)
        out[unit] = {"count": len(park["named"]), "miles": round(park["miles"]), "trails": trails}
    print(f"Elevation done in {time.time() - started:.0f}s with {len(elevation.tiles) if elevation else 0} tiles")
    OUT.write_text(json.dumps({"fetchedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                               "source": SERVICE, "parks": out}, separators=(",", ":")))
    print(f"Saved trails for {len(out)} parks to {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
