"""Builds data/europe_extras.json: nearest airports, monthly weather, best months to visit
and hand-picked signature hikes for Europe's national parks.

Sources (free, no key):
  - Airports: OurAirports (public domain), European airports with scheduled flights.
  - Weather: 1991-2020 station normals from Meteostat (CC BY-NC 4.0), nearest station within
    80 km that has them; otherwise NASA POWER's 2001-2020 averages for the park's spot.
  - Signature hikes: data/hand/signature_hikes_europe.txt.
Best months come from the weather (no monthly visitor counts). Runs on GitHub Actions.
"""
import csv
import gzip
import io
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_extras as bx  # noqa: E402
import build_extras_canada as bxc  # noqa: E402
from fetch_europe import COUNTRIES  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
# EXTRAS=world or heritage: the same for the world's national parks or the World Heritage sites.
DS = os.environ.get("EXTRAS", "europe")
PARKS = ROOT / "data" / f"{DS}_parks.json"
BOUNDS = ROOT / "data" / f"{DS}_boundaries.geojson"
OUT = ROOT / "data" / f"{DS}_extras.json"
SIGNATURE = ROOT / "data" / "hand" / f"signature_hikes_{DS}.txt"
EU2 = {v[0] for v in COUNTRIES.values()} if DS == "europe" else \
    set(json.loads((ROOT / "scripts" / "data" / "world_countries.json").read_text())) | {"US", "CA"}
STATIONS = "https://bulk.meteostat.net/v2/stations/full.json.gz"
NORMALS = "https://bulk.meteostat.net/v2/normals/{id}.csv.gz"
POWER = ("https://power.larc.nasa.gov/api/temporal/climatology/point?parameters=T2M,T2M_RANGE,PRECTOTCORR"
         "&community=RE&longitude={lon:.3f}&latitude={lat:.3f}&format=JSON&start=2001&end=2020")
MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
f_ = lambda c: c * 9 / 5 + 32  # noqa: E731


def load_airports():
    text = bx.get(bx.AIRPORTS_URL).decode("utf-8")
    out = []
    for r in csv.DictReader(io.StringIO(text)):
        if r["iso_country"] not in EU2 or r["scheduled_service"] != "yes" or not r["iata_code"]:
            continue
        if r["type"] not in ("large_airport", "medium_airport", "small_airport"):
            continue
        out.append({"code": r["iata_code"], "name": r["name"], "city": r["municipality"],
                    "size": {"large_airport": "major", "medium_airport": "regional", "small_airport": "small"}[r["type"]],
                    "lat": float(r["latitude_deg"]), "lon": float(r["longitude_deg"])})
    return out


def load_station_list():
    d = json.loads(gzip.decompress(bx.get(STATIONS, timeout=300)))
    out = []
    for s in d:
        loc = s.get("location") or {}
        inv = (s.get("inventory") or {}).get("normals") or {}
        if s.get("country") not in EU2 or not inv.get("start") or loc.get("latitude") is None:
            continue
        out.append({"id": s["id"], "name": (s.get("name") or {}).get("en") or s["id"], "lat": loc["latitude"],
                    "lon": loc["longitude"], "elevM": loc.get("elevation") or 0})
    return out


_normals = {}


def station_normals(s):
    """Monthly normals of a Meteostat station, or None if it has no complete set."""
    if s["id"] in _normals:
        return _normals[s["id"]]
    got = None
    try:
        rows = list(csv.reader(io.StringIO(gzip.decompress(bx.get(NORMALS.format(id=s["id"]), timeout=60)).decode())))
        # Columns: start, end, month, tmin, tmax, prcp, wspd, pres, tsun. Use the latest period.
        latest = max(int(r[1]) for r in rows if r and r[1].isdigit())
        by = {int(r[2]): r for r in rows if r and r[1] == str(latest)}
        if all(m in by and by[m][3] and by[m][4] for m in range(1, 13)):
            got = {"hi": [f_(float(by[m][4])) for m in range(1, 13)], "lo": [f_(float(by[m][3])) for m in range(1, 13)],
                   "prcp": [float(by[m][5]) / 25.4 for m in range(1, 13)] if all(by[m][5] for m in range(1, 13)) else None,
                   "period": f"{int(by[1][0])}-{latest}"}
    except Exception as err:  # noqa: BLE001
        print("  normals failed", s["id"], str(err)[:80])
    _normals[s["id"]] = got
    time.sleep(0.2)
    return got


