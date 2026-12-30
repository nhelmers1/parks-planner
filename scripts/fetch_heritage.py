"""UNESCO World Heritage sites for the app (runs on GitHub Actions).

  - The list: UNESCO's own feed (whc.unesco.org/en/list/xml), every inscribed site with its
    category (natural, mixed, cultural), location points, area and short description.
  - Which cultural sites to keep: outdoor ones (ruins, archaeological sites, rock art, cultural
    landscapes, terraces...), not old towns, churches or palaces. Decided from the site's
    name and description and its Wikidata types (Wikidata also gives the English Wikipedia article).
  - Outlines for natural and mixed sites: the World Database on Protected Areas (UNEP-WCMC),
    which maps them. Cultural sites are points.
Saved to data/raw/heritage/sites.json.
"""
import json
import re
import time
import unicodedata
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

from shapely.geometry import shape, mapping, Point
from shapely.ops import unary_union

RAW = Path(__file__).resolve().parent.parent / "data" / "raw" / "heritage"
UA = {"User-Agent": "parks-planner/1.0 (personal trip planner)"}
FEED = "https://whc.unesco.org/en/list/xml/"
WDPA = ("https://data-gis.unep-wcmc.org/server/rest/services/ProtectedSites/"
        "The_World_Database_of_Protected_Areas/MapServer/1/query")

# Cultural sites people visit outdoors.
OUTDOOR = re.compile(
    r"archaeolog|ruins?\b|ancient|prehistoric|pre-hispanic|rock[- ]art|rock (paintings|carvings|drawings)|petroglyph|"
    r"cave|megalith|stone circle|necropol|pyramid|burial mound|tumul|cultural landscape|landscape|terraces?\b|"
    r"sacred (mountain|site|forest|grove)|\bmounts?\b|mountain|valley|island|archipelago|oasis|desert|"
    r"earthworks?|geoglyph|lines and geoglyphs|great wall|frontiers? of|limes|hadrian|fortress|citadel|"
    r"temple (complex|zone|compounds)|temples of|sanctuary|stelae|rock[- ]hewn|rock[- ]cut|\bbay\b|"
    r"vineyard|tea plantation|rice terraces|agave|coffee|cliff dwelling|pueblo|mesa|"
    r"\bsite of\b|\bsites of\b|kingdom|capital of the|lost city|abandoned", re.I)
URBAN = re.compile(
    r"historic (centre|center|city|town|area|district|quarter|core)|old (town|city|quarter)|\bmedina\b|"
    r"cathedral|church|churches|basilica|chapel|abbey|monaster|convent|mosque|synagogue|palace|"
    r"castle|château|residence|villa\b|house|houses|mansion|museum|library|university|opera|theatre|"
    r"factory|industrial|mill|mines?\b|mining|works\b|railway|bridge|canal|aqueduct|port\b|harbour|"
    r"town hall|belfr|tower|city of|town of|towns of|city centre|garden|park and|architect|"
    r"buildings?|modernist|art nouveau|bauhaus|le corbusier|frank lloyd|baroque|renaissance|"
    r"colonial|tombs? of|mausoleum|shrines? of|temple of|hospital|prison|observatory|school|"
    r"seat of|parliament|square\b|street|boulevard", re.I)
# Strong signs win over urban words ("Pre-Hispanic City of Chichen-Itza", "Archaeological Site of ...").
STRONG = re.compile(r"archaeolog|ruins|ancient|pre-hispanic|prehistoric|rock[- ]art|petroglyph|pyramid|"
                    r"necropol|megalith|cultural landscape|rice terraces|great wall|cliff dwelling|lost city", re.I)
WD_OUTDOOR = re.compile(r"archaeological|ruins|ancient city|cultural landscape|rock art|petroglyph|megalith|"
                        r"necropolis|pyramid|cave|mountain|national park|protected area|landscape|terrace|"
                        r"geoglyph|earthwork|mound|fortification|wall|oasis|island|valley", re.I)


