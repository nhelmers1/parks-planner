"""Builds data/trail_names.json: the named trails inside each state, provincial and European
park, so searching the app for a trail finds its park. Uses the OpenStreetMap lookups already
saved in data/raw (no downloads). Trails of US national parks are in data/extras.json."""
import json
import re
from pathlib import Path

from shapely import STRtree
from shapely.geometry import Point, shape

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "trail_names.json"
AREAS = [("state", "state_boundaries"), ("canada", "canada_boundaries"), ("europe", "europe_boundaries")]
MAX_PER_PARK = 150
# Names nobody would search for: "Trail 12", "A3", "Path".
DULL = re.compile(r"^(the )?(hiking |nature |foot|bike |loop |access )?(trail|path|track|loop|connector|spur)s?( ?[#\d]+\w?)?$|^\W*\w{0,3}\W*\d*$", re.I)


def main():
    out = {}
    for folder, bounds in AREAS:
        feats = json.loads((ROOT / "data" / f"{bounds}.geojson").read_text())["features"]
        geoms = [shape(f["geometry"]).buffer(0) for f in feats]
        ids = [f["properties"]["id"] for f in feats]
        tree = STRtree(geoms)
        found = {}
        for pts in json.loads((ROOT / "data" / "raw" / folder / "osm_paths.json").read_text()).values():
            for pt in pts:
                name = re.sub(r"\s+", " ", pt.get("n") or "").strip()
                if len(name) < 4 or len(name) > 70 or DULL.match(name):
                    continue
                for i in tree.query(Point(pt["lon"], pt["lat"]), predicate="dwithin", distance=0.002):
                    names = found.setdefault(ids[i], {})
                    seen = names.setdefault(name.lower(), [name, 0])
                    seen[1] += 1  # more mapped pieces: a longer or better-known trail
        for pid, names in found.items():
            top = sorted(names.values(), key=lambda x: (-x[1], x[0]))[:MAX_PER_PARK]
            out[pid] = sorted(n for n, _ in top)
    OUT.write_text(json.dumps(out, separators=(",", ":"), ensure_ascii=False, sort_keys=True))
    print(f"Trail names for {len(out)} parks ({sum(map(len, out.values()))} names, {OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
