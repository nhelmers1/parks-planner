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
us_region = {s: r for s, r in STATE_TO_REGION.items() if s in out or s in dots}
json.dump({'w': W, 'h': H, 'paths': out, 'dots': dots, 'region': us_region}, open(ROOT / 'data/us_minimap.json', 'w'), separators=(',', ':'))
print({k: len(v) for k, v in out.items() if len(v) < 30}, sum(len(v) for v in out.values()))

# Canada: provinces and territories (Natural Earth, public domain), cut off at 72N so the Arctic
# islands don't squash the south, where nearly all the parks are.
CW, CH = 300, 190
feats = json.load(open(ROOT / 'scripts/data/ca_provinces.geojson'))['features']
clip = shape({'type': 'Polygon', 'coordinates': [[[-141.1, 41.5], [-52, 41.5], [-52, 72], [-141.1, 72], [-141.1, 41.5]]]})
ca = {f['properties']['s']: shape(f['geometry']).buffer(0).intersection(clip) for f in feats}
codes = list(ca)
proj = fit([ca[c] for c in codes], albers(-96, 60, 49, 70), (2, 2, CW - 2, CH - 2))

def path_keep(g):
    # Like path(), but always keep each province's biggest piece (Prince Edward Island is tiny).
    p = path(g)
    if p:
        return p
    big = max(getattr(g, 'geoms', [g]), key=lambda x: x.area)
    c = list(big.exterior.coords)[:-1]
    return 'M' + 'L'.join(f'{x:.1f} {y:.1f}' for x, y in c) + 'Z'

ca_out = {c: path_keep(g) for c, g in zip(codes, proj)}
ca_region = {s: r for s, r in STATE_TO_REGION.items() if s in ca_out}
json.dump({'w': CW, 'h': CH, 'paths': ca_out, 'dots': {}, 'region': ca_region}, open(ROOT / 'data/ca_minimap.json', 'w'), separators=(',', ':'))
print('canada', {k: len(v) for k, v in ca_out.items()})

# Europe: countries (Natural Earth, public domain); in Europe a park's "state" is its country.
EW, EH = 300, 230
feats = json.load(open(ROOT / 'scripts/data/eu_countries.geojson'))['features']
clip = shape({'type': 'Polygon', 'coordinates': [[[-25, 34.5], [41, 34.5], [41, 71.5], [-25, 71.5], [-25, 34.5]]]})
eu = {f['properties']['s']: shape(f['geometry']).buffer(0).intersection(clip) for f in feats}
eu = {c: g for c, g in eu.items() if not g.is_empty}
codes = list(eu)
proj = fit([eu[c] for c in codes], albers(10, 52, 43, 62), (2, 2, EW - 2, EH - 2))
eu_out = {c: path_keep(g) for c, g in zip(codes, proj)}
# Countries too small to see get a dot: Andorra, Liechtenstein, Malta, Jersey...
tiny = {c: g for c, g in zip(codes, proj) if g.area < 6}
eu_dots = {c: (round(g.centroid.x, 1), round(g.centroid.y, 1)) for c, g in tiny.items()}
for c in tiny:
    eu_out.pop(c)
eu_region = {s: r for s, r in STATE_TO_REGION.items() if s in eu_out or s in eu_dots}
json.dump({'w': EW, 'h': EH, 'paths': eu_out, 'dots': eu_dots, 'region': eu_region}, open(ROOT / 'data/eu_minimap.json', 'w'), separators=(',', ':'))
print('europe', len(eu_out), 'dots', list(eu_dots), sum(len(v) for v in eu_out.values()))