def station_climate(pts, stations, elev=None):
    """Nearest station with normals, but weighing height too: a summit hut 4 miles from a valley
    village (Triglav's Kredarica, 8,200 ft) is less like where people stay than a valley station
    20 miles off. The target is a quarter of the way up from the park's lowest ground."""
    target = elev[0] + 0.25 * (elev[1] - elev[0]) if elev else None
    def cost(d, s):
        return d + (abs((s["elevM"] or 0) - target) / 25 if target is not None else 0)  # 1,000 m ~ 40 km
    near = sorted(((bx.min_dist(pts, s["lat"], s["lon"]), s) for s in bx.candidates(pts, stations, 0.8)),
                  key=lambda x: cost(*x))
    for d, s in near[:12]:  # many listed stations have no normals file
        if d > 80:
            continue
        n = station_normals(s)
        if n:
            out = {"station": bx.nice_station_name(s["name"]), "miles": round(d * bx.MI_PER_KM),
                   "elevFt": round(s["elevM"] * 3.28084), "hi": [round(v) for v in n["hi"]],
                   "lo": [round(v) for v in n["lo"]]}
            if n["prcp"]:
                out["rain"] = [round(v, 1) for v in n["prcp"]]
            return out
    return None


def power_climate(p):
    for attempt in range(3):
        try:
            d = json.loads(bx.get(POWER.format(lat=p["lat"], lon=p["lon"]), timeout=120))
            par = d["properties"]["parameter"]
            elev = (d.get("geometry", {}).get("coordinates") or [0, 0, 0])
            out = {"station": "NASA POWER weather model", "model": True,
                   "elevFt": round((elev[2] if len(elev) > 2 and elev[2] is not None else 0) * 3.28084),
                   # Its monthly T2M_MAX is the hottest day, not the average high: use the mean
                   # temperature and the average day-night range instead.
                   "hi": [round(f_(par["T2M"][m] + par["T2M_RANGE"][m] / 2)) for m in MONTHS],
                   "lo": [round(f_(par["T2M"][m] - par["T2M_RANGE"][m] / 2)) for m in MONTHS],
                   # mm per day -> inches per month
                   "rain": [round(par["PRECTOTCORR"][m] * d_ / 25.4, 1) for m, d_ in
                            zip(MONTHS, [31, 28.25, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31])]}
            return out
        except Exception as err:  # noqa: BLE001
            print("  power retry", p["name"], str(err)[:80], flush=True)
            time.sleep(10 * (attempt + 1))
    return None


def main():
    parks = json.loads(PARKS.read_text())["parks"]
    shapes = {f["properties"]["id"]: f["geometry"] for f in json.loads(BOUNDS.read_text())["features"]}
    old = json.loads(OUT.read_text())["parks"] if OUT.exists() else {}

    def attempt(label, fn):
        try:
            t = time.time()
            r = fn()
            print(f"{label}: ok in {time.time() - t:.0f}s ({len(r)})", flush=True)
            return r
        except Exception as err:  # keep old values when a source is down
            print(f"{label}: FAILED ({err}); keeping previous values", file=sys.stderr)
            return None

    airports = attempt("Airports", load_airports)
    stations = attempt("Weather stations", load_station_list) or []
    signature = {}
    if SIGNATURE.exists():
        bxc.SIGNATURE = SIGNATURE  # same file format as Canada's
        signature = bxc.load_signature()
    out, n_station, n_model = {}, 0, 0
    for i, p in enumerate(parks):
        pts, prev = bx.park_points(p, shapes.get(p["id"])), old.get(p["id"], {})
        clim = station_climate(pts, stations, p.get("elev")) if stations else None
        if clim:
            n_station += 1
        else:
            clim = power_climate(p) or prev.get("climate")
            n_model += 1 if clim else 0
        e = {"airports": bx.nearest_airports(pts, airports) if airports else prev.get("airports"), "climate": clim}
        e["monthScores"], e["bestMonths"] = bx.best_months(e["climate"], None) if clim else (None, None)
        e["signature"] = signature.get(p["id"])
        out[p["id"]] = {k: v for k, v in e.items() if v}
        if i % 50 == 0:
            print(f"  {i}/{len(parks)}: {n_station} from stations, {n_model} from the model", flush=True)
    OUT.write_text(json.dumps({"generatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "parks": out},
                              separators=(",", ":")))
    print(f"Wrote extras for {len(out)} parks: {sum(1 for e in out.values() if e.get('airports'))} with airports, "
          f"{n_station} station weather, {n_model} model weather, "
          f"{sum(1 for e in out.values() if e.get('signature'))} with signature hikes")


if __name__ == "__main__":
    main()
