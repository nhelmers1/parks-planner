"""Trails from OpenStreetMap for every park, with length and climb.

Why OpenStreetMap: the park service's public trail map only covers some parks (Yosemite
has 34 of its ~800 miles there). OpenStreetMap volunteers map nearly every trail, and
many named hiking routes are stored as whole routes, which gives true trail lengths.

For each park: hiking routes and named paths inside the park outline (from our
boundaries file). Climb comes from terrain tiles at zoom 14 (about 10 m detail),
smoothed so small bumps in the data don't add up to fake climbing.

Writes data/raw/osm_trails.json. Runs on GitHub (Overpass isn't reachable from every
network). If it fails for a park, that park keeps its previous values.
"""
import io
import json
import os
import math
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PARKS = ROOT / "data" / "parks.json"
BOUNDS = ROOT / "data" / "boundaries.geojson"
SIGNATURE = ROOT / "data" / "hand" / "signature_hikes.txt"
OUT = ROOT / "data" / "raw" / "osm_trails.json"
REFRESH_DAYS = 25  # a park's trails are re-fetched once they are this old
OVERPASS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]
TILE = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
ZOOM = 14
KEEP_PER_PARK = 12
PATHS = "path|footway|track|bridleway|steps"
SKIP_NAME = re.compile(r"(sidewalk|parking|road$|street$|drive$|avenue$|boulevard|highway|^unnamed|connector$|spur$)", re.I)


def get(url, data=None, timeout=240):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": "parks-planner-data-build (personal trip planner)"})
    with urllib.request.urlopen(req, timeout=timeout) as res:
        return res.read()


def overpass(query):
    body = urllib.parse.urlencode({"data": query}).encode()
    last = None
    for attempt in range(6):
        url = OVERPASS[attempt % len(OVERPASS)]
        try:
            return json.loads(get(url, body))
        except Exception as err:
            last = err
            time.sleep(10 * (attempt + 1))
    raise last


def km(a, b):  # points are (lon, lat)
    p = math.pi / 180
    h = (math.sin((b[1] - a[1]) * p / 2) ** 2
         + math.cos(a[1] * p) * math.cos(b[1] * p) * math.sin((b[0] - a[0]) * p / 2) ** 2)
    return 12742 * math.asin(math.sqrt(min(1, h)))


def line_km(pts):
    return sum(km(pts[i], pts[i + 1]) for i in range(len(pts) - 1))


# ---------- Park outlines ----------
def rings_of(geom):
    polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
    return [poly[0] for poly in polys]


def inside(pt, rings):
    x, y = pt
    for ring in rings:
        hit = False
        j = len(ring) - 1
        for i in range(len(ring)):
            xi, yi = ring[i]; xj, yj = ring[j]
            if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
                hit = not hit
            j = i
        if hit:
            return True
    return False


