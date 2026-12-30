"""Builds data/us_extras.json: nearest airports, monthly weather and best months for US state
parks, forests, BLM land and wilderness (the "When to go" section national parks have).

Same sources as build_extras.py: OurAirports and NOAA's 1991-2020 climate normals, with NASA
POWER's 2001-2020 averages for places with no station nearby. No visitor counts exist for
these, so best months come from the weather alone.

Stations often sit in a valley far below the park. Among nearby ones a closer height wins, and
if the pick is still 1,000+ ft off the middle of the park's height range, temperatures are
shifted by the usual 3.5 F per 1,000 ft.

There are 5,000+ places, so airports and stations are stored once and parks point at them:
  {"airports": {code: [name, city, size]},
   "stations": [{station, elevFt, hi, lo, rain, snow, model, monthScores, bestMonths}],
   "parks": {id: {"a": [[code, miles]], "c": [station number, miles],
                  "e": middle elevation ft, "t": degrees added, "s": monthScores, "b": bestMonths}}}
e, t, s and b are only there when temperatures were shifted.
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_extras as bx  # noqa: E402
import build_extras_europe as bxe  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = DATA / "us_extras.json"
RELIEF = DATA / "raw" / "lands" / "relief.json"
SETS = [("lands.json", "lands_boundaries.geojson"), ("state_parks.json", "state_boundaries.geojson")]
MAX_KM = 120
KM_PER_M = 0.05  # 100 m of height difference counts like 5 km of distance
SHIFT_FROM_FT = 1000
F_PER_FT = 3.5 / 1000


def pick_station(points, stations, mid_m):
    best = None
    for s in bx.candidates(points, stations, 1.2):
        d = bx.min_dist(points, s["lat"], s["lon"])
        if d > MAX_KM:
            continue
        cost = d + (abs(s["elevM"] - mid_m) * KM_PER_M if mid_m is not None else 0)
        if best is None or cost < best[0]:
            best = (cost, d, s)
    return best and best[1:]


def main():
    airports, stations = bx.load_airports(), bx.load_stations()
    print(f"{len(airports)} airports, {len(stations)} stations", flush=True)
    if len(airports) < 300 or len(stations) < 2000:
        sys.exit("A source came back nearly empty; keeping the old file.")
    relief = json.loads(RELIEF.read_text())
    st_out, st_index, air_out, parks_out = [], {}, {}, {}
    n_model = n_shift = 0

    def add_station(key, clim):
        if key not in st_index:
            scores, best = bx.best_months(clim, None)
            st_index[key] = len(st_out)
            st_out.append({**clim, "monthScores": scores, "bestMonths": best})
        return st_index[key]

    for parks_file, bounds_file in SETS:
        shapes = {f["properties"]["id"]: f["geometry"] for f in json.loads((DATA / bounds_file).read_text())["features"]}
        for p in json.loads((DATA / parks_file).read_text())["parks"]:
            pts = bx.park_points(p, shapes.get(p["id"]))
            e = {}
            near = bx.nearest_airports(pts, airports)
            for a in near:
                air_out[a["code"]] = [a["name"], a["city"], a["size"]]
            e["a"] = [[a["code"], a["miles"]] for a in near]
            lo_hi = relief.get(p["id"])
            mid_m = sum(lo_hi) / 2 if lo_hi else None
            got = pick_station(pts, stations, mid_m)
            if got:
                d, s = got
                clim = bx.nearest_station([(s["lat"], s["lon"])], [s])
                clim.pop("miles")
                e["c"] = [add_station((s["name"], s["lat"], s["lon"]), clim), round(d * bx.MI_PER_KM)]
                diff = mid_m * 3.28084 - clim["elevFt"] if mid_m is not None else 0
                if abs(diff) >= SHIFT_FROM_FT:
                    t = round(-diff * F_PER_FT)
                    moved = {**clim, "hi": [v + t for v in clim["hi"]], "lo": [v + t for v in clim["lo"]]}
                    e["e"], e["t"] = round(mid_m * 3.28084 / 100) * 100, t
                    e["s"], e["b"] = bx.best_months(moved, None)
                    n_shift += 1
            else:
                clim = bxe.power_climate(p)
                if clim:
                    e["c"] = [add_station(p["id"], clim), 0]
                    n_model += 1
            parks_out[p["id"]] = e
    OUT.write_text(json.dumps({"generatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                               "airports": air_out, "stations": st_out, "parks": parks_out},
                              separators=(",", ":"), ensure_ascii=False))
    print(f"Wrote {len(parks_out)} parks: {sum('c' in e for e in parks_out.values())} with weather "
          f"({n_model} from the model, {n_shift} shifted for height), {len(st_out)} stations, "
          f"{OUT.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