def get(url, params=None, data=None, timeout=300, tries=4, raw=False):
    if params:
        url += "?" + urllib.parse.urlencode(params)
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=UA), timeout=timeout) as r:
                b = r.read()
            return b if raw else json.loads(b)
        except Exception as err:  # noqa: BLE001
            if i == tries - 1:
                raise
            print("  retry", i + 1, str(err)[:120], flush=True)
            time.sleep(20 * (i + 1))


def text(row, tag):
    el = row.find(tag)
    return (el.text or "").strip() if el is not None and el.text else ""


def clean_html(s):
    s = re.sub(r"<[^>]+>", " ", s or "")
    s = re.sub(r"&nbsp;", " ", s)
    s = re.sub(r"&amp;", "&", s)
    return re.sub(r"\s+", " ", s).strip()


def plain(s):
    return re.sub(r"[^a-z0-9 ]", " ", unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower())


def unesco_list():
    root = ET.fromstring(get(FEED, raw=True, timeout=300))
    sites = []
    for row in root.iter("row"):
        pois = []
        for poi in row.iter("poi"):
            try:
                pois.append((float(poi.findtext("longitude")), float(poi.findtext("latitude")),
                             (poi.findtext("iso2") or "").upper()))
            except (TypeError, ValueError):
                pass
        lat = lon = None
        if pois:  # the first point, or the middle of them when they're all close together
            xs, ys = [p[0] for p in pois], [p[1] for p in pois]
            lon, lat = (sum(xs) / len(xs), sum(ys) / len(ys)) if max(xs) - min(xs) < 1 and max(ys) - min(ys) < 1 \
                else (pois[0][0], pois[0][1])
        area = 0
        sites.append({
            "whs": text(row, "id_number"), "name": clean_html(re.sub(r"</?(u|i|b|em|sup|sub)>", "", text(row, "site"))),
            "category": text(row, "category"), "desc": clean_html(text(row, "short_description")),
            "lat": lat, "lon": lon, "pois": pois[:60], "area_ha": area,
            "iso2": [c.strip().upper() for c in text(row, "iso_code").split(",") if c.strip()],
            "states": text(row, "states"), "danger": text(row, "danger") == "1", "region": text(row, "regions"),
            "year": text(row, "date_inscribed"), "url": text(row, "http_url"), "img": text(row, "image_url"),
        })
    return sites


def wikidata(sites):
    """English article and types for each site, by its World Heritage id (P757)."""
    q = """SELECT ?item ?whs ?article (GROUP_CONCAT(DISTINCT ?tl; separator="|") AS ?types) WHERE {
  ?item wdt:P757 ?whs .
  OPTIONAL { ?item wdt:P31 ?t . ?t rdfs:label ?tl . FILTER(LANG(?tl) = "en") }
  OPTIONAL { ?article schema:about ?item ; schema:isPartOf <https://en.wikipedia.org/> }
} GROUP BY ?item ?whs ?article"""
    rows = get("https://query.wikidata.org/sparql", {"query": q, "format": "json"})["results"]["bindings"]
    by = {}
    for r in rows:
        whs = re.sub(r"\D.*$", "", r["whs"]["value"])  # "1133bis" -> "1133"
        art = (r.get("article") or {}).get("value")
        by.setdefault(whs, []).append({
            "types": sorted(set((r.get("types") or {}).get("value", "").split("|")) - {""}),
            "enwiki": urllib.parse.unquote(art.rsplit("/", 1)[1]).replace("_", " ") if art else None,
            "qid": r["item"]["value"].rsplit("/", 1)[1]})
    for s in sites:
        items = by.get(s["whs"], [])
        # Several items can share the id (a site and its parts): the site itself is the one whose
        # article is named most like it, or else the one with "World Heritage Site" as a type.
        words = set(plain(s["name"]).split())
        def fit(e):
            return (bool(e["enwiki"]), len(words & set(plain(e["enwiki"] or "").split())), "World Heritage Site" in e["types"])
        e = max(items, key=fit) if items else {}
        s["enwiki"], s["qid"], s["types"] = e.get("enwiki"), e.get("qid"), e.get("types", [])
    print(f"  Wikidata: {sum(1 for s in sites if s['enwiki'])} of {len(sites)} with an English article", flush=True)