# ---------- Elevation ----------
class Elevation:
    def __init__(self):
        from PIL import Image
        self.Image, self.tiles = Image, {}

    def at(self, lon, lat):
        n = 2 ** ZOOM
        fx = (lon + 180) / 360 * n
        fy = (1 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2 * n
        x, y = int(fx), int(fy)
        if (x, y) not in self.tiles:
            try:
                img = self.Image.open(io.BytesIO(get(TILE.format(z=ZOOM, x=x, y=y), timeout=60))).convert("RGB")
                self.tiles[(x, y)] = img.load()
            except Exception:
                self.tiles[(x, y)] = None
        px = self.tiles[(x, y)]
        if px is None:
            return None
        r, g, b = px[min(255, int((fx - x) * 256)), min(255, int((fy - y) * 256))]
        return r * 256 + g + b / 256 - 32768

    def profile(self, line, step_km=0.03):
        pts = []
        for i in range(len(line) - 1):
            a, b = line[i], line[i + 1]
            n = max(1, int(km(a, b) / step_km))
            pts.extend((a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n) for k in range(n))
        pts.append(line[-1])
        elev = [self.at(*p) for p in pts]
        elev = [e for e in elev if e is not None]
        # smooth: moving average over ~150 m
        w = 2
        return [sum(elev[max(0, i - w):i + w + 1]) / len(elev[max(0, i - w):i + w + 1]) for i in range(len(elev))]

    def climb(self, lines):
        """Feet up and down, walking each line start to end, ignoring changes under 4 m."""
        up = down = 0.0
        for line in lines:
            elev = self.profile(line)
            if len(elev) < 2:
                continue
            ref = elev[0]
            for e in elev[1:]:
                if e - ref >= 4:
                    up += e - ref; ref = e
                elif ref - e >= 4:
                    down += ref - e; ref = e
        return round(up * 3.28084), round(down * 3.28084)


# ---------- Joining pieces into trails ----------
def chain(lines):
    """Join way pieces end to end where they touch, so a route reads as few long lines."""
    lines = [list(l) for l in lines if len(l) > 1]
    out = []
    while lines:
        cur = lines.pop(0)
        grown = True
        while grown:
            grown = False
            for i, l in enumerate(lines):
                if km(cur[-1], l[0]) < 0.02: cur += l[1:]
                elif km(cur[-1], l[-1]) < 0.02: cur += l[::-1][1:]
                elif km(cur[0], l[-1]) < 0.02: cur = l + cur[1:]
                elif km(cur[0], l[0]) < 0.02: cur = l[::-1] + cur[1:]
                else: continue
                lines.pop(i); grown = True; break
        out.append(cur)
    return out


def tidy(name):
    return re.sub(r"\s+", " ", name or "").strip()


def park_trails(bbox, rings):
    s, w, n, e = bbox[1], bbox[0], bbox[3], bbox[2]
    q = f"""[out:json][timeout:200];
(
  relation["route"="hiking"]({s},{w},{n},{e});
  way["highway"~"^({PATHS})$"]["name"]({s},{w},{n},{e});
);
out geom;"""
    data = overpass(q)
    ways, rels, in_rel = {}, [], set()
    for el in data.get("elements", []):
        if el["type"] == "way" and el.get("geometry"):
            t = el.get("tags", {})
            if t.get("footway") in ("sidewalk", "crossing") or t.get("access") in ("private", "no") or t.get("informal") == "yes":
                continue
            ways[el["id"]] = {"name": tidy(t.get("name")), "pts": [(g["lon"], g["lat"]) for g in el["geometry"]],
                              "sac": t.get("sac_scale")}
        elif el["type"] == "relation":
            rels.append(el)
    trails = {}

    def add(name, lines, sac=None):
        if not name or SKIP_NAME.search(name):
            return
        inner = [l for l in lines if l and inside(l[len(l) // 2], rings)]
        if not inner:
            return
        t = trails.setdefault(name.lower(), {"name": name, "lines": [], "sac": set()})
        t["lines"].extend(inner)
        if sac:
            t["sac"].add(sac)

    for r in rels:
        name = tidy(r.get("tags", {}).get("name"))
        lines = []
        for m in r.get("members", []):
            if m.get("type") == "way" and m.get("geometry"):
                lines.append([(g["lon"], g["lat"]) for g in m["geometry"]])
                in_rel.add(m.get("ref"))
        add(name, lines)
    for wid, wy in ways.items():
        if wid not in in_rel:
            add(wy["name"], [wy["pts"]], wy["sac"])
    for t in trails.values():
        t["lines"] = chain(t["lines"])
        t["miles"] = sum(line_km(l) for l in t["lines"]) * 0.621371
    return trails


SAC_WORD = {"hiking": "easy path", "mountain_hiking": "mountain trail", "demanding_mountain_hiking": "demanding mountain trail",
            "alpine_hiking": "alpine route", "demanding_alpine_hiking": "demanding alpine route", "difficult_alpine_hiking": "difficult alpine route"}


def main():
    parks = json.loads(PARKS.read_text())["parks"]
    shapes = {f["properties"]["id"]: f["geometry"] for f in json.loads(BOUNDS.read_text())["features"]}
    prev = json.loads(OUT.read_text()) if OUT.exists() else {}
    old = prev.get("parks", {})
    # Entries from before batching have no "at": date them by the file's fetch time.
    try:
        fetched = time.mktime(time.strptime(prev.get("fetchedAt", ""), "%Y-%m-%dT%H:%M:%SZ")) - time.timezone
    except ValueError:
        fetched = 0
    for v in old.values():
        v.setdefault("at", int(fetched))
    try:
        elevation = Elevation()
    except Exception as err:
        print(f"Elevation off ({err})"); elevation = None
    # Works in batches so a run never hits GitHub's time limit: parks done in the last
    # REFRESH_DAYS are kept, the rest are fetched (oldest first) until TIME_BUDGET runs out,
    # and whatever got done is saved. The next run picks up where this one stopped.
    budget = float(os.environ.get("TIME_BUDGET", 4 * 3600))
    now = time.time()
    fresh = lambda pid: now - (old.get(pid) or {}).get("at", 0) < REFRESH_DAYS * 86400
    out, started, failed, skipped_for_time = dict(old), time.time(), 0, 0
    todo = [p for p in parks if shapes.get(p["id"]) and p.get("type") != "Trail" and not fresh(p["id"])]
    todo.sort(key=lambda p: (old.get(p["id"]) or {}).get("at", 0))
    print(f"{len(todo)} parks to fetch, {len(parks) - len(todo)} up to date")
    for i, p in enumerate(todo):
        if time.time() - started > budget:
            skipped_for_time = len(todo) - i
            print(f"Time budget used; {skipped_for_time} parks left for the next run")
            break
        pid, geom = p["id"], shapes.get(p["id"])
        try:
            trails = park_trails(p["bbox"], rings_of(geom))
        except Exception as err:
            failed += 1
            print(f"  {pid}: failed ({err}); keeping previous")
            if pid in old:
                out[pid] = old[pid]
            continue
        named = sorted(trails.values(), key=lambda t: -t["miles"])
        named = [t for t in named if t["miles"] >= 0.2]
        rows = []
        for t in named[:KEEP_PER_PARK]:
            row = {"name": t["name"], "miles": round(t["miles"], 1), "pieces": len(t["lines"])}
            if elevation:
                row["up"], row["down"] = elevation.climb(t["lines"])
            if t["sac"]:
                row["sac"] = sorted(t["sac"])[-1]
            rows.append(row)
        out[pid] = {"count": len(named), "miles": round(sum(t["miles"] for t in named)), "trails": rows,
                    "at": int(time.time())}
        if i % 25 == 0:
            print(f"  {i}/{len(todo)} parks, {time.time() - started:.0f}s", flush=True)
        time.sleep(1)
    OUT.write_text(json.dumps({"fetchedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                               "source": "OpenStreetMap contributors (ODbL)",
                               "complete": skipped_for_time == 0, "parks": out}, separators=(",", ":")))
    print(f"Saved OSM trails for {len(out)} parks ({failed} failed) in {time.time() - started:.0f}s")
    # How close are we on hikes with published numbers? (for checking, not used in the app)
    sig = [l.split("|") for l in SIGNATURE.read_text().splitlines() if l and not l.startswith("#")]
    for park, name, miles, gain, kind in sig:
        for r in (out.get(park) or {}).get("trails", []):
            key = re.sub(r"\(.*?\)| trail| loop", "", name.lower()).strip()
            if key and key in r["name"].lower():
                print(f"  CHECK {park} {name}: published {miles} mi {kind} {gain} ft | OSM {r['name']} {r['miles']} mi "
                      f"up {r.get('up')} down {r.get('down')} pieces {r['pieces']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
