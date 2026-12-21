"""Builds data/extras.json: nearest airports, monthly weather, crowds by month
and best months to visit, for every park.

Sources (all free, no key):
  - Airports: OurAirports (public domain), airports with scheduled passenger flights.
  - Weather: NOAA U.S. Climate Normals 1991-2020, monthly, from the nearest
    weather station with full temperature records.
  - Crowds: NPS Visitor Use Statistics (recreation visits per month, last 3 years).

Distances are measured from the park's outline and key locations, not its center.
If a source can't be reached, the previous values in data/extras.json are kept.
"""
import csv
import io
import json
import math
import sys
import tarfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PARKS = ROOT / "data" / "parks.json"
BOUNDS = ROOT / "data" / "boundaries.geojson"
OUT = ROOT / "data" / "extras.json"
HIKES = ROOT / "data" / "raw" / "nps_hikes.json"
SIGNATURE = ROOT / "data" / "hand" / "signature_hikes.txt"
TRAILS = ROOT / "data" / "raw" / "osm_trails.json"


def load_trails():
    """Official NPS trails: count, total miles, and the longest named ones with climb."""
    if not TRAILS.exists():
        return {}
    out = {}
    for unit, t in json.loads(TRAILS.read_text())["parks"].items():
        rows = []
        for r in t.get("trails") or []:
            row = {"name": r["name"], "miles": r["miles"]}
            if r.get("sac"):
                row["sac"] = r["sac"]
            if "up" in r:
                row["climb"] = max(r["up"], r["down"])
                row["level"], row["hours"] = hike_effort(r["miles"], row["climb"])
            rows.append(row)
        out[unit] = {"count": t.get("count", 0), "miles": t.get("miles", 0), "list": rows}
    return out


def hike_effort(miles, gain):
    """Difficulty and rough hiking time from distance and climb.
    Effort miles = miles + 2 per 1,000 ft of climb. Time = 2 mph plus 1 hour per 2,000 ft."""
    effort = miles + 2 * gain / 1000
    level = "Easy" if effort < 4 else "Moderate" if effort < 8 else "Hard" if effort < 14 else "Very hard"
    hours = miles / 2 + gain / 2000
    return level, round(hours * 2) / 2


def load_signature():
    out = {}
    for line in SIGNATURE.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        park, name, miles, gain, kind = [x.strip() for x in line.split("|")]
        miles, gain = float(miles), int(gain)
        h = {"name": name, "kind": {"rt": "round-trip", "loop": "loop", "ow": "one-way"}[kind]}
        if miles:
            h["miles"], h["gain"] = miles, gain
            h["level"], h["hours"] = hike_effort(miles, gain)
        out.setdefault(park, []).append(h)
    return out

AIRPORTS_URL = "https://raw.githubusercontent.com/davidmegginson/ourairports-data/main/airports.csv"
NORMALS_URL = ("https://noaa-normals-pds.s3.amazonaws.com/normals-monthly/1991-2020/archive/"
               "us-climate-normals_1991-2020_v1.0.1_monthly_multivariate_by-station_c20230404.tar.gz")
VISITS_URL = ("https://irmaservices.nps.gov/v3/rest/stats/visitation?unitCodes={codes}"
              "&startMonth=1&startYear={y0}&endMonth=12&endYear={y1}")

US_COUNTRIES = {"US", "PR", "VI", "GU", "AS", "MP"}
MI_PER_KM = 0.621371


def get(url, timeout=120):
    req = urllib.request.Request(url, headers={"User-Agent": "parks-planner-data-build", "Accept": "application/json, */*"})
    with urllib.request.urlopen(req, timeout=timeout) as res:
        return res.read()


def km(lat1, lon1, lat2, lon2):
    p = math.pi / 180
    a = (math.sin((lat2 - lat1) * p / 2) ** 2
         + math.cos(lat1 * p) * math.cos(lat2 * p) * math.sin((lon2 - lon1) * p / 2) ** 2)
    return 12742 * math.asin(math.sqrt(min(1, a)))


