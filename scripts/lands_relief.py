"""Height range (lowest and highest ground) of each public-lands area, from
open terrain tiles (Mapzen/AWS terrarium, zoom 8, about 600 m detail).
Used to score Mountains for areas whose write-ups say little. Cached in
data/raw/lands/relief.json; only new areas are measured.
"""
import io
import json
import math
import urllib.request
from pathlib import Path

from PIL import Image
from shapely.geometry import shape, Point
from shapely.prepared import prep

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "data" / "raw" / "lands" / "relief.json"
TILE = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
ZOOM = 8
GRID = 24  # up to GRID x GRID sample points per area


class Elevation:
    def __init__(self):
        self.tiles = {}

    def at(self, lon, lat):
        n = 2 ** ZOOM
        fx = (lon + 180) / 360 * n
        fy = (1 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2 * n
        x, y = int(fx), int(fy)
        if (x, y) not in self.tiles:
            try:
                req = urllib.request.Request(TILE.format(z=ZOOM, x=x, y=y), headers={"User-Agent": "parks-planner"})
                with urllib.request.urlopen(req, timeout=60) as r:
                    self.tiles[(x, y)] = Image.open(io.BytesIO(r.read())).convert("RGB").load()
            except Exception:  # noqa: BLE001
                self.tiles[(x, y)] = None
        px = self.tiles[(x, y)]
        if px is None:
            return None
        r, g, b = px[min(255, int((fx - x) * 256)), min(255, int((fy - y) * 256))]
        return r * 256 + g + b / 256 - 32768


def relief_for(features):
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    elev = Elevation()
    todo = [f for f in features if f["properties"]["id"] not in cache]
    for i, f in enumerate(todo):
        g = shape(f["geometry"])
        pg = prep(g)
        minx, miny, maxx, maxy = g.bounds
        vals = []
        for a in range(GRID):
            for b in range(GRID):
                x = minx + (a + 0.5) * (maxx - minx) / GRID
                y = miny + (b + 0.5) * (maxy - miny) / GRID
                if pg.contains(Point(x, y)):
                    v = elev.at(x, y)
                    if v is not None and v > -500:
                        vals.append(v)
        c = g.representative_point()
        v = elev.at(c.x, c.y)
        if v is not None:
            vals.append(v)
        if vals:
            vals.sort()
            lo, hi = vals[int(len(vals) * 0.02)], vals[min(len(vals) - 1, int(len(vals) * 0.98))]
            cache[f["properties"]["id"]] = [round(lo), round(hi)]
        if i % 100 == 0:
            print(f"  relief {i}/{len(todo)}, {len(elev.tiles)} tiles")
            CACHE.write_text(json.dumps(cache))
    CACHE.write_text(json.dumps(cache))
    return cache