def classify(s):
    if s["category"] in ("Natural", "Mixed"):
        return s["category"].lower()
    name, desc, types = s["name"], s["desc"][:600], " ".join(s["types"])
    if STRONG.search(name) or STRONG.search(types):
        return "outdoor"
    if URBAN.search(name):
        return None
    if OUTDOOR.search(name) or WD_OUTDOOR.search(types):
        return "outdoor"
    if OUTDOOR.search(desc) and not URBAN.search(desc[:200]):
        return "outdoor"
    return None


def wdpa_outlines(sites):
    """World Heritage outlines (natural and mixed) from WDPA, matched by place and name."""
    feats, offset = [], 0
    while True:
        d = get(WDPA, {"where": "desig_eng = 'World Heritage Site (natural or mixed)'", "outFields": "name,iso3,gis_area",
                       "returnGeometry": "true", "outSR": 4326, "maxAllowableOffset": 0.003, "geometryPrecision": 4,
                       "resultOffset": offset, "resultRecordCount": 50, "f": "geojson"}, timeout=400)
        got = d.get("features", [])
        feats += [f for f in got if f.get("geometry")]
        if len(got) < 50:
            break
        offset += len(got)
        print(f"  WDPA outlines so far {len(feats)}", flush=True)
    shapes = []
    for f in feats:
        try:
            g = shape(f["geometry"]).buffer(0)
            if not g.is_empty:
                shapes.append((set(plain(f["properties"].get("name") or "").split()), g))
        except Exception:  # noqa: BLE001
            pass
    stop = {"national", "park", "the", "of", "and", "reserve", "area", "areas", "site", "sites", "world", "heritage",
            "natural", "protected", "complex", "de", "la", "del", "des", "du", "le", "les", "y", "et"}
    n = 0
    for s in sites:
        if s.get("kind") not in ("natural", "mixed") or s["lat"] is None:
            continue
        words = set(plain(s["name"]).split()) - stop
        pts = [Point(x, y) for x, y, _ in s["pois"]] or [Point(s["lon"], s["lat"])]
        best = None
        for w, g in shapes:
            hit = any(g.distance(p) < 0.05 for p in pts)
            common = len(words & (w - stop))
            if hit and (common or len(pts) == 1) and (best is None or common > best[0]):
                best = (common, g)
        if best:
            parts = [g for w, g in shapes if len(words & (w - stop)) >= max(1, best[0]) and any(g.distance(p) < 0.05 for p in pts)]
            s["geom"] = mapping(unary_union(parts or [best[1]]).simplify(0.002, preserve_topology=True))
            n += 1
    print(f"  WDPA: outlines for {n} natural or mixed sites", flush=True)


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    sites = unesco_list()
    print(f"{len(sites)} World Heritage sites", flush=True)
    wikidata(sites)
    for s in sites:
        s["kind"] = classify(s)
    kept = [s for s in sites if s["kind"]]
    import collections
    print("kinds", collections.Counter(s["kind"] for s in kept), flush=True)
    try:
        wdpa_outlines(kept)
    except Exception as err:  # noqa: BLE001
        print("  WDPA failed:", err)
    (RAW / "sites.json").write_text(json.dumps({"fetchedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                                "sites": kept}, ensure_ascii=False, separators=(",", ":")))
    dropped = [s["name"] for s in sites if not s["kind"]]
    (RAW / "skipped.txt").write_text("\n".join(sorted(dropped)))
    print(f"Saved {len(kept)} sites, skipped {len(dropped)}; {(RAW / 'sites.json').stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