def park_points(park, shape):
    """Points that stand for the park: key locations, outline vertices (thinned), center."""
    pts = [(loc["lat"], loc["lon"]) for loc in park.get("locations") or []]
    if park.get("lat") is not None:
        pts.append((park["lat"], park["lon"]))
    if shape:
        polys = shape["coordinates"] if shape["type"] == "MultiPolygon" else [shape["coordinates"]]
        ring_pts = [(lat, lon) for poly in polys for lon, lat in poly[0]]
        step = max(1, len(ring_pts) // 400)
        pts.extend(ring_pts[::step])
    return pts


def min_dist(points, lat, lon):
    return min(km(a, b, lat, lon) for a, b in points) if points else float("inf")


def candidates(points, items, pad_deg):
    """Items inside the points' bounding box grown by pad_deg (a quick pre-filter)."""
    lats = [a for a, _ in points]; lons = [b for _, b in points]
    la0, la1, lo0, lo1 = min(lats) - pad_deg, max(lats) + pad_deg, min(lons) - pad_deg * 1.5, max(lons) + pad_deg * 1.5
    return [x for x in items if la0 <= x["lat"] <= la1 and lo0 <= x["lon"] <= lo1]


# ---------- Airports ----------
def load_airports():
    text = get(AIRPORTS_URL).decode("utf-8")
    out = []
    for r in csv.DictReader(io.StringIO(text)):
        if r["iso_country"] not in US_COUNTRIES or r["scheduled_service"] != "yes" or not r["iata_code"]:
            continue
        if r["type"] not in ("large_airport", "medium_airport", "small_airport"):
            continue
        out.append({"code": r["iata_code"], "name": r["name"], "city": r["municipality"],
                    "size": {"large_airport": "major", "medium_airport": "regional", "small_airport": "small"}[r["type"]],
                    "lat": float(r["latitude_deg"]), "lon": float(r["longitude_deg"])})
    return out


def nearest_airports(points, airports):
    near = []
    pool = []
    for pad in (1.5, 3, 6, 15, 90):
        pool = candidates(points, airports, pad)
        if sum(1 for a in pool if a["size"] != "small") >= 4:
            break
    for a in pool:
        d = min_dist(points, a["lat"], a["lon"])
        near.append((d, a))
    near.sort(key=lambda x: x[0])
    picked = [x for x in near if x[1]["size"] != "small"][:3]
    small = next((x for x in near if x[1]["size"] == "small"), None)
    if small and small[0] < picked[0][0]:
        picked.insert(0, small)
    majors = [(min_dist(points, a["lat"], a["lon"]), a) for a in airports if a["size"] == "major"]
    major = min(majors, key=lambda x: x[0]) if majors else None
    if major and all(a["code"] != major[1]["code"] for _, a in picked):
        picked.append(major)
    return [{"code": a["code"], "name": a["name"], "city": a["city"], "size": a["size"],
             "miles": round(d * MI_PER_KM)} for d, a in picked]


# ---------- Weather ----------
def load_stations():
    raw = get(NORMALS_URL, timeout=600)
    stations = []
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as tar:
        for member in tar:
            if not member.isfile() or not member.name.endswith(".csv"):
                continue
            rows = list(csv.DictReader(io.TextIOWrapper(tar.extractfile(member), encoding="utf-8")))
            if len(rows) < 12:
                continue

            def series(col):
                vals = []
                for r in rows[:12]:
                    v = (r.get(col) or "").strip()
                    try:
                        f = float(v)
                    except ValueError:
                        return None
                    if f <= -7777:
                        return None
                    vals.append(f)
                return vals

            hi, lo = series("MLY-TMAX-NORMAL"), series("MLY-TMIN-NORMAL")
            if not hi or not lo:
                continue
            r0 = rows[0]
            stations.append({
                "name": r0["NAME"].strip(), "lat": float(r0["LATITUDE"]), "lon": float(r0["LONGITUDE"]),
                "elevM": float(r0["ELEVATION"]), "hi": hi, "lo": lo,
                "prcp": series("MLY-PRCP-NORMAL"), "snow": series("MLY-SNOW-NORMAL"),
            })
    return stations


def nice_station_name(name):
    name = name.rsplit(",", 1)[0]
    return " ".join(w.capitalize() if len(w) > 2 else w for w in name.split())


def nearest_station(points, stations):
    best = None
    for s in candidates(points, stations, 1.2):
        d = min_dist(points, s["lat"], s["lon"])
        if best is None or d < best[0]:
            best = (d, s)
    if not best or best[0] > 120:
        return None
    d, s = best
    out = {"station": nice_station_name(s["name"]), "miles": round(d * MI_PER_KM),
           "elevFt": round(s["elevM"] * 3.28084), "hi": [round(v) for v in s["hi"]], "lo": [round(v) for v in s["lo"]]}
    if s["prcp"]:
        out["rain"] = [round(v, 1) for v in s["prcp"]]
    if s["snow"]:
        out["snow"] = [round(v, 1) for v in s["snow"]]
    return out


# ---------- Crowds ----------
# Parks whose visitor counts are reported under other unit codes (summed together).
VISIT_ALIASES = {"seki": ["SEQU", "KICA"], "obed": ["OBRI"], "thje": ["JEFM"], "valr": ["VALR", "PERL"]}


def load_visits(codes):
    alias_of = {a.lower(): pid for pid, al in VISIT_ALIASES.items() for a in al}
    codes = [c for c in codes if c not in VISIT_ALIASES] + [a.lower() for al in VISIT_ALIASES.values() for a in al]
    year = time.gmtime().tm_year
    y0, y1 = year - 3, year - 1
    totals = {}
    batch = 40
    for i in range(0, len(codes), batch):
        chunk = codes[i:i + batch]
        data = json.loads(get(VISITS_URL.format(codes=",".join(c.upper() for c in chunk), y0=y0, y1=y1)))
        if i == 0:
            print("Visits sample:", json.dumps(data[:1] if isinstance(data, list) else data)[:400])
        rows = data if isinstance(data, list) else data.get("data") or data.get("Data") or []
        for r in rows:
            code = (r.get("UnitCode") or r.get("unitCode") or "").lower()
            code = alias_of.get(code, code)
            month = int(r.get("Month") or r.get("month") or 0)
            n = r.get("RecreationVisitors", r.get("recreationVisitors"))
            if not code or not 1 <= month <= 12 or n is None:
                continue
            yr = int(r.get("Year") or r.get("year") or 0)
            t = totals.setdefault(code, [{} for _ in range(12)])
            t[month - 1][yr] = t[month - 1].get(yr, 0) + float(n)
        time.sleep(0.5)
    out = {}
    for code, months in totals.items():
        avg = [sum(m.values()) / len(m) if m else 0 for m in months]
        if sum(avg) > 0:
            out[code] = [round(v) for v in avg]
    return out


# ---------- Hikes ----------
def load_hikes():
    """Hikes the park service lists, grouped by park. Longest first; distance only when stated."""
    if not HIKES.exists():
        return None
    by_park = {}
    for h in json.loads(HIKES.read_text())["data"]:
        for code in h.get("parkCodes") or []:
            by_park.setdefault(code, {})
            key = (h.get("title") or "").strip().lower()
            if key and key not in by_park[code]:
                by_park[code][key] = h
    out = {}
    for code, hikes in by_park.items():
        rows = sorted(hikes.values(), key=lambda h: (h.get("miles") is None, -(h.get("miles") or 0), h["title"]))
        out[code] = {"count": len(rows), "list": [{k: v for k, v in {
            "name": h["title"].strip(), "miles": h.get("miles"), "kind": h.get("milesKind"),
            "time": (h.get("duration") or "").strip() or None, "url": h.get("url")}.items() if v} for h in rows[:8]]}
    return out


# ---------- Best months ----------
def best_months(climate, visits):
    """Score each month 0-100. Mostly from when people actually visit (visitor
    counts show when roads, trails and facilities are open and conditions are
    good, which weather stations in a valley can miss), adjusted for
    comfortable weather and a little for peak crowds."""
    weather = []
    for m in range(12):
        s = 50.0
        if climate:
            hi, lo = climate["hi"][m], climate["lo"][m]
            if 60 <= hi <= 82:
                s += 30
            elif 50 <= hi < 60 or 82 < hi <= 90:
                s += 12
            elif hi > 98 or hi < 35:
                s -= 30
            elif hi > 90 or hi < 45:
                s -= 12
            if lo < 20:
                s -= 10
            rain = (climate.get("rain") or [0] * 12)[m]
            if rain > 5:
                s -= 10
            snow = (climate.get("snow") or [0] * 12)[m]
            if snow > 20:
                s -= 15
        weather.append(max(0, min(100, s)))
    scores = []
    for m in range(12):
        if visits and max(visits) > 0:
            share = visits[m] / max(visits)
            s = 0.65 * 100 * share ** 0.6 + 0.35 * weather[m]
            if share > 0.9:
                s -= 5  # the very busiest months: a bit worse
        else:
            s = weather[m]
        scores.append(round(max(0, min(100, s))))
    top = max(scores)
    best = [m + 1 for m in range(12) if scores[m] >= top - 10]
    return scores, best


def main():
    parks = json.loads(PARKS.read_text())["parks"]
    shapes = {f["properties"]["id"]: f["geometry"] for f in json.loads(BOUNDS.read_text())["features"]}
    old = json.loads(OUT.read_text())["parks"] if OUT.exists() else {}
    points = {p["id"]: park_points(p, shapes.get(p["id"])) for p in parks}

    def attempt(label, fn):
        try:
            t = time.time()
            r = fn()
            print(f"{label}: ok in {time.time() - t:.0f}s")
            return r
        except Exception as err:  # keep old values when a source is down
            print(f"{label}: FAILED ({err}); keeping previous values", file=sys.stderr)
            return None

    airports = attempt("Airports", load_airports)
    stations = attempt("Weather stations", load_stations)
    visits = attempt("Visits", lambda: load_visits([p["id"] for p in parks]))
    hikes = attempt("Hikes", load_hikes)
    signature = load_signature()
    official = load_trails()

    out = {}
    for p in parks:
        pid, pts, prev = p["id"], points[p["id"]], old.get(p["id"], {})
        e = {}
        e["airports"] = nearest_airports(pts, airports) if airports else prev.get("airports")
        e["climate"] = nearest_station(pts, stations) if stations else prev.get("climate")
        e["visits"] = visits.get(pid) if visits is not None else prev.get("visits")
        e["monthScores"], e["bestMonths"] = best_months(e["climate"], e["visits"])
        h = hikes.get(pid) if hikes is not None else None
        if h is None and hikes is None:
            e["hikes"], e["hikeCount"] = prev.get("hikes"), prev.get("hikeCount")
        elif h:
            e["hikes"], e["hikeCount"] = h["list"], h["count"]
        e["signature"] = signature.get(pid)
        e["trails"] = official.get(pid) if official.get(pid, {}).get("list") else None
        out[pid] = {k: v for k, v in e.items() if v}
    OUT.write_text(json.dumps({"generatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "parks": out},
                              separators=(",", ":")))
    print(f"Wrote extras for {len(out)} parks: "
          f"{sum(1 for e in out.values() if e.get('airports'))} with airports, "
          f"{sum(1 for e in out.values() if e.get('climate'))} with weather, "
          f"{sum(1 for e in out.values() if e.get('visits'))} with visitor counts, "
          f"{sum(1 for e in out.values() if e.get('hikes'))} with hikes, "
          f"{sum(1 for e in out.values() if e.get('trails'))} with official trails")


if __name__ == "__main__":
    main()
