"""Europe's national parks (runs on GitHub Actions).

The list comes from Wikidata: every national park in a European country, with its
English Wikipedia article. Outlines come from OpenStreetMap (the park's own outline,
linked by its Wikidata id), or from the World Database on Protected Areas (UNEP-WCMC)
where OpenStreetMap has none, or a circle of the park's size as a last resort.
Saved to data/raw/europe/parks.json.
"""
import json
import os
import math
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from shapely.geometry import shape, mapping, LineString, Point
from shapely.ops import unary_union, linemerge, polygonize

RAW = Path(__file__).resolve().parent.parent / "data" / "raw" / "europe"
UA = {"User-Agent": "parks-planner/1.0 (personal trip planner)"}
OVERPASS = ["https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter"]
WDPA = ("https://data-gis.unep-wcmc.org/server/rest/services/ProtectedSites/"
        "The_World_Database_of_Protected_Areas/MapServer/1/query")
SIMPLIFY = 0.0008

# ISO3 -> (ISO2, name). Russia, Turkey and the Caucasus are left out.
COUNTRIES = {
    "ALB": ("AL", "Albania"), "AND": ("AD", "Andorra"), "AUT": ("AT", "Austria"), "BEL": ("BE", "Belgium"),
    "BIH": ("BA", "Bosnia and Herzegovina"), "BGR": ("BG", "Bulgaria"), "BLR": ("BY", "Belarus"),
    "CHE": ("CH", "Switzerland"), "CYP": ("CY", "Cyprus"), "CZE": ("CZ", "Czechia"), "DEU": ("DE", "Germany"),
    "DNK": ("DK", "Denmark"), "ESP": ("ES", "Spain"), "EST": ("EE", "Estonia"), "FIN": ("FI", "Finland"),
    "FRA": ("FR", "France"), "GBR": ("GB", "United Kingdom"), "GRC": ("GR", "Greece"), "HRV": ("HR", "Croatia"),
    "HUN": ("HU", "Hungary"), "IRL": ("IE", "Ireland"), "ISL": ("IS", "Iceland"), "ITA": ("IT", "Italy"),
    "XKX": ("XK", "Kosovo"), "LIE": ("LI", "Liechtenstein"), "LTU": ("LT", "Lithuania"), "LUX": ("LU", "Luxembourg"),
    "LVA": ("LV", "Latvia"), "MDA": ("MD", "Moldova"), "MKD": ("MK", "North Macedonia"), "MLT": ("MT", "Malta"),
    "MNE": ("ME", "Montenegro"), "NLD": ("NL", "Netherlands"), "NOR": ("NO", "Norway"), "POL": ("PL", "Poland"),
    "PRT": ("PT", "Portugal"), "ROU": ("RO", "Romania"), "SRB": ("RS", "Serbia"), "SVK": ("SK", "Slovakia"),
    "SVN": ("SI", "Slovenia"), "SWE": ("SE", "Sweden"), "UKR": ("UA", "Ukraine"), "IMN": ("IM", "Isle of Man"),
    "JEY": ("JE", "Jersey"), "FRO": ("FO", "Faroe Islands"),
}
ALIAS = {"XKS": "XKX"}
# DATASET=world: the same, for every country outside the US, Canada and the countries above.
WORLD_MODE = os.environ.get("DATASET") == "world"
if WORLD_MODE:
    _w = json.loads((Path(__file__).resolve().parent / "data" / "world_countries.json").read_text())
    # European countries too, for their parks overseas (Réunion, Guadeloupe, French Guiana); their
    # parks in Europe itself are skipped below.
    EUROPE_TABLE = set(COUNTRIES)
    COUNTRIES = {**{v["a3"]: (k, v["n"]) for k, v in _w.items() if k not in ("US", "CA")}, **COUNTRIES}
    RAW = Path(__file__).resolve().parent.parent / "data" / "raw" / "world"
# Wikidata continents: North America (for Mexico, Central America and the Caribbean), South America,
# Africa, Asia (and Europe for Russia, Turkey and the Caucasus), Oceania and Australia.
WORLD_CONTINENTS = ["Q49", "Q18", "Q15", "Q48", "Q46", "Q55643", "Q538", "Q3960"]
# Mainland Europe and its islands (leaves out French Guiana, Réunion, the Caribbean...).
BOX = (-32.0, 34.0, 45.0, 82.0)
CANARIES = (-18.5, 27.5, -13.0, 29.5)  # Teide, Timanfaya, Garajonay...
# Countries Wikidata gives without a 3-letter code (the Kingdom of the Netherlands).
COUNTRY_ITEMS = {"Q29999": "NLD", "Q55": "NLD"}
OSM_LISTED = ["NL", "EE", "LU", "PT", "CY"]
# Listed as national parks on Wikidata but not ones: proposed, an arboretum, nature reserves,
# a former park that is now a biosphere reserve.
NOT_PARKS = {"Glyndŵr National Park", "Lestra", "Tynwald National Park and Arboretum", "Špakovska parks",
             'Réserve naturelle domaniale "Lesse et Lomme"', "Skiritida forest", "Brú na Bóinne national park",
             "Salzburger Lungau and Kärntner Nockberge"}


