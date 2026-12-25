"""Builds data/canada_extras.json: nearest airports, monthly weather, best months to visit
and hand-picked signature hikes for Canada's parks (the same "When to go" section the
US national parks have).

Sources (free, no key):
  - Airports: OurAirports (public domain), US and Canadian airports with scheduled flights.
  - Weather: Environment and Climate Change Canada's Canadian Climate Normals 1981-2010
    (api.weather.gc.ca, Open Government Licence - Canada), nearest station within 120 km.
  - Signature hikes: data/hand/signature_hikes_canada.txt.
No monthly visitor counts: Parks Canada publishes yearly totals only, so best months
come from the weather. Runs on GitHub Actions (the weather service isn't reachable everywhere).
"""
import csv
import io
import json
import sys
import time
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_extras as bx  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
PARKS = ROOT / "data" / "canada_parks.json"
BOUNDS = ROOT / "data" / "canada_boundaries.geojson"
OUT = ROOT / "data" / "canada_extras.json"
SIGNATURE = ROOT / "data" / "hand" / "signature_hikes_canada.txt"
API = "https://api.weather.gc.ca/collections"
# Normal ids: 5 mean daily max, 8 mean daily min (deg C), 56 total precipitation (mm), 54 snowfall (cm).
NORMALS = {5: "hi", 8: "lo", 56: "prcp", 54: "snow"}
PAGE = 1000  # the service times out on big pages


def load_airports():
    text = bx.get(bx.AIRPORTS_URL).decode("utf-8")
    out = []
    for r in csv.DictReader(io.StringIO(text)):
        if r["iso_country"] not in ("CA", "US") or r["scheduled_service"] != "yes" or not r["iata_code"]:
            continue
        if r["type"] not in ("large_airport", "medium_airport", "small_airport"):
            continue
        out.append({"code": r["iata_code"], "name": r["name"], "city": r["municipality"],
                    "size": {"large_airport": "major", "medium_airport": "regional", "small_airport": "small"}[r["type"]],
                    "lat": float(r["latitude_deg"]), "lon": float(r["longitude_deg"])})
    return out


def items(collection, params):
    """Every item of an api.weather.gc.ca collection matching params, page by page."""
    out, offset = [], 0
    while True:
        q = dict(params, f="json", limit=PAGE, offset=offset)
        for attempt in range(4):
            try:
                d = json.loads(bx.get(f"{API}/{collection}/items?" + urllib.parse.urlencode(q), timeout=300))
                break
            except Exception as err:  # noqa: BLE001
                if attempt == 3:
                    raise
                print("  retry", err, flush=True)
                time.sleep(20 * (attempt + 1))
        feats = d.get("features", [])
        out += feats
        if len(feats) < PAGE:
            return out
        offset += len(feats)


def load_stations():
    elev = {}
    for f in items("climate-stations", {"HAS_NORMALS_DATA": "Y", "properties": "CLIMATE_IDENTIFIER,ELEVATION"}):
        p = f["properties"]
        try:
            elev[p["CLIMATE_IDENTIFIER"]] = float(p.get("ELEVATION") or "nan")
        except ValueError:
            pass
    st = {}
    for nid, key in NORMALS.items():
        rows = items("climate-normals", {"NORMAL_ID": nid, "CURRENT_FLAG": "Y",
                                         "properties": "CLIMATE_IDENTIFIER,STATION_NAME,MONTH,VALUE"})
        print(f"  normal {nid}: {len(rows)} values", flush=True)
        for f in rows:
            p = f["properties"]
            if not (1 <= (p.get("MONTH") or 0) <= 12) or p.get("VALUE") is None:
                continue
            lon, lat = f["geometry"]["coordinates"][:2]
            s = st.setdefault(p["CLIMATE_IDENTIFIER"], {"name": p["STATION_NAME"], "lat": lat, "lon": lon,
                                                         "elevM": elev.get(p["CLIMATE_IDENTIFIER"], 0) or 0})
            s.setdefault(key, [None] * 12)[p["MONTH"] - 1] = p["VALUE"]
    out = []
    for s in st.values():
        if not s.get("hi") or not s.get("lo") or None in s["hi"] or None in s["lo"]:
            continue
        f = lambda c: c * 9 / 5 + 32
        out.append({"name": s["name"], "lat": s["lat"], "lon": s["lon"], "elevM": s["elevM"],
                    "hi": [f(v) for v in s["hi"]], "lo": [f(v) for v in s["lo"]],
                    "prcp": [v / 25.4 for v in s["prcp"]] if s.get("prcp") and None not in s["prcp"] else None,
                    # Snowfall in cm -> inches
                    "snow": [v / 2.54 for v in s["snow"]] if s.get("snow") and None not in s["snow"] else None})
    return out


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
            h["level"], h["hours"] = bx.hike_effort(miles, gain)
        out.setdefault(park, []).append(h)
    return out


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
    stations = attempt("Weather stations", load_stations)
    signature = load_signature()
    out = {}
    for p in parks:
        pts, prev = bx.park_points(p, shapes.get(p["id"])), old.get(p["id"], {})
        e = {"airports": bx.nearest_airports(pts, airports) if airports else prev.get("airports"),
             "climate": bx.nearest_station(pts, stations) if stations else prev.get("climate")}
        if e["climate"]:
            e["climate"]["station"] = e["climate"]["station"].title()
        e["monthScores"], e["bestMonths"] = bx.best_months(e["climate"], None)
        if not e["climate"]:
            e["monthScores"], e["bestMonths"] = None, None
        e["signature"] = signature.get(p["id"])
        out[p["id"]] = {k: v for k, v in e.items() if v}
    OUT.write_text(json.dumps({"generatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "parks": out},
                              separators=(",", ":")))
    print(f"Wrote extras for {len(out)} parks: {sum(1 for e in out.values() if e.get('airports'))} with airports, "
          f"{sum(1 for e in out.values() if e.get('climate'))} with weather, "
          f"{sum(1 for e in out.values() if e.get('signature'))} with signature hikes")


if __name__ == "__main__":
    main()
