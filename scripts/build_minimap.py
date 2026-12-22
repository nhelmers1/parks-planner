"""Builds data/us_minimap.json: small SVG paths of each state for the filter menus' mini map.
Lower 48 in an Albers projection, with Alaska and Hawaii as insets; territories are dots."""
import json, math, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from regions import STATE_TO_REGION
from shapely.geometry import shape
import warnings
warnings.filterwarnings('ignore')
from shapely.ops import transform

ROOT = pathlib.Path(__file__).resolve().parent.parent
W, H = 300, 190

def albers(lon0, lat0, lat1, lat2):
    p = math.radians
    n = (math.sin(p(lat1)) + math.sin(p(lat2))) / 2
    C = math.cos(p(lat1)) ** 2 + 2 * n * math.sin(p(lat1))
    r0 = math.sqrt(C - 2 * n * math.sin(p(lat0))) / n
    def f(lon, lat):
        r = math.sqrt(max(C - 2 * n * math.sin(p(lat)), 0)) / n
        t = n * p(lon - lon0)
        return r * math.sin(t), r0 - r * math.cos(t)
    return f

def fit(geoms, proj, box):
    """Projects geoms and scales them into box (x0, y0, x1, y1), y down."""
    pts = [transform(lambda x, y, z=None: proj(x, y), g) for g in geoms]
    minx = min(g.bounds[0] for g in pts); maxx = max(g.bounds[2] for g in pts)
    miny = min(g.bounds[1] for g in pts); maxy = max(g.bounds[3] for g in pts)
    k = min((box[2] - box[0]) / (maxx - minx), (box[3] - box[1]) / (maxy - miny))
    ox = box[0] + ((box[2] - box[0]) - (maxx - minx) * k) / 2
    oy = box[1] + ((box[3] - box[1]) - (maxy - miny) * k) / 2
    return [transform(lambda x, y, z=None: (ox + (x - minx) * k, oy + (maxy - y) * k), g) for g in pts]

def path(g):
    out = []
    polys = getattr(g, 'geoms', [g])
    for poly in polys:
        poly = poly.simplify(0.35)
        if poly.is_empty or poly.area < 0.4: continue
        c = list(poly.exterior.coords)[:-1]
        if len(c) < 3: continue
        out.append('M' + 'L'.join(f'{x:.1f} {y:.1f}' for x, y in c) + 'Z')
    return ''.join(out)

feats = json.load(open(ROOT / 'scripts/data/us_states.geojson'))['features']
by = {f['properties']['s']: shape(f['geometry']) for f in feats}
# Drop Alaska's far Aleutians across the date line.
ak = by.pop('AK'); hi = by.pop('HI')
ak = ak.intersection(shape({'type': 'Polygon', 'coordinates': [[[-170, 50], [-129, 50], [-129, 72], [-170, 72], [-170, 50]]]}))
hi = hi.intersection(shape({'type': 'Polygon', 'coordinates': [[[-161, 18], [-154, 18], [-154, 23], [-161, 23], [-161, 18]]]}))
codes = list(by)
low = fit([by[c] for c in codes], albers(-96, 37.5, 29.5, 45.5), (40, 2, W - 2, 160))
out = {c: path(g) for c, g in zip(codes, low)}
out['AK'] = path(fit([ak], albers(-154, 50, 55, 65), (2, 120, 62, 168))[0])
out['HI'] = path(fit([hi], albers(-157, 3, 8, 18), (64, 150, 104, 172))[0])
# Territories: dots along the bottom, labeled.
dots = {'PR': (230, 178), 'VI': (246, 178), 'GU': (130, 178), 'MP': (146, 178), 'AS': (162, 178)}
json.dump({'w': W, 'h': H, 'paths': out, 'dots': dots, 'region': STATE_TO_REGION}, open(ROOT / 'data/us_minimap.json', 'w'), separators=(',', ':'))
print({k: len(v) for k, v in out.items() if len(v) < 30}, sum(len(v) for v in out.values()))