def get(url, params=None, data=None, timeout=300, tries=4):
    if params:
        url += "?" + urllib.parse.urlencode(params)
    for i in range(tries):
        try:
            req = urllib.request.Request(url, data=data, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read())
        except Exception as err:  # noqa: BLE001
            if i == tries - 1:
                raise
            print("  retry", i + 1, str(err)[:120], flush=True)
            time.sleep(20 * (i + 1))


def sparql(q):
    return get("https://query.wikidata.org/sparql", {"query": q, "format": "json"})["results"]["bindings"]


def overpass(q, timeout=700):
    for host in OVERPASS * 2:
        try:
            return get(host, data=urllib.parse.urlencode({"data": q}).encode(), timeout=timeout, tries=1)
        except Exception as err:  # noqa: BLE001
            print("  overpass:", str(err)[:120], flush=True)
            time.sleep(30)
    return None


SELECT = """SELECT ?p ?pLabel ?c ?iso ?coord ?area ?article ?dissolved WHERE {{
  {where}
  ?p wdt:P17 ?c . OPTIONAL {{ ?c wdt:P298 ?iso }}
  OPTIONAL {{ ?p wdt:P625 ?coord }}
  OPTIONAL {{ ?p p:P2046/psn:P2046/wikibase:quantityAmount ?area }}
  OPTIONAL {{ ?p wdt:P576 ?dissolved }}
  OPTIONAL {{ ?article schema:about ?p ; schema:isPartOf <https://en.wikipedia.org/> }}
  SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en,mul" }}
}}"""


def park_list():
    if WORLD_MODE:
        rows = []
        for cont in WORLD_CONTINENTS:
            got = sparql(SELECT.format(where=f"?p wdt:P31/wdt:P279* wd:Q46169 . ?p wdt:P17 ?cc . ?cc wdt:P30 wd:{cont} ."))
            print(f"  {cont}: {len(got)} rows", flush=True)
            rows += got
            time.sleep(5)
    else:
        rows = sparql(SELECT.format(where="?p wdt:P31/wdt:P279* wd:Q46169 . ?p wdt:P17 ?cc . ?cc wdt:P30 wd:Q46 ."))
    # The Netherlands' and Estonia's parks are typed with local classes that aren't linked to
    # "national park": take them from OpenStreetMap's national park outlines there, by Wikidata id.
    nl = []
    for cc in ([] if WORLD_MODE else OSM_LISTED):
        d = overpass(f'[out:json][timeout:300];area["ISO3166-1"="{cc}"][admin_level=2]->.a;'
                     'relation["boundary"="national_park"]["wikidata"](area.a);out tags;', timeout=400)
        nl += sorted({e["tags"]["wikidata"] for e in (d or {}).get("elements", []) if re.fullmatch(r"Q\d+", e["tags"].get("wikidata", ""))})
        time.sleep(5)
    print(f"  {len(rows)} rows from Wikidata, {len(nl)} more parks from OpenStreetMap", flush=True)
    if nl:
        rows += sparql(SELECT.format(where="VALUES ?p { " + " ".join("wd:" + q for q in nl) + " }"))
    parks = {}
    for r in rows:
        qid = r["p"]["value"].rsplit("/", 1)[1]
        iso = (r.get("iso") or {}).get("value") or COUNTRY_ITEMS.get(r["c"]["value"].rsplit("/", 1)[1], "")
        iso = ALIAS.get(iso, iso)
        name = r["pLabel"]["value"]
        if iso not in COUNTRIES or "dissolved" in r or re.fullmatch(r"Q\d+", name) or "regional" in name.lower() \
                or "urban park" in name.lower() or name in NOT_PARKS:
            continue
        lat = lon = None
        m = re.match(r"Point\(([-\d.eE]+) ([-\d.eE]+)\)", (r.get("coord") or {}).get("value", ""))
        if m:
            lon, lat = float(m.group(1)), float(m.group(2))
            in_europe = (BOX[0] <= lon <= BOX[2] and BOX[1] <= lat <= BOX[3]) or \
                (CANARIES[0] <= lon <= CANARIES[2] and CANARIES[1] <= lat <= CANARIES[3])
            if in_europe == WORLD_MODE and (not WORLD_MODE or iso in EUROPE_TABLE):
                continue
        p = parks.setdefault(qid, {"qid": qid, "name": name, "iso3": iso, "lat": lat, "lon": lon, "area_km2": None,
                                   "enwiki": None})
        if r.get("article"):
            p["enwiki"] = urllib.parse.unquote(r["article"]["value"].rsplit("/", 1)[1]).replace("_", " ")
        if r.get("area"):
            try:
                p["area_km2"] = max(p["area_km2"] or 0, float(r["area"]["value"]) / 1e6)  # normalized to m2
            except ValueError:
                pass
        if p["lat"] is None and lat is not None:
            p["lat"], p["lon"] = lat, lon
    if WORLD_MODE:
        return [p for p in parks.values() if not (p["iso3"] in EUROPE_TABLE and p["lat"] is None)]
    return list(parks.values())


def assemble(el):
    """An OSM way or relation (out geom) as a shapely polygon."""
    if el["type"] == "way":
        pts = [(n["lon"], n["lat"]) for n in el.get("geometry", [])]
        return shape({"type": "Polygon", "coordinates": [pts]}).buffer(0) if len(pts) >= 4 and pts[0] == pts[-1] else None
    outer, inner = [], []
    for m in el.get("members", []):
        if m.get("type") != "way" or not m.get("geometry"):
            continue
        line = LineString([(n["lon"], n["lat"]) for n in m["geometry"]])
        (inner if m.get("role") == "inner" else outer).append(line)
    if not outer:
        return None
    polys = list(polygonize(linemerge(outer)))
    if not polys:
        return None
    g = unary_union([p.buffer(0) for p in polys])
    holes = list(polygonize(linemerge(inner))) if inner else []
    if holes:
        g = g.difference(unary_union(holes))
    return g if not g.is_empty else None


def osm_outlines(parks):
    want = [p for p in parks if not p.get("geom")]
    for i in range(0, len(want), 20):
        part = {p["qid"]: p for p in want[i:i + 20]}
        q = "[out:json][timeout:600];(" + "".join(
            f'relation["wikidata"="{x}"];way["wikidata"="{x}"];' for x in part) + ");out geom;"
        d = overpass(q)
        if not d:
            continue
        got = {}
        for el in d.get("elements", []):
            t = el.get("tags", {})
            if not (t.get("boundary") in ("national_park", "protected_area") or t.get("leisure") == "nature_reserve"):
                continue
            try:
                g = assemble(el)
            except Exception as err:  # noqa: BLE001
                print("  shape failed", t.get("name"), err)
                continue
            if g is not None and g.area > 1e-6:
                got.setdefault(t["wikidata"], []).append(g)
        for qid, gs in got.items():
            g = unary_union(gs).simplify(SIMPLIFY, preserve_topology=True)
            part[qid]["geom"], part[qid]["src"] = mapping(g), "OpenStreetMap"
        print(f"  osm {i + len(part)}/{len(want)}: outlines so far {sum(1 for p in parks if p.get('geom'))}", flush=True)
        time.sleep(5)


NP_DESIG = re.compile(r"national.*park|nacional park|parque nacional|nationalpark|parco nazionale|parc national", re.I)


def plain(s):
    import unicodedata
    return re.sub(r"[^a-z0-9 ]", "", unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower())


def wdpa_outlines(parks):
    for p in parks:
        if p.get("geom") or p["lat"] is None:
            continue
        try:
            d = get(WDPA, {"geometry": f"{p['lon']},{p['lat']}", "geometryType": "esriGeometryPoint", "inSR": 4326,
                           "spatialRel": "esriSpatialRelIntersects", "where": f"iso3 = '{p['iso3']}'",
                           "outFields": "name,name_eng,desig_eng,gis_area", "returnGeometry": "true", "outSR": 4326,
                           "maxAllowableOffset": SIMPLIFY, "geometryPrecision": 5, "f": "geojson"}, timeout=180)
        except Exception as err:  # noqa: BLE001
            print("  wdpa failed", p["name"], err)
            continue
        cands = [f for f in d.get("features", []) if f.get("geometry") and NP_DESIG.search(f["properties"].get("desig_eng") or "")]
        if not cands:
            continue
        words = set(plain(p["name"]).split()) - {"national", "park", "nature", "the", "of", "and"}
        best = max(cands, key=lambda f: (len(words & set(plain((f["properties"].get("name") or "") + " " +
                                                                (f["properties"].get("name_eng") or "")).split())),
                                         f["properties"].get("gis_area") or 0))
        try:
            g = shape(best["geometry"]).buffer(0)
        except Exception:  # noqa: BLE001
            continue
        if not g.is_empty:
            p["geom"], p["src"] = mapping(g), "WDPA"
        time.sleep(0.5)
    print(f"  after WDPA: {sum(1 for p in parks if p.get('geom'))} outlines of {len(parks)}", flush=True)


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    parks = park_list()
    print(f"{len(parks)} national parks from Wikidata", flush=True)
    osm_outlines(parks)
    wdpa_outlines(parks)
    for p in parks:  # no outline anywhere: a circle of the park's size, drawn as a point
        if not p.get("geom") and p["lat"] is not None:
            r = math.sqrt((p["area_km2"] or 10) / math.pi) / 111.0
            p["geom"], p["src"], p["point"] = mapping(Point(p["lon"], p["lat"]).buffer(min(max(r, 0.01), 0.3))), "point", True
    parks = [p for p in parks if p.get("geom")]
    (RAW / "parks.json").write_text(json.dumps({"fetchedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                                "parks": parks}, separators=(",", ":"), ensure_ascii=False))
    src = {}
    for p in parks:
        src[p["src"]] = src.get(p["src"], 0) + 1
    print(f"Saved {len(parks)} parks {src}, {(RAW / 'parks.json').stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
